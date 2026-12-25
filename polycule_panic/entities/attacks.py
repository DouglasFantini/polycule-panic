"""The two kinds of damage in the game.

Hitbox:      a rectangle that exists for a short time (a sword swing).
Projectile:  something that flies and hits (an arrow, a spell).

Both are plain pygame.Rect checks, not pymunk shapes. Attacks don't need
real physics, and rectangles are easy to read, draw and debug (press F1
in game to see them).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from polycule_panic.entities.enemy import Enemy


@dataclass
class Hitbox:
    rect: pygame.Rect
    damage: int
    knockback: tuple[float, float]  # velocity given to whatever gets hit
    lifetime: float                 # seconds left before it disappears
    color: tuple[int, int, int] = (255, 255, 255)
    charges_special: bool = True    # landing it fills the superpower meter
    owner: object = None            # the Hero who made it (set by the World)
    # Remember who we've hit, so one swing hits each enemy only once.
    already_hit: set[int] = field(default_factory=set)

    @property
    def alive(self) -> bool:
        return self.lifetime > 0

    def update(self, dt: float) -> None:
        self.lifetime -= dt


@dataclass
class Projectile:
    pos: pygame.Vector2
    vel: pygame.Vector2
    damage: int
    size: tuple[int, int]
    color: tuple[int, int, int]
    lifetime: float = 2.0
    pierce: bool = False           # keeps flying after hitting an enemy
    homing: float = 0.0            # how fast it turns toward enemies (rad/s)
    knockback: float = 200.0
    through_walls: bool = False    # superpowers ignore the scenery
    charges_special: bool = True   # superpower attacks don't refill the meter
    style: str = "orb"             # how the world draws it: "orb", "block", "static", "letter" or "wave"
    label: str = ""                # a letter drawn on it (style "letter")
    mix_up: float = 0.0            # seconds it swaps a hero's left and right (see World.mix_up)
    deflectable: bool = False      # an enemy shot that a swing can bat back
    on_hit: object = None          # an enemy shot may call on_hit(hero, world) when it lands
    owner: object = None           # the Hero who fired it (set by the World)
    already_hit: set[int] = field(default_factory=set)
    dead: bool = False

    @property
    def rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, *self.size)
        r.center = (round(self.pos.x), round(self.pos.y))
        return r

    @property
    def alive(self) -> bool:
        return not self.dead and self.lifetime > 0

    def update(self, dt: float, enemies: list[Enemy]) -> None:
        self.lifetime -= dt
        targets = [e for e in enemies if e.targetable]
        if self.homing and targets:
            self._steer_toward_nearest(dt, targets)
        self.pos += self.vel * dt

    def _steer_toward_nearest(self, dt: float, enemies: list[Enemy]) -> None:
        """Rotate our velocity a little toward the closest enemy.

        Turning by at most `homing * dt` radians per frame gives a smooth
        curve instead of an instant snap, so the spell feels magical
        rather than like a laser.
        """
        target = min(enemies, key=lambda e: self.pos.distance_to(e.position))
        wanted = target.position - self.pos
        if wanted.length_squared() == 0:
            return
        angle = self.vel.angle_to(wanted)          # degrees, -360..360
        angle = (angle + 180) % 360 - 180          # shortest way round
        max_turn = self.homing * dt * 57.2958      # radians -> degrees
        self.vel.rotate_ip(max(-max_turn, min(max_turn, angle)))
