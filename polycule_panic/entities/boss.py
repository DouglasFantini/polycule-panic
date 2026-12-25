"""Bosses: the shared Boss base class, and Jealousy (Garden of Thorns).

Every other boss has a file of its own in this folder. When a boss falls it
isn't destroyed: it shrinks and says what it needed all along (LastWords).

The boss is a STATE MACHINE: it is always in exactly one state, and each
state decides what it does and which state comes next. Reading the
`state` attribute (or pressing F1) tells you what it is thinking.

    dormant -> intro -> idle -> (charge | leap | spit) -> idle -> ...

    charge:  glows, then dashes at you and bonks into the wall (dizzy)
    leap:    jumps to where you stand and sends shockwaves along the floor
    spit:    spits a fan of green eyes at you

At half health it enrages once: it roars, calls two imps, and from then
on it is faster and picks its attacks at random.

Every attack is TELEGRAPHED (a windup you can see) so the player can
learn to dodge. That is most of what makes a boss feel fair.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.enemy import Enemy, Imp, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World


class Boss(Enemy):
    """What every boss shares. Each boss writes its own `act` state machine.

    A boss sleeps ("dormant") until the hero walks into its arena, shrugs
    off knockback, and carries the text the game shows around the fight.
    """

    NAME = "Boss"
    SUBTITLE = ""
    BAR_COLOR = (110, 200, 90)       # health bar at the bottom of the screen
    BANNER_COLOR = (150, 230, 120)   # its name, when the fight starts
    DEFEAT_LINES: tuple[str, ...] = ()
    LAST_WORDS = ""                  # what it needed all along, said when it falls
    MUSIC = "boss_jealousy"          # its fight music, see audio.py
    CONTACT_DAMAGE = 1
    DROPS_HEARTS = False
    CHARM_RESIST = 0.4    # charmed for 40% as long as a small enemy
    MASS = 10.0
    INTRO_TIME = 1.6

    def __init__(self, space, position):
        super().__init__(space, position)
        self.home = position
        self.state = "dormant"
        self.timer = 0.0
        self.enraged = False

    # --- Enemy interface ----------------------------------------------------
    @property
    def targetable(self) -> bool:
        return self.state != "dormant"

    @property
    def harmless(self) -> bool:
        return self.state in ("dormant", "intro") or super().harmless

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        """Bosses flash but don't get knocked around (much)."""
        if not self.targetable:
            return
        self.hp -= damage
        self.flash_timer = 0.08
        self.charm_timer = 0.0

    def update(self, dt: float, world: World) -> None:
        # Not Enemy.update: the boss is never stunned by hits.
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.charm_timer > 0:
            self.charm_timer -= dt
            self.body.velocity = (0, self.body.velocity.y)
            return
        self.act(dt, world)

    # --- The state machine --------------------------------------------------
    def wake_up(self) -> None:
        """Called by the world when the hero walks into the arena."""
        if self.state == "dormant":
            self._enter("intro", self.INTRO_TIME)
            audio.play("boss_roar")

    def _enter(self, state: str, timer: float = 0.0) -> None:
        self.state = state
        self.timer = timer


class TalkingBoss(Boss):
    """What the later bosses share: a picture, a colour per mood, and shouting.

    Subclasses list what they say in each state in SHOUTS, and draw their
    extra bits after super().draw().
    """

    SHOUTS: dict[str, str] = {}
    LETTER = ""                          # drawn on the placeholder box
    ANGRY_COLOR = (200, 80, 80)          # below half health
    TELEGRAPH_COLOR = (255, 245, 210)    # flickers while winding up

    def __init__(self, space, position):
        super().__init__(space, position)
        self.age = 0.0

    @property
    def speed_up(self) -> float:
        return 1.25 if self.enraged else 1.0

    def update(self, dt: float, world: World) -> None:
        self.age += dt
        self.timer -= 0 if self.charm_timer > 0 else dt
        super().update(dt, world)

    @property
    def above(self) -> tuple[int, int]:
        """Where a word can pop up without covering what it shouts."""
        return self.rect.centerx, self.rect.top - 40

    def shout(self) -> str:
        return self.SHOUTS.get(self.state, "")

    def body_color(self) -> tuple[int, int, int]:
        if self.flash_timer > 0:
            return (255, 255, 255)
        if self.state.endswith("_windup") and int(self.timer * 20) % 2 == 0:
            return self.TELEGRAPH_COLOR
        return self.ANGRY_COLOR if self.enraged else self.COLOR

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        screen = camera.apply(self.rect)
        sprite = art.get_sprite(self.SPRITE, self.SIZE, self.body_color(), self.LETTER)
        surface.blit(pygame.transform.flip(sprite, True, False) if self.direction < 0 else sprite, screen)
        if self.shout():
            label = art.text(self.shout(), 26, (255, 235, 215))
            surface.blit(label, label.get_rect(midbottom=(screen.centerx, screen.top - 12)))
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 16), 11)


class LastWords(Effect):
    """A beaten boss, small and calm now, saying the one honest line."""

    def __init__(self, boss: Boss, floor: float):
        super().__init__(4.0)
        self.boss, self.floor = boss, floor
        self.start = boss.rect
        self.age = 0.0

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        self.age += dt

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        shrink = min(1.0, self.age / 0.6)
        size = max(self.boss.SIZE)
        scale = 1 + (34 / size - 1) * shrink
        w, h = (max(8, round(side * scale)) for side in self.boss.SIZE)
        rect = pygame.Rect(0, 0, w, h)
        rect.midbottom = (self.start.centerx, round(self.start.bottom + (self.floor - self.start.bottom) * shrink))
        screen = camera.apply(rect)
        surface.blit(pygame.transform.scale(art.get_sprite(self.boss.SPRITE, self.boss.SIZE, self.boss.COLOR, ""), (w, h)), screen)
        if self.age > 0.5:
            label = art.text(self.boss.LAST_WORDS, 28, (255, 240, 225))
            box = label.get_rect(midbottom=(screen.centerx, screen.top - 18)).inflate(24, 14)
            box.clamp_ip(surface.get_rect().inflate(-20, -20))
            pygame.draw.rect(surface, (40, 34, 50), box, border_radius=10)
            pygame.draw.rect(surface, (255, 190, 210), box, 2, border_radius=10)
            surface.blit(label, label.get_rect(center=box.center))


class Jealousy(Boss):
    NAME = "Jealousy"
    LAST_WORDS = "I thought you'd forget me."
    SUBTITLE = "the green-eyed heart"
    SPRITE = "jealousy"
    SIZE = (88, 112)
    COLOR = (90, 170, 80)
    MAX_HP = 45
    DEFEAT_LINES = (
        "Jealousy was only the fear of losing someone.",
        "It shrinks into a little green bird and flies home.",
    )

    CHARGE_WINDUP = 0.65
    CHARGE_SPEED = 520.0
    DIZZY_TIME = 0.9
    LEAP_HEIGHT_SPEED = 1050.0
    SPIT_WINDUP = 0.45
    SHOCKWAVE_SPEED = 380.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.attack_cycle = ["charge", "leap", "spit"]
        self.next_attack = 0
        self.last_attack = ""
        self.air_time = 0.0

    def act(self, dt: float, world: World) -> None:
        self.timer -= dt
        hero_x = world.nearest_hero(self.position).position.x
        on_ground = physics.is_on_ground(self.body)
        vx, vy = self.body.velocity
        speed_up = 1.3 if self.enraged else 1.0

        if self.state in ("dormant", "intro"):
            self.body.velocity = (0, vy)
            if self.state == "intro" and self.timer <= 0:
                self._enter("idle", 0.6)
            elif self.state == "intro":
                world.camera.shake(3)

        elif self.state == "idle":
            self.direction = 1 if hero_x > self.position.x else -1
            self.body.velocity = (0, vy)
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._enrage(world)
            elif self.timer <= 0:
                self._start_attack()

        elif self.state == "enrage":
            self.body.velocity = (0, vy)
            world.camera.shake(4)
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "charge_windup":
            self.direction = 1 if hero_x > self.position.x else -1
            self.body.velocity = (0, vy)
            if self.timer <= 0:
                self._enter("charging", 3.0)
                audio.play("boss_charge")

        elif self.state == "charging":
            self.body.velocity = (self.direction * self.CHARGE_SPEED * speed_up, vy)
            if physics.touching_wall(self.body) == self.direction:
                world.camera.shake(9)
                audio.play("boss_crash")
                self.body.velocity = (-self.direction * 200, -300)
                self._enter("dizzy", self.DIZZY_TIME)
            elif self.timer <= 0:
                self._enter("idle", 0.5)

        elif self.state == "dizzy":
            if on_ground:
                self.body.velocity = (0, vy)
            if self.timer <= 0:
                self._enter("idle", 0.5 / speed_up)

        elif self.state == "leap_windup":
            self.body.velocity = (0, vy)
            if self.timer <= 0:
                self._leap_toward(hero_x)

        elif self.state == "airborne":
            self.air_time += dt
            if on_ground and self.air_time > 0.15:
                self._land(world)

        elif self.state == "spit_windup":
            self.direction = 1 if hero_x > self.position.x else -1
            self.body.velocity = (0, vy)
            if self.timer <= 0:
                self._spit(world)
                self._enter("idle", 0.9 / speed_up)

    def _start_attack(self) -> None:
        if self.enraged:
            options = [a for a in self.attack_cycle if a != self.last_attack]
            attack = random.choice(options)
        else:
            attack = self.attack_cycle[self.next_attack % len(self.attack_cycle)]
            self.next_attack += 1
        self.last_attack = attack
        windups = {"charge": self.CHARGE_WINDUP, "leap": 0.4, "spit": self.SPIT_WINDUP}
        self._enter(f"{attack}_windup", windups[attack] / (1.25 if self.enraged else 1.0))

    def _enrage(self, world: World) -> None:
        self.enraged = True
        self._enter("enrage", 1.2)
        audio.play("boss_enrage")
        left, right = world.arena_bounds()
        for x in (left + 80, right - 80):
            world.spawn_enemy(Imp(world.space, (x, self.position.y)))

    def _leap_toward(self, target_x: float) -> None:
        """Jump so that we land on target_x.

        Going up at speed v under gravity g, we are in the air for 2v/g
        seconds (up, then down again). To cover the distance dx in that
        time, the sideways speed must be dx / (2v/g).
        """
        v = self.LEAP_HEIGHT_SPEED
        flight_time = 2 * v / settings.GRAVITY
        dx = target_x - self.position.x
        vx = max(-700.0, min(700.0, dx / flight_time))
        self.body.velocity = (vx, -v)
        self.air_time = 0.0
        self._enter("airborne")
        audio.play("boss_leap")

    def _land(self, world: World) -> None:
        world.camera.shake(10)
        audio.play("boss_land")
        self.body.velocity = (0, 0)
        r = self.rect
        for direction in (-1, 1):
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + direction * 40, r.bottom - 12),
                    vel=pygame.Vector2(direction * self.SHOCKWAVE_SPEED, 0),
                    damage=1,
                    size=(26, 22),
                    color=(140, 220, 110),
                    lifetime=3.0,
                )
            )
        self._enter("idle", 0.8 / (1.3 if self.enraged else 1.0))

    def _spit(self, world: World) -> None:
        audio.play("boss_spit")
        count = 5 if self.enraged else 3
        aim = world.nearest_hero(self.position).position - self.position
        if aim.length_squared() == 0:
            aim = pygame.Vector2(self.direction, 0)
        aim.scale_to_length(330)
        spread = 14
        r = self.rect
        for i in range(count):
            angle = (i - (count - 1) / 2) * spread
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + self.direction * 30, r.top + 30),
                    vel=aim.rotate(angle),
                    damage=1,
                    deflectable=True,
                    size=(16, 16),
                    color=(120, 255, 140),
                    lifetime=3.0,
                )
            )

    # --- Drawing ----------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        winding_up = self.state.endswith("_windup") or self.state == "enrage"
        if self.flash_timer > 0:
            color = (255, 255, 255)
        elif winding_up and int(self.timer * 20) % 2 == 0:
            color = (200, 255, 120)  # telegraph: flicker before attacking
        elif self.enraged:
            color = (60, 140, 50)
        else:
            color = self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "J")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen = camera.apply(self.rect)
        surface.blit(sprite, screen)
        if self.state == "dizzy":
            for i in range(3):
                angle = pygame.time.get_ticks() / 4 + i * 120
                offset = pygame.Vector2(30, 0).rotate(angle)
                pygame.draw.circle(surface, (255, 240, 120), (screen.centerx + offset.x, screen.top - 10 + offset.y / 3), 4)
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 16), 11)
