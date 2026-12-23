"""The on-screen buttons for phones and tablets: where they are, how they look.

Move with the left thumb, everything else with the right one:

    [<] [>]              [DASH]  [SUPER]
                         [HIT]   [JUMP]

This file only knows positions and pictures. Which fingers are down is the
TouchDevice's job, in input.py. To try another layout, change BUTTONS.

Thumbs are not precise and you can't feel the edge of a drawn button, so the
areas that react are much bigger than the circles.
"""

from __future__ import annotations

import math
from functools import lru_cache

import pygame

from polycule_panic import art, settings

W, H = settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT

# action -> (centre, radius), in game pixels
BUTTONS: dict[str, tuple[tuple[int, int], int]] = {
    "left": ((85, 455), 58),
    "right": ((215, 455), 58),
    "jump": ((880, 455), 58),
    "attack": ((752, 470), 52),
    "dash": ((786, 354), 44),
    "special": ((898, 328), 44),
    "pause": ((800, 34), 26),
}
CROWDED_PAUSE = (800, 120)   # with four players, their panels fill the top row

LABELS = {"jump": "JUMP", "attack": "HIT", "dash": "DASH", "special": "SUPER"}
NAMES = {**LABELS, "pause": "PAUSE", "confirm": "TAP", "back": "BACK",
         "up": "Up", "down": "Down", "left": "Left", "right": "Right"}

REACH = 28                                   # pixels around a button that still press it
MOVE_AREA = pygame.Rect(0, 270, 340, H - 270)   # the left thumb can be anywhere in here


def button_at(pos: tuple[float, float], crowded: bool = False) -> str | None:
    """Which action a finger at `pos` is pressing, if any."""
    # Next to the picture (the bars beside it on a wide phone) counts as its edge.
    x, y = max(0, min(W - 1, pos[0])), max(0, min(H - 1, pos[1]))
    if MOVE_AREA.collidepoint(x, y):
        middle = (BUTTONS["left"][0][0] + BUTTONS["right"][0][0]) / 2
        return "left" if x < middle else "right"
    nearest, nearest_gap = None, float(REACH)
    for action in ("jump", "attack", "dash", "special", "pause"):
        centre, radius = _place(action, crowded)
        gap = math.dist((x, y), centre) - radius   # below 0: inside the circle
        if gap <= nearest_gap:
            nearest, nearest_gap = action, gap
    return nearest


def _place(action: str, crowded: bool) -> tuple[tuple[int, int], int]:
    centre, radius = BUTTONS[action]
    return (CROWDED_PAUSE if action == "pause" and crowded else centre), radius


def draw(surface: pygame.Surface, held: set[str], special_ready: bool = False, crowded: bool = False) -> None:
    for action in BUTTONS:
        centre, _ = _place(action, crowded)
        image = _button_image(action, action in held, action == "special" and special_ready)
        surface.blit(image, image.get_rect(center=centre))


@lru_cache(maxsize=32)
def _button_image(action: str, down: bool, glowing: bool) -> pygame.Surface:
    """A see-through circle. Placeholder look, like every other shape in the game."""
    _, r = BUTTONS[action]
    image = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
    color = (255, 215, 110) if glowing else (255, 255, 255)
    pygame.draw.circle(image, (*color, 150 if down else 110 if glowing else 45), (r, r), r)
    pygame.draw.circle(image, (*color, 230 if glowing else 130), (r, r), r, 3)
    ink = (255, 255, 255, 230)
    if action in ("left", "right"):
        way = -1 if action == "left" else 1
        pygame.draw.polygon(image, ink, [(r + 18 * way, r), (r - 12 * way, r - 20), (r - 12 * way, r + 20)])
    elif action == "pause":
        for x in (r - 9, r + 3):
            pygame.draw.rect(image, ink, (x, r - 10, 6, 20), border_radius=2)
    else:
        label = art.text(LABELS[action], 26, (255, 255, 255))
        image.blit(label, label.get_rect(center=(r, r)))
    return image
