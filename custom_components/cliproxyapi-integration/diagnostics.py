"""Allowlisted diagnostics for the management integration."""

from homeassistant.core import HomeAssistant

from . import UsageEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: UsageEntry
) -> dict[str, object]:
    """Report only aggregate counters and polling health."""
    coordinator = entry.runtime_data
    return {
        "totals": coordinator.totals.counters(),
        "last_update_success": coordinator.last_update_success,
        "checkpoint_pending": coordinator.pending is not None,
        "interval": coordinator.interval,
    }
