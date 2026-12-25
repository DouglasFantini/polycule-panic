"""The Inner Critic, the last boss (the Hall of Mirrors).

The last judge turns out to be you: a shadow with your weapon, your moves and
none of your kindness. In co-op every player gets a shadow of their own.

THE RULE: it does what you did, a moment later (DELAY), on the mirrored side
of the hall. Attack wildly and the hall fills up with your own attacks. So
strike, stop, step aside, and let it miss.

    dormant -> intro -> mirroring <-> following -> kneeling -> (hugged)

    mirroring:  it moves like your reflection.
    following:  (below half health, they take turns) it walks in your
                footsteps instead, so don't stand still after a swing.
    kneeling:   no health left. You can't hit it any more, and you don't have
                to. Stand next to it for a moment. That's the last move.

Every few seconds it also says something unkind. Bat the words away.
"""

from __future__ import annotations

import random
from collections import deque
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities import particles
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.boss import TalkingBoss
from polycule_panic.entities.enemy import Enemy, _no_gravity, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

DELAY = 0.9               # seconds between what you do and what it does
HUG_RANGE = 58
HUG_TIME = 0.7
SHOT_SPEED = 0.55         # a copied arrow flies this much slower than yours
WORDS = ("NOT ENOUGH", "TOO MUCH", "WHO DO YOU THINK YOU ARE?", "THEY'LL LEAVE", "FAKE", "TRY HARDER", "SELFISH")


class Reflection:
    """One player's shadow: remembers what the hero did, and does it later.

    The boss is a Reflection of player 1, and every other player gets a
    Shadow, which is a Reflection too.
    """

    body = None      # each of these comes from Enemy
    player = 0

    def _start_reflecting(self, player: int) -> None:
        self.player = player
        self.trail: deque = deque()              # (time, x, y, facing)
        self.to_copy: deque = deque()            # (time, attack)
        self.clock = 0.0
        self._last_attacks: list = []
        self._was_ready = False
        self.hug = 0.0
        self.hugged = False
        self.facing = -1
        self.body.velocity_func = _no_gravity
        self.shape.filter = physics.GHOST_FILTER

    def hero_of(self, world: World) -> Hero:
        return world.heroes[self.player]

    def reflect(self, dt: float, world: World, mirrored: bool) -> None:
        self.clock += dt
        hero = self.hero_of(world)
        self.body.velocity = (0, 0)
        if self.player in world.out:
            return
        self.trail.append((self.clock, hero.position.x, hero.position.y, hero.facing))
        self._remember_attacks(hero, world)
        while len(self.trail) > 1 and self.trail[1][0] <= self.clock - DELAY:
            self.trail.popleft()
        _, x, y, facing = self.trail[0]
        if mirrored:
            left, right = world.arena_bounds()
            x, facing = left + right - x, -facing
        self.facing = facing
        step = pygame.Vector2(x, y) - self.body.position
        if step.length() > 900 * dt:
            step.scale_to_length(900 * dt)
        self.body.position = tuple(pygame.Vector2(self.body.position.x, self.body.position.y) + step)
        self._stay_above_the_floor(world)
        while self.to_copy and self.to_copy[0][0] <= self.clock - DELAY:
            self._copy(self.to_copy.popleft()[1], world)

    def _stay_above_the_floor(self, world: World) -> None:
        """It walks through walls (and heroes land hard), but never sinks."""
        x, y = self.body.position
        self.body.position = (x, min(y, world.floor_under(self.rect) - self.SIZE[1] / 2))

    def _remember_attacks(self, hero: Hero, world: World) -> None:
        attacks = [a for a in (*world.hitboxes, *world.projectiles) if a.owner is hero and a.charges_special]
        for attack in attacks:
            if not any(attack is old for old in self._last_attacks):
                self.to_copy.append((self.clock, attack))
        self._last_attacks = attacks
        if self._was_ready and not hero.special_ready and not hero.is_dead:
            self.to_copy.append((self.clock, "superpower"))
        self._was_ready = hero.special_ready

    def _copy(self, attack, world: World) -> None:
        audio.play("critic_copy")
        here = pygame.Vector2(self.body.position.x, self.body.position.y)
        color = (120, 90, 170)
        if attack == "superpower":
            for i in range(10):
                world.add_enemy_projectile(Projectile(
                    pos=pygame.Vector2(here), vel=pygame.Vector2(210, 0).rotate(i * 36), damage=1,
                    size=(18, 18), color=color, lifetime=2.6, deflectable=True,
                ))
        elif isinstance(attack, Hitbox):
            world.add_effect(ShadowSwing(self, attack.rect.size))
        else:
            speed = abs(attack.vel.x) * SHOT_SPEED
            w, h = attack.size
            world.add_enemy_projectile(Projectile(
                pos=here + (self.facing * 18, -4), vel=pygame.Vector2(self.facing * max(200.0, speed), 0), damage=1,
                size=(max(16, w), max(10, h)), color=color, lifetime=2.6, deflectable=True,
            ))

    def kneel(self, dt: float, world: World) -> None:
        """Sink to the floor and wait for somebody to come closer."""
        self.body.velocity = (0, 0)
        # All the way down, past any ledge, so nobody has to climb to reach it.
        floor = world.level.boss_spawn[1] + settings.TILE_SIZE / 2
        x, y = self.body.position
        self.body.position = (x, min(floor - self.SIZE[1] / 2, y + 300 * dt))
        if self.hugged:
            return
        close = any(h.position.distance_to(self.position) < HUG_RANGE for h in world.active_heroes)
        self.hug = max(0.0, self.hug + (dt if close else -dt) / HUG_TIME)
        if self.hug >= 1.0 or self.player in world.out:
            self.hugged = True
            audio.play("hug")
            world.add_effect(particles.FloatingText("<3", self.rect.midtop, 48, (255, 150, 190), lifetime=1.6))

    def draw_reflection(self, surface: pygame.Surface, camera: Camera, kneeling: bool) -> None:
        screen = camera.apply(self.rect)
        sprite = _shadow_sprite(self.look, self.SIZE, self.COLOR)
        if self.flash_timer > 0:
            sprite = art.get_sprite("inner_critic_hit", self.SIZE, (255, 255, 255), "")
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        if kneeling:
            sprite = pygame.transform.scale(sprite, (round(self.SIZE[0] * 1.15), round(self.SIZE[1] * 0.7)))
        surface.blit(sprite, sprite.get_rect(midbottom=screen.midbottom))
        if not kneeling:
            pygame.draw.rect(surface, (150, 120, 210), screen.inflate(4, 4), 1, border_radius=8)
        elif self.hugged:
            draw_heart(surface, (screen.centerx, screen.top - 4), 12)
        else:
            hint = art.text("(go closer)", 24, (235, 215, 245))
            surface.blit(hint, hint.get_rect(midbottom=(screen.centerx, screen.top - 6)))
            if self.hug > 0:
                draw_heart(surface, (screen.centerx, screen.top - 34), 4 + round(12 * self.hug))


def _shadow_sprite(look, size, color) -> pygame.Surface:
    """The hero's own picture, darkened. Falls back to a dark box, like everything else."""
    key, label = look
    sprite = art.get_sprite(key, size, color, label)
    if art.has_sprite(key):
        sprite = sprite.copy()
        sprite.fill((95, 80, 140), special_flags=pygame.BLEND_RGB_MULT)
    return sprite


class InnerCritic(Reflection, TalkingBoss):
    NAME = "The Inner Critic"
    SUBTITLE = "you know who I am"
    MUSIC = "boss_inner_critic"
    SPRITE = "inner_critic"
    SIZE = (30, 46)
    COLOR = (72, 60, 105)
    MAX_HP = 46
    BAR_COLOR = (165, 135, 225)
    BANNER_COLOR = (205, 180, 250)
    DEFEAT_LINES = (
        "You can put the hammer down now.",
        "In every mirror, somebody smiles back.",
    )
    LAST_WORDS = "I only wanted you to be safe."
    SHOUTS = {"intro": "Look at yourself.", "mirroring": "", "following": "I'm right behind you."}
    SPEAK_EVERY = 4.0
    TURN_TIME = 7.0          # how long it follows before it mirrors again, and back

    def __init__(self, space, position):
        super().__init__(space, position)
        self._start_reflecting(0)
        self.shadows: list[Shadow] = []
        self.ready = False
        self.speak_timer = 2.0
        self.look = ("inner_critic", "?")

    @property
    def kneeling(self) -> bool:
        return self.state == "kneeling"

    @property
    def targetable(self) -> bool:
        return not self.kneeling and super().targetable

    @property
    def harmless(self) -> bool:
        return True     # touching your own shadow is fine. Its attacks are not

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage, knockback)
        self.hp = max(1, self.hp)     # it never falls from a blow, see `act`
        if self.hp == 1 and self.targetable:
            self._enter("kneeling")
            audio.play("critic_kneel")

    def act(self, dt: float, world: World) -> None:
        if self.state == "dormant":
            self.body.velocity = (0, 0)
            self._look_like(world.heroes[0].hero_def)
            return
        if not self.ready:
            self._take_shape(world)

        if self.state == "intro":
            self.reflect(dt, world, mirrored=True)
            if self.timer <= 0:
                self._enter("mirroring", self.TURN_TIME)
        elif self.state in ("mirroring", "following"):
            self.reflect(dt, world, mirrored=self.state == "mirroring")
            self._speak(dt, world)
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self.enraged = True
                audio.play("boss_enrage")
                self.timer = 0.0
            if self.enraged and self.timer <= 0:
                self._enter("following" if self.state == "mirroring" else "mirroring", self.TURN_TIME)
        elif self.kneeling:
            for shot in world.enemy_projectiles:
                shot.dead = True
            self.kneel(dt, world)
            if self.hugged and all(shadow.hugged for shadow in self.shadows):
                self.hp = 0

    def _look_like(self, hero_def) -> None:
        self.look = (hero_def.key, hero_def.name[0])
        self.SPRITE = hero_def.key      # for its last words

    def _take_shape(self, world: World) -> None:
        self.ready = True
        self._look_like(world.heroes[0].hero_def)
        self.resize(world.heroes[0].hero_def.size)
        for player in range(1, len(world.heroes)):
            shadow = Shadow(world.space, tuple(self.body.position), self, player, world.heroes[player].hero_def)
            self.shadows.append(shadow)
            world.spawn_enemy(shadow)

    def _speak(self, dt: float, world: World) -> None:
        self.speak_timer -= dt
        if self.speak_timer > 0:
            return
        self.speak_timer = self.SPEAK_EVERY / self.speed_up
        audio.play("critic_speak")
        word = random.choice(WORDS)
        # From above the shadow, so it never appears right in your face.
        start = self.position + (0, -150)
        aim = world.nearest_hero(self.position).position - start
        world.add_enemy_projectile(Projectile(
            pos=start, vel=aim.normalize() * 200 * self.speed_up if aim.length() else pygame.Vector2(0, 200), damage=1,
            size=(18 + 10 * len(word), 24), color=(190, 170, 225), lifetime=3.2, style="letter", label=word, deflectable=True,
        ))

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        self.draw_reflection(surface, camera, self.kneeling)
        if self.shout():
            label = art.text(self.shout(), 24, (225, 210, 245))
            surface.blit(label, label.get_rect(midbottom=(camera.apply(self.rect).centerx, camera.apply(self.rect).top - 10)))
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 16)), 9)


class Shadow(Reflection, Enemy):
    """The shadow of player 2, 3 or 4. It shares the boss's health."""

    COLOR = InnerCritic.COLOR
    DROPS_HEARTS = False
    LIKES_HELP = False

    def __init__(self, space, position, boss: InnerCritic, player: int, hero_def):
        self.SIZE = hero_def.size
        super().__init__(space, position)
        self._start_reflecting(player)
        self.boss = boss
        self.look = (hero_def.key, hero_def.name[0])

    @property
    def harmless(self) -> bool:
        return True

    @property
    def targetable(self) -> bool:
        return self.boss.targetable

    def update(self, dt: float, world: World) -> None:
        self.flash_timer = max(0.0, self.flash_timer - dt)
        if self.boss.kneeling:
            self.kneel(dt, world)
        elif self.boss.charm_timer <= 0:
            self.reflect(dt, world, mirrored=self.boss.state != "following")

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        self.flash_timer = 0.08
        self.boss.take_hit(damage, knockback)

    def charm(self, seconds: float) -> None:
        self.boss.charm(seconds)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        self.draw_reflection(surface, camera, self.boss.kneeling)


class ShadowSwing(Effect):
    """A copied sword or hammer swing: a short warning, then it hurts."""

    of_boss = True
    WARNING = 0.2
    ACTIVE = 0.12

    def __init__(self, shadow: Reflection, size: tuple[int, int]):
        super().__init__(self.WARNING + self.ACTIVE)
        self.shadow, self.size = shadow, size

    @property
    def rect(self) -> pygame.Rect:
        body = self.shadow.rect
        rect = pygame.Rect(0, 0, *self.size)
        rect.centery = body.centery
        if self.shadow.facing > 0:
            rect.left = body.right - 4
        else:
            rect.right = body.left + 4
        return rect

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        if self.alive and self.lifetime <= self.ACTIVE:
            for hero in world.active_heroes:
                if self.rect.colliderect(hero.rect):
                    world._hurt_hero(hero, 1, self.shadow.rect.centerx)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        screen = camera.apply(self.rect)
        if self.lifetime > self.ACTIVE:
            pygame.draw.rect(surface, (150, 120, 210), screen, 2, border_radius=8)
        else:
            pygame.draw.ellipse(surface, (175, 145, 235), screen)
