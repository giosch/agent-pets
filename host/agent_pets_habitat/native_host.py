"""Operating-system primitives used by the installed companion."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


def target():
    machine = platform.machine().lower()
    if sys.platform == "darwin" and machine == "arm64" and int(platform.mac_ver()[0].split(".")[0]) >= 15:
        return "macos-arm64"
    if sys.platform == "win32" and machine == "amd64" and sys.getwindowsversion().build >= 22000:
        return "windows-x64"
    if sys.platform == "linux" and machine == "x86_64" and "microsoft" not in platform.release().lower():
        distro = platform.freedesktop_os_release()
        if distro.get("ID") == "ubuntu" and distro.get("VERSION_ID") == "26.04":
            return "ubuntu-26.04-x64"
    raise RuntimeError("The installed companion requires Windows 11 x64, Ubuntu Desktop 26.04 x64, or Apple-silicon macOS 15+")


def venv_python(release):
    return release / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


@contextmanager
def file_lock(path, blocking=True):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except PermissionError as error:
                    if not blocking:
                        raise BlockingIOError("Companion lock is held") from error
                    time.sleep(.025)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield  # Closing the descriptor releases the lock, including on process exit.


def windows_epoch():
    # WTS returns the interactive session's logon time for both the hook and
    # the scheduled task. Token authentication IDs may differ between the two.
    from ctypes import wintypes as w
    class SessionInfo(ctypes.Structure):
        _fields_ = [("state", w.DWORD), ("session", w.DWORD), ("counts", w.DWORD * 6),
                    ("station", w.WCHAR * 32), ("domain", w.WCHAR * 17), ("user", w.WCHAR * 21),
                    ("connect", ctypes.c_longlong), ("disconnect", ctypes.c_longlong),
                    ("input", ctypes.c_longlong), ("logon", ctypes.c_longlong), ("current", ctypes.c_longlong)]
    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    data = ctypes.POINTER(SessionInfo)()
    size = w.DWORD()
    if not wts.WTSQuerySessionInformationW(None, -1, 24, ctypes.byref(data), ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if size.value < ctypes.sizeof(SessionInfo) or not data.contents.session or not data.contents.logon:
            raise RuntimeError("An interactive Windows sign-in is required")
        return f"{data.contents.session}:{data.contents.logon}"
    finally:
        wts.WTSFreeMemory(data)


def desktop_epoch():
    if os.name == "nt":
        return windows_epoch()
    def property_of(*args):
        return subprocess.check_output(["loginctl", *args, "--value"], text=True, timeout=.6).strip()
    session = property_of("show-user", str(os.getuid()), "-p", "Display")
    if not session or property_of("show-session", session, "-p", "Type") not in {"wayland", "x11"}:
        raise RuntimeError("Sign in to Ubuntu Desktop to start the companion")
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    return f"{boot}:{session}"


def awake_windows():
    ticks = ctypes.c_uint64()
    if not ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(ticks)):
        raise ctypes.WinError()
    return ticks.value / 10_000_000
