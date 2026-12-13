"""Connect to a CPA Manager Plus installation."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import AccessDenied, InvalidReport, ManagerClient, ManagerError, normalized_url
from .const import DOMAIN, NAME
from .options_flow import PASSWORD, ManagerOptions


class ManagerFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate the manager and create one entry per normalized URL."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> ManagerOptions:
        """Return the options editor."""
        return ManagerOptions()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add a Manager Server."""
        return await self._connect("user", user_input)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Begin credential renewal."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace the key for the original manager URL."""
        return await self._connect("reauth_confirm", user_input)

    async def _connect(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        entry = self._get_reauth_entry() if step == "reauth_confirm" else None
        schema: dict[Any, Any] = {}
        if entry is None:
            schema[vol.Required("base_url")] = TextSelector(
                TextSelectorConfig(type=TextSelectorType.URL)
            )
        schema[vol.Required("admin_key")] = PASSWORD
        errors = {}
        if user_input is not None:
            try:
                base = normalized_url(entry.data["base_url"] if entry else user_input["base_url"])
                key = user_input["admin_key"].strip()
                if not key:
                    raise ValueError
                await ManagerClient(base, key, async_get_clientsession(self.hass)).status()
            except ValueError:
                errors["base"] = "invalid_input"
            except AccessDenied:
                errors["base"] = "invalid_auth"
            except InvalidReport:
                errors["base"] = "invalid_response"
            except ManagerError:
                errors["base"] = "cannot_connect"
            else:
                if entry:
                    return self.async_update_reload_and_abort(
                        entry, data_updates={"admin_key": key}
                    )
                await self.async_set_unique_id(base)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=NAME, data={"base_url": base, "admin_key": key}
                )
        return self.async_show_form(step_id=step, data_schema=vol.Schema(schema), errors=errors)
