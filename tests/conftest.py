"""Testhjälp: ladda parsern som ett paket utan Home Assistant.

``custom_components/svoa/__init__.py`` importerar Home Assistant, men parsern och
undantagen är rena Python-moduler. Genom att registrera en skal-paketpost i
``sys.modules`` kan testerna importera ``svoa_parser.parser`` utan att HA
någonsin installeras – det är själva poängen med de här testerna.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "svoa"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if "svoa_parser" not in sys.modules:
    package = types.ModuleType("svoa_parser")
    package.__path__ = [str(COMPONENT)]  # type: ignore[attr-defined]
    sys.modules["svoa_parser"] = package


@pytest.fixture(name="fixture")
def fixture_loader():
    """Läs en fixturfil som bytes (så att BOM-fall kan testas)."""

    def _load(name: str) -> bytes:
        return (FIXTURES / name).read_bytes()

    return _load
