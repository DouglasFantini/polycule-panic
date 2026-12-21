"""The audio hooks: names are registered, nothing crashes, the game fires them.

We can't listen in a test, so audio.recent records every sound the game
asked for. The tests check that list instead.
"""

import io
import re
import wave
from pathlib import Path

import pygame
import pytest

from polycule_panic import audio
from polycule_panic.heroes import HEROES
from polycule_panic.level import parse_level
from polycule_panic.world import World

from test_gameplay import FLAT_ARENA, arena_with_imp, hero_def, run

PACKAGE = Path(audio.__file__).parent


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    audio.reset()
    yield
    audio.reset()
    pygame.quit()


def test_every_hook_in_the_code_is_registered():
    """A typo like audio.play("jupm") would be silent forever, so catch it here."""
    used_sounds, used_music = set(), set()
    for path in PACKAGE.rglob("*.py"):
        if path.name == "audio.py":
            continue  # its docstring has example names
        source = path.read_text()
        used_sounds |= set(re.findall(r'audio\.play\("(\w+)"', source))
        used_sounds |= set(re.findall(r'sound="(\w+)"', source))
        used_music |= set(re.findall(r'audio\.play_music\("(\w+)"', source))
        used_music |= set(re.findall(r'MUSIC = "(\w+)"', source))
    assert used_sounds, "the regex found no hooks at all"
    assert used_sounds - set(audio.SOUNDS) == set()
    assert used_music - set(audio.MUSIC) == set()


def test_every_level_has_a_music_entry():
    levels = Path(__file__).parent.parent / "levels"
    for level in levels.glob("*.txt"):
        assert level.stem in audio.MUSIC, f"add '{level.stem}' to MUSIC in audio.py"


@pytest.mark.parametrize("name", sorted(audio.PLACEHOLDERS))
def test_placeholders_are_valid_wav_files(name):
    data = audio._synth(audio.PLACEHOLDERS[name])
    with wave.open(io.BytesIO(data)) as wav:
        assert wav.getnframes() > 0
        assert wav.getsampwidth() == 2


def test_sounds_without_files_still_load_as_placeholders():
    if pygame.mixer.get_init() is None:
        pytest.skip("no audio device here")
    for name in audio.SOUNDS:
        if name in audio.PLACEHOLDERS:
            assert audio._load(name) is not None, name


def test_missing_and_unknown_sounds_do_not_crash():
    audio.play("jump")
    audio.play("not_a_real_sound")
    audio.play_music("garden_of_thorns")  # no music files yet: just quiet
    audio.stop_music()
    assert list(audio.recent) == ["jump", "music:garden_of_thorns"]


def test_no_mixer_is_fine():
    pygame.mixer.quit()
    audio.play("jump")
    audio.play_music("title")
    audio.toggle_mute()
    assert "jump" in audio.recent


def test_asking_for_the_same_music_twice_does_not_restart_it():
    audio.play_music("title")
    audio.play_music("title")
    assert list(audio.recent).count("music:title") == 1


def test_mute_toggles():
    assert audio.toggle_mute() is True
    assert audio.is_muted()
    assert audio.toggle_mute() is False


def test_jumping_plays_jump():
    world = World(parse_level(FLAT_ARENA), HEROES[0])
    run(world, 20)  # settle on the ground
    audio.recent.clear()
    run(world, 5, held={"jump"}, pressed_first={"jump"})
    assert "jump" in audio.recent


def test_hitting_and_beating_an_enemy_plays_sounds():
    world = World(arena_with_imp(8), hero_def("Rook"))
    run(world, 20)
    for _ in range(12):  # same as test_every_hero_can_defeat_an_imp
        run(world, 40, pressed_first={"attack"})
        if world.cleared:
            break
    assert "sword_swing" in audio.recent
    assert "enemy_hit" in audio.recent
    assert "enemy_defeat" in audio.recent
