"""Co-op team moves: two or more heroes fire their superpowers together.

How it works, from the player's side:
1. A hero fires a superpower (C / L / Y / RB) while a teammate is nearby.
   Pink lines link them to every teammate whose meter is full, and
   "TEAM UP!" blinks over those teammates.
2. If a teammate fires their own superpower within SYNC_WINDOW seconds,
   while close enough (SYNC_RANGE), they join in.
3. A moment later (GATHER_TIME, so a third and fourth hero can still
   join) the TEAM MOVE goes off: a heart-shaped shockwave from the middle
   of the group, plus a bonus that depends on WHO teamed up. Each of the
   six pairs has its own move, three heroes make a Group Hug, and all
   four make the title move.

The heroes' own superpowers still happen as normal. A team move is a
bonus on top, the reward for coordinating.

How it works, in code:
- Hero.update calls superpower_used(hero, world) after any superpower.
- That opens a TeamUp (an Effect, so the World updates and draws it
  with the other effects) or joins the one already open.
- When the TeamUp closes with two or more members, it looks up the
  TeamMove for that group in TEAM_MOVES and runs it.

Adding or changing a move is editing the TEAM_MOVES table at the bottom.
Placeholder visuals only: rings, lines, hearts and text.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import pygame

from polycule_panic import art, audio, settings
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.entities.superpowers import DelayedBlast, Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.enemy import Enemy
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

SYNC_WINDOW = 1.5     # seconds a teammate has to answer a superpower
SYNC_RANGE = 640      # pixels: teammates further apart than this can't team up
GATHER_TIME = 0.35    # once two have joined, others have this long to pile in
WAVE_DAMAGE = {2: 5, 3: 7, 4: 10}       # shockwave damage by group size
WAVE_RADIUS = {2: 340, 3: 440, 4: 620}  # how far it reaches, in pixels
WAVE_GROW_TIME = 0.45                   # seconds to reach full size
LINK_COLOR = (255, 140, 190)


# --- Starting and joining a team-up ---------------------------------------

def superpower_used(hero: Hero, world: World) -> None:
    """Called by Hero.update right after a hero fires a superpower."""
    if len(world.active_heroes) < 2:
        return  # solo play: nobody to team up with
    for effect in world.effects:
        if isinstance(effect, TeamUp) and effect.open and effect.can_join(hero):
            effect.join(hero, world)
            return
    world.add_effect(TeamUp(hero))


class TeamUp(Effect):
    """An open invitation to team up, and the group that answered it."""

    def __init__(self, first: Hero):
        super().__init__(SYNC_WINDOW)
        self.members: list[Hero] = [first]
        self.open = True  # False once the move has fired (or nobody came)
        # The World draws effects without passing itself in, so update()
        # remembers who could still join, for draw() to link to.
        self.waiting: list[Hero] = []

    def can_join(self, hero: Hero) -> bool:
        if hero in self.members:
            return False
        return any(hero.position.distance_to(m.position) <= SYNC_RANGE for m in self.members)

    def join(self, hero: Hero, world: World) -> None:
        self.members.append(hero)
        audio.play("team_up")
        # Two's company: from now on only a short wait for the rest.
        self.lifetime = min(self.lifetime, GATHER_TIME)
        if len(self.members) >= len(world.active_heroes):
            self.lifetime = 0.0  # everyone's here, go now

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if self.open and self.lifetime <= 0:
            self.open = False
            members = [h for h in self.members if h in world.active_heroes]
            if len(members) >= 2:
                fire_team_move(members, world)
        self.waiting = self.waiting_for(world) if self.open else []

    def waiting_for(self, world: World) -> list[Hero]:
        """Teammates who could still join: meter full and close enough."""
        return [h for h in world.active_heroes if h.special_ready and self.can_join(h)]

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if not self.open:
            return
        blink = int(pygame.time.get_ticks() / 150) % 2 == 0
        for member in self.members:
            centre = camera.apply_point(member.rect.midtop)
            draw_heart(surface, (centre[0], centre[1] - 16), 8, LINK_COLOR)
            for other in self.waiting:
                start = camera.apply_point(member.rect.center)
                end = camera.apply_point(other.rect.center)
                _dashed_line(surface, LINK_COLOR, start, end)
                mid = ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2)
                draw_heart(surface, mid, 6, LINK_COLOR)
        if self.waiting:
            # One "TEAM UP!" over the whole group, and a blinking outline on
            # everyone who can still join.
            group = [h.rect for h in self.members + self.waiting]
            top = group[0].unionall(group[1:])
            x, y = camera.apply_point(top.midtop)
            label = art.text("TEAM UP! Hit Super!", 22, (255, 225, 240))
            surface.blit(label, label.get_rect(midbottom=(x, y - 34)))
            if blink:
                for other in self.waiting:
                    pygame.draw.rect(surface, LINK_COLOR, camera.apply(other.rect).inflate(10, 10), 3, border_radius=8)
        # How long is left to answer: a ring that shrinks around the first hero.
        x, y = camera.apply_point(self.members[0].rect.center)
        radius = max(4, int(46 * self.lifetime / SYNC_WINDOW))
        pygame.draw.circle(surface, LINK_COLOR, (x, y), radius, 2)


# --- Firing the move -------------------------------------------------------

@dataclass(frozen=True)
class TeamMove:
    name: str
    quip: str                                  # one line under the name
    color: tuple[int, int, int]
    bonus: Callable[[list, "World", pygame.Vector2], None]
    on_wave_hit: Callable[["Enemy"], None] | None = None


def move_for(members: list[Hero]) -> TeamMove:
    """Which move a group makes. Pairs depend on who; 3 and 4 don't."""
    if len(members) >= 4:
        return POLYCULE_PANIC
    if len(members) == 3:
        return GROUP_HUG
    return TEAM_MOVES[frozenset(h.hero_def.key for h in members)]


def fire_team_move(members: list[Hero], world: World) -> TeamMove:
    move = move_for(members)
    centre = sum((h.position for h in members), pygame.Vector2()) / len(members)
    size = min(len(members), 4)
    audio.play("team_move")
    world.add_effect(TeamWave(centre, WAVE_RADIUS[size], WAVE_DAMAGE[size], move))
    world.add_effect(TeamMoveBanner(move))
    world.camera.shake(8 + 2 * size)
    move.bonus(members, world, centre)
    return move


class TeamWave(Effect):
    """A ring of hearts that grows out from the group and hurts enemies once."""

    def __init__(self, centre: pygame.Vector2, radius: float, damage: int, move: TeamMove):
        super().__init__(WAVE_GROW_TIME + 0.2)
        self.centre = pygame.Vector2(centre)
        self.max_radius = radius
        self.damage = damage
        self.move = move
        self.already_hit: set[int] = set()

    @property
    def radius(self) -> float:
        grown = 1 - max(0.0, self.lifetime - 0.2) / WAVE_GROW_TIME
        return self.max_radius * min(1.0, grown)

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        for enemy in list(world.enemies):
            if id(enemy) in self.already_hit or not enemy.targetable:
                continue
            if _circle_touches(self.centre, self.radius, enemy.rect):
                self.already_hit.add(id(enemy))
                away = 1 if enemy.position.x >= self.centre.x else -1
                world._hurt_enemy(enemy, self.damage, (500 * away, -350), charges_special=False)
                if self.move.on_wave_hit is not None:
                    self.move.on_wave_hit(enemy)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        x, y = camera.apply_point(self.centre)
        r = int(self.radius)
        if r < 4:
            return
        pygame.draw.circle(surface, self.move.color, (x, y), r, 4)
        for i in range(12):
            angle = math.tau * i / 12
            draw_heart(surface, (int(x + r * math.cos(angle)), int(y + r * math.sin(angle))), 7, self.move.color)


class TeamMoveBanner(Effect):
    """The move's name and quip, big across the top of the screen."""

    def __init__(self, move: TeamMove):
        super().__init__(2.0)
        self.move = move

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        cx = settings.SCREEN_WIDTH // 2
        pop = 1.0 + max(0.0, self.lifetime - 1.8) * 2  # a little zoom on arrival
        title = art.text(self.move.name.upper(), int(56 * pop), self.move.color)
        surface.blit(title, title.get_rect(center=(cx, 130)))
        quip = art.text(self.move.quip, 26, settings.TEXT_COLOR)
        surface.blit(quip, quip.get_rect(center=(cx, 172)))


# --- The bonuses, one per move --------------------------------------------
# Each one is bonus(members, world, centre). They reuse the same pieces as
# the superpowers: projectiles, the delayed blast, charm and healing.

def heal_team(world: World, amount: int) -> None:
    for hero in world.active_heroes:
        hero.hp = min(hero.hero_def.max_hp, hero.hp + amount)


def _shield_team(world: World, seconds: float) -> None:
    for hero in world.active_heroes:
        hero.invulnerable_timer = max(hero.invulnerable_timer, seconds)


def _nothing(members, world, centre) -> None:
    pass


def _swept_off_their_feet(enemy: Enemy) -> None:
    """Wren + Bram: the wave lifts enemies up and leaves them smitten."""
    enemy.charm(4.0)  # after the hit, so the hit doesn't break the spell


def _heart_eyes(members, world, centre) -> None:
    """Wren + Juniper: everyone heals 1, and homing hearts fly out."""
    heal_team(world, 1)
    for i in range(12):
        direction = pygame.Vector2(1, 0).rotate(360 * i / 12)
        world.add_projectile(Projectile(
            pos=centre + direction * 30, vel=direction * 380, damage=2, size=(18, 18),
            color=LINK_COLOR, lifetime=2.5, homing=6.0, charges_special=False,
        ))


def _love_at_first_sight(members, world, centre) -> None:
    """Wren + Rook: a blast lands on every enemy in sight (up to six)."""
    view = pygame.Rect(round(world.camera.offset.x), round(world.camera.offset.y),
                       settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT)
    targets = [e for e in world.enemies if e.targetable and view.colliderect(e.rect)]
    targets.sort(key=lambda e: e.position.distance_to(centre))
    for enemy in targets[:6]:
        world.add_effect(DelayedBlast(enemy.position))


def _a_good_cry(members, world, centre) -> None:
    """Bram + Juniper: feelings out. Everyone heals 2 and is safe for a bit."""
    heal_team(world, 2)
    _shield_team(world, 1.5)


def _spiral_together(members, world, centre) -> None:
    """Bram + Rook: two overthinkers, so the wave comes round a second time."""
    world.add_effect(_Later(0.35, lambda w: w.add_effect(
        TeamWave(centre, WAVE_RADIUS[2] * 1.3, WAVE_DAMAGE[2], SPIRAL_TOGETHER))))


def _love_letter(members, world, centre) -> None:
    """Juniper + Rook: one big homing letter at the toughest enemy around."""
    targets = [e for e in world.enemies if e.targetable]
    aim = pygame.Vector2(1, 0)
    if targets:
        toughest = max(targets, key=lambda e: e.hp)
        if toughest.position != centre:
            aim = (toughest.position - centre).normalize()
    world.add_projectile(Projectile(
        pos=pygame.Vector2(centre), vel=aim * 520, damage=10, size=(34, 24),
        color=(255, 245, 225), lifetime=3.0, homing=9.0, pierce=False,
        knockback=500, through_walls=True, charges_special=False,
    ))


def _group_hug(members, world, centre) -> None:
    """Any three: nobody gets left out. Heal 2 and a long shield."""
    heal_team(world, 2)
    _shield_team(world, 2.5)


def _polycule_panic(members, world, centre) -> None:
    """All four: full health for everyone, and a long shield."""
    heal_team(world, 99)
    _shield_team(world, 3.0)


class _Later(Effect):
    """Run `action(world)` after `delay` seconds."""

    def __init__(self, delay: float, action: Callable[[World], None]):
        super().__init__(delay)
        self.action = action

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if not self.alive:
            self.action(world)


# --- The table: who + who = what ------------------------------------------

def _pair(a: str, b: str) -> frozenset[str]:
    return frozenset((a, b))


SPIRAL_TOGETHER = TeamMove("Spiral Together", "Two overthinkers, one wave. Then the same wave again.",
                           (150, 190, 255), _spiral_together)

TEAM_MOVES: dict[frozenset[str], TeamMove] = {
    _pair("wren", "bram"): TeamMove("Swept Off Their Feet", "Soaked AND smitten.",
                                    (200, 230, 255), _nothing, on_wave_hit=_swept_off_their_feet),
    _pair("wren", "juniper"): TeamMove("Heart Eyes", "Everyone's a little bit in love.",
                                       LINK_COLOR, _heart_eyes),
    _pair("wren", "rook"): TeamMove("Love at First Sight", "Wren did the looking. Rook did the maths.",
                                    (255, 200, 110), _love_at_first_sight),
    _pair("bram", "juniper"): TeamMove("A Good Cry", "Feelings out. Everyone feels better.",
                                       (170, 200, 255), _a_good_cry),
    _pair("bram", "rook"): SPIRAL_TOGETHER,
    _pair("juniper", "rook"): TeamMove("Love Letter", "Seven pages. With footnotes.",
                                       (255, 235, 200), _love_letter),
}

GROUP_HUG = TeamMove("Group Hug", "Nobody gets left out.", (255, 170, 210), _group_hug)
POLYCULE_PANIC = TeamMove("Polycule Panic!", "Everybody, all at once!", (255, 120, 170), _polycule_panic)


# --- Small helpers -----------------------------------------------------------

def _circle_touches(centre: pygame.Vector2, radius: float, rect: pygame.Rect) -> bool:
    """Does a circle overlap a rectangle? Find the rect's closest point."""
    nearest_x = max(rect.left, min(centre.x, rect.right))
    nearest_y = max(rect.top, min(centre.y, rect.bottom))
    return (nearest_x - centre.x) ** 2 + (nearest_y - centre.y) ** 2 <= radius ** 2


def _dashed_line(surface: pygame.Surface, color, start, end, dash: int = 10) -> None:
    a, b = pygame.Vector2(start), pygame.Vector2(end)
    length = a.distance_to(b)
    if length < 1:
        return
    step = (b - a) / length
    for d in range(0, int(length), dash * 2):
        p = a + step * d
        q = a + step * min(d + dash, length)
        pygame.draw.line(surface, color, p, q, 2)
