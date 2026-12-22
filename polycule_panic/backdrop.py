"""What is behind the level: a sky and two layers of simple shapes.

The layers move slower than the ground (PARALLAX), which is all it takes to
make a flat screen look deep. Everything here is a placeholder drawn with
code. Real art wins: save a picture as

    assets/backgrounds/<name>.png       for example garden.png

and it replaces the shapes. It is scaled to the height of the screen, scrolls slowly,
and repeats sideways, so make its left and right edges match.

Each layer is drawn ONCE into a surface as wide as LAYER_WIDTH and then
only copied to the screen, so it costs almost nothing per frame.
"""

from __future__ import annotations

import math
import random
from functools import cache
from pathlib import Path

import pygame

from polycule_panic import settings

BACKGROUNDS_DIR = Path(__file__).resolve().parent.parent / "assets" / "backgrounds"
LAYER_WIDTH = 1280
FLOOR = 430            # roughly where the ground starts on screen
KEY = (255, 0, 255)    # "transparent" colour of a layer (cheaper than real alpha)
PARALLAX = (0.15, 0.4)

Color = tuple[int, int, int]


def draw(surface: pygame.Surface, name: str, color: Color, camera_x: float) -> None:
    """Fill the screen with the backdrop `name`, tinted from the level's background colour."""
    if not name:
        surface.fill(color)
        return
    sky, layers = _build(name, color)
    if sky is not None:
        surface.blit(sky, (0, 0))
    for layer, speed in layers:
        width = layer.get_width()
        x = -round(camera_x * speed) % -width   # always in (-width, 0]
        while x < settings.SCREEN_WIDTH:
            surface.blit(layer, (x, 0))
            x += width


@cache
def _build(name: str, color: Color) -> tuple[pygame.Surface | None, list[tuple[pygame.Surface, float]]]:
    path = BACKGROUNDS_DIR / f"{name}.png"
    if path.exists():
        image = pygame.image.load(path)
        scale = settings.SCREEN_HEIGHT / image.get_height()
        image = pygame.transform.smoothscale(image, (round(image.get_width() * scale), settings.SCREEN_HEIGHT))
        return None, [(_ready(image), PARALLAX[0])]
    far, near = _SCENES[name]
    layers = []
    for paint, speed, brightness in ((far, PARALLAX[0], 10), (near, PARALLAX[1], 20)):
        layer = pygame.Surface((LAYER_WIDTH, settings.SCREEN_HEIGHT))
        layer.fill(KEY)
        paint(layer, _lighter(color, brightness), random.Random(name))   # same "random" shapes every time
        layer.set_colorkey(KEY)
        layers.append((_ready(layer), speed))
    return _ready(_sky(color)), layers


def _ready(image: pygame.Surface) -> pygame.Surface:
    """Match the screen's pixel format, so copying it is as fast as possible."""
    return image.convert() if pygame.display.get_surface() is not None else image


def _lighter(color: Color, amount: int) -> Color:
    return tuple(max(0, min(255, c + amount)) for c in color)


def _sky(color: Color) -> pygame.Surface:
    """Darker at the top, lighter near the ground."""
    sky = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
    for y in range(settings.SCREEN_HEIGHT):
        amount = round(-12 + 26 * min(1.0, y / FLOOR))
        pygame.draw.line(sky, _lighter(color, amount), (0, y), (settings.SCREEN_WIDTH, y))
    return sky


# --- Small drawing helpers ----------------------------------------------------
# Anything near an edge is drawn again on the other side, so layers repeat
# without a visible seam.

def _wrap(x: float) -> tuple[float, float, float]:
    return x - LAYER_WIDTH, x, x + LAYER_WIDTH


def _circle(layer, color, x, y, radius, width=0) -> None:
    for wx in _wrap(x):
        pygame.draw.circle(layer, color, (wx, y), radius, width)


def _rect(layer, color, x, y, w, h, radius=0) -> None:
    for wx in _wrap(x):
        pygame.draw.rect(layer, color, (wx, y, w, h), border_radius=radius)


def _polygon(layer, color, points) -> None:
    for dx in _wrap(0):
        pygame.draw.polygon(layer, color, [(x + dx, y) for x, y in points])


# --- The scenes: paint(layer, color, rng) ---------------------------------------

def _hills(layer, color, rng) -> None:
    for i in range(8):
        _circle(layer, color, i * LAYER_WIDTH / 8 + rng.randint(-30, 30), FLOOR + 120, rng.randint(190, 270))


def _rose_bushes(layer, color, rng) -> None:
    bloom = _lighter(color, 22)
    for i in range(9):
        x = i * LAYER_WIDTH / 9 + rng.randint(-25, 25)
        height = rng.randint(60, 170)
        # A curling stem with thorns, and a round rose on top.
        points = [(x + 14 * math.sin(t * 1.1), FLOOR + 10 - t * height / 8) for t in range(9)]
        for dx in _wrap(0):
            pygame.draw.lines(layer, color, False, [(px + dx, py) for px, py in points], 7)
        for px, py in points[1:-1:2]:
            _polygon(layer, color, [(px, py - 5), (px + 16, py - 9), (px, py + 5)])
        top = points[-1]
        _circle(layer, color, *top, 24)
        _circle(layer, bloom, *top, 15, 3)
        _circle(layer, bloom, *top, 6)
    _rect(layer, color, 0, FLOOR, LAYER_WIDTH, 120)


def _gear(layer, color, x, y, radius, teeth) -> None:
    for i in range(teeth):
        a = math.tau * i / teeth
        c, s = math.cos(a), math.sin(a)
        half, reach = radius * 0.13, radius * 1.18
        _polygon(layer, color, [(x + c * r - s * o, y + s * r + c * o)
                                for r, o in ((0, -half), (reach, -half), (reach, half), (0, half))])
    _circle(layer, color, x, y, radius)
    _circle(layer, KEY, x, y, radius * 0.45)
    _circle(layer, color, x, y, radius * 0.18)


def _big_gears(layer, color, rng) -> None:
    for i in range(5):
        _gear(layer, color, i * LAYER_WIDTH / 5 + 90, rng.randint(90, 400), rng.randint(70, 120), rng.randint(10, 14))


def _clock_towers(layer, color, rng) -> None:
    face = _lighter(color, 16)
    for i in range(4):
        x, w = i * LAYER_WIDTH / 4 + rng.randint(20, 90), rng.randint(90, 120)
        top = rng.randint(150, 240)
        _rect(layer, color, x, top, w, 500)
        _polygon(layer, color, [(x - 12, top), (x + w / 2, top - 70), (x + w + 12, top)])
        cx, cy = x + w / 2, top + 52
        _circle(layer, face, cx, cy, 32)
        for length, turn in ((24, rng.uniform(0, math.tau)), (15, rng.uniform(0, math.tau))):
            for wx in _wrap(cx):
                pygame.draw.line(layer, color, (wx, cy), (wx + length * math.cos(turn), cy + length * math.sin(turn)), 4)


def _city(layer, color, rng) -> None:
    window = _lighter(color, 26)
    x = 0
    while x < LAYER_WIDTH - 60:
        w, top = rng.randint(60, 110), rng.randint(230, 370)
        _rect(layer, color, x, top, w, 400)
        for wx in range(int(x) + 10, int(x + w) - 14, 20):
            for wy in range(top + 14, FLOOR - 10, 26):
                if rng.random() < 0.3:
                    _rect(layer, window, wx, wy, 8, 11)
        x += w + rng.randint(0, 18)


def _phone_poles(layer, color, rng) -> None:
    gap = LAYER_WIDTH // 4
    for i in range(4):
        x = i * gap + 60
        _rect(layer, color, x - 6, 130, 12, 420)
        for arm in (150, 185):
            _rect(layer, color, x - 48, arm, 96, 8)
            for side in (-42, 0, 42):
                # The wire sags between this pole and the next one.
                sag = 46 + abs(side) // 3
                points = [(x + side + gap * t / 12, arm + sag * 4 * (t / 12) * (1 - t / 12)) for t in range(13)]
                for dx in _wrap(0):
                    pygame.draw.lines(layer, color, False, [(px + dx, py) for px, py in points], 2)


def _windows(layer, color, rng) -> None:
    for i in range(6):
        x = i * LAYER_WIDTH / 6 + 40
        _rect(layer, color, x, 150, 100, 230)
        _circle(layer, color, x + 50, 150, 50)
        _rect(layer, _lighter(color, -10), x + 47, 104, 6, 276)
        _rect(layer, _lighter(color, -10), x, 230, 100, 6)


def _columns(layer, color, rng) -> None:
    groove = _lighter(color, -8)
    for i in range(4):
        x = i * LAYER_WIDTH / 4 + 100
        _rect(layer, color, x, 60, 64, 500)
        for g in range(3):
            _rect(layer, groove, x + 12 + g * 18, 80, 5, 480)
        _rect(layer, color, x - 14, 44, 92, 22, 4)
        _rect(layer, color, x - 14, FLOOR - 22, 92, 22, 4)
    _rect(layer, color, 0, 0, LAYER_WIDTH, 44)


def _stars(layer, color, rng) -> None:
    for _ in range(90):
        _circle(layer, _lighter(color, rng.randint(10, 70)), rng.randint(0, LAYER_WIDTH), rng.randint(0, 380), rng.choice((1, 1, 2)))


def _hearts(layer, color, rng) -> None:
    from polycule_panic.entities.enemy import draw_heart

    for i in range(10):
        x, y = i * LAYER_WIDTH / 10 + rng.randint(10, 60), rng.randint(60, 390)
        for wx in _wrap(x):
            draw_heart(layer, (round(wx), y), rng.choice((16, 26, 40)) if wx == x else 0, color)


_SCENES = {
    "garden": (_hills, _rose_bushes),
    "clockwork": (_big_gears, _clock_towers),
    "wires": (_city, _phone_poles),
    "court": (_windows, _columns),
    "hearts": (_stars, _hearts),
}
