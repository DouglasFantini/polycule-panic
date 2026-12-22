"""How the menus and the HUD behave: Enter, the mouse, prompts, feedback."""

import pygame
import pytest

from polycule_panic import options, save, settings, ui, upgrades
from polycule_panic.campaign import LEVELS
from polycule_panic.game import Game
from polycule_panic.heroes import HEROES
from polycule_panic.hud import HELP_TIME
from polycule_panic.menus import ControlsScene, GameOverScene, OptionsScene, PauseScene, TitleScene
from polycule_panic.scenes import HeroSelectScene, Player, PlayScene, VictoryScene
from polycule_panic.upgrade_screen import UpgradeScene
from tests.test_coop_and_menus import Driver


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    options.apply()
    pygame.quit()


@pytest.fixture
def surface():
    return pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))


def click(d, pos, surface):
    """Draw first (a menu learns where things are by drawing them), then click."""
    d.scene.draw(surface)
    d.inputs.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
    return d.frame()


def pick(d, option):
    for _ in range(d.scene.menu.options.index(option)):
        d.tap(pygame.K_DOWN)
    return d.tap(pygame.K_RETURN)


# --- Enter ------------------------------------------------------------------------

def test_enter_picks_what_the_cursor_is_on():
    assert isinstance(pick(Driver(TitleScene()), "Upgrades"), UpgradeScene)
    assert isinstance(pick(Driver(TitleScene()), "Options"), OptionsScene)


def test_enter_in_the_pause_menu_picks_instead_of_resuming():
    play = PlayScene(HEROES[0])
    d = Driver(play)
    assert isinstance(d.tap(pygame.K_RETURN), PauseScene)
    assert isinstance(pick(d, "Title screen"), TitleScene)


def test_enter_does_not_leave_the_options():
    d = Driver(OptionsScene())
    d.tap(pygame.K_RETURN)
    assert isinstance(d.scene, OptionsScene)


def test_a_whole_game_can_start_with_just_enter():
    d = Driver(TitleScene())
    for _ in range(4):   # Play, join, pick, start
        d.tap(pygame.K_RETURN)
    assert isinstance(d.scene, PlayScene)


# --- The mouse ----------------------------------------------------------------------

def test_pointing_moves_the_cursor_and_clicking_picks(surface):
    d = Driver(TitleScene())
    d.scene.draw(surface)
    row = d.scene.menu.rects[d.scene.menu.options.index("Controls")]
    d.inputs.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=row.center))
    d.frame()
    assert d.scene.menu.current == "Controls"
    assert isinstance(click(d, row.center, surface), ControlsScene)


def test_a_resting_mouse_does_not_fight_the_keyboard(surface):
    d = Driver(TitleScene())
    d.scene.draw(surface)
    d.inputs.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=d.scene.menu.rects[2].center))
    d.frame()
    d.tap(pygame.K_DOWN)
    d.frame()
    assert d.scene.menu.selected == 3


def test_a_game_can_be_started_with_the_mouse(surface):
    d = Driver(TitleScene())
    d.scene = HeroSelectScene(d.inputs)
    click(d, d.scene.card_rects[2].center, surface)
    assert d.scene.slots[0].locked and HEROES[d.scene.slots[0].cursor].name == "Juniper"
    click(d, d.scene.card_rects[3].center, surface)   # changed my mind
    assert len(d.scene.slots) == 1 and HEROES[d.scene.slots[0].cursor].name == "Rook"
    d.scene.draw(surface)
    start = next(rect for rect, action in d.scene.footer._rects if action == "confirm")
    play = click(d, start.center, surface)
    assert isinstance(play, PlayScene) and play.party[0].hero_def.name == "Rook"


def test_clicking_a_volume_step_sets_it(surface):
    d = Driver(OptionsScene())
    d.scene.draw(surface)
    click(d, d.scene.pips["Music"][7].center, surface)
    assert options.get("music") == 8
    click(d, d.scene.pips["Music"][0].center, surface)
    assert options.get("music") == 1
    click(d, d.scene.pips["Music"][0].center, surface)
    assert options.get("music") == 0


def test_clicking_back_leaves(surface):
    d = Driver(UpgradeScene())
    for _ in range(30):
        d.frame()
    d.scene.draw(surface)
    back = next(rect for rect, action in d.scene.footer._rects if action == "back")
    assert isinstance(click(d, back.center, surface), TitleScene)


def test_upgrades_take_one_click_to_choose_and_one_to_buy(surface):
    save.progress().letters = 2
    d = Driver(UpgradeScene())
    for _ in range(30):
        d.frame()
    d.scene.draw(surface)
    spot = d.scene.rects[1, 0].center   # Bram's weapon
    click(d, spot, surface)
    assert save.progress().letters == 2 and d.scene.selected == ("bram", "weapon")
    click(d, spot, surface)
    assert save.progress().tier("bram", "weapon") == 1


# --- Hero select ----------------------------------------------------------------------

def test_alone_on_the_keyboard_both_halves_move_the_cursor():
    d = Driver(TitleScene())
    d.scene = HeroSelectScene(d.inputs)
    d.tap(pygame.K_SPACE)
    d.tap(pygame.K_d)
    assert len(d.scene.slots) == 1 and d.scene.slots[0].cursor == 1
    d.tap(pygame.K_j)   # but jump on the other half is a second player
    assert len(d.scene.slots) == 2
    d.tap(pygame.K_d)   # who now has those keys for themselves
    assert d.scene.slots[0].cursor == 1 and d.scene.slots[1].cursor == 1


# --- Around a level --------------------------------------------------------------------

def test_testing_keys_need_f1():
    play = PlayScene([Player(None, HEROES[0])])
    for key in (pygame.K_r, pygame.K_F2, pygame.K_2):
        assert play.handle_key(key) is None
    assert play.party[0].hero_def is HEROES[0]
    play.handle_key(pygame.K_F1)
    skipped = play.handle_key(pygame.K_F2)
    assert skipped.level_name == LEVELS[1].file and skipped.world.show_debug
    assert isinstance(play.handle_key(pygame.K_r), PlayScene)


@pytest.mark.parametrize("page", ["Options", "Controls"])
def test_pause_pages_come_back_to_the_same_pause(page, surface):
    pause = PauseScene(PlayScene(HEROES[0]))
    d = Driver(pause)
    pick(d, page)
    d.scene.draw(surface)
    if page == "Options":
        assert "Erase progress" not in d.scene.menu.options
    assert d.tap(pygame.K_ESCAPE) is pause


def test_looking_away_pauses_the_game():
    game = Game()
    game._switch(PlayScene(HEROES[0]))
    pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
    game.step(1 / 60)
    assert isinstance(game.scene, PauseScene)


def test_the_win_screen_is_a_menu():
    play = PlayScene(HEROES[0])
    for option, scene in (("Play this level again", PlayScene), ("Title screen", TitleScene)):
        d = Driver(VictoryScene(play.world, play.info, play.party))
        for _ in range(60):
            d.frame()
        result = pick(d, option)
        assert isinstance(result, scene)


# --- Prompts and feedback -----------------------------------------------------------------

def test_prompts_show_the_device_used_last():
    d = Driver(TitleScene())
    d.tap(pygame.K_s)
    assert d.scene.footer.names["up"] == "W"
    d.tap(pygame.K_UP)
    assert d.scene.footer.names["confirm"] == "Enter"
    d.tap(pygame.K_ESCAPE)   # both halves have Esc, so nothing changes
    assert d.scene.footer.names["confirm"] == "Enter"


def test_getting_hurt_shows_on_the_hud(surface):
    play = PlayScene(HEROES[0])
    play.world.hero.hp -= 1
    play.hud.update(1 / 60)
    assert play.hud.hurt[0] > 0
    play.draw(surface)
    for _ in range(60):
        play.hud.update(1 / 60)
    assert play.hud.hurt[0] == 0


def test_the_upgrade_hint_only_shows_when_something_is_affordable():
    assert not upgrades.can_buy_something()
    save.progress().letters = 2
    assert upgrades.can_buy_something()


def test_wrapped_lines_fit():
    lines = ui.wrap("Enemies in front freeze, smitten, for quite a while", 20, 150)
    assert len(lines) > 1
    assert all(ui.art.text(line, 20, ui.TEXT).get_width() <= 150 for line in lines)


@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_the_hud_draws_for_every_team_size(size, surface):
    """Draws the busiest HUD: someone out, everyone hurt and with a full meter."""
    play = PlayScene([Player(None, h) for h in HEROES[:size]])
    play.world.out = {size - 1} if size > 1 else set()
    play.hud.age = HELP_TIME + 1
    for hero in play.world.heroes:
        hero.special_meter, hero.hp = 1.0, 1
    play.draw(surface)
    GameOverScene(play.party, play.level_name, 1, play.world.bookmark()).draw(surface)
