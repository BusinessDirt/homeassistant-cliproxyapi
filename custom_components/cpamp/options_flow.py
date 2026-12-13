"""Manager polling and catalog access settings."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import DEFAULT_INTERVAL

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class ManagerOptions(config_entries.OptionsFlow):
    """Configure minimum refresh cadence and optional catalog access."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Save validated options and reload."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "interval",
                        default=self.config_entry.options.get("interval", DEFAULT_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=60, max=86400)),
                    vol.Required(
                        "usage_devices",
                        default=self.config_entry.options.get("usage_devices", True),
                    ): bool,
                    vol.Optional(
                        "client_key", default=self.config_entry.options.get("client_key", "")
                    ): PASSWORD,
                }
            ),
        )
