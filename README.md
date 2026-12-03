# Audio Auto-Mute Guardian v3.0.0

[![Windows Audio Tests](https://github.com/farmanullah1/audio-auto-mute-Python/actions/workflows/test.yml/badge.svg)](https://github.com/farmanullah1/audio-auto-mute-Python/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/Python-3.10%2B-brightgreen.svg)](https://www.python.org/)
[![Platform: Windows 10 / 11](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg)](https://www.microsoft.com/windows)
[![Release v3.0.0](https://img.shields.io/github/v/release/farmanullah1/audio-auto-mute-Python?include_prereleases)](https://github.com/farmanullah1/audio-auto-mute-Python/releases)

A modern, feature-rich Windows desktop application that **automatically mutes system audio when wireless earphones disconnect**. Built with CustomTkinter, Windows Core Audio API (via `pycaw`), and pystray for a polished, reliable experience.

![Dashboard](assets/images/dashboard.svg)

---

## 🔒 Safety & Privacy Guarantee

* **Active only when running**: Runs as a background service with system tray icon
* **Clean exit**: Unregisters all callbacks and restores audio state on exit
* **No hidden daemons**: Runs as a standard user process (admin only needed for installation)
* **No telemetry**: 100% offline, zero analytics, zero network connections (except optional update checks)
* **Encrypted backups**: Settings export/import uses AES-256-GCM with Windows DPAPI key derivation
* **Open source**: MIT License - free for personal and commercial use

---

## ✨ Features (v3.0.0)

### 🎧 Core Audio Protection
* **Earphone Disconnect Detection**: Automatically mutes speakers when wireless earphones disconnect using Windows Core Audio API (`IMMNotificationClient`, < 20ms response)
* **Per-App Volume Control**: Mute specific applications instead of system default (WASAPI `ISimpleAudioVolume`)
* **Safe Volume Cap**: Cap speaker volume when muting to protect hearing
* **Media Pause**: Send Media Play/Pause keystroke on disconnect

### 🖥️ Modern GUI (CustomTkinter)
* **Dashboard**: Live status, earphone connection, battery levels, protection state with animated badges
* **Battery Chart**: Interactive line chart with green/yellow/red zones, tooltips, and time-range selector (1h/6h/24h)
* **Dark/Light/System Themes**: Instant theme switching with accent color support
* **Animations**: Pulse (armed) / shake (muted) status badges, fade-in entrances, hover states
* **Responsive Layout**: Adapts to window size with breakpoint-based column layouts
* **Keyboard Navigation**: Esc to close, Enter/Space to activate buttons, full Tab order

![Settings](assets/images/settings.svg)

### 📱 System Tray
* **4-State Tray Icon**: Armed (green, pulsing), Standby (gray), Muted (red, shaking), Error (orange)
* **Context Menu**: Show/Hide dashboard, mute/unmute, battery toast, settings, auto-start toggle, exit
* **Auto-Start on Login**: Windows Startup folder integration

### 👤 Per-Device Profiles (NEW in v3.0.0)
* **Auto-Switching**: Different settings automatically apply when specific earphones connect
* **Device Matching**: By exact Core Audio Endpoint ID or friendly name substring
* **Profile Management**: Create, edit, delete, and switch profiles from Settings UI
* **Profile Settings**: Each profile can have its own mute mode, volume cap, poll interval, etc.

### ⏰ Scheduled Rules & Focus Modes (NEW in v3.0.0)
* **Schedule Rules**: Auto-mute during specific days/times (e.g., work hours 9-17 Mon-Fri)
* **Focus Assist Integration**: Mute when Windows Focus Assist is active
* **Process Rules**: Mute when specific apps are running (e.g., Teams.exe, zoom.exe)
* **Power Rules**: Mute on battery saver or AC power changes
* **Rule Actions**: Mute speakers, pause media, show notification
* **Priority Ordering**: Drag-and-drop rule priority

### 🔐 Backup & Cloud Sync (NEW in v3.0.0)
* **Encrypted Export/Import**: AES-256-GCM encryption with Windows DPAPI key derivation
* **GitHub Gist Sync**: Optional cloud sync via GitHub Gist (requires personal access token)
* **Backup Verification**: Version checking and integrity validation

### 🔄 Auto-Updater (NEW in v3.0.0)
* **GitHub Releases Integration**: Automatic check for new versions
* **SemVer Comparison**: Intelligent version comparison
* **SHA256 Verification**: Secure download verification
* **Silent Install**: One-click update with silent NSIS installation

### 🌐 Internationalization (NEW in v3.0.0)
* **6 Languages**: English, Spanish, German, French, Chinese (Simplified), Japanese
* **Instant Switching**: Language changes apply immediately (restart recommended for full coverage)
* **gettext Pipeline**: Professional translation workflow with `.po`/`.mo` files

### 🖥️ Background Service Mode (NEW in v3.0.0)
* **Windows Service**: Run as NSSM service, starts at boot (no user login required)
* **JSON-RPC IPC**: Named pipe communication between service and GUI
* **Headless Operation**: Core monitoring runs without GUI
* **State Broadcasting**: Service pushes state changes to connected GUI clients

---

## 📦 Installation

### Option 1: Windows Installer (Recommended)

1. Download the latest **`AudioAutoMute_Setup_v3.0.0.exe`** from [Releases](https://github.com/farmanullah1/audio-auto-mute-Python/releases)
2. Right-click → **Run as administrator**
3. Follow the setup wizard

**What gets installed:**
- `AudioAutoMute.exe` in `C:\Program Files\Audio Auto-Mute Guardian v3\`
- Desktop shortcut
- Start Menu shortcuts (App + Uninstall)
- Startup folder shortcut for auto-start on login
- Windows Service (optional, for background operation)

**Uninstall:** Use Start Menu uninstaller or Windows Settings → Apps → Installed apps.

### Option 2: From Source (Developers)

```powershell
git clone https://github.com/farmanullah1/audio-auto-mute-Python.git
cd audio-auto-mute-Python
py -m pip install -e .[dev]
```

---

## 💻 Quick Start

### GUI Mode (Default)
```powershell
# Start the modern GUI (installed version)
AudioAutoMute.exe

# Or from source
python -m audio_auto_mute.v3
```

### CLI Mode (Legacy)
```powershell
# Query earphone battery level
audio-auto-mute --battery

# List all audio devices
audio-auto-mute --list-devices

# Test mute functionality
audio-auto-mute --test-mute

# Run as background service
audio-auto-mute-service install --start auto
audio-auto-mute-service start
```

### CLI Options
| Argument | Description | Example |
| :--- | :--- | :--- |
| `--gui` | Run with modern CustomTkinter GUI (default) | `audio-auto-mute --gui` |
| `--cli` | Run in console/CLI mode (legacy) | `audio-auto-mute --cli` |
| `--service` | Run as Windows background service | `audio-auto-mute --service` |
| `--battery` | Query earphone battery percentage, then exit | `audio-auto-mute --battery` |
| `--list-devices` | List all audio endpoints with state and IDs | `audio-auto-mute --list-devices` |
| `--test-mute` | Test mute on default speaker, then exit | `audio-auto-mute --test-mute` |
| `--device <NAME>` | Target specific earphone name/substring | `audio-auto-mute --device "Sony WH-1000XM4"` |
| `--restore` | Unmute when earphones reconnect | `audio-auto-mute --restore` |
| `--pause-media` | Send Play/Pause keystroke on disconnect | `audio-auto-mute --pause-media` |
| `--debug` | Enable verbose debug logging | `audio-auto-mute --debug` |
| `--log-file <PATH>` | Write logs to rotating file | `audio-auto-mute --log-file guardian.log` |
| `--language <CODE>` | Set UI language (en, es, de, fr, zh_CN, ja) | `audio-auto-mute --language es` |

---

## ⚙️ Configuration

Settings are stored in Windows Registry (`HKCU`) with JSON fallback. Access via Settings dialog or CLI:

```json
{
  "earphone_device_name": "Sony WH-1000XM5",
  "earphone_device_id": "{0.0.1.00000000}.{...}",
  "mute_mode": "default_device",
  "mute_app_list": ["chrome.exe", "spotify.exe"],
  "exclude_app_list": ["discord.exe"],
  "mute_new_default_only": true,
  "mute_all_non_earphone_outputs": false,
  "restore_on_earphone_reconnect": false,
  "pause_media_on_disconnect": false,
  "notify_on_disconnect": true,
  "safe_volume_cap": null,
  "poll_interval": 1.0,
  "battery_monitoring_enabled": true,
  "battery_check_interval": 30.0,
  "low_battery_warning_enabled": true,
  "low_battery_threshold": 20,
  "auto_start": true,
  "theme_mode": "auto",
  "language": "en",
  "auto_update_check": true,
  "update_channel": "stable",
  "log_level": "INFO"
}
```

---

## 🏗️ Architecture

![Architecture](assets/images/architecture.svg)

### Layer Overview
| Layer | Technology | Responsibility |
| :--- | :--- | :--- |
| **GUI** | CustomTkinter + pystray | Dashboard, settings, tray, hotkeys |
| **Core** | pycaw + comtypes | Audio device monitoring, mute/restore |
| **Service** | NSSM + JSON-RPC | Background service, IPC |
| **Rules** | Python stdlib | Schedule, focus assist, process, power triggers |
| **Backup** | cryptography + DPAPI | AES-256-GCM encrypted export/import |
| **Updater** | GitHub Releases API | Auto-update check and install |

### Key Reliability Fixes (P0)
- Explicit COM MTA initialization (`CoInitializeEx(COINIT_MULTITHREADED)`)
- Heartbeat re-registration race condition fix
- Signal handler deadlock prevention via deferred cleanup
- Busy-wait replaced with `threading.Condition`
- Python 3.14 compatibility (custom `WNDCLASSEXW`, 64-bit WPARAM/LPARAM)

---

## 🧪 Testing

```powershell
# Run all 28 unit tests
python -m pytest

# Run with coverage
python -m pytest --cov=audio_auto_mute

# Lint
python -m ruff check audio_auto_mute/v3/

# Type check
python -m mypy audio_auto_mute/v3/
```

**Test Coverage:**
- Audio mute/restore logic with safety checks
- COM callback handling (device change, state change, removal)
- Battery monitoring (live query, disconnected labeling, no-guessing policy)
- Low-battery warnings with anti-spam latching
- Sleep/wake resilience and COM re-acquisition
- CLI argument parsing and configuration
- Profile matching and auto-switching
- Rule evaluation (schedule, focus assist, process, power)

---

## 🔧 Building from Source

```powershell
# Install build dependencies
py -m pip install -e .[dev]

# Run tests
python -m pytest

# Build standalone executable (PyInstaller)
pyinstaller --clean pyproject.toml

# Build NSIS installer (requires NSIS 3.x)
makensis /DVERSION=3.0.0 /DOUTPUT=AudioAutoMute_Setup_v3.0.0.exe installer/AudioAutoMute.nsi

# Extract translations (i18n)
pybabel extract -F babel.cfg -o locale/messages.pot audio_auto_mute/v3/
pybabel init -i locale/messages.pot -d locale -D messages -l es
pybabel compile -d locale -D messages
```

---

## 📄 License

MIT License. Free for personal and commercial use.

---

## 🙏 Acknowledgments

- [pycaw](https://github.com/AndreMiras/pycaw) - Python Core Audio Windows Library
- [comtypes](https://github.com/enthought/comtypes) - Pure Python COM package
- [customtkinter](https://github.com/TomSchimansky/CustomTkinter) - Modern Tkinter widgets
- [pystray](https://github.com/moses-palmer/pystray) - System tray icons
- [darkdetect](https://github.com/nilsdepp/darkdetect) - System theme detection
- NSIS - Nullsoft Scriptable Install System
- PyInstaller - Python application bundler
- [cryptography](https://github.com/pyca/cryptography) - AES-256-GCM encryption