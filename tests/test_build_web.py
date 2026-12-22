"""The web build's cache-proofing: a changed game must get a new address."""

import importlib.util
from pathlib import Path

import pytest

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
