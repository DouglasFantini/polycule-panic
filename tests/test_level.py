from polycule_panic import settings
from polycule_panic.level import LEVELS_DIR, load_level, parse_level

T = settings.TILE_SIZE


def test_parse_finds_spawns_and_merges_rows():
    level = parse_level(
        """
# a comment line is ignored
.P..E.
XXX.XX
"""
    )
    assert level.width == 6 * T
    assert level.height == 2 * T
    assert level.hero_spawn == (1 * T + T / 2, T / 2)
    assert level.imp_spawns == [(4 * T + T / 2, T / 2)]
    # "XXX.XX" becomes two rectangles, not five tiles
    assert [(r.x, r.width) for r in level.solids] == [(0, 3 * T), (4 * T, 2 * T)]


def test_parse_finds_new_tiles():
    level = parse_level(
        """
..|...
C.|^GB
XXXXXX
"""
    )
    assert len(level.gates) == 2
    assert len(level.thorns) == 1
    assert len(level.checkpoints) == 1
    assert level.gossip_spawns == [(4 * T + T / 2, T + T / 2)]
    assert level.boss_spawn == (5 * T + T / 2, T + T / 2)


def test_first_level_loads():
    level = load_level("garden_of_thorns")
    assert level.solids
    assert level.imp_spawns and level.gossip_spawns and level.thorns
    assert len(level.checkpoints) >= 2
    assert level.boss_spawn is not None and level.gates


def test_first_level_rows_are_all_the_same_width():
    """A short row would leave a hole in the floor at the end of the level."""
    lines = (LEVELS_DIR / "garden_of_thorns.txt").read_text().splitlines()
    rows = [r for r in lines if r and not r.startswith("#")]
    assert len({len(r) for r in rows}) == 1
