"""产品改进批的后端 / 首屏 / 文档库 / 工作台模式 / 发布产物回归测试。"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient
from test_server import make_client, recv_until

from skysheep.models.fake import FakeProvider
from skysheep.server import app as server_app
from skysheep.server.backend import BUILTIN_SNIPPETS

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "src" / "skysheep" / "server" / "static"


def _load_release_mod():
    tools = ROOT / "tools"
    spec = importlib.util.spec_from_file_location("release_tool_prod", tools / "release.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_workbench_mode_pref_and_ssr_first_paint(home):
    """workbench_mode 偏好持久化 + GET / 首帧属性注入与旧用户接力兼容。"""
    # 全新用户默认 compact，不写进 ui.json 时首帧也按 compact 渲染
    app = server_app.create_app(
        working_dir=home / "proj",
        provider_name="fake",
        provider_factory=lambda: FakeProvider([]),
    )
    with TestClient(app) as client:
        html = client.get("/").text
        assert 'data-workbench="compact"' in html

        with client.websocket_connect("/ws") as ws:
            ws.send_json({"id": "s1", "method": "ui.save", "params": {"prefs": {"workbench_mode": "full"}}})
            res = recv_until(ws, "s1")
            assert res["ok"] and res["result"]["prefs"]["workbench_mode"] == "full"

            ws.send_json({"id": "s2", "method": "ui.save", "params": {"prefs": {"workbench_mode": "bogus"}}})
            res2 = recv_until(ws, "s2")
            assert "workbench_mode" not in res2["result"]["prefs"]

        # 未显式设置 workbench_mode 但已使用过接力（right_tabs 含 relay）→ 兼容保持 full
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"id": "s3", "method": "ui.save", "params": {"prefs": {"right_tabs": ["relay"]}}})
            assert recv_until(ws, "s3")["ok"]

        html_legacy = client.get("/").text
        assert 'data-workbench="full"' in html_legacy


def test_docs_index_ws_flow_and_remote_guard(home, monkeypatch):
    """docs.* WS 接口：本机建库与按问检索全链路 + 越界拒绝 + 远端建库门禁拦截。"""
    proj = home / "proj"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "handbook.md").write_text(
        "# 报销制度\n\n差旅住宿每天标准上限 450 元，需附电子发票与审批单。\n",
        encoding="utf-8",
    )

    with make_client(home, []) as client, client.websocket_connect("/ws") as ws:
        ws.send_json({"id": "sum0", "method": "docs.index_summary", "params": {}})
        r0 = recv_until(ws, "sum0")
        assert r0["ok"] and r0["result"]["has_project"] is True and r0["result"]["docs"] == 0

        ws.send_json({"id": "bld", "method": "docs.build_index", "params": {"path": "."}})
        rb = recv_until(ws, "bld")
        assert rb["ok"] and rb["result"]["indexed"] == 1 and rb["result"]["chunks"] >= 1
        assert (proj / ".skysheep" / "doc-index.sqlite3").is_file()

        ws.send_json({"id": "sch", "method": "docs.search_index", "params": {"query": "差旅住宿"}})
        rs = recv_until(ws, "sch")
        assert rs["ok"] and rs["result"]["results"]
        assert rs["result"]["results"][0]["path"] == "handbook.md"

        ws.send_json({"id": "esc", "method": "docs.search_index", "params": {"query": "x", "path": "../etc"}})
        assert recv_until(ws, "esc")["ok"] is False

    # 远端客户端（local=False）不允许触发写盘建库 docs.build_index
    monkeypatch.setattr(server_app, "_client_is_local", lambda ws: False)
    remote_app = server_app.create_app(
        working_dir=proj,
        provider_name="fake",
        provider_factory=lambda: FakeProvider([]),
    )
    with TestClient(remote_app) as rclient, rclient.websocket_connect("/ws") as rws:
        rws.send_json({"id": "r-bld", "method": "docs.build_index", "params": {"path": "."}})
        rr = recv_until(rws, "r-bld")
        assert rr["ok"] is False


def test_builtin_snippets_cover_everyday_scenes():
    """内置快捷指令包含文件整理、文档汇总与文档库问答三个开箱即用场景且名称唯一。"""
    names = [s["name"] for s in BUILTIN_SNIPPETS]
    assert len(names) == len(set(names))
    for expected in ("整理文件夹（先出方案）", "批量汇总文件夹文档", "项目文档库带页码问答"):
        assert expected in names


def test_frontend_scripts_syntax_and_onboarding_vm():
    """新增与改动的前端脚本全过 node --check，且 Day-0 引导卡能按状态渲染与清除。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")

    for name in ("app-onboarding.js", "app-chat.js", "app.js", "app-schedule.js", "app-palette.js", "sw.js"):
        proc = subprocess.run(  # noqa: S603
            [node, "--check", str(STATIC_DIR / name)],
            capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        assert proc.returncode == 0, f"{name} 语法报错：\n{proc.stderr}"

    src = (STATIC_DIR / "app-onboarding.js").read_text(encoding="utf-8")
    vm_script = f"""
const window = {{}};
const escapeHtml = (s) => String(s || "").replace(/[&<>"]/g, (c) => (
  {{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]
));
let providerBroken = true;
let bootSnap = {{ project_id: null, working_dir: "", project: "（未选择项目）" }};
function makeLog() {{
  const kids = [];
  return {{
    _kids: kids,
    querySelector(sel) {{
      if (sel === ".chat-welcome") return kids.find((k) => k.className === "chat-welcome") || null;
      if (sel === ".msg") return kids.find((k) => k.className && k.className.includes("msg")) || null;
      return null;
    }},
    appendChild(el) {{ el._parent = this; kids.push(el); }},
  }};
}}
const document = {{
  createElement(tag) {{
    return {{
      tag, className: "", id: "", _html: "", _attrs: {{}},
      setAttribute(k, v) {{ this._attrs[k] = v; }},
      set innerHTML(v) {{ this._html = v; }},
      get innerHTML() {{ return this._html; }},
      querySelector() {{ return null; }},
      querySelectorAll() {{ return []; }},
      remove() {{
        if (!this._parent) return;
        const i = this._parent._kids.indexOf(this);
        if (i >= 0) this._parent._kids.splice(i, 1);
      }},
    }};
  }},
}};
{src}
const log1 = makeLog();
const tab1 = {{ logEl: log1, running: false }};
window.renderChatWelcome(tab1);
const unconfiguredHtml = log1._kids[0].innerHTML;
providerBroken = false;
bootSnap = {{ project_id: 1, working_dir: "D:\\\\docs", project: "合同" }};
window.renderChatWelcome(tab1);
const readyHtml = log1._kids[log1._kids.length - 1].innerHTML;
log1._kids.push({{ className: "msg user" }});
window.renderChatWelcome({{ logEl: log1, running: false }});
const afterMsgCount = log1._kids.filter((k) => k.className === "chat-welcome").length;
console.log(JSON.stringify({{ unconfiguredHtml, readyHtml, afterMsgCount }}));
"""
    proc = subprocess.run(  # noqa: S603
        [node, "-"],
        input=vm_script, capture_output=True, text=True, encoding="utf-8", timeout=20,
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    assert "接入一个模型" in out["unconfiguredHtml"] and "DeepSeek" in out["unconfiguredHtml"]
    assert "体检并归类当前文件夹" in out["readyHtml"]
    assert "批量汇总 PDF / 文档成表" in out["readyHtml"]
    assert "建项目文档库并按页码问答" in out["readyHtml"]
    assert out["afterMsgCount"] == 0


def test_release_portable_zip_and_scoop_manifest(monkeypatch, tmp_path):
    """release.py：--upload 禁跳过 portable；便携 zip + sha256 + Scoop 清单正确产出。"""
    release = _load_release_mod()
    with pytest.raises(SystemExit):
        release.parse_args(["--upload", "--skip-portable"])

    engine_dir = tmp_path / "engine"
    tools_dir = engine_dir / "tools"
    dist_dir = engine_dir / "dist" / "SkySheep"
    inst_dir = engine_dir / "installer"
    tools_dir.mkdir(parents=True)
    dist_dir.mkdir(parents=True)
    inst_dir.mkdir(parents=True)

    (engine_dir / "pyproject.toml").write_text('[project]\nversion = "2.7.4"\n', encoding="utf-8")
    (tools_dir / "installer.iss").write_text(
        '#define MyAppVersion "2.7.4"\n#define MyAppURL "https://github.com/Sky-scrape/SkySheep"\n',
        encoding="utf-8",
    )
    (dist_dir / "SkySheep.exe").write_bytes(b"MZfake-exe")
    (dist_dir / "readme.txt").write_text("hi", encoding="utf-8")
    setup_exe = inst_dir / "SkySheep-2.7.4-setup.exe"
    setup_exe.write_bytes(b"fake-setup-bytes")

    monkeypatch.setattr(release, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(release, "_ENGINE_DIR", engine_dir)
    monkeypatch.setattr(release, "_DIST_DIR", dist_dir)
    monkeypatch.setattr(release, "_DIST_EXE", dist_dir / "SkySheep.exe")
    monkeypatch.setattr(release, "_INSTALLER_DIR", inst_dir)

    release.step_sha256()
    release.step_portable_zip()
    release.step_portable_sha256()

    # 复制真实 make_scoop_manifest 到隔离 tools 目录旁测真实生成逻辑
    real_scoop = (ROOT / "tools" / "make_scoop_manifest.py").read_text(encoding="utf-8")
    fake_script = tools_dir / "make_scoop_manifest.py"
    fake_script.write_text(real_scoop, encoding="utf-8")
    monkeypatch.setattr(release, "__file__", str(tools_dir / "release.py"))
    release.step_scoop_manifest()

    zip_path = inst_dir / "SkySheep-2.7.4-win64-portable.zip"
    zip_sha = inst_dir / "SkySheep-2.7.4-win64-portable.zip.sha256"
    scoop_json = inst_dir / "skysheep.scoop.json"
    assert zip_path.is_file() and zip_sha.is_file() and scoop_json.is_file()

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
    assert "SkySheep-2.7.4-win64/SkySheep.exe" in names
    assert "SkySheep-2.7.4-win64/readme.txt" in names

    sha_parts = zip_sha.read_text(encoding="utf-8").split()
    assert sha_parts == [release._sha256(zip_path), zip_path.name]

    manifest = json.loads(scoop_json.read_text(encoding="utf-8"))
    assert manifest["version"] == "2.7.4"
    assert manifest["architecture"]["64bit"]["hash"] == f"sha256:{release._sha256(setup_exe)}"
