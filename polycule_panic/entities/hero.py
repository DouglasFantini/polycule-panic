"""The player character. One class for all four heroes (see heroes.py).

Platformer feel comes from a few small tricks, all in update():
- Coyote time: you can still jump for a moment after running off a ledge.
- Jump buffer: pressing jump just BEFORE landing still jumps on landing.
- Jump cut: letting go of jump early makes a shorter hop.
- We set horizontal speed directly (with quick acceleration) instead of
  pushing with forces, so the controls feel tight, not slippery.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio, physics, settings
from polycule_panic.heroes import HeroDef

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.input import ActionState
    from polycule_panic.world import World

GROUND_ACCEL = 6000.0   # how fast we reach full speed on the ground
AIR_ACCEL = 3500.0      # a bit less control in the air
SPECIAL_PER_DAMAGE = 0.06  # meter gained per point of damage dealt (1.0 = full)
LAND_SOUND_SPEED = 300.0   # only falls faster than this make a landing sound


class Hero:
    def __init__(self, space: pymunk.Space, hero_def: HeroDef, position: tuple[float, float]):
        self.hero_def = hero_def
        self.space = space
        self.body, self.shape = physics.create_character_body(
            space, position, hero_def.size, mass=1.0, shape_filter=physics.HERO_FILTER
        )
        self.weapon = hero_def.make_weapon()
        self.hp = hero_def.max_hp
        self.facing = 1          # +1 right, -1 left
        self.on_ground = False
        self.coyote_timer = 0.0
        self.jump_buffer_timer = 0.0
        self.invulnerable_timer = 0.0
        self.hurt_timer = 0.0    # briefly lose control after being hit
        self.special_meter = 0.0  # 0..1, superpower is ready at 1

    # --- Handy read-only views -------------------------------------------
    @property
    def position(self) -> pygame.Vector2:
        return pygame.Vector2(self.body.position.x, self.body.position.y)

    @property
    def rect(self) -> pygame.Rect:
        """The hero's box in world pixels (pymunk position is the centre)."""
        w, h = self.hero_def.size
        r = pygame.Rect(0, 0, w, h)
        r.center = (round(self.body.position.x), round(self.body.position.y))
        return r

    @property
    def is_dead(self) -> bool:
        return self.hp <= 0

    @property
    def special_ready(self) -> bool:
        return self.special_meter >= 1.0

    def gain_special(self, damage_dealt: int) -> None:
        """Called by the world whenever one of our attacks hurts an enemy."""
        was_ready = self.special_ready
        self.special_meter = min(1.0, self.special_meter + damage_dealt * SPECIAL_PER_DAMAGE)
        if self.special_ready and not was_ready:
            audio.play("special_ready")

    # --- Every frame -------------------------------------------------------
    def update(self, dt: float, actions: ActionState, world: World) -> None:
        self._update_timers(dt, actions)
        if self.hurt_timer > 0:
            self.hurt_timer -= dt  # knocked back: no steering for a moment
        else:
            self._move_horizontally(dt, actions)
            self._jump(actions)
        self.weapon.update(dt, self, actions, world)
        if "special" in actions.pressed and self.special_ready:
            self.special_meter = 0.0
            self.hero_def.use_superpower(self, world)

    def _update_timers(self, dt: float, actions: ActionState) -> None:
        was_on_ground = self.on_ground
        self.on_ground = physics.is_on_ground(self.body)
        if self.on_ground and not was_on_ground and self.body.velocity.y > LAND_SOUND_SPEED:
            audio.play("land")
        if self.on_ground:
            self.coyote_timer = settings.COYOTE_TIME
        else:
            self.coyote_timer = max(0.0, self.coyote_timer - dt)

        if "jump" in actions.pressed:
            self.jump_buffer_timer = settings.JUMP_BUFFER
        else:
            self.jump_buffer_timer = max(0.0, self.jump_buffer_timer - dt)

        self.invulnerable_timer = max(0.0, self.invulnerable_timer - dt)

    def _move_horizontally(self, dt: float, actions: ActionState) -> None:
        direction = actions.move_x
        if direction:
            self.facing = direction
        target = direction * self.hero_def.run_speed * self.weapon.move_multiplier
        accel = GROUND_ACCEL if self.on_ground else AIR_ACCEL

        vx, vy = self.body.velocity
        # Step vx toward target by at most accel*dt this frame.
        step = accel * dt
        if vx < target:
            vx = min(vx + step, target)
        else:
            vx = max(vx - step, target)
        vy = min(vy, settings.MAX_FALL_SPEED)
        self.body.velocity = (vx, vy)

    def _jump(self, actions: ActionState) -> None:
        vx, vy = self.body.velocity
        if self.jump_buffer_timer > 0 and self.coyote_timer > 0:
            vy = -self.hero_def.jump_speed  # negative y is UP
            self.jump_buffer_timer = 0.0
            self.coyote_timer = 0.0
            audio.play("jump")
        elif "jump" in actions.released and vy < 0:
            vy *= settings.JUMP_CUT
        self.body.velocity = (vx, vy)

    # --- Getting hurt ------------------------------------------------------
    def take_hit(self, damage: int, from_x: float) -> bool:
        """Lose health and get knocked away. Returns False if invulnerable."""
        if self.invulnerable_timer > 0 or self.is_dead:
            return False
        self.hp -= damage
        self.invulnerable_timer = settings.HURT_INVULNERABILITY
        self.hurt_timer = 0.25
        audio.play("hurt")
        away = 1 if self.body.position.x >= from_x else -1
        self.body.velocity = (320 * away, -420)
        return True

    def teleport(self, position: tuple[float, float]) -> None:
        self.body.position = position
        self.body.velocity = (0, 0)
        self.space.reindex_shapes_for_body(self.body)

    def remove_from(self, space: pymunk.Space) -> None:
        space.remove(self.body, self.shape)

    # --- Drawing -------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        # Blink while invulnerable: skip drawing every other ~1/15 s.
        if self.invulnerable_timer > 0 and int(self.invulnerable_timer * 15) % 2 == 0:
            return
        d = self.hero_def
        sprite = art.get_sprite(d.key, d.size, d.color, d.name[0])
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen_rect = camera.apply(self.rect)
        surface.blit(sprite, screen_rect)
        if self.special_ready:
            # A soft pulsing outline says "superpower ready".
            pulse = 2 + int(pygame.time.get_ticks() / 120) % 3
            pygame.draw.rect(surface, (255, 240, 150), screen_rect.inflate(pulse * 2, pulse * 2), 2, border_radius=8)
        self.weapon.draw(surface, camera, self)
