"""The first enemy: a jealous imp that patrols back and forth.

Simple "patrol" AI: walk until you hit a wall or reach a ledge, then turn
around. Touching it hurts the hero (checked in World.update).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, physics, settings

if TYPE_CHECKING:
    from polycule_panic.camera import Camera

WORLD_ONLY = pymunk.ShapeFilter(mask=physics.CAT_WORLD)


class Imp:
    SIZE = (26, 30)
    SPEED = 80.0
    MAX_HP = 3
    CONTACT_DAMAGE = 1
    STUN_TIME = 0.35   # after a hit it flies back instead of walking

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        self.space = space
        self.body, self.shape = physics.create_character_body(
            space, position, self.SIZE, mass=1.0, shape_filter=physics.ENEMY_FILTER
        )
        self.hp = self.MAX_HP
        self.direction = -1
        self.stun_timer = 0.0
        self.flash_timer = 0.0

    @property
    def position(self) -> pygame.Vector2:
        return pygame.Vector2(self.body.position.x, self.body.position.y)

    @property
    def rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, *self.SIZE)
        r.center = (round(self.body.position.x), round(self.body.position.y))
        return r

    @property
    def is_dead(self) -> bool:
        return self.hp <= 0

    def update(self, dt: float) -> None:
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return  # let the knockback velocity play out

        if physics.is_on_ground(self.body):
            wall = physics.touching_wall(self.body)
            if wall == self.direction or self._ledge_ahead():
                self.direction *= -1
            self.body.velocity = (self.direction * self.SPEED, self.body.velocity.y)

    def _ledge_ahead(self) -> bool:
        """Cast a short ray down just in front of our feet. No ground = ledge."""
        r = self.rect
        x = r.centerx + self.direction * (r.width / 2 + 4)
        hit = self.space.segment_query_first((x, r.bottom - 2), (x, r.bottom + 12), 0, WORLD_ONLY)
        return hit is None

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        self.hp -= damage
        self.stun_timer = self.STUN_TIME
        self.flash_timer = 0.1
        self.body.velocity = knockback

    def remove_from(self, space: pymunk.Space) -> None:
        space.remove(self.body, self.shape)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        color = (255, 255, 255) if self.flash_timer > 0 else settings.ENEMY_COLOR
        sprite = art.get_sprite("imp", self.SIZE, color, "")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        surface.blit(sprite, camera.apply(self.rect))
