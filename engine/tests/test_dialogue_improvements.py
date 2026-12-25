"""对话增强功能回归测试（后端持久化/订阅/取消/导出 + 前端 Markdown/MathML）。"""

from __future__ import annotations

import asyncio
import json
import subprocess
import threading
from pathlib import Path

from test_server import make_client, recv_until

from skysheep.messages import TextBlock, ToolUseBlock
from skysheep.models.base import Provider, ProviderDone, ProviderTextDelta
from skysheep.server.backend import ServerBackend


class _GatedStreamProvider(Provider):
    """首段发完后停在门栓，供重连订阅 / 排队取消做确定性控制。"""

    name = "fake"
    model = "gated"

    def __init__(self, first_done: threading.Event, gate: threading.Event,
                 extra_scripts: list[str] | None = None) -> None:
        super().__init__()
        self.first_done = first_done
        self.gate = gate
        self.call_idx = 0
        self.extra_scripts = list(extra_scripts or [])
        self.calls: list[list] = []

    async def stream(self, messages, tool_schemas, effort=None):
        self.calls.append(list(messages))
        idx = self.call_idx
        self.call_idx += 1
        if idx == 0:
            yield ProviderTextDelta("第一段输出。")
            self.first_done.set()
            while not self.gate.is_set():
                await asyncio.sleep(0.01)
            yield ProviderTextDelta("第二段收尾。")
            yield ProviderDone(stop_reason="end_turn", input_tokens=10, output_tokens=8)
            return
        reply = self.extra_scripts[idx - 1] if idx - 1 < len(self.extra_scripts) else f"回复#{idx}"
        yield ProviderTextDelta(reply)
        yield ProviderDone(stop_reason="end_turn", input_tokens=5, output_tokens=4)


class _NamedProvider(Provider):
    """用于校验 _auto_title 是否优先走会话覆盖后的 provider。"""

    def __init__(self, name: str, model: str, reply: str) -> None:
        super().__init__()
        self.name = name
        self.model = model
        self.reply = reply
        self.calls = 0

    async def stream(self, messages, tool_schemas, effort=None):
        self.calls += 1
        yield ProviderTextDelta(self.reply)
        yield ProviderDone(stop_reason="end_turn", input_tokens=4, output_tokens=3)


def test_compaction_checkpoint_survives_reload_fork_and_resume(home):
    """压缩摘要点落库：runtime 重载 / resume / fork 均保留，且 truncate 同步裁剪。"""
    from conftest import FakeProvider

    async def go():
        prov = FakeProvider([
            [TextBlock(text="答一")],
            [TextBlock(text="这是前两轮压缩摘要。")],
            [TextBlock(text="答二")],
            [TextBlock(text="答三")],
        ])
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: prov)
        await be.setup()
        be._context_limit = lambda: 50
        be.cfg.compaction_keep_recent = 2

        async def _noop(_ev):
            pass

        try:
            await be.send("问一", _noop)
            await be.send("问二", _noop)
            sid = be.session.id
            compactions = await be.store.list_compactions(sid)
            assert compactions, "触发压缩后必须写入 session_compactions"
            cutoff = compactions[-1]["covered_through_seq"]
            assert cutoff >= 1

            # 模拟 LRU 淘汰或重启后再恢复
            be.runtimes.pop(sid, None)
            resumed = await be.resume_session(sid)
            assert resumed["compactions"]
            assert resumed["compactions"][-1]["summary"] == "这是前两轮压缩摘要。"

            # 重建 runtime 历史：system + 摘要 + cut 之后的尾部消息
            rt = await be._get_runtime(sid)
            await be._reload_agent_history(rt.agent, sid)
            assert rt.agent.history[0].role == "system"
            assert any("这是前两轮压缩摘要" in m.text for m in rt.agent.history)
            # 原始 load_messages 绝不被压缩摘要污染
            raw = await be.store.load_messages(sid)
            assert all("earlier-conversation-summary" not in m.text for m in raw)

            # 分叉同时携带覆盖范围内的压缩点
            forked = await be.fork_session({"id": sid})
            assert forked["compactions"]

            # 回退截断至首条用户消息之后（seq 1）：晚于 seq 1 的压缩点应一并清理
            await be.truncate_session({"id": sid, "mode": "regen", "seq": 1})
            remaining = await be.store.list_compactions(sid)
            assert all(c["covered_through_seq"] <= 1 for c in remaining)
        finally:
            await be.shutdown()

    asyncio.run(go())


def test_history_briefs_and_export_include_paired_tool_calls(home):
    """历史加载与 HTML 导出：携带配对的工具调用入参/结果/错误态及富文本 Markdown 渲染。"""

    async def go():
        from conftest import FakeProvider

        steps = [
            [
                TextBlock(text="先读个文件。"),
                ToolUseBlock(id="call-1", name="read_file", input={"path": "hello.txt"}),
            ],
            [
                TextBlock(
                    text="# 标题结果\n\n完成检查：**成功**，行内代码 `$x^2$`。\n\n"
                         "```python\nprint('<ok>')\n```\n\n"
                         "- [x] 已读文件\n\n"
                         "| 文件 | 状态 |\n| --- | --- |\n| hello.txt | OK |"
                )
            ],
        ]
        prov = FakeProvider(steps)
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: prov)
        (home / "proj" / "hello.txt").write_text("hello world\n", encoding="utf-8")
        await be.setup()

        async def _noop(_ev):
            pass

        try:
            s = await be.new_session("工具历史测试")
            sid = s["id"]
            await be.send("请帮我看 hello.txt", _noop, session_id=sid)

            resumed = await be.resume_session(sid)
            tool_msgs = [m for m in resumed["messages"] if m.get("tool_uses")]
            assert len(tool_msgs) == 1
            tu = tool_msgs[0]["tool_uses"][0]
            assert tu["name"] == "read_file"
            assert tu["input"]["path"] == "hello.txt"
            assert "hello world" in tu["preview"]
            assert tu["is_error"] is False

            # HTML 导出带标题/代码块/表格/任务项与配对 <details class="msg tool">
            exported = await be.export_session(sid, fmt="html")
            html = exported["html"]
            assert "<h1>标题结果</h1>" in html
            assert '<div class="code-lang">python</div>' in html
            assert "<code>$x^2$</code>" in html
            assert "<table>" in html
            assert 'class="task"' in html
            assert '<details class="msg tool">' in html
            assert "read_file" in html and "hello.txt" in html
        finally:
            await be.shutdown()

    asyncio.run(go())


def test_events_replay_subscribe_forwards_live_frames_and_running_flag(home):
    """重连 events.replay(subscribe=True)：一次调用拉取缺漏帧 + 订阅后续实时推流。"""
    first_done = threading.Event()
    gate = threading.Event()
    prov = _GatedStreamProvider(first_done, gate)

    with make_client(home, [], provider=prov) as client, \
            client.websocket_connect("/ws") as ws1, \
            client.websocket_connect("/ws") as ws2:
        ws1.send_json({"id": "n1", "method": "session.new"})
        sid = recv_until(ws1, "n1")["result"]["id"]

        ws2.send_json({"id": "b2", "method": "boot"})
        assert recv_until(ws2, "b2")["ok"]

        ws1.send_json({"id": "c1", "method": "chat.send",
                       "params": {"text": "长回复", "session_id": sid}})
        assert first_done.wait(timeout=5)

        try:
            ws2.send_json({
                "id": "rep",
                "method": "events.replay",
                "params": {"session_id": sid, "after_seq": 0, "subscribe": True},
            })
            rep = recv_until(ws2, "rep")
            assert rep["ok"]
            r = rep["result"]
            assert r["running"] is True
            assert any(
                ev.get("kind") == "text_delta" and "第一段输出" in ev.get("text", "")
                for ev in r["events"]
            )
        finally:
            gate.set()

        ev1 = []
        f1 = recv_until(ws1, "c1", ev1)
        assert f1["ok"] and f1["result"]["done"]

        ev2 = []
        ws2.send_json({"id": "ping2", "method": "chat.status", "params": {"session_id": sid}})
        assert recv_until(ws2, "ping2", ev2)["ok"]
        pushed = [e["data"].get("text", "") for e in ev2 if e["event"] == "text_delta"]
        assert any("第二段收尾" in t for t in pushed), ev2
        assert any(e["event"] == "turn_finished" for e in ev2)


def test_cancel_queued_turn_keeps_active_and_other_queued(home):
    """chat.cancel_queued 按下标取消指定排队消息：不影响运行中首轮及后续队列项。"""
    first_done = threading.Event()
    gate = threading.Event()
    prov = _GatedStreamProvider(first_done, gate, extra_scripts=["第三轮回复"])

    async def go():
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: prov)
        await be.setup()
        s = await be.new_session("排队取消")
        sid = s["id"]
        evs: list[dict] = []

        async def emit(ev):
            evs.append(ev)

        try:
            t1 = asyncio.create_task(be.send("首轮", emit, session_id=sid))
            while not first_done.is_set():
                await asyncio.sleep(0.01)
            t2 = asyncio.create_task(be.send("被取消的队列消息", emit, session_id=sid))
            t3 = asyncio.create_task(be.send("保留的第三轮", emit, session_id=sid))
            # 等两项进队列
            await asyncio.sleep(0.02)
            assert len(be.runtimes[sid].queue) == 2

            res = await be.cancel_queued(session_id=sid, index=0)
            assert res["cancelled"] is True
            assert res["text"] == "被取消的队列消息"
            assert res["pending"] == 2  # 首轮在跑 + 队列剩余 1 条

            r2 = await t2
            assert r2.get("cancelled_queued") is True

            gate.set()
            r1 = await t1
            r3 = await t3
            assert r1["done"] and r3["done"]

            db = await be.store.load_messages(sid)
            texts = [m.text for m in db]
            assert "首轮" in texts and "保留的第三轮" in texts
            assert "被取消的队列消息" not in texts
        finally:
            gate.set()
            await be.shutdown()

    asyncio.run(go())


def test_auto_title_prefers_session_overridden_provider(home):
    """_auto_title 优先走 runtime.agent.provider，而不是写死全局 self.provider。"""
    global_prov = _NamedProvider("global", "g-1", "全局标题")
    sess_prov = _NamedProvider("override", "s-2", "会话专属好标题")

    async def go():
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: global_prov)
        await be.setup()
        try:
            s = await be.new_session("")
            sid = s["id"]
            rt = await be._get_runtime(sid)
            rt.agent.provider = sess_prov
            await be._auto_title(sid, "这里是一段测试问题", "这是测试回答")
            title = await be.store.get_session_title(sid)
            assert title == "会话专属好标题"
            assert sess_prov.calls == 1
            assert global_prov.calls == 0
        finally:
            await be.shutdown()

    asyncio.run(go())


def test_compact_now_supports_explicit_session_id(home):
    """chat.compact(session_id=...) 可直接压缩非活动会话（分屏场景）。"""
    from conftest import FakeProvider

    async def go():
        prov = FakeProvider([
            [TextBlock(text="A1")],
            [TextBlock(text="A2")],
            [TextBlock(text="B1")],
            [TextBlock(text="手动压缩摘要内容。")],
        ])
        be = ServerBackend(working_dir=home / "proj", provider_factory=lambda: prov)
        await be.setup()
        be.cfg.compaction_keep_recent = 2

        async def _noop(_ev):
            pass

        try:
            sa = await be.new_session("分屏A")
            sid_a = sa["id"]
            await be.send("A问1", _noop, session_id=sid_a)
            await be.send("A问2", _noop, session_id=sid_a)

            # 把活动会话切到 B，再用 session_id=sid_a 调 compact_now
            sb = await be.new_session("主栏B")
            await be.send("B问1", _noop, session_id=sb["id"])
            assert be.session.id == sb["id"]

            r = await be.compact_now(session_id=sid_a)
            assert r["compacted"] is True
            assert r["session_id"] == sid_a
            assert "手动压缩摘要内容" in r["summary"]
            comps = await be.store.list_compactions(sid_a)
            assert comps and comps[-1]["summary"] == "手动压缩摘要内容。"
        finally:
            await be.shutdown()

    asyncio.run(go())


def test_markdown_renderer_mathml_tasks_nested_lists_and_code_fold():
    """Node VM 实测 app-markdown.js：行内代码保护/原生 MathML/嵌套列表/任务清单/长代码折叠。"""
    md_path = (
        Path(__file__).resolve().parents[1]
        / "src" / "skysheep" / "server" / "static" / "app-markdown.js"
    )
    script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync(process.argv[1], "utf8");
const ctx = { console };
vm.createContext(ctx);
vm.runInContext(code, ctx);
const out = {
  inlineProtected: ctx.renderMarkdown("`a *b* $x$` and **ok**"),
  mathInline: ctx.renderMarkdown("公式 $x^2 + \\frac{1}{2}$ 完"),
  mathBlock: ctx.renderMarkdown("$$\\sqrt{a_1 + b^2}$$"),
  taskAndNest: ctx.renderMarkdown("3. 第三条\n  - [x] 子任务\n- [ ] 待办"),
  quoteWithFmt: ctx.renderMarkdown("> **重要** 提示\n> - 列表项"),
  longCode: ctx.renderMarkdown("```py\n" + Array.from({length: 30}, (_, i) => "x=" + i).join("\n") + "\n```"),
  xss: ctx.renderMarkdown("<script>alert(1)</script> [bad](javascript:alert(1))"),
};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", script, str(md_path)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    res = json.loads(proc.stdout)

    # 行内代码里的 * 与 $ 不被破坏，外部 **ok** 正常渲染
    assert "<code>a *b* $x$</code>" in res["inlineProtected"]
    assert "<b>ok</b>" in res["inlineProtected"]

    # 原生 MathML 渲染（无需外部 KaTeX 字体）
    assert 'class="katex math-inline"' in res["mathInline"]
    assert "<math" in res["mathInline"] and "<mfrac>" in res["mathInline"]
    assert 'class="katex math-block"' in res["mathBlock"]
    assert "<msqrt>" in res["mathBlock"]

    # 有序 start 属性、任务复选框与多级嵌套列表
    assert '<ol start="3">' in res["taskAndNest"]
    assert 'class="md-task-list"' in res["taskAndNest"]
    assert 'class="md-task" checked disabled' in res["taskAndNest"]
    assert 'class="md-task" disabled' in res["taskAndNest"]

    # 引用块内部保留加粗/列表
    assert "<blockquote>" in res["quoteWithFmt"] and "<b>重要</b>" in res["quoteWithFmt"]

    # 超 24 行代码块自动带标题、行数与折叠按钮
    assert 'class="code-block"' in res["longCode"]
    assert 'class="code-lines">30 行<' in res["longCode"]
    assert 'class="code-fold"' in res["longCode"]

    # 原始脚本标签与 javascript: 协议必须被安全拦截（不会生成 <a> 链接）
    assert "<script>" not in res["xss"]
    assert "<a " not in res["xss"]
    assert 'href="javascript:' not in res["xss"]
