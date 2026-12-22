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
    backdrop: str = ""                              # the shapes behind it (backdrop.py)


@dataclass(frozen=True)
class LevelInfo:
    file: str           # levels/<file>.txt
    name: str           # shown on the win screen
    win_line: str       # the win screen headline
    theme: Theme = Theme()
    intro: str = ""             # one line under the name when the level starts
    par_time: int = 120         # beat it in this many seconds for the Swift medal
    # What the signposts (letter T) say, left to right. "\n" starts a new line.
    # {jump}, {attack}... become the buttons player 1 is holding.
    signs: tuple[str, ...] = ()


LEVELS: list[LevelInfo] = [
    LevelInfo(
        file="garden_of_thorns",
        name="The Garden of Thorns",
        win_line="The Garden of Thorns is safe",
        theme=Theme(backdrop="garden"),
        intro="Something green is growing between the roses.",
        par_time=75,
        signs=(
            "{jump} to jump (hold it to go higher)\n{attack} to attack",
            "{dash} to dash. Nothing can hurt you mid-dash!\nIt works in the air, too.",
            "Landing hits fills your superpower.\nWhen it glows: {special}",
            "Gossips spit rumours. Swing at a rumour\nto bat it back, or just dash through.",
        ),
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
            backdrop="clockwork",
        ),
        intro="Four calendars. One free evening. Good luck.",
        par_time=80,
        signs=(
            "NOTICE: the 7:00 has been moved to 7:30,\nwhich has been moved to Thursday.",
            "Mind the deadlines.\n(They are sharper than they look.)",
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
            backdrop="wires",
        ),
        intro="Everybody is talking. Nobody is listening.",
        par_time=85,
        signs=(
            "Beware of GHOSTERS. They vanish, then lunge.\nWait for them, dodge, then hit back.",
            "HELLO? IS THIS THING O",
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
            backdrop="court",
        ),
        intro="All rise for the opinions of strangers.",
        par_time=90,
        signs=(
            "GATEKEEPERS block hits from the front.\nDash through and hit them from behind!",
            "Exhibit A: four people, very happy.\nThe prosecution rests, confused.",
        ),
    ),
]


# Not part of the story, so not in LEVELS: Endless Panic (see waves.py).
ENDLESS = LevelInfo(
    file="endless_arena",
    name="Endless Panic",
    win_line="",
    theme=Theme(
        background=(40, 26, 46),
        tile=(120, 70, 100),
        tile_edge=(235, 140, 175),
        backdrop="hearts",
    ),
    intro="Wave after wave. Stay together.",
)


def level_info(file: str) -> LevelInfo:
    for info in (*LEVELS, ENDLESS):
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
