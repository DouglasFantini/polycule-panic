"""Browser entry point. pygbag (the web build tool) always starts main.py.

On the desktop you can also run it:  python main.py
The block below tells pygbag which extra packages to load in the browser.
"""

# /// script
# dependencies = [
#   "pygame-ce",
#   "pymunk",
# ]
# ///

import asyncio

import pymunk  # noqa: F401  (imported here so pygbag sees it and loads it)

from polycule_panic.__main__ import main

asyncio.run(main())
