#!/usr/bin/env python3
"""Rökprov mot SVOA:s riktiga API – kräver bara aiohttp (ingen Home Assistant).

    python scripts/smoke_live.py "Sveavägen 21, Stockholm, 111 34"

Skriver ut adressförslagen för sökordet och de kommande hämtningarna för den
adress som anges. Används för att verifiera att API:t fortfarande svarar som
parsern förväntar sig.
"""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "svoa"

# Ladda parsern/klienten utan att köra custom_components/svoa/__init__.py, som
# importerar Home Assistant.
if "svoa_pkg" not in sys.modules:
    package = types.ModuleType("svoa_pkg")
    package.__path__ = [str(COMPONENT)]  # type: ignore[attr-defined]
    sys.modules["svoa_pkg"] = package

from svoa_pkg.api import SvoaApiClient  # noqa: E402
from svoa_pkg.exceptions import SvoaError  # noqa: E402


async def main(query: str) -> int:
    async with aiohttp.ClientSession() as session:
        client = SvoaApiClient(session)

        suggestions = await client.async_autocomplete(query)
        print(f"Autocomplete för {query!r}: {len(suggestions)} träff(ar)")
        for suggestion in suggestions[:10]:
            print(f"  - {suggestion.value}")

        if not suggestions:
            return 1

        address = suggestions[0].value
        pickups = await client.async_get_pickups(address)
        print(f"\nSearch för {address!r}: {len(pickups)} hämtning(ar)")
        for pickup in pickups:
            print(
                f"  - {pickup.group}: {pickup.execution_date_iso}"
                f" ({pickup.weekday}, {pickup.fetch_frequency})"
            )
    return 0 if pickups else 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(64)
    try:
        raise SystemExit(asyncio.run(main(" ".join(sys.argv[1:]))))
    except SvoaError as err:
        print(f"FEL: {err}")
        raise SystemExit(3) from err
