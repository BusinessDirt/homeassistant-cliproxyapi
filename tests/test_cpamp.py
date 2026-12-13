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
