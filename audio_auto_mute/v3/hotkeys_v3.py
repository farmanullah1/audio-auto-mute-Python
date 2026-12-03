"""
v3 Hotkey Manager - Global hotkey registration using Win32 API.
Placeholder implementation for Phase 0.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import wintypes

logger = logging.getLogger(__name__)

# Win32 constants
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Virtual key codes
VK_M = 0x4D
VK_U = 0x55
VK_S = 0x53
VK_B = 0x42


class HotkeyManagerV3:
    """
    Manages global hotkeys using Win32 RegisterHotKey/UnregisterHotKey.
    Runs a message loop in a background thread.
    """

    _instance: HotkeyManagerV3 | None = None
    _lock = threading.Lock()

    def __new__(cls) -> HotkeyManagerV3:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        self._hotkeys: dict[str, dict] = {}
        self._next_id = 1
        self._thread: threading.Thread | None = None
        self._running = False
        self._hwnd = None
        self._window_class = None

        # Create hidden window for message loop
        self._create_window()

    def _create_window(self) -> None:
        """Create a hidden window to receive hotkey messages."""
        try:
            # Register window class
            wc = wintypes.WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(wc)
            wc.lpfnWndProc = self._wnd_proc
            wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
            wc.lpszClassName = "AudioAutoMuteHotkeyWindow"

            atom = ctypes.windll.user32.RegisterClassExW(ctypes.byref(wc))
            if not atom:
                raise ctypes.WinError()

            self._window_class = wc

            # Create window
            self._hwnd = ctypes.windll.user32.CreateWindowExW(
                0,
                wc.lpszClassName,
                "AudioAutoMuteHotkeyWindow",
                0, 0, 0, 0, 0,
                wintypes.HWND_MESSAGE,  # Message-only window
                None,
                wc.hInstance,
                None
            )

            if not self._hwnd:
                raise ctypes.WinError()

            logger.debug("Hotkey window created: %s", self._hwnd)

        except Exception as e:
            logger.error("Failed to create hotkey window: %s", e)
            self._hwnd = None

    def _wnd_proc(self, hwnd: wintypes.HWND, msg: wintypes.UINT,
                  wparam: wintypes.WPARAM, lparam: wintypes.LPARAM) -> wintypes.LRESULT:
        """Window procedure to handle hotkey messages."""
        if msg == WM_HOTKEY:
            hotkey_id = wparam
            for action, data in self._hotkeys.items():
                if data["id"] == hotkey_id:
                    callback = data["callback"]
                    if callback:
                        try:
                            callback()
                        except Exception as e:
                            logger.error("Hotkey callback error for %s: %s", action, e)
                    break
        return ctypes.windll.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _parse_hotkey(self, hotkey_str: str) -> tuple[int, int]:
        """
        Parse hotkey string like 'win+alt+m' into (modifiers, vk_code).
        Returns (modifiers, virtual_key).
        """
        hotkey_str = hotkey_str.lower().replace(" ", "")
        parts = hotkey_str.split("+")

        modifiers = 0
        vk_code = 0

        for part in parts:
            if part in ("win", "windows", "super"):
                modifiers |= MOD_WIN
            elif part == "alt":
                modifiers |= MOD_ALT
            elif part in ("ctrl", "control"):
                modifiers |= MOD_CONTROL
            elif part == "shift":
                modifiers |= MOD_SHIFT
            elif len(part) == 1 and part.isalpha():
                vk_code = ord(part.upper())
            elif part.startswith("vk_"):
                try:
                    vk_code = int(part[3:], 16)
                except ValueError:
                    pass

        return modifiers | MOD_NOREPEAT, vk_code

    def register_hotkey(self, action: str, hotkey_str: str, callback: Callable) -> bool:
        """
        Register a global hotkey.
        action: unique identifier for the hotkey
        hotkey_str: string like 'win+alt+m'
        callback: function to call when hotkey is pressed
        """
        if not self._hwnd:
            logger.error("Cannot register hotkey: window not created")
            return False

        modifiers, vk_code = self._parse_hotkey(hotkey_str)
        if vk_code == 0:
            logger.error("Invalid hotkey: %s", hotkey_str)
            return False

        hotkey_id = self._next_id
        self._next_id += 1

        # Unregister existing hotkey with same action
        if action in self._hotkeys:
            self.unregister_hotkey(action)

        # Register with Windows
        result = ctypes.windll.user32.RegisterHotKey(
            self._hwnd,
            hotkey_id,
            modifiers,
            vk_code
        )

        if not result:
            error = ctypes.GetLastError()
            logger.error("Failed to register hotkey %s (id=%d): error %d", hotkey_str, hotkey_id, error)
            return False

        self._hotkeys[action] = {
            "id": hotkey_id,
            "hotkey_str": hotkey_str,
            "modifiers": modifiers,
            "vk_code": vk_code,
            "callback": callback,
        }

        logger.info("Registered hotkey: %s -> %s (id=%d)", action, hotkey_str, hotkey_id)
        return True

    def unregister_hotkey(self, action: str) -> bool:
        """Unregister a hotkey by action name."""
        if action not in self._hotkeys:
            return False

        data = self._hotkeys[action]
        result = ctypes.windll.user32.UnregisterHotKey(self._hwnd, data["id"])
        if not result:
            logger.warning("Failed to unregister hotkey %s: error %d", action, ctypes.GetLastError())

        del self._hotkeys[action]
        logger.info("Unregistered hotkey: %s", action)
        return True

    def unregister_all(self) -> None:
        """Unregister all hotkeys."""
        for action in list(self._hotkeys.keys()):
            self.unregister_hotkey(action)

    def start(self) -> None:
        """Start the message loop in a background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._message_loop, daemon=True)
        self._thread.start()
        logger.info("Hotkey message loop started")

    def _message_loop(self) -> None:
        """Message loop to process hotkey messages."""
        msg = wintypes.MSG()
        while self._running:
            result = ctypes.windll.user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
            if result == 0:  # WM_QUIT
                break
            elif result == -1:  # Error
                logger.error("GetMessage error: %d", ctypes.GetLastError())
                break
            else:
                ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
                ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))

    def stop(self) -> None:
        """Stop the message loop and unregister all hotkeys."""
        self._running = False
        self.unregister_all()

        if self._hwnd:
            ctypes.windll.user32.PostMessageW(self._hwnd, 0x0012, 0, 0)  # WM_QUIT

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        if self._hwnd:
            ctypes.windll.user32.DestroyWindow(self._hwnd)
            self._hwnd = None

        if self._window_class:
            ctypes.windll.user32.UnregisterClassW(
                self._window_class.lpszClassName,
                self._window_class.hInstance
            )
            self._window_class = None

        logger.info("Hotkey manager stopped")

    def is_running(self) -> bool:
        return self._running

    def get_registered_hotkeys(self) -> dict[str, str]:
        """Get dictionary of registered hotkeys."""
        return {action: data["hotkey_str"] for action, data in self._hotkeys.items()}


# Default hotkey definitions
DEFAULT_HOTKEYS = {
    "mute": "win+alt+m",
    "unmute": "win+alt+u",
    "show_dashboard": "win+alt+s",
    "battery_toast": "win+alt+b",
}


def create_hotkey_manager() -> HotkeyManagerV3:
    """Factory function to create hotkey manager."""
    return HotkeyManagerV3()
