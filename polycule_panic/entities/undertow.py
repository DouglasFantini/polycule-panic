"""The Undertow, the boss of the Stormy Harbour.

It wants you close, and it is terrified of you being close: one foot on the
gas, one on the brake. So it pulls, then pushes, then pulls again.

THE RULE: its shell can't be hurt, but in its lantern there is a heart. The
lantern fills with light while somebody keeps a STEADY MIDDLE DISTANCE (the
glowing strips on the floor), whatever it does. Full of light, it opens, and
that is your chance.

    dormant -> intro -> idle -> pulling -> turning -> pushing -> spray -> idle
                          any of these -> open (when it trusts you) -> idle

Co-op: heroes who stand together can't be pulled or pushed.
At half health the storm gets worse: stronger tides, waves along the floor,
and a Clinger and a Bolter wash up.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio, physics
from polycule_panic.entities import particles
from polycule_panic.entities.attachment import Bolter, Clinger
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.enemy import _no_gravity, draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

NEAR, FAR = 165, 335       # the middle distance, in pixels from its centre
TRUST_TIME = 3.4           # seconds in the middle distance to fill the lantern
DISTRUST = 0.07            # light lost per second while nobody is there
HOLDING_ON = 72            # heroes this close to each other hold on together


class Undertow(TalkingBoss):
    NAME = "The Undertow"
    SUBTITLE = "come here. go away. come here."
    MUSIC = "boss_undertow"
    SPRITE = "undertow"
    SIZE = (118, 104)
    COLOR = (60, 105, 140)
    ANGRY_COLOR = (50, 70, 125)
    LETTER = "U"
    MAX_HP = 48
    BAR_COLOR = (110, 190, 220)
    BANNER_COLOR = (150, 220, 245)
    DEFEAT_LINES = (
        "It never wanted you gone. It never knew you would stay.",
        "The storm stops. It swims out and lights the last lamp itself.",
    )
    LAST_WORDS = "You didn't leave. And you didn't crowd me."
    SHOUTS = {
        "pulling": "Don't go!",
        "turning": "Wait...",
        "pushing": "Too close!",
        "spray_windup": "Hmph.",
        "open": "...stay there?",
    }

    PULL = 205.0             # sideways speed added to a hero
    PUSH = 225.0
    OPEN_TIME = 4.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.shape.filter = physics.GHOST_FILTER
        self.trust = 0.0
        self.start = pygame.Vector2(position)
        self.sway = 0.0

    @property
    def harmless(self) -> bool:
        return self.state == "open" or super().harmless

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        return self.state != "open"

    def _steady(self, hero) -> bool:
        return NEAR <= abs(hero.position.x - self.position.x) <= FAR

    def act(self, dt: float, world: World) -> None:
        self.body.velocity = (0, 0)
        if self.state == "dormant":
            return
        if self.state not in ("open", "intro"):
            self.sway += dt
            # A slow drift, so the middle distance is never one safe spot.
            self.body.position = (self.start.x + 70 * math.sin(self.sway * 0.55), self.start.y - 8 + 6 * math.sin(self.sway * 2))
            self._feel(dt, world)
        self.direction = 1 if world.nearest_hero(self.position).position.x > self.position.x else -1

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.6)

        elif self.state == "idle":
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._storm(world)
            elif self.timer <= 0:
                self._enter("pulling", 2.4)
                audio.play("tide_pull")

        elif self.state == "pulling":
            self._tide(world, -self.PULL)
            if self.timer <= 0:
                self._enter("turning", 0.55 / self.speed_up)

        elif self.state == "turning":     # the warning: brace yourself
            if self.timer <= 0:
                self._enter("pushing", 1.7)
                audio.play("tide_push")
                if self.enraged:
                    self._send_waves(world)

        elif self.state == "pushing":
            self._tide(world, self.PUSH)
            if self.timer <= 0:
                self._enter("spray_windup", 0.5)

        elif self.state == "spray_windup":
            if self.timer <= 0:
                self._spray(world)
                self._enter("idle", 1.0 / self.speed_up)

        elif self.state == "open":
            if self.timer <= 0:
                self.trust = 0.0
                self._enter("idle", 0.6)

    # --- Trust ---------------------------------------------------------------------
    def _feel(self, dt: float, world: World) -> None:
        if any(self._steady(h) for h in world.active_heroes):
            self.trust += dt / TRUST_TIME
        else:
            self.trust = max(0.0, self.trust - DISTRUST * dt)
        if self.trust >= 1.0 and self.state != "turning":
            self.trust = 1.0
            self._enter("open", self.OPEN_TIME)
            audio.play("tide_open")
            world.add_effect(particles.FloatingText("Now!", self.above, 40, (255, 230, 150)))

    # --- Tides ----------------------------------------------------------------------
    def _tide(self, world: World, outward: float) -> None:
        """Drag every hero toward us (outward < 0) or away, unless they hold on to each other."""
        outward *= 1.12 if self.enraged else 1.0
        for hero in world.active_heroes:
            if any(o is not hero and o.position.distance_to(hero.position) < HOLDING_ON for o in world.active_heroes):
                continue
            hero.wind = outward if hero.position.x > self.position.x else -outward

    def _send_waves(self, world: World) -> None:
        for way in (-1, 1):
            world.add_enemy_projectile(Projectile(
                pos=pygame.Vector2(self.position.x + way * 60, self.rect.bottom - 6), vel=pygame.Vector2(way * 330, 0),
                damage=1, size=(34, 26), color=(130, 200, 230), lifetime=3.0, style="wave",
            ))

    def _spray(self, world: World) -> None:
        audio.play("boss_spit")
        aim = world.nearest_hero(self.position).position - self.position
        aim = aim.normalize() * 250 if aim.length() else pygame.Vector2(250, 0)
        count = 5 if self.enraged else 3
        for i in range(count):
            world.add_enemy_projectile(Projectile(
                pos=self.position + (self.direction * 40, -20), vel=aim.rotate((i - (count - 1) / 2) * 17), damage=1,
                size=(18, 18), color=(150, 215, 235), lifetime=3.0, deflectable=True,
            ))

    def _storm(self, world: World) -> None:
        self.enraged = True
        audio.play("boss_enrage")
        world.camera.shake(9)
        left, right = world.arena_bounds()
        world.spawn_enemy(Clinger(world.space, (left + 130, self.position.y)))
        world.spawn_enemy(Bolter(world.space, (right - 130, self.position.y)))
        self._enter("idle", 0.8)

    # --- Drawing ----------------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.state not in ("dormant", "intro", "open"):
            self._draw_middle_distance(surface, camera)
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        # The lantern hangs in front of its face and fills up with light.
        lamp = pygame.Rect(0, 0, 40, 46)
        lamp.center = (screen.centerx + self.direction * 34, screen.centery - 6)
        pygame.draw.line(surface, (30, 50, 70), (screen.centerx, screen.top + 6), lamp.midtop, 4)
        pygame.draw.rect(surface, (25, 35, 50), lamp, border_radius=8)
        light = lamp.inflate(-8, -8)
        height = round(light.height * min(1.0, self.trust))
        pygame.draw.rect(surface, (255, 220, 120), (light.x, light.bottom - height, light.width, height), border_radius=5)
        pygame.draw.rect(surface, (190, 200, 210), lamp, 2, border_radius=8)
        if self.state == "open":
            draw_heart(surface, lamp.center, 17 + round(2 * math.sin(self.age * 9)), (255, 90, 130))
        if self.state in ("pulling", "pushing"):
            way = -1 if self.state == "pulling" else 1
            for side in (-1, 1):     # streaks of water show which way it drags you
                for i in range(6):
                    reach = (i * 75 + way * self.age * 330) % 450
                    x = screen.centerx + side * (70 + reach)
                    y = screen.top + 8 + (i * 37) % 90
                    pygame.draw.line(surface, (120, 175, 205), (x, y), (x + side * 26, y), 2)

    def _draw_middle_distance(self, surface: pygame.Surface, camera: Camera) -> None:
        x, floor = camera.apply_point((self.position.x, self.start.y + self.SIZE[1] / 2))
        bright = 130 + round(50 * math.sin(self.age * 5))
        for side in (-1, 1):
            strip = pygame.Rect(0, 0, FAR - NEAR, 7)
            strip.midtop = (x + side * (NEAR + FAR) // 2, floor + 1)
            pygame.draw.rect(surface, (bright + 60, bright + 40, 70), strip, border_radius=3)
