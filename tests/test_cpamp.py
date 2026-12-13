"""CPAMP transport, reporting and Home Assistant lifecycle tests."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cpamp.api import AccessDenied, InvalidReport, ManagerClient, ManagerError
from custom_components.cpamp.diagnostics import async_get_config_entry_diagnostics
from custom_components.cpamp.reports import METRICS, REPORTS, project

DATA = {"base_url": "https://manager.invalid", "admin_key": "private"}
STATUS = {
    "service": "cpa-manager-plus",
    "events": 44,
    "collector": {"collector": "running", "lastError": "sensitive"},
    "databaseMaintenance": {"required": False},
}
SUMMARY = {
    "summary": {
        "total_calls": 10,
        "success_rate": 0.9,
        "total_tokens": 25,
        "input_tokens": 10,
        "output_tokens": 12,
        "total_cost": 0.001,
        "p95_latency_ms": None,
    }
}


@pytest.fixture
def client():
    with patch("custom_components.cpamp.ManagerClient", autospec=True) as factory:
        instance = factory.return_value
        instance.status.return_value = STATUS
        instance.analytics.return_value = SUMMARY
        instance.request.return_value = {"models": [{"model": "sample"}]}
        yield instance


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_reports_shared(hass, client):
    entry = MockConfigEntry(domain="cpamp", data=DATA, unique_id=DATA["base_url"])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client.status.assert_awaited_once()
    assert client.analytics.await_count == 2
    assert client.request.await_count == 1
    assert client.request.await_args.args[0].endswith("usage-summary")
    states = {state.name: state.state for state in hass.states.async_all()}
    assert states["CPA Manager Plus Total tokens today"] == "25"
    assert states["CPA Manager Plus Success rate today"] in {"90.0", "90"}
    assert states["CPA Manager Plus Database maintenance required"] == "off"
    coord = entry.runtime_data["today"]
    await coord.async_refresh()
    assert coord.data["today_summary_total_tokens"] == 25
    client.analytics.side_effect = ManagerError("Timeout")
    await coord.async_refresh()
    assert not coord.last_update_success
    assert entry.runtime_data["history"].last_update_success
    assert coord.update_interval.total_seconds() == 120
    client.analytics.side_effect = None
    await coord.async_refresh()
    assert coord.update_interval.total_seconds() == 60
    diag = str(await async_get_config_entry_diagnostics(hass, entry))
    assert all(value not in diag for value in ["private", "manager.invalid", "sensitive"])
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    "error,expected",
    [
        (AccessDenied, "invalid_auth"),
        (ManagerError, "cannot_connect"),
        (InvalidReport, "invalid_response"),
        (None, None),
    ],
)
async def test_flow(hass, error, expected):
    with (
        patch.object(ManagerClient, "status", side_effect=error, return_value=STATUS),
        patch("custom_components.cpamp.async_setup_entry", return_value=True),
    ):
        flow = await hass.config_entries.flow.async_init("cpamp", context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], DATA)
        if expected:
            assert result["errors"] == {"base": expected}
        else:
            assert result["result"].unique_id == DATA["base_url"]


async def test_request_boundaries():
    session = MagicMock()
    response = session.request.return_value.__aenter__.return_value
    response.status = 200
    response.json = AsyncMock(return_value=SUMMARY)
    client = ManagerClient(DATA["base_url"], "admin", session, "client")
    await client.analytics(True, "Europe/Berlin")
    call = session.request.call_args
    assert call.args == ("POST", "https://manager.invalid/v0/management/monitoring/analytics")
    assert call.kwargs["headers"] == {"Authorization": "Bearer admin"}
    assert call.kwargs["json"]["include"] == {"summary": True, "summary_profile": "compact"}
    assert call.kwargs["allow_redirects"] is False
    await client.request("/v1/models")
    assert session.request.call_args.kwargs["headers"] == {"Authorization": "Bearer client"}
    await ManagerClient(DATA["base_url"], "admin", session).request("/v1/models")
    assert session.request.call_args.kwargs["headers"] == {}
    response.status = 401
    with pytest.raises(AccessDenied):
        await client.status()


def test_projection():
    assert project("today", SUMMARY)["today_summary_p95_latency_ms"] is None
    assert (
        project("history", {**SUMMARY, "coverage": {"pricing_unavailable": True}})[
            "history_summary_total_cost"
        ]
        is None
    )
    assert project("provider_keys", {"codex": [{"keys": [{"api-key": "secret"}]}]}) == {
        "provider_keys_count": 1
    }
    with pytest.raises(InvalidReport):
        project("history", {"events": []})


def test_catalog_is_complete():
    folder = Path("custom_components/cpamp")
    strings = json.loads((folder / "strings.json").read_text())
    assert strings == json.loads((folder / "translations/en.json").read_text())
    assert len({m.key for m in METRICS}) == len(METRICS)
    assert {m.group for m in METRICS} == REPORTS.keys()
    for metric in METRICS:
        part = "binary_sensor" if metric.kind == "binary" else "sensor"
        assert strings["entity"][part][metric.key]["name"] == metric.name


@pytest.mark.parametrize(
    "group,payload,key,expected",
    [
        ("prices", {"prices": {"a": {}, "b": {}}}, "prices_prices", 2),
        ("cooldowns", {"items": []}, "cooldowns_items", 0),
        ("actions", {"pendingCount": 9, "items": [{}]}, "actions_pendingcount", 9),
        ("inspection", {"items": [{"sampledCount": 7}]}, "inspection_items_0_sampledcount", 7),
        ("archives", {"runs": [], "total": 0}, "archives_runs_0_status", None),
        (
            "maintenance",
            {"storage": {"reclaimable_bytes": 100}},
            "maintenance_storage_reclaimable_bytes",
            100,
        ),
        (
            "status",
            {"collector": {"upstream": "secret_url", "lastError": "secret_error"}},
            "status_collector_collector",
            None,
        ),
        (
            "history",
            {
                "summary": {"total_calls": 5},
                "coverage": {"fidelity_limitations": ["core_metrics_require_raw_events"]},
            },
            "history_summary_total_calls",
            None,
        ),
        (
            "today",
            {"summary": {"total_calls": 0, "cache_hit_rate": 0.41}},
            "today_summary_cache_hit_rate",
            41,
        ),
    ],
)
def test_report_shapes(group, payload, key, expected):
    values = project(group, payload)
    assert values[key] == expected
    assert "secret" not in repr(values)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_reauth_and_options(hass, client):
    entry = MockConfigEntry(domain="cpamp", data=DATA, unique_id=DATA["base_url"])
    entry.add_to_hass(hass)
    with patch.object(ManagerClient, "status", return_value=STATUS):
        flow = await entry.start_reauth_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"admin_key": "new-key"}
        )
        assert result["reason"] == "reauth_successful"
        await hass.async_block_till_done()
        assert entry.data["admin_key"] == "new-key"
        options = await hass.config_entries.options.async_init(entry.entry_id)
        await hass.config_entries.options.async_configure(options["flow_id"], {"interval": 300})
        await hass.async_block_till_done()
        assert entry.runtime_data["today"].update_interval.total_seconds() == 300
        assert entry.runtime_data["history"].update_interval.total_seconds() == 900


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_usage_devices(hass, client):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    entry = MockConfigEntry(domain="cpamp", data=DATA, unique_id=DATA["base_url"])
    entry.add_to_hass(hass)
    row = {
        "id": "user@example.com",
        "auth_index": "1234567890abcdef",
        "auth_label_snapshot": "Personal",
        "auth_provider_snapshot": "Codex",
        "auth_file_snapshot": "personal.json",
        "calls": 4,
        "input_tokens": 31,
        "output_tokens": 11,
        "total_tokens": 42,
        "cost": 0.04,
        "failure_calls": 1,
    }
    aliases = {"items": [{"apiKeyHash": "CLIENT-SECRET", "alias": "Laptop"}]}
    client.request.side_effect = lambda path, **kwargs: (
        aliases if path.endswith("api-key-aliases") else {"models": []}
    )
    client.analytics.return_value = {
        **SUMMARY,
        "credential_stats": [row],
        "api_key_stats": [{**row, "api_key_hash": "client-secret", "total_tokens": 55}],
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = dr.async_get(hass)
    parent = registry.async_get_device(identifiers={("cpamp", entry.entry_id)})

    def children():
        return [
            d
            for d in dr.async_entries_for_config_entry(registry, entry.entry_id)
            if d.via_device_id == parent.id
        ]

    assert len(children()) == 2
    assert {d.model for d in children()} == {"Credential file", "Client API key"}
    key_device = next(d for d in children() if d.model == "Client API key")
    assert key_device.name == "Client API key · Laptop"
    registry.async_update_device(key_device.id, name_by_user="My laptop")
    aliases["items"][0]["alias"] = "Office"
    await entry.runtime_data["aliases"].async_refresh()
    updated = registry.async_get(key_device.id)
    assert updated.name == "Client API key · Office"
    assert updated.name_by_user == "My laptop"
    assert "Provider credential · Codex · Personal" in {d.name for d in children()}
    assert client.analytics.await_count == 2
    coord = entry.runtime_data["today"]
    assert "client-secret" not in repr(coord.data)
    assert "user@example.com" not in repr(coord.data)
    entities = er.async_get(hass)

    def tokens(device):
        sensors = er.async_entries_for_device(entities, device.id, include_disabled_entities=True)
        assert len(sensors) == 14
        assert sum(not s.disabled for s in sensors) == 6
        return hass.states.get(
            next(s.entity_id for s in sensors if s.unique_id.endswith("_total_tokens"))
        ).state

    assert sorted(tokens(d) for d in children()) == ["42", "55"]
    client.analytics.return_value = {
        **SUMMARY,
        "credential_stats": [row, dict(row, id="second", auth_index="aaaaaaaaaaaaaaaa")],
    }
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert len(children()) == 3
    assert len({d.name for d in children()}) == 3
    assert sorted(tokens(d) for d in children()) == ["0", "42", "42"]
    client.analytics.return_value = {"summary": {"total_calls": 0}}
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert [tokens(d) for d in children()] == ["0", "0", "0"]
    assert "Provider credential · Codex · Personal" in {d.name for d in children()}


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_disable_usage_devices(hass, client):
    entry = MockConfigEntry(
        domain="cpamp", data=DATA, unique_id=DATA["base_url"], options={"usage_devices": False}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert all(not call.kwargs["devices"] for call in client.analytics.await_args_list)


async def test_device_breakdown_uses_only_daily_query():
    client = ManagerClient(DATA["base_url"], "admin", MagicMock())
    with patch.object(client, "request", new_callable=AsyncMock) as request:
        await client.analytics(False, "Europe/Berlin", devices=True)
        assert request.call_args.kwargs["query"]["include"] == {
            "summary": True,
            "credential_stats": True,
            "api_key_stats": True,
        }
        await client.analytics(True, "Europe/Berlin", devices=True)
        assert request.call_args.kwargs["query"]["include"] == {
            "summary": True,
            "summary_profile": "compact",
        }


def test_credential_sources_and_private_fallbacks():
    from custom_components.cpamp.usage_devices import project_devices

    rows = [
        {"id": "a", "auth_file_snapshot": "/private/work.json", "auth_index": "1234567890abcdef"},
        {"id": "b", "auth_index": "1234567890abcdef", "account_snapshot": "user@example.com"},
        {"id": "c", "source": "secret", "auth_label_snapshot": "sk-secret"},
    ]
    data = project_devices({"credential_stats": rows})
    assert {v for k, v in data.items() if k.startswith("device:")} == {
        "Provider credential · work",
        "Provider credential · u…@example.com",
        "Usage source",
    }
    assert sum("shared auth index" in str(v) for v in data.values()) == 2
    assert "secret" not in repr(data)
    assert "1234567890abcdef" not in repr(data)


def test_one_client_using_two_providers():
    from custom_components.cpamp.usage_devices import project_devices

    data = project_devices(
        {
            "credential_stats": [
                {"id": "ai-studio", "auth_provider_snapshot": "Gemini", "calls": 3},
                {"id": "codex.json", "auth_provider_snapshot": "Codex", "calls": 2},
            ],
            "api_key_stats": [{"api_key_hash": "client-hash", "calls": 5}],
        }
    )
    calls = {
        name: data[key.removeprefix("device:") + ":calls"]
        for key, name in data.items()
        if key.startswith("device:")
    }
    assert calls == {
        "Client API key": 5,
        "Provider credential · Gemini": 3,
        "Provider credential · Codex": 2,
    }
