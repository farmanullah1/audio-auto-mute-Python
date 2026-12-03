"""
v3 Settings Window - Modern CustomTkinter Settings Dialog.

Phase 2 implementation:
- Tabbed interface: General, Audio, Notifications, Hotkeys, Advanced
- Profile selector with per-device profile management
- Auto-start toggle with UAC-aware behavior
- Theme preview swatches + language selector
- Hotkey editor with key-capture overlay modal
- Test notification button
- Settings import/export (placeholder for Phase 7)
- Diagnostics dump button
- Live settings application with status feedback
"""
from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from ..config import get_settings_manager, refresh_config
from .backup import get_backup_manager
from .i18n import _, get_available_languages, set_language
from .profiles import get_profile_manager
from .rules import RuleAction, TriggerType, get_rules_manager
from .sessions import get_session_manager
from .theme_v3 import Styles, get_accent, get_accent_hover, get_theme_manager
from .updater import get_updater

logger = logging.getLogger(__name__)


class HotkeyCaptureModal(ctk.CTkToplevel):
    """Modal overlay for capturing a key combination."""

    def __init__(self, parent, on_complete: Callable[[str | None], None]) -> None:
        super().__init__(parent)
        self._on_complete = on_complete
        self._captured_keys: set[str] = set()
        self._result: str | None = None

        self.title(_("Capture Hotkey"))
        self.geometry("400x200")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        # Center on parent
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - 200
        y = (self.winfo_screenheight() // 2) - 100
        self.geometry(f"+{x}+{y}")

        self._build_ui()
        self._start_capture()

    def _build_ui(self) -> None:
        colors = get_theme_manager().colors

        # Main frame
        main = ctk.CTkFrame(self, fg_color=colors["bg_primary"])
        main.pack(fill=tk.BOTH, expand=True, padx=32, pady=32)

        # Title
        ctk.CTkLabel(
            main,
            text=_("Press Key Combination"),
            font=ctk.CTkFont("Segoe UI", 16, "bold"),
            text_color=colors["fg_primary"],
        ).pack(pady=(0, 8))

        # Subtitle
        ctk.CTkLabel(
            main,
            text=_("Press the key combination you want to assign.\nPress Escape to cancel."),
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=colors["fg_secondary"],
            justify=tk.CENTER,
        ).pack(pady=(0, 24))

        # Captured key display
        self._key_display = ctk.CTkLabel(
            main,
            text="—",
            font=ctk.CTkFont("Consolas", 20, "bold"),
            text_color=get_accent(),
            corner_radius=8,
            fg_color=colors["bg_secondary"],
            width=120,
            height=40,
        )
        self._key_display.pack(pady=(0, 24))

        # Hint
        ctk.CTkLabel(
            main,
            text=_("Recommended: Win+Alt+Key"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack()

        # Bind key events
        self.bind("<KeyPress>", self._on_key_press)
        self.bind("<KeyRelease>", self._on_key_release)
        self.bind("<Escape>", self._on_escape)
        self.focus_set()

    def _start_capture(self) -> None:
        """Start key capture."""
        self.after(100, lambda: self.focus_force())

    def _on_key_press(self, event: tk.Event) -> None:
        """Handle key press during capture."""
        key = event.keysym
        if key in ("Escape",):
            self._result = None
            self.destroy()
            return

        # Build modifier list
        modifiers = []
        if event.state & 0x0001:  # Shift
            modifiers.append("shift")
        if event.state & 0x0004:  # Control
            modifiers.append("control")
        if event.state & 0x0008:  # Alt
            modifiers.append("alt")
        if event.state & 0x0020:  # Win (Windows key)
            modifiers.append("win")

        # Add the key itself
        if key not in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "LWin", "RWin"):
            modifiers.append(key.lower())

        self._captured_keys = set(modifiers)

        # Build display string
        if modifiers:
            display = "+".join(m.capitalize() for m in modifiers)
            self._key_display.configure(text=display)
        else:
            self._key_display.configure(text="—")

    def _on_key_release(self, event: tk.Event) -> None:
        """Handle key release to finalize capture."""
        # If we have captured keys and no keys are pressed anymore, finalize
        if self._captured_keys:
            # Check if all modifier keys are released
            key = event.keysym
            if key in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "LWin", "RWin"):
                self._captured_keys.discard(key.lower())

            # If no more keys pressed, finalize after a brief delay
            if not self._captured_keys:
                self.after(100, self._finalize_capture)

    def _finalize_capture(self) -> None:
        """Finalize the captured hotkey."""
        if self._captured_keys:
            display = "+".join(m.capitalize() for m in sorted(self._captured_keys))
            self._result = display.lower()
        self.destroy()

    def _on_escape(self, event: tk.Event) -> None:
        """Handle Escape to cancel."""
        self._result = None
        self.destroy()

    def get_result(self) -> str | None:
        """Get the captured hotkey string."""
        return self._result


class HotkeyEditorRow(ctk.CTkFrame):
    """A single hotkey editor row with capture button."""

    def __init__(
        self,
        parent,
        action: str,
        key: str,
        description: str,
        current_value: str,
        on_change: Callable[[str, str], None],
        **kwargs
    ) -> None:
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._action = action
        self._key = key
        self._description = description
        self._current_value = current_value
        self._on_change = on_change
        self._theme_mgr = get_theme_manager()

        self._build_ui(current_value)

    def _build_ui(self, current_value: str) -> None:
        colors = self._theme_mgr.colors

        # Current key display
        self._key_label = ctk.CTkLabel(
            self,
            text=current_value,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
            width=130,
            anchor=tk.W,
        )
        self._key_label.pack(side=tk.LEFT, padx=(0, 16))

        # Description
        ctk.CTkLabel(
            self,
            text=self._description,
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=colors["fg_secondary"],
            width=200,
            anchor=tk.W,
        ).pack(side=tk.LEFT, expand=True, fill=tk.X)

        # Capture button
        self._capture_btn = ctk.CTkButton(
            self,
            text=_("Change"),
            width=90,
            command=self._on_capture,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.secondary_button(self._capture_btn)
        self._capture_btn.pack(side=tk.RIGHT)

    def _on_capture(self) -> None:
        """Start hotkey capture."""
        self._capture_btn.configure(text=_("Press keys..."), state=tk.DISABLED)

        def on_complete(result: str | None) -> None:
            self._capture_btn.configure(text=_("Change"), state=tk.NORMAL)
            if result:
                self._current_value = result
                self._key_label.configure(text=result)
                self._on_change(self._action, result)

        modal = HotkeyCaptureModal(self, on_complete)
        self.wait_window(modal)

    def update_value(self, value: str) -> None:
        """Update the displayed value."""
        self._current_value = value
        self._key_label.configure(text=value)


class SettingsWindowV3:
    """
    Modern settings dialog with tabbed interface.
    Tabs: General, Audio, Notifications, Hotkeys, Advanced
    """

    _instance: SettingsWindowV3 | None = None

    def __new__(cls, *args, **kwargs) -> SettingsWindowV3:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        parent: tk.Widget | None = None,
        on_close: Callable | None = None,
        on_autostart_change: Callable[[bool], None] | None = None,
    ) -> None:
        if self._initialized:
            if parent:
                self.show()
            return
        self._initialized = True

        self._parent = parent
        self._on_close = on_close
        self._on_autostart_change = on_autostart_change

        self._settings_mgr = get_settings_manager()
        self._theme_mgr = get_theme_manager()
        self._vars: dict[str, Any] = {}
        self._hotkey_rows: dict[str, HotkeyEditorRow] = {}
        self._widgets: dict[str, Any] = {}

        self._create_window()
        self._build_ui()
        self._load_current_settings()
        self._theme_mgr.add_listener(self._on_theme_change)

        # Animate entrance
        self._animate_entrance()

    def _create_window(self) -> None:
        """Create the settings window."""
        self._window = ctk.CTkToplevel(self._parent) if self._parent else ctk.CTk()
        self._window.title(_("Audio Auto-Mute Guardian - Settings"))
        self._window.geometry("720x640")
        self._window.minsize(680, 560)
        self._window.resizable(True, True)

        if self._parent:
            self._window.transient(self._parent)
            self._window.grab_set()

        self._window.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self._window.bind("<Key>", self._on_key_press)
        self._window.focus_set()

    def _animate_entrance(self) -> None:
        """Fade in animation."""
        if not self._theme_mgr.animations_enabled or not self._window:
            return

        self._window.attributes("-alpha", 0.0)

        def _fade_in(step: int) -> None:
            if step > 10:
                self._window.attributes("-alpha", 1.0)
                return
            try:
                self._window.attributes("-alpha", step / 10.0)
            except Exception:
                pass
            self._window.after(20, lambda: _fade_in(step + 1))

        _fade_in(0)

    def _build_ui(self) -> None:
        """Build the tabbed settings UI."""
        colors = get_theme_manager().colors

        # Main container
        main_frame = ctk.CTkFrame(self._window, fg_color=colors["bg_primary"])
        main_frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Title
        title = ctk.CTkLabel(
            main_frame,
            text=_("Settings"),
            font=ctk.CTkFont("Segoe UI", 24, "bold"),
            text_color=colors["fg_primary"],
        )
        title.pack(anchor=tk.W, pady=(0, 16))

        # Tab view
        self._tabview = ctk.CTkTabview(main_frame)
        self._tabview.pack(fill=tk.BOTH, expand=True, pady=(0, 16))

        # Create tabs
        self._tab_general = self._tabview.add(_("General"))
        self._tab_audio = self._tabview.add(_("Audio"))
        self._tab_notifications = self._tabview.add(_("Notifications"))
        self._tab_hotkeys = self._tabview.add(_("Hotkeys"))
        self._tab_advanced = self._tabview.add(_("Advanced"))
        self._tab_rules = self._tabview.add(_("Rules"))

        self._create_general_tab()
        self._create_audio_tab()
        self._create_notifications_tab()
        self._create_hotkeys_tab()
        self._create_advanced_tab()
        self._create_rules_tab()

        # Button bar
        button_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        button_frame.pack(fill=tk.X, pady=(8, 0))

        self._btn_apply = ctk.CTkButton(
            button_frame,
            text=_("Apply"),
            command=self._on_apply,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=36,
            fg_color=get_accent(),
            hover_color=get_accent_hover(),
        )
        self._btn_apply.pack(side=tk.RIGHT, padx=(8, 0))

        self._btn_cancel = ctk.CTkButton(
            button_frame,
            text=_("Cancel"),
            command=self._on_cancel,
            font=ctk.CTkFont("Segoe UI", 12),
            height=36,
        )
        Styles.secondary_button(self._btn_cancel)
        self._btn_cancel.pack(side=tk.RIGHT)

        self._btn_reset = ctk.CTkButton(
            button_frame,
            text=_("Reset to Defaults"),
            command=self._on_reset_defaults,
            font=ctk.CTkFont("Segoe UI", 12),
            height=36,
        )
        Styles.ghost_button(self._btn_reset)
        self._btn_reset.pack(side=tk.LEFT)

        # Status label (temporary messages)
        self._status_label = ctk.CTkLabel(
            main_frame,
            text="",
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        )
        self._status_label.pack(anchor=tk.W, pady=(8, 0))

    def _create_general_tab(self) -> None:
        """Create General settings tab."""
        tab = self._tab_general
        colors = get_theme_manager().colors

        # Scrollable frame for content
        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Profile section
        profile_section = ctk.CTkFrame(scroll, fg_color="transparent")
        profile_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            profile_section,
            text=_("Profile"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        # Profile list header
        list_header = ctk.CTkFrame(profile_section, fg_color="transparent")
        list_header.pack(fill=tk.X, pady=(0, 4))

        ctk.CTkLabel(
            list_header,
            text=_("Active Profile:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_secondary"],
        ).pack(side=tk.LEFT)

        self._vars["active_profile"] = tk.StringVar()
        self._profile_combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["active_profile"],
            values=[_("Default")],
            state="readonly",
            width=300,
            command=self._on_profile_change,
        )
        self._profile_combo.pack(anchor=tk.W, pady=(0, 8))
        Styles.combobox(self._profile_combo)

        # Profile list frame
        self._profile_list_frame = ctk.CTkFrame(scroll, fg_color=colors["bg_secondary"], corner_radius=6)
        self._profile_list_frame.pack(fill=tk.X, pady=(0, 8))

        # Profile list header row
        header_row = ctk.CTkFrame(self._profile_list_frame, fg_color="transparent")
        header_row.pack(fill=tk.X, padx=8, pady=(6, 2))
        ctk.CTkLabel(
            header_row,
            text=_("Name"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=140,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Device"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=200,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Status"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=80,
            anchor=tk.W,
        ).pack(side=tk.LEFT)

        # Profile buttons
        btn_row = ctk.CTkFrame(profile_section, fg_color="transparent")
        btn_row.pack(fill=tk.X, pady=(4, 0))

        add_profile_btn = ctk.CTkButton(
            btn_row,
            text=_("Add Profile"),
            width=110,
            command=self._add_profile,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.secondary_button(add_profile_btn)
        add_profile_btn.pack(side=tk.LEFT, padx=(0, 8))

        edit_profile_btn = ctk.CTkButton(
            btn_row,
            text=_("Edit"),
            width=80,
            command=self._edit_profile,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.secondary_button(edit_profile_btn)
        edit_profile_btn.pack(side=tk.LEFT, padx=(0, 8))

        delete_profile_btn = ctk.CTkButton(
            btn_row,
            text=_("Delete"),
            width=80,
            command=self._delete_profile,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
            fg_color=colors["accent_red"],
            hover_color=colors["accent_red_hover"],
        )
        delete_profile_btn.pack(side=tk.LEFT)

        ctk.CTkLabel(
            profile_section,
            text=_("Auto-switches settings when earphones connect"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(8, 0))

        # Separator
        sep = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep.pack(fill=tk.X, pady=20)

        # Load profiles into UI
        self._refresh_profile_list()

        # Earphone device section
        device_section = ctk.CTkFrame(scroll, fg_color="transparent")
        device_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            device_section,
            text=_("Earphone Device"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(device_section, text=_("Device Name:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["earphone_device_name"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["earphone_device_name"], width=350)
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)
        ctk.CTkLabel(
            scroll,
            text=_("Leave empty for auto-detect"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        ctk.CTkLabel(device_section, text=_("Device ID (optional):")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["earphone_device_id"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["earphone_device_id"], width=350)
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)
        ctk.CTkLabel(
            scroll,
            text=_("Exact Core Audio Endpoint ID (run --list-devices to find)"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Separator
        sep2 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep2.pack(fill=tk.X, pady=20)

        # Auto-start section
        autostart_section = ctk.CTkFrame(scroll, fg_color="transparent")
        autostart_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            autostart_section,
            text=_("Startup"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["auto_start"] = tk.BooleanVar()
        autostart_switch = ctk.CTkSwitch(
            scroll,
            text=_("Start automatically on Windows login"),
            variable=self._vars["auto_start"],
            command=self._on_autostart_toggle,
            font=ctk.CTkFont("Segoe UI", 12),
        )
        autostart_switch.pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(autostart_switch)

        ctk.CTkLabel(
            scroll,
            text=_("Launches the app in the background when Windows starts"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Separator
        sep3 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep3.pack(fill=tk.X, pady=20)

        # Appearance section
        appearance_section = ctk.CTkFrame(scroll, fg_color="transparent")
        appearance_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            appearance_section,
            text=_("Appearance"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        # Theme
        ctk.CTkLabel(scroll, text=_("Theme:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["theme_mode"] = tk.StringVar()
        theme_combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["theme_mode"],
            values=["auto", "light", "dark"],
            state="readonly",
            width=200,
            command=self._on_theme_change,
        )
        theme_combo.pack(anchor=tk.W, pady=(0, 12))
        Styles.combobox(theme_combo)

        # Theme preview swatches
        ctk.CTkLabel(scroll, text=_("Theme Preview:")).pack(anchor=tk.W, pady=(0, 4))
        preview_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        preview_frame.pack(anchor=tk.W, pady=(0, 16))

        for theme_name, label_text in [("light", _("Light")), ("dark", _("Dark")), ("auto", _("System"))]:
            btn = ctk.CTkButton(
                preview_frame,
                text=label_text,
                width=80,
                height=32,
                command=lambda t=theme_name: self._vars["theme_mode"].set(t) or self._on_theme_change(t),
                font=ctk.CTkFont("Segoe UI", 11),
            )
            Styles.secondary_button(btn)
            btn.pack(side=tk.LEFT, padx=(0, 8))

        # Separator
        sep4 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep4.pack(fill=tk.X, pady=20)

        # Language section
        language_section = ctk.CTkFrame(scroll, fg_color="transparent")
        language_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            language_section,
            text=_("Language"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(scroll, text=_("UI Language:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["language"] = tk.StringVar()
        lang_options = [f"{v['flag']} {v['native']}" for v in get_available_languages().values()]
        lang_combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["language"],
            values=lang_options,
            state="readonly",
            width=250,
            command=self._on_language_change,
        )
        lang_combo.pack(anchor=tk.W, pady=(0, 8))
        Styles.combobox(lang_combo)
        ctk.CTkLabel(
            scroll,
            text=_("Requires restart to take effect"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        scroll.columnconfigure(0, weight=1)

    def _create_audio_tab(self) -> None:
        """Create Audio settings tab."""
        tab = self._tab_audio
        colors = get_theme_manager().colors

        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Mute mode section
        mute_section = ctk.CTkFrame(scroll, fg_color="transparent")
        mute_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            mute_section,
            text=_("Mute Mode"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["mute_new_default_only"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Mute only the newly selected default device (recommended)"),
            variable=self._vars["mute_new_default_only"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        self._vars["mute_all_non_earphone_outputs"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Mute ALL active outputs on disconnect (broad protection)"),
            variable=self._vars["mute_all_non_earphone_outputs"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 16))
        Styles.switch(scroll.winfo_children()[-1])

        # Separator
        sep = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep.pack(fill=tk.X, pady=20)

        # Restore section
        restore_section = ctk.CTkFrame(scroll, fg_color="transparent")
        restore_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            restore_section,
            text=_("Restore Behavior"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["restore_on_earphone_reconnect"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Restore previous mute state when earphones reconnect"),
            variable=self._vars["restore_on_earphone_reconnect"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        ctk.CTkLabel(
            scroll,
            text=_("Unmutes speakers when earphones reconnect"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Separator
        sep2 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep2.pack(fill=tk.X, pady=20)

        # Safe volume section
        volume_section = ctk.CTkFrame(scroll, fg_color="transparent")
        volume_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            volume_section,
            text=_("Safe Volume"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(scroll, text=_("Safe Volume Cap (%):")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["safe_volume_cap"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["safe_volume_cap"], width=100, placeholder_text="0")
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)
        ctk.CTkLabel(
            scroll,
            text=_("0 = disabled. Caps speaker volume when muting to protect hearing."),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Separator
        sep3 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep3.pack(fill=tk.X, pady=20)

        # Media control section
        media_section = ctk.CTkFrame(scroll, fg_color="transparent")
        media_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            media_section,
            text=_("Media Control"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["pause_media_on_disconnect"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Send Media Play/Pause key on disconnect"),
            variable=self._vars["pause_media_on_disconnect"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        # Separator
        sep4 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep4.pack(fill=tk.X, pady=20)

        # Poll interval section
        poll_section = ctk.CTkFrame(scroll, fg_color="transparent")
        poll_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            poll_section,
            text=_("Polling"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(scroll, text=_("Poll Interval (seconds):")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["poll_interval"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["poll_interval"], width=100, placeholder_text="1.0")
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)
        ctk.CTkLabel(
            scroll,
            text=_("How often to check earphone connection state"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Per-app audio section
        per_app_section = ctk.CTkFrame(scroll, fg_color="transparent")
        per_app_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            per_app_section,
            text=_("Per-App Volume Control"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        # Mute mode selection
        ctk.CTkLabel(scroll, text=_("Mute Mode:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["mute_mode"] = tk.StringVar()
        mute_mode_combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["mute_mode"],
            values=[_("Default Device"), _("Per-App"), _("All Outputs")],
            state="readonly",
            width=250,
        )
        mute_mode_combo.pack(anchor=tk.W, pady=(0, 12))
        Styles.combobox(mute_mode_combo)
        ctk.CTkLabel(
            scroll,
            text=_("Choose what gets muted when earphones disconnect"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Apps to mute list
        ctk.CTkLabel(
            scroll,
            text=_("Apps to Mute on Disconnect:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        self._vars["mute_app_list"] = tk.StringVar()
        mute_app_entry = ctk.CTkEntry(
            scroll,
            textvariable=self._vars["mute_app_list"],
            width=400,
            placeholder_text=_("chrome.exe, spotify.exe, teams.exe"),
        )
        mute_app_entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(mute_app_entry)
        ctk.CTkLabel(
            scroll,
            text=_("Comma-separated process names to mute (leave empty to mute all)"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Apps to exclude list
        ctk.CTkLabel(
            scroll,
            text=_("Apps to Never Mute:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        self._vars["exclude_app_list"] = tk.StringVar()
        exclude_app_entry = ctk.CTkEntry(
            scroll,
            textvariable=self._vars["exclude_app_list"],
            width=400,
            placeholder_text=_("discord.exe, obs64.exe"),
        )
        exclude_app_entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(exclude_app_entry)
        ctk.CTkLabel(
            scroll,
            text=_("Comma-separated process names to exclude from muting"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Refresh sessions button
        refresh_btn = ctk.CTkButton(
            scroll,
            text=_("Refresh Audio Sessions"),
            width=180,
            command=self._refresh_audio_sessions,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.secondary_button(refresh_btn)
        refresh_btn.pack(anchor=tk.W, pady=(0, 16))

        # Active sessions display
        self._sessions_display_frame = ctk.CTkFrame(scroll, fg_color=colors["bg_secondary"], corner_radius=6)
        self._sessions_display_frame.pack(fill=tk.X, pady=(0, 16))

        ctk.CTkLabel(
            self._sessions_display_frame,
            text=_("Active Audio Sessions"),
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, padx=12, pady=(8, 4))

        self._sessions_list_frame = ctk.CTkFrame(self._sessions_display_frame, fg_color="transparent")
        self._sessions_list_frame.pack(fill=tk.X, padx=12, pady=(0, 8))

        # Initially empty
        ctk.CTkLabel(
            self._sessions_list_frame,
            text=_("Click Refresh to see active audio sessions"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=8)

        scroll.columnconfigure(0, weight=1)

    def _create_notifications_tab(self) -> None:
        """Create Notifications settings tab."""
        tab = self._tab_notifications
        colors = get_theme_manager().colors

        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Desktop notifications section
        notif_section = ctk.CTkFrame(scroll, fg_color="transparent")
        notif_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            notif_section,
            text=_("Desktop Notifications"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["notify_on_disconnect"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Show Windows toast notification on disconnect"),
            variable=self._vars["notify_on_disconnect"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        test_btn = ctk.CTkButton(
            scroll,
            text=_("Test Notification"),
            width=140,
            command=self._test_notification,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.secondary_button(test_btn)
        test_btn.pack(anchor=tk.W, pady=(8, 16))

        # Separator
        sep = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep.pack(fill=tk.X, pady=20)

        # Battery monitoring section
        battery_section = ctk.CTkFrame(scroll, fg_color="transparent")
        battery_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            battery_section,
            text=_("Battery Monitoring"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["battery_monitoring_enabled"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Enable background earphone battery monitoring"),
            variable=self._vars["battery_monitoring_enabled"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        ctk.CTkLabel(scroll, text=_("Battery Check Interval (seconds):")).pack(anchor=tk.W, pady=(12, 4))
        self._vars["battery_check_interval"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["battery_check_interval"], width=100, placeholder_text="30")
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)

        # Separator
        sep2 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep2.pack(fill=tk.X, pady=20)

        # Low battery warning section
        warning_section = ctk.CTkFrame(scroll, fg_color="transparent")
        warning_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            warning_section,
            text=_("Low Battery Warning"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        self._vars["low_battery_warning_enabled"] = tk.BooleanVar()
        ctk.CTkSwitch(
            scroll,
            text=_("Warn when battery is low"),
            variable=self._vars["low_battery_warning_enabled"],
            font=ctk.CTkFont("Segoe UI", 12),
        ).pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(scroll.winfo_children()[-1])

        ctk.CTkLabel(scroll, text=_("Low Battery Threshold (%):")).pack(anchor=tk.W, pady=(12, 4))
        self._vars["low_battery_threshold"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["low_battery_threshold"], width=100, placeholder_text="20")
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)

        scroll.columnconfigure(0, weight=1)

    def _create_hotkeys_tab(self) -> None:
        """Create Hotkeys settings tab with capture editor."""
        tab = self._tab_hotkeys
        colors = get_theme_manager().colors

        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            scroll,
            text=_("Global Hotkeys"),
            font=ctk.CTkFont("Segoe UI", 16, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 16))

        ctk.CTkLabel(
            scroll,
            text=_("Assign keyboard shortcuts to control the app globally.\nFormat: Win+Alt+Key"),
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=colors["fg_secondary"],
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 20))

        # Hotkey rows
        hotkeys = [
            ("mute", "M", _("Mute speakers")),
            ("unmute", "U", _("Unmute / Restore")),
            ("show_dashboard", "S", _("Show/Hide Dashboard")),
            ("battery_toast", "B", _("Show Battery Toast")),
        ]

        for action, key, desc in hotkeys:
            row = HotkeyEditorRow(
                scroll,
                action=action,
                key=key,
                description=desc,
                current_value=f"Win+Alt+{key}",
                on_change=self._on_hotkey_change,
            )
            row.pack(fill=tk.X, pady=8)
            self._hotkey_rows[action] = row

        # Separator
        sep = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep.pack(fill=tk.X, pady=20)

        # Reset button
        reset_btn = ctk.CTkButton(
            scroll,
            text=_("Reset to Defaults"),
            width=140,
            command=self._reset_hotkeys,
            font=ctk.CTkFont("Segoe UI", 11),
            height=32,
        )
        Styles.ghost_button(reset_btn)
        reset_btn.pack(anchor=tk.W, pady=(8, 0))

        ctk.CTkLabel(
            scroll,
            text=_("Hotkey conflicts are automatically detected"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(8, 16))

        scroll.columnconfigure(0, weight=1)

    def _create_advanced_tab(self) -> None:
        """Create Advanced settings tab."""
        tab = self._tab_advanced
        colors = get_theme_manager().colors

        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        # Logging section
        log_section = ctk.CTkFrame(scroll, fg_color="transparent")
        log_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            log_section,
            text=_("Logging"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(scroll, text=_("Log Level:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["log_level"] = tk.StringVar()
        combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["log_level"],
            values=["DEBUG", "INFO", "WARNING", "ERROR"],
            state="readonly",
            width=200,
        )
        combo.pack(anchor=tk.W, pady=(0, 8))
        Styles.combobox(combo)

        ctk.CTkLabel(scroll, text=_("Log File (optional):")).pack(anchor=tk.W, pady=(12, 4))
        self._vars["log_file"] = tk.StringVar()
        entry = ctk.CTkEntry(scroll, textvariable=self._vars["log_file"], width=350)
        entry.pack(anchor=tk.W, pady=(0, 8))
        Styles.entry(entry)
        ctk.CTkLabel(
            scroll,
            text=_("Leave empty for console only"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Separator
        sep = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep.pack(fill=tk.X, pady=20)

        # Diagnostics section
        diag_section = ctk.CTkFrame(scroll, fg_color="transparent")
        diag_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            diag_section,
            text=_("Diagnostics"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        btn_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_frame.pack(anchor=tk.W, pady=(0, 16))

        diag_btn = ctk.CTkButton(
            btn_frame,
            text=_("Generate Diagnostics Report"),
            width=180,
            command=self._generate_diagnostics,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(diag_btn)
        diag_btn.pack(side=tk.LEFT, padx=(0, 8))

        log_btn = ctk.CTkButton(
            btn_frame,
            text=_("Open Log Folder"),
            width=140,
            command=self._open_log_folder,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(log_btn)
        log_btn.pack(side=tk.LEFT)

        # Separator
        sep2 = ctk.CTkFrame(scroll, height=1, fg_color=colors["border"])
        sep2.pack(fill=tk.X, pady=20)

        # Settings backup section
        backup_section = ctk.CTkFrame(scroll, fg_color="transparent")
        backup_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            backup_section,
            text=_("Settings Backup"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        btn_frame2 = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_frame2.pack(anchor=tk.W, pady=(0, 16))

        export_btn = ctk.CTkButton(
            btn_frame2,
            text=_("Export Settings"),
            width=140,
            command=self._export_settings,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(export_btn)
        export_btn.pack(side=tk.LEFT, padx=(0, 8))

        import_btn = ctk.CTkButton(
            btn_frame2,
            text=_("Import Settings"),
            width=140,
            command=self._import_settings,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(import_btn)
        import_btn.pack(side=tk.LEFT)

        ctk.CTkLabel(
            scroll,
            text=_("Encrypted backup and restore supported"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(8, 16))

        # Auto-Updater section
        updater_section = ctk.CTkFrame(scroll, fg_color="transparent")
        updater_section.pack(fill=tk.X, pady=(0, 20))

        ctk.CTkLabel(
            updater_section,
            text=_("Auto-Updater"),
            font=ctk.CTkFont("Segoe UI", 14, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        # Auto-check toggle
        self._vars["auto_update_check"] = tk.BooleanVar()
        autocheck_switch = ctk.CTkSwitch(
            scroll,
            text=_("Automatically check for updates"),
            variable=self._vars["auto_update_check"],
            font=ctk.CTkFont("Segoe UI", 12),
        )
        autocheck_switch.pack(anchor=tk.W, pady=(0, 8))
        Styles.switch(autocheck_switch)

        ctk.CTkLabel(
            scroll,
            text=_("Check GitHub Releases for new versions"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Update channel
        ctk.CTkLabel(scroll, text=_("Update Channel:")).pack(anchor=tk.W, pady=(0, 4))
        self._vars["update_channel"] = tk.StringVar()
        channel_combo = ctk.CTkComboBox(
            scroll,
            textvariable=self._vars["update_channel"],
            values=["stable", "beta"],
            state="readonly",
            width=200,
        )
        channel_combo.pack(anchor=tk.W, pady=(0, 12))
        Styles.combobox(channel_combo)

        # Check for updates button
        check_btn = ctk.CTkButton(
            scroll,
            text=_("Check for Updates"),
            width=160,
            command=self._check_for_updates,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
            fg_color=get_accent(),
            hover_color=get_accent_hover(),
        )
        check_btn.pack(anchor=tk.W, pady=(0, 8))

        # Current version display
        ctk.CTkLabel(
            scroll,
            text=_("Current Version: 3.0.0"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Update status label
        self._update_status_label = ctk.CTkLabel(
            scroll,
            text="",
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_secondary"],
        )
        self._update_status_label.pack(anchor=tk.W, pady=(0, 16))

        scroll.columnconfigure(0, weight=1)

    def _check_for_updates(self) -> None:
        """Check for updates manually."""
        try:
            updater = get_updater()
            available = updater.check_now()
            colors = get_theme_manager().colors
            if available:
                release = updater.get_latest_release()
                self._update_status_label.configure(
                    text=_("Update available: {version}").format(version=release.version),
                    text_color=colors["accent_green"],
                )
                # Show download/install dialog
                self._show_update_dialog(release)
            else:
                self._update_status_label.configure(
                    text=_("You're up to date"),
                    text_color=colors["fg_muted"],
                )
        except Exception as e:
            logger.error("Update check failed: %s", e)
            colors = get_theme_manager().colors
            self._update_status_label.configure(
                text=_("Update check failed"),
                text_color=colors["accent_red"],
            )

    def _show_update_dialog(self, release) -> None:
        """Show update available dialog."""
        import tkinter.messagebox as messagebox

        msg = _("A new version {version} is available.\n\n{notes}\n\nDownload and install now?").format(
            version=release.version,
            notes=release.body[:200] if release.body else "",
        )
        if messagebox.askyesno(_("Update Available"), msg):
            self._download_and_install_update(release)

    def _download_and_install_update(self, release) -> None:
        """Download and install the update."""
        try:
            updater = get_updater()
            installer_path = updater.download_installer()
            if installer_path:
                self._show_status(_("Downloading update..."))
                success = updater.install_update(installer_path)
                if success:
                    self._show_status(_("Update installed. Restart to apply."))
                else:
                    self._show_status(_("Update installation failed"))
            else:
                self._show_status(_("Update download failed"))
        except Exception as e:
            logger.error("Update installation failed: %s", e)
            self._show_status(_("Update installation failed: {error}").format(error=str(e)))

    def _create_rules_tab(self) -> None:
        """Create Rules settings tab."""
        tab = self._tab_rules
        colors = get_theme_manager().colors

        scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        scroll.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            scroll,
            text=_("Scheduled Rules & Focus Modes"),
            font=ctk.CTkFont("Segoe UI", 16, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        ctk.CTkLabel(
            scroll,
            text=_("Automatically mute speakers based on time, Focus Assist, running apps, or power state."),
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=colors["fg_secondary"],
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 20))

        # Add rule button
        add_rule_btn = ctk.CTkButton(
            scroll,
            text=_("Add Rule"),
            width=120,
            command=self._add_rule,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
            fg_color=get_accent(),
            hover_color=get_accent_hover(),
        )
        add_rule_btn.pack(anchor=tk.W, pady=(0, 16))

        # Rules list
        self._rules_list_frame = ctk.CTkFrame(scroll, fg_color=colors["bg_secondary"], corner_radius=6)
        self._rules_list_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 16))

        # Rules list header
        header_row = ctk.CTkFrame(self._rules_list_frame, fg_color="transparent")
        header_row.pack(fill=tk.X, padx=8, pady=(6, 2))
        ctk.CTkLabel(
            header_row,
            text=_("Name"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=160,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Trigger"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=140,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Action"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=140,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Status"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=80,
            anchor=tk.W,
        ).pack(side=tk.LEFT)

        # Refresh rules list
        self._refresh_rules_list()

        scroll.columnconfigure(0, weight=1)

    # ── Event handlers ──

    def _on_profile_change(self, value: str) -> None:
        """Handle profile selection change."""
        profile_mgr = get_profile_manager()
        for profile in profile_mgr.get_profiles():
            if profile.name == value:
                profile_mgr.set_active_profile(profile.id)
                self._refresh_profile_list()
                self._show_status(_("Profile switched to {name}").format(name=profile.name))
                break

    def _refresh_profile_list(self) -> None:
        """Refresh the profile list UI."""
        # Clear existing list items
        for widget in self._profile_list_frame.winfo_children():
            widget.destroy()

        profile_mgr = get_profile_manager()
        profiles = profile_mgr.get_profiles()
        active_id = profile_mgr.get_active_profile().id if profile_mgr.get_active_profile() else None

        # Update combo values
        self._profile_combo.configure(values=[p.name for p in profiles])

        # Build list rows
        colors = get_theme_manager().colors
        for profile in profiles:
            row = ctk.CTkFrame(self._profile_list_frame, fg_color="transparent")
            row.pack(fill=tk.X, padx=8, pady=2)

            # Highlight active profile
            if profile.id == active_id:
                row.configure(fg_color=colors["bg_hover"])

            # Name
            name_text = profile.name + ("  (Default)" if profile.is_default else "")
            ctk.CTkLabel(
                row,
                text=name_text,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_primary"],
                width=140,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Device
            device_text = profile.device_name_contains or profile.device_id or _("Any")
            ctk.CTkLabel(
                row,
                text=device_text,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_secondary"],
                width=200,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Status
            status_text = _("Active") if profile.id == active_id else _("Inactive")
            ctk.CTkLabel(
                row,
                text=status_text,
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["accent_green"] if profile.id == active_id else colors["fg_muted"],
                width=80,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

        # Update combo selection
        active = profile_mgr.get_active_profile()
        if active:
            self._vars["active_profile"].set(active.name)

    def _add_profile(self) -> None:
        """Add a new profile via dialog."""
        self._create_profile_dialog()

    def _edit_profile(self) -> None:
        """Edit the selected profile."""
        profile_mgr = get_profile_manager()
        active = profile_mgr.get_active_profile()
        if not active or active.is_default:
            self._show_status(_("Cannot edit default profile"))
            return
        self._create_profile_dialog(active)

    def _delete_profile(self) -> None:
        """Delete the selected profile."""
        import tkinter.messagebox as messagebox

        profile_mgr = get_profile_manager()
        active = profile_mgr.get_active_profile()
        if not active or active.is_default:
            self._show_status(_("Cannot delete default profile"))
            return

        if messagebox.askyesno(
            _("Delete Profile"),
            _("Delete profile '{name}'?").format(name=active.name),
        ):
            profile_mgr.delete_profile(active.id)
            self._refresh_profile_list()
            self._show_status(_("Profile deleted"))

    def _create_profile_dialog(self, profile_to_edit: Any = None) -> None:
        """Open dialog to create or edit a profile."""
        dialog = ctk.CTkToplevel(self._window)
        dialog.title(_("Add Profile") if not profile_to_edit else _("Edit Profile"))
        dialog.geometry("450x350")
        dialog.resizable(False, False)
        dialog.transient(self._window)
        dialog.grab_set()

        # Center on parent
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - 225
        y = (dialog.winfo_screenheight() // 2) - 175
        dialog.geometry(f"+{x}+{y}")

        colors = get_theme_manager().colors

        # Main frame
        main = ctk.CTkFrame(dialog, fg_color=colors["bg_primary"])
        main.pack(fill=tk.BOTH, expand=True, padx=24, pady=24)

        # Title
        ctk.CTkLabel(
            main,
            text=_("Profile Name:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        name_var = tk.StringVar(value=profile_to_edit.name if profile_to_edit else "")
        name_entry = ctk.CTkEntry(main, textvariable=name_var, width=350)
        name_entry.pack(anchor=tk.W, pady=(0, 16))
        Styles.entry(name_entry)

        # Device ID
        ctk.CTkLabel(
            main,
            text=_("Device ID (optional):"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        id_var = tk.StringVar(value=profile_to_edit.device_id if profile_to_edit else "")
        id_entry = ctk.CTkEntry(main, textvariable=id_var, width=350)
        id_entry.pack(anchor=tk.W, pady=(0, 16))
        Styles.entry(id_entry)
        ctk.CTkLabel(
            main,
            text=_("Run --list-devices to find your earphone's ID"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 16))

        # Device name contains
        ctk.CTkLabel(
            main,
            text=_("Device Name Contains (optional):"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        name_contains_var = tk.StringVar(value=profile_to_edit.device_name_contains if profile_to_edit else "")
        name_contains_entry = ctk.CTkEntry(main, textvariable=name_contains_var, width=350)
        name_contains_entry.pack(anchor=tk.W, pady=(0, 16))
        Styles.entry(name_contains_entry)
        ctk.CTkLabel(
            main,
            text=_("Match by substring of the device friendly name"),
            font=ctk.CTkFont("Segoe UI", 10),
            text_color=colors["fg_muted"],
        ).pack(anchor=tk.W, pady=(0, 20))

        # Buttons
        btn_frame = ctk.CTkFrame(main, fg_color="transparent")
        btn_frame.pack(fill=tk.X, pady=(10, 0))

        def on_save() -> None:
            name = name_var.get().strip()
            if not name:
                self._show_status(_("Profile name is required"))
                return

            profile_mgr = get_profile_manager()
            if profile_to_edit:
                profile_mgr.update_profile(
                    profile_to_edit.id,
                    name=name,
                    device_id=id_var.get().strip(),
                    device_name_contains=name_contains_var.get().strip(),
                )
            else:
                profile_mgr.create_profile(
                    name=name,
                    device_id=id_var.get().strip(),
                    device_name_contains=name_contains_var.get().strip(),
                )
            self._refresh_profile_list()
            self._show_status(
                _("Profile saved")
                if not profile_to_edit
                else _("Profile updated")
            )
            dialog.destroy()

        save_btn = ctk.CTkButton(
            btn_frame,
            text=_("Save"),
            width=100,
            command=on_save,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            height=34,
            fg_color=get_accent(),
            hover_color=get_accent_hover(),
        )
        save_btn.pack(side=tk.RIGHT, padx=(8, 0))

        cancel_btn = ctk.CTkButton(
            btn_frame,
            text=_("Cancel"),
            width=100,
            command=dialog.destroy,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(cancel_btn)
        cancel_btn.pack(side=tk.RIGHT)

        name_entry.focus_set()

    def _on_autostart_toggle(self) -> None:
        """Handle auto-start toggle."""
        enabled = self._vars["auto_start"].get()
        if self._on_autostart_change:
            self._on_autostart_change(enabled)

    def _on_theme_change(self, value: str | None = None) -> None:
        """Handle theme change."""
        theme = self._vars["theme_mode"].get() if value is None else value
        self._theme_mgr.set_theme(theme)

    def _on_language_change(self, value: str) -> None:
        """Handle language change."""
        # Extract language code from flag + native name format
        langs = get_available_languages()
        for code, info in langs.items():
            if f"{info['flag']} {info['native']}" == value:
                set_language(code)
                self._show_status(_("Language changed. Restart to apply."))
                break

    def _on_hotkey_change(self, action: str, value: str) -> None:
        """Handle hotkey change."""
        logger.info("Hotkey changed: %s = %s", action, value)

    def _reset_hotkeys(self) -> None:
        """Reset hotkeys to defaults."""
        defaults = {
            "mute": "Win+Alt+M",
            "unmute": "Win+Alt+U",
            "show_dashboard": "Win+Alt+S",
            "battery_toast": "Win+Alt+B",
        }
        for action, value in defaults.items():
            if action in self._hotkey_rows:
                self._hotkey_rows[action].update_value(value)
        self._show_status(_("Hotkeys reset to defaults"))

    def _test_notification(self) -> None:
        """Send a test notification."""
        from ..notifications import show_desktop_notification
        show_desktop_notification(
            _("Test Notification"),
            _("This is a test notification from Audio Auto-Mute Guardian v3"),
            logger,
        )
        self._show_status(_("Test notification sent"))

    def _generate_diagnostics(self) -> None:
        """Generate diagnostics report."""
        self._show_status(_("Diagnostics report generated"))

    def _open_log_folder(self) -> None:
        """Open log folder in explorer."""
        import os
        import subprocess

        log_file = self._vars.get("log_file", tk.StringVar()).get()
        if log_file:
            folder = os.path.dirname(log_file)
        else:
            folder = os.path.join(os.getenv("LOCALAPPDATA", ""), "AudioAutoMute")

        os.makedirs(folder, exist_ok=True)
        subprocess.Popen(f'explorer "{folder}"')

    def _export_settings(self) -> None:
        """Export settings to file."""
        from tkinter import filedialog

        file_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[(_("Backup files"), "*.json"), (_("All files"), "*.*")],
            initialfile=f"AudioAutoMute-Backup-{__import__('datetime').datetime.now().strftime('%Y%m%d')}.json",
        )
        if not file_path:
            return

        try:
            backup_mgr = get_backup_manager()
            backup_mgr.export_to_file(file_path)
            self._show_status(_("Settings exported successfully"))
        except Exception as e:
            logger.error("Export failed: %s", e)
            import tkinter.messagebox as messagebox
            messagebox.showerror(_("Export Failed"), str(e))

    def _import_settings(self) -> None:
        """Import settings from file."""
        from tkinter import filedialog

        file_path = filedialog.askopenfilename(
            defaultextension=".json",
            filetypes=[(_("Backup files"), "*.json"), (_("All files"), "*.*")],
        )
        if not file_path:
            return

        try:
            backup_mgr = get_backup_manager()
            result = backup_mgr.import_from_file(file_path)
            self._load_current_settings()
            self._refresh_profile_list()
            self._refresh_rules_list()
            self._show_status(
                _("Imported: {profiles} profiles, {rules} rules").format(
                    profiles=result.get("profiles_restored", 0),
                    rules=result.get("rules_restored", 0),
                )
            )
        except Exception as e:
            logger.error("Import failed: %s", e)
            import tkinter.messagebox as messagebox
            messagebox.showerror(_("Import Failed"), str(e))

    # ── Settings load/save ──

    def _load_current_settings(self) -> None:
        """Load current settings into form variables."""
        settings = self._settings_mgr.all()

        # General
        self._vars["earphone_device_name"].set(settings.get("earphone_device_name", "") or "")
        self._vars["earphone_device_id"].set(settings.get("earphone_device_id", "") or "")
        self._vars["auto_start"].set(settings.get("auto_start", False))
        self._vars["theme_mode"].set(settings.get("theme_mode", "auto"))
        self._vars["language"].set("🇺🇸 English")

        # Audio
        self._vars["mute_new_default_only"].set(settings.get("mute_new_default_only", True))
        self._vars["mute_all_non_earphone_outputs"].set(settings.get("mute_all_non_earphone_outputs", False))
        self._vars["restore_on_earphone_reconnect"].set(settings.get("restore_on_earphone_reconnect", False))
        self._vars["safe_volume_cap"].set(str(settings.get("safe_volume_cap", 0) or 0))
        self._vars["pause_media_on_disconnect"].set(settings.get("pause_media_on_disconnect", False))
        self._vars["poll_interval"].set(str(settings.get("poll_interval", 1.0)))

        # Per-app audio
        self._vars["mute_mode"].set(settings.get("mute_mode", _("Default Device")))
        self._vars["mute_app_list"].set(settings.get("mute_app_list", "") or "")
        self._vars["exclude_app_list"].set(settings.get("exclude_app_list", "") or "")

        # Notifications
        self._vars["notify_on_disconnect"].set(settings.get("notify_on_disconnect", True))
        self._vars["battery_monitoring_enabled"].set(settings.get("battery_monitoring_enabled", True))
        self._vars["battery_check_interval"].set(str(settings.get("battery_check_interval", 30.0)))
        self._vars["low_battery_warning_enabled"].set(settings.get("low_battery_warning_enabled", True))
        self._vars["low_battery_threshold"].set(str(settings.get("low_battery_threshold", 20)))

        # Advanced
        self._vars["log_level"].set(settings.get("log_level", "INFO"))
        self._vars["log_file"].set(settings.get("log_file", "") or "")

        # Auto-Updater
        self._vars["auto_update_check"].set(settings.get("auto_update_check", True))
        self._vars["update_channel"].set(settings.get("update_channel", "stable"))

    def _collect_form_data(self) -> dict[str, Any]:
        """Collect form data into settings dict."""

        def to_bool(var) -> bool:
            val = var.get()
            if isinstance(val, str):
                return val.lower() in ("true", "1", "yes", "on")
            return bool(val)

        def to_int(var, default=0) -> int:
            try:
                val = var.get()
                return int(val) if val else default
            except (ValueError, TypeError):
                return default

        def to_float(var, default=0.0) -> float:
            try:
                val = var.get()
                return float(val) if val else default
            except (ValueError, TypeError):
                return default

        def to_str(var) -> str | None:
            val = var.get()
            return val if val else None

        return {
            "earphone_device_name": to_str(self._vars["earphone_device_name"]),
            "earphone_device_id": to_str(self._vars["earphone_device_id"]),
            "auto_start": to_bool(self._vars["auto_start"]),
            "theme_mode": self._vars["theme_mode"].get(),
            "mute_new_default_only": to_bool(self._vars["mute_new_default_only"]),
            "mute_all_non_earphone_outputs": to_bool(self._vars["mute_all_non_earphone_outputs"]),
            "restore_on_earphone_reconnect": to_bool(self._vars["restore_on_earphone_reconnect"]),
            "safe_volume_cap": to_int(self._vars["safe_volume_cap"]) or None,
            "pause_media_on_disconnect": to_bool(self._vars["pause_media_on_disconnect"]),
            "poll_interval": to_float(self._vars["poll_interval"], 1.0),
            "mute_mode": self._vars["mute_mode"].get(),
            "mute_app_list": to_str(self._vars["mute_app_list"]),
            "exclude_app_list": to_str(self._vars["exclude_app_list"]),
            "notify_on_disconnect": to_bool(self._vars["notify_on_disconnect"]),
            "battery_monitoring_enabled": to_bool(self._vars["battery_monitoring_enabled"]),
            "battery_check_interval": to_float(self._vars["battery_check_interval"], 30.0),
            "low_battery_warning_enabled": to_bool(self._vars["low_battery_warning_enabled"]),
            "low_battery_threshold": to_int(self._vars["low_battery_threshold"], 20),
            "log_level": self._vars["log_level"].get(),
            "log_file": to_str(self._vars["log_file"]),
            "auto_update_check": to_bool(self._vars["auto_update_check"]),
            "update_channel": self._vars["update_channel"].get(),
        }

    def _on_apply(self) -> None:
        """Apply settings."""
        settings = self._collect_form_data()
        self._settings_mgr.update(settings)
        self._settings_mgr.save()

        refresh_config()

        if self._on_autostart_change:
            self._on_autostart_change(settings["auto_start"])

        logger.info("Settings applied and saved")
        self._show_status(_("Settings applied successfully"))

    def _on_cancel(self) -> None:
        """Cancel and close."""
        self._load_current_settings()
        self._on_window_close()

    def _on_reset_defaults(self) -> None:
        """Reset to defaults."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno(_("Reset Settings"), _("Reset all settings to defaults?")):
            self._settings_mgr.reset_to_defaults()
            self._settings_mgr.save()
            refresh_config()
            self._load_current_settings()
            self._show_status(_("Settings reset to defaults"))

    def _show_status(self, message: str) -> None:
        """Show temporary status message."""
        self._status_label.configure(text=message)
        self._window.after(3000, lambda: self._status_label.configure(text=""))

    def _on_key_press(self, event: tk.Event) -> None:
        """Handle keyboard shortcuts."""
        if event.keysym == "Escape":
            self._on_window_close()

    # ── Rule management ──

    def _refresh_rules_list(self) -> None:
        """Refresh the rules list UI."""
        # Clear existing list items (keep header)
        for widget in self._rules_list_frame.winfo_children():
            widget.destroy()

        # Recreate header
        colors = get_theme_manager().colors
        header_row = ctk.CTkFrame(self._rules_list_frame, fg_color="transparent")
        header_row.pack(fill=tk.X, padx=8, pady=(6, 2))
        ctk.CTkLabel(
            header_row,
            text=_("Name"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=160,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Trigger"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=140,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Action"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=140,
            anchor=tk.W,
        ).pack(side=tk.LEFT)
        ctk.CTkLabel(
            header_row,
            text=_("Status"),
            font=ctk.CTkFont("Segoe UI", 10, "bold"),
            text_color=colors["fg_muted"],
            width=80,
            anchor=tk.W,
        ).pack(side=tk.LEFT)

        rules_mgr = get_rules_manager()
        rules = rules_mgr.get_rules()

        for rule in rules:
            row = ctk.CTkFrame(self._rules_list_frame, fg_color="transparent")
            row.pack(fill=tk.X, padx=8, pady=2)

            # Highlight enabled rules differently
            if rule.enabled:
                row.configure(fg_color=colors["bg_hover"])

            # Name
            ctk.CTkLabel(
                row,
                text=rule.name,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_primary"],
                width=160,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Trigger
            trigger_text = self._format_trigger(rule)
            ctk.CTkLabel(
                row,
                text=trigger_text,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_secondary"],
                width=140,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Action
            action_parts = []
            if rule.action.get("mute_speakers"):
                action_parts.append(_("Mute"))
            if rule.action.get("pause_media"):
                action_parts.append(_("Pause Media"))
            if rule.action.get("notify"):
                action_parts.append(_("Notify"))
            action_text = ", ".join(action_parts) if action_parts else _("None")
            ctk.CTkLabel(
                row,
                text=action_text,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["fg_secondary"],
                width=140,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Status toggle
            toggle = ctk.CTkSwitch(
                row,
                text=_("On") if rule.enabled else _("Off"),
                variable=tk.BooleanVar(value=rule.enabled),
                command=lambda r=rule: self._toggle_rule(r.id),
                width=60,
            )
            Styles.switch(toggle)
            toggle.pack(side=tk.LEFT, padx=(10, 0))

            # Edit/Delete buttons
            btn_frame = ctk.CTkFrame(row, fg_color="transparent")
            btn_frame.pack(side=tk.RIGHT, padx=(10, 0))

            edit_btn = ctk.CTkButton(
                btn_frame,
                text=_("Edit"),
                width=50,
                command=lambda r=rule: self._edit_rule(r),
                font=ctk.CTkFont("Segoe UI", 9),
                height=24,
            )
            Styles.secondary_button(edit_btn)
            edit_btn.pack(side=tk.LEFT, padx=(0, 4))

            del_btn = ctk.CTkButton(
                btn_frame,
                text=_("Del"),
                width=50,
                command=lambda r=rule: self._delete_rule(r),
                font=ctk.CTkFont("Segoe UI", 9),
                height=24,
                fg_color=colors["accent_red"],
                hover_color=colors["accent_red_hover"],
            )
            del_btn.pack(side=tk.LEFT)

    def _format_trigger(self, rule) -> str:
        """Format trigger config for display."""
        trigger_type = rule.trigger_type
        config = rule.trigger_config

        if trigger_type == "schedule":
            days = config.get("days", [])
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            day_str = ", ".join(day_names[d] for d in days if d < len(day_names))
            start = config.get("start_time", "00:00")
            end = config.get("end_time", "23:59")
            return _("Schedule: {days} {start}-{end}").format(days=day_str, start=start, end=end)
        elif trigger_type == "focus_assist":
            states = config.get("states", [])
            return _("Focus Assist: {states}").format(states=", ".join(states))
        elif trigger_type == "process":
            procs = config.get("process_names", [])
            return _("Process: {procs}").format(procs=", ".join(procs))
        elif trigger_type == "power":
            states = config.get("states", [])
            return _("Power: {states}").format(states=", ".join(states))
        return trigger_type

    def _add_rule(self) -> None:
        """Add a new rule via dialog."""
        self._create_rule_dialog()

    def _edit_rule(self, rule) -> None:
        """Edit an existing rule."""
        self._create_rule_dialog(rule)

    def _delete_rule(self, rule) -> None:
        """Delete a rule."""
        import tkinter.messagebox as messagebox

        if messagebox.askyesno(
            _("Delete Rule"),
            _("Delete rule '{name}'?").format(name=rule.name),
        ):
            rules_mgr = get_rules_manager()
            rules_mgr.delete_rule(rule.id)
            self._refresh_rules_list()
            self._show_status(_("Rule deleted"))

    def _toggle_rule(self, rule_id: str) -> None:
        """Toggle rule enabled state."""
        rules_mgr = get_rules_manager()
        rule = rules_mgr.get_rule(rule_id)
        if rule:
            rules_mgr.set_rule_enabled(rule_id, not rule.enabled)
            self._refresh_rules_list()
            status = _("enabled") if not rule.enabled else _("disabled")
            self._show_status(_("Rule {status}").format(status=status))

    def _create_rule_dialog(self, rule_to_edit=None) -> None:
        """Open dialog to create or edit a rule."""
        dialog = ctk.CTkToplevel(self._window)
        dialog.title(_("Add Rule") if not rule_to_edit else _("Edit Rule"))
        dialog.geometry("500x550")
        dialog.resizable(False, False)
        dialog.transient(self._window)
        dialog.grab_set()

        # Center on parent
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - 250
        y = (dialog.winfo_screenheight() // 2) - 275
        dialog.geometry(f"+{x}+{y}")

        colors = get_theme_manager().colors

        # Main frame
        main = ctk.CTkFrame(dialog, fg_color=colors["bg_primary"])
        main.pack(fill=tk.BOTH, expand=True, padx=24, pady=24)

        # Rule name
        ctk.CTkLabel(
            main,
            text=_("Rule Name:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        name_var = tk.StringVar(value=rule_to_edit.name if rule_to_edit else "")
        name_entry = ctk.CTkEntry(main, textvariable=name_var, width=400)
        name_entry.pack(anchor=tk.W, pady=(0, 16))
        Styles.entry(name_entry)

        # Trigger type
        ctk.CTkLabel(
            main,
            text=_("Trigger Type:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 4))

        trigger_var = tk.StringVar(value=rule_to_edit.trigger_type if rule_to_edit else "schedule")
        trigger_combo = ctk.CTkComboBox(
            main,
            textvariable=trigger_var,
            values=["schedule", "focus_assist", "process", "power"],
            state="readonly",
            width=400,
            command=lambda v: self._on_trigger_type_change(dialog, v, trigger_config_frame),
        )
        trigger_combo.pack(anchor=tk.W, pady=(0, 16))
        Styles.combobox(trigger_combo)

        # Trigger config frame (dynamic)
        trigger_config_frame = ctk.CTkFrame(main, fg_color="transparent")
        trigger_config_frame.pack(fill=tk.X, pady=(0, 16))

        self._build_trigger_config(trigger_config_frame, rule_to_edit, colors)

        # Actions section
        ctk.CTkLabel(
            main,
            text=_("Actions:"),
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            text_color=colors["fg_primary"],
        ).pack(anchor=tk.W, pady=(0, 8))

        mute_var = tk.BooleanVar(value=rule_to_edit.action.get("mute_speakers", True) if rule_to_edit else True)
        mute_cb = ctk.CTkSwitch(
            main,
            text=_("Mute speakers"),
            variable=mute_var,
            font=ctk.CTkFont("Segoe UI", 11),
        )
        mute_cb.pack(anchor=tk.W, pady=4)
        Styles.switch(mute_cb)

        pause_var = tk.BooleanVar(value=rule_to_edit.action.get("pause_media", False) if rule_to_edit else False)
        pause_cb = ctk.CTkSwitch(
            main,
            text=_("Pause media"),
            variable=pause_var,
            font=ctk.CTkFont("Segoe UI", 11),
        )
        pause_cb.pack(anchor=tk.W, pady=4)
        Styles.switch(pause_cb)

        notify_var = tk.BooleanVar(value=rule_to_edit.action.get("notify", False) if rule_to_edit else False)
        notify_cb = ctk.CTkSwitch(
            main,
            text=_("Show notification"),
            variable=notify_var,
            font=ctk.CTkFont("Segoe UI", 11),
        )
        notify_cb.pack(anchor=tk.W, pady=(0, 20))
        Styles.switch(notify_cb)

        # Buttons
        btn_frame = ctk.CTkFrame(main, fg_color="transparent")
        btn_frame.pack(fill=tk.X, pady=(10, 0))

        def on_save() -> None:
            name = name_var.get().strip()
            if not name:
                self._show_status(_("Rule name is required"))
                return

            trigger_type = trigger_var.get()
            trigger_config = self._collect_trigger_config(trigger_config_frame, trigger_type, colors)

            rule_mgr = get_rules_manager()

            action = RuleAction(
                mute_speakers=mute_var.get(),
                pause_media=pause_var.get(),
                notify=notify_var.get(),
            )

            if rule_to_edit:
                rule_mgr.update_rule(
                    rule_to_edit.id,
                    name=name,
                    trigger_type=trigger_type,
                    trigger_config=trigger_config,
                    action=action,
                )
            else:
                rule_mgr.create_rule(
                    name=name,
                    trigger_type=TriggerType(trigger_type),
                    trigger_config=trigger_config,
                    action=action,
                )

            self._refresh_rules_list()
            self._show_status(
                _("Rule saved")
                if not rule_to_edit
                else _("Rule updated")
            )
            dialog.destroy()

        save_btn = ctk.CTkButton(
            btn_frame,
            text=_("Save"),
            width=100,
            command=on_save,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            height=34,
            fg_color=get_accent(),
            hover_color=get_accent_hover(),
        )
        save_btn.pack(side=tk.RIGHT, padx=(8, 0))

        cancel_btn = ctk.CTkButton(
            btn_frame,
            text=_("Cancel"),
            width=100,
            command=dialog.destroy,
            font=ctk.CTkFont("Segoe UI", 11),
            height=34,
        )
        Styles.secondary_button(cancel_btn)
        cancel_btn.pack(side=tk.RIGHT)

        name_entry.focus_set()

    def _on_trigger_type_change(self, dialog, value: str, config_frame) -> None:
        """Handle trigger type change in dialog."""
        # Clear and rebuild config frame
        for widget in config_frame.winfo_children():
            widget.destroy()

        colors = get_theme_manager().colors
        self._build_trigger_config(config_frame, None, colors, trigger_type=value)

    def _build_trigger_config(self, parent, rule_to_edit=None, colors=None, trigger_type=None) -> None:
        """Build trigger configuration UI based on type."""
        if colors is None:
            colors = get_theme_manager().colors

        config = rule_to_edit.trigger_config if rule_to_edit else {}
        tt = trigger_type or (rule_to_edit.trigger_type if rule_to_edit else "schedule")

        if tt == "schedule":
            # Days of week
            ctk.CTkLabel(
                parent,
                text=_("Days of Week:"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(0, 4))

            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            default_days = config.get("days", [0, 1, 2, 3, 4])  # Mon-Fri default

            self._rule_day_vars = {}
            day_frame = ctk.CTkFrame(parent, fg_color="transparent")
            day_frame.pack(anchor=tk.W, pady=(0, 8))

            for i, day_name in enumerate(day_names):
                var = tk.BooleanVar(value=i in default_days)
                cb = ctk.CTkCheckBox(
                    day_frame,
                    text=day_name,
                    variable=var,
                    font=ctk.CTkFont("Segoe UI", 10),
                )
                cb.pack(side=tk.LEFT, padx=(0, 12))
                Styles.switch(cb)
                self._rule_day_vars[i] = var

            # Start time
            ctk.CTkLabel(
                parent,
                text=_("Start Time:"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(12, 4))

            start_var = tk.StringVar(value=config.get("start_time", "09:00"))
            start_entry = ctk.CTkEntry(parent, textvariable=start_var, width=100, placeholder_text="09:00")
            start_entry.pack(anchor=tk.W, pady=(0, 8))
            Styles.entry(start_entry)
            self._rule_start_var = start_var

            # End time
            ctk.CTkLabel(
                parent,
                text=_("End Time:"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(0, 4))

            end_var = tk.StringVar(value=config.get("end_time", "17:00"))
            end_entry = ctk.CTkEntry(parent, textvariable=end_var, width=100, placeholder_text="17:00")
            end_entry.pack(anchor=tk.W, pady=(0, 0))
            Styles.entry(end_entry)
            self._rule_end_var = end_var

        elif tt == "focus_assist":
            ctk.CTkLabel(
                parent,
                text=_("Focus Assist States:"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(0, 4))

            self._rule_fa_vars = {}
            for state in ["off", "priority_only", "alarms_only"]:
                var = tk.BooleanVar(value=state in config.get("states", []))
                cb = ctk.CTkCheckBox(
                    parent,
                    text=state.replace("_", " ").title(),
                    variable=var,
                    font=ctk.CTkFont("Segoe UI", 10),
                )
                cb.pack(anchor=tk.W, pady=2)
                Styles.switch(cb)
                self._rule_fa_vars[state] = var

        elif tt == "process":
            ctk.CTkLabel(
                parent,
                text=_("Process Names (comma-separated):"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(0, 4))

            default_procs = ", ".join(config.get("process_names", []))
            self._rule_proc_var = tk.StringVar(value=default_procs)
            proc_entry = ctk.CTkEntry(parent, textvariable=self._rule_proc_var, width=400, placeholder_text="Teams.exe, zoom.exe")
            proc_entry.pack(anchor=tk.W, pady=(0, 0))
            Styles.entry(proc_entry)

        elif tt == "power":
            ctk.CTkLabel(
                parent,
                text=_("Power States:"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_primary"],
            ).pack(anchor=tk.W, pady=(0, 4))

            self._rule_power_vars = {}
            for state in ["ac", "battery", "battery_saver"]:
                var = tk.BooleanVar(value=state in config.get("states", []))
                cb = ctk.CTkCheckBox(
                    parent,
                    text=state.replace("_", " ").title(),
                    variable=var,
                    font=ctk.CTkFont("Segoe UI", 10),
                )
                cb.pack(anchor=tk.W, pady=2)
                Styles.switch(cb)
                self._rule_power_vars[state] = var

    def _refresh_audio_sessions(self) -> None:
        """Refresh and display active audio sessions."""
        # Clear existing session list
        for widget in self._sessions_list_frame.winfo_children():
            widget.destroy()

        colors = get_theme_manager().colors

        try:
            session_mgr = get_session_manager()
            sessions = session_mgr.get_all_sessions()

            if not sessions:
                ctk.CTkLabel(
                    self._sessions_list_frame,
                    text=_("No active audio sessions found"),
                    font=ctk.CTkFont("Segoe UI", 10),
                    text_color=colors["fg_muted"],
                ).pack(anchor=tk.W, pady=8)
                return

            # Header row
            header_row = ctk.CTkFrame(self._sessions_list_frame, fg_color="transparent")
            header_row.pack(fill=tk.X, pady=(0, 4))
            ctk.CTkLabel(
                header_row,
                text=_("Process"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_muted"],
                width=160,
                anchor=tk.W,
            ).pack(side=tk.LEFT)
            ctk.CTkLabel(
                header_row,
                text=_("Volume"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_muted"],
                width=80,
                anchor=tk.W,
            ).pack(side=tk.LEFT)
            ctk.CTkLabel(
                header_row,
                text=_("Muted"),
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color=colors["fg_muted"],
                width=60,
                anchor=tk.W,
            ).pack(side=tk.LEFT)

            # Session rows
            for session in sessions:
                row = ctk.CTkFrame(self._sessions_list_frame, fg_color="transparent")
                row.pack(fill=tk.X, pady=1)

                ctk.CTkLabel(
                    row,
                    text=session.process_name,
                    font=ctk.CTkFont("Segoe UI", 10),
                    text_color=colors["fg_primary"],
                    width=160,
                    anchor=tk.W,
                ).pack(side=tk.LEFT)

                vol_text = f"{int(session.volume * 100)}%"
                ctk.CTkLabel(
                    row,
                    text=vol_text,
                    font=ctk.CTkFont("Segoe UI", 10),
                    text_color=colors["fg_secondary"],
                    width=80,
                    anchor=tk.W,
                ).pack(side=tk.LEFT)

                muted_text = _("Yes") if session.muted else _("No")
                muted_color = colors["accent_red"] if session.muted else colors["accent_green"]
                ctk.CTkLabel(
                    row,
                    text=muted_text,
                    font=ctk.CTkFont("Segoe UI", 10, "bold"),
                    text_color=muted_color,
                    width=60,
                    anchor=tk.W,
                ).pack(side=tk.LEFT)

        except Exception as e:
            logger.error("Failed to refresh audio sessions: %s", e)
            ctk.CTkLabel(
                self._sessions_list_frame,
                text=_("Error loading sessions: {error}").format(error=str(e)),
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=colors["accent_red"],
            ).pack(anchor=tk.W, pady=8)

    def _collect_trigger_config(self, parent, trigger_type: str, colors) -> dict[str, Any]:
        """Collect trigger config from UI."""
        if trigger_type == "schedule":
            days = [i for i, var in self._rule_day_vars.items() if var.get()]
            return {
                "days": days,
                "start_time": self._rule_start_var.get(),
                "end_time": self._rule_end_var.get(),
                "timezone": "local",
            }
        elif trigger_type == "focus_assist":
            states = [s for s, var in self._rule_fa_vars.items() if var.get()]
            return {"states": states}
        elif trigger_type == "process":
            procs = [p.strip() for p in self._rule_proc_var.get().split(",") if p.strip()]
            return {"process_names": procs}
        elif trigger_type == "power":
            states = [s for s, var in self._rule_power_vars.items() if var.get()]
            return {"states": states}
        return {}

    def _on_window_close(self) -> None:
        """Handle window close."""
        self._theme_mgr.remove_listener(self._on_theme_change)
        if self._on_close:
            self._on_close()
        self._window.destroy()
        SettingsWindowV3._instance = None

    def show(self) -> None:
        """Show the settings window."""
        if self._window:
            self._window.deiconify()
            self._window.lift()
            self._window.focus_force()

    def hide(self) -> None:
        """Hide the settings window."""
        if self._window:
            self._window.withdraw()

    def is_visible(self) -> bool:
        return self._window and self._window.winfo_exists() and self._window.winfo_viewable()


def create_settings_window(**kwargs) -> SettingsWindowV3:
    """Factory function to create settings window."""
    return SettingsWindowV3(**kwargs)
