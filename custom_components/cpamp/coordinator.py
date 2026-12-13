"""One shared poll per active report."""

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AccessDenied, ManagerClient, ManagerError
from .const import DEFAULT_INTERVAL, DOMAIN
from .reports import REPORTS, Value, project
from .usage_devices import project_aliases, project_devices


class ReportCoordinator(DataUpdateCoordinator[dict[str, Value]]):
    """Refresh a single report regardless of its subscriber count."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: ManagerClient,
        group: str,
        slots: asyncio.Semaphore,
    ) -> None:
        self.group = group
        self.client = client
        self.slots = slots
        self.started = False
        self.devices = group == "today" and entry.options.get("usage_devices", True)
        self.period = timedelta(
            seconds=max(REPORTS[group].minimum, entry.options.get("interval", DEFAULT_INTERVAL))
        )
        super().__init__(
            hass,
            logging.getLogger(__name__),
            name=f"{DOMAIN} {group}",
            config_entry=entry,
            update_interval=self.period,
            always_update=False,
        )

    def start(self) -> None:
        """Fetch once on first subscription. HA schedules subsequent refreshes."""
        if not self.started:
            self.started = True
            self.hass.async_create_task(self.async_refresh())

    async def _async_update_data(self) -> dict[str, Value]:
        report = REPORTS[self.group]
        try:
            async with self.slots:
                if self.group in {"history", "today"}:
                    raw = await self.client.analytics(
                        self.group == "history", self.hass.config.time_zone, devices=self.devices
                    )
                elif self.group == "status":
                    raw = await self.client.status()
                else:
                    raw = await self.client.request(
                        report.path, params={"limit": "1"} if report.latest else None
                    )
            result = project(self.group, raw)
            if self.group == "aliases":
                result.update(project_aliases(raw))
            if self.devices:
                result.update(project_devices(raw))
        except AccessDenied as err:
            if self.group in {"catalog", "credentials", "provider_keys"}:
                raise UpdateFailed("Inventory access denied") from err
            raise ConfigEntryAuthFailed("Manager Server rejected the admin key") from err
        except ManagerError as err:
            self.update_interval = min(
                (self.update_interval or self.period) * 2, max(self.period, timedelta(minutes=10))
            )
            raise UpdateFailed(str(err)) from err
        self.update_interval = self.period
        return result
