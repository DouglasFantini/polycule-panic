"""Miscommunication, the boss of the Crossed Wires.

Everyone said what they meant. Nobody heard it. Miscommunication is a
tangle of phone cords and half-read texts, and the only way past it is
to actually answer.

Like Jealousy (boss.py) and Scheduling (scheduling.py) it is a STATE
MACHINE. Press F1 in game to see which state it is in.

    dormant -> intro -> idle -> (mixed_signals | talk | wall_of_text) -> idle

    mixed_signals: it buzzes, then sends a wave of static along the floor
                   both ways. Jump over it! A hero it touches gets MIXED
                   UP: left and right swap for a few seconds.
    talk:          "We need to talk." Speech bubbles float toward you
                   ("Fine.", "K.", "Nothing's wrong."). Touching one
                   hurts, but HIT one and you answer it: your reply flies
                   back as a heart and hurts the boss. Talking it out is
                   the best weapon in this fight.
    wall_of_text:  "typing..." while a faint outline shows where the wall
                   will be, then a wall of letters sweeps across the arena.
                   A LOW wall: jump over it. A HIGH wall: stay on the floor
                   and let it pass over your head.

At half health it starts SHOUTING once: two gossips join in, it gets
faster, talks more, and types two walls in a row (one low, one high).

The scrambled controls are handled by the World (World.mix_up), because
the World is the one that hands each hero its buttons.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame
import pymunk

from polycule_panic import art, audio
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import Boss
from polycule_panic.entities.enemy import Enemy, Gossip, _no_gravity, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

MIX_UP_TIME = 3.5        # seconds left and right stay swapped after static hits you
LETTER = 24              # size of one letter block in a wall of text
LOW_WALL_HEIGHT = 2      # letters tall: jump over it
HIGH_WALL_GAP = 76       # pixels of free space under a high wall (heroes are 44-46 tall)
HIGH_WALL_HEIGHT = 7     # letters tall

BUBBLE_LINES = (
    "Fine.", "K.", "Whatever.", "We need to talk.", "Nothing's wrong.",
    "Did you get my text?", "I'm not mad.", "You know what you did.",
)
WALL_WORDS = "WHATEVERFINEOKAYSURENOTHINGIMNOTMAD"


class Miscommunication(Boss):
    NAME = "Miscommunication"
    SUBTITLE = "said one thing, meant another"
    MUSIC = "boss_miscommunication"
    SPRITE = "miscommunication"
    SIZE = (96, 108)
    COLOR = (230, 140, 90)
    MAX_HP = 55
    BAR_COLOR = (240, 150, 100)
    BANNER_COLOR = (255, 180, 130)
    LAST_WORDS = "I missed you. That's all I meant."
    DEFEAT_LINES = (
        "Miscommunication only needed someone to say it out loud.",
        "The cords untangle. Four phones light up with the same message: <3",
    )

    WINDUPS = {"mixed_signals": 0.6, "talk": 0.5, "wall_of_text": 0.9}
    SHOUTS = {
        "mixed_signals_windup": "Bzzzt...",
        "talk_windup": "We need to talk.",
        "talking": "We need to talk.",
        "wall_of_text_windup": "typing...",
        "shouting": "I'M NOT SHOUTING!",
    }
    STATIC_SPEED = 340.0
    WALL_SPEED = 300.0
    REPLY_DAMAGE = 3       # what one answered bubble does to the boss

    def __init__(self, space, position):
        super().__init__(space, position)
        self.attack_cycle = ["mixed_signals", "talk", "wall_of_text"]
        self.next_attack = 0
        self.last_attack = ""
        self.bubbles_left = 0
        self.walls_left: list[str] = []   # "low" / "high", next one first
        self.next_wall_high = False
        self.answered: list[tuple[int, int]] = []  # where bubbles were answered
        self.age = 0.0

    @property
    def speed_up(self) -> float:
        return 1.3 if self.enraged else 1.0

    # --- The state machine --------------------------------------------------
    def act(self, dt: float, world: World) -> None:
        self.timer -= dt
        self.age += dt
        hero_x = world.nearest_hero(self.position).position.x
        self.body.velocity = (0, self.body.velocity.y)  # it never walks
        self._send_replies(world)

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.6)

        elif self.state == "idle":
            self.direction = 1 if hero_x > self.position.x else -1
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._start_shouting(world)
            elif self.timer <= 0:
                self._start_attack()

        elif self.state == "shouting":
            world.camera.shake(4)
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "mixed_signals_windup":
            if self.timer <= 0:
                self._send_static(world)
                audio.play("comm_static")
                self._enter("idle", 1.0 / self.speed_up)

        elif self.state == "talk_windup":
            if self.timer <= 0:
                self.bubbles_left = 4 if self.enraged else 3
                self._enter("talking", 0.0)

        elif self.state == "talking":
            if self.timer <= 0:
                self._say_something(world)
                audio.play("comm_bubble")
                self.bubbles_left -= 1
                if self.bubbles_left > 0:
                    self._enter("talking", 0.4)
                else:
                    self._enter("idle", 1.4 / self.speed_up)

        elif self.state == "wall_of_text_windup":
            if self.timer <= 0:
                self._enter("typing_wall", 0.0)

        elif self.state == "typing_wall":
            if self.timer <= 0:
                kind = self.walls_left.pop(0)
                self._send_wall(world, kind)
                audio.play("comm_wall")
                if self.walls_left:
                    # A short gap, with the next wall's outline showing.
                    self._enter("typing_wall", 0.8)
                else:
                    self._enter("idle", 1.0 / self.speed_up)

    def _start_attack(self) -> None:
        if self.enraged:
            options = [a for a in self.attack_cycle if a != self.last_attack]
            attack = random.choice(options)
        else:
            attack = self.attack_cycle[self.next_attack % len(self.attack_cycle)]
            self.next_attack += 1
        self.last_attack = attack
        if attack == "wall_of_text":
            self._plan_walls()
        self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

    def _start_shouting(self, world: World) -> None:
        self.enraged = True
        self._enter("shouting", 1.2)
        audio.play("boss_enrage")
        left, right = world.arena_bounds()
        for x in (left + 80, right - 80):
            world.spawn_enemy(Gossip(world.space, (x, self.position.y - 160)))

    # --- mixed_signals ------------------------------------------------------
    def _send_static(self, world: World) -> None:
        world.camera.shake(6)
        r = self.rect
        for direction in (-1, 1):
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + direction * 44, r.bottom - 12),
                    vel=pygame.Vector2(direction * self.STATIC_SPEED * self.speed_up, 0),
                    damage=1,
                    size=(30, 22),
                    color=(120, 230, 240),
                    lifetime=3.0,
                    style="static",
                    mix_up=MIX_UP_TIME,
                )
            )

    # --- talk ---------------------------------------------------------------
    def _say_something(self, world: World) -> None:
        """A bubble pops out beside the boss's head, on the side it faces."""
        r = self.rect
        x = r.centerx + self.direction * random.randint(70, 130)
        y = r.top + random.randint(-40, 30)
        bubble = SpeechBubble(world.space, (x, y), self, random.choice(BUBBLE_LINES))
        world.spawn_enemy(bubble)

    def _send_replies(self, world: World) -> None:
        """Every bubble a hero answered becomes a heart flying back at us."""
        for start in self.answered:
            world.add_effect(Reply(pygame.Vector2(start), self))
        self.answered.clear()

    # --- wall_of_text -------------------------------------------------------
    def _plan_walls(self) -> None:
        """Low and high walls take turns. Shouting, it types both at once."""
        if self.enraged:
            self.walls_left = ["low", "high"] if not self.next_wall_high else ["high", "low"]
        else:
            self.walls_left = ["high" if self.next_wall_high else "low"]
            self.next_wall_high = not self.next_wall_high

    def wall_rects(self, kind: str) -> list[pygame.Rect]:
        """Where each letter of a wall starts: in front of the boss, on the floor."""
        floor = self.rect.bottom - 2  # a hair above it, or the floor would eat the letter
        x = self.rect.centerx + self.direction * (self.SIZE[0] // 2 + LETTER)
        if kind == "low":
            bottoms = [floor - i * LETTER for i in range(LOW_WALL_HEIGHT)]
        else:
            bottoms = [floor - HIGH_WALL_GAP - i * LETTER for i in range(HIGH_WALL_HEIGHT)]
        rects = []
        for bottom in bottoms:
            rect = pygame.Rect(0, 0, LETTER, LETTER)
            rect.midbottom = (round(x), bottom)
            rects.append(rect)
        return rects

    def _send_wall(self, world: World, kind: str) -> None:
        start = random.randrange(len(WALL_WORDS))
        for i, rect in enumerate(self.wall_rects(kind)):
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(rect.center),
                    vel=pygame.Vector2(self.direction * self.WALL_SPEED * self.speed_up, 0),
                    damage=1,
                    size=(LETTER, LETTER),
                    color=(255, 200, 150),
                    lifetime=5.0,
                    style="letter",
                    label=WALL_WORDS[(start + i) % len(WALL_WORDS)],
                )
            )

    # --- Drawing ------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.walls_left and self.state in ("wall_of_text_windup", "typing_wall"):
            self._draw_wall_outline(surface, camera, self.walls_left[0])

        winding_up = self.state.endswith("_windup") or self.state == "shouting"
        if self.flash_timer > 0:
            color = (255, 255, 255)
        elif winding_up and int(self.timer * 20) % 2 == 0:
            color = (255, 220, 170)  # telegraph: flicker before attacking
        elif self.enraged:
            color = (215, 90, 70)
        else:
            color = self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "M")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen = camera.apply(self.rect)
        surface.blit(sprite, screen)
        if not art.has_sprite(self.SPRITE):
            self._draw_phone_cord(surface, screen)

        shout = self.SHOUTS.get(self.state)
        if shout == "typing...":
            shout = "typing" + "." * (int(self.age * 4) % 4)
        if shout:
            _draw_centered(surface, art.text(shout, 26, (255, 230, 200)), screen.centerx, screen.top - 22)
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 16), 11)

    def _draw_wall_outline(self, surface: pygame.Surface, camera: Camera, kind: str) -> None:
        """The telegraph: a faint dashed box where the next wall will be."""
        rects = self.wall_rects(kind)
        box = camera.apply(rects[0].unionall(rects[1:]))
        blink = int(self.age * 10) % 2 == 0
        color = (255, 200, 150) if blink else (150, 110, 90)
        for y in range(box.top, box.bottom, 8):
            pygame.draw.line(surface, color, (box.left, y), (box.left, min(y + 4, box.bottom)), 2)
            pygame.draw.line(surface, color, (box.right, y), (box.right, min(y + 4, box.bottom)), 2)
        pygame.draw.line(surface, color, box.topleft, box.topright, 2)
        pygame.draw.line(surface, color, box.bottomleft, box.bottomright, 2)

    def _draw_phone_cord(self, surface: pygame.Surface, screen: pygame.Rect) -> None:
        """Placeholder detail: a curly cord that wiggles faster when it shouts."""
        speed = 14 if self.enraged else 6
        points = []
        for i in range(24):
            t = i / 23
            x = screen.left + 12 + t * (screen.width - 24)
            y = screen.top + 40 + 8 * math.sin(t * 18 + self.age * speed)
            points.append((x, y))
        pygame.draw.lines(surface, (60, 40, 50), False, points, 3)


class SpeechBubble(Enemy):
    """Something the boss said. It drifts toward you and stings on contact.

    One hit of any kind answers it: it pops, and the boss gets a Reply.
    If nobody answers it, it gives up after a while and fades away.
    """

    SPRITE = "speech_bubble"
    SIZE = (64, 34)
    COLOR = (245, 240, 230)
    MAX_HP = 1
    SPEED = 75.0
    LIFETIME = 7.0
    KNOCKBACK_TAKEN = 0.0
    DROPS_HEARTS = False
    LIKES_HELP = False

    def __init__(self, space: pymunk.Space, position, boss: Miscommunication, line: str):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        # Words go through walls: this shape bumps into nothing at all.
        self.shape.filter = pymunk.ShapeFilter(categories=0, mask=0)
        self.boss = boss
        self.line = line
        self.age = 0.0
        self.speed = self.SPEED * random.uniform(0.75, 1.25)  # so they don't bunch up
        self.answered = False

    def act(self, dt: float, world: World) -> None:
        self.age += dt
        if self.age >= self.LIFETIME:
            self.hp = 0  # left unanswered: the world tidies it away
            return
        to_hero = world.nearest_hero(self.position).position - self.position
        if to_hero.length() > 4:
            to_hero.scale_to_length(self.speed)
        wobble = 30 * math.sin(self.age * 3)
        self.body.velocity = (to_hero.x, to_hero.y + wobble)
        self.direction = 1 if to_hero.x > 0 else -1

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage, knockback)
        if self.is_dead and not self.answered:
            self.answered = True
            self.boss.answered.append(self.rect.center)
            audio.play("comm_answer")

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if art.has_sprite(self.SPRITE):
            super().draw(surface, camera)
        else:
            screen = camera.apply(self.rect)
            fill = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
            pygame.draw.rect(surface, fill, screen, border_radius=12)
            pygame.draw.rect(surface, (60, 40, 50), screen, 2, border_radius=12)
            tail_x = screen.centerx - 10 * self.direction
            tail = [(tail_x - 6, screen.bottom - 2), (tail_x + 6, screen.bottom - 2), (tail_x - 4 * self.direction, screen.bottom + 10)]
            pygame.draw.polygon(surface, fill, tail)
            _draw_centered(surface, art.text("...", 26, (60, 40, 50)), screen.centerx, screen.centery - 4)
        # The words float above it, so long lines don't need a huge bubble.
        screen = camera.apply(self.rect)
        _draw_centered(surface, art.text(self.line, 20, (255, 230, 200)), screen.centerx, screen.top - 12)
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 28)), 7)


class Reply(Effect):
    """An answered bubble, flying back to the boss as a heart. It hits on arrival."""

    SPEED = 650.0

    def __init__(self, start: pygame.Vector2, boss: Miscommunication):
        super().__init__(lifetime=3.0)
        self.pos = pygame.Vector2(start)
        self.boss = boss

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if self.boss.is_dead:
            self.lifetime = 0
            return
        to_boss = pygame.Vector2(self.boss.rect.center) - self.pos
        step = self.SPEED * dt
        if to_boss.length() <= step + 10:
            self.lifetime = 0
            world.hurt_enemy(self.boss, self.boss.REPLY_DAMAGE, (0, 0))
            return
        self.pos += to_boss.normalize() * step

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        draw_heart(surface, camera.apply_point(self.pos), 10)


def _draw_centered(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))
