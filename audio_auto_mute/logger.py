"""
Logging configuration for Audio Auto-Mute Guardian.
"""
import logging
import sys
from logging.handlers import RotatingFileHandler
from typing import Optional

from .config import LOG_LEVEL, LOG_FILE


def setup_logger(log_level: str = LOG_LEVEL, log_file: Optional[str] = LOG_FILE) -> logging.Logger:
    """Configures structured, non-intrusive logging for console and optional file."""
    logger = logging.getLogger("AudioAutoMute")
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="[%(asctime)s] [%(levelname)-7s] %(message)s",
        datefmt="%H:%M:%S"
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file:
        try:
            file_handler = RotatingFileHandler(
                log_file, maxBytes=1_000_000, backupCount=1, encoding="utf-8"
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except Exception as e:
            logger.warning("Could not initialize log file '%s': %s", log_file, e)

    return logger