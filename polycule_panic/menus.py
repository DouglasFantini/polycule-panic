"""Menu screens: title, options, controls, pause and game over.

All placeholder UI: plain text and boxes until the real art arrives.

A Menu is a list of choices. Anyone can move the cursor with up/down
(keyboard or any gamepad) and pick with jump/attack. That way menus never
care which player is pressing.
"""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, backdrop, options, save, settings
from polycule_panic.campaign import LEVELS
from polycule_panic.input import CONFIRM, ActionState, InputManager, confirmed

if TYPE_CHECKING:
    from polycule_panic.scenes import Player, PlayScene, Scene
    from polycule_panic.world import Bookmark

IS_WEB = sys.platform == "emscripten"
DIM = (180, 180, 190)
HIGHLIGHT = (255, 225, 140)
TITLE_BACKGROUND = (44, 30, 52)


class Menu:
    """A vertical list of options with a cursor."""

    def __init__(self, options: list[str]):
        self.options = options
        self.selected = 0

    def update(self, actions: ActionState) -> str | None:
        """Move the cursor. Returns the option picked this frame, if any."""
        if "up" in actions.pressed:
            self.selected = (self.selected - 1) % len(self.options)
            audio.play("menu_move")
        if "down" in actions.pressed:
            self.selected = (self.selected + 1) % len(self.options)
            audio.play("menu_move")
        if confirmed(actions):
            audio.play("menu_select")
            return self.options[self.selected]
        return None

    def draw(self, surface: pygame.Surface, x: int, y: int, spacing: int = 48) -> None:
        for i, option in enumerate(self.options):
            chosen = i == self.selected
            label = f"> {option} <" if chosen else option
            color = HIGHLIGHT if chosen else settings.TEXT_COLOR
            center(surface, art.text(label, 40 if chosen else 36, color), x, y + i * spacing)


class TitleScene:
    """The first screen."""

    def __init__(self) -> None:
        choices = ["Play", "Endless Panic", "Upgrades", "Options", "Controls"]
        if not IS_WEB:  # a browser tab can't quit itself
            choices.append("Quit")
        self.menu = Menu(choices)
        self.time = 0.0
        self.quit = False  # Game watches this
        audio.play_music("title")

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene

        self.time += dt
        choice = self.menu.update(inputs.any)
        if choice == "Play" or (choice is None and "pause" in inputs.any.pressed and "back" not in inputs.any.pressed):
            return HeroSelectScene(inputs)
        if choice == "Endless Panic":
            return HeroSelectScene(inputs, endless=True)
        if choice == "Options":
            return OptionsScene()
        if choice == "Upgrades":
            from polycule_panic.upgrade_screen import UpgradeScene

            return UpgradeScene()
        if choice == "Controls":
            return ControlsScene()
        if choice == "Quit":
            self.quit = True
        return None

    def draw(self, surface: pygame.Surface) -> None:
        backdrop.draw(surface, "hearts", TITLE_BACKGROUND, self.time * 60)
        w = settings.SCREEN_WIDTH
        # A gentle bob so the title screen doesn't look frozen.
        bob = round(6 * math.sin(self.time * 2))
        center(surface, art.text(settings.TITLE, 96, (90, 40, 70)), w // 2 + 4, 112 + bob)
        center(surface, art.text(settings.TITLE, 96, (255, 140, 170)), w // 2, 108 + bob)
        center(surface, art.text("Four adventurers. One heart-shaped quest.", 30, DIM), w // 2, 172)
        cleared = sum(1 for info in LEVELS if save.progress().cleared.get(info.file))
        if cleared:
            done = cleared == len(LEVELS)
            line = "Story complete! <3" if done else f"Levels cleared: {cleared} / {len(LEVELS)}"
            center(surface, art.text(line, 24, (255, 150, 170)), w // 2, 202)
        self.menu.draw(surface, w // 2, 250, spacing=42)
        hint = "Up/Down to choose   Z, Space or gamepad A to pick"
        center(surface, art.text(hint, 22, DIM), w // 2, 514)


class OptionsScene:
    """Volumes and screen shake (left/right), full screen, and erasing the save."""

    SLIDERS = {"Sound effects": "sfx", "Music": "music", "Screen shake": "shake"}

    def __init__(self) -> None:
        rows = [*self.SLIDERS]
        if not IS_WEB:
            rows.append("Full screen")
        self.menu = Menu([*rows, "Erase progress", "Back"])
        self.sure = False      # "Erase progress" has to be picked twice
        self.message = ""

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        actions = inputs.any
        if actions.pressed & {"back", "pause"}:
            return self._leave()
        before = self.menu.selected
        row = self.menu.options[before]
        step = ("right" in actions.pressed) - ("left" in actions.pressed)
        if row in self.SLIDERS and step:
            options.change(self.SLIDERS[row], step)
            audio.play("menu_move")
        choice = self.menu.update(actions)
        if self.menu.selected != before:
            self.sure, self.message = False, ""
        if choice == "Back":
            return self._leave()
        if choice == "Full screen":
            pygame.display.toggle_fullscreen()
        if choice == "Erase progress":
            if self.sure:
                save.reset()
                self.message = "Done. A fresh start."
            else:
                self.message = "Letters, upgrades, medals and levels will be gone. Pick again to erase."
            self.sure = not self.sure
        return None

    def _leave(self) -> Scene:
        save.write()
        audio.play("menu_back")
        return TitleScene()

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Options", 64, settings.TEXT_COLOR), w // 2, 70)
        for i, row in enumerate(self.menu.options):
            y = 150 + i * 50
            color = HIGHLIGHT if i == self.menu.selected else settings.TEXT_COLOR
            if row not in self.SLIDERS:
                center(surface, art.text(row, 36, color), w // 2, y)
                continue
            label = art.text(row, 36, color)
            surface.blit(label, label.get_rect(midright=(w // 2 - 30, y)))
            value = options.get(self.SLIDERS[row])
            for n in range(options.STEPS):
                box = pygame.Rect(w // 2 + 10 + n * 24, y - 11, 18, 22)
                pygame.draw.rect(surface, color if n < value else (70, 74, 86), box, border_radius=4)
        center(surface, art.text(self.message, 24, (255, 150, 170)), w // 2, 462)
        hint = "Up/Down to choose   Left/Right to change   Jump to pick   Back to leave"
        center(surface, art.text(hint, 22, DIM), w // 2, 508)


class ControlsScene:
    LINES = [
        ("", "Keyboard (arrows)", "Keyboard (WASD)", "Gamepad"),
        ("Move", "Arrows", "W A S D", "Stick / D-pad"),
        ("Jump", "Z / Space", "J", "A"),
        ("Attack", "X", "K", "X / B"),
        ("Superpower", "C", "L", "Y / RB"),
        ("Dodge dash", "V", "I", "LB / RT"),
        ("Pause", "Enter / Esc", "Tab / Esc", "Start"),
        ("Mute", "M", "M", ""),
    ]

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        if inputs.any.pressed & (CONFIRM | {"back", "pause"}):
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Controls", 64, settings.TEXT_COLOR), w // 2, 62)
        columns = [130, 330, 540, 760]
        for row, line in enumerate(self.LINES):
            color = HIGHLIGHT if row == 0 else settings.TEXT_COLOR
            for col, cell in enumerate(line):
                center(surface, art.text(cell, 28, DIM if col == 0 else color), columns[col], 124 + row * 34)
        notes = [
            "Up to 4 players: two can share the keyboard, plus one per gamepad.",
            "Playing alone on the keyboard? Both layouts work for you.",
            "Dash through danger. Swing at shots to bat them back.",
            "Testing keys: F1 shows hitboxes, F2 skips a level. Solo: 1-4 swaps hero, R restarts.",
        ]
        for i, note in enumerate(notes):
            center(surface, art.text(note, 24, DIM), w // 2, 402 + i * 26)
        center(surface, art.text("Press any button to go back", 22, DIM), w // 2, 515)


class PauseScene:
    """Freezes the level and draws a menu on top of it."""

    def __init__(self, play: PlayScene, reason: str = ""):
        self.play = play
        self.reason = reason
        audio.play("pause")
        self.menu = Menu(["Resume", "Restart level", "Change heroes", "Title screen"])

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene, PlayScene

        if inputs.any.pressed & {"pause", "back"}:
            audio.play("pause")
            return self.play
        choice = self.menu.update(inputs.any)
        if choice == "Resume":
            return self.play
        if choice == "Restart level":
            return PlayScene(self.play.party, self.play.level_name)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.play.party, self.play.level_name, endless=self.play.endless)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        self.play.draw(surface)
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((10, 10, 20, 170))
        surface.blit(shade, (0, 0))
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Paused", 72, settings.TEXT_COLOR), w // 2, 140)
        if self.reason:
            center(surface, art.text(self.reason, 26, HIGHLIGHT), w // 2, 195)
        self.menu.draw(surface, w // 2, 240)


class GameOverScene:
    """Out of lives. With a bookmark (a checkpoint was reached), the team can
    carry on from there instead of starting the level over."""

    def __init__(self, party: list[Player], level_name: str, falls: int, bookmark: Bookmark | None = None):
        self.bookmark = bookmark
        self.party = party
        self.level_name = level_name
        self.falls = falls
        audio.play("game_over")
        audio.stop_music(fade_ms=1000)
        choices = ["Try again", "Change heroes", "Title screen"]
        if bookmark is not None:
            choices.insert(0, "Continue from checkpoint")
        self.menu = Menu(choices)
        self.wait = 0.8  # ignore button mashing from the fight for a moment

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene, PlayScene

        self.wait -= dt
        if self.wait > 0:
            return None
        choice = self.menu.update(inputs.any)
        if choice == "Continue from checkpoint":
            return PlayScene(self.party, self.level_name, bookmark=self.bookmark)
        if choice == "Try again":
            return PlayScene(self.party, self.level_name)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.party, self.level_name)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((28, 20, 30))
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Heartbroken...", 80, (230, 110, 140)), w // 2, 130)
        message = "The team ran out of lives." if len(self.party) > 1 else "You ran out of lives."
        center(surface, art.text(message, 32, settings.TEXT_COLOR), w // 2, 200)
        center(surface, art.text("Love is worth another try.", 28, DIM), w // 2, 240)
        self.menu.draw(surface, w // 2, 320)


def center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))
