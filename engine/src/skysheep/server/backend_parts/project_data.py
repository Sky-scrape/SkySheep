"""项目与会话的数据服务：项目任务清单 / 会话导出 / 项目记忆（AGENTS.md）。

从 backend.py 按职责注释整段搬入。方法体逐字保留，逻辑不变。
三块同属「前端侧栏/设置页按项目取存数据」的职责面：项目任务清单（右侧
「任务清单」页签）、会话导出（md / html 单文件）、项目记忆读写（左侧
「项目记忆」入口）；导出辅助（_fmt_export_dur / _export_*_html /
_html_escape / EXPORT_HTML_TEMPLATE）随 export_session 同域落位。

D1 域挂域注记（拆分批 5b，设计 §2.1 D1）：本文件是「项目与会话数据」面。
字段所有权（D1，构造在主类 __init__）：`instructions_file` /
`instructions_text`（项目说明 AGENTS.md 的装载结果）本文件读写（项目记忆
读取、保存与 mtime 冲突检测写回 instructions_text 后刷新系统词）；装载/
切项目由 _bind_project（ProjectMgmtMixin）写，读取还有
SessionModelMixin._context_detail 与内核 snapshot。本 Mixin 无 __init__。
"""

from __future__ import annotations

import contextlib
import re
from datetime import date
from pathlib import Path

from ... import __version__
from ...core.estimate import format_range
from ...core.prompt import MAX_INSTRUCTIONS_CHARS, load_project_instructions
from ...messages import Message
from ...textio import read_text_file, write_text_file


def _fmt_export_dur(seconds: float) -> str:
    """导出里的时长文案：45 秒 / 3 分 20 秒 / 1 小时 5 分（与界面 fmtEtaDur 同口径）。"""
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s} 秒"
    m, sec = divmod(s, 60)
    if m < 60:
        return f"{m} 分 {sec} 秒" if sec else f"{m} 分钟"
    h, mm = divmod(m, 60)
    return f"{h} 小时 {mm} 分" if mm else f"{h} 小时"


def _export_eta_html(m: Message) -> str:
    """导出 HTML 的用时芯片（无实测耗时的旧消息返回空串，不凭空造记录）。"""
    if not getattr(m, "duration_ms", 0):
        return ""
    est = getattr(m, "estimate", None) or {}
    lo, hi = est.get("min_seconds", 0), est.get("max_seconds", 0)
    text = f"⏱ 用时 {_fmt_export_dur(m.duration_ms / 1000)}"
    if hi:
        text += f" · 预估 {format_range(lo, hi)}"
    title = (
        f' title="预估依据：{_html_escape(str(est.get("basis", "")))}"'
        if est.get("basis") else ""
    )
    return f'<div class="eta"{title}>{_html_escape(text)}</div>'


def _export_thinking_html(m: Message) -> str:
    """导出 HTML 的思考过程折叠块（<details> 无需 JS）；没有推理内容返回空串。"""
    think = m.thinking
    if not think:
        return ""
    ms = m.thinking_ms
    label = "💭 思考过程"
    if ms:
        label += f"（思考 {_fmt_export_dur(ms / 1000)}）"
    return (
        f'<details class="think"><summary>{_html_escape(label)}</summary>'
        f'<div class="think-body">{_html_escape(think)}</div></details>'
    )


def _export_body_text(m: Message) -> str:
    """导出正文：与 to_plain 一致，但省略已单独成段的思考块（避免重复）。

    只对带推理内容的 assistant 消息生效；其余直接走 to_plain。
    """
    if m.role != "assistant" or not m.thinking:
        return m.to_plain()
    kept = m.model_copy(update={
        "content": [b for b in m.content if getattr(b, "type", "") != "thinking"]
    })
    return kept.to_plain()


def _html_escape(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _export_inline_md(line: str) -> str:
    """转义并格式化行内 Markdown（保护行内代码不被加粗/链接误伤）。"""
    escaped = _html_escape(line)
    parts = re.split(r"(`[^`\n]{1,400}`)", escaped)
    rendered: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            rendered.append(f"<code>{part[1:-1]}</code>")
            continue
        seg = re.sub(r"\*\*([^*\n]{1,400})\*\*", r"<b>\1</b>", part)
        seg = re.sub(r"\*([^*\n]{1,400})\*", r"<i>\1</i>", seg)
        seg = re.sub(r"~~([^~\n]{1,400})~~", r"<del>\1</del>", seg)
        seg = re.sub(
            r"\[([^\]]{1,300})\]\((https?://[^)\s]{1,1000})\)",
            r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
            seg,
        )
        rendered.append(seg)
    return "".join(rendered)


def _export_md_html(text: str) -> str:
    """自包含 HTML 导出的轻量 Markdown 渲染（零外部依赖、全转义防注入）。"""
    if not text:
        return ""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    i = 0

    def _flush_para() -> None:
        if not para:
            return
        joined = "<br>".join(_export_inline_md(ln) for ln in para)
        out.append(f"<p>{joined}</p>")
        para.clear()

    while i < len(lines):
        ln = lines[i]
        stripped = ln.strip()
        # 围栏代码块
        if stripped.startswith("```"):
            _flush_para()
            lang = stripped[3:].strip()[:40]
            code_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            lang_hdr = f'<div class="code-lang">{_html_escape(lang)}</div>' if lang else ""
            out.append(
                f'<div class="code-block">{lang_hdr}'
                f'<pre><code>{_html_escape(chr(10).join(code_lines))}</code></pre></div>'
            )
            i += 1
            continue
        if not stripped:
            _flush_para()
            i += 1
            continue
        if re.fullmatch(r"([-*_])\1{2,}", stripped):
            _flush_para()
            out.append("<hr>")
            i += 1
            continue
        hm = re.match(r"^(#{1,4})\s+(.+)$", ln)
        if hm:
            _flush_para()
            lvl = len(hm.group(1))
            out.append(f"<h{lvl}>{_export_inline_md(hm.group(2).strip())}</h{lvl}>")
            i += 1
            continue
        # 表格（当前行和下一行分隔符 |---|）
        if (
            "|" in ln
            and i + 1 < len(lines)
            and re.match(r"^\s*\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$", lines[i + 1])
        ):
            _flush_para()
            headers = [c.strip() for c in ln.strip().strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th_html = "".join(f"<th>{_export_inline_md(c)}</th>" for c in headers)
            tr_html = "".join(
                "<tr>" + "".join(f"<td>{_export_inline_md(c)}</td>" for c in r) + "</tr>"
                for r in rows
            )
            out.append(f"<table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>")
            continue
        # 引用块
        if ln.lstrip().startswith(">"):
            _flush_para()
            q_lines: list[str] = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                q_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{_export_md_html(chr(10).join(q_lines))}</blockquote>")
            continue
        # 无序 / 有序 / 任务列表
        lm = re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$", ln)
        if lm:
            _flush_para()
            ordered = bool(re.match(r"^\s*\d+\.", ln))
            tag = "ol" if ordered else "ul"
            items: list[str] = []
            while i < len(lines):
                m_item = re.match(r"^\s*(?:[-*+]|\d+\.)\s+(.*)$", lines[i])
                if not m_item:
                    break
                item_txt = m_item.group(1)
                tm = re.match(r"^\[( |x|X)\]\s+(.*)$", item_txt)
                if tm and not ordered:
                    chk = " checked" if tm.group(1).lower() == "x" else ""
                    items.append(
                        f'<li class="task"><input type="checkbox" disabled{chk}> '
                        f"{_export_inline_md(tm.group(2))}</li>"
                    )
                else:
                    items.append(f"<li>{_export_inline_md(item_txt)}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        para.append(ln)
        i += 1
    _flush_para()
    return "\n".join(out)


def _export_tool_brief(name: str, inp: dict) -> str:
    """从工具输入参数挑一个简短可读的摘要。"""
    if not isinstance(inp, dict):
        return ""
    for key in ("path", "target_file", "command", "query", "pattern", "url", "title"):
        val = inp.get(key)
        if val:
            s = str(val).strip().replace("\n", " ")
            return s[:80] + ("…" if len(s) > 80 else "")
    return ""


# 会话导出 HTML 模板：自包含单文件（无外部资源），纸墨配色与桌面端一致
EXPORT_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · SkySheep 导出</title>
<style>
  body {{ background: #F5EFDE; color: #1D1A16;
          font: 15px/1.75 "Microsoft YaHei", system-ui, sans-serif; margin: 0; }}
  .wrap {{ max-width: 860px; margin: 0 auto; padding: 40px 20px 80px; }}
  header {{ border-bottom: 2px solid #1D1A16; padding-bottom: 14px; margin-bottom: 26px; }}
  header h1 {{ font-size: 22px; margin: 0 0 6px; }}
  header .meta {{ color: #6b6459; font-size: 13px; }}
  .msg {{ border: 1.5px solid #c9bfa5; border-radius: 10px; padding: 12px 16px; margin: 12px 0;
          background: #fffdf6; overflow-wrap: break-word;
          box-shadow: 0 1px 3px rgba(29,26,22,.08); }}
  .msg.user {{ background: #E8DFC7; border-color: #1D1A16; margin-left: 48px; white-space: pre-wrap; }}
  .msg.ai {{ margin-right: 48px; }}
  .msg.tool {{ background: #faf7ee; color: #57503f; font-size: 13px; }}
  .msg.tool.err {{ border-color: #b03a2e; }}
  .msg.tool summary {{ cursor: pointer; font-weight: 600; }}
  .msg pre {{ margin: 6px 0 0; white-space: pre-wrap; font: 12px/1.6 Consolas, monospace; }}
  .msg .body {{ overflow-wrap: break-word; }}
  .msg .body p {{ margin: 6px 0; }}
  .msg .body h1, .msg .body h2, .msg .body h3, .msg .body h4 {{
    margin: 12px 0 6px; border-bottom: 1px solid #e5dcc5; padding-bottom: 3px;
  }}
  .msg .body code {{
    background: #f2ead5; padding: 1px 4px; border-radius: 4px; font: 13px Consolas, monospace;
  }}
  .msg .body .code-block {{
    margin: 8px 0; border: 1px solid #c9bfa5; border-left: 3px solid #2b6cb0;
    border-radius: 8px; background: #faf5e6; overflow: hidden;
  }}
  .msg .body .code-lang {{
    padding: 2px 10px; font: 11px Consolas, monospace; color: #6b6459;
    background: #f2ead5; border-bottom: 1px solid #e5dcc5;
  }}
  .msg .body .code-block pre {{ margin: 0; padding: 8px 10px; overflow-x: auto; white-space: pre; }}
  .msg .body .code-block code {{ background: none; padding: 0; }}
  .msg .body blockquote {{
    margin: 8px 0; padding: 4px 12px; border-left: 3px solid #2b6cb0; background: #f7f2e4;
  }}
  .msg .body table {{ border-collapse: collapse; margin: 8px 0; width: 100%; font-size: 13px; }}
  .msg .body th, .msg .body td {{ border: 1px solid #c9bfa5; padding: 5px 8px; text-align: left; }}
  .msg .body th {{ background: #f2ead5; }}
  .msg .body ul, .msg .body ol {{ margin: 6px 0; padding-left: 22px; }}
  .msg .body li.task {{ list-style: none; margin-left: -14px; }}
  .compaction {{ margin: 14px 0; padding: 5px 12px; text-align: center; font-size: 12px;
                 color: #6b6459; background: #f2ead5; border: 1px dashed #c9bfa5; border-radius: 999px; }}
  .eta {{ display: inline-block; margin: 0 0 8px; padding: 2px 9px; font-size: 12px;
          color: #6b6459; border: 1px solid #c9bfa5; border-radius: 999px; }}
  .think {{ margin: 0 0 8px; padding: 6px 10px; background: #faf7ee;
            border: 1px dashed #c9bfa5; border-radius: 8px; }}
  .think summary {{ cursor: pointer; font-size: 12px; color: #6b6459; }}
  .think-body {{ margin-top: 6px; font-size: 13px; color: #57503f;
                 white-space: pre-wrap; overflow-wrap: break-word; }}
</style>
</head>
<body>
<div class="wrap">
<header><h1>{title}</h1><div class="meta">由 SkySheep v{version} 导出于 {date} · 纯本地会话记录</div></header>
{body}
</div>
</body>
</html>
"""


class ProjectDataMixin:
    """项目任务清单 / 会话导出 / 项目记忆。

    方法自 backend.py 按职责注释逐字搬入。
    """

    # ---- 项目任务清单（右侧「任务清单」页签；任务与项目绑定，删项目一并删） ----

    def _target_project_id(self, project_id) -> int:
        pid = int(project_id) if project_id else (self.project.id if self.project else 0)
        if not pid:
            raise RuntimeError("没有当前项目")
        return pid

    async def project_task_list(self, project_id: int | None = None) -> dict:
        pid = self._target_project_id(project_id)
        return {"project_id": pid, "tasks": await self.store.list_project_tasks(pid)}

    async def project_task_add(self, params: dict) -> dict:
        title = str(params.get("title") or "").strip()
        if not title:
            raise RuntimeError("任务内容不能为空")
        pid = self._target_project_id(params.get("project_id"))
        task = await self.store.add_project_task(pid, title[:200], str(params.get("detail") or "")[:2000])
        return {"task": task}

    async def project_task_update(self, params: dict) -> dict:
        tid = int(params.get("id") or 0)
        if not tid:
            raise RuntimeError("缺少任务 id")
        title = params.get("title")
        detail = params.get("detail")
        task = await self.store.update_project_task(
            tid,
            title=(str(title).strip()[:200] or None) if title is not None else None,
            detail=None if detail is None else str(detail)[:2000],
            done=(bool(params["done"]) if "done" in params else None),
        )
        if not task:
            raise RuntimeError("任务不存在")
        return {"task": task}

    async def project_task_delete(self, params: dict) -> dict:
        tid = int(params.get("id") or 0)
        if not tid:
            raise RuntimeError("缺少任务 id")
        removed = await self.store.delete_project_task(tid)
        if not removed:
            raise RuntimeError("任务不存在")
        return {"removed": tid}

    async def export_session(self, session_id: str, *, fmt: str = "md") -> dict:
        """导出会话：fmt=md 为 Markdown 原文；fmt=html 为带样式的自包含单文件。

        归属校验（安全审查 B3）：别的项目的会话不能凭枚举到的 id 导出。
        """
        sess = await self._get_owned_session(session_id)
        msgs = await self.store.load_messages(session_id)
        safe_title = re.sub(r"[^\w\-]+", "_", sess.title or sess.id)[:40] or sess.id
        if fmt == "html":
            comp_fn = getattr(self.store, "list_compactions", None)
            compactions = await comp_fn(session_id) if comp_fn else []
            comp_by_seq = {
                int(c["covered_through_seq"]): c
                for c in compactions if c.get("covered_through_seq")
            }
            tool_uses_by_id: dict[str, tuple[str, dict]] = {}
            body = []
            for m in msgs:
                if m.role == "system":
                    continue
                if m.role == "user":
                    body.append(f'<div class="msg user">{_html_escape(m.text)}</div>')
                elif m.role == "assistant":
                    for b in m.content:
                        if getattr(b, "type", "") == "tool_use":
                            tid = getattr(b, "id", "") or ""
                            if tid:
                                tool_uses_by_id[tid] = (getattr(b, "name", ""), getattr(b, "input", {}) or {})
                    # 用时芯片：有实测耗时的消息才加（旧消息没有）
                    chip = _export_eta_html(m)
                    # 思考过程：折叠块（<details> 无需 JS，与界面上的可折叠块对应）
                    think = _export_thinking_html(m)
                    txt_html = _export_md_html(_export_body_text(m))
                    if chip or think or txt_html:
                        body.append(
                            f'<div class="msg ai">{chip}{think}'
                            f'<div class="body">{txt_html}</div></div>'
                        )
                elif m.role == "tool":
                    for b in m.content:
                        content = getattr(b, "content", "")
                        tid = getattr(b, "tool_use_id", "") or ""
                        tname, tinp = tool_uses_by_id.get(tid, ("", {}))
                        err_flag = bool(getattr(b, "is_error", False))
                        err_cls = " err" if err_flag else ""
                        status_ico = "✗" if err_flag else "✓"
                        brief = _export_tool_brief(tname, tinp)
                        title = f"🔧 {_html_escape(tname or '工具')}"
                        if brief:
                            title += f" · <code>{_html_escape(brief)}</code>"
                        title += f" · {status_ico}"
                        body.append(
                            f'<details class="msg tool{err_cls}"><summary>{title}</summary>'
                            f'<pre>{_html_escape(content[:2000]) or "(无输出)"}</pre></details>'
                        )
                seq_val = getattr(m, "seq", None)
                if seq_val and int(seq_val) in comp_by_seq:
                    c = comp_by_seq[int(seq_val)]
                    bm = c.get("before_messages", 0)
                    am = c.get("after_messages", 0)
                    body.append(
                        f'<div class="compaction">🗜 上下文压缩（{bm} → {am} 条消息）</div>'
                    )
            html = EXPORT_HTML_TEMPLATE.format(
                title=_html_escape(sess.title or sess.id),
                date=date.today().isoformat(),
                version=__version__,
                body="\n".join(body),
            )
            return {"filename": f"skysheep-{safe_title}.html", "html": html}
        lines = [f"# SkySheep 会话 · {sess.title or sess.id}", ""]
        for m in msgs:
            if m.role == "system":
                continue
            lines.append(f"## {m.role}")
            # 用时：随正文标题行一起给出（旧消息没有实测耗时则省略）
            if m.role == "assistant" and getattr(m, "duration_ms", 0):
                est = getattr(m, "estimate", None) or {}
                lo, hi = est.get("min_seconds", 0), est.get("max_seconds", 0)
                eta = f"用时 {_fmt_export_dur(m.duration_ms / 1000)}"
                if hi:
                    eta += f" · 预估 {format_range(lo, hi)}"
                lines.append("")
                lines.append(f"> ⏱ {eta}")
            # 思考过程：导出时保留完整推理文本（界面里是折叠块，导出用引用块区分）。
            # 单独成段后，正文不再重复带 [thinking]（见 _export_body_text）。
            think = m.thinking if m.role == "assistant" else ""
            if think:
                lines.append("")
                lines.append("### 💭 思考过程")
                lines.append("")
                lines.extend(f"> {ln}" for ln in think.splitlines())
            lines.append("")
            lines.append(_export_body_text(m))
            lines.append("")
        return {
            "filename": f"skysheep-{safe_title}.md",
            "markdown": "\n".join(lines),
        }

    # ---- 项目记忆（AGENTS.md 等，前端侧栏「项目记忆」入口） ----

    def _resolve_instructions_path(self) -> Path | None:
        """解析项目记忆文件路径：缓存路径失效或尚为空时重新探测工作目录。

        Agent 在对话里 via write_file 新建 AGENTS.md/CLAUDE.md 后，
        _bind_project 时的空缓存会滞后；按工作目录实时探测可确保右侧面板、
        冲突守卫与定期整理都看见新落盘的文件。
        """
        if self.instructions_file:
            p = Path(self.instructions_file)
            if p.is_file():
                return p
        if self.working_dir is not None:
            found, _ = load_project_instructions(Path(self.working_dir))
            if found:
                self.instructions_file = found
                return Path(found)
            # 若原指向的文件已被删且工作目录里也没有任何说明文件，清掉陈旧路径
            self.instructions_file = None
            return None
        return Path(self.instructions_file) if self.instructions_file else None

    async def get_instructions(self) -> dict:
        text = ""
        enc_text = ""
        certain = True
        p = self._resolve_instructions_path()
        if p is not None and p.is_file():
            try:
                # 走 textio 探测编码：GBK 等非 UTF-8 的 AGENTS.md 不再被读成
                # 一串替换字符（此前 utf-8+replace 读完一旦保存就把乱码写死了）
                loaded = read_text_file(p)
                text = loaded.text
                if loaded.encoding != "utf-8":
                    enc_text = loaded.encoding.upper()
                certain = loaded.certain
            except OSError:
                text = ""
        mtime = 0.0
        if p is not None:
            try:
                mtime = round(p.stat().st_mtime, 3)
            except OSError:
                mtime = 0.0
        # mtime 供右侧面板保存时比对：编辑期间定期整理重写过 AGENTS.md 就拒绝覆盖
        return {"path": str(p) if p is not None else None, "text": text, "mtime": mtime,
                "encoding_text": enc_text, "editable": certain}

    async def save_instructions(self, text: str, base_mtime: float | None = None) -> dict:
        """保存项目记忆并立即刷新系统提示词（对当前会话也生效）。

        落盘走 textio：沿用文件原本的编码与行尾符（新建文件 UTF-8 + LF），
        原子写；超出 MAX_INSTRUCTIONS_CHARS 的部分截掉，但不静默——truncated /
        original_chars / limit 随结果带回，由界面明示。"""
        original_chars = len(text)
        truncated = original_chars > MAX_INSTRUCTIONS_CHARS
        text = text[:MAX_INSTRUCTIONS_CHARS]
        lock = getattr(self, "_memory_io_lock", None)
        async with (lock if lock is not None else contextlib.nullcontext()):
            path = self._resolve_instructions_path()
            if path is None:
                if self.working_dir is None:
                    raise RuntimeError(
                        "当前没有项目，无法保存项目记忆——先在侧栏「项目」区点 ＋ 添加项目并选择一个文件夹。"
                    )
                path = Path(self.working_dir) / "AGENTS.md"
            if base_mtime is not None:
                try:
                    cur = round(path.stat().st_mtime, 3)
                except OSError:
                    cur = 0.0
                bm = float(base_mtime)
                if (bm > 0 and cur != bm) or (bm == 0.0 and cur > 0.0):
                    raise RuntimeError(
                        "项目记忆在你编辑期间被更新过（如定期整理已重写或新建了 AGENTS.md），"
                        "本次保存已阻止；请点「重读」后再编辑保存"
                    )
            self.instructions_file = str(path)
            # 沿用原编码与行尾符；文件还不存在（首次创建）时按 UTF-8 + LF。
            # 编码探不确定意味着原文件读出来就带替换字符——按它写回等于把乱码固化，
            # 按项目规范「宁可拒绝写」，直接报错指路
            enc, nl = "utf-8", "\n"
            if path.is_file():
                try:
                    loaded = read_text_file(path)
                except OSError:
                    loaded = None
                if loaded is not None and not loaded.certain:
                    raise RuntimeError(
                        "这份 AGENTS.md 的编码无法识别（读出来是替换字符），"
                        "为避免写坏原文件已拒绝保存；请在外部编辑器里把它转成 UTF-8 后重试"
                    )
                if loaded is not None:
                    enc, nl = loaded.encoding, loaded.newline
            try:
                write_text_file(path, text, enc, nl)
            except (OSError, UnicodeEncodeError) as e:
                raise RuntimeError(f"写入失败: {e}") from None
            self.instructions_text = text
        self._refresh_system_prompts()
        try:
            mtime = round(path.stat().st_mtime, 3)
        except OSError:
            mtime = 0.0
        return {"saved": True, "path": str(path), "chars": len(text), "mtime": mtime,
                "truncated": truncated, "original_chars": original_chars,
                "limit": MAX_INSTRUCTIONS_CHARS}
