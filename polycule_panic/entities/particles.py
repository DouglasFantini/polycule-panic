"""Little bursts of placeholder squares: dust when you jump and land, a pop
when an enemy is defeated. Pure decoration, so they never touch physics.

A Burst is an Effect (see superpowers.py), so the world updates and draws
it with the other effects and removes it when its lifetime runs out.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

PARTICLE_GRAVITY = 900.0


class Burst(Effect):
    def __init__(
        self,
        pos: tuple[float, float],
        color: tuple[int, int, int],
        count: int = 8,
        speed: float = 160.0,
        size: int = 5,
        lifetime: float = 0.35,
        angle: float = -math.pi / 2,   # middle of the spray; -pi/2 is straight up
        spread: float = math.pi,       # how wide the spray fans out
        gravity: bool = True,
    ):
        super().__init__(lifetime)
        self.start_lifetime = lifetime
        self.color = color
        self.size = size
        self.gravity = PARTICLE_GRAVITY if gravity else 0.0
        self.particles: list[list[pygame.Vector2]] = []
        for _ in range(count):
            a = angle + random.uniform(-spread / 2, spread / 2)
            v = pygame.Vector2(math.cos(a), math.sin(a)) * speed * random.uniform(0.4, 1.0)
            self.particles.append([pygame.Vector2(pos), v])

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        for pos, vel in self.particles:
            vel.y += self.gravity * dt
            vel *= 0.9 ** (dt * 60)  # air drag
            pos += vel * dt

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        # Squares shrink as the burst fades out.
        size = max(1, round(self.size * self.lifetime / self.start_lifetime))
        for pos, _ in self.particles:
            x, y = camera.apply_point(pos)
            pygame.draw.rect(surface, self.color, (x - size // 2, y - size // 2, size, size))


def dust(pos: tuple[float, float], strength: float = 1.0) -> Burst:
    """Puffs out sideways from the hero's feet (jumping, landing)."""
    return Burst(pos, (190, 185, 170), count=round(4 + 6 * strength), speed=60 + 120 * strength,
                 size=4, lifetime=0.3, angle=-math.pi / 2, spread=math.pi * 0.9, gravity=False)


def pop(pos: tuple[float, float], color: tuple[int, int, int]) -> Burst:
    """A defeated enemy bursts into its own colour."""
    return Burst(pos, color, count=14, speed=320, size=7, lifetime=0.5, spread=math.tau)
