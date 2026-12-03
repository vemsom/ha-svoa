"""Undantag för SVOA-integrationen.

Hålls medvetet fria från Home Assistant-beroenden så att de kan användas av
parsern och av testerna utan HA installerat.
"""

from __future__ import annotations


class SvoaError(Exception):
    """Basklass för alla fel som integrationen kan rapportera."""


class SvoaConnectionError(SvoaError):
    """Nätverksfel eller timeout mot stockholmvattenochavfall.se."""


class SvoaInvalidResponseError(SvoaError):
    """Servern svarade med något som inte är det förväntade JSON-formatet."""


class SvoaAddressError(SvoaError):
    """Adressen kunde inte tolkas eller gav inga hämtningar."""
