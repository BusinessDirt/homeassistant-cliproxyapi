"""Manager Server metrics."""

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ManagerEntry
from .const import DOMAIN, NAME
from .entity import ReportEntity
from .reports import METRICS, Metric, Value
from .usage_devices import DEVICE_METRICS, KINDS


async def async_setup_entry(
    hass: HomeAssistant, entry: ManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Register usage, performance and diagnostic sensors."""
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=NAME,
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    async_add_entities(ManagerSensor(entry, m) for m in METRICS if m.kind != "binary")

    coordinator = entry.runtime_data["today"]
    if not coordinator.devices:
        return
    known: set[str] = set()
    prefix = entry.entry_id + ":"
    restored = {
        identifier.removeprefix(prefix): device.name
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
        for domain, identifier in device.identifiers
        if domain == DOMAIN
        and identifier.startswith(prefix)
        and identifier.removeprefix(prefix).partition("-")[0] in KINDS
    }

    @callback
    def discover() -> None:
        devices = {
            key.removeprefix("device:"): str(value)
            for key, value in (coordinator.data or {}).items()
            if key.startswith("device:")
        }
        names = restored | devices
        new = names.keys() - known
        if new:
            known.update(new)
            async_add_entities(
                UsageDeviceSensor(entry, device, field, metric, names[device])
                for device in sorted(new)
                for field, metric in DEVICE_METRICS.items()
            )

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()
    coordinator.start()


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


class UsageDeviceSensor(ManagerSensor):
    """Daily metric for a credential or client API key attached to the manager."""

    def __init__(
        self, entry: ManagerEntry, device: str, field: str, metric: Metric, name: str | None
    ) -> None:
        super().__init__(entry, metric)
        self.device = device
        self.field = field
        self._attr_unique_id = f"{entry.entry_id}_{device}_{field}"
        self._attr_entity_registry_enabled_default = field in {
            "calls",
            "failure_calls",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "cost",
        }
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}:{device}")},
            name=name or device,
            via_device=(DOMAIN, entry.entry_id),
        )

    @property
    def native_value(self) -> Value:
        """Reset idle daily counters while leaving undefined averages unknown."""
        snapshot = self.coordinator.data or {}
        if f"device:{self.device}" in snapshot:
            return snapshot.get(f"{self.device}:{self.field}")
        kind = self.device.split("-", 1)[0]
        if snapshot.get(f"complete:{kind}") and self.field not in {
            "average_latency_ms",
            "success_rate",
            "last_seen_ms",
        }:
            return 0
        return None
