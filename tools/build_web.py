"""Build the browser version of the game with pygbag.

    pip install pygbag
    python tools/build_web.py          # build only  -> build/web-src/polycule-panic/build/web/
    python tools/build_web.py --serve  # build, then play it at http://localhost:8000

pygbag packs every file in the folder it is given, so we first copy only
what the game needs (no tests, no .git) into build/web-src/polycule-panic.
The finished web page is index.html + polycule-panic.apk in build/web/:
upload that folder to GitHub Pages or itch.io.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "build" / "web-src" / "polycule-panic"
GAME_FILES = ["main.py", "polycule_panic", "levels", "assets"]


def stage() -> None:
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    for name in GAME_FILES:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, APP / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, APP / name)


def main() -> None:
    stage()
    serve = "--serve" in sys.argv
    cmd = [sys.executable, "-m", "pygbag", "--title", "Polycule Panic"]
    if not serve:
        cmd.append("--build")
    cmd.append(str(APP))
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("Web build:", APP / "build" / "web")


if __name__ == "__main__":
    main()
