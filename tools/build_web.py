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

The page itself can be a saved copy, too. So every build is stamped with a
version (the commit's date and number, also shown on the title screen), and
the page starts by asking the website which version is the newest. If that
is another one, it fetches itself again before the game starts.

Phones need a few extras (no zooming, a "turn your phone" hint, a home screen
icon): those live in the web/ folder and are added to the finished page.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "build" / "web-src" / "polycule-panic"
WEB_EXTRAS = ROOT / "web"   # added to the page, not to the game
GAME_FILES = ["main.py", "polycule_panic", "levels", "assets"]


# {version} is this build's; version.txt on the website has the newest one's.
# sessionStorage makes sure we only try once per version, never in a loop.
CHECK_VERSION = """<script>
(async () => {
  const mine = {version};
  try {
    const answer = await fetch("version.txt?" + Date.now(), {cache: "no-store"});
    const newest = answer.ok ? (await answer.text()).trim() : "";
    if (!newest || newest === mine || sessionStorage.getItem("updated-to") === newest) return;
    sessionStorage.setItem("updated-to", newest);
    await fetch(location.href, {cache: "reload"});
    location.reload();
  } catch (error) { console.log("Could not check for a newer version:", error); }
})();
</script>"""


def current_version() -> str:
    """Date, time and number of the commit being built: "2026-12-22 17:56 UTC (ca4d4bc)"."""
    command = ["git", "log", "-1", "--date=format-local:%Y-%m-%d %H:%M UTC", "--format=%cd (%h)", "--abbrev=7"]
    try:
        return subprocess.run(command, cwd=ROOT, env={**os.environ, "TZ": "UTC"}, check=True,
                              capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown version"


def add_version_check(web: Path, version: str) -> None:
    """Make the page replace itself when the website has a newer one."""
    page = web / "index.html"
    html = page.read_text(encoding="utf-8")
    start = '<html lang="en-us">'
    if not html.startswith(start):
        raise SystemExit("index.html does not start as expected: did pygbag's template change?")
    script = CHECK_VERSION.replace("{version}", json.dumps(version))
    page.write_text(start + script + html[len(start):], encoding="utf-8")
    (web / "version.txt").write_text(version + "\n", encoding="utf-8")


def add_phone_support(web: Path) -> None:
    """Put web/head.html into the page and its icons next to it."""
    page = web / "index.html"
    html = page.read_text(encoding="utf-8")
    viewports = [line for line in html.splitlines() if '<meta name="viewport"' in line]
    background = 'platform.document.body.style.background = "#7f7f7f"'
    if html.count("</head>") != 1 or not viewports or html.count(background) != 1:
        raise SystemExit("index.html does not look as expected: did pygbag's template change?")
    for line in viewports:
        html = html.replace(line + "\n", "")
    # viewport-fit=cover: use the whole screen, also beside an iPhone's notch.
    viewport = ('<meta name="viewport" content="width=device-width, initial-scale=1, '
                'maximum-scale=1, user-scalable=no, viewport-fit=cover">\n')
    html = html.replace(background, 'platform.document.body.style.background = "#0e0e18"')
    html = html.replace("</head>", viewport + (WEB_EXTRAS / "head.html").read_text(encoding="utf-8") + "</head>")
    page.write_text(html, encoding="utf-8")
    for extra in WEB_EXTRAS.iterdir():
        if extra.name != "head.html":
            shutil.copy2(extra, web / extra.name)


def stage(version: str) -> None:
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)
    for name in GAME_FILES:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, APP / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, APP / name)
    (APP / "polycule_panic" / "version.txt").write_text(version + "\n", encoding="utf-8")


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
    version = current_version()
    stage(version)
    serve = "--serve" in sys.argv
    cmd = [sys.executable, "-m", "pygbag", "--title", "Polycule Panic"]
    if not serve:
        cmd.append("--build")
    cmd.append(str(APP))
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    if not serve:  # the local server builds and serves in one go, and needs no versions
        version_archives(APP / "build" / "web")
        add_version_check(APP / "build" / "web", version)
        add_phone_support(APP / "build" / "web")
    print("Web build:", APP / "build" / "web")


if __name__ == "__main__":
    main()
