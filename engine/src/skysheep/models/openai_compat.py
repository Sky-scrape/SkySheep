"""OpenAI 兼容协议 Provider（官方 openai SDK）。

覆盖 DeepSeek / GLM / Kimi / OpenRouter / SiliconFlow / Ollama 等
所有兼容 chat.completions 协议的服务。
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

import httpx

from ..messages import ImageBlock, Message, ThinkingBlock, ToolResultBlock, dialogue, system_text
from ..network import NetworkConfig, make_async_httpx_client
from .probe import _is_local

if TYPE_CHECKING:
    # 仅注解用：运行时延迟到建客户端时才导入（见 __init__ 内注释）
    from openai import AsyncOpenAI

from .base import (
    Provider,
    ProviderDone,
    ProviderError,
    ProviderEvent,
    ProviderReasoning,
    ProviderTextDelta,
    ProviderToolUse,
)


def _thinking_text(m: Message) -> str:
    return "".join(b.text for b in m.content if isinstance(b, ThinkingBlock))


# 严格网关拒收未知参数（stream_options）的可降级信号（审查发现 9）：
# - 状态码 400/422：OpenAI 系按 400 拒未知参数，Mistral 等严格网关按 422
#   （"Extra inputs are not permitted"）；只认 400 会在后者上每次对话必失败；
# - 或错误消息带 unknown/unexpected/unsupported parameter 类字样（openai
#   官方措辞 "Unrecognized request argument" 一并覆盖）——个别网关的代理层
#   会在非常规状态码上转述参数错误；
# - 401/403/429 等鉴权/权限/限流错误与参数无关，即使消息碰巧含上述字样也
#   永不降级重试（重试同样失败，只会白付一次请求）。
_UNKNOWN_PARAM_RE = re.compile(
    r"(unknown|unexpected|unsupported|unrecognized)[^.\n]{0,40}?"
    r"\b(parameter|argument|field)s?\b",
    re.IGNORECASE,
)
_STATUS_PARAM_REJECTED = (400, 422)
_STATUS_NEVER_RETRY = (401, 403, 429)


# 与 anthropic_provider.py 保持同一拆分标记，保护静态 system 前缀缓存
_MEMORY_SPLIT_MARKER = "\n# User memory（"


def _split_system_memory(sys: str) -> tuple[str, str]:
    """把静态系统提示词与动态检索记忆段拆开；无记忆段或边界非法时原样返回。"""
    idx = sys.find(_MEMORY_SPLIT_MARKER)
    if idx > 0:
        prefix = sys[:idx]
        mem = sys[idx:]
        if prefix.strip() and mem.strip():
            return prefix, mem.lstrip("\n")
    return sys, ""


def to_openai_messages(messages: list[Message]) -> list[dict]:
    sys = system_text(messages)
    static_sys, dynamic_mem = _split_system_memory(sys) if sys else ("", "")
    out: list[dict] = []
    if sys:
        out.append({"role": "system", "content": static_sys})
    last_user_idx: int | None = None
    for m in dialogue(messages):
        if m.role == "user":
            imgs = [b for b in m.content if isinstance(b, ImageBlock)]
            if imgs:
                # 多模态：文本 + 图片按 OpenAI content parts 格式拼接
                parts: list[dict] = [
                    {"type": "text", "text": m.text}
                ] if m.text else []
                parts.extend(
                    {"type": "image_url",
                     "image_url": {"url": f"data:{b.media_type};base64,{b.data}"}}
                    for b in imgs
                )
                out.append({"role": "user", "content": parts})
            else:
                out.append({"role": "user", "content": m.text})
            last_user_idx = len(out) - 1
        elif m.role == "assistant":
            payload: dict = {"role": "assistant", "content": m.text or None}
            # 思考型模型（DeepSeek reasoning_content 等）要求把上一轮推理内容回传
            reasoning = _thinking_text(m)
            if reasoning:
                payload["reasoning_content"] = reasoning
            calls = []
            for tu in m.tool_uses:
                calls.append(
                    {
                        "id": tu.id,
                        "type": "function",
                        "function": {"name": tu.name, "arguments": json.dumps(tu.input, ensure_ascii=False)},
                    }
                )
            if calls:
                payload["tool_calls"] = calls
            out.append(payload)
        elif m.role == "tool":
            for b in m.content:
                if isinstance(b, ToolResultBlock):
                    out.append(
                        {
                            "role": "tool",
                            "tool_call_id": b.tool_use_id,
                            "content": b.content,
                        }
                    )
    if dynamic_mem:
        if last_user_idx is not None:
            content = out[last_user_idx]["content"]
            if isinstance(content, list):
                content.append({"type": "text", "text": dynamic_mem})
            else:
                out[last_user_idx]["content"] = (
                    f"{content}\n\n{dynamic_mem}" if content else dynamic_mem
                )
        else:
            # 无 user 消息时回退到 system，避免动态记忆丢失
            out[0]["content"] = sys
    return out


class OpenAICompatProvider(Provider):
    def __init__(
        self,
        name: str,
        model: str,
        api_key: str,
        base_url: str | None = None,
        client: AsyncOpenAI | None = None,
        proxy: str | None = None,
        network: NetworkConfig | None = None,
    ) -> None:
        super().__init__()
        self.name = name
        self.model = model
        # 代理：服务级设置（如 http://127.0.0.1:7890）；格式错误由 httpx 报可读错误
        # SDK 内置重试降为 1（与 anthropic_provider 同因）：上层有自己的重试编排，
        # SDK 再各自叠 2 次会把持续性限流的最坏等待翻倍
        kw: dict = {"api_key": api_key, "base_url": base_url, "timeout": 300.0, "max_retries": 1}
        self._owned_http: object | None = None
        if network is not None:
            # 全局出网设置（代理 / no_proxy / 自签 CA）：工厂内部定死 trust_env=False。
            # M19 三处修正：
            # - url=base_url：让 no_proxy 绕行名单对模型流量生效（此前不传 url，
            #   bypass 恒为 False，绕行名单对对话路径结构性失效）；
            # - 本地地址（LM Studio / Ollama）显式直连，与探测路径（probe）同判定
            #   （network.is_local_base_url）——全局代理不该把发往本机的请求转走；
            # - 服务级 proxy 三态直传：None=跟随全局；""=显式直连（配置里显式
            #   写的空串）；非空=用该服务自己的代理。不做 `proxy or None` 塌缩。
            kw["http_client"] = make_async_httpx_client(
                network, timeout=300.0, url=base_url,
                proxy_override="" if _is_local(base_url) else proxy,
            )
            self._owned_http = kw["http_client"]
        elif proxy:
            # 兼容路径：只有服务级代理、没有全局配置（旧测试/边缘调用点）
            kw["http_client"] = httpx.AsyncClient(proxy=proxy, timeout=300.0, trust_env=False)
            self._owned_http = kw["http_client"]
        # SDK 延迟到建客户端时才导入：openai 包导入约 0.77s，而启动期（splash/服务）
        # 用不到它——只有真正发起对话时才需要。顶层导入曾把桌面首帧拖慢约 1/3。
        from openai import AsyncOpenAI  # noqa: PLC0415  启动性能：见上注释

        self._client = client or AsyncOpenAI(**kw)
        # 资源所有权：注入的 client（测试/复用）不归本实例管；自建的才关。
        # 代理自建的 http_client 也是本实例的责任（即便 client 是注入的）
        self._owns_client = client is None

    async def aclose(self) -> None:
        """释放自建的 httpx 连接池（会话私有 provider 被回收时调用）。

        只关自建资源：注入的 client 属于外部（可能是共享对象）不碰；
        代理自建的 http_client 无论 client 是否注入都归本实例释放。
        best-effort：关不掉（已关/异常）不影响调用方。
        """
        if self._owns_client:
            try:
                await self._client.close()
            except Exception:  # noqa: BLE001
                pass
        http = self._owned_http
        if http is not None:
            try:
                await http.aclose()
            except Exception:  # noqa: BLE001
                pass
            self._owned_http = None

    async def stream(
        self, messages: list[Message], tool_schemas: list[dict],
        effort: str | None = None,
    ) -> AsyncIterator[ProviderEvent]:
        params: dict = {
            "model": self.model,
            "messages": to_openai_messages(messages),
            "stream": True,
            # 用量计量：按 OpenAI 规范，流式响应默认不含 usage 块，必须显式
            # include_usage 服务才在流末附带最终用量——否则 in/out/cached
            # token 永远记 0（用量统计、每日预算护栏、上下文占用估计都依赖
            # 它）。DeepSeek/GLM 等无条件回 usage 的服务不受影响；个别拒收
            # 未知参数的严格网关按 400/422（或错误消息指明参数不认识）降级
            # 重试，见下方 create 处
            "stream_options": {"include_usage": True},
        }
        # 思考强度：auto 不传（沿用服务默认），其余档位透传（OpenAI/兼容网关通用参数）；
        # effort 覆盖（自动档实时估档，见 core/effort.py）优先于自身档位
        eff = effort or self.reasoning_effort
        if self.supports_reasoning and eff != "auto":
            params["reasoning_effort"] = eff
        # 采样温度：只有用户在服务设置里填了才传，否则完全交给服务默认
        if self.temperature is not None:
            params["temperature"] = self.temperature
        if tool_schemas:
            # 按白名单取键：schema 里的 annotations（MCP 注解）不发往
            # OpenAI 兼容端点，严格网关会拒收 function 上的未知字段
            params["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": s["name"],
                        "description": s["description"],
                        # OpenAI 规范里函数参数 schema 的键名是 parameters
                        # （input_schema 是 Anthropic 的叫法）。发错键名的后果
                        # 视网关宽严而定：严格网关 400，宽松网关把工具当成无参
                        # 函数，模型只能瞎猜参数名。
                        "parameters": s["input_schema"],
                    },
                }
                for s in tool_schemas
            ]
        try:
            try:
                stream = await self._client.chat.completions.create(**params)
            except Exception as e:
                # 严格网关拒收未知参数（stream_options）：仅当确实带了该参数，
                # 且服务按 400/422 拒绝或错误消息明确指向未知参数时，去掉后
                # 降级重试一次；401/403/429（鉴权/权限/限流）及其余错误原样上抛
                status = getattr(e, "status_code", None)
                if (
                    "stream_options" not in params
                    or status in _STATUS_NEVER_RETRY
                    or not (
                        status in _STATUS_PARAM_REJECTED
                        or _UNKNOWN_PARAM_RE.search(str(e))
                    )
                ):
                    raise
                params.pop("stream_options")
                stream = await self._client.chat.completions.create(**params)
            # 与 anthropic_provider 的 async-with 同一模式：取消、异常、正常
            # 收尾三条路径都确定性关闭流、归还连接，不依赖 AsyncStream 自身
            # 的 finally（生成器被遗弃时要等 GC 才关）
            async with stream:
                tool_acc: dict[int, dict] = {}
                in_tokens = out_tokens = cached_tokens = 0
                stop = "end_turn"
                async for chunk in stream:
                    if chunk.usage:
                        in_tokens = chunk.usage.prompt_tokens or in_tokens
                        out_tokens = chunk.usage.completion_tokens or out_tokens
                        # 缓存命中：OpenAI 系走 prompt_tokens_details.cached_tokens，
                        # DeepSeek 系走 prompt_cache_hit_tokens；都没有说明该服务不上报
                        det = getattr(chunk.usage, "prompt_tokens_details", None)
                        hit = getattr(det, "cached_tokens", None) if det else None
                        if hit is None:
                            hit = getattr(chunk.usage, "prompt_cache_hit_tokens", None)
                        if hit:
                            cached_tokens = hit
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    delta = choice.delta
                    rc = getattr(delta, "reasoning_content", None) if delta else None
                    if rc:
                        # 思考内容逐段透出（DeepSeek-R1 / GLM 思考模型），前端实时可折叠展示
                        yield ProviderReasoning(rc)
                    if delta and delta.content:
                        yield ProviderTextDelta(delta.content)
                    if delta and delta.tool_calls:
                        for tc in delta.tool_calls:
                            acc = tool_acc.setdefault(tc.index, {"id": "", "name": "", "args": ""})
                            if tc.id:
                                acc["id"] = tc.id
                            if tc.function and tc.function.name:
                                acc["name"] = tc.function.name
                            if tc.function and tc.function.arguments:
                                acc["args"] += tc.function.arguments
                    if choice.finish_reason:
                        stop = "tool_use" if choice.finish_reason == "tool_calls" else "end_turn"
                for idx in sorted(tool_acc):
                    acc = tool_acc[idx]
                    try:
                        data = json.loads(acc["args"] or "{}")
                    except json.JSONDecodeError:
                        data = {"_raw_arguments": acc["args"]}
                    yield ProviderToolUse(
                        id=acc["id"] or f"call_{idx}", name=acc["name"], input=data
                    )
                yield ProviderDone(
                    stop_reason=stop if tool_acc or stop == "end_turn" else "end_turn",
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    cached_tokens=cached_tokens,
                )
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"[{self.name}] {e}") from e
