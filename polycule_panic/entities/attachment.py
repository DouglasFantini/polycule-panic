"""The Clinger and the Bolter: two enemies who react to your DISTANCE.

Neither is a villain. Each learned a habit to feel safe, and the habit gets
in the way. Work out what it needs and the fight gets much easier:

Clinger   scared of being left. The further away you are, the faster it
          runs after you, and hits don't make it let go. FACE IT AND STAND
          STILL for a moment: it calms down, sits, and is open to hits.
Bolter    scared of being crowded. Chase it and it runs, throwing excuses.
          GIVE IT SPACE (stop walking toward it) and it comes back to you
          by itself, curious and harmless.

Put them together and each one makes the other worse, which is the joke.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.enemy import Enemy, draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

CLINGER_LINES = ("Wait for me!", "Where are you going?", "Don't go!", "You up?", "Miss you already!")
BOLTER_LINES = ("Too fast!", "I need air.", "It's not you...", "Busy that day.", "Let's not label it.")
STILL = 40.0           # a hero slower than this (pixels per second) is standing still
OPEN_BONUS = 2         # hits count this many times while one has its guard down


class Clinger(Enemy):
    SPRITE = "clinger"
    SIZE = (28, 28)
    COLOR = (240, 150, 175)
    MAX_HP = 4
    NOTICE_RANGE = 520
    NEAR_SPEED = 90.0        # its speed right next to you...
    SPEED_PER_PIXEL = 0.55   # ...plus this much for every pixel between you
    TOP_SPEED = 330.0
    CALM_RANGE = 280
    CALM_AFTER = 0.45        # seconds of being looked at before it calms down
    CALM_TIME = 2.6
    HOP_SPEED = 700.0        # it hops up to you if you are on a platform

    def __init__(self, space, position):
        super().__init__(space, position)
        self.seen_timer = 0.0
        self.calm_timer = 0.0
        self.hop_timer = 0.0
        self.line = random.choice(CLINGER_LINES)

    @property
    def calm(self) -> bool:
        return self.calm_timer > 0

    @property
    def harmless(self) -> bool:
        return self.calm or super().harmless

    def act(self, dt: float, world: World) -> None:
        vx, vy = self.body.velocity
        if self.calm:
            self.calm_timer -= dt
            self.body.velocity = (0, vy)
            return
        hero = world.nearest_hero(self.position)
        to_hero = hero.position - self.position
        distance = to_hero.length()
        if distance > self.NOTICE_RANGE:
            self.body.velocity = (0, vy)
            return
        self.direction = 1 if to_hero.x > 0 else -1

        looked_at = hero.facing == -self.direction and abs(hero.body.velocity.x) < STILL
        if looked_at and distance < self.CALM_RANGE:
            self.seen_timer += dt
            if self.seen_timer >= self.CALM_AFTER:
                self.seen_timer, self.calm_timer = 0.0, self.CALM_TIME
                audio.play("clinger_calm")
                return
        else:
            self.seen_timer = 0.0

        if not physics.is_on_ground(self.body):
            return
        speed = min(self.TOP_SPEED, self.NEAR_SPEED + self.SPEED_PER_PIXEL * distance)
        if self.ledge_ahead() and not self.hunting:
            speed = 0.0
        self.hop_timer -= dt
        if to_hero.y < -60 and abs(to_hero.x) < 150 and self.hop_timer <= 0:
            self.hop_timer, vy = 1.2, -self.HOP_SPEED
        self.body.velocity = (self.direction * speed, vy)

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if self.calm:
            super().take_hit(damage * OPEN_BONUS, knockback)
        else:
            super().take_hit(damage, (0, 0))   # it holds on: no flying back...
            self.stun_timer = 0.0              # ...and no pause either

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        if self.calm:
            draw_heart(surface, (screen.centerx, screen.top - 12), 6)
        else:
            for dy in (-3, 5):   # two arms reaching for you
                shoulder = (screen.centerx + self.direction * 12, screen.centery + dy)
                pygame.draw.line(surface, self.COLOR, shoulder, (shoulder[0] + self.direction * 14, shoulder[1] - 3), 4)
            say(surface, screen, self.line)


class Bolter(Enemy):
    SPRITE = "bolter"
    SIZE = (26, 32)
    COLOR = (125, 195, 215)
    MAX_HP = 3
    NOTICE_RANGE = 520
    RUN_SPEED = 250.0
    WALK_SPEED = 95.0
    CROWDED = 250          # closer than this is too close
    SPACE_NEEDED = 1.1     # seconds without being chased before it gets curious
    THROW_EVERY = 1.9
    THROW_SPEED = 260.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.space_timer = 0.0
        self.throw_timer = 0.8
        self.curious = False
        self.line = random.choice(BOLTER_LINES)

    @property
    def harmless(self) -> bool:
        return self.curious or super().harmless

    def act(self, dt: float, world: World) -> None:
        vy = self.body.velocity.y
        hero = world.nearest_hero(self.position)
        to_hero = hero.position - self.position
        distance = to_hero.length()
        if distance > self.NOTICE_RANGE:
            self.body.velocity = (0, vy)
            return
        toward = 1 if to_hero.x > 0 else -1
        chased = hero.body.velocity.x * -toward > STILL
        if chased and distance < self.NOTICE_RANGE:
            self.space_timer = 0.0
            if self.curious and distance < self.CROWDED:
                self.curious = False
                self.line = random.choice(BOLTER_LINES)
                audio.play("bolter_spook")
        else:
            self.space_timer += dt
            if self.space_timer >= self.SPACE_NEEDED:
                self.curious = True

        if not physics.is_on_ground(self.body):
            return
        speed = 0.0
        self.direction = toward
        if self.curious:
            speed = self.WALK_SPEED if abs(to_hero.x) > 58 else 0.0
        elif distance < self.CROWDED:
            self.direction, speed = -toward, self.RUN_SPEED
        else:
            self._throw(dt, to_hero, world)
        cornered = physics.touching_wall(self.body) == self.direction
        if cornered or (self.ledge_ahead() and not self.hunting):
            speed = 0.0
        self.body.velocity = (self.direction * speed, vy)

    def _throw(self, dt: float, to_hero: pygame.Vector2, world: World) -> None:
        self.throw_timer -= dt
        if self.throw_timer > 0:
            return
        self.throw_timer = self.THROW_EVERY
        audio.play("bolter_throw")
        world.add_enemy_projectile(Projectile(
            pos=self.position + (0, -8), vel=to_hero.normalize() * self.THROW_SPEED, damage=1,
            size=(24, 20), color=self.COLOR, lifetime=2.4, style="letter", label="...", deflectable=True,
        ))

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage * (OPEN_BONUS if self.curious else 1), knockback)
        self.curious, self.space_timer = False, 0.0

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        say(surface, screen, "...hi" if self.curious else self.line)


def say(surface: pygame.Surface, screen: pygame.Rect, line: str, color=(240, 228, 220)) -> None:
    """A few words floating over something's head."""
    label = art.text(line, 20, color)
    surface.blit(label, label.get_rect(midbottom=(screen.centerx, screen.top - 8)))
