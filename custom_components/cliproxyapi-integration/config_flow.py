"""Configure the CLIProxyAPI integration."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from yarl import URL

from .api import (
    CLIProxyAPIAuthenticationError,
    CLIProxyAPIClient,
    CLIProxyAPIConnectionError,
    CLIProxyAPIEndpointNotFoundError,
    CLIProxyAPIResponseError,
)
from .const import DOMAIN
from .options_flow import UsageOptionsFlow

SCHEMA = vol.Schema(
    {
        vol.Required("base_url"): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
        vol.Required("management_key"): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class CLIProxyAPIIntegrationConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Connect to a single CLIProxyAPI deployment."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> UsageOptionsFlow:
        """Create the options flow."""
        return UsageOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Validate a management endpoint and create its entry."""
        errors = {}

        if user_input is not None:
            base_url = user_input["base_url"].strip().rstrip("/")
            key = user_input["management_key"].strip()
            client = CLIProxyAPIClient(base_url, key, async_get_clientsession(self.hass))

            try:
                url = URL(base_url)
                if (
                    url.scheme not in {"http", "https"}
                    or not url.host
                    or url.user is not None
                    or url.query_string
                    or url.fragment
                    or not key
                    or url.port is None
                ):
                    raise ValueError
                identity = await client.async_server_id()
            except ValueError:
                errors["base"] = "invalid_input"
            except CLIProxyAPIAuthenticationError:
                errors["base"] = "management_denied"
            except CLIProxyAPIEndpointNotFoundError:
                errors["base"] = "endpoint_missing"
            except CLIProxyAPIConnectionError:
                errors["base"] = "cannot_connect"
            except CLIProxyAPIResponseError:
                errors["base"] = "unexpected_response"

            if not errors:
                await self.async_set_unique_id(identity)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="CLIProxyAPI Integration",
                    data={"base_url": base_url, "management_key": key},
                )

        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)
