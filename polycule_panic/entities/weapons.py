"""Each hero's weapon. This is where the four heroes feel different.

Every weapon has the same small interface:

    update(dt, hero, actions, world)   called once per frame
    move_multiplier                    1.0 = hero runs at full speed
    draw(surface, camera, hero)        optional extra visuals

Weapons don't hurt enemies directly. They ADD a Hitbox or Projectile to
the world, and the world checks what they touch. That keeps every weapon
small, and new weapons (or enemy attacks!) reuse the same machinery.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio, settings
from polycule_panic.entities.attacks import Hitbox, Projectile

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.input import ActionState
    from polycule_panic.world import World


class Weapon:
    name = "Weapon"
    move_multiplier = 1.0
    damage_bonus = 0   # extra damage per shot, from upgrades (see upgrades.py)
    _buffer = 0.0      # seconds left in which an early attack press still counts

    def _wants_attack(self, dt: float, actions: ActionState) -> bool:
        """True if attack was pressed now, or a moment ago while we were busy.

        The same trick as the jump buffer: pressing a little early is not a
        mistake, so the next attack comes out as soon as it can.
        """
        self._buffer = max(0.0, self._buffer - dt)
        if "attack" in actions.pressed:
            self._buffer = settings.ATTACK_BUFFER
        return self._buffer > 0

    def update(self, dt: float, hero: Hero, actions: ActionState, world: World) -> None:
        raise NotImplementedError

    def draw(self, surface: pygame.Surface, camera: Camera, hero: Hero) -> None:
        pass


class MeleeWeapon(Weapon):
    """A swing in three phases: windup -> active -> recovery.

    windup:   the hero raises the weapon; nothing hurts yet (telegraph)
    active:   the hitbox exists and can hit enemies
    recovery: the swing finishes; you can't attack again until it ends

    While active, the swing also bats enemy shots back where they came from
    (World._deflect_shots).

    Tweaking these three numbers is most of what makes a sword feel fast
    and a hammer feel heavy.
    """

    def __init__(
        self,
        name: str,
        damage: int,
        windup: float,
        active: float,
        recovery: float,
        reach: int,
        height: int,
        knockback: tuple[float, float],
        color: tuple[int, int, int],
        move_multiplier_while_swinging: float = 1.0,
        shake: float = 0.0,
        sound: str = "sword_swing",
    ):
        self.name = name
        self.damage = damage
        self.windup = windup
        self.active = active
        self.recovery = recovery
        self.reach = reach
        self.height = height
        self.knockback = knockback
        self.color = color
        self.slowdown = move_multiplier_while_swinging
        self.shake = shake
        self.sound = sound  # played when the hit lands (see audio.py)
        self.phase = "ready"
        self.timer = 0.0
        self.hitbox: Hitbox | None = None

    @property
    def move_multiplier(self) -> float:
        return 1.0 if self.phase == "ready" else self.slowdown

    def update(self, dt: float, hero: Hero, actions: ActionState, world: World) -> None:
        wants_attack = self._wants_attack(dt, actions)
        if self.phase == "ready":
            if wants_attack:
                self._buffer = 0.0
                self.phase, self.timer = "windup", self.windup
            return

        self.timer -= dt
        if self.hitbox is not None:
            self.hitbox.rect = self._hitbox_rect(hero)  # follow the hero

        if self.timer > 0:
            return
        # The current phase just ended: move to the next one.
        if self.phase == "windup":
            self.phase, self.timer = "active", self.active
            kx, ky = self.knockback
            self.hitbox = Hitbox(
                rect=self._hitbox_rect(hero),
                damage=self.damage,
                knockback=(kx * hero.facing, ky),
                lifetime=self.active,
                color=self.color,
            )
            world.add_hitbox(self.hitbox)
            audio.play(self.sound)
            if self.shake:
                world.camera.shake(self.shake)
        elif self.phase == "active":
            self.phase, self.timer = "recovery", self.recovery
            self.hitbox = None
        else:
            self.phase = "ready"

    def _hitbox_rect(self, hero: Hero) -> pygame.Rect:
        body = hero.rect
        rect = pygame.Rect(0, 0, self.reach, self.height)
        rect.centery = body.centery
        if hero.facing > 0:
            rect.left = body.right - 4
        else:
            rect.right = body.left + 4
        return rect

    def draw(self, surface: pygame.Surface, camera: Camera, hero: Hero) -> None:
        if self.phase == "windup":
            # A small raised "weapon" above the hero telegraphs the swing.
            r = hero.rect
            tip = (r.centerx - 10 * hero.facing, r.top - 14)
            pygame.draw.line(surface, self.color, camera.apply_point(r.center), camera.apply_point(tip), 5)
        elif self.phase == "active" and self.hitbox is not None:
            _draw_swing(surface, camera.apply(self.hitbox.rect), hero.facing, 1 - self.timer / self.active, self.color)


def _draw_swing(surface: pygame.Surface, rect: pygame.Rect, facing: int, progress: float, color) -> None:
    """A crescent that sweeps from overhead down to the floor, following `progress` (0..1)."""
    centre = pygame.Vector2(rect.left if facing > 0 else rect.right, rect.centery)
    end = -80 + 160 * min(1.0, progress + 0.35)   # degrees; 0 is straight ahead
    outer, inner = [], []
    for i in range(9):
        t = i / 8
        angle = -80 + (end + 80) * t
        x, y = pygame.Vector2(1, 0).rotate(angle)
        tip = pygame.Vector2(x * rect.width * facing, y * rect.height / 2)
        outer.append(centre + tip)
        inner.append(centre + tip * (1 - 0.45 * t))   # thin at the start, thick at the blade
    pygame.draw.polygon(surface, color, outer + inner[::-1])


class Bow(Weapon):
    """Tap to shoot. Hold, then release, for a fast arrow that pierces."""

    name = "Bow and arrow"
    CHARGE_TIME = 0.45
    COOLDOWN = 0.25

    def __init__(self) -> None:
        self.charge = 0.0
        self.charging = False
        self.cooldown = 0.0

    @property
    def move_multiplier(self) -> float:
        return 0.5 if self.charging else 1.0

    @property
    def fully_charged(self) -> bool:
        return self.charge >= self.CHARGE_TIME

    def update(self, dt: float, hero: Hero, actions: ActionState, world: World) -> None:
        self.cooldown = max(0.0, self.cooldown - dt)
        if self._wants_attack(dt, actions) and self.cooldown == 0 and not self.charging:
            self._buffer = 0.0
            self.charging, self.charge = True, 0.0
        if self.charging:
            was_charged = self.fully_charged
            self.charge += dt
            if self.fully_charged and not was_charged:
                audio.play("bow_charged")
            if "attack" not in actions.held:
                self._release(hero, world)

    def _release(self, hero: Hero, world: World) -> None:
        strong = self.fully_charged
        audio.play("bow_shot_charged" if strong else "bow_shot")
        r = hero.rect
        world.add_projectile(
            Projectile(
                pos=pygame.Vector2(r.centerx + 16 * hero.facing, r.centery - 4),
                vel=pygame.Vector2((1100 if strong else 700) * hero.facing, 0),
                damage=(2 if strong else 1) + self.damage_bonus,
                size=(26, 4) if strong else (18, 4),
                color=(255, 220, 120) if strong else (230, 200, 160),
                pierce=strong,
                lifetime=1.2,
            )
        )
        self.charging, self.charge, self.cooldown = False, 0.0, self.COOLDOWN

    def draw(self, surface: pygame.Surface, camera: Camera, hero: Hero) -> None:
        if self.charging:
            # A bar over the hero's head fills up while charging.
            r = camera.apply(hero.rect)
            fill = min(1.0, self.charge / self.CHARGE_TIME)
            pygame.draw.rect(surface, (60, 60, 60), (r.x, r.y - 10, r.width, 4))
            color = (255, 220, 120) if self.fully_charged else (200, 200, 200)
            pygame.draw.rect(surface, color, (r.x, r.y - 10, r.width * fill, 4))


class MagicPen(Weapon):
    """Writes a glyph that drifts toward the nearest enemy. Hold to keep writing."""

    name = "Magic pen"
    COOLDOWN = 0.35

    def __init__(self) -> None:
        self.cooldown = 0.0

    def update(self, dt: float, hero: Hero, actions: ActionState, world: World) -> None:
        self.cooldown = max(0.0, self.cooldown - dt)
        if (self._wants_attack(dt, actions) or "attack" in actions.held) and self.cooldown == 0:
            self._buffer = 0.0
            audio.play("pen_glyph")
            r = hero.rect
            world.add_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + 18 * hero.facing, r.top + 8),
                    vel=pygame.Vector2(380 * hero.facing, -60),
                    damage=1 + self.damage_bonus,
                    size=(14, 14),
                    color=(255, 140, 220),
                    homing=4.0,
                    lifetime=2.0,
                    knockback=120,
                )
            )
            self.cooldown = self.COOLDOWN


def sword() -> Weapon:
    """Rook: quick, light, short reach. Mash it."""
    return MeleeWeapon(
        name="Sword", damage=1, windup=0.03, active=0.10, recovery=0.12,
        reach=46, height=36, knockback=(260, -150), color=(200, 230, 255),
    )


def sledgehammer() -> Weapon:
    """Bram: slow and heavy, but hits hard, far and shakes the screen."""
    return MeleeWeapon(
        name="Sledgehammer", damage=3, windup=0.22, active=0.12, recovery=0.30,
        reach=64, height=60, knockback=(650, -450), color=(255, 245, 230),
        move_multiplier_while_swinging=0.35, shake=6.0, sound="hammer_swing",
    )
