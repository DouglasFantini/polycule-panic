"""Playing on a phone: the on-screen buttons, and menus by finger."""

import pygame
import pytest

from polycule_panic import settings, touch
from polycule_panic.game import Game
from polycule_panic.heroes import HEROES
from polycule_panic.input import InputManager
from polycule_panic.menus import PauseScene, TitleScene
from polycule_panic.scenes import HeroSelectScene, Player, PlayScene
from tests.test_coop_and_menus import Keys

W, H = settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def finger(kind, pos, n=1):
    return pygame.event.Event(kind, touch_id=7, finger_id=n, x=pos[0] / W, y=pos[1] / H, dx=0, dy=0)


def spot(action):
    return touch.BUTTONS[action][0]


@pytest.fixture
def inputs():
    manager = InputManager()
    manager.touch.show(True)
    return manager


def frame(inputs, *events):
    for event in events:
        inputs.handle_event(event)
    inputs.update(Keys())
    return inputs.state_for(inputs.touch)


# --- The buttons ---------------------------------------------------------------------

@pytest.mark.parametrize("action", touch.BUTTONS)
def test_the_middle_of_a_button_presses_it(action):
    assert touch.button_at(spot(action)) == action


def test_near_misses_and_the_bars_beside_the_picture_count():
    x, y = spot("attack")
    assert touch.button_at((x - 52 - 15, y)) == "attack"
    x, y = spot("jump")
    assert touch.button_at((W + 60, y)) == "jump"    # right of the picture
    assert touch.button_at((-60, spot("left")[1])) == "left"
    assert touch.button_at((W / 2, H / 2)) is None


def test_with_four_players_pause_makes_room_for_their_panels():
    assert touch.button_at(touch.CROWDED_PAUSE, crowded=True) == "pause"
    assert touch.button_at(spot("pause"), crowded=True) is None


def test_two_thumbs_run_and_jump_at_once(inputs):
    state = frame(inputs, finger(pygame.FINGERDOWN, spot("right"), 1), finger(pygame.FINGERDOWN, spot("jump"), 2))
    assert state.held == {"right", "jump"} and state.pressed == {"right", "jump"}
    state = frame(inputs, finger(pygame.FINGERUP, spot("jump"), 2))
    assert state.held == {"right"} and state.released == {"jump"}


def test_sliding_the_thumb_turns_around(inputs):
    frame(inputs, finger(pygame.FINGERDOWN, spot("right")))
    assert frame(inputs, finger(pygame.FINGERMOTION, spot("left"))).move_x == -1


def test_a_tap_shorter_than_a_frame_still_counts_once(inputs):
    state = frame(inputs, finger(pygame.FINGERDOWN, spot("attack")), finger(pygame.FINGERUP, spot("attack")))
    assert "attack" in state.pressed
    assert "attack" in frame(inputs).released
    assert not frame(inputs).held


def test_buttons_do_nothing_while_hidden(inputs):
    inputs.touch.show(False)
    assert not frame(inputs, finger(pygame.FINGERDOWN, spot("jump"))).held


# --- A whole game by finger -------------------------------------------------------------

class Phone:
    """Runs the real Game and taps it the way a phone does: every first
    finger also arrives as a mouse click."""

    def __init__(self):
        self.game = Game()
        self.frame()

    def frame(self, *events):
        for event in events:
            pygame.event.post(event)
        self.game.step(1 / 60)
        return self.game.scene

    def tap(self, pos):
        self.frame(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos, touch=True), finger(pygame.FINGERDOWN, pos))
        self.frame(finger(pygame.FINGERUP, pos))
        return self.frame()

    def tap_prompt(self, action):
        return self.tap(next(rect.center for rect, a in self.game.scene.footer._rects if a == action))


def start_level(phone):
    scene = phone.tap(phone.game.scene.menu.rects[0].center)
    assert isinstance(scene, HeroSelectScene)
    phone.tap(scene.card_rects[2].center)
    assert [s.device for s in scene.slots] == [phone.game.inputs.touch] and scene.slots[0].locked
    return phone.tap_prompt("confirm")


def test_from_the_title_to_running_through_a_level():
    phone = Phone()
    play = start_level(phone)
    assert isinstance(play, PlayScene) and play.party[0].hero_def.name == "Juniper"
    assert phone.game.inputs.touch.showing
    for _ in range(30):
        phone.frame()
    x = play.world.heroes[0].position.x
    phone.frame(finger(pygame.FINGERDOWN, spot("right")))
    for _ in range(20):
        phone.frame()
    assert play.world.heroes[0].position.x > x + 20


def test_pause_and_resume_by_finger():
    phone = Phone()
    play = start_level(phone)
    paused = phone.tap(spot("pause"))
    assert isinstance(paused, PauseScene) and not phone.game.inputs.touch.showing
    assert phone.tap(paused.menu.rects[0].center) is play
    assert phone.game.inputs.touch.showing


def test_leaving_the_app_pauses_and_lets_go_of_every_button():
    phone = Phone()
    start_level(phone)
    phone.frame(finger(pygame.FINGERDOWN, spot("right")))
    assert isinstance(phone.frame(pygame.event.Event(pygame.WINDOWHIDDEN)), PauseScene)
    phone.tap(phone.game.scene.menu.rects[0].center)
    assert not phone.game.inputs.state_for(phone.game.inputs.touch).held


def test_keyboard_players_never_see_the_buttons():
    game = Game()
    game._switch(PlayScene([Player(game.inputs.arrows, HEROES[0])]))
    assert not game.inputs.touch.showing


def test_prompts_follow_the_finger_and_the_real_mouse():
    phone = Phone()
    inputs = phone.game.inputs
    phone.tap((5, 300))
    assert inputs.last_device is inputs.touch
    assert phone.game.scene.footer._rects == []   # you tap the menu itself
    phone.frame(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(5, 300), touch=False))
    assert inputs.last_device is inputs.arrows
    assert isinstance(phone.game.scene, TitleScene) and phone.game.scene.footer._rects


def test_a_gamepad_friend_can_join_a_touch_player():
    """Four heroes with one on touch: everything draws and runs."""
    game = Phone().game
    devices = [game.inputs.arrows, game.inputs.wasd, game.inputs.touch, None]
    game._switch(PlayScene([Player(d, h) for d, h in zip(devices, HEROES)]))
    assert game.inputs.touch.showing and game.inputs.touch.crowded
    pygame.event.post(finger(pygame.FINGERDOWN, spot("right")))
    for _ in range(5):
        game.step(1 / 60)
    assert game.scene.touch_held == {"right"}
