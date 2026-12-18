"""Superpowers, hazards, checkpoints and the Jealousy boss.

Same style as test_gameplay.py: build a tiny level from text, drive the
World with scripted actions, and check what happened.
"""

import pygame
import pytest

from polycule_panic.entities.boss import Jealousy
from polycule_panic.heroes import HEROES
from polycule_panic.level import parse_level
from polycule_panic.world import VICTORY_DELAY, World
from tests.test_gameplay import FLAT_ARENA, arena_with_imp, hero_def, run

# A tiny boss level: gate at column 3, boss arena to the right.
BOSS_LEVEL = """
X..|.......................X
X..|.......................X
X..|.......................X
X..|.......................X
XP.|.C...............B.....X
XXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def walk_into_arena(world):
    for _ in range(120):
        run(world, 1, held={"right"})
        if world.gate_closed:
            return
    raise AssertionError("the gate never closed")


# --- Superpower meter -----------------------------------------------------

def test_hits_fill_the_meter():
    world = World(arena_with_imp(8), hero_def("Rook"))
    run(world, 20)
    for _ in range(12):
        run(world, 40, pressed_first={"attack"})
    assert world.cleared
    assert world.hero.special_meter == pytest.approx(3 * 0.06)  # imp has 3 HP


def test_special_does_nothing_until_the_meter_is_full():
    world = World(arena_with_imp(8), hero_def("Rook"))
    run(world, 20)
    run(world, 40, pressed_first={"special"})
    assert not world.effects and world.enemies[0].hp == world.enemies[0].MAX_HP


@pytest.mark.parametrize("name", ["Wren", "Bram", "Juniper", "Rook"])
def test_every_superpower_empties_the_meter(name):
    world = World(arena_with_imp(10), hero_def(name))
    run(world, 20)
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    assert world.hero.special_meter == 0


@pytest.mark.parametrize("name", ["Bram", "Juniper", "Rook"])
def test_damaging_superpowers_defeat_an_imp(name):
    world = World(arena_with_imp(10), hero_def(name))
    run(world, 20)
    world.hero.special_meter = 1.0
    run(world, 90, pressed_first={"special"})
    assert world.cleared, f"{name}'s superpower did not defeat the imp"


def test_charming_gaze_makes_enemies_harmless():
    world = World(arena_with_imp(9), hero_def("Wren"))
    run(world, 20)
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    imp = world.enemies[0]
    assert imp.harmless
    hp = world.hero.hp
    run(world, 60, held={"right"})  # walk right into it
    assert world.hero.hp == hp


def test_superpower_hits_do_not_refill_the_meter():
    world = World(arena_with_imp(10), hero_def("Bram"))
    run(world, 20)
    world.hero.special_meter = 1.0
    run(world, 60, pressed_first={"special"})
    assert world.hero.special_meter == 0


def test_cuteness_overflow_heals():
    world = World(parse_level(FLAT_ARENA), hero_def("Juniper"))
    run(world, 20)
    world.hero.hp = 1
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    assert world.hero.hp == 2


def test_swapping_hero_keeps_health_and_meter():
    world = World(parse_level(FLAT_ARENA), hero_def("Bram"))
    world.hero.hp = 2
    world.hero.special_meter = 0.5
    world.swap_hero(hero_def("Rook"))
    assert world.hero.hp == 2 and world.hero.special_meter == 0.5


# --- Hazards and checkpoints ------------------------------------------------

def test_thorns_hurt():
    world = World(parse_level(FLAT_ARENA.replace("X..P....", "X..P..^^")), hero_def("Rook"))
    hp = world.hero.hp
    run(world, 60, held={"right"})
    assert world.hero.hp < hp


def test_falling_respawns_at_the_last_checkpoint():
    level = parse_level(
        """
X.................X
X.................X
XP...C............X
XXXXXXXXX....XXXXXX
"""
    )
    world = World(level, hero_def("Rook"))
    for _ in range(240):  # run past the flag and into the pit
        run(world, 1, held={"right"})
        if world.falls:
            break
    assert world.falls == 1
    flag = level.checkpoints[0]
    assert abs(world.hero.position.x - flag.centerx) < 40


# --- The boss -------------------------------------------------------------

def test_boss_sleeps_until_the_gate_closes():
    world = World(parse_level(BOSS_LEVEL), HEROES[0])
    assert world.boss.state == "dormant" and not world.boss.targetable
    walk_into_arena(world)
    assert world.boss_fight
    assert world.boss.state == "intro"


def test_boss_cycles_through_its_attacks():
    world = World(parse_level(BOSS_LEVEL), hero_def("Bram"))
    walk_into_arena(world)
    seen = set()
    world.hero.hp = 10_000  # we're watching the boss, not playing well
    for _ in range(60 * 15):
        run(world, 1)
        seen.add(world.boss.state)
    assert {"charging", "airborne", "spit_windup", "dizzy"} <= seen


def test_boss_attacks_can_hurt_the_hero():
    world = World(parse_level(BOSS_LEVEL), hero_def("Bram"))
    walk_into_arena(world)
    world.hero.hp = 10_000
    run(world, 60 * 10)
    assert world.hero.hp < 10_000


def test_boss_enrages_at_half_health_and_calls_imps():
    world = World(parse_level(BOSS_LEVEL), hero_def("Rook"))
    walk_into_arena(world)
    world.hero.hp = 10_000
    run(world, 120)  # let the intro finish
    world.boss.hp = Jealousy.MAX_HP // 2
    for _ in range(120):
        run(world, 1)
        if world.boss.enraged:
            break
    assert world.boss.enraged
    assert len(world.enemies) == 3


def test_beating_the_boss_wins_the_level():
    world = World(parse_level(BOSS_LEVEL), hero_def("Rook"))
    walk_into_arena(world)
    run(world, 120)
    world.boss.hp = 1
    world.hero.special_meter = 1.0
    world.hero.hp = 10_000
    run(world, 1, pressed_first={"special"})  # optimized blast finds the boss
    run(world, 60)
    assert world.boss_defeated and world.cleared
    run(world, int(VICTORY_DELAY * 60) + 5)
    assert world.won
