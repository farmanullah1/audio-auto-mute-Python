"""
Global hotkey manager for Audio Auto-Mute Guardian.
Uses Win32 RegisterHotKey/UnregisterHotKey for system-wide hotkeys.
"""
import logging
import threading
import ctypes
from ctypes import wintypes
from typing import Dict, Callable, Optional, List
from dataclasses import dataclass

from ..config import get_settings_manager

logger = logging.getLogger(__name__)

# Win32 constants
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
HWND_MESSAGE = -3  # Constant for message-only window

# Virtual key codes
VK_KEYS = {
    'a': 0x41, 'b': 0x42, 'c': 0x43, 'd': 0x44, 'e': 0x45, 'f': 0x46,
    'g': 0x47, 'h': 0x48, 'i': 0x49, 'j': 0x4A, 'k': 0x4B, 'l': 0x4C,
    'm': 0x4D, 'n': 0x4E, 'o': 0x4F, 'p': 0x50, 'q': 0x51, 'r': 0x52,
    's': 0x53, 't': 0x54, 'u': 0x55, 'v': 0x56, 'w': 0x57, 'x': 0x58,
    'y': 0x59, 'z': 0x5A,
    '0': 0x30, '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34,
    '5': 0x35, '6': 0x36, '7': 0x37, '8': 0x38, '9': 0x39,
    'f1': 0x70, 'f2': 0x71, 'f3': 0x72, 'f4': 0x73, 'f5': 0x74,
    'f6': 0x75, 'f7': 0x76, 'f8': 0x77, 'f9': 0x78, 'f10': 0x79,
    'f11': 0x7A, 'f12': 0x7B,
}

# Modifier flags
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# WNDCLASSEXW structure (not in ctypes.wintypes on newer Python)
class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HCURSOR),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]

# Window procedure type - use c_longlong for 64-bit WPARAM/LPARAM
# On 64-bit Windows, WPARAM and LPARAM are 64-bit (unsigned long long)
WPARAM = ctypes.c_ulonglong
LPARAM = ctypes.c_longlong
LRESULT = ctypes.c_longlong

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)


@dataclass
class HotkeyAction:
    """Represents a registered hotkey."""
    id: int
    name: str
    key: str
    modifiers: int
    callback: Callable
    enabled: bool = True


class HotkeyManager:
    """
    Manages global hotkeys using Win32 RegisterHotKey.
    Runs message loop in a background thread.
    """

    _instance: Optional["HotkeyManager"] = None

    def __new__(cls, *args, **kwargs) -> "HotkeyManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        self._hotkeys: Dict[int, HotkeyAction] = {}
        self._next_id = 1
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._hwnd = 0
        self._msg_loop_ready = threading.Event()

        # Load default hotkeys from settings
        self._load_hotkeys()

    def _load_hotkeys(self) -> None:
        """Load hotkey definitions from settings."""
        settings = get_settings_manager()
        hotkeys = settings.get("hotkeys", {
            "mute": "win+alt+m",
            "unmute": "win+alt+u",
            "show_dashboard": "win+alt+s",
            "battery_toast": "win+alt+b",
        })
        self._hotkey_definitions = hotkeys

    def _parse_hotkey(self, hotkey_str: str) -> tuple:
        """Parse hotkey string like 'win+alt+m' into (vk, modifiers)."""
        parts = hotkey_str.lower().split('+')
        modifiers = 0
        key = None

        for part in parts:
            part = part.strip()
            if part in ('win', 'windows'):
                modifiers |= MOD_WIN
            elif part == 'alt':
                modifiers |= MOD_ALT
            elif part in ('ctrl', 'control'):
                modifiers |= MOD_CONTROL
            elif part == 'shift':
                modifiers |= MOD_SHIFT
            elif part in VK_KEYS:
                key = VK_KEYS[part]
            elif len(part) == 1 and part in VK_KEYS:
                key = VK_KEYS[part]

        return key, modifiers

    def register_hotkey(
        self,
        name: str,
        hotkey_str: str,
        callback: Callable,
        enabled: bool = True
    ) -> bool:
        """Register a global hotkey."""
        key, modifiers = self._parse_hotkey(hotkey_str)
        if key is None:
            logger.warning("Invalid hotkey: %s", hotkey_str)
            return False

        hotkey_id = self._next_id
        self._next_id += 1

        action = HotkeyAction(
            id=hotkey_id,
            name=name,
            key=hotkey_str,
            modifiers=modifiers,
            callback=callback,
            enabled=enabled
        )

        if not self._running:
            self.start()

        # Register with Windows
        if self._hwnd:
            result = ctypes.windll.user32.RegisterHotKey(
                self._hwnd, hotkey_id, modifiers | MOD_NOREPEAT, key
            )
            if result == 0:
                error = ctypes.GetLastError()
                logger.error("Failed to register hotkey %s (id=%d): error=%d",
                           hotkey_str, hotkey_id, error)
                return False

        self._hotkeys[hotkey_id] = action
        logger.info("Registered hotkey: %s (id=%d, vk=0x%02X, mods=0x%X)",
                    name, hotkey_id, key, modifiers)
        return True

    def unregister_hotkey(self, name: str) -> bool:
        """Unregister a hotkey by name."""
        for hid, action in list(self._hotkeys.items()):
            if action.name == name:
                if self._hwnd:
                    ctypes.windll.user32.UnregisterHotKey(self._hwnd, hid)
                del self._hotkeys[hid]
                logger.info("Unregistered hotkey: %s", name)
                return True
        return False

    def unregister_all(self) -> None:
        """Unregister all hotkeys."""
        for hid in list(self._hotkeys.keys()):
            if self._hwnd:
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, hid)
        self._hotkeys.clear()
        logger.info("Unregistered all hotkeys")

    def set_enabled(self, name: str, enabled: bool) -> bool:
        """Enable/disable a hotkey."""
        for action in self._hotkeys.values():
            if action.name == name:
                action.enabled = enabled
                return True
        return False

    def start(self) -> None:
        """Start the hotkey message loop in a background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._message_loop, daemon=True)
        self._thread.start()
        self._msg_loop_ready.wait(timeout=2.0)
        logger.info("Hotkey manager started")

    def stop(self) -> None:
        """Stop the hotkey manager."""
        self._running = False
        self.unregister_all()

        # Post quit message to break message loop
        if self._hwnd:
            ctypes.windll.user32.PostMessageW(self._hwnd, 0x0012, 0, 0)  # WM_QUIT

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

        self._hwnd = 0
        logger.info("Hotkey manager stopped")

    def _message_loop(self) -> None:
        """Windows message loop for hotkey processing."""
        # Create a hidden window for message processing
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        # Create WNDPROC callback and get its function pointer
        self._wnd_proc_callback = WNDPROC(self._wnd_proc)
        wc.lpfnWndProc = ctypes.cast(self._wnd_proc_callback, ctypes.c_void_p)
        wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
        wc.lpszClassName = "AudioAutoMuteHotkeyWindow"

        # Try to unregister any existing class first
        hInstance = wc.hInstance
        ctypes.windll.user32.UnregisterClassW(wc.lpszClassName, wintypes.HINSTANCE(hInstance))

        atom = ctypes.windll.user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            error = ctypes.GetLastError()
            logger.error("Failed to register window class: error=%d", error)
            self._msg_loop_ready.set()
            return

        self._hwnd = ctypes.windll.user32.CreateWindowExW(
            0, wc.lpszClassName, "AudioAutoMuteHotkeys",
            0, 0, 0, 0, 0,
            wintypes.HWND(HWND_MESSAGE), None, wintypes.HINSTANCE(hInstance), None
        )

        if not self._hwnd:
            error = ctypes.GetLastError()
            logger.error("Failed to create message window: error=%d", error)
            self._msg_loop_ready.set()
            return

        # Register all hotkeys (unregister any existing first)
        for hid, action in self._hotkeys.items():
            if action.enabled:
                key, mods = self._parse_hotkey(action.key)
                # Unregister any existing hotkey with this ID
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, hid)
                result = ctypes.windll.user32.RegisterHotKey(
                    self._hwnd, hid, action.modifiers | MOD_NOREPEAT, key
                )
                if not result:
                    error = ctypes.GetLastError()
                    if error == 1408:  # ERROR_HOTKEY_ALREADY_REGISTERED
                        logger.warning("Hotkey %s (id=%d) already registered by another process, skipping",
                                       action.key, hid)
                    else:
                        logger.error("Failed to register hotkey %s (id=%d): error=%d",
                                   action.key, hid, error)

        self._msg_loop_ready.set()

        # Message loop
        msg = wintypes.MSG()
        while self._running:
            result = ctypes.windll.user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
            if result <= 0:
                break

            if msg.message == WM_HOTKEY:
                hid = msg.wParam
                if hid in self._hotkeys:
                    action = self._hotkeys[hid]
                    if action.enabled:
                        try:
                            action.callback()
                        except Exception as e:
                            logger.error("Hotkey callback error for %s: %s",
                                       action.name, e)

            ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
            ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))

        # Cleanup
        ctypes.windll.user32.DestroyWindow(self._hwnd)
        hInstance = wc.hInstance
        ctypes.windll.user32.UnregisterClassW(wc.lpszClassName, wintypes.HINSTANCE(hInstance))
        self._hwnd = 0

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        """Window procedure (minimal)."""
        return ctypes.windll.user32.DefWindowProcW(
            wintypes.HWND(hwnd), wintypes.UINT(msg), WPARAM(wparam), LPARAM(lparam)
        )

    def is_running(self) -> bool:
        return self._running

    def get_registered_hotkeys(self) -> List[Dict]:
        """Get list of registered hotkeys for display."""
        return [
            {
                "name": action.name,
                "key": action.key,
                "enabled": action.enabled,
            }
            for action in self._hotkeys.values()
        ]


# Default hotkey definitions
DEFAULT_HOTKEYS = {
    "mute": "win+alt+m",
    "unmute": "win+alt+u",
    "show_dashboard": "win+alt+s",
    "battery_toast": "win+alt+b",
}


def create_hotkey_manager() -> HotkeyManager:
    """Factory function to create hotkey manager."""
    return HotkeyManager()