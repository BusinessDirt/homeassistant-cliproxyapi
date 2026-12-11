"""Configure the CLIProxyAPI integration."""

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    CLIProxyAPIAuthenticationError,
    CLIProxyAPIClient,
    CLIProxyAPIConnectionError,
    CLIProxyAPIEndpointNotFoundError,
    CLIProxyAPIResponseError,
)

SCHEMA = vol.Schema(
    {
        vol.Required("base_url"): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        ),
        vol.Required("management_key"): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class CLIProxyAPIIntegrationConfigFlow(config_entries.ConfigFlow, domain="cliproxyapi-integration"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}

        if user_input is not None:
            base_url = user_input["base_url"].strip().rstrip("/")
            key = user_input["management_key"].strip()
            client = CLIProxyAPIClient(base_url, key, async_get_clientsession(self.hass))

            try:
                await client.async_get_config()
            except CLIProxyAPIAuthenticationError:
                errors["base"] = "management_denied"
            except CLIProxyAPIEndpointNotFoundError:
                errors["base"] = "endpoint_missing"
            except CLIProxyAPIConnectionError:
                errors["base"] = "cannot_connect"
            except CLIProxyAPIResponseError:
                errors["base"] = "unexpected_response"

            if not errors:
                return self.async_create_entry(
                    title="CLIProxyAPI Integration",
                    data={"base_url": base_url, "management_key": key},
                )

        return self.async_show_form(
            step_id="user", data_schema=SCHEMA, errors=errors
        )
