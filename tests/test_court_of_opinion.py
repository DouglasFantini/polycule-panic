"""Level 4: the Court of Opinion, Outside Judgment, and the ending.

Same style as test_crossed_wires.py: tiny levels from text, the World
driven with scripted keys.
"""

import pygame
import pytest

from polycule_panic import art, audio, settings
from polycule_panic.campaign import LEVELS, next_level
from polycule_panic.ending import EndingScene
from polycule_panic.entities.enemy import Gossip
from polycule_panic.entities.judgment import (
    LEDGE_CLEARANCE,
    SPOT_GLARE,
    SPOT_LOCK,
    SPOT_TRACK,
    SPOT_WIDTH,
    Label,
    OutsideJudgment,
    Spotlight,
)
from polycule_panic.input import ActionState
from polycule_panic.level import LEVELS_DIR, load_level, parse_level
from polycule_panic.menus import TitleScene
from polycule_panic.world import VICTORY_DELAY, World
from tests.test_coop_and_menus import Driver
from tests.test_gameplay import hero_def, run
from tests.test_superpowers_and_boss import walk_into_arena

# Like COMMUNICATION_LEVEL, with Outside Judgment (J) and a wider arena.
JUDGMENT_LEVEL = """
X..|...............................X
X..|...............................X
X..|...............................X
X..|...............................X
X..|...............................X
X..|...............................X
X..|...............................X
XP.|.C......................J......X
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    art._font.cache_clear()  # fonts from an earlier pygame.init() are dead
    audio.reset()
    yield
    pygame.quit()


def judge_world(names=("Bram",)):
    world = World(parse_level(JUDGMENT_LEVEL), [hero_def(n) for n in names])
    walk_into_arena(world)
    for hero in world.heroes:
        hero.hp = 10_000  # we're watching the boss, not playing well
    run(world, 120)       # past the intro
    return world


def run_team(world, frames, held=()):
    for _ in range(frames):
        world.update(1 / 60, [ActionState(held=set(held)) for _ in world.heroes])


# --- The level ---------------------------------------------------------------

def test_the_court_has_outside_judgment_and_leads_to_the_mirrors():
    world = World(load_level("court_of_opinion"), hero_def("Wren"))
    assert isinstance(world.boss, OutsideJudgment)
    kinds = {type(e).__name__ for e in world.enemies}
    assert {"Imp", "Gossip", "Alarm"} <= kinds
    assert next_level("house_with_cracks").file == "court_of_opinion"
    assert next_level("court_of_opinion").file == LEVELS[-1].file == "hall_of_mirrors"


def test_level_four_rows_are_all_the_same_width():
    lines = (LEVELS_DIR / "court_of_opinion.txt").read_text().splitlines()
    rows = [r for r in lines if r and not r.startswith("#")]
    assert len({len(r) for r in rows}) == 1


def test_arena_ledges_stay_clear_of_the_boss():
    """The boss is too tall to fit under a ledge, so it must never walk under one."""
    level = load_level("court_of_opinion")
    world = World(level, hero_def("Rook"))
    left, right = world.arena_bounds()
    boss_half = OutsideJudgment.SIZE[0] / 2
    walk_zone = pygame.Rect(left + LEDGE_CLEARANCE - boss_half, 0, right - left - 2 * LEDGE_CLEARANCE + 2 * boss_half, level.height)
    floor = level.boss_spawn[1] + settings.TILE_SIZE / 2
    overhead = [r for r in level.solids if r.bottom < floor and r.left >= left]
    assert overhead, "the arena should have ledges to stand on"
    assert not any(r.colliderect(walk_zone) for r in overhead)
    assert walk_zone.left < level.boss_spawn[0] < walk_zone.right


# --- The spotlight -------------------------------------------------------------

def test_spotlight_follows_then_glares_at_a_hero_who_stays_put():
    world = judge_world(("Rook",))
    boss = world.boss
    boss._enter("spotlight_windup", 0.0)
    run(world, 2)
    lights = [e for e in world.effects if isinstance(e, Spotlight)]
    assert len(lights) == 1 and boss.state == "staring"
    hp = world.hero.hp
    run(world, int((SPOT_TRACK + SPOT_LOCK + SPOT_GLARE) * 60) + 20)
    assert world.hero.hp < hp
    assert "judge_glare" in audio.recent


def test_stepping_out_of_the_spotlight_is_safe():
    world = judge_world(("Rook",))
    boss = world.boss
    world.enemies = [boss]
    boss._enter("spotlight_windup", 0.0)
    run(world, 2)
    boss.timer = 999  # keep it staring, so only the light can hurt
    light = next(e for e in world.effects if isinstance(e, Spotlight))
    run(world, int((SPOT_TRACK + 0.05) * 60))
    assert light.phase == "lock"
    away = "left" if world.hero.position.x > boss.position.x else "right"
    hp = world.hero.hp
    for _ in range(int((SPOT_LOCK + SPOT_GLARE) * 60) + 10):
        run(world, 1, held={away} if abs(world.hero.position.x - light.x) < SPOT_WIDTH else set())
    assert light.glared
    assert world.hero.hp == hp


def test_standing_together_shatters_the_spotlight():
    world = judge_world(("Rook", "Wren"))
    boss = world.boss
    a, b = world.heroes
    b.teleport(tuple(a.position))
    boss._enter("spotlight_windup", 0.0)
    run_team(world, 2)
    light = next(e for e in world.effects if isinstance(e, Spotlight))
    hps = [a.hp, b.hp]
    run_team(world, int((SPOT_TRACK + SPOT_LOCK + SPOT_GLARE) * 60) + 5)
    assert light.shattered
    assert [a.hp, b.hp] == hps
    assert boss.state == "flustered"
    assert "judge_together" in audio.recent


# --- Labels ----------------------------------------------------------------------

def test_labels_are_thrown_and_stick_to_the_floor():
    world = judge_world()
    boss = world.boss
    boss._enter("labels_windup", 0.0)
    run(world, 120)
    labels = [e for e in world.enemies if isinstance(e, Label)]
    assert len(labels) == 3
    assert all(label.stuck for label in labels)
    left, right = world.arena_bounds()
    assert all(left < label.position.x < right for label in labels)


def test_one_hit_shakes_a_label_off():
    world = judge_world(("Rook",))
    boss = world.boss
    boss._enter("idle", 999)
    hero = world.hero
    label = Label(world.space, (hero.position.x + 30 * hero.facing, hero.position.y), "WEIRD")
    world.spawn_enemy(label)
    run(world, 1, pressed_first={"attack"})
    run(world, 20)
    assert label not in world.enemies


def test_labels_peel_off_by_themselves():
    world = judge_world()
    boss = world.boss
    boss._enter("idle", 999)
    label = Label(world.space, (boss.position.x, boss.position.y), "A PHASE")
    world.spawn_enemy(label)
    run(world, int(Label.LIFETIME * 60) + 30)
    assert label not in world.enemies


# --- The verdict -------------------------------------------------------------------

def test_verdict_sends_shockwaves_both_ways():
    world = judge_world()
    boss = world.boss
    world.enemy_projectiles.clear()
    boss._enter("verdict_windup", 0.0)
    boss.slams_left = 1
    run(world, 2)
    waves = [p for p in world.enemy_projectiles if p.style == "wave"]
    assert sorted(p.vel.x > 0 for p in waves) == [False, True]
    assert "judge_gavel" in audio.recent


# --- The fight as a whole ------------------------------------------------------

def test_outside_judgment_cycles_through_its_attacks():
    world = judge_world()
    seen = set()
    for _ in range(60 * 30):
        run(world, 1)
        seen.add(world.boss.state)
        if {"staring", "throwing", "verdict_windup"} <= seen:
            break
    assert {"staring", "throwing", "verdict_windup"} <= seen


def test_the_crowd_turns_at_half_health():
    world = judge_world()
    world.boss.hp = OutsideJudgment.MAX_HP // 2
    for _ in range(240):
        run(world, 1)
        if world.boss.enraged:
            break
    assert world.boss.enraged
    assert sum(isinstance(e, Gossip) for e in world.enemies) == 2


def test_beating_outside_judgment_wins_the_level():
    world = judge_world(("Rook",))
    world.boss.hp = 1
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    run(world, 60)
    assert world.boss_defeated
    run(world, int(VICTORY_DELAY * 60) + 5)
    assert world.won


# --- The ending ------------------------------------------------------------------

def test_the_ending_shows_its_lines_then_returns_to_the_title():
    d = Driver(EndingScene())
    for _ in range(70):
        d.frame()
    assert not d.scene.all_shown
    d.tap(pygame.K_z)               # first press: show every line
    assert isinstance(d.scene, EndingScene) and d.scene.all_shown
    for _ in range(30):
        d.frame()
    assert isinstance(d.tap(pygame.K_z), TitleScene)


def test_the_ending_draws():
    surface = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    scene = EndingScene()
    scene.time = 100
    scene.draw(surface)
