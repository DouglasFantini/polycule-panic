"""Reads a level from a plain text file.

A text file is the simplest possible level editor: open it in any editor,
draw with letters, save. Later this can be swapped for Tiled (.tmx) maps
without touching the rest of the game, because the game only uses the
LevelData this module returns.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pygame

from polycule_panic import settings

LEVELS_DIR = Path(__file__).resolve().parent.parent / "levels"

SOLID = "X"
HERO_SPAWN = "P"
IMP = "E"


@dataclass
class LevelData:
    """Everything the World needs to build a level, in pixel units."""

    width: int
    height: int
    solids: list[pygame.Rect] = field(default_factory=list)
    hero_spawn: tuple[float, float] = (64.0, 64.0)
    imp_spawns: list[tuple[float, float]] = field(default_factory=list)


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
            # Spawns sit on the CENTRE of their tile.
            centre = (col_index * t + t / 2, y + t / 2)
            if char == HERO_SPAWN:
                level.hero_spawn = centre
            elif char == IMP:
                level.imp_spawns.append(centre)
        level.solids.extend(_merge_row(row, y))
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
