"""The World owns everything inside a level and runs one frame of it.

Order of one frame (World.update):
  1. Heroes and enemies decide what they want (set velocities, attack).
  2. pymunk moves everything and resolves collisions with the ground.
  3. We check attacks against enemies, and enemies against the hero.
  4. Dead things are removed; a fallen or defeated hero respawns.

Keeping this order in one place makes bugs much easier to reason about.
"""

from __future__ import annotations

import pygame

from polycule_panic import physics, settings
from polycule_panic.camera import Camera
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.enemy import Imp
from polycule_panic.entities.hero import Hero
from polycule_panic.heroes import HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import LevelData


class World:
    def __init__(self, level: LevelData, hero_def: HeroDef):
        self.level = level
        self.space = physics.create_space()
        for r in level.solids:
            physics.add_static_box(self.space, r.x, r.y, r.width, r.height)

        self.hero = Hero(self.space, hero_def, level.hero_spawn)
        self.enemies = [Imp(self.space, pos) for pos in level.imp_spawns]
        self.hitboxes: list[Hitbox] = []
        self.projectiles: list[Projectile] = []
        self.camera = Camera(level.width, level.height)
        self.camera.follow(self.hero.position, 0, snap=True)
        self.show_debug = False

    # --- Called by weapons ---------------------------------------------------
    def add_hitbox(self, hitbox: Hitbox) -> None:
        self.hitboxes.append(hitbox)

    def add_projectile(self, projectile: Projectile) -> None:
        self.projectiles.append(projectile)

    # --- Game state ------------------------------------------------------------
    @property
    def cleared(self) -> bool:
        return not self.enemies

    def swap_hero(self, hero_def: HeroDef) -> None:
        """Replace the current hero with another one at the same spot."""
        old = self.hero
        old.remove_from(self.space)
        self.hero = Hero(self.space, hero_def, tuple(old.body.position))
        self.hero.facing = old.facing

    def respawn_hero(self) -> None:
        self.swap_hero(self.hero.hero_def)  # fresh hero = full health
        self.hero.teleport(self.level.hero_spawn)
        self.camera.follow(self.hero.position, 0, snap=True)

    # --- One frame -----------------------------------------------------------
    def update(self, dt: float, actions: ActionState) -> None:
        # 1. Decide
        self.hero.update(dt, actions, self)
        for enemy in self.enemies:
            enemy.update(dt)

        # 2. Physics, in fixed-size steps (see settings.PHYSICS_DT)
        for _ in range(settings.PHYSICS_SUBSTEPS):
            self.space.step(settings.PHYSICS_DT)

        # 3. Attacks and contact damage
        self._update_hitboxes(dt)
        self._update_projectiles(dt)
        self._check_enemy_contact()

        # 4. Clean up
        for enemy in [e for e in self.enemies if e.is_dead]:
            enemy.remove_from(self.space)
            self.enemies.remove(enemy)
        if self.hero.is_dead or self.hero.rect.top > self.level.height:
            self.respawn_hero()

        self.camera.follow(self.hero.position, dt)

    def _update_hitboxes(self, dt: float) -> None:
        for hitbox in self.hitboxes:
            for enemy in self.enemies:
                if id(enemy) not in hitbox.already_hit and hitbox.rect.colliderect(enemy.rect):
                    hitbox.already_hit.add(id(enemy))
                    enemy.take_hit(hitbox.damage, hitbox.knockback)
            hitbox.update(dt)
        self.hitboxes = [h for h in self.hitboxes if h.alive]

    def _update_projectiles(self, dt: float) -> None:
        for p in self.projectiles:
            p.update(dt, self.enemies)
            if any(p.rect.colliderect(solid) for solid in self.level.solids):
                p.dead = True
                continue
            for enemy in self.enemies:
                if id(enemy) in p.already_hit or not p.rect.colliderect(enemy.rect):
                    continue
                p.already_hit.add(id(enemy))
                push = p.vel.normalize() * p.knockback if p.vel.length() else pygame.Vector2()
                enemy.take_hit(p.damage, (push.x, -150))
                if not p.pierce:
                    p.dead = True
                    break
        self.projectiles = [p for p in self.projectiles if p.alive]

    def _check_enemy_contact(self) -> None:
        hero_rect = self.hero.rect
        for enemy in self.enemies:
            if enemy.rect.colliderect(hero_rect):
                if self.hero.take_hit(enemy.CONTACT_DAMAGE, enemy.body.position.x):
                    self.camera.shake(4)
                break

    # --- Drawing -------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        cam = self.camera
        for solid in self.level.solids:
            screen_rect = cam.apply(solid)
            pygame.draw.rect(surface, settings.TILE_COLOR, screen_rect)
            pygame.draw.line(surface, settings.TILE_EDGE_COLOR, screen_rect.topleft, screen_rect.topright, 3)
        for enemy in self.enemies:
            enemy.draw(surface, cam)
        self.hero.draw(surface, cam)
        for p in self.projectiles:
            pygame.draw.rect(surface, p.color, cam.apply(p.rect), border_radius=3)

        if self.show_debug:
            self._draw_debug(surface)

    def _draw_debug(self, surface: pygame.Surface) -> None:
        """F1 in game: outline every collision box. Great for tuning attacks."""
        cam = self.camera
        pygame.draw.rect(surface, (0, 255, 255), cam.apply(self.hero.rect), 1)
        for enemy in self.enemies:
            pygame.draw.rect(surface, (255, 80, 80), cam.apply(enemy.rect), 1)
        for hitbox in self.hitboxes:
            pygame.draw.rect(surface, (255, 255, 0), cam.apply(hitbox.rect), 1)
        for p in self.projectiles:
            pygame.draw.rect(surface, (255, 255, 0), cam.apply(p.rect), 1)
