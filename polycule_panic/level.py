"""Reads a level from a plain text file.

A text file is the simplest possible level editor: open it in any editor,
draw with letters, save. Later this can be swapped for Tiled (.tmx) maps
without touching the rest of the game, because the game only uses the
LevelData this module returns.

The letters:
    X  solid ground          P  hero start
    ^  thorns (hurt)         C  checkpoint flag
    E  jealous imp           G  gossip (flies)
    A  alarm clock (hops)    |  boss gate: closes behind you
    B  boss: Jealousy        S  boss: Scheduling
    M  boss: Miscommunication  J  boss: Outside Judgment
    O  ghoster (hides)       K  gatekeeper (shield)
    L  stray love letter    T  signpost: its text is in campaign.py

    Q  clinger               R  bolter
    F  fixer                 H  should (flies)
    Y  tally                 N  trigger
    W  stonewaller           Z  shiny new thing (a pickup)
    1  boss: The Other Half     2  boss: The Undertow
    3  boss: The Narrator       4  boss: The Scorekeeper
    5  boss: The Same Old Argument   6  boss: The Inner Critic
    %  crumbling floor       <  > two pans of a scale, paired left to right
    !  lamp (the level is dark)      /  where a page turns: low gravity between
                                        the first one and the second
"""

from dataclasses import dataclass, field
from pathlib import Path

import pygame

from polycule_panic import settings

LEVELS_DIR = Path(__file__).resolve().parent.parent / "levels"

SOLID = "X"
HERO_SPAWN = "P"
IMP = "E"
GOSSIP = "G"
THORNS = "^"
CHECKPOINT = "C"
ALARM = "A"
GHOSTER = "O"
GATEKEEPER = "K"
LOVE_NOTE = "L"
SIGN = "T"
GATE = "|"
# Each boss has its own letter. world.py turns the letter into the boss.
BOSS_LETTERS = ("B", "S", "M", "J", "1", "2", "3", "4", "5", "6")
# world.py turns these letters into enemies.
ENEMY_LETTERS = ("Q", "R", "F", "H", "Y", "N", "W")
SHINY = "Z"
LAMP = "!"
PAGE = "/"
CRUMBLE = "%"
PANS = ("<", ">")


@dataclass
class LevelData:
    """Everything the World needs to build a level, in pixel units."""

    width: int
    height: int
    solids: list[pygame.Rect] = field(default_factory=list)
    hero_spawn: tuple[float, float] = (64.0, 64.0)
    imp_spawns: list[tuple[float, float]] = field(default_factory=list)
    gossip_spawns: list[tuple[float, float]] = field(default_factory=list)
    thorns: list[pygame.Rect] = field(default_factory=list)
    checkpoints: list[pygame.Rect] = field(default_factory=list)
    alarm_spawns: list[tuple[float, float]] = field(default_factory=list)
    ghoster_spawns: list[tuple[float, float]] = field(default_factory=list)
    gatekeeper_spawns: list[tuple[float, float]] = field(default_factory=list)
    notes: list[tuple[float, float]] = field(default_factory=list)   # love letters, left to right
    signs: list[pygame.Rect] = field(default_factory=list)           # signposts, left to right
    boss_spawn: tuple[float, float] | None = None
    boss_letter: str = "B"
    gates: list[pygame.Rect] = field(default_factory=list)
    enemy_spawns: list[tuple[str, tuple[float, float]]] = field(default_factory=list)  # (letter, position)
    shinies: list[tuple[float, float]] = field(default_factory=list)
    lamps: list[pygame.Rect] = field(default_factory=list)
    pages: list[float] = field(default_factory=list)                 # x of each page turn
    crumbles: list[pygame.Rect] = field(default_factory=list)
    pans: list[tuple[pygame.Rect, pygame.Rect]] = field(default_factory=list)   # (left, right)


def parse_level(text: str) -> LevelData:
    rows = [line.rstrip("\n") for line in text.splitlines()]
    rows = [r for r in rows if r and not r.startswith("#")]
    t = settings.TILE_SIZE
    width = max(len(r) for r in rows) * t
    height = len(rows) * t
    level = LevelData(width=width, height=height)
    pan_rows: tuple[list, list] = ([], [])   # left pans, right pans

    for row_index, row in enumerate(rows):
        y = row_index * t
        for col_index, char in enumerate(row):
            x = col_index * t
            # Spawns sit on the CENTRE of their tile.
            centre = (x + t / 2, y + t / 2)
            if char == HERO_SPAWN:
                level.hero_spawn = centre
            elif char == IMP:
                level.imp_spawns.append(centre)
            elif char == GOSSIP:
                level.gossip_spawns.append(centre)
            elif char == THORNS:
                # Only the lower half hurts, so grazing the tips is fair.
                level.thorns.append(pygame.Rect(x + 2, y + t // 2, t - 4, t // 2))
            elif char == CHECKPOINT:
                # A tall trigger: touching anywhere on the pole counts.
                level.checkpoints.append(pygame.Rect(x, y - 2 * t, t, 3 * t))
            elif char == ALARM:
                level.alarm_spawns.append(centre)
            elif char == GHOSTER:
                level.ghoster_spawns.append(centre)
            elif char == GATEKEEPER:
                level.gatekeeper_spawns.append(centre)
            elif char == LOVE_NOTE:
                level.notes.append(centre)
            elif char == SIGN:
                level.signs.append(pygame.Rect(x, y, t, t))
            elif char in BOSS_LETTERS:
                level.boss_spawn = centre
                level.boss_letter = char
            elif char in ENEMY_LETTERS:
                level.enemy_spawns.append((char, centre))
            elif char == SHINY:
                level.shinies.append(centre)
            elif char == LAMP:
                level.lamps.append(pygame.Rect(x, y - 3 * t, t, 4 * t))
            elif char == PAGE:
                level.pages.append(x + t / 2)
            elif char == GATE:
                level.gates.append(pygame.Rect(x, y, t, t))
        level.solids.extend(_merge_row(row, y))
        level.crumbles.extend(_merge_row(row, y, CRUMBLE))
        for side, char in enumerate(PANS):
            pan_rows[side].extend(_merge_row(row, y, char))
    # Left to right, so "the second sign" is the second one you walk past.
    level.notes.sort()
    level.signs.sort(key=lambda r: r.x)
    level.pages.sort()
    level.pans = list(zip(*(sorted(pans, key=lambda r: r.x) for pans in pan_rows)))
    return level


def _merge_row(row: str, y: int, solid: str = SOLID) -> list[pygame.Rect]:
    """Join neighbouring solid tiles in a row into one wide rectangle.

    Why bother? A character sliding over many small boxes can snag on the
    seam between two of them. One long box per run has no seams, and it is
    also fewer shapes for pymunk to check.
    """
    t = settings.TILE_SIZE
    rects = []
    start = None
    for col, char in enumerate(row + "."):  # the extra "." closes the last run
        if char == solid and start is None:
            start = col
        elif char != solid and start is not None:
            rects.append(pygame.Rect(start * t, y, (col - start) * t, t))
            start = None
    return rects


def load_level(name: str) -> LevelData:
    path = LEVELS_DIR / f"{name}.txt"
    return parse_level(path.read_text(encoding="utf-8"))
