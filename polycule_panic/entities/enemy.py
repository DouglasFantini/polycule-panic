"""The small enemies.

Enemy       what every enemy shares: health, getting hit, being charmed
Imp         a jealous imp that patrols back and forth on the ground
Gossip      a flying whisper that follows you and spits rumours
Alarm       a little alarm clock that rattles, then hops at you
            (the Clockwork Calendar)
The others live in files of their own: entities/ghoster.py (hides, then
lunges), entities/gatekeeper.py (blocks hits from the front),
entities/attachment.py (Clinger and Bolter, who react to your distance) and
entities/habits.py (Fixer, Should, Tally, Trigger and Stonewaller).

The boss (entities/boss.py) is an Enemy too, so attacks, superpowers and
the world treat all of them the same way.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities.attacks import Projectile

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

WORLD_ONLY = pymunk.ShapeFilter(mask=physics.CAT_WORLD)


class Enemy:
    """Base class. Subclasses set the class constants and write `act`."""

    SPRITE = "imp"               # assets/sprites/<SPRITE>.png replaces the box
    SIZE = (26, 30)
    COLOR = settings.ENEMY_COLOR
    MAX_HP = 3
    CONTACT_DAMAGE = 1
    STUN_TIME = 0.35             # after a hit it flies back instead of acting
    CHARM_RESIST = 1.0           # the boss shrugs off charms faster (0.4)
    MASS = 1.0
    hunting = False              # Endless Panic: comes for you, ledges or not
    DROPS_HEARTS = True          # may leave a heart behind when beaten
    KNOCKBACK_TAKEN = 1.0        # <1 for enemies that barely budge when hit
    LIKES_HELP = True            # a Fixer may shield it (see habits.py)

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        self.space = space
        self.body, self.shape = physics.create_character_body(
            space, position, self.SIZE, mass=self.MASS, shape_filter=physics.ENEMY_FILTER
        )
        self.hp = self.MAX_HP
        self.direction = -1
        self.stun_timer = 0.0
        self.flash_timer = 0.0
        self.charm_timer = 0.0   # Wren's superpower: charmed enemies freeze
        self.shield = 0          # hits a Fixer's shield will still soak up

    # --- Read-only views --------------------------------------------------
    @property
    def position(self) -> pygame.Vector2:
        return pygame.Vector2(self.body.position.x, self.body.position.y)

    @property
    def rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, *self.SIZE)
        r.center = (round(self.body.position.x), round(self.body.position.y))
        return r

    @property
    def is_dead(self) -> bool:
        return self.hp <= 0

    @property
    def harmless(self) -> bool:
        """True while touching it does not hurt (charmed, asleep...)."""
        return self.charm_timer > 0

    @property
    def targetable(self) -> bool:
        """Homing spells and superpowers only aim at targetable enemies."""
        return True

    # --- Every frame ------------------------------------------------------
    def update(self, dt: float, world: World) -> None:
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.charm_timer > 0:
            self.charm_timer -= dt
            self.body.velocity = (0, self.body.velocity.y)
            return
        if self.stun_timer > 0:
            self.stun_timer -= dt
            return  # let the knockback velocity play out
        self.act(dt, world)

    def act(self, dt: float, world: World) -> None:
        """What this enemy does when it is free to move. Override me."""

    def ledge_ahead(self) -> bool:
        """Cast a short ray down just in front of our feet. No ground = ledge."""
        r = self.rect
        x = r.centerx + self.direction * (r.width / 2 + 4)
        hit = self.space.segment_query_first((x, r.bottom - 2), (x, r.bottom + 12), 0, WORLD_ONLY)
        return hit is None

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        """True if this hit bounces off (the gatekeeper's shield). Override me."""
        return False

    def resize(self, size: tuple[int, int]) -> None:
        """Grow or shrink, keeping our feet where they are."""
        x, y = self.body.position
        feet = y + self.SIZE[1] / 2
        self.SIZE = size
        self.space.remove(self.shape)
        self.shape = physics.character_shape(self.body, size, self.shape.filter)
        self.space.add(self.shape)
        self.body.position = (x, feet - size[1] / 2)
        self.space.reindex_shapes_for_body(self.body)

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if not self.targetable:
            return
        self.hp -= damage
        self.stun_timer = self.STUN_TIME
        self.flash_timer = 0.1
        self.charm_timer = 0.0  # a hit breaks the spell
        kx, ky = knockback
        self.body.velocity = (kx * self.KNOCKBACK_TAKEN, ky * self.KNOCKBACK_TAKEN)

    def charm(self, seconds: float) -> None:
        if self.targetable:
            self.charm_timer = seconds * self.CHARM_RESIST

    def remove_from(self, space: pymunk.Space) -> None:
        space.remove(self.body, self.shape)

    # --- Drawing ----------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        color = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen_rect = camera.apply(self.rect)
        if self.flash_timer > 0:
            # Squashed by the blow for as long as it flashes white.
            w, h = screen_rect.width, screen_rect.height
            sprite = pygame.transform.scale(sprite, (round(w * 1.25), round(h * 0.8)))
            screen_rect = sprite.get_rect(midbottom=screen_rect.midbottom)
        surface.blit(sprite, screen_rect)
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 12)), 7)


class Imp(Enemy):
    """Simple "patrol" AI: walk until a wall or a ledge, then turn around.

    With hunting = True (Endless Panic) it isn't afraid of ledges: it walks
    toward the nearest hero and hops down from platforms to get there.
    """

    SPRITE = "imp"
    SIZE = (26, 30)
    SPEED = 80.0
    MAX_HP = 3

    def act(self, dt: float, world: World) -> None:
        if physics.is_on_ground(self.body):
            wall = physics.touching_wall(self.body)
            if self.hunting:
                dx = world.nearest_hero(self.position).position.x - self.position.x
                if abs(dx) > 60:  # a dead zone, so it doesn't jitter under you
                    self.direction = 1 if dx > 0 else -1
            elif wall == self.direction or self.ledge_ahead():
                self.direction *= -1
            self.body.velocity = (self.direction * self.SPEED, self.body.velocity.y)


def _no_gravity(body: pymunk.Body, gravity, damping: float, dt: float) -> None:
    """pymunk calls this instead of its usual velocity update: gravity off."""
    pymunk.Body.update_velocity(body, (0, 0), damping, dt)


class Gossip(Enemy):
    """A flying whisper. Hovers above you and spits slow rumour bubbles.

    It flies, so we switch gravity off for its body only (velocity_func).
    It still bumps into walls, which keeps it out of the ground.
    """

    SPRITE = "gossip"
    SIZE = (30, 22)
    COLOR = (170, 210, 120)
    MAX_HP = 2
    SPEED = 120.0
    NOTICE_RANGE = 460      # starts following when the hero is this close
    SHOOT_RANGE = 400
    SHOOT_EVERY = 2.4       # seconds between rumours
    KNOCKBACK_TAKEN = 0.7   # no gravity, so it would drift a long way

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.shoot_timer = 1.0
        self.age = 0.0

    def act(self, dt: float, world: World) -> None:
        self.age += dt
        hero_pos = world.nearest_hero(self.position).position
        to_hero = hero_pos - self.position
        if to_hero.length() > self.NOTICE_RANGE:
            self.body.velocity = (0, 0)
            return

        # Aim for a spot above the hero's head, and bob up and down.
        goal = hero_pos + pygame.Vector2(-90 * (1 if to_hero.x > 0 else -1), -150)
        goal.y += 25 * math.sin(self.age * 3.5)
        wanted = goal - self.position
        if wanted.length() > 8:
            wanted.scale_to_length(self.SPEED)
        self.body.velocity = tuple(wanted)
        self.direction = 1 if to_hero.x > 0 else -1

        self.shoot_timer -= dt
        if self.shoot_timer <= 0 and to_hero.length() < self.SHOOT_RANGE:
            self.shoot_timer = self.SHOOT_EVERY
            audio.play("gossip_spit")
            world.add_enemy_projectile(
                Projectile(
                    pos=self.position,
                    vel=to_hero.normalize() * 230,
                    damage=1,
                    size=(14, 14),
                    color=(200, 240, 140),
                    lifetime=2.5,
                    deflectable=True,
                )
            )


class Alarm(Enemy):
    """A hopping alarm clock: it RATTLES (the telegraph), then jumps at you.

    The jump uses the same maths as Jealousy's leap (boss.py): pick an
    upward speed, work out how long we are in the air, and divide the
    distance by that time to get the sideways speed.
    """

    SPRITE = "alarm"
    SIZE = (26, 26)
    COLOR = (225, 185, 90)
    MAX_HP = 2
    NOTICE_RANGE = 420
    REST_TIME = 1.3          # seconds sitting still between hops
    RATTLE_TIME = 0.4        # seconds of shaking before a hop
    HOP_SPEED = 620.0        # upward speed of a hop
    MAX_HOP_DISTANCE = 160   # it is an alarm clock, not an athlete

    def __init__(self, space: pymunk.Space, position: tuple[float, float]):
        super().__init__(space, position)
        self.rest_timer = self.REST_TIME
        self.rattle_timer = 0.0

    @property
    def rattling(self) -> bool:
        return self.rattle_timer > 0

    def act(self, dt: float, world: World) -> None:
        if not physics.is_on_ground(self.body):
            return  # mid-hop: let physics carry it
        self.body.velocity = (0, self.body.velocity.y)
        to_hero = world.nearest_hero(self.position).position - self.position
        if self.rattling:
            self.rattle_timer -= dt
            if self.rattle_timer <= 0:
                self._hop(to_hero.x)
            return
        self.rest_timer -= dt
        if self.rest_timer <= 0 and to_hero.length() < self.NOTICE_RANGE:
            self.direction = 1 if to_hero.x > 0 else -1
            self.rattle_timer = self.RATTLE_TIME
            audio.play("alarm_rattle")

    def _hop(self, dx: float) -> None:
        flight_time = 2 * self.HOP_SPEED / settings.GRAVITY
        dx = max(-self.MAX_HOP_DISTANCE, min(self.MAX_HOP_DISTANCE, dx))
        self.body.velocity = (dx / flight_time, -self.HOP_SPEED)
        self.rest_timer = self.REST_TIME

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        # Shake sideways while rattling, so the hop is never a surprise.
        shake = 3 * math.sin(self.rattle_timer * 80) if self.rattling else 0
        color = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "")
        screen = camera.apply(self.rect).move(round(shake), 0)
        surface.blit(sprite, screen)
        # Two little bells on top: the placeholder says "alarm clock".
        for side in (-1, 1):
            pygame.draw.circle(surface, (250, 220, 130), (screen.centerx + side * 9, screen.top - 2), 5)
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 14)), 7)


def draw_heart(surface: pygame.Surface, center: tuple[int, int], size: int, color=(255, 110, 160)) -> None:
    """A little heart made of two circles and a triangle."""
    x, y = center
    r = size // 2
    pygame.draw.circle(surface, color, (x - r, y), r + 1)
    pygame.draw.circle(surface, color, (x + r, y), r + 1)
    pygame.draw.polygon(surface, color, [(x - size - 1, y + 1), (x + size + 1, y + 1), (x, y + size + 2)])
