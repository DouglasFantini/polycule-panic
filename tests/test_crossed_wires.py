"""Level 3: the Crossed Wires, and Miscommunication.

Same style as test_clockwork_calendar.py: tiny levels from text, the
World driven with scripted keys.
"""

import pygame
import pytest

from polycule_panic import audio
from polycule_panic.campaign import next_level
from polycule_panic.entities.communication import (
    HIGH_WALL_GAP,
    MIX_UP_TIME,
    Miscommunication,
    Reply,
    SpeechBubble,
)
from polycule_panic.entities.enemy import Gossip
from polycule_panic.input import ActionState
from polycule_panic.level import load_level, parse_level
from polycule_panic.world import VICTORY_DELAY, World
from tests.test_gameplay import FLAT_ARENA, hero_def, run
from tests.test_superpowers_and_boss import walk_into_arena

# Like SCHEDULING_LEVEL, with Miscommunication (M).
COMMUNICATION_LEVEL = """
X..|.......................X
X..|.......................X
X..|.......................X
X..|.......................X
X..|.......................X
X..|.......................X
XP.|.C...............M.....X
XXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    audio.reset()
    yield
    pygame.quit()


def comm_world(name="Bram"):
    world = World(parse_level(COMMUNICATION_LEVEL), hero_def(name))
    walk_into_arena(world)
    world.hero.hp = 10_000  # we're watching the boss, not playing well
    run(world, 120)         # past the intro
    return world


# --- The level ---------------------------------------------------------------

def test_crossed_wires_has_miscommunication_and_comes_after_the_storybook():
    world = World(load_level("crossed_wires"), hero_def("Juniper"))
    assert isinstance(world.boss, Miscommunication)
    assert any(isinstance(e, Gossip) for e in world.enemies)
    assert next_level("happily_ever_after").file == "crossed_wires"


# --- Mixed up controls -------------------------------------------------------

def test_mixed_up_hero_walks_the_wrong_way():
    world = World(parse_level(FLAT_ARENA), hero_def("Rook"))
    run(world, 20)
    world.mix_up(world.hero, 2.0)
    start = world.hero.position.x
    run(world, 30, held={"right"})
    assert world.hero.position.x < start - 20
    assert "comm_mixed_up" in audio.recent


def test_mix_up_wears_off():
    world = World(parse_level(FLAT_ARENA), hero_def("Rook"))
    run(world, 20)
    world.mix_up(world.hero, 0.5)
    run(world, 40)
    start = world.hero.position.x
    run(world, 30, held={"right"})
    assert world.hero.position.x > start + 20


def test_static_hits_and_mixes_up_the_hero():
    world = comm_world()
    boss = world.boss
    world.enemy_projectiles.clear()
    boss._send_static(world)
    static = [p for p in world.enemy_projectiles if p.style == "static"]
    assert len(static) == 2 and all(p.mix_up == MIX_UP_TIME for p in static)
    hp = world.hero.hp
    for _ in range(180):
        run(world, 1)
        if world.mixed_up[0] > 0:
            break
    assert world.hero.hp < hp
    assert world.mixed_up[0] > 0


def test_mixed_up_ends_on_respawn():
    world = World(parse_level(FLAT_ARENA), hero_def("Rook"))
    world.mix_up(world.hero, 5.0)
    world.respawn_hero(0)
    assert world.mixed_up[0] == 0


def test_mix_up_only_swaps_left_and_right():
    world = World(parse_level(FLAT_ARENA), [hero_def("Rook"), hero_def("Wren")])
    run(world, 20)
    world.mix_up(world.heroes[1], 2.0)
    assert world.mixed_up == [0.0, 2.0]
    starts = [h.position.x for h in world.heroes]
    for _ in range(20):
        world.update(1 / 60, [ActionState(held={"right"}), ActionState(held={"right"})])
    assert world.heroes[0].position.x > starts[0]
    assert world.heroes[1].position.x < starts[1]


# --- Speech bubbles ----------------------------------------------------------

def test_talking_lets_out_speech_bubbles():
    world = comm_world()
    boss = world.boss
    boss._enter("talk_windup", 0.0)
    run(world, 90)
    bubbles = [e for e in world.enemies if isinstance(e, SpeechBubble)]
    assert len(bubbles) == 3


def test_answering_a_bubble_hurts_the_boss():
    world = comm_world("Rook")
    boss = world.boss
    boss._enter("idle", 999)  # hold still, so only the reply can hurt it
    hero = world.hero
    bubble = SpeechBubble(world.space, (hero.position.x + 30, hero.position.y), boss, "K.")
    world.spawn_enemy(bubble)
    hp = boss.hp
    run(world, 1, pressed_first={"attack"})
    run(world, 30)  # the hit freezes the action for a moment
    assert bubble not in world.enemies
    assert any(isinstance(e, Reply) for e in world.effects)
    run(world, 90)
    assert boss.hp <= hp - Miscommunication.REPLY_DAMAGE
    assert "comm_answer" in audio.recent


def test_unanswered_bubbles_give_up():
    world = comm_world()
    boss = world.boss
    boss._enter("idle", 999)
    bubble = SpeechBubble(world.space, (boss.position.x, boss.position.y - 150), boss, "Fine.")
    world.spawn_enemy(bubble)
    hp = boss.hp
    # Touching the hero freezes the action (hit-stop), so allow extra frames.
    for _ in range(int(SpeechBubble.LIFETIME * 60) * 2):
        run(world, 1)
        if bubble not in world.enemies:
            break
    assert bubble not in world.enemies
    assert boss.hp == hp  # nobody answered, so no reply hurt it
    assert not any(isinstance(e, Reply) for e in world.effects)


# --- Wall of text ------------------------------------------------------------

def test_walls_take_turns_low_and_high():
    world = comm_world()
    boss = world.boss
    boss._plan_walls()
    first = boss.walls_left[0]
    boss._plan_walls()
    assert {first, boss.walls_left[0]} == {"low", "high"}


def test_a_high_wall_leaves_room_to_stand_under():
    world = comm_world()
    boss = world.boss
    floor = boss.rect.bottom
    high = boss.wall_rects("high")
    assert min(floor - r.bottom for r in high) >= HIGH_WALL_GAP
    assert HIGH_WALL_GAP > max(h.size[1] for h in [hero_def(n) for n in ("Wren", "Bram", "Juniper", "Rook")])
    low = boss.wall_rects("low")
    assert max(floor - r.top for r in low) < 100  # low enough to jump


def _wall_hits(kind, jump):
    world = comm_world("Rook")
    boss = world.boss
    world.enemies = [boss]
    boss._enter("idle", 999)  # hold still: we fire the wall by hand
    boss.direction = 1 if world.hero.position.x > boss.position.x else -1
    world.enemy_projectiles.clear()
    boss._send_wall(world, kind)
    hp = world.hero.hp
    for _ in range(240):
        near = abs(world.enemy_projectiles[0].pos.x - world.hero.position.x) < 110 if world.enemy_projectiles else False
        run(world, 1, held={"jump"} if (jump and near) else set())
        if not world.enemy_projectiles:
            break
    return hp - world.hero.hp


def test_standing_still_under_a_high_wall_is_safe():
    assert _wall_hits("high", jump=False) == 0


def test_a_low_wall_hurts_unless_you_jump():
    assert _wall_hits("low", jump=False) > 0
    assert _wall_hits("low", jump=True) == 0


# --- The whole fight ---------------------------------------------------------

def test_miscommunication_cycles_through_its_attacks():
    world = comm_world()
    seen = set()
    for _ in range(60 * 15):
        run(world, 1)
        seen.add(world.boss.state)
    assert {"mixed_signals_windup", "talking", "typing_wall"} <= seen


def test_shouting_at_half_health_calls_gossips():
    world = comm_world("Rook")
    world.boss.hp = Miscommunication.MAX_HP // 2
    for _ in range(240):
        run(world, 1)
        if world.boss.enraged:
            break
    assert world.boss.enraged
    assert sum(isinstance(e, Gossip) for e in world.enemies) == 2


def test_beating_miscommunication_wins_the_level():
    world = comm_world("Rook")
    world.boss.hp = 1
    world.hero.special_meter = 1.0
    run(world, 1, pressed_first={"special"})
    run(world, 60)
    assert world.boss_defeated
    run(world, int(VICTORY_DELAY * 60) + 5)
    assert world.won
