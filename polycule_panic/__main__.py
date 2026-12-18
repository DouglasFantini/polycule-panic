"""Entry point, so the game starts with:  python -m polycule_panic"""

import asyncio

from polycule_panic.game import Game


async def main() -> None:
    await Game().run()


if __name__ == "__main__":
    asyncio.run(main())
