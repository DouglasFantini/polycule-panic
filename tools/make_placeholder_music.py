"""Compose the placeholder music: small looping chiptunes, made of numbers.

    pip install numpy soundfile
    python tools/make_placeholder_music.py          # writes assets/music/*.ogg
    python tools/make_placeholder_music.py title    # just one track

These tunes are stand-ins, like the coloured boxes. To use real music, save
it over the .ogg with the same name. The game itself never runs this file.

How a track works: SONGS gives each one a speed, a scale and four or eight
CHORDS (scale steps, 0 = home). Bass, arpeggio and drums follow the chords
on their own, and the MELODY is a string with one character per half beat:
a digit is a scale step, "." holds the note, "-" is silence.
"""

import sys
from pathlib import Path

import numpy as np
import soundfile

RATE = 32000
OUT = Path(__file__).resolve().parent.parent / "assets" / "music"
SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10), "dorian": (0, 2, 3, 5, 7, 9, 10)}

# name: (beats per minute, root note (MIDI), scale, chords, melody, drums?)
# One chord = one bar of 4 beats = 8 melody characters.
SONGS = {
    "title": (96, 57, "major", (0, 4, 5, 3) * 2,
              "4..2..4. 6..4...- 5..4..2. 3...2.1. 4..2..4. 8..6..4. 5.6.5.4. 3..1...-", False),
    "garden_of_thorns": (124, 55, "major", (0, 5, 3, 4) * 2,
                         "0.2.4..2 5..4.2.- 3.5.7..5 4.3.1..- 0.2.4..6 7..5.4.- 3.4.5.3. 4...1..-", True),
    "clockwork_calendar": (132, 50, "dorian", (0, 0, 3, 4) * 2,
                           "0-2-4-2- 0-2-6-4- 3-5-7-5- 4-6-8-6- 7-4-2-4- 6-4-2-0- 5-3-5-7- 6.4.1..-", True),
    "crossed_wires": (116, 52, "minor", (0, 5, 2, 6) * 2,
                      "4..-4.3. 2..-0..- 4..-4.5. 6.4.1..- 7..-7.6. 5..-2..- 4.2.4.6. 8..6..-.", True),
    "court_of_opinion": (108, 48, "minor", (0, 3, 5, 4) * 2,
                         "0...4... 3..5..7. 5...4.2. 1...4..- 7...4... 5..3..5. 7..5..2. 4......-", True),
    "endless_arena": (138, 53, "dorian", (0, 3, 0, 4) * 2,
                      "0.0.4.2. 3.5.3..- 4.4.7.4. 6.4.1..- 7.7.6.4. 5.3.5.7. 9.7.4.2. 4.6.8..-", True),
    "boss_jealousy": (148, 45, "minor", (0, 0, 5, 4) * 2,
                      "0-0-3-2- 0-0-4-3- 5-5-7-5- 4-3-1..- 7-7-6-4- 3-4-2..- 5-7-9-7- 8.6.4..-", True),
    "boss_scheduling": (156, 47, "dorian", (0, 1, 0, 6) * 2,
                        "0-4-0-4- 1-5-1-5- 2-6-4-2- 1.3.6..- 7-4-7-4- 8-5-8-5- 9-7-4-2- 6.4.3..-", True),
    "boss_miscommunication": (144, 49, "minor", (0, 6, 5, 6) * 2,
                              "4-4--4-3 1-1--1-3 2-2--2-0 1.3.6..- 7-7--7-6 8-8--6-4 5.4.2.0. 1.3.4..-", True),
    "boss_outside_judgment": (140, 43, "minor", (0, 5, 3, 4, 0, 5, 1, 4),
                              "0..4..7. 5..7..9. 3..5..7. 8..6..4. 7..4..0. 9..7..5. 8..5..3. 4.6.8..-", True),
    "honeymoon_suite": (102, 58, "major", (0, 5, 3, 4) * 2,
                        "4.4.2.2. 5.5.4.4. 3.3.5.5. 4.2.1..- 7.7.4.4. 5.5.2.2. 3.5.7.5. 4...4..-", True),
    "happily_ever_after": (112, 60, "major", (0, 3, 4, 0, 5, 3, 4, 4),
                           "0.2.4.2. 3.5.7.5. 6.4.1.4. 2...0..- 5.4.2.0. 3.4.5.7. 8.7.6.4. 1.4.6..-", True),
    "unfair_fair": (126, 53, "dorian", (0, 4, 0, 4, 3, 0, 1, 4),
                    "0-4-2-4- 1-4-3-4- 0-4-2-7- 6-4-1..- 5-3-5-7- 4-2-0-2- 3-1-3-5- 4.6.8..-", True),
    "stormy_harbour": (92, 48, "minor", (0, 5, 3, 4) * 2,
                       "0...4..3 2...0..- 5...3..2 4......- 7...4..5 7...9..- 5..3.2.0 1......-", True),
    "house_with_cracks": (104, 50, "minor", (0, 0, 5, 4) * 2,
                          "0..2..3. 0..2..3. 5..4..2. 1..4...- 0..2..3. 0..2..3. 7..5..2. 4..1...-", True),
    "hall_of_mirrors": (110, 52, "minor", (0, 3, 5, 4, 4, 5, 3, 0),
                        "0.2.4.7. 5.3.5.7. 9.7.5.2. 4...1..- 1...4..- 2.5.7.9. 7.5.3.5. 7.4.2.0.", True),
    "boss_other_half": (138, 55, "major", (0, 3, 5, 4) * 2,
                        "4-4-7-7- 5-5-3-3- 2-2-5-5- 4.4.1..- 7-7-4-4- 5-5-8-8- 9-7-5-2- 4.6.8..-", True),
    "boss_undertow": (128, 43, "minor", (0, 5, 0, 6) * 2,
                      "0.2.4.7. 7.5.2.0. 0.2.4.7. 8.6.4.1. 9.7.4.2. 0.2.5.7. 9.7.4.0. 1.4.6..-", True),
    "boss_narrator": (142, 50, "dorian", (0, 4, 3, 4, 0, 1, 3, 4),
                      "0..0..4. 4..2..1. 3..3..5. 4......- 7..7..4. 5..3..1. 3..5..7. 8.6.4..-", True),
    "boss_scorekeeper": (150, 46, "minor", (0, 0, 3, 4) * 2,
                         "0-0-0-4- 0-0-0-5- 3-3-3-7- 4-4-4-8- 7-4-7-4- 7-5-7-5- 5-3-5-3- 4.6.8..-", True),
    "boss_same_old_argument": (146, 44, "minor", (0, 5, 4) * 2 + (0, 4),
                               "0-0-4-3- 5-5-4-2- 4.1.4..- 0-0-4-3- 5-5-4-2- 4.1.4..- 0-0-4-3- 4.6.8..-", True),
    "boss_inner_critic": (134, 45, "minor", (0, 5, 3, 4, 4, 3, 5, 0),
                          "0.4.7.4. 2.5.9.5. 3.5.7.5. 4.8.6.4. 4.6.8.4. 5.7.5.3. 5.9.5.2. 4.7.4.0.", True),
    "victory": (120, 60, "major", (0, 3, 4, 0), "0.2.4.7. 5.7.9..7 8.6.4.6. 7......-", True),
    "ending": (76, 53, "major", (0, 4, 5, 3) * 2,
               "4...2... 1...4... 5...4.2. 3......- 7...4... 6..4..1. 2..3..4. 0......-", False),
}


def midi_hz(note):
    return 440.0 * 2 ** ((note - 69) / 12)


def scale_note(root, scale, step):
    steps = SCALES[scale]
    return root + 12 * (step // len(steps)) + steps[step % len(steps)]


def tone(hz, seconds, shape, decay):
    """One note. `decay` is how fast it dies away (0 = steady)."""
    t = np.arange(int(seconds * RATE)) / RATE
    phase = (hz * t) % 1.0
    if shape == "pulse":     # a thin, reedy square: the melody
        wave = np.where(phase < 0.25, 1.0, -1.0 / 3)
    elif shape == "square":
        wave = np.where(phase < 0.5, 1.0, -1.0)
    else:                    # triangle: round and soft
        wave = 4 * np.abs(phase - 0.5) - 1
    fade_in = np.minimum(1.0, t / 0.004)
    fade_out = np.minimum(1.0, (seconds - t) / 0.02)
    return wave * fade_in * fade_out * np.exp(-decay * t)


def drum(kind, rng):
    t = np.arange(int(0.16 * RATE)) / RATE
    if kind == "kick":
        return np.sin(2 * np.pi * (48 * t + 5.5 * (1 - np.exp(-t * 28)))) * np.exp(-t * 22)
    noise = rng.uniform(-1, 1, len(t))
    return noise * np.exp(-t * (26 if kind == "snare" else 95))


def compose(name):
    bpm, root, scale, chords, melody, drums = SONGS[name]
    rng = np.random.default_rng(len(name))
    half = 60 / bpm / 2                       # seconds per half beat
    total = int(len(chords) * 8 * half * RATE)
    song = np.zeros(total)

    def add(sound, start_seconds, volume):
        # Notes that ring past the end wrap round to the start, so the loop has no seam.
        at = (int(start_seconds * RATE) + np.arange(len(sound))) % total
        np.add.at(song, at, sound * volume)

    for bar, chord in enumerate(chords):
        start = bar * 8 * half
        for i in range(8):
            now = start + i * half
            bass = scale_note(root - 12, scale, chord + (4 if i in (3, 6) else 0))
            if i % 2 == 0 or drums:
                add(tone(midi_hz(bass), half * 0.95, "triangle", 2), now, 0.32)
            arp = scale_note(root + 12, scale, chord + (0, 2, 4, 2)[i % 4])
            add(tone(midi_hz(arp), half * 1.4, "square" if drums else "triangle", 7), now, 0.055 if drums else 0.14)
            if drums:
                add(drum("hat", rng), now, 0.05)
                if i in (0, 5):
                    add(drum("kick", rng), now, 0.5)
                if i in (2, 6):
                    add(drum("snare", rng), now, 0.13)

    line = melody.replace(" ", "")
    assert len(line) == len(chords) * 8, f"{name}: the melody has {len(line)} steps, the chords need {len(chords) * 8}"
    for i, char in enumerate(line):
        if not char.isdigit():
            continue
        length = 1
        while i + length < len(line) and line[i + length] == ".":
            length += 1
        hz = midi_hz(scale_note(root + 12, scale, int(char)))
        note = tone(hz, length * half * 0.97, "pulse" if drums else "triangle", 1.6)
        add(note, i * half, 0.15 if drums else 0.24)
        add(note, i * half + half * 1.5, 0.045)   # a quiet echo

    song = np.convolve(np.concatenate([song[-8:], song, song[:8]]), np.ones(3) / 3, "same")[8:-8]  # softer edges
    return song / np.abs(song).max() * 0.75


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or SONGS:
        song = compose(name)
        soundfile.write(OUT / f"{name}.ogg", song, RATE, format="OGG", subtype="VORBIS")
        print(f"{name}.ogg  {len(song) / RATE:.1f} s")


if __name__ == "__main__":
    main()
