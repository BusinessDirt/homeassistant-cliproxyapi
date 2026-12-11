"""Sensors for CLIProxyAPI."""

from datetime import timedelta
import logging

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CLIProxyAPIClient, CLIProxyAPIError

_LOGGER = logging.getLogger(__name__)
SCAN_INTERVAL = timedelta(seconds=60)


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the credentials sensor for a config entry."""
    client = CLIProxyAPIClient(
        entry.data["base_url"],
        entry.data["management_key"],
        async_get_clientsession(hass),
    )
    async_add_entities(
        [
            CredentialsCountSensor(entry.entry_id, client),
            ModelsCountSensor(entry.entry_id, client),
        ],
        True,
    )


class CredentialsCountSensor(SensorEntity):
    """Count the credential records returned by CLIProxyAPI."""

    _attr_name = "CLIProxyAPI Credentials"
    _attr_icon = "mdi:account-key"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_value = None
    _attr_available = False

    def __init__(self, entry_id: str, client: CLIProxyAPIClient) -> None:
        """Initialize the sensor."""
        self._attr_unique_id = f"{entry_id}_credentials_count"
        self._client = client

    async def async_update(self) -> None:
        """Refresh the credential count without exposing credential details."""
        try:
            credentials = await self._client.async_get_credentials()
        except CLIProxyAPIError as err:
            self._attr_available = False
            _LOGGER.warning("Could not update CLIProxyAPI credentials sensor: %s", type(err).__name__)
            return

        self._attr_native_value = len(credentials)
        self._attr_available = True


class ModelsCountSensor(SensorEntity):
    """Count distinct model IDs registered for enabled credentials."""

    _attr_name = "CLIProxyAPI Models"
    _attr_icon = "mdi:robot-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_value = None
    _attr_available = False

    def __init__(self, entry_id: str, client: CLIProxyAPIClient) -> None:
        """Initialize the sensor."""
        self._attr_unique_id = f"{entry_id}_models_count"
        self._client = client

    async def async_update(self) -> None:
        """Refresh the model count."""
        try:
            model_ids = await self._client.async_get_model_ids()
        except CLIProxyAPIError as err:
            self._attr_available = False
            _LOGGER.warning("Could not update CLIProxyAPI models sensor: %s", type(err).__name__)
            return

        self._attr_native_value = len(model_ids)
        self._attr_available = True
