"""Manage polling frequency and visible sensors."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers import config_validation as cv

from .const import DEFAULT_INTERVAL, METRICS


class UsageOptionsFlow(config_entries.OptionsFlow):
    """Edit per-deployment polling options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show options or save validated values."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    "interval", default=options.get("interval", DEFAULT_INTERVAL)
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
                vol.Required("metrics", default=options.get("metrics", list(METRICS))): vol.All(
                    cv.multi_select({k: k.replace("_", " ").capitalize() for k in METRICS}),
                    vol.Length(min=1),
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
