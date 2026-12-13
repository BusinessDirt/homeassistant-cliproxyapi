"""Manager Server metrics."""

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ManagerEntry
from .entity import ReportEntity
from .reports import METRICS, Metric


async def async_setup_entry(
    hass: HomeAssistant, entry: ManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Register usage, performance and diagnostic sensors."""
    async_add_entities(ManagerSensor(entry, m) for m in METRICS if m.kind != "binary")


class ManagerSensor(ReportEntity, SensorEntity):
    """Expose one numeric, textual or timestamp field."""

    def __init__(self, entry: ManagerEntry, metric: Metric) -> None:
        super().__init__(entry, metric)
        self._attr_native_unit_of_measurement = metric.unit or None
        if metric.kind == "timestamp":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        if metric.kind not in {"number", "length"}:
            return
        self._attr_state_class = SensorStateClass.MEASUREMENT
        if metric.unit in {"tokens", "requests", "tasks"} and metric.group in {"today", "history"}:
            self._attr_state_class = (
                SensorStateClass.TOTAL
                if metric.group == "history"
                else SensorStateClass.TOTAL_INCREASING
            )
        if metric.unit == "USD":
            self._attr_state_class = SensorStateClass.TOTAL
            self._attr_device_class = SensorDeviceClass.MONETARY
        elif metric.unit == "ms":
            self._attr_device_class = SensorDeviceClass.DURATION
        elif metric.unit == "B":
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
        self._attr_suggested_display_precision = {
            "USD": 4,
            "USD/request": 6,
            "%": 2,
            "ms": 1,
            "requests/min": 2,
            "tokens/min": 1,
        }.get(metric.unit, 0)

    @property
    def native_value(self) -> int | float | str | datetime | None:
        """Current reported value."""
        return self.value
