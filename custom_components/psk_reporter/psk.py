"""Client for PSK Reporter's per-grid activity summary.

Has no Home Assistant imports, so it can be tested and reused on its own.
"""

import re
from dataclasses import dataclass

import aiohttp

ACTIVITY_URL = "https://pskreporter.info/cgi-bin/psk-freq.pl"
TIMEOUT = aiohttp.ClientTimeout(total=30)

# Band edges in Hz, inclusive.
BANDS: dict[str, tuple[int, int]] = {
    "160m": (1_800_000, 2_000_000),
    "80m": (3_500_000, 4_000_000),
    "60m": (5_335_000, 5_405_000),
    "40m": (7_000_000, 7_300_000),
    "30m": (10_000_000, 10_150_000),
    "20m": (14_000_000, 14_350_000),
    "17m": (18_068_000, 18_168_000),
    "15m": (21_000_000, 21_450_000),
    "12m": (24_890_000, 24_990_000),
    "10m": (28_000_000, 29_700_000),
    "6m": (50_000_000, 54_000_000),
    "2m": (144_000_000, 148_000_000),
}

_GRID = re.compile(r"[A-R]{2}([0-9]{2})?")
_SUBSQUARE = re.compile(r"[A-R]{2}[0-9]{2}[A-X]{2}")


@dataclass(frozen=True)
class BandActivity:
    """Activity summed over one band."""

    score: int = 0
    spots: int = 0
    tx: int = 0
    rx: int = 0


class PskReporterError(Exception):
    """PSK Reporter could not provide the activity summary."""


class PskConnectionError(PskReporterError):
    """The request failed, timed out or got a bad status."""


class PskParseError(PskReporterError):
    """The response was not an activity summary."""


class InvalidGrid(ValueError):
    """A grid square PSK Reporter cannot use."""

    def __init__(self, error_key: str) -> None:
        super().__init__(error_key)
        self.error_key = error_key


def normalize_grid(value: str) -> str:
    """Return a 2 or 4 character grid in upper case, or raise InvalidGrid."""
    grid = value.strip().upper()
    if _GRID.fullmatch(grid):
        return grid
    if _SUBSQUARE.fullmatch(grid):
        raise InvalidGrid("grid_too_precise")
    raise InvalidGrid("invalid_grid")


def grid_from_location(latitude: float, longitude: float) -> str:
    """Return the 4 character Maidenhead square containing a location."""
    lon = min(max(longitude, -180.0), 179.999999) + 180.0
    lat = min(max(latitude, -90.0), 89.999999) + 90.0
    return (
        chr(ord("A") + int(lon // 20))
        + chr(ord("A") + int(lat // 10))
        + str(int(lon % 20 // 2))
        + str(int(lat % 10))
    )


def parse(text: str) -> dict[str, BandActivity]:
    """Sum an activity summary by band. Every band is present.

    A real summary always ends with a "# grid ..." line, even when quiet, so a
    reply without one is empty or cut short and is rejected.
    """
    totals = {band: [0, 0, 0, 0] for band in BANDS}
    complete = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("# grid"):
            complete = True
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        try:
            freq, *counts = (int(field) for field in fields)
        except ValueError:
            raise PskParseError(f"Not an activity line: {line!r}") from None
        if len(counts) != 4:
            raise PskParseError(f"Not an activity line: {line!r}")
        for band, (low, high) in BANDS.items():
            if low <= freq <= high:
                totals[band] = [a + b for a, b in zip(totals[band], counts)]
    if not complete:
        raise PskParseError("Activity summary is empty or incomplete")
    return {band: BandActivity(*values) for band, values in totals.items()}


async def fetch(session: aiohttp.ClientSession, grid: str) -> str:
    """Return the raw activity summary for a grid."""
    try:
        async with session.get(
            ACTIVITY_URL, params={"grid": grid}, timeout=TIMEOUT
        ) as response:
            if response.status != 200:
                raise PskConnectionError(f"PSK Reporter returned {response.status}")
            return await response.text()
    except UnicodeDecodeError as err:
        raise PskParseError(f"PSK Reporter sent undecodable text: {err}") from err
    except (aiohttp.ClientError, TimeoutError) as err:
        raise PskConnectionError(f"Could not reach PSK Reporter: {err}") from err


async def fetch_activity(
    session: aiohttp.ClientSession, grid: str
) -> dict[str, BandActivity]:
    """Fetch and parse the activity summary for a grid."""
    return parse(await fetch(session, grid))
