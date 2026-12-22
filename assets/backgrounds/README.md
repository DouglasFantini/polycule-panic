# Backgrounds go here

Behind each level there are simple shapes drawn by code
(`polycule_panic/backdrop.py`). To replace them, save a PNG here with the
matching name. It is picked up on the next run, with no code change.

| File            | Where it shows |
|-----------------|----------------|
| `garden.png`    | The Garden of Thorns |
| `clockwork.png` | The Clockwork Calendar |
| `wires.png`     | The Crossed Wires |
| `court.png`     | The Court of Opinion |
| `hearts.png`    | The title screen and Endless Panic |

- The picture is scaled to the height of the screen (540 px) and scrolls
  slowly as the hero walks. 1920 x 540 or larger is a good size.
- It repeats sideways, so the left and right edges must match.
- Keep it darker and calmer than the ground, so heroes stay easy to see.
