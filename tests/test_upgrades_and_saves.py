"""Hero upgrades (upgrades.py), saved progress (save.py) and their screens.

conftest.py gives every test a blank save kept in memory, so nothing here
touches the real save file.
"""

import sys
import types

import pygame
import pytest

from polycule_panic import art, save, upgrades
from polycule_panic.campaign import LEVELS
from polycule_panic.entities.weapons import Bow
from polycule_panic.heroes import HEROES
from polycule_panic.level import parse_level
from polycule_panic.menus import TitleScene
from polycule_panic.scenes import Player, PlayScene, VictoryScene
from polycule_panic.upgrade_screen import UpgradeScene
from polycule_panic.world import World
from tests.test_coop_and_menus import Driver
from tests.test_gameplay import FLAT_ARENA, arena_with_imp, hero_def, run


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    art._font.cache_clear()  # fonts from an earlier pygame.init() are dead
    yield
    pygame.quit()


def owning(**tiers):
    """A Progress with the given tiers bought, e.g. owning(wren_weapon=2)."""
    progress = save.Progress()
    for name, tier in tiers.items():
        hero_key, track = name.split("_")
        progress.set_tier(hero_key, track, tier)
    return progress


# --- Saving and loading ------------------------------------------------------

def test_progress_survives_a_round_trip():
    progress = owning(wren_weapon=1, rook_super=2)
    progress.letters = 7
    progress.cleared["garden_of_thorns"] = 2
    again = save.Progress.from_json(progress.to_json())
    assert again == progress


def test_old_or_partial_saves_fill_in_defaults():
    assert save.Progress.from_json('{"letters": 4}') == save.Progress(letters=4)
    weird = save.Progress.from_json('{"letters": "lots", "cleared": [], "upgrades": {"bram": {"weapon": "x"}}}')
    assert weird.letters == 0 and weird.cleared == {} and weird.tier("bram", "weapon") == 0


def test_a_broken_save_starts_fresh_instead_of_crashing():
    save.use_storage(save.MemoryStorage("{not json"))
    assert save.progress() == save.Progress()


def test_writes_go_to_the_storage_and_load_back():
    storage = save.MemoryStorage()
    save.use_storage(storage)
    save.progress().letters = 5
    assert save.write()
    save.use_storage(storage)  # forget the cached copy, read it again
    assert save.progress().letters == 5


def test_file_storage_on_the_desktop(tmp_path):
    path = tmp_path / "nested" / "save.json"
    save.use_storage(save.FileStorage(path))
    save.progress().letters = 3
    save.write()
    assert path.exists() and not path.with_suffix(".tmp").exists()
    save.use_storage(save.FileStorage(path))
    assert save.progress().letters == 3

    path.write_text("garbage", encoding="utf-8")
    save.use_storage(save.FileStorage(path))
    assert save.progress().letters == 0
    assert path.with_suffix(".json.bad").exists()  # the broken save is kept, not lost


def test_save_path_can_be_overridden(monkeypatch, tmp_path):
    monkeypatch.setenv("POLYCULE_PANIC_SAVE", str(tmp_path / "mine.json"))
    assert save.default_save_path() == tmp_path / "mine.json"


class FakeLocalStorage:
    def __init__(self):
        self.items = {}

    def getItem(self, key):  # noqa: N802 (JavaScript names)
        return self.items.get(key)

    def setItem(self, key, value):  # noqa: N802
        self.items[key] = value


def test_browser_saves_go_to_local_storage(monkeypatch):
    """In pygbag, platform.window is the browser's window object."""
    local = FakeLocalStorage()
    fake_platform = types.SimpleNamespace(window=types.SimpleNamespace(localStorage=local))
    monkeypatch.setitem(sys.modules, "platform", fake_platform)
    monkeypatch.setattr(save, "IS_WEB", True)

    storage = save.default_storage()
    assert isinstance(storage, save.WebStorage)
    save.use_storage(storage)
    assert save.progress() == save.Progress()  # nothing saved yet
    save.progress().letters = 9
    save.write()
    assert '"letters": 9' in local.items[save.WEB_KEY]
    save.use_storage(save.WebStorage())
    assert save.progress().letters == 9


def test_browser_without_local_storage_still_plays(monkeypatch):
    monkeypatch.setitem(sys.modules, "platform", types.SimpleNamespace())  # no window
    monkeypatch.setattr(save, "IS_WEB", True)
    assert isinstance(save.default_storage(), save.MemoryStorage)


def test_reset_wipes_progress():
    save.progress().letters = 5
    save.reset()
    assert save.progress().letters == 0


# --- Earning and spending love letters ---------------------------------------

def test_first_clear_pays_more_than_replays_and_no_falls_is_a_bonus():
    progress = save.Progress()
    first = upgrades.award_clear("garden_of_thorns", falls=2, progress=progress)
    again = upgrades.award_clear("garden_of_thorns", falls=0, progress=progress)
    assert first == upgrades.LETTERS_FIRST_CLEAR
    assert again == upgrades.LETTERS_REPLAY + upgrades.LETTERS_NO_FALLS
    assert progress.letters == first + again
    assert progress.cleared["garden_of_thorns"] == 2


def test_buying_spends_letters_and_stops_at_the_last_tier():
    progress = save.Progress()
    assert not upgrades.buy("wren", "weapon", progress)  # broke
    progress.letters = 100
    assert upgrades.buy("wren", "weapon", progress)
    assert upgrades.buy("wren", "weapon", progress)
    assert not upgrades.buy("wren", "weapon", progress)  # maxed out
    assert progress.tier("wren", "weapon") == 2
    spent = sum(t.cost for t in upgrades.tiers("wren", "weapon"))
    assert progress.letters == 100 - spent
    assert upgrades.next_tier("wren", "weapon", progress) is None


def test_every_hero_has_both_tracks():
    for hero in HEROES:
        for track in upgrades.TRACKS:
            assert len(upgrades.tiers(hero.key, track)) == 2, (hero.name, track)


# --- What the upgrades do ----------------------------------------------------

def test_no_upgrades_leaves_heroes_untouched():
    for hero in HEROES:
        assert upgrades.apply(hero, save.Progress()) is hero


@pytest.mark.parametrize("hero", HEROES, ids=lambda h: h.name)
def test_fully_upgraded_heroes_still_play(hero):
    maxed = owning(**{f"{hero.key}_weapon": 2, f"{hero.key}_super": 2})
    upgraded = upgrades.apply(hero, maxed)
    world = World(arena_with_imp(10), upgraded)
    run(world, 20)
    run(world, 30, pressed_first={"attack"})
    world.hero.special_meter = 1.0
    run(world, 90, pressed_first={"special"})
    assert world.hero.special_meter == 0


def test_weapon_tiers_change_the_weapon():
    wren = hero_def("Wren")
    plain = wren.make_weapon()
    tier1 = upgrades.apply(wren, owning(wren_weapon=1)).make_weapon()
    tier2 = upgrades.apply(wren, owning(wren_weapon=2)).make_weapon()
    assert isinstance(tier1, Bow)
    assert tier1.CHARGE_TIME < plain.CHARGE_TIME and tier1.damage_bonus == 0
    assert tier2.CHARGE_TIME < plain.CHARGE_TIME and tier2.damage_bonus == 1
    assert Bow.CHARGE_TIME == plain.CHARGE_TIME  # the class itself is untouched

    rook = upgrades.apply(hero_def("Rook"), owning(rook_weapon=2)).make_weapon()
    assert rook.reach > hero_def("Rook").make_weapon().reach
    assert rook.damage == hero_def("Rook").make_weapon().damage + 1


def test_upgraded_arrows_hit_harder():
    world = World(parse_level(FLAT_ARENA), upgrades.apply(hero_def("Wren"), owning(wren_weapon=2)))
    run(world, 20)
    run(world, 2, held={"attack"}, pressed_first={"attack"})
    run(world, 1)  # let go: tap shot
    assert world.projectiles and world.projectiles[0].damage == 2


def test_quick_charge_fills_the_meter_faster():
    plain = World(arena_with_imp(6), hero_def("Rook"))
    fast = World(arena_with_imp(6), upgrades.apply(hero_def("Rook"), owning(rook_super=1)))
    for world in (plain, fast):
        world.hero.gain_special(5)
    assert fast.hero.special_meter == pytest.approx(plain.hero.special_meter * upgrades.SUPER_FAST_METER)


def test_stronger_cuteness_overflow_heals_two_and_fires_more_hearts():
    plain = World(parse_level(FLAT_ARENA), hero_def("Juniper"))
    strong = World(parse_level(FLAT_ARENA), upgrades.apply(hero_def("Juniper"), owning(juniper_super=2)))
    for world in (plain, strong):
        run(world, 20)
        world.hero.hp = 1
        world.hero.special_meter = 1.0
        run(world, 1, pressed_first={"special"})
    assert plain.hero.hp == 2 and strong.hero.hp == 3
    assert len(strong.projectiles) > len(plain.projectiles)


def test_stronger_blast_is_bigger_and_hits_harder():
    plain = World(arena_with_imp(12), hero_def("Rook"))
    strong = World(arena_with_imp(12), upgrades.apply(hero_def("Rook"), owning(rook_super=2)))
    for world in (plain, strong):
        run(world, 20)
        world.hero.special_meter = 1.0
        run(world, 1, pressed_first={"special"})
    assert strong.effects[-1].size > plain.effects[-1].size
    assert strong.effects[-1].damage > plain.effects[-1].damage


# --- In the game ---------------------------------------------------------------

def test_play_scene_uses_the_saved_upgrades():
    save.progress().set_tier("bram", "weapon", 2)
    play = PlayScene([Player(None, hero_def("Bram"))])
    assert play.world.hero.weapon.damage == hero_def("Bram").make_weapon().damage + 1
    assert play.party[0].hero_def is hero_def("Bram")  # the lobby still sees the plain hero


def test_winning_a_level_pays_letters_and_saves():
    storage = save.MemoryStorage()
    save.use_storage(storage)
    play = PlayScene(HEROES[0])
    victory = VictoryScene(play.world, play.info, play.party)
    assert victory.letters_earned >= upgrades.LETTERS_FIRST_CLEAR
    assert save.progress().cleared == {LEVELS[0].file: 1}
    save.use_storage(storage)
    assert save.progress().letters == victory.letters_earned  # it really was written


def test_title_menu_opens_the_upgrades_screen():
    d = Driver(TitleScene())
    for _ in range(d.scene.menu.options.index("Upgrades")):
        d.tap(pygame.K_DOWN)
    assert isinstance(d.tap(pygame.K_z), UpgradeScene)
    for _ in range(30):
        d.frame()
    assert isinstance(d.tap(pygame.K_ESCAPE), TitleScene)


def test_buying_on_the_upgrades_screen():
    save.progress().letters = 2
    d = Driver(UpgradeScene())
    for _ in range(30):
        d.frame()
    d.tap(pygame.K_RIGHT)   # Bram
    d.tap(pygame.K_z)       # buy weapon tier 1 (costs 2)
    assert save.progress().tier("bram", "weapon") == 1
    assert save.progress().letters == 0
    d.tap(pygame.K_DOWN)    # superpower track
    d.tap(pygame.K_z)       # can't afford it
    assert save.progress().tier("bram", "super") == 0
    assert "more love letter" in d.scene.message
    d.scene.draw(pygame.Surface((960, 540)))  # the screen draws without errors


def test_victory_screen_opens_upgrades_and_comes_back():
    play = PlayScene(HEROES[0])
    victory = VictoryScene(play.world, play.info, play.party)
    d = Driver(victory)
    for _ in range(60):
        d.frame()
    shop = d.tap(pygame.K_c)  # superpower key
    assert isinstance(shop, UpgradeScene)
    for _ in range(30):
        d.frame()
    assert d.tap(pygame.K_ESCAPE) is victory
    victory.draw(pygame.Surface((960, 540)))
