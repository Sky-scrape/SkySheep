// app-docindex.js —— 右侧「文件」页签的项目文档库问答面板（docindex）。
// 零构建普通 script，挂在 index.html 尾部（app-palette.js 之后加载）；
// app.js 通过 typeof 守卫调用 loadFilesDocIndex，避免加载期顺序耦合。

(function () {
  // 把一段文字填进底部输入框（文档库命中引用、「带回对话」共用）
  function fillInputPrompt(text) {
    if (typeof inputEl === "undefined" || !inputEl) return false;
    inputEl.value = text;
    if (typeof autoGrowInput === "function") autoGrowInput();
    inputEl.focus();
    inputEl.setSelectionRange(text.length, text.length);
    return true;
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

  window.loadFilesDocIndex = loadFilesDocIndex;
})();
