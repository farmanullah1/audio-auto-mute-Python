# Audio Auto-Mute Guardian

[![Windows Audio Tests](https://github.com/farmanullah1/audio-auto-mute-Python/actions/workflows/test.yml/badge.svg)](https://github.com/farmanullah1/audio-auto-mute-Python/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/Python-3.10%2B-brightgreen.svg)](https://www.python.org/)
[![Platform: Windows 10 / 11](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg)](https://www.microsoft.com/windows)
[![Release](https://img.shields.io/github/v/release/farmanullah1/audio-auto-mute-Python)](https://github.com/farmanullah1/audio-auto-mute-Python/releases)

A lightweight, safe, user-controlled Python 3 tool for Windows 10 & 11 that **automatically mutes system audio when battery is low or on battery power**. Built with Windows Core Audio API (via `pycaw`) for reliable audio control.

Designed for laptops to prevent unexpected audio when running on battery or when battery drops below a configurable threshold.

---

## 🔒 Safety & Privacy Guarantee

* **Active only when running**: Runs as a background service with system tray icon
* **Clean exit**: Unregisters all callbacks and restores audio state on exit
* **No hidden daemons**: Runs as a standard user process (admin only needed for installation)
* **No telemetry**: 100% offline, zero analytics, zero network connections
* **Open source**: MIT License - free for personal and commercial use

---

## ⚡ How It Works

```text
Battery Level Drops Below Threshold (e.g., 20%)
                    │
                    ▼
        Windows Core Audio API (IMMNotificationClient)
                    │
                    ▼
        Mute default playback device (speakers/headphones)
                    │
                    ▼
        Native Windows Toast Notification: "Battery low: Audio muted"
                    │
                    ▼
        Auto-restores when charger connected or battery recharged
```

---

## ✨ Features

* **Battery-Triggered Auto-Mute**: Automatically mutes audio when battery drops below configurable threshold
* **Windows Core Audio API**: Uses `IMMNotificationClient` for real-time device change detection (< 20ms)
* **System Tray Integration**: Runs in background with tray icon for status and quick controls
* **Auto-Start on Login**: Creates Startup folder shortcut for automatic launch at Windows login
* **Configurable Thresholds**: Battery percentage, mute behavior, notification preferences
* **Native Toast Notifications**: Built-in Windows notifications with zero external dependencies
* **Live Battery Monitoring**: Real-time battery percentage via Windows Configuration Manager (`cfgmgr32.dll`)
* **Modern Standby Resilient**: Self-heals and re-acquires COM enumerator after sleep/wake cycles
* **Self-Test Mode**: `--test-mute` verifies mute control in 2 seconds
* **Comprehensive CLI**: Full control via command-line arguments

---

## 📦 Installation

### Option 1: Windows Installer (Recommended)

1. Download the latest **`AudioAutoMute_Setup_v1.0.0.exe`** from [Releases](https://github.com/farmanullah1/audio-auto-mute-Python/releases)
2. Right-click → **Run as administrator**
3. Follow the setup wizard

**What gets installed:**
- `AudioAutoMute.exe` in `C:\Program Files\Audio Guardian Python\`
- Desktop shortcut
- Start Menu shortcuts (App + Uninstall)
- Startup folder shortcut for auto-start on login

**Uninstall:** Use Start Menu uninstaller or Windows Settings → Apps → Installed apps.

### Option 2: From Source (Developers)

```powershell
git clone https://github.com/farmanullah1/audio-auto-mute-Python.git
cd audio-auto-mute-Python
py -m pip install -e .[dev]
```

---

## 💻 Quick Start

### Check Battery & Audio Status
```powershell
# Query earphone battery level
audio-auto-mute --battery

# List all audio devices
audio-auto-mute --list-devices

# Test mute functionality
audio-auto-mute --test-mute
```

### Run the Guardian
```powershell
# Start with defaults (installed version)
AudioAutoMute.exe

# Or from source
python -m audio_auto_mute
```

### CLI Options
| Argument | Description | Example |
| :--- | :--- | :--- |
| `--battery` | Query earphone battery percentage, then exit | `audio-auto-mute --battery` |
| `--list-devices` | List all audio endpoints with state and IDs | `audio-auto-mute --list-devices` |
| `--test-mute` | Test mute on default speaker, then exit | `audio-auto-mute --test-mute` |
| `--device <NAME>` | Target specific earphone name/substring | `audio-auto-mute --device "Sony WH-1000XM4"` |
| `--restore` | Unmute when earphones reconnect | `audio-auto-mute --restore` |
| `--pause-media` | Send Play/Pause keystroke on disconnect | `audio-auto-mute --pause-media` |
| `--debug` | Enable verbose debug logging | `audio-auto-mute --debug` |
| `--log-file <PATH>` | Write logs to rotating file | `audio-auto-mute --log-file guardian.log` |

---

## ⚙️ Configuration

Settings in `config.json` (created on first run) or via CLI:

```json
{
  "earphone_device_name": "RONiN ECLIPSE",
  "earphone_device_id": null,
  "battery_monitoring_enabled": true,
  "battery_check_interval": 30.0,
  "low_battery_warning_enabled": true,
  "low_battery_threshold": 20,
  "mute_new_default_only": true,
  "mute_all_non_earphone_outputs": false,
  "restore_on_earphone_reconnect": false,
  "pause_media_on_disconnect": false,
  "notify_on_disconnect": true,
  "safe_volume_cap": null,
  "poll_interval": 1.0,
  "log_level": "INFO"
}
```

---

## 🧪 Testing

```powershell
# Run all 28 unit tests
python -m pytest tests/ -v

# Or with unittest
python -m unittest discover tests -v
```

**Test Coverage:**
- Audio mute/restore logic with safety checks
- COM callback handling (device change, state change, removal)
- Battery monitoring (live query, disconnected labeling, no-guessing policy)
- Low-battery warnings with anti-spam latching
- Sleep/wake resilience and COM re-acquisition
- CLI argument parsing and configuration

---

## 🏗️ Architecture

```
audio_auto_mute/
├── __init__.py              # Package metadata
├── __main__.py              # Entry point (python -m audio_auto_mute)
├── cli.py                   # Argument parsing & command dispatch
├── config.py                # Configuration management (JSON + CLI merge)
├── logger.py                # Structured logging with rotation
├── audio/
│   ├── devices.py           # Device enumeration & selection
│   ├── mute.py              # Mute/unmute with safety rules
│   └── callbacks.py         # IMMNotificationClient event sink
├── battery/
│   ├── query.py             # Windows cfgmgr32.dll battery query
│   └── monitor.py           # Background battery polling
├── notifications.py         # Windows toast notifications
└── main.py                  # Main orchestrator & system tray
```

**Key Reliability Fixes (P0):**
- Explicit COM MTA initialization (`CoInitializeEx(COINIT_MULTITHREADED)`)
- Heartbeat re-registration race condition fix
- Signal handler deadlock prevention via deferred cleanup
- Busy-wait replaced with `threading.Condition`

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
makensis /DVERSION=1.0.0 /DOUTPUT=AudioAutoMute_Setup_v1.0.0.exe installer/AudioAutoMute.nsi
```

---

## 📄 License

MIT License. Free for personal and commercial use.

---

## 🙏 Acknowledgments

- [pycaw](https://github.com/AndreMiras/pycaw) - Python Core Audio Windows Library
- [comtypes](https://github.com/enthought/comtypes) - Pure Python COM package
- NSIS - Nullsoft Scriptable Install System
- PyInstaller - Python application bundler