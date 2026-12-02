"""接力控制与运行期入口。

两段职责：
1. 配置草稿（``relaycfg.get/save``）——仅保存草稿，不创建任务/会话/工具/窗口；
2. 运行期（``relay.start/list/get/approve/pause/resume/stop``）——**无工具串行
   A/B**：固定 A/B 槽位角色、串行无环工作流，每个节点只发一次
   ``provider.stream(messages, [])`` 纯文本调用，**绝不**经 Agent / chat.send /
   hooks / MCP / 工具注册表；节点一旦请求工具即协议错误并暂停。

安全边界：所有运行期方法 local_only；状态变更走 store 的独立短写事务 +
request_id 幂等 + expected_revision CAS；任务按项目归属校验；provider 用
detached 构建（不改全局记账），自建 provider 用完即还，注入的共享 provider
不关。数据目录独占锁确保第二后端不打断活任务。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from pathlib import Path

from pydantic import ValidationError

from ...config import config_path, load_config, update_config_section
from ...core.context import estimate_tokens
from ...core.relay import (
    RELAY_TERMINAL_STATES,
    RelayConfig,
    RelayLimitError,
    RelayProtocolError,
    RelayWorkflow,
    build_node_messages,
    build_packet,
    compute_budget,
    packet_to_text,
    report_hash,
    run_node_text,
)
from ...core.worktree import _git as _wt_git
from ...core.worktree import is_git_repo
from ...messages import Message
from ...models.base import ProviderError
from ...security.gate import Decision, PermissionGate, normalize_decision
from ...tools.fs import WriteFileTool
from ...tools.shell import bg_processes_for_session

logger = logging.getLogger("skysheep.relay")

# 节点输出上限（字符）与交接包中各报告摘要保留长度
_RELAY_MAX_OUTPUT_CHARS = 200_000
_RELAY_SUMMARY_CHARS = 1200
_RELAY_RECENT_CONTEXT = 8
# 同进程内按「规范化库路径」的接力独占运行权注册表（跨进程另有文件锁）
_RELAY_LOCKS: dict[str, str] = {}

# 主副屏接力：副屏会话标题后缀（复用它判断「上次点接力留下的空副屏」）。
# 副屏完整标题随主屏会话名走：<主屏名> · 副屏；主屏会话还没有标题（未命名/
# 首轮未完）时退回固定名「接力 · 副屏」——同名空会话复用的判断按完整标题。
_RELAY_PEER_TITLE_SUFFIX = "副屏"
_RELAY_PEER_TITLE_FALLBACK = "接力 · 副屏"


def _relay_peer_title_for(main_title: str | None) -> str:
    main = (main_title or "").strip()
    if not main:
        return _RELAY_PEER_TITLE_FALLBACK
    # 接力自动短名「接力 · 主屏 · xxx」：只换侧别，避免再叠一个「 · 副屏」
    # 把本来已经缩短的名字又拉长
    if main.startswith("接力 · 主屏"):
        return main.replace("接力 · 主屏", "接力 · 副屏", 1)
    return f"{main} · {_RELAY_PEER_TITLE_SUFFIX}"


def _relay_short_goal(goal: str | None, limit: int = 14) -> str:
    """总任务的一行短摘录（会话名用）：压空白、截断带省略号。"""
    text = " ".join(str(goal or "").split())
    return text[:limit] + ("…" if len(text) > limit else "")

# 交接给下一轮时保留的上一轮输出长度（模型不需要全文，太长还会挤掉本轮预算）
_RELAY_DUAL_PREV_CHARS = 6000

# 交接复述核验（接力模式设计 §6 在 dual 工作台的最小落地）：自动交替换手前，
# 接收方先无工具复述、移交方再核验，服务端做结构校验，全不通过就暂停等人。
_RELAY_VERIFY_ATTEMPTS = 3        # 复述总次数（含首次）；驳回/格式错误/超时都计入
_RELAY_VERIFY_TIMEOUT = 90        # 单次复述或核验的模型调用超时（秒）
_RELAY_RESTATEMENT_MAX_CHARS = 4000
_RELAY_RESTATEMENT_SECTIONS = ("【目标】", "【已完成】", "【待办】", "【计划】", "【不确定】")
_RELAY_HANDOFF_MODES = frozenset({"align", "independent_review", "none"})
_RELAY_MAX_TURNS_LIMIT = 100
_RELAY_STICKY_LIMIT = 3
_RELAY_DONE_MARKER = "[RELAY_DONE]"
_RELAY_CONTINUE_MARKER = "[RELAY_CONTINUE]"


def _assistant_text_of(msg: dict) -> str:
    """assistant_message 事件负载的正文：Message.text 是属性不进
    model_dump，事件负载按 content 块取文本。"""
    return "".join(
        str(b.get("text") or "") for b in (msg.get("content") or [])
        if isinstance(b, dict) and b.get("type") == "text"
    )


class RelaySettingsMixin:
    # ---- 配置草稿（原有） ----

    def relay_settings(self) -> dict:
        # 每次从盘读取，重连/重启不会依赖页面或 backend 的临时草稿。
        cfg = load_config()
        self.cfg = cfg
        return {
            "config": cfg.relay.model_dump(mode="json"),
            "status": "draft",
            "capabilities": {"configuration": True, "execution": False, "native_windows": False},
        }

    async def save_relay_settings(self, params: dict) -> dict:
        """先由权限门准备一次确认，再保存服务端封存的配置；失败不更新内存。"""
        pending = getattr(self, "_relay_config_permissions", None)
        if pending is None:
            pending = self._relay_config_permissions = {}
        now = time.monotonic()
        for key, (expires, permission, _draft) in list(pending.items()):
            if expires <= now:
                permission.resolve(Decision.DENY)
                pending.pop(key)

        permission_id = params.get("permission_id")
        if permission_id is not None:
            if not isinstance(permission_id, str) or permission_id not in pending:
                raise ValueError("relay_permission_expired：保存确认已失效，请重新读取配置")
            _expires, permission, draft = pending.pop(permission_id)
            decision = normalize_decision(params.get("decision"))
            # 配置保存不创建永久白名单，只接受本次确认。
            permission.resolve(Decision.ALLOW_ONCE if decision == Decision.ALLOW_ONCE else Decision.DENY)
            if await permission.wait() != Decision.ALLOW_ONCE:
                return {"saved": False, **self.relay_settings()}
            cfg = load_config()
            if cfg.relay.revision != draft.revision:
                raise ValueError("relay_conflict：配置已更新，请重新读取后保存")
            self._validate_relay_providers(draft, cfg)
            draft = draft.model_copy(update={"revision": draft.revision + 1})
            update_config_section("relay", draft.model_dump(mode="json"))
            return {"saved": True, **self.relay_settings()}

        if set(params) != {"config"}:
            raise ValueError("relay_invalid：请提供完整 config 或保存确认")
        if len(json.dumps(params["config"], ensure_ascii=False)) > 128000:
            raise ValueError("relay_invalid：配置过大")
        try:
            draft = RelayConfig.model_validate(params["config"])
        except ValidationError as exc:
            raise ValueError(
                "relay_invalid_or_unsupported：配置无效；本版仅支持无工具 propose 串行草稿，"
                "不支持执行、分叉、汇合或循环。详情：" + str(exc)
            ) from exc
        cfg = load_config()
        if draft.revision != cfg.relay.revision:
            raise ValueError("relay_conflict：配置已更新，请重新读取后保存")
        self._validate_relay_providers(draft, cfg)
        if len(pending) >= 16:
            raise ValueError("relay_busy：待确认过多，请稍后重试")
        # 独立默认门，不继承聊天的完全访问档或项目白名单。
        gate = PermissionGate()
        permission = await gate.authorize(WriteFileTool(), {
            "path": str(config_path()),
            "content": json.dumps({"relay": draft.model_dump(mode="json")}, ensure_ascii=False, indent=2),
        })
        if permission is None:
            raise RuntimeError("relay_permission_error：配置保存未产生确认")
        pending[permission.request_id] = (now + 300, permission, draft)
        return {
            "needs_confirm": True, "permission_id": permission.request_id,
            "message": "将更新本机接力配置草稿；不会启动任务或打开窗口。此设置写入不提供会话回滚。",
            "config": draft.model_dump(mode="json"),
        }

    @staticmethod
    def _validate_relay_providers(draft, cfg) -> None:
        for slot in draft.slots.values():
            if slot.provider and slot.provider not in cfg.providers:
                raise ValueError("relay_invalid：槽位引用了未配置的模型服务")

    # ================= 主副屏交替（2026-10-18 语义修订） =================
    #
    # 适用场景：发布方案 → 执行 → 反馈这类需要两个分工不同的 Agent 交替推进
    # 的任务。主屏 = 用户当前会话，副屏 = 绑定的另一个正常会话；每一次「执行」
    # 让当前轮到的一方跑**完整的一轮正常对话**（Agent / 工具 / 权限门 / 检查点
    # 全部照常），跑完把轮次记进 relay_turns，并把「轮到谁」交给对方。
    #
    # 与上面的无工具串行 A/B 的根本区别：那一版不碰会话、不执行工具；这一版
    # 刻意走 chat 管道，两屏都是真实对话界面，产出直接留在会话历史里。

    def _relay_dual_state(self) -> dict:
        st = getattr(self, "_relay_dual_runtime", None)
        if st is None:
            st = self._relay_dual_runtime = {
                "workers": {},  # pair_id -> asyncio.Task（强引用）
                "current": {},  # pair_id -> {turn_no, side, session_id}
                # pair_id -> asyncio.Lock：run/stop 的「查重 → 状态提交」是
                # check-then-act，并发下必须串行化（否则同一 request_id 会
                # 一方成功一方报冲突，且 stop 可能与 run 交错改状态）
                "locks": {},
                # 首次创建 pair 的「查重 → 建行」实例级串行锁（全局一把，
                # 见 _relay_dual_create_lock）
                "create_lock": asyncio.Lock(),
                # pair_id -> 一次性人工交接确认：复述核验失败暂停后，用户点
                # 「执行」表示「我看过、按这个交接继续」，下一道交接门跳过协商
                "manual_handoff": set(),
                # pair_id -> 下一轮附言（A4）：用户在看板上写的一句微调指令，
                # 随下一次换手的 brief 注入一轮、注入即清空。刻意不落库：这是
                # 短命的运运行期意图，为它升库版本（v14）不划算；重启后清空
                # 由面板文案如实说明。上限 2000 字符（避免把 brief 撑爆）。
                "next_notes": {},
            }
        return st

    async def _emit_local_frame(self, frame: dict) -> None:
        """把接力事件广播给本机在线连接（过滤掉只允许聊天的远端连接）。"""
        emitters = list(getattr(self, "ws_emitters", []))
        connections = list(getattr(self, "ws_connections", []))
        if connections:
            local_ids = {id(c.get("emit")) for c in connections if c.get("local")}
            emitters = [w for w in emitters if id(w) in local_ids]
        for ws_emit in emitters:
            try:
                await ws_emit(frame)
            except Exception:  # noqa: BLE001 - 单个连接失败不影响其余
                pass

    def _apply_next_note(self, pair_id: str, raw_note: object) -> str:
        """写入或清空双屏接力下一轮附言（A4）。"""
        note = str(raw_note or "").strip()[:2000]
        notes = self._relay_dual_state()["next_notes"]
        if note:
            notes[pair_id] = note
        else:
            notes.pop(pair_id, None)
        return note

    async def _relay_dual_emit(self, frame: dict) -> None:
        """把接力轮的对话事件广播给本机在线连接（与 _relay_broadcast 同口径）。"""
        await self._emit_local_frame(frame)

    async def _relay_dual_broadcast(self, snapshot: dict) -> None:
        await self._relay_dual_emit({"kind": "relay_pair_state", "relay": snapshot})

    async def _relay_dual_owned(self, pair_id: str) -> dict:
        if self.store is None:
            raise RuntimeError("relay_unavailable：存储不可用")
        pair = await self.store.relay_pair_get(pair_id)
        if pair is None:
            raise ValueError("relay_not_found：接力任务不存在")
        # 归属跟随主屏会话：项目会话必须与当前项目一致；快聊没有项目归属，
        # 与快聊会话本身一样可在任意当前项目下本地操作——否则用户切一下项目
        # （或重启恢复 active_project）就让已存在的接力变成 relay_not_found，
        # 看板点执行毫无反应（2026-11-14 实例：pair=None、当前项目=engine）。
        main = await self.store.get_session(pair["main_session_id"])
        owner_pid = main.project_id if main is not None else pair["project_id"]
        if owner_pid is not None and owner_pid != self._cur_project_id():
            # 不区分「不存在/不属本项目」，避免给枚举探测提供区分信号
            raise ValueError("relay_not_found：接力任务不存在")
        return pair

    async def _relay_dual_payload(self, snapshot: dict) -> dict:
        """对外返回：快照 + 主/副屏会话的名字。"""
        pair = snapshot["pair"]
        main = await self.store.get_session(pair["main_session_id"])
        peer = await self.store.get_session(pair["peer_session_id"])
        return {
            **snapshot,
            "main": {"id": main.id, "title": main.title} if main else None,
            "peer": {"id": peer.id, "title": peer.title} if peer else None,
            "next_note": self._relay_dual_state()["next_notes"].get(pair["id"], ""),
        }

    async def relay_sync_peer_title(
        self, main_session_id: str, main_title: str, old_main_title: str | None = None,
    ) -> None:
        """主屏会话改名后，把它在飞的接力副屏标题一并对齐（<主屏名> · 副屏）。

        rename_session 与 _auto_title 都走这里：用户手改与首轮自动标题都算
        「主屏有了名字」。两条路径——已绑 pair 的副屏按 pair 改（只动非终态；
        历史 pair 的副屏可能已删/已改名，不追改）；「点过接力但还没跑第一轮」
        的孤儿副屏按旧名推导改（old_main_title 是改名前主屏名，副屏名是从它
        推导的；否则它 stranded 在旧名上，下次按新名建副屏会多出一条空会话）。
        整段走 _relay_dual_create_lock 与「查重 → 建副屏 → 建行」串行化：改名
        联动若插进 relay_dual_run 的查空窗口，新 pair 会绑到一条正被改名的
        副屏上。失败完全静默——副屏命名是展示层的事，绝不影响改名主流程。
        广播 session_updated 让本机其它连接（分屏列/侧栏）同步。
        """
        if self.store is None:
            return
        try:
            async with self._relay_dual_create_lock():
                title = _relay_peer_title_for(main_title)
                renamed: set[str] = set()
                # 孤儿副屏按主屏会话自己的项目找：快聊主屏（project_id=None）
                # 的副屏也在快聊里，拿当前项目去找会漏掉它、改名后误建新副屏
                main = await self.store.get_session(main_session_id)
                owner_pid = (main.project_id if main is not None
                             else self._cur_project_id())
                pairs = await self.store.relay_pairs_by_session(main_session_id)
                peer_ids = {
                    p["peer_session_id"] for p in pairs
                    if p["main_session_id"] == main_session_id
                    and p["state"] not in ("stopped", "completed")
                    and p["peer_session_id"]
                }
                for peer_id in peer_ids:
                    await self.store.set_title(peer_id, title)
                    renamed.add(peer_id)
                # 孤儿副屏：旧名按「上一任主屏名推导的副屏名」逐个追；固定兜底名
                # （点接力时主屏还没标题）也在候选里。已被 pair 路径改过的不动。
                seen_main_titles = [old_main_title] if old_main_title else []
                seen_main_titles.append(_RELAY_PEER_TITLE_FALLBACK.rsplit(" · ", 1)[0])
                for prev_main in dict.fromkeys(seen_main_titles):
                    if not prev_main:
                        continue
                    old_peer = _relay_peer_title_for(prev_main)
                    if old_peer == title:
                        continue
                    orphans = await self.store.relay_rename_orphan_peers(
                        owner_pid, old_peer, title,
                    )
                    renamed.update(orphans)
            for peer_id in renamed:
                for ws_emit in list(self.ws_emitters):
                    try:
                        await ws_emit({"kind": "session_updated",
                                       "session_id": peer_id, "title": title})
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001 - 副屏改名联动失败不影响主流程
            pass

    async def _relay_normalize_main_title(self, session, goal: str) -> None:
        """把接力主屏的自动长标题收成短名：接力 · 主屏 · <总任务摘录>。

        只动两类自动名：空标题（新会话第一句话就是接力指令）与旧版从指令
        首 40 字截出来的「【接力 · 主屏】总任务…」；用户自己起的名字原样保留。
        改名后联动副屏（绑定中的与还没绑 pair 的空副屏），避免侧栏出现
        「【接力 · 主屏】总任务：…你这一轮的任务：… · 副屏」这种超长名字。

        调用方必须不在 _relay_dual_create_lock 内：relay_sync_peer_title 自己要
        拿这把锁（relay_dual_run 在锁外先调一次，锁内只做 pair 查重/建行）。
        """
        old = (session.title or "").strip()
        if old and not old.startswith("【接力"):
            return
        short = _relay_short_goal(goal)
        if not short:
            return
        title = f"接力 · 主屏 · {short}"
        if title == old:
            return
        await self.store.set_title(session.id, title)
        session.title = title  # 就地更新：后续推导副屏名用新主屏名
        for ws_emit in list(self.ws_emitters):
            try:
                await ws_emit({"kind": "session_updated",
                               "session_id": session.id, "title": title})
            except Exception:  # noqa: BLE001 - 广播失败不影响命名
                pass
        await self.relay_sync_peer_title(session.id, title, old)

    # ---- RPC：open / save / get / run / stop ----

    async def relay_dual_open(self, params: dict) -> dict:
        """点开接力页：返回这个主屏会话最近一次的接力。

        create_peer=False（面板自动加载）时只复用已存在的副屏会话，没有就返回
        peer=None——不能因为「启动时右侧恰好停在接力标签」就在用户没点接力时
        凭空建一条空会话；点左侧「接力」会带 create_peer=True。
        """
        self._relay_reject_unknown(params, ("session_id", "create_peer"))
        session_id = self._relay_str(params, "session_id", maxlen=64)
        session = await self._get_owned_session(session_id, local=True)
        # 仍走归属校验（跨项目会话直接拒绝）；返回值只用于 pair 创建，这里不需要
        await self._relay_session_project(session)
        pair = await self.store.relay_pair_latest(session_id)
        if pair is not None:
            # 旧版留下的超长自动名（【接力 · 主屏】总任务…）在这里顺手收短；
            # 必须在 create_lock 之外调用（relay_sync_peer_title 自己要拿锁）。
            await self._relay_normalize_main_title(session, pair["goal"])
        peer = None
        snapshot = None
        async with self._relay_dual_create_lock():
            pair = await self.store.relay_pair_latest(session_id)
            if pair is not None:
                peer = await self.store.get_session(pair["peer_session_id"])
            if peer is None:
                # 副屏必须和主屏同项目：快聊主屏的副屏也留在快聊（fast-talk 工作
                # 目录），不能因为「快聊按当前项目收编」就落进另一个项目里跑
                peer = await self.store.relay_peer_session(
                    session.project_id, _relay_peer_title_for(session.title),
                    create=bool(params.get("create_peer")),
                    exclude_pair_id=pair["id"] if pair else None,
                )
                if peer is not None and pair is not None:
                    await self.store.relay_pair_update(
                        pair["id"], {"peer_session_id": peer.id}, bump=False
                    )
            if pair is not None:
                snapshot = await self.store.relay_pair_snapshot(pair["id"])
        payload = (
            await self._relay_dual_payload(snapshot) if snapshot else
            {
                "pair": None,
                "turns": [],
                "main": {"id": session.id, "title": session.title},
                "peer": {"id": peer.id, "title": peer.title} if peer else None,
            }
        )
        payload["locked"] = self._relay_state()["locked"]
        return payload

    def _relay_extract_pair_fields(self, params: dict) -> dict:
        """从 relay.dual_save / relay.dual_run 统一提取并校验可更新字段。"""
        fields: dict = {}
        for key, limit in (
            ("goal", 8000),
            ("main_task", 4000),
            ("peer_task", 4000),
            ("shared_constraints", 4000),
            ("seed_context", 4000),
        ):
            if key in params:
                fields[key] = self._relay_str(params, key, required=False, maxlen=limit)
        if "auto_alternate" in params:
            fields["auto_alternate"] = bool(params.get("auto_alternate"))
        if "max_turns" in params:
            raw_turns = params.get("max_turns")
            try:
                val = int(0 if raw_turns is None else raw_turns)
            except (TypeError, ValueError) as exc:
                raise ValueError("relay_invalid：max_turns 必须是整数") from exc
            fields["max_turns"] = max(0, min(val, _RELAY_MAX_TURNS_LIMIT))
        if "handoff_mode" in params:
            mode = str(params.get("handoff_mode") or "").strip()
            if mode not in _RELAY_HANDOFF_MODES:
                raise ValueError(
                    "relay_invalid：handoff_mode 只能是 align / independent_review / none"
                )
            fields["handoff_mode"] = mode
            fields["verify_handoff"] = (mode == "align")
        elif "verify_handoff" in params:
            vh = bool(params.get("verify_handoff"))
            fields["verify_handoff"] = vh
            fields["handoff_mode"] = "align" if vh else "none"
        return fields

    async def _relay_extract_seed_context(self, session_id: str) -> str:
        """为主屏生成前置对话摘要，供副屏首轮快速对齐背景（纯文本摘录，不含图片）。"""
        if self.store is None:
            return ""
        try:
            msgs = await self.store.load_messages(session_id)
        except Exception:  # noqa: BLE001
            msgs = []
        lines: list[str] = []
        for m in (msgs or [])[-8:]:
            role = getattr(m, "role", "") or (m.get("role") if isinstance(m, dict) else "")
            txt = getattr(m, "text", "") if hasattr(m, "text") else (
                m.get("content", "") if isinstance(m, dict) else ""
            )
            if not isinstance(txt, str):
                txt = str(txt or "")
            txt = " ".join(txt.split()).strip()
            if not txt or role not in ("user", "assistant"):
                continue
            prefix = "用户" if role == "user" else "主屏助手"
            lines.append(f"- {prefix}：{txt[:220]}{'…' if len(txt) > 220 else ''}")
        return "\n".join(lines)[:1800]

    def _relay_workspace_changes_hint(self, main_session_id: str) -> str:
        """只读读取当前工作区的 git status/diff 摘要（非 git 仓库返回空串）。"""
        rt = getattr(self, "runtimes", {}).get(main_session_id)
        wdir = getattr(getattr(rt, "agent", None), "working_dir", None)
        if wdir is None and hasattr(self, "agent"):
            wdir = getattr(self.agent, "working_dir", None)
        if wdir is None:
            return ""
        root = Path(wdir)
        if not is_git_repo(root):
            return ""
        try:
            st = _wt_git(["status", "--short"], cwd=root)
            if st.returncode != 0 or not (st.stdout or "").strip():
                return ""
            diff = _wt_git(["diff", "--stat", "HEAD"], cwd=root)
            chunks = ["git status --short:\n" + "\n".join((st.stdout or "").splitlines()[:25])]
            if diff.returncode == 0 and (diff.stdout or "").strip():
                chunks.append("git diff --stat:\n" + "\n".join((diff.stdout or "").splitlines()[:20]))
            return "\n".join(chunks)[:1200]
        except Exception:  # noqa: BLE001
            return ""

    async def relay_dual_save(self, params: dict) -> dict:
        """保存总任务 / 两屏任务 / 交替规则 / 交接模式与约束（只改内容，不推进 revision）。

        另收 next_note（A4 下一轮附言）：不落库、只存运行期，随下一次换手注入
        一轮即清空（见 `_relay_dual_state()["next_notes"]`）。
        """
        self._relay_reject_unknown(
            params, ("pair_id", "goal", "main_task", "peer_task", "auto_alternate",
                     "verify_handoff", "handoff_mode", "max_turns",
                     "shared_constraints", "seed_context", "auto_seed_context",
                     "next_note")
        )
        pair_id = self._relay_str(params, "pair_id", maxlen=64)
        pair = await self._relay_dual_owned(pair_id)
        fields = self._relay_extract_pair_fields(params)
        if params.get("auto_seed_context") and "seed_context" not in fields:
            fields["seed_context"] = await self._relay_extract_seed_context(
                pair["main_session_id"]
            )
        note = None
        if "next_note" in params:
            note = self._apply_next_note(pair_id, params.get("next_note"))
        if not fields and note is None:
            raise ValueError("relay_invalid：没有可保存的字段")
        if fields:
            snapshot = await self.store.relay_pair_update(pair_id, fields, bump=False)
        else:
            snapshot = await self.store.relay_pair_snapshot(pair_id)
        if snapshot is None:
            raise ValueError("relay_not_found：接力任务不存在")
        await self._relay_dual_broadcast(snapshot)
        return await self._relay_dual_payload(snapshot)

    async def relay_dual_get(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("pair_id",))
        pair_id = self._relay_str(params, "pair_id", maxlen=64)
        await self._relay_dual_owned(pair_id)
        snapshot = await self.store.relay_pair_snapshot(pair_id)
        if snapshot is None:
            raise ValueError("relay_not_found：接力任务不存在")
        payload = await self._relay_dual_payload(snapshot)
        payload["locked"] = self._relay_state()["locked"]
        return payload

    async def relay_dual_run(self, params: dict) -> dict:
        """执行当前轮到的一方：一轮完整 Agent 对话；完成后把轮次交给对方。"""
        self._relay_reject_unknown(
            params,
            ("session_id", "pair_id", "goal", "main_task", "peer_task",
             "auto_alternate", "verify_handoff", "handoff_mode", "max_turns",
             "shared_constraints", "seed_context", "auto_seed_context",
             "request_id", "expected_revision", "next_note"),
        )
        self._require_relay_lock()
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        session_id = self._relay_str(params, "session_id", maxlen=64)
        session = await self._get_owned_session(session_id, local=True)
        project_id = await self._relay_session_project(session)

        # 接力主屏的自动长标题先收短（只有空标题/旧版【接力…名会动），副屏名
        # 一并对齐。必须在 create_lock 之外：relay_sync_peer_title 自己要拿锁。
        title_goal = str(params.get("goal") or "").strip()
        if not title_goal:
            latest = await self.store.relay_pair_latest(session_id)
            title_goal = str((latest or {}).get("goal") or "")
        await self._relay_normalize_main_title(session, title_goal)

        # 「查重 → 建行 / 换绑副屏」是 check-then-act，并发下必须串行化（先例：
        # 串行路径 relay_start 的 _relay_start_lock）：relay_pair_latest 与
        # relay_pair_create 之间隔着 relay_peer_session 等多个 await，两个并发
        # 首次启动（两窗口同点执行）都可能在「查无 pair」处放行，各自建出一条
        # pair——之后双 worker 交替空转、token 翻倍。首次创建本就该全局串行，
        # 实例级单把锁护住整段即可，不覆盖下面的模型调用。
        extracted = self._relay_extract_pair_fields(params)
        if params.get("auto_seed_context") and "seed_context" not in extracted:
            extracted["seed_context"] = await self._relay_extract_seed_context(session_id)
        async with self._relay_dual_create_lock():
            pair: dict | None = None
            if params.get("pair_id"):
                pair_id = self._relay_str(params, "pair_id", maxlen=64)
                pair = await self._relay_dual_owned(pair_id)
                if pair["main_session_id"] != session_id:
                    raise ValueError("relay_forbidden：这个接力不属于当前会话")
            else:
                pair = await self.store.relay_pair_latest(session_id)
            if pair is None:
                # 副屏沿用主屏会话自己的项目（快聊→快聊），pair 仍按当前项目
                # 收编以保留归属校验——副屏不允许因此跑到另一个项目的工作目录
                peer = await self.store.relay_peer_session(
                    session.project_id, _relay_peer_title_for(session.title)
                )
                # 全新 pair：任何被占用的副屏都不复用（relay_peer_session 默认排他）
                created = await self.store.relay_pair_create({
                    "id": uuid.uuid4().hex,
                    "project_id": project_id,
                    "main_session_id": session_id,
                    "peer_session_id": peer.id,
                    "goal": extracted.get("goal", ""),
                    "main_task": extracted.get("main_task", ""),
                    "peer_task": extracted.get("peer_task", ""),
                    "auto_alternate": extracted.get("auto_alternate", False),
                    "verify_handoff": extracted.get("verify_handoff", True),
                    "handoff_mode": extracted.get("handoff_mode", "align"),
                    "max_turns": extracted.get("max_turns", 0),
                    "shared_constraints": extracted.get("shared_constraints", ""),
                    "seed_context": extracted.get("seed_context", ""),
                    "state": "idle",
                    "current_side": "main",
                })
                pair = created["pair"]
            elif await self.store.get_session(pair["peer_session_id"]) is None:
                # 副屏会话被用户删了：换一个新的副屏再跑，别把消息写进不存在的会话
                peer = await self.store.relay_peer_session(
                    session.project_id, _relay_peer_title_for(session.title),
                    exclude_pair_id=pair["id"]
                )
                await self.store.relay_pair_update(
                    pair["id"], {"peer_session_id": peer.id}, bump=False
                )
                pair = await self.store.relay_pair_get(pair["id"]) or pair

        async with self._relay_dual_lock(pair["id"]):
            return await self._relay_dual_run_locked(
                params, pair, request_id, expected_revision, extracted
            )

    async def _relay_dual_run_locked(
        self, params: dict, pair: dict, request_id: str, expected_revision: int,
        extracted: dict | None = None,
    ) -> dict:
        pair_id = pair["id"]
        # 锁内复读最新快照：避免锁外读取在等锁期间被并发 run/stop 推旧导致误校验
        fresh_pair = await self.store.relay_pair_get(pair_id)
        if fresh_pair is None:
            raise ValueError("relay_not_found：接力任务不存在")
        pair = fresh_pair
        # 幂等：同一 request_id 重复执行返回同一份快照，不重复开轮
        replay = await self.store.relay_action_get(f"dual:{pair_id}", request_id)
        if replay is not None:
            return {**replay, "replayed": True}
        if pair["state"] == "running":
            raise ValueError("relay_busy：正在执行，等这一轮结束或先点中断")
        # expected_revision=0 是显式值（与 store 层 is not None 同口径）：
        # 传 0 也要校验，pair 被 worker 抬升后陈旧客户端必须刷新
        if expected_revision is not None and int(pair["revision"]) != expected_revision:
            raise ValueError("relay_conflict：接力状态已更新，请刷新后再执行")

        fields = dict(extracted) if extracted is not None else self._relay_extract_pair_fields(params)
        goal = str(fields.get("goal", pair["goal"]) or "").strip()
        main_task = str(fields.get("main_task", pair["main_task"]) or "").strip()
        peer_task = str(fields.get("peer_task", pair["peer_task"]) or "").strip()
        if not goal:
            raise ValueError("relay_invalid：请先填写总任务")
        if not main_task:
            raise ValueError("relay_invalid：请先填写主屏每一轮做什么")
        if not peer_task:
            raise ValueError("relay_invalid：请先填写副屏每一轮做什么")
        fields.update({"goal": goal, "main_task": main_task, "peer_task": peer_task})
        fields["state"] = "running"
        fields["error"] = {}
        snapshot = await self.store.relay_pair_update(
            pair_id, fields, expect_states=("idle", "paused", "interrupted"),
            expected_revision=pair["revision"],
        )
        if snapshot is None:
            raise ValueError("relay_conflict：接力状态已更新，请刷新后再执行")
        # 仅在 CAS 提交成功后才修改内存运行期标记，避免冲突失败污染状态
        if "next_note" in params:
            self._apply_next_note(pair_id, params.get("next_note"))
        if (pair.get("error") or {}).get("code") == "relay_verification_failed":
            self._relay_dual_state()["manual_handoff"].add(pair_id)
        self._relay_dual_spawn(pair_id)
        await self.store.relay_action_put(f"dual:{pair_id}", request_id, "run", snapshot)
        await self._relay_dual_broadcast(snapshot)
        return await self._relay_dual_payload(snapshot)

    async def relay_dual_summarize(self, params: dict) -> dict:
        """为当前双屏接力生成结构化交付汇总并持久化到 pair.final_summary。"""
        self._relay_reject_unknown(params, ("pair_id",))
        pair_id = self._relay_str(params, "pair_id", maxlen=64)
        pair = await self._relay_dual_owned(pair_id)
        snapshot = await self.store.relay_pair_snapshot(pair_id)
        if snapshot is None:
            raise ValueError("relay_not_found：接力任务不存在")
        turns = [t for t in (snapshot.get("turns") or []) if (t.get("output") or "").strip()]
        if not turns:
            raise ValueError("relay_invalid：还没有可汇总的轮次产出")

        built = self._relay_dual_side_provider(pair["main_session_id"])
        if built is None:
            raise RuntimeError("relay_provider_error：主屏模型服务不可用，无法生成交付汇总")
        provider, owned = built
        try:
            turn_blocks = []
            for t in turns[-12:]:
                side_lbl = "副屏" if t.get("side") == "peer" else "主屏"
                excerpt = str(t.get("output") or "").strip()[:1200]
                turn_blocks.append(
                    f"### 第 {t.get('turn_no')} 轮（{side_lbl} / {t.get('status')}）\n{excerpt}"
                )
            ws_hint = self._relay_workspace_changes_hint(pair["main_session_id"])
            constraints_txt = str(pair.get("shared_constraints") or "").strip()
            parts = [
                f"总任务：{pair.get('goal', '').strip()}",
                f"共同约束：{constraints_txt}" if constraints_txt else "",
                "## 各轮接力产出\n\n" + "\n\n".join(turn_blocks),
                f"## 当前工作区改动概览\n{ws_hint}" if ws_hint else "",
                "请输出一份简洁、可交付的最终总结，包含：1）最终结论与关键交付物；2）仍待人工确认或未解决事项；3）建议下一步。",
            ]
            res = await run_node_text(
                provider,
                [
                    Message.system(_NO_TOOL_SYSTEM),
                    Message.user("\n\n".join(p for p in parts if p)),
                ],
                timeout_s=_RELAY_VERIFY_TIMEOUT,
                max_output_chars=_RELAY_RESTATEMENT_MAX_CHARS * 2,
            )
            summary = str(res.get("text") or "").strip()
            if not summary:
                raise RuntimeError("relay_error：汇总未产出内容")
            u = res.get("usage") or {}
            in_t, out_t = int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
            if (in_t or out_t) and self.store is not None:
                try:
                    pname, pmodel = self._session_effective_model(pair["main_session_id"])
                    if pname:
                        await self.store.add_usage(pair["main_session_id"], pname, pmodel, in_t, out_t)
                except Exception:  # noqa: BLE001
                    pass
        finally:
            if owned:
                await _safe_aclose(provider)

        updated = await self.store.relay_pair_update(
            pair_id, {"final_summary": summary}, bump=False,
        )
        final_snap = updated or snapshot
        await self._relay_dual_broadcast(final_snap)
        payload = await self._relay_dual_payload(final_snap)
        payload["summary"] = summary
        return payload

    async def relay_dual_stop(self, params: dict) -> dict:
        """中断：取消正在跑的那一轮（连同其中正在执行的工具），任务停在可继续处。"""
        self._relay_reject_unknown(
            params, ("pair_id", "request_id", "expected_revision")
        )
        self._require_relay_lock()
        pair_id = self._relay_str(params, "pair_id", maxlen=64)
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        # 与 run 同一把按 pair 的锁：校验归属、读最新 pair、停 worker 全程串行
        async with self._relay_dual_lock(pair_id):
            pair = await self._relay_dual_owned(pair_id)
            return await self._relay_dual_stop_locked(
                pair, request_id, expected_revision
            )

    async def _relay_dual_stop_locked(
        self, pair: dict, request_id: str, expected_revision: int,
    ) -> dict:
        pair_id = pair["id"]
        replay = await self.store.relay_action_get(f"dual-stop:{pair_id}", request_id)
        if replay is not None:
            return {**replay, "replayed": True}
        if expected_revision is not None and int(pair["revision"]) != expected_revision:
            raise ValueError("relay_conflict：接力状态已更新，请刷新后再中断")

        st = self._relay_dual_state()
        current = st["current"].get(pair_id)
        if current and await self._relay_pair_turn_in_flight(pair_id, current):
            self.cancel_run(current["session_id"])
        task = st["workers"].get(pair_id)
        if task is not None and not task.done():
            task.cancel()
            try:
                await asyncio.wait_for(task, timeout=3.0)
            except (TimeoutError, asyncio.CancelledError):
                pass
            except Exception:  # noqa: BLE001 - 收尾异常不影响中断本身
                pass
        snapshot = await self.store.relay_pair_snapshot(pair_id)
        if snapshot is not None:
            # worker 被取消后通常已把本轮记成 cancelled、状态落到 idle；
            # 手动中断要显示成「已中断」，所以这里把 cancelled 的收尾统一
            # 抬成 paused（仍可点执行继续）。若本轮恰好已成功完成（最后一条
            # turn 是 done），保持 idle——不能把刚跑完的任务误标成中断。
            turns = snapshot.get("turns") or []
            last = turns[-1] if turns else None
            if snapshot["pair"]["state"] == "running" or (
                last is not None and last["status"] == "cancelled"
            ):
                updated = await self.store.relay_pair_update(
                    pair_id,
                    {"state": "paused",
                     "error": {"code": "relay_paused", "message": "已手动中断"}},
                    expect_states=("idle", "running"),
                )
                if updated is not None:
                    snapshot = updated
        if snapshot is None:
            raise ValueError("relay_not_found：接力任务不存在")
        await self.store.relay_action_put(f"dual-stop:{pair_id}", request_id, "stop", snapshot)
        await self._relay_dual_broadcast(snapshot)
        return await self._relay_dual_payload(snapshot)

    async def _relay_pair_turn_in_flight(self, pair_id: str, current: dict) -> bool:
        """st["current"] 登记的那一轮现在是否真的在跑。

        current 在轮间隙不清零（默认开核验的自动交替下，交接协商窗口可达数
        分钟），此刻按它调 session 级 cancel_run 会无差别取消用户自己在同一
        会话在飞的新消息轮（对抗审查：stop 与级联收敛两处）。取消前以库为准
        核对：最新 turn 仍为 running 且轮号、侧位与登记一致才允许取消；
        「接力轮真在跑」的既有中断语义（running 轮上 stop 可取消）不变。
        """
        try:
            latest = await self.store.relay_pair_latest_turn(pair_id)
        except Exception:  # noqa: BLE001 - 查不了按不在跑处理：宁可不取消
            return False
        if latest is None:
            return False
        return (latest["status"] == "running"
                and int(latest["turn_no"]) == int(current["turn_no"])
                and latest["side"] == current["side"])

    # ---- worker ----

    def _relay_dual_create_lock(self) -> asyncio.Lock:
        """实例级串行化 dual 首次创建的「查重 → 建行」临界区（全局一把）。

        relay_pair_latest / relay_peer_session / relay_pair_create 是多次独立
        IO，两个并发首次启动（两窗口同点执行）都可能在「查无 pair」处放行，
        各自建出一条 pair——之后双 worker 交替空转、token 翻倍、面板状态跳变
        （relay_pairs 无唯一约束可拦）。首次创建本就该全局串行，单把锁护住
        整段（含副屏换绑）即可，不覆盖模型调用。先例：串行路径 relay_start
        的 _relay_start_lock。
        """
        return self._relay_dual_state()["create_lock"]

    def _relay_dual_lock(self, pair_id: str):
        """按 pair 串行化 run/stop 的「查重 → 状态提交」临界区（不覆盖模型调用）。"""
        st = self._relay_dual_state()
        lock = st["locks"].get(pair_id)
        if lock is None:
            lock = st["locks"][pair_id] = asyncio.Lock()
        return lock

    def _relay_dual_spawn(self, pair_id: str) -> None:
        st = self._relay_dual_state()
        existing = st["workers"].get(pair_id)
        if existing is not None and not existing.done():
            return
        worker = asyncio.create_task(self._relay_dual_worker(pair_id))

        def _done(t: asyncio.Task) -> None:
            # 双保险（对齐串行 _relay_spawn 的 done-callback）：异常必须
            # 有人取回（防「Task exception was never retrieved」），注册表
            # 清理由 worker 自己的 finally 做（stop 超时后可能有后继 worker）
            if not t.cancelled() and t.exception() is not None:
                logger.warning("接力 worker 异常退出（%s）：%s",
                               pair_id, t.exception())

        worker.add_done_callback(_done)
        st["workers"][pair_id] = worker

    async def _relay_dual_worker(self, pair_id: str) -> None:
        st = self._relay_dual_state()
        turn_no = 0
        sid = ""
        # 轮内 token 计量（本次 worker 存活期累计，来源=轮次 emits 的 usage
        # 事件）：配合轮次上限做「无上限空转烧预算」的兜底（§4，对齐串行
        # _relay_run_node 的 max_steps / token_budget 既有机制）
        run_usage = {"in": 0, "out": 0}
        # 本轮产出桶（每轮 send 前 clear）：捕获只属于本轮的 assistant 正文
        turn_out: list[str] = []
        # 本轮 TurnFinished 收尾信息：到迭代上限时不能只看「最后一条 assistant
        # 正文」——最后一轮常常是纯 todo_write/工具调用（正文 0 字），会把
        # 「跑满 40 轮」误报成「没有产出文本」（2026-11-10 用户实例）。
        # error：本轮引擎级错误（模型 403/断网等），空产出时据此报真因——
        # 否则上游拒绝会被统一写成「没有产出文本」，用户查不出是 Key/网关的问题。
        turn_stop = {"reason": "", "iterations": 0, "error": ""}
        sticky_side = ""
        sticky_count = 0
        try:
            while True:
                pair = await self.store.relay_pair_get(pair_id)
                if pair is None or pair["state"] != "running":
                    return
                # 上限兜底（轮次累计 + 本组 max_turns + 本次运行 token）：显式配了正值才拦，
                # 越线即暂停等人决策；默认 0=不限制
                workflow = None
                if getattr(self, "cfg", None) is not None:
                    workflow = getattr(self.cfg.relay, "workflow", None)
                if workflow is None:
                    from ...relayconfig import RelayWorkflow as _RW
                    workflow = _RW()
                if workflow.max_steps > 0 and int(pair["turn_no"]) >= workflow.max_steps:
                    await self._relay_dual_park(
                        pair_id, "relay_max_steps",
                        f"已达接力轮次上限（{workflow.max_steps} 轮），已暂停")
                    return
                pair_max_turns = int(pair.get("max_turns") or 0)
                if pair_max_turns > 0 and int(pair["turn_no"]) >= pair_max_turns:
                    await self._relay_dual_park(
                        pair_id, "relay_max_turns",
                        f"已达本组接力轮次上限（{pair_max_turns} 轮），已暂停")
                    return
                budget = int(getattr(workflow, "token_budget", 0) or 0)
                if budget > 0 and run_usage["in"] + run_usage["out"] >= budget:
                    await self._relay_dual_park(
                        pair_id, "relay_token_budget",
                        f"已达接力 token 预算（{budget}），已暂停")
                    return
                side = "peer" if pair["current_side"] == "peer" else "main"
                sid = pair["peer_session_id"] if side == "peer" else pair["main_session_id"]
                label = "副屏" if side == "peer" else "主屏"
                task_text = (pair["peer_task"] if side == "peer" else pair["main_task"]).strip()
                if not task_text:
                    snapshot = await self.store.relay_pair_finish_turn(
                        pair_id, turn_no, status="error",
                        error="这一方的任务为空，已暂停",
                    )
                    if snapshot is not None:
                        await self._relay_dual_broadcast(snapshot)
                    return
                prev = await self._relay_dual_prev_output(pair_id, side)
                # 仅在副屏尚未有自己产出时带入主屏背景摘要（减少冷启动信息失真）
                peer_own_prev = (
                    await self.store.relay_pair_last_done_output(pair_id, exclude_side="main")
                    if side == "peer" else ""
                )
                seed_ctx = (
                    str(pair.get("seed_context") or "").strip()
                    if side == "peer" and not peer_own_prev.strip()
                    else ""
                )
                handoff_mode = str(pair.get("handoff_mode") or (
                    "align" if pair.get("verify_handoff", True) else "none"
                ))
                ws_hint = (
                    self._relay_workspace_changes_hint(pair["main_session_id"])
                    if prev.strip() else ""
                )
                brief = _dual_brief(
                    pair["goal"], label, task_text,
                    "主屏" if side == "peer" else "副屏", prev,
                    handoff_mode=handoff_mode,
                    shared_constraints=str(pair.get("shared_constraints") or ""),
                    seed_context=seed_ctx,
                    workspace_hint=ws_hint,
                )
                # 下一轮附言（A4）：写进 brief 再进交接门——接收方的复述与核验
                # 因此也覆盖用户这句微调，不会出现「核验过了但附言被吞掉」。
                # 真正开轮成功才清空；交接门暂停/报错时附言留着，用户重试仍生效。
                note = self._relay_dual_state()["next_notes"].get(pair_id, "")
                if note:
                    brief += f"\n\n【用户给这一轮的附言（必须照办）】\n{note}"
                neg_usage = {"in": 0, "out": 0}
                gate = await self._relay_dual_handoff_gate(
                    pair, side, task_text, prev, brief, neg_usage=neg_usage,
                )
                run_usage["in"] += neg_usage["in"]
                run_usage["out"] += neg_usage["out"]
                if gate is None:
                    return  # 交接门没过：pair 已落成暂停并写明原因，等人决策
                if budget > 0 and run_usage["in"] + run_usage["out"] >= budget:
                    await self._relay_dual_park(
                        pair_id, "relay_token_budget",
                        f"已达接力 token 预算（{budget}），已暂停")
                    return
                brief, verify = gate
                started = await self.store.relay_pair_start_turn(
                    pair_id, side, brief, expected_revision=pair["revision"],
                    verify=verify,
                )
                if started is None:
                    await asyncio.sleep(0.05)
                    continue  # 状态/版本刚被改掉：回到循环顶部重新判定
                if note:
                    # 附言只吃一轮：附言已进本 brief，面板同步清空（广播里带上）
                    self._relay_dual_state()["next_notes"].pop(pair_id, None)
                    started["next_note"] = ""
                turn_no = started["pair"]["turn_no"]
                st["current"][pair_id] = {
                    "turn_no": turn_no, "side": side, "session_id": sid,
                }
                await self._relay_dual_broadcast(started)
                # 接力执行标记（§4 第一条）：本轮的工具上下文按接力姿态收敛，
                # shell 的 background=true 在工具层直接拒绝（模型看到中文错误
                # 改前台执行）；轮结束即清除——用户在同一会话里的普通轮不受限。
                # runtime 可能还没建（副屏首轮 / 重启后的主屏——send 内部才懒
                # 建）：先把 runtime 就位再打标，否则整轮漏置位、background 拒绝
                # 失效（交接门的盘点只是事后兜底）
                rt_turn = self.runtimes.get(sid)
                if rt_turn is None:
                    await self._ready_runtime_for_send(sid, local=True)
                    rt_turn = self.runtimes.get(sid)
                if rt_turn is not None:
                    rt_turn.agent.relay_execution = True
                # 本轮产出按 emit 捕获（assistant_message 的正文）——不能回退到
                # 「会话最后一条非空 assistant」：会话已有历史时那会把上一轮的
                # 旧文本当成产出，空产出保护永不触发（§4：空产出不算完成）
                turn_out.clear()
                turn_stop["reason"] = ""
                turn_stop["iterations"] = 0
                turn_stop["error"] = ""

                # 本轮归属（pair/side/sid）按默认参数绑进闭包：它们是循环变量，
                # 直接引用会被 ruff B023 判成「下一圈改写后旧闭包读错值」
                async def turn_emit(ev: dict, _pair_id=pair_id, _side=side,
                                    _sid=sid) -> None:
                    kind = ev.get("kind")
                    if kind == "usage":
                        run_usage["in"] += int(ev.get("input_tokens") or 0)
                        run_usage["out"] += int(ev.get("output_tokens") or 0)
                    elif kind == "assistant_message":
                        turn_out.append(_assistant_text_of(ev.get("message") or {}))
                    elif kind == "turn_finished":
                        turn_stop["reason"] = str(ev.get("stop_reason") or "")
                        turn_stop["iterations"] = int(ev.get("iterations") or 0)
                        # 本轮收口时把看板上的「等确认」提示一并撤掉：轮已被取消/
                        # 出错时权限请求不会再有 permission_resolved 帧，留着的
                        # 提示会把用户引到一张已经不存在的确认卡上
                        await self._relay_dual_emit({
                            "kind": "relay_pair_permission",
                            "relay": {
                                "pair_id": _pair_id, "side": _side,
                                "session_id": _sid, "pending": False,
                                "request_id": "", "tool_name": "",
                            },
                        })
                    elif kind == "error":
                        # 引擎级错误（模型 403 / 断网 / 上下文超限）：空产出时
                        # 要把真因写进暂停说明，别让用户以为是模型「懒得说话」
                        if not turn_stop["error"]:
                            turn_stop["error"] = str(ev.get("message") or "")[:300]
                    elif kind in ("permission_request", "permission_resolved"):
                        # 权限确认对「盯看板的人」是隐形事件：接力轮的事件写进
                        # 各屏会话，用户在看板上只看到「执行中…」永远不动。把
                        # 它抬成一条 pair 级帧，看板据此提示并给「去确认」入口。
                        pending = kind == "permission_request"
                        await self._relay_dual_emit({
                            "kind": "relay_pair_permission",
                            "relay": {
                                "pair_id": _pair_id,
                                "side": _side,
                                "session_id": _sid,
                                "pending": pending,
                                "request_id": str(ev.get("request_id") or ""),
                                "tool_name": str(ev.get("tool_name") or ""),
                            },
                        })
                    await self._relay_dual_emit(ev)

                try:
                    try:
                        result = await self.send(
                            brief, turn_emit, session_id=sid, local=True
                        )
                    finally:
                        if rt_turn is not None:
                            rt_turn.agent.relay_execution = False
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - 单轮失败落成可读状态
                    logger.warning("接力轮次失败（%s/%s）：%s", pair_id, side, exc)
                    snapshot = await self.store.relay_pair_finish_turn(
                        pair_id, turn_no, status="error", error=str(exc)[:1000]
                    )
                    if snapshot is not None:
                        await self._relay_dual_broadcast(snapshot)
                    return
                stopped = bool(isinstance(result, dict) and result.get("stopped"))
                if not stopped and turn_stop["reason"] == "max_iterations":
                    # 迭代到顶：本轮的最后一条 assistant 可能只是纯 todo/工具调用
                    # （正文 0 字），但前面的正文是真实产出，不能丢，也不能报成
                    # 「没有产出文本」。保留本轮最后一条非空正文，暂停等人续跑。
                    output = next(
                        (text for text in reversed(turn_out) if text.strip()), "")
                    limit = turn_stop["iterations"] or getattr(
                        getattr(rt_turn, "agent", None), "max_iterations", 0)
                    snapshot = await self.store.relay_pair_finish_turn(
                        pair_id, turn_no, status="error", output=output,
                        error=(f"本轮达到迭代上限（{limit} 次工具循环），已暂停；"
                               "本轮产出与历史都已保留，点「执行」可由这一方继续。"),
                    )
                    if snapshot is not None:
                        await self._relay_dual_broadcast(snapshot)
                    return
                # 本轮产出 = 本轮 send 实际发出的最后一条 assistant 正文；会话
                # 历史里更早的文本与本轮无关（空产出保护不许被旧文本顶掉）
                output = "" if stopped else (turn_out[-1] if turn_out else "")
                if not stopped and not output.strip():
                    # 空产出不能当作「完成」：连续交替时会空转、白烧预算。
                    # 有引擎级错误时把真因一并写上（403/断网这类失败此前会被
                    # 统一误报成「没有产出文本」）
                    reason = "这一轮没有产出文本，已暂停"
                    if turn_stop["error"]:
                        reason += "：" + turn_stop["error"]
                    snapshot = await self.store.relay_pair_finish_turn(
                        pair_id, turn_no, status="error", error=reason,
                    )
                    if snapshot is not None:
                        await self._relay_dual_broadcast(snapshot)
                    return
                fresh = await self.store.relay_pair_get(pair_id)
                auto = bool(fresh["auto_alternate"]) if fresh is not None else False
                opposite_side = "main" if side == "peer" else "peer"
                done_signal = (not stopped) and (_RELAY_DONE_MARKER in output)
                continue_signal = (not stopped) and (not done_signal) and auto and (
                    _RELAY_CONTINUE_MARKER in output
                )
                if continue_signal:
                    if sticky_side != side:
                        sticky_side = side
                        sticky_count = 1
                        next_side = side
                    elif sticky_count < _RELAY_STICKY_LIMIT:
                        sticky_count += 1
                        next_side = side
                    else:
                        sticky_side = ""
                        sticky_count = 0
                        next_side = opposite_side
                        await self._relay_dual_emit({
                            "kind": "notice",
                            "message": (
                                f"当前侧已连续自迭代 {_RELAY_STICKY_LIMIT} 轮，强制交棒给对方。"
                            ),
                        })
                else:
                    sticky_side = ""
                    sticky_count = 0
                    next_side = opposite_side
                effective_auto = auto and (not done_signal)
                snapshot = await self.store.relay_pair_finish_turn(
                    pair_id, turn_no,
                    status="cancelled" if stopped else "done",
                    output=output,
                    next_side=None if stopped else next_side,
                    auto=effective_auto,
                )
                if snapshot is not None:
                    await self._relay_dual_broadcast(snapshot)
                if done_signal and auto:
                    await self._relay_dual_emit({
                        "kind": "notice",
                        "message": f"本轮输出 {_RELAY_DONE_MARKER} 完成信号，已自动结束连续交替。",
                    })
                # 本轮已收口：之后的取消（中断/关机）落在交接门或下一轮开轮前，
                # 没有「正在跑的轮」可标——把句柄清零，abort 走「无轮可标」分支
                turn_no = 0
                sid = ""
                if stopped or not effective_auto:
                    return
                # 连续交替：pair 仍是 running，current_side 已翻到对方，继续下一轮
        except asyncio.CancelledError:
            await self._relay_dual_abort(pair_id, turn_no, sid)
            raise
        except Exception as exc:  # noqa: BLE001 - worker 不许带异常死透
            # store 写失败 / 交接门与协商链的意外异常：pair 卡在 running 就
            # 永远「执行中」（执行按钮禁用、拒新轮、重启不自动解开）——镜像
            # 串行路径（_relay_worker 的 except Exception → park）落成可读
            # 暂停态；park 自身再抛也要套住，异常不能从收尾里逃逸
            logger.warning("接力 worker 异常（%s）：%s", pair_id, exc)
            try:
                await self._relay_dual_park(
                    pair_id, "relay_error",
                    f"接力执行异常，已暂停：{str(exc)[:300]}")
            except Exception:  # noqa: BLE001 - 收尾失败只留日志
                logger.warning("接力 worker 异常收尾失败（%s）", pair_id)
        finally:
            # 只清理自己：stop 超时后用户可能已重新 run 起新 worker，
            # 无条件 pop 会把后继 worker 从注册表里抹掉（之后 stop 找不到它）
            me = asyncio.current_task()
            if st["workers"].get(pair_id) is me:
                st["workers"].pop(pair_id, None)
                st["current"].pop(pair_id, None)

    async def _relay_dual_abort(self, pair_id: str, turn_no: int, sid: str) -> None:
        """worker 被取消时把「正在跑的那一轮 / 运行态」落成可读的停止状态。"""
        snapshot = None
        try:
            if turn_no:
                output = await self._relay_dual_last_output(sid) if sid else ""
                snapshot = await self.store.relay_pair_finish_turn(
                    pair_id, turn_no, status="cancelled", output=output
                )
            if snapshot is None:
                # 轮已终态（迟到的 abort 不得把已成功的 done 轮改写成
                # cancelled，store 层 CAS 守卫拦下）或本无在跑的轮：worker
                # 已死无人推进，pair 还挂在 running 就落成暂停，等人决策
                snapshot = await self.store.relay_pair_update(
                    pair_id, {"state": "paused"}, expect_states=("running",)
                )
        except (asyncio.CancelledError, Exception):  # noqa: BLE001 - 收尾尽力而为
            snapshot = None
        if snapshot is not None:
            try:
                await self._relay_dual_broadcast(snapshot)
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    # ---- 交接门：外部副作用收敛 + 复述/核验（接力模式设计 §2 原则 2/3、§6） ----

    async def _relay_dual_handoff_gate(
        self, pair: dict, side: str, task_text: str, prev: str, brief: str,
        *, neg_usage: dict[str, int] | None = None,
    ) -> tuple[str, dict] | None:
        """每一轮开跑前的交接门。

        1) 外部副作用收敛：两个会话名下仍有运行中/排队中的后台子代理时，
           工作区不静止，执行权不交出去（external_effects_unknown，§4）；
        2) 复述核验：自动交替换手且 pair 开了核验时，接收方无工具复述、
           移交方核验，通过才开轮——「轮到它」不等于「它已接棒」（§6）。

        返回 (brief, verify)；verify["state"] 为空表示本轮没走协商（人工批准、
        首轮或关闭核验）。返回 None 表示门没过：pair 已落成暂停并广播。
        """
        pair_id = pair["id"]
        st = self._relay_dual_state()
        manual = pair_id in st["manual_handoff"]
        effects = self._relay_dual_external_effects(
            [pair["main_session_id"], pair["peer_session_id"]]
        )
        if effects:
            names = "；".join(
                f"「{(e['prompt'] or e['id'] or '后台任务')[:80]}」（{e['id'] or '状态未知'}）"
                for e in effects[:3]
            )
            more = f" 等共 {len(effects)} 项" if len(effects) > 3 else ""
            await self._relay_dual_park(
                pair_id, "external_effects_unknown",
                f"开轮前检查到仍有后台任务在运行{more}：{names}。"
                "这些任务还可能改动工作区，请等它完成或取消后，再点执行继续。",
            )
            return None
        if manual:
            # 一次性消费：只跳过这一次交接，后续换手照常核验
            st["manual_handoff"].discard(pair_id)
            return brief, {"state": "", "attempts": 0, "restatement": "",
                           "note": "用户手动确认交接，跳过复述核验"}
        handoff_mode = str(pair.get("handoff_mode") or (
            "align" if pair.get("verify_handoff", True) else "none"
        ))
        if not (prev.strip() and bool(pair.get("auto_alternate"))
                and handoff_mode == "align" and bool(pair.get("verify_handoff", True))):
            # 没有交接材料（首轮）、人工逐轮批准、盲审独立复核（independent_review）或关闭核验（none）
            note_txt = (
                "盲审独立复核模式：跳过复述协商以保持独立判断"
                if prev.strip() and handoff_mode == "independent_review"
                else ""
            )
            return brief, {"state": "", "attempts": 0, "restatement": "", "note": note_txt}
        verify = await self._relay_dual_negotiate(
            pair, side, task_text, prev, neg_usage=neg_usage,
        )
        if verify is None:
            return None
        brief = brief + "\n\n【交接复述（接收方提交，已通过移交方核验）】\n" + verify["restatement"]
        return brief, verify

    def _relay_dual_external_effects(self, session_ids: list[str]) -> list[dict]:
        """外部副作用盘点：给定会话名下仍在运行/排队中的后台子代理任务，
        加上仍存活的后台命令进程树（shell 的 background=true 登记面）。

        这些任务/进程在轮次结束后仍可能读写共享工作区——「进程号消失」不等于
        副作用停止，证明不了静止就暂停（§4）。任务簿查询失败同样按未知处理，
        宁可暂停也不静默放行。
        """
        effects: list[dict] = []
        for tm in list(getattr(self, "_project_tasks", {}).values()):
            for sid in session_ids:
                try:
                    rows = tm.list_tasks(limit=50, session_id=sid)
                except Exception:  # noqa: BLE001 - 查不了即未知
                    effects.append({"kind": "subagent", "id": "", "prompt": "任务簿读取失败"})
                    continue
                for row in rows:
                    if row["status"] in ("running", "queued"):
                        effects.append({
                            "kind": "subagent", "id": row["id"], "prompt": row["prompt"],
                        })
        # 后台命令存活盘点（§4 第三条：复用 2.6.4 的后台进程登记面做 pid/
        # 进程树存活检查）——接力开始前就在跑的后台命令同样属于屏障检查
        for sid in session_ids:
            for row in bg_processes_for_session(sid):
                effects.append({
                    "kind": "background_process", "id": str(row["id"]),
                    "prompt": row["command"], "os_pid": row["os_pid"],
                })
        return effects

    async def _relay_dual_park(self, pair_id: str, code: str, message: str) -> None:
        """交接门没过：pair 落成暂停并写明原因；不偷偷换边、不自动重试。"""
        snapshot = await self.store.relay_pair_update(
            pair_id, {"state": "paused", "error": {"code": code, "message": message}},
            expect_states=("running",),
        )
        if snapshot is not None:
            await self._relay_dual_broadcast(snapshot)

    def _relay_dual_side_provider(self, session_id: str):
        """会话当前生效模型的独立 provider，返回 (provider, owned)。

        owned=True（自建）用完必须释放；工厂注入的共享实例（测试/演示）一律
        视为不拥有，绝不关闭。构建失败返回 None，由调用方暂停并说明。
        """
        try:
            name, model = self._session_effective_model(session_id)
        except Exception:  # noqa: BLE001 - 会话模型解析失败按不可用处理
            return None
        if not name:
            return None
        try:
            provider = self._build_detached_provider(name, model or None)
        except Exception:  # noqa: BLE001 - 服务被删/配置损坏：按不可用暂停
            return None
        return provider, self._provider_factory_override is None

    async def _relay_dual_negotiate(
        self, pair: dict, side: str, task_text: str, prev: str,
        *, neg_usage: dict[str, int] | None = None,
    ) -> dict | None:
        """复述/核验协商：接收方无工具复述 → 移交方核验 → 服务端结构校验。

        返回 {"state": "passed", "attempts", "restatement", "note"}；尝试用尽仍
        不通过则落成暂停并返回 None。结构校验在服务端——移交方的「通过」不能
        覆盖复述缺节、超长这类结构性失败；驳回理由喂回下一轮复述。
        """
        pair_id = pair["id"]
        receiver_sid = pair["peer_session_id"] if side == "peer" else pair["main_session_id"]
        handover_sid = pair["main_session_id"] if side == "peer" else pair["peer_session_id"]
        label = "副屏" if side == "peer" else "主屏"
        handover_label = "主屏" if side == "peer" else "副屏"
        built_r = self._relay_dual_side_provider(receiver_sid)
        built_h = self._relay_dual_side_provider(handover_sid)
        if built_r is None or built_h is None:
            if built_r is not None and built_r[1]:
                await _safe_aclose(built_r[0])
            if built_h is not None and built_h[1]:
                await _safe_aclose(built_h[0])
            await self._relay_dual_park(
                pair_id, "relay_provider_error",
                "复述核验需要的模型服务不可用（会话所选服务可能已被删除或停用）",
            )
            return None
        receiver_prov, owned_r = built_r
        handover_prov, owned_h = built_h
        last_fail = ""
        rejects: list[str] = []
        side_usage = {receiver_sid: [0, 0], handover_sid: [0, 0]}

        def _acc_usage(u_sid: str, node_res: dict) -> None:
            u = node_res.get("usage") or {}
            in_t = int(u.get("input_tokens") or 0)
            out_t = int(u.get("output_tokens") or 0)
            if in_t <= 0 and out_t <= 0:
                return
            bucket = side_usage.setdefault(u_sid, [0, 0])
            bucket[0] += in_t
            bucket[1] += out_t
            if neg_usage is not None:
                neg_usage["in"] += in_t
                neg_usage["out"] += out_t

        # 接收方自己上一轮的输出：复述请求里会给它，核验方也必须看到同一份，
        # 否则复述里提到「我上一轮做过什么」会被当成凭空添加。
        own_prev = await self._relay_dual_prev_output(
            pair_id, "main" if side == "peer" else "peer")
        # 移交方这一侧的常驻任务：核验方要拿它判断复述有没有曲解分工
        handover_task = str(
            (pair["main_task"] if side == "peer" else pair["peer_task"]) or ""
        ).strip()
        try:
            for attempt in range(1, _RELAY_VERIFY_ATTEMPTS + 1):
                await self._relay_dual_emit({
                    "kind": "relay_pair_verify",
                    "relay": {"pair_id": pair_id, "side": side, "stage": "restating",
                              "attempt": attempt, "attempts": _RELAY_VERIFY_ATTEMPTS},
                })
                try:
                    result = await run_node_text(
                        receiver_prov,
                        _restatement_messages(
                            pair["goal"], label, task_text, handover_label, prev,
                            own_prev, feedback=last_fail,
                        ),
                        timeout_s=_RELAY_VERIFY_TIMEOUT,
                        max_output_chars=_RELAY_RESTATEMENT_MAX_CHARS * 4,
                    )
                except (RelayLimitError, RelayProtocolError, ProviderError) as exc:
                    last_fail = f"复述模型调用失败：{str(exc)[:200]}"
                    continue
                _acc_usage(receiver_sid, result)
                text = result["text"].strip()
                if _parse_restatement(text) is None:
                    last_fail = "复述缺少必需小节、小节为空或超过长度上限"
                    continue
                await self._relay_dual_emit({
                    "kind": "relay_pair_verify",
                    "relay": {"pair_id": pair_id, "side": side, "stage": "verifying",
                              "attempt": attempt, "attempts": _RELAY_VERIFY_ATTEMPTS},
                })
                try:
                    vresult = await run_node_text(
                        handover_prov,
                        _verdict_messages(
                            handover_label, prev, text,
                            goal=str(pair["goal"] or ""),
                            handover_task=handover_task,
                            receiver_label=label,
                            receiver_task=task_text,
                            receiver_prev=own_prev,
                        ),
                        timeout_s=_RELAY_VERIFY_TIMEOUT,
                        max_output_chars=_RELAY_MAX_OUTPUT_CHARS,
                    )
                except (RelayLimitError, RelayProtocolError, ProviderError) as exc:
                    last_fail = f"核验模型调用失败：{str(exc)[:200]}"
                    continue
                _acc_usage(handover_sid, vresult)
                verdict = _parse_verdict(vresult["text"])
                if verdict["verdict"] == "pass":
                    note = ("；".join(rejects)[:500]) if rejects else ""
                    return {"state": "passed", "attempts": attempt,
                            "restatement": text, "note": note}
                reason = "、".join(
                    part for part in (verdict["missing"], verdict["corrections"], verdict["reason"])
                    if part
                )
                last_fail = f"移交方驳回：{reason[:300] or '未给出理由'}"
                rejects.append(f"第 {attempt} 次{last_fail}")
        finally:
            if owned_r:
                await _safe_aclose(receiver_prov)
            if owned_h:
                await _safe_aclose(handover_prov)
            if self.store is not None:
                for u_sid, (in_t, out_t) in side_usage.items():
                    if in_t + out_t <= 0:
                        continue
                    try:
                        pname, pmodel = self._session_effective_model(u_sid)
                        if pname:
                            await self.store.add_usage(
                                u_sid, pname, pmodel, in_t, out_t,
                            )
                    except Exception:  # noqa: BLE001 - 记账失败不影响交接结果
                        pass
        await self._relay_dual_park(
            pair_id, "relay_verification_failed",
            f"交接复述核验未通过（{_RELAY_VERIFY_ATTEMPTS} 次）：{last_fail}。"
            "已暂停；可点「执行」由你确认后继续，或关闭「交接前复述核验」。",
        )
        return None

    async def _relay_dual_prev_output(self, pair_id: str, side: str) -> str:
        """对方最近一次成功的输出（交接材料）；没有就返回空串。"""
        text = await self.store.relay_pair_last_done_output(
            pair_id, exclude_side=side,
        )
        if not text:
            return ""
        if len(text) > _RELAY_DUAL_PREV_CHARS:
            return text[:_RELAY_DUAL_PREV_CHARS] + "\n……（后文已截断）"
        return text

    async def _relay_dual_last_output(self, session_id: str) -> str:
        """刚跑完那一轮的助手回复（落库后的最后一条 assistant 文本）。"""
        try:
            return await self.store.last_assistant_text(session_id)
        except Exception:  # noqa: BLE001 - 读不到就当空产出
            return ""

    async def _relay_dual_shutdown(self) -> None:
        st = self._relay_dual_state()
        for task in list(st["workers"].values()):
            if task is not None and not task.done():
                task.cancel()
        workers = [t for t in st["workers"].values() if t is not None and not t.done()]
        if workers:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*workers, return_exceptions=True), timeout=5.0
                )
            except Exception:  # noqa: BLE001 - 收尾不阻断关机
                pass
        st["workers"].clear()
        st["current"].clear()

    async def _relay_session_project(self, session) -> int | None:
        """接力归属：任务挂当前项目；快聊会话按当前项目收编，跨项目会话拒绝。"""
        current = self._cur_project_id()
        if session.project_id is not None and session.project_id != current:
            proj = await self.store.get_project(session.project_id)
            name = (proj.name if proj is not None else "") or "其他项目"
            raise ValueError(
                f"relay_forbidden：当前会话属于项目「{name}」，请先切换到该项目再启动接力"
            )
        return current

    #
    # 本版仅实现「无工具串行 A/B」闭环——每节点一次 provider.stream(messages, [])，
    # 报告完成后按 require_confirmation 人工批准再提交下一节点。以下均为本机
    # （local_only）RPC，绝不启动 Agent、绝不执行工具、绝不创建普通会话
    # （防止劫持用户会话）。

    # ---- 运行期状态与独占锁 ----

    def _relay_state(self) -> dict:
        st = getattr(self, "_relay_runtime", None)
        if st is None:
            st = self._relay_runtime = {
                "instance": uuid.uuid4().hex,
                "workers": {},   # task_id -> asyncio.Task（强引用）
                "locks": {},     # task_id -> asyncio.Lock
                # project_id -> asyncio.Lock：relay_start 的「查重→建任务」是
                # check-then-act，并发下必须串行化，否则会留下两条非终态任务
                "start_locks": {},
                "locked": False,
                "lock_fh": None,
                "closing": False,
            }
        return st

    def _relay_task_lock(self, task_id: str) -> asyncio.Lock:
        locks = self._relay_state()["locks"]
        lock = locks.get(task_id)
        if lock is None:
            lock = locks[task_id] = asyncio.Lock()
        return lock

    def _relay_lock_path(self):
        path = getattr(self.store, "path", None)
        return None if path is None else path.with_suffix(path.suffix + ".relay.lock")

    def _relay_acquire_exclusive(self) -> bool:
        """尝试取得该数据目录的接力独占运行权。

        同进程注册表挡住「同一进程内第二个后端」，文件锁挡住跨进程。取不到即
        说明已有活后端：本后端不执行启动恢复、不允许 relay.start（只读 list/get
        仍可用），从而不会把别的进程正在跑的活任务打断。
        """
        st = self._relay_state()
        if st["locked"]:
            return True  # 同一后端重复 setup 不重复加锁（避免自锁/句柄泄漏）
        path = getattr(self.store, "path", None)
        if path is None:
            return False
        key = os.path.normcase(str(path))
        holder = _RELAY_LOCKS.get(key)
        if holder is not None and holder != st["instance"]:
            return False
        fh = None
        try:
            fh = open(self._relay_lock_path(), "a+b")
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if fh is not None:
                fh.close()
            return False
        _RELAY_LOCKS[key] = st["instance"]
        st["lock_fh"] = fh
        return True

    def _relay_release_exclusive(self) -> None:
        st = self._relay_state()
        fh = st.get("lock_fh")
        st["lock_fh"] = None
        path = getattr(self.store, "path", None)
        if path is not None:
            key = os.path.normcase(str(path))
            if _RELAY_LOCKS.get(key) == st["instance"]:
                _RELAY_LOCKS.pop(key, None)
        if fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            fh.close()

    def _require_relay_lock(self) -> None:
        if not self._relay_state()["locked"]:
            raise RuntimeError(
                "relay_locked：另一个 SkySheep 后端正在使用该数据目录，接力运行被独占锁拒绝"
            )

    async def _relay_startup(self) -> None:
        """setup 尾部调用：取独占锁；持锁者才做启动恢复。"""
        st = self._relay_state()
        st["locked"] = self._relay_acquire_exclusive()
        if not st["locked"] or self.store is None:
            return
        n = await self.store.relay_mark_interrupted(st["instance"])
        if n:
            logger.info("接力：%d 个非终态任务因上次退出被标记为中断，需显式恢复", n)

    async def _relay_shutdown(self) -> None:
        """shutdown 中调用：优先停止并等待 worker 收尾，再释放独占锁。"""
        # 冻结与关机共用同一套取消与收尾（relay_freeze_all 多清的 locks/
        # start_locks 对关机无害——进程都要退出了）
        await self.relay_freeze_all()
        self._relay_release_exclusive()
        self._relay_state()["locked"] = False

    # ---- 破坏性操作的级联收敛（接力模式设计 §7：会话删除/清项目/恢复备份
    # 必须先停止并收敛关联接力；导入备份/替换 store 先冻结。活动链不做级联
    # 隐删——停到终态后删除，库内历史行保留只读） ----

    async def _relay_cancel_serial_worker(self, task_id: str) -> None:
        t = self._relay_state()["workers"].get(task_id)
        if t is not None and not t.done():
            t.cancel()
            try:
                await asyncio.wait_for(t, timeout=5.0)
            except (TimeoutError, asyncio.CancelledError):
                pass
            except Exception:  # noqa: BLE001 - 收尾异常不影响收敛本身
                pass
        self._relay_state()["workers"].pop(task_id, None)

    async def _relay_cancel_dual_worker(self, pair_id: str) -> None:
        st = self._relay_dual_state()
        current = st["current"].get(pair_id)
        if current and await self._relay_pair_turn_in_flight(pair_id, current):
            self.cancel_run(current["session_id"])
        task = st["workers"].get(pair_id)
        if task is not None and not task.done():
            task.cancel()
            try:
                await asyncio.wait_for(task, timeout=5.0)
            except (TimeoutError, asyncio.CancelledError):
                pass
            except Exception:  # noqa: BLE001 - 收尾异常不影响收敛本身
                pass
        st["workers"].pop(pair_id, None)
        st["current"].pop(pair_id, None)

    def relay_inflight(self) -> list[str]:
        """在飞接力清单（worker 活着的串行任务与主副屏 pair）。

        备份/导出的预检用：接力 worker 的写不在 runtimes 的 run_task 视野里
        （串行路径走 detached provider，主副屏轮间隙也不挂 run_task），
        _backup_busy_message 看不见它们，这里单独盘点。
        """
        out: list[str] = []
        st = self._relay_state()
        for tid, t in st["workers"].items():
            if t and not t.done():
                out.append(f"接力任务 {tid[:8]}…")
        dst = self._relay_dual_state()
        for pid, t in dst["workers"].items():
            if t and not t.done():
                out.append(f"主副屏接力 {pid[:8]}…")
        return out

    async def relay_freeze_all(self) -> None:
        """替换会话库前冻结全部接力运行（§7：导入备份/替换 store 先冻结）。

        取消串行与主副屏 worker 并等待收尾，清掉内存登记（worker / current /
        locks）——之后旧内存 owner 不再复用。不动库行、不释放数据目录独占锁
        （锁随 store 路径继续有效）；替换完成后由 relay_after_store_replace
        按重启恢复。失败路径保持冻结（调用方不自动重启接力）。
        """
        await self._relay_dual_shutdown()
        st = self._relay_state()
        for t in list(st["workers"].values()):
            if t and not t.done():
                t.cancel()
        workers = [t for t in st["workers"].values() if t and not t.done()]
        if workers:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*workers, return_exceptions=True), timeout=5.0
                )
            except Exception:  # noqa: BLE001 - 收尾不阻断后续操作
                pass
        st["workers"].clear()
        st["locks"].clear()
        st["start_locks"].clear()

    async def relay_converge_for_deletion(
        self, *, session_id: str = "", project_id: int | None = None,
    ) -> list[dict]:
        """删除会话/清项目前的级联收敛（§7：必须先停止关联接力并收敛）。

        找出涉及该会话（串行任务的绑定会话、pair 的主/副任一侧）或该项目的
        非终态接力：取消在飞 worker，把任务/pair 标成 interrupted 并附原因；
        已终态/已中断的不动（只读历史保留，不做级联隐删）。返回收敛条目
        （task/pair 标识与新状态），供调用方在删除结果里说明关联历史。
        """
        if self.store is None:
            return []
        reason = {
            "code": "relay_interrupted",
            "message": "关联会话或项目被删除，接力已收敛停止；历史保留只读",
        }
        converged: list[dict] = []
        # 串行路径：绑定会话命中，或项目命中
        if session_id:
            tasks = await self.store.relay_tasks_by_session(session_id)
        elif project_id is not None:
            tasks = await self.store.relay_list_tasks(project_id, limit=1000)
        else:
            tasks = []
        for task in tasks:
            if task["state"] not in ("running", "waiting_confirmation",
                                     "paused", "stopping"):
                continue  # 终态 / 已中断：不动
            await self._relay_cancel_serial_worker(task["id"])
            snap = await self.store.relay_mutate(
                task["id"], new_state="interrupted",
                expect_states=("running", "waiting_confirmation", "paused", "stopping"),
                error=reason,
            )
            if snap is not None:
                await self._relay_broadcast(snap)
                converged.append({"kind": "task", "id": task["id"],
                                  "state": "interrupted"})
        # 主副屏路径
        if session_id:
            pairs = await self.store.relay_pairs_by_session(session_id)
        elif project_id is not None:
            pairs = await self.store.relay_pair_list(project_id, limit=1000)
        else:
            pairs = []
        for pair in pairs:
            if pair["state"] not in ("running", "idle", "paused"):
                continue  # 已中断：不动
            await self._relay_cancel_dual_worker(pair["id"])
            snap = await self.store.relay_pair_update(
                pair["id"], {"state": "interrupted", "error": reason})
            if snap is not None:
                await self._relay_dual_broadcast(snap)
                converged.append({"kind": "pair", "id": pair["id"],
                                  "state": "interrupted"})
        return converged

    async def relay_after_store_replace(self) -> None:
        """会话库被整体替换（备份恢复 / 完整导入）后的按重启恢复（§7）。

        冻结已完成（worker 登记已清，不复用旧内存 owner）；新库里的非终态
        任务与 running 的 pair 标 interrupted（generation/revision 前推使旧
        token 作废），不自动重放。数据目录独占锁随 store 路径继续有效，
        无需重取。
        """
        if self.store is None:
            return
        n = await self.store.relay_mark_interrupted(self._relay_state()["instance"])
        if n:
            logger.info("接力：会话库已替换，%d 个非终态任务按重启恢复标为中断", n)

    def _relay_worker_live(self, task_id: str) -> bool:
        t = self._relay_state()["workers"].get(task_id)
        return bool(t and not t.done())

    def _relay_spawn(self, task_id: str) -> None:
        st = self._relay_state()
        existing = st["workers"].get(task_id)
        if existing and not existing.done():
            return
        worker = asyncio.create_task(self._relay_worker(task_id))

        def _cleanup(_t, tid=task_id):
            if st["workers"].get(tid) is worker:
                st["workers"].pop(tid, None)
            if not _t.cancelled():
                exc = _t.exception()
                if exc is not None:
                    logger.warning("接力 worker 未捕获异常（%s）：%s", tid, exc)

        st["workers"][task_id] = worker
        worker.add_done_callback(_cleanup)

    async def _relay_finalize_stopping(self, task_id: str) -> None:
        """worker 已退出但任务仍停在 stopping 时补做收尾（幂等，CAS 保护）。

        relay_stop 按「worker 是否还活着」决定 stopping/stopped：若判断时
        worker 还活着、随后 worker 恰好在同一轮退出，就没人再执行
        stopping→stopped 的提交。留一条死任务比误推进一步更糟，所以这里兜底。
        """
        try:
            current = await self.store.relay_get_task(task_id)
            if current is None or current["state"] != "stopping":
                return
            result = await self.store.relay_mutate(
                task_id, expect_states=("stopping",), new_state="stopped"
            )
            if result is not None:
                await self._relay_broadcast(result)
        except Exception as exc:  # noqa: BLE001 - 收尾失败只留日志，不打瘫后端
            logger.warning("接力收尾 stopping→stopped 失败（%s）：%s", task_id, exc)

    async def _relay_broadcast(self, snapshot: dict) -> None:
        """把任务快照广播给**本机**在线连接。

        接力控制 RPC 全部 local_only，任务快照里含用户目标与节点报告，不能
        因为事件没有 session_id 就落到远端连接的通用广播里（远端只允许聊天，
        不允许看到本机接力内容）。
        """
        await self._emit_local_frame({"kind": "relay_state", "relay": snapshot})

    # ---- 参数与归属校验 ----

    @staticmethod
    def _relay_reject_unknown(params: dict, allowed: tuple[str, ...]) -> None:
        extra = set(params) - set(allowed)
        if extra:
            raise ValueError("relay_invalid：不支持的参数 " + ", ".join(sorted(extra)))

    @staticmethod
    def _relay_str(params: dict, key: str, *, required: bool = True, maxlen: int = 4000) -> str:
        raw = params.get(key, "")
        if raw is None:
            raw = ""
        if not isinstance(raw, str):
            raise ValueError(f"relay_invalid：{key} 必须是字符串")
        raw = raw.strip()
        if required and not raw:
            raise ValueError(f"relay_invalid：缺少 {key}")
        if len(raw) > maxlen:
            raise ValueError(f"relay_invalid：{key} 过长")
        return raw

    @staticmethod
    def _relay_request_id(params: dict) -> str:
        rid = params.get("request_id")
        if not isinstance(rid, str) or not rid.strip():
            raise ValueError("relay_invalid：缺少 request_id（控制命令必须携带幂等键）")
        return rid.strip()

    @staticmethod
    def _relay_revision(params: dict) -> int:
        rev = params.get("expected_revision")
        if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
            raise ValueError("relay_invalid：expected_revision 必须是非负整数")
        return rev

    async def _relay_owned_task(self, task_id: str) -> dict:
        if self.store is None:
            raise RuntimeError("relay_unavailable：存储不可用")
        task = await self.store.relay_get_task(task_id)
        if task is None:
            raise ValueError("relay_not_found：接力任务不存在")
        if task["project_id"] != self._cur_project_id():
            # 不区分「不存在/不属本项目」，避免给枚举探测提供区分信号
            raise ValueError("relay_not_found：接力任务不属于当前项目")
        return task

    async def _relay_owned_snapshot(self, task_id: str) -> dict:
        await self._relay_owned_task(task_id)
        snap = await self.store.relay_get(task_id)
        if snap is None:
            raise ValueError("relay_not_found：接力任务不存在")
        return snap

    # ---- RPC：list / get / start ----

    async def relay_list(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("limit",))
        if self.store is None:
            raise RuntimeError("relay_unavailable：存储不可用")
        limit = params.get("limit", 20)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
            raise ValueError("relay_invalid：limit 必须是 1..100 的整数")
        tasks = await self.store.relay_list_tasks(self._cur_project_id(), limit)
        return {"tasks": tasks, "locked": self._relay_state()["locked"]}

    async def relay_get(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("task_id",))
        task_id = self._relay_str(params, "task_id", maxlen=64)
        return await self._relay_owned_snapshot(task_id)

    def _relay_start_lock(self, project_id):
        """按项目串行化 relay_start 的「查重 → 建任务」临界区。

        relay_action_get / relay_list_tasks / relay_create 是三次独立 IO，两个
        并发 start（不同 request_id）都可能在「查无活任务」处放行，各自建出
        一条非终态任务——之后谁都启动不了。锁只护这一段，不覆盖模型调用。
        """
        st = self._relay_state()
        lock = st["start_locks"].get(project_id)
        if lock is None:
            lock = st["start_locks"][project_id] = asyncio.Lock()
        return lock

    async def relay_start(self, params: dict) -> dict:
        self._relay_reject_unknown(
            params, ("session_id", "goal", "workflow", "request_id", "expected_revision")
        )
        self._require_relay_lock()
        if self.store is None:
            raise RuntimeError("relay_unavailable：存储不可用")
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        if expected_revision != 0:
            raise ValueError("relay_conflict：启动新任务请传 expected_revision=0")
        goal = self._relay_str(params, "goal", maxlen=8000)
        session_id = self._relay_str(params, "session_id", maxlen=64)
        session = await self._get_owned_session(session_id, local=True)
        # 接力任务按当前项目归属（relay.list / 归属校验都看它）；快聊会话按
        # 当前项目收编，跨项目会话拒绝并指出该切到哪个项目。
        project_id = await self._relay_session_project(session)

        # 同一项目的并发 start 必须串行：幂等查重与「每项目一个非终态任务」
        # 都是 check-then-act，交错执行会各自放行并留下两条活任务。
        async with self._relay_start_lock(project_id):
            return await self._relay_start_locked(
                params, request_id, goal, session_id, project_id
            )

    async def _relay_start_locked(
        self, params: dict, request_id: str, goal: str,
        session_id: str, project_id,
    ) -> dict:
        # request_id 幂等：同一项目重复 start 返回同一任务快照，不重复建任务
        scope = f"start:{project_id}"
        replay = await self.store.relay_action_get(scope, request_id)
        if replay is not None:
            return {**replay, "replayed": True}

        # 每项目最多一个非终态接力任务
        active = [
            t for t in await self.store.relay_list_tasks(project_id, limit=100)
            if t["state"] not in RELAY_TERMINAL_STATES
        ]
        if active:
            raise ValueError("relay_conflict：当前项目已有未结束的接力任务，请先停止或结束它")

        cfg = self.cfg or load_config()
        if params.get("workflow") is not None:
            try:
                workflow = RelayWorkflow.model_validate(params["workflow"])
            except ValidationError as exc:
                raise ValueError("relay_invalid：工作流无效：" + str(exc)) from exc
        else:
            workflow = cfg.relay.workflow

        # 起始节点标记为「已授权」（用户通过 start 显式授权首个节点执行）
        ordered = _ordered(workflow)
        nodes = []
        for i, node_id in enumerate(ordered):
            node = next(n for n in workflow.nodes if n.id == node_id)
            nodes.append({
                "node_id": node.id,
                "slot": node.slot,
                "ordinal": i,
                "status": "authorized" if i == 0 else "pending",
                "terminal": node.terminal,
                "prompt": node.prompt,
            })

        bundle = {
            "id": uuid.uuid4().hex,
            "project_id": project_id,
            "session_id": session_id,
            "state": "running",
            "current_node": ordered[0],
            "active_slot": nodes[0]["slot"],
            "generation": 0,
            "revision": 0,
            "instruction_revision": 0,
            "step": 0,
            "owner_instance": self._relay_state()["instance"],
            "goal": goal,
            "config": cfg.relay.model_dump(mode="json"),
            "model_snapshot": self._relay_model_snapshot(cfg),
            "error": {},
        }
        # 本次 start 覆写的工作流一并封存（config_snapshot 取实际生效值）
        bundle["config"]["workflow"] = workflow.model_dump(mode="json")
        snapshot = await self.store.relay_create(bundle, nodes)

        # 幂等登记放在创建成功之后：重复 request_id 直接返回这份快照
        await self.store.relay_action_put(scope, request_id, "start", snapshot)
        self._relay_spawn(bundle["id"])
        await self._relay_broadcast(snapshot)
        return snapshot

    # ---- RPC：approve / pause / resume / stop ----

    async def relay_approve(self, params: dict) -> dict:
        self._relay_reject_unknown(
            params, ("task_id", "request_id", "expected_revision", "report_id", "report_hash")
        )
        self._require_relay_lock()
        task_id = self._relay_str(params, "task_id", maxlen=64)
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        report_id = self._relay_str(params, "report_id", required=False, maxlen=200)
        rhash = self._relay_str(params, "report_hash", required=False, maxlen=128)

        # 同一任务的控制动作串行化，且归属校验必须在读取 relay_actions 缓存之前
        async with self._relay_task_lock(task_id):
            task = await self._relay_owned_task(task_id)
            replay = await self.store.relay_action_get(task_id, request_id)
            if replay is not None:
                return {**replay, "replayed": True}
            if task["state"] != "waiting_confirmation":
                raise ValueError("relay_conflict：任务当前不在等待确认状态")
            snapshot = await self._relay_owned_snapshot(task_id)
            node = _node_of(snapshot, task["current_node"])
            if node is None:
                raise ValueError("relay_internal：当前节点缺失")

            if node["status"] == "reported":
                # 批准一个已产出报告的节点：必须绑定该报告的 id 与内容哈希
                if not report_id or not rhash:
                    raise ValueError("relay_invalid：批准报告必须带 report_id 与 report_hash")
                if report_id != node["report_id"] or rhash != node["report_hash"]:
                    raise ValueError("relay_conflict：报告已变化或哈希不符，请重新读取后确认")
                nxt = _next_node(snapshot, node["node_id"])
                if nxt is None:
                    result = await self.store.relay_mutate(
                        task_id, request_id=request_id, action="approve",
                        expect_states=("waiting_confirmation",), expected_revision=expected_revision,
                        new_state="completed", node_id=node["node_id"], node_status="confirmed",
                    )
                else:
                    # 单事务原子确认本节点并授权下一节点，避免半提交分裂态及陈旧幂等快照
                    result = await self.store.relay_mutate(
                        task_id, request_id=request_id, action="approve",
                        expect_states=("waiting_confirmation",), expected_revision=expected_revision,
                        new_state="running", current_node=nxt["node_id"], active_slot=nxt["slot"],
                        node_id=node["node_id"], node_status="confirmed",
                        next_node_id=nxt["node_id"], next_node_status="authorized",
                    )
            elif node["status"] in ("pending", "running", "failed"):
                # 显式授权/重试一个未产出报告的节点：绑定为空（不冒充已确认的报告）
                if report_id or rhash:
                    raise ValueError("relay_invalid：该节点尚无报告，不应携带 report_id/report_hash")
                if node["status"] == "running" and self._relay_worker_live(task_id):
                    raise ValueError("relay_busy：当前节点正在执行，请先暂停后再显式重试")
                result = await self.store.relay_mutate(
                    task_id, request_id=request_id, action="approve_retry",
                    expect_states=("waiting_confirmation",), expected_revision=expected_revision,
                    new_state="running", error={},
                    node_id=node["node_id"], node_status="authorized",
                )
            else:
                raise ValueError("relay_conflict：节点状态不允许批准")

            if result is None:
                raise ValueError("relay_conflict：任务已变化，请重新读取后再确认")
            self._relay_spawn(task_id)
            await self._relay_broadcast(result)
            return result

    async def relay_pause(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("task_id", "request_id", "expected_revision"))
        self._require_relay_lock()
        task_id = self._relay_str(params, "task_id", maxlen=64)
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        async with self._relay_task_lock(task_id):
            await self._relay_owned_task(task_id)
            replay = await self.store.relay_action_get(task_id, request_id)
            if replay is not None:
                return {**replay, "replayed": True}
            result = await self.store.relay_mutate(
                task_id, request_id=request_id, action="pause",
                expect_states=("running", "waiting_confirmation"), expected_revision=expected_revision,
                new_state="paused", error={"code": "relay_paused", "message": "已手动暂停"},
            )
            if result is None:
                raise ValueError("relay_conflict：任务已变化，请重新读取后再暂停")
            await self._relay_broadcast(result)
            return result

    async def relay_resume(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("task_id", "request_id", "expected_revision"))
        self._require_relay_lock()
        task_id = self._relay_str(params, "task_id", maxlen=64)
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        async with self._relay_task_lock(task_id):
            await self._relay_owned_task(task_id)
            replay = await self.store.relay_action_get(task_id, request_id)
            if replay is not None:
                return {**replay, "replayed": True}
            result = await self.store.relay_mutate(
                task_id, request_id=request_id, action="resume",
                expect_states=("paused", "interrupted"), expected_revision=expected_revision,
                new_state="running", bump_generation=True, error={},
            )
            if result is None:
                raise ValueError("relay_conflict：任务状态不允许恢复，请重新读取")
            self._relay_spawn(task_id)
            await self._relay_broadcast(result)
            return result

    async def relay_stop(self, params: dict) -> dict:
        self._relay_reject_unknown(params, ("task_id", "request_id", "expected_revision"))
        self._require_relay_lock()
        task_id = self._relay_str(params, "task_id", maxlen=64)
        request_id = self._relay_request_id(params)
        expected_revision = self._relay_revision(params)
        async with self._relay_task_lock(task_id):
            await self._relay_owned_task(task_id)
            replay = await self.store.relay_action_get(task_id, request_id)
            if replay is not None:
                return {**replay, "replayed": True}
            target = "stopping" if self._relay_worker_live(task_id) else "stopped"
            result = await self.store.relay_mutate(
                task_id, request_id=request_id, action="stop",
                expect_states=("running", "waiting_confirmation", "paused", "interrupted", "stopping"),
                expected_revision=expected_revision, new_state=target,
            )
            if result is None:
                raise ValueError("relay_conflict：任务已变化，请重新读取后再停止")
            # 判断 worker_live 与提交之间有窗口：判断时 worker 尚未 done（刚 park 到
            # waiting_confirmation、还在 return 路上），落 stopping 后它才退出，而
            # done 回调已按旧状态（非 stopping）跳过收尾——没人再把 stopping 推到
            # stopped。这里复查一次，worker 已死就立刻兜底收尾（幂等，CAS 保护）。
            if target == "stopping" and not self._relay_worker_live(task_id):
                # finalize 内部已广播 stopped，直接返回读回的快照，避免重复广播。
                await self._relay_finalize_stopping(task_id)
                done = await self.store.relay_get(task_id)
                return done if done is not None else result
            await self._relay_broadcast(result)
            return result

    # ---- worker：无工具串行推进 ----

    async def _relay_worker(self, task_id: str) -> None:
        cancelled = False
        try:
            while True:
                snapshot = await self.store.relay_get(task_id)
                if snapshot is None:
                    return
                task = snapshot["task"]
                state = task["state"]
                if state in RELAY_TERMINAL_STATES:
                    return
                if state == "stopping":
                    await self.store.relay_mutate(
                        task_id, expect_states=("stopping",), new_state="stopped"
                    )
                    done = await self.store.relay_get(task_id)
                    if done:
                        await self._relay_broadcast(done)
                    return
                if state != "running":
                    return  # paused / interrupted / waiting_confirmation：等外部指令
                node = _node_of(snapshot, task["current_node"])
                if node is None:
                    await self._relay_park(task_id, "relay_internal", "当前节点缺失")
                    return
                status = node["status"]
                if status == "confirmed":
                    nxt = _next_node(snapshot, node["node_id"])
                    if nxt is None:
                        await self._relay_finish(task_id, task["revision"])
                        return
                    result = await self.store.relay_mutate(
                        task_id, expect_states=("running",), expected_revision=task["revision"],
                        current_node=nxt["node_id"], active_slot=nxt["slot"],
                        node_id=nxt["node_id"], node_status="authorized",
                    )
                    if result is not None:
                        await self._relay_broadcast(result)
                    continue
                if status == "reported":
                    if node["terminal"]:
                        await self._relay_finish(task_id, task["revision"])
                    else:
                        await self._relay_park(
                            task_id, "relay_await_confirm",
                            "节点报告已完成，等待人工批准后推进",
                            new_state="waiting_confirmation", expected_revision=task["revision"],
                        )
                    return
                if status == "authorized":
                    # 不直接 return：节点执行期间可能收到 stop（state=stopping），
                    # 必须回到循环顶部把 stopping 收尾成 stopped，否则任务永远停在
                    # 「正在停止」。其余终态/等待态会在下一次迭代顶部自然退出。
                    await self._relay_run_node(task_id, task, node)
                    continue
                # pending / running（可能被暂停打断过）/ failed：绝不自动重跑
                await self._relay_park(
                    task_id, "relay_await_authorization",
                    "节点尚未完成执行，需显式批准后才会运行",
                    new_state="waiting_confirmation", expected_revision=task["revision"],
                )
                return
        except asyncio.CancelledError:
            cancelled = True
            raise
        except Exception as exc:  # noqa: BLE001 - worker 崩了也要把任务落到可读状态
            logger.warning("接力 worker 异常（%s）：%s", task_id, exc)
            await self._relay_park(task_id, "relay_error", f"接力内部错误：{exc}")
        finally:
            # 在 worker 协程内直接收尾 stopping→stopped（关机取消或 store 关闭时不运行，
            # 避免游离 create_task 在 shutdown 之后触碰已关闭数据库连接）
            if not cancelled and not self._relay_state().get("closing") and self.store is not None:
                await self._relay_finalize_stopping(task_id)

    async def _relay_run_node(self, task_id: str, task: dict, node: dict) -> bool:
        """运行一个已授权节点。返回 True 表示 worker 应就此退出（停止/让出）。"""
        cfg = task["config"]
        workflow = RelayWorkflow.model_validate(cfg.get("workflow") or {})
        capacity = self._relay_capacity(task, node)
        threshold, reserve = compute_budget(
            capacity, cfg.get("handoff_ratio", 0.75),
            cfg.get("reserve_tokens", 8192), cfg.get("recent_tokens", 4096),
        )
        if threshold <= 0:
            await self._relay_park(task_id, "relay_budget",
                                   "上下文容量不足以支撑接力所需的最小预算")
            return True
        if workflow.max_steps > 0 and task["step"] >= workflow.max_steps:
            await self._relay_park(task_id, "relay_max_steps",
                                   f"已达最大步数（{workflow.max_steps}），已暂停")
            return True
        # 有限尝试：节点已试满 max_retries 次不再自动重跑，需人工处理
        if int(node["attempt"]) >= workflow.max_retries:
            await self._relay_park(
                task_id, "relay_max_retries",
                f"节点已达最大尝试次数（{workflow.max_retries}），已暂停等待人工处理",
            )
            return True

        snapshot = await self.store.relay_get(task_id)
        assert snapshot is not None
        prior = _reports_of(snapshot, upto=node["ordinal"])
        packet = build_packet(
            task_id=task_id,
            goal=task["goal"],
            completed=prior,
            recent_messages=[c["summary"] for c in prior if c.get("summary")][-_RELAY_RECENT_CONTEXT:],
            budget={"capacity": capacity, "reserve": reserve},
        )
        role = (cfg.get("slots", {}).get(node["slot"]) or {}).get("role", node["slot"])
        messages = build_node_messages(role, node["prompt"], packet_to_text(packet))

        est_input = estimate_tokens(messages)
        reserved_output = min(reserve, max(1024, _RELAY_MAX_OUTPUT_CHARS // 4))
        if est_input + reserve > capacity:
            await self._relay_park(task_id, "relay_context_budget",
                                   "下一节点预估输入超出上下文余量，已暂停")
            return True
        used = sum(
            int(n["usage"].get("input_tokens", 0)) + int(n["usage"].get("output_tokens", 0))
            for n in snapshot["nodes"]
        )
        budget = int(workflow.token_budget or 0)
        if budget > 0 and used + est_input + reserved_output > budget:
            await self._relay_park(task_id, "relay_token_budget",
                                   f"已达 token 预算（{budget}），已暂停")
            return True

        built = self._relay_build_provider(task, node)
        if built is None:
            await self._relay_park(task_id, "relay_provider_error", "节点模型服务不可用")
            return True
        provider, owned = built

        # 标记 running：拿到本轮 epoch 后才能判断迟到返回
        running = await self.store.relay_mutate(
            task_id, expect_states=("running",), expected_revision=task["revision"],
            node_id=node["node_id"], node_status="running",
            node_attempt=int(node["attempt"]) + 1,
        )
        if running is None:
            if owned:
                await _safe_aclose(provider)
            return False
        epoch = (running["task"]["revision"], running["task"]["generation"])

        try:
            result = await run_node_text(
                provider, messages,
                timeout_s=cfg.get("phase_timeout_seconds", 90),
                max_output_chars=_RELAY_MAX_OUTPUT_CHARS,
            )
        except RelayProtocolError as exc:
            await self._relay_park(task_id, "relay_protocol_error", str(exc))
            return True
        except RelayLimitError as exc:
            await self._relay_park(task_id, exc.code, exc.message)
            return True
        except ProviderError as exc:
            await self._relay_park(task_id, "relay_provider_error", f"模型服务错误：{exc}")
            return True
        finally:
            if owned:
                await _safe_aclose(provider)

        # 迟到/被打断的返回不得推进：状态离开 running 或 revision/generation 变化即丢弃
        fresh = await self.store.relay_get_task(task_id)
        if (fresh is None or fresh["state"] != "running"
                or (fresh["revision"], fresh["generation"]) != epoch):
            return True

        text = result["text"].strip()
        if not text:
            await self._relay_park(task_id, "relay_empty_report", "节点未产出任何文本，已暂停")
            return True
        new_state = "completed" if node["terminal"] else "waiting_confirmation"
        applied = await self.store.relay_mutate(
            task_id, expect_states=("running",), expected_revision=epoch[0],
            new_state=new_state, step_delta=1,
            node_id=node["node_id"], node_status="reported", node_report=text,
            node_report_hash=report_hash(text),
            node_report_id=f"{task_id}:{node['node_id']}:{int(node['attempt']) + 1}",
            node_usage=result["usage"], node_error={},
        )
        if applied is not None:
            await self._relay_broadcast(applied)
        return True

    async def _relay_park(
        self, task_id: str, code: str, message: str,
        *, new_state: str = "paused", expected_revision: int | None = None,
    ) -> None:
        result = await self.store.relay_mutate(
            task_id, expect_states=("running",), expected_revision=expected_revision,
            new_state=new_state, error={"code": code, "message": message},
        )
        if result is not None:
            await self._relay_broadcast(result)

    async def _relay_finish(self, task_id: str, expected_revision: int) -> None:
        result = await self.store.relay_mutate(
            task_id, expect_states=("running",), expected_revision=expected_revision,
            new_state="completed",
        )
        if result is not None:
            await self._relay_broadcast(result)

    # ---- provider / 预算辅助 ----

    def _relay_capacity(self, task: dict, node: dict) -> int:
        """当前节点实际使用的服务上下文容量。

        按节点所属槽位取，而不是「快照里第一个有 provider 的槽位」：A/B 可以
        配成不同模型，用错槽位的上限会让预算判断与真实调用脱节。
        """
        cfg = self.cfg
        if cfg is None:
            return 1_000_000
        snap = task.get("model_snapshot") or {}
        name = str((snap.get(node["slot"]) or {}).get("provider") or "")
        if name and name in cfg.providers:
            return cfg.providers[name].effective_context_limit(cfg.context_limit_tokens)
        return cfg.context_limit_tokens

    def _relay_model_snapshot(self, cfg) -> dict:
        out: dict[str, dict] = {}
        for slot_id, slot in cfg.relay.slots.items():
            out[slot_id] = {
                "provider": slot.provider or (self.provider_name or ""),
                "model": slot.model or (self.provider_model or ""),
            }
        return out

    def _relay_build_provider(self, task: dict, node: dict):
        """返回 (provider, owned)；owned=True 表示本方法自建、用完必须释放。

        注入的 provider_factory（测试/演示）可能返回共享 FakeProvider：一律
        视为「不拥有」，绝不关闭。
        """
        slot = (task.get("config", {}).get("slots") or {}).get(node["slot"]) or {}
        name = str(slot.get("provider") or "").strip()
        model = str(slot.get("model") or "").strip()
        if getattr(self, "_provider_factory_override", None) is not None:
            try:
                return self._build_detached_provider(name or "fake", model or None), False
            except Exception as exc:  # noqa: BLE001
                logger.warning("接力槽位 %s provider 构建失败：%s", node["slot"], exc)
                return None
        if not name:
            name = self.provider_name or ""
            model = self.provider_model or ""
        if not name or self.cfg is None or name not in self.cfg.providers:
            return None
        try:
            return self._build_detached_provider(name, model or None), True
        except Exception as exc:  # noqa: BLE001
            logger.warning("接力槽位 %s provider 构建失败：%s", node["slot"], exc)
            return None


def _dual_brief(
    goal: str, label: str, task: str, peer_label: str, prev: str,
    *,
    handoff_mode: str = "align",
    shared_constraints: str = "",
    seed_context: str = "",
    workspace_hint: str = "",
) -> str:
    """一轮接力的指令：总任务 + 共同约束 + 本轮任务 + 前置背景/改动摘要 + 对方上一轮的输出。"""
    parts = [
        f"【接力 · {label}】",
        f"总任务：{goal.strip()}",
    ]
    if (shared_constraints or "").strip():
        parts.append(f"【双方共同约束与接口契约】\n{shared_constraints.strip()}")
    if (seed_context or "").strip():
        parts.append(f"【主屏前置背景摘要（首轮注入）】\n{seed_context.strip()}")
    parts.append(f"你这一轮的任务：{task.strip()}")
    if handoff_mode == "independent_review":
        parts.append(
            "【交接方式：盲审独立复核】请独立依据任务目标、约束与实际代码/证据"
            "进行验证，不要被对方的表述或预设结论带偏；发现漏洞直接指出。"
        )
    if (workspace_hint or "").strip():
        parts.append(f"【当前工作区改动快照】\n{workspace_hint.strip()}")
    if prev.strip():
        parts.append(f"上一轮（{peer_label}）的输出：\n{prev.strip()}")
    else:
        parts.append("这是接力的第一轮，还没有上一轮输出。")
    parts.append(
        "请完成你这一轮的任务，输出要能直接交给对方继续处理。"
        f"（若目标已全部达成且无需继续交替，可在回复末尾附 {_RELAY_DONE_MARKER}；"
        f"若本侧仍需继续自迭代一轮再交棒，可附 {_RELAY_CONTINUE_MARKER}）"
    )
    return "\n\n".join(parts)


_NO_TOOL_SYSTEM = (
    "你正在参与一次「接力」会话交接的只读协商环节：你没有任何工具可用，"
    "绝不要请求、模拟或假称调用了任何工具，只输出文本。"
)


def _restatement_messages(
    goal: str, label: str, task: str, handover_label: str, prev: str, own_prev: str,
    *, feedback: str = "",
) -> list[Message]:
    """接收方的复述请求：无工具、固定五节，供服务端做结构校验与移交方核验。

    feedback 是上一次尝试的失败原因（结构不合格 / 移交方驳回理由）：第二次
    起必须带上，否则三次提问一字不差，模型只会重复同一个错误，重试次数白烧。
    """
    lines = [
        f"【接力交接 · 复述】你是接收方（{label}）。执行权即将由 {handover_label} 交给你，"
        "交接前请先只读复述你对当前局面的理解，不要执行任何操作。",
        f"总任务：{goal.strip()}",
        f"你每一轮的常驻任务：{task.strip()}",
        f"{handover_label}刚完成的输出：\n{prev.strip()}",
    ]
    if own_prev.strip():
        lines.append(f"你上一轮的输出：\n{own_prev.strip()}")
    if feedback.strip():
        lines.append(
            "上一轮复述被驳回/不合格，原因如下（本次必须针对性修正，不要重复同样的错误）：\n"
            f"{feedback.strip()}"
        )
    lines.append(
        "请严格按以下小节输出（每节一行标题加正文，除这五节外不要输出别的内容）：\n"
        "【目标】用一句话写你理解的总任务\n"
        "【已完成】双方到目前为止已完成的关键结果\n"
        "【待办】本轮开始前仍未完成的部分\n"
        "【计划】你这一轮打算做什么\n"
        "【不确定】你不确定、需要对方确认的点（没有则写「无」）"
    )
    return [Message.system(_NO_TOOL_SYSTEM), Message.user("\n\n".join(lines))]


def _verdict_messages(
    handover_label: str, prev: str, restatement: str, *,
    goal: str = "", handover_task: str = "", receiver_label: str = "",
    receiver_task: str = "", receiver_prev: str = "",
) -> list[Message]:
    """移交方的核验请求：对照**同一份交接上下文**核收接收方的复述。

    复述请求包含总任务、双方常驻任务、移交方刚完成的输出和接收方自己上轮
    的输出；核验方缺任何一项，都会把复述里对任务的正确理解当成「凭空添加」
    而误驳回（真实模型实测：核验方只看到自己的输出时，三次全部驳回）。
    """
    lines = [
        f"【接力交接 · 核验】你是移交方（{handover_label}）。接收方在接棒前提交了复述，"
        "请核对它是否准确理解了交接内容：目标、已完成、待办有没有遗漏或曲解。",
    ]
    if goal.strip():
        lines.append(f"总任务：{goal.strip()}")
    if handover_task:
        lines.append(f"你（{handover_label}）这一轮的常驻任务：{handover_task}")
    if receiver_label and receiver_task:
        lines.append(f"接收方（{receiver_label}）的常驻任务：{receiver_task}")
    lines.append(f"你刚完成的输出：\n{prev.strip()}")
    if receiver_prev.strip():
        lines.append(f"接收方上一轮的输出：\n{receiver_prev.strip()}")
    lines.extend([
        f"接收方的复述：\n{restatement.strip()}",
        "请严格按以下格式输出（除这四行外不要输出别的内容）：\n"
        "结论：通过 或 结论：驳回\n"
        "【缺漏】复述遗漏的关键信息（通过时写「无」）\n"
        "【纠正】需要纠正的错误理解（通过时写「无」）\n"
        "【理由】一句话说明通过或驳回的原因",
    ])
    return [Message.system(_NO_TOOL_SYSTEM), Message.user("\n\n".join(lines))]


def _parse_restatement(text: str) -> dict | None:
    """复述的结构校验：五个小节齐全且各有正文、总长不超限才算有效。

    只认小节存在与内容非空，不要求出现顺序——模型偶尔调整小节次序不该把
    一份内容正确的复述打成结构失败；缺节或空节才是真正无法核验的信号。
    """
    if not text or len(text) > _RELAY_RESTATEMENT_MAX_CHARS:
        return None
    bounds: list[tuple[str, int]] = []
    for marker in _RELAY_RESTATEMENT_SECTIONS:
        idx = text.find(marker)
        if idx < 0:
            return None
        bounds.append((marker, idx))
    bounds.sort(key=lambda item: item[1])
    for i, (marker, idx) in enumerate(bounds):
        end = bounds[i + 1][1] if i + 1 < len(bounds) else len(text)
        if not text[idx + len(marker):end].strip():
            return None
    return {"sections": [marker for marker, _ in bounds]}


def _parse_verdict(text: str) -> dict:
    """核验结论解析：只认「结论：通过 / 结论：驳回」；认不出按未通过处理。"""
    out = {"verdict": "", "missing": "", "corrections": "", "reason": ""}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("结论：") or line.startswith("结论:"):
            value = line.replace("：", ":", 1).split(":", 1)[-1].strip()
            if value.startswith("通过"):
                out["verdict"] = "pass"
            elif value.startswith("驳回"):
                out["verdict"] = "reject"
            break
    for marker, key in (("【缺漏】", "missing"), ("【纠正】", "corrections"), ("【理由】", "reason")):
        idx = text.find(marker)
        if idx >= 0:
            out[key] = text[idx + len(marker):].split("【", 1)[0].strip()[:600]
    return out


def _ordered(workflow: RelayWorkflow) -> list[str]:
    """串行工作流从起始节点展开的节点 id 顺序。"""
    outgoing = {e.source: e.target for e in workflow.edges}
    out: list[str] = []
    current: str | None = workflow.start_node
    while current is not None and current not in out:
        out.append(current)
        current = outgoing.get(current)
    return out


def _node_of(snapshot: dict, node_id: str) -> dict | None:
    for n in snapshot.get("nodes", []):
        if n["node_id"] == node_id:
            return n
    return None


def _next_node(snapshot: dict, node_id: str) -> dict | None:
    node = _node_of(snapshot, node_id)
    if node is None:
        return None
    for n in snapshot.get("nodes", []):
        if n["ordinal"] == node["ordinal"] + 1:
            return n
    return None


def _reports_of(snapshot: dict, *, upto: int) -> list[dict]:
    out = []
    for n in sorted(snapshot.get("nodes", []), key=lambda x: x["ordinal"]):
        if n["ordinal"] >= upto or not n.get("report"):
            continue
        summary = n["report"].strip().replace("\n", " ")
        out.append({
            "node_id": n["node_id"],
            "slot": n["slot"],
            "report_id": n["report_id"],
            "summary": summary[:_RELAY_SUMMARY_CHARS],
        })
    return out


async def _safe_aclose(provider) -> None:
    try:
        await provider.aclose()
    except Exception:  # noqa: BLE001 - 释放失败不影响主流程
        pass
