"""The four heroes, described as DATA rather than as four classes.

All heroes share one Hero class (entities/hero.py). What makes them
different is this table: stats, a colour, and which weapon they carry.
Adding a fifth hero is one more entry here.

Each hero also has a superpower (entities/superpowers.py), fired with
the special key once the meter is full.
"""

from dataclasses import dataclass
from typing import Callable

from polycule_panic.entities.superpowers import (
    charming_gaze,
    cuteness_overflow,
    optimized_blast,
    white_flood,
)
from polycule_panic.entities.weapons import Bow, MagicPen, Weapon, sledgehammer, sword


@dataclass(frozen=True)
class HeroDef:
    key: str                     # also the sprite file name: assets/sprites/<key>.png
    name: str
    title: str
    color: tuple[int, int, int]  # placeholder box colour
    make_weapon: Callable[[], Weapon]
    weapon_tip: str              # one line on how to use it, for hero select
    superpower: str              # its name, for the menus
    superpower_text: str         # one line on what it does
    use_superpower: Callable     # function(hero, world), see superpowers.py
    max_hp: int = 5
    run_speed: float = 300.0     # pixels per second
    jump_speed: float = 820.0    # initial upward speed of a jump
    size: tuple[int, int] = (28, 44)
    special_gain: float = 1.0    # superpower meter fill speed (upgrades.py raises it)


HEROES: list[HeroDef] = [
    HeroDef(
        key="wren", name="Wren", title="the hopeless romantic archer",
        color=(232, 96, 120), make_weapon=Bow,
        weapon_tip="Hold attack, then let go: a piercing arrow",
        superpower="Charming gaze",
        superpower_text="Enemies in front freeze, smitten", use_superpower=charming_gaze,
        run_speed=320,
    ),
    HeroDef(
        key="bram", name="Bram", title="the worrier with a hammer",
        color=(90, 140, 230), make_weapon=sledgehammer,
        weapon_tip="Slow, but smashes through guards",
        superpower="White flood",
        superpower_text="Waves of white roll out both ways", use_superpower=white_flood,
        max_hp=7, run_speed=260, jump_speed=780, size=(32, 46),
    ),
    HeroDef(
        key="juniper", name="Juniper", title="the doodling spellcaster",
        color=(186, 120, 230), make_weapon=MagicPen,
        weapon_tip="Hold attack: glyphs chase enemies",
        superpower="Cuteness overflow",
        superpower_text="Homing hearts, and heal 1", use_superpower=cuteness_overflow,
        max_hp=4, jump_speed=860,
    ),
    HeroDef(
        key="rook", name="Rook", title="the overthinking swordsman",
        color=(240, 170, 70), make_weapon=sword,
        weapon_tip="Quick swings that bat shots back",
        superpower="Optimized blast",
        superpower_text="A blast where it hits the most", use_superpower=optimized_blast,
        run_speed=330,
    ),
]
