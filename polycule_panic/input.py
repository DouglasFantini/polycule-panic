"""Turns raw keys and gamepad buttons into game *actions* like "jump".

Why: the hero code should never ask "is the Z key down?". It asks
"does this player want to jump?". So remapping keys, adding a gamepad, or
adding players 2-4 only touches this file.

The pieces:
    InputDevice     anything a person can hold: one half of the keyboard,
                    one gamepad, or a touch screen. Each frame it says which
                    actions are held.
    ActionState     what one device did this frame (held / pressed / released).
    Pointer         the mouse (or a finger), for menus only.
    InputManager    reads every device once per frame. Menus use `any`
                    (all devices merged), the game uses `state_for(device)`.

Up to four players: two can share the keyboard (arrows + Z/X/C/V, and
WASD + I/J/K/L), and every gamepad plugged in adds one more. A touch
screen has room for one player.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field

import pygame

from polycule_panic import settings, touch

ACTIONS = ("left", "right", "up", "down", "jump", "attack", "special", "dash", "pause", "back", "confirm")

# --- Keyboard ------------------------------------------------------------------
# Two halves, so two people can share one keyboard. When only one person
# plays on the keyboard they get BOTH halves merged (see SOLO_KEYBOARD).
ARROWS_KEYS: dict[str, tuple[int, ...]] = {
    "left": (pygame.K_LEFT,),
    "right": (pygame.K_RIGHT,),
    "up": (pygame.K_UP,),
    "down": (pygame.K_DOWN,),
    "jump": (pygame.K_z, pygame.K_SPACE),
    "attack": (pygame.K_x,),
    "special": (pygame.K_c,),
    "dash": (pygame.K_v,),
    "pause": (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_p),
    "back": (pygame.K_ESCAPE, pygame.K_BACKSPACE),
    "confirm": (pygame.K_RETURN, pygame.K_KP_ENTER),   # menus only
}
WASD_KEYS: dict[str, tuple[int, ...]] = {
    "left": (pygame.K_a,),
    "right": (pygame.K_d,),
    "up": (pygame.K_w,),
    "down": (pygame.K_s,),
    "jump": (pygame.K_j,),
    "attack": (pygame.K_k,),
    "special": (pygame.K_l,),
    "dash": (pygame.K_i,),
    "pause": (pygame.K_ESCAPE, pygame.K_TAB),
    "back": (pygame.K_ESCAPE,),
}


def merge_bindings(*bindings: dict[str, tuple[int, ...]]) -> dict[str, tuple[int, ...]]:
    merged: dict[str, tuple[int, ...]] = {}
    for b in bindings:
        for action, keys in b.items():
            merged[action] = tuple(dict.fromkeys(merged.get(action, ()) + keys))
    return merged


SOLO_KEYBOARD = merge_bindings(ARROWS_KEYS, WASD_KEYS)

# --- Gamepads ------------------------------------------------------------------
# Button numbers for an Xbox-style pad. Desktop SDL and the browser's
# Gamepad API agree on the face buttons and bumpers, but not on Start
# or the d-pad, so those have a browser version.
IS_WEB = sys.platform == "emscripten"
PAD_A, PAD_B, PAD_X, PAD_Y, PAD_LB, PAD_RB = 0, 1, 2, 3, 4, 5
PAD_BUTTONS: dict[str, tuple[int, ...]] = {
    "jump": (PAD_A,),
    "attack": (PAD_X, PAD_B),
    "special": (PAD_Y, PAD_RB),
    "dash": (PAD_LB, 7) if IS_WEB else (PAD_LB,),  # and the right trigger, see read()
    "back": (PAD_B,),
    "pause": (9,) if IS_WEB else (7,),    # Start
}
WEB_DPAD = {"up": 12, "down": 13, "left": 14, "right": 15}
STICK_DEADZONE = 0.5
RIGHT_TRIGGER_AXIS = 5    # desktop: triggers are axes (-1 resting, 1 squeezed)

# Menus pick with jump, attack or Enter, but B is both "attack" and "back",
# so a press that includes "back" never counts as picking.
CONFIRM = frozenset({"jump", "attack", "confirm"})


def confirmed(actions: ActionState) -> bool:
    """True if this frame's press means "pick this" in a menu."""
    return bool(actions.pressed & CONFIRM) and "back" not in actions.pressed


def wants_back(actions: ActionState) -> bool:
    """True if this frame's press means "leave this menu".

    Enter pauses the game, but inside a menu it picks things instead.
    """
    return "back" in actions.pressed or ("pause" in actions.pressed and "confirm" not in actions.pressed)


def looks_like_gamepad(joystick) -> bool:
    """Skip joysticks that aren't gamepads, like a 3D mouse or a flight stick.

    SDL knows most gamepads by name ("is_controller"). For one it doesn't
    know, we guess: a gamepad has a d-pad and at least 6 buttons.
    """
    name = joystick.get_name().lower()
    if any(word in name for word in ("spacemouse", "3dconnexion", "mouse", "keyboard")):
        return False
    if not IS_WEB:
        try:
            from pygame._sdl2 import controller

            if controller.is_controller(joystick.get_id()):
                return True
        except (ImportError, AttributeError, pygame.error):
            pass
    else:
        return True  # the browser's Gamepad API only lists gamepads
    return joystick.get_numhats() >= 1 and joystick.get_numbuttons() >= 6


# What to call each device's buttons on screen (signposts, button prompts).
_DIRECTIONS = {"up": "Up", "down": "Down", "left": "Left", "right": "Right"}
ARROWS_NAMES = {"jump": "Z", "attack": "X", "special": "C", "dash": "V",
                "confirm": "Enter", "back": "Esc", "pause": "Esc", **_DIRECTIONS}
WASD_NAMES = {"jump": "J", "attack": "K", "special": "L", "dash": "I",
              "confirm": "J", "back": "Esc", "pause": "Esc", "up": "W", "down": "S", "left": "A", "right": "D"}
PAD_NAMES = {"jump": "A", "attack": "X", "special": "Y", "dash": "LB",
             "confirm": "A", "back": "B", "pause": "Start", **_DIRECTIONS}


@dataclass
class ActionState:
    """What one player is doing with the controls during this frame.

    held:     the action's button is down right now
    pressed:  the button went down THIS frame (use for jump, attack)
    released: the button went up THIS frame (use for variable jump height)
    """

    held: set[str] = field(default_factory=set)
    pressed: set[str] = field(default_factory=set)
    released: set[str] = field(default_factory=set)

    @property
    def move_x(self) -> int:
        """-1 for left, +1 for right, 0 for neither (or both)."""
        return ("right" in self.held) - ("left" in self.held)

    def next(self, held: set[str]) -> ActionState:
        """The state for this frame, given last frame's state and what is held now."""
        return ActionState(held=held, pressed=held - self.held, released=self.held - held)


@dataclass
class Pointer:
    """The mouse during this frame, in game pixels."""

    pos: tuple[int, int] = (-1, -1)
    moved: bool = False
    clicked: bool = False   # the left button (or a finger) went down THIS frame

    def clicked_on(self, rect: pygame.Rect) -> bool:
        return self.clicked and rect.collidepoint(self.pos)


class InputDevice:
    """One thing a player holds. Subclasses say which actions are held."""

    name = "device"
    button_names = ARROWS_NAMES

    def read(self, keys) -> set[str]:
        raise NotImplementedError

    @property
    def connected(self) -> bool:
        return True


class KeyboardDevice(InputDevice):
    def __init__(self, name: str, bindings: dict[str, tuple[int, ...]]):
        self.name = name
        self.bindings = bindings
        self.button_names = WASD_NAMES if bindings is WASD_KEYS else ARROWS_NAMES

    def read(self, keys) -> set[str]:
        return {action for action, key_list in self.bindings.items() if any(keys[k] for k in key_list)}


class GamepadDevice(InputDevice):
    button_names = PAD_NAMES

    def __init__(self, joystick: pygame.joystick.JoystickType, number: int = 1):
        self.joystick = joystick
        self.instance_id = joystick.get_instance_id()
        self.guid = joystick.get_guid() if hasattr(joystick, "get_guid") else ""
        self.name = f"Gamepad {number}"
        self._connected = True

    @property
    def connected(self) -> bool:
        return self._connected

    def disconnect(self) -> None:
        self._connected = False

    def reconnect(self, joystick: pygame.joystick.JoystickType) -> None:
        """The same kind of pad was plugged back in: keep this player's slot."""
        self.joystick = joystick
        self.instance_id = joystick.get_instance_id()
        self._connected = True

    def _button(self, index: int) -> bool:
        return index < self.joystick.get_numbuttons() and bool(self.joystick.get_button(index))

    def read(self, keys) -> set[str]:
        if not self._connected:
            return set()
        held = {action for action, buttons in PAD_BUTTONS.items() if any(self._button(b) for b in buttons)}
        # Left stick
        if self.joystick.get_numaxes() >= 2:
            x, y = self.joystick.get_axis(0), self.joystick.get_axis(1)
            if x < -STICK_DEADZONE:
                held.add("left")
            if x > STICK_DEADZONE:
                held.add("right")
            if y < -STICK_DEADZONE:
                held.add("up")
            if y > STICK_DEADZONE:
                held.add("down")
        if not IS_WEB and self.joystick.get_numaxes() > RIGHT_TRIGGER_AXIS:
            if self.joystick.get_axis(RIGHT_TRIGGER_AXIS) > STICK_DEADZONE:
                held.add("dash")
        # D-pad: a "hat" on desktop, four buttons in the browser
        if self.joystick.get_numhats() > 0:
            hx, hy = self.joystick.get_hat(0)
            if hx < 0:
                held.add("left")
            if hx > 0:
                held.add("right")
            if hy > 0:
                held.add("up")
            if hy < 0:
                held.add("down")
        if IS_WEB:
            held |= {action for action, b in WEB_DPAD.items() if self._button(b)}
        return held


class TouchDevice(InputDevice):
    """The on-screen buttons (touch.py has their places and pictures).

    They only exist while `showing` is on, which Game sets for a level played
    by touch. In menus a finger works like the mouse: pygame turns the first
    finger into mouse clicks by itself.
    """

    name = "Touch screen"
    button_names = touch.NAMES

    def __init__(self) -> None:
        self.showing = False
        self.crowded = False    # four players: the pause button moves down
        self.touched = False    # a finger landed since the last read()
        self._fingers: dict[tuple[int, int], tuple[float, float]] = {}   # finger -> where it is
        self._taps: list[tuple[float, float]] = []   # where fingers landed since the last read()

    def handle_event(self, event: pygame.event.Event) -> None:
        finger = (event.touch_id, event.finger_id)
        # pygame gives finger positions from 0 to 1, not in pixels.
        pos = (event.x * settings.SCREEN_WIDTH, event.y * settings.SCREEN_HEIGHT)
        if event.type == pygame.FINGERUP:
            self._fingers.pop(finger, None)
            return
        if event.type == pygame.FINGERDOWN:
            self.touched = True
            self._taps.append(pos)
        self._fingers[finger] = pos

    def show(self, showing: bool, crowded: bool = False) -> None:
        self.showing, self.crowded = showing, crowded

    def let_go(self) -> None:
        """Forget every finger: the game lost the screen and may never hear them lift."""
        self._fingers.clear()
        self._taps.clear()

    def read(self, keys) -> set[str]:
        # A quick tap can land AND lift between two frames. Counting the taps
        # as well makes sure it still presses its button for one frame.
        spots = [*self._fingers.values(), *self._taps]
        self._taps, self.touched = [], False
        if not self.showing:
            return set()
        return {action for spot in spots if (action := touch.button_at(spot, self.crowded))}


def is_phone() -> bool:
    """True in a browser whose main "pointer" is a finger: a phone or a tablet."""
    if not IS_WEB:
        return False
    try:
        import platform  # pygbag replaces this module in the browser

        return bool(platform.window.matchMedia("(pointer: coarse)").matches)
    except AttributeError:
        return False


class InputManager:
    """Reads every device once per frame.

    `any` merges all devices, for menus where whoever presses first wins.
    `state_for(device)` is one device's own state, for the heroes.
    """

    def __init__(self) -> None:
        self.arrows = KeyboardDevice("Keyboard (arrows)", ARROWS_KEYS)
        self.wasd = KeyboardDevice("Keyboard (WASD)", WASD_KEYS)
        self.solo_keyboard = KeyboardDevice("Keyboard", SOLO_KEYBOARD)
        self.touch = TouchDevice()
        self.gamepads: dict[int, GamepadDevice] = {}
        self.unplugged: list[GamepadDevice] = []  # waiting to be plugged back in
        self.states: dict[InputDevice, ActionState] = {}
        self.any = ActionState()
        self.pointer = Pointer()
        self._next_pointer = Pointer()   # filled in by events, used on the next update()
        self.last_device: InputDevice = self.touch if is_phone() else self.arrows   # whose button names menus should show
        # Plain pygame needs this before joysticks work.
        if not pygame.joystick.get_init():
            pygame.joystick.init()

    @property
    def devices(self) -> list[InputDevice]:
        """Devices a player can join with (the solo keyboard is not one)."""
        return [self.arrows, self.wasd, self.touch, *self.gamepads.values()]

    def handle_event(self, event: pygame.event.Event) -> None:
        """Pass pygame events here: fingers, the mouse, and gamepads coming and going."""
        if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            self.touch.handle_event(event)
        elif event.type == pygame.MOUSEMOTION:
            self._next_pointer.pos, self._next_pointer.moved = event.pos, True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._next_pointer.pos, self._next_pointer.clicked = event.pos, True
            if self.last_device is self.touch and not getattr(event, "touch", False):
                self.last_device = self.arrows   # a real mouse: it plays along with the keyboard
        elif event.type == pygame.JOYDEVICEADDED:
            joystick = pygame.joystick.Joystick(event.device_index)
            if joystick.get_instance_id() in self.gamepads or not looks_like_gamepad(joystick):
                return
            self.add_gamepad(joystick)
        elif event.type == pygame.JOYDEVICEREMOVED:
            pad = self.gamepads.pop(event.instance_id, None)
            if pad is not None:
                pad.disconnect()
                self.unplugged.append(pad)

    def add_gamepad(self, joystick) -> GamepadDevice:
        """A pad was plugged in. If it's the same kind as one that was
        unplugged, it takes over that pad's player, so their hero keeps working."""
        guid = joystick.get_guid() if hasattr(joystick, "get_guid") else ""
        pad = next((p for p in self.unplugged if p.guid == guid), None)
        if pad is not None:
            self.unplugged.remove(pad)
            pad.reconnect(joystick)
        else:
            used = {p.name for p in (*self.gamepads.values(), *self.unplugged)}
            number = next(n for n in range(1, 99) if f"Gamepad {n}" not in used)
            pad = GamepadDevice(joystick, number)
        self.gamepads[pad.instance_id] = pad
        return pad

    def update(self, keys=None) -> None:
        if keys is None:
            keys = pygame.key.get_pressed()
        if self.touch.touched:
            self.last_device = self.touch
        all_held: set[str] = set()
        for device in (*self.devices, self.solo_keyboard):
            held = device.read(keys)
            self.states[device] = self.states.get(device, ActionState()).next(held)
            all_held |= held
        # Esc is on both keyboard halves: then stay with the half in use.
        active = [device for device in self.devices if self.states[device].pressed]
        if active and self.last_device not in active:
            self.last_device = active[0]
        self.any = self.any.next(all_held)
        self.pointer, self._next_pointer = self._next_pointer, Pointer(self._next_pointer.pos)

    def press(self, action: str, device: InputDevice | None = None) -> None:
        """Pretend a button was pressed this frame (a click on a button prompt)."""
        self.any.pressed.add(action)
        if device is not None:
            self.state_for(device).pressed.add(action)

    def state_for(self, device: InputDevice) -> ActionState:
        return self.states.get(device, ActionState())

