# Polycule Panic

A 2D run-and-gun platformer about four adventurers, two couples in one
polycule, fighting their way through relationship dilemmas to find true love.

This is the **first milestone**: one complete level that ends in a boss,
playable with all four heroes. There is no art yet: every character is a
coloured box, waiting for the concept artist (see `assets/sprites/`).
What works today:

- A hero select screen with all four heroes
- Run, jump (with coyote time, jump buffering and short hops)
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
- A win screen with your time and how many times you fell

## Run it

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m polycule_panic
```

| Key                 | Action                          |
|---------------------|---------------------------------|
| Arrows / WASD       | Move, choose hero               |
| Z / Space / J       | Jump (hold for a higher jump)   |
| X / K               | Attack (hold and release for Wren's charged shot) |
| C / L               | Superpower (when the meter is full) |
| 1 2 3 4             | Swap hero on the spot           |
| M                   | Mute / unmute                   |
| F1                  | Show collision boxes            |
| R                   | Restart the level               |
| Esc                 | Back to hero select             |

Run the tests with `python -m pytest`.

## How the code is organised

```
polycule_panic/
  __main__.py      entry point (python -m polycule_panic)
  game.py          the main loop: input -> update -> draw, 60 times a second
  scenes.py        HeroSelectScene and PlayScene (one is active at a time)
  world.py         everything inside a level, and the order of one frame
  settings.py      every tuning number (gravity, jump feel, colours)
  input.py         keys -> actions ("jump", "attack"), ready for co-op
  physics.py       pymunk helpers: space, character bodies, ground checks
  level.py         reads levels/*.txt into rectangles and spawn points
  camera.py        smooth follow + screen shake
  heroes.py        the four heroes as data (stats, colour, weapon)
  art.py           loads a sprite PNG, or draws a placeholder box
  audio.py         plays sounds and music by name, or a placeholder beep
  entities/
    hero.py        the player character (one class for all four)
    weapons.py     sword, sledgehammer, bow, magic pen
    superpowers.py the four superpowers, and short-lived Effects
    attacks.py     Hitbox and Projectile, what weapons create
    enemy.py       Enemy base class, the jealous imp and the gossip
    boss.py        Jealousy, the boss: a state machine
levels/            level files: draw levels with letters in a text editor
assets/sprites/    drop PNGs here to replace the boxes (see its README)
assets/sounds/     drop .ogg files here to replace the beeps (see its README)
assets/music/      drop .ogg music tracks here (see its README)
tests/             gameplay tests that play the game with scripted keys
```

A good reading order: `game.py` -> `scenes.py` -> `world.py` ->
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
never "is Z down?". Remapping keys, adding a gamepad, or adding players
2 to 4 only touches `input.py`.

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

## Next steps (not built yet)

- Local co-op for up to 4 players (more bindings in `input.py`, a list of
  heroes in `World`, a camera that frames everyone)
- Art from the concept artist, then animation frames
- Sound and music
- More levels and bosses (scheduling, communication, outside judgment)
- Packaging for itch.io
