"""审查修复回归测试：渠道非阻塞审批、配置并发读写锁、WS 参数校验、
Agent 并发调用隔离、隔离工作区门控、Grep 边界/前导连字符、XLSX 截断、
ServerBackend._get_runtime 单初始化与 MCP 连接锁串行。"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest
from pydantic import BaseModel

from skysheep.channels.base import Channel, ChannelMessage
from skysheep.channels.manager import ChannelManager
from skysheep.config import (
    load_config,
    set_network_settings_in_config,
    set_retention_in_config,
    set_usage_pricing_in_config,
)
from skysheep.core.agent import Agent
from skysheep.core.subagent import IsolatedGate
from skysheep.core.team import TeamIsolatedGate
from skysheep.mcp.client import MCPManager
from skysheep.messages import ImageBlock, ToolUseBlock
from skysheep.models.fake import FakeProvider
from skysheep.security.gate import Decision, PermissionGate
from skysheep.server._dispatch_common import _param_float, _param_int
from skysheep.server.backend import ServerBackend
from skysheep.tools.base import Safety, Tool, ToolContext, ToolRegistry
from skysheep.tools.docs import _extract_xlsx
from skysheep.tools.fs import MoveFileTool, WriteFileTool
from skysheep.tools.search import GrepArgs, GrepTool


class _FakeChannel(Channel):
    name = "fake"

    def __init__(self) -> None:
        super().__init__({"enabled": True, "allowed_ids": ["u1"]}, on_message=None)
        self.sent: list[tuple[str, str]] = []

    async def start(self) -> None:
        return None

    async def send_text(self, chat_id: str, text: str) -> bool:
        self.sent.append((chat_id, text))
        return True


class _DummyChannelHost:
    def __init__(self) -> None:
        self.store = None
        self.noted_chats: list[tuple[str, str]] = []
        self.waiting_started = asyncio.Event()
        self.decision_fut: asyncio.Future[str] | None = None

    def note_channel_chat(self, channel: str, chat_id: str) -> None:
        self.noted_chats.append((channel, chat_id))

    async def channel_ensure_session(self, bkey: str) -> str:
        return f"sid-{bkey}"

    async def channel_run(
        self,
        sid: str,
        text: str,
        actor: str = "",
        chat_id: str = "",
        adversarial: bool = False,
    ) -> dict:
        loop = asyncio.get_running_loop()
        self.decision_fut = loop.create_future()
        self.waiting_started.set()
        decision = await self.decision_fut
        return {"text": f"done:{text}:{decision}"}

    async def channel_submit_decision(self, key: str, decision: str, actor: str = "") -> dict:
        if self.decision_fut is None or self.decision_fut.done():
            return {"hit": False}
        self.decision_fut.set_result(decision)
        return {"hit": True}

    async def channel_has_waiting_decision(self, key: str) -> bool:
        return self.decision_fut is not None and not self.decision_fut.done()


@pytest.mark.asyncio
async def test_channel_manager_on_adapter_message_nonblocking_approval():
    """_on_adapter_message 把跑模型放进后台 _drain_task，审批回复不会被阻塞成死锁。"""
    host = _DummyChannelHost()
    mgr = ChannelManager(host, lambda: {})
    ch = _FakeChannel()
    mgr.channels["fake"] = ch
    try:
        prompt = ChannelMessage(
            channel="fake", actor="u1", chat_id="c1", text="帮我执行", approved=True,
        )
        # 首条消息必须立刻返回，不得卡死等待模型/审批
        await asyncio.wait_for(mgr._on_adapter_message(prompt), timeout=1.0)
        assert mgr._drain_task is not None

        await asyncio.wait_for(host.waiting_started.wait(), timeout=2.0)

        allow = ChannelMessage(
            channel="fake", actor="u1", chat_id="c1", text="allow", approved=True,
        )
        await asyncio.wait_for(mgr._on_adapter_message(allow), timeout=1.0)

        drain = mgr._drain_task
        if drain is not None:
            await asyncio.wait_for(drain, timeout=2.0)

        texts = [t for _, t in ch.sent]
        assert any("已收到，继续" in t for t in texts)
        assert any(t == f"done:帮我执行:{Decision.ALLOW_ONCE}" for t in texts)
        assert mgr._running is False
    finally:
        await mgr.stop()


def test_config_concurrent_updates_preserve_all_sections(home):
    """多线程并发写不同 config 段时，_CONFIG_LOCK 串行化保护所有段不被覆盖丢失。"""

    def write_net(i: int) -> None:
        set_network_settings_in_config(
            proxy=f"http://127.0.0.1:{8000 + i}",
            no_proxy="localhost,127.0.0.1",
            ca_cert="",
        )

    def write_ret(i: int) -> None:
        set_retention_in_config(
            screenshots_days=10 + (i % 5),
            quarantine_days=20 + (i % 5),
            reports_days=30 + (i % 5),
        )

    def write_price(i: int) -> None:
        set_usage_pricing_in_config(
            price_in=1.5 + i * 0.01,
            price_out=6.0 + i * 0.01,
            price_cache=0.3,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = []
        for i in range(15):
            futs.append(pool.submit(write_net, i))
            futs.append(pool.submit(write_ret, i))
            futs.append(pool.submit(write_price, i))
            futs.append(pool.submit(load_config))
        for fut in futs:
            fut.result()

    cfg = load_config()
    assert cfg.network.proxy.startswith("http://127.0.0.1:")
    assert cfg.network.no_proxy == "localhost,127.0.0.1"
    assert 10 <= cfg.retention.screenshots_days < 15
    assert 20 <= cfg.retention.quarantine_days < 25
    assert 30 <= cfg.retention.reports_days < 35
    assert cfg.usage_pricing.price_in >= 1.5
    assert cfg.usage_pricing.price_out >= 6.0


def test_dispatch_param_parsers_reject_invalid_values():
    """_param_int 与 _param_float 拒绝 bool / 非数字 / NaN / Inf，并正确夹取范围。"""
    assert _param_int({"n": "42"}, "n") == 42
    assert _param_int({"n": 999}, "n", lo=1, hi=100) == 100
    assert _param_int({"n": -5}, "n", lo=1, hi=100) == 1
    assert _param_int({"n": ""}, "n", default=7) == 7

    for bad_int in (True, False, "abc", "1.5", []):
        with pytest.raises(RuntimeError):
            _param_int({"n": bad_int}, "n")
    with pytest.raises(RuntimeError):
        _param_int({"n": ""}, "n", empty_as_default=False)

    assert _param_float({"x": "2.5"}, "x") == 2.5
    assert _param_float({"x": 3}, "x") == 3.0
    assert _param_float({"x": ""}, "x", default=0.5) == 0.5

    for bad_float in (True, False, "abc", float("nan"), float("inf"), float("-inf"), "nan", "inf"):
        with pytest.raises(RuntimeError):
            _param_float({"x": bad_float}, "x")


class _AsyncDiffImageArgs(BaseModel):
    tag: str
    delay: float


class _AsyncDiffImageTool(Tool):
    name = "async_diff_img"
    description = "concurrent ctx isolation test tool"
    safety = Safety.READONLY
    read_only_hint = True
    destructive_hint = False
    idempotent_hint = True
    open_world_hint = False
    args_model = _AsyncDiffImageArgs

    async def run(self, args: _AsyncDiffImageArgs, ctx: ToolContext) -> str:
        await asyncio.sleep(args.delay)
        ctx.last_diff = f"diff-{args.tag}"
        await asyncio.sleep(args.delay)
        ctx.images.append(ImageBlock(media_type="image/png", data=f"img-{args.tag}"))
        return f"ok-{args.tag}"


@pytest.mark.asyncio
async def test_agent_exec_tool_isolates_diff_and_images_across_concurrent_calls(tmp_path):
    """并发 _exec_tool 为每次调用浅拷贝 ToolContext，互不覆盖 last_diff / 错配 images。"""
    tool = _AsyncDiffImageTool()
    reg = ToolRegistry([tool])
    gate = PermissionGate(working_dir=tmp_path)
    agent = Agent(provider=FakeProvider([]), registry=reg, gate=gate, working_dir=tmp_path)
    shared_ctx = ToolContext(working_dir=tmp_path)

    tu_a = ToolUseBlock(id="a", name="async_diff_img", input={"tag": "A", "delay": 0.02})
    tu_b = ToolUseBlock(id="b", name="async_diff_img", input={"tag": "B", "delay": 0.005})

    res_a, res_b = await asyncio.gather(
        agent._exec_tool(tu_a, tool, shared_ctx),
        agent._exec_tool(tu_b, tool, shared_ctx),
    )

    assert res_a[0] == "ok-A" and res_a[1] is False
    assert res_a[3] == "diff-A"
    assert [img.data for img in res_a[4]] == ["img-A"]

    assert res_b[0] == "ok-B" and res_b[1] is False
    assert res_b[3] == "diff-B"
    assert [img.data for img in res_b[4]] == ["img-B"]

    assert shared_ctx.last_diff == ""
    assert shared_ctx.images == []


@pytest.mark.asyncio
async def test_isolated_gates_enforce_extra_confirm_and_dir_overwrite_guard(tmp_path):
    """IsolatedGate 与 TeamIsolatedGate 均尊重 Mod 收紧确认与 move_file 覆盖已有目录拦截。"""
    wd = tmp_path / "wt"
    (wd / "src_dir").mkdir(parents=True)
    (wd / "src_dir" / "f.txt").write_text("hi", encoding="utf-8")
    (wd / "dst_dir" / "src_dir").mkdir(parents=True)

    write_tool = WriteFileTool()
    move_tool = MoveFileTool()

    inner = PermissionGate(
        working_dir=wd,
        extra_confirm=lambda t, inp: inp.get("path") == "secret.txt",
    )
    iso_gate = IsolatedGate(
        working_dir=wd,
        extra_confirm=lambda t, inp: inp.get("path") == "secret.txt",
    )
    team_gate = TeamIsolatedGate(inner, "dev", wd)

    # 1) 工作区内普通写入自动放行
    assert await iso_gate.authorize(write_tool, {"path": "normal.txt", "content": "ok"}) is None
    assert await team_gate.authorize(write_tool, {"path": "normal.txt", "content": "ok"}) is None

    # 2) extra_confirm 收紧命中时禁止自动放行
    p_iso_secret = await iso_gate.authorize(write_tool, {"path": "secret.txt", "content": "x"})
    assert p_iso_secret is not None
    assert await p_iso_secret.wait() == Decision.DENY

    p_team_secret = await team_gate.authorize(write_tool, {"path": "secret.txt", "content": "x"})
    assert p_team_secret is not None and not p_team_secret._future.done()
    p_team_secret.resolve(Decision.DENY)
    assert await p_team_secret.wait() == Decision.DENY

    # 3) move_file(overwrite=True) 覆盖已有目录属于删除语义，禁止隔离自动放行
    move_inp = {"source": "src_dir", "destination": "dst_dir", "overwrite": True}
    p_iso_mv = await iso_gate.authorize(move_tool, move_inp)
    assert p_iso_mv is not None
    assert await p_iso_mv.wait() == Decision.DENY

    p_team_mv = await team_gate.authorize(move_tool, move_inp)
    assert p_team_mv is not None and not p_team_mv._future.done()
    p_team_mv.resolve(Decision.DENY)
    assert await p_team_mv.wait() == Decision.DENY


@pytest.mark.asyncio
async def test_grep_tool_symlink_workdir_boundary_and_leading_dash(tmp_path, monkeypatch):
    """GrepTool 支持前导连字符模式（不被 rg 吃成参数）并在 restrict_to_workdir 下
    拦截逃逸出工作区的解析路径。"""
    wd = tmp_path / "wd"
    wd.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (wd / "inside.txt").write_text("-H match inside\n", encoding="utf-8")
    escaped_file = outside / "secret.txt"
    escaped_file.write_text("-H TOPSECRET_OUTSIDE\n", encoding="utf-8")
    escape_link = wd / "escape_dir"

    tool = GrepTool()

    # 1) 前导连字符模式（如 "-H"）：纯 Python 路径与 rg 路径（若本机存在 rg）均正常命中
    ctx_py = ToolContext(working_dir=wd, restrict_to_workdir=True, use_ripgrep=False)
    out_py = await tool.run(GrepArgs(pattern="-H", path="."), ctx_py)
    assert "inside.txt:1:-H match inside" in out_py

    # 校验 _scan_rg 若调用 subprocess 会带 "-e", "-H", "--"（不依赖本机是否安装 rg）
    recorded_cmds: list[list[str]] = []
    monkeypatch.setattr("skysheep.tools.search.shutil.which", lambda name: "rg-bin")

    def fake_run(cmd, **kwargs):
        recorded_cmds.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout="./inside.txt:1:-H match inside\n")

    monkeypatch.setattr("skysheep.tools.search.subprocess.run", fake_run)
    ctx_rg = ToolContext(working_dir=wd, restrict_to_workdir=True, use_ripgrep=True)
    out_rg = await tool.run(GrepArgs(pattern="-H", path="."), ctx_rg)
    assert "inside.txt:1:-H match inside" in out_rg
    assert recorded_cmds and recorded_cmds[0][-3:] == ["-e", "-H", "--", "."][-3:]
    assert "-e" in recorded_cmds[0] and "--" in recorded_cmds[0]
    e_idx = recorded_cmds[0].index("-e")
    assert recorded_cmds[0][e_idx : e_idx + 4] == ["-e", "-H", "--", "."]

    # 2) restrict_to_workdir=True 拦截解析到工作目录外的目录/符号链接
    symlink_created = False
    try:
        escape_link.symlink_to(outside, target_is_directory=True)
        symlink_created = True
    except OSError:
        # Windows 非开发者模式缺少建符号链接权限时，用本地目录 + resolve 重定向模拟越界解析
        escape_link.mkdir()
        orig_resolve = Path.resolve

        def fake_resolve(self: Path, strict: bool = False) -> Path:
            if self.name == "escape_dir" or "escape_dir" in self.parts:
                return escaped_file if self.name == "secret.txt" else outside
            return orig_resolve(self, strict=strict)

        monkeypatch.setattr(Path, "resolve", fake_resolve)

    if not symlink_created:
        (escape_link / "secret.txt").write_text("-H TOPSECRET_OUTSIDE\n", encoding="utf-8")

    # 禁 rg 以直测内置 _iter_files 的 _within_workdir 检查
    out_bound = await tool.run(GrepArgs(pattern="-H", path="."), ctx_py)
    assert "TOPSECRET_OUTSIDE" not in out_bound
    assert "inside.txt:1:-H match inside" in out_bound


def test_extract_xlsx_truncates_at_max_chars(tmp_path):
    """_extract_xlsx 在超出 max_chars 时立即截断并附截断提示。"""
    p = tmp_path / "big.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    for r in range(60):
        ws.append([f"ROW{r:02d}_" + "X" * 40, "COL2"])
    wb.save(p)
    wb.close()

    out = _extract_xlsx(p, max_chars=200)
    assert "(内容过多，已截断)" in out
    assert "ROW59_" not in out
    assert len(out) < 400


@pytest.mark.asyncio
async def test_server_backend_get_runtime_deduplicates_concurrent_session_init(home, monkeypatch):
    """并发调用 _get_runtime(same_sid) 只会构建一次 SessionRuntime 与 Agent。"""
    backend = ServerBackend(
        working_dir=home / "proj",
        provider_name="fake",
        provider_factory=lambda: FakeProvider([]),
    )
    await backend.setup()
    try:
        sess = await backend.new_session()
        sid = sess["id"]
        # 去掉 setup/new_session 建好的缓存，迫使两个并发协程同时走初始化分支
        backend.runtimes.pop(sid, None)

        orig_project_ctx = backend._project_ctx_for
        orig_build_agent = backend._build_agent
        ctx_calls = 0
        build_calls = 0

        async def slow_project_ctx(session_id: str):
            nonlocal ctx_calls
            ctx_calls += 1
            await asyncio.sleep(0.03)
            return await orig_project_ctx(session_id)

        def counted_build_agent(*args, **kwargs):
            nonlocal build_calls
            build_calls += 1
            return orig_build_agent(*args, **kwargs)

        monkeypatch.setattr(backend, "_project_ctx_for", slow_project_ctx)
        monkeypatch.setattr(backend, "_build_agent", counted_build_agent)

        rt1, rt2 = await asyncio.gather(
            backend._get_runtime(sid),
            backend._get_runtime(sid),
        )
        assert rt1 is rt2
        assert ctx_calls == 1
        assert build_calls == 1
    finally:
        await backend.shutdown()


@pytest.mark.asyncio
async def test_mcp_manager_conn_lock_serializes_close_and_connect():
    """MCPManager._conn_lock 对同一服务器加锁串行关闭，且可无死锁完成 keeper 收尾。"""
    mgr = MCPManager({})
    stop_ev = asyncio.Event()
    keeper_started = asyncio.Event()
    keeper_exiting = asyncio.Event()

    async def fake_keeper():
        keeper_started.set()
        await stop_ev.wait()
        await asyncio.sleep(0.03)
        keeper_exiting.set()

    keeper_task = asyncio.create_task(fake_keeper())
    await keeper_started.wait()
    mgr._stops["s1"] = stop_ev
    mgr._keepers["s1"] = keeper_task
    mgr._sessions["s1"] = object()  # type: ignore[assignment]
    mgr._stacks["s1"] = object()  # type: ignore[assignment]
    mgr._tools["s1"] = []

    events: list[str] = []

    async def waiter():
        # 先让 _close_connection 拿到锁
        await asyncio.sleep(0.005)
        async with mgr._conn_lock("s1"):
            events.append(f"waiter:exited={keeper_exiting.is_set()}")

    async def closer():
        events.append("close:start")
        await mgr._close_connection("s1")
        events.append("close:done")

    await asyncio.wait_for(asyncio.gather(closer(), waiter()), timeout=3.0)
    assert events[0] == "close:start"
    assert events[1] == "close:done"
    assert events[2] == "waiter:exited=True"
    assert "s1" not in mgr._keepers
    assert "s1" not in mgr._sessions
