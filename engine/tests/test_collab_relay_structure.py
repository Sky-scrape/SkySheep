"""协作与接力任务结构优化的全面回归与功能单测。"""

from __future__ import annotations

import asyncio
import sqlite3
import subprocess

import pytest
from starlette.testclient import TestClient

from skysheep.config import TeamConfig, load_config, update_config_section
from skysheep.core.adversarial import PHASE_FINDER, run_adversarial
from skysheep.core.prompt import TEAM_DIRECTOR_PROMPT
from skysheep.core.roundtable import MemberSpec, run_roundtable
from skysheep.core.team import (
    CHANNEL_UNREAD_COMPACT_COUNT,
    TeamMemberSpec,
    TeamOrchestrator,
)
from skysheep.core.team_board import TeamBoard, TeamError
from skysheep.messages import Message, TextBlock
from skysheep.models.base import Provider, ProviderDone, ProviderTextDelta
from skysheep.models.fake import FakeProvider
from skysheep.security.gate import GrantedGate, PermissionGate
from skysheep.server import app as server_app
from skysheep.server.app import create_app
from skysheep.session.store import SCHEMA_VERSION, SessionStore
from skysheep.tools.base import ToolRegistry
from skysheep.tools.fs import ListDirTool, ReadFileTool, WriteFileTool


def _collector():
    events: list = []

    async def emit(ev) -> None:
        events.append(ev)

    return events, emit


def _rpc(ws, method: str, params: dict, mid: str = "r1"):
    ws.send_json({"id": mid, "method": method, "params": params})
    while True:
        frame = ws.receive_json()
        if "event" in frame:
            continue
        if frame.get("id") == mid:
            return frame


class _RecordingProvider(Provider):
    name, model = "rec", "m1"

    def __init__(self, reply: str, delay_s: float = 0.0, tracker: dict | None = None) -> None:
        super().__init__()
        self.reply = reply
        self.delay_s = delay_s
        self.tracker = tracker
        self.calls: list[list[Message]] = []

    async def stream(self, messages, tool_schemas, effort=None):
        self.calls.append(list(messages))
        if self.tracker is not None:
            self.tracker["cur"] = self.tracker.get("cur", 0) + 1
            self.tracker["max"] = max(self.tracker.get("max", 0), self.tracker["cur"])
        try:
            if self.delay_s > 0:
                await asyncio.sleep(self.delay_s)
            yield ProviderTextDelta(self.reply)
            yield ProviderDone(stop_reason="end_turn", input_tokens=10, output_tokens=5)
        finally:
            if self.tracker is not None:
                self.tracker["cur"] -= 1


# ---------- P0: 总管结构化提示 / 依赖模式与产物自动注入 / 抄送 ----------


def test_director_prompt_covers_structure_and_affinity():
    for kw in ("dep_mode", "blind_context", "scope_paths", "checklist", "cc_members"):
        assert kw in TEAM_DIRECTOR_PROMPT


def test_board_dep_mode_any_and_all_validation():
    board = TeamBoard(members=["甲", "乙", "丙"])
    t1 = board.add("调研方案A", "甲", type="advisor")
    t2 = board.add("调研方案B", "乙", type="advisor")
    t_any = board.add("汇总择优", "丙", deps=[t1.id, t2.id], dep_mode="any")
    t_all = board.add("全量集成", "丙", deps=[t1.id, t2.id], dep_mode="all")

    assert not board.deps_satisfied(t_any)
    assert not board.deps_satisfied(t_all)
    with pytest.raises(TeamError, match="任一前置依赖"):
        board.set_status(t_any.id, "in_progress")

    board.set_status(t1.id, "in_progress")
    board.set_status(t1.id, "review")
    board.set_status(t1.id, "done")
    assert board.deps_satisfied(t_any) is True
    assert board.deps_satisfied(t_all) is False
    assert t_any in board.dispatchable()
    assert t_all not in board.dispatchable()


@pytest.mark.asyncio
async def test_dependency_artifacts_injected_and_cc_sent_on_done(tmp_path):
    events, emit = _collector()
    p_a = _RecordingProvider("调研结论：采用 REST JSON 协议，错误码统一为 E_XXX。")
    p_b = _RecordingProvider("已按契约完成后端接口实现。")
    orch = TeamOrchestrator(emit=emit, working_dir=tmp_path)
    await orch.create_team([
        TeamMemberSpec(name="调研员", provider_name="pa", model="m1", provider=p_a),
        TeamMemberSpec(name="实施者", provider_name="pb", model="m1", provider=p_b),
        TeamMemberSpec(name="验收员", provider_name="pc", model="m1", provider=_RecordingProvider("ok")),
    ])
    t1 = await orch.task_add(
        "输出接口契约", "调研员", type="advisor",
        cc_members=["验收员"],
    )
    t2 = await orch.task_add(
        "按契约开发", "实施者", type="advisor", deps=[t1["id"]],
        scope_paths=["src/api/"], checklist=["定义路由", "补齐单测"],
    )
    await orch.task_update(t1["id"], "in_progress")
    res1 = await orch.run_member_turn("调研员")
    assert res1.status == "done"
    assert "采用 REST JSON 协议" in orch.board.get(t1["id"]).result_summary

    await orch.task_update(t1["id"], "review")
    await orch.task_update(t1["id"], "done")
    # 验收员应当收到抄送消息
    cc_msgs = [m for m in orch.channel.messages if m.to_member == "验收员"]
    assert cc_msgs and "抄送 T1" in cc_msgs[-1].text and "REST JSON" in cc_msgs[-1].text

    await orch.task_update(t2["id"], "in_progress")
    await orch.run_member_turn("实施者")
    wake_b = p_b.calls[0][-1].text
    assert "【前置依赖工单产出（自动带入）】" in wake_b
    assert "采用 REST JSON 协议" in wake_b
    assert "src/api/" in wake_b
    assert "1. 定义路由" in wake_b and "2. 补齐单测" in wake_b


# ---------- P1: 盲审隔离 / 频道未读摘要 / 受控并发 / 逐成员工具隔离 ----------


@pytest.mark.asyncio
async def test_team_blind_context_isolates_peer_messages():
    events, emit = _collector()
    p_a = _RecordingProvider("ok")
    p_b = _RecordingProvider("独立判断结果")
    orch = TeamOrchestrator(emit=emit)
    await orch.create_team([
        TeamMemberSpec(name="甲", provider_name="pa", model="m", provider=p_a),
        TeamMemberSpec(name="乙", provider_name="pb", model="m", provider=p_b),
    ])
    # 广播了一条来自队员甲的讨论与来自 director 的正式指令
    orch.channel.post("甲", to_member="all", msg_kind="report", text="我猜测是缓存失效问题")
    orch.channel.post("director", to_member="乙", msg_kind="assign", text="请独立排查根因")
    t_b = await orch.task_add("独立排查", "乙", type="advisor", blind_context=True)
    await orch.task_update(t_b["id"], "in_progress")

    await orch.run_member_turn("乙")
    wake_b = p_b.calls[0][-1].text
    assert "【盲审隔离已开启】" in wake_b
    assert "请独立排查根因" in wake_b
    assert "我猜测是缓存失效问题" not in wake_b


@pytest.mark.asyncio
async def test_team_channel_render_unread_compacts_backlog():
    events, emit = _collector()
    orch = TeamOrchestrator(emit=emit)
    await orch.create_team([
        TeamMemberSpec(name="甲", provider_name="pa", model="m", provider=_RecordingProvider("ok")),
    ])
    total = CHANNEL_UNREAD_COMPACT_COUNT + 4
    for i in range(total):
        orch.channel.post(
            "director", to_member="甲", msg_kind="ruling",
            text=f"第{i + 1}条指示：核查步骤{i + 1}",
        )
    rendered = orch.channel.render_unread("甲")
    assert "【更早未读消息摘要" in rendered
    assert f"第{total}条指示" in rendered
    assert "第1条指示：核查步骤1" in rendered


@pytest.mark.asyncio
async def test_team_controlled_parallel_waves_respect_conflicts_and_overlap(tmp_path):
    events, emit = _collector()
    tracker = {"cur": 0, "max": 0}
    p_a = _RecordingProvider("a done", delay_s=0.06, tracker=tracker)
    p_b = _RecordingProvider("b done", delay_s=0.06, tracker=tracker)
    reg = ToolRegistry([ReadFileTool(), WriteFileTool()])
    gate = PermissionGate(working_dir=tmp_path)
    cfg = TeamConfig(max_parallel_members=2)
    orch = TeamOrchestrator(emit=emit, working_dir=tmp_path, registry=reg, gate=gate, cfg=cfg)
    await orch.create_team([
        TeamMemberSpec(name="甲", provider_name="pa", model="m1", provider=p_a),
        TeamMemberSpec(name="乙", provider_name="pb", model="m2", provider=p_b),
    ])

    # 共享工作区但未声明 scope_paths 的 exec 工单：必须分两波串行，防写冲突
    t1 = await orch.task_add("写文件1", "甲", type="exec")
    t2 = await orch.task_add("写文件2", "乙", type="exec")
    await orch.task_update(t1["id"], "in_progress")
    await orch.task_update(t2["id"], "in_progress")
    woke_serial = await orch._wake_actionable()
    assert len(woke_serial) == 2
    assert tracker["max"] == 1

    # 声明了互不重叠 scope_paths 的并行 exec 工单：同一波次真正并发
    tracker["max"] = 0
    t3 = await orch.task_add("改模块A", "甲", type="exec", scope_paths=["src/mod_a/"])
    t4 = await orch.task_add("改模块B", "乙", type="exec", scope_paths=["src/mod_b/"])
    await orch.task_update(t3["id"], "in_progress")
    await orch.task_update(t4["id"], "in_progress")
    woke_par = await orch._wake_actionable()
    assert len(woke_par) == 2
    assert tracker["max"] == 2


def test_team_per_role_tool_scoping_and_remote_revoke(home):
    app = create_app(working_dir=home / "proj", provider_name="fake",
                     provider_factory=lambda: FakeProvider([[TextBlock(text="ok")]]))
    with TestClient(app) as client:
        backend = client.app.state.backend
        update_config_section("providers.fa", {"kind": "openai", "model": "ma", "api_key": "k1"})
        update_config_section("providers.fb", {"kind": "openai", "model": "mb", "api_key": "k2"})
        backend.cfg = load_config()
        tpl = {
            "name": "逐成员隔离团队",
            "kind": "team",
            "desc": "只读调研 + 受限执行",
            "roles": [
                {
                    "key": "r_read", "name": "调研员", "provider": "fa", "model": "ma",
                    "needs": "read", "tools_allow": ["read_file"], "tools_deny": [],
                },
                {
                    "key": "r_exec", "name": "实施者", "provider": "fb", "model": "mb",
                    "needs": "exec",
                    "tools_allow": ["read_file", "write_file", "run_command:git status"],
                    "tools_deny": ["delete_file"],
                },
            ],
            "budget": {"max_calls": 10},
        }
        with client.websocket_connect("/ws") as ws:
            s = _rpc(ws, "collab.template_save", {"template": tpl}, mid="s1")
            assert s["ok"], s
            p = _rpc(ws, "collab.preview", {"name": "逐成员隔离团队"}, mid="p1")
            assert p["ok"] and p["result"]["role_scoped"] is True
            # 二次读取从 teams.json 还原的模板，成员级配置不得丢失（双口均可读回）
            l1 = _rpc(ws, "collab.template_list", {}, mid="l1")
            saved_collab = next(
                x for x in l1["result"]["team_templates"] if x["name"] == "逐成员隔离团队"
            )
            assert saved_collab["roles"][0]["needs"] == "read"
            assert saved_collab["roles"][0]["tools_allow"] == ["read_file"]
            assert saved_collab["roles"][1]["needs"] == "exec"
            l2 = _rpc(ws, "team.template_list", {}, mid="l2")
            saved_raw = next(
                x for x in l2["result"]["templates"] if x["name"] == "逐成员隔离团队"
            )
            assert saved_raw["members"][0]["needs"] == "read"
            assert saved_raw["members"][0]["tools_allow"] == ["read_file"]

            r = _rpc(ws, "chat.send", {
                "text": "开始", "template": "逐成员隔离团队",
                "grant": {"scope": "run", "read_only": False},
            }, mid="c1")
            assert r["ok"], r
        sid = next(iter(backend._teams))
        orch = backend._teams[sid]
        reg_read = {t.name for t in orch._member_registries["调研员"].all()}
        reg_exec = {t.name for t in orch._member_registries["实施者"].all()}
        assert reg_read == {"read_file"}
        assert {"read_file", "write_file", "run_command"} <= reg_exec
        assert "delete_file" not in reg_exec
        assert isinstance(orch._member_gates["调研员"], GrantedGate)
        assert list(orch._member_gates["调研员"].allowed_tools) == []
        assert "write_file" in orch._member_gates["实施者"].allowed_tools
        assert list(orch._member_gates["实施者"].command_prefixes) == ["git status"]
        assert orch.revoke_grants() is True
        assert not isinstance(orch._member_gates["实施者"], GrantedGate)


# ---------- P1/P2: 圆桌单角色隔离历史 / 对抗并行多发现者 / worktree 预检合并 ----------


@pytest.mark.asyncio
async def test_roundtable_per_role_history_turns():
    events, emit = _collector()
    p_full = _RecordingProvider("full")
    p_blind = _RecordingProvider("blind")
    p_short = _RecordingProvider("short")
    chair = _RecordingProvider("chair fusion")
    hist = [
        Message.user("第一问"), Message.assistant([TextBlock(text="第一答")]),
        Message.user("第二问"), Message.assistant([TextBlock(text="第二答")]),
    ]
    out = await run_roundtable(
        members=[
            MemberSpec(provider_name="p1", model="m", provider=p_full, history_turns=0),
            MemberSpec(provider_name="p2", model="m", provider=p_blind, history_turns=-1),
            MemberSpec(provider_name="p3", model="m", provider=p_short, history_turns=1),
        ],
        chair=chair, system_text="sys", history=hist, user_text="当前问题",
        timeout_s=30, emit=emit, member_history_turns=0,
    )
    assert out.status == "done"
    # p_full 看到 2 轮历史（4 条历史消息）+ system + 当前问题 = 6
    assert len(p_full.calls[0]) == 6
    # p_blind（history_turns=-1）零历史，只看到 system + 当前问题 = 2
    assert len(p_blind.calls[0]) == 2
    # p_short（history_turns=1）只看最近 1 轮（2 条历史消息）+ system + 当前问题 = 4
    assert len(p_short.calls[0]) == 4


@pytest.mark.asyncio
async def test_adversarial_parallel_multi_finders_dedupe_and_merge():
    events, emit = _collector()
    f1_json = (
        '{"findings":[{"category":"security","severity":"medium","location":"auth.py:12",'
        '"description":"空密码可登录","evidence":"未判空"}]}'
    )
    f2_json = (
        '{"findings":[{"category":"security","severity":"high","location":"auth.py:12",'
        '"description":"空密码可登录","evidence":"bypass"},'
        '{"category":"perf","severity":"low","location":"db.py:5",'
        '"description":"循环查库","evidence":"N+1"}]}'
    )
    inv_json = (
        '{"verdicts":[{"id":"F1","verdict":"confirmed","reason":"实锤"},'
        '{"id":"F2","verdict":"confirmed","reason":"实锤"}]}'
    )
    adv_json = (
        '{"solutions":[{"id":"F1","solution":"校验非空","risk":"无","priority":"P0"},'
        '{"id":"F2","solution":"批量查询","risk":"低","priority":"P2"}]}'
    )

    out = await run_adversarial(
        finder=MemberSpec(
            provider_name="f1", model="m",
            provider=_RecordingProvider(f1_json), name="安全扫描",
        ),
        extra_finders=[
            MemberSpec(
                provider_name="f2", model="m",
                provider=_RecordingProvider(f2_json), name="全栈扫描",
            ),
        ],
        investigator=MemberSpec(provider_name="inv", model="m", provider=_RecordingProvider(inv_json)),
        advisor=MemberSpec(provider_name="adv", model="m", provider=_RecordingProvider(adv_json)),
        judge=_RecordingProvider("终审报告完成"),
        history=[], user_text="请审查 auth.py", timeout_s=30, emit=emit,
    )
    assert out.status == "done"
    assert len(out.findings) == 2
    assert out.findings[0].severity == "high"  # 同位置合并保留高严重度
    assert "未判空" in out.findings[0].evidence and "bypass" in out.findings[0].evidence
    started = next(e for e in events if e.kind == "adversarial_started")
    assert sum(1 for r in started.roles if r["role"] == PHASE_FINDER) == 2


@pytest.mark.asyncio
async def test_team_worktree_check_and_merge_ws(home, tmp_path):
    repo = tmp_path / "gitproj"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    app = create_app(working_dir=repo, provider_name="fake", provider_factory=lambda: FakeProvider([]))
    with TestClient(app) as client:
        backend = client.app.state.backend
        with client.websocket_connect("/ws") as ws:
            ns = _rpc(ws, "session.new", {}, mid="ns")
            assert ns["ok"], ns
            sid = backend.session.id
            events, emit = _collector()
            orch = TeamOrchestrator(
                emit=emit, working_dir=repo,
                registry=ToolRegistry([ReadFileTool(), ListDirTool(), WriteFileTool()]),
                gate=PermissionGate(working_dir=repo),
                isolate_exec=True, session_id=sid,
            )
            await orch.create_team([
                TeamMemberSpec(
                    name="写手", provider_name="fake", model="m",
                    provider=_RecordingProvider("done"),
                ),
            ])
            backend._teams[sid] = orch
            rt = orch._runtimes["写手"]
            wt_dir, branch = orch._member_worktree(rt)
            (wt_dir / "feature.txt").write_text("from worktree\n", encoding="utf-8")
            note = orch._commit_member_worktree(rt)
            assert branch in note
            assert not (repo / "feature.txt").exists()

            chk = _rpc(ws, "team.worktree_check", {"session_id": sid}, mid="w1")
            assert chk["ok"], chk
            branches = chk["result"]["branches"]
            assert len(branches) == 1 and branches[0]["ahead_commits"] == 1
            assert "feature.txt" in branches[0]["files_changed"]

            mrg = _rpc(ws, "team.worktree_merge", {"session_id": sid, "member": "写手"}, mid="w2")
            assert mrg["ok"], mrg
            assert mrg["result"]["result"]["merged"] is True
        assert (repo / "feature.txt").read_text(encoding="utf-8") == "from worktree\n"


# ---------- P1: 双屏接力（v15 迁移 / 盲审模式 / 上限 / 约束 / 标记 / 交付汇总） ----------


async def test_relay_v14_to_v15_migration_and_summarize(home, monkeypatch):
    db_file = home / "v14.db"
    conn = sqlite3.connect(db_file)
    conn.executescript("""
        CREATE TABLE relay_pairs (
            id TEXT PRIMARY KEY, project_id INTEGER, main_session_id TEXT NOT NULL,
            peer_session_id TEXT NOT NULL, goal TEXT NOT NULL DEFAULT '',
            main_task TEXT NOT NULL DEFAULT '', peer_task TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL DEFAULT 'idle', current_side TEXT NOT NULL DEFAULT 'main',
            turn_no INTEGER NOT NULL DEFAULT 0, auto_alternate INTEGER NOT NULL DEFAULT 0,
            verify_handoff INTEGER NOT NULL DEFAULT 1, revision INTEGER NOT NULL DEFAULT 0,
            error_json TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL
        );
        CREATE TABLE relay_turns (
            pair_id TEXT NOT NULL, turn_no INTEGER NOT NULL, side TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'running', brief TEXT NOT NULL DEFAULT '',
            output TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
            started_at REAL NOT NULL, finished_at REAL NOT NULL DEFAULT 0,
            verify_state TEXT NOT NULL DEFAULT '', verify_attempts INTEGER NOT NULL DEFAULT 0,
            restatement TEXT NOT NULL DEFAULT '', verify_note TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (pair_id, turn_no)
        );
        PRAGMA user_version = 14;
    """)
    conn.execute(
        "INSERT INTO relay_pairs (id, main_session_id, peer_session_id, created_at, updated_at)"
        " VALUES ('oldp', 's1', 's2', 1.0, 1.0)"
    )
    conn.commit()
    conn.close()

    store = await SessionStore(db_file).connect()
    try:
        cur = await store._db.execute("PRAGMA user_version")
        assert int((await cur.fetchone())[0]) == SCHEMA_VERSION == 15
        pair = await store.relay_pair_get("oldp")
        assert pair["handoff_mode"] == "align"
        assert pair["max_turns"] == 0
        assert pair["shared_constraints"] == ""
        assert pair["seed_context"] == ""
        assert pair["final_summary"] == ""
    finally:
        await store.close()


def test_relay_dual_independent_review_constraints_markers_and_summarize(home, monkeypatch):
    class _SeqFake(Provider):
        name, model = "fake", "m1"

        def __init__(self, texts: list[str]) -> None:
            super().__init__()
            self._texts = list(texts)
            self.seen_prompts: list[str] = []

        async def stream(self, messages, tool_schemas, effort=None):
            last = messages[-1].text if messages else ""
            self.seen_prompts.append(last)
            txt = self._texts.pop(0) if self._texts else "done"
            yield ProviderTextDelta(txt)
            yield ProviderDone(stop_reason="end_turn", input_tokens=12, output_tokens=8)

    # main(turn1) -> main(sticky via [RELAY_CONTINUE]) -> peer(turn3 with [RELAY_DONE]) -> summarize
    prov = _SeqFake([
        "草稿第1轮：仍需继续 [RELAY_CONTINUE]",
        "草稿定版：提交给副屏复核",
        "复核完成：结论通过 [RELAY_DONE]",
        "【最终交付汇总】1. 核心改动完成；2. 无遗留风险。",
    ])
    app = create_app(working_dir=home / "proj", provider_name="fake", provider_factory=lambda: prov)
    negotiate_calls = []

    with TestClient(app) as client:
        backend = client.app.state.backend

        async def fake_neg(*args, **kwargs):
            negotiate_calls.append(True)
            return {"state": "passed", "attempts": 1, "restatement": "", "note": ""}

        monkeypatch.setattr(backend, "_relay_dual_negotiate", fake_neg)
        monkeypatch.setattr(server_app, "_client_is_local", lambda ws: True)

        with client.websocket_connect("/ws") as ws:
            ns = _rpc(ws, "session.new", {}, mid="ns")
            assert ns["ok"], ns
            sid = backend.session.id
            r = _rpc(ws, "relay.dual_run", {
                "session_id": sid,
                "goal": "设计并独立审查认证模块",
                "main_task": "编写实现",
                "peer_task": "独立审查漏洞",
                "auto_alternate": True,
                "handoff_mode": "independent_review",
                "max_turns": 6,
                "shared_constraints": "严禁修改对外 API 签名",
                "seed_context": "前置决定：使用 JWT HS256",
                "request_id": "req-run-1",
                "expected_revision": 0,
            }, mid="run1")
            assert r["ok"], r
            pair_id = r["result"]["pair"]["id"]
            # 等待 worker 跑到 [RELAY_DONE] 自动结束
            for _ in range(120):
                st = _rpc(ws, "relay.dual_get", {"pair_id": pair_id}, mid="g")
                p = st["result"]["pair"]
                if p["state"] == "idle" and p["turn_no"] >= 3:
                    break
                import time
                time.sleep(0.05)
            final = _rpc(ws, "relay.dual_get", {"pair_id": pair_id}, mid="g2")["result"]
            assert final["pair"]["turn_no"] == 3
            assert final["pair"]["state"] == "idle"
            assert final["pair"]["handoff_mode"] == "independent_review"
            assert final["turns"][0]["side"] == "main"
            assert final["turns"][1]["side"] == "main"  # sticky [RELAY_CONTINUE] 连续留在 main
            assert final["turns"][2]["side"] == "peer"
            assert not negotiate_calls  # 盲审复核跳过协商否定权

            # 验证共同约束注入双屏，且副屏首轮带入 seed_context
            assert "严禁修改对外 API 签名" in final["turns"][0]["brief"]
            assert "严禁修改对外 API 签名" in final["turns"][2]["brief"]
            assert "使用 JWT HS256" in final["turns"][2]["brief"]
            assert "盲审独立复核" in final["turns"][2]["brief"]

            # 验证交付汇总 RPC
            s_res = _rpc(ws, "relay.dual_summarize", {"pair_id": pair_id}, mid="sum1")
            assert s_res["ok"], s_res
            assert "最终交付汇总" in s_res["result"]["summary"]
            assert s_res["result"]["pair"]["final_summary"] == s_res["result"]["summary"]
