"""SkySheep 一键发版脚本——docs/发布清单.md §3/§4 的机械化。

用法（路径按本脚本自身定位、不依赖 cwd，仓库根或 engine/ 下均可直接跑）：

    python engine/tools/release.py                 # 本地全流程：依赖→打包→校验→冒烟→安装包→sha256
    python engine/tools/release.py --skip-pack     # 复用已有 dist，重做产物校验/冒烟/安装包
    python engine/tools/release.py --skip-quality  # CI 用：质量门已由 test job 覆盖，只跑产物链
    python engine/tools/release.py --upload        # 全部阶段通过后 gh release create 上传（默认绝不传）

阶段与发布清单条目的对应（每步开头都会打印）：

    1  完整版本一致性预检                      §1
    2  uv sync --locked                        §3-1
    3  lint / unit / e2e / eval 质量门          §2（--skip-quality 可跳过）
    4  CHANGELOG 覆盖预检（--strict，不可跳过）  §4
    5  SW_VERSION 提示级对账（只告警）           §4
    6  PyInstaller 打包（不经 uv run）          §3-2
    7  产物校验（exe 在位）                     §3-3
    8  signtool 签名打包产物（未配置证书自动跳过）§3-4
    9  冒烟（临时 SKYSHEEP_HOME 起 exe）        §3-3
   10  ISCC 编译安装包                          §3-4
   11  signtool 签名安装包（未配置证书自动跳过）  §3-4
   12  安装包 sha256 附件                       §4-5
   13  gh release create 上传                   §4-2/§4-3（仅 --upload）

代码签名（可选但强烈推荐）：配置 SKYSHEEP_SIGN_PFX（+ 可选 SKYSHEEP_SIGN_PFX_PASSWORD）
或 SKYSHEEP_SIGN_CERT_SHA1（按指纹取「当前用户\\个人」证书存储）即自动签名，
两者都配且 PFX 未配密码时优先 /sha1 路径（不给命令行传密码；PFX 路径的
/p <密码> 受 signtool 工具限制仍会进子进程命令行，同机进程经 WMI 可读，
本脚本的 stdout/stderr 只出打码形式，见 _printable_cmd），
signtool 用 SKYSHEEP_SIGNTOOL 指定或自动枚举 Windows Kits；时间戳默认
DigiCert（SKYSHEEP_SIGN_TIMESTAMP_URL 可换）。签名失败即中止发布；未配置时
打印跳过说明继续（发布保持未签名，SmartScreen 拦截见 docs/smartscreen-说明.md）。
签名必须带时间戳（/tr），否则证书过期后已发布安装包的签名会失效。

ISCC 位置：默认按发布清单 §3-4 的本机安装位找（``D:\\Inno Setup 7\\``），找不到再探
Program Files 下的 Inno Setup 6/7；``SKYSHEEP_ISCC`` 可直接指定 iscc.exe 路径
（CI 上 choco 装的 Inno Setup 走这条）。

安全取向：
- ``--upload`` 不给就绝不碰 gh；给了也在全部本地阶段通过后才执行，且
  ``gh release create`` 对已存在的 release 直接报错退出，不做任何覆盖重传
  （发布清单 §4「不 --clobber 重传」）。正文取 ``docs/release-notes/<版本>.md``，
  缺失即拒绝上传；打包不可逐字节复现，正文里预填的 sha256 会在上传前按本次
  实际产物改正并提示把修正提交上去。
- 冒烟细节：打包版是无窗口（console=False）程序，启动输出统一重定向到
  ``<SKYSHEEP_HOME>/logs/desktop.log``（desktop.py 的 _ensure_streams），
  端口从该日志的「服务已启动: http://127.0.0.1:<port>/」行解析；
  SKYSHEEP_HOME 指向一次性临时目录做隔离（不碰真实 ~/.skysheep），
  SKYSHEEP_INSTANCE=smoke 让单实例互斥体与 URL 协议注册都走独立身份，
  不与正在运行的真实实例抢锁。收割统一 ``taskkill /PID <pid> /T /F``。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# 脚本位于 <仓库根>/engine/tools/：parents[0]=tools、parents[1]=engine、parents[2]=仓库根
_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENGINE_DIR = _REPO_ROOT / "engine"
_DIST_DIR = _ENGINE_DIR / "dist" / "SkySheep"
_DIST_EXE = _DIST_DIR / "SkySheep.exe"
_INSTALLER_DIR = _ENGINE_DIR / "installer"
# ISCC 候选位：发布清单 §3-4 的本机安装位优先，其次 Program Files 下常见的
# Inno Setup 6/7（CI 上 choco 装的就是这些位）；SKYSHEEP_ISCC 覆盖（见 iscc_path）
_ISCC_CANDIDATES = (
    Path(r"D:\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
)

# 版本号正则与 tools/check_versions.py 保持同款，避免两处各认一套写法
_PYPROJECT_VERSION_RE = re.compile(r'(?m)^version\s*=\s*"([^"]+)"')
_ISS_VERSION_RE = re.compile(r'(?m)^#define MyAppVersion\s+"([^"]+)"')
# 上一发布 tag：只认 vX.Y.Z（与 check_changelog_coverage.py 同款）
_TAG_RE = re.compile(r"^v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")
# 冒烟：desktop.log 里的服务地址行「服务已启动: http://127.0.0.1:<port>/」
_URL_IN_LOG_RE = re.compile(r"http://127\.0\.0\.1:(\d+)/")

# 冷启动预算：新 exe 首跑常有 Defender 全量扫描，宁多勿少；超时即判失败
SMOKE_READY_TIMEOUT_S = 180.0
SMOKE_LOG_POLL_S = 0.5


# ---------- 基础工具 ----------


def _force_utf8_stdio() -> None:
    """标准流重配为 UTF-8（与 tools/check_versions.py 同款）：中文 Windows 控制台
    默认按 GBK 编码 stdout，输出里的非 GBK 字符会让脚本半路崩掉。

    stdout 再开行缓冲：本脚本输出与 uv/pyinstaller/ISCC 子进程的透传输出交错，
    不开行缓冲的话（stdout 接管道时是块缓冲）脚本自己的进度行会迟到、与子
    进程输出错序。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (OSError, ValueError, TypeError):
            pass


def _read_text(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"读不了 {label}（{path}）：{exc}") from exc


def pyproject_version() -> str:
    """从 engine/pyproject.toml 读版本号（安装包文件名的最终依据）。"""
    text = _read_text(_ENGINE_DIR / "pyproject.toml", "engine/pyproject.toml")
    m = _PYPROJECT_VERSION_RE.search(text)
    if not m:
        raise RuntimeError('engine/pyproject.toml 里解析不出 version = "x.y.z"')
    version = m.group(1)
    if not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", version):
        raise RuntimeError(f"版本号必须是三段式 semver（x.y.z）：{version}")
    return version


def _installer_exe(version: str) -> Path:
    return _INSTALLER_DIR / f"SkySheep-{version}-setup.exe"


def iscc_path() -> Path | None:
    """ISCC 可执行文件位置；找不到返回 None。

    ``SKYSHEEP_ISCC`` 优先：给了就原样返回（存不存在交给调用方判——写错的路径要原样
    报出来，而不是默默回退到另一个安装位、用别的编译器出一份包）。
    """
    override = os.environ.get("SKYSHEEP_ISCC")
    if override:
        return Path(override)
    for candidate in _ISCC_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def _child_env() -> dict[str, str]:
    """子进程环境：去掉本进程可能继承到的 PYTHONHOME / PYTHONPATH。

    本脚本只依赖标准库，用哪个 python 跑都行（含 LibreOffice 等自带解释器——
    它们往往把 PYTHONHOME/PYTHONPATH 设进自己的进程环境，实测 LibreOffice 的
    python.exe 就是这样）；可这两个变量一旦被 .venv 里的子工具继承，venv 的
    stdlib 定位就被带偏（实测：pyinstaller.exe 直接 SRE module mismatch）。
    uv / pyinstaller / ISCC / taskkill / gh 都不需要这两样，剥掉最稳。
    """
    env = dict(os.environ)
    for var in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(var, None)
    return env


def _printable_cmd(cmd: list[str]) -> str:
    """命令的展示形式：signtool 的 ``/p <密码>`` 一段打码成 ``/p ****``。

    只护本脚本自己的 stdout/stderr（含 _run 失败时的 RuntimeError 文案）；
    signtool 子进程的真实命令行仍带明文密码（同机进程经 WMI 可读），那是
    signtool 的工具限制、绕不开——正式发布建议走 SKYSHEEP_SIGN_CERT_SHA1
    （/sha1 路径不给命令行传任何密码，见 _sign_config）。
    """
    masked: list[str] = []
    hide_next = False
    for arg in cmd:
        if hide_next:
            masked.append("****")
            hide_next = False
            continue
        masked.append(arg)
        if arg.lower() == "/p":
            hide_next = True
    return " ".join(masked)


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    """跑子命令并原样透传输出（失败带退出码抛错）。

    打印与报错一律用 _printable_cmd 的打码形式：签名密码（signtool /p 的值）
    不落本脚本 stdout/stderr。密码仍会进 signtool 子进程自己的命令行，属
    工具限制（见 _printable_cmd），发布建议改走 /sha1 路径。
    """
    printable = _printable_cmd(cmd)
    print(f"  $ {printable}")
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=_child_env())  # noqa: S603
    if proc.returncode != 0:
        raise RuntimeError(f"命令退出码 {proc.returncode}：{printable}")


# ---------- 各阶段实现 ----------


def step_versions() -> None:
    """复用 CI 的完整版本一致性门禁，在任何构建操作前 fail closed。"""
    _run([sys.executable, str(_ENGINE_DIR / "tools" / "check_versions.py")], cwd=_REPO_ROOT)


def step_changelog_coverage() -> None:
    """清单 §4：CHANGELOG 覆盖预检（--strict），不可跳过。

    ``--skip-quality`` 会跳过整个质量门，不能把这条守卫塞进 step_quality；
    ack 清单在同目录 changelog_coverage_ack.txt：历史遗留、已由后续提交补记的
    提交登记在那里，报告标 [ack] 且不计入失败，新提交漏记仍会在此拦下。
    """
    _run(
        [
            sys.executable,
            str(_ENGINE_DIR / "tools" / "check_changelog_coverage.py"),
            "--strict",
        ],
        cwd=_REPO_ROOT,
    )


def step_quality() -> None:
    """本地发布同样执行 lint、单测（含覆盖率门槛）、真实 socket 与行为评测。

    与 CI 同一口径：单测带 --cov-fail-under=80.5，避免本地发布走一套更松的
    质量门；不依赖之前的 CI 结果。
    """
    python = _ENGINE_DIR / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        raise RuntimeError(f"找不到项目解释器：{python}")
    _run([str(python), "-m", "ruff", "check", "."], cwd=_ENGINE_DIR)
    _run([
        str(python), "-m", "pytest", "-q", "-m", "not e2e and not eval",
        "--cov=skysheep", "--cov-report=term-missing:skip-covered",
        "--cov-fail-under=80.5",
    ], cwd=_ENGINE_DIR)
    for marker in ("e2e", "eval"):
        _run([str(python), "-m", "pytest", "-q", "-m", marker], cwd=_ENGINE_DIR)


def step_sync() -> None:
    """清单 §3-1：uv sync --locked 对齐环境（pyproject 改了忘更 lock 在这里直接红）。"""
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("PATH 上找不到 uv（https://docs.astral.sh/uv/），无法同步依赖")
    _run([uv, "sync", "--locked"], cwd=_ENGINE_DIR)


def _previous_release_tag(exclude_version: str) -> str | None:
    """最近的发布 tag（排除与当前待发版本同名的 tag）；找不到返回 None。"""
    proc = subprocess.run(  # noqa: S603 - 参数固定，无 shell
        ["git", "tag", "--list", "v*", "--sort=-v:refname"],
        cwd=str(_REPO_ROOT),
        env=_child_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"跑 git 取上一发布 tag 失败（退出码 {proc.returncode}）：{proc.stderr.strip()}"
        )
    tags = [
        tag for tag in proc.stdout.split()
        if _TAG_RE.match(tag) and tag[1:] != exclude_version
    ]
    return tags[0] if tags else None


def step_sw_version_note() -> None:
    """清单 §4 的提示级对账：壳文件变了却没升 SW_VERSION 只告警，不拦发布。

    2026-11-18 复盘已否决「内容指纹自动校验」的硬门禁方案（每次前端改动都多
    一步机械更新，收益/摩擦比不划算），这里保持提示级：check_sw_version.py
    默认退出 0，只有 --strict 才在漏升时退出 1。
    """
    version = pyproject_version()
    base = _previous_release_tag(version)
    if base is None:
        print("  找不到上一发布 tag，跳过 SW_VERSION 对账")
        return
    _run(
        [
            sys.executable,
            str(_ENGINE_DIR / "tools" / "check_sw_version.py"),
            "--base",
            base,
        ],
        cwd=_REPO_ROOT,
    )


def step_pack() -> None:
    """清单 §3-2：直接用 .venv 里的 pyinstaller 打包（不经 uv run，见发布清单 §3-2）。"""
    pyi = _ENGINE_DIR / ".venv" / "Scripts" / "pyinstaller.exe"
    if not pyi.is_file():
        raise RuntimeError(
            f"找不到 {pyi}（先完成依赖同步；pyinstaller 已入册 dev 组，uv sync 即装）"
        )
    _run([str(pyi), "--noconfirm", "--clean", "SkySheep.spec"], cwd=_ENGINE_DIR)


def step_verify_artifacts() -> None:
    """清单 §3-3（产物部分）：exe 在。"""
    if not _DIST_EXE.is_file():
        raise RuntimeError(f"缺打包产物 {_DIST_EXE}")
    print("  exe 在位")


# ---------- 代码签名（可选：配置了证书环境变量才签，失败即中止） ----------


def _find_signtool() -> Path | None:
    """定位 signtool.exe：SKYSHEEP_SIGNTOOL 环境变量优先，否则枚举 Windows Kits
    取版本号最高、同版本 x64 优先的那份。找不到返回 None（调用方按未配置/报错分叉）。"""
    override = os.environ.get("SKYSHEEP_SIGNTOOL", "").strip()
    if override:
        p = Path(override)
        return p if p.is_file() else None
    candidates: list[Path] = []
    for root in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if not root:
            continue
        kits = Path(root) / "Windows Kits" / "10" / "bin"
        if kits.is_dir():
            candidates.extend(kits.glob("*/*/signtool.exe"))

    def rank(p: Path) -> tuple:
        ver = next((s for s in p.parts if re.fullmatch(r"\d+(\.\d+)+", s)), "")
        nums = tuple(int(x) for x in ver.split(".")) if ver else ()
        return (nums, 1 if p.parent.name.lower() == "x64" else 0)

    return max(candidates, key=rank) if candidates else None


def _sign_config() -> tuple[Path, list[str]] | None:
    """读签名环境变量，返回 (signtool 路径, sign 参数)；未配置证书返回 None。

    两条路径：SKYSHEEP_SIGN_CERT_SHA1（按指纹取「当前用户\\个人」证书存储）
    与 PFX（SKYSHEEP_SIGN_PFX + 可选 SKYSHEEP_SIGN_PFX_PASSWORD）。/sha1 不给
    signtool 命令行传任何密码，能走就走：只配了 PFX、或 PFX 明确配了密码
    （要按密码打开那个文件）时才落 /f <pfx>；PFX 路径的 /p <密码> 受 signtool
    工具限制仍会进子进程命令行（同机进程经 WMI 可读），发布更建议配 sha1。
    配置了证书却找不到 signtool 直接报错——发布者明确表达了签名意图，静默
    跳过会让未签名包带「已按流程发布」的错觉出门。
    """
    pfx = os.environ.get("SKYSHEEP_SIGN_PFX", "").strip()
    sha1 = os.environ.get("SKYSHEEP_SIGN_CERT_SHA1", "").strip()
    pw = os.environ.get("SKYSHEEP_SIGN_PFX_PASSWORD", "")
    if not pfx and not sha1:
        return None
    ts = os.environ.get("SKYSHEEP_SIGN_TIMESTAMP_URL", "").strip() or \
        "http://timestamp.digicert.com"
    # /fd /td 都用 SHA256（兼容模式才是 SHA1，会被新版 Windows 拒绝）；/tr 时间戳
    # 让签名在证书过期后仍可验证——没时间戳的签名到期即死，对分发出去的旧包无解
    args = ["/fd", "SHA256", "/td", "SHA256", "/tr", ts]
    # 两条都能签时优先 /sha1：命令行不带任何密码。只有「只配了 PFX」或
    # 「PFX 配了密码」才走 /f <pfx>；PFX 未配密码且 sha1 也在时选 sha1
    if sha1 and not (pfx and pw):
        args += ["/sha1", sha1]
    else:
        args += ["/f", str(Path(pfx).resolve())]
        if pw:
            args += ["/p", pw]
    tool = _find_signtool()
    if tool is None:
        raise RuntimeError(
            "已配置签名证书但找不到 signtool.exe：装 Windows SDK，"
            "或用 SKYSHEEP_SIGNTOOL 指到可执行文件"
        )
    return tool, args


def _sign_file(target: Path, tool: Path, args: list[str]) -> None:
    """对 exe 做 Authenticode 签名并回验；任一步失败即中止发布。

    重签会替换旧签名（signtool 语义），换证书重发不需要先解除签名。签完
    用 verify /pa 回验：这步的产出必须是「可验证的签名」，不是「退出码 0」。
    """
    print(f"  目标：{target.name}")
    _run([str(tool), "sign", *args, str(target)])
    _run([str(tool), "verify", "/pa", str(target)])
    print(f"  签名与回验通过：{target.name}")


def step_sign_app() -> None:
    """签名 PyInstaller 产物（可选）：先签内层 exe，安装器才会带着有效签名。"""
    if not _DIST_EXE.is_file():
        raise RuntimeError(f"缺打包产物 {_DIST_EXE}")
    cfg = _sign_config()
    if cfg is None:
        print("  未配置代码签名（SKYSHEEP_SIGN_PFX / SKYSHEEP_SIGN_CERT_SHA1），跳过——"
              "安装包保持未签名，首装会遇到 SmartScreen 拦截（docs/smartscreen-说明.md）")
        return
    _sign_file(_DIST_EXE, *cfg)


def _read_log(log_path: Path) -> str:
    try:
        return log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _log_tail(log_path: Path, lines: int = 40) -> str:
    tail = "\n".join(_read_log(log_path).splitlines()[-lines:])
    return tail or "（日志还不存在或为空）"


def _wait_ready(proc: subprocess.Popen[bytes], log_path: Path) -> int:
    """轮询 desktop.log 直到出现服务地址行，返回端口；进程早退/超时即失败。"""
    deadline = time.monotonic() + SMOKE_READY_TIMEOUT_S
    while time.monotonic() < deadline:
        code = proc.poll()
        if code is not None:
            raise RuntimeError(
                f"SkySheep.exe 提前退出（退出码 {code}）；日志尾部：\n{_log_tail(log_path)}"
            )
        m = _URL_IN_LOG_RE.search(_read_log(log_path))
        if m:
            return int(m.group(1))
        time.sleep(SMOKE_LOG_POLL_S)
    raise RuntimeError(
        f"等待服务就绪超时（{SMOKE_READY_TIMEOUT_S:.0f}s）；日志尾部：\n{_log_tail(log_path)}"
    )


def _http_get_status(url: str) -> int:
    """GET 一发取状态码；禁用环境代理（回环地址不该被代理截走）。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=15) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:  # 非 2xx 也要把状态码带回给上层判断
        return int(exc.code)
    except OSError as exc:
        raise RuntimeError(f"GET {url} 失败：{exc}") from exc


def _kill_tree(proc: subprocess.Popen[bytes]) -> None:
    """taskkill /T 收割进程树（含 WebView2 子进程）；杀不掉只告警不掩盖原始错误。

    输出按字节捕获后丢弃：taskkill 打的是控制台 GBK 文本，按默认文本模式解码
    会在读管道线程里抛 UnicodeDecodeError（本地实测），字节模式无此问题。"""
    if proc.poll() is not None:
        return
    subprocess.run(  # noqa: S603
        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
        capture_output=True,
        check=False,
    )
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        print(
            f"  警告：taskkill /T /F 后 pid {proc.pid} 仍未退出，请到任务管理器确认",
            file=sys.stderr,
        )


def _rmtree_later(home: Path) -> None:
    """冒烟临时目录尽力清理：进程刚死文件可能还被占用，重试几次，删不掉留提示。"""
    for _ in range(3):
        if not home.exists():
            return
        shutil.rmtree(home, ignore_errors=True)
        if not home.exists():
            return
        time.sleep(1.0)
    print(f"  提示：冒烟临时目录未能完全删除（个别文件仍被占用，可手动删）：{home}", file=sys.stderr)


def step_smoke() -> None:
    """清单 §3-3（冒烟条）：临时 SKYSHEEP_HOME 起打包产物，GET / 应 200。"""
    home = Path(tempfile.mkdtemp(prefix="skysheep-release-smoke-"))
    env = _child_env()
    env["SKYSHEEP_HOME"] = str(home)  # 数据目录隔离，绝不指向真实 ~/.skysheep
    env["SKYSHEEP_INSTANCE"] = "smoke"  # 单实例互斥体/URL 协议走独立身份，不碰真实实例
    log_path = home / "logs" / "desktop.log"
    print(f"  SKYSHEEP_HOME={home}")
    print("  （无窗口版启动输出落在上述目录的 logs/desktop.log，等待服务就绪…）")
    proc = subprocess.Popen([str(_DIST_EXE)], cwd=str(_DIST_DIR), env=env)  # noqa: S603
    try:
        port = _wait_ready(proc, log_path)
        url = f"http://127.0.0.1:{port}/"
        status = _http_get_status(url)
        if status != 200:
            raise RuntimeError(f"GET {url} 返回 {status}，预期 200")
        print(f"  GET {url} → 200")
    finally:
        _kill_tree(proc)
        _rmtree_later(home)


def step_installer() -> None:
    """清单 §3-4：ISCC 编译安装包；开打前先校验 MyAppVersion 与 pyproject 一致（§1）。"""
    version = pyproject_version()
    iss_path = _ENGINE_DIR / "tools" / "installer.iss"
    m = _ISS_VERSION_RE.search(_read_text(iss_path, "engine/tools/installer.iss"))
    if not m:
        raise RuntimeError("engine/tools/installer.iss 里解析不出 #define MyAppVersion")
    if m.group(1) != version:
        raise RuntimeError(
            f"版本号漂移（发布清单 §1）：installer.iss 的 MyAppVersion={m.group(1)}，"
            f"pyproject 的 version={version}。先对齐版本号再打包，否则安装包文件名就是错的"
        )
    iscc = iscc_path()
    if iscc is None or not iscc.is_file():
        # 候选位文案先落在普通字符串里：3.11 的 f-string 表达式内不允许反斜杠
        fallback = r"候选位都没有（D:\Inno Setup 7\、Program Files 下的 Inno Setup 6/7）"
        where = iscc if iscc is not None else fallback
        raise RuntimeError(
            f"找不到 ISCC：{where}"
            "；装了 Inno Setup？可用 SKYSHEEP_ISCC 指定 iscc.exe 路径，--skip-installer 可跳过安装包两步"
        )
    _run([str(iscc), "tools/installer.iss"], cwd=_ENGINE_DIR)
    exe = _installer_exe(version)
    if not exe.is_file():
        raise RuntimeError(f"ISCC 已跑完但缺产物 {exe}")
    print(f"  产物：{exe}")


def step_sign_installer() -> None:
    """签名安装包（可选）：SmartScreen 信任与应用内更新提示的最后一块。"""
    exe = _installer_exe(pyproject_version())
    if not exe.is_file():
        raise RuntimeError(f"缺安装包 {exe}（先完成 ISCC 阶段）")
    cfg = _sign_config()
    if cfg is None:
        print("  未配置代码签名，跳过安装包签名")
        return
    _sign_file(exe, *cfg)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_sha256_file(target: Path) -> tuple[str, Path]:
    """为发布资产写出同目录 .sha256 校验文件（格式：`<64hex>  <文件名>`）。"""
    digest = _sha256(target)
    sha_path = target.with_name(target.name + ".sha256")
    sha_path.write_text(f"{digest}  {target.name}\n", encoding="utf-8", newline="\n")
    return digest, sha_path


def _portable_zip(version: str) -> Path:
    return _INSTALLER_DIR / f"SkySheep-{version}-win64-portable.zip"


def _scoop_manifest_path() -> Path:
    return _INSTALLER_DIR / "skysheep.scoop.json"


def step_portable_zip() -> None:
    """将 PyInstaller 冻结目录打成免安装便携版 .zip（内层单文件夹便于直接解压使用）。"""
    version = pyproject_version()
    if not _DIST_EXE.is_file():
        raise RuntimeError(f"缺打包产物 {_DIST_EXE}（先完成 PyInstaller 打包与签名）")
    _INSTALLER_DIR.mkdir(parents=True, exist_ok=True)
    out = _portable_zip(version)
    prefix = f"SkySheep-{version}-win64"
    fd, tmp_name = tempfile.mkstemp(prefix=".portable-", suffix=".zip", dir=str(_INSTALLER_DIR))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        files = sorted(p for p in _DIST_DIR.rglob("*") if p.is_file())
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for item in files:
                rel = item.relative_to(_DIST_DIR).as_posix()
                zf.write(item, f"{prefix}/{rel}")
        tmp_path.replace(out)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    print(f"  产物：{out}（{len(files)} 个文件）")


def step_portable_sha256() -> None:
    """为便携版 .zip 生成同名 .sha256 校验附件。"""
    version = pyproject_version()
    zip_path = _portable_zip(version)
    if not zip_path.is_file():
        raise RuntimeError(f"缺便携包 {zip_path}（先完成便携版 .zip 打包阶段）")
    digest, sha_path = _write_sha256_file(zip_path)
    print(f"  {sha_path.name}")
    print(f"  sha256 = {digest}")


def step_sha256() -> None:
    """清单 §4-5：生成 <安装包名>.sha256（应用内更新链路按它校验）。"""
    version = pyproject_version()
    exe = _installer_exe(version)
    if not exe.is_file():
        found = sorted(p.name for p in _INSTALLER_DIR.glob("SkySheep-*-setup.exe"))
        raise RuntimeError(
            f"缺安装包 {exe}（installer/ 现有：{', '.join(found) or '无'}）"
            "——多半是版本号不一致，见上方 ISCC 阶段的校验"
        )
    digest, sha_path = _write_sha256_file(exe)
    print(f"  {sha_path.name}")
    print(f"  sha256 = {digest}")


def step_scoop_manifest() -> None:
    """联动 make_scoop_manifest 生成当版 Scoop bucket 清单 JSON。"""
    scoop_script = Path(__file__).with_name("make_scoop_manifest.py")
    spec = importlib.util.spec_from_file_location("skysheep_make_scoop", scoop_script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 {scoop_script}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    version = pyproject_version()
    text = mod.build_manifest(version, mod.read_repo_slug(), mod.read_sha256(version))
    out = _scoop_manifest_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"  已写出 {out}")


_RELEASE_NOTES_DIR = _REPO_ROOT / "docs" / "release-notes"
# 正文里的 sha256：与 tools/check_release_notes.py 同款匹配（64 位十六进制）
_NOTES_SHA_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])")


def release_notes_path(version: str, explicit: str | None = None) -> Path | None:
    """本版 Release 正文：显式路径优先，否则找 docs/release-notes/<版本>.md。

    显式路径不存在直接报错（拼错了要立刻知道）；缺省路径不存在返回 None，
    由调用方决定是拒绝上传还是退回占位正文。
    """
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            path = (_REPO_ROOT / path).resolve()
        if not path.is_file():
            raise RuntimeError(f"--notes-file 指定的文件不存在：{path}")
        return path
    candidate = _RELEASE_NOTES_DIR / f"{version}.md"
    return candidate if candidate.is_file() else None


def _sync_notes_sha(notes: Path, expected: str) -> bool:
    """把正文里过期的 sha256 改成本次产物的实际值；改过返回 True。

    打包与 Inno 编译不可逐字节复现：写正文时预填的哈希来自上一次构建，
    重新构建后必然对不上。上传前以实际产物为准改正并提示提交，避免线上
    正文写着一份校验不过的哈希。
    """
    try:
        text = notes.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"读不了 Release 正文（{notes}）：{exc}") from exc
    stale = {h.lower() for h in _NOTES_SHA_RE.findall(text)} - {expected}
    if not stale:
        return False
    fixed = _NOTES_SHA_RE.sub(expected, text)
    try:
        # newline="" 保留原行尾：正文是 LF，默认写回会把整份文件改成 CRLF
        with notes.open("w", encoding="utf-8", newline="") as fh:
            fh.write(fixed)
    except OSError as exc:
        raise RuntimeError(f"写不回 Release 正文（{notes}）：{exc}") from exc
    print(f"  正文里的 sha256 与本次产物不一致（旧值 {', '.join(sorted(stale))}）")
    print(f"  已按实际产物改为 {expected}；发布后请把 {notes.name} 的这次修正提交上去")
    return True


def step_upload(
    allow: bool,
    notes_file: str | None = None,
    allow_placeholder: bool = False,
) -> None:
    """清单 §4-2/§4-3：gh release create 上传安装包 + sha256。默认（不给 --upload）绝不执行。"""
    version = pyproject_version()
    if not allow:
        print("  （未指定 --upload：不上传——本脚本默认绝不执行对外发布动作）")
        return
    exe = _installer_exe(version)
    sha = exe.with_name(exe.name + ".sha256")
    missing = [str(p) for p in (exe, sha) if not p.is_file()]
    if missing:
        raise RuntimeError("缺上传资产：" + ", ".join(missing))
    tool = _find_signtool()
    if tool is not None:
        proc = subprocess.run([str(tool), "verify", "/pa", str(exe)],
                              capture_output=True, check=False)  # noqa: S603
        if proc.returncode != 0:
            print("  警告：安装包未签名（signtool verify 未通过）——未签名包会触发 "
                  "SmartScreen 拦截；本机没有签名证书时这是已知取舍，确认是有意发布再继续")
    expected = _sha256(exe)
    recorded = _read_text(sha, "安装包 SHA256 附件").split()
    if recorded != [expected, exe.name]:
        raise RuntimeError("安装包与 SHA256 附件不匹配，拒绝上传")
    zip_path = _portable_zip(version)
    zip_sha = zip_path.with_name(zip_path.name + ".sha256")
    extra_assets: list[Path] = []
    if zip_path.is_file() or zip_sha.is_file():
        if not zip_path.is_file() or not zip_sha.is_file():
            raise RuntimeError(f"便携包与校验附件不成对：{zip_path.name} / {zip_sha.name}")
        if _read_text(zip_sha, "便携包 SHA256 附件").split() != [_sha256(zip_path), zip_path.name]:
            raise RuntimeError("便携包与 SHA256 附件不匹配，拒绝上传")
        extra_assets = [zip_path, zip_sha]
    else:
        raise RuntimeError(f"缺上传资产：{zip_path}（与 {zip_sha}）")
    git = shutil.which("git")
    if not git:
        raise RuntimeError("PATH 上找不到 git，无法校验发布提交")
    def git_output(*args: str) -> str:
        proc = subprocess.run(
            [git, *args], cwd=str(_REPO_ROOT), env=_child_env(),
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if proc.returncode:
            raise RuntimeError(f"发布 Git 预检失败（{' '.join(args)}）：{proc.stderr.strip()}")
        return proc.stdout.strip()

    if git_output("status", "--porcelain", "--untracked-files=normal"):
        raise RuntimeError("工作树有未提交修改，拒绝上传；先审阅并提交发布代码")
    head = git_output("rev-parse", "HEAD")
    tagged = git_output("rev-parse", "--verify", f"refs/tags/v{version}^{{commit}}")
    if tagged != head:
        raise RuntimeError(f"v{version} 标签未指向 HEAD，拒绝上传")
    gh = shutil.which("gh")
    if not gh:
        raise RuntimeError("PATH 上找不到 gh（GitHub CLI）；不装也能完成其余全部本地阶段")
    notes = release_notes_path(version, notes_file)
    if notes is None:
        if not allow_placeholder:
            raise RuntimeError(
                f"找不到 Release 正文 docs/release-notes/{version}.md。"
                "先按 TEMPLATE-feature.md / TEMPLATE-fix.md 写一份再发（发布清单 §4）；"
                "确需临时发布可加 --allow-placeholder-notes。"
            )
        print("  警告：没有 Release 正文，退回占位正文（--allow-placeholder-notes）")
    else:
        _sync_notes_sha(notes, expected)
        print(f"  Release 正文：{notes}")
        _run(
            [
                sys.executable,
                str(_ENGINE_DIR / "tools" / "check_release_notes.py"),
                str(notes),
                "--version",
                version,
            ],
            cwd=_REPO_ROOT,
        )

    assets = [exe, sha, *extra_assets]
    print(f"  !! --upload 已指定：即将 gh release create v{version} 上传 {len(assets)} 个资产（发布清单 §4）")
    print("  !! 提醒：确认版本号四处一致已过、非同日重发；资产已存在时 gh 会报错，本脚本不做 --clobber 覆盖")
    cmd = [
        gh,
        "release",
        "create",
        f"v{version}",
        *(str(p) for p in assets),
        "--verify-tag",
        "--title",
        f"SkySheep v{version}",
    ]
    if notes is not None:
        cmd += ["--notes-file", str(notes)]
    else:
        cmd += [
            "--notes",
            f"SkySheep v{version}，变更内容见仓库 CHANGELOG.md 对应条目。"
            "（发布清单 §4：Release 正文请把 CHANGELOG 条目的手动换行并回长句后编辑，"
            "并在末尾贴一份可读 sha256 哈希。）",
        ]
    _run(cmd, cwd=_REPO_ROOT)


# ---------- 阶段表与主流程 ----------


@dataclass(frozen=True)
class Step:
    ref: str  # 对应发布清单条目编号（每步开头打印）
    title: str
    fn: Callable[[], None]
    skip_flag: str | None = None  # 对应 args 属性名；None = 没有跳过开关


def build_steps(args: argparse.Namespace) -> list[Step]:
    return [
        Step("§1", "完整版本一致性预检", step_versions),
        Step("§3-1", "依赖同步 uv sync --locked", step_sync),
        Step("§2", "发布质量门（lint / unit / e2e / eval）", step_quality, "skip_quality"),
        # CHANGELOG 覆盖预检不可跳过：--skip-quality 只豁免质量门，不豁免发布预检
        Step("§4", "CHANGELOG 覆盖预检（--strict，不可跳过）", step_changelog_coverage),
        Step("§4", "SW_VERSION 提示级对账（壳文件变了版本没变只告警）", step_sw_version_note),
        Step("§3-2", "PyInstaller 打包（不经 uv run）", step_pack, "skip_pack"),
        Step("§3-3", "产物校验（exe 在位）", step_verify_artifacts),
        Step("§3-4", "signtool 签名打包产物（未配置证书自动跳过）", step_sign_app),
        Step("§3-3", "冒烟（临时 SKYSHEEP_HOME 起 exe，GET / 应 200）", step_smoke, "skip_smoke"),
        Step("§3-5", "便携版 .zip 打包", step_portable_zip, "skip_portable"),
        Step("§4-5", "便携版 .zip sha256 附件", step_portable_sha256, "skip_portable"),
        Step("§3-4", "ISCC 编译安装包", step_installer, "skip_installer"),
        Step("§3-4", "signtool 签名安装包（未配置证书自动跳过）", step_sign_installer, "skip_installer"),
        Step("§4-5", "安装包 sha256 附件", step_sha256, "skip_installer"),
        Step("§3-6", "Scoop manifest 清单生成", step_scoop_manifest, "skip_installer"),
        Step(
            "§4-2/§4-3",
            "gh release create 上传（仅 --upload）",
            lambda: step_upload(args.upload, args.notes_file, args.allow_placeholder_notes),
        ),
    ]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="release.py",
        description=(
            "SkySheep 一键发版脚本：发布清单 §3/§4 的机械化"
            "（依赖同步→打包→产物校验→签名→冒烟→ISCC 安装包→签名→sha256）"
        ),
        epilog=(
            "默认绝不执行任何对外发布动作；只有显式 --upload 才会在全部阶段通过后\n"
            "调用 gh release create v<版本> 上传安装包与 .sha256（发布清单 §4-2/§4-3）。\n"
            "Release 正文缺省读 docs/release-notes/<版本>.md，上传前先跑\n"
            "check_release_notes.py；找不到正文会拒绝上传（--allow-placeholder-notes 例外）。\n"
            "代码签名：配置 SKYSHEEP_SIGN_PFX（+可选 SKYSHEEP_SIGN_PFX_PASSWORD）或\n"
            "SKYSHEEP_SIGN_CERT_SHA1 即自动签名，未配置则自动跳过并提示；两者都配且\n"
            "PFX 未配密码时优先 /sha1（证书存储路径、命令行不传密码，发布更建议用它）。\n"
            "阶段对应清单条目：1=§1 2=§3-1 3=§2 4=§4（CHANGELOG 预检）5=§4（SW_VERSION 提示）"
            "6=§3-2 7=§3-3 8=签名 9=§3-3 10=§3-4 11=签名 12=§4-5 13=上传（仅 --upload）。\n"
            "失败即非零退出，并打印已到达的步骤。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--skip-pack",
        action="store_true",
        help="跳过 PyInstaller 打包（§3-2）；产物校验与冒烟仍会执行，可复用已有 dist",
    )
    parser.add_argument(
        "--skip-smoke",
        action="store_true",
        help="跳过打包产物冒烟（§3-3 的冒烟条；会短暂弹出应用窗口并自动收割）",
    )
    parser.add_argument(
        "--skip-quality",
        action="store_true",
        help="跳过发布质量门（§2 lint/unit/e2e/eval）；CI 里该门由 test job 覆盖，不必重跑一遍",
    )
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="跳过 ISCC 安装包、sha256 附件与 Scoop manifest 生成（§3-4/§4-5）",
    )
    parser.add_argument(
        "--skip-portable",
        action="store_true",
        help="跳过便携版 .zip 打包与 .sha256 附件两步",
    )
    parser.add_argument(
        "--upload",
        action="store_true",
        help="全部阶段通过后 gh release create 上传安装包、便携版 zip 与 .sha256（§4）；不给则绝不发布",
    )
    parser.add_argument(
        "--notes-file",
        help="Release 正文 Markdown；缺省自动找 docs/release-notes/<版本>.md",
    )
    parser.add_argument(
        "--allow-placeholder-notes",
        action="store_true",
        help="找不到 Release 正文时仍用占位正文上传（不推荐，会跳过正文自检）",
    )
    args = parser.parse_args(argv)
    if args.upload and (
        args.skip_quality or args.skip_pack or args.skip_smoke or args.skip_installer or args.skip_portable
    ):
        parser.error("--upload 不允许与任何 --skip-* 同用，发布资产必须经过本次完整构建与验证")
    return args


def main(argv: list[str] | None = None) -> int:
    _force_utf8_stdio()
    args = parse_args(argv)
    version = pyproject_version()
    print(f"SkySheep 发版脚本 · 版本 {version} · 仓库根 {_REPO_ROOT}")
    if args.upload:
        print("已指定 --upload：全部阶段通过后将执行 gh release create（发布清单 §4）。")
    else:
        print("未指定 --upload：本次只做本地构建与校验，绝不执行上传/发布动作。")

    steps = build_steps(args)
    done: list[str] = []
    for i, step in enumerate(steps, 1):
        head = f"[{i}/{len(steps)}] [清单{step.ref}] {step.title}"
        if step.skip_flag and getattr(args, step.skip_flag, False):
            print(f"{head} —— 跳过（--{step.skip_flag.replace('_', '-')}）")
            continue
        print(head)
        t0 = time.monotonic()
        try:
            step.fn()
        except Exception as exc:  # noqa: BLE001 —— 统一失败出口：非零退出并打印已到达的步骤
            print(f"\n失败于 {head}：{exc}", file=sys.stderr)
            print(f"\n已完成的步骤：{'、'.join(done) if done else '（无）'}", file=sys.stderr)
            print(f"已到达的步骤：[{i}/{len(steps)}] {step.title}（未通过）", file=sys.stderr)
            return 1
        done.append(f"[{i}] {step.title}")
        print(f"  OK（{time.monotonic() - t0:.1f}s）")

    skipped = [
        f"[{i}] {s.title}"
        for i, s in enumerate(steps, 1)
        if s.skip_flag and getattr(args, s.skip_flag, False)
    ]
    print(f"\n全部 {len(done)} 个已启用阶段通过。跳过：{'、'.join(skipped) if skipped else '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
