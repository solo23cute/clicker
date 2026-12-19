"""Entry point for the Clicker.exe desktop program (also works with: python clicker_app.py)."""

import os
import sys


def _fix_streams():
    """When Clicker runs as a windowed .exe there is no console, so give print() somewhere to go."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            except OSError:
                pass


if __name__ == "__main__":
    _fix_streams()
    from clicker.app import main

    main()
