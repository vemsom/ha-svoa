"""Tunn HTTP-klient mot SVOA:s publika sophämtnings-API."""

from __future__ import annotations

import logging

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import AUTOCOMPLETE_URL, REQUEST_TIMEOUT, SEARCH_URL, USER_AGENT
from .exceptions import SvoaAddressError, SvoaConnectionError
from .parser import Pickup, Suggestion, collapse_whitespace, parse_autocomplete, parse_search

_LOGGER = logging.getLogger(__name__)

__all__ = ["SvoaApiClient"]


class SvoaApiClient:
    """Klient för AutoCompleteMe och Search.

    Ingen autentisering, inga cookies och inga hemligheter – endpoints är
    öppna och returnerar JSON.
    """

    def __init__(self, session: ClientSession, address: str | None = None) -> None:
        self._session = session
        self._address = collapse_whitespace(address) if address else None

    @property
    def address(self) -> str | None:
        """Den adress klienten hämtar datum för."""
        return self._address

    async def _async_get_json(self, url: str, params: dict[str, str]) -> str:
        """Gör GET och returnera råtexten (parsern avgör om den är JSON)."""
        try:
            async with self._session.get(
                url,
                params=params,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json, text/plain, */*",
                },
                timeout=ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                text = await response.text(encoding="utf-8", errors="replace")
                if response.status >= 400:
                    raise SvoaConnectionError(
                        f"SVOA svarade HTTP {response.status} för {url}"
                    )
        except TimeoutError as err:
            raise SvoaConnectionError(f"timeout mot SVOA efter {REQUEST_TIMEOUT}s") from err
        except ClientError as err:
            raise SvoaConnectionError(f"nätverksfel mot SVOA: {err}") from err
        return text

    async def async_autocomplete(self, query: str) -> list[Suggestion]:
        """Hämta adressförslag för en fritextsökning."""
        text = await self._async_get_json(AUTOCOMPLETE_URL, {"query": collapse_whitespace(query)})
        return parse_autocomplete(text)

    async def async_get_pickups(self, address: str | None = None) -> list[Pickup]:
        """Hämta kommande hämtningar för en adress."""
        target = collapse_whitespace(address) if address else self._address
        if not target:
            raise SvoaAddressError("ingen adress angiven")
        text = await self._async_get_json(SEARCH_URL, {"address": target})
        return parse_search(text)
