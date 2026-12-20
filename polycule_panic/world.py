"""The World owns everything inside a level and runs one frame of it.

Order of one frame (World.update):
  1. Heroes, enemies and effects decide what they want (set velocities,
     attack, use a superpower).
  2. pymunk moves everything and resolves collisions with the ground.
  3. We check attacks against enemies, and enemies, enemy shots and
     thorns against the hero.
  4. Dead things are removed; a fallen or defeated hero respawns at the
     last checkpoint. Then the boss fight and the win are checked.

Keeping this order in one place makes bugs much easier to reason about.

Hit-stop: when a hit lands, World.hitstop() freezes steps 1-4 for a few
frames (the camera keeps shaking). Buttons pressed during the freeze are
saved and replayed on the first frame after it, so no jump gets lost.
"""

from __future__ import annotations

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.camera import Camera
from polycule_panic.campaign import Theme
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.boss import Boss, Jealousy
from polycule_panic.entities.enemy import Alarm, Enemy, Gossip, Imp
from polycule_panic.entities.scheduling import Scheduling
from polycule_panic.entities.hero import Hero
from polycule_panic.entities.particles import pop
from polycule_panic.entities.superpowers import Effect
from polycule_panic.heroes import HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import LevelData

VICTORY_DELAY = 2.5   # seconds between the boss falling and the win screen

# Which boss each boss letter in a level file stands for (see level.py).
BOSSES: dict[str, type[Boss]] = {"B": Jealousy, "S": Scheduling}


class World:
    def __init__(self, level: LevelData, hero_def: HeroDef, theme: Theme | None = None):
        self.level = level
        self.theme = theme or Theme()
        self.space = physics.create_space()
        for r in level.solids:
            physics.add_static_box(self.space, r.x, r.y, r.width, r.height)

        self.hero = Hero(self.space, hero_def, level.hero_spawn)
        self.enemies: list[Enemy] = [Imp(self.space, pos) for pos in level.imp_spawns]
        self.enemies += [Gossip(self.space, pos) for pos in level.gossip_spawns]
        self.enemies += [Alarm(self.space, pos) for pos in level.alarm_spawns]
        self.boss: Boss | None = None
        if level.boss_spawn is not None:
            self.boss = BOSSES[level.boss_letter](self.space, level.boss_spawn)
            self.enemies.append(self.boss)

        self.hitboxes: list[Hitbox] = []
        self.projectiles: list[Projectile] = []
        self.enemy_projectiles: list[Projectile] = []
        self.effects: list[Effect] = []

        self.respawn_point = level.hero_spawn
        self.reached_checkpoints: set[int] = set()
        self.gate = _union(level.gates)
        self.gate_closed = False
        self.boss_defeated = False
        self.victory_timer = 0.0
        self.falls = 0          # how many times the hero went down
        self.time = 0.0         # seconds played, for the win screen

        self.hitstop_timer = 0.0
        self._frozen_pressed: set[str] = set()
        self._frozen_released: set[str] = set()

        self.camera = Camera(level.width, level.height)
        self.camera.follow(self.hero.position, 0, snap=True)
        self.show_debug = False

    # --- Called by weapons, enemies and superpowers ----------------------------
    def add_hitbox(self, hitbox: Hitbox) -> None:
        self.hitboxes.append(hitbox)

    def add_projectile(self, projectile: Projectile) -> None:
        self.projectiles.append(projectile)

    def add_enemy_projectile(self, projectile: Projectile) -> None:
        self.enemy_projectiles.append(projectile)

    def add_effect(self, effect: Effect) -> None:
        self.effects.append(effect)

    def spawn_enemy(self, enemy: Enemy) -> None:
        self.enemies.append(enemy)

    def hitstop(self, seconds: float) -> None:
        """Freeze the action for a moment. Overlapping freezes don't add up."""
        self.hitstop_timer = max(self.hitstop_timer, min(seconds, settings.HITSTOP_MAX))

    def solid_rects(self) -> list[pygame.Rect]:
        """Every rectangle the hero can't pass through right now."""
        if self.gate_closed and self.gate:
            return self.level.solids + [self.gate]
        return self.level.solids

    def arena_bounds(self) -> tuple[float, float]:
        """Left and right edge of the boss arena, in world pixels."""
        left = self.gate.right if self.gate else 0
        return left, self.level.width - settings.TILE_SIZE

    # --- Game state ------------------------------------------------------------
    @property
    def cleared(self) -> bool:
        """A level with a boss is won by beating the boss; others by clearing it."""
        if self.boss is not None:
            return self.boss_defeated
        return not self.enemies

    @property
    def boss_fight(self) -> bool:
        return self.gate_closed and not self.boss_defeated

    @property
    def won(self) -> bool:
        """True once the win screen should show (a moment after the boss falls)."""
        return self.cleared and self.victory_timer >= VICTORY_DELAY

    def swap_hero(self, hero_def: HeroDef) -> None:
        """Replace the current hero with another one at the same spot.

        Health and the superpower meter carry over, so swapping is not a
        free heal.
        """
        old = self.hero
        old.remove_from(self.space)
        self.hero = Hero(self.space, hero_def, tuple(old.body.position))
        self.hero.facing = old.facing
        self.hero.body.velocity = old.body.velocity
        self.hero.hp = min(old.hp, hero_def.max_hp)
        self.hero.special_meter = old.special_meter

    def respawn_hero(self) -> None:
        """Back to the last checkpoint with full health (the meter is kept)."""
        self.falls += 1
        audio.play("hero_down")
        meter = self.hero.special_meter
        self.hero.remove_from(self.space)
        self.hero = Hero(self.space, self.hero.hero_def, self.respawn_point)
        self.hero.special_meter = meter
        self.hero.invulnerable_timer = settings.HURT_INVULNERABILITY
        self.camera.follow(self.hero.position, 0, snap=True)

    # --- One frame -----------------------------------------------------------
    def update(self, dt: float, actions: ActionState) -> None:
        if self.hitstop_timer > 0:
            self.hitstop_timer -= dt
            self._frozen_pressed |= actions.pressed
            self._frozen_released |= actions.released
            self.camera.update_shake(dt)
            return
        if self._frozen_pressed or self._frozen_released:
            actions = ActionState(
                held=actions.held,
                pressed=actions.pressed | self._frozen_pressed,
                released=actions.released | self._frozen_released,
            )
            self._frozen_pressed, self._frozen_released = set(), set()

        self.time += 0 if self.cleared else dt

        # 1. Decide
        self.hero.update(dt, actions, self)
        for enemy in list(self.enemies):  # a copy: the boss can add imps
            enemy.update(dt, self)
        for effect in self.effects:
            effect.update(dt, self)

        # 2. Physics, in fixed-size steps (see settings.PHYSICS_DT)
        for _ in range(settings.PHYSICS_SUBSTEPS):
            self.space.step(settings.PHYSICS_DT)

        # 3. Attacks and damage
        self._update_hitboxes(dt)
        self._update_projectiles(dt)
        self._update_enemy_projectiles(dt)
        self._check_enemy_contact()
        self._check_thorns()
        self._check_checkpoints()

        # 4. Clean up, then the boss fight
        for enemy in [e for e in self.enemies if e.is_dead]:
            enemy.remove_from(self.space)
            self.enemies.remove(enemy)
        self.effects = [e for e in self.effects if e.alive]
        if self.hero.is_dead or self.hero.rect.top > self.level.height:
            self.respawn_hero()
        self._update_boss_fight(dt)

        self.camera.follow(self.hero.position, dt)

    def _hurt_enemy(self, enemy: Enemy, damage: int, knockback, charges_special: bool) -> None:
        if not enemy.targetable:
            return
        enemy.take_hit(damage, knockback)
        audio.play("enemy_hit")
        if charges_special:
            self.hero.gain_special(damage)
        if enemy.is_dead:
            if enemy is not self.boss:  # the boss has its own sound, below
                audio.play("enemy_defeat")
            self.hitstop(settings.HITSTOP_KILL)
            self.camera.shake(5)
            self.add_effect(pop(enemy.rect.center, enemy.COLOR))
        else:
            self.hitstop(settings.HITSTOP_PER_DAMAGE * damage)
            self.camera.shake(1.5 * damage)
        kx = knockback[0]
        if kx:
            self.camera.kick(2 if kx > 0 else -2, 0)  # the view leans with the blow

    def _hurt_hero(self, damage: int, from_x: float) -> bool:
        """Every way the hero gets hurt goes through here, for the same feel."""
        if not self.hero.take_hit(damage, from_x):
            return False
        self.hitstop(settings.HITSTOP_HERO_HURT)
        self.camera.shake(5 + 2 * damage)
        self.camera.kick(6 if self.hero.body.position.x >= from_x else -6, -3)
        return True

    def _update_hitboxes(self, dt: float) -> None:
        for hitbox in self.hitboxes:
            for enemy in self.enemies:
                if id(enemy) not in hitbox.already_hit and hitbox.rect.colliderect(enemy.rect):
                    hitbox.already_hit.add(id(enemy))
                    self._hurt_enemy(enemy, hitbox.damage, hitbox.knockback, hitbox.charges_special)
            hitbox.update(dt)
        self.hitboxes = [h for h in self.hitboxes if h.alive]

    def _update_projectiles(self, dt: float) -> None:
        for p in self.projectiles:
            p.update(dt, self.enemies)
            if not p.through_walls and self._hits_scenery(p.rect):
                p.dead = True
                continue
            for enemy in self.enemies:
                if not enemy.targetable or id(enemy) in p.already_hit or not p.rect.colliderect(enemy.rect):
                    continue
                p.already_hit.add(id(enemy))
                push = p.vel.normalize() * p.knockback if p.vel.length() else pygame.Vector2()
                self._hurt_enemy(enemy, p.damage, (push.x, -150), p.charges_special)
                if not p.pierce:
                    p.dead = True
                    break
        self.projectiles = [p for p in self.projectiles if p.alive]

    def _update_enemy_projectiles(self, dt: float) -> None:
        hero_rect = self.hero.rect
        for p in self.enemy_projectiles:
            p.update(dt, [])
            if self._hits_scenery(p.rect):
                p.dead = True
            elif p.rect.colliderect(hero_rect):
                p.dead = True
                self._hurt_hero(p.damage, p.pos.x)
        self.enemy_projectiles = [p for p in self.enemy_projectiles if p.alive]

    def _hits_scenery(self, rect: pygame.Rect) -> bool:
        if self.gate_closed and rect.colliderect(self.gate):
            return True
        return rect.collidelist(self.level.solids) != -1

    def _check_enemy_contact(self) -> None:
        hero_rect = self.hero.rect
        for enemy in self.enemies:
            if not enemy.harmless and enemy.rect.colliderect(hero_rect):
                self._hurt_hero(enemy.CONTACT_DAMAGE, enemy.body.position.x)
                break

    def _check_thorns(self) -> None:
        hero_rect = self.hero.rect
        for thorn in self.level.thorns:
            if thorn.colliderect(hero_rect):
                if self._hurt_hero(1, thorn.centerx):
                    vx, _ = self.hero.body.velocity
                    self.hero.body.velocity = (vx, -650)  # bounce up out of the thorns
                break

    def _check_checkpoints(self) -> None:
        hero_rect = self.hero.rect
        for i, flag in enumerate(self.level.checkpoints):
            if i not in self.reached_checkpoints and flag.colliderect(hero_rect):
                self.reached_checkpoints.add(i)
                audio.play("checkpoint")
                self.respawn_point = (flag.centerx, flag.bottom - self.hero.hero_def.size[1] / 2 - 2)

    def _update_boss_fight(self, dt: float) -> None:
        if self.boss is None:
            return
        # Walk far enough into the arena and the gate slams shut behind you.
        if not self.gate_closed and self.gate and self.hero.rect.left > self.gate.right + 2 * settings.TILE_SIZE:
            self.gate_closed = True
            physics.add_static_box(self.space, self.gate.x, self.gate.y, self.gate.width, self.gate.height)
            self.camera.lock(self.gate.left, self.level.width)
            self.camera.shake(8)
            audio.play("gate_slam")
            audio.play_music(self.boss.MUSIC)
            self.boss.wake_up()
        if self.boss_fight and self.boss.is_dead:
            self.boss_defeated = True
            audio.play("boss_defeat")
            audio.stop_music(fade_ms=1500)
            self.hitstop(settings.HITSTOP_MAX)  # the big moment: hold it
            self.camera.shake(settings.MAX_SHAKE)
            # The imps it called calm down and leave with it.
            for enemy in list(self.enemies):
                enemy.remove_from(self.space)
            self.enemies.clear()
            self.enemy_projectiles.clear()
        if self.boss_defeated:
            self.victory_timer += dt

    # --- Drawing -------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        theme = self.theme
        surface.fill(theme.background)
        cam = self.camera
        for solid in self.level.solids:
            screen_rect = cam.apply(solid)
            pygame.draw.rect(surface, theme.tile, screen_rect)
            pygame.draw.line(surface, theme.tile_edge, screen_rect.topleft, screen_rect.topright, 3)
        for thorn in self.level.thorns:
            _draw_thorns(surface, cam.apply(thorn), theme.hazard)
        for i, flag in enumerate(self.level.checkpoints):
            _draw_flag(surface, cam.apply(flag), reached=i in self.reached_checkpoints)
        if self.gate:
            _draw_gate(surface, cam.apply(self.gate), closed=self.gate_closed, color=theme.hazard)

        for enemy in self.enemies:
            enemy.draw(surface, cam)
        self.hero.draw(surface, cam)
        for p in self.projectiles:
            pygame.draw.rect(surface, p.color, cam.apply(p.rect), border_radius=6)
        for p in self.enemy_projectiles:
            _draw_enemy_projectile(surface, p, cam.apply(p.rect))
        for effect in self.effects:
            effect.draw(surface, cam)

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
        for p in self.projectiles + self.enemy_projectiles:
            pygame.draw.rect(surface, (255, 255, 0), cam.apply(p.rect), 1)
        for thorn in self.level.thorns:
            pygame.draw.rect(surface, (255, 80, 80), cam.apply(thorn), 1)
        if self.boss is not None and not self.boss_defeated:
            label = art.text(self.boss.state, 20, (255, 255, 0))
            surface.blit(label, cam.apply(self.boss.rect).move(0, -40))


def _union(rects: list[pygame.Rect]) -> pygame.Rect | None:
    return rects[0].unionall(rects[1:]) if rects else None


def _draw_enemy_projectile(surface: pygame.Surface, p: Projectile, rect: pygame.Rect) -> None:
    """Placeholder shots: an orb with a dark middle, or a calendar block."""
    if p.style == "block":
        pygame.draw.rect(surface, (245, 240, 230), rect, border_radius=4)
        header = pygame.Rect(rect.x, rect.y, rect.width, rect.height // 3)
        pygame.draw.rect(surface, p.color, header, border_top_left_radius=4, border_top_right_radius=4)
        pygame.draw.rect(surface, (60, 40, 50), rect, 2, border_radius=4)
    else:
        pygame.draw.ellipse(surface, p.color, rect)
        pygame.draw.ellipse(surface, (20, 40, 20), rect.inflate(-8, -8))


def _draw_thorns(surface: pygame.Surface, rect: pygame.Rect, color=(150, 60, 80)) -> None:
    """Placeholder thorns: three dark spikes."""
    spikes = 3
    w = rect.width / spikes
    base = rect.bottom
    for i in range(spikes):
        left = rect.left + i * w
        points = [(left, base), (left + w / 2, rect.top - 8), (left + w, base)]
        pygame.draw.polygon(surface, color, points)


def _draw_flag(surface: pygame.Surface, rect: pygame.Rect, reached: bool) -> None:
    """Placeholder checkpoint: a pole with a flag that lights up when reached."""
    pole_x = rect.centerx - 6
    pygame.draw.line(surface, (200, 200, 210), (pole_x, rect.bottom), (pole_x, rect.top + 8), 3)
    color = (255, 120, 170) if reached else (90, 90, 110)
    pygame.draw.polygon(surface, color, [(pole_x, rect.top + 8), (pole_x + 22, rect.top + 16), (pole_x, rect.top + 24)])


def _draw_gate(surface: pygame.Surface, rect: pygame.Rect, closed: bool, color=(150, 60, 80)) -> None:
    """Placeholder gate: thorny bars, faint while open, solid once closed."""
    color = color if closed else (70, 60, 75)
    for x in range(rect.left + 4, rect.right, 10):
        pygame.draw.line(surface, color, (x, rect.top), (x, rect.bottom), 4 if closed else 2)
