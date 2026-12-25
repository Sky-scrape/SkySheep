"""上下文管理：token 估算与历史压缩（compaction）。

长会话的历史会撑爆模型上下文窗口。策略：
- 估算 token（CJK 与西文分开折算，见下；真实 usage 用来兜底下限）；
- 超过 context_limit_tokens 时，保留 system + 最近 keep_recent 条消息，
  其余历史用一次专用 LLM 调用生成结构化摘要，替换为单条 user 消息；
- 切分边界保证「保留段」不以孤儿 tool_result 开头（协议一致性要求）。
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from pathlib import Path

from ..events import CompactionEvent
from ..messages import Message
from ..models.base import ProviderDone, ProviderTextDelta
from ..textio import read_text_file, write_text_atomic
from .collab_budget import BudgetExceeded, RunBudget
from .provider_errors import is_transient_error

logger = logging.getLogger("skysheep.core.context")

# 西文/代码约 3.5 字符一个 token；CJK 一个字符约 0.7 个 token。
# 早期版本一律按 3.5 折算，中文会话的占用率会被低估约 2 倍（中文并不是
# 3.5 个字符才一个 token），环形仪表显得很乐观、自动压缩触发过晚，
# 长中文会话有撞上上游上下文上限直接报错的风险。
OTHER_CHARS_PER_TOKEN = 3.5
CJK_TOKENS_PER_CHAR = 0.7
# CJK 标点 / 假名 / 汉字（含扩展 A、兼容区、扩展 B 以上）/ 全角符号
_CJK_RE = re.compile(
    "[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
    "\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff]"
)

COMPACT_SYSTEM = (
    "You are a conversation summarizer for a coding agent. "
    "Produce a dense, factual summary in the SAME LANGUAGE as the conversation."
)

# 压缩摘要消息的识别标记。摘要以一条 user 消息的形式插进历史（对模型来说这是
# 最自然的「此前对话」载体），但它是引擎的上下文管理产物、不是用户说的话：
# 落库与回传前端时都要能把它认出来（见 server/backend.py 的轮末落库）。
# 标记文本只能由这里的常量生成，不要 elsewhere 再字面量写一份，否则两边会走偏。
SUMMARY_OPEN_TAG = "<earlier-conversation-summary>"
SUMMARY_CLOSE_TAG = "</earlier-conversation-summary>"
SUMMARY_NOTE = "(以上是此前对话的摘要，原始消息已省略。)"
# 压缩时原文落盘的目录名（相对工作目录，与 .skysheep/reports 同一层）。
# 「摘要 + 指针」而不是「只摘要」：摘要一定丢细节（路径、数字、报错原文），
# 而完整原文在 messages 表与这份文件里都还在，模型按需取回即可——即
# Super-agent 那套 Inline / Spill 的最小可用版。
TRANSCRIPT_DIR = "transcripts"
# 单份 transcript 的字符上限：超过就截断并注明。压缩本来就是为了省窗口，
# 落盘不该反过来把磁盘写爆（一次压缩的量级通常是几十万字符）。
MAX_TRANSCRIPT_CHARS = 2_000_000


def is_compaction_summary(m: Message) -> bool:
    """这条消息是不是 compact_history 生成的压缩摘要。"""
    return m.role == "user" and m.text.lstrip().startswith(SUMMARY_OPEN_TAG)

COMPACT_USER_TEMPLATE = """\
Summarize the conversation segment below for an AI agent that will continue the task \
with no other memory. Capture, in compact markdown:
1. The user's goal(s) and any constraints
2. What has been done so far (files created/modified, commands run, key results)
3. Important file paths, errors encountered and their causes, decisions made
4. What remains to be done

--- CONVERSATION SEGMENT ---
{transcript}
--- END ---"""

# 进入压缩提示词的单条消息上限：触发压缩时历史已经逼近窗口，把超长的
# 工具结果（单条最多 3 万字符）原样再发一遍，压缩请求自己就会先吃 400——
# 最容易失败的时刻恰好最需要它成功。保头去尾：摘要要的是事实与进展，
# 不是逐字全文。
COMPACT_MSG_CHAR_LIMIT = 8_000
COMPACT_MSG_KEEP_TAIL = 1_500

# ---- 摘要请求的总量预算（M1）----
# 单条 8k 截断之外，transcript 加起来也要装进模型窗口：触发压缩时历史已逼近
# 上限，摘要请求自身超窗会先吃上游 400 → compaction_stuck，此后自动压缩与
# 手动 /compact 持续失败——最容易失败的时刻恰好最需要它成功。预算按
# 「上下文上限 - 请求外壳 - 摘要输出余量」保守折算成字符（1 token ≈ 1 字符：
# CJK 实际约 0.7 token/字、西文更省，只会少留不会超，超限的代价是整场压缩
# 白跑，宁保守；与 roundtable._fusion_draft_budget 同口径）。
COMPACT_TRANSCRIPT_CHAR_LIMIT = 48_000  # 上下文未知（<=0）时的兜底总量
COMPACT_SUMMARY_MARGIN_TOKENS = 4_000  # 给摘要输出留的 token 余量
MIN_COMPACT_TRANSCRIPT_CHARS = 2_000  # 剩余空间极小时预算的绝对下限
# 等比缩放后单条正文（不含截断标记）至少保留的字符：低于它截不出有信息量的
# 片段，宁可整体省略（条数在 transcript 末尾注明）。
MIN_FRAGMENT_CHARS = 40
_COMPACT_CLIP_MARK = "…（本条已按预算截断）"
# 给「另有 N 条消息整体省略」注记预留的字符（算进预算内；片段间连接符另按
# 条数预扣，见 _clip_transcript_total）。
_COMPACT_OMIT_NOTE_RESERVE = 80

# 压缩摘要调用的瞬态错误重试：限流/超时这类一闪而过的故障不该让整轮对话
# 以 ok=false 收场（主循环同类错误有 3 次退避重试，见 agent.py）。这里给
# 2 次；耗尽（或非瞬态错误）记日志并返回 None——调用方已有的 compaction_stuck
# 路径会自然降级为「本轮不压缩、继续跑」。摘要可从零重生成，不存在主循环
# 「已吐出内容不能重放」的顾虑。
COMPACT_STREAM_RETRIES = 2
COMPACT_RETRY_BASE_DELAY_S = 1.5


def _clip_for_transcript(text: str) -> str:
    if len(text) <= COMPACT_MSG_CHAR_LIMIT:
        return text
    return (
        text[: COMPACT_MSG_CHAR_LIMIT - COMPACT_MSG_KEEP_TAIL]
        + "\n…（本条过长，中间已截断）…\n"
        + text[-COMPACT_MSG_KEEP_TAIL:]
    )


def _compact_transcript_budget(agent) -> int:
    """摘要请求里 transcript 的总字符预算（M1）。

    摘要调用是「system + 模板 + transcript」的全新请求，不携带历史本身：
    预算 = 上下文上限 - 请求外壳 - 摘要输出余量，按 1 token ≈ 1 字符保守折算
    （只会少留不会超；与 roundtable._fusion_draft_budget 同口径）。上下文
    未知（<=0）时退回固定兜底 COMPACT_TRANSCRIPT_CHAR_LIMIT。
    """
    ctx = int(getattr(agent, "context_limit_tokens", 0) or 0)
    if ctx <= 0:
        return COMPACT_TRANSCRIPT_CHAR_LIMIT
    shell = estimate_text_tokens(COMPACT_SYSTEM) + estimate_text_tokens(
        COMPACT_USER_TEMPLATE.format(transcript="")
    )
    room = ctx - shell - COMPACT_SUMMARY_MARGIN_TOKENS
    floor = max(MIN_COMPACT_TRANSCRIPT_CHARS, ctx // 20)
    return min(COMPACT_TRANSCRIPT_CHAR_LIMIT, max(floor, room))


def _clip_transcript_total(chunks: list[str], budget: int) -> tuple[list[str], int]:
    """把进入摘要请求的 transcript 压进总量预算（M1，参照 roundtable.clip_drafts_total）。

    返回 (片段列表, 整体省略的条数)，省略条数由调用方在 transcript 末尾注明。

    - 总量在预算内：原样返回，一条不动。
    - 超预算（常态）：全部消息按同一比例独立缩放（keep = len × 预算/总量，
      没有余额重分配），截断处带标记，摘要模型能看出这里不完整。份额小到
      放不出最小片段的消息不论新旧一律整体省略——长消息保片段、短消息让路，
      换取 sum(int(len × scale)) ≤ 预算 的硬保证。
    - 预算远小于条数（等比份额连最小片段都放不下）：退化为保尾——从最新的
      消息往回装整条，装不下的更早消息整体省略（「先压最旧」落在这里）。
    """
    total = sum(len(c) for c in chunks)
    if budget <= 0 or total <= budget:
        return list(chunks), 0
    # 注记与片段间连接符也占预算：预扣这几十字符，换「总量必不超」的硬保证
    usable = max(0, budget - _COMPACT_OMIT_NOTE_RESERVE - 2 * max(0, len(chunks) - 1))
    allowance = MIN_FRAGMENT_CHARS + len(_COMPACT_CLIP_MARK)
    if usable < allowance * len(chunks):
        # 退化：等比放不出片段，改为保尾——最新的整条优先，更早的整体省略
        out: list[str | None] = [None] * len(chunks)
        left = usable
        for i in range(len(chunks) - 1, -1, -1):
            if len(chunks[i]) <= left:
                out[i] = chunks[i]
                left -= len(chunks[i])
            elif left >= allowance:
                out[i] = chunks[i][: left - len(_COMPACT_CLIP_MARK)] + _COMPACT_CLIP_MARK
                break
            else:
                break  # 装不下整条也放不出片段：剩下的（更早的）全部省略
        dropped = sum(1 for p in out if p is None)
        return [p for p in out if p is not None], dropped
    scale = usable / total
    pieces: list[str | None] = []
    for c in chunks:
        keep = int(len(c) * scale)
        body = keep - len(_COMPACT_CLIP_MARK)
        if body >= MIN_FRAGMENT_CHARS:
            pieces.append(c[:body] + _COMPACT_CLIP_MARK)  # 截断处带标记
        else:
            pieces.append(None)  # 份额放不出片段：整体省略，条数末尾注明
    dropped = sum(1 for p in pieces if p is None)
    return [p for p in pieces if p is not None], dropped


def estimate_text_tokens(text: str) -> int:
    """按字符类别估算 token 数（CJK 与西文分别折算）。"""
    if not text:
        return 0
    if text.isascii():
        return int(len(text) / OTHER_CHARS_PER_TOKEN)
    n = len(text)
    b = len(text.encode("utf-8"))
    # 常见 CJK 字符 UTF-8 为 3 字节（b - n 贡献 +2）；ASCII 为 1 字节（+0）
    cjk_est = (b - n) / 2.0
    other_est = max(0.0, n - cjk_est)
    return int(cjk_est * CJK_TOKENS_PER_CHAR + other_est / OTHER_CHARS_PER_TOKEN)


def estimate_tokens(messages: list[Message]) -> int:
    return estimate_text_tokens("".join(m.to_plain() for m in messages))


def _safe_recent_start(messages: list[Message], keep: int) -> int:
    """返回保留段的起始下标：保证保留段首条不落在 tool_use/tool_result 配对
    中间（协议要求 tool_result 必须紧跟其 assistant tool_use，切在配对中间
    序列化即 400）。

    两类边界都要回退：
    - 保留段首条是 role=="tool"：配对 assistant 在它之前；
    - 保留段首条是 role=="user" 且紧跟着 tool：说明这条 user 插在 tool_result
      中间（旧版本并发批把产图工具的截图 user 消息穿插在工具结果之间；
      agent.py 现已改为整批 tool_result 落齐后追加，但持久化恢复的旧会话
      历史仍是穿插形态），它身后的 tool_result 与身前的同属一个更早的
      assistant(tool_use)，不回退就会留下孤儿 tool_result。

    回退的终点（保留段首条）只有两种合法形态：assistant(tool_use)——它的
    tool_result 全部跟在同段内（回退只发生在 tool / 穿插 user 上，绝不会
    越过 assistant 把保留段切得更靠前）；或普通 user——后面跟 assistant 或
    到头。反向同理：摘要段以 tool_result 结尾时，其配对 assistant 必然也在
    摘要段内。不要对「带 tool_use 的 assistant」回退——长工具链回合的历史
    几乎全是 assistant(tool_use)/tool 交替，无条件回退会一路退到本轮 user，
    导致 to_summarize 为空、整轮压不动（或反复压缩摘要自己）。
    """
    start = max(1, len(messages) - keep)  # 跳过 system（下标 0）

    def _splits_a_pair(idx: int) -> bool:
        if messages[idx].role == "tool":
            return True
        # user 后紧跟 tool：该 user 插在 tool_result 中间（如旧版截图穿插）
        return (
            messages[idx].role == "user"
            and idx + 1 < len(messages)
            and messages[idx + 1].role == "tool"
        )

    while start > 1 and start < len(messages) and _splits_a_pair(start):
        start -= 1
    return max(1, start)


def _ensure_transcript_gitignore(root: Path) -> None:
    """transcripts 目录自带 .gitignore，防 `git add -A` 把会话原文提交进版本库。

    原文可能含用户读过的 .env、密钥、客户数据；用户项目未必忽略 .skysheep/。
    嵌套 .gitignore 只影响这个目录本身，不碰用户自己的 .gitignore，也不依赖
    .git/info/exclude（worktree 下 .git 是文件，未必定位得到）。
    """
    ignore = root / ".gitignore"
    try:
        if ignore.exists():
            text = read_text_file(ignore).text
            if any(line.strip() == "*" for line in text.splitlines()):
                return
            # 已有一份不完全的忽略文件（旧版本/用户手写）：补上通配行，
            # 不覆盖已有内容。目录是引擎自己的产物区，以不泄露为优先。
            write_text_atomic(ignore, text.rstrip("\n") + "\n*\n")
        else:
            write_text_atomic(ignore, "*\n")
    except OSError:
        pass  # 落盘是增强，忽略文件写不出来也不拖垮压缩


def _spill_target(agent, session_id: str) -> tuple[Path, str] | None:
    """transcript 落点：返回 (绝对路径, 给模型看的路径)。

    给模型看的那份优先用相对工作目录的写法（模型的 cwd 就是工作目录，
    read_file 直接可用，也短）；无项目态（工作目录为 None）才给绝对路径。
    目录建不出来就返回 None，压缩照常进行——落盘是增强，不是前置条件。
    """
    base = getattr(agent, "working_dir", None)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^0-9A-Za-z_-]", "", session_id or "")[:24] or "session"
    try:
        if base is not None:
            root = Path(base) / ".skysheep" / TRANSCRIPT_DIR
            shown_dir = f".skysheep/{TRANSCRIPT_DIR}"
        else:
            root = Path.home() / ".skysheep" / TRANSCRIPT_DIR
            shown_dir = str(root)
        root.mkdir(parents=True, exist_ok=True)
        _ensure_transcript_gitignore(root)
        name = f"{safe}-{stamp}.md"
        seq = 1
        while (root / name).exists():
            seq += 1
            name = f"{safe}-{stamp}-{seq}.md"
        shown = f"{shown_dir}/{name}" if base is not None else str(root / name)
        return root / name, shown
    except OSError as e:  # noqa: BLE001 - 磁盘/权限问题不该拖垮压缩
        logger.warning("compact_history: 无法创建 transcript 目录（%s），本次不落盘", e)
        return None


def spill_transcript(agent, messages: list[Message], session_id: str = "") -> str:
    """把即将被摘要替换的原文写到盘上，返回给模型看的路径（失败返回空串）。

    只做「保存 + 报路径」两件事，不做索引、不做切片：模型要哪段自己用
    read_file / grep 找。这样压缩是无损的（对能读盘的模型而言），窗口里
    只留摘要 + 一个指针。
    """
    target = _spill_target(agent, session_id)
    if target is None:
        return ""
    path, shown = target
    parts: list[str] = []
    used = 0
    for m in messages:
        try:
            body = m.to_plain()
        except Exception:  # noqa: BLE001 - 单条坏消息不该毁掉整份 transcript
            body = str(getattr(m, "text", ""))
        chunk = f"[{m.role.upper()}]\n{body}\n\n"
        # 最后一条可能只剩一半：宁可少存也不写出一个看似完整的截断稿
        if used + len(chunk) > MAX_TRANSCRIPT_CHARS:
            parts.append(f"（超出 {MAX_TRANSCRIPT_CHARS} 字符上限，以下内容省略）\n")
            break
        parts.append(chunk)
        used += len(chunk)
    header = (
        f"# 会话原文（压缩前）\n\n"
        f"会话：{session_id or '（未知）'}\n"
        f"落盘：{time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"消息数：{len(messages)}\n\n---\n\n"
    )
    try:
        write_text_atomic(path, header + "".join(parts))
    except OSError as e:  # noqa: BLE001
        logger.warning("compact_history: 原文落盘失败（%s），本次只保留摘要", e)
        return ""
    return shown


async def compact_history(
    agent,  # Agent，避免循环导入用鸭子类型
    keep_recent: int = 8,
    *,
    budget: RunBudget | None = None,
) -> CompactionEvent | None:
    """压缩 agent.history；没有可压缩内容时返回 None。

    ``budget`` 非空时，摘要调用也计入模板预算（每次真实 provider 调用前
    spend、返回的 usage 累计回填）。压缩属于模板运行内的真实模型调用，
    不应绕过 max_calls / max_tokens（审查 finding 17）。
    """
    history = agent.history
    if len(history) <= keep_recent + 1:
        return None

    start = _safe_recent_start(history, keep_recent)
    to_summarize = history[1:start]
    if not to_summarize:
        return None
    recent = history[start:]

    chunks = [
        f"[{m.role.upper()}] {_clip_for_transcript(m.to_plain())}" for m in to_summarize
    ]
    transcript_budget = _compact_transcript_budget(agent)
    clipped, omitted = _clip_transcript_total(chunks, transcript_budget)
    transcript = "\n\n".join(clipped)
    if omitted:
        transcript += f"\n\n（另有 {omitted} 条消息因超出预算整体省略）"
    logger.debug(
        "compact_history: transcript 总量 %d 字符、预算 %d 字符（整体省略 %d 条）",
        sum(len(c) for c in chunks), transcript_budget, omitted,
    )
    summary_parts: list[str] = []
    usage_total = 0
    # 摘要调用与主循环流式一样可能碰上瞬态 429/超时/断流：异常隔离 + 有限
    # 退避重试，耗尽后放弃压缩（返回 None）而不是把异常炸回 run_turn——
    # 那会让整轮对话以 ok=false 终止且不重试。CancelledError 不是 Exception，
    # 用户取消照常穿透。
    for attempt in range(1, COMPACT_STREAM_RETRIES + 2):
        summary_parts = []
        try:
            if budget is not None:
                budget.spend()
            async for pe in agent.provider.stream(
                [
                    Message.system(COMPACT_SYSTEM),
                    Message.user(COMPACT_USER_TEMPLATE.format(transcript=transcript)),
                ],
                [],
            ):
                # 只收正文增量：思考型模型的 reasoning 增量同样带 text 字段，混进摘要
                # 既浪费注入预算又污染事实（与 backend 归档提炼同一过滤口径）
                if isinstance(pe, ProviderTextDelta):
                    summary_parts.append(pe.text)
                elif isinstance(pe, ProviderDone):
                    usage_total += pe.input_tokens + pe.output_tokens
            if budget is not None and usage_total:
                # 增量累加：摘要调用与后续成员/阶段调用各自只知道自己这段
                # 的用量，不能用 add_tokens 的累计值语义互相覆盖。
                budget.add_tokens_delta(usage_total)
            break  # 摘要调用正常完成
        except BudgetExceeded:
            # 预算耗尽不是「压缩失败降级」，必须原样上抛让协作链路收尾
            raise
        except Exception as e:  # noqa: BLE001 - 摘要失败降级为不压缩，不炸整轮
            if attempt > COMPACT_STREAM_RETRIES or not is_transient_error(e):
                logger.warning(
                    "compact_history: 摘要生成失败（%s: %.160s），本轮放弃压缩",
                    type(e).__name__, e,
                )
                return None
            delay = min(COMPACT_RETRY_BASE_DELAY_S * (2 ** (attempt - 1)), 10.0)
            logger.warning(
                "compact_history: 摘要生成失败（%s: %.160s），%.0f 秒后重试（第 %d/%d 次）",
                type(e).__name__, e, delay, attempt, COMPACT_STREAM_RETRIES,
            )
            await asyncio.sleep(delay)
    summary = "".join(summary_parts).strip()
    if not summary:
        return None

    # 摘要成功之后才落盘：摘要失败直接返回 None，此时落一份没人引用的原文
    # 只会在 .skysheep/transcripts 里堆垃圾。
    pointer = spill_transcript(agent, list(to_summarize), getattr(agent, "session_id", ""))
    note = SUMMARY_NOTE
    if pointer:
        note += (
            f"完整原文已落盘：{pointer}"
            "（read_file / grep 可续读；只想找某个关键词时优先用 search_history）。"
        )
    summary_msg = Message.user(
        f"{SUMMARY_OPEN_TAG}\n{summary}\n{SUMMARY_CLOSE_TAG}\n{note}"
    )
    covered_ids = [
        m.id for m in to_summarize
        if not is_compaction_summary(m) and getattr(m, "id", None)
    ]
    covered_through_seq = max(
        (m.seq for m in to_summarize if getattr(m, "seq", None) is not None),
        default=0,
    )
    agent._pending_compaction = {
        "summary_text": summary_msg.text,
        "summary_preview": summary[:600],
        "covered_through_seq": covered_through_seq,
        "covered_ids": covered_ids,
        "before_messages": len(history),
        "after_messages": len(recent) + 2,
    }
    agent.history = [history[0], summary_msg] + list(recent)
    # 压缩后真实历史已缩水：清掉旧轮上报的 last_prompt_tokens 下限与估算缓存，
    # 避免 used_context_tokens() 在下次调模型前一直停留在压缩前的水位
    agent.last_prompt_tokens = 0
    agent._ctx_cache_fp = None
    if hasattr(agent, "note_cache_invalidation"):
        agent.note_cache_invalidation("compaction")
    return CompactionEvent(
        before_messages=len(history),
        after_messages=len(agent.history),
        summary_chars=len(summary),
        covered_through_seq=covered_through_seq,
        summary=summary[:600],
    )


OBS_MASK_PREFIX = "[older tool output pruned:"
OBS_MASK_HEAD_CHARS = 240
OBS_MASK_MIN_CHARS = 1_200


def prune_stale_tool_results(
    agent,
    keep_recent: int = 8,
    min_result_chars: int = OBS_MASK_MIN_CHARS,
) -> int:
    """Observation Masking：对远端旧轮次的超大工具结果做零模型开销折叠。

    在触发昂贵的有损 LLM 摘要前，先把最近 ``keep_recent`` 条之外的旧
    ``ToolResultBlock`` 长正文收缩成短预览（保留首段与工具输出落盘路径指针），
    不发任何 API 请求、不改变工具调用/结果的协议配对结构。返回被折叠的结果数。
    """
    from ..messages import ToolResultBlock

    history = agent.history
    if len(history) <= keep_recent + 1:
        return 0
    cutoff = _safe_recent_start(history, keep_recent)
    if cutoff <= 1:
        return 0
    masked_count = 0
    new_history = list(history)
    for idx in range(1, cutoff):
        m = history[idx]
        if m.role != "tool" or not m.content:
            continue
        changed = False
        new_blocks = []
        for b in m.content:
            if (
                isinstance(b, ToolResultBlock)
                and isinstance(b.content, str)
                and len(b.content) > min_result_chars
                and not b.content.startswith(OBS_MASK_PREFIX)
            ):
                lines = b.content.count("\n") + 1
                head = b.content[:OBS_MASK_HEAD_CHARS].rstrip()
                spill_hint = ""
                if ".skysheep/tool-outputs/" in b.content:
                    m_path = re.search(r"(\.skysheep/tool-outputs/[^\s\]]+)", b.content)
                    if m_path:
                        spill_hint = f"\n(full output: {m_path.group(1)})"
                stub = (
                    f"{OBS_MASK_PREFIX} {len(b.content)} chars, {lines} lines]\n"
                    f"{head}\n…{spill_hint}"
                )
                new_blocks.append(b.model_copy(update={"content": stub}))
                changed = True
                masked_count += 1
            else:
                new_blocks.append(b)
        if changed:
            new_history[idx] = m.model_copy(update={"content": new_blocks})
    if masked_count:
        agent.history = new_history
        agent.last_prompt_tokens = 0
        agent._ctx_cache_fp = None
        if hasattr(agent, "note_cache_invalidation"):
            agent.note_cache_invalidation("observation_masking")
    return masked_count
