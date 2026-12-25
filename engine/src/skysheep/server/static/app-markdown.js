// app-markdown.js —— Markdown 与本地原生 MathML 公式渲染（零外部依赖，先转义再渲染）。
// 必须先于 app.js 加载（app.js / app-proc.js / app-cards.js / app-chat.js 调用
// escapeHtml 与 renderMarkdown）。保留既有链接回溯护栏与外链 noopener 口径。
"use strict";

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function unescapeMdEntities(s) {
  return String(s || "")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&gt;/g, ">")
    .replace(/&lt;/g, "<")
    .replace(/&amp;/g, "&");
}

const MD_BLOCK_RE = /^<(h\d|ul|ol|pre|blockquote|table|hr)[\s>]|^<div class="(?:code-block|mermaid|katex math-block)/;

function mdSplitRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  return s.split("|").map((c) => c.trim());
}

/** GFM 分隔行：只由 - : | 与空白组成，且每格至少有连字符。 */
function mdIsTableSep(line) {
  const s = line.trim();
  if (!s.includes("-") || !/^\|?[\s:|-]+\|?$/.test(s)) return false;
  const cells = mdSplitRow(s);
  return cells.length > 0 && cells.every((c) => /^:?-+:?$/.test(c));
}

function mdAlign(cell) {
  const left = cell.startsWith(":"), right = cell.endsWith(":");
  if (left && right) return "ta-c";
  if (right) return "ta-r";
  if (left) return "ta-l";
  return "";
}

/** 把「表头 + 分隔行 + 连续数据行」整块转成 table；无表格则原样返回。 */
function mdTables(text) {
  const lines = text.split("\n");
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.includes("|") && i + 1 < lines.length && mdIsTableSep(lines[i + 1])) {
      const head = mdSplitRow(line);
      const aligns = mdSplitRow(lines[i + 1]).map(mdAlign);
      const rows = [];
      let j = i + 2;
      while (j < lines.length && lines[j].trim() !== "" && lines[j].includes("|")
             && !mdIsTableSep(lines[j])) {
        rows.push(mdSplitRow(lines[j]));
        j++;
      }
      const cell = (tag, txt, k) =>
        aligns[k] ? `<${tag} class="${aligns[k]}">${txt}</${tag}>` : `<${tag}>${txt}</${tag}>`;
      const thead = "<tr>" + head.map((c, k) => cell("th", c, k)).join("") + "</tr>";
      const tbody = rows.map((r) => {
        const cells = head.map((_, k) => cell("td", r[k] === undefined ? "" : r[k], k));
        return "<tr>" + cells.join("") + "</tr>";
      }).join("");
      out.push("", `<table class="md-table"><thead>${thead}</thead><tbody>${tbody}</tbody></table>`, "");
      i = j - 1;
      continue;
    }
    out.push(line);
  }
  return out.join("\n");
}

/** 多层级无序 / 有序列表 + GFM 任务清单（[ ] / [x]）+ 有序起止编号保持。 */
function mdLists(text) {
  const lines = text.split("\n");
  const out = [];
  const itemRe = /^(\s*)([-*+]|(\d+)\.)\s+(.*)$/;
  for (let i = 0; i < lines.length; i++) {
    const first = itemRe.exec(lines[i]);
    if (!first) { out.push(lines[i]); continue; }
    const items = [];
    while (i < lines.length) {
      const m = itemRe.exec(lines[i]);
      if (!m) break;
      const indent = m[1].replace(/\t/g, "  ").length;
      const ordered = m[3] !== undefined;
      const startNum = ordered ? parseInt(m[3], 10) : 1;
      let body = m[4];
      let taskHtml = "";
      const tm = /^\[( |x|X)\]\s+(.*)$/.exec(body);
      if (tm) {
        const checked = tm[1].toLowerCase() === "x";
        taskHtml = `<input type="checkbox" class="md-task"${checked ? " checked" : ""} disabled> `;
        body = tm[2];
      }
      items.push({ indent, ordered, startNum, text: taskHtml + body, hasTask: !!tm });
      i++;
    }
    i--;
    const stack = [];
    let html = "";
    const openList = (it) => {
      const tag = it.ordered ? "ol" : "ul";
      const attrs = [];
      if (it.ordered && it.startNum > 1) attrs.push(`start="${it.startNum}"`);
      if (it.hasTask) attrs.push('class="md-task-list"');
      html += `<${tag}${attrs.length ? " " + attrs.join(" ") : ""}>`;
      stack.push({ tag, indent: it.indent, hasLi: false });
    };
    const closeTop = () => {
      const top = stack.pop();
      if (!top) return;
      if (top.hasLi) html += "</li>";
      html += `</${top.tag}>`;
    };
    for (let idx = 0; idx < items.length; idx++) {
      const it = items[idx];
      if (!stack.length) {
        openList(it);
      } else {
        const cur = stack[stack.length - 1];
        if (it.indent > cur.indent + 1) {
          openList(it);
        } else {
          while (stack.length > 1 && it.indent < stack[stack.length - 1].indent) {
            closeTop();
          }
          const topNow = stack[stack.length - 1];
          const wantTag = it.ordered ? "ol" : "ul";
          if (topNow.tag !== wantTag) {
            closeTop();
            openList(it);
          } else if (topNow.hasLi) {
            html += "</li>";
            topNow.hasLi = false;
          }
        }
      }
      const top = stack[stack.length - 1];
      html += `<li${it.hasTask ? ' class="md-task-item"' : ""}>${it.text}`;
      top.hasLi = true;
    }
    while (stack.length) closeTop();
    out.push("", html, "");
  }
  return out.join("\n");
}

function mdBlockCodeHtml(rawLang, code) {
  const cleanCode = code.replace(/\n$/, "");
  const trimmedLang = (rawLang || "").trim();
  const safeClass = trimmedLang.replace(/[^a-zA-Z0-9_+#.-]/g, "").toLowerCase();
  if (safeClass === "mermaid") {
    return `<div class="mermaid">${cleanCode}</div>`;
  }
  const displayLang = escapeHtml(trimmedLang || "code");
  const lines = cleanCode ? cleanCode.split("\n").length : 0;
  const foldBtn = lines > 24
    ? '<button type="button" class="code-fold" title="收起或展开代码块">收起</button>'
    : "";
  return (
    `<div class="code-block">` +
    `<div class="code-head">` +
    `<span class="code-lang">${displayLang}</span>` +
    `<span class="code-lines">${lines} 行</span>` +
    `<span class="spacer"></span>` +
    foldBtn +
    `<button type="button" class="code-copy" title="复制代码">⧉</button>` +
    `</div>` +
    `<pre><code${safeClass ? ` class="language-${safeClass}"` : ""}>${cleanCode}</code></pre>` +
    `</div>`
  );
}

// ---------- 本地零依赖 LaTeX → 原生 MathML 渲染（Chromium / WebView2 内置排版） ----------
const TEX_SYMBOLS = {
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ϵ", varepsilon: "ε",
  zeta: "ζ", eta: "η", theta: "θ", vartheta: "ϑ", iota: "ι", kappa: "κ",
  lambda: "λ", mu: "μ", nu: "ν", xi: "ξ", pi: "π", varpi: "ϖ",
  rho: "ρ", varrho: "ϱ", sigma: "σ", varsigma: "ς", tau: "τ", upsilon: "υ",
  phi: "ϕ", varphi: "φ", chi: "χ", psi: "ψ", omega: "ω",
  Gamma: "Γ", Delta: "Δ", Theta: "Θ", Lambda: "Λ", Xi: "Ξ", Pi: "Π",
  Sigma: "Σ", Upsilon: "Υ", Phi: "Φ", Psi: "Ψ", Omega: "Ω",
  times: "×", div: "÷", cdot: "·", pm: "±", mp: "∓", ast: "∗", star: "⋆",
  circ: "∘", bullet: "•", oplus: "⊕", otimes: "⊗", odot: "⊙",
  leq: "≤", le: "≤", geq: "≥", ge: "≥", neq: "≠", ne: "≠",
  approx: "≈", equiv: "≡", sim: "∼", simeq: "≃", cong: "≅", propto: "∝",
  ll: "≪", gg: "≫", prec: "≺", succ: "≻",
  infty: "∞", partial: "∂", nabla: "∇", forall: "∀", exists: "∃", nexists: "∄",
  in: "∈", notin: "∉", ni: "∋", subset: "⊂", subseteq: "⊆", supset: "⊃", supseteq: "⊇",
  cup: "∪", cap: "∩", setminus: "∖", emptyset: "∅", varnothing: "∅",
  land: "∧", lor: "∨", lnot: "¬", neg: "¬", top: "⊤", bot: "⊥",
  to: "→", rightarrow: "→", leftarrow: "←", leftrightarrow: "↔", mapsto: "↦",
  Rightarrow: "⇒", Leftarrow: "⇐", Leftrightarrow: "⇔", implies: "⟹", iff: "⟺",
  sum: "∑", prod: "∏", coprod: "∐", int: "∫", iint: "∬", iiint: "∭", oint: "∮",
  bigcup: "⋃", bigcap: "⋂", bigvee: "⋁", bigwedge: "⋀", bigoplus: "⊕",
  dots: "…", ldots: "…", cdots: "⋯", vdots: "⋮", ddots: "⋱",
  prime: "′", angle: "∠", triangle: "△", therefore: "∴", because: "∵",
  langle: "⟨", rangle: "⟩", lfloor: "⌊", rfloor: "⌋", lceil: "⌈", rceil: "⌉",
  Vert: "‖", "|": "‖", "{": "{", "}": "}", "%": "%", "&": "&", "#": "#", _: "_",
  quad: "\u2001", qquad: "\u2001\u2001", ",": "\u2006", ";": "\u2005", ":": "\u2005", " ": "\u00a0",
};
const TEX_UNDER_OVER = new Set(["∑", "∏", "∐", "⋃", "⋂", "⋁", "⋀", "lim", "sup", "inf", "max", "min", "arg", "det"]);
const TEX_ACCENTS = {
  hat: "ˆ", widehat: "ˆ", bar: "¯", overline: "¯", vec: "→", tilde: "˜", widetilde: "˜", dot: "˙", ddot: "¨",
};
const TEX_TEXT_CMDS = new Set(["text", "textrm", "textbf", "textit", "mathrm", "operatorname", "mathsf", "texttt"]);
const TEX_FUNCS = new Set(["sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "log", "ln", "lg", "exp", "lim", "sup", "inf", "max", "min", "arg", "det", "gcd", "deg", "dim", "ker", "Pr"]);
const TEX_BB_MAP = { R: "ℝ", N: "ℕ", Z: "ℤ", Q: "ℚ", C: "ℂ", E: "𝔼", P: "ℙ", F: "𝔽", H: "ℍ", 1: "𝟙" };

function parseTexToMathML(src, display) {
  const s = String(src || "").trim();
  let pos = 0;
  const skipWs = () => { while (pos < s.length && /\s/.test(s[pos])) pos++; };
  const peek = () => s[pos] || "";

  function readBracedOrAtom() {
    skipWs();
    if (pos >= s.length) return "<mrow></mrow>";
    if (s[pos] === "{") {
      pos++;
      const inner = parseExpr("}");
      if (s[pos] === "}") pos++;
      return `<mrow>${inner}</mrow>`;
    }
    return parseAtom();
  }

  function readRawGroup() {
    skipWs();
    if (s[pos] !== "{") {
      const ch = s[pos] || "";
      if (ch) pos++;
      return ch;
    }
    pos++;
    let depth = 1, out = "";
    while (pos < s.length && depth > 0) {
      const ch = s[pos++];
      if (ch === "{") { depth++; out += ch; }
      else if (ch === "}") { depth--; if (depth > 0) out += ch; }
      else out += ch;
    }
    return out;
  }

  function readOptionalBracket() {
    skipWs();
    if (s[pos] !== "[") return "";
    pos++;
    let depth = 1, out = "";
    while (pos < s.length && depth > 0) {
      const ch = s[pos++];
      if (ch === "[") depth++;
      else if (ch === "]") { depth--; if (depth > 0) out += ch; }
      else out += ch;
    }
    return out;
  }

  function parseMatrixEnv(envName) {
    let raw = "";
    const endTag = `\\end{${envName}}`;
    const endIdx = s.indexOf(endTag, pos);
    if (endIdx < 0) {
      raw = s.slice(pos);
      pos = s.length;
    } else {
      raw = s.slice(pos, endIdx);
      pos = endIdx + endTag.length;
    }
    const rows = raw.trim().split(/\\\\/).map((row) =>
      row.split("&").map((cell) => `<mtd>${parseTexInner(cell, display)}</mtd>`).join("")
    );
    const table = `<mtable>${rows.map((r) => `<mtr>${r}</mtr>`).join("")}</mtable>`;
    const fences = {
      pmatrix: ["(", ")"], bmatrix: ["[", "]"], Bmatrix: ["{", "}"],
      vmatrix: ["|", "|"], Vmatrix: ["‖", "‖"], cases: ["{", ""],
    }[envName];
    if (!fences) return table;
    const l = fences[0] ? `<mo>${escapeHtml(fences[0])}</mo>` : "";
    const r = fences[1] ? `<mo>${escapeHtml(fences[1])}</mo>` : "";
    return `<mrow>${l}${table}${r}</mrow>`;
  }

  function parseAtom() {
    skipWs();
    if (pos >= s.length) return "";
    const ch = s[pos];
    if (ch === "{") {
      pos++;
      const inner = parseExpr("}");
      if (s[pos] === "}") pos++;
      return `<mrow>${inner}</mrow>`;
    }
    if (ch === "\\") {
      pos++;
      if (pos >= s.length) return "";
      const next = s[pos];
      if (!/[a-zA-Z]/.test(next)) {
        pos++;
        if (next === "\\") return "<mo>↵</mo>";
        return `<mo>${escapeHtml(TEX_SYMBOLS[next] || next)}</mo>`;
      }
      let cmd = "";
      while (pos < s.length && /[a-zA-Z]/.test(s[pos])) cmd += s[pos++];
      if (cmd === "left" || cmd === "right" || cmd === "big" || cmd === "Big" || cmd === "bigg") {
        skipWs();
        let delim = "";
        if (s[pos] === "\\") {
          pos++;
          let dc = "";
          if (pos < s.length && /[a-zA-Z]/.test(s[pos])) {
            while (pos < s.length && /[a-zA-Z]/.test(s[pos])) dc += s[pos++];
            delim = TEX_SYMBOLS[dc] || dc;
          } else if (pos < s.length) {
            const sym = s[pos++];
            delim = TEX_SYMBOLS[sym] || sym;
          }
        } else if (pos < s.length) {
          delim = s[pos++];
        }
        if (delim === ".") return "";
        return `<mo stretchy="true">${escapeHtml(delim)}</mo>`;
      }
      if (cmd === "begin") {
        const env = readRawGroup().trim();
        return parseMatrixEnv(env);
      }
      if (cmd === "frac" || cmd === "dfrac" || cmd === "tfrac") {
        const num = readBracedOrAtom();
        const den = readBracedOrAtom();
        return `<mfrac>${num}${den}</mfrac>`;
      }
      if (cmd === "binom" || cmd === "dbinom") {
        const top = readBracedOrAtom();
        const bot = readBracedOrAtom();
        return `<mrow><mo>(</mo><mfrac linethickness="0">${top}${bot}</mfrac><mo>)</mo></mrow>`;
      }
      if (cmd === "sqrt") {
        const deg = readOptionalBracket();
        const body = readBracedOrAtom();
        return deg ? `<mroot>${body}<mrow>${parseTexInner(deg, false)}</mrow></mroot>` : `<msqrt>${body}</msqrt>`;
      }
      if (TEX_ACCENTS[cmd]) {
        const base = readBracedOrAtom();
        return `<mover accent="true">${base}<mo>${escapeHtml(TEX_ACCENTS[cmd])}</mo></mover>`;
      }
      if (cmd === "underline") {
        const base = readBracedOrAtom();
        return `<munder>${base}<mo>_</mo></munder>`;
      }
      if (TEX_TEXT_CMDS.has(cmd)) {
        const raw = readRawGroup();
        return `<mtext>${escapeHtml(raw)}</mtext>`;
      }
      if (cmd === "mathbf" || cmd === "boldsymbol" || cmd === "bm") {
        return `<mrow mathvariant="bold">${readBracedOrAtom()}</mrow>`;
      }
      if (cmd === "mathbb") {
        const raw = readRawGroup();
        const mapped = [...raw].map((c) => TEX_BB_MAP[c] || c).join("");
        return `<mi mathvariant="double-struck">${escapeHtml(mapped)}</mi>`;
      }
      if (cmd === "mathcal" || cmd === "mathscr") {
        return `<mrow mathvariant="script">${readBracedOrAtom()}</mrow>`;
      }
      if (TEX_FUNCS.has(cmd)) {
        return `<mi data-tex-op="1">${escapeHtml(cmd)}</mi>`;
      }
      if (TEX_SYMBOLS[cmd]) {
        const sym = TEX_SYMBOLS[cmd];
        const tag = /[α-ωΑ-Ωϵεϑϖϱςϕφ]/.test(sym) ? "mi" : "mo";
        return `<${tag}>${escapeHtml(sym)}</${tag}>`;
      }
      return `<mi>${escapeHtml(cmd)}</mi>`;
    }
    if (/[0-9]/.test(ch)) {
      let num = "";
      while (pos < s.length && /[0-9.]/.test(s[pos])) num += s[pos++];
      return `<mn>${escapeHtml(num)}</mn>`;
    }
    if (/[a-zA-Z]/.test(ch)) {
      pos++;
      return `<mi>${escapeHtml(ch)}</mi>`;
    }
    pos++;
    return `<mo>${escapeHtml(ch)}</mo>`;
  }

  function parseScriptAtom() {
    let base = parseAtom();
    if (!base) return "";
    let sub = "", sup = "";
    for (;;) {
      skipWs();
      const ch = peek();
      if (ch === "_" && !sub) {
        pos++;
        sub = readBracedOrAtom();
      } else if (ch === "^" && !sup) {
        pos++;
        sup = readBracedOrAtom();
      } else {
        break;
      }
    }
    if (!sub && !sup) return base;
    const isBigOp = display && /<(?:mo|mi)[^>]*>([^<]+)<\/(?:mo|mi)>/.exec(base);
    const useUnderOver = isBigOp && TEX_UNDER_OVER.has(isBigOp[1]);
    if (sub && sup) {
      return useUnderOver ? `<munderover>${base}${sub}${sup}</munderover>` : `<msubsup>${base}${sub}${sup}</msubsup>`;
    }
    if (sub) {
      return useUnderOver ? `<munder>${base}${sub}</munder>` : `<msub>${base}${sub}</msub>`;
    }
    return useUnderOver ? `<mover>${base}${sup}</mover>` : `<msup>${base}${sup}</msup>`;
  }

  function parseExpr(stopChar) {
    let out = "";
    while (pos < s.length) {
      skipWs();
      if (pos >= s.length) break;
      if (stopChar && s[pos] === stopChar) break;
      if (s.startsWith("\\end{", pos)) break;
      const item = parseScriptAtom();
      if (!item) {
        if (pos < s.length && s[pos] === stopChar) break;
        pos++;
      } else {
        out += item;
      }
    }
    return out;
  }

  return parseExpr("");
}

function parseTexInner(raw, display) {
  return parseTexToMathML(raw, display);
}

function renderTexMath(rawEscaped, display) {
  const raw = unescapeMdEntities(rawEscaped).trim();
  if (!raw) return escapeHtml(rawEscaped);
  try {
    const inner = parseTexToMathML(raw, !!display);
    const mml = `<math xmlns="http://www.w3.org/1998/Math/MathML"${display ? ' display="block"' : ""}>${inner}</math>`;
    return display
      ? `<div class="katex math-block" title="${escapeHtml(raw)}">${mml}</div>`
      : `<span class="katex math-inline" title="${escapeHtml(raw)}">${mml}</span>`;
  } catch (e) {
    return `<code>${escapeHtml(raw)}</code>`;
  }
}

function _applyMdBlocks(rawEscapedText, allowQuotes) {
  let text = rawEscapedText;
  text = mdTables(text);
  if (allowQuotes) {
    text = text.replace(/(?:^&gt; ?[^\n]*\n?)+/gm, (run) => {
      const inner = run.split("\n")
        .filter((l) => l !== "")
        .map((l) => l.replace(/^&gt; ?/, ""))
        .join("\n");
      return "<blockquote>" + _applyMdBlocks(inner, false) + "</blockquote>\n";
    });
  }
  text = text.replace(/^###### (.*)$/gm, "<h6>$1</h6>")
             .replace(/^##### (.*)$/gm, "<h5>$1</h5>")
             .replace(/^#### (.*)$/gm, "<h4>$1</h4>")
             .replace(/^### (.*)$/gm, "<h3>$1</h3>")
             .replace(/^## (.*)$/gm, "<h2>$1</h2>")
             .replace(/^# (.*)$/gm, "<h1>$1</h1>");
  text = text.replace(/^ {0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*$/gm, "\n<hr>\n");
  text = mdLists(text);
  const parts = text.split(/\n{2,}/).map((p) => {
    const t = p.trim();
    if (!t) return "";
    return MD_BLOCK_RE.test(t) || /^\u0000CODE\d+\u0000$/.test(t)
      ? p
      : `<p>${p.replace(/\n/g, "<br>")}</p>`;
  });
  return parts.join("");
}

// 单条消息 markdown 全套渲染的长度上限：超过就降级为「先 escapeHtml 再换行」的纯文本渲染
const MD_PLAIN_LIMIT = 128 * 1024;

function renderMarkdown(src) {
  if ((src || "").length > MD_PLAIN_LIMIT) {
    return escapeHtml(src).replace(/\n/g, "<br>");
  }
  const codeBlocks = [];
  const inlineBlocks = [];
  let text = escapeHtml(src || "");
  // 围栏代码块（支持 c++ / c# / ts-node 等带符号语言名，带语言头与折叠能力）
  text = text.replace(/```([^\n`]*)\r?\n([\s\S]*?)```/g, (_, lang, code) => {
    const i = codeBlocks.push(mdBlockCodeHtml(lang, code)) - 1;
    return `\u0000CODE${i}\u0000`;
  });
  // 独立公式块（$$...$$ 与 \[...\]）：隔离保护避免内部符号被当作 Markdown
  text = text.replace(/(^|\n)\$\$([\s\S]{1,4000}?)\$\$(?=\n|$)/g, (_, pre, body) => {
    const i = codeBlocks.push(renderTexMath(body, true)) - 1;
    return `${pre}\u0000CODE${i}\u0000`;
  });
  text = text.replace(/\\\[([\s\S]{1,4000}?)\\\]/g, (_, body) => {
    const i = codeBlocks.push(renderTexMath(body, true)) - 1;
    return `\u0000CODE${i}\u0000`;
  });
  // 行内代码占位隔离：内部的 * / ** / ~~ / | / 链接文本不会再被后续规则误伤
  text = text.replace(/`([^`\n]+)`/g, (_, body) => {
    const i = inlineBlocks.push(`<code>${body}</code>`) - 1;
    return `\u0000INL${i}\u0000`;
  });
  // 行内公式占位隔离（$...$ 与 \(...\)），避开金额数字与空白
  text = text.replace(/(^|[^\\$\d])\$(?!\s)([^\n$]{1,400}?)(?<!\s)\$(?!\d)/g, (m, pre, body) => {
    if (/^\d[\d,.\s]*$/.test(body.trim())) return m;
    const i = inlineBlocks.push(renderTexMath(body, false)) - 1;
    return `${pre}\u0000INL${i}\u0000`;
  });
  text = text.replace(/\\\(([^\n]{1,400}?)\\\)/g, (_, body) => {
    const i = inlineBlocks.push(renderTexMath(body, false)) - 1;
    return `\u0000INL${i}\u0000`;
  });
  text = _applyMdBlocks(text, true);
  // 粗体 / 斜体 / 删除线 / 链接（单遍处理，放在块分割之后且占位符已保护内部代码/公式）
  text = text.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  text = text.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<i>$2</i>");
  text = text.replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
  // 外链安全与线性回溯护栏：先 escapeHtml，再预检 ](，并限制文本与 URL 长度
  if (text.includes("](")) {
    text = text.replace(
      /\[([^\]]{1,500})\]\((https?:[^)]{1,2000})\)/g,
      '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>',
    );
  }
  text = text.replace(/\u0000INL(\d+)\u0000/g, (_, i) => inlineBlocks[i] ?? "");
  text = text.replace(/\u0000CODE(\d+)\u0000/g, (_, i) => codeBlocks[i] ?? "");
  return text;
}
