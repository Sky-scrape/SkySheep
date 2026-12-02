"""前端缺陷修复与交互闭环的行为级 JS 回归测试（基于 Node VM，不依赖真实浏览器）。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import read_app_bundle

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "skysheep" / "server" / "static"


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    proc = subprocess.run(  # noqa: S603
        [node, "-"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert proc.returncode == 0, f"node failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_adversarial_role_picker_returns_selected_members():
    """advRolesPicked 返回计数，advMembersPayload 必须按 advRoleList 映射成员数组。"""
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    start = app_js.index("const advRoleList = () =>")
    end = app_js.index("\nupdateCoopHint();", start)
    snippet = app_js[start:end]

    script = f"""
const advRoles = {{ finder: "zhipu/glm-5.3", investigator: "", advisor: "openai/gpt-5" }};
{snippet}
const full = advMembersPayload();
const cnt = advRolesPicked();
advRoles.finder = "";
advRoles.advisor = "";
const empty = advMembersPayload();
const emptyCnt = advRolesPicked();
console.log(JSON.stringify({{ cnt, full, emptyCnt, empty }}));
"""
    res = _run_node(script)
    assert res["cnt"] == 2
    assert res["full"] == [
        {"provider": "zhipu", "model": "glm-5.3", "role": "finder"},
        {"provider": "openai", "model": "gpt-5", "role": "advisor"},
    ]
    assert res["emptyCnt"] == 0
    assert res.get("empty") is None


def test_setup_resizer_detaches_escape_listener_after_drag():
    """setupResizer 只在 pointerdown 期间挂 window Esc 监听，finish / cancelDrag 后卸载。"""
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    ime_i = app_js.index("function imeComposing(e)")
    ime_snippet = app_js[ime_i:app_js.index("\nfunction imeEnterBlocked", ime_i)]
    rs_i = app_js.index("function setupResizer(")
    rs_end = app_js.index("\nsetupResizer(document.getElementById(", rs_i)
    rs_snippet = app_js[rs_i:rs_end]

    script = f"""
const listeners = new Map();
const window = {{
  addEventListener(type, fn, cap) {{
    if (!listeners.has(type)) listeners.set(type, new Set());
    listeners.get(type).add(fn);
  }},
  removeEventListener(type, fn, cap) {{
    if (listeners.has(type)) listeners.get(type).delete(fn);
  }},
}};
const document = {{
  body: {{ classList: {{ add() {{}}, remove() {{}} }} }},
}};
let rAF = 0;
function requestAnimationFrame(cb) {{ cb(); return ++rAF; }}
function cancelAnimationFrame() {{}}
function clampUi(_k, v) {{ return v; }}
function setUiVar() {{}}
function saveUiPrefs() {{}}
{ime_snippet}
{rs_snippet}

const elListeners = {{}};
const el = {{
  classList: {{ add() {{}}, remove() {{}} }},
  setPointerCapture() {{}},
  addEventListener(type, fn) {{ elListeners[type] = fn; }},
}};
let cur = 300;
setupResizer(el, "sidebar_w", {{
  base: () => cur,
  value: (s, e) => s.base + (e.clientX - s.x),
}}, (v) => {{ if (v != null) cur = v; }});

const beforeCount = (listeners.get("keydown") || new Set()).size;
elListeners.pointerdown({{ button: 0, pointerId: 1, clientX: 100, clientY: 10, preventDefault() {{}} }});
const duringDragCount = (listeners.get("keydown") || new Set()).size;
elListeners.pointerup({{ pointerId: 1, clientX: 150, clientY: 10 }});
const afterUpCount = (listeners.get("keydown") || new Set()).size;

elListeners.pointerdown({{ button: 0, pointerId: 2, clientX: 150, clientY: 10, preventDefault() {{}} }});
const duringDrag2Count = (listeners.get("keydown") || new Set()).size;
for (const fn of [...(listeners.get("keydown") || [])]) {{
  fn({{ key: "Escape", isComposing: false, preventDefault() {{}}, stopPropagation() {{}} }});
}}
const afterEscCount = (listeners.get("keydown") || new Set()).size;
console.log(JSON.stringify({{
  beforeCount, duringDragCount, afterUpCount, duringDrag2Count, afterEscCount,
}}));
"""
    res = _run_node(script)
    assert res == {
        "beforeCount": 0,
        "duringDragCount": 1,
        "afterUpCount": 0,
        "duringDrag2Count": 1,
        "afterEscCount": 0,
    }


def test_confirm_modal_serializes_concurrent_calls():
    """两个并发 confirmModal 调用必须排队顺序打开，前者不丢、后者不覆盖 cancel 句柄。"""
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    i = app_js.index("let _confirmChain = Promise.resolve();")
    end = app_js.index("\nfunction confirmDiscard()", i)
    snippet = app_js[i:end]

    script = f"""
const shown = [];
let hidden = true;
let curOk = null;
const observers = [];
const modalEl = {{
  listeners: {{}},
  classList: {{
    contains: (c) => c === "hidden" ? hidden : false,
  }},
  addEventListener(t, fn) {{ this.listeners[t] = fn; }},
  removeEventListener(t, fn) {{ if (this.listeners[t] === fn) delete this.listeners[t]; }},
}};
const cancelBtn = {{ onclick: () => {{}}, focus() {{}} }};
const okBtn = {{ classList: {{ add() {{}}, remove() {{}} }} }};
const document = {{
  createElement: () => ({{ appendChild() {{}}, innerHTML: "" }}),
  getElementById: (id) => id === "modal" ? modalEl : (id === "modal-ok" ? okBtn : cancelBtn),
}};
class MutationObserver {{
  constructor(cb) {{ this.cb = cb; observers.push(this); }}
  observe() {{}}
  disconnect() {{ const idx = observers.indexOf(this); if (idx >= 0) observers.splice(idx, 1); }}
}}
function modalOpen() {{ return !hidden; }}
function showModal(title, _box, onOk) {{
  hidden = false;
  curOk = onOk;
  shown.push(title);
}}
function hideModal() {{
  hidden = true;
  for (const ob of [...observers]) ob.cb();
}}

{snippet}

(async () => {{
  const p1 = confirmModal("一", "正文1", "确认1");
  const p2 = confirmModal("二", "正文2", "确认2");
  await Promise.resolve();
  await Promise.resolve();
  const openedAfterStart = [...shown];
  curOk(); hideModal();
  const r1 = await p1;
  await Promise.resolve();
  await Promise.resolve();
  const openedAfterFirst = [...shown];
  cancelBtn.onclick();
  const r2 = await p2;
  console.log(JSON.stringify({{ openedAfterStart, openedAfterFirst, r1, r2 }}));
}})();
"""
    res = _run_node(script)
    assert res["openedAfterStart"] == ["一"]
    assert res["openedAfterFirst"] == ["一", "二"]
    assert res["r1"] is True
    assert res["r2"] is False


def test_app_mods_escapes_status_badge():
    """app-mods.js 展示执行记录状态徽章与时间必须经过 escapeHtml，防止 XSS。"""
    src = (STATIC / "app-mods.js").read_text(encoding="utf-8")
    i = src.index("async function showModDetail(")
    body = src[i:src.index("\nfunction renderOfficialMods(", i)]
    assert "${escapeHtml(pair[0])}" in body
    assert "${escapeHtml(pair[1])}" in body
    assert "${escapeHtml(when)}" in body


def test_factory_drawer_honors_initial_project_id_in_all_runs():
    """openAllRunsDrawer(initial) 应保留 initial.project_id 并同步到项目下拉筛选。"""
    source = "\n".join(
        (STATIC / n).read_text(encoding="utf-8")
        for n in (
            "app-factory.js",
            "app-factory-camera.js",
            "app-factory-scene.js",
            "app-factory-drawer.js",
            "app-factory-draw.js",
        )
    )
    script = f"""
const window = {{}};
const document = {{}};
const requests = [];
const selProj = {{ value: "0", onchange: null }};
const selStatus = {{ value: "", onchange: null }};
const drawer = {{
  classList: {{ contains: () => false, remove: () => {{}} }},
  querySelector: (s) => s === "#fx-runs-project" ? selProj
    : (s === "#fx-runs-status" ? selStatus
    : (s === "#fx-all-runs" ? {{ innerHTML: "", querySelectorAll: () => [] }}
    : (s === "#fx-runs-pager" ? {{ innerHTML: "", querySelectorAll: () => [] }} : null))),
  querySelectorAll: () => [],
  innerHTML: "",
}};
function escapeHtml(s) {{ return String(s); }}
function addNotice() {{}}
function request(m, p) {{ requests.push({{ m, p }}); return Promise.resolve({{ rows: [], total: 0 }}); }}
{source}
window.FX.dom.drawer = drawer;
window.FX.S.state = {{ projects: [{{ id: 7, name: "P7" }}] }};
window.FX.openAllRunsDrawer({{ project_id: 7, view: "done_today" }});
console.log(JSON.stringify({{
  filterPid: window.FX.S.runsFilter.project_id,
  selValue: selProj.value,
  req: requests[0],
}}));
"""
    res = _run_node(script)
    assert res["filterPid"] == 7
    assert res["selValue"] == "7"
    assert res["req"]["m"] == "factory.runs"
    assert res["req"]["p"]["project_id"] == 7


def test_ctrl_tab_and_ime_guards_wired():
    """验证 Ctrl+Tab 小写匹配与全部输入 keydown 的 IME 防护。"""
    bundle = read_app_bundle()
    assert 'k === "tab" && (e.ctrlKey || e.metaKey) && !pageViewOpen()' in bundle
    assert "function imeComposing(e)" in bundle
    for needle in (
        (
            'document.getElementById("find-input").addEventListener("keydown", (e) => {\n'
            '  if (imeComposing(e)) return;'
        ),
        (
            'document.getElementById("rule-check-text").addEventListener("keydown", (e) => {\n'
            '  if (imeComposing(e)) return;'
        ),
        'browserUrl.addEventListener("keydown", (e) => {\n  if (!imeComposing(e) && e.key === "Enter")',
        "let voiceStarting = false;",
    ):
        assert needle in bundle, needle
    assert "function _boardHasEditableFocus()" in (STATIC / "app-factory.js").read_text(encoding="utf-8")
