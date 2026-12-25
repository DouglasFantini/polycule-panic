"""Clinger, Bolter, the five habits, shiny things, check-ins, moving ground and lamps."""

import pygame
import pytest

from polycule_panic import banter, settings
from polycule_panic.entities.attachment import Bolter, Clinger
from polycule_panic.entities.boss import Jealousy, LastWords
from polycule_panic.entities.enemy import Imp
from polycule_panic.entities.habits import Fixer, Should, Stonewaller, Tally, Trigger
from polycule_panic.entities.lighthouse import COLD_TIME
from polycule_panic.entities.pickups import Heart, Shiny
from polycule_panic.heroes import HEROES
from polycule_panic.input import ActionState
from polycule_panic.level import parse_level
from polycule_panic.world import World
from tests.test_gameplay import FLAT_ARENA, hero_def, run
from tests.test_superpowers_and_boss import walk_into_arena

ROOK, WREN = hero_def("Rook"), hero_def("Wren")


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def world_with(kind, dx=200, heroes=ROOK, x=300):
    """A flat room with the hero at x and one enemy dx pixels away."""
    world = World(parse_level(FLAT_ARENA), heroes)
    world.hero.teleport((x, 130))
    enemy = kind(world.space, (x + dx, 128))
    world.spawn_enemy(enemy)
    run(world, 25)
    return world, enemy


# --- Clinger and Bolter ----------------------------------------------------------

def test_clinger_runs_faster_the_further_away_you_are():
    def speed(dx):
        world, clinger = world_with(Clinger, dx)
        world.hero.facing = -1   # looking away
        run(world, 2)
        return abs(clinger.body.velocity.x)

    assert speed(450) > speed(180) + 50


def test_clinger_calms_down_when_you_face_it_and_stand_still():
    world, clinger = world_with(Clinger, 200)
    for _ in range(60):
        run(world, 1)
        if clinger.calm:
            break
    assert clinger.calm and clinger.harmless
    hp = clinger.hp
    clinger.take_hit(1, (0, 0))
    assert clinger.hp == hp - 2   # open: hits count double


def test_clinger_does_not_calm_down_when_you_look_away():
    world, clinger = world_with(Clinger, 400)
    world.hero.facing = -1
    for _ in range(40):
        run(world, 1)
        assert not clinger.calm


def test_bolter_runs_when_chased_and_comes_back_when_given_space():
    world, bolter = world_with(Bolter, 200)
    bolter.curious, bolter.space_timer = False, 0.0
    start = bolter.position.x
    run(world, 25, held={"right"})
    assert bolter.position.x > start + 40 and not bolter.curious
    for _ in range(90):       # stand still for a while
        world.enemy_projectiles.clear()
        run(world, 1)
    assert bolter.curious and bolter.harmless
    gap = abs(bolter.position.x - world.hero.position.x)
    run(world, 60)
    assert abs(bolter.position.x - world.hero.position.x) < gap


# --- Habits ------------------------------------------------------------------------

def test_fixer_shields_a_friend_and_then_burns_out():
    world, fixer = world_with(Fixer, 500)
    imp = Imp(world.space, (620, 128))
    world.spawn_enemy(imp)
    run(world, 120)
    assert imp.shield == 1
    hp = imp.hp
    world.hurt_enemy(imp, 5)
    assert imp.hp == hp and imp.shield == 0   # the shield took it
    for _ in range(60 * 14):
        imp.shield = 0
        run(world, 1)
        if fixer.burned_out:
            break
    assert fixer.burned_out and fixer.harmless


def test_should_drops_on_you_and_flips_from_behind():
    world, sign = world_with(Should, 0)
    sign.body.position = (300, 0)
    for _ in range(200):
        run(world, 1)
        if sign.state == "dropping":
            break
    assert sign.state == "dropping"
    sign.direction = 1
    sign.take_hit(1, (200, 0))   # pushed the way it faces: hit from behind
    assert sign.state == "could" and sign.harmless and not sign.is_dead


def test_tally_grows_when_one_hero_takes_it_all_and_shrinks_when_you_share():
    world, tally = world_with(Tally, 300, [ROOK, WREN])
    feet = tally.rect.bottom
    world.picked_up(world.heroes[0])
    world.picked_up(world.heroes[0])
    assert tally.count == 2 and tally.hp == Tally.MAX_HP + 4
    assert abs(tally.rect.bottom - feet) <= 1 and tally.rect.width > Tally.SIZE[0]
    world.picked_up(world.heroes[1])
    assert tally.count == 1


def test_trigger_heats_up_when_hit_cools_down_alone_and_blows_up_its_friends():
    world, trigger = world_with(Trigger, 300)
    world.hurt_enemy(trigger, 1)
    warm = trigger.heat
    run(world, 90)
    assert 0 < warm and trigger.heat < warm
    imp = Imp(world.space, (trigger.position.x + 40, 128))
    world.spawn_enemy(imp)
    hero_hp = world.hero.hp
    trigger.heat = 1.0
    trigger._check_heat()
    run(world, 90)
    assert trigger not in world.enemies and imp not in world.enemies
    assert world.hero.hp == hero_hp           # too far away


def test_stonewaller_stays_a_wall_until_you_stop():
    world, wall = world_with(Stonewaller, 200)
    world.hurt_enemy(wall, 1)
    assert wall.state == "wall" and wall.rect.height == Stonewaller.WALL_SIZE[1]
    hp = wall.hp
    for _ in range(4):
        run(world, 60)
        world.hurt_enemy(wall, 3)
        assert wall.hp == hp and wall.state == "wall"
    run(world, 150)
    assert wall.state == "open" and wall.harmless
    world.hurt_enemy(wall, 1)
    assert wall.hp == hp - 2


# --- Shiny things, check-ins, kind words, last words -------------------------------------

def test_a_shiny_new_thing_makes_you_fast_for_a_while():
    world = World(parse_level(FLAT_ARENA), ROOK)
    run(world, 20)
    world.pickups.append(Shiny(tuple(world.hero.position)))
    run(world, 25, held={"right"})
    assert abs(world.hero.body.velocity.x) > ROOK.run_speed * 1.3
    world.hero.shiny_timer = 0.0
    run(world, 10, held={"left"})
    assert abs(world.hero.body.velocity.x) <= ROOK.run_speed + 1


def stand(world, frames):
    for _ in range(frames):
        world.update(1 / 60, [ActionState() for _ in world.heroes])


def test_standing_together_heals_once_per_checkpoint():
    world = World(parse_level(FLAT_ARENA), [ROOK, WREN], expanded=True)
    stand(world, 30)
    world.heroes[0].hp -= 3
    stand(world, 150)
    assert world.heroes[0].hp == ROOK.max_hp - 2
    stand(world, 200)
    assert world.heroes[0].hp == ROOK.max_hp - 2   # used up
    world.check_in.refresh()
    stand(world, 150)
    assert world.heroes[0].hp == ROOK.max_hp - 1


def test_check_in_needs_two():
    world = World(parse_level(FLAT_ARENA), ROOK)
    world.hero.hp = 1
    run(world, 200)
    assert world.hero.hp == 1


def test_praise_is_about_somebody_else():
    for hero in HEROES:
        for _ in range(20):
            assert banter.praise(hero.key, [hero.key]) not in banter.PRAISE[hero.key]
    assert banter.praise("wren", ["wren", "bram"]) in banter.PRAISE["bram"]


def test_a_beaten_boss_says_what_it_needed():
    level = "X..|.......................X\n" * 7 + "XP.|.C...............B.....X\n" + "X" * 28
    world = World(parse_level(level), ROOK, expanded=True)
    walk_into_arena(world)
    world.boss.hp = 0
    run(world, 30)
    words = [e for e in world.effects if isinstance(e, LastWords)]
    assert words and words[0].boss.LAST_WORDS == Jealousy.LAST_WORDS


# --- Moving ground, floating pages, lamps --------------------------------------------------

def test_crumbling_floor_falls_and_grows_back():
    world = World(parse_level("X......X\nX......X\nXP.....X\nX%%....X\nX......X\nXXXXXXXX"), ROOK)
    run(world, 20)
    floor = world.platforms[0]
    assert world.hero.on_ground and floor.state == "shaking"
    run(world, 60)
    assert not floor.solid and world.hero.position.y > floor.home.bottom
    world.hero.teleport((200, 160))
    run(world, 180)
    assert floor.solid and floor.state == "whole"


def test_scale_pans_sink_and_lift():
    room = "\n".join(["X..........X"] * 8 + ["X.P........X", "X.<<...>>..X", "X..........X", "X..........X", "X..........X", "XXXXXXXXXXXX"])
    world = World(parse_level(room), ROOK)
    left, right = world.scales[0].pans
    run(world, 90)
    assert left.rect.top > left.home.top + 50 and right.rect.top < right.home.top - 50
    assert world.hero.on_ground and abs(world.hero.rect.bottom - left.rect.top) <= 4
    world.hero.teleport((300, 100))
    run(world, 200)
    assert abs(left.rect.top - left.home.top) < 30 or right.carries(world.hero)


def test_heroes_float_between_two_page_turns():
    def fall(level):
        world = World(parse_level(level), ROOK)
        run(world, 30)
        run(world, 60, held={"jump"})
        return world.hero.position.y

    room = "X.......X\n" * 14 + "{}\nXXXXXXXXX"
    assert fall(room.format("X/P..../X")) < fall(room.format("X.P.....X")) - 20


def test_the_dark_costs_health_and_a_lamp_heals():
    row = "X" + "." * 60 + "X\n"
    level = row * 4 + "XP" + "." * 40 + "!" + "." * 18 + "X\n" + "X" * 62
    world = World(parse_level(level), ROOK)
    run(world, round((COLD_TIME + 0.5) * 60))
    assert world.hero.hp == ROOK.max_hp - 1
    world.hero.teleport((42 * settings.TILE_SIZE, 130))
    run(world, 90)
    assert world.hero.hp == ROOK.max_hp and world.lighthouses.cold[0] == 0


def test_everything_new_can_be_drawn():
    screen = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    level = "X" + "." * 40 + "X\n"
    level = level * 14 + "XP.!.Q..R..F..H..Y..N..W..Z..%%.<<..>>...X\n" + "X" * 42
    world = World(parse_level(level), [ROOK, WREN])
    world.pickups.append(Heart((300, 300)))
    world.heroes[0].hp = 1
    for i in range(300):
        stand(world, 1)
        if i % 10 == 0:
            world.draw(screen)
    for enemy in list(world.enemies):
        world.hurt_enemy(enemy, 1)
    world.hero.shiny_timer = 3
    world.draw(screen)
