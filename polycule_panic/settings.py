"""Every tuning number lives here, so you can tweak the feel without hunting.

Coordinates: we use SCREEN coordinates everywhere, also in pymunk.
x grows to the right and y grows DOWNWARD, so gravity is a positive y.
That way a pymunk position can be drawn by pygame with no conversion.
"""

# --- Window -----------------------------------------------------------------
TITLE = "Polycule Panic"
SCREEN_WIDTH = 960
SCREEN_HEIGHT = 540
FPS = 60

# --- World ------------------------------------------------------------------
TILE_SIZE = 32          # one character in a level file = one 32x32 tile
GRAVITY = 2200.0        # pixels per second squared, pointing down (+y)

# --- Physics step -----------------------------------------------------------
# pymunk is most stable with a fixed time step, so we always advance the
# simulation by exactly this much, however long the frame took.
PHYSICS_DT = 1.0 / 120.0
PHYSICS_SUBSTEPS = 2    # 2 steps of 1/120 s = 1/60 s, one frame

# --- Hero movement (shared by all heroes, each can override in heroes.py) ---
COYOTE_TIME = 0.10      # seconds you can still jump after walking off a ledge
JUMP_BUFFER = 0.12      # seconds a jump press is remembered before landing
JUMP_CUT = 0.45         # releasing jump early multiplies upward speed by this
MAX_FALL_SPEED = 1100.0
HURT_INVULNERABILITY = 1.0  # seconds of blinking after being hit

# --- Colours (placeholders until the real art arrives) ----------------------
BG_COLOR = (34, 40, 49)
TILE_COLOR = (64, 110, 72)          # "garden of thorns" green
TILE_EDGE_COLOR = (98, 160, 104)
TEXT_COLOR = (240, 240, 240)
ENEMY_COLOR = (120, 200, 90)
ENEMY_EYE_COLOR = (20, 255, 120)

# --- Audio (see audio.py) ---------------------------------------------------
SFX_VOLUME = 0.5        # 0.0 silent .. 1.0 full
MUSIC_VOLUME = 0.4
PLACEHOLDER_SOUNDS = True  # beep for sounds that have no file yet
