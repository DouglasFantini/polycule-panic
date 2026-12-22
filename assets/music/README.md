# Music goes here

Each track loops while its screen is showing. The files here now are
**placeholders**: short chiptunes composed by `tools/make_placeholder_music.py`.
Save a real track over one and the game plays that instead. If a file is
missing, that part of the game is simply quiet.

| File | Where it plays |
|------|----------------|
| `title.ogg` | title and hero select screens |
| `garden_of_thorns.ogg` | the first level |
| `clockwork_calendar.ogg` | the second level |
| `crossed_wires.ogg` | the third level |
| `court_of_opinion.ogg` | the fourth and final level |
| `boss_jealousy.ogg` | the Jealousy boss fight |
| `boss_scheduling.ogg` | the Scheduling boss fight |
| `boss_miscommunication.ogg` | the Miscommunication boss fight |
| `boss_outside_judgment.ogg` | the Outside Judgment boss fight (the finale) |
| `endless_arena.ogg` | Endless Panic, between bosses |
| `victory.ogg` | the win screen |
| `ending.ogg` | the ending, after the final boss |

A new level plays the track named after its level file, for example
`levels/garden_of_thorns.txt` plays `garden_of_thorns.ogg`. A boss plays the
track in its `MUSIC` setting (see `entities/boss.py`). New track names also
need a line in `MUSIC` in `polycule_panic/audio.py`.

Use **.ogg** (it works in the browser build) and make the end of the track
flow into its start, since it loops. Players set the volume on the
options screen; the default is `MUSIC_VOLUME` in `polycule_panic/settings.py`.
