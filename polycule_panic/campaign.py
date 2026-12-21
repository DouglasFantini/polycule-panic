"""The order of the levels, and what makes each one look different.

Adding a level is two steps:
  1. draw it in levels/<file>.txt (see level.py for the letters)
  2. add a LevelInfo to LEVELS below

Beating a level's boss takes you to the next one in the list. Beating
the last one (the finale) plays the ending (ending.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from polycule_panic import settings


@dataclass(frozen=True)
class Theme:
    """Placeholder colours for a level, until the real art arrives."""

    background: tuple[int, int, int] = settings.BG_COLOR
    tile: tuple[int, int, int] = settings.TILE_COLOR
    tile_edge: tuple[int, int, int] = settings.TILE_EDGE_COLOR
    hazard: tuple[int, int, int] = (150, 60, 80)   # thorns and the boss gate


@dataclass(frozen=True)
class LevelInfo:
    file: str           # levels/<file>.txt
    name: str           # shown on the win screen
    win_line: str       # the win screen headline
    theme: Theme = Theme()


LEVELS: list[LevelInfo] = [
    LevelInfo(
        file="garden_of_thorns",
        name="The Garden of Thorns",
        win_line="The Garden of Thorns is safe",
    ),
    LevelInfo(
        file="clockwork_calendar",
        name="The Clockwork Calendar",
        win_line="Everyone found a free evening",
        theme=Theme(
            background=(30, 32, 52),
            tile=(120, 96, 60),          # old brass
            tile_edge=(200, 165, 95),
            hazard=(205, 95, 105),       # deadline spikes
        ),
    ),
    LevelInfo(
        file="crossed_wires",
        name="The Crossed Wires",
        win_line="Everyone finally said what they meant",
        theme=Theme(
            background=(44, 30, 48),     # phone lines at dusk
            tile=(78, 70, 96),
            tile_edge=(160, 145, 200),
            hazard=(120, 230, 240),      # live static
        ),
    ),
    LevelInfo(
        file="court_of_opinion",
        name="The Court of Opinion",
        win_line="Let them talk. We know who we are.",
        theme=Theme(
            background=(22, 24, 42),     # a courthouse at night
            tile=(120, 118, 135),        # cold marble
            tile_edge=(215, 210, 225),
            hazard=(235, 200, 110),      # gilded pointing fingers
        ),
    ),
]


def level_info(file: str) -> LevelInfo:
    for info in LEVELS:
        if info.file == file:
            return info
    return LevelInfo(file=file, name=file, win_line="Level clear")


def next_level(file: str) -> LevelInfo | None:
    """The level after `file`, or None if it was the last one."""
    files = [info.file for info in LEVELS]
    if file not in files:
        return None
    index = files.index(file) + 1
    return LEVELS[index] if index < len(LEVELS) else None


def unlocked_levels(cleared: dict[str, int]) -> list[LevelInfo]:
    """The levels a team may start from: the first one, every level
    already beaten, and the one right after each beaten level."""
    unlocked = []
    for i, info in enumerate(LEVELS):
        before = LEVELS[i - 1].file if i > 0 else None
        if i == 0 or cleared.get(info.file) or (before and cleared.get(before)):
            unlocked.append(info)
    return unlocked
