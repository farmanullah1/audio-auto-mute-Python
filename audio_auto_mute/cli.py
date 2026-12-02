"""
Command-line interface for Audio Auto-Mute Guardian.
Thin wrapper that delegates to main.py for unified entry point.
"""
import sys
from .main import main

if __name__ == "__main__":
    sys.exit(main())