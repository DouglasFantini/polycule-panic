# Polycule Panic

A 2D run-and-gun platformer about four adventurers, two couples in one
polycule, fighting their way through relationship dilemmas to find true love.

This is the **functional skeleton**: no art yet, every character is a
coloured box. What works today:

- A hero select screen with all four heroes
- Run, jump (with coyote time, jump buffering and short hops)
- Each hero's weapon: Wren's bow (hold to charge a piercing arrow),
  Bram's sledgehammer (slow, huge knockback, screen shake), Juniper's
  magic pen (homing glyphs), Rook's sword (fast swings)
- Jealous imps that patrol, hurt on touch and take knockback
- A test level from a text file, a following camera, health and respawn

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
| 1 2 3 4             | Swap hero on the spot           |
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
  entities/
    hero.py        the player character (one class for all four)
    weapons.py     sword, sledgehammer, bow, magic pen
    attacks.py     Hitbox and Projectile, what weapons create
    enemy.py       the jealous imp
levels/            level files: draw levels with letters in a text editor
assets/sprites/    drop PNGs here to replace the boxes (see its README)
tests/             gameplay tests that play the game with scripted keys
```

A good reading order: `game.py` -> `scenes.py` -> `world.py` ->
`entities/hero.py` -> `entities/weapons.py`.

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

**Actions, not keys.** Game code asks "does this player want to jump?",
never "is Z down?". Remapping keys, adding a gamepad, or adding players
2 to 4 only touches `input.py`.

### Try these to learn the code

1. Change `GRAVITY` or `jump_speed` and feel the difference.
2. Make the level longer: edit `levels/test_level.txt`.
3. Give the imp more health, or make it faster when it's hurt.
4. Add a double jump to `Hero._jump` (hint: count jumps since landing).
5. Add a dodge: a new `"dodge"` action in `input.py`, a short burst of speed
   and invulnerability in `hero.py`.

## Next steps (not built yet)

- Superpowers on the `special` key (C / L), charged by landing hits
- A real first level in the Garden of Thorns, and the Jealousy boss
- Local co-op for up to 4 players (more bindings in `input.py`, a list of
  heroes in `World`, a camera that frames everyone)
- Art from the concept artist, then animation frames
- Sound and music
- Packaging for itch.io (desktop build, and testing pymunk under pygbag
  for a browser build)

## History

For two days this repository held a cozy gothic farming game instead
(pull requests #2 and #3). That code is kept in the git history at
commit `2709189` if it is ever needed again:

```bash
git checkout 2709189 -- gothic_farm maps tests tools assets
```
