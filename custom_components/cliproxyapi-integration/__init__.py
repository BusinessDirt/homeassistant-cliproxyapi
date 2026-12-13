"""CLIProxyAPI local polling integration."""

from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import CLIProxyAPIClient, single_attempt
from .const import DOMAIN
from .coordinator import UsageCoordinator

type UsageEntry = ConfigEntry[UsageCoordinator]
PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: UsageEntry) -> bool:
    """Restore counters and initialize shared polling."""
    client = CLIProxyAPIClient(
        entry.data["base_url"],
        entry.data["management_key"],
        async_create_clientsession(hass, middlewares=(single_attempt,)),
    )
    coordinator = UsageCoordinator(hass, entry, client)
    entry.runtime_data = coordinator
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: UsageEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: UsageEntry) -> bool:
    """Flush outstanding writes before releasing the entry."""
    await entry.runtime_data.flush()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: UsageEntry) -> None:
    """Remove local accounting when its deployment is removed."""
    path = Path(hass.config.path(".storage", f"{DOMAIN}.{entry.entry_id}"))
    await hass.async_add_executor_job(path.unlink, True)
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
