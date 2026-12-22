"""Hero upgrades, bought with love letters earned by beating levels.

Every hero has two upgrade TRACKS, each with two TIERS:

    weapon   tier 1 and 2 make their weapon faster or stronger
    super    tier 1: the superpower meter fills faster
             tier 2: the superpower itself gets stronger

Upgrades never change the hero table in heroes.py. Instead, apply()
takes a plain HeroDef and returns an UPGRADED COPY of it (dataclasses
.replace), and that copy is what goes into the World. So the Hero class,
the World and the tests that use plain heroes don't know upgrades exist.

A tier is a small function HeroDef -> HeroDef. Weapon tiers wrap the
hero's make_weapon, so every new weapon comes out tweaked. Superpower
tiers raise special_gain or pass power=1 to the superpower function.

To add an upgrade: add a Tier to UPGRADES below. To tune the economy:
the numbers right under this docstring.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass, field, replace
from typing import Callable

from polycule_panic import save
from polycule_panic.heroes import HeroDef

# --- The economy (placeholder numbers, tune freely) ------------------------
LETTERS_FIRST_CLEAR = 3   # beating a level for the first time
LETTERS_REPLAY = 1        # beating it again
LETTERS_NO_FALLS = 1      # bonus for a clear without losing a life
LETTERS_PER_NOTE = 1      # each stray letter in a level, the first time you bring it home
LETTERS_PER_MEDAL = 1     # each medal, the first time you win it
LETTERS_PER_ENDLESS_BOSS = 1
SUPER_FAST_METER = 1.4    # super tier 1: meter fills this much faster

TRACKS = ("weapon", "super")
TRACK_NAMES = {"weapon": "Weapon", "super": "Superpower"}


@dataclass(frozen=True)
class Tier:
    name: str
    text: str                              # one line for the upgrade screen
    cost: int                              # in love letters
    apply: Callable[[HeroDef], HeroDef]


def _tweak_weapon(**changes) -> Callable[[HeroDef], HeroDef]:
    """A tier that sets attributes on the hero's weapon when it is made.

    Values can be numbers (set) or functions old -> new (e.g. lambda d: d + 1).
    """
    def tier(hero_def: HeroDef) -> HeroDef:
        make = hero_def.make_weapon

        def make_upgraded():
            weapon = make()
            for name, value in changes.items():
                setattr(weapon, name, value(getattr(weapon, name)) if callable(value) else value)
            return weapon

        return replace(hero_def, make_weapon=make_upgraded)

    return tier


def _faster_meter(hero_def: HeroDef) -> HeroDef:
    return replace(hero_def, special_gain=hero_def.special_gain * SUPER_FAST_METER)


def _stronger_super(hero_def: HeroDef) -> HeroDef:
    return replace(hero_def, use_superpower=functools.partial(hero_def.use_superpower, power=1))


def _plus(n: int) -> Callable[[int], int]:
    return lambda value: value + n


QUICK_CHARGE = Tier("Quick charge", "Superpower meter fills 40% faster", 2, _faster_meter)

UPGRADES: dict[str, dict[str, list[Tier]]] = {
    "wren": {
        "weapon": [
            Tier("Quick draw", "Charged arrows ready in half the time", 2, _tweak_weapon(CHARGE_TIME=0.25)),
            Tier("Heartpiercer", "Every arrow does +1 damage", 3, _tweak_weapon(damage_bonus=_plus(1))),
        ],
        "super": [
            QUICK_CHARGE,
            Tier("Lingering look", "Gaze reaches further, charm lasts longer", 3, _stronger_super),
        ],
    },
    "bram": {
        "weapon": [
            Tier("Lighter grip", "Faster hammer swings", 2, _tweak_weapon(windup=0.14, recovery=0.20)),
            Tier("Aftershock", "+1 damage and a wider swing", 3, _tweak_weapon(damage=_plus(1), reach=_plus(16))),
        ],
        "super": [
            QUICK_CHARGE,
            Tier("High tide", "Bigger waves that hit harder", 3, _stronger_super),
        ],
    },
    "juniper": {
        "weapon": [
            Tier("Fast ink", "Write glyphs more often", 2, _tweak_weapon(COOLDOWN=0.22)),
            Tier("Bold strokes", "Every glyph does +1 damage", 3, _tweak_weapon(damage_bonus=_plus(1))),
        ],
        "super": [
            QUICK_CHARGE,
            Tier("Overflowing", "More hearts, and heal 2", 3, _stronger_super),
        ],
    },
    "rook": {
        "weapon": [
            Tier("Long blade", "Longer sword reach", 2, _tweak_weapon(reach=_plus(14))),
            Tier("Honed edge", "Every swing does +1 damage", 3, _tweak_weapon(damage=_plus(1))),
        ],
        "super": [
            QUICK_CHARGE,
            Tier("Recalculated", "A bigger blast that hits harder", 3, _stronger_super),
        ],
    },
}


def tiers(hero_key: str, track: str) -> list[Tier]:
    return UPGRADES.get(hero_key, {}).get(track, [])


def next_tier(hero_key: str, track: str, progress: save.Progress | None = None) -> Tier | None:
    """The next tier to buy on this track, or None when it's maxed out."""
    progress = progress or save.progress()
    owned = progress.tier(hero_key, track)
    available = tiers(hero_key, track)
    return available[owned] if owned < len(available) else None


def can_buy_something(progress: save.Progress | None = None) -> bool:
    """Are there enough letters for at least one upgrade nobody has yet?"""
    progress = progress or save.progress()
    offers = (next_tier(hero, track, progress) for hero in UPGRADES for track in TRACKS)
    return any(tier is not None and tier.cost <= progress.letters for tier in offers)


def apply(hero_def: HeroDef, progress: save.Progress | None = None) -> HeroDef:
    """The hero with every upgrade the save has bought for them."""
    progress = progress or save.progress()
    for track in TRACKS:
        for tier in tiers(hero_def.key, track)[: progress.tier(hero_def.key, track)]:
            hero_def = tier.apply(hero_def)
    return hero_def


def buy(hero_key: str, track: str, progress: save.Progress | None = None) -> bool:
    """Spend letters on the next tier. False if maxed out or too expensive.

    Only changes the Progress; call save.write() afterwards to keep it.
    """
    progress = progress or save.progress()
    tier = next_tier(hero_key, track, progress)
    if tier is None or progress.letters < tier.cost:
        return False
    progress.letters -= tier.cost
    progress.set_tier(hero_key, track, progress.tier(hero_key, track) + 1)
    return True


# Medals, in the order they are drawn: key -> (name, how to win it).
MEDALS = {
    "steady": ("Steady", "nobody fell"),
    "swift": ("Swift", "beat the par time"),
    "sweet": ("Sweet", "found every stray letter"),
}


@dataclass
class ClearReport:
    """What a level clear paid out, for the win screen."""

    letters: int = 0
    medals: list[str] = field(default_factory=list)      # won this time
    new_medals: list[str] = field(default_factory=list)  # won for the first time ever
    new_best_time: bool = False


def record_clear(level_file: str, *, falls: int, time: float, par_time: float,
                 notes_found: set[int], notes_total: int, progress: save.Progress | None = None) -> ClearReport:
    """Everything that happens to the save when a level is beaten."""
    progress = progress or save.progress()
    report = ClearReport(letters=award_clear(level_file, falls, progress))

    # Stray letters add up over all your visits, so nobody has to find one twice.
    known = set(progress.notes.get(level_file, []))
    bonus = LETTERS_PER_NOTE * len(notes_found - known)
    known |= notes_found
    progress.notes[level_file] = sorted(known)

    won = {"steady": falls == 0, "swift": time <= par_time, "sweet": notes_total > 0 and len(known) >= notes_total}
    owned = progress.medals.setdefault(level_file, [])
    report.medals = [medal for medal in MEDALS if won[medal]]
    report.new_medals = [medal for medal in report.medals if medal not in owned]
    owned.extend(report.new_medals)
    bonus += LETTERS_PER_MEDAL * len(report.new_medals)

    progress.letters += bonus
    report.letters += bonus

    best = progress.best_times.get(level_file)
    if best is None or time < best:
        progress.best_times[level_file] = round(time, 2)
        report.new_best_time = best is not None
    return report


def award_clear(level_file: str, falls: int, progress: save.Progress | None = None) -> int:
    """Record a level clear and pay out love letters. Returns how many."""
    progress = progress or save.progress()
    first = progress.cleared.get(level_file, 0) == 0
    earned = LETTERS_FIRST_CLEAR if first else LETTERS_REPLAY
    if falls == 0:
        earned += LETTERS_NO_FALLS
    progress.cleared[level_file] = progress.cleared.get(level_file, 0) + 1
    progress.letters += earned
    return earned
