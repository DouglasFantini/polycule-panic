"""Decides which part of the level is on screen.

The world is bigger than the window. The camera keeps an offset and every
draw call subtracts it: world position -> screen position.

Screen shake has two parts:
- trauma: a 0..1 number that hits add to and time takes away. The
  camera wobbles by MAX_SHAKE * trauma**2 pixels, following smooth noise
  (a few sine waves added together) instead of pure random jitter, so it
  rumbles instead of buzzing.
- kick: a push in one direction (a hammer blow knocks the view sideways)
  that springs back to the middle.
"""

import math

import pygame

from polycule_panic import settings


class Camera:
    FOLLOW_SPEED = 8.0   # higher = snappier, lower = floatier

    def __init__(self, level_width: int, level_height: int):
        self.level_width = level_width
        self.level_height = level_height
        self.offset = pygame.Vector2(0, 0)
        self.trauma = 0.0
        self.kick_offset = pygame.Vector2(0, 0)
        self._shake_offset = pygame.Vector2(0, 0)
        self._shake_time = 0.0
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

        self.update_shake(dt)

    def update_shake(self, dt: float) -> None:
        """Fade the shake out. Also runs during hit-stop, so the view rumbles."""
        self.trauma = max(0.0, self.trauma - settings.SHAKE_DECAY * dt)
        self.kick_offset *= math.exp(-settings.KICK_RETURN * dt)
        self._shake_time += dt
        t = self._shake_time
        power = settings.MAX_SHAKE * settings.SCREEN_SHAKE_SCALE * self.trauma**2
        self._shake_offset.update(power * _noise(t, 0.0), power * _noise(t, 10.0))
        self._shake_offset += self.kick_offset * settings.SCREEN_SHAKE_SCALE

    def lock(self, left: int, right: int) -> None:
        """Only show this slice of the level (used for the boss arena)."""
        self.min_x, self.max_x = left, max(right, left + settings.SCREEN_WIDTH)

    def shake(self, amount: float) -> None:
        """Shake by about `amount` pixels. Shakes stack, up to full trauma."""
        added = math.sqrt(max(0.0, amount) / settings.MAX_SHAKE)  # shake = trauma**2
        self.trauma = min(1.0, max(self.trauma, added) + 0.25 * min(self.trauma, added))

    def kick(self, dx: float, dy: float) -> None:
        """Push the view this many pixels in one direction; it springs back."""
        self.kick_offset += (dx, dy)

    def apply(self, rect: pygame.Rect) -> pygame.Rect:
        """World rectangle -> screen rectangle."""
        total = self.offset + self._shake_offset
        return rect.move(-round(total.x), -round(total.y))

    def apply_point(self, point) -> tuple[int, int]:
        total = self.offset + self._shake_offset
        return round(point[0] - total.x), round(point[1] - total.y)


def _noise(t: float, seed: float) -> float:
    """Smooth wobble between about -1 and 1. Three sines that don't line up."""
    return (math.sin(t * 47 + seed) + math.sin(t * 73 + seed * 1.7) * 0.6 + math.sin(t * 29 + seed * 3.1) * 0.4) / 2.0
