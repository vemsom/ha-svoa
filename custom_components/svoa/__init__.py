"""SVOA sophämtning – hämtningsdatum från Stockholm Vatten och Avfall."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SvoaApiClient
from .const import CONF_ADDRESS, DOMAIN
from .coordinator import SvoaCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]

type SvoaConfigEntry = ConfigEntry[SvoaCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: SvoaConfigEntry) -> bool:
    """Sätt upp en konfigurationspost."""
    address = entry.data[CONF_ADDRESS]
    client = SvoaApiClient(async_get_clientsession(hass), address)
    coordinator = SvoaCoordinator(hass, client, address)

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SvoaConfigEntry) -> bool:
    """Ta ner en konfigurationspost."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def _async_reload_entry(hass: HomeAssistant, entry: SvoaConfigEntry) -> None:
    """Ladda om integrationen när adressen ändras via options."""
    await hass.config_entries.async_reload(entry.entry_id)
