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
BOSS_LETTERS = ("B", "S", "M", "J")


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


def parse_level(text: str) -> LevelData:
    rows = [line.rstrip("\n") for line in text.splitlines()]
    rows = [r for r in rows if r and not r.startswith("#")]
    t = settings.TILE_SIZE
    width = max(len(r) for r in rows) * t
    height = len(rows) * t
    level = LevelData(width=width, height=height)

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
            elif char == GATE:
                level.gates.append(pygame.Rect(x, y, t, t))
        level.solids.extend(_merge_row(row, y))
    # Left to right, so "the second sign" is the second one you walk past.
    level.notes.sort()
    level.signs.sort(key=lambda r: r.x)
    return level


def _merge_row(row: str, y: int) -> list[pygame.Rect]:
    """Join neighbouring solid tiles in a row into one wide rectangle.

    Why bother? A character sliding over many small boxes can snag on the
    seam between two of them. One long box per run has no seams, and it is
    also fewer shapes for pymunk to check.
    """
    t = settings.TILE_SIZE
    rects = []
    start = None
    for col, char in enumerate(row + "."):  # the extra "." closes the last run
        if char == SOLID and start is None:
            start = col
        elif char != SOLID and start is not None:
            rects.append(pygame.Rect(start * t, y, (col - start) * t, t))
            start = None
    return rects


def load_level(name: str) -> LevelData:
    path = LEVELS_DIR / f"{name}.txt"
    return parse_level(path.read_text(encoding="utf-8"))
