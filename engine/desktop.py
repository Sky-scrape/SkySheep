"""SkySheep 桌面启动器：不显示终端窗口的运行入口。

双击 SkySheep.pyw（开发态）或 SkySheep.exe（打包态）都会进到这里：

- 无控制台运行时 ``sys.stdout`` / ``sys.stderr`` 可能是 None，uvicorn 与 rich
  一旦调用 ``isatty()`` 就会崩，所以把它们指向日志文件。这里必须用**真实文件
  对象**：pywebview 启动时依赖标准流的完整接口，换成自定义包装器会让窗口
  静默创建失败（曾踩过）。
- 任何启动异常都不静默失败：完整堆栈写日志，并弹 Windows 消息框告诉用户日志在哪。
- 单实例：重复双击不新开服务端口，而是把已经在跑的窗口唤到前台。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import os
import re
import sys
import threading
import time
import traceback
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

DEFAULT_TITLE = "SkySheep"
DEFAULT_HOME_NAME = ".skysheep"
INSTANCE_ENV = "SKYSHEEP_INSTANCE"
# 源码运行的默认身份：源码版的库结构会单向迁移，与安装版共用 ~/.skysheep
# 会把用户的库升到安装版打不开的版本，所以镜像 engine 侧规则默认隔离到 dev。
SOURCE_INSTANCE = "dev"
# 与 skysheep.instance 同一套白名单：启动器刻意不在模块级导入引擎（引擎导入
# 约 2.4s，必须等窗口可见后才做），所以这里镜像一份规则，并由
# tests/test_instance.py 锁住两边一致。
_INSTANCE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,23}$")

LOG_MAX_BYTES = 1_000_000
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9
SW_SHOWMAXIMIZED = 3
# 旧实例"占着互斥体却一直没有可见窗口"的宽限期：正常启动 splash 2~3 秒内就可见，
# 超过这个时长仍看不到窗口就判定为卡死实例，结束它并接管（见 _stale_holder_pid）
STALE_GRACE_SECONDS = 12.0
# 窗口创建的兜底看门狗：超过它还没建出窗体就退出，把单实例互斥体还给系统
STARTUP_WATCHDOG_SECONDS = 30.0
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# 系统注入的后退/前进（触屏边滑、鼠标侧键、部分键盘）以 WM_APPCOMMAND 到达主
# 窗口，WebView2 会把它当成历史导航执行——桌面壳只有一页，就地吞掉。pywebview
# 已经关掉 WebView2 的直接操作边滑（IsSwipeNavigationEnabled=False），这里堵的
# 是绕过它的系统注入路径。
_WM_SIZE = 0x0005
_WM_SETTINGCHANGE = 0x001A
_WM_THEMECHANGED = 0x031A
_WM_APPCOMMAND = 0x0319
_APPCOMMAND_BROWSER_BACKWARD = 1
_APPCOMMAND_BROWSER_FORWARD = 2
_GWLP_WNDPROC = -4
_NAV_HOOKS: list = []  # 持有回调与旧窗口过程引用：局部量被 GC 会让窗口过程悬空崩溃
_THEME_REFRESH_EVENT = threading.Event()

_MUTEX_HANDLE = None
_LAUNCH_T0 = time.monotonic()  # 启动计时基准：日志里记录"窗口多久后可见"


def _install_no_history_nav(hwnd: int, on_theme_change=None) -> None:
    """子类化主窗口过程：吞掉 APPCOMMAND 后退/前进，并在系统主题/尺寸变化时
    可选触发标题栏重刷回调（如 _THEME_REFRESH_EVENT.set）。失败不致命：还有
    app.js 的历史哨兵、启动页自愈与导航看守三层兜底。"""
    import ctypes

    user32 = ctypes.windll.user32
    wnd_proc_type = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_ssize_t, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t
    )
    user32.GetWindowLongPtrW.argtypes = [ctypes.c_ssize_t, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    # 第三参必须声明成窗口过程类型本身（同托盘 _WNDCLASSEXW.lpfnWndProc 的写法）：
    # 按整数声明的话，传 WINFUNCTYPE 回调实例会抛 ArgumentError，整个挂载在
    # _bootstrap 的 except 里被吞成日志，吞并从未真正装上。
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_ssize_t, ctypes.c_int, wnd_proc_type]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.CallWindowProcW.argtypes = [
        ctypes.c_ssize_t, ctypes.c_ssize_t, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
    ]
    user32.CallWindowProcW.restype = ctypes.c_ssize_t

    old: list[int] = []
    theme_lock = threading.Lock()

    def _proc(h, msg, wparam, lparam):
        if msg == _WM_APPCOMMAND:
            cmd = (lparam >> 16) & 0xFFF
            if cmd in (_APPCOMMAND_BROWSER_BACKWARD, _APPCOMMAND_BROWSER_FORWARD):
                return 0  # 吞掉：不转交原窗口过程
        ret = user32.CallWindowProcW(old[0], h, msg, wparam, lparam)
        if on_theme_change is not None and msg in (_WM_SETTINGCHANGE, _WM_THEMECHANGED, _WM_SIZE):
            if theme_lock.acquire(blocking=False):
                try:
                    on_theme_change()
                except Exception:  # noqa: BLE001
                    pass
                finally:
                    theme_lock.release()
        return ret

    new_proc = wnd_proc_type(_proc)
    old.append(user32.GetWindowLongPtrW(hwnd, _GWLP_WNDPROC))
    user32.SetWindowLongPtrW(hwnd, _GWLP_WNDPROC, new_proc)
    _NAV_HOOKS.extend([new_proc, old])


def _is_frozen() -> bool:
    """是否 PyInstaller 打包运行；源码运行默认 dev 身份（见 skysheep.instance）。"""
    return bool(getattr(sys, "frozen", False))


def default_instance_name() -> str | None:
    return None if _is_frozen() else SOURCE_INSTANCE


def instance_name() -> str | None:
    """实例身份名；未设置或不合规时用默认身份（安装版 None / 源码 dev）。"""
    raw = (os.environ.get(INSTANCE_ENV) or "").strip()
    if _INSTANCE_RE.match(raw):
        return raw
    return default_instance_name()


def app_title() -> str:
    """窗口标题：带身份后缀，两个身份在任务栏/托盘上能分辨。

    单实例识别（_find_main_hwnd）也靠它——标题不同即视为不同的身份，
    不会把另一份安装的窗口当成自己人，也不会把它当成卡死实例接管。
    """
    name = instance_name()
    return DEFAULT_TITLE if name is None else f"{DEFAULT_TITLE} [{name}]"


def mutex_name() -> str:
    """单实例互斥体名：按身份区分，两个身份各自只允许一个实例。"""
    name = instance_name()
    suffix = "" if name is None else "-" + name
    return f"Local\\{DEFAULT_TITLE}DesktopSingleton{suffix}"


def url_scheme() -> str:
    """toast 点击唤起用的 URL 协议名：按身份区分，两个身份各自注册各自的。

    与引擎侧 backend._toast_launch_uri 的拼法保持一致（那边只读注册表判断
    有没有注册，这边负责写）。
    """
    name = instance_name()
    return DEFAULT_TITLE.lower() if name is None else f"{DEFAULT_TITLE.lower()}-{name}"


def _ensure_url_protocol() -> None:
    """注册 skysheep:// 协议（HKCU），让「点击系统通知」能把窗口唤回前台。

    toast 带 launch="skysheep://focus" 时，点击通知系统会按协议再拉起一次
    本程序：单实例互斥让第二个进程自动转成「聚焦已有窗口」（见 main 的
    already-running 分支），通知就从「发得出」变成「收得回」。
    只在打包版注册：开发态注册表会留下指向临时虚拟环境的路径，不值得——
    开发态点击通知无动作，与旧版一致。失败只记日志，不影响弹通知。
    """
    if not getattr(sys, "frozen", False):
        return
    try:
        import winreg

        with winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, rf"Software\Classes\{url_scheme()}"
        ) as root:
            winreg.SetValueEx(root, "URL Protocol", 0, winreg.REG_SZ, "")
            winreg.SetValueEx(root, None, 0, winreg.REG_SZ, DEFAULT_TITLE)
            with winreg.CreateKey(root, r"shell\open\command") as cmd:
                winreg.SetValueEx(cmd, None, 0, winreg.REG_SZ, f'"{sys.executable}" "%1"')
        _log(f"URL 协议已注册：{url_scheme()}:// → {sys.executable}")
    except Exception as exc:
        _log(f"URL 协议注册失败（点击系统通知将无法唤起窗口）: {exc!r}")


def app_dir() -> Path:
    """启动器所在目录：开发态是 engine/，打包态是 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _home_dir() -> Path:
    env = os.environ.get("SKYSHEEP_HOME")
    if env:
        return Path(env).expanduser()
    name = instance_name()
    return Path.home() / (DEFAULT_HOME_NAME if name is None else f"{DEFAULT_HOME_NAME}-{name}")


def log_path() -> Path:
    return _home_dir() / "logs" / "desktop.log"


def _pid_path() -> Path:
    """单实例记录：当前桌面实例的 pid + 进程创建时刻（防 pid 复用）。"""
    return _home_dir() / "desktop.pid"


def _log(message: str) -> None:
    """直接追加写日志文件；失败也不能影响启动。"""
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except OSError:
        pass


def _rotate_log() -> None:
    path = log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > LOG_MAX_BYTES:
            rotated = path.parent / (path.name + ".1")
            if rotated.exists():
                rotated.unlink()
            path.replace(rotated)
    except OSError:
        pass


def _ensure_streams() -> None:
    """windowed 模式下标准流可能是 None，指到日志文件保证第三方库正常工作。"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = open(path, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _setup_logging() -> None:
    """让 uvicorn / 引擎的 logging 也稳稳落到文件里。"""
    try:
        handler = logging.FileHandler(log_path(), encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        root = logging.getLogger()
        root.addHandler(handler)
        root.setLevel(logging.INFO)
    except OSError:
        pass


def _acquire_single_instance() -> bool:
    """取得单实例互斥体；已在运行时返回 False（进程退出后系统自动释放）。"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    handle = kernel32.CreateMutexW(None, False, mutex_name())
    # last error 必须紧跟调用读取，中间不能插入其它可能覆盖它的操作
    err = ctypes.get_last_error()
    already_running = err == ERROR_ALREADY_EXISTS
    if not handle:
        # fail-open：拿不到互斥体（权限异常等）时宁可不 enforce 单实例也别挡
        # 启动，但必须留痕——「双击两次开了两个」这类报告先来日志里查
        _log(f"单实例互斥体创建失败（GetLastError={err}），本次跳过单实例检查")
        return True
    globals()["_MUTEX_HANDLE"] = handle  # 持有句柄，避免被回收后互斥体消失
    return not already_running


def _release_stale_mutex() -> None:
    """放弃本进程对旧实例互斥体的句柄。

    CreateMutexW 在互斥体已存在时也会返回一个句柄；不关掉它的话，即便旧进程
    已经退出，互斥体对象仍会被本进程撑着，重试 acquire 永远拿到
    ERROR_ALREADY_EXISTS。
    """
    global _MUTEX_HANDLE
    handle = _MUTEX_HANDLE
    if handle:
        try:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
        except Exception:
            pass
        _MUTEX_HANDLE = None


def _window_pid(hwnd: int) -> int:
    """窗口所属进程 pid；失败返回 0。"""
    user32 = ctypes.windll.user32
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    return int(pid.value)


def _is_hung(hwnd: int) -> bool:
    """窗口所属线程是否已无响应（Windows 判定：约 5 秒不泵消息）。"""
    try:
        user32 = ctypes.windll.user32
        user32.IsHungAppWindow.argtypes = [ctypes.c_void_p]
        return bool(user32.IsHungAppWindow(ctypes.c_void_p(hwnd)))
    except Exception:
        return False


def _find_main_hwnd() -> int:
    """按标题找 SkySheep 主窗口句柄（可见窗口优先）；找不到返回 0。

    读标题前先跳过卡死窗口：GetWindowTextW 会给目标窗口发 WM_GETTEXT，
    对方线程停转时本进程会被一起挂住——本次"双击打不开"的第二处卡点
    就在这里（py-spy：三个进程都停在 GetWindowText / ShowWindow）。
    """
    user32 = ctypes.windll.user32
    candidates: list[int] = []

    def _collect(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length and not _is_hung(hwnd):
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.strip() == app_title():
                candidates.append(int(hwnd))
        return True

    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(_collect)
    user32.EnumWindows(callback, None)
    # 多个窗口时可见的优先（托盘的隐藏辅助窗口同名也算命中）
    for hwnd in candidates:
        if user32.IsWindowVisible(hwnd):
            return hwnd
    return candidates[0] if candidates else 0


def _focus_existing_window() -> bool:
    """把已经在跑的 SkySheep 主窗口唤到前台，成功返回 True。

    只用不阻塞的调用：ShowWindow 是同步的，目标窗口线程卡死时本进程会被
    一起拖住（实测连一行日志都写不出）；ShowWindowAsync 只投递请求立即返回。
    """
    hwnd = _find_main_hwnd()
    if not hwnd or _is_hung(hwnd):
        return False
    user32 = ctypes.windll.user32
    user32.ShowWindowAsync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.ShowWindowAsync(ctypes.c_void_p(hwnd), SW_RESTORE)
    user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
    return True


def _wait_mutex_free(seconds: float) -> bool:
    """等旧实例退出、互斥体被系统释放；拿到互斥体返回 True。"""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if _acquire_single_instance():
            return True
        _release_stale_mutex()
        time.sleep(0.2)
    return False


def _process_start_time(pid: int) -> float | None:
    """进程创建时刻（epoch 秒）；进程不存在返回 None。

    pid 会被系统回收复用，只有"pid + 创建时刻"才能唯一标识一个进程——
    接管前用它确认目标还是当初记下的那个 SkySheep，避免误杀同号 pid 的
    其它程序。
    """
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        created, exited, sys_t, user_t = (wintypes.FILETIME() for _ in range(4))
        ok = kernel32.GetProcessTimes(
            ctypes.c_void_p(handle), ctypes.byref(created), ctypes.byref(exited),
            ctypes.byref(sys_t), ctypes.byref(user_t),
        )
        if not ok:
            return None
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
        return ticks / 10_000_000 - 11_644_473_600  # FILETIME(1601) → epoch(1970)
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def _write_pid_record() -> None:
    """记下当前实例的 pid 与创建时刻，供后来者识别卡死实例（原子写防半截文件）。"""
    try:
        pid = os.getpid()
        created = _process_start_time(pid) or 0.0
        from skysheep.textio import write_text_atomic  # noqa: PLC0415  引擎导入尽量后置

        # pid 记录丢了无碍（后来者按读不到处理），不值得为它做落盘同步
        write_text_atomic(_pid_path(), f"{pid} {created:.3f}", sync=False)
    except OSError:
        pass


def _read_pid_record() -> tuple[int, float] | None:
    try:
        raw = _pid_path().read_text(encoding="utf-8").split()
    except OSError:
        return None
    if len(raw) != 2:
        return None
    try:
        return int(raw[0]), float(raw[1])
    except ValueError:
        return None


def _own_image_path() -> str:
    """本进程可执行文件的绝对路径（小写）；取不到返回空串。"""
    try:
        return os.path.realpath(sys.executable).lower()
    except Exception:
        return ""


def _find_hung_sheep_hwnd() -> int:
    """找出已无响应（IsHungAppWindow）且属主进程是本程序镜像的窗口；找不到返回 0。

    _find_main_hwnd 刻意跳过卡死窗口（读它们的标题有同步卡点），所以那条路
    永远碰不到"卡死的主窗口"——卡死实例的证据链①由这里补上。身份改按属主
    进程的镜像路径（QueryFullProcessImageName）认：全程不读标题、不发窗口
    消息，不会像 GetWindowText 那样被停转的目标拖住。
    """
    target = _own_image_path()
    if not target:
        return 0
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    def _owner_is_sheep(pid: int) -> bool:
        if not pid or pid == os.getpid():
            return False
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            kernel32.QueryFullProcessImageNameW.argtypes = [
                ctypes.c_void_p, wintypes.DWORD, wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD),
            ]
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(
                ctypes.c_void_p(handle), 0, buf, ctypes.byref(size)
            ):
                return False
            return os.path.realpath(buf.value).lower() == target
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))

    found = 0

    def _collect(hwnd, _lparam):
        nonlocal found
        pid = _window_pid(hwnd)
        if pid and _is_hung(hwnd) and _owner_is_sheep(pid):
            found = int(hwnd)
            return False  # 命中即停（False 让 EnumWindows 停止枚举）
        return True

    callback = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(_collect)
    user32.EnumWindows(callback, None)
    return found


def _stale_holder_pid() -> int | None:
    """找出"占着互斥体却不可用"的旧实例 pid；确认不了返回 None。

    有可读标题的窗口（_find_main_hwnd，全是活窗口）就谈不上卡死，交给聚焦
    逻辑。之下两条证据链，都以「pid + 创建时刻」核对身份（防 pid 复用误杀）：
    ① pid 记录的进程有一个**卡死**的本程序窗口（_find_hung_sheep_hwnd 按属主
      进程镜像认亲）→ 窗口停转是比"迟迟没出窗"更强的卡死证据，不必再等宽限期；
    ② 连窗口都没有 → 实例存活已超过启动宽限期（正常启动 splash 2~3 秒可见，
      窗口迟迟不出现就是卡死信号）。
    """
    if _find_main_hwnd():
        return None
    rec = _read_pid_record()
    if not rec:
        return None
    pid, created = rec
    if pid == os.getpid():
        return None
    actual = _process_start_time(pid)
    if actual is None or abs(actual - created) > 1.0:
        return None  # 记录过期或 pid 被复用
    hwnd = _find_hung_sheep_hwnd()
    if hwnd and _window_pid(hwnd) == pid:
        return pid  # 链①：记录进程的窗口已停转
    if time.time() - actual < STALE_GRACE_SECONDS:
        return None  # 链②：可能只是还在启动
    return pid


def _terminate_process(pid: int) -> bool:
    """强杀指定进程（仅用于确认卡死的自家实例）。"""
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        return bool(kernel32.TerminateProcess(ctypes.c_void_p(handle), 1))
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def alert(message: str) -> None:
    """无控制台时的可见报错通道。"""
    try:
        user32 = ctypes.windll.user32
        user32.MessageBoxW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_uint,
        ]
        user32.MessageBoxW(None, message, app_title(), 0x10)  # MB_ICONERROR
    except Exception:
        pass


def _report_failure(title: str) -> None:
    detail = traceback.format_exc()
    _log(detail)
    alert(
        f"{title}。\n\n"
        f"完整信息已写入日志：\n{log_path()}\n\n"
        f"出错位置：\n{detail.strip()[-900:]}"
    )


def _hex_rgb(hex6: str) -> tuple[int, int, int]:
    """#RRGGBB / RRGGBB → (r, g, b)，供 paint_caption / System.Drawing 用。"""
    hex6 = hex6.lstrip("#")
    return int(hex6[0:2], 16), int(hex6[2:4], 16), int(hex6[4:6], 16)


def static_dir() -> Path:
    """前端静态资源目录：开发态在源码树里，打包态在 _MEIPASS。"""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "skysheep" / "server" / "static"  # noqa: SLF001
    return app_dir() / "src" / "skysheep" / "server" / "static"


def paint_caption(hwnd: int, paper_rgb=None, ink_rgb=None, border_rgb=None) -> None:
    """把窗口标题栏刷成主题纸色、文字与边框用墨色（Win11 DWM；旧系统自动跳过）。

    不处理的话标题栏是刺眼的白色，和纸色卡体割裂（用户实测反馈）。
    不传色值时按当前主题解析（wintheme.THEME_PALETTE，与 app.css 同源）——
    深色主题下标题文字是亮纸色、边框是近黑墨线，所以文字与边框分开设。
    """
    try:
        if sys.getwindowsversion().build < 22000:
            return  # Win10 没有 DWMWA_CAPTION_COLOR
        if paper_rgb is None or ink_rgb is None or border_rgb is None:
            try:
                from skysheep import wintheme

                pal = (
                    wintheme.THEME_PALETTE.get(wintheme.current_theme_mode())
                    or wintheme.THEME_PALETTE["paper"]
                )
                paper_rgb = paper_rgb or _hex_rgb(pal["bg"])
                ink_rgb = ink_rgb or _hex_rgb(pal["text"])
                border_rgb = border_rgb or _hex_rgb(pal["line"])
            except Exception:
                paper_rgb = paper_rgb or (244, 236, 216)
                ink_rgb = ink_rgb or (29, 26, 22)
                border_rgb = border_rgb or ink_rgb
        dwm = ctypes.windll.dwmapi

        def _set(attr: int, rgb: tuple[int, int, int]) -> None:
            # COLORREF = 0x00BBGGRR
            value = ctypes.c_uint((rgb[2] << 16) | (rgb[1] << 8) | rgb[0])
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(value), 4)

        _set(35, paper_rgb)  # DWMWA_CAPTION_COLOR 标题栏底色
        _set(36, ink_rgb)  # DWMWA_TEXT_COLOR 标题文字
        _set(34, border_rgb)  # DWMWA_BORDER_COLOR 窗口边框
        # pywebview 按系统深色模式设了沉浸式深色标题栏（20=1，深色系统下是黑）。
        # 不显式关掉的话，窗口最大化/还原等 DWM 重绘场景会把标题栏画回系统黑
        # （只在窗口以最大化创建时必现，普通路径不触发）。
        _set(20, (0, 0, 0))  # DWMWA_USE_IMMERSIVE_DARK_MODE = 关
    except Exception:
        pass


class _WINDOWPLACEMENT(ctypes.Structure):
    """GetWindowPlacement 出参：showCmd + rcNormalPosition（物理像素工作区坐标）。"""

    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("rcNormalPosition", wintypes.RECT),
    ]


def _capture_window_geometry(window) -> dict | None:
    """采集主窗口几何（逻辑像素 + 是否最大化），供退出前落盘；失败返回 None。

    统一取 GetWindowPlacement 的 rcNormalPosition：窗口最大化时它仍记录着
    "还原后"的正常位置，配合 maximized 标志就能完整还原上次状态；而且它
    不像 GetWindowRect 那样含 Win10/11 DWM 阴影的隐形边框偏差。物理像素
    按窗口 DPI 折算回逻辑像素，与 create_window 的 width/height/x/y 同一
    坐标系（pywebview 会按窗口所在屏的 DPI 换算）。
    """
    try:
        native = getattr(window, "native", None)
        if native is None:
            return None
        hwnd = int(native.Handle.ToInt64())
        user32 = ctypes.windll.user32
        wp = _WINDOWPLACEMENT()
        wp.length = ctypes.sizeof(_WINDOWPLACEMENT)
        if not user32.GetWindowPlacement(ctypes.c_void_p(hwnd), ctypes.byref(wp)):
            return None
        dpi = 96
        try:
            dpi = user32.GetDpiForWindow(ctypes.c_void_p(hwnd)) or 96
        except Exception:
            pass
        scale = dpi / 96.0
        if scale <= 0:
            scale = 1.0
        r = wp.rcNormalPosition
        width = round((r.right - r.left) / scale)
        height = round((r.bottom - r.top) / scale)
        x = round(r.left / scale)
        y = round(r.top / scale)
        if width <= 0 or height <= 0:
            return None
        return {
            "width": width,
            "height": height,
            "x": x,
            "y": y,
            "maximized": wp.showCmd == SW_SHOWMAXIMIZED,
        }
    except Exception:
        return None


def _remember_window(window) -> None:
    """彻底退出前把窗口几何存进 window_state.json；任何失败都静默，不能挡退出。"""
    try:
        from skysheep import windowstate  # noqa: PLC0415  引擎导入在启动后期才发生

        geometry = _capture_window_geometry(window)
        if geometry is not None:
            windowstate.save_state(geometry)
    except Exception:
        pass


# ---------------- 系统托盘（原生 Win32，独立线程） ----------------
# 不用 WinForms 的 NotifyIcon：它的事件在 pywebview 的消息泵下不可靠
# （右键菜单弹不出，实测）。这里用 Shell_NotifyIcon + TrackPopupMenu 的
# 正统写法：托盘线程自建回调窗口，鼠标事件直达 WndProc，不依赖任何
# .NET 事件层与 pywebview 的消息循环。

WM_NULL = 0x0000
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_INFO = 0x1
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
SM_CXSMICON, SM_CYSMICON = 49, 50
TPM_RETURNCMD, TPM_RIGHTBUTTON, TPM_NONOTIFY = 0x0100, 0x0002, 0x0080
MF_STRING = 0x0
IDM_OPEN, IDM_QUIT = 1, 2
_TRAY_MSG = 0x8000 + 0x5F5  # WM_APP 范围内的托盘回调消息
_TRAY_QUIT_MSG = 0x8000 + 0x5F6  # 请求托盘线程收尾退出
_TRAY_WND_CLASS = "SkySheepTrayWnd"

_TRAY_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,  # LRESULT（wintypes 没有 LRESULT，用 c_ssize_t）
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
)


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_ubyte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", _TRAY_WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


def _bind_tray_api() -> tuple:
    """声明托盘用到的 Win32 函数签名（64 位下句柄不能按默认 int 传）。"""
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32
    user32.DefWindowProcW.restype = ctypes.c_ssize_t  # LRESULT
    user32.DefWindowProcW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
    ]
    user32.LoadImageW.restype = wintypes.HICON
    user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    user32.LoadIconW.restype = wintypes.HICON
    user32.TrackPopupMenuEx.restype = wintypes.BOOL
    user32.TrackPopupMenuEx.argtypes = [
        wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, ctypes.c_void_p,
    ]
    user32.PostMessageW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    ]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
    ]
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [
        wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR,
    ]
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
    kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    return user32, shell32


def _tray_worker(icon_path: str, holder: dict) -> None:
    """托盘线程：建回调窗口、注册图标，消息循环里处理点击。失败只记日志。"""
    log = holder["log"]
    try:
        user32, shell32 = _bind_tray_api()

        def _popup_menu(hwnd) -> None:
            # 先 SetForegroundWindow：菜单才能在点击外部时自动关闭（Win32 惯例）
            user32.SetForegroundWindow(hwnd)
            menu = user32.CreatePopupMenu()
            user32.AppendMenuW(menu, MF_STRING, IDM_OPEN, f"打开 {app_title()}")
            user32.AppendMenuW(menu, MF_STRING, IDM_QUIT, f"退出 {app_title()}")
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            cmd = user32.TrackPopupMenuEx(
                menu,
                TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
                pt.x, pt.y, hwnd, None,
            )
            user32.PostMessageW(hwnd, WM_NULL, 0, 0)
            user32.DestroyMenu(menu)
            if cmd == IDM_OPEN:
                log("tray: open requested")
                holder["open"]()
            elif cmd == IDM_QUIT:
                log("tray: quit requested")
                holder["quit"]()

        def _wndproc(hwnd, msg, wparam, lparam):
            try:
                if msg == _TRAY_MSG:
                    click = lparam & 0xFFFF  # Version 0 语义：lParam = 鼠标消息
                    if click in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                        log("tray: open requested")
                        holder["open"]()
                    elif click == WM_RBUTTONUP:
                        _popup_menu(hwnd)
                    return 0
                if msg == _TRAY_QUIT_MSG:
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    nid = holder.get("nid")
                    if nid is not None:
                        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                    user32.PostQuitMessage(0)
                    return 0
            except Exception as exc:
                log(f"tray wndproc error: {exc!r}")
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        callback = _TRAY_WNDPROC(_wndproc)
        holder["wndproc"] = callback  # 保活：ctypes 回调被回收会崩进程

        hinst = ctypes.windll.kernel32.GetModuleHandleW(None)
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = callback
        wc.hInstance = hinst
        wc.lpszClassName = _TRAY_WND_CLASS
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            log("tray: RegisterClassExW failed")
            return
        hwnd = user32.CreateWindowExW(
            0, _TRAY_WND_CLASS, "SkySheep tray", 0,
            0, 0, 0, 0, None, None, hinst, None,
        )
        if not hwnd:
            log("tray: CreateWindowExW failed")
            return
        holder["hwnd_tray"] = int(hwnd)

        hicon = user32.LoadImageW(
            None, icon_path, IMAGE_ICON,
            user32.GetSystemMetrics(SM_CXSMICON),
            user32.GetSystemMetrics(SM_CYSMICON),
            LR_LOADFROMFILE,
        )
        if not hicon:
            hicon = user32.LoadIconW(None, 32512)  # IDI_APPLICATION 兜底
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = _TRAY_MSG
        nid.hIcon = hicon
        nid.szTip = f"{app_title()}（双击打开，右键菜单）"
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            log("tray: Shell_NotifyIconW(NIM_ADD) failed")
            return
        holder["nid"] = nid
        log("tray icon created (native)")

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        log("tray thread exited")
    except Exception as exc:
        log(f"tray thread crashed: {exc!r}")


def _ensure_dpi_aware() -> bool:
    """进程标成 DPI 感知——必须赶在任何窗口 / 图标创建之前（main() 里紧跟日志）。

    pywebview 只在 ``webview.start()`` 里调 ``SetProcessDPIAware()``，而托盘图标
    在那之前就由 ``_start_tray`` 建好了：不感知的进程把 ``SM_CXSMICON`` 读成 96 DPI
    的虚拟值 16，托盘加载 16px 帧再被系统放大到 32 物理像素——200% DPI 上就是一团
    糊（2026-11-07 用户实测；图标帧本身按尺寸重画过，糊的是载入尺寸）。
    """
    try:
        from skysheep.wintheme import ensure_dpi_aware

        return ensure_dpi_aware()
    except Exception:  # noqa: BLE001 早退：老系统 / 非 Windows 不该拦启动
        return False


def _start_tray(static_dir_path: Path, holder: dict, actions: dict) -> None:
    """启动原生托盘线程；托盘不可用时只记日志，不阻塞主流程。"""
    icon_path = Path(static_dir_path) / "skysheep.ico"
    if not icon_path.exists():
        actions["log"]("tray icon unavailable: skysheep.ico missing")
        return
    holder.update(actions)
    thread = threading.Thread(
        target=_tray_worker, args=(str(icon_path), holder), daemon=True, name="SkySheepTray"
    )
    holder["thread"] = thread
    thread.start()


def _read_clipboard_text() -> str:
    """读当前剪贴板的纯文本（CF_UNICODETEXT）；失败返回空串。"""
    CF_UNICODETEXT = 13
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        if not user32.OpenClipboard(None):
            return ""
        try:
            if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                return ""
            h = user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return ""
            p = kernel32.GlobalLock(h)
            if not p:
                return ""
            try:
                return ctypes.wstring_at(p)
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    except Exception:
        return ""


# 全局热键可改键：修饰键与主键码白名单（防任意 VK 注入；主键限 F1-F12 与
# 少量符号键，避开字母数字——全局抢字母键会让人无法正常打字）。
# 偏好存 ui.json 的 hotkey 键（"Ctrl+Alt+Space" 形式的组合串），由设置页写入。
_HOTKEY_MODS = {"Ctrl": 0x0002, "Alt": 0x0001, "Shift": 0x0004, "Win": 0x0008}
_HOTKEY_VKS = {
    "Space": 0x20, "`": 0xC0, ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD,
    ".": 0xBE, "/": 0xBF, "[": 0xDB, "]": 0xDD, "\\": 0xDC, "'": 0xDE,
    **{f"F{n}": 0x6F + n for n in range(1, 13)},
}
_HOTKEY_DEFAULT = "Ctrl+Alt+Space"


def _parse_hotkey(combo: str):
    """"Ctrl+Alt+Space" 形式 → (mods, vk)；非法/白名单外返回 None。"""
    try:
        parts = [p.strip() for p in str(combo or "").split("+") if p.strip()]
        if not parts:
            return None
        *mods, key = parts
        if key not in _HOTKEY_VKS or not (1 <= len(mods) <= 3):
            return None
        mask = 0
        for m in mods:
            if m not in _HOTKEY_MODS:
                return None
            mask |= _HOTKEY_MODS[m]
        if not mods:
            return None
        return mask | 0x4000, _HOTKEY_VKS[key]  # 恒带 MOD_NOREPEAT
    except Exception:
        return None


def _read_hotkey_pref() -> str:
    """从 ui.json 读热键偏好；缺失/损坏/白名单外回退默认。"""
    try:
        import json

        from skysheep.instance import data_home

        prefs = json.loads((data_home() / "ui.json").read_text(encoding="utf-8"))
        combo = str((prefs or {}).get("hotkey") or _HOTKEY_DEFAULT)
        return combo if _parse_hotkey(combo) else _HOTKEY_DEFAULT
    except Exception:
        return _HOTKEY_DEFAULT


def _read_close_to_tray_pref() -> bool:
    """ui.json 的 close_to_tray：1 = 关闭窗口直接缩托盘，缺省/损坏 = 每次询问。"""
    try:
        import json

        from skysheep.instance import data_home

        prefs = json.loads((data_home() / "ui.json").read_text(encoding="utf-8"))
        return int((prefs or {}).get("close_to_tray") or 0) == 1
    except Exception:
        return False


def _start_global_hotkey(window, on_trigger, combo: str = "") -> None:
    """注册全局热键（默认 Ctrl+Alt+Space，可由 ui.json 的 hotkey 偏好改键）：
    唤起窗口 + 预填剪贴板。

    在独立线程里跑 GetMessage 循环；注册失败（冲突/无权限）静默跳过。
    仅 Windows 桌面模式调用；--browser 兜底路径不启用。
    """
    combo = combo or _read_hotkey_pref()
    parsed = _parse_hotkey(combo)
    if parsed is None:
        combo, parsed = _HOTKEY_DEFAULT, _parse_hotkey(_HOTKEY_DEFAULT)
    mods, vk = parsed
    WM_HOTKEY = 0x0312

    def _thread() -> None:
        try:
            ok = ctypes.windll.user32.RegisterHotKey(None, 1, mods, vk)
        except Exception:
            ok = False
        if not ok:
            _log(f"全局热键注册失败（{combo}，可能与其他程序冲突），已跳过")
        msg = ctypes.wintypes.MSG()
        try:
            while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == 1:
                    try:
                        window.show()
                    except Exception:
                        pass
                    try:
                        text = _read_clipboard_text().strip()
                        on_trigger(text)
                    except Exception:
                        pass
        finally:
            try:
                ctypes.windll.user32.UnregisterHotKey(None, 1)
            except Exception:
                pass

    threading.Thread(target=_thread, name="skysheep-hotkey", daemon=True).start()


def _start_theme_watchdog(window) -> None:
    """看板线程：前端切主题（app.apply_theme）后把标题栏与窗口底色刷成对应深浅。

    前端 → app.apply_theme → 后端 wintheme.set_theme_mode() 回写模式，这里每秒
    看一眼，变了就重刷 DWM 标题栏与窗口背景（背景色是整页刷新时露出的那一层，
    不跟着走的话夜墨主题下刷新会白闪一下）。初始值按 ui.json 存的偏好解析。
    """
    from skysheep import wintheme

    def _paint() -> None:
        """标题栏 + 窗口底色一起按当前主题刷（失败静默：老系统没有 DWM 属性）。"""
        try:
            wintheme.apply_caption_theme(window)
        except Exception:
            pass
        try:
            from System.Drawing import ColorTranslator  # noqa: PLC0415  pywebview 自带

            native = getattr(window, "native", None)
            if native is not None:
                native.BackColor = ColorTranslator.FromHtml(wintheme.window_background())
                wintheme.apply_window_icon(native, dark=wintheme.theme_is_dark())
        except Exception:
            pass

    def _thread() -> None:
        # 注册主窗口：前端切主题时 backend.apply_theme 会调 wintheme.refresh_now()
        # 事件驱动重刷（立即生效）；下面的轮询退化为兜底（窗口未就绪时错过的那次）。
        wintheme.register_window(window)
        resolved = wintheme.read_ui_theme()
        wintheme.set_theme_mode(resolved)
        _log(f"主题看板：启动解析主题 {resolved}（ui.json 偏好 / auto 跟随系统）")
        last = wintheme.current_theme_mode()
        # native 由 GUI 循环创建：等它就绪再首刷，保证底色与标题栏小图标不缺席
        deadline = time.monotonic() + 30
        while getattr(window, "native", None) is None and time.monotonic() < deadline:
            time.sleep(0.1)
        _paint()
        while True:
            _THEME_REFRESH_EVENT.wait(5.0)
            _THEME_REFRESH_EVENT.clear()
            cur = wintheme.current_theme_mode()
            if cur != last:
                _log(f"主题看板：主题变化 {last} → {cur}（apply_theme 回写）")
            # 收到 WM_SETTINGCHANGE / WM_THEMECHANGED / WM_SIZE 立即重刷，平时每 5 秒
            # 兜底重设一次自管标题栏颜色：DWM 在窗口最大化/还原、系统主题重绘等时机
            # 可能把 DWMWA_CAPTION_COLOR 画回系统默认色（深色系统下是黑），
            # pywebview 也会按系统深色模式设沉浸式深色标志。同值重设无视觉变化，
            # 成本可忽略；主题真的变了才动底色与图标。
            try:
                wintheme.apply_caption_theme(window)
            except Exception:
                pass
            if cur == last:
                continue
            last = cur
            _paint()

    threading.Thread(target=_thread, name="skysheep-theme", daemon=True).start()


def _show_on_first_paint(window) -> None:
    """记录启动动画页首帧时刻（窗口已改为创建后立即显示，见 create_window 处注释）。

    历史：1.8 之前窗口先 Show、WebView2 后初始化，空窗期露出未设置背景色的
    底色，被用户投诉"启动黑屏"，于是改成 hidden=True + 首帧后再 show。
    现在窗体 BackColor 已是主题纸色（与 splash 页同色），提前显示无缝，
    hidden=True 的理由不再成立——show 逻辑保留为兜底（幂等）与首帧计时。
    """
    shown = threading.Event()

    def _on_before_show(*_args, **_kwargs) -> None:
        _log(f"窗口已显示（窗体就绪，启动后 {time.monotonic() - _LAUNCH_T0:.2f}s）")

    try:
        window.events.before_show += _on_before_show
    except Exception:
        pass

    def _show(*_args, **_kwargs) -> None:
        if shown.is_set():
            return
        shown.set()
        _log(f"splash 首帧就绪（启动后 {time.monotonic() - _LAUNCH_T0:.2f}s）")
        try:
            window.show()  # 幂等：窗口通常已由创建流程显示
        except Exception:
            pass

    try:
        window.events.loaded += _show
    except Exception:
        _show()
        return

    def _fallback() -> None:
        if not window.events.loaded.wait(4):
            _log("splash 首帧超时（4s），直接显示窗口")
            _show()

    threading.Thread(target=_fallback, name="skysheep-first-paint", daemon=True).start()


def _start_launch_watchdog(window) -> None:
    """窗口迟迟建不出来就退出，把单实例互斥体还给系统。

    pywebview 的 create_window 在 WebView2/.NET 初始化异常时会永久阻塞：
    主线程停在等 GUI 线程的轮询里，既不报错也不建窗口，进程却一直握着
    互斥体——之后每次双击都打不开，只能去任务管理器杀进程（实测踩过）。
    窗口正常 1~3 秒内就绪（native 有值），这里只在超时后兜底退出。
    """
    def _ready() -> bool:
        try:
            return getattr(window, "native", None) is not None
        except Exception:
            return False

    def _watch() -> None:
        deadline = time.monotonic() + STARTUP_WATCHDOG_SECONDS
        while time.monotonic() < deadline:
            if _ready():
                return
            time.sleep(0.5)
        _log(f"窗口创建超时（{STARTUP_WATCHDOG_SECONDS:.0f}s），退出以释放单实例锁")
        os._exit(3)

    threading.Thread(target=_watch, name="skysheep-launch-watchdog", daemon=True).start()


def _run_windowed() -> int:
    """主窗口第一页是启动动画；引擎在动画可见之后才导入并启动，就绪后原地切换。

    顺序刻意如此：import webview（0.1s）+ picker（懒加载后 0.1s）就建窗口，
    引擎的重导入（约 2.4s）发生在 webview.start 之后的线程里——用户立刻能看到动画。
    """
    import time as _time

    import webview

    from skysheep import previewwindows, wintheme
    from skysheep.bootpages import error_html, splash_html
    from skysheep.server.picker import FilePicker

    _ensure_url_protocol()  # 打包版注册 skysheep:// 协议：点击系统通知可唤回窗口

    static = static_dir()
    picker = FilePicker()

    # 关掉 Chromium 的滑动历史导航（触屏边缘滑、触控板横滑都会走它）：WebView2 创建
    # 环境时只读一次该环境变量，必须赶在 webview.start() 之前——放在这里是因为上面
    # 那几个引擎模块本来就已导入，webviewargs 自身只依赖标准库，不拖慢首屏。
    # apply_pending_reset 紧随其后、同样在窗口之前：设置页排队的「清除全部浏览器
    # 数据」在这里落地——此刻还没有任何东西占用 profile 文件，运行中删不掉。
    from skysheep.webviewargs import apply_browser_args, apply_pending_reset

    apply_browser_args()
    _reset = apply_pending_reset()
    if _reset:
        _log(f"browser data reset applied: {[str(p) for p in _reset]}")

    # 边滑手势KillSwitch落地确认：pywebview 在 on_webview_ready 里已设
    # IsSwipeNavigationEnabled=False，这里包一层并写日志回读验证——若 WebView2
    # 运行时不支持该开关或设置未生效，日志会直接暴露，而不是静默失灵。
    # 同时挂导航闸门（NavigationStarting）：应用加载后取消一切不在应用地址上的
    # 文档导航——手势滑回启动页的那次导航被就地取消，窗口原地不动。
    try:
        from webview.platforms import edgechromium as _ec

        _orig_on_webview_ready = _ec.EdgeChrome.on_webview_ready

        def _on_webview_ready_with_swipe_kill(self, sender, args):
            _orig_on_webview_ready(self, sender, args)
            try:
                s = sender.CoreWebView2.Settings
                before = s.IsSwipeNavigationEnabled
                s.IsSwipeNavigationEnabled = False
                _log(f"[swipe] IsSwipeNavigationEnabled {before} → {s.IsSwipeNavigationEnabled}")
            except Exception as exc:  # noqa: BLE001
                _log(f"[swipe] 边滑开关设置失败: {exc!r}")

            def _on_nav_start(_, nav_args):
                if not nav_gate["open"]:
                    return  # 启动页阶段：about:blank 的加载放行
                uri = str(nav_args.Uri or "")
                if uri.startswith(str(nav_gate["prefix"])):
                    return  # 应用自身的加载/刷新放行
                nav_args.Cancel = True
                _log(f"已拦截离站导航: {uri[:80] or '空地址'}")

            sender.CoreWebView2.NavigationStarting += _on_nav_start

        _ec.EdgeChrome.on_webview_ready = _on_webview_ready_with_swipe_kill
    except Exception as exc:  # noqa: BLE001
        _log(f"[swipe] 边滑开关挂载失败: {exc!r}")

    # 提前初始化 GUI 库并取屏幕列表：默认开窗位置用主屏（不指定位置时 WinForms
    # 的 CenterScreen 在 DPI 缩放下会把窗口推向右下）；恢复窗口几何时的屏幕
    # 边界校验也用它。initialize() 只导入平台模块，start() 里再调用走模块缓存，
    # 无额外成本。矩形用逻辑像素 (x, y, w, h)，与 Screen 属性同一坐标系。
    try:
        screens = [(s.x, s.y, s.width, s.height) for s in webview.screens]
    except Exception:
        screens = []

    width, height = 1360, 860
    x = y = None
    if screens:
        # 小屏适配：窗口不许比屏幕大（此前 1360x860 在 1280 宽的屏上四周溢出，
        # 看起来"偏右下"——其实是窗口超出屏幕被裁掉了）。
        sx, sy, sw, sh = screens[0]
        width = max(980, min(width, sw - 24))
        height = max(640, min(height, sh - 80))
        # 在屏幕内水平居中、纵向略偏上（给任务栏留空间，保证整窗都在工作区内）。
        # x/y 与 screen.width 同为逻辑像素，pywebview 会按窗口 DPI 换算。
        x = sx + (sw - width) // 2
        y = sy + max((sh - height) // 3, 16)

    # 上次退出时记下的窗口几何：完整有效就原样恢复，最大化关的这次仍按最大化开。
    # 没有可靠记录（首次启动 / 记录损坏 / 换了屏幕配置）走上面的默认居中逻辑。
    maximized = False
    try:
        from skysheep import windowstate  # noqa: PLC0415  引擎导入尽量后置

        width, height, x, y, maximized = windowstate.resolve_geometry(
            windowstate.load_state(), (width, height), screens, (980, 640),
        )
    except Exception:
        pass

    # 主题尽量提前定下来：窗口底色 / 启动页 / 标题栏用同一份解析结果——
    # 「跟随系统」深色下若启动页还是纸色而标题栏已变深，首屏几秒很割裂
    wintheme.set_theme_mode(wintheme.read_ui_theme())

    # 启动页自愈桥：splash 是 html= 的无导航静态页，被后退手势/意外导航带回来
    # 后没有任何办法自己回到应用页。暴露 get_target_url 给它轮询——服务就绪前
    # 返回空串，就绪后返回应用地址，启动页拿到即 location.replace 跳回。
    splash_nav: dict[str, str] = {"url": ""}

    def _splash_target_url() -> str:
        return splash_nav["url"]

    # 导航闸门：应用加载完成后取消一切不在应用地址上的文档导航（后退手势滑回
    # 启动页的那次导航会被直接取消，页面原地不动）。open 在应用地址确定后才置
    # True——启动页自身的加载（about:blank）不经过这道闸。
    nav_gate: dict[str, object] = {"open": False, "prefix": ""}

    window = webview.create_window(
        app_title(),
        html=splash_html(static, theme=wintheme.current_theme_mode()),
        width=width,
        height=height,
        min_size=(980, 640),
        js_api=picker,
        x=x,
        y=y,
        # 允许选中页面文字（pywebview 默认给 body 注入 user-select:none）：
        # 「引用回答片段」等选区交互依赖它
        text_select=True,
        # 上次是最大化关的就按最大化开（normal 态几何仍一并传给上面，
        # 用户"还原"后回到的是上次的正常大小，而不是默认尺寸）。
        maximized=maximized,
        # 创建后立即显示：窗体构造时 pywebview 已把 BackColor 设为主题纸色
        # （winforms.py:292，与 splash 页背景同色），提前 Show 不会白闪/黑闪。
        # 窗体在启动后约 1 秒就创建完成，而 WebView2 初始化+渲染要再花约 0.8 秒——
        # 若等首帧再显示（旧做法 hidden=True），用户多盯着空桌面干等一秒。
        # 提前显示的视觉：窗口先出现（纯纸色），动画紧接着开始，接近无缝。
        hidden=False,
        # 窗口底色跟主题：pywebview 默认白底，页面刷新/首帧等尚未绘制的瞬间
        # 会露出它（WebView2 的 DefaultBackgroundColor 被设成透明）
        background_color=wintheme.window_background(),
    )
    _show_on_first_paint(window)
    _start_launch_watchdog(window)
    picker.attach(window)
    window.expose(_splash_target_url)  # 启动页自愈轮询的数据源（见 splash_nav）
    wintheme.hook_caption_theme(window)  # 标题栏染成纸墨主题色（老系统自动跳过）
    wintheme.allow_microphone(window)  # 放行麦克风（语音输入用；WebView2 默认静默拒绝）
    # 看板线程提前到启动期就在跑（原先在引擎加载完成后才启动）：启动期也每秒
    # 兜底重刷标题栏颜色，且底色/标题栏图标的首刷不再依赖引擎加载完成。
    _start_theme_watchdog(window)

    # 独立预览窗：注册窗口工厂。后端在 WS 线程调用 webview.create_window——
    # pywebview 对非主线程会自己 Invoke 到 GUI 线程（见 winforms.create_window），
    # 同一进程、同一 WebView2 profile，不另起服务。主窗口真正关闭时一并收掉，
    # 否则最后一个窗关不掉会让 webview.start() 一直不返回。
    def _preview_window_factory(url: str, title: str):
        # 尺寸按屏幕回收（与主窗口同一口径）：1120×780 在 2 倍缩放的笔记本上
        # 会高过屏幕，底边跑到屏外
        try:
            scr = webview.screens[0]
            pw = max(640, min(1120, scr.width - 40))
            ph = max(480, min(780, scr.height - 80))
        except Exception:  # noqa: BLE001
            pw, ph = 1120, 780
        win = webview.create_window(
            title, url=url, width=pw, height=ph, min_size=(520, 360),
            text_select=True, background_color=wintheme.window_background(),
        )
        if win is not None:
            wintheme.hook_caption_theme(win)
        return win

    previewwindows.register(_preview_window_factory)
    window.events.closed += lambda *_: previewwindows.close_all_async()

    state = {"quitting": False}
    tray_holder: dict[str, object] = {}

    def _ask_close_choice() -> int:
        """主题化退出选择框。返回 6=彻底退出 7=缩到系统托盘 2=取消。

        配色逐项取自 wintheme.THEME_PALETTE（与 app.css 同名变量同源），
        深色主题下不再是刺眼的浅色对话框。
        在 closing 事件里同步弹出（GUI 线程），owner 挂主窗口保证置前。
        注意：System.Windows.Forms 的类型必须用模块属性访问（WinForms.X），
        pythonnet 的 `from System.Windows.Forms import 枚举` 会报 unknown location。
        """
        import System.Windows.Forms as WinForms
        from System.Drawing import Color, Font, FontStyle, Icon, Point, Size

        # 主题色板：与界面内主题逐项同源（改主题色时跟 app.css 一起改）
        pal = (
            wintheme.THEME_PALETTE.get(wintheme.current_theme_mode())
            or wintheme.THEME_PALETTE["paper"]
        )

        def _rgb6(hex6: str) -> Color:
            r, g, b = _hex_rgb(hex6)
            return Color.FromArgb(r, g, b)

        ink = _rgb6(pal["line"])      # 墨线/描边（浅色=深墨、深色=近黑）
        text_c = _rgb6(pal["text"])   # 主文字（深色主题下是亮纸色）
        paper = _rgb6(pal["card"])    # 对话框底 = 界面卡纸
        paper2 = _rgb6(pal["bg"])     # 取消悬停 = 桌面深纸（悬停沉一格同界面语言）
        ink_soft = _rgb6(pal["dim"])  # 次要文字
        blue = _rgb6(pal["blue"])
        blue_dark = _rgb6(pal["blue_deep"])

        def _ink_hover() -> Color:
            """墨底按钮的悬停色：向亮色混 12%（浅色主题用卡纸提亮，深色主题用亮文字）。

            墨线色在六主题里都是深色，但浅色主题的 text 也是深色——向 text 混合
            几乎无变化（青瓷下实测悬停看不出），所以按主题方向选混合目标。"""
            r1, g1, b1 = _hex_rgb(pal["line"])
            target = "text" if wintheme.theme_is_dark() else "card"
            r2, g2, b2 = _hex_rgb(pal[target])
            mix = 0.12
            return Color.FromArgb(
                int(r1 + (r2 - r1) * mix),
                int(g1 + (g2 - g1) * mix),
                int(b1 + (b2 - b1) * mix),
            )

        # 墨底按钮的对比字色：墨线色恆为深色，字色取「亮的那一档」——
        # 深色主题用亮纸文字色，浅色主题用卡纸底色（浅色主题的 text 是深色，
        # 深字配深底会看不见，实测踩过）
        quit_fore = text_c if wintheme.theme_is_dark() else _rgb6(pal["card"])

        # 应用是 DPI 感知的：WinForms 把窗体缩放基准自动记录成当前 DPI，
        # 对 ClientSize/Location 不做任何二次缩放——所以所有几何尺寸要自己
        # 乘上 DPI 倍率（字体用磅值，随 DPI 自动渲染，不用乘）。
        # 倍率用 Win32 取主窗口的真实 DPI：Control.DeviceDpi 在部分 .NET 版本
        # 上不存在，会悄悄落回 1.0 导致对话框缩成一半（实测踩过）。
        scale = 1.0
        try:
            main_hwnd = int(window.native.Handle.ToInt32())
            scale = ctypes.windll.user32.GetDpiForWindow(main_hwnd) / 96.0
        except Exception:
            scale = 1.0
        if not scale or scale < 0.5:
            scale = 1.0

        def px(v: int) -> int:
            return int(v * scale)

        dlg = WinForms.Form()
        dlg.Text = app_title()
        dlg.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
        dlg.MaximizeBox = False
        dlg.MinimizeBox = False
        dlg.ShowInTaskbar = False
        dlg.BackColor = paper
        dlg.ForeColor = text_c
        dlg.Font = Font("Microsoft YaHei UI", 10)
        dlg.ClientSize = Size(px(436), px(172))
        dlg.StartPosition = (
            WinForms.FormStartPosition.CenterParent
            if window.native
            else WinForms.FormStartPosition.CenterScreen
        )
        try:
            dlg.Icon = Icon(str(static / "skysheep.ico"))
        except Exception:
            pass
        try:
            # 对话框标题栏跟对话框本体：底=卡纸、文字=主文字色、边框=墨线
            paint_caption(
                int(dlg.Handle.ToInt64()),
                paper_rgb=_hex_rgb(pal["card"]),
                ink_rgb=_hex_rgb(pal["text"]),
                border_rgb=_hex_rgb(pal["line"]),
            )
        except Exception:
            pass

        pic = WinForms.PictureBox()
        pic.Image = Icon(str(static / "skysheep.ico"), px(48), px(48)).ToBitmap()
        pic.SizeMode = WinForms.PictureBoxSizeMode.Zoom
        pic.BackColor = paper
        pic.Location = Point(px(26), px(24))
        pic.Size = Size(px(48), px(48))
        dlg.Controls.Add(pic)

        title = WinForms.Label()
        title.Text = f"要退出 {app_title()} 吗？"
        title.ForeColor = text_c
        title.AutoSize = True
        title.Font = Font("Microsoft YaHei UI", 12, FontStyle.Bold)
        title.Location = Point(px(88), px(26))
        dlg.Controls.Add(title)

        hint = WinForms.Label()
        hint.Text = "请选择关闭窗口后程序的去向"
        hint.ForeColor = ink_soft
        hint.AutoSize = True
        hint.Font = Font("Microsoft YaHei UI", 9)
        hint.Location = Point(px(90), px(60))
        dlg.Controls.Add(hint)

        result = {"v": 2}

        def _stamp(btn, back, fore, hover):
            btn.FlatStyle = WinForms.FlatStyle.Flat
            btn.FlatAppearance.BorderColor = ink
            btn.FlatAppearance.BorderSize = px(1)
            btn.FlatAppearance.MouseOverBackColor = hover
            btn.BackColor = back
            btn.ForeColor = fore
            btn.Height = px(36)
            btn.Cursor = WinForms.Cursors.Hand
            return btn

        btn_quit = _stamp(WinForms.Button(), ink, quit_fore, _ink_hover())
        btn_quit.Text = "彻底退出"
        btn_quit.Size = Size(px(118), px(36))
        btn_quit.Location = Point(px(52), px(110))

        btn_tray = _stamp(WinForms.Button(), blue, Color.White, blue_dark)
        btn_tray.Text = "缩到系统托盘"
        btn_tray.Size = Size(px(132), px(36))
        btn_tray.Location = Point(px(180), px(110))

        btn_cancel = _stamp(WinForms.Button(), paper, text_c, paper2)
        btn_cancel.Text = "取消"
        btn_cancel.Size = Size(px(88), px(36))
        btn_cancel.Location = Point(px(322), px(110))

        def _on_quit(_s, _a) -> None:
            result["v"] = 6
            dlg.Close()

        def _on_tray(_s, _a) -> None:
            result["v"] = 7
            dlg.Close()

        def _on_cancel(_s, _a) -> None:
            result["v"] = 2
            dlg.Close()

        btn_quit.Click += _on_quit
        btn_tray.Click += _on_tray
        btn_cancel.Click += _on_cancel
        dlg.Controls.Add(btn_quit)
        dlg.Controls.Add(btn_tray)
        dlg.Controls.Add(btn_cancel)
        dlg.AcceptButton = btn_tray  # 回车 = 缩托盘（安全默认）
        dlg.CancelButton = btn_cancel  # Esc = 取消

        if window.native:
            dlg.ShowDialog(window.native)
        else:
            dlg.ShowDialog()
        return result["v"]

    def _dispose_tray() -> None:
        """请托盘线程收尾（NIM_DELETE 后退出），最多等 2 秒。"""
        hwnd_tray = tray_holder.get("hwnd_tray")
        thread = tray_holder.get("thread")
        if hwnd_tray:
            try:
                ctypes.windll.user32.PostMessageW(hwnd_tray, _TRAY_QUIT_MSG, 0, 0)
            except Exception:
                pass
        if thread is not None:
            try:
                thread.join(timeout=2.0)
            except Exception:
                pass

    def _stop_server_early() -> None:
        """窗口已确定要关：让服务并行开始收尾，缩短旧进程持有互斥体的时间。"""
        server = running.get("server")
        if server is not None:
            try:
                server.should_exit = True
            except Exception:
                pass

    def _quit_from_tray() -> None:
        """托盘菜单「退出」：置退出标志并请求关闭主窗口（托盘线程调用）。

        不直接 window.destroy()——pywebview 的窗口方法不保证跨线程安全；
        PostMessage(WM_CLOSE) 让关闭事件回到 GUI 线程，quitting 标志保证
        _on_closing 直接放行，不再弹退出选择框。
        """
        state["quitting"] = True
        _stop_server_early()
        hwnd = _find_main_hwnd()
        if hwnd:
            ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        else:
            try:
                window.destroy()
            except Exception:
                pass

    def _hide_to_tray() -> None:
        """隐藏主窗口并弹一次「在后台运行」的托盘提示（不退出进程）。"""
        try:
            window.hide()
        except Exception:
            pass
        nid = tray_holder.get("nid")
        if nid is not None:
            try:
                nid.uFlags |= NIF_INFO
                nid.szInfo = "双击托盘图标恢复窗口；右键图标可打开或退出。"
                nid.szInfoTitle = f"{app_title()} 已在后台运行"
                nid.dwInfoFlags = NIIF_INFO
                ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
            except Exception:
                pass

    def _on_closing() -> bool:
        """返回 False = 阻止关闭（pywebview closing 事件语义）。"""
        if state["quitting"]:
            # 彻底退出前记住窗口几何（本分支覆盖托盘「退出」路径）
            _remember_window(window)
            return True
        # 设置页勾了「关闭窗口时直接缩到托盘」：不再弹三选一，直接隐藏。
        # 托盘不可用（图标缺失/线程失败）时不能隐藏——否则窗口没有入口恢复，
        # 退回三选一让用户选「彻底退出」。
        if _read_close_to_tray_pref() and tray_holder.get("nid") is not None:
            _hide_to_tray()
            return False
        choice = _ask_close_choice()
        if choice == 6:  # 是：彻底退出
            state["quitting"] = True
            _remember_window(window)
            _stop_server_early()
            _dispose_tray()
            return True
        if choice == 7:  # 否：缩到系统托盘
            _hide_to_tray()
            return False
        return False  # 取消：留在当前窗口

    window.events.closing += _on_closing
    _start_tray(static, tray_holder, {
        "open": _focus_existing_window,
        "quit": _quit_from_tray,
        "log": _log,
    })

    errors: list[BaseException] = []
    running: dict[str, object] = {}
    shown_at = _time.monotonic()

    def _bootstrap() -> None:
        # window.native 由 GUI 循环创建（实测约 0.5s 后才有值），等它就绪后
        # 把主窗口标题栏也刷成纸墨色；弹对话框时刷色早已完成。
        deadline = _time.monotonic() + 5
        while window.native is None and _time.monotonic() < deadline:
            _time.sleep(0.1)
        try:
            if window.native is not None:
                paint_caption(int(window.native.Handle.ToInt64()))
        except Exception:
            pass
        try:
            if window.native is not None:
                _install_no_history_nav(
                    int(window.native.Handle.ToInt64()),
                    on_theme_change=_THEME_REFRESH_EVENT.set,
                )
                _log("窗口过程已挂 APPCOMMAND 后退/前进吞并与主题重刷通知")
        except Exception as exc:  # noqa: BLE001
            # 吞不掉系统注入就降级：还有 app.js 哨兵、启动页自愈与导航看守。失败留痕——
            # 这条路径挂了，鼠标侧键与系统注入的后退就是真会导航的，不能再静默
            _log(f"APPCOMMAND 吞并挂载失败: {exc!r}")
        try:
            # 第一次真正加载引擎（重导入，约 2.4s）发生在动画已经可见之后
            from skysheep.cli.app import run_desktop_backend

            server, url = run_desktop_backend(str(app_dir()))
        except BaseException as exc:  # noqa: BLE001  失败页就地显示，关窗后再走弹框上报
            errors.append(exc)
            try:
                window.load_html(error_html(str(exc) or type(exc).__name__, str(log_path()),
                                             theme=wintheme.current_theme_mode()))
            except Exception:
                pass
            return
        # 服务就绪即登记地址：启动页自愈轮询拿到它才会跳回应用页（早于 load_url，
        # 就算切页失败/被手势打断，启动页每 0.4s 的轮询也会兜住）；同时打开导航
        # 闸门——此后一切不在应用地址上的文档导航都会被就地取消。
        splash_nav["url"] = url
        nav_gate["prefix"] = url.rstrip("/") + "/"
        nav_gate["open"] = True
        # 动画至少停留片刻，热启动时避免一闪而过
        _time.sleep(max(0.0, 0.8 - (_time.monotonic() - shown_at)))
        # 先登记再切页：切页失败（窗口被提前关掉）时外层收尾仍能停到服务
        running["server"] = server
        try:
            window.load_url(url)
        except Exception as exc:  # noqa: BLE001  窗口被用户提前关掉：无处可切，静默收场
            _log(f"切到应用页失败（启动页自愈与导航看监会接管）: {exc!r}")

        # 历史导航看守：后退手势/意外导航仍可能把窗口带回启动动画页或空白页。
        # 应用页里 app.js 的哨兵吞掉页面内的后退，这里是最后一道网：窗口不在
        # 应用地址就切回来。注意取址必须用 evaluate_js 读页面真实 location.href
        # ——pywebview 的 get_current_url 返回的是 SourceChanged 缓存的 self.url，
        # 跨文档导航（如手势滑回启动页）下会说谎。切回优先用页面内 JS 跳转
        # （绕开可能无响应的 load_url），低频轮询（2s 一次），窗口关闭即退出；
        # 连续两次不在应用页才切，防抖。
        def _guard_navigation() -> None:
            prefix = url.rstrip("/") + "/"
            strikes = 0
            errors = 0
            polls = 0
            while not state["quitting"]:
                _time.sleep(2.0)
                polls += 1
                try:
                    cur = window.evaluate_js("location.href") or ""
                except Exception:
                    errors += 1
                    if errors >= 30:
                        _log("导航看守连续取址失败，退出（窗口可能已销毁）")
                        return
                    continue
                errors = 0
                if cur.startswith(prefix):
                    strikes = 0
                    continue
                strikes += 1
                if strikes < 2:
                    continue
                strikes = 0
                _log(f"窗口被导航离应用页（{cur[:80] or '空地址'}），自动切回")
                try:
                    window.evaluate_js(f"location.replace('{url}')")
                except Exception:
                    try:
                        window.load_url(url)
                    except Exception:
                        return  # 窗口已关

        threading.Thread(target=_guard_navigation, name="skysheep-nav-guard", daemon=True).start()

        # 一键重启的桌面收尾钩子：走与托盘「退出」相同的路径（置 quitting、
        # 提前停服务、WM_CLOSE 回 GUI 线程关窗），保证窗口几何保存与托盘清理
        # 都不缺席；服务级退出由 backend.request_shutdown（_start_backend 注入）兜底。
        try:
            server.app.state.backend.restart_hook = _quit_from_tray
        except Exception:
            pass

        # 全局热键：默认 Ctrl+Alt+Space（可改键，ui.json 的 hotkey 偏好）
        # 唤起 + 剪贴板预填；页面就绪后再注册，on_trigger 经 evaluate_js 打进已加载的前端）
        def _hotkey_fire(text: str) -> None:
            import json as _json

            payload = _json.dumps(text or "", ensure_ascii=False)
            try:
                window.evaluate_js(
                    "window.__quickFocus && window.__quickFocus(" + payload + ")"
                )
            except Exception:
                pass

        _start_global_hotkey(window, _hotkey_fire)

    # 窗口图标启动序列：先统一彩色方块（任务栏第一帧即彩色、不闪线稿），
    # 看板线程首刷时 apply_window_icon 只把标题栏 SMALL 换成主题线稿
    icon = static / "skysheep.ico"
    # WebView2 用固定用户数据目录并关闭私有模式：默认私有模式每次启动都拿一个
    # 全新临时 profile，浏览器环境每次从零初始化（splash 首帧 2~3 秒的主要构成）；
    # 固定目录后 profile 复用，二次启动明显变快，cookie/localStorage 也随之持久化。
    # 临时 profile 目录原先还从不清理，每次启动都在 TEMP 漏一个（实测踩过）。
    # 单实例互斥体保证不会有两个进程同时使用同一个 profile 目录。
    webview.start(
        _bootstrap,
        private_mode=False,
        storage_path=str(_home_dir() / "webview"),
        icon=str(icon) if icon.exists() else None,
    )
    previewwindows.close_all()
    previewwindows.unregister()
    _dispose_tray()

    if errors:
        raise errors[0]
    server = running.get("server")
    if server is not None:
        server.should_exit = True
        # 等服务真正收完尾再退，不等的话 lifespan 收尾会被进程退出直接掐断。
        # 上限仍 1.5s：解释器/.NET 的收尾会拖住单实例互斥体好几秒，用户立刻
        # 重开就会被误报"已经在运行"（实测踩过）——收尾卡住也按上限硬退
        # （crash.flag 已在 backend.shutdown() 开头清除，截断不再留下误报）。
        thread = getattr(server, "uvicorn_thread", None)
        if thread is not None:
            try:
                thread.join(timeout=1.5)
            except RuntimeError:
                pass
        else:
            _time.sleep(1.5)
    _log("app exited normally")
    os._exit(0)


def _launch() -> int:
    """单实例检查通过后的正常启动（启动失败弹框上报）。"""
    try:
        code = _run_windowed()
        _log("app exited normally")
        return code
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        if code:
            _report_failure(f"{app_title()} 启动失败（退出码 {code}）")
        return code
    except BaseException:
        _report_failure(f"{app_title()} 启动失败")
        return 1


def main() -> int:
    # 打包 exe 的命令行入口：`SkySheep.exe cron run <task_id>` 直接执行定时任务
    # 后退出（Windows 任务计划程序导出的 /TR 就是它）。必须在单实例互斥体之前
    # 分流：计划任务要在应用未运行时也能跑，更不能把已在运行的桌面窗口聚上来。
    if len(sys.argv) > 1 and sys.argv[1] == "cron":
        from skysheep.cli.app import main as cli_main

        cli_main(sys.argv[1:])
        return 0
    _rotate_log()
    _ensure_streams()
    _setup_logging()
    _log(f"=== SkySheep desktop launch (pid {os.getpid()}) ===")
    _ensure_dpi_aware()

    if _acquire_single_instance():
        _write_pid_record()
        return _launch()

    # 互斥体被占：先看旧实例的窗口是否可用（含刚点过彻底退出的收尾场景）
    if _focus_existing_window():
        _log("already running; focused existing window")
        # 旧实例可能正在退出（窗口销毁要零点几秒）：聚焦后再观察一小会儿，
        # 窗口若消失就转入等待逻辑、正常启动新实例，否则用户会面对
        # "旧窗口关了、新窗口又没开"的空白。
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            time.sleep(0.25)
            if not _focus_existing_window():
                break
        else:
            return 0
        _log("focused window vanished; previous instance is exiting")

    # 没有可聚焦的窗口：两种可能。① 旧实例正在启动/收尾——等它让出互斥体；
    # ② 旧实例卡死（WebView2 初始化阻塞，进程握着锁却迟迟不出窗口）——
    # 它永远不会自己退出，继续等只会让用户反复双击、堆积僵尸进程，
    # 必须结束它并接管（2026-09-21 实测：一天内三次"双击打不开"）。
    _log("mutex held but no usable window; probing previous instance")
    _release_stale_mutex()
    if _wait_mutex_free(STALE_GRACE_SECONDS):
        _log("previous instance exited; launching fresh")
        _write_pid_record()
        return _launch()
    stale = _stale_holder_pid()
    if stale:
        _log(f"previous instance (pid {stale}) is unresponsive; taking over")
        _terminate_process(stale)
        if _wait_mutex_free(5.0):
            _log("stale instance terminated; launching fresh")
            _write_pid_record()
            return _launch()
        _log("stale instance did not release mutex in time")
    alert(
        f"{app_title()} 已经在运行了。\n\n"
        "请查看任务栏中已打开的窗口。\n\n"
        "（不同身份可各自运行一份，身份由环境变量 " + INSTANCE_ENV + " 指定。）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
