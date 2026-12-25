"""The Other Half, the boss of the Honeymoon Suite.

"Two becoming one" sounds lovely, until neither half can stand up alone.
Two figures share one health bar and one thread between them.

THE RULE: while they are close together they heal each other's wounds. Lure
one far away from the other and the thread pulls TIGHT: hit the glowing knot
in the middle to snap it. Alone, both of them panic, can't hurt you, and
every hit counts double, until they find each other again.

A state machine, like every boss (F1 in game shows the state):

    dormant -> intro -> idle -> (lunge | waltz | hearts | tether) -> idle

    lunge:   the half nearest to you leaps at you, the other stays behind.
             Stand far from the one that stays and the thread goes "taut".
    waltz:   both glide across the whole arena. Jump over them.
    hearts:  they finish each other's sentences, in a fan of paper hearts.
    tether:  (below half health) a thread flies at you and drags you along.
             Dash, or swing at its knot, to get loose.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities import particles
from polycule_panic.entities.attachment import Clinger
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.enemy import Enemy, _no_gravity, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

SPACING = 66             # how far apart they stand when they are "together"
HEALING_RANGE = 170      # closer than this, they heal each other
TAUT_RANGE = 270         # further than this, the thread is tight enough to cut
THREAD = (255, 120, 170)


class OtherHalf(TalkingBoss):
    NAME = "The Other Half"
    SUBTITLE = "we finish each other's... sentences"
    MUSIC = "boss_other_half"
    SPRITE = "other_half_a"
    SIZE = (56, 92)
    COLOR = (235, 130, 160)
    ANGRY_COLOR = (215, 80, 120)
    MAX_HP = 60
    BAR_COLOR = (240, 130, 165)
    BANNER_COLOR = (255, 170, 200)
    DEFEAT_LINES = (
        "Two halves were never what made it whole.",
        "They stand side by side, holding hands, with no thread at all.",
    )
    LAST_WORDS = "Oh. You're still here."
    SHOUTS = {
        "idle": "We're so happy.",
        "lunge_windup": "Be right back!",
        "waltz_windup": "They're playing our song!",
        "waltzing": "One, two, three...",
        "hearts_windup": "We always...",
        "tether_windup": "Come be with us!",
        "taut": "Come back!",
        "alone": "Who even am I?!",
    }

    WINDUPS = {"lunge": 0.55, "waltz": 0.75, "hearts": 0.5, "tether": 0.6}
    REGROUP_SPEED = 190.0
    WALTZ_SPEED = 330.0
    LUNGE_SPEED = 820.0      # upward speed of the leap
    LUNGE_REACH = 70         # it overshoots you by this much
    TAUT_TIME = 2.6
    ALONE_TIME = 5.0
    HEAL_PER_SECOND = 4.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.partner: Partner | None = None
        self.knot: Knot | None = None
        self.next_attack = 0
        self.lunger: Enemy = self
        self.air_time = 0.0
        self.wounds = 0.0        # damage they can still heal
        self._healed = 0.0
        self.healing = 0.0

    # --- Handy views ----------------------------------------------------------
    @property
    def distance(self) -> float:
        return abs(self.position.x - self.partner.position.x) if self.partner else 0.0

    @property
    def snapped(self) -> bool:
        return self.state == "alone"

    @property
    def harmless(self) -> bool:
        return self.snapped or super().harmless

    @property
    def middle(self) -> pygame.Vector2:
        other = self.partner.position if self.partner else self.position
        return (self.position + other) / 2

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if not self.targetable:
            return
        super().take_hit(damage * (2 if self.snapped else 1), knockback)
        if not self.snapped and self.distance < HEALING_RANGE:
            self.wounds += damage

    # --- The state machine ------------------------------------------------------
    def act(self, dt: float, world: World) -> None:
        if self.partner is None:
            if self.state == "dormant":
                return
            self._bring_partner(world)
        if self.state not in ("lunging", "waltzing"):
            self._stop(self, self.partner)
        hero = world.nearest_hero(self.middle)
        self.direction = 1 if hero.position.x > self.position.x else -1
        self.partner.direction = 1 if hero.position.x > self.partner.position.x else -1
        self._heal(dt)

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.5)

        elif self.state == "idle":
            together = self._regroup(world)
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._enrage(world)
            elif self.timer <= 0 and together:
                self._start_attack(world)

        elif self.state == "lunge_windup":
            if self.timer <= 0:
                self._lunge(world)

        elif self.state == "lunging":
            self.air_time += dt
            self._stop(self.partner if self.lunger is self else self)
            if self.air_time > 0.15 and physics.is_on_ground(self.lunger.body):
                self._stop(self.lunger)
                world.camera.shake(6)
                audio.play("boss_land")
                if self.distance > TAUT_RANGE:
                    self._pull_tight(world)
                else:
                    self._enter("idle", 0.6 / self.speed_up)

        elif self.state == "taut":
            if self.knot.is_dead:
                self._snap(world)
            elif self.timer <= 0:
                self.knot.hp = 0     # not cut in time: it pulls them back together
                self._enter("idle", 0.3)

        elif self.state == "alone":
            if self.timer < self.ALONE_TIME - 1.6:   # frozen first, then they look for each other
                for half, other in ((self, self.partner), (self.partner, self)):
                    way = 1 if other.position.x > half.position.x else -1
                    half.body.velocity = (way * 62, half.body.velocity.y)
            if self.timer <= 0 or self.distance < SPACING + 10:
                self._enter("idle", 0.8)
                audio.play("half_heal")

        elif self.state == "waltz_windup":
            if self.timer <= 0:
                self._enter("waltzing", 4.0)
                audio.play("half_waltz")

        elif self.state == "waltzing":
            left, right = world.arena_bounds()
            speed = self.waltz_way * self.WALTZ_SPEED * self.speed_up
            edges = [half.position.x + self.waltz_way * self.SIZE[0] for half in (self, self.partner)]
            if self.timer <= 0 or not left < min(edges) or not max(edges) < right:
                self._stop(self, self.partner)
                self._enter("idle", 0.7 / self.speed_up)
            else:
                for half in (self, self.partner):
                    half.body.velocity = (speed, half.body.velocity.y)

        elif self.state == "hearts_windup":
            if self.timer <= 0:
                self._throw_hearts(world)
                self._enter("idle", 1.0 / self.speed_up)

        elif self.state == "tether_windup":
            if self.timer <= 0:
                self._throw_tether(world)
                self._enter("idle", 1.4)

    def _start_attack(self, world: World) -> None:
        cycle = ("lunge", "waltz", "lunge", "hearts") if not self.enraged else ("lunge", "tether", "waltz", "lunge", "hearts")
        attack = cycle[self.next_attack % len(cycle)]
        self.next_attack += 1
        if attack == "lunge":
            # Whoever is closer to you goes, and that stretches the thread most.
            x = world.nearest_hero(self.middle).position.x
            self.lunger = min((self, self.partner), key=lambda half: abs(half.position.x - x))
        elif attack == "waltz":
            left, right = world.arena_bounds()
            self.waltz_way = 1 if self.middle.x < (left + right) / 2 else -1
        self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

    # --- Together -----------------------------------------------------------------
    def _bring_partner(self, world: World) -> None:
        self.partner = Partner(world.space, (self.position.x + SPACING, self.position.y), self)
        world.spawn_enemy(self.partner)

    @staticmethod
    def _stop(*halves: Enemy) -> None:
        for half in halves:
            half.body.velocity = (0, half.body.velocity.y)

    def _regroup(self, world: World) -> bool:
        """Walk back to each other. True once they stand side by side."""
        gap = self.partner.position.x - self.position.x
        if abs(abs(gap) - SPACING) < 14:
            return True
        way = (1 if gap > 0 else -1) * (1 if abs(gap) > SPACING else -1)
        left, right = world.arena_bounds()
        for half, sign in ((self, way), (self.partner, -way)):
            ahead = half.position.x + sign * self.SIZE[0]
            if left < ahead < right:
                half.body.velocity = (sign * self.REGROUP_SPEED * self.speed_up, half.body.velocity.y)
        return False

    def _heal(self, dt: float) -> None:
        self.healing -= dt
        if self.snapped or self.distance > HEALING_RANGE or self.wounds <= 0 or self.hp <= 0:
            return
        self._healed += self.HEAL_PER_SECOND * dt
        if self._healed >= 1.0:
            self._healed -= 1.0
            self.wounds = max(0.0, self.wounds - 1)
            self.hp = min(self.MAX_HP, self.hp + 1)
            self.healing = 0.5     # show little hearts, so you can see it happen

    def _enrage(self, world: World) -> None:
        self.enraged = True
        audio.play("boss_enrage")
        world.camera.shake(8)
        left, right = world.arena_bounds()
        far = left + 70 if self.middle.x > (left + right) / 2 else right - 70
        world.spawn_enemy(Clinger(world.space, (far, self.position.y)))
        self._enter("idle", 0.8)

    # --- Apart ----------------------------------------------------------------------
    def _lunge(self, world: World) -> None:
        """The same jump maths as Jealousy's leap: distance / time in the air."""
        left, right = world.arena_bounds()
        start = self.lunger.position.x
        target = world.nearest_hero(self.lunger.position).position.x
        target += self.LUNGE_REACH if target > start else -self.LUNGE_REACH
        target = max(left + 40, min(right - 40, target))
        flight = 2 * self.LUNGE_SPEED / settings.GRAVITY
        self.lunger.body.velocity = ((target - start) / flight, -self.LUNGE_SPEED)
        self.air_time = 0.0
        self._enter("lunging")
        audio.play("boss_leap")

    def _pull_tight(self, world: World) -> None:
        self.knot = Knot(world.space, tuple(self.middle), self, 2 + len(world.active_heroes))
        world.spawn_enemy(self.knot)
        self._enter("taut", self.TAUT_TIME)
        audio.play("half_taut")

    def _snap(self, world: World) -> None:
        self.wounds = 0.0
        self._enter("alone", self.ALONE_TIME)
        audio.play("half_snap")
        world.camera.shake(9)
        world.add_effect(particles.FloatingText("Snap!", tuple(self.middle), 44, (255, 230, 150)))

    # --- Things they throw --------------------------------------------------------------
    def _throw_hearts(self, world: World) -> None:
        audio.play("boss_spit")
        for half in (self, self.partner):
            aim = world.nearest_hero(half.position).position - half.position
            aim = aim.normalize() * 280 if aim.length() else pygame.Vector2(280, 0)
            count = 3 if self.enraged else 2
            for i in range(count):
                world.add_enemy_projectile(Projectile(
                    pos=half.position + (0, -20), vel=aim.rotate((i - (count - 1) / 2) * 20), damage=1,
                    size=(18, 16), color=THREAD, lifetime=3.0, deflectable=True,
                ))

    def _throw_tether(self, world: World) -> None:
        aim = world.nearest_hero(self.position).position - self.position
        aim = aim.normalize() * 470 if aim.length() else pygame.Vector2(470, 0)
        world.add_enemy_projectile(Projectile(
            pos=pygame.Vector2(self.position), vel=aim, damage=1, size=(24, 24), color=(255, 90, 150), lifetime=2.0,
            on_hit=lambda hero, world: world.add_effect(Tether(self, hero, world)),
        ))
        audio.play("bow_shot")

    # --- Drawing ------------------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.partner is None:
            # Asleep: the partner isn't here yet, so draw a stand-in next to us.
            stand_in = camera.apply(self.rect.move(SPACING, 0))
            surface.blit(art.get_sprite("other_half_b", self.SIZE, Partner.COLOR, "H"), stand_in)
        elif not self.snapped:
            self._draw_thread(surface, camera)
        super().draw(surface, camera)
        if self.healing > 0 and self.partner is not None:
            x, y = camera.apply_point(self.middle)
            for i in range(3):       # hearts going back and forth: they patch each other up
                draw_heart(surface, (x + 26 * math.sin(self.age * 5 + i * 2.1), y - 30 + i * 22), 6, (150, 240, 160))

    def _draw_thread(self, surface: pygame.Surface, camera: Camera) -> None:
        a, b = (pygame.Vector2(camera.apply_point(half.rect.center)) for half in (self, self.partner))
        tight = self.state == "taut"
        sag = 2 * math.sin(self.age * 60) if tight else max(0.0, 46 - self.distance / 8)
        points = [a.lerp(b, i / 12) + (0, sag * 4 * (i / 12) * (1 - i / 12)) for i in range(13)]
        pygame.draw.lines(surface, (255, 235, 150) if tight else THREAD, False, points, 5 if tight else 3)


class Partner(Enemy):
    """The second body. It has no health of its own: hits go to the pair."""

    SPRITE = "other_half_b"
    SIZE = OtherHalf.SIZE
    COLOR = (150, 140, 225)
    MASS = OtherHalf.MASS
    DROPS_HEARTS = False
    LIKES_HELP = False

    def __init__(self, space, position, boss: OtherHalf):
        super().__init__(space, position)
        self.boss = boss

    @property
    def harmless(self) -> bool:
        return self.boss.harmless

    @property
    def targetable(self) -> bool:
        return self.boss.targetable

    def update(self, dt: float, world: World) -> None:
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.boss.charm_timer > 0:
            self.body.velocity = (0, self.body.velocity.y)

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        self.flash_timer = 0.08
        self.boss.take_hit(damage, knockback)

    def charm(self, seconds: float) -> None:
        self.boss.charm(seconds)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        screen = camera.apply(self.rect)
        color = (255, 255, 255) if self.flash_timer > 0 else (120, 100, 205) if self.boss.enraged else self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "H")
        surface.blit(pygame.transform.flip(sprite, True, False) if self.direction < 0 else sprite, screen)


class Knot(Enemy):
    """The weak spot: a knot in the middle of the thread, there while it is tight."""

    SPRITE = "thread_knot"
    SIZE = (44, 44)
    COLOR = (255, 225, 130)
    DROPS_HEARTS = False
    LIKES_HELP = False

    def __init__(self, space, position, boss: OtherHalf, strength: int):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.shape.filter = physics.GHOST_FILTER
        self.boss = boss
        self.hp = strength

    @property
    def harmless(self) -> bool:
        return True

    def act(self, dt: float, world: World) -> None:
        self.body.position = tuple(self.boss.middle + (0, 18))
        self.body.velocity = (0, 0)

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage, (0, 0))
        self.stun_timer = 0.0

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        x, y = camera.apply_point(self.position)
        pulse = round(3 * math.sin(self.boss.age * 12))
        pygame.draw.circle(surface, (255, 250, 210), (x, y), 25 + pulse, 3)
        draw_heart(surface, (x, y - 2), 16, (255, 255, 255) if self.flash_timer > 0 else self.COLOR)


class Tether(Effect):
    """A thread around a hero, dragging them toward the pair."""

    of_boss = True
    PULL = 200.0

    def __init__(self, boss: OtherHalf, hero: Hero, world: World):
        super().__init__(4.0)
        self.boss, self.hero = boss, hero
        audio.play("half_tether")
        world.add_effect(particles.FloatingText("Dash or cut it!", hero.rect.midtop, 28, (255, 200, 220), lifetime=1.6))

    @property
    def knot(self) -> pygame.Rect:
        """Close enough to the hero that their own swing reaches it."""
        way = self.boss.position - self.hero.position
        spot = self.hero.position + (way.normalize() * 46 if way.length() else pygame.Vector2())
        rect = pygame.Rect(0, 0, 40, 40)
        rect.center = (round(spot.x), round(spot.y))
        return rect

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        cut = any(self.knot.colliderect(a.rect) for a in (*world.hitboxes, *world.projectiles))
        if cut or self.hero.dashing or self.hero.is_dead or self.hero not in world.heroes or self.boss.snapped:
            self.lifetime = 0.0
            audio.play("half_snap")
            return
        self.hero.wind = self.PULL if self.boss.position.x > self.hero.position.x else -self.PULL

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        pygame.draw.line(surface, THREAD, camera.apply_point(self.hero.position), camera.apply_point(self.boss.position), 3)
        draw_heart(surface, camera.apply_point(self.knot.center), 8, (255, 225, 130))
