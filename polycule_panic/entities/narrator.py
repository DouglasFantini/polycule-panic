"""The Narrator, the boss of Happily Ever After.

A giant storybook that reads out how love is supposed to go. "And nobody
jumped." "And they all stayed on the left." Says who?

THE RULE: while everyone obeys, the book floats high up, safe in its hard
cover. BREAK the rule it is reading and the page tears: the book drops to the
floor, wide open. Then watch out for the angry ink that falls where the rule
breaker stands.

    dormant -> intro -> idle -> reading -> ruling -> (torn | smug) -> idle

At half health it reads two rules at once, and they contradict each other
(what else is new). Break both to tear the page.

A rule is a line of text and a small function that says whether this hero is
breaking it right now, so adding one is adding a line to RULES.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import pygame

from polycule_panic import art, audio, physics
from polycule_panic.entities import particles
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.enemy import _no_gravity
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

HOVER = 210           # how high above the floor it floats
WALKING = 60.0        # faster than this is "moving"
GRACE = 0.35          # rules only count after this long, so you can react


@dataclass(frozen=True)
class Rule:
    text: str
    broken: Callable[[Hero, World], bool]
    seconds: float = 0.1      # you must break it for this long


def _middle(world: World) -> float:
    return sum(world.arena_bounds()) / 2


RULES = {
    "jump": Rule("And nobody ever jumped.", lambda hero, world: not hero.on_ground),
    "left": Rule("And they all stayed on the left.", lambda hero, world: hero.position.x > _middle(world) + 40),
    "right": Rule("And they all stayed on the right.", lambda hero, world: hero.position.x < _middle(world) - 40),
    "still": Rule("And everyone stood perfectly still.", lambda hero, world: abs(hero.body.velocity.x) > WALKING, 0.3),
    "busy": Rule("And no one ever stopped moving.", lambda hero, world: abs(hero.body.velocity.x) < WALKING / 3, 0.6),
    "quiet": Rule("And nobody made a fuss.", lambda hero, world: any(a.owner is hero for a in (*world.hitboxes, *world.projectiles))),
}
CONTRADICTIONS = (("left", "right"), ("still", "busy"), ("jump", "still"), ("busy", "quiet"))


class Narrator(TalkingBoss):
    NAME = "The Narrator"
    SUBTITLE = "that's not how the story goes"
    MUSIC = "boss_narrator"
    SPRITE = "narrator"
    SIZE = (124, 92)
    COLOR = (150, 95, 75)
    ANGRY_COLOR = (165, 65, 65)
    LETTER = "N"
    MAX_HP = 46
    BAR_COLOR = (225, 185, 120)
    BANNER_COLOR = (250, 220, 160)
    DEFEAT_LINES = (
        "The last page was blank all along.",
        "The book slides over to you, with a pen: your turn.",
    )
    LAST_WORDS = "I only know the one story. Tell me yours?"
    SHOUTS = {"intro": "Once upon a time...", "smug": "The end.", "torn": "That's NOT in the book!"}

    READ_TIME = 1.0
    RULE_TIME = 3.8
    TORN_TIME = 4.0
    LETTER_EVERY = 1.1
    LETTER_SPEED = 230.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.shape.filter = physics.GHOST_FILTER
        self.start = pygame.Vector2(position)
        self.rules: list[Rule] = []
        self.broken: dict[int, float] = {}      # which rule -> how long it has been broken
        self.done: set[int] = set()             # rules broken for good
        self.letter_timer = 0.0
        self.last_pick: tuple[str, ...] = ()
        self.sway = 0.0

    @property
    def harmless(self) -> bool:
        return self.state == "torn" or super().harmless

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        return self.state != "torn"

    def act(self, dt: float, world: World) -> None:
        self.body.velocity = (0, 0)
        if self.state == "dormant":
            return
        self._float(dt)

        if self.state == "intro":
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "idle":
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self.enraged = True
                audio.play("boss_enrage")
                world.camera.shake(9)
            if self.timer <= 0:
                self._pick_rules()

        elif self.state == "reading":
            if self.timer <= 0:
                self._enter("ruling", self.RULE_TIME)
                self.letter_timer = 0.5

        elif self.state == "ruling":
            self._watch(dt, world)

        elif self.state == "torn":
            if self.timer <= 0:
                self.rules = []
                self._enter("idle", 0.9)

        elif self.state == "smug":
            if self.timer <= 0:
                self.rules = []
                self._enter("idle", 0.3)

    def _float(self, dt: float) -> None:
        """High up and swaying, except when torn: then down on the floor."""
        x, y = self.body.position
        if self.state == "torn":
            y = min(self.start.y, y + 700 * dt)
        else:
            self.sway += dt
            goal = pygame.Vector2(self.start.x + 190 * math.sin(self.sway * 0.6), self.start.y - HOVER + 8 * math.sin(self.sway * 2.2))
            step = goal - (x, y)
            if step.length() > 260 * dt:
                step.scale_to_length(260 * dt)
            x, y = x + step.x, y + step.y
        self.body.position = (x, y)

    # --- Rules -----------------------------------------------------------------------
    def _pick_rules(self) -> None:
        options = CONTRADICTIONS if self.enraged else [(key,) for key in RULES]
        pick = random.choice([o for o in options if o != self.last_pick])
        self.last_pick = pick
        self.rules = [RULES[key] for key in pick]
        self.broken, self.done = {}, set()
        self._enter("reading", self.READ_TIME)
        audio.play("tale_rule")

    def _watch(self, dt: float, world: World) -> None:
        """Is anybody breaking a rule? And throw a few words at them meanwhile."""
        self.letter_timer -= dt
        if self.letter_timer <= 0:
            self.letter_timer = self.LETTER_EVERY / self.speed_up
            self._throw_letter(world)
        if self.timer > self.RULE_TIME - GRACE:
            return
        for i, rule in enumerate(self.rules):
            if i in self.done:
                continue
            breaker = next((h for h in world.active_heroes if rule.broken(h, world)), None)
            self.broken[i] = self.broken.get(i, 0.0) + dt if breaker else 0.0
            if self.broken[i] >= rule.seconds:
                self.done.add(i)
                audio.play("tale_broken")
                if len(self.done) == len(self.rules):
                    self._tear(breaker, world)
                    return
        if self.timer <= 0:
            self._enter("smug", 1.0)

    def _tear(self, breaker: Hero, world: World) -> None:
        self._enter("torn", self.TORN_TIME)
        world.camera.shake(8)
        world.add_effect(particles.FloatingText("RRRIP!", self.above, 44, (255, 235, 190)))
        left, right = world.arena_bounds()
        drops = 4 if self.enraged else 3
        for i in range(drops):      # the first where the rule breaker stands, then on both sides
            x = breaker.position.x + (0, 95, -95, 190)[i] * breaker.facing
            world.add_effect(Ink(max(left + 20, min(right - 20, x)), self.start.y + self.SIZE[1] / 2, 0.55 + 0.16 * i))

    def _throw_letter(self, world: World) -> None:
        aim = world.nearest_hero(self.position).position - self.position
        world.add_enemy_projectile(Projectile(
            pos=pygame.Vector2(self.position), vel=aim.normalize() * self.LETTER_SPEED * self.speed_up if aim.length() else pygame.Vector2(0, 200),
            damage=1, size=(24, 24), color=(245, 225, 180), lifetime=3.5, style="letter",
            label=random.choice("ONCEUPATIME"), deflectable=True,
        ))

    # --- Drawing ----------------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        pages = screen.inflate(-14, -14)      # an open book: two pale pages
        if not art.has_sprite(self.SPRITE):
            pygame.draw.rect(surface, (245, 232, 205), pages, border_radius=5)
            pygame.draw.line(surface, (150, 120, 95), pages.midtop, pages.midbottom, 3)
            for i in range(5):
                y = pages.top + 14 + i * 13
                for x in (pages.left + 10, pages.centerx + 8):
                    pygame.draw.line(surface, (180, 160, 135), (x, y), (x + pages.width // 2 - 20, y), 2)
            if self.state == "torn":
                zig = [(pages.centerx + (-9 if i % 2 else 9), pages.top + i * pages.height // 6) for i in range(7)]
                pygame.draw.lines(surface, (60, 40, 50), False, zig, 5)
        if self.rules and self.state in ("reading", "ruling", "smug"):
            self._draw_rules(surface)

    def _draw_rules(self, surface: pygame.Surface) -> None:
        """The rule on a page at the top of the screen, crossed out once broken."""
        lines = [art.text(f"“{rule.text}”", 32, (70, 45, 40)) for rule in self.rules]
        box = pygame.Rect(0, 0, max(line.get_width() for line in lines) + 44, 30 * len(lines) + 18)
        box.midtop = (surface.get_width() // 2, 88)
        pygame.draw.rect(surface, (245, 232, 205), box, border_radius=6)
        pygame.draw.rect(surface, (150, 95, 75), box, 3, border_radius=6)
        for i, line in enumerate(lines):
            spot = line.get_rect(center=(box.centerx, box.top + 24 + i * 30))
            surface.blit(line, spot)
            if i in self.done:
                pygame.draw.line(surface, (210, 60, 70), (spot.left - 6, spot.centery), (spot.right + 6, spot.centery), 4)
        if self.state == "ruling":
            left = round((box.width - 12) * max(0.0, self.timer) / self.RULE_TIME)
            pygame.draw.rect(surface, (210, 60, 70), (box.left + 6, box.bottom - 6, left, 3))


class Ink(Effect):
    """A thin line shows where the ink will fall. Then it falls.

    The Scorekeeper drops coins the same way, in another colour.
    """

    of_boss = True

    def __init__(self, x: float, floor: float, wait: float, color=(70, 60, 130), size=(28, 44), sound: str = "tale_ink"):
        super().__init__(wait)
        self.x, self.floor = x, floor
        self.color, self.size, self.sound = color, size, sound

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if not self.alive:
            audio.play(self.sound)
            world.add_enemy_projectile(Projectile(
                pos=pygame.Vector2(self.x, self.floor - 370), vel=pygame.Vector2(0, 680), damage=1,
                size=self.size, color=self.color, lifetime=2.0,
            ))

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        top, bottom = camera.apply_point((self.x, self.floor - 370)), camera.apply_point((self.x, self.floor))
        bright = tuple(min(255, c + 45) for c in self.color)
        pygame.draw.line(surface, bright, top, bottom, 2)
        pygame.draw.ellipse(surface, bright, (bottom[0] - 18, bottom[1] - 6, 36, 8))
