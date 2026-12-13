"""Shared identity and report subscriptions."""

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ManagerEntry
from .const import DOMAIN, NAME
from .coordinator import ReportCoordinator
from .reports import Metric, Value


class ReportEntity(CoordinatorEntity[ReportCoordinator]):
    """Subscribe only when this entity is enabled."""

    _attr_has_entity_name = True

    def __init__(self, entry: ManagerEntry, metric: Metric) -> None:
        super().__init__(entry.runtime_data[metric.group])
        self.metric = metric
        self._attr_unique_id = f"{entry.entry_id}_{metric.key}"
        self._attr_translation_key = metric.key
        self._attr_entity_registry_enabled_default = metric.enabled
        if metric.group not in {"today", "history"}:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=NAME, entry_type=DeviceEntryType.SERVICE
        )

    async def async_added_to_hass(self) -> None:
        """Start the shared first refresh."""
        await super().async_added_to_hass()
        self.coordinator.start()

    @property
    def value(self) -> Value:
        """Return the scalar or unknown until the first response."""
        return (self.coordinator.data or {}).get(self.metric.key)
