"""Local co-op (up to 4 heroes in one World) and the menu flow.

The World tests drive several heroes with one ActionState each. The menu
tests press fake keys through a real InputManager, the way Game.step does.
"""

import pygame
import pytest

from polycule_panic import settings
from polycule_panic.campaign import LEVELS
from polycule_panic.game import Game
from polycule_panic.heroes import HEROES
from polycule_panic.input import PAD_A, PAD_B, ActionState, GamepadDevice, InputManager, looks_like_gamepad
from polycule_panic.level import parse_level
from polycule_panic.menus import GameOverScene, PauseScene, TitleScene
from polycule_panic.scenes import HeroSelectScene, Player, PlayScene, VictoryScene
from polycule_panic.world import World
from tests.test_gameplay import DT, FLAT_ARENA, arena_with_imp, hero_def
from tests.test_superpowers_and_boss import BOSS_LEVEL

PIT_LEVEL = """
X........................X
X........................X
XP.......................X
XXXXXXX......XXXXXXXXXXXXX
"""


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


def run_team(world, frames, *held_per_player):
    """Like tests.test_gameplay.run, but one set of held actions per player."""
    for _ in range(frames):
        previous = getattr(world, "_team_keys", [set() for _ in world.heroes])
        now = [set(h) for h in held_per_player] + [set()] * (len(world.heroes) - len(held_per_player))
        world.update(DT, [ActionState(held=n, pressed=n - p, released=p - n) for n, p in zip(now, previous)])
        world._team_keys = now


# --- Co-op in the World -----------------------------------------------------

def test_four_heroes_spawn_and_land():
    world = World(parse_level(FLAT_ARENA), HEROES)
    run_team(world, 60)
    assert len(world.heroes) == 4
    assert all(h.on_ground for h in world.heroes)


def test_each_player_controls_their_own_hero():
    world = World(parse_level(FLAT_ARENA), HEROES[:2])
    run_team(world, 30)
    x0, x1 = world.heroes[0].position.x, world.heroes[1].position.x
    run_team(world, 20, {"right"}, set())
    assert world.heroes[0].position.x > x0 + 50
    assert abs(world.heroes[1].position.x - x1) < 1


def test_meter_fills_for_the_hero_who_landed_the_hit():
    world = World(arena_with_imp(8), [hero_def("Rook"), hero_def("Bram")])
    run_team(world, 20)
    for _ in range(12):
        run_team(world, 1, {"attack"})
        run_team(world, 39)
        if world.cleared:
            break
    assert world.cleared
    assert world.heroes[0].special_meter > 0
    assert world.heroes[1].special_meter == 0


def test_heroes_cannot_leave_the_screen_without_each_other():
    wide = "\n".join(row[:-1] + "." * 60 + "X" for row in FLAT_ARENA.strip().splitlines()[:-1])
    wide += "\n" + "X" * (len(FLAT_ARENA.strip().splitlines()[0]) + 60)
    world = World(parse_level(wide), HEROES[:2])
    run_team(world, 60 * 5, {"right"}, set())
    gap = world.heroes[0].position.x - world.heroes[1].position.x
    assert gap < settings.SCREEN_WIDTH


def test_lives_are_shared_and_running_out_is_game_over():
    world = World(parse_level(PIT_LEVEL), HEROES[0])
    start = world.lives
    for _ in range(start + 1):
        for _ in range(240):
            run_team(world, 1, {"right"})
            if world.game_over or world.falls and world.lives < start:
                break
        start = world.lives
        if world.game_over:
            break
    assert world.lives == 0
    assert world.game_over


def test_one_hero_out_does_not_end_the_game():
    world = World(parse_level(FLAT_ARENA), HEROES[:2])
    world.lives = 0
    world.respawn_hero(1)
    assert 1 in world.out and not world.game_over
    run_team(world, 30, {"right"})  # still runs fine with one hero out
    assert world.active_heroes == [world.heroes[0]]


def test_boss_gate_pulls_the_whole_team_into_the_arena():
    world = World(parse_level(BOSS_LEVEL), HEROES[:2])
    for _ in range(240):
        run_team(world, 1, {"right"}, set())
        if world.gate_closed:
            break
    assert world.gate_closed
    assert all(h.rect.left > world.gate.right for h in world.heroes)


def test_enemies_chase_the_nearest_hero():
    world = World(parse_level(FLAT_ARENA), HEROES[:2])
    world.heroes[1].teleport((600, 100))
    assert world.nearest_hero((620, 100)) is world.heroes[1]
    assert world.nearest_hero((60, 100)) is world.heroes[0]


# --- Menus -------------------------------------------------------------------

class Keys:
    """Stands in for pygame.key.get_pressed(): keys[k] is True if k is down."""

    def __init__(self, down=()):
        self.down = set(down)

    def __getitem__(self, key):
        return key in self.down


class Driver:
    """Feeds key presses to a scene, one frame at a time."""

    def __init__(self, scene):
        self.inputs = InputManager()
        self.scene = scene

    def frame(self, *keys):
        self.inputs.update(Keys(keys))
        nxt = self.scene.update(DT, self.inputs)
        if nxt is not None:
            self.scene = nxt
        return self.scene

    def tap(self, *keys):
        self.frame(*keys)
        return self.frame()


def test_title_to_two_player_game_and_pause():
    d = Driver(TitleScene())
    assert isinstance(d.tap(pygame.K_z), HeroSelectScene)

    d.tap(pygame.K_z)                     # P1 joins on the arrows half
    d.tap(pygame.K_j)                     # P2 joins on the WASD half
    lobby = d.scene
    assert len(lobby.slots) == 2
    d.tap(pygame.K_z)                     # P1 locks Wren
    d.tap(pygame.K_j)                     # P2 points at Wren too: refused
    assert not lobby.slots[1].locked
    d.tap(pygame.K_d)                     # P2 moves to Bram
    d.tap(pygame.K_j)                     # and locks
    assert lobby.slots[1].locked
    play = d.tap(pygame.K_z)              # everyone ready: start
    assert isinstance(play, PlayScene)
    assert [p.hero_def.name for p in play.party] == ["Wren", "Bram"]
    assert len(play.world.heroes) == 2

    assert isinstance(d.tap(pygame.K_ESCAPE), PauseScene)
    assert d.tap(pygame.K_ESCAPE) is play  # Esc again resumes


def test_pause_menu_restart_and_title():
    play = PlayScene(HEROES[0])
    d = Driver(PauseScene(play))
    d.tap(pygame.K_DOWN)
    restarted = d.tap(pygame.K_z)
    assert isinstance(restarted, PlayScene) and restarted is not play

    d = Driver(PauseScene(play))
    for _ in range(d.scene.menu.options.index("Title screen")):
        d.tap(pygame.K_DOWN)
    assert isinstance(d.tap(pygame.K_z), TitleScene)


def test_back_from_empty_lobby_goes_to_title():
    d = Driver(HeroSelectScene(InputManager()))
    assert isinstance(d.tap(pygame.K_ESCAPE), TitleScene)


def test_solo_keyboard_player_can_use_both_layouts():
    d = Driver(TitleScene())
    play = PlayScene([Player(d.inputs.arrows, HEROES[0])])
    d.scene = play
    d.frame()
    for _ in range(30):
        d.frame()
    x = play.world.hero.position.x
    for _ in range(20):
        d.frame(pygame.K_d)   # WASD, although P1 joined on the arrows
    assert play.world.hero.position.x > x + 50


def test_game_over_screen_offers_a_retry():
    play = PlayScene(HEROES[0])
    play.world.out.add(0)
    d = Driver(play)
    over = d.frame()
    assert isinstance(over, GameOverScene)
    for _ in range(60):
        d.frame()
    assert isinstance(d.tap(pygame.K_z), PlayScene)


def test_victory_keeps_the_whole_party_for_the_next_level():
    play = PlayScene([Player(None, HEROES[2]), Player(None, HEROES[0])])
    d = Driver(VictoryScene(play.world, play.info, play.party))
    for _ in range(60):
        d.frame()
    following = d.tap(pygame.K_z)
    assert isinstance(following, PlayScene) and following.level_name != play.level_name
    assert [p.hero_def.name for p in following.party] == ["Juniper", "Wren"]


def test_after_the_last_level_victory_plays_the_ending():
    from polycule_panic.ending import EndingScene

    play = PlayScene(HEROES[2], LEVELS[-1].file)
    d = Driver(VictoryScene(play.world, play.info, play.party))
    for _ in range(60):
        d.frame()
    assert isinstance(d.tap(pygame.K_z), EndingScene)


class FakeJoystick:
    def __init__(self, instance_id=0, name="Xbox 360 Controller", buttons=11, hats=1, guid="xbox"):
        self.buttons = set()
        self.axes = [0.0, 0.0]
        self.hat = (0, 0)
        self.instance_id = instance_id
        self.name, self.num_buttons, self.num_hats, self.guid = name, buttons, hats, guid

    def get_name(self):
        return self.name

    def get_guid(self):
        return self.guid

    def get_id(self):
        return 99  # not a real device index, so SDL's gamepad list says no

    def get_instance_id(self):
        return self.instance_id

    def get_numbuttons(self):
        return self.num_buttons

    def get_button(self, i):
        return i in self.buttons

    def get_numaxes(self):
        return 2

    def get_axis(self, i):
        return self.axes[i]

    def get_numhats(self):
        return self.num_hats

    def get_hat(self, i):
        return self.hat


def test_gamepad_maps_buttons_stick_and_dpad():
    stick = FakeJoystick()
    pad = GamepadDevice(stick)
    stick.buttons = {0}
    stick.axes = [-0.9, 0.0]
    assert pad.read(None) >= {"jump", "left"}
    stick.buttons, stick.axes, stick.hat = {2}, [0.0, 0.0], (1, 0)
    assert pad.read(None) == {"attack", "right"}
    pad.disconnect()
    assert pad.read(None) == set()


def test_a_gamepad_can_join_the_lobby():
    inputs = InputManager()
    stick = FakeJoystick(instance_id=3)
    pad = GamepadDevice(stick)
    inputs.gamepads[pad.instance_id] = pad
    lobby = HeroSelectScene(inputs)
    stick.buttons = {0}
    inputs.update(Keys())
    lobby.update(DT, inputs)
    assert lobby.slots and lobby.slots[0].device is pad


def test_game_runs_a_few_frames_from_the_title():
    game = Game()
    for _ in range(5):
        game.step(DT)
    assert isinstance(game.scene, TitleScene)


def test_hitstop_replays_each_players_own_presses():
    world = World(parse_level(FLAT_ARENA), HEROES[:2])
    run_team(world, 30)
    world.hitstop(0.05)
    world.update(DT, [ActionState(held={"jump"}, pressed={"jump"}), ActionState()])
    world.hitstop_timer = 0
    y0, y1 = world.heroes[0].position.y, world.heroes[1].position.y
    run_team(world, 10, {"jump"}, set())
    assert world.heroes[0].position.y < y0 - 20   # P1's jump survived the freeze
    assert abs(world.heroes[1].position.y - y1) < 2


def test_coop_runs_on_every_level():
    for info in LEVELS:
        play = PlayScene([Player(None, h) for h in HEROES], info.file)
        for _ in range(60):
            play.world.update(DT, [ActionState()] * 4)
        assert all(h.on_ground for h in play.world.heroes), info.file


def _with_pad(stick=None):
    inputs = InputManager()
    stick = stick or FakeJoystick()
    pad = inputs.add_gamepad(stick)
    return inputs, stick, pad


def _press(inputs, stick, scene, buttons):
    stick.buttons = set(buttons)
    inputs.update(Keys())
    result = scene.update(DT, inputs)
    stick.buttons = set()
    inputs.update(Keys())
    return result


def test_gamepad_b_goes_back_instead_of_picking():
    inputs, stick, pad = _with_pad()
    title = TitleScene()
    assert _press(inputs, stick, title, {PAD_B}) is None   # B doesn't pick "Play"
    lobby = HeroSelectScene(inputs)
    _press(inputs, stick, lobby, {PAD_A})                   # join
    assert len(lobby.slots) == 1
    _press(inputs, stick, lobby, {PAD_B})                   # B leaves again
    assert lobby.slots == []


def test_gamepad_b_unlocks_a_locked_hero():
    inputs, stick, pad = _with_pad()
    lobby = HeroSelectScene(inputs)
    _press(inputs, stick, lobby, {PAD_A})
    _press(inputs, stick, lobby, {PAD_A})
    assert lobby.slots[0].locked
    _press(inputs, stick, lobby, {PAD_B})
    assert not lobby.slots[0].locked and len(lobby.slots) == 1


def test_3d_mice_and_odd_joysticks_are_not_gamepads():
    assert looks_like_gamepad(FakeJoystick())
    assert not looks_like_gamepad(FakeJoystick(name="SpaceMouse Pro Wireless", buttons=32, hats=0))
    assert not looks_like_gamepad(FakeJoystick(name="3Dconnexion KMJ Emulator", buttons=4, hats=1))


def test_replugged_gamepad_keeps_its_player():
    inputs, stick, pad = _with_pad()
    inputs.handle_event(pygame.event.Event(pygame.JOYDEVICEREMOVED, instance_id=pad.instance_id))
    assert not pad.connected
    new_stick = FakeJoystick(instance_id=7)
    assert inputs.add_gamepad(new_stick) is pad
    assert pad.connected and pad.instance_id == 7


def test_unplugging_mid_level_pauses_once_and_escape_pauses_a_pad_game():
    inputs, stick, pad = _with_pad()
    play = PlayScene([Player(pad, HEROES[0])])
    inputs.update(Keys())
    assert play.update(DT, inputs) is None
    inputs.handle_event(pygame.event.Event(pygame.JOYDEVICEREMOVED, instance_id=pad.instance_id))
    inputs.update(Keys())
    paused = play.update(DT, inputs)
    assert isinstance(paused, PauseScene) and paused.reason
    inputs.update(Keys())
    assert play.update(DT, inputs) is None      # resuming doesn't pause again
    inputs.update(Keys([pygame.K_ESCAPE]))
    assert isinstance(play.update(DT, inputs), PauseScene)
