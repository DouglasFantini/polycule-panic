# Sound effects go here

Every sound in the game is played by name (see `polycule_panic/audio.py`).
Save a file here with the matching name and it replaces the placeholder
beep on the next run. No code change needed.

| File | When it plays |
|------|---------------|
| `jump.ogg` | a hero jumps |
| `land.ogg` | a hero lands after a fall |
| `hurt.ogg` | a hero takes a hit |
| `hero_down.ogg` | a hero falls in a pit or runs out of health |
| `special_ready.ogg` | the superpower meter just filled up |
| `sword_swing.ogg` | Rook's sword swing |
| `hammer_swing.ogg` | Bram's sledgehammer coming down |
| `bow_charged.ogg` | Wren's bow is fully drawn |
| `bow_shot.ogg` | Wren looses a quick arrow |
| `bow_shot_charged.ogg` | Wren looses a charged, piercing arrow |
| `pen_glyph.ogg` | Juniper writes a glyph |
| `charming_gaze.ogg` | Wren's superpower |
| `white_flood.ogg` | Bram's superpower |
| `cuteness_overflow.ogg` | Juniper's superpower |
| `optimized_blast.ogg` | Rook's superpower: the crosshair appears |
| `blast_explode.ogg` | Rook's blast goes off |
| `team_up.ogg` | a teammate joins a team-up by firing their superpower too |
| `team_move.ogg` | a co-op team move goes off |
| `enemy_hit.ogg` | an enemy is hurt |
| `enemy_defeat.ogg` | an enemy is beaten |
| `gossip_spit.ogg` | a gossip spits a rumour |
| `gate_slam.ogg` | the arena gate closes behind the hero |
| `boss_roar.ogg` | the boss wakes up |
| `boss_charge.ogg` | the boss starts charging |
| `boss_crash.ogg` | the charging boss hits a wall |
| `boss_leap.ogg` | the boss jumps |
| `boss_land.ogg` | the boss lands, sending shockwaves |
| `boss_spit.ogg` | the boss spits a fan of eyes |
| `boss_enrage.ogg` | the boss is at half health and gets angry |
| `boss_defeat.ogg` | the boss is beaten |
| `sched_double_book.ogg` | Scheduling marks the BUSY lanes |
| `sched_blocks.ogg` | Scheduling's calendar blocks fall |
| `sched_ring.ogg` | Scheduling fires a ring of hour-orbs |
| `sched_vanish.ogg` | Scheduling fades out to reschedule |
| `sched_alarm.ogg` | Scheduling reappears with an alarm shockwave |
| `alarm_rattle.ogg` | an alarm clock enemy rattles before it hops |
| `comm_static.ogg` | Miscommunication sends static along the floor |
| `comm_mixed_up.ogg` | static hits a hero: left and right swap |
| `comm_bubble.ogg` | Miscommunication says something (a speech bubble appears) |
| `comm_answer.ogg` | a hero answers (hits) a speech bubble |
| `comm_wall.ogg` | Miscommunication sends a wall of text |
| `judge_spotlight.ogg` | Outside Judgment points a spotlight at a hero |
| `judge_glare.ogg` | the spotlight glares down |
| `judge_together.ogg` | heroes stand together in the spotlight and it shatters |
| `judge_label.ogg` | Outside Judgment throws a label |
| `judge_gavel.ogg` | Outside Judgment slams its gavel (a shockwave) |
| `dash.ogg` | a hero does a dodge dash |
| `dodge.ogg` | a dash goes right through an attack |
| `revive.ogg` | a hero who was out of lives comes back |
| `heart_pickup.ogg` | a hero picks up a heart |
| `note_found.ogg` | a stray love letter is found |
| `deflect.ogg` | a swing bats an enemy shot back |
| `block.ogg` | a hit bounces off a gatekeeper's shield |
| `guard_break.ogg` | a gatekeeper's guard is smashed |
| `ghost_appear.ogg` | a ghoster fades in, about to lunge |
| `wave_start.ogg` | a new wave begins in Endless Panic |
| `checkpoint.ogg` | a checkpoint flag is reached |
| `menu_move.ogg` | moving between choices in a menu |
| `menu_select.ogg` | confirming a choice in a menu |
| `menu_back.ogg` | backing out of a choice (unlock a hero, leave the lobby) |
| `menu_denied.ogg` | a menu choice that can't be picked (not enough love letters) |
| `upgrade_bought.ogg` | an upgrade is bought on the upgrades screen |
| `player_join.ogg` | a new player joins on the hero select screen |
| `pause.ogg` | the game is paused or unpaused |
| `game_over.ogg` | the team is out of lives |

Rules:
- Use **.ogg** (Ogg Vorbis). It works on the desktop and in the browser
  build. `.wav` works on the desktop, but may not play in the browser.
- Keep effects short (under a second) and trimmed: no silence at the start,
  or the sound will feel late.
- Mono is fine for effects. Normalise them to roughly the same loudness;
  the overall level is `SFX_VOLUME` in `polycule_panic/settings.py`.
- To make the game silent where there is no file (no beeps), set
  `PLACEHOLDER_SOUNDS = False` in `settings.py`.

Free tools: Audacity (record, edit, export to .ogg), jsfxr / sfxr
(retro effects in the browser).
