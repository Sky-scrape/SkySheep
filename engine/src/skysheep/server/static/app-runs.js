// ---------- 设置  运行中心：全局运行列表 + 权限队列 ----------
// 按会话 id 打开主栏标签：从运行中心/权限队列跳转用。侧栏列表里找得到就复用
// 它的数据；找不到（如分屏列独有的会话）直接用 id 打开（历史会懒加载）。
async function activateSessionById(sid) {
  if (!sid) return;
  const li = document.querySelector(`#session-list li[data-sid="${CSS.escape(sid)}"]`);
  if (li) { li.click(); return; }
  openTabForSession(sid, "");
}
const RUN_STATE_META = {
  queued:        { label: "排队中",   cls: "run-st-wait" },
  thinking:      { label: "正在思考", cls: "run-st-run" },
  tool_running:  { label: "正在执行工具", cls: "run-st-run" },
  waiting_permission: { label: "等待确认", cls: "run-st-perm" },
  retrying:      { label: "重试中",  cls: "run-st-warn" },
  cancelled:     { label: "已取消",  cls: "run-st-dead" },
  failed:        { label: "失败",    cls: "run-st-bad" },
  completed:     { label: "已完成",  cls: "run-st-ok" },
  partial:       { label: "部分完成", cls: "run-st-warn" },
  interrupted:   { label: "已中断（应用重启）", cls: "run-st-bad" },
};

function runStateChip(state) {
  const meta = RUN_STATE_META[state] || { label: state, cls: "" };
  return `<span class="run-state ${meta.cls}">${escapeHtml(meta.label)}</span>`;
}

function fmtRunTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const today = new Date();
  const sameDay = d.toDateString() === today.toDateString();
  const hm = `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  return sameDay ? hm : `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

async function loadRunsPage() {
  const listBox = document.getElementById("runs-list");
  const permBox = document.getElementById("perm-queue-box");
  if (!listBox) return;
  let runs = [], pending = [];
  try {
    const [r, pq] = await Promise.all([
      request("runs.list", { limit: 100 }),
      request("permission.queue", {}),
    ]);
    runs = r.runs || [];
    pending = pq.pending || [];
  } catch (e) {
    listBox.innerHTML = `<p class="empty-hint">加载失败：${escapeHtml(e.message)}</p>`;
    return;
  }
  // 权限请求队列（跨会话）：等待确认的运行置顶可见
  if (pending.length) {
    permBox.innerHTML = `
      <h4>等待确认（${pending.length}）</h4>
      ${pending.map((p) => `
        <div class="run-row run-perm-row">
          <span class="run-state run-st-perm">等待确认</span>
          <span class="run-title">${escapeHtml(p.tool_name || "工具调用")}</span>
          <span class="run-sub">${escapeHtml(p.detail || "")}</span>
          <button class="btn-ghost run-goto" data-sid="${escapeHtml(p.session_id || "")}">去处理</button>
        </div>`).join("")}`;
    permBox.querySelectorAll(".run-goto").forEach((btn) => {
      btn.onclick = () => {
        const sid = btn.dataset.sid;
        activateSessionById(sid).catch(() => {});
      };
    });
  } else {
    permBox.innerHTML = "";
  }
  if (!runs.length) {
    listBox.innerHTML = '<p class="empty-hint">还没有运行记录。发一条消息、或派一个后台子代理任务后，这里会显示它的状态。</p>';
    return;
  }
  listBox.innerHTML = runs.map((r) => {
    const kindChip = r.kind === "subagent"
      ? '<span class="chip">子代理</span>'
      : '<span class="chip">主对话</span>';
    const active = r.running;
    const actions = [];
    if (active) {
      actions.push(`<button class="btn-ghost run-cancel" data-id="${escapeHtml(r.id)}">停止</button>`);
    } else if (r.state === "failed" || r.state === "interrupted") {
      if (r.retryable && r.retry_text) {
        const label = r.kind === "subagent" ? "重跑" : "重发";
        actions.push(`<button class="btn-ghost run-retry" data-id="${escapeHtml(r.id)}">${label}</button>`);
      }
    }
    if (r.session_id) {
      actions.push(`<button class="btn-ghost run-goto" data-sid="${escapeHtml(r.session_id)}">打开会话</button>`);
    }
    if (r.error) {
      actions.push(`<button class="btn-ghost run-copy" data-err="${escapeHtml(r.error)}">复制错误</button>`);
    }
    return `
      <div class="run-row" data-id="${escapeHtml(r.id)}">
        <div class="run-main">
          ${runStateChip(r.state)}
          <span class="run-title">${escapeHtml(r.title || r.id)}</span>
          ${kindChip}
        </div>
        <div class="run-sub">${escapeHtml(r.detail || "")}${r.error ? `  <span class="run-err">${escapeHtml(r.error)}</span>` : ""}</div>
        <div class="run-meta">${fmtRunTime(r.created_at)}${r.tools_used ? `  工具 ${r.tools_used} 次` : ""}${r.retries ? `  重试 ${r.retries} 次` : ""}</div>
        <div class="run-ops">${actions.join("")}</div>
      </div>`;
  }).join("");
  listBox.querySelectorAll(".run-cancel").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try { await request("runs.cancel", { run_id: btn.dataset.id }); await loadRunsPage(); }
      catch (e) { addNotice("停止失败: " + e.message); btn.disabled = false; }
    };
  });
  listBox.querySelectorAll(".run-retry").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const r = await request("runs.retry", { run_id: btn.dataset.id });
        if (r.kind === "subagent") {
          // 子代理重跑 = 后端按原 agent_type/prompt 重新派生任务，直接刷新列表
          addNotice(`已按原任务重新派发子代理${r.task_id ? `（${r.task_id}）` : ""}`);
          await loadRunsPage();
          return;
        }
        // 重发 = 把原文在同会话再发一次：切到该会话、填进输入框、走正常发送
        if (r.session_id) await activateSessionById(r.session_id).catch(() => {});
        if (r.text) {
          const input = document.getElementById("input");
          input.value = r.text;
          input.dispatchEvent(new Event("input"));
          await send();
        }
        backToChat();
      } catch (e) { addNotice("重发失败: " + e.message); btn.disabled = false; }
    };
  });
  listBox.querySelectorAll(".run-copy").forEach((btn) => {
    btn.onclick = async () => {
      try { await navigator.clipboard.writeText(btn.dataset.err); btn.textContent = "已复制"; }
      catch { addNotice("复制失败，请手动选中错误文本"); }
    };
  });
  listBox.querySelectorAll(".run-goto").forEach((btn) => {
    btn.onclick = () => {
      const sid = btn.dataset.sid;
      activateSessionById(sid).then(backToChat).catch(() => {});
    };
  });
}
document.getElementById("runs-refresh").onclick = () => loadRunsPage();

// ---- 设置·运行中心·运行巡检卡（automation.inspect_status / inspect_save / inspect_now）----
// 读写都走既有 WS 方法（_dispatch_automation.py 已注册，改设置仅本机）；方法不可用
// （旧后端 / 远端被拒）时整卡保持初始 hidden，不报错打扰——与日报开关行同姿态。

function renderRunInspectCard(st) {
  const card = document.getElementById("run-inspect-card");
  if (!card || !st) return;
  card.classList.remove("hidden");
  const q = (id) => document.getElementById(id);
  const enabled = q("run-inspect-enabled");
  const interval = q("run-inspect-interval");
  const hours = q("run-inspect-hours");
  if (enabled) enabled.checked = st.enabled === true;
  if (interval) interval.value = String(st.interval_hours ?? 12);
  if (hours) hours.value = String(st.hours ?? 24);
  const last = q("run-inspect-last");
  if (last) {
    if (!st.last_at) {
      last.textContent = "还没有巡检过：点「立即巡检」手动跑一次，或开启自动巡检等它到点。";
    } else {
      const when = new Date(st.last_at * 1000).toLocaleString();
      last.textContent = `上次巡检 ${when}：${st.last_summary || "（无结论）"}`;
      last.title = st.last_report || "";
    }
  }
}

async function loadRunInspectCard() {
  let st;
  try {
    st = await request("automation.inspect_status", {});
  } catch (e) {
    return; // 旧后端 / 远端被拒：维持初始 hidden
  }
  renderRunInspectCard(st || {});
}

async function saveRunInspectCard(patch) {
  try {
    const st = await request("automation.inspect_save", patch);
    renderRunInspectCard(st || {});
  } catch (e) {
    addNotice("巡检设置保存失败: " + e.message);
    loadRunInspectCard();
  }
}

document.getElementById("run-inspect-enabled").onchange = (e) =>
  saveRunInspectCard({ enabled: e.target.checked });
document.getElementById("run-inspect-interval").onchange = (e) => {
  const v = parseInt(e.target.value, 10);
  if (Number.isFinite(v)) saveRunInspectCard({ interval_hours: v });
};
document.getElementById("run-inspect-hours").onchange = (e) => {
  const v = parseInt(e.target.value, 10);
  if (Number.isFinite(v)) saveRunInspectCard({ hours: v });
};
document.getElementById("run-inspect-now").onclick = async () => {
  const btn = document.getElementById("run-inspect-now");
  const last = document.getElementById("run-inspect-last");
  if (btn) { btn.disabled = true; }
  if (last) last.textContent = "正在巡检…（读运行记录并调用一次模型，最长 90 秒）";
  try {
    const r = await request("automation.inspect_now", {});
    if (r && r.ok) {
      addNotice("巡检完成，结论已更新到卡片里");
    } else {
      const why = {
        too_few_runs: "最近完成的运行不足 3 次，样本太少暂不巡检",
        no_provider: "没有可用模型：先在「模型服务」配置 API Key",
        provider_error: "模型调用失败，详情见日志",
        empty: "模型没有返回有效结论",
      }[r && r.reason] || "巡检没有产出结论";
      addNotice("巡检未执行：" + why);
    }
  } catch (e) {
    addNotice("巡检失败: " + e.message);
  }
  await loadRunInspectCard();
  if (btn) btn.disabled = false;
};
