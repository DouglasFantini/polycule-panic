"""The Same Old Argument, the boss of the House with Cracks.

It is always the same fight: the same three attacks, in the same order, every
single time. That is the joke, and it is also how you beat it.

THE RULE: its slam cracks the floor under it. Hitting it knocks out GOLD. Carry
gold to a crack and stand there for a moment: the crack is mended, stronger
than before. When it slams down on a GOLDEN spot it doesn't know what to do,
and every hit counts double.

    dormant -> intro -> idle -> plates -> idle -> door -> idle -> slam -> steam -> ...

    plates:  "You ALWAYS do this!"      a fan of plates (bat them back)
    door:    "FINE!"                    a slammed door slides at you: jump it
    slam:    "And ANOTHER thing!"       it leaps at you and cracks the floor
    steam:   every crack that nobody mended bursts open

The floor is divided into cells, CELL pixels wide. The Floor effect draws them.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio, physics, settings
from polycule_panic.entities import particles
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.pickups import Heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

CELL = 96
GOLD_EVERY = 4            # damage it takes per nugget of gold it loses
MOST_GOLD = 3             # the team can carry this much
MEND_TIME = 0.35          # seconds standing on a crack to mend it
STEAM_HEIGHT = 120
GOLD = (255, 215, 110)
STEPS = ("plates", "door", "slam")


class SameOldArgument(TalkingBoss):
    NAME = "The Same Old Argument"
    SUBTITLE = "here we go again"
    MUSIC = "boss_same_old_argument"
    SPRITE = "same_old_argument"
    SIZE = (100, 106)
    COLOR = (165, 100, 80)
    ANGRY_COLOR = (190, 70, 60)
    LETTER = "A"
    MAX_HP = 66
    BAR_COLOR = (235, 170, 90)
    BANNER_COLOR = (255, 205, 140)
    DEFEAT_LINES = (
        "For once, the argument goes differently.",
        "The house is full of golden seams: stronger where it broke.",
    )
    LAST_WORDS = "I'm sorry. Can we start again?"
    SHOUTS = {
        "plates_windup": "You ALWAYS do this!",
        "door_windup": "FINE!",
        "slam_windup": "And ANOTHER thing!",
        "steam_windup": "...",
        "stunned": "You... fixed it?",
    }
    WINDUPS = {"plates": 0.55, "door": 0.55, "slam": 0.55}
    LEAP_SPEED = 980.0
    DOOR_SPEED = 340.0
    STUN_TIME_ON_GOLD = 3.4
    STEAM_WARNING = 0.8
    STEAM_TIME = 0.7

    def __init__(self, space, position):
        super().__init__(space, position)
        self.floor: Floor | None = None
        self.step = 0
        self.slams_left = 0
        self.air_time = 0.0
        self.bruises = 0          # damage since the last nugget
        self.gold_owed = 0
        self.last_leader: Hero | None = None    # whoever is nearest shows the gold you carry

    @property
    def harmless(self) -> bool:
        return self.state == "stunned" or super().harmless

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if not self.targetable:
            return
        super().take_hit(damage * (2 if self.state == "stunned" else 1), knockback)
        self.bruises += damage
        while self.bruises >= GOLD_EVERY:
            self.bruises -= GOLD_EVERY
            self.gold_owed += 1

    def act(self, dt: float, world: World) -> None:
        if self.state == "dormant":
            return
        if self.floor is None:
            self.floor = Floor(self, world)
            world.add_effect(self.floor)
        while self.gold_owed > 0:
            self.gold_owed -= 1
            if sum(isinstance(p, Nugget) for p in world.pickups) < MOST_GOLD:
                world.pickups.append(Nugget(self.rect.midtop, self.floor))
        self.last_leader = world.nearest_hero(self.position)
        vy = self.body.velocity.y
        if self.state != "leaping":
            self.body.velocity = (0, vy)
            self.direction = 1 if world.nearest_hero(self.position).position.x > self.position.x else -1

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.5)

        elif self.state == "idle":
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self.enraged = True     # the same fight, only louder
                audio.play("boss_enrage")
                world.camera.shake(9)
            if self.timer <= 0:
                attack = STEPS[self.step % len(STEPS)]
                self.step += 1
                self.slams_left = 2 if self.enraged else 1
                self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

        elif self.state == "plates_windup" and self.timer <= 0:
            self._throw_plates(world)
            self._enter("idle", 0.9 / self.speed_up)

        elif self.state == "door_windup" and self.timer <= 0:
            audio.play("argue_door")
            world.camera.shake(5)
            world.add_enemy_projectile(Projectile(
                pos=pygame.Vector2(self.position.x + self.direction * 66, self.rect.bottom - 34),
                vel=pygame.Vector2(self.direction * self.DOOR_SPEED * self.speed_up, 0),
                damage=1, size=(34, 64), color=(150, 90, 60), lifetime=4.0, style="block",
            ))
            self._enter("idle", 1.2 / self.speed_up)

        elif self.state == "slam_windup" and self.timer <= 0:
            self._leap(world)

        elif self.state == "leaping":
            self.air_time += dt
            if self.air_time > 0.15 and physics.is_on_ground(self.body):
                self._land(world)

        elif self.state == "stunned" and self.timer <= 0:
            self._enter("idle", 0.5)

        elif self.state == "steam_windup" and self.timer <= 0:
            self.floor.burst(self.STEAM_TIME)
            self._enter("steaming", self.STEAM_TIME)

        elif self.state == "steaming" and self.timer <= 0:
            self._enter("idle", 0.7 / self.speed_up)

    def _throw_plates(self, world: World) -> None:
        audio.play("argue_plates")
        aim = world.nearest_hero(self.position).position - self.position
        aim = aim.normalize() * 310 if aim.length() else pygame.Vector2(310, 0)
        count = 5 if self.enraged else 3
        for i in range(count):
            world.add_enemy_projectile(Projectile(
                pos=self.position + (self.direction * 40, -28), vel=aim.rotate((i - (count - 1) / 2) * 15), damage=1,
                size=(24, 16), color=(235, 235, 245), lifetime=3.0, deflectable=True,
            ))

    def _leap(self, world: World) -> None:
        left, right = world.arena_bounds()
        target = max(left + 60, min(right - 60, world.nearest_hero(self.position).position.x))
        flight = 2 * self.LEAP_SPEED / settings.GRAVITY
        self.body.velocity = (max(-800.0, min(800.0, (target - self.position.x) / flight)), -self.LEAP_SPEED)
        self.air_time = 0.0
        self._enter("leaping")
        audio.play("boss_leap")

    def _land(self, world: World) -> None:
        self.body.velocity = (0, 0)
        self.slams_left -= 1
        world.camera.shake(11)
        audio.play("boss_land")
        cell = self.floor.cell_at(self.position.x)
        if self.floor.cells.get(cell) == "gold":
            self._enter("stunned", self.STUN_TIME_ON_GOLD)
            audio.play("score_even")
            world.add_effect(particles.FloatingText("It held!", self.above, 40, GOLD))
            return
        self.floor.cells[cell] = "crack"
        if self.slams_left > 0:
            self._enter("slam_windup", 0.35)
        else:
            self._enter("steam_windup", self.STEAM_WARNING / self.speed_up)


class Floor(Effect):
    """The cracks and the golden seams in the arena floor, and the gold you carry."""

    def __init__(self, boss: SameOldArgument, world: World):
        super().__init__(float("inf"))
        self.boss = boss
        self.left, self.right = world.arena_bounds()
        self.y = world.floor_under(boss.rect)
        self.cells: dict[int, str] = {}      # cell number -> "crack" or "gold"
        self.gold = 0                        # nuggets the team is carrying
        self.steam = 0.0                     # seconds of steam left
        self.explained = False               # the first nugget says what it is for
        self.mending: dict[int, float] = {}

    def cell_at(self, x: float) -> int:
        last = int((self.right - self.left - 1) // CELL)
        return max(0, min(last, int((x - self.left) // CELL)))

    def rect_of(self, cell: int) -> pygame.Rect:
        left = self.left + cell * CELL
        return pygame.Rect(round(left), round(self.y), round(min(CELL, self.right - left)), 14)

    def burst(self, seconds: float) -> None:
        if "crack" in self.cells.values():
            self.steam = seconds
            audio.play("argue_steam")

    def update(self, dt: float, world: World) -> None:
        if self.boss.is_dead or world.boss is not self.boss:
            self.cells = {cell: "gold" for cell in self.cells}   # all of it, mended
            self.steam = 0.0
            if world.waves is not None:
                self.lifetime = 0.0      # Endless Panic tidies up for the next wave
            return
        self.steam = max(0.0, self.steam - dt)
        for hero in world.active_heroes:
            cell = self.cell_at(hero.position.x)
            if self.cells.get(cell) != "crack":
                continue
            if self.steam > 0 and hero.rect.bottom > self.y - STEAM_HEIGHT:
                world._hurt_hero(hero, 1, self.rect_of(cell).centerx)
            standing = hero.on_ground and abs(hero.rect.bottom - self.y) < 8
            if standing and self.gold > 0:
                self.mending[cell] = self.mending.get(cell, 0.0) + dt
                if self.mending[cell] >= MEND_TIME:
                    self._mend(cell, world)
        self.mending = {cell: t for cell, t in self.mending.items() if self.cells.get(cell) == "crack"}

    def _mend(self, cell: int, world: World) -> None:
        self.cells[cell] = "gold"
        self.gold -= 1
        audio.play("gold_mend")
        spot = self.rect_of(cell)
        world.add_effect(particles.sparks(spot.midtop, 0, GOLD))
        world.add_effect(particles.FloatingText("Mended", (spot.centerx, spot.top - 50), 30, GOLD))

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        warning = self.boss.state == "steam_windup" and int(self.boss.age * 14) % 2 == 0
        for cell, state in self.cells.items():
            r = camera.apply(self.rect_of(cell))
            points = [(r.left + 8 + i * (r.width - 16) / 8, r.top + (3 if i % 2 else 12)) for i in range(9)]
            if state == "gold":
                pygame.draw.lines(surface, GOLD, False, points, 5)
                pygame.draw.lines(surface, (255, 245, 200), False, points, 1)
                continue
            pygame.draw.lines(surface, (255, 120, 80) if warning else (35, 20, 25), False, points, 6)
            if self.steam > 0:
                for i in range(5):
                    x = r.left + 12 + i * (r.width - 24) / 4
                    height = STEAM_HEIGHT * (0.75 + 0.25 * math.sin(self.boss.age * 22 + i * 2))
                    pygame.draw.line(surface, (240, 225, 220), (x, r.top), (x + 6 * math.sin(self.boss.age * 15 + i), r.top - height), 9)
        for i in range(self.gold):      # what you carry floats over the nearest hero
            if self.boss.last_leader is not None:
                x, y = camera.apply_point(self.boss.last_leader.rect.midtop)
                _nugget(surface, (x + (i - (self.gold - 1) / 2) * 16, y - 26))


class Nugget(Heart):
    """A bit of gold, knocked out of the argument. It hops and lands like a heart."""

    LIFETIME = 10.0

    def __init__(self, position: tuple[float, float], floor: Floor):
        super().__init__(position)
        self.floor = floor

    def touch(self, hero: Hero, world: World) -> bool:
        if self.floor.gold >= MOST_GOLD:
            return False
        self.floor.gold += 1
        if not self.floor.explained:
            self.floor.explained = True
            world.add_effect(particles.FloatingText("Gold! Stand on a crack to mend it", hero.rect.midtop, 28, GOLD, lifetime=2.4))
        audio.play("heart_pickup")
        return True

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.age > self.LIFETIME - 2 and int(self.age * 8) % 2:
            return
        _nugget(surface, camera.apply_point(self.pos))


def _nugget(surface: pygame.Surface, center: tuple[float, float]) -> None:
    x, y = center
    pygame.draw.polygon(surface, GOLD, [(x - 8, y + 2), (x - 3, y - 7), (x + 6, y - 5), (x + 9, y + 3), (x, y + 8)])
    pygame.draw.polygon(surface, (150, 110, 40), [(x - 8, y + 2), (x - 3, y - 7), (x + 6, y - 5), (x + 9, y + 3), (x, y + 8)], 1)
