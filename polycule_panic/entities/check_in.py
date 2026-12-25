"""The co-op check-in: two heroes who stand still together heal.

Turning toward each other is worth more than one more hit. When someone is
hurt and two or more heroes stand still side by side for CHECK_IN_TIME, each
of them gets 1 health back. Once per checkpoint, so it is a choice.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio
from polycule_panic.entities import particles
from polycule_panic.entities.enemy import draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

CHECK_IN_TIME = 2.0
CLOSE = 64           # pixels between two heroes who are "together"
STILL = 20.0


class CheckIn:
    def __init__(self) -> None:
        self.used = False
        self.progress = 0.0
        self.together: list = []

    def refresh(self) -> None:
        """A new checkpoint (or a beaten boss in Endless Panic): you may do it again."""
        self.used = False

    def update(self, dt: float, world: World) -> None:
        self.together = [] if self.used else self._who_is_together(world)
        if not self.together or all(h.hp >= h.hero_def.max_hp for h in self.together):
            self.together, self.progress = [], 0.0
            return
        self.progress += dt / CHECK_IN_TIME
        if self.progress < 1.0:
            return
        for hero in self.together:
            hero.hp = min(hero.hero_def.max_hp, hero.hp + 1)
            world.add_effect(particles.FloatingText("+1", hero.rect.midtop, 26, (255, 150, 180)))
        audio.play("check_in")
        world.add_effect(particles.FloatingText("You okay? ...Yeah. You?", self.together[0].rect.move(0, -30).midtop, 26))
        self.used, self.progress, self.together = True, 0.0, []

    @staticmethod
    def _who_is_together(world: World) -> list:
        still = [h for h in world.active_heroes if h.on_ground and abs(h.body.velocity.x) < STILL]
        return [h for h in still if any(o is not h and o.position.distance_to(h.position) < CLOSE for o in still)]

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.progress <= 0.1:
            return
        middle = sum((h.position for h in self.together), pygame.Vector2()) / max(1, len(self.together))
        if self.together:
            draw_heart(surface, camera.apply_point((middle.x, middle.y - 58)), 4 + round(12 * self.progress))
