"""Dodge dash, deflecting, combos, ghosters, gatekeepers, pits and checkpoints."""

import pygame
import pytest

from polycule_panic import settings
from polycule_panic.campaign import LEVELS
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.gatekeeper import GUARD_STRENGTH, Gatekeeper
from polycule_panic.entities.ghoster import Ghoster
from polycule_panic.heroes import HEROES
from polycule_panic.level import load_level, parse_level
from polycule_panic.world import World
from tests.test_coop_and_menus import PIT_LEVEL
from tests.test_gameplay import FLAT_ARENA, arena_with_imp, hero_def, run

# Bodies always sink a few pixels into a wall they push against. That's fine.
SOFT = 10
ROOK, WREN = hero_def("Rook"), hero_def("Wren")


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def flat_world(hero=ROOK, x=300):
    world = World(parse_level(FLAT_ARENA), hero)
    world.hero.teleport((x, 130))
    run(world, 30)
    return world


def shot_at(world, dx, speed, deflectable=True):
    x, y = world.hero.position
    shot = Projectile(pos=pygame.Vector2(x + dx, y), vel=pygame.Vector2(speed, 0), damage=1,
                      size=(14, 14), color=(0, 0, 0), deflectable=deflectable)
    world.add_enemy_projectile(shot)
    return shot


# --- Dash --------------------------------------------------------------------

def test_dash_is_faster_than_running_and_has_a_cooldown():
    world = flat_world()
    start = world.hero.position.x
    run(world, 10, held={"right"}, pressed_first={"dash"})
    assert world.hero.position.x - start > ROOK.run_speed * 10 / 60 * 1.5
    run(world, 1)
    run(world, 1, pressed_first={"dash"})
    assert not world.hero.dashing


def test_dash_goes_through_a_shot_and_rewards_it():
    world = flat_world()
    shot = shot_at(world, 60, -200)
    run(world, 12, held={"right"}, pressed_first={"dash"})
    assert world.hero.hp == ROOK.max_hp
    assert not shot.dead
    assert world.hero.special_meter == pytest.approx(settings.DODGE_REWARD)


def test_only_one_dash_per_jump():
    world = World(parse_level("X" + "." * 60 + "X\n" + ("X" + "." * 60 + "X\n") * 40 + "X" * 62), ROOK)
    world.hero.teleport((300, 60))
    run(world, 5)
    run(world, 40, pressed_first={"dash"})
    assert world.hero.dash_cooldown == 0 and not world.hero.on_ground
    run(world, 1, pressed_first={"dash"})
    assert not world.hero.dashing


@pytest.mark.parametrize("hero", HEROES, ids=lambda h: h.key)
@pytest.mark.parametrize("direction", ["left", "right"])
def test_dashing_never_goes_through_a_wall(hero, direction):
    world = flat_world(hero, x=100 if direction == "left" else 900)
    for _ in range(12):
        run(world, 40, held={direction}, pressed_first={"dash"})
    assert settings.TILE_SIZE <= world.hero.rect.left + SOFT
    assert world.hero.rect.right <= world.level.width - settings.TILE_SIZE + SOFT


def test_can_dash_away_from_a_wall_you_are_pressed_against():
    world = flat_world(x=100)
    run(world, 40, held={"left"})
    start = world.hero.position.x
    run(world, 10, held={"right"}, pressed_first={"dash"})
    assert world.hero.position.x > start + 80


def test_dash_cannot_break_out_of_a_boss_arena():
    world = World(load_level(LEVELS[0].file), ROOK)
    world.hero.teleport((world.gate.right + 90, 390))
    run(world, 5)
    assert world.gate_closed
    for _ in range(8):
        world.hero.hp = ROOK.max_hp
        run(world, 40, held={"left"}, pressed_first={"dash"})
    assert world.hero.rect.left >= world.gate.right - SOFT


# --- Attacks -------------------------------------------------------------------

def test_a_swing_bats_a_shot_back():
    world = flat_world()
    world.hero.facing = 1
    shot = shot_at(world, 70, -250)
    run(world, 8, pressed_first={"attack"})
    assert shot.dead and world.hero.hp == ROOK.max_hp
    assert [p.vel.x > 0 for p in world.projectiles] == [True]


def test_shockwaves_cannot_be_batted_back():
    world = flat_world()
    world.hero.facing = 1
    shot_at(world, 70, -250, deflectable=False)
    run(world, 30, pressed_first={"attack"})
    assert world.hero.hp == ROOK.max_hp - 1


def test_attack_pressed_a_little_early_still_comes_out():
    world = flat_world()
    run(world, 9, pressed_first={"attack"})          # swinging now
    assert world.hero.weapon.phase != "ready"
    run(world, 1)
    run(world, 12, pressed_first={"attack"})         # too early: remembered
    assert world.hero.weapon.phase in ("windup", "active")


def test_combo_counts_hits_and_getting_hurt_ends_it():
    world = World(arena_with_imp(8), ROOK)
    run(world, 20)
    imp = world.enemies[0]
    imp.hp = 99
    for _ in range(3):
        world._hurt_enemy(imp, 1, (0, 0), charges_special=True)
    assert world.combo == world.best_combo == 3
    world._hurt_hero(world.hero, 1, 0)
    assert world.combo == 0 and world.best_combo == 3


# --- New enemies -----------------------------------------------------------------

def test_gatekeeper_blocks_the_front_but_not_the_back():
    world = flat_world()
    keeper = Gatekeeper(world.space, (500, 130))     # faces left
    world.spawn_enemy(keeper)
    world._hurt_enemy(keeper, 1, (200, 0), charges_special=True)     # from the left: the front
    assert keeper.hp == Gatekeeper.MAX_HP and world.hero.special_meter == 0
    world._hurt_enemy(keeper, 1, (-200, 0), charges_special=True)    # from behind
    assert keeper.hp == Gatekeeper.MAX_HP - 1


def test_gatekeeper_guard_breaks_from_a_big_hit_or_many_small_ones():
    world = flat_world()
    keeper = Gatekeeper(world.space, (500, 130))
    world.spawn_enemy(keeper)
    world._hurt_enemy(keeper, 3, (200, 0), charges_special=True)
    assert not keeper.guarding and keeper.harmless and keeper.hp == Gatekeeper.MAX_HP - 3

    other = Gatekeeper(world.space, (600, 130))
    world.spawn_enemy(other)
    for _ in range(GUARD_STRENGTH):
        world._hurt_enemy(other, 1, (200, 0), charges_special=True)
    assert not other.guarding


def test_ghoster_hides_then_lunges_then_can_be_hit():
    world = flat_world()
    ghost = Ghoster(world.space, (500, 100))
    world.spawn_enemy(ghost)
    assert not ghost.targetable and ghost.harmless
    seen = set()
    for _ in range(300):
        run(world, 1)
        seen.add(ghost.state)
        if ghost.state == "lingering":
            break
    assert seen == {"hidden", "appearing", "lunging", "lingering"}
    assert ghost.targetable


# --- Bugs that must not come back ----------------------------------------------

def test_an_enemy_knocked_into_a_pit_is_gone():
    world = World(parse_level(PIT_LEVEL.replace("P.....", "P..E..")), ROOK)
    world.enemies[0].body.position = (320, 200)
    run(world, 120)
    assert world.enemies == []


@pytest.mark.parametrize("level", [info.file for info in LEVELS])
def test_jumping_over_the_arena_flag_still_respawns_you_inside(level):
    """You used to come back on the wrong side of the locked gate, for good."""
    world = World(load_level(level), WREN)
    world.hero.teleport((world.gate.right + 90, 200))   # over the flag, never touching it
    run(world, 2)
    assert world.gate_closed
    world.hero.hp = 0
    run(world, 10)
    assert world.hero.rect.left > world.gate.right


def test_a_checkpoint_brings_back_a_teammate_who_was_out():
    world = World(load_level(LEVELS[0].file), HEROES[:2])
    world.lives = 0
    world.respawn_hero(1)
    assert world.out == {1}
    world._reach_checkpoint(0)
    assert not world.out and world.heroes[1].hp == HEROES[1].max_hp
