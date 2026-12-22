"""Which build of the game is this? Shown in the corner of the title screen.

tools/build_web.py writes version.txt next to this file, into the web build
only. Running from the source code there is none, and that is "dev".
"""

from pathlib import Path

VERSION_FILE = Path(__file__).with_name("version.txt")


def label() -> str:
    try:
        return "Version " + VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return "Development version"
