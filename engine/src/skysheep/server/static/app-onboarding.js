// app-onboarding.js —— Day-0 首屏引导（未配模型直导 / 三张零破坏试跑卡）
//                     + 右侧「文件」页签的项目文档库问答面板（docindex）。
// 零构建普通 script，挂在 index.html 尾部（app-palette.js 之后加载）；
// app.js / app-chat.js 通过 typeof 守卫在回调里调用本文件函数，避免加载期顺序耦合。

(function () {
  const WELCOME_PRESETS = [
    { key: "deepseek", label: "DeepSeek" },
    { key: "zhipu", label: "智谱" },
    { key: "moonshot", label: "Kimi" },
    { key: "qwen", label: "Qwen" },
    { key: "__local__", label: "本地模型（Ollama / LM Studio）" },
  ];

  const WELCOME_STARTERS = [
    {
      id: "audit-folder",
      badge: "只读分析",
      title: "体检并归类当前文件夹",
      desc: "梳理文件分布、占用大户与临时目录，先出方案不动磁盘。",
      prompt:
        "请只用只读工具浏览当前工作目录，梳理文件类型分布、占用较大的文件和疑似冗余/临时目录，" +
        "给出一份中文分类归档建议方案；确认前不要修改、移动或删除任何文件。",
    },
    {
      id: "batch-docs",
      badge: "只读抽取",
      title: "批量汇总 PDF / 文档成表",
      desc: "读取目录内 PDF、Word、Excel 或 Markdown，提炼成结构化对比表。",
      prompt:
        "请扫描并读取当前工作目录中的 PDF、Word、Excel 或 Markdown 文档，" +
        "提炼关键字段、日期与核心结论，先在对话里整理成一份中文对照汇总表；确认后再决定是否导出表格。",
    },
    {
      id: "doc-rag",
      badge: "本地索引",
      title: "建项目文档库并按页码问答",
      desc: "建本地检索引擎（.skysheep/doc-index），按文件名与页码精准定位答案。",
      prompt:
        "请先使用 index_documents 为当前工作目录内的文档建立或增量更新本地检索索引，" +
        "再用 search_documents 检索核心章节与重要事项，给出一份带文件名与页码依据的速览。",
    },
  ];

  function hasBoundWorkspace() {
    if (typeof bootSnap === "undefined" || !bootSnap) return false;
    return bootSnap.project_id != null || Boolean(String(bootSnap.working_dir || "").trim());
  }

  function currentWorkspaceLabel() {
    if (typeof bootSnap === "undefined" || !bootSnap) return "临时快聊（未选文件夹）";
    const name = String(bootSnap.project || "").trim();
    const dir = String(bootSnap.working_dir || "").trim();
    if (bootSnap.project_id != null) return dir ? `${name} · ${dir}` : name;
    if (dir) return dir;
    return "尚未选择本地文件夹";
  }

  async function onboardingOpenProvider(key) {
    if (typeof openSettings !== "function") return;
    openSettings("providers");
    try {
      if (typeof renderSettings === "function") await renderSettings();
    } catch (e) {
      return;
    }
    if (key === "__local__") {
      if (typeof openProviderAdd === "function") openProviderAdd();
      return;
    }
    if (
      key
      && typeof providerCfg !== "undefined"
      && providerCfg
      && providerCfg.providers
      && providerCfg.providers[key]
      && typeof openProviderDetail === "function"
    ) {
      openProviderDetail(key);
    }
  }

  function starterPrecheckFolder() {
    if (hasBoundWorkspace()) return true;
    if (typeof addNotice === "function") {
      addNotice("请先选一个要处理的本地文件夹（选完即可直接运行）");
    }
    if (typeof projectModal === "function") projectModal();
    return false;
  }

  function fillInputPrompt(text) {
    if (typeof inputEl === "undefined" || !inputEl) return false;
    inputEl.value = text;
    if (typeof autoGrowInput === "function") autoGrowInput();
    inputEl.focus();
    inputEl.setSelectionRange(text.length, text.length);
    return true;
  }

  function runStarterCard(starter, fillOnly) {
    if (!starter) return;
    if (typeof providerBroken !== "undefined" && providerBroken) {
      onboardingOpenProvider("");
      return;
    }
    if (!fillOnly && !starterPrecheckFolder()) return;
    if (!fillInputPrompt(starter.prompt)) return;
    if (!fillOnly && typeof send === "function") {
      send();
    }
  }

  function buildWelcomeEl() {
    const broken = typeof providerBroken !== "undefined" && !!providerBroken;
    const bound = hasBoundWorkspace();
    const wrap = document.createElement("section");
    wrap.className = "chat-welcome";
    wrap.id = "chat-welcome";
    wrap.setAttribute("aria-label", "快速开始引导");

    if (broken) {
      const presetBtns = WELCOME_PRESETS.map((p) => (
        `<button type="button" class="wc-preset-btn" data-wc-prov="${escapeHtml(p.key)}">${escapeHtml(p.label)}</button>`
      )).join("");
      const previewCards = WELCOME_STARTERS.map((s) => (
        `<div class="wc-card wc-card-muted">
           <div class="wc-card-head"><b>${escapeHtml(s.title)}</b><span class="chip">${escapeHtml(s.badge)}</span></div>
           <p class="wc-card-desc">${escapeHtml(s.desc)}</p>
         </div>`
      )).join("");
      wrap.innerHTML = `
        <div class="wc-head">
          <div class="wc-title-row">
            <h2>欢迎来到 SkySheep</h2>
            <span class="chip safe-mark">本地运行 · 写入前确认</span>
          </div>
          <p class="wc-sub">配置一个自己的模型 Key（仅存在本机），再选一个文件夹，就能让它帮你在电脑上读文档、整理目录或改代码。</p>
        </div>
        <div class="wc-steps">
          <div class="wc-step">
            <div class="wc-step-top">
              <span class="wc-step-num">1</span>
              <div class="wc-step-main">
                <b>接入一个模型</b>
                <span class="dim small">填 Key 后即开即用，也支持本机 Ollama / LM Studio 零成本试跑</span>
              </div>
              <button type="button" class="btn-primary wc-go-prov">前往配置 ›</button>
            </div>
            <div class="wc-presets">${presetBtns}</div>
          </div>
          <div class="wc-step">
            <div class="wc-step-top">
              <span class="wc-step-num">2</span>
              <div class="wc-step-main">
                <b>选择一个工作文件夹</b>
                <span class="dim small">${escapeHtml(currentWorkspaceLabel())}</span>
              </div>
              <button type="button" class="btn-ghost wc-go-proj">${bound ? "更换文件夹" : "选择文件夹"}</button>
            </div>
          </div>
          <div class="wc-step">
            <div class="wc-step-top">
              <span class="wc-step-num">3</span>
              <div class="wc-step-main">
                <b>从一件事开始（配好模型后可一键试跑）</b>
              </div>
            </div>
            <div class="wc-grid">${previewCards}</div>
          </div>
        </div>`;
      const goProv = wrap.querySelector(".wc-go-prov");
      if (goProv) goProv.onclick = () => onboardingOpenProvider("");
      const goProj = wrap.querySelector(".wc-go-proj");
      if (goProj) goProj.onclick = () => { if (typeof projectModal === "function") projectModal(); };
      wrap.querySelectorAll("[data-wc-prov]").forEach((btn) => {
        btn.onclick = () => onboardingOpenProvider(btn.dataset.wcProv || "");
      });
      return wrap;
    }

    const cardsHtml = WELCOME_STARTERS.map((s) => (
      `<div class="wc-card" data-wc-starter="${escapeHtml(s.id)}">
         <div class="wc-card-head">
           <b>${escapeHtml(s.title)}</b>
           <span class="chip safe-mark">${escapeHtml(s.badge)}</span>
         </div>
         <p class="wc-card-desc">${escapeHtml(s.desc)}</p>
         <div class="wc-card-ops">
           <button type="button" class="btn-ghost wc-run-btn">${bound ? "一键试跑" : "选文件夹并试跑"}</button>
           <button type="button" class="wc-fill-link" title="仅填入下方输入框，微调后再发送">填入微调</button>
         </div>
       </div>`
    )).join("");
    wrap.innerHTML = `
      <div class="wc-head">
        <div class="wc-title-row">
          <h2>从一件事开始</h2>
          <span class="chip safe-mark">不改文件可先体检 · 改动皆可撤回</span>
        </div>
        <div class="wc-ws-bar">
          <span class="wc-ws-label">📁 工作文件夹：<b title="${escapeHtml(currentWorkspaceLabel())}">${escapeHtml(currentWorkspaceLabel())}</b></span>
          <button type="button" class="rp-mini wc-go-proj">${bound ? "更换" : "选择文件夹"}</button>
        </div>
      </div>
      <div class="wc-grid">${cardsHtml}</div>
      <p class="wc-foot dim small">需要「只要文件夹有新文件就自动处理」？点左侧 <b>自动化 → 📂 监听文件夹</b>；长文档检索可在右侧 <b>文件 → 项目文档库</b> 一键建库。</p>`;
    const goProj = wrap.querySelector(".wc-go-proj");
    if (goProj) goProj.onclick = () => { if (typeof projectModal === "function") projectModal(); };
    wrap.querySelectorAll("[data-wc-starter]").forEach((card) => {
      const starter = WELCOME_STARTERS.find((x) => x.id === card.dataset.wcStarter);
      const runBtn = card.querySelector(".wc-run-btn");
      const fillBtn = card.querySelector(".wc-fill-link");
      if (runBtn) runBtn.onclick = () => runStarterCard(starter, false);
      if (fillBtn) fillBtn.onclick = () => runStarterCard(starter, true);
    });
    return wrap;
  }

  function renderChatWelcome(tab) {
    if (!tab || !tab.logEl) return;
    if (typeof splitPanes !== "undefined" && splitPanes.some((p) => p.logEl === tab.logEl)) return;
    const prev = tab.logEl.querySelector(".chat-welcome");
    if (prev) prev.remove();
    const hasRealMsg = !!tab.logEl.querySelector(".msg");
    if (hasRealMsg || tab.running) return;
    tab.logEl.appendChild(buildWelcomeEl());
  }

  function refreshActiveChatWelcome() {
    if (typeof activeTab !== "undefined" && activeTab) {
      renderChatWelcome(activeTab);
    }
  }

  // ---------- 文件面板：项目文档库问答（docindex） ----------
  let docIndexBound = false;

  function setDocIndexStatus(text, ok) {
    const st = document.getElementById("files-docindex-status");
    if (!st) return;
    st.textContent = text || "";
    st.className = "dim small files-docindex-status" + (ok === false ? " bad" : ok === true ? " ok" : "");
  }

  function renderDocIndexHits(data, query) {
    const box = document.getElementById("files-docindex-hits");
    if (!box) return;
    box.innerHTML = "";
    const results = (data && data.results) || [];
    const missing = (data && data.missing) || [];
    const stale = (data && data.stale) || [];
    if (!results.length) {
      box.classList.remove("hidden");
      if (missing.length || !data || data.keyword_only === undefined) {
        box.innerHTML = `<div class="dim small files-doc-empty">当前目录还没有建立文档索引，先点上方「建库」即可按页码检索（支持 PDF / Word / Excel / PPT / Markdown）。</div>`;
      } else {
        box.innerHTML = `<div class="dim small files-doc-empty">没有命中「${escapeHtml(query)}」的内容${stale.length ? `（另有 ${stale.length} 份文档已修改，建议点「更新索引」）` : ""}。</div>`;
      }
      return;
    }
    box.classList.remove("hidden");
    if (stale.length) {
      const warn = document.createElement("div");
      warn.className = "dim small files-doc-stale";
      warn.textContent = `⚠ ${stale.length} 份源文件在建库后有改动，建议点「建库/更新」同步最新内容。`;
      box.appendChild(warn);
    }
    results.forEach((hit) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "files-doc-hit";
      const pageLabel = hit.page > 0 ? `第 ${hit.page} 页` : "全文";
      item.innerHTML =
        `<div class="files-doc-hit-head"><b>${escapeHtml(hit.path)}</b>` +
        `<span class="chip">${escapeHtml(pageLabel)}</span></div>` +
        `<div class="files-doc-hit-txt">${escapeHtml(hit.text || "")}</div>`;
      item.title = "点击把这段资料定位引用填入对话输入框，或直接发给 Agent";
      item.onclick = () => {
        if (typeof openFilePreview === "function" && /\.(md|markdown|txt|rst)$/i.test(hit.path || "")) {
          openFilePreview(hit.path);
          return;
        }
        const quote = `请结合 @${hit.path}（${pageLabel}）回答关于「${query}」的问题：\n> ${String(hit.text || "").slice(0, 180)}`;
        if (typeof pageViewOpen === "function" && pageViewOpen() && typeof backToChat === "function") {
          backToChat();
        }
        fillInputPrompt(quote);
      };
      box.appendChild(item);
    });
  }

  async function loadFilesDocIndex() {
    initFilesDocIndexPanel();
    const card = document.getElementById("files-docindex-card");
    if (!card || typeof request !== "function") return;
    try {
      const r = await request("docs.index_summary");
      const qRow = document.getElementById("files-docindex-qrow");
      const buildBtn = document.getElementById("files-docindex-build");
      if (!r || !r.has_project) {
        setDocIndexStatus("未选择项目文件夹，先在侧栏添加项目后即可建文档检索库");
        if (buildBtn) buildBtn.disabled = true;
        if (qRow) qRow.classList.add("hidden");
        return;
      }
      if (buildBtn) buildBtn.disabled = false;
      if (qRow) qRow.classList.remove("hidden");
      if (r.docs > 0) {
        const mode = r.vec_model ? `混合检索（${r.vec_model}）` : "关键词 BM25";
        setDocIndexStatus(`已索引 ${r.docs} 份文档（${r.chunks} 块 · ${mode}）`, true);
        if (buildBtn) buildBtn.textContent = "更新索引";
      } else {
        setDocIndexStatus("尚未建库 · 支持 PDF / Word / Excel / PPT / Markdown");
        if (buildBtn) buildBtn.textContent = "一键建库";
      }
    } catch (e) {
      setDocIndexStatus("读取文档库状态失败：" + e.message, false);
    }
  }

  function initFilesDocIndexPanel() {
    if (docIndexBound) return;
    const card = document.getElementById("files-docindex-card");
    if (!card) return;
    docIndexBound = true;
    const buildBtn = document.getElementById("files-docindex-build");
    const queryEl = document.getElementById("files-docindex-query");
    const searchBtn = document.getElementById("files-docindex-search");
    const askBtn = document.getElementById("files-docindex-ask");

    const doSearch = async () => {
      const q = (queryEl && queryEl.value || "").trim();
      if (!q) {
        if (queryEl) queryEl.focus();
        return;
      }
      if (searchBtn) searchBtn.disabled = true;
      try {
        const res = await request("docs.search_index", { query: q, top_k: 6 });
        renderDocIndexHits(res, q);
      } catch (e) {
        setDocIndexStatus("检索失败：" + e.message, false);
      } finally {
        if (searchBtn) searchBtn.disabled = false;
      }
    };

    if (buildBtn) {
      buildBtn.onclick = async () => {
        buildBtn.disabled = true;
        const prevTxt = buildBtn.textContent;
        buildBtn.textContent = "索引中…";
        setDocIndexStatus("正在解析文档并建立本地索引…");
        try {
          const res = await request("docs.build_index", { path: "." });
          const skipNote = res.skipped && res.skipped.length ? `（跳过 ${res.skipped.length} 项）` : "";
          setDocIndexStatus(
            `✓ 新增/更新 ${res.indexed} 份文档，库内共 ${res.docs} 份 / ${res.chunks} 块${skipNote}`,
            true
          );
          if (typeof addNotice === "function") {
            addNotice(`文档库已更新：${res.docs} 份文档，共 ${res.chunks} 个检索片段`);
          }
          await loadFilesDocIndex();
        } catch (e) {
          setDocIndexStatus("建库失败：" + e.message, false);
        } finally {
          buildBtn.disabled = false;
          if (buildBtn.textContent === "索引中…") buildBtn.textContent = prevTxt;
        }
      };
    }
    if (searchBtn) searchBtn.onclick = doSearch;
    if (queryEl) {
      queryEl.addEventListener("keydown", (e) => {
        if (typeof imeEnterBlocked === "function" && imeEnterBlocked(e)) return;
        if (e.key === "Enter") { e.preventDefault(); doSearch(); }
      });
    }
    if (askBtn) {
      askBtn.onclick = () => {
        const q = (queryEl && queryEl.value || "").trim();
        const prompt = q
          ? `请使用 search_documents 在项目文档库中检索「${q}」，列出命中的文件、页码并给出综合回答。`
          : "请先检查项目文档库索引（必要时用 index_documents 更新），再用 search_documents 为我梳理现有文档的关键目录与核心要点。";
        if (typeof pageViewOpen === "function" && pageViewOpen() && typeof backToChat === "function") {
          backToChat();
        }
        fillInputPrompt(prompt);
      };
    }
  }

  window.renderChatWelcome = renderChatWelcome;
  window.refreshActiveChatWelcome = refreshActiveChatWelcome;
  window.loadFilesDocIndex = loadFilesDocIndex;
})();
