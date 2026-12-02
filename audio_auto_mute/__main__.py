"""
Audio Auto-Mute Guardian - Package Entry Point.
Delegates to main module for unified CLI/GUI entry point.
"""
from .main import main

if __name__ == "__main__":
    import sys
    sys.exit(main())