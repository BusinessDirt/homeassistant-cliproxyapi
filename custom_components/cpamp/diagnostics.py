"""Aggregate-only integration diagnostics."""

from homeassistant.core import HomeAssistant

from . import ManagerEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ManagerEntry
) -> dict[str, object]:
    """Report refresh health without connection settings or upstream metadata."""
    return {
        "reports": {
            name: {
                "subscribed_once": coord.started,
                "successful": coord.last_update_success if coord.started else None,
            }
            for name, coord in entry.runtime_data.items()
        }
    }
