"""The web build's cache-proofing: a changed game must get a new address."""

import importlib.util
from pathlib import Path

import pytest

from polycule_panic import version

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "build_web.py"
spec = importlib.util.spec_from_file_location("build_web", SCRIPT)
build_web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_web)

PAGE = '''platform.fopen("polycule-panic.apk", "rb")
platform.fopen("polycule-panic.tar.gz", "rb")
'''


def build(folder, game: bytes) -> str:
    folder.mkdir()
    (folder / "index.html").write_text(PAGE, encoding="utf-8")
    for name in ("polycule-panic.apk", "polycule-panic.tar.gz"):
        (folder / name).write_bytes(game)
    build_web.version_archives(folder)
    return (folder / "index.html").read_text(encoding="utf-8")


def test_a_changed_game_gets_a_new_address(tmp_path):
    first = build(tmp_path / "a", b"old game")
    same = build(tmp_path / "b", b"old game")
    changed = build(tmp_path / "c", b"new game")
    assert first.count("?v=") == 2
    assert first == same
    assert first != changed
    assert (tmp_path / "a" / "polycule-panic.tar.gz").exists()  # a saved old page still finds it


def test_an_unexpected_page_stops_the_build(tmp_path):
    (tmp_path / "index.html").write_text("something else", encoding="utf-8")
    with pytest.raises(SystemExit):
        build_web.version_archives(tmp_path)


def test_the_page_knows_its_version_and_checks_for_a_newer_one(tmp_path):
    (tmp_path / "index.html").write_text('<html lang="en-us"><script id="site">', encoding="utf-8")
    build_web.add_version_check(tmp_path, "2026-12-22 (abc1234)")
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '"2026-12-22 (abc1234)"' in page and page.endswith('<script id="site">')
    assert (tmp_path / "version.txt").read_text(encoding="utf-8").strip() == "2026-12-22 (abc1234)"


def test_the_game_shows_the_version_it_was_built_as(tmp_path, monkeypatch):
    monkeypatch.setattr(version, "VERSION_FILE", tmp_path / "version.txt")
    assert version.label() == "Development version"
    (tmp_path / "version.txt").write_text(build_web.current_version() + "\n", encoding="utf-8")
    assert version.label() == f"Version {build_web.current_version()}"


def test_phone_extras_are_added_to_the_page(tmp_path):
    page = tmp_path / "index.html"
    page.write_text('    platform.document.body.style.background = "#7f7f7f"\n<head>\n'
                    '    <meta name="viewport" content="old">\n</head><body></body>', encoding="utf-8")
    build_web.add_phone_support(tmp_path)
    html = page.read_text(encoding="utf-8")
    assert html.count('name="viewport"') == 1 and "viewport-fit=cover" in html
    assert "rotate-hint" in html and "#7f7f7f" not in html
    for name in ("manifest.webmanifest", "icon-180.png", "icon-512.png"):
        assert (tmp_path / name).exists()


def test_phone_extras_stop_the_build_on_an_unexpected_page(tmp_path):
    (tmp_path / "index.html").write_text("something else", encoding="utf-8")
    with pytest.raises(SystemExit):
        build_web.add_phone_support(tmp_path)
