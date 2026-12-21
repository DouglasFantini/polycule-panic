"""Co-op team moves: heroes who fire superpowers together get a bonus move.

Same style as the other World tests: a tiny level, scripted button
presses per player, then check what happened.
"""

import pygame
import pytest

from polycule_panic import audio
from polycule_panic.entities import team_moves
from polycule_panic.entities.team_moves import (
    GROUP_HUG,
    POLYCULE_PANIC,
    SYNC_WINDOW,
    TEAM_MOVES,
    TeamMoveBanner,
    TeamUp,
)
from polycule_panic.heroes import HEROES
from polycule_panic.level import parse_level
from polycule_panic.world import World
from polycule_panic.scenes import Player, PlayScene
from tests.test_coop_and_menus import Keys, _with_pad, run_team
from tests.test_gameplay import DT, FLAT_ARENA, hero_def

# A wide flat arena with imps at the far right, out of the way until needed.
ARENA = """
X..............................................X
X..............................................X
X..............................................X
X..............................................X
X..P...........................................X
XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def team(*names, level=FLAT_ARENA):
    world = World(parse_level(level), [hero_def(n) for n in names])
    run_team(world, 30)  # everyone lands
    for hero in world.heroes:
        hero.special_meter = 1.0
    return world


def fire(world, *players):
    """These players press special on the same frame; everyone else idles."""
    keys = [{"special"} if i in players else set() for i in range(len(world.heroes))]
    run_team(world, 1, *keys)
    run_team(world, 1)


def banners(world):
    return [e.move for e in world.effects if isinstance(e, TeamMoveBanner)]


def wait(world, seconds):
    run_team(world, round(seconds / DT))


# --- Teaming up ---------------------------------------------------------------

def test_two_heroes_firing_together_make_their_pair_move():
    world = team("Wren", "Juniper")
    fire(world, 0)
    assert any(isinstance(e, TeamUp) for e in world.effects)  # the invitation
    fire(world, 1)
    wait(world, 0.5)
    assert banners(world) == [TEAM_MOVES[frozenset(("wren", "juniper"))]]
    assert "team_up" in audio.recent and "team_move" in audio.recent


def test_answering_late_does_nothing():
    world = team("Wren", "Bram")
    fire(world, 0)
    wait(world, SYNC_WINDOW + 0.1)
    fire(world, 1)
    wait(world, SYNC_WINDOW + 0.1)
    assert banners(world) == []


def test_too_far_apart_cannot_team_up():
    world = team("Wren", "Bram")
    world.heroes[1].teleport((world.heroes[0].position.x + team_moves.SYNC_RANGE + 100,
                              world.heroes[0].position.y))
    fire(world, 0, 1)
    wait(world, SYNC_WINDOW + 0.1)
    assert banners(world) == []


def test_solo_superpowers_never_open_a_team_up():
    world = team("Rook")
    fire(world, 0)
    assert not any(isinstance(e, TeamUp) for e in world.effects)


def test_three_heroes_make_a_group_hug_not_a_pair_move():
    world = team("Wren", "Bram", "Juniper")
    fire(world, 0)
    fire(world, 1)
    fire(world, 2)  # within the short gather time after the second joined
    wait(world, 0.5)
    assert banners(world) == [GROUP_HUG]


def test_all_four_together_is_polycule_panic_and_heals_everyone():
    world = team("Wren", "Bram", "Juniper", "Rook")
    for hero in world.heroes:
        hero.hp = 1
    fire(world, 0, 1, 2, 3)
    wait(world, 0.2)
    assert banners(world) == [POLYCULE_PANIC]
    assert all(h.hp == h.hero_def.max_hp for h in world.heroes)


def test_keyboard_and_gamepad_players_team_up_through_the_real_controls():
    """P1 presses C on the keyboard, P2 presses Y on a controller."""
    inputs, stick, pad = _with_pad()
    play = PlayScene([Player(inputs.arrows, hero_def("Bram")), Player(pad, hero_def("Rook"))])
    for _ in range(30):
        inputs.update(Keys())
        play.update(DT, inputs)
    for hero in play.world.heroes:
        hero.special_meter = 1.0
    stick.buttons = {3}  # Y
    inputs.update(Keys({pygame.K_c}))
    play.update(DT, inputs)
    stick.buttons = set()
    for _ in range(30):
        inputs.update(Keys())
        play.update(DT, inputs)
    assert banners(play.world) == [TEAM_MOVES[frozenset(("bram", "rook"))]]


# --- Every move ----------------------------------------------------------------

def test_there_is_a_move_for_every_pair():
    keys = [h.key for h in HEROES]
    pairs = {frozenset((a, b)) for a in keys for b in keys if a != b}
    assert set(TEAM_MOVES) == pairs


@pytest.mark.parametrize("pair", sorted(TEAM_MOVES, key=sorted), ids=lambda p: "+".join(sorted(p)))
def test_every_pair_move_hurts_a_nearby_enemy(pair):
    names = [h.name for h in HEROES if h.key in pair]
    rows = ARENA.strip().splitlines()
    rows[4] = rows[4][:12] + "E" + rows[4][13:]
    world = team(*names, level="\n".join(rows))
    world.enemies[0].hp = 99  # tough, so we can see the damage
    # Straight to the move, without the heroes' own superpowers, so any
    # damage is the team move's.
    move = team_moves.fire_team_move(world.heroes, world)
    assert move is TEAM_MOVES[pair]
    wait(world, 2.0)
    assert world.enemies[0].hp < 99


def test_a_good_cry_heals_the_whole_team():
    world = team("Bram", "Juniper")
    for hero in world.heroes:
        hero.hp = 1
    fire(world, 0, 1)
    wait(world, 0.5)
    assert all(h.hp >= 3 for h in world.heroes)  # +2, Juniper's own +1 too


def test_swept_off_their_feet_leaves_enemies_charmed():
    rows = ARENA.strip().splitlines()
    rows[4] = rows[4][:12] + "E" + rows[4][13:]
    world = team("Wren", "Bram", level="\n".join(rows))
    world.enemies[0].hp = 99
    world.heroes[0].facing = -1  # look away, so Wren's own gaze isn't the charm
    fire(world, 0, 1)
    wait(world, 0.8)
    assert world.enemies[0].charm_timer > 0


def test_superpower_meters_are_spent_and_not_refilled_by_the_move():
    rows = ARENA.strip().splitlines()
    rows[4] = rows[4][:12] + "E" + rows[4][13:]
    world = team("Juniper", "Rook", level="\n".join(rows))
    world.enemies[0].hp = 99
    fire(world, 0, 1)
    wait(world, 1.0)
    assert all(h.special_meter == 0 for h in world.heroes)
