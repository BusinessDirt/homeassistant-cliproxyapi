"""Consume bounded batches and publish durable counts."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CLIProxyAPIAuthenticationError, CLIProxyAPIClient, CLIProxyAPIError
from .const import DEFAULT_INTERVAL, DOMAIN, METRICS
from .models import Totals
from .storage import Checkpoint

_LOGGER = logging.getLogger(__name__)
BATCH_SIZE = 100


@dataclass(frozen=True)
class Snapshot:
    """Durable totals and current inventory measurements."""

    totals: Totals
    credentials_count: int | None
    models_count: int | None
    provider_keys_count: int | None


class UsageCoordinator(DataUpdateCoordinator[Snapshot]):
    """Serialize polling and checkpoint every consumed batch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: CLIProxyAPIClient) -> None:
        interval = entry.options.get("interval", DEFAULT_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=interval),
        )
        self.interval: int = interval
        self.client = client
        self.entry = entry
        self.metrics = frozenset(entry.options.get("metrics", METRICS))
        self.checkpoint = Checkpoint(
            Path(hass.config.path(".storage", f"{DOMAIN}.{entry.entry_id}"))
        )
        self.totals = Totals()
        self._lock = asyncio.Lock()
        # Setup retries recreate the coordinator while HA stays alive.
        self._outstanding: dict[str, Totals] = hass.data.setdefault(DOMAIN, {})

    @property
    def pending(self) -> Totals | None:
        """Return the absolute checkpoint awaiting durable storage."""
        return self._outstanding.get(self.entry.entry_id)

    async def _async_setup(self) -> None:
        try:
            identity = await self.client.async_server_id()
            if self.entry.unique_id is None:
                self.hass.config_entries.async_update_entry(self.entry, unique_id=identity)
            elif identity != self.entry.unique_id:
                raise ConfigEntryError("Management URL points to a different deployment")
            self.totals = await self.hass.async_add_executor_job(self.checkpoint.load)
        except CLIProxyAPIAuthenticationError as err:
            raise ConfigEntryAuthFailed("Management access denied") from err
        except (CLIProxyAPIError, ValueError, OSError) as err:
            raise UpdateFailed("Cannot initialize deployment or checkpoint") from err

    async def flush(self) -> None:
        """Retry the exact absolute checkpoint before any further pop."""
        async with self._lock:
            await self._flush_locked()

    async def _flush_locked(self) -> None:
        if self.pending is not None:
            await self.hass.async_add_executor_job(self.checkpoint.save, self.pending)
            self.totals = self.pending
            del self._outstanding[self.entry.entry_id]

    async def _async_update_data(self) -> Snapshot:
        async with self._lock:
            return await self._poll_locked()

    async def _poll_locked(self) -> Snapshot:
        try:
            await self._flush_locked()
            for _ in range(10):
                events = await self.client.async_pop_usage(BATCH_SIZE)
                if events:
                    self._outstanding[self.entry.entry_id] = self.totals.accumulate(events)
                    await self._flush_locked()
                if len(events) < BATCH_SIZE:
                    break
            credentials_count = models_count = provider_keys_count = None
            model_ids: set[str] = set()
            if self.metrics.intersection({"credentials_count", "models_count"}):
                credentials = await self.client.async_get_credentials()
                credentials_count = len(credentials)
                if "models_count" in self.metrics:
                    model_ids = await self.client.async_get_model_ids(credentials)
            if self.metrics.intersection({"provider_keys_count", "models_count"}):
                providers = await self.client.async_get_providers()
                provider_keys_count = providers.count
                if "models_count" in self.metrics:
                    model_ids.update(await self.client.async_provider_models(providers))
                    models_count = len(model_ids)
        except CLIProxyAPIAuthenticationError as err:
            raise ConfigEntryAuthFailed("Management access denied") from err
        except (OSError, CLIProxyAPIError) as err:
            current = self.update_interval or timedelta(seconds=self.interval)
            self.update_interval = min(current * 2, timedelta(seconds=max(self.interval, 60)))
            raise UpdateFailed("Usage refresh failed") from err
        self.update_interval = timedelta(seconds=self.interval)
        return Snapshot(self.totals, credentials_count, models_count, provider_keys_count)
