"""Saved progress: love letters, upgrades bought, levels cleared.

The save is one small JSON document. Where it lives depends on where the
game runs:

    desktop   a file: %APPDATA%/PolyculePanic/save.json on Windows,
              ~/.local/share/polycule-panic/save.json elsewhere
              (set POLYCULE_PANIC_SAVE to use another path)
    browser   the page's localStorage, under the key "polycule-panic-save".
              It survives closing the tab, but clearing site data wipes it.
    tests     MemoryStorage, so tests never touch your real save

Everything else in the game uses three functions:

    progress()   the current Progress (loaded the first time you ask)
    write()      save it now (call after anything changes)
    reset()      start over with a blank save

A broken or unreadable save never crashes the game: it is treated as a
fresh start, and on the desktop the bad file is kept as save.json.bad.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

SAVE_VERSION = 1
WEB_KEY = "polycule-panic-save"
IS_WEB = sys.platform == "emscripten"


@dataclass
class Progress:
    letters: int = 0                       # love letters: spent on upgrades
    cleared: dict[str, int] = field(default_factory=dict)  # level file -> times beaten
    upgrades: dict[str, dict[str, int]] = field(default_factory=dict)  # hero key -> track -> tier

    notes: dict[str, list[int]] = field(default_factory=dict)  # level file -> stray letters found
    medals: dict[str, list[str]] = field(default_factory=dict)  # level file -> medals won (upgrades.MEDALS)
    best_times: dict[str, float] = field(default_factory=dict)  # level file -> seconds
    endless_best: dict[str, int] = field(default_factory=dict)  # number of players -> waves survived
    endless_best_expanded: dict[str, int] = field(default_factory=dict)  # the same, in the expanded mode
    options: dict[str, int] = field(default_factory=dict)      # see options.py

    def endless_records(self, expanded: bool) -> dict[str, int]:
        return self.endless_best_expanded if expanded else self.endless_best

    def tier(self, hero_key: str, track: str) -> int:
        """How many tiers of an upgrade track this hero has bought (0 = none)."""
        return self.upgrades.get(hero_key, {}).get(track, 0)

    def set_tier(self, hero_key: str, track: str, tier: int) -> None:
        self.upgrades.setdefault(hero_key, {})[track] = tier

    def to_json(self) -> str:
        return json.dumps(
            {
                "version": SAVE_VERSION, "letters": self.letters, "cleared": self.cleared, "upgrades": self.upgrades,
                "notes": self.notes, "medals": self.medals, "best_times": self.best_times,
                "endless_best": self.endless_best, "endless_best_expanded": self.endless_best_expanded,
                "options": self.options,
            },
            sort_keys=True,
        )

    @classmethod
    def from_json(cls, text: str) -> Progress:
        """Read a save. Anything missing or the wrong type falls back to a default."""
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("save is not a JSON object")
        letters = data.get("letters", 0)
        cleared = data.get("cleared", {})
        upgrades = data.get("upgrades", {})
        return cls(
            letters=max(0, int(letters)) if isinstance(letters, int) else 0,
            cleared={str(k): int(v) for k, v in cleared.items() if isinstance(v, int)}
            if isinstance(cleared, dict) else {},
            upgrades={
                str(hero): {str(t): int(n) for t, n in tracks.items() if isinstance(n, int)}
                for hero, tracks in upgrades.items() if isinstance(tracks, dict)
            } if isinstance(upgrades, dict) else {},
            notes=_dict_of_lists(data.get("notes"), int),
            medals=_dict_of_lists(data.get("medals"), str),
            best_times=_dict_of(data.get("best_times"), (int, float)),
            endless_best=_dict_of(data.get("endless_best"), int),
            endless_best_expanded=_dict_of(data.get("endless_best_expanded"), int),
            options=_dict_of(data.get("options"), int),
        )


def _dict_of(value, kind) -> dict:
    """The entries of `value` that have the right type; {} if it isn't a dict at all."""
    return {str(k): v for k, v in value.items() if isinstance(v, kind)} if isinstance(value, dict) else {}


def _dict_of_lists(value, kind) -> dict:
    return {k: [x for x in v if isinstance(x, kind)] for k, v in _dict_of(value, list).items()}


# --- Where the save lives -----------------------------------------------------

class MemoryStorage:
    """Keeps the save in a variable. Used by the tests."""

    def __init__(self, text: str | None = None):
        self.text = text

    def read(self) -> str | None:
        return self.text

    def write(self, text: str) -> None:
        self.text = text


class FileStorage:
    """A JSON file on disk (desktop)."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def read(self) -> str | None:
        try:
            return self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file first, then swap it in, so a crash
        # halfway through never leaves a half-written save behind.
        temp = self.path.with_suffix(".tmp")
        temp.write_text(text, encoding="utf-8")
        os.replace(temp, self.path)

    def keep_broken_copy(self) -> None:
        try:
            os.replace(self.path, self.path.with_suffix(".json.bad"))
        except OSError:
            pass


class WebStorage:
    """The browser's localStorage (pygbag exposes it as platform.window)."""

    def __init__(self) -> None:
        import platform  # pygbag replaces this module in the browser

        self.local_storage = platform.window.localStorage

    def read(self) -> str | None:
        text = self.local_storage.getItem(WEB_KEY)
        return None if text is None else str(text)

    def write(self, text: str) -> None:
        self.local_storage.setItem(WEB_KEY, text)


def default_save_path() -> Path:
    override = os.environ.get("POLYCULE_PANIC_SAVE")
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")
    if sys.platform == "win32" and appdata:
        return Path(appdata) / "PolyculePanic" / "save.json"
    return Path.home() / ".local" / "share" / "polycule-panic" / "save.json"


def default_storage():
    if IS_WEB:
        try:
            return WebStorage()
        except Exception:  # no localStorage (private mode?): keep it for this session only
            return MemoryStorage()
    return FileStorage(default_save_path())


# --- The current save -----------------------------------------------------------

_storage = None
_progress: Progress | None = None


def use_storage(storage) -> None:
    """Switch where the save is kept (tests use MemoryStorage). Reloads on next use."""
    global _storage, _progress
    _storage, _progress = storage, None


def progress() -> Progress:
    """The current progress, loaded from storage the first time."""
    global _storage, _progress
    if _progress is None:
        if _storage is None:
            _storage = default_storage()
        _progress = load(_storage)
    return _progress


def load(storage) -> Progress:
    try:
        text = storage.read()
    except Exception as error:
        print(f"Could not read the save ({error}); starting fresh.")
        return Progress()
    if not text:
        return Progress()
    try:
        return Progress.from_json(text)
    except (ValueError, TypeError, AttributeError) as error:
        print(f"The save looks broken ({error}); starting fresh.")
        if isinstance(storage, FileStorage):
            storage.keep_broken_copy()
        return Progress()


def write() -> bool:
    """Save the current progress. Returns False (and keeps playing) if it fails."""
    current = progress()
    try:
        _storage.write(current.to_json())
        return True
    except Exception as error:
        print(f"Could not save progress: {error}")
        return False


def reset() -> None:
    """Start over: no letters, no upgrades, nothing cleared. Options are kept."""
    global _progress
    _progress = Progress(options=dict(progress().options))
    write()
