"""Numeric usage and inventory sensors."""

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import UsageEntry
from .const import DOMAIN, METRICS
from .coordinator import UsageCoordinator

INVENTORY = {"credentials_count", "models_count", "provider_keys_count"}
DESCRIPTIONS = tuple(
    SensorEntityDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT
        if key in INVENTORY
        else SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC
        if key in INVENTORY or key == "malformed"
        else None,
        native_unit_of_measurement={
            "requests": "requests",
            "tokens": "tokens",
            "input_tokens": "tokens",
            "output_tokens": "tokens",
            "failed": "requests",
            "malformed": "records",
        }.get(key),
        suggested_display_precision=0,
    )
    for key in METRICS
)


async def async_setup_entry(
    hass: HomeAssistant, entry: UsageEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the selected sensors to one service device."""
    async_add_entities(
        UsageSensor(entry, desc) for desc in DESCRIPTIONS if desc.key in entry.runtime_data.metrics
    )


class UsageSensor(CoordinatorEntity[UsageCoordinator], SensorEntity):
    """Expose one aggregate without raw telemetry attributes."""

    _attr_has_entity_name = True

    def __init__(self, entry: UsageEntry, description: SensorEntityDescription) -> None:
        super().__init__(entry.runtime_data)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="CLIProxyAPI",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int | None:
        """Return the latest published value."""
        snapshot = self.coordinator.data
        key = self.entity_description.key
        if key == "credentials_count":
            return snapshot.credentials_count
        if key == "provider_keys_count":
            return snapshot.provider_keys_count
        if key == "models_count":
            return snapshot.models_count
        return snapshot.totals.counters()[key]
