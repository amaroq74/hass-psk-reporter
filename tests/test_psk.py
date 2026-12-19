"""Tests for the PSK Reporter client, which has no Home Assistant parts."""

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.psk_reporter.psk import (
    ACTIVITY_URL,
    BANDS,
    BandActivity,
    InvalidGrid,
    PskConnectionError,
    PskParseError,
    fetch,
    grid_from_location,
    normalize_grid,
    parse,
)
from tests.conftest import fixture_text


def test_parse_sums_by_band():
    text = (
        "7070000 10 2 1 3\n"
        "7080000 5 1 0 1\n"
        "14074000 7 4 2 2\n"
        "# frequency score #spots #tx #rx\n"
        "# grid CM87, 5 mins\n"
    )
    result = parse(text)
    assert result["40m"] == BandActivity(15, 3, 1, 4)
    assert result["20m"] == BandActivity(7, 4, 2, 2)
    assert result["80m"] == BandActivity()
    assert list(result) == list(BANDS)


def test_parse_band_edges_inclusive_and_out_of_band_ignored():
    text = (
        "1800000 1 1 0 1\n2000000 2 1 0 1\n2000001 4 1 0 1\n5000000 8 1 0 1\n"
        "# grid CM87, 5 mins\n"
    )
    result = parse(text)
    assert result["160m"].score == 3
    assert sum(band.score for band in result.values()) == 3


def test_parse_quiet_fixture():
    result = parse(fixture_text("quiet.txt"))
    assert all(band == BandActivity() for band in result.values())


def test_parse_busy_fixture():
    result = parse(fixture_text("busy.txt"))
    assert sum(band.score for band in result.values()) > 0
    for band in result.values():
        assert min(band.score, band.spots, band.tx, band.rx) >= 0


@pytest.mark.parametrize("text", ["7070000 10 2 1\n", "7070000 ten 2 1 3\n"])
def test_parse_rejects_malformed_line(text):
    with pytest.raises(PskParseError):
        parse(text)


def test_parse_rejects_html():
    with pytest.raises(PskParseError):
        parse("<html><body>Service Unavailable</body></html>")


def test_parse_tolerates_whitespace():
    clean = parse("7070000 10 2 1 3\n14074000 7 4 2 2\n# grid CM87, 5 mins\n")
    messy = parse(
        "7070000  10 2 1 3\r\n\r\n14074000 7 4 2 2  \r\n# grid CM87, 5 mins\r\n\r\n"
    )
    assert messy == clean


@pytest.mark.parametrize("text", ["", "  \r\n\n", "7070000 10 2 1 3\n"])
def test_parse_rejects_empty_or_truncated(text):
    with pytest.raises(PskParseError):
        parse(text)


def test_normalize_grid():
    assert normalize_grid(" cm87 ") == "CM87"
    assert normalize_grid("cm") == "CM"
    with pytest.raises(InvalidGrid) as err:
        normalize_grid("CM87ux")
    assert err.value.error_key == "grid_too_precise"


@pytest.mark.parametrize("value", ["ZZ99", "C", "CM8", "CM87u", "", "12AB"])
def test_normalize_grid_invalid(value):
    with pytest.raises(InvalidGrid) as err:
        normalize_grid(value)
    assert err.value.error_key == "invalid_grid"


def test_grid_from_location():
    assert grid_from_location(37.5, -122.5) == "CM87"
    assert grid_from_location(40.5, -99.5) == "EN00"
    assert grid_from_location(-33.9, 151.2) == "QF56"


@pytest.mark.parametrize("location", [(0, 0), (90, 180), (-90, -180)])
def test_grid_from_location_edges(location):
    grid = grid_from_location(*location)
    assert normalize_grid(grid) == grid
    assert len(grid) == 4


async def test_fetch_returns_text(hass, aioclient_mock):
    busy = fixture_text("busy.txt")
    aioclient_mock.get(ACTIVITY_URL, params={"grid": "CM87"}, text=busy)
    assert await fetch(async_get_clientsession(hass), "CM87") == busy


@pytest.mark.parametrize(
    "failure",
    [{"status": 500}, {"exc": TimeoutError()}, {"exc": aiohttp.ClientError()}],
)
async def test_fetch_errors(hass, aioclient_mock, failure):
    aioclient_mock.get(ACTIVITY_URL, params={"grid": "CM87"}, **failure)
    with pytest.raises(PskConnectionError):
        await fetch(async_get_clientsession(hass), "CM87")


async def test_fetch_undecodable_body(hass, aioclient_mock):
    aioclient_mock.get(ACTIVITY_URL, params={"grid": "CM87"}, content=b"\xff\xfe\xfa")
    with pytest.raises(PskParseError):
        await fetch(async_get_clientsession(hass), "CM87")
