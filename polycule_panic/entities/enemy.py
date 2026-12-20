"""The small enemies of the Garden of Thorns.

Enemy       what every enemy shares: health, getting hit, being charmed
Imp         a jealous imp that patrols back and forth on the ground
Gossip      a flying whisper that follows you and spits rumours

The boss (entities/boss.py) is an Enemy too, so attacks, superpowers and
the world treat all of them the same way.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, physics, settings
from polycule_panic.entities.attacks import Projectile

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

WORLD_ONLY = pymunk.ShapeFilter(mask=physics.CAT_WORLD)


class Enemy:
    """Base class. Subclasses set the class constants and write `act`."""

    SPRITE = "imp"               # assets/sprites/<SPRITE>.png replaces the box
    SIZE = (26, 30)
    COLOR = settings.ENEMY_COLOR
    MAX_HP = 3
    CONTACT_DAMAGE = 1
    STUN_TIME = 0.35             # after a hit it flies back instead of acting
    CHARM_RESIST = 1.0           # the boss shrugs off charms faster (0.4)
    MASS = 1.0
    KNOCKBACK_TAKEN = 1.0        # <1 for enemies that barely budge when hit

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        self.space = space
        self.body, self.shape = physics.create_character_body(
            space, position, self.SIZE, mass=self.MASS, shape_filter=physics.ENEMY_FILTER
        )
        self.hp = self.MAX_HP
        self.direction = -1
        self.stun_timer = 0.0
        self.flash_timer = 0.0
        self.charm_timer = 0.0   # Wren's superpower: charmed enemies freeze

    # --- Read-only views --------------------------------------------------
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

    @property
    def harmless(self) -> bool:
        """True while touching it does not hurt (charmed, asleep...)."""
        return self.charm_timer > 0

    @property
    def targetable(self) -> bool:
        """Homing spells and superpowers only aim at targetable enemies."""
        return True

    # --- Every frame ------------------------------------------------------
    def update(self, dt: float, world: World) -> None:
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.charm_timer > 0:
            self.charm_timer -= dt
            self.body.velocity = (0, self.body.velocity.y)
            return
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return  # let the knockback velocity play out
        self.act(dt, world)

    def act(self, dt: float, world: World) -> None:
        """What this enemy does when it is free to move. Override me."""

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if not self.targetable:
            return
        self.hp -= damage
        self.stun_timer = self.STUN_TIME
        self.flash_timer = 0.1
        self.charm_timer = 0.0  # a hit breaks the spell
        kx, ky = knockback
        self.body.velocity = (kx * self.KNOCKBACK_TAKEN, ky * self.KNOCKBACK_TAKEN)

    def charm(self, seconds: float) -> None:
        if self.targetable:
            self.charm_timer = seconds * self.CHARM_RESIST

    def remove_from(self, space: pymunk.Space) -> None:
        space.remove(self.body, self.shape)

    # --- Drawing ----------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        color = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen_rect = camera.apply(self.rect)
        if self.flash_timer > 0:
            # Squashed by the blow for as long as it flashes white.
            w, h = screen_rect.width, screen_rect.height
            sprite = pygame.transform.scale(sprite, (round(w * 1.25), round(h * 0.8)))
            screen_rect = sprite.get_rect(midbottom=screen_rect.midbottom)
        surface.blit(sprite, screen_rect)
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 12)), 7)


class Imp(Enemy):
    """Simple "patrol" AI: walk until a wall or a ledge, then turn around."""

    SPRITE = "imp"
    SIZE = (26, 30)
    SPEED = 80.0
    MAX_HP = 3

    def act(self, dt: float, world: World) -> None:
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


def _no_gravity(body: pymunk.Body, gravity, damping: float, dt: float) -> None:
    """pymunk calls this instead of its usual velocity update: gravity off."""
    pymunk.Body.update_velocity(body, (0, 0), damping, dt)


class Gossip(Enemy):
    """A flying whisper. Hovers above you and spits slow rumour bubbles.

    It flies, so we switch gravity off for its body only (velocity_func).
    It still bumps into walls, which keeps it out of the ground.
    """

    SPRITE = "gossip"
    SIZE = (30, 22)
    COLOR = (170, 210, 120)
    MAX_HP = 2
    SPEED = 120.0
    NOTICE_RANGE = 460      # starts following when the hero is this close
    SHOOT_RANGE = 400
    SHOOT_EVERY = 2.4       # seconds between rumours
    KNOCKBACK_TAKEN = 0.7   # no gravity, so it would drift a long way

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.shoot_timer = 1.0
        self.age = 0.0

    def act(self, dt: float, world: World) -> None:
        self.age += dt
        hero_pos = world.hero.position
        to_hero = hero_pos - self.position
        if to_hero.length() > self.NOTICE_RANGE:
            self.body.velocity = (0, 0)
            return

        # Aim for a spot above the hero's head, and bob up and down.
        goal = hero_pos + pygame.Vector2(-90 * (1 if to_hero.x > 0 else -1), -150)
        goal.y += 25 * math.sin(self.age * 3.5)
        wanted = goal - self.position
        if wanted.length() > 8:
            wanted.scale_to_length(self.SPEED)
        self.body.velocity = tuple(wanted)
        self.direction = 1 if to_hero.x > 0 else -1

        self.shoot_timer -= dt
        if self.shoot_timer <= 0 and to_hero.length() < self.SHOOT_RANGE:
            self.shoot_timer = self.SHOOT_EVERY
            world.add_enemy_projectile(
                Projectile(
                    pos=self.position,
                    vel=to_hero.normalize() * 230,
                    damage=1,
                    size=(14, 14),
                    color=(200, 240, 140),
                    lifetime=2.5,
                )
            )


def draw_heart(surface: pygame.Surface, center: tuple[int, int], size: int, color=(255, 110, 160)) -> None:
    """A little heart made of two circles and a triangle."""
    x, y = center
    r = size // 2
    pygame.draw.circle(surface, color, (x - r, y), r + 1)
    pygame.draw.circle(surface, color, (x + r, y), r + 1)
    pygame.draw.polygon(surface, color, [(x - size - 1, y + 1), (x + size + 1, y + 1), (x, y + size + 2)])
