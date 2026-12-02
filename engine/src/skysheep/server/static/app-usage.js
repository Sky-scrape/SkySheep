// ---------- 用量统计（设置页  仪表盘布局：统计磁贴 / Token 活动柱状图 / 模型用量环形图 / 会话排行） ----------
let usageRangeDays = 14; // 范围 tabs 记忆在本窗口内
let usageChartType = "bar"; // 图表类型：bar=柱状（默认）| line=折线；偏好存 ui.json 的 usage_chart
// 统计口径：all=全部项目 + 快聊（默认）| project=仅当前项目；偏好存 ui.json 的 usage_scope。
// 默认「全部」是刻意的：用量页是「我花了多少 tokens」的个人报表，只看当前项目时，
// 新建/刚打开的项目里还没有会话，整页会显示 0（而下方「今日已用」是全局口径）。
let usageScope = "all";

function usageFmtTokens(n) {
  n = n || 0;
  if (n >= 1e8) return (n / 1e8).toFixed(2) + " 亿";
  if (n >= 1e4) return (n / 1e4).toFixed(1) + " 万";
  if (n >= 1e3) return (n / 1e3).toFixed(1) + "k";
  return String(n);
}

function usageFmtDuration(seconds) {
  const sec = Math.max(0, Math.round(seconds || 0));
  if (sec < 60) return sec ? `${sec} 秒` : "—";
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min} 分钟`;
  const h = Math.floor(min / 60);
  return `${h} 小时 ${min % 60} 分`;
}

// 统计口径：按钮状态与口径说明按后端「实际生效」的 scope 回填（远端连接会被
// 收敛成项目口径），别让按钮显示的和数字算的不是一回事
function renderUsageScope(r) {
  const tabs = document.getElementById("usage-scope-tabs");
  if (!tabs) return;
  const hasProject = !!(r && r.project_name);
  const scope = (r && r.scope) || usageScope;
  tabs.querySelectorAll("button").forEach((b) => {
    b.classList.toggle("active", b.dataset.scope === scope);
    if (b.dataset.scope === "project") {
      b.disabled = !hasProject;
      b.title = hasProject ? `只看当前项目「${r.project_name}」` : "当前没有打开的项目";
    }
  });
  const note = document.getElementById("usage-scope-note");
  if (note) {
    note.hidden = false;
    note.textContent = scope === "project"
      ? `统计口径：仅当前项目「${(r && r.project_name) || ""}」（切到「全部」可看含快聊在内的总用量）`
      : "统计口径：全部项目 + 快聊（跨项目合计；「今日已用」与预算是全局口径）";
  }
}

function usageTiles(r) {
  const days = r.by_day || [];
  const total = (r.total_in || 0) + (r.total_out || 0);
  const peak = Math.max(0, ...days.map((d) => (d.it || 0) + (d.ot || 0)));
  // 峰值落在哪天：多天窗口里「峰值=累计」没有信息量，日期才有
  const peakDay = days.reduce(
    (best, d) => (!best || (d.it || 0) + (d.ot || 0) > (best.it || 0) + (best.ot || 0) ? d : best),
    null,
  );
  const tile = (num, label, sub) =>
    `<div class="usage-tile"><div class="ut-num">${num}</div>` +
    `<div class="ut-label">${label}</div>` +
    (sub ? `<div class="ut-sub">${sub}</div>` : "") + `</div>`;
  const totalSub = `输入 ${usageFmtTokens(r.total_in)}  输出 ${usageFmtTokens(r.total_out)}` +
    ((r.total_cached || 0) > 0 ? `  缓存命中 ${usageFmtTokens(r.total_cached)}` : "");
  // 真实去重会话数（后端 COUNT(DISTINCT session_id)）：无项目态 by_session
  // 被隐藏、项目态它被截到 12 条，这两种情况 length 都不是准确口径
  const sessionCount = r.session_count != null ? r.session_count : (r.by_session || []).length;
  return (
    tile(usageFmtTokens(total), "累计 Token 数", totalSub) +
    tile(usageFmtTokens(peak), "单日峰值 Token", peakDay ? `峰值在 ${escapeHtml(String(peakDay.day).slice(5))}` : "") +
    tile(String(days.reduce((s, d) => s + ((d.it || 0) + (d.ot || 0) > 0 ? 1 : 0), 0)) + " 天", "有记录天数", `统计窗口 ${usageRangeDays} 天`) +
    tile(String(sessionCount), "参与会话", (r.by_session || []).length ? "按 tokens 排行见下方" : "") +
    tile(String(r.streak_current || 0) + " 天", "当前连续天数",
      `最长连续 ${r.streak_longest || 0} 天`) +
    tile(usageFmtDuration(r.longest_chat_seconds), "最长聊天时长",
      "首条→末条消息跨度")
  );
}

function usageTrendChart(r) {
  const days = (r.by_day || []).slice().reverse(); // 按时间正序
  const lg = document.getElementById("usage-trend-legend");
  if (!days.length) {
    if (lg) lg.innerHTML = "";
    return '<p class="dim small" style="padding:12px">统计窗口内还没有用量记录——对话几轮后回来看。</p>';
  }
  const maxDay = Math.max(1, ...days.map((d) => (d.it || 0) + (d.ot || 0)));
  // 日期标签最多显示 10 个（窄卡不挤）
  const step = Math.max(1, Math.ceil(days.length / 10));
  const showDate = (i) => i % step === 0 || i === days.length - 1;
  let body;
  if (usageChartType === "line") {
    // 折线图：SVG 只画线与点（preserveAspectRatio=none 拉满容器宽），
    // 日期标签用 HTML 行均分——SVG 内文字会被非等比拉伸变形，不能放里面。
    // 点与标签都取「居中均分」坐标 (i+0.5)/n，与柱状图的列位置一致
    const W = 1000, H = 200, PAD = 12;
    const n = days.length;
    const px = (i) => ((i + 0.5) / n) * W;
    const py = (v) => H - PAD - (v / maxDay) * (H - 2 * PAD);
    const poly = (key) => days.map((d, i) => `${px(i).toFixed(1)},${py(d[key] || 0).toFixed(1)}`).join(" ");
    // 只有一个数据点时没有线可画：把孤点放大，别让窗口里只剩两粒看不清的点
    const dotR = days.length === 1 ? 8 : 3.5;
    const dots = (key, label) => days.map((d, i) =>
      `<circle class="ut-pt ${key === "it" ? "in" : "out"}" cx="${px(i).toFixed(1)}" cy="${py(d[key] || 0).toFixed(1)}" r="${dotR}">` +
      `<title>${escapeHtml(d.day)}  ${label} ${usageFmtTokens(d[key] || 0)}</title></circle>`).join("");
    body =
      '<div class="ut-line">' +
      `<svg class="ut-line-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">` +
      `<line class="ut-grid" x1="0" y1="${py(maxDay).toFixed(1)}" x2="${W}" y2="${py(maxDay).toFixed(1)}"></line>` +
      `<line class="ut-grid" x1="0" y1="${py(maxDay / 2).toFixed(1)}" x2="${W}" y2="${py(maxDay / 2).toFixed(1)}"></line>` +
      `<polyline class="ut-line-in" points="${poly("it")}"></polyline>` +
      `<polyline class="ut-line-out" points="${poly("ot")}"></polyline>` +
      dots("it", "输入") + dots("ot", "输出") +
      "</svg>" +
      '<div class="ut-line-dates">' +
      days.map((d, i) =>
        `<span class="ut-date">${showDate(i) ? escapeHtml(String(d.day).slice(5)) : ""}</span>`).join("") +
      "</div></div>";
  } else {
    const bars = days.map((d, i) => {
      const it = d.it || 0, ot = d.ot || 0;
      const inH = Math.round((it / maxDay) * 100), outH = Math.round((ot / maxDay) * 100);
      const label = showDate(i)
        ? `<span class="ut-date">${escapeHtml(String(d.day).slice(5))}</span>`
        : '<span class="ut-date"></span>';
      return `<div class="ut-col" title="${escapeHtml(d.day)}  输入 ${usageFmtTokens(it)}  输出 ${usageFmtTokens(ot)}">` +
        `<div class="ut-bar"><i class="ut-in" style="height:${inH}%"></i><i class="ut-out" style="height:${outH}%"></i></div>${label}</div>`;
    }).join("");
    body = `<div class="ut-chart">${bars}</div>`;
  }
  if (lg) {
    lg.innerHTML =
      '<span class="lg-dot in"></span>输入 tokens' +
      '<span class="lg-dot out"></span>输出 tokens' +
      `<span class="lg-total">合计 ${usageFmtTokens((r.total_in || 0) + (r.total_out || 0))}</span>`;
  }
  return body;
}

function usageDonut(r) {
  const rows = (r.by_provider || []).filter((p) => (p.it || 0) + (p.ot || 0) > 0);
  const el = document.getElementById("usage-models");
  if (!rows.length) {
    el.innerHTML = '<p class="dim small" style="padding:12px">还没有按服务的用量记录。</p>';
    document.getElementById("usage-cost").textContent = "";
    return;
  }
  const total = rows.reduce((s, p) => s + (p.it || 0) + (p.ot || 0), 0) || 1;
  // 环形图分段（stroke-dasharray）；色板走 CSS 变量 --dm-c1..8（app.css 定义、
  // 各主题各自调色——深色主题要提亮，写死色值会在夜墨下看不清）
  const color = (i) => `var(--dm-c${(i % 8) + 1})`;
  const R = 54, C = 2 * Math.PI * R;
  let offset = 0;
  const segs = rows.map((p, i) => {
    const frac = ((p.it || 0) + (p.ot || 0)) / total;
    const seg = `<circle class="dm-seg" cx="70" cy="70" r="${R}" fill="none"
      style="stroke:${color(i)}" stroke-width="20"
      stroke-dasharray="${(frac * C).toFixed(2)} ${(C - frac * C).toFixed(2)}"
      stroke-dashoffset="${(-offset * C).toFixed(2)}"></circle>`;
    offset += frac;
    return seg;
  }).join("");
  const legend = rows.map((p, i) => {
    const t = (p.it || 0) + (p.ot || 0);
    const pct = Math.round((t / total) * 100);
    const name = (p.model || p.provider || "?");
    return `<div class="dm-row"><span class="lg-dot" style="background:${color(i)}"></span>` +
      `<span class="dm-name" title="${escapeHtml(p.provider || "")} / ${escapeHtml(name)}">${escapeHtml(name)}</span>` +
      `<span class="dm-val">${usageFmtTokens(t)} tokens</span>` +
      `<span class="dm-pct">${pct}%</span></div>`;
  }).join("");
  el.innerHTML =
    `<div class="dm-chart"><svg viewBox="0 0 140 140" role="img">` +
    `<circle cx="70" cy="70" r="${R}" fill="none" stroke="var(--paper-sunken)" stroke-width="20"></circle>${segs}` +
    `</svg><div class="dm-center"><b>${usageFmtTokens(total)}</b><span>tokens</span></div></div>` +
    `<div class="dm-legend">${legend}</div>`;
  document.getElementById("usage-cost").textContent =
    r.has_price ? `估算费用 ¥${(r.cost || 0).toFixed(2)}` : "";
}

// 每日预算与当日用量（预算在 设置  高级  运行参数）：用量页给出现在离上限多远，
// 达到上限时标黄点破「为什么 Agent 不发新消息」
function renderUsageBudget(r) {
  const el = document.getElementById("usage-budget");
  if (!el) return;
  const today = r.today || 0;
  if (r.budget > 0) {
    const over = today >= r.budget;
    // 「今日已用」是全局口径（预算护栏是全局设置），页面上其余数字在项目态
    // 只算当前项目——不标注的话两个数并排会被当成同一口径比较
    el.textContent = `今日已用 ${usageFmtTokens(today)} tokens（全局）  预算 ${usageFmtTokens(r.budget)}` +
      (over ? "  已达上限，Agent 暂停发送新消息（明天自动重置）" : "") +
      "  在 高级  运行参数 里调整";
    el.classList.toggle("warn", over);
  } else {
    el.textContent = `今日已用 ${usageFmtTokens(today)} tokens（全局）  未设每日预算（可在 高级  运行参数 里设置上限）`;
    el.classList.remove("warn");
  }
  el.hidden = false;
}

// 轮级质量口径（usage.stats 的 quality 块）：轮成功率与工具报错率。
// 列是 2026-11 才加的，旧记录三列全 0——没有 quality 或轮数为 0 就不展示，
// 避免拿空数据算出「成功率 100%」的假象。
function renderUsageQuality(r) {
  const el = document.getElementById("usage-quality");
  if (!el) return;
  const q = r.quality;
  if (!q || !(q.turns > 0)) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  const rate = Math.round((q.turn_success_rate || 0) * 1000) / 10;
  let text = `近 ${usageRangeDays} 天 ${q.turns} 轮：成功率 ${rate}%` +
    `（失败 ${q.turns_failed || 0} 轮，主动停止不算失败）`;
  if (q.tool_calls > 0) {
    const errRate = Math.round((q.tool_error_rate || 0) * 1000) / 10;
    text += ` · 工具调用 ${q.tool_calls} 次、报错 ${q.tool_errors || 0} 次（${errRate}%）`;
  }
  el.textContent = text;
  el.hidden = false;
}

async function loadUsage() {
  try {
    const r = await request("usage.stats", { days: usageRangeDays, scope: usageScope });
    // 后端可能把口径收敛（远端连接 / 没有打开项目）——以实际生效的为准
    if (r.scope === "all" || r.scope === "project") usageScope = r.scope;
    renderUsageScope(r);
    document.getElementById("usage-tiles").innerHTML = usageTiles(r);
    renderUsageBudget(r);
    renderUsageQuality(r);
    // 空态不要撑出 220px 的死空间：有记录才保留图表高度
    const trendEl = document.getElementById("usage-trend");
    trendEl.classList.toggle(
      "empty",
      !(r.by_day || []).some((d) => (d.it || 0) + (d.ot || 0) > 0),
    );
    trendEl.innerHTML = usageTrendChart(r);
    usageDonut(r);
    document.getElementById("usage-sessions").innerHTML = (r.by_session || [])
      .map((s) => {
        const total = (s.it || 0) + (s.ot || 0);
        // sid 为空的行（子代理用量归属未知时记空串）点不开，不加 link 样式
        const cls = s.sid ? "usage-row link" : "usage-row";
        return `<div class="${cls}"${s.sid ? ` data-sid="${escapeHtml(s.sid)}"` : ""}>` +
          `<span class="ud" title="${escapeHtml(s.title || "未命名")}">${escapeHtml((s.title || "未命名").slice(0, 22))}</span>` +
          `<span class="un">${usageFmtTokens(total)} tokens</span></div>`;
      }).join("") || "<p class='dim small'>暂无数据</p>";
    loadUsageCollab();
  } catch (e) {
    document.getElementById("usage-tiles").innerHTML =
      `<p class="dim small">加载失败: ${escapeHtml(e.message)}</p>`;
  }
}
document.getElementById("usage-refresh").onclick = () => loadUsage();
// 会话排行点击下钻：打开对应会话（委托绑定，列表随刷新整体重画）
document.getElementById("usage-sessions").addEventListener("click", (e) => {
  const row = e.target.closest(".usage-row.link");
  if (!row || !row.dataset.sid) return;
  const label = row.querySelector(".ud")?.textContent || "";
  openTabForSession(row.dataset.sid, label);
});
document.querySelectorAll("#usage-range-tabs button").forEach((b) => {
  b.onclick = () => {
    usageRangeDays = Number(b.dataset.days) || 14;
    document.querySelectorAll("#usage-range-tabs button").forEach((x) => x.classList.toggle("active", x === b));
    loadUsage();
  };
});
// 统计口径切换（全部 / 本项目）：落 ui.json 偏好，重拉整页（含协作成本）
document.querySelectorAll("#usage-scope-tabs button").forEach((b) => {
  b.onclick = () => {
    usageScope = b.dataset.scope === "project" ? "project" : "all";
    document.querySelectorAll("#usage-scope-tabs button").forEach((x) => x.classList.toggle("active", x === b));
    saveUiPrefs({ usage_scope: usageScope });
    loadUsage();
  };
});
// 图表类型切换（柱状 / 折线）：即时重渲染，偏好落 ui.json（usage_chart）
document.querySelectorAll("#usage-chart-tabs button").forEach((b) => {
  b.onclick = () => {
    usageChartType = b.dataset.chart === "line" ? "line" : "bar";
    document.querySelectorAll("#usage-chart-tabs button").forEach((x) => x.classList.toggle("active", x === b));
    saveUiPrefs({ usage_chart: usageChartType });
    loadUsage();
  };
});

// ---------- 协作成本看板（用量页）：按协作形态分列的 token / 轮次 / 估算费用 ----------
// 形态由后端按会话消息里的协作标记判定（分不出的归「普通」）；色板走主题
// 变量 --dm-c*（app.css 定义、各主题各自调色，写死色值会在深色主题下看不清）。
const COLLAB_FORM_ORDER = ["normal", "roundtable", "team", "adversarial"];
const COLLAB_FORM_LABELS = { normal: "普通", roundtable: "圆桌", team: "团队", adversarial: "对抗" };
const COLLAB_FORM_COLORS = {
  normal: "var(--dm-c1)", roundtable: "var(--dm-c6)",
  team: "var(--dm-c2)", adversarial: "var(--dm-c3)",
};

function usageCollabGroup(title, buckets, hasPrice) {
  const keys = COLLAB_FORM_ORDER;
  const maxTotal = Math.max(1, ...keys.map(
    (k) => ((buckets[k] || {}).in || 0) + ((buckets[k] || {}).out || 0)));
  const rows = keys.map((k) => {
    const d = buckets[k] || {};
    const total = (d.in || 0) + (d.out || 0);
    const w = total > 0 ? Math.max(3, Math.round((total / maxTotal) * 100)) : 0;
    const cost = hasPrice ? `¥${(d.cost || 0).toFixed(2)}  ` : "";
    const tip = `输入 ${usageFmtTokens(d.in || 0)}  输出 ${usageFmtTokens(d.out || 0)}` +
      ((d.cached || 0) > 0 ? `  缓存命中 ${usageFmtTokens(d.cached)}` : "");
    return `<div class="uc-row"${total > 0 ? "" : ' style="opacity:.55"'}>` +
      `<span class="uc-dot" style="background:${COLLAB_FORM_COLORS[k]}"></span>` +
      `<span class="uc-name">${COLLAB_FORM_LABELS[k]}</span>` +
      `<span class="uc-bar"><i style="width:${w}%;background:${COLLAB_FORM_COLORS[k]}"></i></span>` +
      `<span class="uc-val" title="${tip}">${usageFmtTokens(total)} tokens</span>` +
      `<span class="uc-sub">${cost}${d.turns || 0} 轮  ${d.sessions || 0} 会话</span></div>`;
  }).join("");
  return `<div class="uc-group"><h4>${title}</h4>${rows}</div>`;
}

async function loadUsageCollab() {
  const el = document.getElementById("usage-collab");
  if (!el) return;
  try {
    const r = await request("usage.collab_report", { days: 30, scope: usageScope });
    const hasPrice = !!r.has_price;
    el.innerHTML = usageCollabGroup("今日", r.today || {}, hasPrice) +
      usageCollabGroup(`近 ${r.days || 30} 天`, r.forms || {}, hasPrice);
    const totalEl = document.getElementById("usage-collab-total");
    if (totalEl) {
      const f = r.forms || {};
      totalEl.textContent = hasPrice ? `近 ${r.days || 30} 天估算 ${cost_sum(f)}` : "";
    }
    renderUsagePricing(r.pricing || {});
  } catch (e) {
    el.innerHTML = `<p class="dim small">加载失败: ${escapeHtml(e.message)}</p>`;
  }
}

function cost_sum(f) {
  const c = COLLAB_FORM_ORDER.reduce((s, k) => s + ((f[k] || {}).cost || 0), 0);
  return `¥${c.toFixed(2)}`;
}

function renderUsagePricing(p) {
  const el = document.getElementById("usage-pricing");
  if (!el) return;
  el.innerHTML =
    '<div class="uc-price-tip">费用折算默认价目（元 / 百万 tokens）：填 0 表示不计价，' +
    "留空表示不改动。想按服务用更准的单价，在 config.toml 的 " +
    "[usage_pricing.providers.服务名] 里覆盖。</div>" +
    '<div class="price-row">' +
    `<input id="uc-price-in" type="number" min="0" step="0.1" value="${p.price_in || ""}" placeholder="输入价" title="每百万输入 tokens 的单价（元）" autocomplete="off">` +
    `<input id="uc-price-out" type="number" min="0" step="0.1" value="${p.price_out || ""}" placeholder="输出价" title="每百万输出 tokens 的单价（元）" autocomplete="off">` +
    `<input id="uc-price-cache" type="number" min="0" step="0.1" value="${p.price_cache || ""}" placeholder="缓存命中价" title="命中提示词缓存的输入单价（元）；留空 = 不区分缓存" autocomplete="off">` +
    '</div><div class="uc-price-ops"><button id="uc-price-save" class="btn-ghost">保存价目</button>' +
    '<span id="uc-price-status" class="dim small"></span></div>';
  document.getElementById("uc-price-save").onclick = saveUsagePricing;
}

async function saveUsagePricing() {
  const status = document.getElementById("uc-price-status");
  const body = {};
  const pairs = [
    ["uc-price-in", "price_in", "输入价"],
    ["uc-price-out", "price_out", "输出价"],
    ["uc-price-cache", "price_cache", "缓存命中价"],
  ];
  for (const [id, key, label] of pairs) {
    const v = document.getElementById(id).value.trim();
    if (v === "") continue;
    const n = Number(v);
    if (!(n >= 0)) {
      status.textContent = `${label}要是不小于 0 的数字`;
      return;
    }
    body[key] = n;
  }
  try {
    await request("usage.pricing_set", body);
    status.textContent = "";
    loadUsageCollab();
  } catch (e) {
    status.textContent = escapeHtml(e.message);
  }
}
