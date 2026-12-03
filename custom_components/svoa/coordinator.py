"""Coordinator som pollar SVOA var 12:e timme."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SvoaApiClient
from .const import DOMAIN, UPDATE_INTERVAL
from .exceptions import SvoaError
from .parser import Pickup, group_pickups, next_pickup

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SvoaData:
    """Ett lyckat poll-svar."""

    address: str
    bins: dict[str, Pickup] = field(default_factory=dict)

    @property
    def next_pickup(self) -> Pickup | None:
        """Närmaste hämtning oavsett kärl."""
        return next_pickup(list(self.bins.values()))


class SvoaCoordinator(DataUpdateCoordinator[SvoaData]):
    """Hämtar hämtningsdatum och behåller entiteterna vid tillfälliga fel.

    Vid fel kastas ``UpdateFailed``: entiteterna avregistreras aldrig, de blir
    bara ``unavailable`` tills nästa lyckade poll.
    """

    def __init__(self, hass: HomeAssistant, client: SvoaApiClient, address: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {address}",
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.address = address

    async def _async_update_data(self) -> SvoaData:
        try:
            pickups = await self.client.async_get_pickups()
        except SvoaError as err:
            raise UpdateFailed(str(err)) from err

        if not pickups:
            raise UpdateFailed(f"inga hämtningar hittades för {self.address}")

        return SvoaData(address=self.address, bins=group_pickups(pickups))
