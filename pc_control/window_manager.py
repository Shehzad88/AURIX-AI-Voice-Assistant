"""Windows window discovery and focus operations using native accessibility handles."""

from __future__ import annotations

import ctypes
import os


class WindowManager:
    def _user32(self):
        if os.name != "nt":
            raise RuntimeError("Window management is available only on Windows.")
        return ctypes.windll.user32

    def visible_windows(self) -> list[str]:
        if os.name != "nt":
            return []
        user32 = self._user32()
        titles: list[str] = []
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def visit(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length:
                    title = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, title, length + 1)
                    if title.value.strip():
                        titles.append(title.value.strip())
            return True

        user32.EnumWindows(callback_type(visit), 0)
        return list(dict.fromkeys(titles))

    def focus(self, title_fragment: str) -> bool:
        if not os.name == "nt":
            return False
        target = str(title_fragment or "").casefold().strip()
        if not target:
            return False
        user32 = self._user32()
        matches = []
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def visit(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length:
                    title = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, title, length + 1)
                    if target in title.value.casefold():
                        matches.append(hwnd)
                        return False
            return True

        user32.EnumWindows(callback_type(visit), 0)
        if not matches:
            return False
        user32.ShowWindow(matches[0], 9)
        return bool(user32.SetForegroundWindow(matches[0]))

    def restore_active(self) -> bool:
        user32 = self._user32()
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, 9)
        return True

    def active_window_title(self) -> str:
        user32 = self._user32()
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        return title.value.strip()

