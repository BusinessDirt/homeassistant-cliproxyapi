"""Integration entry points with a simulated v8 management service."""

from importlib import import_module
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "cliproxyapi-integration"
PACKAGE = f"custom_components.{DOMAIN}"
api = import_module(f"{PACKAGE}.api")
co = import_module(f"{PACKAGE}.coordinator")
IDENTITY = "ace10fc3-8e99-4af4-a31e-59120285e9af"
DATA = {"base_url": "https://proxy.invalid", "management_key": "test-key"}
EVENT = {"tokens": {"total_tokens": 9, "input_tokens": 6, "output_tokens": 2}, "failed": False}


@pytest.fixture
def client():
    obj = AsyncMock(spec=api.CLIProxyAPIClient)
    obj.async_server_id.return_value = IDENTITY
    obj.async_get_credentials.return_value = []
    obj.async_get_model_ids.return_value = {"shared", "oauth"}
    obj.async_get_providers.return_value = api.Providers(2, frozenset())
    obj.async_provider_models.return_value = {"shared", "provider"}
    obj.async_pop_usage.return_value = []
    return obj


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    "error,expected",
    [
        (api.CLIProxyAPIConnectionError, "cannot_connect"),
        (api.CLIProxyAPIAuthenticationError, "management_denied"),
        (api.CLIProxyAPIResponseError, "unexpected_response"),
        (None, None),
    ],
)
async def test_user_flow(hass, client, error, expected):
    client.async_server_id.side_effect = error
    with (
        patch.object(
            import_module(PACKAGE + ".config_flow"), "CLIProxyAPIClient", return_value=client
        ),
        patch.object(import_module(PACKAGE), "async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
        if error:
            assert result["errors"] == {"base": expected}
        else:
            assert result["result"].unique_id == IDENTITY
        client.async_pop_usage.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_poll_restart_and_sensors(hass, client, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / ".storage").mkdir(exist_ok=True)
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    entry.add_to_hass(hass)
    client.async_pop_usage.side_effect = [[EVENT, "bad"], [], [EVENT]]
    with patch.object(import_module(PACKAGE), "CLIProxyAPIClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        sensor = hass.states.get("sensor.cliproxyapi_tokens") or hass.states.get(
            "sensor.cliproxyapi_total_tokens"
        )
        assert sensor.state == "9"
        for name, count in (
            ("input_tokens", 6),
            ("output_tokens", 2),
            ("provider_keys", 2),
            ("models", 3),
        ):
            assert hass.states.get("sensor.cliproxyapi_" + name).state == str(count)
        assert sensor.attributes["state_class"] == "total_increasing"
        assert entry.runtime_data.totals.malformed == 1
        await entry.runtime_data.async_refresh()
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert entry.runtime_data.totals.tokens == 18
        assert entry.runtime_data.totals.requests == 2


async def test_disk_failure_retries_before_next_pop(hass, client, tmp_path):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    coord = co.UsageCoordinator(hass, entry, client)
    coord.checkpoint.path = tmp_path / "checkpoint"
    client.async_pop_usage.side_effect = [[EVENT], []]
    with patch.object(coord.checkpoint, "save", side_effect=OSError):
        for _ in range(2):
            with pytest.raises(UpdateFailed):
                await coord._async_update_data()
        assert client.async_pop_usage.await_count == 1
    assert (await coord._async_update_data()).totals.tokens == 9
    assert coord.checkpoint.load().requests == 1


@pytest.mark.parametrize(
    "error,expected",
    [
        (api.CLIProxyAPIAuthenticationError, ConfigEntryAuthFailed),
        (api.CLIProxyAPIConnectionError, UpdateFailed),
    ],
)
async def test_poll_errors(hass, client, error, expected):
    coord = co.UsageCoordinator(hass, MockConfigEntry(domain=DOMAIN, data=DATA), client)
    client.async_pop_usage.side_effect = error
    with pytest.raises(expected):
        await coord._async_update_data()


async def test_first_refresh_retry_keeps_consumed_batch(hass, client, tmp_path):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    coord = co.UsageCoordinator(hass, entry, client)
    client.async_pop_usage.side_effect = [[EVENT], []]
    with patch.object(coord.checkpoint, "save", side_effect=OSError):
        with pytest.raises(UpdateFailed):
            await coord._async_update_data()
    replacement = co.UsageCoordinator(hass, entry, client)
    replacement.checkpoint.path = tmp_path / "checkpoint"
    await replacement._async_setup()
    assert (await replacement._async_update_data()).totals.tokens == 9
    assert replacement.checkpoint.load().requests == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_change_visible_sensors(hass, client, tmp_path):
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    entry.add_to_hass(hass)
    with patch.object(import_module(PACKAGE), "CLIProxyAPIClient", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"interval": 30, "metrics": ["tokens"]}
        )
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()
        assert entry.runtime_data.metrics == {"tokens"}
        assert entry.runtime_data.interval == 30


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_reauth_retains_entry_and_checks_identity(hass, client):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    entry.add_to_hass(hass)
    with (
        patch.object(
            import_module(PACKAGE + ".config_flow"), "CLIProxyAPIClient", return_value=client
        ),
        patch.object(import_module(PACKAGE), "async_setup_entry", return_value=True),
    ):
        flow = await entry.start_reauth_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {**DATA, "management_key": "new-key"}
        )
        assert result["reason"] == "reauth_successful"
        assert entry.data["management_key"] == "new-key"
        client.async_pop_usage.assert_not_awaited()


async def test_damaged_checkpoint_blocks_queue(hass, client, tmp_path):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=IDENTITY)
    coord = co.UsageCoordinator(hass, entry, client)
    coord.checkpoint.path = tmp_path / "checkpoint"
    coord.checkpoint.path.write_text("invalid json")
    with pytest.raises(UpdateFailed):
        await coord._async_setup()
    client.async_pop_usage.assert_not_awaited()
