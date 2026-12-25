"""The Scorekeeper, the boss of the Unfair Fair.

It has counted every date, every dinner and every text message, and it can
prove that this is not fair. It even has a point: somebody was neglected.
Its two arms are the pans of a pair of scales.

THE RULE: every hit adds weight to the pan on the side it came from. Load one
side too much and that side grows ARMOUR. So hit it from the left AND from
the right: once both pans are full and nearly level, the ledger falls open
and every hit counts double.

    dormant -> intro -> idle -> (receipts | pan | audit) -> idle
                          any of these -> open -> idle

    receipts: a fan of unpaid receipts. Bat them back!
    pan:      it lifts the pan on your side, then slams it: shockwaves.
    audit:    coins rain down on the marked spots.

At half health it finds ANOTHER page: faster, and it brings a Tally, plus a
Shiny New Thing for the Tally to be upset about.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio
from polycule_panic.entities import particles
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.habits import Tally
from polycule_panic.entities.narrator import Ink
from polycule_panic.entities.pickups import Shiny

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LEFT, RIGHT = 0, 1
FULL = 6               # weight (damage) each pan needs before the ledger can open
TOO_MUCH = 6           # this much heavier than the other side = armour
LEVEL_ENOUGH = 4       # the pans may differ by this much and still count as level
GOLD = (240, 205, 110)


class Scorekeeper(TalkingBoss):
    NAME = "The Scorekeeper"
    SUBTITLE = "not that anyone's counting"
    MUSIC = "boss_scorekeeper"
    SPRITE = "scorekeeper"
    SIZE = (92, 112)
    COLOR = (95, 135, 120)
    ANGRY_COLOR = (130, 95, 110)
    LETTER = "S"
    MAX_HP = 62
    BAR_COLOR = (230, 200, 110)
    BANNER_COLOR = (250, 225, 150)
    DEFEAT_LINES = (
        "Fair was never the same as equal.",
        "It closes the ledger, and leaves it on the counter.",
    )
    LAST_WORDS = "I didn't want it equal. I wanted a Tuesday."
    SHOUTS = {
        "receipts_windup": "I kept the receipts!",
        "pan_windup": "That's one for YOU.",
        "audit_windup": "Let's go over the numbers.",
        "open": "Oh. It... adds up?",
        "new_page": "There's ANOTHER PAGE!",
    }
    WINDUPS = {"receipts": 0.5, "pan": 0.75, "audit": 0.6}
    LOOM_SPEED = 48.0
    WAVE_SPEED = 340.0
    OPEN_TIME = 4.2

    def __init__(self, space, position):
        super().__init__(space, position)
        self.load = [0, 0]           # damage taken from the left, from the right
        self.next_attack = 0
        self.slam_side = RIGHT
        self.tilt = 0.0              # what the drawing shows, catching up with the load

    @property
    def harmless(self) -> bool:
        return self.state == "open" or super().harmless

    def armoured(self, side: int) -> bool:
        return self.state != "open" and self.load[side] - self.load[1 - side] >= TOO_MUCH

    def _side_of(self, knockback: tuple[float, float]) -> int:
        """A blow pushing right came from the left. No direction? The lighter pan."""
        if knockback[0]:
            return LEFT if knockback[0] > 0 else RIGHT
        return LEFT if self.load[LEFT] <= self.load[RIGHT] else RIGHT

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        return self.armoured(self._side_of(knockback))

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        if not self.targetable:
            return
        is_open = self.state == "open"
        super().take_hit(damage * (2 if is_open else 1), knockback)
        if not is_open:
            self.load[self._side_of(knockback)] += damage

    def act(self, dt: float, world: World) -> None:
        vy = self.body.velocity.y
        self.body.velocity = (0, vy)
        hero_x = world.nearest_hero(self.position).position.x
        self.direction = 1 if hero_x > self.position.x else -1
        self.tilt += (max(-1.0, min(1.0, (self.load[RIGHT] - self.load[LEFT]) / TOO_MUCH)) - self.tilt) * min(1.0, 8 * dt)
        fighting = self.state not in ("dormant", "intro", "open", "new_page")
        if fighting and min(self.load) >= FULL and abs(self.load[0] - self.load[1]) <= LEVEL_ENOUGH:
            self._open_ledger(world)
            return

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.6)

        elif self.state == "idle":
            left, right = world.arena_bounds()
            ahead = self.position.x + self.direction * 60
            if abs(hero_x - self.position.x) > 130 and left + 130 < ahead < right - 130:
                self.body.velocity = (self.direction * self.LOOM_SPEED * self.speed_up, vy)
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._new_page(world)
            elif self.timer <= 0:
                attack = ("receipts", "pan", "audit")[self.next_attack % 3]
                self.next_attack += 1
                self.slam_side = RIGHT if self.direction > 0 else LEFT
                self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

        elif self.state == "new_page":
            world.camera.shake(4)
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "receipts_windup" and self.timer <= 0:
            self._throw_receipts(world)
            self._enter("idle", 1.1 / self.speed_up)

        elif self.state == "pan_windup" and self.timer <= 0:
            self._slam_pan(world)
            self._enter("idle", 1.0 / self.speed_up)

        elif self.state == "audit_windup" and self.timer <= 0:
            self._rain_coins(world)
            self._enter("idle", 1.7 / self.speed_up)

        elif self.state == "open" and self.timer <= 0:
            self._enter("idle", 0.6)

    def _open_ledger(self, world: World) -> None:
        self.load = [0, 0]
        self._enter("open", self.OPEN_TIME)
        audio.play("score_even")
        world.add_effect(particles.FloatingText("Even!", self.above, 42, (255, 230, 150)))

    def _new_page(self, world: World) -> None:
        self.enraged = True
        self._enter("new_page", 1.2)
        audio.play("boss_enrage")
        left, right = world.arena_bounds()
        far = left + 80 if self.position.x > (left + right) / 2 else right - 80
        world.spawn_enemy(Tally(world.space, (far, self.position.y)))
        world.pickups.append(Shiny((left + right - far, self.rect.bottom - 90), comes_back=False))

    def shout(self) -> str:
        if self.state == "idle" and (self.armoured(LEFT) or self.armoured(RIGHT)):
            return "THAT side is paid in full!"
        return super().shout()

    # --- Attacks ------------------------------------------------------------------------
    def _throw_receipts(self, world: World) -> None:
        audio.play("score_coin")
        aim = world.nearest_hero(self.position).position - self.position
        aim = aim.normalize() * 290 if aim.length() else pygame.Vector2(290, 0)
        count = 5 if self.enraged else 3
        for i in range(count):
            world.add_enemy_projectile(Projectile(
                pos=self.position + (self.direction * 40, -24), vel=aim.rotate((i - (count - 1) / 2) * 15), damage=1,
                size=(20, 24), color=(245, 240, 225), lifetime=3.0, style="letter", label="$", deflectable=True,
            ))

    def pan_spot(self, side: int) -> pygame.Vector2:
        """Where a pan hangs: lower when it is heavier, up high before a slam."""
        way = 1 if side == RIGHT else -1
        y = self.rect.centery + way * self.tilt * 26
        if self.state == "pan_windup" and side == self.slam_side:
            y -= 60
        return pygame.Vector2(self.position.x + way * 84, y)

    def _slam_pan(self, world: World) -> None:
        audio.play("score_pan")
        world.camera.shake(9)
        x = self.pan_spot(self.slam_side).x
        for way in (-1, 1):
            world.add_enemy_projectile(Projectile(
                pos=pygame.Vector2(x + way * 26, self.rect.bottom - 13), vel=pygame.Vector2(way * self.WAVE_SPEED * self.speed_up, 0),
                damage=1, size=(30, 24), color=GOLD, lifetime=3.0, style="wave",
            ))

    def _rain_coins(self, world: World) -> None:
        left, right = world.arena_bounds()
        x = world.nearest_hero(self.position).position.x
        spots = [x, x - 110, x + 110, x - 220, x + 220] if self.enraged else [x, x - 130, x + 130]
        for i, spot in enumerate(spots):
            if left + 16 < spot < right - 16:
                world.add_effect(Ink(spot, self.rect.bottom, 0.6 + 0.12 * i, GOLD, (30, 30), "score_coin"))

    # --- Drawing --------------------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        hub = pygame.Vector2(camera.apply_point((self.position.x, self.rect.top + 26)))
        for side in (LEFT, RIGHT):
            pan = pygame.Vector2(camera.apply_point(self.pan_spot(side)))
            pygame.draw.line(surface, (120, 100, 70), hub, (pan.x, pan.y - 26), 7)
            for dx in (-20, 20):
                pygame.draw.line(surface, (190, 170, 120), (pan.x, pan.y - 26), (pan.x + dx, pan.y), 2)
            pygame.draw.ellipse(surface, GOLD, (pan.x - 26, pan.y - 6, 52, 15))
            for i in range(min(8, self.load[side])):      # one coin per point of weight
                pygame.draw.circle(surface, (255, 235, 160), (pan.x - 14 + (i % 4) * 9, pan.y - 8 - (i // 4) * 8), 5)
                pygame.draw.circle(surface, (150, 115, 50), (pan.x - 14 + (i % 4) * 9, pan.y - 8 - (i // 4) * 8), 5, 1)
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        for side, x in ((LEFT, screen.left - 9), (RIGHT, screen.right + 1)):
            if self.armoured(side):
                plate = pygame.Rect(x, screen.top + 6, 9, screen.height - 10)
                pygame.draw.rect(surface, (205, 210, 225), plate, border_radius=4)
                pygame.draw.rect(surface, (90, 95, 110), plate, 2, border_radius=4)
        ledger = pygame.Rect(0, 0, 44, 30)
        ledger.center = (screen.centerx, screen.centery + 16)
        if self.state == "open":
            ledger.inflate_ip(26, 8)
        pygame.draw.rect(surface, (245, 238, 215), ledger, border_radius=3)
        pygame.draw.rect(surface, (120, 60, 60), ledger, 3, border_radius=3)
        if self.state == "open":
            mark = art.text("= =", 30, (120, 60, 60))
            surface.blit(mark, mark.get_rect(center=(ledger.centerx, ledger.centery + round(math.sin(self.age * 8)))))
