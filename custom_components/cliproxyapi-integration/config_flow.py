import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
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
            session = async_get_clientsession(self.hass)

            try:
                async with session.get(
                    f"{base_url}/v8/management/server/server-id",
                    headers={ "Authorization": f"Bearer {key}" },
                    timeout=aiohttp.ClientTimeout(total=5),
                    allow_redirects=False,
                ) as response:
                    if response.status in (401, 403):
                        errors["base"] = "management_denied"
                    elif response.status == 404:
                        errors["base"] = "endpoint_missing"
                    elif response.status != 200:
                        errors["base"] = "cannot_connect"
                    elif not (await response.json()).get("server-id"):
                        errors["base"] = "unexpected_response"
            except (aiohttp.ContentTypeError, ValueError, AttributeError):
                errors["base"] = "unexpected_response"
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"

            if not errors:
                return self.async_create_entry(
                    title="CLIProxyAPI Integration",
                    data={ "base_url": base_url, "management_key": key },
                )

        return self.async_show_form(
            step_id="user", data_schema=SCHEMA, errors=errors
        )
