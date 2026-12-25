"""Endless Panic: one arena, wave after wave, how long can you last?

The World normally spawns the enemies drawn in the level file and waits
for the boss to fall. With a WaveDirector it doesn't: the director decides
what appears and when, and the enemy letters in levels/endless_arena.txt
only mark WHERE things may appear (E on the ground, G in the air, B boss).

    rest -> fighting -> rest -> fighting -> ...

Each wave has a BUDGET that grows, and every kind of enemy has a price.
The director goes shopping at random until the money is gone. Every
BOSS_EVERY waves a boss from the story comes back instead. Beating one
heals the team, brings back anyone who is out, and adds a life.

The expanded mode shops from a longer list and has more bosses to send.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import audio, settings
from polycule_panic.entities.attachment import Bolter, Clinger
from polycule_panic.entities.boss import Boss, Jealousy
from polycule_panic.entities.communication import Miscommunication
from polycule_panic.entities.enemy import Alarm, Enemy, Gossip, Imp
from polycule_panic.entities.gatekeeper import Gatekeeper
from polycule_panic.entities.ghoster import Ghoster
from polycule_panic.entities.habits import Fixer, Should, Stonewaller, Tally, Trigger
from polycule_panic.entities.inner_critic import InnerCritic
from polycule_panic.entities.judgment import OutsideJudgment
from polycule_panic.entities.narrator import Narrator
from polycule_panic.entities.other_half import OtherHalf
from polycule_panic.entities.pickups import Shiny
from polycule_panic.entities.same_old_argument import SameOldArgument
from polycule_panic.entities.scheduling import Scheduling
from polycule_panic.entities.scorekeeper import Scorekeeper
from polycule_panic.entities.superpowers import Effect
from polycule_panic.entities.undertow import Undertow

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World

LEVEL = "endless_arena"
FIRST_REST = 2.0
REST_TIME = 2.6
BOSS_EVERY = 5
BOSSES: tuple[type[Boss], ...] = (Jealousy, Scheduling, Miscommunication, OutsideJudgment)
EXPANDED_BOSSES: tuple[type[Boss], ...] = (     # in story order
    Jealousy, Scheduling, OtherHalf, Narrator, Miscommunication,
    Scorekeeper, Undertow, SameOldArgument, OutsideJudgment, InnerCritic,
)
BOSS_HEALTH = 0.55           # the first boss has this share of its story health...
BOSS_HEALTH_PER_LAP = 0.35   # ...and gains this much each time round all of them
EXPANDED_HEALTH_PER_BOSS = 0.09   # with ten bosses a lap is long, so each boss adds a bit
BUDGET = 3.0
BUDGET_PER_WAVE = 1.4
BUDGET_PER_EXTRA_HERO = 0.45
SHINY_CHANCE = 0.25          # how often a wave brings a Shiny New Thing along


# kind: (price, first wave it may appear in, does it fly?)
SHOP: dict[type[Enemy], tuple[int, int, bool]] = {
    Imp: (1, 1, False),
    Gossip: (2, 2, True),
    Alarm: (2, 3, False),
    Ghoster: (3, 4, True),
    Gatekeeper: (4, 6, False),
}
EXPANDED_SHOP: dict[type[Enemy], tuple[int, int, bool]] = {
    **SHOP,
    Clinger: (2, 2, False),
    Bolter: (2, 3, False),
    Tally: (2, 4, False),
    Trigger: (2, 5, False),
    Should: (3, 6, True),
    Stonewaller: (3, 7, False),
    Fixer: (3, 8, False),
}


class WaveDirector:
    def __init__(self, expanded: bool = False) -> None:
        self.expanded = expanded
        self.prices = EXPANDED_SHOP if expanded else SHOP
        self.bosses = EXPANDED_BOSSES if expanded else BOSSES
        self.wave = 0
        self.state = "rest"
        self.timer = FIRST_REST
        self.queue: list[type[Enemy]] = []   # bought, but still waiting to come in
        self.arriving = 0                    # portals open right now
        self.bosses_beaten = 0

    @property
    def waves_survived(self) -> int:
        return self.wave if self.state == "rest" else self.wave - 1

    @property
    def is_boss_wave(self) -> bool:
        return self.wave > 0 and self.wave % BOSS_EVERY == 0

    def update(self, dt: float, world: World) -> None:
        if self.state == "rest":
            self.timer -= dt
            if self.timer <= 0:
                self._start_wave(world)
            return
        if world.boss is not None:
            if world.boss.is_dead:
                self._boss_beaten(world)
            return
        self._let_some_in(world)
        if not self.queue and not self.arriving and not world.enemies:
            self._rest()

    def _rest(self) -> None:
        self.state, self.timer = "rest", REST_TIME

    # --- Normal waves -------------------------------------------------------
    def _start_wave(self, world: World) -> None:
        self.wave += 1
        self.state = "fighting"
        audio.play("wave_start")
        if self.is_boss_wave:
            self._send_boss(world)
        else:
            self.queue = self.shop(len(world.heroes))
            if self.expanded and self.wave > 2 and random.random() < SHINY_CHANCE and not any(isinstance(p, Shiny) for p in world.pickups):
                world.pickups.append(Shiny(random.choice(world.level.gossip_spawns), comes_back=False))

    def shop(self, players: int) -> list[type[Enemy]]:
        """Spend this wave's budget. Always buys something."""
        money = (BUDGET + BUDGET_PER_WAVE * (self.wave - 1)) * (1 + BUDGET_PER_EXTRA_HERO * (players - 1))
        bought = []
        while True:
            options = [kind for kind, (price, first, _) in self.prices.items() if price <= money and self.wave >= first]
            if not options:
                return bought
            kind = random.choice(options)
            bought.append(kind)
            money -= self.prices[kind][0]

    def _let_some_in(self, world: World) -> None:
        """Keep a crowd on screen, but never an unreadable one."""
        room = 4 + 2 * len(world.active_heroes) - len(world.enemies) - self.arriving
        while self.queue and room > 0:
            kind = self.queue.pop()
            spots = world.level.gossip_spawns if self.prices[kind][2] else world.level.imp_spawns
            # Not right on top of somebody, if there is a choice.
            clear = [s for s in spots if world.nearest_hero(s).position.distance_to(s) > 130]
            self.arriving += 1
            world.add_effect(Portal(self, kind, random.choice(clear or spots)))
            room -= 1

    def skip_wave(self, world: World) -> None:
        """Testing key (F2): on to the next wave."""
        if self.state == "rest":
            self.timer = 0.0
        elif world.boss is not None:
            world.boss.hp = 0
        elif not self.arriving:
            self.queue.clear()
            for enemy in world.enemies:
                enemy.hp = 0

    # --- Boss waves -----------------------------------------------------------
    def _send_boss(self, world: World) -> None:
        number = self.wave // BOSS_EVERY - 1
        kind = self.bosses[number % len(self.bosses)]
        x, y = world.level.boss_spawn
        floor = y + settings.TILE_SIZE / 2
        boss = kind(world.space, (x, floor - kind.SIZE[1] / 2 - 1))
        extra = EXPANDED_HEALTH_PER_BOSS * number if self.expanded else BOSS_HEALTH_PER_LAP * (number // len(self.bosses))
        world.set_boss(boss, BOSS_HEALTH + extra)
        boss.wake_up()
        audio.play_music(boss.MUSIC)

    def _boss_beaten(self, world: World) -> None:
        self.bosses_beaten += 1
        world.dismiss_boss()
        world.lives += 1
        world.revive_out_heroes()
        world.heal_team(99)
        audio.play_music(LEVEL)
        self._rest()


class Portal(Effect):
    """A swirl that shows where an enemy is about to appear, then lets it in."""

    OPEN_TIME = 0.8

    def __init__(self, director: WaveDirector, kind: type[Enemy], pos: tuple[float, float]):
        super().__init__(self.OPEN_TIME)
        self.director = director
        self.kind = kind
        self.pos = pos

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if not self.alive:
            self.director.arriving -= 1
            enemy = self.kind(world.space, self.pos)
            # Everybody in the arena knows where you are.
            enemy.NOTICE_RANGE = 2000
            enemy.hunting = True
            world.spawn_enemy(enemy)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        x, y = camera.apply_point(self.pos)
        progress = 1 - max(0.0, self.lifetime) / self.OPEN_TIME
        pygame.draw.circle(surface, self.kind.COLOR, (x, y), 4 + round(16 * progress), 2)
        for i in range(5):
            arm = pygame.Vector2(30 * (1 - progress) + 6, 0).rotate(i * 72 + progress * 360)
            pygame.draw.circle(surface, self.kind.COLOR, (x + arm.x, y + arm.y), 3)
