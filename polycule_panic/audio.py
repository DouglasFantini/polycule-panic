"""Sound effects and music, played by NAME so real audio can drop in later.

Anywhere in the game you write

    audio.play("jump")            # a short sound effect
    audio.play_music("title")     # a looping music track

and this module looks for a file with that name:

    assets/sounds/jump.ogg        (sound effects)
    assets/music/title.ogg        (music)

If the file is there, it plays. If not:
- a sound effect plays a little generated placeholder beep (see
  PLACEHOLDERS at the bottom), so you can hear that the hook fires;
- music simply stays silent.
If there is no sound card at all (a test, a server), nothing plays and
nothing crashes. Audio must never be the reason the game stops.

Use .ogg files: they work on the desktop AND in the web build (pygbag).
.wav also works on the desktop. To add a new sound, add a line to SOUNDS
(and, if you like, a placeholder recipe), then call audio.play("name").

`audio.recent` remembers the last sounds asked for, playing or not, so
tests can check that "jump" happened without listening for it.
"""

from __future__ import annotations

import io
import math
import random
import struct
import sys
import tempfile
import time
from collections import deque
from pathlib import Path

import pygame

from polycule_panic import settings

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SOUNDS_DIR = ASSETS / "sounds"
MUSIC_DIR = ASSETS / "music"
EXTENSIONS = (".ogg", ".wav")

# --- Every hook in the game, with what it is for ----------------------------
# The names are the file names. assets/sounds/README.md lists them too.
SOUNDS: dict[str, str] = {
    # Heroes
    "jump": "a hero jumps",
    "land": "a hero lands after a fall",
    "hurt": "a hero takes a hit",
    "hero_down": "a hero falls in a pit or runs out of health",
    "special_ready": "the superpower meter just filled up",
    "dash": "a hero does a dodge dash",
    "dodge": "a dash goes right through an attack",
    "revive": "a hero who was out of lives comes back",
    "heart_pickup": "a hero picks up a heart",
    "note_found": "a stray love letter is found",
    # Weapons
    "sword_swing": "Rook's sword swing",
    "hammer_swing": "Bram's sledgehammer coming down",
    "bow_charged": "Wren's bow is fully drawn",
    "bow_shot": "Wren looses a quick arrow",
    "bow_shot_charged": "Wren looses a charged, piercing arrow",
    "pen_glyph": "Juniper writes a glyph",
    "deflect": "a swing bats an enemy shot back",
    # Superpowers
    "charming_gaze": "Wren's superpower",
    "white_flood": "Bram's superpower",
    "cuteness_overflow": "Juniper's superpower",
    "optimized_blast": "Rook's superpower: the crosshair appears",
    "blast_explode": "Rook's blast goes off",
    "team_up": "a teammate joins a team-up by firing their superpower too",
    "team_move": "a co-op team move goes off",
    # Enemies
    "enemy_hit": "an enemy is hurt",
    "enemy_defeat": "an enemy is beaten",
    "gossip_spit": "a gossip spits a rumour",
    "block": "a hit bounces off a gatekeeper's shield",
    "guard_break": "a gatekeeper's guard is smashed",
    "ghost_appear": "a ghoster fades in, about to lunge",
    "wave_start": "a new wave begins in Endless Panic",
    # Boss
    "gate_slam": "the arena gate closes behind the hero",
    "boss_roar": "the boss wakes up",
    "boss_charge": "the boss starts charging",
    "boss_crash": "the charging boss hits a wall",
    "boss_leap": "the boss jumps",
    "boss_land": "the boss lands, sending shockwaves",
    "boss_spit": "the boss spits a fan of eyes",
    "boss_enrage": "the boss is at half health and gets angry",
    "boss_defeat": "the boss is beaten",
    "sched_double_book": "Scheduling marks the BUSY lanes",
    "sched_blocks": "Scheduling's calendar blocks fall",
    "sched_ring": "Scheduling fires a ring of hour-orbs",
    "sched_vanish": "Scheduling fades out to reschedule",
    "sched_alarm": "Scheduling reappears with an alarm shockwave",
    "alarm_rattle": "an alarm clock enemy rattles before it hops",
    "comm_static": "Miscommunication sends static along the floor",
    "comm_mixed_up": "static hits a hero: left and right swap",
    "comm_bubble": "Miscommunication says something (a speech bubble appears)",
    "comm_answer": "a hero answers (hits) a speech bubble",
    "comm_wall": "Miscommunication sends a wall of text",
    "judge_spotlight": "Outside Judgment points a spotlight at a hero",
    "judge_glare": "the spotlight glares down",
    "judge_together": "heroes stand together in the spotlight and it shatters",
    "judge_label": "Outside Judgment throws a label",
    "judge_gavel": "Outside Judgment slams its gavel (a shockwave)",
    # The enemies and bosses from the second half of the story
    "clinger_calm": "a clinger calms down because you faced it",
    "bolter_throw": "a bolter throws an excuse",
    "bolter_spook": "a curious bolter gets scared again",
    "fixer_help": "a fixer shields another enemy",
    "fixer_burnout": "a fixer runs out of energy",
    "should_shake": "a SHOULD sign shakes, about to drop",
    "should_slam": "a SHOULD sign hits the floor",
    "should_flip": "a SHOULD sign flips to COULD",
    "tally_grow": "a tally counts something and grows",
    "tally_shrink": "a tally shrinks because the team shared",
    "trigger_fuse": "a trigger turns red, about to blow",
    "stonewall_up": "a stonewaller turns into a wall",
    "stonewall_open": "a stonewaller opens its door",
    "shiny": "a hero picks up a shiny new thing",
    "check_in": "two heroes who stood together heal",
    "floor_crack": "a crumbling floor starts to shake",
    "floor_fall": "a crumbling floor falls",
    "lamp_lit": "a hero reaches a new lamp in the dark",
    "half_waltz": "The Other Half starts to waltz",
    "half_taut": "the thread between the two halves is stretched tight",
    "half_snap": "the thread snaps",
    "half_heal": "the halves are together and heal each other",
    "half_tether": "a thread catches a hero",
    "tide_pull": "The Undertow pulls everyone in",
    "tide_push": "The Undertow pushes everyone away",
    "tide_open": "The Undertow trusts you: its lantern opens",
    "tale_rule": "The Narrator reads out a new rule",
    "tale_broken": "a hero breaks one of The Narrator's rules",
    "tale_ink": "The Narrator's ink falls",
    "page_turn": "the page turns: new rules",
    "score_coin": "The Scorekeeper throws receipts",
    "score_pan": "one of The Scorekeeper's pans slams down",
    "score_even": "the scales are level and the ledger opens",
    "argue_door": "The Same Old Argument slams a door",
    "argue_plates": "The Same Old Argument throws plates",
    "argue_steam": "the cracks in the floor burst open",
    "gold_mend": "a crack in the floor is mended with gold",
    "critic_speak": "The Inner Critic says something unkind",
    "critic_copy": "a shadow copies a hero's attack",
    "critic_kneel": "a shadow has no fight left in it",
    "hug": "a hero hugs their shadow",
    # Level and menus
    "checkpoint": "a checkpoint flag is reached",
    "menu_move": "moving between choices in a menu",
    "menu_select": "confirming a choice in a menu",
    "menu_back": "backing out of a choice (unlock a hero, leave the lobby)",
    "menu_denied": "a menu choice that can't be picked (not enough love letters)",
    "upgrade_bought": "an upgrade is bought on the upgrades screen",
    "player_join": "a new player joins on the hero select screen",
    "pause": "the game is paused or unpaused",
    "game_over": "the team is out of lives",
}

MUSIC: dict[str, str] = {
    "title": "title and hero select screens",
    "garden_of_thorns": "the first level",
    "clockwork_calendar": "the second level",
    "crossed_wires": "the fifth level",
    "court_of_opinion": "the ninth level",
    "boss_jealousy": "the Jealousy boss fight",
    "boss_scheduling": "the Scheduling boss fight",
    "boss_miscommunication": "the Miscommunication boss fight",
    "boss_outside_judgment": "the Outside Judgment boss fight",
    "honeymoon_suite": "the third level",
    "happily_ever_after": "the fourth level",
    "unfair_fair": "the sixth level",
    "stormy_harbour": "the seventh level",
    "house_with_cracks": "the eighth level",
    "hall_of_mirrors": "the tenth and last level",
    "boss_other_half": "The Other Half boss fight",
    "boss_undertow": "The Undertow boss fight",
    "boss_narrator": "The Narrator boss fight",
    "boss_scorekeeper": "The Scorekeeper boss fight",
    "boss_same_old_argument": "The Same Old Argument boss fight",
    "boss_inner_critic": "The Inner Critic boss fight (the finale)",
    "endless_arena": "Endless Panic, between bosses",
    "victory": "the win screen",
    "ending": "the ending, after the final boss",
}

SAME_SOUND_GAP = 0.04   # seconds: the same sound won't restart faster than this
recent: deque[str] = deque(maxlen=50)

_cache: dict[str, pygame.mixer.Sound | None] = {}
_last_played: dict[str, float] = {}
_current_music: str | None = None
_muted = False
_warned: set[str] = set()


# --- Sound effects ----------------------------------------------------------
def play(name: str) -> None:
    """Play the sound effect `name`. Safe to call anytime, anywhere."""
    if name not in SOUNDS:
        _warn_once(name, f"audio: unknown sound '{name}', add it to SOUNDS in audio.py")
        return
    recent.append(name)
    if _muted or not _mixer_ready():
        return
    now = time.monotonic()
    if now - _last_played.get(name, -1.0) < SAME_SOUND_GAP:
        return  # ten imps hit at once should not be ten times as loud
    _last_played[name] = now
    sound = _load(name)
    if sound is not None:
        sound.set_volume(settings.SFX_VOLUME)
        sound.play()


def _load(name: str) -> pygame.mixer.Sound | None:
    """Find the sound on disk, else build its placeholder. Cached either way."""
    if name not in _cache:
        sound = None
        path = _find(SOUNDS_DIR, name)
        try:
            if path is not None:
                sound = pygame.mixer.Sound(str(path))
            elif settings.PLACEHOLDER_SOUNDS and name in PLACEHOLDERS:
                sound = _placeholder_sound(name)
        except Exception as error:  # noqa: BLE001  any audio problem: carry on silently
            _warn_once(name, f"audio: could not load '{name}': {error}")
        _cache[name] = sound
    return _cache[name]


# --- Music ------------------------------------------------------------------
def play_music(name: str, fade_ms: int = 500) -> None:
    """Loop the music track `name`. Asking for the track already playing does nothing."""
    global _current_music
    if name not in MUSIC:
        _warn_once(name, f"audio: unknown music '{name}', add it to MUSIC in audio.py")
        return
    if name == _current_music:
        return
    recent.append(f"music:{name}")
    _current_music = name
    if not _mixer_ready():
        return
    path = _find(MUSIC_DIR, name)
    try:
        if path is None:
            pygame.mixer.music.fadeout(fade_ms)  # no track yet: quiet is fine
            return
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.set_volume(0.0 if _muted else settings.MUSIC_VOLUME)
        pygame.mixer.music.play(loops=-1, fade_ms=fade_ms)
    except Exception as error:  # noqa: BLE001
        _warn_once(name, f"audio: could not play music '{name}': {error}")


def stop_music(fade_ms: int = 500) -> None:
    global _current_music
    _current_music = None
    if _mixer_ready():
        pygame.mixer.music.fadeout(fade_ms)


# --- Mute (the M key) ------------------------------------------------------
def toggle_mute() -> bool:
    """Mute or unmute everything. Returns True if now muted."""
    global _muted
    _muted = not _muted
    if _mixer_ready():
        pygame.mixer.music.set_volume(0.0 if _muted else settings.MUSIC_VOLUME)
        if _muted:
            pygame.mixer.stop()
    return _muted


def refresh_volume() -> None:
    """The music volume setting changed: use it for the track that is playing."""
    if _mixer_ready() and not _muted:
        pygame.mixer.music.set_volume(settings.MUSIC_VOLUME)


def is_muted() -> bool:
    return _muted


def reset() -> None:
    """Forget loaded sounds and state (tests use this; also after adding files)."""
    global _current_music, _muted
    _cache.clear()
    _last_played.clear()
    recent.clear()
    _current_music = None
    _muted = False


# --- Helpers ---------------------------------------------------------------
def _mixer_ready() -> bool:
    try:
        return pygame.mixer.get_init() is not None
    except pygame.error:
        return False


def _find(folder: Path, name: str) -> Path | None:
    for ext in EXTENSIONS:
        path = folder / f"{name}{ext}"
        if path.exists():
            return path
    return None


def _warn_once(key: str, message: str) -> None:
    if key not in _warned:
        _warned.add(key)
        print(message)


# --- Placeholder beeps ------------------------------------------------------
# Each placeholder is a list of notes, played one after another:
#     (wave, start_hz, end_hz, seconds)
# wave is "square" (buzzy, retro), "triangle" (soft), "sine" (pure),
# "saw" (bright) or
# "noise" (hiss, crashes; its hz sets how coarse it is). The pitch slides
# from start_hz to end_hz, and every note fades out.
# These only exist so you can hear the hooks. A real file always wins.

PLACEHOLDERS: dict[str, list[tuple[str, float, float, float]]] = {
    "jump": [("square", 300, 600, 0.10)],
    "land": [("noise", 900, 300, 0.06)],
    "hurt": [("square", 500, 140, 0.18)],
    "hero_down": [("triangle", 520, 400, 0.12), ("triangle", 400, 300, 0.12), ("triangle", 300, 120, 0.3)],
    "special_ready": [("triangle", 660, 660, 0.07), ("triangle", 990, 990, 0.12)],
    "sword_swing": [("noise", 3000, 1500, 0.07)],
    "hammer_swing": [("noise", 700, 150, 0.16), ("square", 90, 50, 0.10)],
    "bow_charged": [("triangle", 1200, 1200, 0.06)],
    "bow_shot": [("saw", 900, 400, 0.08)],
    "bow_shot_charged": [("saw", 1300, 500, 0.14)],
    "pen_glyph": [("sine", 900, 1500, 0.09)],
    "charming_gaze": [("triangle", 520, 520, 0.08), ("triangle", 660, 660, 0.08), ("triangle", 780, 780, 0.08), ("triangle", 1040, 1040, 0.2)],
    "white_flood": [("noise", 400, 2500, 0.5)],
    "cuteness_overflow": [("triangle", 1046, 1046, 0.07), ("triangle", 1318, 1318, 0.07), ("triangle", 1568, 1568, 0.07), ("triangle", 2093, 2093, 0.15)],
    "optimized_blast": [("square", 1000, 1000, 0.05), ("square", 1000, 1000, 0.05)],
    "blast_explode": [("noise", 1200, 80, 0.45)],
    "team_up": [("triangle", 784, 784, 0.06), ("triangle", 1175, 1175, 0.1)],
    "team_move": [("triangle", 523, 523, 0.08), ("triangle", 659, 659, 0.08), ("triangle", 784, 784, 0.08), ("noise", 900, 120, 0.35)],
    "enemy_hit": [("square", 220, 110, 0.06)],
    "enemy_defeat": [("square", 400, 800, 0.06), ("noise", 2000, 500, 0.12)],
    "gossip_spit": [("saw", 300, 700, 0.07)],
    "gate_slam": [("noise", 400, 60, 0.4), ("square", 70, 40, 0.2)],
    "boss_roar": [("saw", 90, 140, 0.4), ("saw", 140, 60, 0.6)],
    "boss_charge": [("saw", 80, 200, 0.3)],
    "boss_crash": [("noise", 600, 60, 0.4)],
    "boss_leap": [("square", 120, 300, 0.2)],
    "boss_land": [("noise", 300, 40, 0.35)],
    "boss_spit": [("saw", 200, 500, 0.12)],
    "boss_enrage": [("saw", 100, 300, 0.3), ("saw", 100, 300, 0.3)],
    "boss_defeat": [("square", 400, 300, 0.15), ("square", 300, 200, 0.15), ("square", 200, 60, 0.5)],
    "sched_double_book": [("square", 880, 880, 0.08), ("rest", 0, 0, 0.04), ("square", 880, 880, 0.08)],
    "sched_blocks": [("noise", 500, 100, 0.3)],
    "sched_ring": [("triangle", 1568, 1568, 0.05), ("triangle", 1175, 1175, 0.12)],
    "sched_vanish": [("sine", 900, 200, 0.25)],
    "sched_alarm": [("square", 1400, 1400, 0.05), ("square", 1200, 1200, 0.05), ("square", 1400, 1400, 0.05), ("noise", 400, 60, 0.25)],
    "alarm_rattle": [("square", 1800, 1700, 0.12)],
    "comm_static": [("noise", 4000, 4000, 0.08), ("noise", 2500, 2500, 0.08), ("noise", 4000, 600, 0.2)],
    "comm_mixed_up": [("square", 400, 900, 0.08), ("square", 900, 400, 0.08)],
    "comm_bubble": [("sine", 600, 750, 0.05), ("sine", 500, 450, 0.07)],
    "comm_answer": [("triangle", 784, 784, 0.05), ("triangle", 1175, 1175, 0.1)],
    "comm_wall": [("square", 1200, 1200, 0.02), ("rest", 0, 0, 0.03), ("square", 1100, 1100, 0.02), ("rest", 0, 0, 0.03), ("square", 1300, 1300, 0.02), ("noise", 800, 200, 0.15)],
    "judge_spotlight": [("sine", 400, 800, 0.25)],
    "judge_glare": [("noise", 3000, 1500, 0.15), ("sine", 1200, 900, 0.15)],
    "judge_together": [("triangle", 523, 523, 0.08), ("triangle", 659, 659, 0.08), ("triangle", 784, 784, 0.08), ("triangle", 1046, 1046, 0.25)],
    "judge_label": [("saw", 500, 300, 0.08)],
    "judge_gavel": [("square", 120, 60, 0.08), ("noise", 500, 60, 0.35)],
    "dash": [("noise", 1500, 5000, 0.09)],
    "dodge": [("sine", 1200, 1900, 0.09)],
    "revive": [("triangle", 392, 392, 0.08), ("triangle", 523, 523, 0.08), ("triangle", 784, 784, 0.2)],
    "heart_pickup": [("triangle", 880, 880, 0.05), ("triangle", 1175, 1175, 0.09)],
    "note_found": [("triangle", 784, 784, 0.07), ("triangle", 988, 988, 0.07), ("triangle", 1175, 1175, 0.07), ("triangle", 1568, 1568, 0.22)],
    "deflect": [("square", 1500, 2300, 0.05), ("triangle", 2300, 2300, 0.08)],
    "block": [("square", 700, 620, 0.04), ("noise", 3000, 1500, 0.04)],
    "guard_break": [("noise", 2500, 300, 0.2), ("square", 300, 120, 0.12)],
    "ghost_appear": [("sine", 300, 700, 0.3)],
    "wave_start": [("square", 440, 440, 0.07), ("rest", 0, 0, 0.03), ("square", 440, 440, 0.07), ("square", 660, 660, 0.14)],
    "clinger_calm": [("triangle", 660, 880, 0.1), ("triangle", 880, 990, 0.14)],
    "bolter_throw": [("saw", 700, 350, 0.07)],
    "bolter_spook": [("square", 500, 1100, 0.08)],
    "fixer_help": [("triangle", 700, 1050, 0.08)],
    "fixer_burnout": [("triangle", 500, 180, 0.35)],
    "should_shake": [("square", 900, 850, 0.06), ("square", 900, 850, 0.06)],
    "should_slam": [("noise", 700, 100, 0.15)],
    "should_flip": [("triangle", 523, 784, 0.1), ("triangle", 784, 1046, 0.14)],
    "tally_grow": [("square", 300, 420, 0.06), ("square", 420, 560, 0.08)],
    "tally_shrink": [("triangle", 560, 300, 0.14)],
    "trigger_fuse": [("square", 1300, 1300, 0.05), ("rest", 0, 0, 0.05), ("square", 1500, 1500, 0.05), ("rest", 0, 0, 0.05), ("square", 1700, 1700, 0.08)],
    "stonewall_up": [("noise", 350, 90, 0.18)],
    "stonewall_open": [("saw", 160, 260, 0.2)],
    "shiny": [("triangle", 1046, 1318, 0.06), ("triangle", 1318, 1760, 0.06), ("triangle", 1760, 2349, 0.18)],
    "check_in": [("triangle", 523, 523, 0.1), ("triangle", 659, 659, 0.1), ("triangle", 784, 784, 0.2)],
    "floor_crack": [("noise", 1200, 500, 0.12)],
    "floor_fall": [("noise", 500, 60, 0.3)],
    "lamp_lit": [("sine", 440, 660, 0.12), ("triangle", 880, 880, 0.2)],
    "half_waltz": [("triangle", 392, 392, 0.12), ("triangle", 494, 494, 0.08), ("triangle", 587, 587, 0.08)],
    "half_taut": [("saw", 200, 700, 0.3)],
    "half_snap": [("noise", 5000, 800, 0.1), ("triangle", 1400, 300, 0.25)],
    "half_heal": [("sine", 500, 700, 0.12)],
    "half_tether": [("saw", 500, 200, 0.18)],
    "tide_pull": [("noise", 200, 900, 0.6)],
    "tide_push": [("noise", 1200, 150, 0.6)],
    "tide_open": [("sine", 440, 880, 0.2), ("triangle", 1108, 1108, 0.25)],
    "tale_rule": [("square", 330, 330, 0.06), ("square", 440, 440, 0.06), ("square", 330, 330, 0.1)],
    "tale_broken": [("noise", 3500, 1500, 0.2), ("square", 700, 1200, 0.12)],
    "tale_ink": [("sine", 700, 150, 0.2)],
    "page_turn": [("noise", 1500, 4000, 0.3)],
    "score_coin": [("square", 1400, 1400, 0.03), ("square", 1900, 1900, 0.06)],
    "score_pan": [("square", 180, 90, 0.1), ("noise", 500, 80, 0.3)],
    "score_even": [("triangle", 784, 784, 0.1), ("triangle", 784, 784, 0.1), ("triangle", 1175, 1175, 0.25)],
    "argue_door": [("noise", 600, 60, 0.25)],
    "argue_plates": [("noise", 5000, 2500, 0.08), ("triangle", 2200, 1900, 0.08)],
    "argue_steam": [("noise", 2500, 5000, 0.4)],
    "gold_mend": [("triangle", 988, 988, 0.07), ("triangle", 1319, 1319, 0.07), ("triangle", 1760, 1760, 0.2)],
    "critic_speak": [("saw", 220, 180, 0.12)],
    "critic_copy": [("sine", 700, 250, 0.1)],
    "critic_kneel": [("triangle", 440, 330, 0.2), ("triangle", 330, 262, 0.35)],
    "hug": [("triangle", 523, 523, 0.12), ("triangle", 659, 659, 0.12), ("triangle", 784, 784, 0.12), ("triangle", 1046, 1046, 0.4)],
    "checkpoint": [("triangle", 784, 784, 0.08), ("triangle", 1046, 1046, 0.16)],
    "menu_move": [("square", 660, 660, 0.03)],
    "menu_select": [("square", 660, 660, 0.05), ("square", 990, 990, 0.08)],
    "menu_back": [("square", 990, 660, 0.06)],
    "menu_denied": [("square", 180, 150, 0.12)],
    "upgrade_bought": [("triangle", 659, 659, 0.06), ("triangle", 988, 988, 0.06), ("triangle", 1319, 1319, 0.06), ("triangle", 1976, 1976, 0.14)],
    "player_join": [("square", 523, 523, 0.06), ("square", 784, 784, 0.06), ("square", 1046, 1046, 0.1)],
    "pause": [("triangle", 880, 880, 0.05), ("triangle", 660, 660, 0.07)],
    "game_over": [("triangle", 392, 392, 0.2), ("triangle", 330, 330, 0.2), ("triangle", 262, 250, 0.6)],
}

SYNTH_RATE = 22050  # samples per second; plenty for beeps


def _placeholder_sound(name: str) -> pygame.mixer.Sound:
    """Build the beep for `name` and load it into the mixer.

    On the desktop pygame can read the .wav straight from memory. The
    browser build can't, so there we save it to a temporary file first.
    """
    data = _synth(PLACEHOLDERS[name])
    if sys.platform != "emscripten":
        return pygame.mixer.Sound(file=io.BytesIO(data))
    path = Path(tempfile.gettempdir()) / f"polycule_panic_{name}.wav"
    path.write_bytes(data)
    return pygame.mixer.Sound(str(path))


def _synth(notes: list[tuple[str, float, float, float]]) -> bytes:
    """Turn a placeholder recipe into the bytes of a small .wav file."""
    rng = random.Random(1)  # same "random" hiss every time
    samples: list[int] = []
    for shape, start_hz, end_hz, seconds in notes:
        count = int(seconds * SYNTH_RATE)
        phase = 0.0
        noise_value, noise_phase = 0.0, 0.0
        for i in range(count):
            t = i / count                      # 0 -> 1 across the note
            hz = start_hz + (end_hz - start_hz) * t
            phase = (phase + hz / SYNTH_RATE) % 1.0
            if shape == "rest":
                value = 0.0
            elif shape == "square":
                value = 1.0 if phase < 0.5 else -1.0
            elif shape == "triangle":
                value = 4 * abs(phase - 0.5) - 1
            elif shape == "sine":
                value = math.sin(2 * math.pi * phase)
            elif shape == "saw":
                value = 2 * phase - 1
            else:  # noise: a new random level hz times a second
                noise_phase += hz / SYNTH_RATE
                if noise_phase >= 1.0:
                    noise_phase -= 1.0
                    noise_value = rng.uniform(-1, 1)
                value = noise_value
            attack = min(1.0, i / 40)          # tiny fade-in avoids a click
            envelope = attack * (1 - t) ** 1.5  # then fade out
            samples.append(int(value * envelope * 0.5 * 32767))
    return _wav_bytes(samples, SYNTH_RATE)


def _wav_bytes(samples: list[int], rate: int) -> bytes:
    """Pack 16-bit mono samples into a .wav file, header and all.

    Python's `wave` module would do this, but the browser build doesn't
    include it, so we write the 44-byte header ourselves.
    """
    data = struct.pack(f"<{len(samples)}h", *samples)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + len(data), b"WAVE",
        b"fmt ", 16, 1, 1, rate, rate * 2, 2, 16,  # PCM, mono, rate, bytes/s, block, bits
        b"data", len(data),
    )
    return header + data


assert set(PLACEHOLDERS) <= set(SOUNDS), "every placeholder needs an entry in SOUNDS"
