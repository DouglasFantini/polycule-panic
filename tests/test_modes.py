"""The standard game stays the original one. Everything newer lives in the expanded mode."""

import pygame
import pytest

from polycule_panic import save, settings, waves
from polycule_panic.campaign import EXPANDED_LEVELS, LEVELS, next_level, unlocked_levels
from polycule_panic.ending import EndingScene
from polycule_panic.entities.boss import LastWords
from polycule_panic.entities.particles import FloatingText
from polycule_panic.heroes import HEROES
from polycule_panic.input import InputManager
from polycule_panic.level import ENEMY_LETTERS, load_level
from polycule_panic.menus import GameOverScene, PauseScene, TitleScene
from polycule_panic.scenes import EndlessOverScene, HeroSelectScene, Player, PlayScene, VictoryScene
from polycule_panic.world import World
from tests.test_coop_and_menus import Driver
from tests.test_gameplay import run

BOTH = pytest.mark.parametrize("expanded", [False, True], ids=["standard", "expanded"])


@pytest.fixture(autouse=True)
def _pygame():
    from polycule_panic import art

    pygame.init()
    pygame.display.set_mode((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    art._font.cache_clear()
    art.text.cache_clear()
    yield
    pygame.quit()


# --- What is in each mode ------------------------------------------------------

def test_standard_is_the_original_four_levels():
    assert [i.file for i in LEVELS] == ["garden_of_thorns", "clockwork_calendar", "crossed_wires", "court_of_opinion"]
    assert next_level("clockwork_calendar").file == "crossed_wires"
    assert next_level("court_of_opinion") is None
    for info in LEVELS:
        level = load_level(info.file)
        assert not level.enemy_spawns and not level.shinies and not level.lamps
        assert level.boss_letter in "BSMJ"
    assert len(ENEMY_LETTERS) == 7


def test_expanded_has_all_ten():
    assert len(EXPANDED_LEVELS) == 10
    assert next_level("clockwork_calendar", expanded=True).file == "honeymoon_suite"
    assert next_level("court_of_opinion", expanded=True).file == "hall_of_mirrors"


def test_finishing_standard_opens_the_first_new_level_and_not_the_finale():
    cleared = {info.file: 1 for info in LEVELS}
    assert unlocked_levels(cleared) == LEVELS
    files = [i.file for i in unlocked_levels(cleared, expanded=True)]
    assert files == ["garden_of_thorns", "clockwork_calendar", "honeymoon_suite", "crossed_wires", "court_of_opinion"]


@pytest.mark.parametrize("info", EXPANDED_LEVELS, ids=lambda i: i.file)
def test_every_level_has_three_letters_and_enough_sign_texts(info):
    level = load_level(info.file)
    assert len(level.notes) == 3 and len(level.signs) == len(info.signs)
    names = InputManager().arrows.button_names
    assert not any("{" in sign.format(**names) for sign in info.signs)


@BOTH
def test_last_words_and_kind_words_are_expanded_only(expanded):
    world = World(load_level("garden_of_thorns"), HEROES[0], expanded=expanded)
    flag = world.level.checkpoints[0]
    world.hero.teleport((flag.centerx, flag.centery))
    run(world, 5)
    texts = [e for e in world.effects if isinstance(e, FloatingText)]
    assert len(texts) == (2 if expanded else 1)     # "Checkpoint!", and maybe something kind
    world.dismiss_boss()
    assert any(isinstance(e, LastWords) for e in world.effects) == expanded


@BOTH
def test_checking_in_heals_in_expanded_only(expanded):
    world = World(load_level("garden_of_thorns"), HEROES[:2], expanded=expanded)
    world.enemies.clear()
    for hero in world.heroes:
        hero.hp = 1
    run(world, 60 * 6)
    assert (world.hero.hp > 1) == expanded


# --- Endless Panic ----------------------------------------------------------------

def endless(expanded):
    return World(load_level(waves.LEVEL), HEROES[0], waves=waves.WaveDirector(expanded), expanded=expanded)


@BOTH
def test_endless_shops_from_its_own_list(expanded):
    director = waves.WaveDirector(expanded)
    director.wave = 20
    bought = {kind for _ in range(60) for kind in director.shop(4)}
    assert bought == set(waves.EXPANDED_SHOP if expanded else waves.SHOP)
    assert len(waves.SHOP) == 5


@pytest.mark.parametrize("boss", [b for b in waves.EXPANDED_BOSSES if b not in waves.BOSSES])
def test_every_new_boss_fits_in_the_endless_arena(boss):
    world = endless(expanded=True)
    world.waves.wave = (waves.EXPANDED_BOSSES.index(boss) + 1) * waves.BOSS_EVERY - 1
    world.waves.timer = 0
    run(world, 1)
    assert isinstance(world.boss, boss)
    floor = world.level.boss_spawn[1] + settings.TILE_SIZE / 2
    for _ in range(25 * 60):
        world.hero.hp = world.hero.hero_def.max_hp
        run(world, 1)
        assert world.boss.rect.bottom <= floor + 4
        assert settings.TILE_SIZE - 6 <= world.boss.rect.left
        assert world.boss.rect.right <= world.level.width - settings.TILE_SIZE + 6


def test_endless_records_are_kept_apart():
    play = PlayScene([Player(None, HEROES[0])], waves.LEVEL, expanded=True)
    play.world.waves.wave = 6
    play.update(1 / 60, InputManager())
    assert save.progress().endless_best == {} and save.progress().endless_best_expanded == {"1": 6}
    again = save.Progress.from_json(save.progress().to_json())
    assert again.endless_best_expanded == {"1": 6}
    assert save.Progress.from_json("{}").endless_best_expanded == {}    # a save from before


# --- Choosing a mode, and staying in it ----------------------------------------------

def test_the_title_starts_in_standard_and_remembers_a_switch():
    d = Driver(TitleScene())
    assert not d.scene.expanded and "Mode: Standard" in d.scene.menu.options
    d.tap(pygame.K_DOWN), d.tap(pygame.K_DOWN)
    d.tap(pygame.K_z)
    assert d.scene.expanded and d.scene.menu.current == "Mode: Expanded"
    d.tap(pygame.K_LEFT)
    assert not d.scene.expanded
    d.tap(pygame.K_RIGHT)
    title = TitleScene()                 # another visit
    assert title.expanded
    d = Driver(title)
    lobby = d.tap(pygame.K_z)
    assert isinstance(lobby, HeroSelectScene) and lobby.expanded


@BOTH
def test_every_way_on_stays_in_the_mode(expanded):
    party = [Player(None, HEROES[0])]
    play = PlayScene(party, "clockwork_calendar", expanded=expanded)
    assert play.world.expanded == expanded
    play.handle_key(pygame.K_F1)
    following = play.handle_key(pygame.K_F2)
    assert following.expanded == expanded
    assert following.level_name == ("honeymoon_suite" if expanded else "crossed_wires")
    assert play.handle_key(pygame.K_r).expanded == expanded

    def choose(scene, option):
        scene.wait = 0
        scene.menu.selected = scene.menu.options.index(option)
        d = Driver(scene)
        return d.tap(pygame.K_z)

    assert choose(PauseScene(play), "Restart level").expanded == expanded
    assert choose(PauseScene(play), "Change heroes").expanded == expanded
    for option in ("Continue from checkpoint", "Restart level", "Change heroes"):
        over = GameOverScene(party, play.level_name, 1, play.world.bookmark(), expanded)
        assert choose(over, option).expanded == expanded
    victory = VictoryScene(play.world, play.info, party)
    assert choose(victory, victory.go_on).level_name == following.level_name
    assert choose(VictoryScene(play.world, play.info, party), "Play this level again").expanded == expanded
    run_over = PlayScene(party, waves.LEVEL, expanded=expanded)
    assert choose(EndlessOverScene(run_over.world, party), "One more go").world.waves.expanded == expanded
    assert choose(EndlessOverScene(run_over.world, party), "Change heroes").expanded == expanded


@BOTH
def test_the_last_level_of_each_mode_leads_to_its_ending(expanded):
    last = (EXPANDED_LEVELS if expanded else LEVELS)[-1]
    play = PlayScene(HEROES[0], last.file, expanded=expanded)
    victory = VictoryScene(play.world, play.info)
    victory.wait = 0
    ending = Driver(victory).tap(pygame.K_z)
    assert isinstance(ending, EndingScene)
    assert ("mirror" in ending.lines[0]) == expanded


@BOTH
def test_title_and_lobby_draw(expanded):
    save.progress().options["expanded"] = int(expanded)
    save.progress().cleared["garden_of_thorns"] = 1
    surface = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    TitleScene().draw(surface)
    for endless_mode in (False, True):
        HeroSelectScene(InputManager(), endless=endless_mode, expanded=expanded).draw(surface)
