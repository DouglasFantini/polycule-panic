"""Play the game with scripted button presses and check what happens.

These tests don't look at pixels. They drive the World directly, the way
Game.step does, and check positions and health.
"""

import pygame
import pytest

from polycule_panic.heroes import HEROES
from polycule_panic.input import ActionState
from polycule_panic.level import parse_level
from polycule_panic.world import World

DT = 1 / 60

FLAT_ARENA = """
X..............................X
X..............................X
X..............................X
X..............................X
X..P...........................X
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def hero_def(name):
    return next(h for h in HEROES if h.name == name)


def run(world, frames, held=(), pressed_first=()):
    """Simulate `frames` frames holding `held`; `pressed_first` on frame 1 only.

    Like the real InputManager, we remember last frame's keys (stored on the
    world object) so "pressed" and "released" are worked out correctly.
    """
    for i in range(frames):
        previous = getattr(world, "_test_keys", set())
        now = set(held) | (set(pressed_first) if i == 0 else set())
        world.update(DT, ActionState(held=now, pressed=now - previous, released=previous - now))
        world._test_keys = now


def arena_with_imp(imp_column):
    rows = FLAT_ARENA.strip().splitlines()
    row = list(rows[4])
    row[imp_column] = "E"
    rows[4] = "".join(row)
    return parse_level("\n".join(rows))


def test_hero_lands_on_ground():
    world = World(parse_level(FLAT_ARENA), HEROES[0])
    run(world, 60)
    assert world.hero.on_ground


def test_hero_runs_right():
    world = World(parse_level(FLAT_ARENA), HEROES[0])
    run(world, 30)
    start_x = world.hero.position.x
    run(world, 30, held={"right"})
    assert world.hero.position.x > start_x + 100
    assert world.hero.facing == 1


def test_hero_jumps():
    world = World(parse_level(FLAT_ARENA), HEROES[0])
    run(world, 30)
    ground_y = world.hero.position.y
    run(world, 15, held={"jump"})
    assert world.hero.position.y < ground_y - 60  # y goes up = smaller


def test_short_hop_is_lower_than_full_jump():
    def peak(hold_frames):
        world = World(parse_level(FLAT_ARENA), HEROES[0])
        run(world, 30)
        ground_y = world.hero.position.y
        lowest = ground_y
        run(world, hold_frames, held={"jump"})
        for _ in range(60):
            run(world, 1)
            lowest = min(lowest, world.hero.position.y)
        return ground_y - lowest

    assert peak(3) < peak(30)


@pytest.mark.parametrize("name", ["Rook", "Bram", "Wren", "Juniper"])
def test_every_hero_can_defeat_an_imp(name):
    world = World(arena_with_imp(8), hero_def(name))
    run(world, 20)  # land
    assert len(world.enemies) == 1
    for _ in range(12):  # attack repeatedly, facing right
        run(world, 40, pressed_first={"attack"})
        if world.cleared:
            break
    assert world.cleared, f"{name} could not defeat the imp"


def test_touching_an_imp_hurts():
    world = World(arena_with_imp(5), hero_def("Rook"))
    start_hp = world.hero.hp
    run(world, 90)
    assert world.hero.hp < start_hp


def test_swap_hero_keeps_position():
    world = World(parse_level(FLAT_ARENA), HEROES[0])
    run(world, 30, held={"right"})
    x = world.hero.position.x
    world.swap_hero(hero_def("Bram"))
    assert world.hero.hero_def.name == "Bram"
    assert abs(world.hero.position.x - x) < 1
