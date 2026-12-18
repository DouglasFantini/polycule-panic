"""Turns raw keys into game *actions* like "jump" or "attack".

Why: the hero code should never ask "is the Z key down?". It asks
"does this player want to jump?". Then remapping keys, adding a gamepad,
or adding players 2-4 for local co-op only touches this file.
"""

from dataclasses import dataclass, field

import pygame

ACTIONS = ("left", "right", "up", "down", "jump", "attack", "special")


# One binding per player. Player 1 has two layouts so both arrows+Z/X and
# WASD+J/K work. Players 2-4 can be added here when co-op arrives.
PLAYER_BINDINGS: list[dict[str, tuple[int, ...]]] = [
    {
        "left": (pygame.K_LEFT, pygame.K_a),
        "right": (pygame.K_RIGHT, pygame.K_d),
        "up": (pygame.K_UP, pygame.K_w),
        "down": (pygame.K_DOWN, pygame.K_s),
        "jump": (pygame.K_z, pygame.K_SPACE, pygame.K_j),
        "attack": (pygame.K_x, pygame.K_k),
        "special": (pygame.K_c, pygame.K_l),
    },
]


@dataclass
class ActionState:
    """What one player is doing with the controls during this frame.

    held:     the action's key is down right now
    pressed:  the key went down THIS frame (use for jump, attack)
    released: the key went up THIS frame (use for variable jump height)
    """

    held: set[str] = field(default_factory=set)
    pressed: set[str] = field(default_factory=set)
    released: set[str] = field(default_factory=set)

    @property
    def move_x(self) -> int:
        """-1 for left, +1 for right, 0 for neither (or both)."""
        return ("right" in self.held) - ("left" in self.held)


class PlayerInput:
    """Reads the keyboard once per frame for one player."""

    def __init__(self, bindings: dict[str, tuple[int, ...]]):
        self.bindings = bindings
        self.state = ActionState()

    def update(self, keys: pygame.key.ScancodeWrapper) -> ActionState:
        held = {
            action
            for action, key_list in self.bindings.items()
            if any(keys[k] for k in key_list)
        }
        previous = self.state.held
        self.state = ActionState(
            held=held,
            pressed=held - previous,
            released=previous - held,
        )
        return self.state
