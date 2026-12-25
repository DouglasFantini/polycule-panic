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
APEX_HANG_SPEED = 140.0  # near the top of a HELD jump (|vertical speed| below this)...
APEX_GRAVITY = 0.5       # ...gravity is this much weaker, for a moment of hang time
CORNER_CORRECTION = 8    # pixels the hero slides around a ceiling corner instead of bonking
HERO_KNOCKBACK = (320.0, -420.0)  # speed the hero is thrown at when hurt (x away, y up)
HURT_STUN = 0.25         # seconds without steering after being hurt

# --- Dodge dash (all heroes) --------------------------------------------------
# A short burst in the direction you hold. Nothing can hurt you while it lasts.
DASH_SPEED = 780.0
DASH_TIME = 0.17         # seconds: speed x time is about four tiles
DASH_COOLDOWN = 0.55     # seconds from the start of one dash to the next
DODGE_REWARD = 0.08      # superpower meter gained for dashing THROUGH an attack
SHINY_SPEED = 1.45       # how much faster a Shiny New Thing makes you
SHINY_TIME = 6.0         # seconds it lasts
ATTACK_BUFFER = 0.18     # seconds an attack press is remembered during a swing or cooldown

# --- Game feel: hit-stop and screen shake -------------------------------------
# Hit-stop freezes the whole world for a few frames when a hit lands, so
# every hit feels like it connected. The camera keeps shaking meanwhile.
HITSTOP_PER_DAMAGE = 0.03   # seconds frozen per point of damage dealt
HITSTOP_KILL = 0.09         # a finishing blow freezes a little longer
HITSTOP_HERO_HURT = 0.12    # getting hurt freezes the longest: you notice
HITSTOP_MAX = 0.15          # never freeze longer than this in one go
# Screen shake uses "trauma" (0..1). Hits add trauma, it fades over time,
# and the shake is trauma squared, so big hits shake hard and calm fast.
SCREEN_SHAKE_SCALE = 1.0    # 0 switches screen shake off (motion-sensitive players)
MAX_SHAKE = 16.0            # shake in pixels at full trauma
SHAKE_DECAY = 1.8           # trauma lost per second
KICK_RETURN = 18.0          # how fast a directional camera kick springs back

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

# --- Lives and co-op --------------------------------------------------------
MAX_PLAYERS = 4
CHECKPOINT_HEAL = 2     # health everyone gets back at a new checkpoint
HEART_DROP_CHANCE = 0.3 # how often a beaten enemy drops a heart (only if someone is hurt)
COMBO_TIME = 2.5        # seconds between hits before a combo runs out
LIVES_PER_PLAYER = 4    # the team shares a pool of this many lives per player
BOSS_HP_PER_EXTRA_HERO = 0.5  # each extra hero adds half the boss's health (4 heroes: x2.5)
