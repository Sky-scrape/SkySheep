"""产品改进批的后端 / 文档库 / 发布产物回归测试。"""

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


def test_frontend_scripts_syntax():
    """新增与改动的前端脚本全过 node --check。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")

    for name in ("app-docindex.js", "app-chat.js", "app.js", "app-schedule.js", "app-palette.js", "sw.js"):
        proc = subprocess.run(  # noqa: S603
            [node, "--check", str(STATIC_DIR / name)],
            capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        assert proc.returncode == 0, f"{name} 语法报错：\n{proc.stderr}"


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
