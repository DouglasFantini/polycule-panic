"""Loads sprites, or draws a placeholder when the art isn't made yet.

This is the hand-off point for the concept artist: drop a PNG named after
the thing into assets/sprites/ (for example assets/sprites/wren.png)
and it shows up in game on the next run. No code change needed.
Until then, every entity is drawn as a coloured box with its initial.

Sprites are drawn facing RIGHT; the game flips them for facing left.
"""

from functools import cache, lru_cache
from pathlib import Path

import pygame

SPRITES_DIR = Path(__file__).resolve().parent.parent / "assets" / "sprites"


@cache
def _font(size: int) -> pygame.font.Font:
    return pygame.font.Font(None, size)


@lru_cache(maxsize=512)
def text(message: str, size: int, color: tuple[int, int, int]) -> pygame.Surface:
    """Render a line of text with pygame's built-in font.

    Most text is the same frame after frame, so finished lines are kept and
    reused. To change one (say, fade it with set_alpha), .copy() it first.
    """
    return _font(size).render(message, True, color)


@cache
def get_sprite(name: str, size: tuple[int, int], color: tuple[int, int, int], label: str = "") -> pygame.Surface:
    """Return the sprite for `name`, scaled to `size`.

    @cache means each sprite is loaded from disk only once, however many
    times we ask for it, so calling this every frame is cheap.
    """
    path = SPRITES_DIR / f"{name}.png"
    if path.exists():
        image = pygame.image.load(path)
        if pygame.display.get_surface() is not None:
            image = image.convert_alpha()  # faster to draw
        return pygame.transform.scale(image, size)
    return _placeholder(size, color, label)


def has_sprite(name: str) -> bool:
    """True once the artist has dropped assets/sprites/<name>.png in."""
    return (SPRITES_DIR / f"{name}.png").exists()


def _placeholder(size: tuple[int, int], color: tuple[int, int, int], label: str) -> pygame.Surface:
    surface = pygame.Surface(size, pygame.SRCALPHA)
    rect = surface.get_rect()
    pygame.draw.rect(surface, color, rect, border_radius=6)
    darker = tuple(max(0, c - 60) for c in color)
    pygame.draw.rect(surface, darker, rect, width=2, border_radius=6)
    # An "eye" on the right side shows which way the sprite faces.
    eye_y = rect.height // 4
    pygame.draw.circle(surface, (255, 255, 255), (rect.width - 8, eye_y), 4)
    pygame.draw.circle(surface, (20, 20, 20), (rect.width - 6, eye_y), 2)
    if label:
        letter = text(label, 26, darker)
        surface.blit(letter, letter.get_rect(center=(rect.centerx - 2, rect.centery + 4)))
    return surface
