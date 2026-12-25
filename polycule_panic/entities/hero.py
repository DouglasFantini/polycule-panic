"""The player character. One class for all four heroes (see heroes.py).

Platformer feel comes from a few small tricks, all in update():
- Coyote time: you can still jump for a moment after running off a ledge.
- Jump buffer: pressing jump just BEFORE landing still jumps on landing.
- Jump cut: letting go of jump early makes a shorter hop (also when the
  jump came from the buffer and you already let go).
- Apex hang: gravity eases off at the very top of a held jump.
- Corner correction: clip a ceiling corner by a few pixels and you slide
  past it instead of bonking your head.
- Squash and stretch: the box stretches when it jumps and squashes when
  it lands. Only the drawing changes, never the collision box.
- Dodge dash: a short burst nothing can hurt you during. One per jump
  while in the air, and dashing right THROUGH an attack earns some meter.
- We set horizontal speed directly (with quick acceleration) instead of
  pushing with forces, so the controls feel tight, not slippery.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities import particles, team_moves
from polycule_panic.heroes import HeroDef

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.input import ActionState
    from polycule_panic.world import World

GROUND_ACCEL = 6000.0   # how fast we reach full speed on the ground
AIR_ACCEL = 3500.0      # a bit less control in the air
SPECIAL_PER_DAMAGE = 0.06  # meter gained per point of damage dealt (1.0 = full)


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
        self.jump_held_since_press = False  # for short hops out of the buffer
        self.fall_speed = 0.0    # last frame's downward speed, to judge landings
        self.squash = 0.0        # >0 squashed flat, <0 stretched tall; eases to 0
        self.invulnerable_timer = 0.0
        self.hurt_timer = 0.0    # briefly lose control after being hit
        self.special_meter = 0.0  # 0..1, superpower is ready at 1
        self.dash_timer = 0.0    # > 0 while dashing
        self.dash_cooldown = 0.0
        self.dash_direction = 1
        self.air_dash_ready = True   # refilled by touching the ground
        self.dodged_this_dash = False
        self.wind = 0.0          # sideways push this frame, from a boss (set again every frame)
        self.gravity = 1.0       # 0.5 = floaty (the World sets it, see World._turn_pages)
        self.shiny_timer = 0.0   # > 0 while dazzled by a Shiny New Thing: fast, but blinkered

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

    @property
    def dashing(self) -> bool:
        return self.dash_timer > 0

    def gain_special(self, damage_dealt: int) -> None:
        """Called by the world whenever one of our attacks hurts an enemy."""
        self._add_meter(damage_dealt * SPECIAL_PER_DAMAGE * self.hero_def.special_gain)

    def _add_meter(self, amount: float) -> None:
        was_ready = self.special_ready
        self.special_meter = min(1.0, self.special_meter + amount)
        if self.special_ready and not was_ready:
            audio.play("special_ready")

    # --- Every frame -------------------------------------------------------
    def update(self, dt: float, actions: ActionState, world: World) -> None:
        was_on_ground = self.on_ground
        self._update_timers(dt, actions)
        if self.on_ground and not was_on_ground:
            self._land(world)
        if self.hurt_timer > 0:
            self.hurt_timer -= dt  # knocked back: no steering for a moment
        else:
            self._move_horizontally(dt, actions)
            self.wind = 0.0
            self._start_dash(actions, world)
            self._jump(actions, world)
        if self.dashing:
            self._dash(dt, world)
        else:
            self._apex_hang(dt, actions)
            if self.gravity != 1.0 and not self.on_ground:
                vx, vy = self.body.velocity   # give back part of the pull, as in _apex_hang
                self.body.velocity = (vx, vy - settings.GRAVITY * (1 - self.gravity) * dt)
        self._correct_corners(dt, world)
        self.fall_speed = max(0.0, self.body.velocity.y)
        self.squash += (0.0 - self.squash) * min(1.0, 14 * dt)  # spring back to normal shape
        self.weapon.update(dt, self, actions, world)
        if "special" in actions.pressed and self.special_ready:
            self.special_meter = 0.0
            self.hero_def.use_superpower(self, world)
            team_moves.superpower_used(self, world)  # a teammate may join in

    def _update_timers(self, dt: float, actions: ActionState) -> None:
        self.on_ground = physics.is_on_ground(self.body)
        if self.on_ground:
            self.coyote_timer = settings.COYOTE_TIME
            self.air_dash_ready = True
        else:
            self.coyote_timer = max(0.0, self.coyote_timer - dt)

        if "jump" in actions.pressed:
            self.jump_buffer_timer = settings.JUMP_BUFFER
            self.jump_held_since_press = True
        else:
            self.jump_buffer_timer = max(0.0, self.jump_buffer_timer - dt)
        if "jump" in actions.released:
            self.jump_held_since_press = False

        self.invulnerable_timer = max(0.0, self.invulnerable_timer - dt)
        self.dash_cooldown = max(0.0, self.dash_cooldown - dt)
        self.shiny_timer = max(0.0, self.shiny_timer - dt)

    def _move_horizontally(self, dt: float, actions: ActionState) -> None:
        direction = actions.move_x
        if direction:
            self.facing = direction
        target = direction * self.hero_def.run_speed * self.weapon.move_multiplier
        if self.shiny_timer > 0:
            target *= settings.SHINY_SPEED
        target += self.wind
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

    def _start_dash(self, actions: ActionState, world: World) -> None:
        if "dash" not in actions.pressed or self.dash_cooldown > 0:
            return
        if not self.on_ground:
            if not self.air_dash_ready:
                return
            self.air_dash_ready = False
        self.dash_direction = actions.move_x or self.facing
        self.facing = self.dash_direction
        self.dash_timer = settings.DASH_TIME
        self.dash_cooldown = settings.DASH_COOLDOWN
        self.dodged_this_dash = False
        self.squash = 0.3  # low and long
        audio.play("dash")
        world.add_effect(particles.dust(self.rect.midbottom, 0.8))

    def _dash(self, dt: float, world: World) -> None:
        """Fly flat and fast; at the end, drop back to running speed."""
        self.dash_timer -= dt
        speed = settings.DASH_SPEED if self.dashing else self.hero_def.run_speed
        # A dash is so fast that pymunk would let us squeeze INTO a wall, and
        # out the other side. So look ahead, and stop right at the wall.
        r = self.rect
        reach = r.width // 2 + round(speed * dt) + 1
        left = r.centerx if self.dash_direction > 0 else r.centerx - reach
        ahead = pygame.Rect(left, r.top + 4, reach, r.height - 8)  # a bit shorter: ignore the floor
        if ahead.collidelist(world.solid_rects()) != -1:
            self.dash_timer = 0.0
            speed = 0.0
        self.body.velocity = (self.dash_direction * speed, 0)
        world.add_effect(particles.Afterimage(self))

    def dodge(self, world: World) -> None:
        """The world calls this when an attack passes through a dashing hero."""
        if self.dodged_this_dash:
            return
        self.dodged_this_dash = True
        self._add_meter(settings.DODGE_REWARD)
        audio.play("dodge")
        world.add_effect(particles.FloatingText("Dodged!", self.rect.midtop, 24, (170, 230, 255)))

    def _jump(self, actions: ActionState, world: World) -> None:
        vx, vy = self.body.velocity
        if self.jump_buffer_timer > 0 and self.coyote_timer > 0:
            vy = -self.hero_def.jump_speed  # negative y is UP
            if not self.jump_held_since_press:
                # Tapped jump just before landing and already let go:
                # the player asked for a short hop, so give them one.
                vy *= settings.JUMP_CUT
            self.jump_buffer_timer = 0.0
            self.coyote_timer = 0.0
            self.dash_timer = 0.0  # jumping out of a dash cuts it short
            audio.play("jump")
            self.squash = -0.3  # stretch upward
            world.add_effect(particles.dust(self.rect.midbottom, 0.5))
        elif "jump" in actions.released and vy < 0:
            vy *= settings.JUMP_CUT
        self.body.velocity = (vx, vy)

    def _apex_hang(self, dt: float, actions: ActionState) -> None:
        """Hold jump and gravity is gentler near the top: easier to aim."""
        vx, vy = self.body.velocity
        if not self.on_ground and "jump" in actions.held and abs(vy) < settings.APEX_HANG_SPEED:
            # pymunk will add GRAVITY*dt; we give back part of it.
            self.body.velocity = (vx, vy - settings.GRAVITY * (1 - settings.APEX_GRAVITY) * dt)

    def _land(self, world: World) -> None:
        """Squash and kick up dust. Harder landings squash more."""
        impact = min(1.0, self.fall_speed / settings.MAX_FALL_SPEED)
        if impact < 0.2:
            return
        audio.play("land")
        self.squash = 0.45 * impact
        world.add_effect(particles.dust(self.rect.midbottom, impact))
        if impact > 0.8:
            world.camera.shake(3)

    def _correct_corners(self, dt: float, world: World) -> None:
        """Rising into a ceiling edge? Nudge sideways around it if it's close.

        We look one frame ahead: if the box moved up as planned, would it hit
        a solid? If sliding left or right by a few pixels clears it, slide.
        """
        vx, vy = self.body.velocity
        if vy >= 0:
            return
        r = self.rect
        rise = max(2, round(-vy * dt) + 2)
        above = pygame.Rect(r.left, r.top - rise, r.width, rise)  # the strip we rise into
        solids = world.solid_rects()
        if above.collidelist(solids) == -1:
            return
        order = (1, -1) if vx >= 0 else (-1, 1)
        for shift in range(1, settings.CORNER_CORRECTION + 1):
            for direction in order:
                sweep = above.union(r).move(direction * shift, 0)
                if sweep.collidelist(solids) == -1:
                    x, y = self.body.position
                    self.body.position = (x + direction * shift, y)
                    self.space.reindex_shapes_for_body(self.body)
                    return

    # --- Getting hurt ------------------------------------------------------
    def take_hit(self, damage: int, from_x: float) -> bool:
        """Lose health and get knocked away. Returns False if invulnerable."""
        if self.invulnerable_timer > 0 or self.dashing or self.is_dead:
            return False
        self.hp -= damage
        self.invulnerable_timer = settings.HURT_INVULNERABILITY
        self.hurt_timer = settings.HURT_STUN
        audio.play("hurt")
        away = 1 if self.body.position.x >= from_x else -1
        kx, ky = settings.HERO_KNOCKBACK
        heavier = 1 + 0.25 * (damage - 1)  # big hits throw you further
        self.body.velocity = (kx * away * heavier, ky * heavier)
        self.squash = 0.3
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
        if abs(self.squash) > 0.02:
            # Wider and shorter (or thinner and taller), feet on the ground.
            w = round(screen_rect.width * (1 + self.squash))
            h = round(screen_rect.height * (1 - self.squash))
            sprite = pygame.transform.scale(sprite, (max(1, w), max(1, h)))
            surface.blit(sprite, sprite.get_rect(midbottom=screen_rect.midbottom))
        else:
            surface.blit(sprite, screen_rect)
        if self.special_ready:
            # A soft pulsing outline says "superpower ready".
            pulse = 2 + int(pygame.time.get_ticks() / 120) % 3
            pygame.draw.rect(surface, (255, 240, 150), screen_rect.inflate(pulse * 2, pulse * 2), 2, border_radius=8)
        self.weapon.draw(surface, camera, self)
