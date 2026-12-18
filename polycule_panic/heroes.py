"""The four heroes, described as DATA rather than as four classes.

All heroes share one Hero class (entities/hero.py). What makes them
different is this table: stats, a colour, and which weapon they carry.
Adding a fifth hero is one more entry here.

The superpowers are listed so the HUD can name them, but they are not
built yet (they are the next milestone).
"""

from dataclasses import dataclass
from typing import Callable

from polycule_panic.entities.weapons import Bow, MagicPen, Weapon, sledgehammer, sword


@dataclass(frozen=True)
class HeroDef:
    key: str                     # also the sprite file name: assets/sprites/<key>.png
    name: str
    title: str
    color: tuple[int, int, int]  # placeholder box colour
    make_weapon: Callable[[], Weapon]
    superpower: str
    max_hp: int = 5
    run_speed: float = 300.0     # pixels per second
    jump_speed: float = 820.0    # initial upward speed of a jump
    size: tuple[int, int] = (28, 44)


HEROES: list[HeroDef] = [
    HeroDef(
        key="wren", name="Wren", title="the hopeless romantic archer",
        color=(232, 96, 120), make_weapon=Bow, superpower="Charming gaze",
        run_speed=320,
    ),
    HeroDef(
        key="bram", name="Bram", title="the worrier with a hammer",
        color=(90, 140, 230), make_weapon=sledgehammer, superpower="White flood",
        max_hp=7, run_speed=260, jump_speed=780, size=(32, 46),
    ),
    HeroDef(
        key="juniper", name="Juniper", title="the doodling spellcaster",
        color=(186, 120, 230), make_weapon=MagicPen, superpower="Cuteness overflow",
        max_hp=4, jump_speed=860,
    ),
    HeroDef(
        key="rook", name="Rook", title="the overthinking swordsman",
        color=(240, 170, 70), make_weapon=sword, superpower="Optimized blast",
        run_speed=330,
    ),
]
