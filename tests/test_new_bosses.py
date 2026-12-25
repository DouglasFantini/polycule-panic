"""Each of the six later bosses has one RULE. These tests play by it, and against it."""

import pygame
import pytest

from polycule_panic.campaign import EXPANDED_LEVELS, level_info, next_level
from polycule_panic.entities.boss import LastWords
from polycule_panic.entities.inner_critic import DELAY, InnerCritic
from polycule_panic.entities.narrator import RULES, Narrator
from polycule_panic.entities.other_half import TAUT_RANGE, OtherHalf, Tether
from polycule_panic.entities.same_old_argument import SameOldArgument
from polycule_panic.entities.scorekeeper import FULL, LEFT, RIGHT, Scorekeeper
from polycule_panic.entities.undertow import FAR, NEAR, Undertow
from polycule_panic.input import ActionState
from polycule_panic.level import LEVELS_DIR, load_level
from polycule_panic.world import World
from tests.test_gameplay import hero_def, run

NEW_LEVELS = {
    "honeymoon_suite": OtherHalf,
    "happily_ever_after": Narrator,
    "unfair_fair": Scorekeeper,
    "stormy_harbour": Undertow,
    "house_with_cracks": SameOldArgument,
    "hall_of_mirrors": InnerCritic,
}


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def fight(level, heroes=("Rook",)):
    """The boss is awake, the heroes stand just inside the gate and can't die."""
    world = World(load_level(level), [hero_def(name) for name in heroes], expanded=True)
    for hero in world.heroes:
        hero.teleport((world.gate.right + 90, world.level.boss_spawn[1]))
        hero.hp = 10_000
    run(world, 125)
    assert world.gate_closed and world.boss.state != "dormant"
    return world, world.boss


def run_until(world, done, seconds=20, **keys):
    for _ in range(int(seconds * 60)):
        if done():
            return
        run(world, 1, **keys)
    raise AssertionError(f"never happened; the boss is {world.boss.state}")


# --- Every new level ----------------------------------------------------------------

@pytest.mark.parametrize("file", NEW_LEVELS)
def test_level_has_its_boss_and_tidy_rows(file):
    assert isinstance(World(load_level(file), hero_def("Wren")).boss, NEW_LEVELS[file])
    rows = [r for r in (LEVELS_DIR / f"{file}.txt").read_text().splitlines() if r and not r.startswith("#")]
    assert len({len(r) for r in rows}) == 1
    assert level_info(file).theme.backdrop


def test_the_expanded_story_runs_through_all_ten_levels():
    file, seen = EXPANDED_LEVELS[0].file, []
    while file:
        seen.append(file)
        following = next_level(file, expanded=True)
        file = following.file if following else None
    assert len(seen) == 10 and seen[-1] == "hall_of_mirrors" and set(NEW_LEVELS) <= set(seen)


@pytest.mark.parametrize("file", NEW_LEVELS)
@pytest.mark.parametrize("heroes", [("Rook",), ("Wren", "Bram", "Juniper", "Rook")], ids=["solo", "four"])
def test_boss_fights_for_a_while_and_draws(file, heroes):
    world, boss = fight(file, heroes)
    boss.hp = boss.MAX_HP // 2       # see the angry half, too
    screen = pygame.Surface((960, 540))
    left, right = world.arena_bounds()
    for i in range(15 * 60):
        run(world, 1, held={"right"} if i % 200 < 60 else {"left"} if i % 200 > 140 else set())
        assert left - 8 <= boss.rect.left and boss.rect.right <= right + 8
        assert boss.rect.bottom <= world.level.boss_spawn[1] + 20
        if i % 20 == 0:
            world.draw(screen)


@pytest.mark.parametrize("file", NEW_LEVELS)
def test_a_beaten_boss_says_its_last_words(file):
    world, boss = fight(file)
    run(world, 30)
    boss.hp = 0
    run(world, 60)
    assert world.boss_defeated and not world.enemies
    assert any(isinstance(e, LastWords) for e in world.effects)


# --- The Other Half -----------------------------------------------------------------

def test_the_halves_heal_each_other_only_when_close():
    world, boss = fight("honeymoon_suite")
    boss._enter("idle", 99)
    run(world, 60)
    boss.take_hit(6, (0, 0))
    run(world, 60)
    assert boss.MAX_HP - 6 < boss.hp < boss.MAX_HP
    boss.wounds, hp = 0, boss.hp
    boss._enter("taut_test", 99)
    boss.body.position = (boss.position.x - 400, boss.position.y)
    boss.take_hit(6, (0, 0))
    run(world, 60)
    assert boss.hp == hp - 6


def test_cutting_the_tight_thread_leaves_them_alone_and_open():
    world, boss = fight("honeymoon_suite")
    run_until(world, lambda: boss.state == "taut")   # it leaps at us, far from the other half
    assert boss.distance > TAUT_RANGE
    boss.knot.hp = 0
    run(world, 2)
    assert boss.snapped and boss.harmless and boss.partner.harmless
    hp = boss.hp
    boss.partner.take_hit(3, (0, 0))
    assert boss.hp == hp - 6       # a hit on either half counts, double


def test_dashing_breaks_the_tether():
    world, boss = fight("honeymoon_suite")
    boss._enter("idle", 99)
    tether = Tether(boss, world.hero, world)
    world.add_effect(tether)
    x = world.hero.position.x
    run(world, 20)
    assert world.hero.position.x > x + 20      # dragged along
    run(world, 2, pressed_first={"dash"})
    assert not tether.alive


# --- The Narrator -------------------------------------------------------------------

def read_rule(world, boss, *keys):
    boss.rules = [RULES[k] for k in keys]
    boss.broken, boss.done = {}, set()
    boss._enter("ruling", boss.RULE_TIME)


def test_breaking_the_rule_tears_the_page_and_obeying_does_not():
    world, boss = fight("happily_ever_after")
    read_rule(world, boss, "jump")
    run_until(world, lambda: boss.state == "smug", seconds=5)
    hp = boss.hp
    world._hurt_enemy(boss, 5, (100, 0), charges_special=True)
    assert boss.hp == hp                       # safe inside its hard cover
    read_rule(world, boss, "jump")
    run(world, 40)
    run_until(world, lambda: boss.state == "torn", seconds=2, held={"jump"})
    world._hurt_enemy(boss, 5, (100, 0), charges_special=True)
    assert boss.hp == hp - 5


def test_two_contradicting_rules_both_need_breaking():
    world, boss = fight("happily_ever_after")
    read_rule(world, boss, "left", "right")
    left, right = world.arena_bounds()
    world.hero.teleport((left + 100, world.hero.position.y))
    run(world, 60)
    assert boss.state == "ruling" and boss.done == {1}
    world.hero.teleport((right - 100, world.hero.position.y))
    run_until(world, lambda: boss.state == "torn", seconds=1)


# --- The Undertow -------------------------------------------------------------------

def test_a_steady_middle_distance_opens_the_shell():
    world, boss = fight("stormy_harbour")
    hp = boss.hp
    world._hurt_enemy(boss, 5, (100, 0), charges_special=True)
    assert boss.hp == hp
    for _ in range(8 * 60):
        if boss.state == "open":
            break
        world.hero.teleport((boss.position.x - (NEAR + FAR) / 2, world.hero.position.y))
        run(world, 1)
    assert boss.state == "open" and boss.harmless
    world._hurt_enemy(boss, 5, (100, 0), charges_special=True)
    assert boss.hp == hp - 5


def test_the_shell_stays_shut_when_you_keep_your_distance():
    world, boss = fight("stormy_harbour")
    for _ in range(8 * 60):
        world.hero.teleport((boss.position.x - FAR - 60, world.hero.position.y))
        run(world, 1)
        assert boss.state != "open"


def test_heroes_who_hold_on_together_are_not_dragged():
    def dragged(gap):
        world, boss = fight("stormy_harbour", ("Rook", "Wren"))
        a, b = world.heroes
        a.teleport((boss.position.x - 400, a.position.y))
        b.teleport((boss.position.x - 400 + gap, b.position.y))
        boss._enter("pulling", 2.0)
        x = a.position.x
        run(world, 30)
        return a.position.x - x

    assert dragged(200) > 30 and abs(dragged(20)) < 5


# --- The Scorekeeper ----------------------------------------------------------------

def test_one_side_gets_armour_and_both_sides_open_the_ledger():
    world, boss = fight("unfair_fair")
    boss._enter("idle", 99)
    from_left, from_right = (200, 0), (-200, 0)
    for _ in range(FULL):
        world._hurt_enemy(boss, 1, from_left, charges_special=False)
    assert boss.armoured(LEFT) and not boss.armoured(RIGHT)
    hp = boss.hp
    world._hurt_enemy(boss, 1, from_left, charges_special=False)
    assert boss.hp == hp
    for _ in range(FULL):
        world._hurt_enemy(boss, 1, from_right, charges_special=False)
    run(world, 30)
    assert boss.state == "open"
    hp = boss.hp
    boss.take_hit(2, from_left)
    assert boss.hp == hp - 4


# --- The Same Old Argument ------------------------------------------------------------

def test_mending_a_crack_with_gold_stuns_the_next_slam():
    world, boss = fight("house_with_cracks")
    floor, hero = boss.floor, world.hero
    boss._enter("idle", 99)
    cell = floor.cell_at(hero.position.x)
    floor.cells[cell] = "crack"
    run(world, 40)
    assert floor.cells[cell] == "crack"         # no gold, no mending
    floor.gold = 1
    run(world, 40)
    assert floor.cells[cell] == "gold" and floor.gold == 0
    boss._leap(world)                            # it jumps at us, onto the golden seam
    run_until(world, lambda: boss.state != "leaping", seconds=3)
    assert boss.state == "stunned" and boss.harmless


def test_hitting_it_knocks_out_gold():
    world, boss = fight("house_with_cracks")
    boss._enter("idle", 99)
    boss.take_hit(4, (0, 0))
    run(world, 2)
    assert any(type(p).__name__ == "Nugget" for p in world.pickups)


# --- The Inner Critic -----------------------------------------------------------------

def test_the_critic_copies_what_you_did_a_moment_later():
    world, boss = fight("hall_of_mirrors", ("Wren",))
    boss.speak_timer = 99
    run(world, 40, held={"attack"})
    run(world, 3)
    assert not world.enemy_projectiles
    run(world, round(DELAY * 60) + 5)
    assert world.enemy_projectiles
    left, right = world.arena_bounds()
    assert boss.position.x == pytest.approx(left + right - world.hero.position.x, abs=6)


def test_the_critic_is_not_beaten_but_hugged():
    world, boss = fight("hall_of_mirrors")
    boss.take_hit(10_000, (0, 0))
    run(world, 60)
    assert boss.kneeling and not boss.targetable and not world.boss_defeated
    world.hero.teleport((boss.position.x - 20, world.hero.position.y))
    run(world, 120)
    assert world.boss_defeated


def test_every_player_gets_a_shadow_and_each_needs_a_hug():
    world, boss = fight("hall_of_mirrors", ("Rook", "Wren"))
    assert len(boss.shadows) == 1
    hp = boss.hp
    boss.shadows[0].take_hit(2, (0, 0))
    assert boss.hp == hp - 2                     # they share one health bar
    boss.shadows[0].body.position = (boss.position.x - 300, boss.position.y)
    boss.take_hit(10_000, (0, 0))
    for hero in world.heroes:
        hero.teleport((boss.position.x, hero.position.y))
    for _ in range(90):
        world.update(1 / 60, [ActionState(), ActionState()])
    assert boss.hugged and not world.boss_defeated
    world.heroes[1].teleport((boss.shadows[0].position.x, world.hero.position.y))
    for _ in range(120):
        world.update(1 / 60, [ActionState(), ActionState()])
    assert world.boss_defeated
