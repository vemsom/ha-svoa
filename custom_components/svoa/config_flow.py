"""Config flow: adress → autocomplete → välj adress → validera mot Search."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import SvoaApiClient
from .const import CONF_ADDRESS, DOMAIN
from .exceptions import SvoaAddressError, SvoaConnectionError, SvoaInvalidResponseError
from .parser import Suggestion, normalize_address, slugify

_LOGGER = logging.getLogger(__name__)

ADDRESS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ADDRESS): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEXT, autocomplete="street-address")
        )
    }
)


def _select_schema(suggestions: list[Suggestion]) -> vol.Schema:
    """Rullgardinslista med de adresser autocomplete hittade."""
    return vol.Schema(
        {
            vol.Required(CONF_ADDRESS): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=s.value, label=s.value)
                        for s in suggestions
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        }
    )


class SvoaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Lägg till en adress."""

    VERSION = 1

    def __init__(self) -> None:
        self._query: str = ""
        self._suggestions: list[Suggestion] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Steg 1: användaren skriver sin adress."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._query = normalize_address(user_input[CONF_ADDRESS])
            if not self._query:
                errors["base"] = "empty_address"
            else:
                try:
                    self._suggestions = await self._async_autocomplete(self._query)
                except SvoaConnectionError:
                    errors["base"] = "cannot_connect"
                except SvoaInvalidResponseError as err:
                    _LOGGER.debug("Ogiltigt svar från SVOA: %s", err)
                    errors["base"] = "invalid_response"
                except SvoaAddressError:
                    errors["base"] = "no_results"
                else:
                    if not self._suggestions:
                        errors["base"] = "no_results"
                    else:
                        return await self.async_step_select()

        return self.async_show_form(
            step_id="user",
            data_schema=ADDRESS_SCHEMA,
            errors=errors,
            description_placeholders={"example": "Sveavägen 21, Stockholm, 111 34"},
        )

    async def async_step_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Steg 2: välj rätt adress ur listan och validera den."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = normalize_address(user_input[CONF_ADDRESS])
            await self.async_set_unique_id(slugify(address))
            self._abort_if_unique_id_configured()

            try:
                pickups = await self._async_search(address)
            except SvoaConnectionError:
                errors["base"] = "cannot_connect"
            except SvoaInvalidResponseError:
                errors["base"] = "invalid_response"
            except SvoaAddressError:
                errors["base"] = "invalid_address"
            else:
                if not pickups:
                    errors["base"] = "no_pickups"
                else:
                    return self.async_create_entry(
                        title=address, data={CONF_ADDRESS: address}
                    )

        return self.async_show_form(
            step_id="select",
            data_schema=_select_schema(self._suggestions),
            errors=errors,
            description_placeholders={"query": self._query},
        )

    async def _async_autocomplete(self, query: str) -> list[Suggestion]:
        client = SvoaApiClient(async_get_clientsession(self.hass))
        return await client.async_autocomplete(query)

    async def _async_search(self, address: str) -> list:
        client = SvoaApiClient(async_get_clientsession(self.hass))
        return await client.async_get_pickups(address)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        """Tillåt byte av adress utan att ta bort integrationen."""
        return SvoaOptionsFlow()


class SvoaOptionsFlow(OptionsFlow):
    """Byt adress för en befintlig post (samma två steg som config flow)."""

    def __init__(self) -> None:
        self._query: str = ""
        self._suggestions: list[Suggestion] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_address(user_input)

    async def async_step_address(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = self.config_entry.data.get(CONF_ADDRESS, "")

        if user_input is not None:
            self._query = normalize_address(user_input[CONF_ADDRESS])
            if not self._query:
                errors["base"] = "empty_address"
            else:
                try:
                    self._suggestions = await SvoaApiClient(
                        async_get_clientsession(self.hass)
                    ).async_autocomplete(self._query)
                except SvoaConnectionError:
                    errors["base"] = "cannot_connect"
                except SvoaInvalidResponseError:
                    errors["base"] = "invalid_response"
                except SvoaAddressError:
                    errors["base"] = "no_results"
                else:
                    if not self._suggestions:
                        errors["base"] = "no_results"
                    else:
                        return await self.async_step_select()

        return self.async_show_form(
            step_id="address",
            data_schema=self.add_suggested_values_to_schema(
                ADDRESS_SCHEMA, {CONF_ADDRESS: current}
            ),
            errors=errors,
            description_placeholders={"example": "Sveavägen 21, Stockholm, 111 34"},
        )

    async def async_step_select(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self.config_entry

        if user_input is not None:
            address = normalize_address(user_input[CONF_ADDRESS])
            try:
                pickups = await SvoaApiClient(
                    async_get_clientsession(self.hass)
                ).async_get_pickups(address)
            except SvoaConnectionError:
                errors["base"] = "cannot_connect"
            except SvoaInvalidResponseError:
                errors["base"] = "invalid_response"
            except SvoaAddressError:
                errors["base"] = "invalid_address"
            else:
                if not pickups:
                    errors["base"] = "no_pickups"
                else:
                    self.hass.config_entries.async_update_entry(
                        entry,
                        title=address,
                        unique_id=slugify(address),
                        data={**entry.data, CONF_ADDRESS: address},
                    )
                    # Enheten heter adressen – byt namn på den också.
                    registry = dr.async_get(self.hass)
                    if device := registry.async_get_device(
                        identifiers={(DOMAIN, entry.entry_id)}
                    ):
                        registry.async_update_device(device.id, name=address)
                    return self.async_create_entry(title=address, data={})

        return self.async_show_form(
            step_id="select",
            data_schema=_select_schema(self._suggestions),
            errors=errors,
            description_placeholders={"query": self._query},
        )
