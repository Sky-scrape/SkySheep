// ---------- 设置  局域网访问 ----------
// 复制访问地址：局域网 / Tailscale 地址都是 http 明文，非安全上下文里
// navigator.clipboard 不存在，统一走 execCommand 兜底
async function copyAccessUrl(url, msgId) {
  if (!url) return;
  let ok = false;
  try {
    await navigator.clipboard.writeText(url);
    ok = true;
  } catch (e) {
    try {
      const ta = document.createElement("textarea");
      ta.value = url;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand("copy");
      ta.remove();
    } catch (e2) { ok = false; }
  }
  const msg = document.getElementById(msgId);
  if (msg) {
    msg.textContent = ok ? "已复制，发到手机后用浏览器打开" : "✗ 复制失败，请手动长按地址复制";
    msg.className = "io-msg " + (ok ? "ok" : "bad");
  }
}

// 令牌验证失败的概览（lan / ts 共用一把令牌，展示同一条）
function tokenFailureNote(failures) {
  if (!failures || !failures.total) return "";
  const recent = (failures.recent || []).map((f) =>
    f.ip ? `${escapeHtml(f.ip)}（${new Date(f.ts * 1000).toLocaleString()}）` : ""
  ).filter(Boolean).join("、");
  return `<div class="lan-note bad">⚠ 自启动以来有 ${failures.total} 次令牌验证失败` +
    (recent ? `，最近：${recent}` : "") +
    "。不是你的操作的话，说明有人在试你的令牌——建议重新生成令牌。</div>";
}

// 已连接设备 + 最近访问（lan / ts 共用）：本机连接不列（没意义），
// 远程连接带「断开」按钮（lan.kick，仅本机可用）
function connectionsNote(conns) {
  const remote = (conns || []).filter((c) => c.origin !== "local");
  if (!remote.length) return "";
  const rows = remote.map((c) => {
    const where = c.origin === "tailscale" ? "远程（Tailscale）" : "局域网";
    const ua = c.ua ? `　${escapeHtml(c.ua.split(")")[0] + ")")}` : "";
    return `<div class="lan-note">  ${escapeHtml(c.ip)}（${where}，连于 ${new Date(c.connected_at * 1000).toLocaleString()}）${ua}
      <button class="btn-ghost" data-kick="${escapeHtml(c.id)}" title="断开这台设备的连接">断开</button></div>`;
  }).join("");
  return `<div class="lan-note"><b>已连接设备（${remote.length}）</b></div>${rows}`;
}

function wireKickButtons() {
  document.querySelectorAll("[data-kick]").forEach((btn) => {
    btn.onclick = async () => {
      if (!(await confirmModal("断开这台设备的连接？对方页面会断开，重新打开地址即可重连。",
        { title: "断开设备", okLabel: "断开", danger: true }))) return;
      try {
        await request("lan.kick", { connection_id: btn.dataset.kick });
        loadLanPanel();
        loadTsPanel();
      } catch (e) {
        addNotice("操作失败: " + e.message);
      }
    };
  });
}

function recentAccessNote(access) {
  if (!access || !access.total) return "";
  const rows = (access.recent || []).map((f) =>
    `<div class="lan-note">  ${escapeHtml(f.ip || "")}（${f.where === "ws" ? "应用连接" : "页面访问"}，${new Date(f.ts * 1000).toLocaleString()}）</div>`
  ).join("");
  return `<div class="lan-note"><b>最近访问（自启动以来 ${access.total} 次）</b></div>${rows}`;
}

// 重新生成访问令牌：立即生效，旧地址/二维码/已登录的手机全部作废
async function rotateAccessToken() {
  if (!(await confirmModal("重新生成访问令牌？所有已发出的地址和二维码立即作废，手机需要用新地址重新打开。",
    { title: "重新生成令牌", okLabel: "重新生成", danger: true }))) return;
  try {
    const r = await request("lan.rotate_token", {});
    addNotice(r.note || "令牌已更换");
    loadLanPanel();
    loadTsPanel();
  } catch (e) {
    addNotice("操作失败: " + e.message);
  }
}

// 固定服务端口（PWA / 固定地址的前提）：已安装的 PWA 把安装时的地址（含
// 端口）固化进 start_url，端口随机时桌面一重启手机图标就打不开。0 = 恢复随机。
function lanPortSettingHtml(st) {
  // 说明文字单独一行：原来跟输入框、保存按钮挤同一条，按钮夹在「端口」和
  // 「为什么需要固定端口」之间，读起来像半句话之后突然插了个按钮
  return `
    <div class="lan-note lan-port-row">服务端口：<input id="lan-port" class="lan-port-input" type="number" min="0" max="65535"
      value="${st.port ? Number(st.port) : ""}" placeholder="随机"><button id="lan-port-save" class="btn-ghost">保存</button></div>
    <div class="lan-note lan-port-hint">0 = 每次启动随机。要安装 PWA（添加到主屏幕）或长期使用固定地址，
      先固定端口——否则重启 SkySheep 后手机图标打开的就是旧地址（连接失败）。保存后重启生效。</div>`;
}

async function saveLanPort() {
  const input = document.getElementById("lan-port");
  if (!input) return;
  const raw = input.value.trim();
  try {
    const r = await request("lan.set_port", { port: Number(raw) || 0 });
    if (r.note) addNotice(r.note);
    // 固定端口与开关一样需要重启才生效：不给统一的重启横条，用户会以为
    // 已立即生效（对 PWA 用户尤其误导，旧地址在重启前依然有效）
    needsRestart();
    loadLanPanel();
    loadTsPanel();
  } catch (e) {
    addNotice("操作失败: " + e.message);
  }
}

function wireLanPortSetting() {
  const btn = document.getElementById("lan-port-save");
  if (btn) btn.onclick = saveLanPort;
}

async function loadLanPanel() {
  let st;
  try { st = await request("lan.status"); } catch (e) {
    // 读取失败不能再静默 return：用户会以为远程功能是关闭的，或看着空白
    // 无从判断是断线、权限拒绝还是后端故障。在卡片内显式报错。
    const info = document.getElementById("lan-info");
    if (info) info.innerHTML = `<div class="lan-note">加载远程状态失败：${escapeHtml(e.message)}。请检查连接后点「刷新」。</div>`;
    return;
  }
  const info = document.getElementById("lan-info");
  const toggle = document.getElementById("lan-toggle");
  toggle.checked = !!st.enabled;
  const urls = (st.ips || []).map((ip) => `http://${ip}:${location.port}/?token=${st.token || "你的令牌"}`);
  if (!st.enabled) {
    info.innerHTML = `<div class="lan-note">${escapeHtml(st.note || "")}</div>` + lanPortSettingHtml(st);
    wireLanPortSetting();
    return;
  }
  info.innerHTML = `
    <div class="lan-note">开启后<b>重启 SkySheep 生效</b>。同一 Wi-Fi 下的手机 / 平板用下面的地址访问
      （首次打开自动记住令牌）：</div>
    <div class="lan-url">${urls.map((u) => `<code>${escapeHtml(u)}</code>`).join("")}</div>
    <div class="lan-body">
      <div id="lan-qr" class="qr-box"></div>
      <div class="lan-note">手机扫码直达，即可用完整界面遥控这台电脑上的 SkySheep
        （聊天 / 批准确认 / 看任务进度）。二维码含访问令牌，<b>请勿截图外传</b>；地址是 http 明文传输，
        只建议在可信网络使用——跨网络或不可信 Wi-Fi 请用「远程访问（Tailscale）」，链路端到端加密。<br>
        手机连不上时先看 Windows 防火墙：首次弹出的授权要点「允许」，错过的话在防火墙设置里放行 SkySheep。<br>
        ${st.port ? "" : "⚠️ 当前端口随机：<b>装 PWA 前先在下方固定端口</b>，否则重启后手机图标打开的是旧地址。<br>"}
        <button id="lan-copy" class="btn-ghost" style="margin-top:6px">⧉ 复制地址</button>
        <button id="lan-rotate" class="btn-ghost" style="margin-top:6px">⟳ 重新生成令牌</button>
        <span id="lan-copy-msg" class="io-msg"></span>
      </div>
    </div>
    ${lanPortSettingHtml(st)}
    ${connectionsNote(st.connections)}
    ${recentAccessNote(st.recent_access)}
    ${tokenFailureNote(st.token_failures)}`;
  wireLanPortSetting();
  wireKickButtons();
  const copyBtn = document.getElementById("lan-copy");
  if (copyBtn) copyBtn.onclick = () => copyAccessUrl(urls[0] || "", "lan-copy-msg");
  const rotateBtn = document.getElementById("lan-rotate");
  if (rotateBtn) rotateBtn.onclick = () => rotateAccessToken();
  if (urls.length && st.token) {
    // 二维码库懒加载：就绪后画；期间面板若已重渲染（getElementById 落空）就放弃
    ensureQrcode().then(() => {
      const qrBox = document.getElementById("lan-qr");
      if (!window.QRCode || !qrBox) return;
      try {
        new QRCode(qrBox, {
          text: urls[0], width: 132, height: 132, correctLevel: QRCode.CorrectLevel.M,
        });
      } catch (e) { /* 二维码失败不影响地址文本 */ }
    }).catch(() => { /* 二维码失败不影响地址文本 */ });
  }
}
document.getElementById("lan-toggle").addEventListener("change", async (e) => {
  if (e.target.checked && !(await confirmModal(
    "开启手机控制？\n\n" +
    "同一 Wi-Fi 下的设备凭令牌即可访问本机 SkySheep（完整界面与文件读写能力）；" +
    "地址是 http 明文传输，令牌会显示在地址栏与二维码里。\n\n" +
    "只建议在可信网络使用；跨网络请改用「远程访问（Tailscale）」。\n\n确定开启？",
    { title: "开启手机控制", okLabel: "开启", danger: true }
  ))) { e.target.checked = false; return; }
  try {
    const r = e.target.checked ? await request("lan.enable", {}) : await request("lan.disable");
    addNotice(r.note || "手机控制设置已更新");
    loadLanPanel();
    needsRestart(); // LAN 开关要重启才生效：页顶横条提醒（可就地重启）
  } catch (err) {
    addNotice("操作失败: " + err.message);
    e.target.checked = !e.target.checked;
  }
});

// ---------- 设置  远程访问（Tailscale）：不在同一网络也能连回家 ----------
async function loadTsPanel() {
  let st;
  try { st = await request("remote.status"); } catch (e) {
    // 同 loadLanPanel：读取失败要可见，不静默留旧内容/空白
    const info = document.getElementById("ts-info");
    if (info) info.innerHTML = `<div class="lan-note">加载远程状态失败：${escapeHtml(e.message)}。请检查连接后点「刷新」。</div>`;
    return;
  }
  const info = document.getElementById("ts-info");
  const toggle = document.getElementById("ts-toggle");
  toggle.checked = !!st.enabled;
  const urls = (st.ips || []).map((ip) => `http://${ip}:${location.port}/?token=${st.token || "你的令牌"}`);
  if (!st.enabled) {
    info.innerHTML = `<div class="lan-note">${escapeHtml(st.note || "")}</div>`;
    return;
  }
  if (!urls.length) {
    info.innerHTML = `<div class="lan-note">⚠ 没检测到 Tailscale 地址（100.64 开头的虚拟网卡）。
      请确认电脑上 Tailscale 已安装、已登录且正在运行，然后重启 SkySheep 再试。</div>`;
    return;
  }
  info.innerHTML = `
    <div class="lan-note">开启后<b>重启 SkySheep 生效</b>。手机登录同一 Tailscale 账号后，
      在<b>任意网络</b>（含手机流量）用下面的地址访问，功能与同一 Wi-Fi 时完全一样：</div>
    <div class="lan-url">${urls.map((u) => `<code>${escapeHtml(u)}</code>`).join("")}</div>
    <div class="lan-body">
      <div id="ts-qr" class="qr-box"></div>
      <div class="lan-note">手机扫码直达。二维码含访问令牌，<b>请勿截图外传</b>；
        只有你 Tailscale 账号里的设备能连进来，同一 Wi-Fi 下的陌生设备反而进不来。<br>
        ${st.port ? "" : "⚠️ 当前端口随机：装 PWA（添加到主屏幕）前先在「手机控制」卡片固定服务端口，否则重启后手机图标打开的是旧地址。<br>"}
        <button id="ts-copy" class="btn-ghost" style="margin-top:6px">⧉ 复制地址</button>
        <button id="ts-rotate" class="btn-ghost" style="margin-top:6px">⟳ 重新生成令牌</button>
        <span id="ts-copy-msg" class="io-msg"></span>
      </div>
    </div>
    ${connectionsNote(st.connections)}
    ${recentAccessNote(st.recent_access)}
    ${tokenFailureNote(st.token_failures)}`;
  wireKickButtons();
  const copyBtn = document.getElementById("ts-copy");
  if (copyBtn) copyBtn.onclick = () => copyAccessUrl(urls[0] || "", "ts-copy-msg");
  const rotateBtn = document.getElementById("ts-rotate");
  if (rotateBtn) rotateBtn.onclick = () => rotateAccessToken();
  if (urls.length && st.token) {
    ensureQrcode().then(() => {
      const qrBox = document.getElementById("ts-qr");
      if (!window.QRCode || !qrBox) return;
      try {
        new QRCode(qrBox, {
          text: urls[0], width: 132, height: 132, correctLevel: QRCode.CorrectLevel.M,
        });
      } catch (e) { /* 二维码失败不影响地址文本 */ }
    }).catch(() => { /* 二维码失败不影响地址文本 */ });
  }
}
// 一键配置向导（P22）：探测本机 Tailscale 状态，直接说下一步做什么。
// 只读探测（不装软件、不改配置）；「一切就绪但没开」时给出开启引导。
const tsProbeBtn = document.getElementById("ts-probe");
if (tsProbeBtn) tsProbeBtn.onclick = async () => {
  const out = document.getElementById("ts-guide");
  const set = (text, cls) => { if (out) { out.textContent = text; out.className = "io-msg " + (cls || ""); } };
  set("正在检测本机 Tailscale…");
  let r;
  try { r = await request("remote.tailscale_probe"); }
  catch (e) { set("✗ 检测失败：" + e.message, "bad"); return; }
  const marks = {
    install: "① 安装 Tailscale（tailscale.com/download）",
    login: "② 打开 Tailscale 客户端登录，确认显示 Connected",
    up: "③ 等它拿到 100.x 地址",
    ready: "④ 打开上面的「开启」开关，然后重启 SkySheep",
  };
  const done = [r.installed, r.logged_in, (r.ips || []).length > 0, r.enabled];
  const lines = [marks.install, marks.login, marks.up, marks.ready].map((m, i) =>
    (done[i] ? "✓ " : "○ ") + m);
  const sep = " ｜ ";
  set(lines.join(sep) + sep + (r.hint || "") + (r.url ? sep + "地址：" + r.url : ""),
      r.step === "ready" ? "ok" : "");
  if (r.step === "ready" && !r.enabled) addNotice("Tailscale 一切就绪：打开「开启」开关并重启即可远程访问。");
};

document.getElementById("ts-toggle").addEventListener("change", async (e) => {
  if (e.target.checked && !(await confirmModal(
    "开启远程访问（Tailscale）？\n\n" +
    "开启后，登录同一 Tailscale 账号的设备可在任意网络访问本机 SkySheep；" +
    "链路端到端加密，比局域网 http 明文更安全，但令牌仍是唯一门锁。\n\n确定开启？",
    { title: "开启远程访问", okLabel: "开启", danger: true }
  ))) { e.target.checked = false; return; }
  try {
    const r = e.target.checked ? await request("remote.enable", {}) : await request("remote.disable");
    addNotice(r.note || "远程访问设置已更新");
    loadTsPanel();
    needsRestart(); // Tailscale 开关要重启才生效
  } catch (err) {
    addNotice("操作失败: " + err.message);
    e.target.checked = !e.target.checked;
  }
});

// ---------- 一键重启：拉起新实例后旧进程优雅退出（LOCAL_ONLY，仅桌面本机可调） ----------
// 需重启生效统一提醒：改了「重启才生效」的设置（LAN / Tailscale / 全局热键）后调用。
// 横条常驻到用户重启或手动关掉；渠道启停不在此列（后端会立即重建渠道，热生效）。
function needsRestart() {
  const b = document.getElementById("restart-banner");
  if (b) b.classList.remove("hidden");
}
document.getElementById("restart-banner-close").onclick = () => {
  document.getElementById("restart-banner").classList.add("hidden");
};
document.getElementById("btn-app-restart").onclick = async () => {
  if (!(await confirmModal("重启 SkySheep？未完成的对话轮会被中断，重启后窗口自动恢复。",
    { title: "重启应用", okLabel: "重启" }))) return;
  const msg = document.getElementById("app-restart-msg");
  try {
    await request("app.restart", {});
    if (msg) {
      msg.textContent = "⏳ 正在重启，稍候窗口会自动恢复…";
      msg.className = "io-msg";
    }
  } catch (e) {
    if (msg) {
      msg.textContent = "✗ 重启失败：" + e.message;
      msg.className = "io-msg bad";
    }
  }
};

// ---------- 设置  技能与工具：电脑控制（工具总开关，开关即保存） ----------
// 开关决定对应工具是否注册给 Agent（打开即热生效）。它是「Agent 能用哪些工具」，
// 不是「远程接入」能力，所以放在「内置工具」列表处；advanced.save 支持只提交
// 要改的字段，其余高级参数保持不变。
// 浏览器控制那份开关 2026-10-21 搬到了设置  浏览器控制页（那里一起管证书开关
// 与浏览器数据），前端接线在 app-browser.js，走的是 browser.save。
async function loadToolControl() {
  let d;
  try { d = await request("advanced.get"); } catch (e) { return; }
  const c = document.getElementById("tool-computer-control");
  if (c) c.checked = !!d.computer_control;
}
function toolControlStatus(statusId, text, ok = true) {
  const st = document.getElementById(statusId);
  if (!st) return;
  st.textContent = text;
  st.className = "card-status " + (ok ? "ok" : "bad");
  st.hidden = !text;
}
async function saveToolControl(el, key, statusId) {
  try {
    const d = await request("advanced.save", { [key]: el.checked });
    const c = document.getElementById("tool-computer-control");
    if (c) c.checked = !!d.computer_control;
    // 成功不提示：开关本身就是状态（此前会显一行绿色「已开启…」，太吵）；
    // 失败才需要说明原因，比如配置写入被拒
    toolControlStatus(statusId, "");
    // 开关改变了 Agent 的工具清单：重渲染设置页，让「内置工具」列表同步
    try { await renderSettings(); } catch (e) { /* 列表刷新失败不影响保存结果 */ }
  } catch (e) {
    el.checked = !el.checked;
    toolControlStatus(statusId, "✗ 保存失败：" + e.message, false);
  }
}
const toolComputerToggle = document.getElementById("tool-computer-control");
if (toolComputerToggle) {
  toolComputerToggle.addEventListener("change", (e) =>
    saveToolControl(e.target, "computer_control", "tool-computer-status"));
}

// ---------- 设置  聊天机器人渠道（Bot Channel） ----------
// 渠道是「受限遥控端」：能对话与审批，但不能改降低防护的开关（后端 dispatch 层也拦，
// 这里不提供入口）。默认关闭；聊天渠道（飞书/微信）启用前必须把账号加入允许名单，
// webhook 纯出站没有名单门槛（填了 URL 即为推送目标）。
const CHANNEL_LABEL = { feishu: "飞书", weixin: "微信", webhook: "Webhook" };
// 微信的凭据来自扫码（不是手填 Token），且会失效需重登
let wxLoginQrcode = "";
let wxLoginTimer = null;
let wxLoginRefreshCount = 0; // 连续自动换新的二维码数（检测到扫描即清零），防止接口异常时无限重取
let wxVerifyCode = ""; // 风控配对码：手机微信上显示的数字，轮询时随 verify_code 带回

// 渠道卡片的操作结果就地显示，不走 addNotice。
// 原因：设置页打开时对话区（#view-chat）是 hidden，而 addNotice 写进的是对话日志
// ——在渠道页点「启用」「保存」「发测试消息」，提示全落在看不见的地方，用户只看到
// 开关弹回去、按钮像没反应。这里把结果留在卡片上方，并把状态存进模块变量，
// 使 loadChannelPanel() 重渲染后提示不丢。
let channelMsgState = null; // {text, kind: "ok"|"bad"}

function channelMsg(text, kind) {
  channelMsgState = text ? { text, kind: kind || "" } : null;
  renderChannelMsg();
}

function renderChannelMsg() {
  const el = document.getElementById("channel-msg");
  if (!el) return;
  const st = channelMsgState;
  el.hidden = !st;
  el.textContent = st ? st.text : "";
  el.className = "channel-msg" + (st && st.kind ? " " + st.kind : "");
}

async function loadChannelPanel() {
  const box = document.getElementById("channel-panel");
  if (!box) return;
  let st;
  try { st = await request("channel.status"); } catch (e) { return; }
  const rows = st.channels || [];
  if (!rows.length) {
    box.innerHTML = `<div id="channel-msg" class="channel-msg" hidden></div>
      <div class="channel-hint">尚未配置任何渠道。</div>`;
    renderChannelMsg();
    bindChannelEvents();
    return;
  }
  box.innerHTML = `<div id="channel-msg" class="channel-msg" hidden></div>
    <div class="channel-list">${rows.map((c) => channelCard(c)).join("")}</div>
    <div class="channel-footer">
      <span>审批等待：超时未回复自动拒绝</span>
      <input id="channel-timeout" class="channel-input" type="number"
        min="10" max="3600" value="${st.approve_timeout || 120}">
      <span>秒</span>
      <button id="channel-timeout-save" class="btn-ghost">保存</button>
    </div>
    <div class="channel-footer">
      <label class="channel-opt">
        <input type="checkbox" id="channel-perm-push" ${st.permission_push ? "checked" : ""}>
        <span>权限请求推送到渠道（只提醒，确认仍在桌面端）</span>
      </label>
    </div>`;
  renderChannelMsg();
  bindChannelEvents();
}

// 微信的登录区：未登录展示二维码入口，已登录展示状态与重登/退出
function weixinLoginBlock(c) {
  const logged = !!c.has_login;
  const needRelogin = c.extra && c.extra.need_relogin;
  const status = logged
    ? (needRelogin ? `<span class="channel-badge bad">登录已失效</span>`
                   : `<span class="channel-badge on">已登录</span>`)
    : `<span class="channel-badge">未登录</span>`;
  return `<div class="channel-field">登录状态 ${status}</div>
    <div class="channel-hint">${logged
      ? "凭据保存在本机配置里。在手机微信里给机器人发消息即可开始对话。"
      : "微信不用填 Token：点下方按钮生成二维码，用<b>手机微信扫描并在手机上确认</b>即可。"}</div>
    <div class="channel-ops">
      ${logged
        ? `<button class="btn-ghost channel-wx-logout">退出登录</button>`
        : `<button class="btn-ghost channel-wx-login">生成登录二维码</button>`}
    </div>
    <div id="wx-qr-area"></div>`;
}

function channelCard(c) {
  const label = CHANNEL_LABEL[c.name] || c.name;
  const isWebhook = c.name === "webhook";
  // 状态做成一枚小徽标：已关闭 / 运行中 / 已启用但没跑起来。
  // 适配器报 extra.connected === false 时（飞书长连接的“任务在跑、连接未建立”
  // 这种中间态），不能只说「运行中」——那就又变成用户看不到原因的状态。
  // webhook 是纯出站：没有后台轮询，「运行」恒为假，启用即就绪，不套聊天渠道的
  // 「已启用但未运行」文案（那会让用户以为它坏了）。
  const connDown = c.extra && c.extra.connected === false;
  const badge = isWebhook
    ? (c.enabled
      ? '<span class="channel-badge on">已启用  只往外发</span>'
      : '<span class="channel-badge">已关闭</span>')
    : (c.running
    ? (connDown
      ? `<span class="channel-badge warn">已启用但未连上</span>`
      : `<span class="channel-badge on">运行中</span>`)
    : (c.enabled
      ? `<span class="channel-badge warn">已启用但未运行</span>`
      : `<span class="channel-badge">已关闭</span>`));
  const err = c.error
    ? `<div class="channel-hint bad">⚠ ${escapeHtml(c.error)}</div>`
    : "";
  const seen = (c.seen_sources || []).map((s) =>
    `<div class="channel-src">
       <span class="channel-hint">见过的来源</span>
       <code>${escapeHtml(s.chat_id)}</code>
       <span class="channel-hint">出现 ${s.count || 1} 次</span>
       <button class="btn-ghost channel-claim" data-name="${c.name}"
         data-id="${escapeHtml(s.chat_id)}">加入允许名单</button>
     </div>`
  ).join("");
  const ids = (c.allowed_ids || []).join("\n");
  // 凭据区按平台分流：飞书是手填 App ID + App Secret，微信是扫码登录，
  // webhook 是推送地址 + 可选签名密钥（纯出站，没有入站凭据）
  const credBlock = c.name === "weixin"
    ? weixinLoginBlock(c)
    : isWebhook
    ? `<div class="channel-field">推送地址 URL</div>
       <input class="channel-input channel-url" data-name="${c.name}" type="text"
         placeholder="${c.has_url ? "已保存（留空则不修改）" : "https://example.com/hook"}">
       <div class="channel-field">签名密钥（可选）</div>
       <input class="channel-input channel-secret" data-name="${c.name}" type="password"
         placeholder="${c.has_secret ? "已保存（留空则不修改）" : "留空不签名；填写后发送时附带 HMAC-SHA256 签名头供接收方验源"}">`
    : `<div class="channel-field">App ID</div>
       <input class="channel-input channel-appid" data-name="${c.name}" type="text"
         placeholder="${c.has_app_id ? "已保存（留空则不修改）" : "cli_xxxxxxxxxxxxxxxx"}">
       <div class="channel-field">App Secret</div>
       <input class="channel-input channel-appsecret" data-name="${c.name}" type="password"
         placeholder="${c.has_app_secret ? "已保存（留空则不修改）" : "从开发者后台复制 App Secret"}">`;
  // 首次配置的顺序指引：启用不需要先填名单（机器人跑起来才能发现来源），
  // 但名单为空时它对一切消息保持沉默，所以要提示用户「启用 → 发消息 → 回来认领」。
  // webhook 没有入站，名单语义反转（留空 = 广播），不存在「认领」步骤
  const needClaim = c.enabled && !isWebhook && !(c.allowed_ids || []).length;
  const hint = isWebhook
    ? "只往外发：启用后，定时与编排的运行摘要、每日运行日报会推送到这个地址；发送失败只记日志，不重试。"
    : c.name === "weixin"
    ? (needClaim
      ? "已启用但名单还是空的：现在给机器人发一句话，下方出现「见过的来源」后点「加入允许名单」，它才会开始回复。"
      : "登录后给机器人发一句话，然后点上方「加入允许名单」，就能拿到你的 OpenID。")
    : (needClaim
      ? "已启用但名单还是空的：现在在飞书里给机器人发一句话，下方出现「见过的来源」后点「加入允许名单」，它才会开始回复。"
      : "在飞书里搜到你的机器人，给它发一句话，再点上方「加入允许名单」拿到你的 OpenID。");
  // 允许名单的例值与叫法按平台区分：飞书与微信的 id 都是 OpenID 形态，写成纯数字会误导
  const isWx = c.name === "weixin";
  const idLabel = isWx ? "OpenID" : "OpenID / chat id";
  const idPlaceholder = isWx ? "例如 oABC123xyz@im.wechat" : "例如 ou_7d8a6e6df7621556ce0d21922b676706ccs";
  return `<div class="channel-card">
    <div class="channel-head">
      <span class="channel-title">${escapeHtml(label)}</span>
      ${badge}
      <label class="toggle-row"><input type="checkbox" class="channel-toggle" data-name="${c.name}"
        ${c.enabled ? "checked" : ""}><span>启用</span></label>
    </div>
    ${err}
    ${needClaim ? '<div class="channel-hint bad">⚠ 名单还是空的：现在机器人对一切消息保持沉默。先给它发一句话，再回来点「加入允许名单」。</div>' : ""}
    ${credBlock}
    ${isWebhook
      ? '<div class="channel-hint">webhook 只发不收，不需要允许名单；启用并填好地址即生效。</div>'
      : `<div class="channel-field">允许名单（每行一个 ${idLabel}；<b>空名单 = 拒绝一切</b>）</div>
    <textarea class="channel-ids" data-name="${c.name}" rows="3"
      placeholder="${idPlaceholder}">${escapeHtml(ids)}</textarea>
    ${seen}
    <label class="channel-opt">
      <input type="checkbox" class="channel-approve" data-name="${c.name}"
        ${c.approve_enabled ? "checked" : ""}>
      <span>允许机器人改文件 / 跑命令（每次在聊天窗口确认）</span>
    </label>
    ${(c.tools_warning || "")
      ? `<div class="channel-hint bad">⚠ ${escapeHtml(c.tools_warning)}</div>`
      : ""}
    ${(c.allowed_tools || []).length
      ? `<div class="channel-hint">预授权：${escapeHtml((c.allowed_tools || []).join("、"))}</div>`
      : ""}`}
    <div class="channel-ops">
      <button class="btn-ghost channel-save" data-name="${c.name}">保存</button>
      <button class="btn-ghost channel-test" data-name="${c.name}">${isWebhook ? "发送测试推送" : "发测试消息"}</button>
    </div>
    <div class="channel-hint">${hint}</div>
  </div>`;
}

// ---------- 微信扫码登录 ----------
// 微信接口的 qrcode_img_content 是「要编码进二维码的链接」（扫码后打开的授权页），
// 不是图片地址：直接塞进 <img src> 会因为返回的是网页而破图。这里用页面已加载的
// vendor/qrcode.min.js 渲染（与局域网/Tailscale 二维码同一套），并保留链接兑底。
function renderQrInto(elId, text) {
  const box = document.getElementById(elId);
  if (!box) return;
  box.innerHTML = '<div class="channel-hint">二维码组件加载中…</div>';
  ensureQrcode().then(() => {
    if (!window.QRCode || !document.getElementById(elId)) return;
    box.innerHTML = "";
    try {
      new QRCode(box, { text, width: 168, height: 168, correctLevel: QRCode.CorrectLevel.M });
    } catch (e) {
      box.innerHTML = `<div class="channel-hint bad">二维码生成失败：${escapeHtml(e.message)}</div>`;
    }
  }).catch(() => {
    box.innerHTML = '<div class="channel-hint bad">二维码组件加载失败，请刷新页面重试</div>';
  });
}

async function startWeixinLogin() {
  const area = document.getElementById("wx-qr-area");
  if (area) area.innerHTML = `<div class="channel-hint">正在获取二维码…</div>`;
  let info;
  try {
    info = await request("channel.weixin_login_start");
  } catch (e) {
    if (area) area.innerHTML = `<div class="channel-hint bad">获取二维码失败：${escapeHtml(e.message)}</div>`;
    return;
  }
  wxLoginQrcode = info.qrcode || "";
  wxVerifyCode = ""; // 新码是新会话，旧配对码作废
  const link = info.url || "";
  if (area) {
    if (!link) {
      area.innerHTML = `<div class="channel-hint">没能取到二维码内容，请点「生成登录二维码」重试。</div>`;
    } else {
      area.innerHTML = `
      <div class="wx-login">
        <div id="wx-qr-box" class="wx-qr"></div>
        <div class="wx-login-side">
          <div class="channel-hint">用<b>手机微信</b>扫描左侧二维码，并在手机上确认登录。</div>
          <div class="channel-hint" id="wx-qr-status">等待扫描…</div>
          <div class="channel-hint">扫不出来？在手机微信里打开这个链接也可以继续：
            <a href="${escapeHtml(link)}" target="_blank" rel="noreferrer noopener">打开微信登录链接</a></div>
        </div>
      </div>`;
      renderQrInto("wx-qr-box", link);
    }
  }
  pollWeixinLogin();
}

// 轮询扫码状态：服务器侧是长轮询（hold 最多 35 秒），间隔设小也不会空转
function pollWeixinLogin() {
  if (wxLoginTimer) clearTimeout(wxLoginTimer);
  const tick = async () => {
    if (!wxLoginQrcode) return;
    let st;
    try {
      st = await request("channel.weixin_login_poll", {
        qrcode: wxLoginQrcode,
        verify_code: wxVerifyCode || undefined,
      });
    } catch (e) {
      const el = document.getElementById("wx-qr-status");
      if (el) el.textContent = "轮询失败：" + e.message;
      wxLoginTimer = setTimeout(tick, 3000);
      return;
    }
    const el = document.getElementById("wx-qr-status");
    if (st.status === "confirmed") {
      wxLoginQrcode = "";
      wxVerifyCode = "";
      channelMsg("微信登录成功", "ok");
      loadChannelPanel();
      return;
    }
    if (st.status === "error") {
      // 服务器明确报错（如二维码失效）：把原因亮出来并停止，不能装作还在等待
      wxLoginQrcode = "";
      wxVerifyCode = "";
      if (el) el.textContent = "扫码流程出错：" + (st.error || "未知错误") + "，请点「生成登录二维码」重试。";
      return;
    }
    if (st.status === "binded") {
      // 官方 binded_redirect：该微信已绑定过机器人，再扫不会成功
      wxLoginQrcode = "";
      wxVerifyCode = "";
      if (el) el.textContent = "该微信已连接过此机器人，无需重复扫码。";
      return;
    }
    if (st.status === "need_verifycode") {
      // 风控配对码：手机微信上会显示数字，填进来继续；已填过再要就是输错了
      const wrong = Boolean(wxVerifyCode);
      if (el) {
        el.innerHTML = (wrong ? "数字不匹配，请重新输入" : "请输入") +
          "手机微信上显示的数字：" +
          `<input id="wx-verify-input" class="modal-input" inputmode="numeric" maxlength="8" autocomplete="off"> ` +
          `<button class="btn-ghost" id="wx-verify-ok">提交</button>`;
        const submit = () => {
          const inp = document.getElementById("wx-verify-input");
          const v = inp ? String(inp.value || "").trim() : "";
          if (!v) return;
          wxVerifyCode = v;
          pollWeixinLogin();
        };
        const ok = document.getElementById("wx-verify-ok");
        const input = document.getElementById("wx-verify-input");
        if (ok) ok.onclick = submit;
        if (input) {
          input.onkeydown = (ev) => { if (!imeComposing(ev) && ev.key === "Enter") submit(); };
          input.focus();
        }
      }
      return; // 停在输入框上等用户提交，不继续轮询
    }
    if (st.status === "expired") {
      // 过期自动换新码继续等，但限制连续次数；检测到扫描会清零计数
      wxLoginQrcode = "";
      wxVerifyCode = "";
      if (!document.getElementById("wx-qr-area")) return; // 面板已关，别在后台空转
      if (wxLoginRefreshCount >= 3) {
        if (el) el.textContent = "二维码已过期，请点「生成登录二维码」重新开始。";
        return;
      }
      wxLoginRefreshCount++;
      if (el) el.textContent = "二维码已过期，正在自动重新生成…";
      wxLoginTimer = setTimeout(startWeixinLogin, 1500);
      return;
    }
    if (st.status === "scaned") { wxLoginRefreshCount = 0; wxVerifyCode = ""; } // 配对码被接受
    if (el) el.textContent = st.status === "scaned" ? "已扫描，请在手机上确认…" : "等待扫描…";
    wxLoginTimer = setTimeout(tick, 1000);
  };
  tick();
}

function bindChannelEvents() {
  const wxLogin = document.querySelector(".channel-wx-login");
  if (wxLogin) wxLogin.onclick = () => {
    wxLoginRefreshCount = 0; // 手动重开视为新一轮，恢复自动换新额度
    startWeixinLogin();
  };

  const wxLogout = document.querySelector(".channel-wx-logout");
  if (wxLogout) wxLogout.onclick = async () => {
    if (!(await confirmModal("退出登录后需要重新扫码才能使用微信渠道，继续吗？",
      { title: "退出微信登录", okLabel: "退出登录", danger: true }))) return;
    try {
      await request("channel.weixin_logout");
      channelMsg("已退出微信登录", "ok");
    } catch (e) { channelMsg("退出失败: " + e.message, "bad"); }
    loadChannelPanel();
  };

  const timeoutSave = document.getElementById("channel-timeout-save");
  if (timeoutSave) timeoutSave.onclick = async () => {
    const v = parseInt(document.getElementById("channel-timeout").value, 10) || 120;
    try {
      await request("channel.set_timeout", { approve_timeout: v });
      channelMsg("");
    } catch (e) { channelMsg("保存失败: " + e.message, "bad"); }
    loadChannelPanel();
  };

  // 权限请求推渠道：只提醒、不审批。失败时把复选框退回原状，别让界面
  // 显示一个其实没生效的开关。
  const permPush = document.getElementById("channel-perm-push");
  if (permPush) permPush.onchange = async (e) => {
    const wanted = !!e.target.checked;
    try {
      await request("channel.set_permission_push", { enabled: wanted });
      channelMsg(wanted
        ? "已开启：权限请求会推到各渠道（不含审批按钮，确认仍在桌面端）"
        : "已关闭权限请求推送", "ok");
    } catch (err) {
      e.target.checked = !wanted;
      channelMsg("保存失败: " + err.message, "bad");
    }
  };

  document.querySelectorAll(".channel-claim").forEach((btn) => {
    btn.onclick = async () => {
      const name = btn.dataset.name;
      const ta = document.querySelector(`.channel-ids[data-name="${name}"]`);
      const cur = (ta?.value || "").split("\n").map((s) => s.trim()).filter(Boolean);
      if (!cur.includes(btn.dataset.id)) cur.push(btn.dataset.id);
      if (ta) ta.value = cur.join("\n");
      await saveChannel(name);
    };
  });

  document.querySelectorAll(".channel-save").forEach((btn) => {
    btn.onclick = () => saveChannel(btn.dataset.name);
  });

  document.querySelectorAll(".channel-test").forEach((btn) => {
    btn.onclick = async () => {
      const name = btn.dataset.name;
      // webhook 是纯出站：没有 chat_id 概念，直接对配置的 URL 试发一条
      if (name === "webhook") {
        try {
          const r = await request("channel.test", { name });
          channelMsg(r.ok ? "测试推送已发出，去接收端看看"
            : ("发送失败: " + (r.error || "未知原因")), r.ok ? "ok" : "bad");
        } catch (e) { channelMsg("发送失败: " + e.message, "bad"); }
        return;
      }
      const ta = document.querySelector(`.channel-ids[data-name="${name}"]`);
      const first = (ta?.value || "").split("\n").map((s) => s.trim()).filter(Boolean)[0];
      if (!first) { channelMsg("先在允许名单里填一个 chat id", "bad"); return; }
      try {
        const r = await request("channel.test", { name, chat_id: first });
        channelMsg(r.ok ? "测试消息已发出，去聊天窗口看看" : ("发送失败: " + (r.error || "未知原因")),
          r.ok ? "ok" : "bad");
      } catch (e) { channelMsg("发送失败: " + e.message, "bad"); }
    };
  });

  document.querySelectorAll(".channel-toggle").forEach((el) => {
    el.onchange = async (e) => {
      const name = e.target.dataset.name;
      const label = CHANNEL_LABEL[name] || name;
      // 启用前先把本卡片上的 Token / 名单落盘：常见操作是在输入框粘完 Token 就直接
      // 勾「启用」，不点「保存」的话后端看到的还是没 Token 的旧配置，只会回「还没填
      // Bot Token」——用户看到的是开关自动弹回去，以为功能坏了（“启用不了”）。
      // 既然用户已经把凭据填在眼前，勾启用就默认他要用这份，替他存一下。
      if (e.target.checked && !(await saveChannel(name, { silent: true }))) {
        e.target.checked = false;
        return;
      }
      // 名单是否为空按用户眼前输入框里的值算（重渲染后就取不到了）；
      // webhook 没有入站名单语义，空名单即广播，不算「还没配完」
      const idsEl = document.querySelector(`.channel-ids[data-name="${name}"]`);
      const idsEmpty = name !== "webhook" && !(idsEl?.value || "").trim();
      try {
        if (e.target.checked) {
          await request("channel.enable", { name });
          channelMsg(`「${label}」已启用` + (idsEmpty
            ? "。名单还是空的：先在聊天窗口给它发一句话，再回来点「加入允许名单」"
            : (name === "webhook" ? "。到点的汇总推送会发往配置的 URL" : "")), "ok");
        } else {
          await request("channel.disable", { name });
          channelMsg(`「${label}」已关闭`, "ok");
        }
      } catch (err) {
        channelMsg(`「${label}」启用失败：` + err.message, "bad");
        e.target.checked = !e.target.checked;
      }
      loadChannelPanel();
    };
  });
}

async function saveChannel(name, opts = {}) {
  const tokenEl = document.querySelector(`.channel-token[data-name="${name}"]`);
  const appIdEl = document.querySelector(`.channel-appid[data-name="${name}"]`);
  const appSecretEl = document.querySelector(`.channel-appsecret[data-name="${name}"]`);
  const urlEl = document.querySelector(`.channel-url[data-name="${name}"]`);
  const secretEl = document.querySelector(`.channel-secret[data-name="${name}"]`);
  const idsEl = document.querySelector(`.channel-ids[data-name="${name}"]`);
  const approveEl = document.querySelector(`.channel-approve[data-name="${name}"]`);
  const payload = {
    name,
    allowed_ids: idsEl ? idsEl.value : "",
    approve_enabled: !!(approveEl && approveEl.checked),
  };
  // 留空 = 不修改已存的凭据（避免把密码框里的占位文本当成真凭据写回去）
  if (tokenEl && tokenEl.value.trim()) payload.token = tokenEl.value.trim();
  if (appIdEl && appIdEl.value.trim()) payload.app_id = appIdEl.value.trim();
  if (appSecretEl && appSecretEl.value.trim()) payload.app_secret = appSecretEl.value.trim();
  // webhook 的推送地址与签名密钥同一待遇：留空 = 不修改（空名单语义不受影响）
  if (urlEl && urlEl.value.trim()) payload.url = urlEl.value.trim();
  if (secretEl && secretEl.value.trim()) payload.secret = secretEl.value.trim();
  try {
    await request("channel.save", payload);
  } catch (e) {
    channelMsg("保存失败: " + e.message, "bad");
    if (!opts.silent) loadChannelPanel();
    return false;
  }
  // silent：供「勾启用时顺手落盘」用——调用方紧接着还要启停并自己重渲染，
  // 这里就不再闪一次「已保存」、也不重复拉一次面板。
  if (!opts.silent) {
    channelMsg("");
    loadChannelPanel();
  }
  return true;
}
