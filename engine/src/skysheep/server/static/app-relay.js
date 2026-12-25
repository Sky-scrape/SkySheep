/* 接力（主副屏交替）：右侧看板控制 + 副屏分栏。
 *
 * 主屏 = 当前会话；副屏 = 绑定给这次接力的独立会话。每次「执行」让轮到的一方
 * 跑完整的一轮正常对话（后端走 chat 管道，工具与权限门照常），完成后自动交棒。
 * 这个文件只管控制与轮次展示；两屏的正文由各自的会话界面渲染。 */
"use strict";

let relayDual = null;          // 最近一次快照 {pair|null, turns, main, peer, defaults}
let relayDualPairId = null;    // 当前接力的 pair id（没有则为 null）
let relayDualFilledPairId = null; // 已把 pair 的任务输入回填到界面上的那次 pair id
let relayDualOpenFor = null;   // 这份快照属于哪个主屏会话
let relayDualBusy = false;     // 控制请求在飞（防连点）
let relayDualPerm = null;      // 某一屏在等权限确认 {side,sessionId,toolName,requestId} | null
let relayDualSaveTimer = null; // 任务编辑的防抖保存
let relayDualSyncTimer = null; // 切会话时的面板刷新防抖
let relayDualLoading = null;   // 正在进行的 dual_open（并发入口合流）
let relayDualSeq = 0;
let relayTurnOpen = new Set(); // 展开了「详细内容」的轮次号（重渲染后保持）
let relayTurnOpenPair = null;  // 上面那组展开状态属于哪个 pair
let relayTurnsSig = "";        // 上一次画出的轮次签名（状态帧不变就不重建 DOM）

const RELAY_SIDE_LABEL = { main: "主屏", peer: "副屏" };
const RELAY_STATE_LABEL = {
  idle: "等待执行",
  running: "执行中",
  paused: "已中断",
  interrupted: "上次中断",
};

function relayEl(id) {
  return document.getElementById(id);
}

function relayStatus(text) {
  const el = relayEl("relay-run-status");
  if (el) el.textContent = text;
}

function relayRequestId() {
  relayDualSeq += 1;
  return "relay-" + Date.now().toString(36) + "-" + relayDualSeq;
}

function relayPair() {
  return relayDual && relayDual.pair ? relayDual.pair : null;
}

function relayCurrentSide() {
  const pair = relayPair();
  return pair && pair.current_side === "peer" ? "peer" : "main";
}

function relayNextSide() {
  return relayCurrentSide() === "peer" ? "main" : "peer";
}

// ---------- 打开 / 渲染 ----------

async function relayDualOpen(options = {}) {
  const sid = typeof currentSessionId !== "undefined" ? currentSessionId : null;
  if (!sid) {
    relayDual = null;
    relayDualPairId = null;
    relayDualOpenFor = null;
    relayDualRender();
    relayStatus("先在主界面打开一个会话，再开始接力");
    return null;
  }
  let data;
  try {
    // 侧栏入口与右侧面板加载可能同时触发：合流成一次请求，避免并发创建副屏
    if (relayDualLoading) {
      data = await relayDualLoading;
    } else {
      relayDualLoading = request("relay.dual_open", {
        session_id: String(sid),
        create_peer: !!options.createPeer,
      });
      try {
        data = await relayDualLoading;
      } finally {
        relayDualLoading = null;
      }
    }
    // 并发加载的旧响应可能晚于「创建副屏」那次到达：已经开着的副屏不能被它抹掉
    const previousPeer = relayDual && relayDualOpenFor === String(sid) ? relayDual.peer : null;
    const keepPeer = previousPeer
      && splitPanes.some((pane) => pane.sid === previousPeer.id) ? previousPeer : null;
    relayDual = {
      ...data,
      peer: data.peer || keepPeer,
      // 与 relayDualRun / relayDualStop 同一形状：后端 payload 的 pair / turns 是
      // 扁平顶层字段（不存在 data.pair.pair），取错层级会让刷新/切会话后的状态
      // 恢复渲染成空态
      pair: data.pair || null,
      turns: data.turns || [],
    };
    relayDualPairId = relayDual.pair ? relayDual.pair.id : null;
    relayDualOpenFor = String(sid);
    // 换了 pair/会话：上一份「等确认」提示不再适用（新快照里轮次状态会重判）
    if (!relayDual.pair || relayDual.pair.state !== "running") relayDualPerm = null;
    relayDualRender();
    if (options.openPeer && data.peer) await relayDualShowPeer(data.peer);
    return data;
  } catch (error) {
    relayDualLoading = null;
    relayStatus("读取接力失败：" + error.message);
    return null;
  }
}

async function relayDualShowPeer(peer) {
  if (!peer || !peer.id) return;
  const exists = splitPanes.find((pane) => pane.sid === peer.id);
  if (exists) {
    focusSplitPane(exists);
    return;
  }
  await openSplitPane(peer.id, peer.title || RELAY_SIDE_LABEL.peer);
  // 接力开的列也算「有分屏」：顶栏 ⇄ 互切入口据此出现（openSplitPane 已同步，
  // 这里再兜一次——副屏被替换/重建的路径不走同一分支）
  syncPaneSwitchBtn();
}

/** 点主页面的「接力」：开右侧看板 + 把副屏会话打开在分栏里。 */
async function relayOpenWithPeer() {
  const sid = typeof currentSessionId !== "undefined" ? currentSessionId : null;
  if (!sid) {
    relayStatus("先在主界面打开一个会话，再开始接力");
    return;
  }
  let data = relayDualOpenFor === String(sid) && relayDual
    ? relayDual
    : await relayDualOpen();
  // 面板自动加载不会建副屏（避免开应用就多一条空会话）；显式点接力才建
  if (!data || !data.peer) data = await relayDualOpen({ createPeer: true });
  if (data && data.peer) await relayDualShowPeer(data.peer);
}

function relayDualFillInputs(force) {
  const pair = relayPair();
  const apply = (id, value) => {
    const el = relayEl(id);
    if (!el || document.activeElement === el) return; // 正在输入时不抢
    el.value = value || "";
  };
  // 任务格只在「换了 pair」或显式 force 时回填：切页签重画、状态帧重画
  // 不能把用户刚填的草稿写成库里的旧值；没有 pair 时更不写空串
  if (pair && (force || relayDualFilledPairId !== relayDualPairId)) {
    apply("relay-goal", pair.goal);
    apply("relay-main-task", pair.main_task);
    apply("relay-peer-task", pair.peer_task);
    apply("relay-shared-constraints", pair.shared_constraints);
    apply("relay-seed-context", pair.seed_context);
    const maxEl = relayEl("relay-max-turns");
    if (maxEl && document.activeElement !== maxEl) {
      maxEl.value = String(Number(pair.max_turns || 0) || 0);
    }
  }
  relayDualFilledPairId = pair ? relayDualPairId : null;
  // 附言是另一条生命周期：后端消费后会广播空串，有 pair 时才随帧回填
  if (pair) apply("relay-next-note", relayDual ? relayDual.next_note : "");
  const auto = relayEl("relay-auto-alternate");
  if (auto && document.activeElement !== auto) {
    auto.checked = !!(pair && pair.auto_alternate);
  }
  const mode = pair
    ? String(pair.handoff_mode || (pair.verify_handoff !== false ? "align" : "none"))
    : "align";
  const modeSel = relayEl("relay-handoff-mode");
  if (modeSel && document.activeElement !== modeSel) {
    modeSel.value = ["align", "independent_review", "none"].includes(mode) ? mode : "align";
  }
  const verify = relayEl("relay-verify-handoff");
  if (verify && document.activeElement !== verify) {
    // 兼容开关：只有 align 模式勾选为 true
    verify.checked = pair ? (mode === "align" && pair.verify_handoff !== false) : true;
  }
  const sumBox = relayEl("relay-summary-box");
  const sumText = relayEl("relay-summary-text");
  const summary = pair && pair.final_summary ? String(pair.final_summary) : "";
  if (sumBox && sumText) {
    sumText.textContent = summary;
    sumBox.classList.toggle("hidden", !summary);
  }
}

function relayPlainSummary(text, limit = 96) {
  /* 把一轮产出的 Markdown 压成一行干净摘要：去掉标题井号/强调/表格边线/
     列表符号，取第一句；首句太短（如「完成：」）退回整段。 */
  let s = String(text || "");
  s = s.replace(/```[\s\S]*?```/g, " ");
  s = s.replace(/`([^`\n]*)`/g, "$1");
  s = s.replace(/!\[[^\]]*\]\([^)]*\)/g, " ");
  s = s.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  s = s.replace(/^\s{0,3}#{1,6}\s*/gm, "");
  s = s.replace(/^\s*[-:| ]{3,}\s*$/gm, " ");
  s = s.replace(/^\s*\|/gm, " ").replace(/\|\s*$/gm, " ");
  s = s.replace(/^\s*>\s?/gm, "");
  s = s.replace(/^\s*[-*+]\s+/gm, "");
  s = s.replace(/^\s*\d+[.)]\s+/gm, "");
  s = s.replace(/\*\*|__|~~/g, "");
  s = s.replace(/[*_]/g, "");
  s = s.replace(/\s+/g, " ").trim();
  s = s.replace(/^[\s·•\-—]+/, "");
  const first = s.match(/^[^。！？!?]*[。！？!?]/);
  const sentence = first ? first[0].trim() : "";
  const out = sentence.length >= 12 ? sentence : s;
  return out.length > limit ? out.slice(0, limit) + "…" : out;
}

function relayDualTurnSummary(turn) {
  if (turn.status === "running") return "正在执行…";
  if (turn.status === "cancelled") return "已中断";
  if (turn.status === "error") return relayPlainSummary(turn.error || "执行失败", 120);
  return relayPlainSummary(turn.output || "") || "（没有产出文本）";
}

function relayDualRenderTurns() {
  const box = relayEl("relay-turn-list");
  const count = relayEl("relay-turn-count");
  if (!box) return;
  const turns = (relayDual && relayDual.turns) || [];
  const pid = relayDual && relayDual.pair ? relayDual.pair.id : "";
  if (relayTurnOpenPair !== pid) {
    relayTurnOpenPair = pid;
    relayTurnOpen.clear();
    relayTurnsSig = "";
  }
  // 高频状态帧：轮次内容没变就只更新计数，不重建 DOM（阅读位置原样不动）
  const sig = turns.map((t) => [
    t.turn_no, t.status, String(t.output || "").length,
    t.verify_state || "", Number(t.verify_attempts || 0), String(t.error || "").length,
  ].join(":")).join("|");
  if (sig === relayTurnsSig && box.childElementCount) {
    if (count) count.textContent = turns.length ? `共 ${turns.length} 轮` : "";
    return;
  }
  relayTurnsSig = sig;
  // 重画前记住阅读位置：列表本身与各轮「详细内容」的内滚都在重画后恢复，
  // 下一轮开始时不会把正在读的那一轮拽回顶部
  const prevScroll = box.scrollTop;
  const fullScrolls = {};
  box.querySelectorAll(".relay-turn").forEach((row) => {
    const no = row.dataset.turnNo;
    const full = row.querySelector(".relay-turn-full");
    if (no && full && full.scrollTop) fullScrolls[no] = full.scrollTop;
  });
  while (box.firstChild) box.removeChild(box.firstChild);
  if (count) count.textContent = turns.length ? `共 ${turns.length} 轮` : "";
  if (!turns.length) {
    const p = document.createElement("p");
    p.className = "dim small";
    p.textContent = "还没有轮次。点「开始接力」让主屏先来。";
    box.appendChild(p);
    return;
  }
  turns.slice().reverse().forEach((turn) => {
    const row = document.createElement("div");
    row.className = "relay-turn" + (turn.status === "running" ? " running" : "")
      + (turn.status === "error" ? " failed" : "");
    row.dataset.turnNo = String(turn.turn_no);
    const head = document.createElement("div");
    head.className = "relay-turn-head";
    const no = document.createElement("b");
    no.textContent = `第 ${turn.turn_no} 轮  ${RELAY_SIDE_LABEL[turn.side] || turn.side}`;
    const state = document.createElement("span");
    state.className = "dim small";
    state.textContent = {
      running: "执行中", done: "已完成", cancelled: "已中断", error: "失败",
    }[turn.status] || turn.status;
    head.appendChild(no);
    if (turn.verify_state === "passed") {
      // 交接门的留痕：这一轮是复述通过移交方核验后才开跑的
      const badge = document.createElement("span");
      badge.className = "relay-verify-badge";
      badge.textContent = turn.verify_attempts > 1
        ? `复述核验通过·${turn.verify_attempts}次`
        : "复述核验通过";
      badge.title = (turn.restatement || "") + (turn.verify_note ? `\n\n此前驳回：${turn.verify_note}` : "");
      const right = document.createElement("span");
      right.className = "relay-turn-right";
      right.appendChild(state);
      right.appendChild(badge);
      head.appendChild(right);
    } else {
      head.appendChild(state);
    }
    const summary = document.createElement("p");
    summary.className = "relay-turn-summary" + (turn.status === "error" ? " err" : "");
    const summaryText = relayDualTurnSummary(turn);
    summary.textContent = summaryText;
    summary.title = summaryText;
    row.appendChild(head);
    row.appendChild(summary);
    // 详细内容：完整产出（Markdown 照常渲染），默认收起，点开再看；
    // 展开状态按轮次号记住，轮次刷新重渲染后不会把它折回去。
    const fullText = String(turn.output || "").trim();
    if (fullText) {
      const det = document.createElement("details");
      det.className = "relay-turn-detail";
      const cap = document.createElement("summary");
      cap.textContent = `详细内容（${fullText.length.toLocaleString()} 字）`;
      const full = document.createElement("div");
      full.className = "md relay-turn-full";
      full.innerHTML = renderMarkdown(fullText);
      det.appendChild(cap);
      det.appendChild(full);
      if (relayTurnOpen.has(turn.turn_no)) det.open = true;
      det.addEventListener("toggle", () => {
        if (det.open) relayTurnOpen.add(turn.turn_no);
        else relayTurnOpen.delete(turn.turn_no);
      });
      row.appendChild(det);
    }
    box.appendChild(row);
  });
  // 恢复阅读位置（内容还在则精确还原；内容变短时浏览器自动夹到可滚范围）
  if (prevScroll) box.scrollTop = prevScroll;
  Object.keys(fullScrolls).forEach((no) => {
    const full = box.querySelector(`.relay-turn[data-turn-no="${no}"] .relay-turn-full`);
    if (full) full.scrollTop = fullScrolls[no];
  });
}

function relayDualRender() {
  const pair = relayPair();
  const mainChip = relayEl("relay-main-chip");
  const peerChip = relayEl("relay-peer-chip");
  const head = relayEl("relay-pair-head");
  const mainTitle = (relayDual && relayDual.main && relayDual.main.title) || "当前会话";
  const peerTitle = (relayDual && relayDual.peer && relayDual.peer.title) || "未创建";
  if (mainChip) mainChip.textContent = "主屏  " + mainTitle;
  if (peerChip) {
    peerChip.textContent = "副屏  " + peerTitle;
    peerChip.classList.toggle("off", !(relayDual && relayDual.peer));
  }
  const runningNow = !!(pair && pair.state === "running");
  if (mainChip) mainChip.classList.toggle("active", runningNow && pair.current_side !== "peer");
  if (peerChip) peerChip.classList.toggle("active", runningNow && pair.current_side === "peer");
  if (head) {
    head.textContent = pair
      ? `${RELAY_SIDE_LABEL[pair.current_side] || "主屏"}  ${
          RELAY_STATE_LABEL[pair.state] || pair.state
        }${pair.turn_no ? `  已完成 ${pair.turn_no} 轮` : ""}`
      : "";
  }

  relayDualFillInputs();
  relayDualRenderTurns();
  relayDualRenderPerm();

  const start = relayEl("relay-run-start");
  const stop = relayEl("relay-run-stop");
  const sumBtn = relayEl("relay-run-summarize");
  const state = pair ? pair.state : "idle";
  const running = state === "running";
  const turns = (relayDual && relayDual.turns) || [];
  if (start) {
    start.textContent = running
      ? "执行中…"
      : (!pair ? "开始接力" : `让${RELAY_SIDE_LABEL[relayCurrentSide()]}执行`);
    start.disabled = relayDualBusy || running || !relayDualOpenFor;
  }
  if (stop) {
    stop.disabled = relayDualBusy || !running;
    // 空闲态没有进行中的轮次可停，按钮置灰本就点不动；补一句悬停提示，
    // 免得用户点了没反应分不清「没点上」还是「已中断」
    stop.title = running ? "" : "当前没有进行中的轮次，无需中断";
  }
  if (sumBtn) {
    sumBtn.disabled = relayDualBusy || !pair || !turns.some((t) => (t.output || "").trim());
  }

  if (!pair) {
    if (relayDualOpenFor) relayStatus("填写总任务和两屏任务，点「开始接力」");
    return;
  }
  const side = RELAY_SIDE_LABEL[pair.current_side] || "主屏";
  const other = RELAY_SIDE_LABEL[relayNextSide()];
  if (running) {
    relayStatus(`第 ${pair.turn_no + 1} 轮  ${side}正在执行…`);
  } else if (state === "paused") {
    relayStatus(pair.error && pair.error.message
      ? `已暂停：${pair.error.message}`
      : `已中断  点「让${side}执行」继续`);
  } else if (state === "interrupted") {
    relayStatus(`上次中断  点「让${side}执行」继续`);
  } else if (pair.error && pair.error.message) {
    relayStatus(pair.error.message);
  } else {
    relayStatus(
      pair.turn_no
        ? `第 ${pair.turn_no} 轮完成  轮到${side}（上次是${other}）`
        : `准备就绪  从${side}开始`
    );
  }
}

// ---------- 执行 / 中断 ----------

function relayReadControlFields() {
  const txt = (id) => String((relayEl(id) && relayEl(id).value) || "").trim();
  const autoEl = relayEl("relay-auto-alternate");
  const modeSel = relayEl("relay-handoff-mode");
  const verifyEl = relayEl("relay-verify-handoff");
  const maxEl = relayEl("relay-max-turns");
  const mode = modeSel
    ? String(modeSel.value || "align")
    : (!verifyEl || verifyEl.checked ? "align" : "none");
  const rawMax = maxEl ? Number(String(maxEl.value || "0").trim()) : 0;
  return {
    goal: txt("relay-goal"),
    main_task: txt("relay-main-task"),
    peer_task: txt("relay-peer-task"),
    shared_constraints: txt("relay-shared-constraints"),
    seed_context: txt("relay-seed-context"),
    auto_alternate: !!(autoEl && autoEl.checked),
    handoff_mode: mode,
    verify_handoff: mode === "align",
    max_turns: Number.isFinite(rawMax) && rawMax > 0 ? Math.min(100, Math.floor(rawMax)) : 0,
    next_note: txt("relay-next-note"),
  };
}

async function relayDualRun() {
  const sid = typeof currentSessionId !== "undefined" ? currentSessionId : null;
  if (!sid) {
    relayStatus("先在主界面打开一个会话，再开始接力");
    return;
  }
  const fields = relayReadControlFields();
  if (!fields.goal) {
    if (relayEl("relay-goal")) relayEl("relay-goal").focus();
    relayStatus("先填写总任务");
    return;
  }
  if (!fields.main_task) {
    if (relayEl("relay-main-task")) relayEl("relay-main-task").focus();
    relayStatus("先填写主屏每一轮做什么");
    return;
  }
  if (!fields.peer_task) {
    if (relayEl("relay-peer-task")) relayEl("relay-peer-task").focus();
    relayStatus("先填写副屏每一轮做什么");
    return;
  }
  const pair = relayPair();
  const params = {
    session_id: String(sid),
    ...fields,
    request_id: relayRequestId(),
    expected_revision: pair ? pair.revision : 0,
  };
  if (relayDualPairId) params.pair_id = relayDualPairId;
  relayDualBusy = true;
  relayDualRender();
  let runError = "";
  try {
    const data = await request("relay.dual_run", params);
    relayDual = {
      ...(relayDual || {}),
      ...data,
      pair: data.pair,
      turns: data.turns || [],
    };
    relayDualPairId = data.pair ? data.pair.id : null;
    relayDualOpenFor = String(sid);
    relayDualRender();
    if (data.peer) await relayDualShowPeer(data.peer);
    relayStatus(`已交给${RELAY_SIDE_LABEL[data.pair.current_side] || "主屏"}执行…`);
  } catch (error) {
    // 先记下来：finally 里的 render 会按 pair 状态重写状态行，把错误信息
    // 覆盖成「已暂停：…」，用户看到的就是「点执行毫无反应」
    runError = error.message;
  } finally {
    relayDualBusy = false;
    relayDualRender();
    if (runError) relayStatus("执行失败：" + runError);
  }
}

async function relayDualStop() {
  const pair = relayPair();
  if (!pair) return;
  relayDualBusy = true;
  relayDualRender();
  try {
    const data = await request("relay.dual_stop", {
      pair_id: pair.id,
      request_id: relayRequestId(),
      expected_revision: pair.revision,
    });
    relayDual = {
      ...(relayDual || {}),
      ...data,
      pair: data.pair,
      turns: data.turns || [],
    };
    relayDualRender();
    relayStatus("已中断本轮；点「执行」可以从这一方继续");
  } catch (error) {
    relayStatus("中断失败：" + error.message);
  } finally {
    relayDualBusy = false;
    relayDualRender();
  }
}

// ---------- 任务编辑的兜底保存 ----------

function relayDualScheduleSave() {
  if (!relayDualPairId) return; // 还没有接力：执行时连同当前值一起提交
  clearTimeout(relayDualSaveTimer);
  relayDualSaveTimer = setTimeout(async () => {
    if (!relayDualPairId) return;
    try {
      const data = await request("relay.dual_save", {
        pair_id: relayDualPairId,
        ...relayReadControlFields(),
      });
      if (data && data.pair && relayDualPairId === data.pair.id) {
        relayDual = { ...(relayDual || {}), ...data, pair: data.pair, turns: data.turns || [] };
      }
    } catch (error) {
      // 静默：下一次「执行」会带着当前输入值一起提交
    }
  }, 500);
}

async function relayDualExtractSeed() {
  const seedEl = relayEl("relay-seed-context");
  if (!seedEl) return;
  if (relayDualPairId) {
    try {
      const data = await request("relay.dual_save", {
        pair_id: relayDualPairId,
        auto_seed_context: true,
      });
      if (data && data.pair) {
        relayDual = { ...(relayDual || {}), ...data, pair: data.pair, turns: data.turns || [] };
        seedEl.value = data.pair.seed_context || "";
        relayStatus(seedEl.value ? "已从主对话提取前置背景摘要" : "当前主对话暂无可提取的文字摘要");
      }
      return;
    } catch (e) {
      relayStatus("提取失败：" + e.message);
      return;
    }
  }
  const nodes = [...document.querySelectorAll("#messages .msg")].slice(-8);
  const lines = [];
  for (const node of nodes) {
    const cls = node.classList.contains("user") ? "用户" : (node.classList.contains("assistant") ? "主屏助手" : "");
    if (!cls) continue;
    const text = String((node.querySelector(".msg-body") || node).textContent || "").replace(/\s+/g, " ").trim();
    if (text) lines.push(`- ${cls}：${text.slice(0, 220)}${text.length > 220 ? "…" : ""}`);
  }
  seedEl.value = lines.join("\n").slice(0, 1800);
  relayStatus(seedEl.value ? "已填充近期主对话摘要（首轮注入副屏）" : "主对话暂无可提取的文字记录");
}

async function relayDualSummarize() {
  const pair = relayPair();
  if (!pair) return;
  relayDualBusy = true;
  relayDualRender();
  relayStatus("正在生成结构化交付汇总…");
  try {
    const data = await request("relay.dual_summarize", { pair_id: pair.id });
    if (data && data.pair) {
      relayDual = { ...(relayDual || {}), ...data, pair: data.pair, turns: data.turns || [] };
    }
    relayDualFillInputs(true);
    relayStatus("交付汇总已生成并保存");
  } catch (e) {
    relayStatus("生成汇总失败：" + e.message);
  } finally {
    relayDualBusy = false;
    relayDualRender();
  }
}

// ---------- 事件 / 生命周期 ----------

function relayOnPairState(snapshot) {
  if (!snapshot || !snapshot.pair) return;
  if (relayDualOpenFor && snapshot.pair.main_session_id !== relayDualOpenFor) return;
  const prev = relayDual || {};
  relayDual = {
    ...prev,
    pair: snapshot.pair,
    turns: snapshot.turns || [],
    // 广播只带 pair/turns，主副屏标题沿用打开时那一份
    main: prev.main || { id: snapshot.pair.main_session_id, title: "当前会话" },
    peer: prev.peer || { id: snapshot.pair.peer_session_id, title: RELAY_SIDE_LABEL.peer },
  };
  // 下一轮附言（A4）：开轮成功的广播会带空串（后端已消费），把输入框同步清空。
  // 广播里没有该键（其它状态帧）时保留当前值，不清用户正在输入的内容
  if (snapshot.next_note !== undefined) relayDual.next_note = snapshot.next_note;
  relayDualPairId = snapshot.pair.id;
  // 轮次已不在跑：等确认的提示随之作废（取消/出错时不会再有 resolved 帧）
  if (snapshot.pair.state !== "running") {
    const turns = snapshot.turns || [];
    const last = turns[turns.length - 1];
    if (!last || last.status !== "running") relayDualPerm = null;
  }
  relayDualRenderPerm();
  relayDualRender();
  relayDualFillInputs();  // 附言被消费后同步清空（字段聚焦时 fill 会跳过，不抢输入）
  syncPaneSwitchBtn();    // 接力可能顺带开了副屏列：互切入口跟着刷新
}

/** 某一屏在等权限确认（后端 relay_pair_permission 帧）：看板据此给入口。
 *  接力轮的事件写进各屏自己的会话，用户盯着看板只会看到「执行中…」不动——
 *  没有这条提示，确认卡藏在另一个（常常还没打开的）标签里，接力就卡到超时。 */
function relayOnPermission(frame) {
  if (!frame || !relayDualPairId || frame.pair_id !== relayDualPairId) return;
  relayDualPerm = frame.pending
    ? {
      side: frame.side === "peer" ? "peer" : "main",
      sessionId: frame.session_id || "",
      toolName: frame.tool_name || "",
      requestId: frame.request_id || "",
    }
    : null;
  relayDualRenderPerm();
}

function relayDualRenderPerm() {
  const box = relayEl("relay-perm");
  if (!box) return;
  const text = relayEl("relay-perm-text");
  if (!relayDualPerm) {
    box.classList.add("hidden");
    if (text) text.textContent = "";
    return;
  }
  const label = RELAY_SIDE_LABEL[relayDualPerm.side] || "这一方";
  if (text) {
    text.textContent = `${label}正在等你确认：${relayDualPerm.toolName || "敏感操作"}`
      + "（确认前这一轮不会继续）";
  }
  box.classList.remove("hidden");
}

/** 「去确认」：把在等确认的那一屏开到前台，并补出确认卡。
 *  先激活它的标签（activateTab 会按 needsPerm/permData 恢复卡），再兜一次
 *  restorePendingPermissions——事件到达时该会话可能还没有标签，卡的归属
 *  信息可能只留在后端队列里。 */
async function relayDualGoConfirm() {
  if (!relayDualPerm) return;
  const sid = relayDualPerm.sessionId;
  if (!sid) { relayStatus("这一轮已经结束，无需确认"); return; }
  let tab = typeof tabFor === "function" ? tabFor(sid) : null;
  if (!tab && typeof openTabForSession === "function") {
    const pair = relayPair();
    const title = pair && pair.peer_session_id === sid
      ? RELAY_SIDE_LABEL.peer : RELAY_SIDE_LABEL.main;
    tab = openTabForSession(sid, title, {});
  }
  if (tab && typeof activateTab === "function") activateTab(tab);
  if (typeof restorePendingPermissions === "function") {
    await restorePendingPermissions();
  }
}

function relayDualOnSessionChange() {
  const page = relayEl("rp-page-relay");
  if (!page || page.classList.contains("hidden")) return;
  const sid = typeof currentSessionId !== "undefined" ? currentSessionId : null;
  if (!sid || sid === relayDualOpenFor) return;
  clearTimeout(relayDualSyncTimer);
  relayDualSyncTimer = setTimeout(() => { relayDualOpen(); }, 250);
}

/** 右侧面板切到接力页时调用（与右侧标签加载器同一入口）。 */
function relayWorkbenchShown() {
  const sid = typeof currentSessionId !== "undefined" ? currentSessionId : null;
  if (!sid) {
    relayDualRender();
    relayStatus("先在主界面打开一个会话，再开始接力");
    return;
  }
  if (relayDualOpenFor !== String(sid)) {
    relayDualOpen();
    return;
  }
  relayDualRender();
}

function relayOnReconnect() {
  relayDualOpen();
}

/** 切项目：清掉上个项目的接力快照，等面板再次显示时重读。 */
function relayResetForProject() {
  relayDual = null;
  relayDualPairId = null;
  relayDualFilledPairId = null;
  relayTurnsSig = "";
  relayDualOpenFor = null;
  relayDualRender();
}

document.addEventListener("DOMContentLoaded", () => {
  const start = relayEl("relay-run-start");
  if (start) start.addEventListener("click", relayDualRun);
  const stop = relayEl("relay-run-stop");
  if (stop) stop.addEventListener("click", relayDualStop);
  const sumBtn = relayEl("relay-run-summarize");
  if (sumBtn) sumBtn.addEventListener("click", relayDualSummarize);
  const extractBtn = relayEl("relay-seed-extract");
  if (extractBtn) extractBtn.addEventListener("click", relayDualExtractSeed);
  const copySum = relayEl("relay-summary-copy");
  if (copySum) {
    copySum.addEventListener("click", () => {
      const txt = (relayEl("relay-summary-text") && relayEl("relay-summary-text").textContent) || "";
      if (txt && navigator.clipboard) {
        navigator.clipboard.writeText(txt).then(() => relayStatus("已复制交付汇总")).catch(() => {});
      }
    });
  }
  const peer = relayEl("relay-open-peer");
  if (peer) {
    peer.addEventListener("click", () => {
      if (relayDual && relayDual.peer) relayDualShowPeer(relayDual.peer);
      else relayDualOpen({ createPeer: true, openPeer: true });
    });
  }
  const permGo = relayEl("relay-perm-go");
  if (permGo) permGo.addEventListener("click", () => { relayDualGoConfirm(); });
  [
    "relay-goal", "relay-main-task", "relay-peer-task",
    "relay-shared-constraints", "relay-seed-context", "relay-next-note",
  ].forEach((id) => {
    const el = relayEl(id);
    if (el) el.addEventListener("input", relayDualScheduleSave);
  });
  const maxEl = relayEl("relay-max-turns");
  if (maxEl) maxEl.addEventListener("change", relayDualScheduleSave);
  const auto = relayEl("relay-auto-alternate");
  if (auto) auto.addEventListener("change", relayDualScheduleSave);
  const modeSel = relayEl("relay-handoff-mode");
  const verifyBox = relayEl("relay-verify-handoff");
  if (modeSel) {
    modeSel.addEventListener("change", () => {
      if (verifyBox) verifyBox.checked = modeSel.value === "align";
      relayDualScheduleSave();
    });
  }
  if (verifyBox) {
    verifyBox.addEventListener("change", () => {
      if (modeSel) modeSel.value = verifyBox.checked ? "align" : "none";
      relayDualScheduleSave();
    });
  }
  const gotoCollab = relayEl("relay-goto-collab");
  if (gotoCollab) {
    gotoCollab.addEventListener("click", () => {
      if (typeof openRightTab === "function") openRightTab("teamroom");
    });
  }
});

/** 从圆桌 / 对抗等协作结果一键带入接力总任务（只回填不自动开跑，让两条并行线顺畅衔接）。 */
async function openRelayWithGoal(goalText) {
  const clean = String(goalText || "").trim();
  if (!clean) {
    if (typeof addNotice === "function") addNotice("没有可带入接力的内容");
    return;
  }
  if (typeof openRelayWorkbench === "function") openRelayWorkbench();
  await relayDualOpen({ openPeer: true });
  const goalEl = relayEl("relay-goal");
  if (!goalEl) return;
  const existing = goalEl.value.trim();
  goalEl.value = existing ? `${existing}\n\n${clean}` : clean;
  relayDualScheduleSave();
  goalEl.focus();
  goalEl.setSelectionRange(goalEl.value.length, goalEl.value.length);
  if (typeof addNotice === "function") {
    addNotice("已带入接力总任务：确认两屏任务后点「开始接力」即可。");
  }
}

/** 交接门进度（后端 relay_pair_verify 帧）：看板状态行提示复述/核验进行到第几次。 */
function relayOnVerify(frame) {
  if (!frame || !relayDualPairId || frame.pair_id !== relayDualPairId) return;
  const at = `${frame.attempt || 1}/${frame.attempts || 3}`;
  if (frame.stage === "restating") {
    relayStatus(`交接复述中（第 ${at} 次）…`);
  } else if (frame.stage === "verifying") {
    relayStatus(`交接核验中（第 ${at} 次）…`);
  }
}

/** 副屏会话被删除（侧栏/标签/另一窗口）：看板同步回到「未创建」。 */
function relayPeerDeleted(sid) {
  if (!relayDual || !relayDual.peer || relayDual.peer.id !== sid) return;
  relayDual = { ...relayDual, peer: null };
  relayDualRender();
}

/** 副屏会话改名（用户手改 / 主屏改名联动）：看板缓存与「副屏」胶囊同步。 */
function relayPeerRenamed(sid, title) {
  if (!relayDual || !relayDual.peer || relayDual.peer.id !== sid) return;
  relayDual = { ...relayDual, peer: { ...relayDual.peer, title } };
  relayDualRender();
}
