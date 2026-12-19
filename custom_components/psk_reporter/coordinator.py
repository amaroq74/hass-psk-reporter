"""Polls PSK Reporter for one grid square."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import CONF_GRID, CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
from .psk import BandActivity, PskReporterError, fetch_activity

_LOGGER = logging.getLogger(__name__)

type PskConfigEntry = ConfigEntry[PskCoordinator]


class PskCoordinator(DataUpdateCoordinator[dict[str, BandActivity]]):
    """Fetches the activity summary for the entry's grid."""

    config_entry: PskConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PskConfigEntry) -> None:
        minutes = entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(minutes=minutes),
        )

    async def _async_update_data(self) -> dict[str, BandActivity]:
        try:
            return await fetch_activity(
                async_get_clientsession(self.hass),
                self.config_entry.data[CONF_GRID],
            )
        except PskReporterError as err:
            raise UpdateFailed(str(err)) from err
