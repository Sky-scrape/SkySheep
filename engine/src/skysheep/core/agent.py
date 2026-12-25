"""Agent 核心循环。

一次 run_turn() 的完整流程（事件流驱动）：

    用户输入 → [模型流式响应 → 工具调用 →（权限确认）→ 执行 → 结果回传] × N → 最终回复

设计约定：
- 所有过程以 AgentEvent 产出，CLI / GUI(pywebview) / WebSocket server 消费同一套事件；
- 敏感操作通过 PermissionGate 授权：authorize() 返回 PendingPermission 时，
  循环产出 PermissionRequest 事件并挂起，前端调用 respond_permission() 恢复；
- 历史保存在 self.history（归一化 Message），与会话存储无缝对接。
"""

from __future__ import annotations

import asyncio
import copy
import itertools
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path

from .. import obs
from ..events import (
    AgentEvent,
    AssistantMessage,
    CompactionEvent,
    ErrorEvent,
    ModUI,
    NoticeEvent,
    PermissionRequest,
    PermissionResolved,
    ScheduleUpdated,
    TextDelta,
    ThinkingDelta,
    TodoUpdated,
    ToolCallFinished,
    ToolCallStarted,
    TurnFinished,
    TurnStarted,
    Usage,
)
from ..messages import (
    ContentBlock,
    ImageBlock,
    Message,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from ..models.base import (
    Provider,
    ProviderDone,
    ProviderReasoning,
    ProviderTextDelta,
    ProviderToolUse,
)
from ..models.diagnostics import diagnose_error
from ..security.gate import (
    Decision,
    PendingPermission,
    PermissionGate,
    normalize_decision,
)
from ..sources import SourceRegistry
from ..tools.base import (
    Safety,
    Tool,
    ToolContext,
    ToolError,
    ToolRegistry,
    spill_tool_output,
    truncate_output,
)
from ..tools.search_tools import SearchToolsTool
from .context import compact_history, estimate_tokens, prune_stale_tool_results
from .effort import resolve_auto_effort
from .loop_guard import LoopGuard

# 瞬态错误判定在 core/provider_errors.py（context.py 压缩重试也要用，且不能
# 反向导入 agent）——这里 re-export 维持 `from .agent import is_transient_error`
# 的既有导入面（roundtable、测试）。
from .provider_errors import is_transient_error

MAX_TOOL_PREVIEW = 500

# turn 内模型调用失败自动重试：只针对瞬态错误，且仅在还没吐出任何内容时
# （否则重放会导致文本重复，只能如实报错）。对标 Claude Code / Codex 的
# 自动重试行为。
MAX_STREAM_RETRIES = 3
RETRY_BASE_DELAY_S = 1.5


# 上游因为「提示词超出上下文窗口」而拒绝时的特征串。这类错误重试无用，
# 但用户看到的往往是一句英文 400，不知道该做什么——所以补一句可操作的中文提示。
CONTEXT_OVERFLOW_MARKERS = (
    "context length", "context_length", "maximum context", "max context",
    "too many tokens", "reduce the length", "prompt is too long",
    "exceed context", "上下文长度", "上下文超", "超过最大长度", "token 数量超过",
)


def is_context_overflow(e: Exception) -> bool:
    msg = str(e).lower()
    return any(marker in msg for marker in CONTEXT_OVERFLOW_MARKERS)


class Agent:
    def __init__(
        self,
        *,
        provider: Provider,
        registry: ToolRegistry,
        gate: PermissionGate,
        working_dir: Path | None,
        max_iterations: int = 0,
        context_limit_tokens: int = 1_000_000,
        compaction_keep_recent: int = 8,
        compaction_trigger: float = 0.9,
        compaction_auto: bool = True,
        hooks=None,
        mods=None,
        mods_claude=None,
        restrict_to_workdir: bool = False,
        session_id: str = "",
        job_containment: bool = True,
        sandbox_level: str = "job",
        use_ripgrep: bool = True,
        permission_timeout_s: float = 0.0,
        # 计划锚点自检间隔（步=一次带工具调用的迭代）：>0 时每隔 N 步把 todo
        # 清单进度注入一次，提醒模型对照用户最初的目标自查漂移（0 = 关）。
        # 语义级目标漂移没有便宜的机械判据，用「定期拍计划」代替在线检测——
        # 不加独立的复述调用，省一次模型往返。
        drift_check_steps: int = 6,
        # 接力执行轮（接力模式设计 §4 第一条）：主副屏 worker 开轮时置位，
        # 工具上下文据此拒绝可派生自主执行的参数（shell 的 background=true）
        relay_execution: bool = False,
        # 轮内备用模型构造器（流式失败耗尽重试时自动切换同一轮续跑）
        fallback_provider_factory: Callable[[], Provider | None] | None = None,
        # 单个工具执行的兜底超时（秒，0 = 不额外设限）：防止外部 MCP/自定义工具永久挂起
        tool_timeout_s: float = 180.0,
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.gate = gate
        self.working_dir = working_dir
        self.max_iterations = max_iterations
        self.context_limit_tokens = context_limit_tokens
        self.compaction_keep_recent = compaction_keep_recent
        # 占用达到上限的这个比例就触发压缩（0.9 = 留 10% 余量）：顶满才压缩
        # 容易半路撞上上游 400，见 run_turn 开头的两处检查
        self.compaction_trigger = min(0.98, max(0.5, float(compaction_trigger)))
        # 自动压缩总开关（默认开）：关闭后循环里两处自动检查全部跳过，只保留
        # 手动 /compact（backend 直接调 compact_history，不受此开关约束）
        self.compaction_auto = bool(compaction_auto)
        self.hooks = hooks  # core.hooks.HookRunner | None：工具调用前后用户钩子
        # core.mods.ModManager | None：Mods 扩展（实验性）。挂基础 Agent、
        # 会话 Agent 与团队成员 Agent——子代理/无人值守/渠道派生的构造点不传，
        # 天然不挂（ mods 的 JS handler 全在权限门之后，且对门只能收紧；见
        # core/mods.py）
        self.mods = mods
        # core.mods_claude.ClaudeModManager | None：Claude Code 兼容模式。
        # 与 self.mods 二选一（由 backend 按配置决定传哪个）；两个都非 None
        # 时以 mods_claude 为准、mods 分支被跳过。见 core/mods_claude.py
        self.mods_claude = mods_claude
        self.restrict_to_workdir = restrict_to_workdir
        self.relay_execution = bool(relay_execution)
        # 命令执行沙箱化一期：run_command 子进程纳入 Job Object 进程遏制
        # （security/sandbox_win.py，仅 Windows，失败自动降级）。默认开。
        self.job_containment = job_containment
        # 沙箱化二期："restricted" = 受限令牌 + Job Object 叠加（详见
        # ShellConfig.sandbox_level），任一步失败自动降回 job-only。
        self.sandbox_level = sandbox_level
        # 内容搜索（grep）可选加速：检测到本机 rg 且模式为纯 ASCII 时用
        # ripgrep 扫描，不可用/失败自动回退内置实现。默认开。
        self.use_ripgrep = use_ripgrep
        # 会话 id：透传给钩子命令的 stdin JSON（多会话场景钩子可区分来源）
        self.session_id = session_id
        # 确认卡等待上限（秒）：0 = 一直等（旧行为）。超过上限按拒绝继续本轮，
        # 避免用户离开后会话永久卡在「等待确认」。渠道/无头门有自己的超时。
        self.permission_timeout_s = max(0.0, float(permission_timeout_s or 0.0))
        # 计划锚点自检间隔（步）：0 = 关。见构造参数注释。
        self.drift_check_steps = max(0, int(drift_check_steps))
        self.fallback_provider_factory = fallback_provider_factory
        self.tool_timeout_s = max(0.0, float(tool_timeout_s or 0.0))
        self.history: list[Message] = []
        self._unlocked_tools: set[str] = set()
        self._search_tool: SearchToolsTool | None = None
        self._search_tool_reg: ToolRegistry | None = None
        self._pending: dict[str, PendingPermission] = {}
        # 「引导」收件箱：一轮运行中用户补的话，不排队等下一轮，而是在下一次
        # 模型调用前插入当前历史（对标 ZCode / Codex 的 steer）。只在
        # _turn_active 时接收；轮末残留由下一次 run_turn 开头补投，不丢。
        self._steer_inbox: list[Message] = []
        self._turn_active = False
        # 一轮内的重复调用检测与工具熔断（每次 run_turn 开头 reset）：
        # 拦「同参数 + 同结果」的原样重试，以及同一工具反复撞同一句错误。
        self.loop_guard = LoopGuard()
        self.total_in_tokens = 0
        self.total_out_tokens = 0
        # 累计命中提示词缓存的 token（分母用 total_in_tokens：provider 已把
        # input_tokens 归一为含缓存部分的完整提示词）。用于界面「平均缓存命中率」。
        self.total_cached_tokens = 0
        # 最近一次模型调用上报的真实输入 token（即那一次请求的整体提示词长度）。
        # 估算再准也有偏差（各家中转的 tokenizer 不同），用它给估算值兜一个下限，
        # 保证界面显示的占用与自动压缩的判断都不会比真实情况乐观。
        self.last_prompt_tokens = 0
        # 全量 token 估算的指纹缓存（见 used_context_tokens）
        self._ctx_cache_fp: tuple | None = None
        self._ctx_cache = 0
        # 轮摘要统计（TurnFinished 带出）：工具次数/总耗时、模型重试次数。
        # 逐轮重置由 _turn_events 开头负责。
        self._turn_tools_used = 0
        self._turn_tools_total_ms = 0
        self._turn_model_retries = 0
        self._turn_masked_results = 0
        self._turn_tool_spills = 0
        self._turn_overflow_recoveries = 0
        self._turn_fallback_switches = 0
        self._turn_cache_hits = 0
        self._turn_cache_calls = 0
        self._cache_invalidations: list[str] = []
        self._turn_trace_steps: list[dict] = []
        # 供应商健康上报钩子（ServerBackend 注入）：
        # on_provider_ok(name, latency_ms) / on_provider_error(name, ErrorDiagnosis)
        # Agent 不关心存不存在，None 时直接跳过。
        self.on_provider_ok = None
        self.on_provider_error = None
        # 流式中已合并、尚未并入历史的正文增量（text_parts 的同一个列表引用，
        # 零拷贝）。正常并入历史后置 None；被取消时由 run_turn 的 finally
        # 兜底落库（见 _persist_partial_stream_text）
        self._stream_text_parts: list[str] | None = None
        # _turn_events 内部把 provider 故障吞成 ErrorEvent 后正常收尾，异常到
        # 不了 run_turn 的 except——这里留标记让兜底标注选「未完成」而非「已停止」
        self._turn_error_interrupted = False
        # 上一轮是否以引擎级错误收尾（Provider 异常被吞成 ErrorEvent /
        # TurnFinished stop_reason=error）。运行中心与子代理据此把本轮判为
        # 失败，而不是因为外层协程正常返回就当成 completed。
        self.last_turn_failed = False

    # ---- 状态管理 ----

    def used_context_tokens(self) -> int:
        """当前上下文占用（估算与真实上报取大者，见 last_prompt_tokens）。

        估算带指纹缓存：历史是「只追加 / 整体替换」的结构，(列表 id, 长度,
        末条 id) 不变就复用上次的全量估算——此前每次调用都把整段历史 join
        成大字符串再逐字符正则，长会话每轮的压缩复查与界面明细要白算好几遍。
        set_system 原地替换 system 消息不改这三样，单独置脏。
        """
        fp = (
            id(self.history),
            len(self.history),
            id(self.history[-1]) if self.history else 0,
        )
        if self._ctx_cache_fp != fp:
            self._ctx_cache = estimate_tokens(self.history)
            self._ctx_cache_fp = fp
        return max(self._ctx_cache, self.last_prompt_tokens)

    def set_system(self, text: str) -> None:
        if self.history and self.history[0].role == "system":
            if self.history[0].text == text:
                return
            self._ctx_cache_fp = None
            if len(self.history) > 1:
                self.note_cache_invalidation("system_changed")
            self.history[0] = Message.system(text)
        else:
            self._ctx_cache_fp = None
            self.history.insert(0, Message.system(text))

    def load_history(self, messages: list[Message]) -> None:
        self.history = list(messages)
        self.last_prompt_tokens = 0
        self._ctx_cache_fp = None

    def note_cache_invalidation(self, reason: str) -> None:
        """记录导致前缀缓存可能失效的原因，供轮末观测归因。"""
        reasons = getattr(self, "_cache_invalidations", None)
        if isinstance(reasons, list) and reason and reason not in reasons:
            reasons.append(reason)

    def _ensure_search_tool(self) -> SearchToolsTool:
        if self._search_tool is None or self._search_tool_reg is not self.registry:
            self._search_tool = SearchToolsTool(self.registry, self._unlocked_tools)
            self._search_tool_reg = self.registry
        return self._search_tool

    def _active_tool_schemas(self) -> list[dict]:
        """存在延迟工具时仅暴露核心工具 + 已激活工具 + search_tools；无延迟工具则零开销原样返回。"""
        if not self.registry.has_deferred():
            return self.registry.schemas()
        schemas = self.registry.schemas(unlocked=self._unlocked_tools)
        if self.registry.get("search_tools") is None:
            schemas.append(self._ensure_search_tool().to_schema())
        return schemas

    def _resolve_tool(self, name: str) -> Tool | None:
        tool = self.registry.get(name)
        if tool is not None:
            if getattr(tool, "defer_loading", False):
                self._unlocked_tools.add(name)
            return tool
        if name == "search_tools" and self.registry.has_deferred():
            return self._ensure_search_tool()
        return None

    def respond_permission(self, request_id: str, decision: str) -> bool:
        """前端对 PermissionRequest 的回复。返回是否成功投递。

        decision 先过白名单再投递：认不出来的值按拒绍处理。不能直接透传——
        主循环只显式处理 ALLOW_ALWAYS 与 DENY，其余一律落到执行工具，
        也就是说透传等于「乱码 = 放行」。
        """
        pending = self._pending.get(request_id)
        if pending is None:
            return False
        pending.resolve(normalize_decision(decision))
        return True

    # ---- 主循环 ----

    def repair_dangling_tool_uses(self) -> list[str]:
        """给「有 tool_use 无 tool_result」的历史补一条中断说明，返回补过的 id。

        取消/异常会把工具循环截断在中间：assistant 消息里的 tool_use 已经进了
        历史，配对的 tool_result 没来得及追加。Anthropic 协议要求每个 tool_use
        都有对应 tool_result（缺一个下一次调用直接 400；OpenAI 兼容层宽松些，
        但语义同样不清）。轮首调用一次让历史自洽：被中断的调用按 is_error 结果
        补上，模型据此知道那次没跑完（安全审查 M12）。
        """
        fixed: list[str] = []
        out: list[Message] = []
        i = 0
        total = len(self.history)
        while i < total:
            msg = self.history[i]
            out.append(msg)
            uses = msg.tool_uses if msg.role == "assistant" else []
            if not uses:
                i += 1
                continue
            # 紧跟其后的 tool 消息（已补过的也在内）：收集已有的结果 id
            j = i + 1
            got: set[str] = set()
            while j < total and self.history[j].role == "tool":
                for blk in self.history[j].content:
                    tid = getattr(blk, "tool_use_id", "")
                    if tid:
                        got.add(tid)
                out.append(self.history[j])
                j += 1
            for tu in uses:
                if tu.id not in got:
                    out.append(Message.tool_result(
                        tu.id,
                        "interrupted: this tool call did not finish "
                        "(turn cancelled or crashed before it returned).",
                        is_error=True,
                    ))
                    fixed.append(tu.id)
            i = j
        if fixed:
            self.history = out
        return fixed

    def clear_pending(self) -> None:
        """清掉所有未决的权限请求（轮次结束/被取消时调用）。

        取消后弹窗可能还留在屏上，但那一轮已经结束了：残留的 request_id 再被
        respond_permission 投递会「成功」，前端以为决策生效（安全审查 M12）。
        """
        self._pending.clear()

    def steer(self, text: str, images: list[ImageBlock] | None = None) -> bool:
        """把运行中补的话放进当前轮的收件箱；不在运行中返回 False（调用方走排队）。"""
        text = (text or "").strip()
        if not text or not self._turn_active:
            return False
        self._steer_inbox.append(Message.user(text, images=images))
        return True

    def take_steer(self) -> list[Message]:
        """取走收件箱里的引导消息（顺序即到达顺序）。"""
        out = self._steer_inbox
        self._steer_inbox = []
        return out

    def has_steer(self) -> bool:
        return bool(self._steer_inbox)

    async def run_turn(
        self, user_text: str, images: list[ImageBlock] | None = None,
        append_user: bool = True,
    ) -> AsyncIterator[AgentEvent]:
        """一轮对话：追加用户消息 → 跑主循环 → 收尾清未决权限。

        主体在 _turn_events 里，这里只做「包一层」：把轮次前后的收尾放 finally，
        无论正常结束、异常还是被取消（含生成器在 yield 处被关闭）都会走到。
        """
        # 历史自洽：上一轮被取消时可能留下「有 tool_use 无 tool_result」的断口。
        # 必须在追加新用户消息之前补（Anthropic 协议要求 tool_result 紧跟对应的
        # assistant tool_use，顺序反了同样 400）——安全审查 M12
        self.repair_dangling_tool_uses()
        # append_user=False：重新生成——用户消息已在历史末尾，直接重跑这一轮
        if append_user:
            self.history.append(Message.user(user_text, images=images))
        # 上一轮末尾才到、没赶上模型调用的引导消息：补在这轮用户消息之后，
        # 保证不丢（前端已经显示过气泡，这里只补上下文）。
        for msg in self.take_steer():
            self.history.append(msg)
        # 中断标注：用户停止（CancelledError/生成器被关闭）与故障中断（其他
        # 异常）语义不同——兜底落库的尾部标注要区分开，别把故障轮也写成
        # 用户主动「已停止」
        interrupt_note = "…（已停止）"
        self._turn_active = True
        try:
            async for ev in self._turn_events():
                yield ev
        except GeneratorExit:
            raise
        except Exception:
            interrupt_note = "…（未完成）"
            raise
        finally:
            # 流式中途被取消（CancelledError 穿透，或生成器在 yield 处被关闭）
            # 时，用户已经看到的部分正文还没并入历史——先兜底落库（同步操作，
            # GeneratorExit 路径下 finally 里不允许 await），否则重启后这轮
            # 「无声消失」；正常结束/已并入历史时这里是 no-op。
            note = interrupt_note
            if self._turn_error_interrupted:
                # _turn_events 吞掉的故障（转 ErrorEvent 后正常收尾）到不了上面
                # 的 except——按错误标记选「未完成」，用完即清
                note = "…（未完成）"
                self._turn_error_interrupted = False
            self._persist_partial_stream_text(note)
            # 轮次结束（正常/取消/异常）后未决权限不再有意义：清掉，避免
            # 「取消后残留可再成功投递决策」（安全审查 M12）
            self.clear_pending()
            # 收件箱关闭：此后 steer() 一律拒绝，调用方回落到排队路径。
            # 收件箱里残留的消息保留，下一次 run_turn 开头补投。
            self._turn_active = False

    def _persist_partial_stream_text(self, note: str = "…（已停止）") -> None:
        """把流式中途被打断的已合并正文兜底并入历史（取消收尾）。

        取消可能落在两处：CancelledError 从生成器内部的 await 点穿透（直接
        走到 run_turn 的 finally），或消费者放弃迭代后生成器被 aclose——
        GeneratorExit 在 yield 处抛出（同样经过 run_turn 的 finally，且那里
        不允许 await）。两条路都只能做同步操作，所以流式期间把 text_parts
        的引用登记在 self._stream_text_parts 上（零拷贝），这里统一收割。

        尾部追加 note（用户停止「已停止」/ 故障中断「未完成」，由 run_turn
        按 except 分流传入）让用户与下一轮的模型都知道这段话被截断；不带
        thinking 块——部分思考没有有效签名，原样回传上游可能 400，且用户
        看到并期待保留的是正文。已正常并入历史时登记为 None，no-op。
        """
        parts = self._stream_text_parts
        self._stream_text_parts = None
        if not parts:
            return
        text = "".join(parts)
        if not text.strip():
            return
        self.history.append(
            Message.assistant([TextBlock(text=text + "\n\n" + note)])
        )

    async def _turn_events(self) -> AsyncIterator[AgentEvent]:
        ctx = ToolContext(
            working_dir=self.working_dir,
            supports_vision=getattr(self.provider, "supports_vision", True),
            restrict_to_workdir=self.restrict_to_workdir,
            session_id=self.session_id,
            job_containment=self.job_containment,
            sandbox_level=self.sandbox_level,
            use_ripgrep=self.use_ripgrep,
            relay_execution=self.relay_execution,
        )
        # 引用溯源：本轮 web_fetch / web_search 读到的网页登记成编号，最终回答
        # 带上整张表（sources）落库与回传前端。轮内编号，下一轮从 1 重新开始。
        ctx.sources = SourceRegistry()
        # 防打转状态按轮重置：上一轮的重试/熔断不该影响新任务（用户新消息
        # 可能正是要求换个思路做同一件事）
        self.loop_guard.reset()
        # 轮摘要统计一并清零：Agent 跨轮复用（backend runtime 常驻）时不清零
        # 会把上一轮的次数/耗时累计进 TurnFinished，「本轮已自动重试 N 次仍
        # 失败」也会把上一轮的重试算进来误导用户。轮内累加语义不变。
        self._turn_tools_used = 0
        self._turn_tools_total_ms = 0
        self._turn_model_retries = 0
        self._turn_masked_results = 0
        self._turn_tool_spills = 0
        self._turn_overflow_recoveries = 0
        self._turn_fallback_switches = 0
        self._turn_cache_hits = 0
        self._turn_cache_calls = 0
        self._cache_invalidations = []
        self._turn_trace_steps = []
        iterations = 0
        stop_reason = "max_iterations"  # 正常结束时在 break 前改为 end_turn

        # ModUI（Mods 扩展的声明式展示片段）每轮上限：超出丢弃并发一次 Notice。
        # 计数在 Agent 循环（run_turn 局部），ModManager 不计数（plan-mods §3）。
        mod_ui_budget = 50
        mod_ui_overflow = {"warned": False}

        def _take_mod_ui(widgets: list[dict]) -> list[AgentEvent]:
            nonlocal mod_ui_budget
            out: list[AgentEvent] = []
            if not widgets:
                return out
            if mod_ui_budget <= 0:
                if not mod_ui_overflow["warned"]:
                    mod_ui_overflow["warned"] = True
                    out.append(NoticeEvent(message="Mods 片段已达本轮上限（50 条），其余已省略"))
                return out
            take = widgets[:mod_ui_budget]
            mod_ui_budget -= len(take)
            if len(take) < len(widgets) and not mod_ui_overflow["warned"]:
                mod_ui_overflow["warned"] = True
                out.append(NoticeEvent(message="Mods 片段已达本轮上限（50 条），其余已省略"))
            out.extend(
                ModUI(
                    mod_id=str(w.get("mod_id", "")),
                    session_id=self.session_id,
                    slot=str(w.get("slot", "stream")),
                    widget={k: v for k, v in w.items() if k not in ("mod_id",)},
                )
                for w in take
            )
            return out

        def _claude_ui_events(entries: list[dict]) -> list[AgentEvent]:
            """把 on_event 返回的 ui 条目转成 ModUI 事件（共用同一轮上限）。"""
            nonlocal mod_ui_budget
            out: list[AgentEvent] = []
            for entry in entries or []:
                ui = entry.get("ui")
                if not ui:
                    continue
                if mod_ui_budget <= 0:
                    if not mod_ui_overflow["warned"]:
                        mod_ui_overflow["warned"] = True
                        out.append(NoticeEvent(message="Mods 片段已达本轮上限（50 条），其余已省略"))
                    return out
                mod_ui_budget -= 1
                out.append(ModUI(
                    mod_id=str(entry.get("mod_id", "")),
                    session_id=self.session_id,
                    slot=str(ui.get("slot", "stream")),
                    payload={"slot": ui.get("slot", "stream"), "tree": ui.get("tree")},
                ))
            return out

        def _mod_deny_parts(tu: ToolUseBlock, note: str) -> tuple[Message, AgentEvent, AgentEvent]:
            """Mod 否决/拦截的工具调用按「用户拒绝」同一形态落历史与事件流
            （与 514-528 的 deny 分支同构）：deny tool_result 进历史 + 工具卡
            Started/Finished（is_error），模型知道这次调用被挡了、为何被挡。"""
            return (
                Message.tool_result(tu.id, note, is_error=True),
                ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input),
                ToolCallFinished(
                    tool_call_id=tu.id, name=tu.name,
                    preview=truncate_output(note, MAX_TOOL_PREVIEW),
                    is_error=True, duration_ms=0,
                ),
            )

        def _mod_notices(errors: list[str]) -> list[NoticeEvent]:
            """Mod 超时类错误要即时可见（结果已丢弃）；解析类错误进设置页记录即可。"""
            return [
                NoticeEvent(message=f"[mods] {e}") for e in errors if "超时" in e
            ]

        # 本轮墙钟耗时：轮末盖在最后一条助手消息上（前端刷新后仍能显示「用时 X」）。
        # 用 monotonic 而非 time.time：系统时间被 NTP 校准/手动调整时不受影响。
        turn_t0 = time.monotonic()

        finished_by_error = False
        self.last_turn_failed = False

        async def _shrink_context(
            keep_recent: int, *, force_compact: bool = False,
        ) -> tuple[int, CompactionEvent | None]:
            """先零成本折叠旧工具输出（Observation Masking），仍超限再调用有损压缩。"""
            masked = prune_stale_tool_results(
                self,
                keep_recent=max(4, keep_recent),
                min_result_chars=400 if force_compact else 1_200,
            )
            if masked > 0:
                self._turn_masked_results += masked
            comp_ev: CompactionEvent | None = None
            limit = self.context_limit_tokens * self.compaction_trigger
            if force_compact or self.used_context_tokens() > limit:
                comp_ev = await compact_history(self, keep_recent=keep_recent)
            return masked, comp_ev

        # 0. 上下文压缩：占用达到「上限 × 触发比例」时，先折叠旧工具结果、再按需摘要替换旧历史
        #    （默认 0.9：留出余量，避免顶满上限时才压缩、半路撞上游 400）
        #    compaction_auto=False（设置里关掉自动压缩）时整段跳过
        compaction_stuck = not self.compaction_auto
        if self.compaction_auto and \
                self.used_context_tokens() > self.context_limit_tokens * self.compaction_trigger:
            masked, ev = await _shrink_context(keep_recent=self.compaction_keep_recent)
            if ev is not None:
                yield ev
            elif masked == 0 and (
                self.used_context_tokens() > self.context_limit_tokens * self.compaction_trigger
            ):
                compaction_stuck = True

        # max_iterations <= 0 = 不限制（默认）：一直迭代到模型自己收尾；
        # 配了正值时仍用 range，跑满后的 max_iterations 停止原因与提示不变
        iteration_seq = (itertools.count(1) if self.max_iterations <= 0
                         else range(1, self.max_iterations + 1))
        for iteration in iteration_seq:
            iterations = iteration
            yield TurnStarted(iteration=iteration)
            # 引导：上一轮工具调用结束后、本轮模型调用前，把用户在这期间补的话
            # 插进历史。放在 TurnStarted 之后，前端能把它归到当前轮。
            for steer_msg in self.take_steer():
                self.history.append(steer_msg)
            # 3a5. Mod 迭代开始（迭代级，非回合级：一次提交会触发多次）——仅 ui
            if self.mods is not None and self.mods_claude is None:
                it_verdict = await self.mods.on_iteration_start(self.session_id, iteration)
                for ev in _mod_notices(it_verdict.get("errors") or []):
                    yield ev
                for ev in _take_mod_ui(it_verdict.get("ui") or []):
                    yield ev
            elif self.mods_claude is not None:
                it_entries = await self.mods_claude.on_event(
                    "iteration.start",
                    {"iteration": int(iteration),
                     "contextTokens": self.used_context_tokens()},
                    self.session_id,
                )
                for entry in it_entries:
                    if entry.get("error"):
                        yield NoticeEvent(
                            message=f"[mods] {entry['mod_id']}: {entry['error']}"
                        )
                for ev in _claude_ui_events(it_entries):
                    yield ev

            # turn 内压缩复查：单轮内工具结果可膨胀数十 k token，只在开头
            # 查一次会半路爆窗（上游 400 拒绝，前面迭代烧掉的费用全部作废）。
            # 每次模型调用前复查一次；帮不上忙时置位，避免白算 O(n) 估算。
            if iteration > 1 and not compaction_stuck \
                    and self.used_context_tokens() > self.context_limit_tokens * self.compaction_trigger:
                masked, ev = await _shrink_context(keep_recent=self.compaction_keep_recent)
                if ev is not None:
                    yield ev
                elif masked == 0 and (
                    self.used_context_tokens() > self.context_limit_tokens * self.compaction_trigger
                ):
                    compaction_stuck = True

            # 1. 流式调用模型：瞬态错误自动重试 + 上下文溢出自动压缩自愈 + 备用模型轮内兜底
            blocks: list[ContentBlock] = []
            text_parts: list[str] = []
            reasoning_parts: list[str] = []
            reasoning_sig = ""
            # 本次模型调用的推理起止时刻（首个/最后一个 thinking 增量）
            think_t0: float | None = None
            think_t1: float | None = None
            transient_attempts = 0
            overflow_recovered = False
            used_fallback = False
            while True:
                blocks, text_parts, reasoning_parts, reasoning_sig = [], [], [], ""
                think_t0 = think_t1 = None
                # 登记引用（不是拷贝）：流式期间 text_parts 里的增量即收尾
                # 兜底要收割的内容，取消时 _persist_partial_stream_text 靠它落库
                self._stream_text_parts = text_parts
                try:
                    # 自动档：每次调用前按当前上下文实时估档（简单任务降、调试设计升），
                    # 其余档位不覆盖、沿用用户所选（见 core/effort.py）
                    async for pe in self.provider.stream(
                        self.history, self._active_tool_schemas(),
                        effort=resolve_auto_effort(self.provider, self.history),
                    ):
                        if isinstance(pe, ProviderTextDelta):
                            text_parts.append(pe.text)
                            yield TextDelta(text=pe.text)
                        elif isinstance(pe, ProviderReasoning):
                            if pe.text:
                                # 只统计真正有内容的增量：签名块的空文本增量不算思考时间
                                now = time.monotonic()
                                if think_t0 is None:
                                    think_t0 = now
                                think_t1 = now
                                reasoning_parts.append(pe.text)
                                yield ThinkingDelta(text=pe.text)
                            if pe.signature:
                                reasoning_sig = pe.signature
                        elif isinstance(pe, ProviderToolUse):
                            blocks.append(ToolUseBlock(id=pe.id, name=pe.name, input=pe.input))
                        elif isinstance(pe, ProviderDone):
                            self._turn_cache_calls += 1
                            if pe.cached_tokens:
                                self._turn_cache_hits += 1
                            if pe.input_tokens or pe.output_tokens:
                                self.total_in_tokens += pe.input_tokens
                                self.total_out_tokens += pe.output_tokens
                                if pe.cached_tokens:
                                    self.total_cached_tokens += pe.cached_tokens
                                if pe.input_tokens:
                                    self.last_prompt_tokens = pe.input_tokens
                                yield Usage(
                                    input_tokens=pe.input_tokens, output_tokens=pe.output_tokens
                                )
                    if self.on_provider_ok is not None:
                        try:
                            self.on_provider_ok(getattr(self.provider, "name", ""))
                        except Exception:  # noqa: BLE001 - 健康上报不拖垮主流程
                            pass
                    break  # 本轮调用正常完成
                except Exception as e:  # noqa: BLE001
                    got_content = bool(text_parts or reasoning_parts or blocks)
                    # 1a. 被动上下文溢出自愈：尚未吐出内容时，先折叠旧工具结果并紧急压缩一次再重试
                    if not got_content and is_context_overflow(e) and not overflow_recovered:
                        masked, comp_ev = await _shrink_context(
                            keep_recent=min(4, self.compaction_keep_recent),
                            force_compact=True,
                        )
                        if masked > 0 or comp_ev is not None:
                            overflow_recovered = True
                            self._turn_overflow_recoveries += 1
                            yield NoticeEvent(
                                message="检测到上下文超出模型窗口，已自动压缩早期历史并重试本步…"
                            )
                            if comp_ev is not None:
                                yield comp_ev
                            continue
                    # 1b. 瞬态错误有限退避重试（尚未吐出内容前才安全重放）
                    if not got_content and not is_context_overflow(e) \
                            and is_transient_error(e) and transient_attempts < MAX_STREAM_RETRIES:
                        transient_attempts += 1
                        delay = min(RETRY_BASE_DELAY_S * (2 ** (transient_attempts - 1)), 10.0)
                        self._turn_model_retries += 1
                        yield NoticeEvent(
                            message=(
                                f"模型调用失败（{str(e)[:160]}），"
                                f"{delay:.0f} 秒后自动重试"
                                f"（第 {transient_attempts}/{MAX_STREAM_RETRIES} 次）…"
                            )
                        )
                        await asyncio.sleep(delay)
                        continue
                    # 1c. 轮内自动切备用模型：重试耗尽或非溢出错误且尚未吐出内容时无缝切过去续跑
                    if not got_content and not is_context_overflow(e) \
                            and not used_fallback and self.fallback_provider_factory is not None:
                        diag = diagnose_error(e)
                        if diag.category in (
                            "rate_limit", "server", "network", "auth", "balance", "model_missing",
                        ):
                            fb = None
                            try:
                                fb = self.fallback_provider_factory()
                            except Exception:  # noqa: BLE001
                                fb = None
                            if fb is not None and fb is not self.provider:
                                self.provider = fb
                                self.last_prompt_tokens = 0
                                used_fallback = True
                                transient_attempts = 0
                                self._turn_fallback_switches += 1
                                self.note_cache_invalidation("fallback_provider")
                                yield NoticeEvent(
                                    message=(
                                        f"主模型暂不可用（{diag.title}），本轮已临时切换至备用模型 "
                                        f"{getattr(fb, 'name', '')}/{getattr(fb, 'model', '')} 继续执行…"
                                    )
                                )
                                continue
                    finished_by_error = True
                    # 故障中断：run_turn 的 finally 据此把兜底标注选成「未完成」
                    self._turn_error_interrupted = True
                    if is_context_overflow(e):
                        yield ErrorEvent(
                            message=(
                                f"{e}\n\n当前模型的上下文已满。可以在输入框执行 /compact "
                                "压缩历史，或在设置 · 模型服务里把该服务的「上下文上限」"
                                "调成模型真实的窗口大小。"
                            ),
                            category="context_overflow",
                            diag_title="对话长度超过模型上下文窗口",
                            diag_advice=(
                                "在输入框执行 /compact 压缩历史；或在 设置 · 模型服务 里"
                                "核对该服务的「上下文上限」是否与模型真实窗口一致。"
                            ),
                        )
                    else:
                        diag = diagnose_error(e)
                        # 供应商健康上报：错误分类进运行中心的健康灯
                        if self.on_provider_error is not None:
                            try:
                                self.on_provider_error(
                                    getattr(self.provider, "name", ""), diag)
                            except Exception:  # noqa: BLE001 - 健康上报不拖垮主流程
                                pass
                        # 「是否已重试」要明说：重试过的失败与第一次就失败，
                        # 用户要判断的问题不同（偶发 vs 配置错）
                        retry_line = (
                            f"本轮已自动重试 {self._turn_model_retries} 次仍失败。\n"
                            if self._turn_model_retries > 0 else ""
                        )
                        advice_block = (
                            f"\n\n【诊断】{diag.title}\n{retry_line}{diag.advice}"
                        )
                        yield ErrorEvent(
                            message=str(e) + advice_block,
                            category=diag.category,
                            diag_title=diag.title,
                            diag_advice=diag.advice,
                        )
                    break

            if finished_by_error:
                break

            # 2. 助手消息并入历史（推理块 → 文本块 → 工具调用）
            if text_parts:
                blocks.insert(0, TextBlock(text="".join(text_parts)))
            if reasoning_parts:
                think_ms = 0
                if think_t0 is not None and think_t1 is not None:
                    think_ms = int((think_t1 - think_t0) * 1000)
                blocks.insert(0, ThinkingBlock(
                    text="".join(reasoning_parts), signature=reasoning_sig,
                    duration_ms=think_ms,
                ))
            assistant = Message.assistant(blocks)
            # 最终回答（无后续工具调用）盖本轮实测耗时，供历史恢复展示；
            # 中间迭代不盖（那是过程消息，不是用户等待的交付物）。
            is_final = not assistant.tool_uses
            if is_final:
                assistant.duration_ms = int((time.monotonic() - turn_t0) * 1000)
                # 来源随最终回答落库：模型正文里写没写 [来源 N] 都不影响这条
                # 客观记录——前端据此渲染可点开的来源 chip，历史恢复不丢。
                if ctx.sources is not None and len(ctx.sources):
                    assistant.sources = ctx.sources.to_list()
            self.history.append(assistant)
            # 正文已并入历史：清掉流式登记，取消兜底不再重复落库（含下面
            # yield 处被 GeneratorExit 打断的情况——消息在打断前已入库）
            self._stream_text_parts = None
            yield AssistantMessage(message=assistant.model_dump())

            if is_final:
                # 模型刚说要结束时，用户可能刚好补了一句：把引导消息插进历史
                # 再跑一轮，而不是让这条消息等下一次用户开口（否则它只会在
                # 下一次任意消息时才被补投，用户看不到回应）。
                pending_steer = self.take_steer()
                if pending_steer:
                    self.history.extend(pending_steer)
                    continue
                stop_reason = "end_turn"
                break

            # 3. 处理工具调用：连续只读工具并发执行（模型一轮常发多个独立读调用，
            #    串行白耗时间）；涉及确认/写入/执行/有顺序依赖的保持串行。
            #    事件仍按原顺序产出，前端观感不变。
            i = 0
            tool_uses = assistant.tool_uses
            # 截图 user 消息统一延后：先攒住（deferred_screenshots），等本条
            # assistant 消息的全部 tool_result 落齐后（while 循环结束后）再追加。
            # 产图工具（screenshot / read_image、MCP 图片内容）的截图若穿插在
            # tool_result 之间，会把 tool_result 与配对的 assistant(tool_use)
            # 隔开——Anthropic 的连续 tool_result 合并被含图 user 打断、OpenAI
            # 的 tool 消息前面不再是 assistant(tool_calls)，当轮下一次模型调用
            # 两家 API 都 400（协议死局；压缩边界还会把穿插 user 当安全起点，
            # 见 context._safe_recent_start）。事件线不受影响：ToolCallFinished
            # 的 images 仍按调用即时产出，事件与历史是两条线。
            deferred_screenshots: list[list[ImageBlock]] = []
            # 本迭代最后一条 tool_result 消息（计划锚点提醒附在它后面进上下文；
            # 不改事件流，前端观感不变——见 while 循环结束处的 3f）
            last_tool_result: Message | None = None
            while i < len(tool_uses):
                tu = tool_uses[i]
                tool = self._resolve_tool(tu.name)
                if tool is None:
                    self.history.append(
                        Message.tool_result(tu.id, "unknown tool: " + tu.name, is_error=True)
                    )
                    yield ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input)
                    yield ToolCallFinished(
                        tool_call_id=tu.id, name=tu.name, preview="unknown tool",
                        is_error=True, duration_ms=0,
                    )
                    i += 1
                    continue

                # 3a-guard. 重复调用 / 工具熔断：在权限门之前判定——已经确定
                # 没有新信息的调用不该再弹确认卡浪费用户一次点击。
                guard_block = self.loop_guard.before(tu.name, tu.input)
                if guard_block:
                    self.history.append(
                        Message.tool_result(tu.id, guard_block, is_error=True)
                    )
                    yield ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input)
                    yield ToolCallFinished(
                        tool_call_id=tu.id, name=tu.name,
                        preview="blocked by loop guard",
                        is_error=True, duration_ms=0,
                    )
                    i += 1
                    continue

                # 3a-claude. Claude Code 兼容模式：tool.check 决定 allow / ask /
                # deny + 可改写 input（"input" 字段出现即重写 tu.input，后续步骤
                # 全部使用改写后的参数；assistant 历史消息保持模型原始输出不变）。
                # 与下面 3a0 的旧 quickjs 模式互斥：self.mods 与 self.mods_claude
                # 由 backend 二选一传入，一般不会同时非 None。
                mod_force_allow = False
                mod_force_pending = False
                if self.mods_claude is not None:
                    check = await self.mods_claude.on_tool_check(
                        tu.name, tu.input, self.session_id,
                    )
                    for err in check.get("errors") or []:
                        yield NoticeEvent(message=f"[mods] {err}")
                    mdec = check.get("decision")
                    if mdec == "deny":
                        deny_msg, deny_started, deny_finished = _mod_deny_parts(
                            tu, check.get("reason") or "denied by mod",
                        )
                        self.history.append(deny_msg)
                        yield deny_started
                        yield deny_finished
                        i += 1
                        continue
                    if check.get("input") is not None:
                        new_input = check["input"]
                        tu = tu.model_copy(update={"input": new_input})
                        tool_uses[i] = tu
                        # 同步历史里的 assistant 消息：tool_use.input 必须与即将
                        # 落库的 tool_result 一致，否则下次模型调用看到「input=a
                        # 但 result 说的是 b」的协议不自洽。assistant 是本轮
                        # 刚 append 的消息对象，改它的 content 即改历史。
                        for blk in assistant.content:
                            if isinstance(blk, ToolUseBlock) and blk.id == tu.id:
                                blk.input = new_input
                                break
                    if mdec == "allow":
                        mod_force_allow = True
                    elif mdec == "ask":
                        mod_force_pending = True

                # 3a0. Mod 收紧声明（declarative.deny_tools）：authorize 之前的
                # 纯 Python 查询，命中即拒绝——比门更早的收紧，不创建 pending、
                # 不弹确认卡，与 514-528 的 deny 分支同构落历史与事件
                if self.mods is not None and self.mods_claude is None:
                    mod_deny_reason = self.mods.declarative_deny(tu.name, tu.input)
                    if mod_deny_reason:
                        deny_msg, deny_started, deny_finished = _mod_deny_parts(
                            tu, mod_deny_reason
                        )
                        self.history.append(deny_msg)
                        yield deny_started
                        yield deny_finished
                        i += 1
                        continue

                # 3a. 权限确认（READONLY 或白名单命中时 authorize 返回 None）。
                # Claude Code 兼容模式可能注入 force_allow / force_pending，
                # 分别跳过自动放行分支 / 强制落到 pending（见 gate.authorize）
                pending = await self.gate.authorize(
                    tool, tu.input,
                    force_allow=mod_force_allow,
                    force_pending=mod_force_pending,
                )
                # 审计 L04：把「这次 authorize 认为的递归删除落点」记进 ctx。工具
                # 执行前拿它复核——落点此刻是目录但不在集合里，就是批准之后才长
                # 出来的删除面（TOCTOU），工具拒绝、模型重试、重试重新确认。
                _delete_target = self.gate.delete_target(tool, tu.input)
                if pending is None and _delete_target is not None:
                    ctx.approved_deletes.add(str(_delete_target))
                if pending is not None:
                    self._pending[pending.request_id] = pending
                    # Mod 权限请求挂点（门后）：附加信息 / 否决（替用户提前拒绝，
                    # 收紧向）。否决必先摘 pending——与下方 finally 同款，不摘则
                    # 残留 request_id 可被 respond_permission 迟到投递「成功」
                    # （安全审查 M12），且不发 PermissionRequest（前端无卡可清）
                    perm_mod_verdict = (
                        await self.mods.on_permission_request(
                            tu.name, tu.input, pending.safety.value,
                            pending.detail, self.session_id,
                        )
                        if self.mods is not None and self.mods_claude is None else None
                    )
                    if perm_mod_verdict is not None:
                        for ev in _mod_notices(perm_mod_verdict.get("errors") or []):
                            yield ev
                        if perm_mod_verdict.get("denied"):
                            # 否决路径不下发 perm 槽位 ModUI：本请求不发
                            # PermissionRequest（前端无卡），perm 片段进了前端
                            # 暂存桶就无人消费，会残留到同会话下一张权限卡上
                            self._pending.pop(pending.request_id, None)
                            deny_msg, deny_started, deny_finished = _mod_deny_parts(
                                tu, perm_mod_verdict.get("deny_note") or "denied by mod"
                            )
                            self.history.append(deny_msg)
                            yield deny_started
                            yield deny_finished
                            i += 1
                            continue
                        for ev in _take_mod_ui(perm_mod_verdict.get("ui") or []):
                            yield ev
                    # 预告「总是允许」将写入的规则：与落库共用同一个对象，
                    # 确认弹窗显示的范围就是之后实际生效的范围。
                    # force_pending（Claude 兼容模式的 ask）时始终给空 kind：
                    # 不得提供「总是允许」，否则一次点选即永久绕过 Mod。
                    if mod_force_pending:
                        always_rule = None
                    else:
                        always_rule = pending.always_rule or self.gate.rule_for(
                            tool, tu.input, self.gate.working_dir,
                            narrow_exec_families=True,
                        )
                    yield PermissionRequest(
                        request_id=pending.request_id,
                        tool_name=tu.name,
                        input=tu.input,
                        safety=pending.safety.value,
                        detail=pending.detail,
                        diff=pending.diff,
                        note=pending.note,
                        rule_kind=always_rule.kind if always_rule else "",
                        rule_pattern=always_rule.pattern if always_rule else "",
                        origin=pending.origin,
                        scope=pending.scope,
                        reversible=pending.reversible,
                        revert_note=pending.revert_note,
                        mod_note=(perm_mod_verdict or {}).get("note", ""),
                    )
                    permission_timed_out = False
                    try:
                        if self.permission_timeout_s > 0:
                            try:
                                decision = await asyncio.wait_for(
                                    pending.wait(), self.permission_timeout_s
                                )
                            except TimeoutError:
                                # 用户离开/没看到卡：按拒绝继续本轮，而不是让
                                # 会话永久挂起。deny_note 让模型知道是超时、
                                # 该请用户回来，而不是「用户明确不同意」。
                                permission_timed_out = True
                                decision = Decision.DENY
                                pending.deny_note = (
                                    f"等待用户确认超时（{self.permission_timeout_s:.0f} 秒），"
                                    "已按拒绝处理。若确实需要执行，请先向用户说明要做什么，"
                                    "等用户在场后再重试。"
                                )
                        else:
                            decision = await pending.wait()
                    finally:
                        # 取消/异常也要摘掉：残留的 request_id 之后还能被
                        # respond_permission 投递成功，等于给一个已经结束的轮次
                        # 补决策（安全审查 M12：取消后残留可再「成功投递」）
                        self._pending.pop(pending.request_id, None)
                    yield PermissionResolved(request_id=pending.request_id, decision=decision)
                    if permission_timed_out:
                        yield NoticeEvent(message=(
                            f"确认等待超时（{self.permission_timeout_s:.0f} 秒），"
                            "已自动拒绝这次操作并继续。"
                        ))

                    if decision == Decision.ALLOW_ALWAYS and always_rule is not None:
                        # always_rule 为 None（force_pending 路径 / 无规则可提炼）
                        # 时前端不应显示「总是允许」，但旧客户端仍可能发出该决策：
                        # 静默降级为「本次允许」，不落规则——否则一次点选即绕过 Mod
                        await self.gate.persist_rule(always_rule)
                    if decision == Decision.DENY:
                        deny_text = pending.deny_note or "User denied this operation."
                        self.history.append(
                            Message.tool_result(tu.id, deny_text, is_error=True)
                        )
                        # 用户连续拒绝同一工具的调用也计入熔断：模型应当换
                        # 方案或停下来问，而不是一遍遍弹同一张卡
                        self.loop_guard.after(tu.name, tu.input, deny_text, True)
                        yield ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input)
                        yield ToolCallFinished(
                            tool_call_id=tu.id, name=tu.name, preview="denied by user",
                            is_error=True, duration_ms=0,
                        )
                        i += 1
                        continue

                    # 允许（本次/总是）：确认覆盖的正是「递归删除这个落点」，
                    # 执行期复核才放行（见上方 _delete_target 注释）
                    if _delete_target is not None:
                        ctx.approved_deletes.add(str(_delete_target))

                # 3b. pre 钩子：用户配置的工具调用前检查（退出码 2 / decision=block 阻止）
                if self.hooks is not None and self.hooks.has_pre:
                    block_reason = await self.hooks.run_pre(
                        tu.name, tu.input, session_id=self.session_id
                    )
                    if block_reason:
                        self.history.append(
                            Message.tool_result(
                                tu.id, "blocked by pre_tool_use hook: " + block_reason,
                                is_error=True,
                            )
                        )
                        yield ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input)
                        yield ToolCallFinished(
                            tool_call_id=tu.id, name=tu.name,
                            preview="blocked by hook: " + block_reason,
                            is_error=True, duration_ms=0,
                        )
                        i += 1
                        continue

                # 3b2. Mod 工具调用前（门后，hooks 已拦截则不达）：deny / note / ui。
                # 没有任何 modify 能力——tu.input 从这里往后的全部路径都不再有写点
                if self.mods is not None and self.mods_claude is None:
                    pre_verdict = await self.mods.on_tool_pre(
                        tu.name, tu.input, self.session_id, self.used_context_tokens()
                    )
                    for ev in _mod_notices(pre_verdict.get("errors") or []):
                        yield ev
                    for ev in _take_mod_ui(pre_verdict.get("ui") or []):
                        yield ev
                    if pre_verdict.get("deny"):
                        deny_msg, deny_started, deny_finished = _mod_deny_parts(
                            tu, pre_verdict["deny"]
                        )
                        self.history.append(deny_msg)
                        yield deny_started
                        yield deny_finished
                        i += 1
                        continue
                    if pre_verdict.get("note"):
                        yield NoticeEvent(message=pre_verdict["note"])

                # 并发窗口：从这里起收集连续的免确认只读工具一起跑。
                # Claude Code 兼容模式启用时禁用并发批：tool.check 可能对批内
                # 任一成员给出 ask/deny/rewrite，而批路径不调用 authorize——
                # 直接并发会让 ask 与 rewrite 被静默丢弃。退化串行、安全第一
                # （与旧 Mods 的 has_tool_pre 断批同款取舍）。
                batch_blocked_by_mods = (
                    self.mods_claude is not None and self.mods_claude.has_active()
                )
                if tool.safety == Safety.READONLY and not batch_blocked_by_mods:
                    batch: list[tuple[ToolUseBlock, Tool, dict]] = [(tu, tool, {})]
                    j = i + 1
                    while j < len(tool_uses):
                        tu2 = tool_uses[j]
                        t2 = self._resolve_tool(tu2.name)
                        if t2 is None or t2.safety != Safety.READONLY:
                            break
                        # 批内成员也要过门预检：名义 READONLY 但落点在引擎主目录
                        # 的工具（如 memory_write 写全局记忆）在权限门里有先于
                        # READONLY 短路的逐次确认守卫，只看 safety 分级收批会让
                        # 它零确认直达执行（安全审查：并发只读批绕门）。预检命中
                        # 即断批回退串行路径，走真正的 authorize；纯判定不触发
                        # 确认回调，串行路径不会重复弹窗。
                        if self.gate.needs_confirm(t2, tu2.input):
                            break
                        # 重复调用判定：命中即断批，回退串行路径由 3a-guard 拦下
                        if self.loop_guard.before(t2.name, tu2.input):
                            break
                        # pre 钩子存在时不并发（每个调用都可能被阻断，语义复杂化）
                        if self.hooks is not None and self.hooks.has_pre:
                            break
                        # Mods 挂点存在时也不并发：toolPre 要逐个观察/拦截
                        # READONLY 成员，declarative（deny/require_confirm）要
                        # 逐个判定；命中即断批回退串行路径（plan-mods 挂点 3）
                        if self.mods is not None and self.mods_claude is None and (
                            await self.mods.has_tool_pre() or self.mods.has_declarative
                        ):
                            break
                        batch.append((tu2, t2, {}))
                        j += 1
                    if len(batch) > 1:
                        # 先按序发 started，随后并发执行并在任意一项完成时立即 yield ToolCallFinished，
                        # 最后严格按批内原序写入 history / loop_guard / post 钩子保证协议与回放确定性。
                        for b_tu, _b_tool, _ in batch:
                            yield ToolCallStarted(
                                tool_call_id=b_tu.id, name=b_tu.name, input=b_tu.input
                            )
                        results_by_idx: list[tuple[str, bool, int, str, list[ImageBlock]] | None] = [
                            None
                        ] * len(batch)
                        task_to_idx = {
                            asyncio.create_task(self._exec_tool(b_tu, b_tool, ctx)): idx
                            for idx, (b_tu, b_tool, _) in enumerate(batch)
                        }
                        try:
                            pending_tasks = set(task_to_idx)
                            while pending_tasks:
                                done_tasks, pending_tasks = await asyncio.wait(
                                    pending_tasks, return_when=asyncio.FIRST_COMPLETED,
                                )
                                for dt in done_tasks:
                                    idx = task_to_idx[dt]
                                    b_tu = batch[idx][0]
                                    res_tuple = dt.result()
                                    results_by_idx[idx] = res_tuple
                                    r_txt, r_err, r_ms, r_diff, r_imgs = res_tuple
                                    b_attached: list[ImageBlock] = r_imgs if not r_err else []
                                    yield ToolCallFinished(
                                        tool_call_id=b_tu.id,
                                        name=b_tu.name,
                                        preview=truncate_output(r_txt, MAX_TOOL_PREVIEW),
                                        diff="" if r_err else r_diff,
                                        images=[b.model_dump() for b in b_attached],
                                        is_error=r_err,
                                        duration_ms=r_ms,
                                    )
                        finally:
                            for dt in task_to_idx:
                                if not dt.done():
                                    dt.cancel()

                        for idx, (b_tu, b_tool, _) in enumerate(batch):
                            result, is_error, duration_ms, diff, b_images = results_by_idx[idx]
                            self._turn_tools_used += 1
                            self._turn_tools_total_ms += duration_ms
                            loop_note = self.loop_guard.after(
                                b_tu.name, b_tu.input, result, is_error, readonly=True,
                            )
                            if loop_note:
                                result = result + "\n\n" + loop_note
                            storable, spilled = spill_tool_output(
                                result, working_dir=self.working_dir, call_id=b_tu.id,
                            )
                            if spilled:
                                self._turn_tool_spills += 1
                            self._turn_trace_steps.append({
                                "iter": iterations, "tool": b_tu.name,
                                "ok": not is_error, "ms": duration_ms, "spilled": spilled,
                            })
                            self.history.append(
                                Message.tool_result(b_tu.id, storable, is_error=is_error)
                            )
                            last_tool_result = self.history[-1]
                            attached: list[ImageBlock] = b_images if not is_error else []
                            if attached:
                                deferred_screenshots.append(attached)
                            if not is_error and b_tu.name == "todo_write" and hasattr(b_tool, "items"):
                                yield TodoUpdated(items=list(b_tool.items))
                            if not is_error and b_tu.name == "schedule_write":
                                yield ScheduleUpdated()
                            if self.mods is not None and self.mods_claude is None:
                                post_verdict = await self.mods.on_tool_post(
                                    b_tu.name, b_tu.input,
                                    truncate_output(result, MAX_TOOL_PREVIEW),
                                    is_error, duration_ms,
                                    self.session_id, self.used_context_tokens(),
                                    self.context_limit_tokens,
                                )
                                for ev in _mod_notices(post_verdict.get("errors") or []):
                                    yield ev
                                for note in post_verdict.get("notes") or []:
                                    yield NoticeEvent(message=note)
                                for ev in _take_mod_ui(post_verdict.get("ui") or []):
                                    yield ev
                        i = j
                        continue

                # 3c. 串行执行（单个只读或需确认/写入/执行的工具）
                yield ToolCallStarted(tool_call_id=tu.id, name=tu.name, input=tu.input)
                result, is_error, duration_ms, diff, images = await self._exec_tool(tu, tool, ctx)
                self._turn_tools_used += 1
                self._turn_tools_total_ms += duration_ms
                loop_note = self.loop_guard.after(
                    tu.name, tu.input, result, is_error,
                    readonly=(tool.safety == Safety.READONLY),
                )
                if loop_note:
                    result = result + "\n\n" + loop_note

                # 3d. post 钩子：仅通知，不影响工具结果
                if self.hooks is not None and self.hooks.post_rules:
                    try:
                        note = await self.hooks.run_post(
                            tu.name, tu.input, session_id=self.session_id
                        )
                        if note:
                            yield NoticeEvent(message=note)
                    except Exception:  # noqa: BLE001 - post 钩子失败不阻断主流程
                        pass

                # 3d2. Mod 工具调用后（串行收割点）：只观察（note / ui）
                if self.mods is not None and self.mods_claude is None:
                    post_verdict = await self.mods.on_tool_post(
                        tu.name, tu.input, truncate_output(result, MAX_TOOL_PREVIEW),
                        is_error, duration_ms,
                        self.session_id, self.used_context_tokens(),
                        self.context_limit_tokens,
                    )
                    for ev in _mod_notices(post_verdict.get("errors") or []):
                        yield ev
                    for note in post_verdict.get("notes") or []:
                        yield NoticeEvent(message=note)
                    for ev in _take_mod_ui(post_verdict.get("ui") or []):
                        yield ev

                storable, spilled = spill_tool_output(
                    result, working_dir=self.working_dir, call_id=tu.id,
                )
                if spilled:
                    self._turn_tool_spills += 1
                self._turn_trace_steps.append({
                    "iter": iterations, "tool": tu.name,
                    "ok": not is_error, "ms": duration_ms, "spilled": spilled,
                })
                self.history.append(
                    Message.tool_result(tu.id, storable, is_error=is_error)
                )
                last_tool_result = self.history[-1]
                # 工具产生的图片（screenshot）：按调用取回（_exec_tool 返回本次
                # 执行新增的），user 消息延后到本条 assistant 的全部 tool_result
                # 落齐后追加（见 while 循环前的注释）；同一事件仍带给前端内联展示
                attached: list[ImageBlock] = images if not is_error else []
                if attached:
                    deferred_screenshots.append(attached)
                diff = diff if not is_error else ""
                yield ToolCallFinished(
                    tool_call_id=tu.id,
                    name=tu.name,
                    preview=truncate_output(result, MAX_TOOL_PREVIEW),
                    diff=diff,
                    images=[b.model_dump() for b in attached],
                    is_error=is_error,
                    duration_ms=duration_ms,
                )
                if not is_error and tu.name == "todo_write" and hasattr(tool, "items"):
                    yield TodoUpdated(items=list(tool.items))
                if not is_error and tu.name == "schedule_write":
                    yield ScheduleUpdated()
                i += 1

            # 本条 assistant 的全部 tool_result 已落齐：此刻才追加截图 user 消息，
            # 保证 user(tool_result) 前面必是 assistant(tool_use)（协议自洽）
            for attached in deferred_screenshots:
                if attached:
                    self.history.append(
                        Message.user(
                            "[screenshot] 上述工具附带以下屏幕截图（模型可直接查看）。",
                            images=attached,
                        )
                    )

            # 3f. 计划锚点自检：长任务每隔 N 步把 todo 清单进度注入一次，提醒
            # 模型对照用户最初的目标自查漂移（Q1/Q9 的轻量在线检测）。附在
            # 最后一条 tool_result 后面只进模型上下文，事件流与历史结构不变。
            if (self.drift_check_steps > 0
                    and iterations > 0
                    and iterations % self.drift_check_steps == 0
                    and last_tool_result is not None
                    and last_tool_result.content
                    and isinstance(last_tool_result.content[0], ToolResultBlock)):
                note = self._drift_check_note()
                if note:
                    last_tool_result.content[0].content += "\n\n" + note

        if finished_by_error:
            stop_reason = "error"
            self.last_turn_failed = True
        if stop_reason == "max_iterations":
            # 到顶不是「说完了」：明确给出停止原因（安全审查 M12——旧实现静默断头，
            # 前端看起来像回答被截断，用户与模型都不知道还能继续）
            yield NoticeEvent(message=(
                f"已达到本轮迭代上限（{self.max_iterations} 次工具循环），"
                "已停止继续调用工具。需要继续的话直接回复一条消息即可接着做。"
            ))
        # 任务完成钩子：一轮以最终回答结束（不再调工具、没出错）时触发。
        # 与 post 同姿态仅通知不阻断；「跑完弹提醒」这类用途不再需要逐个 match 工具。
        if stop_reason == "end_turn" and self.hooks is not None and self.hooks.has_stop:
            try:
                note = await self.hooks.run_stop(session_id=self.session_id)
                if note:
                    yield NoticeEvent(message=note)
            except Exception:  # noqa: BLE001 - stop 钩子失败不影响本轮收尾
                pass
        # 3e. Mod 回合结束（stop_reason ∈ {end_turn, max_iterations, error}；
        # 契约全集见 events.py 的 TurnFinished——另有交互路径取消收尾的
        # cancelled，取消路径到不了这里，无需排除）。仅观察 + ui，不阻塞收尾。
        if self.mods is not None and self.mods_claude is None:
            stop_verdict = await self.mods.on_turn_stop(
                stop_reason, iterations, self.session_id, self.used_context_tokens(),
                self.context_limit_tokens,
            )
            for ev in _mod_notices(stop_verdict.get("errors") or []):
                yield ev
            for ev in _take_mod_ui(stop_verdict.get("ui") or []):
                yield ev
        elif self.mods_claude is not None:
            entries = await self.mods_claude.on_event(
                "turn.stop",
                {
                    "stopReason": stop_reason, "iterations": int(iterations),
                    "contextTokens": self.used_context_tokens(),
                    "contextLimitTokens": int(self.context_limit_tokens),
                },
                self.session_id,
            )
            for entry in entries:
                if entry.get("error"):
                    yield NoticeEvent(message=f"[mods] {entry['mod_id']}: {entry['error']}")
            for ev in _claude_ui_events(entries):
                yield ev
        yield TurnFinished(
            stop_reason=stop_reason, iterations=iterations,
            duration_ms=int((time.monotonic() - turn_t0) * 1000),
            tools_used=self._turn_tools_used,
            tools_total_ms=self._turn_tools_total_ms,
            model_retries=self._turn_model_retries,
        )

    def _drift_check_note(self) -> str:
        """计划锚点提醒文本；todo 清单为空（没用 todo_write）时返回空串不注入。

        清单状态在 todo_write 工具实例上（工具自持），这里只读不写。提醒要求
        模型在**下一步自己的输出里**对照原目标——不做独立的「复述」调用，
        那是每次多一轮模型往返，长任务里太贵。
        """
        tool = self.registry.get("todo_write")
        items = getattr(tool, "items", None) or []
        if not items:
            return ""
        done = sum(1 for t in items if t.get("status") == "completed")
        current = next(
            (str(t.get("content") or "") for t in items if t.get("status") == "in_progress"),
            "",
        )
        lines = [
            f"【计划锚点】本任务已连续执行 {self.drift_check_steps} 步，"
            "请对照用户最初的目标自查：",
            f"- 清单进度 {done}/{len(items)}"
            + (f"，当前步骤：{current}" if current else ""),
            "- 还在按计划推进吗？有没有偏离目标或在某一步原地打转？",
            "- 计划若已不合实际，先用 todo_write 修订清单再继续；发现偏离就说明并拉回来。",
        ]
        return "\n".join(lines)

    async def _exec_tool(
        self, tu: ToolUseBlock, tool: Tool, ctx: ToolContext,
    ) -> tuple[str, bool, int, str, list[ImageBlock]]:
        """执行单个工具，返回 (结果文本, 是否出错, 耗时ms, diff, images)。不产出事件、不写历史。

        diff 取自 ctx.last_diff（写工具在执行中写入，调用前先清空）：
        按调用取回而不是读工具实例属性——工具实例会被并行任务共享，
        实例属性会把上一个任务的 diff 错配给当前任务。

        images 同理按调用取回：进入时记下 ctx.images 起点，退出时把本次执行
        新增的摘走返回。只读并发批共用同一个 ctx，事后整桶收割会把第二张
        截图错配到第一个工具名下；摘取发生在 tool.run 返回后的同步段里，
        内置产图工具（screenshot / read_image / MCP 图片内容）都在返回前
        完成追加、中途无让出点，各自新增部分不会被他调用摘走。

        写工具执行前经权限门领写租约（并行任务写同一文件的协调，见
        security/leases.py），finally 里归还；租约带出的冲突注记追加进
        结果文本，模型与用户都看得到这次并行写入。

        出站密钥防线（security/egress.py）：执行前经权限门取一句前置注记，
        仅通用密钥形态命中时非空，拼在结果最前（已知密钥值在 authorize 已
        预拒绝，到不了执行）；READONLY 由 egress_note 内部短路，故障按空串
        降级，不兜异常也不挡执行。
        """
        t0 = time.monotonic()
        # 每次调用使用独立浅拷贝承载本轮临时输出（last_diff / images），
        # 避免只读并发批（asyncio.gather）互相清空 last_diff 或截取/删除对方追加的截图；
        # 其余共享上下文状态（working_dir / aborted / sources / record_change 等）维持原引用。
        call_ctx = copy.copy(ctx)
        call_ctx.last_diff = ""
        call_ctx.images = []
        egress_note = self.gate.egress_note(tool, tu.input)
        lease = None
        if tool.safety != Safety.READONLY:
            try:
                lease = await self.gate.claim_write(tool, tu.input, owner=call_ctx.session_id)
            except Exception as e:  # noqa: BLE001 - 租约是协调不是闸门，故障不挡执行
                # fail-open 但 fail-visible：领租约失败时并行写同文件的冲突协调
                # 本次缺席（覆盖不再带注记，权限确认不受影响），留一条结构化
                # 日志给「为什么没等到对方」类排查。
                target = tu.input.get(getattr(tool, "write_target_arg", "path") or "path")
                obs.warning(
                    "lease_claim_failed",
                    "写租约领取失败：本次写入失去并行冲突协调（照常执行）",
                    tool=tool.name,
                    target=str(target) if target else None,
                    session=call_ctx.session_id,
                    error=f"{type(e).__name__}: {e}",
                )
                lease = None
        try:
            try:
                args = tool.args_model.model_validate(tu.input)
                if self.tool_timeout_s > 0:
                    explicit_t = float(getattr(args, "timeout", 0) or 0)
                    mcp_t = float(getattr(tool, "_call_timeout", 0) or 0)
                    bounds = [self.tool_timeout_s]
                    if explicit_t > 0:
                        bounds.append(explicit_t + 10.0)
                    if mcp_t > 0:
                        bounds.append(mcp_t + 10.0)
                    eff_timeout = max(bounds)
                    result = await asyncio.wait_for(tool.run(args, call_ctx), timeout=eff_timeout)
                else:
                    result = await tool.run(args, call_ctx)
                is_error = False
            except TimeoutError:
                result = f"tool timed out after {eff_timeout:.0f}s: {tu.name}"
                is_error = True
            except ToolError as e:
                result = str(e)
                is_error = True
            except Exception as e:  # 参数校验失败或工具内部异常  # noqa: BLE001
                result = f"tool failed: {type(e).__name__}: {e}"
                is_error = True
        finally:
            note = lease.release() if lease is not None else ""
        if egress_note:
            result = egress_note + "\n\n" + result
        if note and not is_error:
            result = result + "\n\n" + note
        duration_ms = int((time.monotonic() - t0) * 1000)
        images = list(call_ctx.images)
        return result, is_error, duration_ms, ("" if is_error else call_ctx.last_diff), images
