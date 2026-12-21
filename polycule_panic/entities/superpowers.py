"""Each hero's superpower, fired with the special key (C / L).

The meter fills as the hero lands hits (see Hero.gain_special). When it
is full, pressing special calls the hero's superpower once and empties
the meter.

A superpower is a function: superpower(hero, world). Most of them reuse
the same Hitbox and Projectile machinery as the weapons. The ones that
last a while (a flash on screen, a delayed blast) add an Effect to the
world: a small object with update(dt, world) and draw(surface, camera).

Superpower attacks set charges_special=False, so a superpower can't
refill its own meter.

Every superpower also takes power=0. The tier 2 superpower upgrade
(upgrades.py) calls it with power=1 for a stronger version.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.enemy import draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.enemy import Enemy
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World


class Effect:
    """Something on screen for a short time that isn't an attack."""

    def __init__(self, lifetime: float):
        self.lifetime = lifetime

    @property
    def alive(self) -> bool:
        return self.lifetime > 0

    def update(self, dt: float, world: World) -> None:
        self.lifetime -= dt

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        pass


# --- Wren: Charming gaze --------------------------------------------------

GAZE_RANGE = 460
GAZE_HEIGHT = 260
CHARM_SECONDS = 5.0


def charming_gaze(hero: Hero, world: World, power: int = 0) -> None:
    """Every enemy in front of Wren freezes, smitten, for a few seconds.

    Charmed enemies can't move or hurt anyone. Hitting one breaks the spell.
    """
    audio.play("charming_gaze")
    area = _gaze_area(hero, GAZE_RANGE * (1 + 0.35 * power))
    for enemy in world.enemies:
        if area.colliderect(enemy.rect):
            enemy.charm(CHARM_SECONDS + 3.0 * power)
    world.add_effect(GazeFlash(area))


def _gaze_area(hero: Hero, reach: float = GAZE_RANGE) -> pygame.Rect:
    r = hero.rect
    area = pygame.Rect(0, 0, round(reach), GAZE_HEIGHT)
    area.centery = r.centery
    if hero.facing > 0:
        area.left = r.centerx
    else:
        area.right = r.centerx
    return area


class GazeFlash(Effect):
    def __init__(self, area: pygame.Rect):
        super().__init__(0.5)
        self.area = area

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        screen = camera.apply(self.area)
        glow = pygame.Surface(screen.size, pygame.SRCALPHA)
        glow.fill((255, 120, 170, int(160 * self.lifetime)))
        surface.blit(glow, screen)
        for i in range(5):
            x = screen.x + (i + 0.5) * screen.width / 5
            y = screen.centery + 40 * math.sin(i * 1.7 + self.lifetime * 12)
            draw_heart(surface, (int(x), int(y)), 9)


# --- Bram: White flood ----------------------------------------------------

def white_flood(hero: Hero, world: World, power: int = 0) -> None:
    """Two walls of white water roll out along the ground, both ways."""
    audio.play("white_flood")
    r = hero.rect
    for direction in (-1, 1):
        world.add_projectile(
            Projectile(
                pos=pygame.Vector2(r.centerx, r.bottom - 50),
                vel=pygame.Vector2(650 * direction, 0),
                damage=4 + 2 * power,
                size=(70 + 20 * power, 96 + 32 * power),
                color=(240, 248, 255),
                lifetime=1.3,
                pierce=True,
                knockback=650,
                through_walls=True,
                charges_special=False,
            )
        )
    world.camera.shake(10)


# --- Juniper: Cuteness overflow -------------------------------------------

def cuteness_overflow(hero: Hero, world: World, power: int = 0) -> None:
    """A ring of homing hearts bursts out of the pen, and Juniper heals 1."""
    audio.play("cuteness_overflow")
    centre = pygame.Vector2(hero.rect.center)
    count = 10 + 6 * power
    for i in range(count):
        direction = pygame.Vector2(1, 0).rotate(360 * i / count)
        world.add_projectile(
            Projectile(
                pos=centre + direction * 20,
                vel=direction * 420,
                damage=2,
                size=(16, 16),
                color=(255, 120, 180),
                lifetime=2.5,
                homing=6.0,
                knockback=200,
                charges_special=False,
            )
        )
    hero.hp = min(hero.hero_def.max_hp, hero.hp + 1 + power)


# --- Rook: Optimized blast ------------------------------------------------

BLAST_SIZE = 190
BLAST_DELAY = 0.4      # the crosshair shows for this long before it hits
BLAST_SEARCH = 700     # only enemies this close to Rook are considered
BLAST_DAMAGE = 7


def optimized_blast(hero: Hero, world: World, power: int = 0) -> None:
    """Rook does the maths: a big blast lands where it hits the most.

    It picks the spot covering the most enemies (ties go to the toughest
    one), shows a crosshair there, and explodes a moment later.
    """
    audio.play("optimized_blast")
    target = best_blast_target(hero, world.enemies)
    if target is None:
        target = pygame.Vector2(hero.rect.centerx + 200 * hero.facing, hero.rect.centery)
    world.add_effect(DelayedBlast(target, BLAST_SIZE + 60 * power, BLAST_DAMAGE + 3 * power))


def best_blast_target(hero: Hero, enemies: list[Enemy]) -> pygame.Vector2 | None:
    candidates = [
        e for e in enemies if e.targetable and e.position.distance_to(hero.position) < BLAST_SEARCH
    ]
    if not candidates:
        return None

    def score(enemy: Enemy) -> tuple[int, int]:
        area = pygame.Rect(0, 0, BLAST_SIZE, BLAST_SIZE)
        area.center = enemy.rect.center
        covered = sum(1 for other in candidates if area.colliderect(other.rect))
        return covered, enemy.hp

    return max(candidates, key=score).position


class DelayedBlast(Effect):
    def __init__(self, target: pygame.Vector2, size: int = BLAST_SIZE, damage: int = BLAST_DAMAGE):
        super().__init__(BLAST_DELAY + 0.25)
        self.target = target
        self.size = size
        self.damage = damage
        self.exploded = False

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if not self.exploded and self.lifetime <= 0.25:
            self.exploded = True
            rect = pygame.Rect(0, 0, self.size, self.size)
            rect.center = (round(self.target.x), round(self.target.y))
            world.add_hitbox(
                Hitbox(
                    rect=rect, damage=self.damage, knockback=(0, -500),
                    lifetime=0.1, color=(255, 200, 90), charges_special=False,
                )
            )
            world.camera.shake(12)
            audio.play("blast_explode")

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        x, y = camera.apply_point(self.target)
        if not self.exploded:
            # Crosshair that shrinks onto the target.
            radius = int(self.size / 2 * (0.4 + self.lifetime))
            pygame.draw.circle(surface, (255, 220, 120), (x, y), radius, 3)
            pygame.draw.line(surface, (255, 220, 120), (x - radius, y), (x + radius, y), 2)
            pygame.draw.line(surface, (255, 220, 120), (x, y - radius), (x, y + radius), 2)
        else:
            radius = int(self.size / 2 * (1.2 - self.lifetime * 2))
            pygame.draw.circle(surface, (255, 235, 170), (x, y), max(radius, 1))
