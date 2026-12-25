"""The ending: what plays after the final boss falls.

The four heroes stand together while the story's last lines fade in, one
at a time, with hearts floating up behind them. Pressing jump shows the
rest of the lines at once; pressing it again goes back to the title.

All placeholder: coloured boxes for the heroes, like everywhere else,
until the real art arrives. The words are in LINES, easy to rewrite.
"""

from __future__ import annotations

import math
import random

import pygame

from polycule_panic import art, audio, save, settings
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.heroes import HEROES
from polycule_panic.input import InputManager, confirmed
from polycule_panic.ui import Footer

LINES = (
    "Jealousy. Scheduling. Miscommunication. Outside Judgment.",
    "None of them were really monsters.",
    "Just things every love runs into, sooner or later.",
    "Wren, Bram, Juniper and Rook set out to find true love.",
    "It turns out they had brought it with them all along.",
    "(They still argue about whose turn it is to do the dishes.)",
)
EXPANDED_FIRST_LINE = "Jealousy. Old arguments. Outside Judgment. Even the critic in the mirror."
LINE_EVERY = 2.4      # seconds between lines
FADE_TIME = 1.0       # seconds for a line to fade in
GOLD = (255, 225, 140)
SOFT = (215, 210, 225)
BACKGROUND = (26, 22, 40)


class EndingScene:
    def __init__(self, expanded: bool = False) -> None:
        self.lines = (EXPANDED_FIRST_LINE, *LINES[1:]) if expanded else LINES
        self.time = 0.0
        self.wait = 1.0   # ignore buttons still being mashed from the fight
        self.hearts: list[list[float]] = []   # [x, y, speed, size, wobble phase]
        self.heart_timer = 0.0
        self.footer = Footer((("confirm",), "Skip"))
        audio.play_music("ending")

    @property
    def all_shown(self) -> bool:
        return self.time >= LINE_EVERY * (len(LINES) - 1) + FADE_TIME

    def handle_key(self, key: int):
        return None

    def update(self, dt: float, inputs: InputManager):
        from polycule_panic.menus import TitleScene

        self.time += dt
        self.wait -= dt
        self._update_hearts(dt)
        self.footer.hints = ((("confirm",), "Title screen" if self.all_shown else "Skip"),)
        self.footer.update(inputs)
        if self.wait <= 0 and confirmed(inputs.any):
            audio.play("menu_select")
            if not self.all_shown:
                self.time = LINE_EVERY * (len(LINES) - 1) + FADE_TIME  # show the rest
                self.wait = 0.4
            else:
                return TitleScene()
        return None

    def _update_hearts(self, dt: float) -> None:
        self.heart_timer -= dt
        if self.heart_timer <= 0:
            self.heart_timer = 0.35
            x = random.uniform(80, settings.SCREEN_WIDTH - 80)
            self.hearts.append([x, settings.SCREEN_HEIGHT + 20, random.uniform(30, 60), random.randint(5, 10), random.uniform(0, 6)])
        for heart in self.hearts:
            heart[1] -= heart[2] * dt
            heart[4] += dt
        self.hearts = [h for h in self.hearts if h[1] > -20]

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(BACKGROUND)
        w = settings.SCREEN_WIDTH
        for x, y, _speed, size, phase in self.hearts:
            draw_heart(surface, (round(x + 10 * math.sin(phase * 2)), round(y)), size, (120, 60, 95))

        # The four of them, side by side, holding hands.
        spacing = 90
        start = w // 2 - spacing * (len(HEROES) - 1) // 2
        ground = 470
        hands_y = ground - 40
        pygame.draw.line(surface, (255, 150, 180), (start, hands_y), (start + spacing * (len(HEROES) - 1), hands_y), 3)
        for i, hero in enumerate(HEROES):
            bob = round(3 * math.sin(self.time * 2.5 + i))
            size = (round(hero.size[0] * 1.5), round(hero.size[1] * 1.5))
            sprite = art.get_sprite(hero.key, size, hero.color, hero.name[0])
            rect = sprite.get_rect(midbottom=(start + i * spacing, ground + bob))
            surface.blit(sprite, rect)
            _center(surface, art.text(hero.name, 20, SOFT), rect.centerx, ground + 16)
        pygame.draw.line(surface, (90, 80, 110), (start - 80, ground + 2), (start + spacing * 3 + 80, ground + 2), 2)

        for i, line in enumerate(self.lines):
            alpha = (self.time - i * LINE_EVERY) / FADE_TIME
            if alpha <= 0:
                break
            color = GOLD if i == 4 else SOFT
            image = art.text(line, 28 if i < len(LINES) - 1 else 22, color).copy()
            image.set_alpha(round(255 * min(1.0, alpha)))
            _center(surface, image, w // 2, 40 + i * 42)

        if self.all_shown:
            _center(surface, art.text("THE END", 48, (255, 140, 170)), w // 2, 318)
            letters = save.progress().letters
            _center(surface, art.text(f"Thank you for playing!   Love letters saved: {letters}", 22, SOFT), w // 2, 356)
        self.footer.draw(surface)


def _center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))
