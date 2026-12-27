"""Finds open windows and brings one to the front (Windows only)."""
import ctypes
import os
import sys
import time
from typing import NamedTuple

SWITCH_TIME = 1.0       # seconds to wait for the window to come to the front
SETTLE_TIME = 0.05      # lets the window take the keyboard before the next step
# Store apps all share this program, so only the title tells them apart.
STORE_HOST = "applicationframehost.exe"


class OpenWindow(NamedTuple):
    handle: int
    program: str        # "discord.exe"
    title: str


def find(windows, program, title=""):
    """The frontmost window of a program whose title contains the given text."""
    for window in windows:
        if window.program.casefold() == program.casefold() \
                and title.casefold() in window.title.casefold():
            return window
    name = program.removesuffix(".exe")
    wanted = f"{name} window with “{title}” in its title" if title else f"{name} window"
    raise LookupError(f"No open {wanted} was found. If the program is only running by the "
                      "clock, open its window first.")


class Desktop:
    def __init__(self):
        self.api = _Api() if sys.platform == "win32" else None

    def windows(self):
        """Windows you could switch to, frontmost first."""
        return self.api.windows() if self.api else []

    def activate(self, program, title=""):
        window = find(self.windows(), program, title)
        if not self.api.activate(window.handle):
            raise OSError(f"Windows did not let {window.title} come to the front. If it runs "
                          "as administrator, this app has to as well.")
        time.sleep(SETTLE_TIME)


class _Api:
    """The Win32 calls."""

    def __init__(self):
        from ctypes import wintypes as w
        self.w = w
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.dwm = ctypes.WinDLL("dwmapi")
        self.Callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        for library, name, result, *args in (
                (self.user, "EnumWindows", w.BOOL, self.Callback, w.LPARAM),
                (self.user, "IsWindowVisible", w.BOOL, w.HWND),
                (self.user, "IsIconic", w.BOOL, w.HWND),
                (self.user, "GetWindowTextW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
                (self.user, "GetClassNameW", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
                (self.user, "GetWindowLongW", w.LONG, w.HWND, ctypes.c_int),
                (self.user, "GetWindowThreadProcessId", w.DWORD, w.HWND, ctypes.POINTER(w.DWORD)),
                (self.user, "ShowWindowAsync", w.BOOL, w.HWND, ctypes.c_int),
                (self.user, "SetForegroundWindow", w.BOOL, w.HWND),
                (self.user, "GetForegroundWindow", w.HWND),
                (self.user, "SendInput", w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_int),
                (self.kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD),
                (self.kernel, "CloseHandle", w.BOOL, w.HANDLE),
                (self.kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD,
                 w.LPWSTR, ctypes.POINTER(w.DWORD)),
                (self.dwm, "DwmGetWindowAttribute", ctypes.c_long, w.HWND, w.DWORD,
                 ctypes.c_void_p, w.DWORD)):
            function = getattr(library, name)
            function.restype, function.argtypes = result, args

    def windows(self):
        handles = []
        self.user.EnumWindows(self.Callback(lambda handle, _: handles.append(handle) or True), 0)
        found = []
        for handle in handles:
            title = self._text(self.user.GetWindowTextW, handle)
            if title and self._can_switch_to(handle):
                program = self._program(handle)
                if program:
                    found.append(OpenWindow(handle, program, title))
        return found

    def _text(self, function, handle):
        text = ctypes.create_unicode_buffer(512)
        function(handle, text, 512)
        return text.value

    def _can_switch_to(self, handle):
        if not self.user.IsWindowVisible(handle):
            return False
        if self.user.GetWindowLongW(handle, -20) & 0x80:            # WS_EX_TOOLWINDOW
            return False
        hidden = self.w.DWORD()     # set for suspended Store apps and other desktops
        self.dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(hidden), 4)     # DWMWA_CLOAKED
        return not hidden.value and self._text(self.user.GetClassNameW, handle) != "Progman"

    def _program(self, handle):
        pid = self.w.DWORD()
        self.user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        process = self.kernel.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
        if not process:
            return None
        try:
            path, size = ctypes.create_unicode_buffer(1024), self.w.DWORD(1024)
            if not self.kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                return None
            return path.value.rsplit("\\", 1)[-1]
        finally:
            self.kernel.CloseHandle(process)

    def activate(self, handle):
        if self.user.IsIconic(handle):
            self.user.ShowWindowAsync(handle, 9)        # SW_RESTORE
        # Windows only lets the program that got the latest input change the front
        # window. An empty mouse event, which does nothing else, makes that us.
        size = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28    # sizeof(INPUT)
        nothing = ctypes.create_string_buffer(size)
        end = time.monotonic() + SWITCH_TIME
        while self.user.GetForegroundWindow() != handle:
            if time.monotonic() > end:
                return False
            self.user.SendInput(1, nothing, size)
            self.user.SetForegroundWindow(handle)
            time.sleep(0.03)
        return True
