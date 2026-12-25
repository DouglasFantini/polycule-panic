# Polycule Panic

A 2D run-and-gun platformer about four adventurers, two couples in one
polycule, fighting their way through relationship dilemmas to find true love.

The whole story is playable, solo or with up to four players, in two modes.
**Standard** is the original game: four levels, four bosses and an ending.
**Expanded** is the longer one: ten levels, ten bosses, more enemies and a few
new rules. The "Mode" row on the title screen switches between them.

There is no art yet: every character is a coloured box, waiting for the
concept artist (see `assets/sprites/`).
The backgrounds and the music are placeholders made by code, too.
What works today:

- A title screen, a controls page, pause (Esc / Enter / Start) and a
  game over screen when the team runs out of lives
- **Local co-op for up to 4 players**: two on one keyboard (arrows and
  WASD halves) plus one per gamepad. Everyone joins on the hero select
  screen by pressing jump, and each picks a different hero
- Run, jump (with coyote time, jump buffering and short hops)
- Game feel: hit-stop on every hit, smooth trauma-based screen shake
  (set `SCREEN_SHAKE_SCALE = 0` in `settings.py` to switch it off),
  knockback that scales with the hit, squash and stretch, dust puffs,
  hang time at the top of a held jump, and corner correction so you
  slide past ceiling edges instead of bonking. All the numbers are in
  `polycule_panic/settings.py`
- A **dodge dash** (V / I / LB): a short burst nothing can hurt you during,
  on the ground or once per jump. Dashing right through an attack fills a
  little of your meter
- **Batting shots back**: a sword or hammer swing that meets a rumour, a green
  eye or an hour-orb returns it to sender (charged arrows sweep them away)
- **Combos**: hits without a pause (or a bruise) count up, from Flirting to
  SOULMATES!
- Each hero's weapon: Wren's bow (hold to charge a piercing arrow),
  Bram's sledgehammer (slow, huge knockback, screen shake), Juniper's
  magic pen (homing glyphs), Rook's sword (fast swings)
- Each hero's superpower, on C once the meter is full (it fills as you
  land hits): Wren's **charming gaze** freezes enemies in front of her,
  Bram's **white flood** rolls waves out both ways, Juniper's **cuteness
  overflow** fires homing hearts and heals 1, Rook's **optimized blast**
  works out where a big explosion hits the most enemies
- **The Garden of Thorns**: a level about six screens long with pits,
  thorns, checkpoints, patrolling jealous imps and flying gossips that
  spit rumours
- **Jealousy**, the boss: the gate closes behind you, and it charges,
  leaps with shockwaves and spits a fan of green eyes. At half health it
  enrages, calls two imps and speeds up
- **The Clockwork Calendar**, level 2: a brass clock tower with deadline
  spikes, a climb over gear platforms, and alarm clocks that rattle, then
  hop at you
- **Scheduling**, the second boss ("four calendars, one Tuesday"): it
  double-books the arena (calendar blocks rain on every BUSY lane, stand
  in the FREE slot or hide under a platform), fires a clock ring of
  twelve hour-orbs with two free hours to slip through, and "reschedules"
  itself to the far side of the arena. At half health it is OVERBOOKED:
  two alarm clocks, faster, smaller free slots, double rings
- **The Crossed Wires**, level 3: phone lines at dusk, a switchboard of
  live static crossed on three poles, and a last stretch full of gossips
- **Miscommunication**, its boss ("said one thing, meant another"):
  its static wave MIXES YOU UP (left and right swap for a few seconds), its
  speech bubbles ("Fine.", "K.") sting if they touch you but fly back as a
  heart that hurts it if you hit them (answer them!), and its wall of text
  comes low (jump it) or high (stay on the floor). At half health it starts
  SHOUTING: two gossips, faster, more bubbles, two walls in a row
- **The Court of Opinion**, level 4 and the finale: a courthouse at night.
  Up the steps, past the pews of the public gallery and through a hall of
  pointed fingers, with every kind of enemy along the way
- **Outside Judgment**, its boss ("what will people think?"): a marble
  judge with too many eyes. Its SPOTLIGHT follows a hero, flickers, then
  glares down the whole column (step out of it, or, in co-op, STAND
  TOGETHER in it: two heroes in the light shatter it and fluster the boss).
  It throws LABELS ("WEIRD", "IT WON'T LAST") that stick to the floor and
  sting until one hit shakes them off, and its VERDICT gavel sends a
  shockwave both ways. At half health THE CROWD TURNS: two gossips, two
  spotlights, more labels, two slams
- **The ending**: beat Outside Judgment and the story closes on the four
  heroes, together
- **Ghosters** are almost invisible until they lunge, and
  **Gatekeepers** block every hit from the front: dash through and
  hit them from behind, or smash the guard with a heavy blow
- **Endless Panic**: one arena, wave after wave, a story boss every fifth
  wave. Beating one heals everybody, brings back anyone who is out and adds a
  life. Records are kept per number of players (`waves.py`)
- **Stray love letters**, three per level, and three **medals** per level:
  Steady (nobody fell), Swift (under the par time), Sweet (every letter)
- Signposts that teach the controls, using the buttons you are holding
- Out of lives? Continue from the last checkpoint. New checkpoints heal 2
  and bring back teammates who ran out of lives
- An options screen: volumes, screen shake, full screen (also F11), erase.
  Options and controls open from the pause menu, too
- A HUD that reacts: the panel flashes when you are hurt, the last heart
  throbs, the superpower shows its button when ready, and a little map
  shows how far it is to the boss
- The game pauses by itself when its window loses focus
- A win screen with your time, falls and medals, then on to the next level
- **Upgrades and saved progress**: beating a level pays out love letters
  (3 the first time, 1 for a replay, +1 if nobody fell). Stray letters, new
  medals and Endless Panic bosses pay 1 each. Spend them on the
  Upgrades screen (title menu, or press superpower on the win screen):
  each hero has two weapon tiers and two superpower tiers (the meter fills
  faster, then the power itself gets stronger). Progress saves on its own:
  to a file on the desktop (`%APPDATA%/PolyculePanic/save.json` on
  Windows, `~/.local/share/polycule-panic/save.json` elsewhere) and to
  localStorage in the browser

### The expanded mode

Everything above, with these levels in between (Crossed Wires becomes level 5 and
the Court of Opinion level 9), and all of its enemies and bosses in Endless Panic
as well. Upgrades, letters and medals are shared by both modes; Endless Panic
records are kept apart. In code, `World.expanded` switches the extra rules and
`campaign.levels(expanded)` gives the story.

- **The Honeymoon Suite**, level 3: a hotel where everything comes in twos.
  **Clingers** run faster the further away you get (face one and stand still:
  it calms down), **Bolters** run when chased (give them space: they come back)
- **The Other Half**, its boss: two bodies on one thread that heal each other
  while they are close. Lure one away, then hit the glowing knot
- **Happily Ever After**, level 4: a storybook with a page where everybody
  floats, and **Should** signs that drop on whoever walks underneath
- **The Narrator**, its boss: a giant book that reads out rules ("And nobody
  ever jumped."). It is only open to hits when you BREAK the rule. Below half
  health it reads two that contradict each other
- **The Unfair Fair**, level 6: fairground scales to cross (one pan sinks, the
  other rises), **Tallies** that grow when one hero picks everything up,
  **Triggers** that blow up near a fight, and **Shiny New Things** that make you
  fast and blinkered
- **The Scorekeeper**, its boss: every hit adds weight to the side it came from.
  Too much on one side is armour; both sides full and level opens the ledger
- **The Stormy Harbour**, level 7: it is dark, and cold away from the
  lighthouses. Each one you reach warms you up
- **The Undertow**, its boss: it pulls you in, then pushes you away. Keep to the
  glowing middle distance, whatever it does, and its shell opens. In co-op, heroes
  who stand together can't be dragged
- **The House with Cracks**, level 8: crumbling floors, **Stonewallers** (hit one
  and it shuts down, wait and the door opens) and **Fixers** (who shield everybody
  but themselves)
- **The Same Old Argument**, its boss: always the same attacks in the same order.
  Its slam cracks the floor; mend a crack with the gold you knock out of it, and
  the next slam on that spot stuns it
- **The Hall of Mirrors**, level 10 and the finale, with a bit of everything
- **The Inner Critic**, the final boss: your own shadow. It copies your moves and
  attacks a moment later (one shadow per player in co-op). At the end it kneels,
  and the last move is not a hit: go and stand close to it
- **Bosses are heard, not just beaten**: each one shrinks and says what it needed
  all along. Two heroes standing close and quiet for a few seconds **check in**
  and heal a little, and new checkpoints say something kind

## Run it

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m polycule_panic
```

| Action      | Keyboard (arrows) | Keyboard (WASD) | Gamepad        |
|-------------|-------------------|-----------------|----------------|
| Move        | Arrows            | W A S D         | Stick / D-pad  |
| Jump        | Z / Space         | J               | A              |
| Attack      | X                 | K               | X / B          |
| Superpower  | C                 | L               | Y / RB         |
| Dodge dash  | V                 | I               | LB / RT        |
| Pause       | Enter / Esc       | Tab / Esc       | Start          |
| Mute        | M                 | M               |                |

Playing alone on the keyboard, both layouts work for you.

**On a phone or tablet**, open the web version and turn the phone sideways.
Tap your way through the menus, tap a hero to play them, and the level shows
on-screen buttons: left and right under your left thumb, JUMP, HIT, DASH and
SUPER under your right one (SUPER glows when it is ready). On an iPhone, Share >
Add to Home Screen makes it fill the whole screen. One player can use the
screen; friends can join with gamepads. The buttons' places and sizes are the
`BUTTONS` table in `touch.py`.

Once you have beaten a level, the hero select screen lets you start from
any level reached so far (up/down), so nobody has to replay the garden
to get back to the finale. "Change heroes" from the pause menu keeps
the level you were on.

In menus, up/down moves, Enter (or jump) picks and Esc (B on a gamepad)
goes back. The mouse works in every menu too. The prompts along the bottom
show the buttons of whatever you used last, and can be clicked.

Testing keys: F1 shows collision boxes and switches the other testing keys
on (they are listed in the corner): F2 skips to the next level, and in solo
play 1 2 3 4 swaps your hero on the spot and R restarts the level. Without
F1 they do nothing, so nobody restarts a level by brushing R.

**Co-op rules.** The team shares a pool of lives (4 per player). A hero
who goes down with none left is out until the team reaches a new checkpoint;
when everyone is out, it's game over.
The camera frames the whole team and nobody can walk off screen, so you
move together. Anyone stuck off screen for a moment jumps back to a
teammate, and when the boss gate closes everyone is pulled into the arena.
Bosses get tougher with more heroes: each extra hero adds half the boss's
health (`BOSS_HP_PER_EXTRA_HERO` in `settings.py`).

**Team moves.** Fire your superpower near a teammate and pink lines link
you to everyone whose meter is full: "TEAM UP!". If they fire theirs
within 1.5 seconds, a team move goes off on top of both superpowers: a
ring of hearts that hurts every enemy it touches, plus a bonus that
depends on who teamed up. It's the same Super button as always (C, L, or
Y / RB on a gamepad).

| Who                | Team move            | Bonus                                        |
|--------------------|----------------------|----------------------------------------------|
| Wren + Bram        | Swept Off Their Feet | enemies the wave hits are left charmed       |
| Wren + Juniper     | Heart Eyes           | everyone heals 1, homing hearts fly out      |
| Wren + Rook        | Love at First Sight  | a blast lands on every enemy in sight        |
| Bram + Juniper     | A Good Cry           | everyone heals 2 and is safe for a moment    |
| Bram + Rook        | Spiral Together      | the wave comes round a second time           |
| Juniper + Rook     | Love Letter          | a big homing letter for the toughest enemy   |
| Any three          | Group Hug            | bigger wave, everyone heals 2, long shield   |
| All four           | Polycule Panic!      | huge wave, everyone back to full health      |

The numbers (window, range, damage) are at the top of
`entities/team_moves.py`, and the table of moves at the bottom.

Run the tests with `python -m pytest`.

## How the code is organised

```
polycule_panic/
  __main__.py      entry point (python -m polycule_panic)
  game.py          the main loop: input -> update -> draw, 60 times a second
  scenes.py        hero select (co-op lobby), PlayScene, VictoryScene
  ending.py        the ending, after the final boss
  menus.py         title, options, controls, pause and game over screens
  ui.py            what every menu shares: colours, lists, button prompts, mouse
  hud.py           health, lives, combo, level map, boss bar, announcements
  banter.py        kind words at checkpoints
  campaign.py      the order of the levels, their names and colours
  waves.py         Endless Panic: which enemies come, and when
  backdrop.py      the shapes behind the levels (or a background PNG)
  options.py       the player's volumes and screen shake
  world.py         everything inside a level, and the order of one frame
  settings.py      every tuning number (gravity, jump feel, colours)
  input.py         keys, gamepads and fingers -> actions ("jump", "attack")
  touch.py         where the on-screen buttons for phones are, and their looks
  physics.py       pymunk helpers: space, character bodies, ground checks
  level.py         reads levels/*.txt into rectangles and spawn points
  camera.py        smooth follow + screen shake
  heroes.py        the four heroes as data (stats, colour, weapon)
  art.py           loads a sprite PNG, or draws a placeholder box
  audio.py         plays sounds and music by name, or a placeholder beep
  upgrades.py      hero upgrade tiers, their costs, and love letter rewards
  upgrade_screen.py the upgrades shop (placeholder UI)
  version.py       which build this is, for the corner of the title screen
  save.py          saved progress: a file on desktop, localStorage in the browser
  entities/
    hero.py        the player character (one class for all four)
    weapons.py     sword, sledgehammer, bow, magic pen
    superpowers.py the four superpowers, and short-lived Effects
    team_moves.py  co-op team moves when heroes fire superpowers together
    attacks.py     Hitbox and Projectile, what weapons create
    enemy.py       Enemy base class, the imp, the gossip, the alarm clock
    ghoster.py     the ghoster: hides, then lunges
    gatekeeper.py  the gatekeeper: blocks hits from the front
    pickups.py     hearts and stray love letters
    boss.py        Boss base class, and Jealousy: a state machine
    scheduling.py  Scheduling
    communication.py Miscommunication, and its speech bubbles
    judgment.py    Outside Judgment: spotlights, labels, gavel
    other_half.py, narrator.py, scorekeeper.py, undertow.py,
    same_old_argument.py, inner_critic.py    the later bosses, one file each
    attachment.py  the clinger and the bolter: they react to your distance
    habits.py      fixer, should, tally, trigger, stonewaller
    platforms.py   crumbling floors and scale pans
    lighthouse.py  the dark, the cold, and the lamps that help
    check_in.py    two quiet heroes close together heal a little
levels/            level files: draw levels with letters in a text editor
assets/sprites/    drop PNGs here to replace the boxes (see its README)
assets/sounds/     drop .ogg files here to replace the beeps (see its README)
assets/music/      placeholder tunes, replace them with real .ogg tracks
assets/backgrounds/ drop PNGs here to replace the shapes behind the levels
tools/             the web build, and the placeholder music composer
web/               what turns the web page into a phone app: hints, icons, full screen
tests/             gameplay tests that play the game with scripted keys
```

A good reading order: `game.py` -> `input.py` -> `scenes.py` -> `world.py` ->
`entities/hero.py` -> `entities/weapons.py` -> `entities/superpowers.py`
-> `entities/boss.py`.

### Ideas worth knowing

**Screen coordinates everywhere.** pymunk usually has y pointing up, but we
set gravity to `(0, +2200)` so y points **down**, like pygame. A pymunk
position can be drawn directly, with no conversion.

**One frame, one order.** `World.update` always does: decide (hero and
enemies set velocities, weapons spawn attacks) -> physics step -> attacks
vs enemies -> cleanup. If something behaves oddly, check which step it
happens in.

**Fixed physics step.** The frame time varies a little, but pymunk always
advances in steps of exactly 1/120 s (`settings.PHYSICS_DT`). That keeps
jumps the same height on every computer.

**pymunk for bodies, rectangles for attacks.** Heroes and enemies are
pymunk bodies so they stand on the ground and bump into walls. Sword
swings and arrows are plain `pygame.Rect` checks: simpler, and easy to
see with F1.

**Heroes are data, weapons are behaviour.** There is one `Hero` class.
What makes Bram feel different from Rook is a row in `heroes.py` and
the weapon he carries. A weapon only does one thing: add a `Hitbox` or
`Projectile` to the world.

**Superpowers are functions.** `use_superpower(hero, world)` in
`heroes.py`. Most of them just add Hitboxes or Projectiles, the same as a
weapon. Attacks made by a superpower have `charges_special=False`, so a
superpower can't refill its own meter.

**The boss is a state machine.** `Jealousy.state` is always one word
("idle", "charge_windup", "charging", "dizzy"...). Each state says what
to do this frame and which state comes next. Press F1 in the arena to see
the current state above its head. Every attack has a windup you can see,
which is what makes a boss feel fair.

**Sounds are named hooks.** Game code says `audio.play("jump")` and never
cares whether a file exists. With `assets/sounds/jump.ogg` you hear that;
without it you hear a beep made in code; with no sound card you hear
nothing and nothing breaks. Every name is listed in `audio.SOUNDS` and a
test checks that no hook in the code has a typo.

**Actions, not keys.** Game code asks "does this player want to jump?",
never "is Z down?". `input.py` turns each *device* (half a keyboard or one
gamepad) into an `ActionState` per frame. Menus read `inputs.any` (every
device merged), heroes read their own player's device. The World takes one
ActionState per player and doesn't know what a gamepad is.

### Try these to learn the code

1. Change `GRAVITY` or `jump_speed` and feel the difference.
2. Edit `levels/garden_of_thorns.txt`: move a pit, add thorns or imps.
   Watch out for platforms right above a pit's edge: heroes bonk their
   heads on them mid-jump.
3. Make Jealousy tougher: raise `MAX_HP`, or lower `CHARGE_WINDUP`.
4. Add a double jump to `Hero._jump` (hint: count jumps since landing).
5. Add a fourth boss attack: a new state in `Jealousy.act` and a new
   entry in `attack_cycle`.
6. Give the gossip a new trick, like diving at you when it's hurt.
7. Give Endless Panic a new monster: write an `Enemy`, then add it to `SHOP`
   in `waves.py` with a price.
8. Add another level: draw `levels/<name>.txt`, add a `LevelInfo` to
   `EXPANDED_LEVELS` in `campaign.py`. For a new boss, subclass `Boss`, give it a letter in
   `level.py` and add it to `BOSSES` in `world.py`.

## Next steps (not built yet)

- Art from the concept artist, then animation frames
- Real sound effects and music
- Packaging for itch.io
