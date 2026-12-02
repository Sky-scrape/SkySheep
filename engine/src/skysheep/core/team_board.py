"""团队工单模型与状态机。

TeamTask 与 TeamBoard 只负责工单数据和状态转换；团队编排、频道消息与
WS 适配留在 team.py。TeamError 由 team_store 提供，保证团队各域共享同一
异常类型。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .team_store import TeamError

_DEFAULT_REDO_LIMIT = 2

# 工单文本字段的上限（add 落板时截断）：title/accept/detail 都会被原样注入
# 成员唤醒提示词（team._build_wake_prompt），登记文本是队员提示词的注入面，
# 无上限等于一条无限长的注入通道，还可能一条工单吃满队员整轮上下文。取值
# 对齐既有先例：标题 180（tasks_from_adversarial 的拼装上限）、字段 2000
# （对抗来源建单的 description/evidence 等字段上限）、说明 8000（detail 既有上限）。
TEAM_TITLE_MAX_CHARS = 180
TEAM_ACCEPT_MAX_CHARS = 2_000
TEAM_DETAIL_MAX_CHARS = 8_000
TEAM_SUMMARY_MAX_CHARS = 1_200
TEAM_SCOPE_PATHS_MAX = 16
TEAM_CHECKLIST_MAX = 12

# 快照回放（restore）接受的工单状态集：与状态机的节点一一对应
#（TeamBoard._TRANSITIONS 的键集，模块级另立一份避免引用类体）
_STATUS_VALUES = frozenset({"pending", "in_progress", "review", "done", "error"})
_DEP_MODES = frozenset({"all", "any"})


def _norm_str_list(items: list[str] | None, *, limit: int, max_len: int = 240) -> list[str]:
    result: list[str] = []
    for raw in items or []:
        text = str(raw or "").strip()
        if not text:
            continue
        text = text[:max_len]
        if text not in result:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _status_label(status: str) -> str:
    return {
        "pending": "待办", "in_progress": "进行中", "review": "待验收",
        "done": "完成", "error": "失败",
    }.get(status, status)


@dataclass
class TeamTask:
    """工单（叫「工单」不叫「任务」——「任务」是右面板容器词，设计 §5）。"""

    id: str
    title: str
    assignee: str
    type: str = "exec"  # exec（执行型，带工具）/ advisor（顾问型，只出意见）——工单级属性
    deps: list[str] = field(default_factory=list)
    accept: str = ""  # 验收标准
    status: str = "pending"  # pending / in_progress / review / done / error
    redo: int = 0  # 被打回次数
    created_at: float = field(default_factory=time.time)
    detail: str = ""
    source: dict = field(default_factory=dict)
    # 是否允许编排器自动派发：对抗发现转来的顾问工单要求用户显式派工，
    # 置 False 后只停在待办（自动循环的 _dispatch_ready 不会捡它）
    auto_dispatch: bool = True
    dep_mode: str = "all"  # all（全部前置完成）| any（任一前置完成）
    blind_context: bool = False  # 独立/盲审隔离：唤醒时不注入同组其余成员频道聊天
    scope_paths: list[str] = field(default_factory=list)  # 声明文件/目录边界（用于并集冲突判定）
    checklist: list[str] = field(default_factory=list)  # 单 Agent 闭环步骤清单（内化耦合步骤）
    cc_members: list[str] = field(default_factory=list)  # 完成后结论抄送对象
    result_summary: str = ""  # 最近一轮报告/交付摘要（自动注入下游依赖工单）
    report_path: str = ""  # 若完整报告落盘，登记路径供下游按需续读

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "assignee": self.assignee,
            "type": self.type, "deps": list(self.deps), "accept": self.accept,
            "status": self.status, "redo": self.redo, "created_at": self.created_at,
            "detail": self.detail, "source": dict(self.source),
            "auto_dispatch": self.auto_dispatch,
            "dep_mode": self.dep_mode,
            "blind_context": self.blind_context,
            "scope_paths": list(self.scope_paths),
            "checklist": list(self.checklist),
            "cc_members": list(self.cc_members),
            "result_summary": self.result_summary,
            "report_path": self.report_path,
        }


class TeamBoard:
    """工单板与状态机。板由三方触达，成员仍不改板（频道消息不可执行）：

    - 用户：WS 方法（team.task_add / task_update，一期）；
    - AI 总管：内部团队工具（team_assign / accept / reject / reassign / drop，
      二期，全部只能落在状态机允许的边上）；
    - 自动循环：派发（待办→进行中）与「成员交报告→待验收」（二期）。

    状态机（设计 §5）：待办 ──派工──▶ 进行中 ──交报告──▶ 待验收
    ──验收通过──▶ 完成；待验收 ──打回(redo+1)──▶ 进行中。
    另有 待办/进行中/待验收 ──▶ 失败（放弃；待办的失败出口用于依赖链卡死
    工单的强制裁定「砍掉」）、失败 ──▶ 进行中（重新派工/改派）；完成是终态。
    """

    _TRANSITIONS: dict[str, set[str]] = {
        "pending": {"in_progress", "error"},
        "in_progress": {"review", "error"},
        "review": {"done", "in_progress", "error"},
        "error": {"in_progress"},
        "done": set(),
    }

    def __init__(
        self, redo_limit: int = _DEFAULT_REDO_LIMIT, members: list[str] | None = None,
    ) -> None:
        self._tasks: dict[str, TeamTask] = {}
        self._counter = 0
        self.redo_limit = max(0, int(redo_limit))
        self.members = list(members or [])  # 指派校验用（建队后由编排器填）

    # ---- 查询 ----

    def get(self, task_id: str) -> TeamTask | None:
        return self._tasks.get(task_id)

    def tasks(self) -> list[TeamTask]:
        return list(self._tasks.values())

    def by_assignee(self, member: str) -> list[TeamTask]:
        return [t for t in self._tasks.values() if t.assignee == member]

    def active_exec_tasks(self, member: str) -> list[TeamTask]:
        """名下进行中的执行型工单：成员本轮挂工具表（执行型）还是空表（顾问型）。"""
        return [
            t for t in self._tasks.values()
            if t.assignee == member and t.type == "exec" and t.status == "in_progress"
        ]

    def dispatchable(self) -> list[TeamTask]:
        """可自动派发的待办工单（依赖全部完成且未标记「只能手动派工」）。"""
        return [
            t for t in self._tasks.values()
            if t.status == "pending" and t.auto_dispatch and self.deps_satisfied(t)
        ]

    def deps_satisfied(self, task: TeamTask) -> bool:
        if not task.deps:
            return True
        if task.dep_mode == "any":
            return any(
                (dep := self._tasks.get(task_id)) is not None and dep.status == "done"
                for task_id in task.deps
            )
        return all(
            (dep := self._tasks.get(task_id)) is not None and dep.status == "done"
            for task_id in task.deps
        )

    def dependency_artifacts(self, task: TeamTask) -> list[dict]:
        """按声明顺序列出已完成前置工单的产出摘要与报告路径（供唤醒自动注入）。"""
        artifacts: list[dict] = []
        for task_id in task.deps:
            dep = self._tasks.get(task_id)
            if dep is None or dep.status != "done":
                continue
            artifacts.append({
                "id": dep.id,
                "title": dep.title,
                "assignee": dep.assignee,
                "result_summary": dep.result_summary,
                "report_path": dep.report_path,
            })
        return artifacts

    def incomplete(self) -> list[TeamTask]:
        return [t for t in self._tasks.values() if t.status != "done"]

    def all_done(self) -> bool:
        return bool(self._tasks) and not self.incomplete()

    # ---- 快照回放（常驻团队复用，T3.2）----

    def restore(self, tasks: list[dict]) -> tuple[int, int]:
        """按快照回放工单板：原 id、原状态、原指派，自增序号越过历史号。

        逐条尽力而为、坏条目跳过（快照是上一次运行落盘的板面，其间模板名册
        可能已改、数据可能损坏）：指派对象不在当前名册、状态未知、缺 id/标题
        或 id 撞已有工单的条目不回放；deps 只保留指向已回放工单的引用（坏引用
        会让依赖判定永远不满、工单永远派不出去——引用目标本身被跳过时同样
        清除）。返回 (回放条数, 跳过条数)。不做状态机流转校验——快照状态是
        上一次运行的真实落点，原样上板。
        """
        rows = [r for r in (tasks or []) if isinstance(r, dict)]
        restored: list[TeamTask] = []
        for raw in rows:
            task_id = str(raw.get("id") or "").strip()
            title = str(raw.get("title") or "").strip()
            assignee = str(raw.get("assignee") or "").strip()
            status = str(raw.get("status") or "").strip()
            if not task_id or task_id in self._tasks or not title \
                    or assignee not in self.members or status not in _STATUS_VALUES:
                continue
            try:
                redo = max(0, int(raw.get("redo") or 0))
                created = float(raw.get("created_at") or 0.0)
            except (TypeError, ValueError):
                redo, created = 0, 0.0
            dep_mode_raw = str(raw.get("dep_mode") or "all").strip().lower()
            dep_mode = dep_mode_raw if dep_mode_raw in _DEP_MODES else "all"
            cc = [
                m for m in _norm_str_list(raw.get("cc_members"), limit=12, max_len=80)
                if m in self.members
            ]
            restored.append(TeamTask(
                id=task_id, title=title, assignee=assignee,
                type=raw.get("type") if raw.get("type") in ("exec", "advisor") else "exec",
                deps=list(dict.fromkeys(str(x) for x in raw.get("deps") or [])),
                accept=str(raw.get("accept") or ""),
                status=status, redo=redo,
                created_at=created or time.time(),
                detail=str(raw.get("detail") or ""),
                source=dict(raw["source"]) if isinstance(raw.get("source"), dict) else {},
                auto_dispatch=bool(raw.get("auto_dispatch", True)),
                dep_mode=dep_mode,
                blind_context=bool(raw.get("blind_context", False)),
                scope_paths=_norm_str_list(raw.get("scope_paths"), limit=TEAM_SCOPE_PATHS_MAX),
                checklist=_norm_str_list(raw.get("checklist"), limit=TEAM_CHECKLIST_MAX),
                cc_members=cc,
                result_summary=str(raw.get("result_summary") or "")[:TEAM_SUMMARY_MAX_CHARS],
                report_path=str(raw.get("report_path") or "")[:300],
            ))
            m = re.fullmatch(r"T(\d+)", task_id)
            if m:
                self._counter = max(self._counter, int(m.group(1)))
        # deps 收敛到「实际回放上板的 id」：先集齐再过滤，指向被跳过条目的
        # 引用一并清除（回放前无法知道哪些行能上板，逐条过滤会看错对象）
        restored_ids = {t.id for t in restored}
        for task in restored:
            task.deps = [d for d in task.deps if d in restored_ids and d != task.id]
        for task in restored:
            self._tasks[task.id] = task
        return len(restored), len(rows) - len(restored)

    # ---- 变更（全部只应由用户的 WS 方法触达）----

    def add(
        self, title: str, assignee: str, type: str = "exec",
        accept: str = "", deps: list[str] | None = None,
        detail: str = "", source: dict | None = None,
        auto_dispatch: bool = True,
        dep_mode: str = "all",
        blind_context: bool = False,
        scope_paths: list[str] | None = None,
        checklist: list[str] | None = None,
        cc_members: list[str] | None = None,
    ) -> TeamTask:
        title = (title or "").strip()
        if not title:
            raise TeamError("工单标题不能为空")
        if assignee not in self.members:
            raise TeamError(f"指派对象「{assignee}」不在团队名册中")
        if type not in ("exec", "advisor"):
            raise TeamError(f"工单类型只能是 exec（执行型）或 advisor（顾问型），收到：{type}")
        mode = str(dep_mode or "all").strip().lower()
        if mode not in _DEP_MODES:
            raise TeamError(f"依赖模式只能是 all 或 any，收到：{dep_mode}")
        dep_ids = [d for d in dict.fromkeys(deps or []) if d]
        for dep in dep_ids:
            if dep not in self._tasks:
                raise TeamError(f"依赖的工单 {dep} 不存在")
        cc_clean: list[str] = []
        for member in _norm_str_list(cc_members, limit=12, max_len=80):
            if member not in self.members:
                raise TeamError(f"抄送对象「{member}」不在团队名册中")
            if member != assignee:
                cc_clean.append(member)
        self._counter += 1
        task = TeamTask(
            id=f"T{self._counter}", title=title[:TEAM_TITLE_MAX_CHARS],
            assignee=assignee,
            type=type, deps=dep_ids,
            accept=(accept or "").strip()[:TEAM_ACCEPT_MAX_CHARS],
            detail=(detail or "")[:TEAM_DETAIL_MAX_CHARS],
            source=dict(source or {}),
            auto_dispatch=bool(auto_dispatch),
            dep_mode=mode,
            blind_context=bool(blind_context),
            scope_paths=_norm_str_list(scope_paths, limit=TEAM_SCOPE_PATHS_MAX),
            checklist=_norm_str_list(checklist, limit=TEAM_CHECKLIST_MAX),
            cc_members=cc_clean,
        )
        self._tasks[task.id] = task
        return task

    def record_result(
        self, task_id: str, summary: str = "", report_path: str = "",
    ) -> TeamTask | None:
        """记录工单最近一次成员产出摘要与可选报告路径，供下游依赖自动注入。"""
        task = self._tasks.get(task_id)
        if task is None:
            return None
        clean_summary = (summary or "").strip()
        if clean_summary:
            task.result_summary = clean_summary[:TEAM_SUMMARY_MAX_CHARS]
        clean_path = (report_path or "").strip()
        if clean_path:
            task.report_path = clean_path[:300]
        return task

    def set_status(self, task_id: str, status: str) -> TeamTask:
        """状态流转。review → in_progress 视为打回（redo+1，受 redo_limit 约束）。"""
        task = self._tasks.get(task_id)
        if task is None:
            raise TeamError(f"工单 {task_id} 不存在")
        if status == task.status:
            return task
        if status not in self._TRANSITIONS.get(task.status, set()):
            raise TeamError(
                f"工单 {task_id} 不能从「{_status_label(task.status)}」"
                f"流转到「{_status_label(status)}」"
            )
        if status == "in_progress":
            # 派工/打回/重派都要过依赖关：依赖未满足不派发（设计 §5；支持 all / any 门控）
            if task.deps and not self.deps_satisfied(task):
                if task.dep_mode == "any":
                    raise TeamError(
                        f"工单 {task_id} 需要任一前置依赖完成后才能派发（{'、'.join(task.deps)}）"
                    )
                waiting = [
                    dep for dep in task.deps
                    if (t := self._tasks.get(dep)) is None or t.status != "done"
                ]
                raise TeamError(
                    f"工单 {task_id} 的依赖工单未完成（{'、'.join(waiting)}），不能派发"
                )
            if task.status == "review":
                if task.redo >= self.redo_limit:
                    raise TeamError(
                        f"工单 {task_id} 已被打回 {task.redo} 次，达到上限（{self.redo_limit}）："
                        "请改派他人、换顾问型工单替代，或标记 error 放弃"
                    )
                task.redo += 1
        task.status = status
        return task

    def mark_error(self, task_id: str, reason: str = "") -> TeamTask:
        """失败收尾（放弃；用户的 WS 方法或 AI 总管的 team_drop 工具触达）。

        待办也可放弃：依赖链卡死的待办工单落「砍掉」裁定（设计 §9），否则
        强制裁定指令里的 team_drop 对这类工单无单可落。
        """
        task = self._tasks.get(task_id)
        if task is None:
            raise TeamError(f"工单 {task_id} 不存在")
        if task.status not in ("pending", "in_progress", "review"):
            raise TeamError(f"工单 {task_id} 当前不在待办/进行中/待验收，不能标记失败")
        task.status = "error"
        if reason:
            task.accept = (task.accept + "\n" if task.accept else "") + f"失败原因：{reason}"
        return task

    def reassign(
        self, task_id: str, new_assignee: str, type: str | None = None, note: str = "",
    ) -> TeamTask:
        """改派（AI 总管的 team_reassign 工具触达；用户改派走 task_update + 重派）。

        只接受 待验收/失败 两种在板状态：失败是重派（error → 进行中的既有边），
        待验收是验收不合格的换人。待验收改派的 redo 口径：
        - 未超打回上限：视同打回（redo+1）；
        - 已超上限（强制裁定出口）：redo 清零——新队员拿全新的打回预算，
          「换人再换人」的滥用由全局轮次上限兜底（设计 §9 的兜底层）。
        new_assignee 必须不同于当前指派（改派他人，设计 §5）；想给原队员新的
        机会 = 放弃后用新工单重来。type 传入时同时改工单类型
        （降级为顾问型的强制裁定出口）。依赖必然已满足（派发时已过关，
        完成是终态不会回退），不再重复校验。
        """
        task = self._tasks.get(task_id)
        if task is None:
            raise TeamError(f"工单 {task_id} 不存在")
        if task.status not in ("review", "error"):
            raise TeamError(f"工单 {task_id} 当前不在待验收/失败，不能改派")
        if new_assignee not in self.members:
            raise TeamError(f"改派对象「{new_assignee}」不在团队名册中")
        if new_assignee == task.assignee:
            raise TeamError(
                f"改派对象必须不同于当前指派队员「{task.assignee}」"
                "（给原队员新的机会：先放弃该工单，再建新工单指派给他）"
            )
        if type is not None and type not in ("exec", "advisor"):
            raise TeamError(f"工单类型只能是 exec（执行型）或 advisor（顾问型），收到：{type}")
        over_limit = task.status == "review" and task.redo >= self.redo_limit
        task.assignee = new_assignee
        if type is not None:
            task.type = type
        if task.status == "review":
            task.redo = 0 if over_limit else task.redo + 1
        task.status = "in_progress"
        if note:
            task.accept = (task.accept + "\n" if task.accept else "") + f"改派注记：{note}"
        return task
