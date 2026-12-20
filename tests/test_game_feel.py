"""Game feel: coyote time, jump buffering, hit-stop, screen shake, knockback.

These are the small tricks that make a platformer feel fair and punchy.
Each test sets up the exact moment the trick is for.
"""

import pygame
import pytest

from polycule_panic import settings
from polycule_panic.camera import Camera
from polycule_panic.heroes import HEROES
from polycule_panic.input import ActionState
from polycule_panic.level import parse_level
from polycule_panic.world import World

DT = 1 / 60

# A ledge on the left, a pit to the right of it.
LEDGE = """
X..............................X
X..............................X
X..............................X
X..............................X
X..P...........................X
XXXXXXXX.......................X
X..............................X
X..............................X
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""

FLAT = """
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


def step(world, held=()):
    previous = getattr(world, "_test_keys", set())
    now = set(held)
    world.update(DT, ActionState(held=now, pressed=now - previous, released=previous - now))
    world._test_keys = now


def settle(world, frames=30):
    for _ in range(frames):
        step(world)


def rook():
    return next(h for h in HEROES if h.name == "Rook")


def test_coyote_time_lets_you_jump_just_after_leaving_a_ledge():
    world = World(parse_level(LEDGE), rook())
    settle(world)
    while world.hero.on_ground:  # run off the ledge
        step(world, {"right"})
    step(world, {"right"})  # one frame in the air, still inside coyote time
    assert not world.hero.on_ground
    step(world, {"right", "jump"})
    assert world.hero.body.velocity.y < -300, "the late jump should still count"


def test_no_jump_long_after_leaving_a_ledge():
    world = World(parse_level(LEDGE), rook())
    settle(world)
    while world.hero.on_ground:
        step(world, {"right"})
    for _ in range(int(settings.COYOTE_TIME * 60) + 3):
        step(world, {"right"})
    step(world, {"right", "jump"})
    assert world.hero.body.velocity.y > 0, "no double jump out of thin air"


def drop_and_press_jump_before_landing(world, hold: bool):
    """Fall onto the floor and press jump a few frames before touching it."""
    hero = world.hero
    hero.teleport((hero.position.x, hero.position.y - 120))
    while hero.body.velocity.y < 400 or hero.rect.bottom < 160 - 3 * 400 * DT:
        step(world)
    step(world, {"jump"})  # pressed in the air, too early to jump
    landed = False
    for _ in range(int(settings.JUMP_BUFFER * 60)):
        step(world, {"jump"} if hold else ())
        if hero.body.velocity.y < -200:
            landed = True
            break
    return landed


def test_jump_buffer_jumps_on_landing():
    world = World(parse_level(FLAT), rook())
    settle(world)
    assert drop_and_press_jump_before_landing(world, hold=True)


def test_buffered_tap_gives_a_short_hop():
    world = World(parse_level(FLAT), rook())
    settle(world)
    assert drop_and_press_jump_before_landing(world, hold=False)
    assert -world.hero.body.velocity.y < world.hero.hero_def.jump_speed * 0.6


def test_corner_correction_slides_past_a_ceiling_edge():
    # One block hangs just above the hero's head, its right edge a few
    # pixels past the hero's left side. A straight jump should slip by.
    level = parse_level(FLAT)
    world = World(level, rook())
    settle(world)
    hero = world.hero
    r = hero.rect
    block = pygame.Rect(r.left - 32 + 4, r.top - 70, 32, 32)
    level.solids.append(block)
    from polycule_panic import physics
    physics.add_static_box(world.space, *block)
    for _ in range(40):
        step(world, {"jump"})
    assert hero.rect.bottom < block.top, "the hero should be above the block, not stuck under it"


def test_hits_freeze_the_world_for_a_moment():
    world = World(parse_level(FLAT), rook())
    settle(world)
    world.hitstop(0.05)
    world.hero.body.velocity = (300, 0)
    x = world.hero.position.x
    step(world)
    step(world)
    assert world.hero.position.x == x, "nothing moves during hit-stop"
    for _ in range(3):
        step(world)
    assert world.hero.position.x != x


def test_jump_pressed_during_hitstop_is_not_lost():
    world = World(parse_level(FLAT), rook())
    settle(world)
    world.hitstop(0.05)
    step(world, {"jump"})  # pressed while frozen
    for _ in range(4):
        step(world, {"jump"})
    assert world.hero.body.velocity.y < -200


def test_hitstop_never_stacks_past_the_maximum():
    world = World(parse_level(FLAT), rook())
    for _ in range(10):
        world.hitstop(1.0)
    assert world.hitstop_timer == settings.HITSTOP_MAX


def test_hurt_hero_is_knocked_away_from_the_hit():
    world = World(parse_level(FLAT), rook())
    settle(world)
    x = world.hero.position.x
    assert world._hurt_hero(world.hero, 1, from_x=x + 50)  # hit from the right
    assert world.hero.body.velocity.x < 0 and world.hero.body.velocity.y < 0
    assert world.hitstop_timer > 0


def test_screen_shake_fades_out():
    cam = Camera(2000, 600)
    cam.shake(10)
    assert cam.trauma > 0
    for _ in range(120):
        cam.update_shake(DT)
    assert cam.trauma == 0
    assert cam.apply_point((0, 0)) == (0, 0)


def test_screen_shake_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "SCREEN_SHAKE_SCALE", 0.0)
    cam = Camera(2000, 600)
    cam.shake(16)
    cam.kick(10, 10)
    cam.update_shake(DT)
    assert cam.apply_point((0, 0)) == (0, 0)
