"""
CustomTkinter Theme Manager for Audio Auto-Mute Guardian v3.
Provides modern Material-inspired themes with animations and responsive design.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from enum import Enum

import customtkinter as ctk

logger = logging.getLogger(__name__)


class ThemeMode(Enum):
    """Supported theme modes."""
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class AccentColor(Enum):
    """Supported accent colors."""
    BLUE = "blue"
    GREEN = "green"
    PURPLE = "purple"
    ORANGE = "orange"
    RED = "red"
    TEAL = "teal"


# Default theme configuration
DEFAULT_THEME = {
    "mode": ThemeMode.SYSTEM,
    "accent": AccentColor.BLUE,
    "animations": True,
    "corner_radius": 8,
    "border_width": 1,
}


# Color palettes for light/dark themes
LIGHT_PALETTE = {
    "bg_primary": "#ffffff",
    "bg_secondary": "#f3f4f6",
    "bg_tertiary": "#e5e7eb",
    "bg_hover": "#e5e7eb",
    "bg_active": "#d1d5db",
    "fg_primary": "#111827",
    "fg_secondary": "#374151",
    "fg_muted": "#9ca3af",
    "fg_on_accent": "#ffffff",
    "border": "#d1d5db",
    "border_focus": "#3b82f6",
    "accent_blue": "#3b82f6",
    "accent_blue_hover": "#2563eb",
    "accent_green": "#22c55e",
    "accent_green_hover": "#16a34a",
    "accent_red": "#ef4444",
    "accent_red_hover": "#dc2626",
    "accent_orange": "#f97316",
    "accent_orange_hover": "#ea580c",
    "accent_yellow": "#eab308",
    "accent_yellow_hover": "#ca8a04",
    "accent_purple": "#a855f7",
    "accent_purple_hover": "#9333ea",
    "accent_teal": "#14b8a6",
    "accent_teal_hover": "#0d9488",
    "chart_bg": "#f9fafb",
    "chart_grid": "#e5e7eb",
    "tooltip_bg": "#1f2937",
    "tooltip_fg": "#f9fafb",
    "shadow": "#0000001a",
    "overlay": "#00000080",
}

DARK_PALETTE = {
    "bg_primary": "#111827",
    "bg_secondary": "#1f2937",
    "bg_tertiary": "#374151",
    "bg_hover": "#374151",
    "bg_active": "#4b5563",
    "fg_primary": "#f9fafb",
    "fg_secondary": "#e5e7eb",
    "fg_muted": "#9ca3af",
    "fg_on_accent": "#ffffff",
    "border": "#374151",
    "border_focus": "#60a5fa",
    "accent_blue": "#60a5fa",
    "accent_blue_hover": "#3b82f6",
    "accent_green": "#4ade80",
    "accent_green_hover": "#22c55e",
    "accent_red": "#f87171",
    "accent_red_hover": "#ef4444",
    "accent_orange": "#fb923c",
    "accent_orange_hover": "#f97316",
    "accent_yellow": "#facc15",
    "accent_yellow_hover": "#eab308",
    "accent_purple": "#c084fc",
    "accent_purple_hover": "#a855f7",
    "accent_teal": "#2dd4bf",
    "accent_teal_hover": "#14b8a6",
    "chart_bg": "#1f2937",
    "chart_grid": "#374151",
    "tooltip_bg": "#f9fafb",
    "tooltip_fg": "#111827",
    "shadow": "#00000040",
    "overlay": "#000000cc",
}


class ThemeManager:
    """
    Manages CustomTkinter theme state and provides color access.
    Supports light/dark/system modes with accent colors and animations.
    """

    _instance: ThemeManager | None = None
    _lock = threading.Lock()

    def __new__(cls) -> ThemeManager:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True

        self._mode = ThemeMode.SYSTEM
        self._accent = AccentColor.BLUE
        self._animations_enabled = True
        self._listeners: list[Callable[[str], None]] = []

        # Initialize CustomTkinter
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        # Detect system theme
        self._system_theme = self._detect_system_theme()

    def _detect_system_theme(self) -> str:
        """Detect Windows system theme (light/dark)."""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if value == 1 else "dark"
        except Exception:
            return "dark"

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    @property
    def accent(self) -> AccentColor:
        return self._accent

    @property
    def animations_enabled(self) -> bool:
        return self._animations_enabled

    @property
    def current_theme(self) -> str:
        """Get the currently active theme (light/dark)."""
        if self._mode == ThemeMode.SYSTEM:
            return self._system_theme
        return self._mode.value

    @property
    def colors(self) -> dict[str, str]:
        """Get the color palette for the current theme."""
        return LIGHT_PALETTE if self.current_theme == "light" else DARK_PALETTE

    def get_color(self, key: str) -> str:
        """Get a specific color from the current palette."""
        return self.colors.get(key, "#ff00ff")  # Magenta for missing colors

    def set_mode(self, mode: ThemeMode | str) -> None:
        """Set theme mode (system/light/dark)."""
        if isinstance(mode, str):
            mode = ThemeMode(mode.lower())
        if mode != self._mode:
            self._mode = mode
            ctk.set_appearance_mode(mode.value.capitalize())
            self._notify_listeners()

    def set_accent(self, accent: AccentColor | str) -> None:
        """Set accent color."""
        if isinstance(accent, str):
            accent = AccentColor(accent.lower())
        if accent != self._accent:
            self._accent = accent
            # CustomTkinter doesn't support dynamic accent change easily
            # Would need to recreate widgets or use CTkThemeManager
            logger.info("Accent color changed to %s (requires restart for full effect)", accent.value)

    def set_animations(self, enabled: bool) -> None:
        """Enable/disable animations."""
        self._animations_enabled = enabled

    def add_listener(self, callback: Callable[[str], None]) -> None:
        """Add a theme change listener."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[str], None]) -> None:
        """Remove a theme change listener."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify_listeners(self) -> None:
        """Notify all listeners of theme change."""
        theme = self.current_theme
        for callback in self._listeners:
            try:
                callback(theme)
            except Exception as e:
                logger.debug("Theme listener error: %s", e)

    def apply_to_widget(self, widget: ctk.CTkBaseClass) -> None:
        """Apply current theme colors to a CustomTkinter widget."""
        colors = self.colors
        accent_key = f"accent_{self._accent.value}"
        accent = colors.get(accent_key, colors["accent_blue"])

        if hasattr(widget, "configure"):
            try:
                widget.configure(
                    fg_color=colors["bg_secondary"],
                    text_color=colors["fg_primary"],
                    border_color=colors["border"],
                )
            except Exception:
                pass

    def get_accent_color(self) -> str:
        """Get the current accent color."""
        return self.colors.get(f"accent_{self._accent.value}", self.colors["accent_blue"])

    def get_accent_hover_color(self) -> str:
        """Get the current accent hover color."""
        return self.colors.get(f"accent_{self._accent.value}_hover", self.colors["accent_blue_hover"])


# Global instance getter
_theme_manager: ThemeManager | None = None


def get_theme_manager() -> ThemeManager:
    """Get the global ThemeManager instance."""
    global _theme_manager
    if _theme_manager is None:
        _theme_manager = ThemeManager()
    return _theme_manager


# Convenience functions for common colors
def get_bg_primary() -> str:
    return get_theme_manager().get_color("bg_primary")


def get_bg_secondary() -> str:
    return get_theme_manager().get_color("bg_secondary")


def get_fg_primary() -> str:
    return get_theme_manager().get_color("fg_primary")


def get_accent() -> str:
    return get_theme_manager().get_accent_color()


def get_accent_hover() -> str:
    return get_theme_manager().get_accent_hover_color()


# Animation helpers
class Animation:
    """Simple animation helpers for CustomTkinter widgets."""

    @staticmethod
    def fade_in(widget: ctk.CTkBaseClass, duration: int = 150, steps: int = 15) -> None:
        """Fade in a widget."""
        if not get_theme_manager().animations_enabled:
            widget.attributes("-alpha", 1.0) if hasattr(widget, "attributes") else None
            return

        # Note: CTk doesn't support alpha directly on all widgets
        # This is a placeholder for custom implementations

    @staticmethod
    def slide_in(widget: ctk.CTkBaseClass, direction: str = "right", duration: int = 150) -> None:
        """Slide in a widget from a direction."""
        if not get_theme_manager().animations_enabled:
            return
        # Placeholder for slide animation

    @staticmethod
    def pulse(widget: ctk.CTkBaseClass, color: str, duration: int = 1000) -> None:
        """Pulse a widget's border or background color."""
        if not get_theme_manager().animations_enabled:
            return
        # Placeholder for pulse animation


# Responsive breakpoints
class Breakpoints:
    """Responsive design breakpoints."""
    MOBILE = 600
    TABLET = 900
    DESKTOP = 1200
    LARGE = 1600

    @staticmethod
    def get_columns(width: int) -> int:
        """Get number of columns for a given width."""
        if width < Breakpoints.MOBILE or width < Breakpoints.TABLET:
            return 1
        elif width < Breakpoints.DESKTOP or width < Breakpoints.LARGE:
            return 2
        return 3


# Widget style presets
class Styles:
    """Predefined widget styles for consistency."""

    @staticmethod
    def card(frame: ctk.CTkFrame) -> None:
        """Apply card style to a frame."""
        colors = get_theme_manager().colors
        frame.configure(
            fg_color=colors["bg_secondary"],
            border_color=colors["border"],
            border_width=1,
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
        )

    @staticmethod
    def elevated_card(frame: ctk.CTkFrame) -> None:
        """Apply elevated card style (with shadow effect)."""
        Styles.card(frame)
        # Shadow not directly supported in CTk, would need custom implementation

    @staticmethod
    def primary_button(button: ctk.CTkButton) -> None:
        """Apply primary button style."""
        accent = get_accent()
        hover = get_accent_hover()
        colors = get_theme_manager().colors
        button.configure(
            fg_color=accent,
            hover_color=hover,
            text_color=colors["fg_on_accent"],
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
            border_width=0,
        )

    @staticmethod
    def secondary_button(button: ctk.CTkButton) -> None:
        """Apply secondary button style."""
        colors = get_theme_manager().colors
        button.configure(
            fg_color=colors["bg_tertiary"],
            hover_color=colors["bg_active"],
            text_color=colors["fg_primary"],
            border_color=colors["border"],
            border_width=1,
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
        )

    @staticmethod
    def danger_button(button: ctk.CTkButton) -> None:
        """Apply danger button style."""
        colors = get_theme_manager().colors
        button.configure(
            fg_color=colors["accent_red"],
            hover_color=colors["accent_red_hover"],
            text_color=colors["fg_on_accent"],
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
            border_width=0,
        )

    @staticmethod
    def ghost_button(button: ctk.CTkButton) -> None:
        """Apply ghost button style."""
        colors = get_theme_manager().colors
        button.configure(
            fg_color="transparent",
            hover_color=colors["bg_hover"],
            text_color=colors["fg_secondary"],
            border_color="transparent",
            border_width=0,
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
        )

    @staticmethod
    def entry(entry: ctk.CTkEntry) -> None:
        """Apply entry style."""
        colors = get_theme_manager().colors
        entry.configure(
            fg_color=colors["bg_primary"],
            border_color=colors["border"],
            text_color=colors["fg_primary"],
            placeholder_text_color=colors["fg_muted"],
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
        )

    @staticmethod
    def combobox(combo: ctk.CTkComboBox) -> None:
        """Apply combobox style."""
        colors = get_theme_manager().colors
        combo.configure(
            fg_color=colors["bg_primary"],
            border_color=colors["border"],
            button_color=colors["bg_tertiary"],
            button_hover_color=colors["bg_active"],
            text_color=colors["fg_primary"],
            dropdown_fg_color=colors["bg_secondary"],
            dropdown_text_color=colors["fg_primary"],
            dropdown_hover_color=colors["bg_hover"],
            corner_radius=get_theme_manager().colors.get("corner_radius", 8),
        )

    @staticmethod
    def switch(switch: ctk.CTkSwitch) -> None:
        """Apply switch style."""
        colors = get_theme_manager().colors
        accent = get_accent()
        switch.configure(
            fg_color=colors["bg_tertiary"],
            progress_color=accent,
            button_color=colors["fg_primary"],
            button_hover_color=accent,
        )

    @staticmethod
    def slider(slider: ctk.CTkSlider) -> None:
        """Apply slider style."""
        colors = get_theme_manager().colors
        accent = get_accent()
        slider.configure(
            fg_color=colors["bg_tertiary"],
            progress_color=accent,
            button_color=accent,
            button_hover_color=get_accent_hover(),
        )

    @staticmethod
    def label(label: ctk.CTkLabel, variant: str = "body") -> None:
        """Apply label style."""
        colors = get_theme_manager().colors
        sizes = {
            "h1": ("Segoe UI", 28, "bold"),
            "h2": ("Segoe UI", 22, "bold"),
            "h3": ("Segoe UI", 18, "bold"),
            "h4": ("Segoe UI", 16, "bold"),
            "body": ("Segoe UI", 13, "normal"),
            "body_bold": ("Segoe UI", 13, "bold"),
            "small": ("Segoe UI", 11, "normal"),
            "caption": ("Segoe UI", 10, "normal"),
        }
        font = sizes.get(variant, sizes["body"])
        label.configure(
            text_color=colors["fg_primary"],
            font=font,
        )

    @staticmethod
    def scrollable_frame(frame: ctk.CTkScrollableFrame) -> None:
        """Apply scrollable frame style."""
        colors = get_theme_manager().colors
        frame.configure(
            fg_color=colors["bg_primary"],
            border_color=colors["border"],
            border_width=0,
            corner_radius=0,
        )
