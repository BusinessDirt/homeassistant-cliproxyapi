from homeassistant import config_entries


class CLIProxyAPIIntegrationConfigFlow(config_entries.ConfigFlow, domain="cliproxyapi-integration"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return self.async_create_entry(title="CLIProxyAPI Integration", data={})
