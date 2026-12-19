"""PSK Reporter integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import PskConfigEntry, PskCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: PskConfigEntry) -> bool:
    """Start polling and add the band sensors."""
    coordinator = PskCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PskConfigEntry) -> bool:
    """Remove the band sensors."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(hass: HomeAssistant, entry: PskConfigEntry) -> None:
    """Reload so a new poll interval takes effect."""
    await hass.config_entries.async_reload(entry.entry_id)
