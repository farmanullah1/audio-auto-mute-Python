"""
Theme management for Audio Auto-Mute Guardian GUI.
Auto-detects Windows system theme (dark/light) and applies appropriate colors.
"""
import sys
import logging
from typing import Dict, Optional, Literal
from enum import Enum

try:
    import darkdetect
    HAS_DARKDETECT = True
except ImportError:
    HAS_DARKDETECT = False

try:
    import ctypes
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

logger = logging.getLogger(__name__)


class ThemeMode(Enum):
    LIGHT = "light"
    DARK = "dark"
    AUTO = "auto"


class ThemeManager:
    """
    Manages application theming with automatic dark/light detection.
    Uses darkdetect library with Win32 fallback for Windows.
    """

    _instance: Optional["ThemeManager"] = None

    def __new__(cls) -> "ThemeManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._mode: ThemeMode = ThemeMode.AUTO
        self._current_theme: Literal["light", "dark"] = "light"
        self._listeners: list = []
        self._colors: Dict[str, str] = {}
        self._detect_system_theme()
        self._build_color_palette()

    def _detect_system_theme(self) -> None:
        """Detect the current Windows system theme."""
        if self._mode == ThemeMode.AUTO:
            if HAS_DARKDETECT:
                try:
                    system_theme = darkdetect.theme()
                    if system_theme:
                        self._current_theme = system_theme.lower()
                        logger.debug("Detected system theme via darkdetect: %s", self._current_theme)
                        return
                except Exception as e:
                    logger.debug("darkdetect failed: %s", e)

            if HAS_WIN32 and sys.platform == "win32":
                try:
                    self._current_theme = self._get_windows_theme()
                    logger.debug("Detected system theme via Win32: %s", self._current_theme)
                    return
                except Exception as e:
                    logger.debug("Win32 theme detection failed: %s", e)

            self._current_theme = "light"
            logger.debug("Defaulting to light theme")

    def _get_windows_theme(self) -> Literal["light", "dark"]:
        """Get Windows theme via registry (Win32 API)."""
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if value == 1 else "dark"
        except Exception:
            pass

        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if hwnd:
                is_dark = ctypes.windll.dwmapi.DwmGetWindowAttribute(
                    hwnd, 20, ctypes.byref(ctypes.c_int()), 4
                )
                if is_dark == 0:
                    return "dark"
        except Exception:
            pass

        return "light"

    def _build_color_palette(self) -> None:
        """Build color palette based on current theme."""
        if self._current_theme == "dark":
            self._colors = {
                "bg_primary": "#1e1e1e",
                "bg_secondary": "#252526",
                "bg_tertiary": "#2d2d2d",
                "bg_hover": "#3c3c3c",
                "bg_selected": "#094771",
                "fg_primary": "#d4d4d4",
                "fg_secondary": "#969696",
                "fg_muted": "#6a6a6a",
                "accent_blue": "#007acc",
                "accent_blue_hover": "#005a9e",
                "accent_green": "#4ec9b0",
                "accent_red": "#f44747",
                "accent_yellow": "#dcdcaa",
                "accent_orange": "#ce9178",
                "border": "#3c3c3c",
                "border_focus": "#007acc",
                "chart_grid": "#3c3c3c",
                "chart_bg": "#1e1e1e",
                "tooltip_bg": "#2d2d2d",
                "tooltip_fg": "#d4d4d4",
                "scrollbar_bg": "#2d2d2d",
                "scrollbar_thumb": "#4a4a4a",
                "scrollbar_hover": "#5a5a5a",
            }
        else:
            self._colors = {
                "bg_primary": "#ffffff",
                "bg_secondary": "#f3f3f3",
                "bg_tertiary": "#e8e8e8",
                "bg_hover": "#e0e0e0",
                "bg_selected": "#cce8ff",
                "fg_primary": "#1e1e1e",
                "fg_secondary": "#4a4a4a",
                "fg_muted": "#888888",
                "accent_blue": "#0078d4",
                "accent_blue_hover": "#005a9e",
                "accent_green": "#107c10",
                "accent_red": "#d13438",
                "accent_yellow": "#ffb900",
                "accent_orange": "#d83b01",
                "border": "#d0d0d0",
                "border_focus": "#0078d4",
                "chart_grid": "#e0e0e0",
                "chart_bg": "#ffffff",
                "tooltip_bg": "#ffffe1",
                "tooltip_fg": "#1e1e1e",
                "scrollbar_bg": "#f3f3f3",
                "scrollbar_thumb": "#c0c0c0",
                "scrollbar_hover": "#a0a0a0",
            }

    @property
    def current_theme(self) -> Literal["light", "dark"]:
        return self._current_theme

    @property
    def is_dark(self) -> bool:
        return self._current_theme == "dark"

    @property
    def colors(self) -> Dict[str, str]:
        return self._colors.copy()

    def get_color(self, key: str, default: str = "#000000") -> str:
        return self._colors.get(key, default)

    def set_mode(self, mode: ThemeMode) -> None:
        self._mode = mode
        self._detect_system_theme()
        self._build_color_palette()
        self._notify_listeners()

    def refresh(self) -> None:
        """Refresh theme detection (call when system theme changes)."""
        old_theme = self._current_theme
        self._detect_system_theme()
        if old_theme != self._current_theme:
            self._build_color_palette()
            self._notify_listeners()

    def add_listener(self, callback) -> None:
        self._listeners.append(callback)

    def remove_listener(self, callback) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify_listeners(self) -> None:
        for callback in self._listeners:
            try:
                callback(self._current_theme)
            except Exception as e:
                logger.debug("Theme listener error: %s", e)

    def apply_to_tkinter(self, root) -> None:
        """Apply theme colors to tkinter root and ttk styles."""
        try:
            import tkinter as tk
            from tkinter import ttk

            bg = self.get_color("bg_primary")
            fg = self.get_color("fg_primary")
            select_bg = self.get_color("bg_selected")
            select_fg = self.get_color("fg_primary")

            root.configure(bg=bg)

            style = ttk.Style()
            try:
                style.theme_use("clam")
            except Exception:
                pass

            style.configure(".", background=bg, foreground=fg, fieldbackground=self.get_color("bg_secondary"))
            style.configure("TFrame", background=bg)
            style.configure("TLabel", background=bg, foreground=fg)
            style.configure("TButton", background=self.get_color("bg_secondary"), foreground=fg)
            style.map("TButton", background=[("active", self.get_color("bg_hover"))])
            style.configure("TEntry", fieldbackground=self.get_color("bg_secondary"), foreground=fg)
            style.configure("TCombobox", fieldbackground=self.get_color("bg_secondary"), foreground=fg)
            style.configure("TNotebook", background=bg, borderwidth=0)
            style.configure("TNotebook.Tab", background=self.get_color("bg_secondary"), foreground=fg, padding=[12, 6])
            style.map("TNotebook.Tab", background=[("selected", select_bg)], foreground=[("selected", select_fg)])
            style.configure("TPanedwindow", background=bg)
            style.configure("TSeparator", background=self.get_color("border"))
            style.configure("Treeview", background=self.get_color("bg_secondary"), foreground=fg, fieldbackground=self.get_color("bg_secondary"))
            style.map("Treeview", background=[("selected", select_bg)], foreground=[("selected", select_fg)])
            style.configure("Vertical.TScrollbar", background=self.get_color("scrollbar_bg"), troughcolor=self.get_color("bg_primary"))
            style.configure("Horizontal.TScrollbar", background=self.get_color("scrollbar_bg"), troughcolor=self.get_color("bg_primary"))

            style.configure("Accent.TButton", background=self.get_color("accent_blue"), foreground="white")
            style.map("Accent.TButton", background=[("active", self.get_color("accent_blue_hover"))])

            style.configure("Success.TButton", background=self.get_color("accent_green"), foreground="white")
            style.configure("Danger.TButton", background=self.get_color("accent_red"), foreground="white")

        except Exception as e:
            logger.debug("Failed to apply tkinter theme: %s", e)


_theme_manager: Optional[ThemeManager] = None


def get_theme_manager() -> ThemeManager:
    global _theme_manager
    if _theme_manager is None:
        _theme_manager = ThemeManager()
    return _theme_manager