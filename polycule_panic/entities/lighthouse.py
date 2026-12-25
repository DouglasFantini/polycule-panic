"""Lamps in the dark (the Stormy Harbour): somewhere safe to come back to.

Away from a lamp a hero slowly gets cold. When the cold meter is full it
costs one health and starts again, so you explore outward from one light to
the next. Standing in a light warms you up, and the first visit to each lamp
heals 1. Lamps are the letter ! in a level file. Boss arenas are always lit.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio, settings
from polycule_panic.entities import particles

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LIGHT = 250              # how far a lamp shines, in pixels
COLD_TIME = 9.0          # seconds in the dark before it costs a health point
WARM_TIME = 0.8          # seconds in the light to warm up completely
SMALL = 6                # the darkness is painted this many times smaller, then blown up


class Lighthouses:
    def __init__(self, lamps: list[pygame.Rect], players: int):
        self.lamps = lamps
        self.lit: set[int] = set()
        self.cold = [0.0] * players
        self.age = 0.0
        size = (settings.SCREEN_WIDTH // SMALL + 1, settings.SCREEN_HEIGHT // SMALL + 1)
        self._dark = pygame.Surface(size, pygame.SRCALPHA)

    def update(self, dt: float, world: World) -> None:
        self.age += dt
        for i, hero in enumerate(world.heroes):
            if i in world.out:
                continue
            near = min(range(len(self.lamps)), key=lambda n: hero.position.distance_to(self.lamps[n].center))
            if world.gate_closed or hero.position.distance_to(self.lamps[near].center) < LIGHT:
                self.cold[i] = max(0.0, self.cold[i] - dt / WARM_TIME)
                if near not in self.lit and not world.gate_closed:
                    self.lit.add(near)
                    audio.play("lamp_lit")
                    world.heal_team(1)
                    world.add_effect(particles.FloatingText("Safe.", self.lamps[near].midtop, 28, (255, 230, 160)))
                continue
            self.cold[i] += dt / COLD_TIME
            if self.cold[i] >= 1.0:
                self.cold[i] = 0.4   # the next one comes sooner
                world._hurt_hero(hero, 1, hero.position.x - hero.facing)

    def draw(self, surface: pygame.Surface, camera: Camera, world: World) -> None:
        for i, lamp in enumerate(self.lamps):
            screen = camera.apply(lamp)
            pygame.draw.rect(surface, (205, 200, 195), (screen.centerx - 9, screen.top + 12, 18, screen.height - 12))
            pygame.draw.rect(surface, (190, 80, 80), (screen.centerx - 9, screen.centery, 18, 12))
            color = (255, 235, 150) if i in self.lit else (150, 140, 110)
            pygame.draw.circle(surface, color, (screen.centerx, screen.top + 6), 13)
        if not world.gate_closed:
            self._draw_darkness(surface, camera, world)
        for i, hero in enumerate(world.heroes):   # a little frost bar while it is getting colder
            if i not in world.out and self.cold[i] > 0.02:
                r = camera.apply(hero.rect)
                pygame.draw.rect(surface, (40, 50, 70), (r.centerx - 18, r.bottom + 5, 36, 5))
                pygame.draw.rect(surface, (150, 210, 255), (r.centerx - 18, r.bottom + 5, round(36 * self.cold[i]), 5))

    def _draw_darkness(self, surface: pygame.Surface, camera: Camera, world: World) -> None:
        dark = self._dark
        dark.fill((8, 10, 26, 165))
        flicker = 1 + 0.02 * math.sin(self.age * 5)
        glows = [(camera.apply(lamp).center, LIGHT * flicker) for lamp in self.lamps]
        glows += [(camera.apply(h.rect).center, 95) for h in world.active_heroes]
        for share, alpha in ((1.0, 105), (0.85, 55), (0.68, 0)):   # rings, darkest first
            for (x, y), radius in glows:
                pygame.draw.circle(dark, (8, 10, 26, alpha), (x // SMALL, y // SMALL), radius * share / SMALL)
        big = (dark.get_width() * SMALL, dark.get_height() * SMALL)
        surface.blit(pygame.transform.smoothscale(dark, big), (0, 0))
