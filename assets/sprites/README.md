# Sprites go here

The game draws plain coloured boxes until real art exists. To replace one,
save a PNG in this folder with the matching name. It is picked up on the
next run, with no code change.

| File          | What it is            | In-game size (px) |
|---------------|-----------------------|-------------------|
| `wren.png`    | Wren                  | 28 x 44           |
| `bram.png`    | Bram                  | 32 x 46           |
| `juniper.png` | Juniper               | 28 x 44           |
| `rook.png`    | Rook                  | 28 x 44           |
| `imp.png`     | Jealous imp (enemy)   | 26 x 30           |
| `gossip.png`  | Gossip (flying enemy) | 30 x 22           |
| `alarm.png`   | Alarm clock (enemy)   | 26 x 26           |
| `ghoster.png` | Ghoster (enemy, drawn see-through while it hides) | 30 x 34 |
| `gatekeeper.png` | Gatekeeper (enemy; the game draws its shield) | 34 x 48 |
| `love_note.png` | Stray love letter (pickup) | 30 x 26 |
| `speech_bubble.png` | Miscommunication's speech bubble | 64 x 34 |
| `label.png`   | Outside Judgment's thrown label | width varies x 24 (the word is drawn by the game only without a sprite) |
| `jealousy.png`| Jealousy (boss 1)     | 88 x 112          |
| `scheduling.png` | Scheduling (boss 2) | 96 x 104         |
| `miscommunication.png` | Miscommunication (boss 3) | 96 x 108 |
| `outside_judgment.png` | Outside Judgment (final boss) | 112 x 124 |

Rules for now:
- Draw the character **facing right**. The game flips it for facing left.
- Any resolution works; the image is scaled to the size above. Keep the
  same proportions, or it will look stretched.
- Transparent background (PNG with alpha).

Animation (several frames per character) comes later, once the art style
is chosen. Hero sizes live in `polycule_panic/heroes.py`, enemy sizes in the
`SIZE` of each class in `polycule_panic/entities/`. All can change to
fit the art. Thorns, flags and the boss gate are drawn with simple shapes
in `world.py` for now; they can become sprites too.
