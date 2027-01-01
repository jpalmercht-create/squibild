"""Windows Print Screen helper for elevated (administrator) foreground windows.

Windows UIPI prevents non-elevated processes from receiving RegisterHotKey or
low-level keyboard hook events while an administrator window (such as an
installer or elevated prompt) is in the foreground. The Windows installer
registers a hidden per-user logon task that runs this helper elevated without a
UAC prompt.

The helper is the same Squibild.exe invoked with --printscreen-helper. It shows
no window, acts only when an elevated window is in front and Squibild is
running, and forwards capture requests over the existing single-instance IPC
pipe so the capture itself still runs non-elevated.
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from typing import Any

HELPER_ARG = "--printscreen-helper"
TASK_NAME = "Squibild Print Screen Helper"
MUTEX_NAME = "Local\\SquibildPrintScreenHelper"
ERROR_ALREADY_EXISTS = 183

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION = 20
TOKEN_INTEGRITY_LEVEL = 25
SECURITY_MANDATORY_HIGH_RID = 0x3000
SYNCHRONIZE = 0x00100000

VK_SNAPSHOT = 0x2C
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105


def _log(msg: str) -> None:
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Squibild", "logs")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "printscreen_helper.log")
        try:
            if os.path.getsize(path) > 256 * 1024:
                os.replace(path, path + ".1")
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def _configure_winapi() -> None:
    """Declare 64-bit pointer-sized Win32 signatures before calling them."""
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    a = ctypes.windll.advapi32
    P = ctypes.c_void_p
    D = ctypes.c_ulong
    I = ctypes.c_int

    def sig(lib, name, restype, *args):
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = list(args)

    sig(u, "GetForegroundWindow", P)
    sig(u, "GetWindowThreadProcessId", D, P, P)
    sig(u, "GetAsyncKeyState", ctypes.c_short, I)
    sig(u, "UnhookWindowsHookEx", I, P)
    sig(k, "OpenProcess", P, D, I, D)
    sig(k, "CloseHandle", I, P)
    sig(k, "CreateMutexW", P, P, I, ctypes.c_wchar_p)
    sig(k, "OpenMutexW", P, D, I, ctypes.c_wchar_p)
    sig(k, "GetModuleHandleW", P, ctypes.c_wchar_p)
    sig(k, "GetLastError", D)
    sig(k, "GetCurrentProcess", P)
    sig(a, "OpenProcessToken", I, P, D, P)
    sig(a, "GetTokenInformation", I, P, I, P, D, P)
    sig(a, "GetSidSubAuthorityCount", P, P)
    sig(a, "GetSidSubAuthority", P, P, D)
    sig(a, "ConvertStringSecurityDescriptorToSecurityDescriptorW", I, ctypes.c_wchar_p, D, P, P)


def is_process_elevated(kernel32: Any = None, advapi32: Any = None) -> bool:
    """Return True when the current process is running elevated."""
    if kernel32 is None:
        if sys.platform != "win32":
            return False
        kernel32 = ctypes.windll.kernel32
        advapi32 = ctypes.windll.advapi32
    htok = ctypes.c_void_p()
    try:
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(htok)):
            return False
        elev = ctypes.c_ulong(0)
        ret = ctypes.c_ulong(0)
        if advapi32.GetTokenInformation(htok, TOKEN_ELEVATION, ctypes.byref(elev),
                                        ctypes.sizeof(elev), ctypes.byref(ret)):
            return bool(elev.value)
        return False
    except Exception:
        return False
    finally:
        if htok.value:
            kernel32.CloseHandle(htok)


def foreground_window_is_elevated(user32: Any = None, kernel32: Any = None, advapi32: Any = None) -> bool:
    """Return True when the foreground window belongs to an elevated process."""
    if user32 is None:
        if sys.platform != "win32":
            return False
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        advapi32 = ctypes.windll.advapi32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return False
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return True
    htok = ctypes.c_void_p()
    try:
        if not advapi32.OpenProcessToken(hproc, TOKEN_QUERY, ctypes.byref(htok)):
            return True
        try:
            elev = ctypes.c_ulong(0)
            ret = ctypes.c_ulong(0)
            if advapi32.GetTokenInformation(htok, TOKEN_ELEVATION, ctypes.byref(elev),
                                            ctypes.sizeof(elev), ctypes.byref(ret)) and elev.value:
                return True
            size = ctypes.c_ulong(0)
            advapi32.GetTokenInformation(htok, TOKEN_INTEGRITY_LEVEL, None, 0, ctypes.byref(size))
            if size.value:
                buf = ctypes.create_string_buffer(size.value)
                if advapi32.GetTokenInformation(htok, TOKEN_INTEGRITY_LEVEL, buf, size.value, ctypes.byref(ret)):
                    sid = ctypes.c_void_p.from_buffer(buf).value
                    if sid:
                        cnt = advapi32.GetSidSubAuthorityCount(ctypes.c_void_p(sid))
                        n = ctypes.c_ubyte.from_address(cnt).value if cnt else 0
                        if n:
                            rid_ptr = advapi32.GetSidSubAuthority(ctypes.c_void_p(sid), n - 1)
                            rid = ctypes.c_ulong.from_address(rid_ptr).value
                            if rid >= SECURITY_MANDATORY_HIGH_RID:
                                return True
            return False
        finally:
            kernel32.CloseHandle(htok)
    finally:
        kernel32.CloseHandle(hproc)


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", ctypes.c_ulong),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", ctypes.c_int),
    ]


_HELPER_MUTEX_HANDLE = None


def _create_helper_mutex(kernel32) -> None:
    global _HELPER_MUTEX_HANDLE
    sa = None
    try:
        advapi32 = ctypes.windll.advapi32
        sd = ctypes.c_void_p()
        if advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            "D:(A;;GA;;;WD)S:(ML;;NW;;;LW)", 1, ctypes.byref(sd), None
        ):
            sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), sd, 0)
    except Exception:
        sa = None
    _HELPER_MUTEX_HANDLE = kernel32.CreateMutexW(
        ctypes.byref(sa) if sa is not None else None, False, MUTEX_NAME
    )


def helper_is_running(kernel32: Any = None) -> bool:
    """Return True when the elevated helper mutex exists."""
    if kernel32 is None:
        if sys.platform != "win32":
            return False
        kernel32 = ctypes.windll.kernel32
    try:
        kernel32.SetLastError(0)
        h = kernel32.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
        if h:
            kernel32.CloseHandle(h)
            return True
        return kernel32.GetLastError() == 5
    except Exception:
        return False


def start_helper_if_needed() -> None:
    """Start the installer's scheduled helper task in the background if not running."""
    if sys.platform != "win32":
        return
    import threading

    def _work():
        try:
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenMutexW.restype = ctypes.c_void_p
            k.OpenMutexW.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_wchar_p]
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            h = k.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
            if h:
                k.CloseHandle(h)
                return
            if ctypes.get_last_error() == 5:
                return
            import subprocess
            exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "schtasks.exe")
            subprocess.run(
                [exe, "/Run", "/TN", TASK_NAME],
                timeout=10,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
            )
        except Exception:
            pass

    threading.Thread(target=_work, daemon=True, name="squibild-ps-helper-start").start()


def _read_user_settings() -> tuple[bool, str]:
    try:
        from .config import Settings
        s = Settings.load()
        shortcut = (getattr(s, "capture_shortcut", "") or "Print").strip()
        enabled = bool(getattr(s, "use_print_screen", True)) and bool(shortcut)
        return enabled, shortcut
    except Exception:
        return True, "Print"


def _ipc_server_exists(name: str) -> bool:
    try:
        names = os.listdir("\\\\.\\pipe\\")
        return name.lower() in (n.lower() for n in names)
    except Exception:
        return True


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.c_ulong),
        ("scanCode", ctypes.c_ulong),
        ("flags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


def run_helper() -> int:
    """Entry point for Squibild.exe --printscreen-helper."""
    if sys.platform != "win32":
        return 0
    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32
    _configure_winapi()
    _create_helper_mutex(kernel32)
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        return 0
    if not is_process_elevated():
        _log("helper started without elevation; exiting")
        return 0

    from .qt import QApplication, QTimer, qt_exec

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)

    state = {"last": 0.0, "elevated_cache": (0.0, False)}

    def elevated_foreground() -> bool:
        now = time.monotonic()
        t, val = state["elevated_cache"]
        if now - t > 0.15:
            val = foreground_window_is_elevated()
            state["elevated_cache"] = (now, val)
        return val

    def mods_match(mods: int) -> bool:
        def down(vk):
            return bool(user32.GetAsyncKeyState(vk) & 0x8000)
        from .win_hotkey import MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN
        want = (
            bool(mods & MOD_CONTROL),
            bool(mods & MOD_SHIFT),
            bool(mods & MOD_ALT),
            bool(mods & MOD_WIN),
        )
        have = (down(0x11), down(0x10), down(0x12), down(0x5B) or down(0x5C))
        return want == have

    def trigger():
        from .ipc import default_server_name, encode_message, send_to_running_instance
        if not _ipc_server_exists(default_server_name()):
            return
        enabled, _shortcut = _read_user_settings()
        if not enabled:
            return
        try:
            ok = send_to_running_instance(encode_message("region", 0))
            _log(f"Print Screen over elevated window forwarded: {ok}")
        except Exception as exc:
            _log(f"forward failed: {type(exc).__name__}: {exc}")

    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]

    def _proc(nCode, wParam, lParam):
        try:
            if nCode == 0 and wParam in (WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP):
                kb = _KBDLLHOOKSTRUCT.from_address(lParam)
                if kb.vkCode == VK_SNAPSHOT and elevated_foreground():
                    enabled, shortcut = _read_user_settings()
                    from .win_hotkey import parse_shortcut_to_win32
                    from .ipc import default_server_name
                    mods, vk = parse_shortcut_to_win32(shortcut)
                    if (
                        enabled
                        and vk == VK_SNAPSHOT
                        and mods_match(mods)
                        and _ipc_server_exists(default_server_name())
                    ):
                        if wParam in (WM_KEYUP, WM_SYSKEYUP):
                            now = time.monotonic()
                            if now - state["last"] > 0.4:
                                state["last"] = now
                                QTimer.singleShot(0, trigger)
                        return 1
        except Exception as exc:
            _log(f"hook error: {type(exc).__name__}: {exc}")
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    callback = HOOKPROC(_proc)
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, ctypes.c_ulong]
    hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, callback, kernel32.GetModuleHandleW(None), 0)
    if not hook:
        _log(f"could not install keyboard hook (error {kernel32.GetLastError()})")
        return 1
    app._squibild_hook_cb = callback
    _log("helper started (elevated), keyboard hook installed")
    rc = int(qt_exec(app))
    user32.UnhookWindowsHookEx(ctypes.c_void_p(hook))
    return rc
