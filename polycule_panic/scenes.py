"""Screens of the game. Only one scene is active at a time.

    HeroSelectScene  ->  PlayScene  (Esc goes back)

A scene has three methods. Game.run() calls them every frame:
    handle_key(key)       a key was pressed (for one-off keys like Esc)
    update(dt, actions)   advance the scene; return a new Scene to switch
    draw(surface)
"""

from __future__ import annotations

import pygame

from polycule_panic import art, settings
from polycule_panic.heroes import HEROES, HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import load_level
from polycule_panic.world import World


class Scene:
    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        return None

    def draw(self, surface: pygame.Surface) -> None:
        pass


class HeroSelectScene(Scene):
    def __init__(self, selected: int = 0):
        self.selected = selected

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        if "left" in actions.pressed:
            self.selected = (self.selected - 1) % len(HEROES)
        if "right" in actions.pressed:
            self.selected = (self.selected + 1) % len(HEROES)
        if actions.pressed & {"jump", "attack"}:
            return PlayScene(HEROES[self.selected])
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(settings.TITLE, 72, settings.TEXT_COLOR), w // 2, 80)
        _center(surface, art.text("Choose your hero", 32, settings.TEXT_COLOR), w // 2, 140)

        card_w, gap = 190, 30
        start_x = (w - (card_w * len(HEROES) + gap * (len(HEROES) - 1))) // 2
        for i, hero in enumerate(HEROES):
            card = pygame.Rect(start_x + i * (card_w + gap), 190, card_w, 250)
            border = (255, 255, 255) if i == self.selected else (80, 80, 90)
            pygame.draw.rect(surface, (48, 54, 66), card, border_radius=10)
            pygame.draw.rect(surface, border, card, 3, border_radius=10)
            sprite = art.get_sprite(hero.key, (hero.size[0] * 2, hero.size[1] * 2), hero.color, hero.name[0])
            _center(surface, sprite, card.centerx, card.top + 70)
            lines = [
                (hero.name, 32),
                (hero.make_weapon().name, 22),
                (f"Super: {hero.superpower}", 20),
                (f"HP {hero.max_hp}", 20),
            ]
            for j, (line, size) in enumerate(lines):
                _center(surface, art.text(line, size, settings.TEXT_COLOR), card.centerx, card.top + 150 + j * 24)

        hint = "Left/Right to choose   Z or Space to start"
        _center(surface, art.text(hint, 24, (180, 180, 190)), w // 2, 490)


class PlayScene(Scene):
    def __init__(self, hero_def: HeroDef, level_name: str = "test_level"):
        self.world = World(load_level(level_name), hero_def)

    def handle_key(self, key: int) -> Scene | None:
        if key == pygame.K_ESCAPE:
            return HeroSelectScene(HEROES.index(self.world.hero.hero_def))
        if key == pygame.K_F1:
            self.world.show_debug = not self.world.show_debug
        if key == pygame.K_r:
            return PlayScene(self.world.hero.hero_def)
        # 1-4: swap hero on the spot (handy for testing all four)
        if pygame.K_1 <= key < pygame.K_1 + len(HEROES):
            self.world.swap_hero(HEROES[key - pygame.K_1])
        return None

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        self.world.update(dt, actions)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        self.world.draw(surface)
        self._draw_hud(surface)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        hero = self.world.hero
        d = hero.hero_def
        surface.blit(art.text(f"{d.name}, {d.title}", 26, settings.TEXT_COLOR), (16, 12))
        for i in range(d.max_hp):
            color = d.color if i < hero.hp else (70, 70, 80)
            pygame.draw.rect(surface, color, (16 + i * 22, 40, 18, 18), border_radius=4)
        surface.blit(art.text(f"Imps left: {len(self.world.enemies)}", 24, settings.TEXT_COLOR), (16, 66))

        help_text = "Move: arrows/WASD  Jump: Z/Space  Attack: X  Swap hero: 1-4  Restart: R  Hitboxes: F1  Menu: Esc"
        surface.blit(art.text(help_text, 20, (170, 170, 180)), (16, settings.SCREEN_HEIGHT - 24))

        if self.world.cleared:
            msg = art.text("Arena clear! Press R to play again", 40, (255, 230, 140))
            _center(surface, msg, settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2 - 60)


def _center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))
