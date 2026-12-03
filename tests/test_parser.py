"""Parsertester mot fixtur-JSON – ren Python, inga HA-beroenden."""

from __future__ import annotations

from datetime import date

import pytest
from svoa_parser.exceptions import SvoaAddressError, SvoaInvalidResponseError
from svoa_parser.parser import (
    Pickup,
    collapse_whitespace,
    group_pickups,
    next_pickup,
    parse_autocomplete,
    parse_search,
    pickups_on_date,
    slugify,
)


def test_parse_search_normal_response(fixture):
    pickups = parse_search(fixture("search_ok.json"))

    assert len(pickups) == 3
    # Sorterat på datum (och kärl vid samma datum), även om svaret inte är det.
    assert [p.group for p in pickups] == [
        "Kärl 1 - restavfall och matavfall",
        "Kärl 2 - papper och plast",
        "Kärl 3 - glas och metall",
    ]
    assert [p.execution_date_iso for p in pickups] == [
        "2026-12-11",
        "2026-12-11",
        "2026-12-18",
    ]
    assert pickups[0].fetch_frequency == "Varannan vecka"
    assert pickups[0].weekday == "Fredag"
    assert pickups[2].fetch_frequency == "Var 4:e vecka"


def test_parse_search_accepts_bytes_and_string(fixture):
    raw = fixture("search_ok.json")
    assert parse_search(raw) == parse_search(raw.decode("utf-8"))


def test_parse_search_handles_utf8_bom(fixture):
    raw = b"\xef\xbb\xbf" + fixture("search_ok.json")
    assert len(parse_search(raw)) == 3


def test_parse_search_empty_list_means_no_pickups(fixture):
    assert parse_search(fixture("search_empty.json")) == []


def test_parse_search_error_object_is_address_error(fixture):
    with pytest.raises(SvoaAddressError) as excinfo:
        parse_search(fixture("search_invalid_format.json"))
    assert "Invalid address format" in str(excinfo.value)


def test_parse_search_html_page_is_invalid_response(fixture):
    with pytest.raises(SvoaInvalidResponseError):
        parse_search(fixture("search_error_page.html"))


@pytest.mark.parametrize("payload", ["", "   ", "OK", None, 12, b"\x00\x01"])
def test_parse_search_rejects_non_json(payload):
    with pytest.raises(SvoaInvalidResponseError):
        parse_search(payload)


def test_parse_search_requires_execution_date(fixture):
    with pytest.raises(SvoaInvalidResponseError):
        parse_search(fixture("search_missing_date.json"))


def test_parse_search_derives_weekday_when_missing(fixture):
    (pickup,) = parse_search(fixture("search_missing_weekday.json"))
    assert pickup.execution_date == date(2026, 12, 11)
    assert pickup.weekday == "Fredag"


def test_parse_search_rejects_bad_date():
    payload = '[{"group": "Kärl 1", "executionDate": "11/12/2026"}]'
    with pytest.raises(SvoaInvalidResponseError):
        parse_search(payload)


def test_parse_autocomplete_dedupes(fixture):
    suggestions = parse_autocomplete(fixture("autocomplete_ok.json"))

    assert [s.value for s in suggestions] == [
        "Exempelgatan 12, Exempelstad, 123 45",
        "Exempelgatan 12A, Exempelstad, 123 45",
    ]
    assert suggestions[0].postal_code == "123 45"


def test_parse_autocomplete_empty(fixture):
    assert parse_autocomplete(fixture("autocomplete_empty.json")) == []


def test_parse_autocomplete_error_object(fixture):
    with pytest.raises(SvoaAddressError):
        parse_autocomplete(fixture("search_invalid_format.json"))


def test_parse_autocomplete_html(fixture):
    with pytest.raises(SvoaInvalidResponseError):
        parse_autocomplete(fixture("search_error_page.html"))


def test_group_pickups_uses_slug_key(fixture):
    grouped = group_pickups(parse_search(fixture("search_ok.json")))

    assert set(grouped) == {
        "karl_1_restavfall_och_matavfall",
        "karl_2_papper_och_plast",
        "karl_3_glas_och_metall",
    }
    assert grouped["karl_2_papper_och_plast"].group == "Kärl 2 - papper och plast"


def test_next_pickup_and_days_until(fixture):
    pickups = parse_search(fixture("search_ok.json"))
    upcoming = next_pickup(pickups)

    assert upcoming is not None
    assert upcoming.execution_date_iso == "2026-12-11"
    assert upcoming.days_until(date(2026, 12, 4)) == 7
    assert upcoming.days_until(date(2026, 12, 11)) == 0
    assert next_pickup([]) is None


def test_pickups_on_date(fixture):
    pickups = parse_search(fixture("search_ok.json"))
    same_day = pickups_on_date(pickups, date(2026, 12, 11))

    assert [p.group for p in same_day] == [
        "Kärl 1 - restavfall och matavfall",
        "Kärl 2 - papper och plast",
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Kärl 1 - restavfall och matavfall", "karl_1_restavfall_och_matavfall"),
        ("Kärl 3 - glas och metall", "karl_3_glas_och_metall"),
        ("Trädgårdsavfall", "tradgardsavfall"),
        ("  Extra   mellanslag  ", "extra_mellanslag"),
        ("!!!", "unknown"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_collapse_whitespace():
    assert collapse_whitespace("  Dalkarlsgränd   1B,\tBromma  ") == "Dalkarlsgränd 1B, Bromma"
    assert collapse_whitespace("") == ""


def test_pickup_is_frozen():
    pickup = Pickup(group="Kärl 1", execution_date=date(2026, 12, 11), weekday="Fredag")
    with pytest.raises(AttributeError):
        pickup.group = "Kärl 2"  # type: ignore[misc]
