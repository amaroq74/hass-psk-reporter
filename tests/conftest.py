"""Shared fixtures and helpers."""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.psk_reporter.const import CONF_GRID, DOMAIN
from custom_components.psk_reporter.psk import ACTIVITY_URL

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


def fixture_text(name: str) -> str:
    """Return a recorded PSK Reporter response."""
    return (FIXTURES / name).read_text()


@pytest.fixture
def mock_busy(aioclient_mock):
    """Serve the recorded busy response for CM87."""
    aioclient_mock.get(
        ACTIVITY_URL, params={"grid": "CM87"}, text=fixture_text("busy.txt")
    )
    return aioclient_mock


def serve(aioclient_mock, grid: str = "CM87", **response: Any) -> None:
    """Replace whatever is served for a grid with one response."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(ACTIVITY_URL, params={"grid": grid}, **response)


def make_entry(grid: str = "CM87", **options: Any) -> MockConfigEntry:
    """Return a config entry for a grid."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"PSK Reporter {grid}",
        data={CONF_GRID: grid},
        options=options,
        unique_id=grid,
    )


async def setup_entry(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    """Add and set up a config entry for CM87."""
    entry = make_entry(**options)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def advance(hass: HomeAssistant, freezer, minutes: int) -> None:
    """Move the clock forward and run every timer that is due."""
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
