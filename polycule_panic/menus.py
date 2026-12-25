"""Menu screens: title, options, controls, pause and game over.

All placeholder UI: plain text and boxes until the real art arrives. The
shared parts (the Menu list, button prompts, colours) live in ui.py.
"""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, backdrop, options, save, settings, upgrades, version
from polycule_panic.campaign import levels
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.input import CONFIRM, InputManager, wants_back
from polycule_panic.ui import (
    BACK, DANGER, DIM, HIGHLIGHT, LOVE, PICK, READY, TEXT, Footer, Menu, center, draw_cursor, keycap, panel,
)

if TYPE_CHECKING:
    from polycule_panic.scenes import Player, PlayScene, Scene
    from polycule_panic.world import Bookmark

IS_WEB = sys.platform == "emscripten"
TITLE_BACKGROUND = (44, 30, 52)


class TitleScene:
    """The first screen. `selected` is where the cursor starts.

    The "Mode" row flips between the standard and the expanded game (pick it,
    or press left/right on it). Play and Endless Panic then start that one.
    """

    MODES = ("Mode: Standard", "Mode: Expanded")
    PLAY_NOTES = (
        "The story: four levels, four bosses, one to four players",
        "The longer story: ten levels, ten bosses, one to four players",
    )
    MODE_NOTES = (
        "The original game. Pick to switch to Expanded: more levels, enemies and bosses",
        "Ten levels, new enemies, bosses and rules. Pick to switch back to Standard",
    )
    NOTES = {
        "Play": PLAY_NOTES[0],
        "Endless Panic": "One arena, wave after wave. How long can you last?",
        "Upgrades": "Spend love letters on weapons and superpowers",
        "Options": "Volume and screen shake",
        "Controls": "Every button, for keyboard, gamepad and touch",
    }

    def __init__(self, selected: str = "Play") -> None:
        choices = [*self.NOTES]
        choices.insert(2, self.MODES[0])
        if not IS_WEB:  # a browser tab can't quit itself
            choices.append("Quit")
        self.menu = Menu(choices, dict(self.NOTES), selected)
        self._show_mode()
        self.footer = Footer(*PICK)
        self.version = version.label()
        self.time = 0.0
        self.quit = False  # Game watches this
        audio.play_music("title")

    @property
    def expanded(self) -> bool:
        return options.get("expanded") > 0

    def _show_mode(self) -> None:
        mode = int(self.expanded)
        self.menu.options[2] = self.MODES[mode]
        self.menu.notes.update({"Play": self.PLAY_NOTES[mode], self.MODES[mode]: self.MODE_NOTES[mode]})

    def _switch_mode(self) -> None:
        options.change("expanded", -1 if self.expanded else 1)
        save.write()
        self._show_mode()

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene

        self.time += dt
        self.footer.update(inputs)
        choice = self.menu.update(inputs.any, inputs.pointer)
        if choice is None and "pause" in inputs.any.pressed and "back" not in inputs.any.pressed:
            choice = self.menu.current  # Start on a gamepad picks, too
        if choice is None and self.menu.current in self.MODES and inputs.any.pressed & {"left", "right"}:
            audio.play("menu_move")
            self._switch_mode()
        if choice in self.MODES:
            self._switch_mode()
        if choice == "Play":
            return HeroSelectScene(inputs, expanded=self.expanded)
        if choice == "Endless Panic":
            return HeroSelectScene(inputs, endless=True, expanded=self.expanded)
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
        center(surface, art.text(settings.TITLE, 96, (90, 40, 70)), w // 2 + 4, 102 + bob)
        center(surface, art.text(settings.TITLE, 96, (255, 140, 170)), w // 2, 98 + bob)
        center(surface, art.text("Four adventurers. One heart-shaped quest.", 28, DIM), w // 2, 160)
        story = levels(self.expanded)
        cleared = sum(1 for info in story if save.progress().cleared.get(info.file))
        if cleared:
            done = cleared == len(story)
            line = "Story complete! <3" if done else f"Levels cleared: {cleared} / {len(story)}"
            center(surface, art.text(line, 24, LOVE), w // 2, 190)
        self.menu.draw(surface, w // 2, 226, spacing=38)
        if upgrades.can_buy_something():  # nobody should sit on unspent letters by accident
            row = self.menu.rects[self.menu.options.index("Upgrades")]
            label = art.text("New upgrade available!", 22, READY)
            surface.blit(label, label.get_rect(midleft=(row.right + 14, row.centery)))
        self.menu.draw_note(surface, w // 2, 490)
        self.footer.draw(surface)
        surface.blit(art.text(self.version, 18, DIM), (10, 8))


class OptionsScene:
    """Volumes and screen shake (left/right), full screen, and erasing the save.

    `back_to` is the pause menu when you come from there.
    """

    SLIDERS = {"Sound effects": "sfx", "Music": "music", "Screen shake": "shake"}

    def __init__(self, back_to: Scene | None = None) -> None:
        self.back_to = back_to
        rows = [*self.SLIDERS]
        if not IS_WEB:
            rows.append("Full screen")
        if back_to is None:  # not in the middle of a level
            rows.append("Erase progress")
        self.menu = Menu([*rows, "Back"])
        self.footer = Footer((("up", "down"), "Choose"), (("left", "right"), "Change"), BACK)
        self.pips: dict[str, list[pygame.Rect]] = {}   # where each slider's steps were drawn
        self.sure = False      # "Erase progress" has to be picked twice
        self.message = ""

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.footer.update(inputs)
        actions = inputs.any
        if wants_back(actions):
            return self._leave()
        before = self.menu.selected
        row = self.menu.current
        step = ("right" in actions.pressed) - ("left" in actions.pressed)
        if row in self.SLIDERS and step:
            self._change(row, step)
        for slider, boxes in self.pips.items():
            for n, box in enumerate(boxes):
                if inputs.pointer.clicked_on(box):
                    value = options.get(self.SLIDERS[slider])
                    # Clicking the only lit step switches it off completely.
                    self._change(slider, (0 if value == n + 1 == 1 else n + 1) - value)
        choice = self.menu.update(actions, inputs.pointer)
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

    def _change(self, slider: str, step: int) -> None:
        options.change(self.SLIDERS[slider], step)
        audio.play("menu_move")

    def _leave(self) -> Scene:
        save.write()
        audio.play("menu_back")
        return self.back_to or TitleScene("Options")

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Options", 64, TEXT), w // 2, 66)
        self.menu.rects = []
        for i, row in enumerate(self.menu.options):
            y = 146 + i * 50
            box = pygame.Rect(0, 0, 640, 44)
            box.center = (w // 2, y)
            self.menu.rects.append(box)
            here = i == self.menu.selected
            if here:
                draw_cursor(surface, box)
            color = HIGHLIGHT if here else TEXT
            if row not in self.SLIDERS:
                if row == "Erase progress":
                    color = DANGER
                center(surface, art.text(row, 34, color), w // 2, y + 1)
                continue
            label = art.text(row, 34, color)
            surface.blit(label, label.get_rect(midright=(w // 2 - 60, y + 1)))
            value = options.get(self.SLIDERS[row])
            self.pips[row] = []
            for n in range(options.STEPS):
                pip = pygame.Rect(w // 2 - 30 + n * 24, y - 11, 18, 22)
                pygame.draw.rect(surface, color if n < value else (82, 86, 100), pip, border_radius=4)
                self.pips[row].append(pip.inflate(6, 12))
            amount = art.text(str(value) if value else "off", 24, color)
            surface.blit(amount, amount.get_rect(midleft=(w // 2 + 222, y + 1)))
        message = self.message or ("Sound is muted right now: press M to hear it again" if audio.is_muted() else "")
        center(surface, art.text(message, 24, LOVE), w // 2, 476)
        self.footer.draw(surface)


class ControlsScene:
    COLUMNS = ("Arrow keys", "W A S D", "Gamepad", "Touch")
    # What it does, then the keys for each column.
    ROWS = [
        ("Move", ("Left", "Right"), ("A", "D"), ("Stick", "D-pad"), ("Left", "Right")),
        ("Jump (hold: higher)", ("Z", "Space"), ("J",), ("A",), ("JUMP",)),
        ("Attack", ("X",), ("K",), ("X", "B"), ("HIT",)),
        ("Superpower", ("C",), ("L",), ("Y", "RB"), ("SUPER",)),
        ("Dodge dash", ("V",), ("I",), ("LB", "RT"), ("DASH",)),
        ("Pause", ("Enter", "Esc"), ("Tab", "Esc"), ("Start",), ("PAUSE",)),
        ("Sound on / off", ("M",), ("M",), (), ()),
    ]
    TIPS = [
        "Up to 4 can play: two share the keyboard, plus one per gamepad. Alone? Then every key works for you.",
        "Nothing can hurt you while you dash. Swing at a shot to bat it back.",
    ]

    def __init__(self, back_to: Scene | None = None) -> None:
        self.back_to = back_to
        self.footer = Footer(BACK)

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.footer.update(inputs)
        if inputs.any.pressed & (CONFIRM | {"back", "pause"}):
            audio.play("menu_back")
            return self.back_to or TitleScene("Controls")
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Controls", 64, TEXT), w // 2, 56)
        columns = [366, 536, 704, 856]
        for x, name in zip(columns, self.COLUMNS):
            center(surface, art.text(name, 24, HIGHLIGHT), x, 112)
        for i, (what, *keys) in enumerate(self.ROWS):
            y = 150 + i * 40
            if i % 2 == 0:
                panel(surface, pygame.Rect(40, y - 19, w - 80, 38), (255, 255, 255), 12)
            surface.blit(*_midleft(art.text(what, 28, TEXT), 60, y))
            for x, names in zip(columns, keys):
                caps = [keycap(name) for name in names]
                x -= (sum(cap.get_width() for cap in caps) + 8 * (len(caps) - 1)) // 2
                for cap in caps:
                    surface.blit(*_midleft(cap, x, y))
                    x += cap.get_width() + 8
        for i, tip in enumerate(self.TIPS):
            center(surface, art.text(tip, 22, DIM), w // 2, 446 + i * 26)
        self.footer.draw(surface)


class PauseScene:
    """Freezes the level and draws a menu on top of it."""

    def __init__(self, play: PlayScene, reason: str = ""):
        self.play = play
        self.reason = reason
        audio.play("pause")
        restart = "Restart level"
        self.menu = Menu(
            ["Resume", restart, "Change heroes", "Options", "Controls", "Title screen"],
            {
                restart: "Back to wave 1" if play.endless else "Back to the very start of this level",
                "Change heroes": "Pick a new team, then start over",
                "Title screen": "This run ends here. Letters you own, medals and upgrades are safe.",
            },
        )
        self.footer = Footer(*PICK, (("back",), "Resume"))

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene, PlayScene

        self.footer.update(inputs)
        if wants_back(inputs.any):
            audio.play("pause")
            return self.play
        choice = self.menu.update(inputs.any, inputs.pointer)
        if choice == "Resume":
            return self.play
        if choice == "Restart level":
            return PlayScene(self.play.party, self.play.level_name, expanded=self.play.expanded)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.play.party, self.play.level_name,
                                   endless=self.play.endless, expanded=self.play.expanded)
        if choice == "Options":
            return OptionsScene(back_to=self)
        if choice == "Controls":
            return ControlsScene(back_to=self)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        self.play.draw(surface)
        shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        shade.fill((10, 10, 20, 200))
        surface.blit(shade, (0, 0))
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Paused", 64, TEXT), w // 2, 62)
        subtitle, color = (self.reason, HIGHLIGHT) if self.reason else (self.play.info.name, DIM)
        center(surface, art.text(subtitle, 26, color), w // 2, 106)
        self.menu.draw(surface, w // 2, 156)
        self.menu.draw_note(surface, w // 2, 402)
        if not self.play.endless:
            self._draw_goals(surface)
        self.footer.draw(surface)

    def _draw_goals(self, surface: pygame.Surface) -> None:
        """The three medals of this level, and how you are doing."""
        from polycule_panic.scenes import MEDAL_COLOR, _clock

        world, info = self.play.world, self.play.info
        letters = world.notes_found | set(save.progress().notes.get(info.file, []))
        goals = {
            "steady": ("Nobody falls", world.falls == 0, "so far, so good" if world.falls == 0 else f"{world.falls} so far"),
            "swift": (f"Finish under {_clock(info.par_time)}", world.time <= info.par_time, f"now {_clock(world.time)}"),
            "sweet": ("Find every stray letter", len(letters) >= len(world.level.notes), f"{len(letters)} of {len(world.level.notes)}"),
        }
        for i, (key, (goal, on_track, now)) in enumerate(goals.items()):
            x = settings.SCREEN_WIDTH // 2 + (i - 1) * 270
            box = pygame.Rect(0, 0, 256, 56)
            box.center = (x, 454)
            panel(surface, box, (50, 44, 66), 200)
            draw_heart(surface, (box.left + 26, box.centery - 3), 11, MEDAL_COLOR if on_track else (100, 96, 112))
            surface.blit(*_midleft(art.text(f"{upgrades.MEDALS[key][0]}: {now}", 22, TEXT), box.left + 50, box.top + 19))
            surface.blit(*_midleft(art.text(goal, 20, DIM), box.left + 50, box.top + 39))


class GameOverScene:
    """Out of lives. With a bookmark (a checkpoint was reached), the team can
    carry on from there instead of starting the level over."""

    def __init__(self, party: list[Player], level_name: str, falls: int,
                 bookmark: Bookmark | None = None, expanded: bool = False):
        self.expanded = expanded
        self.bookmark = bookmark
        self.party = party
        self.level_name = level_name
        self.falls = falls
        audio.play("game_over")
        audio.stop_music(fade_ms=1000)
        choices = ["Restart level", "Change heroes", "Title screen"]
        if bookmark is not None:
            choices.insert(0, "Continue from checkpoint")
        self.menu = Menu(choices, {
            "Continue from checkpoint": "Full lives, same clock: your letters come along",
            "Restart level": "From the very start, with a fresh clock",
            "Change heroes": "Pick a new team, then start over",
        })
        self.footer = Footer(*PICK)
        self.wait = 0.8  # ignore button mashing from the fight for a moment

    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.scenes import HeroSelectScene, PlayScene

        self.wait -= dt
        if self.wait > 0:
            return None
        self.footer.update(inputs)
        choice = self.menu.update(inputs.any, inputs.pointer)
        if choice == "Continue from checkpoint":
            return PlayScene(self.party, self.level_name, bookmark=self.bookmark, expanded=self.expanded)
        if choice == "Restart level":
            return PlayScene(self.party, self.level_name, expanded=self.expanded)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.party, self.level_name, expanded=self.expanded)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((28, 20, 30))
        w = settings.SCREEN_WIDTH
        center(surface, art.text("Heartbroken...", 80, (230, 110, 140)), w // 2, 120)
        message = "The team ran out of lives." if len(self.party) > 1 else "You ran out of lives."
        center(surface, art.text(f"{message} Love is worth another try.", 28, TEXT), w // 2, 190)
        self.menu.draw(surface, w // 2, 264, spacing=46, width=360)
        self.menu.draw_note(surface, w // 2, 464)
        self.footer.draw(surface)


def _midleft(image: pygame.Surface, x: int, y: int) -> tuple[pygame.Surface, pygame.Rect]:
    return image, image.get_rect(midleft=(x, y))
