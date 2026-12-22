"""Run pygame without opening a window, so tests work anywhere (even CI)."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pytest  # noqa: E402

from polycule_panic import art, save  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_save():
    """Every test starts with a blank save kept in memory, never on disk."""
    save.use_storage(save.MemoryStorage())
    yield
    save.use_storage(save.MemoryStorage())


@pytest.fixture(autouse=True)
def _fresh_fonts():
    """Tests start and quit pygame over and over, and a font made before a
    quit is broken after it. So no test may reuse another test's fonts."""
    art._font.cache_clear()
    art.text.cache_clear()
