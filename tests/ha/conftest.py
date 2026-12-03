"""HA-tester: kräver pytest-homeassistant-custom-component (hoppas över annars)."""

from __future__ import annotations

import importlib.util
import pathlib

import pytest

if importlib.util.find_spec("pytest_homeassistant_custom_component") is None:
    # Ren pytest-körning (t.ex. i en miljö utan Home Assistant): samla inte
    # HA-testerna alls. Parsertesterna i tests/ körs fortfarande.
    collect_ignore_glob = ["*.py"]

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Gör att HA letar integrationer i repots ``custom_components``."""
    return


@pytest.fixture
def hass_config_dir(tmp_path: pathlib.Path) -> str:
    """Tom HA-konfiguration med repots ``custom_components`` länkat."""
    (tmp_path / "custom_components").symlink_to(
        ROOT / "custom_components", target_is_directory=True
    )
    return str(tmp_path)
