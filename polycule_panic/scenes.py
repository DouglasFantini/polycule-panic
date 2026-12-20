"""Screens of the game. Only one scene is active at a time.

    HeroSelectScene  ->  PlayScene  ->  VictoryScene  ->  PlayScene (next level)
                        (Esc goes back      (after the last level:
                         to hero select)     back to HeroSelectScene)

A scene has three methods. Game.run() calls them every frame:
    handle_key(key)       a key was pressed (for one-off keys like Esc)
    update(dt, actions)   advance the scene; return a new Scene to switch
    draw(surface)
"""

from __future__ import annotations

import pygame

from polycule_panic import art, audio, settings
from polycule_panic.campaign import LEVELS, LevelInfo, level_info, next_level
from polycule_panic.heroes import HEROES, HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import load_level
from polycule_panic.world import World

FIRST_LEVEL = LEVELS[0].file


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
        audio.play_music("title")

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        if "left" in actions.pressed:
            self.selected = (self.selected - 1) % len(HEROES)
            audio.play("menu_move")
        if "right" in actions.pressed:
            self.selected = (self.selected + 1) % len(HEROES)
            audio.play("menu_move")
        if actions.pressed & {"jump", "attack"}:
            audio.play("menu_select")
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
            card = pygame.Rect(start_x + i * (card_w + gap), 180, card_w, 280)
            border = (255, 255, 255) if i == self.selected else (80, 80, 90)
            pygame.draw.rect(surface, (48, 54, 66), card, border_radius=10)
            pygame.draw.rect(surface, border, card, 3, border_radius=10)
            sprite = art.get_sprite(hero.key, (hero.size[0] * 2, hero.size[1] * 2), hero.color, hero.name[0])
            _center(surface, sprite, card.centerx, card.top + 70)
            lines = [
                (hero.name, 32, settings.TEXT_COLOR),
                (hero.make_weapon().name, 22, settings.TEXT_COLOR),
                (f"HP {hero.max_hp}", 20, settings.TEXT_COLOR),
                (f"Super: {hero.superpower}", 20, (255, 225, 140)),
            ]
            for j, (line, size, color) in enumerate(lines):
                _center(surface, art.text(line, size, color), card.centerx, card.top + 150 + j * 24)
            for j, line in enumerate(_wrap(hero.superpower_text, 22)):
                _center(surface, art.text(line, 18, (190, 190, 200)), card.centerx, card.top + 248 + j * 18)

        hint = "Left/Right to choose   Z or Space to start"
        _center(surface, art.text(hint, 24, (180, 180, 190)), w // 2, 500)


class PlayScene(Scene):
    def __init__(self, hero_def: HeroDef, level_name: str = FIRST_LEVEL):
        self.level_name = level_name
        self.info = level_info(level_name)
        self.world = World(load_level(level_name), hero_def, self.info.theme)
        audio.play_music(level_name)  # music is named after the level
        self.banner_timer = 0.0  # shows the boss's name when the fight starts
        self.was_fighting = False

    def handle_key(self, key: int) -> Scene | None:
        if key == pygame.K_ESCAPE:
            return HeroSelectScene(HEROES.index(self.world.hero.hero_def))
        if key == pygame.K_F1:
            self.world.show_debug = not self.world.show_debug
        if key == pygame.K_r:
            return PlayScene(self.world.hero.hero_def, self.level_name)
        if key == pygame.K_F2:
            # Skip to the next level (handy for testing later levels).
            following = next_level(self.level_name) or LEVELS[0]
            return PlayScene(self.world.hero.hero_def, following.file)
        # 1-4: swap hero on the spot (handy for testing all four)
        if pygame.K_1 <= key < pygame.K_1 + len(HEROES):
            self.world.swap_hero(HEROES[key - pygame.K_1])
        return None

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        self.world.update(dt, actions)
        if self.world.boss_fight and not self.was_fighting:
            self.banner_timer = 2.5
        self.was_fighting = self.world.boss_fight
        self.banner_timer = max(0.0, self.banner_timer - dt)
        if self.world.won:
            return VictoryScene(self.world, self.info)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        self.world.draw(surface)
        self._draw_hud(surface)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        world = self.world
        hero = world.hero
        d = hero.hero_def
        surface.blit(art.text(f"{d.name}, {d.title}", 26, settings.TEXT_COLOR), (16, 12))
        for i in range(d.max_hp):
            color = d.color if i < hero.hp else (70, 70, 80)
            pygame.draw.rect(surface, color, (16 + i * 22, 40, 18, 18), border_radius=4)

        # Superpower meter
        bar = pygame.Rect(16, 66, 160, 12)
        pygame.draw.rect(surface, (50, 50, 60), bar, border_radius=4)
        fill = bar.copy()
        fill.width = round(bar.width * hero.special_meter)
        ready = hero.special_ready
        pygame.draw.rect(surface, (255, 225, 120) if ready else (200, 170, 90), fill, border_radius=4)
        label = f"{d.superpower}: press C!" if ready else d.superpower
        surface.blit(art.text(label, 20, (255, 230, 150) if ready else (180, 180, 190)), (bar.right + 10, bar.y - 2))

        if world.boss is not None and world.boss_fight:
            self._draw_boss_bar(surface, world.boss)

        help_text = "Move: arrows/WASD  Jump: Z  Attack: X  Super: C  Swap: 1-4  Restart: R  Hitboxes: F1  Next level: F2  Mute: M  Menu: Esc"
        surface.blit(art.text(help_text, 20, (170, 170, 180)), (16, settings.SCREEN_HEIGHT - 24))

        if self.banner_timer > 0 and world.boss is not None:
            boss = world.boss
            _center(surface, art.text(boss.NAME.upper(), 72, boss.BANNER_COLOR), settings.SCREEN_WIDTH // 2, 180)
            _center(surface, art.text(boss.SUBTITLE, 32, settings.TEXT_COLOR), settings.SCREEN_WIDTH // 2, 230)
        if world.boss_defeated and world.boss is not None:
            for i, line in enumerate(world.boss.DEFEAT_LINES):
                _center(surface, art.text(line, 32, (255, 230, 140)), settings.SCREEN_WIDTH // 2, 200 + i * 36)

    def _draw_boss_bar(self, surface: pygame.Surface, boss) -> None:
        w = 420
        bar = pygame.Rect((settings.SCREEN_WIDTH - w) // 2, settings.SCREEN_HEIGHT - 70, w, 16)
        pygame.draw.rect(surface, (40, 40, 50), bar.inflate(6, 6), border_radius=6)
        fill = bar.copy()
        fill.width = round(w * max(0, boss.hp) / boss.MAX_HP)
        pygame.draw.rect(surface, boss.BAR_COLOR, fill, border_radius=4)
        _center(surface, art.text(boss.NAME, 22, settings.TEXT_COLOR), bar.centerx, bar.top - 14)


class VictoryScene(Scene):
    def __init__(self, world: World, info: LevelInfo):
        self.info = info
        self.next = next_level(info.file)
        self.hero_def = world.hero.hero_def
        self.time = world.time
        self.falls = world.falls
        self.wait = 0.8  # ignore button mashing from the fight for a moment
        audio.play_music("victory")

    def update(self, dt: float, actions: ActionState) -> Scene | None:
        self.wait -= dt
        if self.wait <= 0 and actions.pressed & {"jump", "attack"}:
            audio.play("menu_select")
            if self.next is not None:
                return PlayScene(self.hero_def, self.next.file)
            return HeroSelectScene(HEROES.index(self.hero_def))
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(self.info.theme.background)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(self.info.win_line, 56, (255, 230, 140)), w // 2, 150)
        minutes, seconds = divmod(int(self.time), 60)
        lines = [
            f"Hero: {self.hero_def.name}",
            f"Time: {minutes}:{seconds:02d}",
            f"Falls: {self.falls}",
        ]
        for i, line in enumerate(lines):
            _center(surface, art.text(line, 32, settings.TEXT_COLOR), w // 2, 250 + i * 40)
        if self.next is not None:
            prompt = f"Z or Space: on to {self.next.name}"
        else:
            prompt = "You beat every level! Z or Space to play again"
        _center(surface, art.text(prompt, 24, (180, 180, 190)), w // 2, 470)


def _center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))


def _wrap(message: str, width: int) -> list[str]:
    """Split a sentence into lines of at most `width` characters."""
    lines, line = [], ""
    for word in message.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines
