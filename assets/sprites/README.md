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

Rules for now:
- Draw the character **facing right**. The game flips it for facing left.
- Any resolution works; the image is scaled to the size above. Keep the
  same proportions, or it will look stretched.
- Transparent background (PNG with alpha).

Animation (several frames per character) comes later, once the art style
is chosen. Sizes live in `polycule_panic/heroes.py` and can change to fit
the art.
