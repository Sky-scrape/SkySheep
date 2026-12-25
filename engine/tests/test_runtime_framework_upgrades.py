"""AI 运行时框架 7 项改进回归测试：
1. Prompt Cache 多断点（tools / static system / dynamic memory / tail）及静态系统词去抖
2. last_prompt_tokens 压缩重置 + Observation Masking + Tool Result 溢出落盘 Spill
3. 被动上下文溢出自愈（Reactive Compaction）+ 轮内备用模型切换（Fallback Provider）
4. 延迟加载工具目录与按需 search_tools 解锁（及 MCP 数量阈值自动延迟）
5. 只读并发批按完成顺序实时推事件、单工具超时保护、LoopGuard 震荡收敛提醒
6. 空闲会话后台子代理完成自动唤醒 + .skysheep/traces/<sid>.jsonl 执行轨迹落盘
"""

from __future__ import annotations

import asyncio
import json
import threading
from types import SimpleNamespace

from conftest import FakeProvider
from pydantic import BaseModel

from skysheep.core.agent import Agent
from skysheep.core.context import OBS_MASK_PREFIX, compact_history, prune_stale_tool_results
from skysheep.core.loop_guard import LoopGuard
from skysheep.messages import Message, TextBlock, ToolUseBlock
from skysheep.models.anthropic_provider import AnthropicProvider, _build_system_blocks
from skysheep.models.base import Provider, ProviderDone, ProviderTextDelta, ProviderToolUse
from skysheep.security.gate import PermissionGate
from skysheep.server.backend import ServerBackend
from skysheep.tools.base import MAX_OUTPUT_CHARS, Safety, Tool, ToolContext, ToolRegistry


class _EchoArgs(BaseModel):
    val: str = ""


class _TimedReadonlyTool(Tool):
    safety = Safety.READONLY
    read_only_hint = True
    destructive_hint = False
    idempotent_hint = True
    open_world_hint = False
    args_model = _EchoArgs

    def __init__(self, name: str, delay_s: float = 0.0, text: str = "ok",
                 defer: bool = False, events: list[str] | None = None) -> None:
        self.name = name
        self.description = f"Tool {name}"
        self._delay = delay_s
        self._text = text
        self.defer_loading = defer
        self._events = events

    async def run(self, args: _EchoArgs, ctx: ToolContext) -> str:
        if self._delay > 0:
            await asyncio.sleep(self._delay)
        if self._events is not None:
            self._events.append(self.name)
        return self._text or args.val


def test_anthropic_4_breakpoint_cache_split():
    """tools[-1]、静态 system、动态 memory 与 messages[-1] 均带 cache_control。"""
    sys_text = "系统固定规则\n# User memory（跨项目的用户记忆，管理用 memory_write）\n- 偏好 uv"
    blocks = _build_system_blocks(sys_text)
    assert len(blocks) == 2
    assert blocks[0]["text"].startswith("系统固定规则")
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert blocks[1]["text"].startswith("\n# User memory")
    assert blocks[1]["cache_control"] == {"type": "ephemeral"}

    # 通过 AnthropicProvider.stream 验证 tools[-1] 也被打上缓存断点
    captured: dict = {}

    class _FakeStream:
        def __init__(self):
            self._evs = [
                SimpleNamespace(type="message_start", message=SimpleNamespace(usage=None)),
                SimpleNamespace(
                    type="message_delta",
                    usage=SimpleNamespace(output_tokens=3),
                ),
            ]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return False

        def __aiter__(self):
            return self

        async def __anext__(self):
            if not self._evs:
                raise StopAsyncIteration
            return self._evs.pop(0)

    class _FakeMessages:
        def stream(self, **kwargs):
            captured.update(kwargs)
            return _FakeStream()

    prov = AnthropicProvider.__new__(AnthropicProvider)
    prov.model = "claude-sonnet"
    prov._max_tokens = 1024
    prov.supports_reasoning = False
    prov.reasoning_effort = "auto"
    prov.temperature = None
    prov._client = SimpleNamespace(messages=_FakeMessages())

    async def go():
        schemas = [
            {"name": "read_file", "description": "d", "input_schema": {"type": "object"}},
            {"name": "grep", "description": "g", "input_schema": {"type": "object"}},
        ]
        async for _ in prov.stream([Message.system(sys_text), Message.user("hi")], schemas):
            pass

    asyncio.run(go())
    assert captured["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in captured["tools"][0]
    assert len(captured["system"]) == 2
    assert captured["messages"][-1]["content"][0]["cache_control"] == {"type": "ephemeral"}


def test_observation_masking_and_last_prompt_tokens_reset(tmp_path):
    """Observation Masking 先于有损压缩折叠旧大输出，且压缩/重载必须清零 last_prompt_tokens。"""
    prov = FakeProvider([[TextBlock(text="压缩后摘要。")]])
    agent = Agent(
        provider=prov,
        registry=ToolRegistry(),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
    )
    big = "line\n" * 600  # > 1200 chars
    agent.load_history([
        Message.system("sys"),
        Message.user("u1"),
        Message.assistant([ToolUseBlock(id="t1", name="read_file", input={"path": "a.py"})]),
        Message.tool_result("t1", big),
        Message.assistant([TextBlock(text="a1")]),
        Message.user("u2"),
        Message.assistant([TextBlock(text="a2")]),
        Message.user("u3"),
        Message.assistant([TextBlock(text="a3")]),
        Message.user("u4"),
        Message.assistant([TextBlock(text="a4")]),
    ])
    agent.last_prompt_tokens = 120_000
    assert agent.used_context_tokens() == 120_000

    # Observation Masking 折叠早期大结果，同时重置过高的 last_prompt_tokens
    masked = prune_stale_tool_results(agent, keep_recent=6, min_result_chars=1_000)
    assert masked == 1
    assert agent.last_prompt_tokens == 0
    assert agent.used_context_tokens() < 5_000
    tool_msg = next(m for m in agent.history if m.role == "tool")
    assert tool_msg.content[0].content.startswith(OBS_MASK_PREFIX)
    # 没有任何模型请求被触发
    assert len(prov.calls) == 0

    # compact_history 同样必须重置 last_prompt_tokens
    agent.last_prompt_tokens = 99_000
    ev = asyncio.run(compact_history(agent, keep_recent=2))
    assert ev is not None
    assert agent.last_prompt_tokens == 0
    assert agent.used_context_tokens() < 5_000


def test_oversized_tool_output_spills_to_disk_and_is_recorded(tmp_path):
    """超过 MAX_OUTPUT_CHARS 的工具输出落盘到 .skysheep/tool-outputs/ 并给模型保留指针。"""
    huge = "DATA_" + ("X" * (MAX_OUTPUT_CHARS + 5000))
    big_tool = _TimedReadonlyTool("big_read", text=huge)
    prov = FakeProvider([
        [ToolUseBlock(id="call-big-1", name="big_read", input={})],
        [TextBlock(text="已收到引用")],
    ])
    agent = Agent(
        provider=prov,
        registry=ToolRegistry([big_tool]),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
    )

    async def go():
        evs = [ev async for ev in agent.run_turn("读大输出")]
        return evs

    asyncio.run(go())
    assert agent._turn_tool_spills == 1
    tool_msg = next(m for m in agent.history if m.role == "tool")
    txt = tool_msg.content[0].content
    assert ".skysheep/tool-outputs/" in txt
    assert (tmp_path / ".skysheep" / ".gitignore").is_file()
    out_files = list((tmp_path / ".skysheep" / "tool-outputs").glob("*.txt"))
    assert len(out_files) == 1
    assert out_files[0].read_text(encoding="utf-8") == huge


def test_reactive_overflow_recovery_and_fallback_switch(tmp_path):
    """上下文溢出报错自动裁剪重试；主模型报错耗尽时自动在同轮内切换备用模型继续跑。"""

    class _OverflowOnceProvider(Provider):
        name = "primary"
        model = "m-ctx"

        def __init__(self) -> None:
            self.calls = 0

        async def stream(self, messages, tool_schemas, effort=None):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("This model's maximum context length is 4096 tokens")
            yield ProviderTextDelta("压缩恢复后的最终答复")
            yield ProviderDone(stop_reason="end_turn", input_tokens=50, output_tokens=10)

    agent = Agent(
        provider=_OverflowOnceProvider(),
        registry=ToolRegistry(),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
        compaction_keep_recent=2,
    )
    big = "junk\n" * 600
    agent.load_history([
        Message.system("sys"),
        Message.user("q1"),
        Message.assistant([ToolUseBlock(id="c1", name="r", input={})]),
        Message.tool_result("c1", big),
        Message.assistant([TextBlock(text="a1")]),
    ])

    evs = asyncio.run(_collect(agent.run_turn("继续")))
    assert agent._turn_overflow_recoveries == 1
    assert any(ev.kind == "notice" and "自动压缩" in ev.message for ev in evs)
    assert any(ev.kind == "text_delta" and "最终答复" in ev.text for ev in evs)

    # 轮内备用模型切换（auth 错误不值得空转重试，直接切备胎继续）
    class _BrokenAuthProvider(Provider):
        name = "broken"
        model = "b-1"

        async def stream(self, messages, tool_schemas, effort=None):
            raise RuntimeError("401 Invalid API Key")
            yield

    fb = FakeProvider([[TextBlock(text="备用模型接管成功")]])
    agent2 = Agent(
        provider=_BrokenAuthProvider(),
        registry=ToolRegistry(),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
        fallback_provider_factory=lambda: fb,
    )
    evs2 = asyncio.run(_collect(agent2.run_turn("帮我做")))
    assert agent2._turn_fallback_switches == 1
    assert agent2.provider is fb
    full_reply = "".join(ev.text for ev in evs2 if ev.kind == "text_delta")
    assert "备用模型接管成功" in full_reply


def test_deferred_tool_search_unlocks_schema_and_mcp_threshold(home, tmp_path):
    """延迟加载工具首轮隐藏完整 schema，经 search_tools 解锁后下轮正式可见并可调用。"""
    deferred = _TimedReadonlyTool("mcp__github__search_code", text="找到 3 处", defer=True)
    normal = _TimedReadonlyTool("ping", text="pong", defer=False)

    seen_schemas: list[list[str]] = []

    class _InspectProvider(Provider):
        name = "fake"
        model = "m"

        def __init__(self) -> None:
            self.step = 0

        async def stream(self, messages, tool_schemas, effort=None):
            seen_schemas.append([s["name"] for s in tool_schemas])
            self.step += 1
            if self.step == 1:
                yield ProviderToolUse(
                    id="u1", name="search_tools", input={"query": "github"},
                )
            elif self.step == 2:
                yield ProviderToolUse(
                    id="u2", name="mcp__github__search_code", input={"val": "q"},
                )
            else:
                yield ProviderTextDelta("查到了：找到 3 处")
            yield ProviderDone(stop_reason="end_turn", input_tokens=5, output_tokens=5)

    agent = Agent(
        provider=_InspectProvider(),
        registry=ToolRegistry([normal, deferred]),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
    )
    evs = asyncio.run(_collect(agent.run_turn("去 github 查一下")))
    assert "mcp__github__search_code" not in seen_schemas[0]
    assert "search_tools" in seen_schemas[0]
    assert "mcp__github__search_code" in seen_schemas[1]
    assert any(ev.kind == "text_delta" and "找到 3 处" in ev.text for ev in evs)

    # ServerBackend._build_full_registry 在 MCP 工具数超过阈值时自动打开延迟加载
    async def check_backend_threshold():
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: FakeProvider([]))
        await be.setup()
        try:
            be.cfg.agent.mcp_defer_threshold = 2
            be.mcp_tools = [
                _TimedReadonlyTool(f"mcp__srv__t{i}", defer=False) for i in range(4)
            ]
            reg = be._build_full_registry()
            assert reg.has_deferred()
            assert all(
                t.defer_loading for t in reg.all() if t.name.startswith("mcp__srv__")
            )
            be.cfg.agent.mcp_defer_threshold = 0
            reg2 = be._build_full_registry()
            assert not reg2.has_deferred()
        finally:
            await be.shutdown()

    asyncio.run(check_backend_threshold())


def test_parallel_batch_streams_completion_order_tool_timeout_and_loop_thrash(tmp_path):
    """只读并发批按完成先后推 ToolCallFinished（history 仍有序）、工具超时受控、LoopGuard 识破 A→B 震荡。"""
    order: list[str] = []
    slow = _TimedReadonlyTool("slow_read", delay_s=0.12, text="SLOW", events=order)
    fast = _TimedReadonlyTool("fast_read", delay_s=0.01, text="FAST", events=order)
    hang = _TimedReadonlyTool("hang_tool", delay_s=5.0, text="NEVER")
    # _TimedReadonlyTool 各自带 timeout 保护测试：单独对 hang_tool 验证超时
    prov2 = FakeProvider([
        [
            ToolUseBlock(id="b1", name="slow_read", input={}),
            ToolUseBlock(id="b2", name="fast_read", input={}),
        ],
        [TextBlock(text="并发完成")],
    ])
    agent_fast = Agent(
        provider=prov2,
        registry=ToolRegistry([slow, fast]),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
        tool_timeout_s=5.0,
    )
    evs_fast = asyncio.run(_collect(agent_fast.run_turn("并行读")))
    fin_names = [ev.name for ev in evs_fast if ev.kind == "tool_call_finished"]
    # fast_read 比 slow_read 先完成，因此先推出来
    assert fin_names == ["fast_read", "slow_read"]
    # history 中 tool_result 仍严格按批内原序 [b1(SLOW), b2(FAST)] 排列
    tool_msgs = [m for m in agent_fast.history if m.role == "tool"]
    assert [m.content[0].tool_use_id for m in tool_msgs] == ["b1", "b2"]

    # 工具超时兜底测试
    prov_hang = FakeProvider([
        [ToolUseBlock(id="h1", name="hang_tool", input={})],
        [TextBlock(text="超时后继续")],
    ])
    agent_timeout = Agent(
        provider=prov_hang,
        registry=ToolRegistry([hang]),
        gate=PermissionGate(store=None, project_id=None),
        working_dir=tmp_path,
        tool_timeout_s=0.08,
    )
    evs_timeout = asyncio.run(_collect(agent_timeout.run_turn("挂起测试")))
    tfin = next(ev for ev in evs_timeout if ev.kind == "tool_call_finished")
    assert tfin.is_error is True and "timed out" in tfin.preview

    # LoopGuard 语义震荡提醒（A -> B -> A -> B）
    lg = LoopGuard()
    lg.after("edit_file", {"path": "x.py", "old": "A", "new": "B"}, "ok1", False, readonly=False)
    lg.after("edit_file", {"path": "x.py", "old": "B", "new": "A"}, "ok2", False, readonly=False)
    lg.after("edit_file", {"path": "x.py", "old": "A", "new": "B"}, "ok3", False, readonly=False)
    note = lg.after("edit_file", {"path": "x.py", "old": "B", "new": "A"}, "ok4", False, readonly=False)
    assert "震荡" in note


def test_idle_subagent_wakeup_and_turn_trace_jsonl(home, tmp_path):
    """后台子代理完成后空闲会话自动唤醒续轮，且轮末落盘 .skysheep/traces/<sid>.jsonl。"""

    class _WakeProvider(Provider):
        name = "fake"
        model = "wake"

        def __init__(self, bg_gate: threading.Event, wake_done: threading.Event) -> None:
            self.bg_gate = bg_gate
            self.wake_done = wake_done
            self.calls: list[str] = []

        async def stream(self, messages, tool_schemas, effort=None):
            last_user = messages[-1].text if messages else ""
            self.calls.append(last_user)
            if "开始调研" in last_user:
                yield ProviderToolUse(
                    id="sp-bg",
                    name="spawn_agent",
                    input={"agent_type": "explore", "prompt": "查目录", "background": True},
                )
                yield ProviderDone(stop_reason="tool_use", input_tokens=10, output_tokens=5)
                return
            if "查目录" in last_user:
                while not self.bg_gate.is_set():
                    await asyncio.sleep(0.01)
                yield ProviderTextDelta("子代理已完成全部排查")
                yield ProviderDone(stop_reason="end_turn", input_tokens=8, output_tokens=6)
                return
            if "系统自动唤醒" in last_user:
                yield ProviderTextDelta("后台子代理结果已为您汇总完毕。")
                self.wake_done.set()
                yield ProviderDone(stop_reason="end_turn", input_tokens=12, output_tokens=8)
                return
            yield ProviderTextDelta("我已派发后台调研。")
            yield ProviderDone(stop_reason="end_turn", input_tokens=6, output_tokens=4)

    bg_gate = threading.Event()
    wake_done = threading.Event()
    prov = _WakeProvider(bg_gate, wake_done)

    async def go():
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: prov)
        await be.setup()
        # 挂入假 WS 发射器以模拟有在线前端窗口
        ws_events: list[dict] = []

        async def _ws_emit(ev: dict):
            ws_events.append(ev)

        be.ws_emitters.append(_ws_emit)
        try:
            s = await be.new_session("唤醒验证")
            sid = s["id"]
            await be.send("开始调研项目", _ws_emit, session_id=sid)
            # 此时主会话已空闲，放行后台子代理完成
            bg_gate.set()
            for _ in range(150):
                if wake_done.is_set():
                    break
                await asyncio.sleep(0.02)
            assert wake_done.is_set(), "后台子代理全部结束后应自动唤醒空闲会话汇报"
            # 再等收尾落盘完成
            await asyncio.sleep(0.08)

            trace_file = (home / "proj") / ".skysheep" / "traces" / f"{sid}.jsonl"
            assert trace_file.is_file()
            lines = [ln for ln in trace_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            rows = [json.loads(ln) for ln in lines]
            assert len(rows) >= 2
            assert any(r["session_id"] == sid and "steps" in r for r in rows)
        finally:
            await be.shutdown()

    asyncio.run(go())


async def _collect(gen):
    return [ev async for ev in gen]
