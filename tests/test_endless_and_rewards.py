"""Endless Panic, stray letters, medals, options, continuing and signposts."""

import pygame
import pytest

from polycule_panic import art, backdrop, options, save, settings, upgrades, waves
from polycule_panic.campaign import ENDLESS, LEVELS
from polycule_panic.entities.pickups import Heart
from polycule_panic.heroes import HEROES
from polycule_panic.input import ActionState, InputManager
from polycule_panic.level import load_level
from polycule_panic.menus import ControlsScene, GameOverScene, OptionsScene, TitleScene
from polycule_panic.scenes import EndlessOverScene, HeroSelectScene, Player, PlayScene, VictoryScene
from polycule_panic.world import World
from tests.test_coop_and_menus import Driver
from tests.test_gameplay import run


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    art._font.cache_clear()
    yield
    save.use_storage(save.MemoryStorage())
    options.apply()   # back to the default volumes
    pygame.quit()


def endless_world(heroes=HEROES[0]):
    return World(load_level(waves.LEVEL), heroes, waves=waves.WaveDirector())


# --- Endless -------------------------------------------------------------------

def test_waves_follow_each_other_and_bosses_come_every_five():
    world = endless_world()
    lives = world.lives
    bosses = []
    rounds = waves.BOSS_EVERY * len(waves.BOSSES)
    for number in range(1, rounds + 1):
        world.waves.timer = 0
        run(world, 12)   # a beaten boss freezes the action for a moment first
        assert world.waves.wave == number
        if world.boss is not None:
            bosses.append(type(world.boss))
        beat_wave_in_progress(world)
    assert bosses == list(waves.BOSSES)
    assert world.waves.bosses_beaten == len(waves.BOSSES) and world.lives >= lives + len(waves.BOSSES)
    assert world.waves.waves_survived == rounds and not world.won


def beat_wave_in_progress(world):
    for _ in range(60 * 60):
        world.hero.hp = world.hero.hero_def.max_hp
        for enemy in world.enemies:
            enemy.hp = 0
        run(world, 1)
        if world.waves.state == "rest":
            return
    raise AssertionError("the wave never ended")


def test_later_waves_cost_more_and_more_players_mean_more_enemies():
    def price(wave, players):
        director = waves.WaveDirector()
        director.wave = wave
        return sum(waves.SHOP[kind][0] for kind in director.shop(players))

    assert price(1, 1) >= 1
    assert price(12, 1) > price(1, 1)
    assert price(12, 4) > price(12, 1)


def test_endless_saves_its_record_and_pays_for_bosses():
    play = PlayScene([Player(None, HEROES[0])], waves.LEVEL)
    play.world.waves.wave, play.world.waves.bosses_beaten = 6, 1
    play.update(1 / 60, InputManager())
    assert save.progress().endless_best == {"1": 6}
    assert save.progress().letters == upgrades.LETTERS_PER_ENDLESS_BOSS
    play.world.out = {0}
    over = play.update(1 / 60, InputManager())
    assert isinstance(over, EndlessOverScene) and over.record


@pytest.mark.parametrize("boss", waves.BOSSES)
def test_every_boss_fits_in_the_endless_arena(boss):
    """Nobody gets pushed into the floor or stuck under a platform."""
    world = endless_world()
    world.waves.wave = waves.BOSSES.index(boss) * waves.BOSS_EVERY + waves.BOSS_EVERY - 1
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


# --- Letters, medals, hearts ---------------------------------------------------

@pytest.mark.parametrize("info", LEVELS, ids=lambda i: i.file)
def test_every_level_has_three_letters_and_enough_sign_texts(info):
    level = load_level(info.file)
    assert len(level.notes) == 3
    assert len(level.signs) == len(info.signs)
    names = InputManager().arrows.button_names
    for sign in info.signs:
        assert "{" not in sign.format(**names)


def test_letters_and_medals_pay_once():
    clear = dict(falls=0, time=50.0, par_time=100, notes_found={0, 1}, notes_total=3)
    first = upgrades.record_clear("x", **clear)
    assert first.medals == first.new_medals == ["steady", "swift"]
    base = upgrades.LETTERS_FIRST_CLEAR + upgrades.LETTERS_NO_FALLS
    assert first.letters == save.progress().letters == base + 2 + 2

    clear.update(notes_found={2}, time=40.0)          # the last letter, another day
    second = upgrades.record_clear("x", **clear)
    assert second.new_medals == ["sweet"] and second.new_best_time
    assert second.letters == upgrades.LETTERS_REPLAY + upgrades.LETTERS_NO_FALLS + 1 + 1
    assert save.progress().best_times["x"] == 40.0


def test_new_save_fields_survive_a_round_trip_and_old_saves_still_load():
    p = save.Progress(letters=2, notes={"a": [0, 2]}, medals={"a": ["swift"]}, best_times={"a": 9.5},
                      endless_best={"4": 7}, options={"sfx": 3})
    assert save.Progress.from_json(p.to_json()) == p
    old = save.Progress.from_json('{"version": 1, "letters": 5, "cleared": {"a": 1}, "upgrades": {}}')
    assert old.letters == 5 and old.notes == {} and old.options == {}


def test_hearts_only_go_to_someone_who_needs_them():
    world = World(load_level(LEVELS[0].file), HEROES[0])
    heart = Heart(tuple(world.hero.position))
    world.pickups.append(heart)
    run(world, 2)
    assert not heart.taken
    world.hero.hp -= 1
    heart.pos = pygame.Vector2(world.hero.position)
    run(world, 2)
    assert heart.taken and world.hero.hp == world.hero.hero_def.max_hp


# --- Continue, options, screens ----------------------------------------------------

def test_continue_from_the_last_checkpoint():
    play = PlayScene([Player(None, HEROES[0])], LEVELS[1].file)
    play.world._reach_checkpoint(0)
    play.world.notes_found.add(1)
    play.world.falls, play.world.out = 5, {0}
    over = play.update(1 / 60, InputManager())
    assert isinstance(over, GameOverScene)
    d = Driver(over)
    for _ in range(60):
        d.frame()
    again = d.tap(pygame.K_z)
    assert isinstance(again, PlayScene)
    flag = again.world.level.checkpoints[0]
    assert abs(again.world.hero.position.x - flag.centerx) < 60
    assert again.world.falls == 5 and again.world.notes_found == {1}
    assert len(again.world.pickups) == 2


def test_options_change_the_settings_and_are_saved():
    d = Driver(OptionsScene())
    d.tap(pygame.K_LEFT)
    assert settings.SFX_VOLUME == pytest.approx(options.SFX_DEFAULT - 0.1)
    d.tap(pygame.K_ESCAPE)
    assert isinstance(d.scene, TitleScene)
    assert save.load(save._storage).options["sfx"] == options.DEFAULTS["sfx"] - 1


def test_erasing_progress_takes_two_presses():
    save.progress().letters = 9
    d = Driver(OptionsScene())
    for _ in range(d.scene.menu.options.index("Erase progress")):
        d.tap(pygame.K_DOWN)
    d.tap(pygame.K_z)
    assert save.progress().letters == 9
    d.tap(pygame.K_z)
    assert save.progress().letters == 0


def test_endless_is_on_the_title_menu():
    d = Driver(TitleScene())
    d.tap(pygame.K_DOWN)
    lobby = d.tap(pygame.K_z)
    assert isinstance(lobby, HeroSelectScene) and lobby.endless
    d.tap(pygame.K_z)
    d.tap(pygame.K_z)
    play = d.tap(pygame.K_z)
    assert isinstance(play, PlayScene) and play.world.waves is not None


def test_every_new_screen_and_backdrop_draws():
    surface = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    for info in (*LEVELS, ENDLESS):
        assert info.theme.backdrop in backdrop._SCENES
        play = PlayScene(list(Player(None, h) for h in HEROES), info.file)
        play.world.combo, play.world.combo_timer = 12, 2.0
        play.draw(surface)
        play.world.update(1 / 60, [ActionState()] * 4)
        play.draw(surface)
    VictoryScene(play.world, LEVELS[0], play.party).draw(surface)
    EndlessOverScene(play.world, play.party).draw(surface)
    OptionsScene().draw(surface)
    ControlsScene().draw(surface)
    HeroSelectScene(InputManager(), endless=True).draw(surface)
