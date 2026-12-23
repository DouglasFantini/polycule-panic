"""Draw the placeholder home screen icon: four hero-coloured dots around a heart.

    python tools/make_placeholder_icon.py     -> web/icon-180.png, web/icon-512.png

Once there is a real icon, save it over those two files and delete this script.
"""

import sys
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from polycule_panic.heroes import HEROES  # noqa: E402


def draw_icon(size: int) -> pygame.Surface:
    big = pygame.Surface((1024, 1024))   # drawn large, then shrunk, for smooth edges
    big.fill((44, 30, 52))
    pink = (255, 140, 170)
    for x in (402, 622):
        pygame.draw.circle(big, pink, (x, 440), 130)
    pygame.draw.polygon(big, pink, [(290, 506), (734, 506), (512, 760)])
    for hero, spot in zip(HEROES, ((190, 190), (834, 190), (190, 834), (834, 834))):
        pygame.draw.circle(big, hero.color, spot, 90)
    return pygame.transform.smoothscale(big, (size, size))


if __name__ == "__main__":
    for size in (180, 512):
        pygame.image.save(draw_icon(size), ROOT / "web" / f"icon-{size}.png")
