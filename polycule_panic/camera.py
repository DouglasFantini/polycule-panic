"""Decides which part of the level is on screen.

The world is bigger than the window. The camera keeps an offset and every
draw call subtracts it: world position -> screen position.
"""

import random

import pygame

from polycule_panic import settings


class Camera:
    FOLLOW_SPEED = 8.0   # higher = snappier, lower = floatier

    def __init__(self, level_width: int, level_height: int):
        self.level_width = level_width
        self.level_height = level_height
        self.offset = pygame.Vector2(0, 0)
        self.shake_amount = 0.0
        self._shake_offset = pygame.Vector2(0, 0)
        # The part of the level the camera may show (left, right).
        self.min_x, self.max_x = 0, level_width

    def follow(self, target: pygame.Vector2, dt: float, snap: bool = False) -> None:
        # Aim to put the target in the middle of the screen...
        wanted = pygame.Vector2(
            target.x - settings.SCREEN_WIDTH / 2,
            target.y - settings.SCREEN_HEIGHT * 0.6,
        )
        # ...but never show outside the level.
        wanted.x = max(self.min_x, min(wanted.x, self.max_x - settings.SCREEN_WIDTH))
        wanted.y = max(0, min(wanted.y, self.level_height - settings.SCREEN_HEIGHT))
        if snap:
            self.offset = wanted
        else:
            # Move a fraction of the way each frame: smooth "lerp" follow.
            self.offset += (wanted - self.offset) * min(1.0, self.FOLLOW_SPEED * dt)

        # Screen shake fades out quickly.
        self.shake_amount = max(0.0, self.shake_amount - 40 * dt)
        s = self.shake_amount
        self._shake_offset.update(random.uniform(-s, s), random.uniform(-s, s))

    def lock(self, left: int, right: int) -> None:
        """Only show this slice of the level (used for the boss arena)."""
        self.min_x, self.max_x = left, max(right, left + settings.SCREEN_WIDTH)

    def shake(self, amount: float) -> None:
        self.shake_amount = max(self.shake_amount, amount)

    def apply(self, rect: pygame.Rect) -> pygame.Rect:
        """World rectangle -> screen rectangle."""
        total = self.offset + self._shake_offset
        return rect.move(-round(total.x), -round(total.y))

    def apply_point(self, point) -> tuple[int, int]:
        total = self.offset + self._shake_offset
        return round(point[0] - total.x), round(point[1] - total.y)
