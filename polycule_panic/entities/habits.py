"""Small enemies made of habits that sneak into any relationship.

Fixer        shields and heals everyone else, and never rests. Reach it
             first, or wait: after a while it burns out and has to sit down.
Should       a floating sign ("You SHOULD text back") that drops on whoever
             walks under it. Hit it from BEHIND and it flips to "COULD".
Tally        counts. Every heart, letter or shiny thing a hero picks up makes
             it bigger, unless the team takes turns: then it shrinks.
Trigger      heats up while fighting goes on near it: yellow, orange, red,
             BOOM. Step back and it cools down, or knock it into its friends.
Stonewaller  turns into a wall as soon as you hit it. Keep hitting and it stays
             one. Stop for two seconds and it opens its door by itself.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics
from polycule_panic.entities import particles
from polycule_panic.entities.attachment import say
from polycule_panic.entities.enemy import Enemy, _no_gravity, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.world import World


class Walker(Enemy):
    """Shared walking: patrol like an imp, or come for you when hunting."""

    SPEED = 70.0

    def walk(self, world: World, speed: float) -> None:
        if not physics.is_on_ground(self.body):
            return
        if self.hunting:
            dx = world.nearest_hero(self.position).position.x - self.position.x
            if abs(dx) > 60:
                self.direction = 1 if dx > 0 else -1
        elif physics.touching_wall(self.body) == self.direction or self.ledge_ahead():
            self.direction *= -1
        self.body.velocity = (self.direction * speed, self.body.velocity.y)


class Fixer(Walker):
    SPRITE = "fixer"
    SIZE = (28, 32)
    COLOR = (140, 200, 160)
    MAX_HP = 4
    HELP_RANGE = 380
    HELP_EVERY = 1.6
    ENERGY = 5             # favours it can do before it burns out
    BURNOUT_TIME = 3.5
    LINES = ("I'll handle it!", "Let me help!", "I'm fine!", "No, no, sit down!")

    def __init__(self, space, position):
        super().__init__(space, position)
        self.energy = self.ENERGY
        self.help_timer = self.HELP_EVERY
        self.burnout_timer = 0.0
        self.line = random.choice(self.LINES)

    @property
    def burned_out(self) -> bool:
        return self.burnout_timer > 0

    @property
    def harmless(self) -> bool:
        return self.burned_out or super().harmless

    def act(self, dt: float, world: World) -> None:
        if self.burned_out:
            self.burnout_timer -= dt
            self.body.velocity = (0, self.body.velocity.y)
            if not self.burned_out:
                self.energy = self.ENERGY
            return
        self.walk(world, self.SPEED * 0.7)
        self.help_timer -= dt
        if self.help_timer > 0:
            return
        self.help_timer = 0.3   # nobody to help? Look again soon
        friend = self._who_needs_help(world)
        if friend is None:
            return
        self.help_timer = self.HELP_EVERY
        friend.hp = min(friend.MAX_HP, friend.hp + 1)
        friend.shield = 1
        self.line = random.choice(self.LINES)
        audio.play("fixer_help")
        world.add_effect(HelpingHand(self, friend))
        self.energy -= 1
        if self.energy <= 0:
            self.burnout_timer = self.BURNOUT_TIME
            audio.play("fixer_burnout")

    def _who_needs_help(self, world: World) -> Enemy | None:
        """The closest unshielded enemy. Never itself, never another Fixer, never the boss."""
        friends = [e for e in world.enemies if e is not world.boss and not isinstance(e, Fixer) and e.LIKES_HELP
                   and e.targetable and not e.is_dead and e.shield == 0
                   and e.position.distance_to(self.position) < self.HELP_RANGE]
        return min(friends, key=lambda e: e.position.distance_to(self.position), default=None)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        say(surface, screen, "I'm... fine..." if self.burned_out else self.line)
        for i in range(self.energy):   # its energy, as little dots
            pygame.draw.circle(surface, (230, 250, 200), (screen.centerx - 12 + i * 6, screen.top - 4), 2)


class HelpingHand(Effect):
    """A green line from the Fixer to whoever it just helped."""

    def __init__(self, fixer: Enemy, friend: Enemy):
        super().__init__(0.35)
        self.ends = (fixer, friend)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        a, b = (camera.apply_point(e.rect.center) for e in self.ends)
        pygame.draw.line(surface, (170, 255, 190), a, b, 1 + round(8 * max(0.0, self.lifetime)))


class Should(Enemy):
    SPRITE = "should"
    SIZE = (64, 30)
    COLOR = (225, 205, 150)
    MAX_HP = 3
    DRIFT_SPEED = 85.0
    HOVER = 150             # how high above a hero it waits
    NOTICE_RANGE = 420
    SHAKE_TIME = 0.4        # the warning before it drops
    DROP_SPEED = 760.0
    REST_TIME = 1.3         # lying on the floor
    WORDS = ("text back", "want this", "know by now", "smile more", "be over it", "settle down")

    def __init__(self, space, position):
        super().__init__(space, position)
        self.body.velocity_func = _no_gravity
        self.state, self.timer = "drifting", 0.0
        self.word = random.choice(self.WORDS)
        self.age = 0.0

    @property
    def harmless(self) -> bool:
        return self.state == "could" or super().harmless

    @property
    def targetable(self) -> bool:
        return self.state != "could"

    def act(self, dt: float, world: World) -> None:
        self.age += dt
        self.timer -= dt
        to_hero = world.nearest_hero(self.position).position - self.position
        self.body.velocity = (0, 0)
        if self.state == "drifting":
            if to_hero.length() > self.NOTICE_RANGE:
                return
            if abs(to_hero.x) > 60:
                self.direction = 1 if to_hero.x > 0 else -1
            goal = to_hero + pygame.Vector2(0, -self.HOVER)
            if goal.length() > 6:
                goal.scale_to_length(self.DRIFT_SPEED)
                self.body.velocity = tuple(goal)
            if abs(to_hero.x) < 34 and 70 < to_hero.y < 300:
                self.state, self.timer = "shaking", self.SHAKE_TIME
                audio.play("should_shake")
        elif self.state == "shaking":
            if self.timer <= 0:
                self.state, self.timer = "dropping", 1.0
        elif self.state == "dropping":
            self.body.velocity = (0, self.DROP_SPEED)
            if physics.is_on_ground(self.body) or self.timer <= 0:
                self.state, self.timer = "resting", self.REST_TIME
                audio.play("should_slam")
                world.camera.shake(3)
        elif self.state == "resting":
            if self.timer <= 0:
                self.state, self.timer = "rising", 0.8
        elif self.state == "rising":
            self.body.velocity = (0, -170)
            if self.timer <= 0:
                self.state = "drifting"
        elif self.state == "could":   # it floats away, much lighter now
            self.body.velocity = (20 * math.sin(self.age * 3), -70)
            if self.timer <= 0:
                self.hp = 0

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        from_behind = knockback[0] * self.direction > 0
        super().take_hit(0 if from_behind else damage, knockback)
        if from_behind and self.state != "could":
            self.state, self.timer = "could", 1.4
            audio.play("should_flip")

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        shake = round(3 * math.sin(self.age * 70)) if self.state == "shaking" else 0
        screen = camera.apply(self.rect).move(shake, 0)
        kind = self.state == "could"
        color = (255, 255, 255) if self.flash_timer > 0 else (170, 230, 180) if kind else self.COLOR
        surface.blit(art.get_sprite(self.SPRITE, self.SIZE, color, ""), screen)
        # An arrow on the front edge: the side WITHOUT it is its back.
        tip = screen.centerx + self.direction * 42
        pygame.draw.polygon(surface, color, [(tip, screen.centery), (tip - 10 * self.direction, screen.top + 4),
                                             (tip - 10 * self.direction, screen.bottom - 4)])
        word = art.text("COULD" if kind else "SHOULD", 20, (70, 50, 40))
        surface.blit(word, word.get_rect(center=(screen.centerx - 4, screen.centery + 4)))
        say(surface, screen, f"You {'could' if kind else 'should'} {self.word}")
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 26), 7)


class Tally(Walker):
    SPRITE = "tally"
    SIZE = (26, 26)
    COLOR = (205, 190, 110)
    MAX_HP = 3
    SPEED = 75.0
    MOST = 4               # it stops growing here

    def __init__(self, space, position):
        super().__init__(space, position)
        self.count = 0
        self.last_picker = None

    def act(self, dt: float, world: World) -> None:
        self.walk(world, self.SPEED + 12 * self.count)

    def noticed(self, picker) -> None:
        """The World tells every Tally when a hero picks something up."""
        shared = self.last_picker is not None and picker is not self.last_picker
        self.last_picker = picker
        change = -1 if shared else 1
        count = max(0, min(self.MOST, self.count + change))
        if count == self.count:
            return
        self.count = count
        self.MAX_HP = type(self).MAX_HP + 2 * count
        self.hp = max(1, min(self.MAX_HP, self.hp + 2 * change))
        side = type(self).SIZE[0] + 8 * count
        self.resize((side, side))
        audio.play("tally_grow" if change > 0 else "tally_shrink")

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        for i in range(self.count + 1):   # tally marks, one more each time
            x = screen.left + 6 + i * 5
            pygame.draw.line(surface, (70, 55, 30), (x, screen.centery), (x, screen.bottom - 5), 2)
        if self.count:
            say(surface, screen, f"That's {self.count} for you...")


class Trigger(Walker):
    SPRITE = "trigger"
    SIZE = (26, 26)
    COLOR = (130, 130, 150)
    MAX_HP = 4
    SPEED = 45.0
    KNOCKBACK_TAKEN = 1.5
    NEAR = 200               # fighting closer than this winds it up
    HEAT_PER_HIT = 0.3
    HEAT_PER_SECOND = 0.45   # while attacks fly nearby
    COOLING = 0.22
    FUSE = 0.7
    BLAST_RADIUS = 115
    BLAST_DAMAGE = 4         # to its friends (a hero loses 1)
    ZONES = ((0.7, (240, 90, 70)), (0.35, (245, 160, 70)), (0.08, (245, 220, 100)))

    def __init__(self, space, position):
        super().__init__(space, position)
        self.heat = 0.0
        self.fuse = 0.0

    @property
    def color(self) -> tuple[int, int, int]:
        if self.fuse > 0:
            return (255, 255, 255) if int(self.fuse * 16) % 2 else (240, 60, 50)
        return next((color for heat, color in self.ZONES if self.heat >= heat), self.COLOR)

    def update(self, dt: float, world: World) -> None:
        if self.fuse > 0:         # ticking even while it flies through the air
            self.fuse -= dt
            if self.fuse <= 0:
                self._explode(world)
                return
        super().update(dt, world)

    def act(self, dt: float, world: World) -> None:
        self.walk(world, 0.0 if self.fuse > 0 else self.SPEED)
        if self.fuse > 0:
            return
        attacks = [h.rect for h in world.hitboxes] + [p.rect for p in world.projectiles]
        busy = any(self.position.distance_to(r.center) < self.NEAR for r in attacks)
        self.heat = max(0.0, self.heat + (self.HEAT_PER_SECOND if busy else -self.COOLING) * dt)
        self._check_heat()

    def _check_heat(self) -> None:
        if self.heat >= 1.0 and self.fuse <= 0:
            self.heat, self.fuse = 1.0, self.FUSE
            audio.play("trigger_fuse")

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage, knockback)
        self.heat += self.HEAT_PER_HIT
        self._check_heat()

    def _explode(self, world: World) -> None:
        self.hp = 0
        centre = self.position
        audio.play("blast_explode")
        world.camera.shake(8)
        world.add_effect(particles.pop(self.rect.center, (255, 150, 70)))
        world.add_effect(Blast(centre, self.BLAST_RADIUS))
        for hero in world.active_heroes:
            if hero.position.distance_to(centre) < self.BLAST_RADIUS:
                world._hurt_hero(hero, 1, centre.x)
        for enemy in list(world.enemies):
            if enemy is not self and not enemy.is_dead and enemy.position.distance_to(centre) < self.BLAST_RADIUS:
                push = 400 if enemy.position.x > centre.x else -400
                world.hurt_enemy(enemy, self.BLAST_DAMAGE, (push, -250))

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        screen = camera.apply(self.rect)
        color = (255, 255, 255) if self.flash_timer > 0 else self.color
        surface.blit(art.get_sprite(self.SPRITE, self.SIZE, color, ""), screen)
        pygame.draw.line(surface, (90, 80, 90), screen.midtop, (screen.centerx + 5, screen.top - 9), 3)
        if self.fuse > 0:
            pygame.draw.circle(surface, (240, 90, 70), screen.center, self.BLAST_RADIUS, 2)
        if self.heat > 0:
            pygame.draw.circle(surface, self.color, (screen.centerx + 5, screen.top - 10), 3 + round(4 * self.heat))
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 20), 7)


class Blast(Effect):
    """A ring that grows to the size of an explosion."""

    def __init__(self, centre: pygame.Vector2, radius: int, color=(255, 170, 90)):
        super().__init__(0.3)
        self.centre, self.radius, self.color = centre, radius, color

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        progress = 1 - max(0.0, self.lifetime) / 0.3
        pygame.draw.circle(surface, self.color, camera.apply_point(self.centre), round(self.radius * progress), 6)


class Stonewaller(Walker):
    SPRITE = "stonewaller"
    SIZE = (30, 32)
    WALL_SIZE = (38, 78)
    COLOR = (150, 150, 160)
    MAX_HP = 5
    SPEED = 65.0
    MASS = 3.0
    KNOCKBACK_TAKEN = 0.3
    PATIENCE = 2.0           # seconds without a hit before it opens up
    OPEN_TIME = 2.6

    def __init__(self, space, position):
        super().__init__(space, position)
        self.state, self.timer = "walking", 0.0

    @property
    def harmless(self) -> bool:
        return self.state != "walking" or super().harmless

    def blocks(self, damage: int, knockback: tuple[float, float]) -> bool:
        if self.state != "wall":
            return False
        self.timer = self.PATIENCE    # it heard that, and it isn't talking
        return True

    def act(self, dt: float, world: World) -> None:
        if self.state == "walking":
            self.walk(world, self.SPEED)
            return
        self.body.velocity = (0, self.body.velocity.y)
        self.timer -= dt
        if self.timer > 0:
            return
        if self.state == "wall":
            self.state, self.timer = "open", self.OPEN_TIME
            audio.play("stonewall_open")
        else:
            self.state = "walking"
            self.resize(type(self).SIZE)

    def take_hit(self, damage: int, knockback: tuple[float, float]) -> None:
        super().take_hit(damage * (2 if self.state == "open" else 1), knockback)
        if self.state == "walking" and not self.is_dead:
            self.state, self.timer = "wall", self.PATIENCE
            self.stun_timer = 0.0
            self.resize(self.WALL_SIZE)
            audio.play("stonewall_up")

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        super().draw(surface, camera)
        screen = camera.apply(self.rect)
        if self.state == "walking":
            return
        for i, y in enumerate(range(screen.top + 13, screen.bottom, 13)):   # bricks
            pygame.draw.line(surface, (95, 95, 108), (screen.left + 2, y), (screen.right - 3, y), 2)
            x = screen.left + (12 if i % 2 else 25)
            pygame.draw.line(surface, (95, 95, 108), (x, y - 12), (x, y), 2)
        if self.state == "open":
            door = pygame.Rect(0, 0, 20, 38)
            door.midbottom = screen.midbottom
            pygame.draw.rect(surface, (255, 220, 150), door, border_top_left_radius=9, border_top_right_radius=9)
        say(surface, screen, "...okay. Come in." if self.state == "open" else "I'm fine.")
