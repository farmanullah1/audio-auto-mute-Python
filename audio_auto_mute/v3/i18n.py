"""
Internationalization (i18n) support for Audio Auto-Mute Guardian v3.
Uses gettext with .po/.mo files for translations.
"""
from __future__ import annotations

import gettext
import locale as locale_module
import logging
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger(__name__)

# Global translation function
_translate: Callable[[str], str] = lambda s: s
_current_language: str = "en"

# Language metadata
LANGUAGES = {
    "en": {"name": "English", "native": "English", "flag": "🇺🇸"},
    "es": {"name": "Spanish", "native": "Español", "flag": "🇪🇸"},
    "de": {"name": "German", "native": "Deutsch", "flag": "🇩🇪"},
    "fr": {"name": "French", "native": "Français", "flag": "🇫🇷"},
    "zh_CN": {"name": "Chinese (Simplified)", "native": "简体中文", "flag": "🇨🇳"},
    "ja": {"name": "Japanese", "native": "日本語", "flag": "🇯🇵"},
}


def _get_locale_dir() -> Path:
    """Get the locale directory path."""
    # Check for installed package location first
    base = Path(__file__).parent
    locale_dir = base / "locale"
    if locale_dir.exists():
        return locale_dir
    # Fallback to development location
    return Path.cwd() / "audio_auto_mute" / "v3" / "locale"


def setup_i18n(language: str | None = None) -> Callable[[str], str]:
    """
    Initialize gettext translation for the given language.
    If language is None, auto-detect from system locale.
    Returns the translation function `_`.
    """
    global _translate, _current_language

    if language is None:
        # Auto-detect from system locale
        system_locale = locale_module.getdefaultlocale()[0]
        if system_locale:
            system_locale = system_locale.lower().replace("-", "_")
            # Try exact match first
            if system_locale in LANGUAGES:
                language = system_locale
            else:
                # Try language code only (e.g., "zh_CN" -> "zh")
                lang_code = system_locale.split("_")[0]
                for code in LANGUAGES:
                    if code.startswith(lang_code):
                        language = code
                        break

    # Default to English
    if language is None or language not in LANGUAGES:
        language = "en"

    _current_language = language

    if language == "en":
        # English is the source language, no translation needed
        _translate = lambda s: s
        logger.info("i18n: Using source language (English)")
        return _translate

    try:
        locale_dir = _get_locale_dir()
        translation = gettext.translation(
            "messages",
            localedir=str(locale_dir),
            languages=[language],
            fallback=True,
        )
        _translate = translation.gettext
        logger.info("i18n: Loaded language %s (%s)", language, LANGUAGES[language]["native"])
    except Exception as e:
        logger.warning("i18n: Failed to load language %s: %s", language, e)
        _translate = lambda s: s

    return _translate


def get_current_language() -> str:
    """Get the currently active language code."""
    return _current_language


def get_available_languages() -> dict[str, dict[str, str]]:
    """Get dictionary of available languages with metadata."""
    return LANGUAGES.copy()


def set_language(language: str) -> bool:
    """
    Change the active language at runtime.
    Returns True if successful, False otherwise.
    """
    if language not in LANGUAGES:
        return False
    setup_i18n(language)
    return True


# Convenience function for marking strings for extraction
# This is a no-op at runtime but helps pybabel extract strings
def _(message: str) -> str:
    """Translation function. Replaced by setup_i18n()."""
    return _translate(message)


# Context-aware translation (for disambiguation)
def _c(context: str, message: str) -> str:
    """Context-aware translation. Use for strings that need context."""
    return _translate(f"{context}\004{message}")


# Plural-aware translation
def _n(singular: str, plural: str, n: int) -> str:
    """Plural-aware translation."""
    if _current_language == "en":
        return singular if n == 1 else plural
    # For other languages, gettext handles plurals via ngettext
    try:
        locale_dir = _get_locale_dir()
        translation = gettext.translation(
            "messages",
            localedir=str(locale_dir),
            languages=[_current_language],
            fallback=True,
        )
        return translation.ngettext(singular, plural, n)
    except Exception:
        return singular if n == 1 else plural


# Initialize with system language on import
setup_i18n()
