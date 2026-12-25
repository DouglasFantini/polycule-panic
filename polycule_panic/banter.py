"""Kind words. A hero says one of these about a teammate at each checkpoint.

{name} is whoever they are talking about. All of these are easy to rewrite:
add a line to a list and it can show up in the game.
"""

import random

from polycule_panic.heroes import HEROES

PRAISE: dict[str, tuple[str, ...]] = {   # who is being appreciated: what the others say
    "wren": ("Wren notices everybody. Always.", "I like who I am around Wren.", "Wren still writes real letters."),
    "bram": ("Bram always waits for us.", "Bram worries because Bram cares.", "Bram remembered my favourite soup."),
    "juniper": ("Juniper drew us all holding hands.", "Juniper makes the bad days funny.", "I kept Juniper's doodle."),
    "rook": ("Rook made us a plan. With snacks.", "Rook says sorry and means it.", "Rook listens to the whole story."),
}


def praise(speaker_key: str, team: list[str]) -> str:
    """One warm line from `speaker_key`, about someone in the team if there is one.

    Playing solo, a hero thinks of the three who are waiting at home.
    """
    others = [key for key in team if key != speaker_key] or [h.key for h in HEROES if h.key != speaker_key]
    return random.choice(PRAISE[random.choice(others)])
