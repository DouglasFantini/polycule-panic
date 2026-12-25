"""Things lying around that a hero picks up by touching them.

Heart        dropped by some enemies when the team is hurt. Heals 1.
LoveNote     a stray letter lost in a level (letter L in the level file).
             Each one is worth a love letter the first time you beat the
             level with it in your pocket (see upgrades.award_clear).
Shiny        a Shiny New Thing. Wonderful! You run much faster for a while,
             and the edges of the screen disappear in a pink glow.

Like attacks, pickups are plain rectangles, not pymunk bodies.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, settings
from polycule_panic.entities import particles
from polycule_panic.entities.enemy import draw_heart

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World


class Pickup:
    SIZE = (22, 20)

    def __init__(self, position: tuple[float, float]):
        self.pos = pygame.Vector2(position)
        self.age = 0.0
        self.taken = False

    @property
    def rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, *self.SIZE)
        r.center = (round(self.pos.x), round(self.pos.y))
        return r

    @property
    def alive(self) -> bool:
        return not self.taken

    def update(self, dt: float, world: World) -> None:
        self.age += dt
        for hero in world.active_heroes:
            if self.alive and self.rect.colliderect(hero.rect) and self.touch(hero, world):
                self.taken = True

    def touch(self, hero: Hero, world: World) -> bool:
        """What happens when a hero reaches it. Return True to use it up."""
        raise NotImplementedError

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        raise NotImplementedError


class Heart(Pickup):
    LIFETIME = 8.0
    GRAVITY = 900.0

    def __init__(self, position: tuple[float, float]):
        super().__init__(position)
        self.fall_speed = -260.0   # a little hop out of the enemy
        self.landed = False

    @property
    def alive(self) -> bool:
        return super().alive and self.age < self.LIFETIME

    def update(self, dt: float, world: World) -> None:
        if not self.landed:
            self.fall_speed = min(500.0, self.fall_speed + self.GRAVITY * dt)
            self.pos.y += self.fall_speed * dt
            if self.fall_speed > 0:
                hit = self.rect.collidelist(world.solid_rects())
                if hit != -1:
                    self.pos.y = world.solid_rects()[hit].top - self.SIZE[1] / 2
                    self.landed = True
        super().update(dt, world)

    def touch(self, hero: Hero, world: World) -> bool:
        if hero.hp >= hero.hero_def.max_hp:
            return False   # leave it for a teammate who needs it
        hero.hp += 1
        audio.play("heart_pickup")
        world.picked_up(hero)
        world.add_effect(particles.FloatingText("+1", hero.rect.midtop, 26, (255, 150, 180)))
        return True

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.age > self.LIFETIME - 2 and int(self.age * 8) % 2:
            return   # blink before it goes
        x, y = camera.apply_point(self.pos)
        draw_heart(surface, (x, y - 2), 8 + round(math.sin(self.age * 6)))


class LoveNote(Pickup):
    SIZE = (30, 26)
    SPRITE = "love_note"

    def __init__(self, position: tuple[float, float], index: int, already_owned: bool = False):
        super().__init__(position)
        self.index = index                   # which of the level's letters this is
        self.already_owned = already_owned   # found on an earlier visit: drawn faded

    def touch(self, hero: Hero, world: World) -> bool:
        world.notes_found.add(self.index)
        audio.play("note_found")
        world.picked_up(hero)
        text = f"Love letter {len(world.notes_found)}/{len(world.level.notes)}"
        world.add_effect(particles.FloatingText(text, self.rect.midtop, 28, (255, 225, 140), lifetime=1.4))
        world.add_effect(particles.pop(self.rect.center, (255, 225, 140)))
        return True

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        rect = camera.apply(self.rect).move(0, round(4 * math.sin(self.age * 3)))
        if art.has_sprite(self.SPRITE):
            surface.blit(art.get_sprite(self.SPRITE, self.SIZE, (255, 255, 255)), rect)
            return
        draw_envelope(surface, rect.inflate(-4, -8), faded=self.already_owned)


class Shiny(Pickup):
    COMES_BACK = 14.0     # seconds until there is another one

    def __init__(self, position: tuple[float, float], comes_back: bool = True):
        super().__init__(position)
        self.comes_back = comes_back
        self.away = 0.0

    def update(self, dt: float, world: World) -> None:
        self.away = max(0.0, self.away - dt)
        if self.away <= 0:
            super().update(dt, world)

    def touch(self, hero: Hero, world: World) -> bool:
        hero.shiny_timer = settings.SHINY_TIME
        audio.play("shiny")
        world.add_effect(particles.FloatingText("Ooh, shiny!", hero.rect.midtop, 28, (255, 190, 235)))
        self.away = self.COMES_BACK
        world.picked_up(hero)
        return not self.comes_back

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if self.away > 0:
            return
        x, y = camera.apply_point(self.pos)
        points = []
        for i in range(10):    # a turning star
            arm = pygame.Vector2(15 if i % 2 == 0 else 6, 0).rotate(self.age * 90 + i * 36)
            points.append((x + arm.x, y + arm.y))
        pygame.draw.polygon(surface, (255, 170, 225), points)
        pygame.draw.polygon(surface, (255, 240, 250), points, 2)


def draw_envelope(surface: pygame.Surface, rect: pygame.Rect, faded: bool = False) -> None:
    """Placeholder love letter: an envelope sealed with a heart. The HUD uses it too."""
    paper = (120, 116, 130) if faded else (250, 240, 225)
    ink = (80, 76, 90) if faded else (190, 120, 130)
    pygame.draw.rect(surface, paper, rect, border_radius=3)
    pygame.draw.rect(surface, ink, rect, 1, border_radius=3)
    pygame.draw.lines(surface, ink, False, [rect.topleft, rect.center, rect.topright], 1)
    draw_heart(surface, rect.center, max(3, rect.height // 5), (160, 110, 130) if faded else (255, 90, 130))
