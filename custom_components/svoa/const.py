"""Konstanter för SVOA-integrationen."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "svoa"
NAME = "SVOA sophämtning"
MANUFACTURER = "Stockholm Vatten och Avfall"

# Publikt, oautentiserat JSON-API bakom "När kommer sopbilen?".
BASE_URL = (
    "https://www.stockholmvattenochavfall.se"
    "/villa-och-radhus/avfallstjanster/nar-kommer-sopbilen"
)
AUTOCOMPLETE_URL = f"{BASE_URL}/AutoCompleteMe"
SEARCH_URL = f"{BASE_URL}/Search"

CONF_ADDRESS = "address"

# API:t ändras som mest en gång per dygn (nästa hämtningsdatum), så 12 h räcker
# gott och ger ändå ett nytt datum samma dag som sopbilen varit där.
UPDATE_INTERVAL = timedelta(hours=12)

REQUEST_TIMEOUT = 20
USER_AGENT = "home-assistant-svoa/1.1 (+https://github.com/vemsom/ha-svoa)"

ATTRIBUTION = "Data från Stockholm Vatten och Avfall (stockholmvattenochavfall.se)"
