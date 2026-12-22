"""The Gatekeeper (Court of Opinion): "That's not a REAL relationship."

It walks slowly toward you behind a big shield of opinions. Hits from the
front bounce off, so there are three answers:

    dash through it and hit it from behind (it turns around slowly)
    hit it hard: anything that does GUARD_BREAKING_DAMAGE or more, like
        Bram's hammer or a superpower, smashes the guard
    keep at it: GUARD_STRENGTH blocked hits also wear the guard down

With its guard broken it stands there stunned, open from every side.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio, physics
from polycule_panic.entities.enemy import Enemy, draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LINES = (
    "But who's the MAIN one?", "Pick one!", "That's not a thing.", "Is it a phase?",
    "I could never.", "So you're just friends?",
)
GUARD_BREAKING_DAMAGE = 3
GUARD_STRENGTH = 5       # weaker hits it can block before the guard gives way


class Gatekeeper(Enemy):
    SPRITE = "gatekeeper"
    SIZE = (34, 48)
    COLOR = (150, 140, 170)
    MAX_HP = 5
    MASS = 3.0
    KNOCKBACK_TAKEN = 0.4
    SPEED = 60.0
    NOTICE_RANGE = 480
    TURN_TIME = 0.75       # seconds it takes to notice you got behind it
    BROKEN_TIME = 2.2
    SPEAK_EVERY = 4.0

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        # Taller than a tile: lift it so its feet start on the tile's floor.
        x, y = position
        super().__init__(space, (x, y - (self.SIZE[1] - 32) / 2))
        self.guard = GUARD_STRENGTH
        self.broken_timer = 0.0
        self.turn_timer = 0.0
        self.line = ""
        self.line_timer = 0.0
        self.speak_timer = random.uniform(0.3, 1.5)

    @property
    def guarding(self) -> bool:
        return self.broken_timer <= 0 and self.charm_timer <= 0

    @property
    def harmless(self) -> bool:
        return self.broken_timer > 0 or super().harmless

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        """Called by the World before a hit counts. A blow pushing LEFT came
        from the right, so it is blocked if we face right (and the reverse)."""
        from_front = knockback[0] * self.direction < 0
        if not self.guarding or not from_front:
            return False
        self.guard -= 1
        if damage >= GUARD_BREAKING_DAMAGE or self.guard <= 0:
            self.guard = GUARD_STRENGTH
            self.broken_timer = self.BROKEN_TIME
            self.line, self.line_timer = "...I don't make the rules!", 1.6
            self.body.velocity = (0, self.body.velocity.y)
            audio.play("guard_break")
            return False   # the blow that breaks the guard also lands
        return True

    def update(self, dt: float, world: World) -> None:
        self.line_timer = max(0.0, self.line_timer - dt)
        super().update(dt, world)

    def act(self, dt: float, world: World) -> None:
        vy = self.body.velocity.y
        if self.broken_timer > 0:
            self.broken_timer -= dt
            self.body.velocity = (0, vy)
            return
        to_hero = world.nearest_hero(self.position).position - self.position
        if to_hero.length() > self.NOTICE_RANGE or not physics.is_on_ground(self.body):
            self.body.velocity = (0, vy)
            return

        side = 1 if to_hero.x > 0 else -1
        if side != self.direction:
            self.turn_timer += dt
            if self.turn_timer >= self.TURN_TIME:
                self.direction, self.turn_timer = side, 0.0
            self.body.velocity = (0, vy)
        else:
            self.turn_timer = 0.0
            blocked = (self.ledge_ahead() and not self.hunting) or physics.touching_wall(self.body) == self.direction
            self.body.velocity = (0 if blocked else self.direction * self.SPEED, vy)

        self.speak_timer -= dt
        if self.speak_timer <= 0:
            self.speak_timer = self.SPEAK_EVERY + random.uniform(0, 2)
            self.line, self.line_timer = random.choice(LINES), 1.8

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        if self.guarding:
            # The shield leans toward you, and cracks as the guard wears down.
            shield = pygame.Rect(0, 0, 10, screen.height + 4)
            shield.center = (screen.centerx + self.direction * (screen.width // 2 + 5), screen.centery - 2)
            pygame.draw.rect(surface, (235, 200, 110), shield, border_radius=4)
            pygame.draw.rect(surface, (120, 95, 50), shield, 2, border_radius=4)
            for i in range(GUARD_STRENGTH - self.guard):
                y = shield.top + 8 + i * 9
                pygame.draw.line(surface, (70, 50, 40), (shield.left + 1, y), (shield.right - 2, y + 5), 2)
        elif self.broken_timer > 0:
            for i in range(3):
                offset = pygame.Vector2(18, 0).rotate(self.broken_timer * 300 + i * 120)
                pygame.draw.circle(surface, (255, 240, 120), (screen.centerx + offset.x, screen.top - 8 + offset.y / 3), 3)
        if self.line_timer > 0:
            label = art.text(self.line, 20, (240, 228, 200))
            surface.blit(label, label.get_rect(midbottom=(screen.centerx, screen.top - 16)))
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 12), 7)
