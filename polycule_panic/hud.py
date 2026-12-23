"""The HUD: everything drawn on top of a level while you play.

    top left      one panel per player: health, superpower meter
    top right     the team's lives, stray letters, the combo counter
    bottom        how far it is to the boss, then the boss's health bar
    middle        the level's name, the boss's name, wave announcements
    on phones     the buttons to play with (their looks are in touch.py)

The Hud only LOOKS at the PlayScene and its World, it never changes them.
It does remember a few numbers from the frame before, so it can react when
one changes: a panel flashes when its hero is hurt, the lives jump when
one is lost.

All placeholder shapes until the real UI art arrives.
"""

from __future__ import annotations

import math
from functools import lru_cache
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, settings, touch, waves
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.entities.pickups import draw_envelope
from polycule_panic.ui import DANGER, DIM, DISABLED, HIGHLIGHT, LOVE, TEXT, keycap, panel, shadowed

if TYPE_CHECKING:
    from polycule_panic.scenes import PlayScene

# One colour per player, for name tags and HUD panels.
PLAYER_COLORS = [(255, 120, 150), (110, 180, 255), (140, 220, 120), (255, 200, 90)]

# The most impressive one that fits is shown under the combo counter.
COMBO_WORDS = ((40, "SOULMATES!"), (25, "Head over heels!"), (15, "Lovestruck!"), (8, "Smitten!"), (0, "Flirting"))

PANEL_SIZE = (228, 70)
HURT_FLASH = 0.35        # seconds a panel (and, playing solo, the screen's edge) glows red
LIVES_FLASH = 1.2        # seconds the lives counter stays big after losing one
HELP_TIME = 8.0          # seconds the "how to pause" reminder shows at the start of a level
EMPTY = (74, 74, 88)


class Hud:
    def __init__(self, play: PlayScene):
        self.play = play
        self.age = 0.0
        self.shown_boss_hp = 0.0      # the pale part of the boss bar, catching up slowly
        self.hurt = [0.0] * len(play.party)   # seconds of red glow left, per player
        self.lives_timer = 0.0
        self._last_hp = [hero.hp for hero in play.world.heroes]
        self._last_falls = play.world.falls

    # --- Noticing changes ----------------------------------------------------
    def update(self, dt: float) -> None:
        world = self.play.world
        self.age += dt
        self.lives_timer = max(0.0, self.lives_timer - dt)
        if world.falls > self._last_falls:
            self.lives_timer = LIVES_FLASH
        self._last_falls = world.falls
        for i, hero in enumerate(world.heroes):
            self.hurt[i] = max(0.0, self.hurt[i] - dt)
            if hero.hp < self._last_hp[i]:
                self.hurt[i] = HURT_FLASH
            self._last_hp[i] = hero.hp
        # The pale part of the boss bar waits, then drains, so big hits look big.
        hp = world.boss.hp if world.boss is not None else 0
        self.shown_boss_hp = max(hp, self.shown_boss_hp + (hp - self.shown_boss_hp) * min(1.0, 3 * dt))

    # --- Drawing ---------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        play, world = self.play, self.play.world
        if len(play.party) == 1 and self.hurt[0] > 0:
            edge = _red_edge()
            edge.set_alpha(round(150 * self.hurt[0] / HURT_FLASH))
            surface.blit(edge, (0, 0))
        if len(play.party) > 1:
            self._draw_name_tags(surface)
        for n in range(len(world.heroes)):
            self._draw_player(surface, n)
        self._draw_team(surface)
        if play.endless:
            self._draw_waves(surface)
        if world.boss is not None and world.boss_fight:
            self._draw_boss_bar(surface, world.boss)
        elif world.gate is not None and not world.boss_defeated:
            self._draw_progress(surface)
        self._draw_help(surface)
        if play.touch_player is not None:
            self._draw_touch_buttons(surface, play.touch_player)
        self._draw_headline(surface)

    def _draw_touch_buttons(self, surface: pygame.Surface, player: int) -> None:
        pad = self.play.touch
        if pad.showing:   # not behind the pause menu
            touch.draw(surface, self.play.touch_held, self.play.world.heroes[player].special_ready, pad.crowded)

    def _draw_name_tags(self, surface: pygame.Surface) -> None:
        """"P2" over each head, so players find themselves."""
        world = self.play.world
        for n, hero in enumerate(world.heroes):
            if n not in world.out:
                head = world.camera.apply(hero.rect).midtop
                shadowed(surface, f"P{n + 1}", 22, PLAYER_COLORS[n], center=(head[0], head[1] - 14))

    def _draw_player(self, surface: pygame.Surface, n: int) -> None:
        """Name, health and superpower meter for one player."""
        play, hero = self.play, self.play.world.heroes[n]
        d, solo, out = hero.hero_def, len(play.party) == 1, n in play.world.out
        box = pygame.Rect((10 + n * (PANEL_SIZE[0] + 8), 8), PANEL_SIZE)
        panel(surface, box, (120, 20, 40) if self.hurt[n] > 0 else (14, 14, 24))
        chip = pygame.Rect(box.x + 8, box.y + 9, 14, 14)  # stands in for a portrait
        pygame.draw.rect(surface, d.color if not out else EMPTY, chip, border_radius=4)
        x = box.x + 28
        name = d.name if solo else f"P{n + 1} {d.name}"
        surface.blit(art.text(name, 24, DISABLED if out else TEXT if solo else PLAYER_COLORS[n]), (x, box.y + 8))
        if out:
            surface.blit(art.text("Back at the next checkpoint" if not play.endless else "Back after the next boss",
                                  20, DIM), (box.x + 8, box.y + 36))
            return

        # Hearts, right-aligned. The last one throbs: time to be careful.
        for i in range(d.max_hp):
            size = 6
            if hero.hp == 1 and i == 0:
                size += round(1 + math.sin(self.age * 9))
            full = i < hero.hp
            center = (box.right - 14 - (d.max_hp - 1 - i) * 17, box.y + 15)
            draw_heart(surface, center, size, (DANGER if hero.hp == 1 else LOVE) if full else EMPTY)

        bar = pygame.Rect(box.x + 8, box.y + 31, box.width - 16, 8)
        pygame.draw.rect(surface, (58, 58, 72), bar, border_radius=4)
        ready = hero.special_ready
        fill = pygame.Rect(bar.topleft, (round(bar.width * hero.special_meter), bar.height))
        pygame.draw.rect(surface, HIGHLIGHT if ready else (200, 170, 90), fill, border_radius=4)
        x = box.x + 8
        if ready:  # say which button, right when it matters
            cap = keycap(play.button_names(n)["special"])
            surface.blit(cap, cap.get_rect(midleft=(x, box.y + 55)))
            x += cap.get_width() + 6
        label = art.text(d.superpower + ("!" if ready else ""), 20, HIGHLIGHT if ready else DIM)
        surface.blit(label, label.get_rect(midleft=(x, box.y + 55)))

    def _draw_team(self, surface: pygame.Surface) -> None:
        """Lives and stray letters, in the top right corner."""
        world = self.play.world
        top = 86 if len(world.heroes) == 4 else 8   # four player panels fill the top row
        notes = len(world.level.notes)
        box = pygame.Rect(settings.SCREEN_WIDTH - 118, top, 108, 58 if notes else 34)
        panel(surface, box, (120, 20, 40) if self.lives_timer > 0 else (14, 14, 24))
        big = self.lives_timer > LIVES_FLASH - 0.3
        lives = art.text(f"Lives {world.lives}", 32 if big else 26, DANGER if world.lives == 0 else LOVE)
        surface.blit(lives, lives.get_rect(center=(box.centerx, box.top + 18)))
        for i in range(notes):  # one envelope per stray letter
            spot = pygame.Rect(0, 0, 22, 15)
            spot.center = (round(box.centerx + (i - (notes - 1) / 2) * 28), box.top + 43)
            if i < len(world.notes_found):
                draw_envelope(surface, spot)
            else:
                pygame.draw.rect(surface, DISABLED, spot, 1, border_radius=3)
        self._draw_combo(surface, box.right, box.bottom + 8)

    def _draw_combo(self, surface: pygame.Surface, right: int, y: int) -> None:
        combo, timer = self.play.world.combo, self.play.world.combo_timer
        if combo < 3:
            return
        word = next(word for least, word in COMBO_WORDS if combo >= least)
        color = HIGHLIGHT if combo >= 10 else (230, 220, 235)
        fresh = timer > settings.COMBO_TIME - 0.08   # a little bigger right after each hit
        shadowed(surface, f"{combo} hits", 38 if fresh else 34, color, topright=(right, y))
        shadowed(surface, word, 24, color, topright=(right, y + 26))
        left = round(80 * max(0.0, timer) / settings.COMBO_TIME)
        pygame.draw.rect(surface, color, (right - left, y + 46, left, 3))

    def _draw_waves(self, surface: pygame.Surface) -> None:
        world, director = self.play.world, self.play.world.waves
        x = settings.SCREEN_WIDTH // 2
        y = 28 if len(self.play.party) == 1 else 104   # under the player panels
        if director.wave:
            shadowed(surface, f"Wave {director.wave}", 36, TEXT, center=(x, y))
        if director.state != "rest":
            left = len(world.enemies) + len(director.queue) + director.arriving
            if world.boss is None and left:
                shadowed(surface, f"{left} left", 24, DIM, center=(x, y + 25))
        elif self.play.intro_timer <= 0:
            coming = director.wave + 1
            shadowed(surface, "Breathe." if director.wave else "Get ready!", 44, (170, 230, 200), center=(x, 180))
            line = f"Wave {coming} in {max(1, math.ceil(director.timer))}"
            if coming % waves.BOSS_EVERY == 0:
                line = f"Wave {coming}: something familiar is coming..."
            shadowed(surface, line, 28, TEXT, center=(x, 216))

    def _draw_boss_bar(self, surface: pygame.Surface, boss) -> None:
        # Between the thumbs there is a little less room.
        bar = pygame.Rect(0, 0, 460 if self.play.touch_player is None else 370, 16)
        bar.center = (settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT - 34)
        panel(surface, pygame.Rect(bar.x - 12, bar.y - 30, bar.width + 24, 56), alpha=190)
        pygame.draw.rect(surface, (58, 58, 72), bar, border_radius=4)
        for hp, color in ((self.shown_boss_hp, (240, 230, 220)), (boss.hp, boss.BAR_COLOR)):
            width = round(bar.width * max(0.0, min(1.0, hp / boss.MAX_HP)))
            pygame.draw.rect(surface, color, (*bar.topleft, width, bar.height), border_radius=4)
        # Every boss changes its tune at half health: mark where that is.
        pygame.draw.line(surface, (14, 14, 24), (bar.centerx, bar.top), (bar.centerx, bar.bottom - 1), 3)
        name = art.text(boss.NAME, 24, TEXT)
        surface.blit(name, name.get_rect(center=(bar.centerx, bar.top - 14)))

    def _draw_progress(self, surface: pygame.Surface) -> None:
        """A little map: the heroes, the checkpoints and the boss's gate."""
        world = self.play.world
        line = pygame.Rect(0, 0, 260, 4)
        line.center = (settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT - 18)
        panel(surface, line.inflate(44, 20))
        pygame.draw.rect(surface, (90, 90, 106), line, border_radius=2)

        def spot(x: float) -> int:
            return round(line.left + line.width * max(0.0, min(1.0, x / world.gate.left)))

        for i, flag in enumerate(world.level.checkpoints):
            if flag.centerx < world.gate.left:
                x, color = spot(flag.centerx), LOVE if i in world.reached_checkpoints else DISABLED
                pygame.draw.line(surface, color, (x, line.centery + 5), (x, line.centery - 8), 2)
                pygame.draw.polygon(surface, color, [(x, line.centery - 8), (x + 7, line.centery - 5), (x, line.centery - 2)])
        pygame.draw.circle(surface, DANGER, (line.right + 8, line.centery), 7)          # the boss: a face
        for eye in (5, 11):
            pygame.draw.circle(surface, (30, 20, 30), (line.right + eye, line.centery - 1), 1)
        for n, hero in reversed(list(enumerate(world.heroes))):
            if n not in world.out:
                color = hero.hero_def.color if len(world.heroes) == 1 else PLAYER_COLORS[n]
                pygame.draw.circle(surface, (14, 14, 24), (spot(hero.position.x), line.centery), 7)
                pygame.draw.circle(surface, color, (spot(hero.position.x), line.centery), 5)

    def _draw_help(self, surface: pygame.Surface) -> None:
        """How to pause: only for the first seconds, then it gets out of the way."""
        y = settings.SCREEN_HEIGHT - 18
        if self.play.world.show_debug:
            keys = "F1 hitboxes   F2 next level"
            if len(self.play.party) == 1:
                keys += "   1-4 hero   R restart"
            shadowed(surface, keys, 20, DIM, midleft=(14, y))
        elif self.age < HELP_TIME and self.play.touch_player is None:   # touch has a pause button
            cap = keycap(self.play.button_names(0)["pause"])
            shadowed(surface, "Pause", 22, DIM, midleft=(surface.blit(cap, cap.get_rect(midleft=(14, y))).right + 6, y))

    def _draw_headline(self, surface: pygame.Surface) -> None:
        """The big words in the middle. Never more than one at a time."""
        play, boss = self.play, self.play.world.boss
        x = settings.SCREEN_WIDTH // 2
        if play.world.boss_defeated and boss is not None:
            for i, line in enumerate(boss.DEFEAT_LINES):
                shadowed(surface, line, 34, (255, 230, 140), center=(x, 200 + i * 36))
        elif play.banner_timer > 0 and boss is not None:
            shadowed(surface, boss.NAME.upper(), 72, boss.BANNER_COLOR, center=(x, 180))
            shadowed(surface, boss.SUBTITLE, 32, TEXT, center=(x, 230))
        elif play.intro_timer > 0:
            self._draw_level_intro(surface)

    def _draw_level_intro(self, surface: pygame.Surface) -> None:
        """The level's name and tagline slide in at the start, then fade."""
        play = self.play
        age = play.INTRO_TIME - play.intro_timer
        slide = round(60 * max(0.0, 1 - age / 0.35) ** 2)
        alpha = round(255 * min(1.0, play.intro_timer / 0.5))
        for line, size, color, y, side in (
            (play.info.name, 60, HIGHLIGHT, 190, -1),
            (play.info.intro, 28, TEXT, 236, 1),
        ):
            image = art.text(line, size, color).copy()
            image.set_alpha(alpha)
            surface.blit(image, image.get_rect(center=(settings.SCREEN_WIDTH // 2 + side * slide, y)))


@lru_cache(maxsize=1)
def _red_edge() -> pygame.Surface:
    """A red glow around the edge of the screen. Made once, at 1/20 size, then
    scaled up smoothly, which blurs it for free."""
    small = pygame.Surface((settings.SCREEN_WIDTH // 20, settings.SCREEN_HEIGHT // 20), pygame.SRCALPHA)
    for i, alpha in enumerate((230, 130, 60, 20)):
        pygame.draw.rect(small, (220, 30, 60, alpha), small.get_rect().inflate(-2 * i, -2 * i), 1)
    return pygame.transform.smoothscale(small, (settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
