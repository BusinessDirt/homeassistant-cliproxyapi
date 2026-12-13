"""CPA Manager Plus integration."""

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AccessDenied, ManagerClient, ManagerError
from .coordinator import ReportCoordinator
from .reports import REPORTS, project

type ManagerEntry = ConfigEntry[dict[str, ReportCoordinator]]
PLATFORMS = (Platform.SENSOR, Platform.BINARY_SENSOR)


async def async_setup_entry(hass: HomeAssistant, entry: ManagerEntry) -> bool:
    """Authenticate and reuse the setup response for status sensors."""
    client = ManagerClient(
        entry.data["base_url"],
        entry.data["admin_key"],
        async_get_clientsession(hass),
        entry.options.get("client_key", ""),
    )
    try:
        status = await client.status()
    except AccessDenied as err:
        raise ConfigEntryAuthFailed("Manager Server rejected the admin key") from err
    except ManagerError as err:
        raise ConfigEntryNotReady(str(err)) from err
    slots = asyncio.Semaphore(2)
    entry.runtime_data = {
        group: ReportCoordinator(hass, entry, client, group, slots) for group in REPORTS
    }
    coord = entry.runtime_data["status"]
    coord.async_set_updated_data(project("status", status))
    coord.started = True
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ManagerEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ManagerEntry) -> bool:
    """Release subscriptions and stop scheduled updates."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
