"""Scheduling, the boss of the Clockwork Calendar.

Four people, four calendars, one Tuesday evening. Scheduling isn't evil:
it just keeps trying to fit everyone into the same hour.

Like Jealousy (boss.py) it is a STATE MACHINE. Press F1 in game to see
which state it is in.

    dormant -> intro -> idle -> (double_book | tick_tock | reschedule) -> idle

    double_book:  "Double-booked!" Calendar blocks rain from the ceiling
                  on every lane but one free slot. The floor shows BUSY
                  and FREE first, so you know where to stand. Standing
                  under a platform also works: the blocks break on it.
    tick_tock:    a ring of twelve hour-orbs flies out, with a gap of two
                  "free hours" you can slip through (or jump over).
    reschedule:   "Can we move this?" It fades out, reappears on the far
                  side of the arena, and lands with an alarm shockwave.

At half health it gets OVERBOOKED once: it calls two alarm clocks, speeds
up, leaves a smaller free slot, and fires two rings instead of one.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, settings
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import Boss
from polycule_panic.entities.enemy import Alarm, draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LANE_WIDTH = 2 * settings.TILE_SIZE   # double_book splits the arena into lanes


class Scheduling(Boss):
    NAME = "Scheduling"
    SUBTITLE = "four calendars, one Tuesday"
    MUSIC = "boss_scheduling"
    SPRITE = "scheduling"
    SIZE = (96, 104)
    COLOR = (120, 140, 210)
    MAX_HP = 50
    BAR_COLOR = (120, 150, 230)
    BANNER_COLOR = (150, 180, 255)
    LAST_WORDS = "I just wanted a little of your time."
    DEFEAT_LINES = (
        "Scheduling only wanted everyone to have enough time together.",
        "It pencils in a date night for all four of you, then takes a nap.",
    )

    WINDUPS = {"double_book": 0.55, "tick_tock": 0.6, "reschedule": 0.35}
    SHOUTS = {
        "double_book_windup": "Double-booked!",
        "booking": "Double-booked!",
        "tick_tock_windup": "Tick... tock...",
        "reschedule_windup": "Can we move this?",
        "vanish": "Can we move this?",
        "overbooked": "OVERBOOKED!",
    }
    BOOKING_WARNING = 0.9      # seconds the BUSY/FREE floor shows before blocks drop
    BLOCK_SPEED = 480.0
    RING_SPEED = 240.0
    VANISH_TIME = 0.55
    APPEAR_TIME = 0.45
    SHOCKWAVE_SPEED = 360.0

    def __init__(self, space, position):
        super().__init__(space, position)
        self.attack_cycle = ["double_book", "tick_tock", "reschedule"]
        self.next_attack = 0
        self.last_attack = ""
        self.lanes: list[tuple[pygame.Rect, bool]] = []   # (floor strip, busy?)
        self.rings_left = 0
        self.age = 0.0

    @property
    def harmless(self) -> bool:
        # While it fades in and out you can walk through it.
        return self.state in ("vanish", "appear") or super().harmless

    @property
    def speed_up(self) -> float:
        return 1.3 if self.enraged else 1.0

    # --- The state machine --------------------------------------------------
    def act(self, dt: float, world: World) -> None:
        self.timer -= dt
        self.age += dt
        hero_x = world.nearest_hero(self.position).position.x
        self.body.velocity = (0, self.body.velocity.y)  # it never walks

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.6)

        elif self.state == "idle":
            self.direction = 1 if hero_x > self.position.x else -1
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._overbook(world)
            elif self.timer <= 0:
                self._start_attack()

        elif self.state == "overbooked":
            world.camera.shake(4)
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "double_book_windup":
            if self.timer <= 0:
                self._plan_bookings(world)
                audio.play("sched_double_book")
                self._enter("booking", self.BOOKING_WARNING / self.speed_up)

        elif self.state == "booking":
            if self.timer <= 0:
                self._drop_blocks(world)
                audio.play("sched_blocks")
                self.lanes = []
                self._enter("idle", 1.2 / self.speed_up)

        elif self.state == "tick_tock_windup":
            if self.timer <= 0:
                self.rings_left = 2 if self.enraged else 1
                self._enter("ringing", 0.0)

        elif self.state == "ringing":
            if self.timer <= 0:
                # Each ring is turned by half an hour, so the second
                # ring's gap is somewhere new.
                self._fire_ring(world, turn=15 * self.rings_left)
                audio.play("sched_ring")
                self.rings_left -= 1
                if self.rings_left > 0:
                    self._enter("ringing", 0.45)
                else:
                    self._enter("idle", 0.9 / self.speed_up)

        elif self.state == "reschedule_windup":
            if self.timer <= 0:
                self._enter("vanish", self.VANISH_TIME)
                audio.play("sched_vanish")

        elif self.state == "vanish":
            if self.timer <= 0:
                self._teleport_away_from(hero_x, world)
                self._enter("appear", self.APPEAR_TIME)

        elif self.state == "appear":
            if self.timer <= 0:
                self._alarm_shockwave(world)
                audio.play("sched_alarm")
                self._enter("idle", 0.8 / self.speed_up)

    def _start_attack(self) -> None:
        if self.enraged:
            options = [a for a in self.attack_cycle if a != self.last_attack]
            attack = random.choice(options)
        else:
            attack = self.attack_cycle[self.next_attack % len(self.attack_cycle)]
            self.next_attack += 1
        self.last_attack = attack
        self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

    def _overbook(self, world: World) -> None:
        self.enraged = True
        self._enter("overbooked", 1.2)
        audio.play("boss_enrage")
        left, right = world.arena_bounds()
        for x in (left + 80, right - 80):
            world.spawn_enemy(Alarm(world.space, (x, self.position.y)))

    # --- double_book ----------------------------------------------------------
    def _plan_bookings(self, world: World) -> None:
        """Split the arena floor into lanes and mark all but a few as BUSY.

        The free slot is picked near the hero, so it is always reachable
        in time. Fair first, mean second.
        """
        left, right = world.arena_bounds()
        count = int((right - left) // LANE_WIDTH)
        free_width = 2 if self.enraged else 3
        hero_lane = int((world.nearest_hero(self.position).position.x - left) // LANE_WIDTH)
        first_free = hero_lane + random.randint(-3, 3) - free_width // 2
        first_free = max(0, min(count - free_width, first_free))
        floor_y = self.rect.bottom
        self.lanes = []
        for i in range(count):
            strip = pygame.Rect(left + i * LANE_WIDTH, floor_y - 8, LANE_WIDTH, 8)
            busy = not first_free <= i < first_free + free_width
            self.lanes.append((strip, busy))

    def _drop_blocks(self, world: World) -> None:
        for strip, busy in self.lanes:
            if busy:
                world.add_enemy_projectile(
                    Projectile(
                        pos=pygame.Vector2(strip.centerx, -30),
                        vel=pygame.Vector2(0, self.BLOCK_SPEED * self.speed_up),
                        damage=1,
                        size=(LANE_WIDTH - 10, 40),
                        color=(205, 95, 105),
                        lifetime=3.0,
                        style="block",
                    )
                )
        world.camera.shake(5)

    # --- tick_tock ------------------------------------------------------------
    def _fire_ring(self, world: World, turn: float) -> None:
        """Twelve hours on a clock face, minus two free ones."""
        free = random.randrange(12)
        center = pygame.Vector2(self.rect.center)
        for hour in range(12):
            if hour in (free, (free + 1) % 12):
                continue
            direction = pygame.Vector2(0, -1).rotate(hour * 30 + turn)
            world.add_enemy_projectile(
                Projectile(
                    pos=center + direction * 50,
                    vel=direction * self.RING_SPEED,
                    damage=1,
                    deflectable=True,
                    size=(16, 16),
                    color=(170, 190, 255),
                    lifetime=4.0,
                )
            )

    # --- reschedule -----------------------------------------------------------
    def _teleport_away_from(self, hero_x: float, world: World) -> None:
        left, right = world.arena_bounds()
        middle = (left + right) / 2
        x = left + 120 if hero_x > middle else right - 120
        # Assigning a position "teleports" a pymunk body. A few pixels up
        # so it never appears inside the floor.
        self.body.position = (x, self.body.position.y - 4)
        self.body.velocity = (0, 0)
        self.direction = 1 if hero_x > x else -1

    def _alarm_shockwave(self, world: World) -> None:
        world.camera.shake(8)
        r = self.rect
        for direction in (-1, 1):
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + direction * 44, r.bottom - 12),
                    vel=pygame.Vector2(direction * self.SHOCKWAVE_SPEED * self.speed_up, 0),
                    damage=1,
                    size=(26, 22),
                    color=(240, 205, 110),
                    lifetime=3.0,
                )
            )

    # --- Drawing ----------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        for strip, busy in self.lanes:
            _draw_lane(surface, camera.apply(strip), busy, self.timer)

        winding_up = self.state.endswith("_windup") or self.state == "overbooked"
        if self.flash_timer > 0:
            color = (255, 255, 255)
        elif winding_up and int(self.timer * 20) % 2 == 0:
            color = (200, 215, 255)  # telegraph: flicker before attacking
        elif self.enraged:
            color = (90, 100, 190)
        else:
            color = self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "S").copy()
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        fade = {"vanish": self.timer / self.VANISH_TIME, "appear": 1 - self.timer / self.APPEAR_TIME}
        if self.state in fade:
            sprite.set_alpha(round(255 * max(0.1, min(1.0, fade[self.state]))))
        screen = camera.apply(self.rect)
        surface.blit(sprite, screen)
        if not art.has_sprite(self.SPRITE) and self.state not in fade:
            self._draw_clock_hands(surface, screen)

        shout = self.SHOUTS.get(self.state)
        if shout:
            _draw_centered(surface, art.text(shout, 26, (255, 240, 170)), screen.centerx, screen.top - 22)
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 16), 11)

    def _draw_clock_hands(self, surface: pygame.Surface, screen: pygame.Rect) -> None:
        """Placeholder detail: a clock face whose hands spin (faster when overbooked)."""
        center = pygame.Vector2(screen.centerx, screen.top + 34)
        pygame.draw.circle(surface, (235, 235, 245), center, 22)
        pygame.draw.circle(surface, (40, 40, 60), center, 22, 2)
        spin = self.age * (540 if self.enraged else 240)
        for length, speed, width in ((16, 1.0, 3), (11, 1 / 12, 4)):
            tip = center + pygame.Vector2(0, -length).rotate(spin * speed)
            pygame.draw.line(surface, (40, 40, 60), center, tip, width)


def _draw_lane(surface: pygame.Surface, rect: pygame.Rect, busy: bool, timer: float) -> None:
    """BUSY lanes blink red; the FREE slot glows green. That's the telegraph."""
    if busy:
        color = (230, 80, 90) if int(timer * 12) % 2 == 0 else (120, 50, 60)
        label = "BUSY"
    else:
        color = (120, 230, 140)
        label = "FREE"
    pygame.draw.rect(surface, color, rect)
    _draw_centered(surface, art.text(label, 18, color), rect.centerx, rect.top - 12)


def _draw_centered(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))

