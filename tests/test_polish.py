"""The polish pass: starting from any level reached, co-op boss health,
and keeping your level when you change heroes."""

import pygame
import pytest

from polycule_panic import art, save, settings
from polycule_panic.campaign import LEVELS, unlocked_levels
from polycule_panic.heroes import HEROES
from polycule_panic.input import InputManager
from polycule_panic.level import load_level
from polycule_panic.menus import GameOverScene, PauseScene, TitleScene
from polycule_panic.scenes import HeroSelectScene, Player, PlayScene
from polycule_panic.world import World
from tests.test_coop_and_menus import Driver


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    art._font.cache_clear()
    yield
    pygame.quit()


def test_only_the_first_level_is_open_on_a_new_save():
    assert [i.file for i in unlocked_levels({})] == [LEVELS[0].file]


def test_beating_a_level_opens_the_next_one():
    cleared = {LEVELS[0].file: 1, LEVELS[1].file: 2}
    assert [i.file for i in unlocked_levels(cleared)] == [i.file for i in LEVELS[:3]]


def _lobby_with_solo_player(level=None):
    d = Driver(HeroSelectScene(InputManager(), level=level))
    d.tap(pygame.K_z)   # join
    d.tap(pygame.K_z)   # lock in
    return d


def test_lobby_starts_at_the_first_level_not_beaten_yet():
    save.progress().cleared[LEVELS[0].file] = 1
    play = _lobby_with_solo_player().tap(pygame.K_z)
    assert isinstance(play, PlayScene) and play.level_name == LEVELS[1].file


def test_lobby_can_go_back_to_an_earlier_level():
    save.progress().cleared[LEVELS[0].file] = 1
    d = _lobby_with_solo_player()
    d.tap(pygame.K_UP)
    play = d.tap(pygame.K_z)
    assert play.level_name == LEVELS[0].file


def test_new_save_always_starts_at_the_first_level():
    d = _lobby_with_solo_player()
    d.tap(pygame.K_DOWN)
    play = d.tap(pygame.K_z)
    assert play.level_name == LEVELS[0].file


def test_change_heroes_keeps_the_level():
    save.progress().cleared.update({LEVELS[0].file: 1, LEVELS[1].file: 1})
    play = PlayScene([Player(None, HEROES[0])], LEVELS[2].file)
    d = Driver(PauseScene(play))
    d.tap(pygame.K_DOWN)
    d.tap(pygame.K_DOWN)
    lobby = d.tap(pygame.K_z)
    assert isinstance(lobby, HeroSelectScene)
    assert lobby.levels[lobby.level_index].file == LEVELS[2].file


def test_game_over_change_heroes_keeps_the_level():
    save.progress().cleared[LEVELS[0].file] = 1
    over = GameOverScene([Player(None, HEROES[0])], LEVELS[1].file, 2)
    d = Driver(over)
    for _ in range(60):
        d.frame()
    d.tap(pygame.K_DOWN)
    lobby = d.tap(pygame.K_z)
    assert lobby.levels[lobby.level_index].file == LEVELS[1].file


def test_bosses_get_tougher_with_more_heroes():
    solo = World(load_level(LEVELS[0].file), HEROES[0])
    team = World(load_level(LEVELS[0].file), list(HEROES))
    base = type(solo.boss).MAX_HP
    assert solo.boss.MAX_HP == solo.boss.hp == base
    assert team.boss.hp == team.boss.MAX_HP == round(base * (1 + 3 * settings.BOSS_HP_PER_EXTRA_HERO))


def test_every_screen_draws():
    surface = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    save.progress().cleared[LEVELS[0].file] = 1
    TitleScene().draw(surface)
    HeroSelectScene(InputManager()).draw(surface)
    PlayScene(HEROES[1], LEVELS[-1].file).draw(surface)
