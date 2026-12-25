"""Player options: volumes and screen shake.

The numbers in settings.py are the DEFAULTS. What a player changes on the
options screen is kept in their save, and apply() copies it over settings,
so the rest of the game keeps reading settings.SFX_VOLUME as always.
"""

from __future__ import annotations

from polycule_panic import audio, save, settings

STEPS = 10   # volumes go from 0 to 10
SFX_DEFAULT, MUSIC_DEFAULT, SHAKE_DEFAULT = settings.SFX_VOLUME, settings.MUSIC_VOLUME, settings.SCREEN_SHAKE_SCALE

DEFAULTS = {
    "sfx": round(SFX_DEFAULT * STEPS),
    "music": round(MUSIC_DEFAULT * STEPS),
    "shake": round(SHAKE_DEFAULT * STEPS),
    "expanded": 0,     # the mode picked on the title screen: 0 standard, 1 expanded
}


def get(name: str) -> int:
    value = save.progress().options.get(name, DEFAULTS[name])
    return max(0, min(STEPS, value))


def change(name: str, step: int) -> None:
    save.progress().options[name] = max(0, min(STEPS, get(name) + step))
    apply()


def apply() -> None:
    """Make the game use the player's choices. Called at start-up and on every change."""
    settings.SFX_VOLUME = get("sfx") / STEPS
    settings.MUSIC_VOLUME = get("music") / STEPS
    settings.SCREEN_SHAKE_SCALE = get("shake") / STEPS
    audio.refresh_volume()
