"""The Ghoster (Crossed Wires and later): it reads your messages and vanishes.

A tiny state machine with three states:

    hidden     almost invisible. It drifts through walls toward a spot behind
               you. Nothing can hit it, and it can't hurt you.
    appearing  "seen 3:42 am". It fades in where it is: the telegraph.
    lunging    it dashes at where you WERE when it appeared. Now it hurts,
               and now you can hit it. Then it ghosts you again.

So the answer is to wait for it, step (or dash) aside, and hit it while it
is solid.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio
from polycule_panic.entities.enemy import Enemy, _no_gravity, draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LINES = ("seen 3:42 am", "typing...", "new phone, who dis?", "sorry, just saw this", "last seen recently")


class Ghoster(Enemy):
    SPRITE = "ghoster"
    SIZE = (30, 34)
    COLOR = (190, 200, 235)
    MAX_HP = 3
    NOTICE_RANGE = 460
    DRIFT_SPEED = 210.0
    LUNGE_SPEED = 430.0
    HIDE_TIME = 1.6
    APPEAR_TIME = 0.6
    LUNGE_TIME = 0.55
    LINGER_TIME = 0.9      # solid but tired after the lunge: your turn
    KNOCKBACK_TAKEN = 0.6

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        # Ghosts go through walls: this shape bumps into nothing at all.
        self.shape.filter = pymunk.ShapeFilter(categories=0, mask=0)
        self.state = "hidden"
        self.timer = self.HIDE_TIME
        self.aim = pygame.Vector2(1, 0)
        self.line = LINES[0]

    @property
    def targetable(self) -> bool:
        return self.state != "hidden"

    @property
    def harmless(self) -> bool:
        return self.state != "lunging" or super().harmless

    def act(self, dt: float, world: World) -> None:
        hero = world.nearest_hero(self.position)
        to_hero = hero.position - self.position
        if self.state == "hidden":
            if to_hero.length() > self.NOTICE_RANGE:
                self.body.velocity = (0, 0)
                return
            self.timer -= dt
            # Sneak to a spot behind the hero's back.
            goal = hero.position + pygame.Vector2(-150 * hero.facing, -30)
            way = goal - self.position
            arrived = way.length() < 24
            if not arrived:
                way.scale_to_length(self.DRIFT_SPEED)
            self.body.velocity = (0, 0) if arrived else tuple(way)
            if self.timer <= 0:
                self.line = random.choice(LINES)
                self._enter("appearing", self.APPEAR_TIME)
                audio.play("ghost_appear")
            self.direction = 1 if to_hero.x > 0 else -1
            return

        self.timer -= dt
        if self.state == "appearing":
            self.body.velocity = (0, 0)
            self.direction = 1 if to_hero.x > 0 else -1
            if self.timer <= 0:
                self.aim = to_hero.normalize() if to_hero.length() > 1 else pygame.Vector2(self.direction, 0)
                self._enter("lunging", self.LUNGE_TIME)
        elif self.state == "lunging":
            self.body.velocity = tuple(self.aim * self.LUNGE_SPEED)
            if self.timer <= 0:
                self._enter("lingering", self.LINGER_TIME)
        elif self.state == "lingering":
            self.body.velocity = (0, 0)
            if self.timer <= 0:
                self._enter("hidden", self.HIDE_TIME)

    def _enter(self, state: str, timer: float) -> None:
        self.state, self.timer = state, timer

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        color = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "").copy()
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        alpha = {"hidden": 36, "lunging": 255, "lingering": 190}.get(self.state, 0)
        if self.state == "appearing":
            alpha = 36 + round(200 * (1 - max(0.0, self.timer) / self.APPEAR_TIME))
        sprite.set_alpha(alpha)
        screen = camera.apply(self.rect)
        surface.blit(sprite, screen)
        if self.state == "appearing":
            label = art.text(self.line, 20, (215, 222, 250))
            surface.blit(label, label.get_rect(midbottom=(screen.centerx, screen.top - 6)))
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 12), 7)
