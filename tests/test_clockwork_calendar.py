"""Level 2: the Clockwork Calendar, its alarm clocks, and Scheduling.

Same style as test_superpowers_and_boss.py: tiny levels from text, the
World driven with scripted keys.
"""

import pygame
import pytest

from polycule_panic.campaign import LEVELS, next_level
from polycule_panic.entities.enemy import Alarm
from polycule_panic.entities.scheduling import Scheduling
from polycule_panic.level import load_level, parse_level
from polycule_panic.scenes import PlayScene, VictoryScene
from polycule_panic.world import VICTORY_DELAY, World
from tests.test_gameplay import FLAT_ARENA, hero_def, run
from tests.test_superpowers_and_boss import walk_into_arena

# Like BOSS_LEVEL, but with Scheduling (S) and a shelter platform.
SCHEDULING_LEVEL = """
X..|.......................X
X..|.......................X
X..|.......................X
X..|.......XXXX............X
X..|.......................X
X..|.......................X
XP.|.C...............S.....X
XXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def scheduling_world(name="Bram"):
    world = World(parse_level(SCHEDULING_LEVEL), hero_def(name))
    walk_into_arena(world)
    world.hero.hp = 10_000  # we're watching the boss, not playing well
    return world


# --- The level and the campaign ---------------------------------------------

def test_every_level_in_the_campaign_loads_with_a_boss():
    for info in LEVELS:
        level = load_level(info.file)
        assert level.boss_spawn is not None and level.gates, info.file


def test_level_two_has_scheduling_and_alarm_clocks():
    world = World(load_level("clockwork_calendar"), hero_def("Rook"))
    assert isinstance(world.boss, Scheduling)
    assert any(isinstance(e, Alarm) for e in world.enemies)


def test_levels_come_in_order():
    assert next_level("garden_of_thorns").file == "clockwork_calendar"
    assert next_level("clockwork_calendar").file == "crossed_wires"
    assert next_level(LEVELS[-1].file) is None


def test_winning_level_one_leads_to_level_two():
    scene = PlayScene(hero_def("Wren"), "garden_of_thorns")
    scene.world.boss_defeated = True
    scene.world.victory_timer = VICTORY_DELAY
    victory = scene.update(1 / 60, _no_keys())
    assert isinstance(victory, VictoryScene)
    victory.update(1.0, _no_keys())  # wait out the anti-mash delay
    following = victory.update(1 / 60, _no_keys(pressed={"jump"}))
    assert isinstance(following, PlayScene) and following.level_name == "clockwork_calendar"
    assert following.world.hero.hero_def.name == "Wren"


def _no_keys(pressed=()):
    """A stand-in InputManager where every device presses `pressed`."""
    from polycule_panic.input import ActionState

    state = ActionState(held=set(pressed), pressed=set(pressed), released=set())

    class Inputs:
        any = state
        solo_keyboard = None

        def state_for(self, device):
            return state

    return Inputs()


# --- Alarm clocks -------------------------------------------------------------

def test_alarm_rattles_then_hops_toward_the_hero():
    rows = FLAT_ARENA.strip().splitlines()
    rows[4] = rows[4][:12] + "A" + rows[4][13:]
    world = World(parse_level("\n".join(rows)), hero_def("Rook"))
    alarm = world.enemies[0]
    start_x = alarm.position.x
    saw_rattle = False
    for _ in range(150):
        run(world, 1)
        saw_rattle |= alarm.rattling
    assert saw_rattle
    assert alarm.position.x < start_x  # the hero is to its left


# --- Scheduling ---------------------------------------------------------------

def test_scheduling_cycles_through_its_attacks():
    world = scheduling_world()
    seen = set()
    for _ in range(60 * 15):
        run(world, 1)
        seen.add(world.boss.state)
    assert {"booking", "ringing", "vanish", "appear"} <= seen


def test_double_booking_leaves_a_free_slot_near_the_hero():
    world = scheduling_world()
    boss = world.boss
    run(world, 120)  # past the intro
    boss._plan_bookings(world)
    free = [strip for strip, busy in boss.lanes if not busy]
    assert len(free) == 3
    assert all(abs(strip.centerx - world.hero.position.x) < 8 * 64 for strip in free)
    boss._drop_blocks(world)
    blocks = [p for p in world.enemy_projectiles if p.style == "block"]
    assert len(blocks) == len(boss.lanes) - 3


def test_calendar_blocks_break_on_platforms():
    world = scheduling_world()
    boss = world.boss
    run(world, 120)
    boss._plan_bookings(world)
    boss.lanes = [(strip, True) for strip, _ in boss.lanes]  # everything busy
    boss._drop_blocks(world)
    shelter = next(r for r in world.level.solids if r.width == 4 * 32)  # the XXXX platform
    above = [p for p in world.enemy_projectiles if shelter.left <= p.pos.x <= shelter.right]
    assert above, "no block was dropped over the platform"
    reached_floor = False
    for _ in range(90):
        run(world, 1)
        for p in world.enemy_projectiles:
            under_shelter = shelter.left <= p.pos.x <= shelter.right
            assert not (under_shelter and p.rect.top > shelter.bottom), "a block fell through"
            reached_floor |= p.rect.top > shelter.bottom
    assert reached_floor, "blocks next to the shelter should still fall to the floor"


def test_tick_tock_ring_has_a_gap():
    world = scheduling_world()
    world.enemy_projectiles.clear()
    world.boss._fire_ring(world, turn=0)
    assert len(world.enemy_projectiles) == 10  # twelve hours, two free


def test_reschedule_moves_to_the_far_side():
    world = scheduling_world()
    boss = world.boss
    run(world, 120)
    left, right = world.arena_bounds()
    hero_x = world.hero.position.x
    boss._teleport_away_from(hero_x, world)
    assert abs(boss.position.x - hero_x) > (right - left) / 2


def test_scheduling_attacks_can_hurt_the_hero():
    world = scheduling_world()
    run(world, 60 * 12)
    assert world.hero.hp < 10_000


def test_overbooked_at_half_health_calls_alarm_clocks():
    world = scheduling_world("Rook")
    run(world, 120)
    world.boss.hp = Scheduling.MAX_HP // 2
    for _ in range(240):
        run(world, 1)
        if world.boss.enraged:
            break
    assert world.boss.enraged
    assert sum(isinstance(e, Alarm) for e in world.enemies) == 2


def test_beating_scheduling_wins_the_level():
    world = scheduling_world("Rook")
    run(world, 120)
    world.boss.hp = 1
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    run(world, 60)
    assert world.boss_defeated
    run(world, int(VICTORY_DELAY * 60) + 5)
    assert world.won
