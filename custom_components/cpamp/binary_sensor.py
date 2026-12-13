"""Manager Server readiness and health."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ManagerEntry
from .entity import ReportEntity
from .reports import METRICS


async def async_setup_entry(
    hass: HomeAssistant, entry: ManagerEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Register boolean diagnostics."""
    async_add_entities(ManagerFlag(entry, m) for m in METRICS if m.kind == "binary")


class ManagerFlag(ReportEntity, BinarySensorEntity):
    """Expose a boolean report field."""

    @property
    def is_on(self) -> bool | None:
        """Return unknown if the field is absent."""
        value = self.value
        return value if isinstance(value, bool) else None
