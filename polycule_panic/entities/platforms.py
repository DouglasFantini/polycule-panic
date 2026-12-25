"""Ground that moves: crumbling floors and scale pans.

Both are KINEMATIC pymunk bodies: we decide how fast they move, and pymunk
carries or pushes whoever stands on them. The World keeps them in
world.platforms and counts them as solid (World.solid_rects).

Crumble    (letter %) shakes when stood on, falls, and grows back later.
ScalePair  (letters < and >) two pans on one rope. Stand on one: it sinks and
           the other goes up. Jump across before yours is too low!
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import audio, physics

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

STAND_MARGIN = 6    # feet this close to the top count as standing on it


class Platform:
    def __init__(self, space: pymunk.Space, rect: pygame.Rect):
        self.space = space
        self.home = rect.copy()
        self.body = pymunk.Body(body_type=pymunk.Body.KINEMATIC)
        self.body.position = rect.center
        self.shape = pymunk.Poly.create_box(self.body, rect.size)
        self.shape.friction = 1.0
        self.shape.filter = physics.WORLD_FILTER
        space.add(self.body, self.shape)
        self.solid = True

    @property
    def rect(self) -> pygame.Rect:
        r = self.home.copy()
        r.center = (round(self.body.position.x), round(self.body.position.y))
        return r

    def carries(self, hero) -> bool:
        r, feet = self.rect, hero.rect
        return (self.solid and hero.on_ground and abs(feet.bottom - r.top) <= STAND_MARGIN
                and feet.right > r.left and feet.left < r.right)

    def set_solid(self, solid: bool) -> None:
        if solid != self.solid:
            self.solid = solid
            (self.space.add if solid else self.space.remove)(self.shape)

    def update(self, dt: float, world: World) -> None:
        raise NotImplementedError

    def draw(self, surface: pygame.Surface, camera: Camera, theme) -> None:
        raise NotImplementedError


class Crumble(Platform):
    SHAKE_TIME = 0.55      # seconds between the first step and the fall
    GONE_TIME = 2.6
    WARN_TIME = 0.5        # its outline shows this long before it is back

    def __init__(self, space: pymunk.Space, rect: pygame.Rect):
        super().__init__(space, rect)
        self.state, self.timer = "whole", 0.0

    def update(self, dt: float, world: World) -> None:
        self.timer -= dt
        if self.state == "whole":
            if any(self.carries(h) for h in world.active_heroes):
                self.state, self.timer = "shaking", self.SHAKE_TIME
                audio.play("floor_crack")
        elif self.state == "shaking" and self.timer <= 0:
            self.state, self.timer = "gone", self.GONE_TIME
            self.set_solid(False)
            audio.play("floor_fall")
        elif self.state == "gone" and self.timer <= 0:
            # Never grow back inside somebody.
            if not any(self.home.colliderect(h.rect) for h in world.active_heroes):
                self.state = "whole"
                self.set_solid(True)

    def draw(self, surface: pygame.Surface, camera: Camera, theme) -> None:
        screen = camera.apply(self.home)
        if self.state == "gone":
            age = self.GONE_TIME - self.timer
            if age < 0.5:      # falling away
                pygame.draw.rect(surface, theme.tile, screen.move(0, round(900 * age * age)), border_radius=3)
            elif self.timer < self.WARN_TIME:
                pygame.draw.rect(surface, theme.tile_edge, screen, 1, border_radius=3)
            return
        if self.state == "shaking":
            screen = screen.move(round(3 * math.sin(self.timer * 70)), 0)
        pygame.draw.rect(surface, theme.tile, screen, border_radius=3)
        pygame.draw.rect(surface, theme.tile_edge, (*screen.topleft, screen.width, 4))
        for i in range(screen.width // 32):    # zigzag cracks say "careful"
            x = screen.left + 8 + i * 32
            pygame.draw.lines(surface, (40, 28, 32), False, [(x, screen.top + 4), (x + 7, screen.top + 12),
                                                             (x + 2, screen.top + 19), (x + 10, screen.bottom - 3)], 2)


class Pan(Platform):
    """One side of a ScalePair, which does the thinking."""

    def update(self, dt: float, world: World) -> None:
        pass

    def draw(self, surface: pygame.Surface, camera: Camera, theme) -> None:
        screen = camera.apply(self.rect)
        for x in (screen.left + 3, screen.right - 4):   # the ropes, up to the sky
            pygame.draw.line(surface, (170, 150, 120), (x, screen.top), (x, -10), 2)
        pygame.draw.rect(surface, theme.tile, screen, border_radius=8)
        pygame.draw.rect(surface, theme.tile_edge, (*screen.topleft, screen.width, 5), border_radius=4)


class ScalePair:
    TRAVEL = 56            # how far a pan sinks or rises. Twice this must be less than a jump
    SPEED = 75.0

    def __init__(self, left: Pan, right: Pan):
        self.pans = (left, right)
        self.tilt = 0.0    # > 0: the left pan is lower

    def update(self, dt: float, world: World) -> None:
        left, right = (sum(pan.carries(h) for h in world.active_heroes) for pan in self.pans)
        wanted = self.TRAVEL * ((left > right) - (left < right))
        step = self.SPEED * dt * (1.0 if left or right else 0.6)   # drifts back when nobody is on it
        self.tilt += max(-step, min(step, wanted - self.tilt))
        for pan, side in zip(self.pans, (1, -1)):
            goal = pan.home.centery + side * self.tilt
            pan.body.velocity = (0, (goal - pan.body.position.y) / dt)
