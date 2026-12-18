from polycule_panic import settings
from polycule_panic.level import load_level, parse_level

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


def test_test_level_loads():
    level = load_level("test_level")
    assert level.solids
    assert level.imp_spawns
