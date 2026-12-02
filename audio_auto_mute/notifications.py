"""
System notifications and media control for Audio Auto-Mute Guardian.
"""
import logging
import subprocess
import threading
from typing import Optional

import ctypes


def trigger_media_pause(logger: logging.Logger):
    """
    Simulates a standard Windows VK_MEDIA_PLAY_PAUSE keypress to pause active media.
    Uses native user32.keybd_event with KEYEVENTF_EXTENDEDKEY without external packages.
    """
    try:
        VK_MEDIA_PLAY_PAUSE = 0xB3
        KEYEVENTF_EXTENDEDKEY = 0x0001
        KEYEVENTF_KEYUP = 0x0002
        ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY, 0)
        ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
        logger.info("Sent Windows Media Pause (VK_MEDIA_PLAY_PAUSE) event.")
    except Exception as e:
        logger.warning("Could not simulate media pause: %s", e)


def show_desktop_notification(title: str, message: str, logger: Optional[logging.Logger] = None):
    """
    Displays a native Windows toast notification asynchronously with zero external packages.
    Runs entirely in a background daemon thread without blocking audio muting.
    """
    def _worker():
        try:
            escaped_title = (
                title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")
            )
            escaped_msg = (
                message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")
            )
            ps_command = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
                "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null; "
                "$xml = [Windows.Data.Xml.Dom.XmlDocument]::new(); "
                f"$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{escaped_title}</text><text>{escaped_msg}</text></binding></visual></toast>'); "
                "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Windows Audio Auto-Mute Guardian').Show($toast);"
            )
            startupinfo = None
            if hasattr(subprocess, "STARTUPINFO"):
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0  # SW_HIDE
            subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_command],
                capture_output=True,
                timeout=5.0,
                startupinfo=startupinfo,
            )
        except Exception as e:
            if logger:
                logger.debug("Desktop notification note: %s", e)

    threading.Thread(target=_worker, daemon=True).start()