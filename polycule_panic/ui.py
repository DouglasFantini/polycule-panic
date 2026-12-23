"""The building blocks every menu and the HUD share.

One look, one behaviour: if a colour, a panel or a button prompt should
change, change it here and every screen follows.

    center, shadowed    draw text
    wrap                split a sentence so it fits a width in pixels
    panel               a see-through box that keeps text readable on any level
    keycap              a drawn key or gamepad button: [Z], [A], an arrow
    Menu                a list of choices, driven by keys, gamepads or the mouse
    Footer              the row of button prompts along the bottom
                        (on a touch screen: real buttons to tap)

All placeholder shapes, ready to be swapped for real UI art.
"""

from __future__ import annotations

from functools import lru_cache

import pygame

from polycule_panic import art, audio, settings
from polycule_panic.input import ARROWS_NAMES, ActionState, InputDevice, InputManager, Pointer, confirmed

Color = tuple[int, int, int]

# --- Colours that mean something, the same everywhere ---------------------------
TEXT = settings.TEXT_COLOR
DIM = (184, 184, 198)          # less important, still easy to read
DISABLED = (140, 140, 155)     # not available right now
HIGHLIGHT = (255, 225, 140)    # where the cursor is, and good news
LOVE = (255, 150, 170)         # letters, lives and medals
READY = (150, 230, 150)        # can be bought, ready to go
DANGER = (255, 120, 120)       # can't be undone, or about to go wrong
FOOTER_Y = 518
TOUCH_BUTTON_H = 44            # how tall buttons are when a finger has to hit them


def center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> pygame.Rect:
    return surface.blit(image, image.get_rect(center=(x, y)))


def shadowed(surface: pygame.Surface, message: str, size: int, color: Color, **anchor) -> pygame.Rect:
    """Text with a dark edge, for text drawn straight on top of a level.

    `anchor` is any pygame rect corner: topright=(900, 12), center=(480, 60)...
    """
    image = art.text(message, size, color)
    rect = image.get_rect(**anchor)
    surface.blit(art.text(message, size, (12, 12, 20)), rect.move(2, 2))
    return surface.blit(image, rect)


def wrap(message: str, size: int, width: int) -> list[str]:
    """Split a sentence into lines that are at most `width` pixels wide."""
    lines, line = [], ""
    for word in message.split():
        longer = f"{line} {word}".strip()
        if line and art.text(longer, size, TEXT).get_width() > width:
            lines.append(line)
            line = word
        else:
            line = longer
    return lines + [line] if line else lines


@lru_cache(maxsize=64)
def _panel_image(size: tuple[int, int], color: Color, alpha: int) -> pygame.Surface:
    image = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(image, (*color, alpha), image.get_rect(), border_radius=10)
    return image


def panel(surface: pygame.Surface, rect: pygame.Rect, color: Color = (14, 14, 24), alpha: int = 165) -> None:
    surface.blit(_panel_image(rect.size, color, alpha), rect)


# --- Button prompts --------------------------------------------------------------
_TRIANGLES = {  # corners of an arrow inside a 10x10 square
    "Up": ((0, 8), (5, 1), (10, 8)),
    "Down": ((0, 2), (5, 9), (10, 2)),
    "Left": ((8, 0), (1, 5), (8, 10)),
    "Right": ((2, 0), (9, 5), (2, 10)),
}


@lru_cache(maxsize=64)
def keycap(name: str) -> pygame.Surface:
    """A little drawn key. `name` is what is printed on it ("Up" etc. draw an arrow)."""
    letters = None if name in _TRIANGLES else art.text(name, 20, (30, 30, 42))
    image = pygame.Surface((24 if letters is None else max(24, letters.get_width() + 14), 24), pygame.SRCALPHA)
    pygame.draw.rect(image, (150, 150, 168), image.get_rect(), border_radius=6)               # the key's side
    pygame.draw.rect(image, (236, 236, 244), (0, 0, image.get_width(), 21), border_radius=6)  # and its top
    if letters is None:
        pygame.draw.polygon(image, (30, 30, 42), [(x + 7, y + 5) for x, y in _TRIANGLES[name]])
    else:
        image.blit(letters, letters.get_rect(center=(image.get_width() // 2, 11)))
    return image


class Footer:
    """The row of prompts along the bottom of a screen: [Up][Down] Choose  [Z] Pick.

    It shows the buttons of whatever was used last, so nobody has to
    translate. Clicking a prompt does what it says.

    Each hint is (actions, label). With one action the prompt can be clicked.

    On a touch screen there are no keys to name. You tap things directly, so
    only the prompts that DO something stay, drawn as buttons for a finger.
    """

    def __init__(self, *hints: tuple[tuple[str, ...], str]):
        self.hints = hints
        self.names = ARROWS_NAMES
        self.touch = False
        self._rects: list[tuple[pygame.Rect, str]] = []

    def update(self, inputs: InputManager, device: InputDevice | None = None) -> None:
        """Call first in a scene's update. A click counts as pressing that button
        (on `device`, for screens where it matters who pressed)."""
        self.names = inputs.last_device.button_names
        self.touch = inputs.last_device is inputs.touch
        for rect, action in self._rects:
            if inputs.pointer.clicked_on(rect):
                inputs.press(action, device)

    def draw(self, surface: pygame.Surface, y: int = FOOTER_Y) -> None:
        self._rects = []
        if self.touch:
            self._draw_touch(surface)
            return
        parts = [([keycap(self.names[a]) for a in actions], art.text(label, 22, DIM)) for actions, label in self.hints]
        widths = [sum(cap.get_width() + 4 for cap in caps) + 4 + label.get_width() for caps, label in parts]
        x = (settings.SCREEN_WIDTH - sum(widths) - 28 * (len(parts) - 1)) // 2
        for (caps, label), width, (actions, _) in zip(parts, widths, self.hints):
            if len(actions) == 1:
                self._rects.append((pygame.Rect(x - 6, y - 16, width + 12, 32), actions[0]))
            for cap in caps:
                surface.blit(cap, cap.get_rect(midleft=(x, y)))
                x += cap.get_width() + 4
            surface.blit(label, label.get_rect(midleft=(x + 4, y + 1)))
            x += 4 + label.get_width() + 28

    def _draw_touch(self, surface: pygame.Surface) -> None:
        hints = [(actions[0], label) for actions, label in self.hints
                 if len(actions) == 1 and (actions, label) != TAP_IT]
        labels = [art.text(label, 28, TEXT) for _, label in hints]
        widths = [max(130, label.get_width() + 48) for label in labels]
        x = (settings.SCREEN_WIDTH - sum(widths) - 24 * (len(hints) - 1)) // 2
        for (action, _), label, width in zip(hints, labels, widths):
            box = pygame.Rect(x, settings.SCREEN_HEIGHT - TOUCH_BUTTON_H - 4, width, TOUCH_BUTTON_H)
            panel(surface, box, (78, 70, 104), 235)
            pygame.draw.rect(surface, HIGHLIGHT if action == "confirm" else DIM, box, 2, border_radius=10)
            center(surface, label, box.centerx, box.centery + 1)
            self._rects.append((box.inflate(20, 12), action))
            x += width + 24


TAP_IT = (("confirm",), "Pick")   # with a finger you just tap the thing itself
PICK = (("up", "down"), "Choose"), TAP_IT   # what most menus need
BACK = (("back",), "Back")


# --- Menus -------------------------------------------------------------------------
class Menu:
    """A vertical list of options with a cursor.

    Anyone can move it with up/down (keyboard or any gamepad) and pick with
    jump, attack or Enter. The mouse works too: point, then click.
    `notes` holds one line of explanation per option, shown by draw_note().
    """

    def __init__(self, options: list[str], notes: dict[str, str] | None = None, selected: str | None = None):
        self.options = options
        self.notes = notes or {}
        self.selected = options.index(selected) if selected in options else 0
        self.rects: list[pygame.Rect] = []   # where each option was last drawn

    @property
    def current(self) -> str:
        return self.options[self.selected]

    def update(self, actions: ActionState, pointer: Pointer | None = None) -> str | None:
        """Move the cursor. Returns the option picked this frame, if any."""
        before = self.selected
        if "up" in actions.pressed:
            self.selected = (self.selected - 1) % len(self.options)
        if "down" in actions.pressed:
            self.selected = (self.selected + 1) % len(self.options)
        clicked = False
        if pointer is not None:
            for i, rect in enumerate(self.rects):
                if rect.collidepoint(pointer.pos) and (pointer.moved or pointer.clicked):
                    self.selected = i
                    clicked = pointer.clicked
        if self.selected != before:
            audio.play("menu_move")
        if confirmed(actions) or clicked:
            audio.play("menu_select")
            return self.current
        return None

    def draw(self, surface: pygame.Surface, x: int, y: int, spacing: int = 42, width: int = 330) -> None:
        self.rects = []
        for i, option in enumerate(self.options):
            chosen = i == self.selected
            box = pygame.Rect(0, 0, width, spacing - 4)
            box.center = (x, y + i * spacing)
            self.rects.append(box)
            if chosen:
                draw_cursor(surface, box)
            center(surface, art.text(option, 34, HIGHLIGHT if chosen else TEXT), x, box.centery + 1)

    def draw_note(self, surface: pygame.Surface, x: int, y: int) -> None:
        note = self.notes.get(self.current)
        if note:
            center(surface, art.text(note, 24, DIM), x, y)


def draw_cursor(surface: pygame.Surface, box: pygame.Rect) -> None:
    """How "you are here" looks in every list: a lit box, so it never relies on colour alone."""
    panel(surface, box, (120, 90, 120), 150)
    pygame.draw.rect(surface, HIGHLIGHT, box, 2, border_radius=10)
