"""Build the browser version of the game with pygbag.

    pip install pygbag
    python tools/build_web.py          # build only  -> build/web-src/polycule-panic/build/web/
    python tools/build_web.py --serve  # build, then play it at http://localhost:8000

pygbag packs every file in the folder it is given, so we first copy only
what the game needs (no tests, no .git) into build/web-src/polycule-panic.
The finished web page is index.html + polycule-panic.apk in build/web/:
upload that folder to GitHub Pages or itch.io.

Browsers keep downloaded files for a while (10 minutes on GitHub Pages), so
right after an update a player could get the new page with the old game in it.
To avoid that, the page asks for the game as "polycule-panic.tar.gz?v=<hash>":
a changed game has a new address, which no browser has saved yet.
"""

import hashlib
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


def version_archives(web: Path) -> None:
    """Add ?v=<hash of the file> to each game archive that index.html loads.

    The files keep their names, so a page saved before an update still works.
    """
    page = web / "index.html"
    html = page.read_text(encoding="utf-8")
    for name in ("polycule-panic.tar.gz", "polycule-panic.apk"):
        old = f'platform.fopen("{name}", "rb")'
        if html.count(old) != 1:
            raise SystemExit(f"index.html does not load {name} as expected: did pygbag's template change?")
        digest = hashlib.sha256((web / name).read_bytes()).hexdigest()[:12]
        html = html.replace(old, f'platform.fopen("{name}?v={digest}", "rb")')
    page.write_text(html, encoding="utf-8")


def main() -> None:
    stage()
    serve = "--serve" in sys.argv
    cmd = [sys.executable, "-m", "pygbag", "--title", "Polycule Panic"]
    if not serve:
        cmd.append("--build")
    cmd.append(str(APP))
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    if not serve:  # the local server builds and serves in one go, and needs no versions
        version_archives(APP / "build" / "web")
    print("Web build:", APP / "build" / "web")


if __name__ == "__main__":
    main()
