"""Band score sensors."""

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PskConfigEntry, PskCoordinator
from .psk import BANDS


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PskConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one score sensor per band."""
    async_add_entities(
        BandScoreSensor(entry.runtime_data, entry, band) for band in BANDS
    )


class BandScoreSensor(CoordinatorEntity[PskCoordinator], SensorEntity):
    """Summed activity score for one band."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:gauge"
    _unrecorded_attributes = frozenset({"spots", "tx", "rx"})

    def __init__(
        self, coordinator: PskCoordinator, entry: PskConfigEntry, band: str
    ) -> None:
        super().__init__(coordinator)
        self._band = band
        self._attr_name = f"{band} score"
        self._attr_unique_id = f"{entry.entry_id}_{band}_score"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="PSK Reporter",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        return self.coordinator.data[self._band].score

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        activity = self.coordinator.data[self._band]
        return {"spots": activity.spots, "tx": activity.tx, "rx": activity.rx}
