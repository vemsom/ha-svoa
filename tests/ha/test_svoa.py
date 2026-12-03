"""Integrationstester mot en riktig Home Assistant-instans (PHACC)."""

from __future__ import annotations

import json
from datetime import date
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.svoa.const import CONF_ADDRESS, DOMAIN
from custom_components.svoa.exceptions import SvoaConnectionError
from custom_components.svoa.parser import Suggestion, parse_search

ADDRESS = "Exempelgatan 12, Exempelstad, 123 45"
FIXTURES = {
    "search": (
        '[{"group": "Kärl 2 - papper och plast", "fetchFrequency": "Varannan vecka",'
        ' "executionDate": "2026-12-11", "weekday": "Fredag"},'
        ' {"group": "Kärl 1 - restavfall och matavfall", "fetchFrequency": "Varannan vecka",'
        ' "executionDate": "2026-12-11", "weekday": "Fredag"},'
        ' {"group": "Kärl 3 - glas och metall", "fetchFrequency": "Var 4:e vecka",'
        ' "executionDate": "2026-12-18", "weekday": "Fredag"}]'
    ),
    "autocomplete": json.dumps(
        [
            {"value": ADDRESS, "data": "123 45"},
            {"value": "Exempelgatan 12A, Exempelstad, 123 45", "data": "123 45"},
        ]
    ),
}

API_METHODS = (
    "custom_components.svoa.api.SvoaApiClient.async_get_pickups",
    "custom_components.svoa.api.SvoaApiClient.async_autocomplete",
)


def _patch_api(pickups=None, suggestions=None, error: Exception | None = None):
    """Patcheta API-klientens båda metoder."""
    get_pickups = (
        AsyncMock(side_effect=error)
        if error is not None
        else AsyncMock(return_value=pickups)
    )
    autocomplete = (
        AsyncMock(side_effect=error)
        if error is not None
        else AsyncMock(return_value=suggestions or [])
    )
    return (
        patch(API_METHODS[0], new=get_pickups),
        patch(API_METHODS[1], new=autocomplete),
    )


async def test_setup_creates_one_sensor_per_bin(hass: HomeAssistant) -> None:
    pickups = parse_search(FIXTURES["search"])
    entry = MockConfigEntry(domain=DOMAIN, title=ADDRESS, data={CONF_ADDRESS: ADDRESS})

    get_pickups, autocomplete = _patch_api(pickups=pickups)
    with get_pickups, autocomplete:
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is not None and entry.state.name == "LOADED"

    bin1 = hass.states.get("sensor.svoa_karl_1_restavfall_och_matavfall")
    assert bin1 is not None
    assert bin1.state == "2026-12-11"
    assert bin1.attributes["group"] == "Kärl 1 - restavfall och matavfall"
    assert bin1.attributes["weekday"] == "Fredag"
    assert bin1.attributes["fetch_frequency"] == "Varannan vecka"
    assert bin1.attributes["days_until"] == (date(2026, 12, 11) - dt_util.now().date()).days

    bin3 = hass.states.get("sensor.svoa_karl_3_glas_och_metall")
    assert bin3 is not None and bin3.state == "2026-12-18"

    summary = hass.states.get("sensor.svoa_next_pickup")
    assert summary is not None
    assert summary.state == "2026-12-11"
    assert summary.attributes["groups"] == [
        "Kärl 1 - restavfall och matavfall",
        "Kärl 2 - papper och plast",
    ]
    assert summary.attributes["days_until"] == (
        date(2026, 12, 11) - dt_util.now().date()
    ).days


async def test_coordinator_keeps_entities_when_api_fails(hass: HomeAssistant) -> None:
    pickups = parse_search(FIXTURES["search"])
    entry = MockConfigEntry(domain=DOMAIN, title=ADDRESS, data={CONF_ADDRESS: ADDRESS})

    get_pickups, autocomplete = _patch_api(pickups=pickups)
    with get_pickups, autocomplete:
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert hass.states.get("sensor.svoa_next_pickup").state == "2026-12-11"

    failing = AsyncMock(side_effect=SvoaConnectionError("timeout mot SVOA"))
    with patch(API_METHODS[0], new=failing):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    # Entiteterna finns kvar men är otillgängliga – de tas aldrig bort.
    assert coordinator.last_update_success is False
    for entity_id in (
        "sensor.svoa_next_pickup",
        "sensor.svoa_karl_1_restavfall_och_matavfall",
        "sensor.svoa_karl_2_papper_och_plast",
        "sensor.svoa_karl_3_glas_och_metall",
    ):
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        assert state.state == STATE_UNAVAILABLE

    # Nästa lyckade poll ger tillbaka datumen.
    with patch(API_METHODS[0], new=AsyncMock(return_value=pickups)):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get("sensor.svoa_next_pickup").state == "2026-12-11"


async def test_unload_entry(hass: HomeAssistant) -> None:
    pickups = parse_search(FIXTURES["search"])
    entry = MockConfigEntry(domain=DOMAIN, title=ADDRESS, data={CONF_ADDRESS: ADDRESS})

    get_pickups, autocomplete = _patch_api(pickups=pickups)
    with get_pickups, autocomplete:
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.entry_id not in hass.data[DOMAIN]
    # HA lämnar kvar en "restored" platshållare som unavailable – entiteten är
    # inte längre aktiv och datumen är borta.
    state = hass.states.get("sensor.svoa_next_pickup")
    assert state is None or state.state == STATE_UNAVAILABLE


async def test_config_flow_address_select_and_create(hass: HomeAssistant) -> None:
    pickups = parse_search(FIXTURES["search"])
    suggestions = [
        Suggestion(value=ADDRESS, postal_code="123 45"),
        Suggestion(value="Exempelgatan 12A, Exempelstad, 123 45", postal_code="123 45"),
    ]

    get_pickups, autocomplete = _patch_api(pickups=pickups, suggestions=suggestions)
    with get_pickups, autocomplete:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "Exempelgatan 12"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "select"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == ADDRESS
    assert result["data"] == {CONF_ADDRESS: ADDRESS}
    assert hass.states.get("sensor.svoa_next_pickup") is not None


async def test_config_flow_no_results(hass: HomeAssistant) -> None:
    get_pickups, autocomplete = _patch_api(suggestions=[])
    with get_pickups, autocomplete:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "Finstadsgatan 999"}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "no_results"}


async def test_config_flow_cannot_connect(hass: HomeAssistant) -> None:
    get_pickups, autocomplete = _patch_api(error=SvoaConnectionError("nere"))
    with get_pickups, autocomplete:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "Exempelgatan 12"}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_flow_changes_address(hass: HomeAssistant) -> None:
    pickups = parse_search(FIXTURES["search"])
    entry = MockConfigEntry(domain=DOMAIN, title=ADDRESS, data={CONF_ADDRESS: ADDRESS})

    get_pickups, autocomplete = _patch_api(pickups=pickups, suggestions=[])
    with get_pickups, autocomplete:
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    new_address = "Exempelgatan 14, Exempelstad, 123 45"
    new_pickups = parse_search(
        '[{"group": "Kärl 1 - restavfall och matavfall",'
        ' "fetchFrequency": "Varannan vecka", "executionDate": "2026-12-25",'
        ' "weekday": "Fredag"}]'
    )

    get_pickups, autocomplete = _patch_api(
        pickups=new_pickups, suggestions=[Suggestion(value=new_address)]
    )
    with get_pickups, autocomplete:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "address"

        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_ADDRESS: "Exempelgatan 14"}
        )
        assert result["step_id"] == "select"

        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_ADDRESS: new_address}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.title == new_address
    assert entry.data[CONF_ADDRESS] == new_address
    assert hass.states.get("sensor.svoa_next_pickup").state == "2026-12-25"
