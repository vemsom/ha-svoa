"""Parser för SVOA:s publika JSON-svar.

Modulen importerar medvetet ingenting från Home Assistant, så att logiken kan
testas med ren pytest och återanvändas utanför HA.

API:et (`.../nar-kommer-sopbilen/Search` och `.../AutoCompleteMe`) svarar alltid
HTTP 200, även vid fel. Formerna som förekommer, verifierade live 2026-12-03:

* `[{"group": ..., "fetchFrequency": ..., "executionDate": "2026-12-11",
   "weekday": "Fredag"}, ...]` – normal lista, en post per kärl.
* `[]` – adressen finns inte (men formatet var giltigt).
* `{"error": "Internal Server Error", "message": "Invalid address format"}`
  – adressen matchade inte förväntat format (t.ex. bara gatunamn).
* En HTML-felsida från IIS/ASP.NET i stället för JSON.
* UTF-8 med BOM.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from .exceptions import SvoaAddressError, SvoaInvalidResponseError

_WHITESPACE = re.compile(r"\s+")

_SV_WEEKDAYS = (
    "Måndag",
    "Tisdag",
    "Onsdag",
    "Torsdag",
    "Fredag",
    "Lördag",
    "Söndag",
)

# Tecken som inte får ingå i en entity_id/unique_id men som förekommer i
# svenska gatunamn och kärlnamn.
_TRANSLITERATION = str.maketrans(
    {
        "å": "a",
        "ä": "a",
        "ö": "o",
        "é": "e",
        "ü": "u",
        "à": "a",
        "æ": "ae",
        "ø": "o",
    }
)


@dataclass(frozen=True)
class Suggestion:
    """En adress från autocomplete-listan."""

    value: str
    postal_code: str = ""


@dataclass(frozen=True)
class Pickup:
    """En kommande hämtning för ett kärl."""

    group: str
    execution_date: date
    weekday: str
    fetch_frequency: str = ""

    @property
    def group_slug(self) -> str:
        """Stabil nyckel för kärlet, t.ex. ``karl_1_restavfall_och_matavfall``."""
        return slugify(self.group)

    @property
    def execution_date_iso(self) -> str:
        """Hämtningsdatum som ISO-datum (``YYYY-MM-DD``)."""
        return self.execution_date.isoformat()

    def days_until(self, today: date) -> int:
        """Antal dagar kvar till hämtningen (0 = idag)."""
        return (self.execution_date - today).days


def collapse_whitespace(value: str) -> str:
    """Trimma och slå ihop whitespace (API:t är tolerant men svaret ska vara rent)."""
    return _WHITESPACE.sub(" ", value).strip() if value else ""


def slugify(value: str) -> str:
    """Gör om text till en ASCII-slug som fungerar i entity_id och unique_id."""
    lowered = collapse_whitespace(value).lower().translate(_TRANSLITERATION)
    slug = re.sub(r"[^a-z0-9]+", "_", lowered).strip("_")
    return slug or "unknown"


def normalize_address(value: str) -> str:
    """Normalisera en adress för jämförelse och unique_id."""
    return collapse_whitespace(value)


def _decode(payload: object) -> str:
    if isinstance(payload, bytes):
        return payload.decode("utf-8-sig")
    if isinstance(payload, str):
        return payload.lstrip("\ufeff")
    raise SvoaInvalidResponseError(
        f"oväntad svarstyp från SVOA: {type(payload).__name__}"
    )


def _load(payload: object) -> object:
    text = _decode(payload).strip()
    if not text:
        raise SvoaInvalidResponseError("tomt svar från SVOA")
    if text[0] not in "[{":
        # IIS/ASP.NET-felsida, WAF-sida eller liknande.
        raise SvoaInvalidResponseError(
            "svaret från SVOA är inte JSON (troligen en HTML-felsida)"
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError as err:
        raise SvoaInvalidResponseError(f"ogiltig JSON från SVOA: {err}") from err


def _error_payload(data: dict[str, object]) -> str | None:
    """Returnera felmeddelandet om svaret är ett felobjekt, annars None."""
    if "error" not in data and "message" not in data:
        return None
    message = data.get("message") or data.get("error") or "okänt fel"
    return str(message)


def parse_autocomplete(payload: object) -> list[Suggestion]:
    """Parsa ``AutoCompleteMe``-svaret till adressförslag."""
    data = _load(payload)
    if isinstance(data, dict):
        raise SvoaAddressError(_error_payload(data) or "oväntat svar från SVOA")
    if not isinstance(data, list):
        raise SvoaInvalidResponseError("förväntade en JSON-lista med adressförslag")

    suggestions: list[Suggestion] = []
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            continue
        normalized = collapse_whitespace(value)
        if normalized in seen:
            continue
        seen.add(normalized)
        postal = item.get("data")
        suggestions.append(
            Suggestion(
                value=normalized,
                postal_code=str(postal).strip() if isinstance(postal, str) else "",
            )
        )
    return suggestions


def parse_search(payload: object) -> list[Pickup]:
    """Parsa ``Search``-svaret till en lista av ``Pickup``.

    En tom lista är ett giltigt svar: adressen finns i rätt format men har inga
    hämtningar (t.ex. adress som inte ligger i SVOA:s område).
    """
    data = _load(payload)
    if isinstance(data, dict):
        raise SvoaAddressError(_error_payload(data) or "oväntat svar från SVOA")
    if not isinstance(data, list):
        raise SvoaInvalidResponseError("förväntade en JSON-lista med hämtningar")

    pickups: list[Pickup] = []
    for item in data:
        if not isinstance(item, dict):
            raise SvoaInvalidResponseError("hämtningarna innehåller icke-objekt")
        group = item.get("group")
        raw_date = item.get("executionDate")
        if not isinstance(group, str) or not group.strip():
            raise SvoaInvalidResponseError("hämtning saknar kärlnamn (group)")
        if not isinstance(raw_date, str) or not raw_date.strip():
            raise SvoaInvalidResponseError(
                f"hämtning för {group!r} saknar datum (executionDate)"
            )
        try:
            execution_date = date.fromisoformat(raw_date.strip()[:10])
        except ValueError as err:
            raise SvoaInvalidResponseError(
                f"ogiltigt datum {raw_date!r} för {group!r}"
            ) from err

        weekday = item.get("weekday")
        if not isinstance(weekday, str) or not weekday.strip():
            weekday = _SV_WEEKDAYS[execution_date.weekday()]

        frequency = item.get("fetchFrequency")
        pickups.append(
            Pickup(
                group=collapse_whitespace(group),
                execution_date=execution_date,
                weekday=collapse_whitespace(weekday),
                fetch_frequency=collapse_whitespace(frequency)
                if isinstance(frequency, str)
                else "",
            )
        )

    return sorted(pickups, key=lambda p: (p.execution_date, p.group))


def group_pickups(pickups: Iterable[Pickup]) -> dict[str, Pickup]:
    """Indexera hämtningarna på kärlets slug."""
    grouped: dict[str, Pickup] = {}
    for pickup in pickups:
        grouped[pickup.group_slug] = pickup
    return grouped


def next_pickup(pickups: Sequence[Pickup]) -> Pickup | None:
    """Returnera hämtningen som ligger närmast i tiden."""
    if not pickups:
        return None
    return min(pickups, key=lambda p: (p.execution_date, p.group))


def pickups_on_date(pickups: Iterable[Pickup], day: date) -> list[Pickup]:
    """Alla kärl som hämtas ett visst datum."""
    return [p for p in pickups if p.execution_date == day]
