"""The order of the levels, and what makes each one look different.

There are two modes. STANDARD is the original four-level game. EXPANDED has all
ten levels, the newer enemies and bosses, and a few new rules (see
World.expanded). Endless Panic comes in both flavours, too.

Adding a level is two steps:
  1. draw it in levels/<file>.txt (see level.py for the letters)
  2. add a LevelInfo to EXPANDED_LEVELS below (and its file to STANDARD, if
     it belongs in the standard game as well)

Beating a level's boss takes you to the next one in the list. Beating
the last one (the finale) plays the ending (ending.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from polycule_panic import settings


@dataclass(frozen=True)
class Theme:
    """Placeholder colours for a level, until the real art arrives."""

    background: tuple[int, int, int] = settings.BG_COLOR
    tile: tuple[int, int, int] = settings.TILE_COLOR
    tile_edge: tuple[int, int, int] = settings.TILE_EDGE_COLOR
    hazard: tuple[int, int, int] = (150, 60, 80)   # thorns and the boss gate
    backdrop: str = ""                              # the shapes behind it (backdrop.py)


@dataclass(frozen=True)
class LevelInfo:
    file: str           # levels/<file>.txt
    name: str           # shown on the win screen
    win_line: str       # the win screen headline
    theme: Theme = Theme()
    intro: str = ""             # one line under the name when the level starts
    par_time: int = 120         # beat it in this many seconds for the Swift medal
    # What the signposts (letter T) say, left to right. "\n" starts a new line.
    # {jump}, {attack}... become the buttons player 1 is holding.
    signs: tuple[str, ...] = ()


EXPANDED_LEVELS: list[LevelInfo] = [
    LevelInfo(
        file="garden_of_thorns",
        name="The Garden of Thorns",
        win_line="The Garden of Thorns is safe",
        theme=Theme(backdrop="garden"),
        intro="Something green is growing between the roses.",
        par_time=75,
        signs=(
            "{jump} to jump (hold it to go higher)\n{attack} to attack",
            "{dash} to dash. Nothing can hurt you mid-dash!\nIt works in the air, too.",
            "Landing hits fills your superpower.\nWhen it glows: {special}",
            "Gossips spit rumours. Swing at a rumour\nto bat it back, or just dash through.",
        ),
    ),
    LevelInfo(
        file="clockwork_calendar",
        name="The Clockwork Calendar",
        win_line="Everyone found a free evening",
        theme=Theme(
            background=(30, 32, 52),
            tile=(120, 96, 60),          # old brass
            tile_edge=(200, 165, 95),
            hazard=(205, 95, 105),       # deadline spikes
            backdrop="clockwork",
        ),
        intro="Four calendars. One free evening. Good luck.",
        par_time=80,
        signs=(
            "NOTICE: the 7:00 has been moved to 7:30,\nwhich has been moved to Thursday.",
            "Mind the deadlines.\n(They are sharper than they look.)",
        ),
    ),
    LevelInfo(
        file="honeymoon_suite",
        name="The Honeymoon Suite",
        win_line="Two whole people checked out",
        theme=Theme(
            background=(62, 34, 54),     # everything is pink
            tile=(170, 95, 125),
            tile_edge=(245, 175, 200),
            hazard=(245, 215, 140),      # champagne corks
            backdrop="hotel",
        ),
        intro="Everything comes in twos here. Everything.",
        par_time=85,
        signs=(
            "WELCOME, LOVEBIRDS!\nOne key. One towel. One toothbrush.",
            "CLINGERS run faster the further away you get.\nFace one and stand still: it calms down.",
            "BOLTERS run when you chase them.\nGive them space, and they come back.",
        ),
    ),
    LevelInfo(
        file="happily_ever_after",
        name="Happily Ever After",
        win_line="The rest of the story is yours",
        theme=Theme(
            background=(52, 50, 84),     # a storybook evening
            tile=(150, 120, 95),
            tile_edge=(240, 220, 175),
            hazard=(120, 130, 220),      # quills full of ink
            backdrop="storybook",
        ),
        intro="Once upon a time, there was only one way to do it.",
        par_time=90,
        signs=(
            "ONE PRINCE PER CASTLE.\nBy order of the author.",
            "SHOULD signs drop on whoever walks under them.\nHit one from behind and it changes its mind.",
            "The author reads out the rules from here on.\nNobody ever asked what happens if you break one.",
        ),
    ),
    LevelInfo(
        file="crossed_wires",
        name="The Crossed Wires",
        win_line="Everyone finally said what they meant",
        theme=Theme(
            background=(44, 30, 48),     # phone lines at dusk
            tile=(78, 70, 96),
            tile_edge=(160, 145, 200),
            hazard=(120, 230, 240),      # live static
            backdrop="wires",
        ),
        intro="Everybody is talking. Nobody is listening.",
        par_time=85,
        signs=(
            "Beware of GHOSTERS. They vanish, then lunge.\nWait for them, dodge, then hit back.",
            "HELLO? IS THIS THING O",
        ),
    ),
    LevelInfo(
        file="unfair_fair",
        name="The Unfair Fair",
        win_line="Everybody got what they needed",
        theme=Theme(
            background=(38, 44, 58),     # a carnival after dark
            tile=(135, 75, 80),
            tile_edge=(240, 200, 120),
            hazard=(150, 215, 190),      # broken bottles
            backdrop="fair",
        ),
        intro="Prizes for some. A broken bench for the rest.",
        par_time=95,
        signs=(
            "A TALLY counts what you pick up, and grows.\nTake turns, and it calms down.",
            "FAIR SCALES: stand on one side\nand the other goes up. Don't dawdle!",
            "TRIGGERS heat up near a fight, then BOOM.\nStep back, or knock one into its friends.",
        ),
    ),
    LevelInfo(
        file="stormy_harbour",
        name="The Stormy Harbour",
        win_line="Somebody left the light on",
        theme=Theme(
            background=(24, 36, 54),     # rain and deep water
            tile=(86, 78, 80),
            tile_edge=(160, 150, 140),
            hazard=(110, 190, 200),
            backdrop="harbour",
        ),
        intro="Go as far as you like. There is a light to come back to.",
        par_time=95,
        signs=(
            "It is cold out there in the dark.\nEvery lighthouse warms you up again.",
            "Coming back is not giving up.\nIt's what lighthouses are for.",
            "KEEPER'S NOTE: it pulls, then it pushes.\nStay where it glows, and it learns to trust you.",
        ),
    ),
    LevelInfo(
        file="house_with_cracks",
        name="The House with Cracks",
        win_line="Stronger where it broke",
        theme=Theme(
            background=(48, 40, 38),     # wallpaper by lamplight
            tile=(125, 90, 70),
            tile_edge=(215, 175, 125),
            hazard=(225, 225, 235),      # broken plates
            backdrop="house",
        ),
        intro="It was always like this. You just never opened that door.",
        par_time=95,
        signs=(
            "Mind the floor. It has been\nabout to give way for years.",
            "STONEWALLERS shut down when you hit them.\nStop for a moment, and the door opens.",
            "FIXERS take care of everybody but themselves.\nReach them first, or let them get tired.",
        ),
    ),
    LevelInfo(
        file="court_of_opinion",
        name="The Court of Opinion",
        win_line="Let them talk. We know who we are.",
        theme=Theme(
            background=(22, 24, 42),     # a courthouse at night
            tile=(120, 118, 135),        # cold marble
            tile_edge=(215, 210, 225),
            hazard=(235, 200, 110),      # gilded pointing fingers
            backdrop="court",
        ),
        intro="All rise for the opinions of strangers.",
        par_time=90,
        signs=(
            "GATEKEEPERS block hits from the front.\nDash through and hit them from behind!",
            "Exhibit A: four people, very happy.\nThe prosecution rests, confused.",
        ),
    ),
    LevelInfo(
        file="hall_of_mirrors",
        name="The Hall of Mirrors",
        win_line="You turned out to be good company",
        theme=Theme(
            background=(34, 30, 52),     # silver and violet
            tile=(98, 92, 128),
            tile_edge=(205, 200, 235),
            hazard=(190, 225, 245),      # broken glass
            backdrop="mirrors",
        ),
        intro="One judge left. You know this one.",
        par_time=100,
        signs=(
            "Everybody you met on the way\nis in here somewhere.",
            "The way out looks a lot like the way in.",
            "Your shadow does whatever you did.\nSo do it, then step aside.",
        ),
    ),
]

# The standard story is a shorter walk through the same places.
STANDARD = ("garden_of_thorns", "clockwork_calendar", "crossed_wires", "court_of_opinion")
LEVELS: list[LevelInfo] = [info for info in EXPANDED_LEVELS if info.file in STANDARD]


def levels(expanded: bool = False) -> list[LevelInfo]:
    """The story of the mode you are playing, in order."""
    return EXPANDED_LEVELS if expanded else LEVELS


# Not part of the story, so not in LEVELS: Endless Panic (see waves.py).
ENDLESS = LevelInfo(
    file="endless_arena",
    name="Endless Panic",
    win_line="",
    theme=Theme(
        background=(40, 26, 46),
        tile=(120, 70, 100),
        tile_edge=(235, 140, 175),
        backdrop="hearts",
    ),
    intro="Wave after wave. Stay together.",
)


def level_info(file: str) -> LevelInfo:
    for info in (*EXPANDED_LEVELS, ENDLESS):
        if info.file == file:
            return info
    return LevelInfo(file=file, name=file, win_line="Level clear")


def next_level(file: str, expanded: bool = False) -> LevelInfo | None:
    """The level after `file`, or None if it was the last one."""
    story = levels(expanded)
    files = [info.file for info in story]
    if file not in files:
        return None
    index = files.index(file) + 1
    return story[index] if index < len(story) else None


def unlocked_levels(cleared: dict[str, int], expanded: bool = False) -> list[LevelInfo]:
    """The levels a team may start from: every level already beaten, and the
    first one that isn't. (A level beaten in one mode counts in the other.)"""
    unlocked = []
    found_new = False
    for info in levels(expanded):
        if cleared.get(info.file):
            unlocked.append(info)
        elif not found_new:
            unlocked.append(info)
            found_new = True
    return unlocked
