"""Build dist/Clicker.exe: a single Windows program that runs Clicker without Python installed.

Run: python make_exe.py   (needs: python -m pip install pyinstaller)
"""

import io
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def make_icon():
    """Make assets/clicker.ico from the same arc-reactor icon the phone app uses."""
    from PIL import Image
    from clicker import phone

    os.makedirs(os.path.join(BASE, "assets"), exist_ok=True)
    ico = os.path.join(BASE, "assets", "clicker.ico")
    img = Image.open(io.BytesIO(phone.icon_png(256))).convert("RGBA")
    img.save(ico, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def main():
    os.chdir(BASE)
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller is missing. Run: python -m pip install pyinstaller")
        return 1
    ico = make_icon()
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "Clicker",
        "--icon", ico,
        "--hidden-import", "pystray._win32",
        "--hidden-import", "clicker.anywhere",
        "--hidden-import", "clicker.phoneinstall",
        "--hidden-import", "clicker.bt_audio",
        "--hidden-import", "clicker.github_tools",
        "--hidden-import", "clicker.workflows",
        "--collect-all", "sounddevice",
        "--collect-all", "edge_tts",
        "--distpath", os.path.join(BASE, "dist"),
        "--workpath", os.path.join(BASE, "build"),
        "--specpath", os.path.join(BASE, "build"),
        os.path.join(BASE, "clicker_app.py"),
    ]
    print("Building Clicker.exe ... this takes about a minute.")
    result = subprocess.run(cmd)
    exe = os.path.join(BASE, "dist", "Clicker.exe")
    if result.returncode == 0 and os.path.isfile(exe):
        print("Done: %s (%.1f MB)" % (exe, os.path.getsize(exe) / 1048576.0))
    else:
        print("Build failed (code %s)." % result.returncode)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
