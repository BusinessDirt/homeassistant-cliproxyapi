"""Report schedules and scalar entity definitions."""

from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from typing import Any

from .api import InvalidReport
from .const import MGMT


@dataclass(frozen=True)
class Report:
    """Minimum polling interval and route for one report."""

    path: str
    minimum: int
    latest: bool = False


REPORTS = {
    "today": Report(MGMT + "/monitoring/analytics", 60),
    "history": Report(MGMT + "/monitoring/analytics", 900),
    "status": Report("/status", 60),
    "maintenance": Report(MGMT + "/usage/maintenance", 1800),
    "archives": Report(MGMT + "/usage/archives", 900, True),
    "inspection": Report(MGMT + "/codex-inspection/runs", 600, True),
    "actions": Report(MGMT + "/account-action-candidates", 300, True),
    "cooldowns": Report("/usage-service/quota-cooldowns", 300),
    "prices": Report(MGMT + "/model-prices", 1800),
    "aliases": Report(MGMT + "/api-key-aliases", 1800),
    "catalog": Report("/v1/models", 900),
    "model_usage": Report(MGMT + "/model-prices/usage-summary", 900),
    "credentials": Report(MGMT + "/auth-files", 900),
    "provider_keys": Report("/v8/management/config/api-keys", 900),
}


@dataclass(frozen=True)
class Metric:
    """One allowlisted field and its Home Assistant presentation."""

    group: str
    field: str
    name: str
    unit: str = ""
    kind: str = "number"
    enabled: bool = False

    @property
    def key(self) -> str:
        """Stable entity suffix independent of the display name."""
        return self.group + "_" + self.field.replace(".", "_").lower()


METRICS: list[Metric] = []


def _add(
    group: str, field: str, name: str, unit: str = "", kind: str = "number", enabled: bool = False
) -> None:
    METRICS.append(Metric(group, field, name, unit, kind, enabled))


for group, label in (("today", "today"), ("history", "all time")):
    for field, name, unit in (
        ("total_calls", "Requests", "requests"),
        ("success_calls", "Successful requests", "requests"),
        ("failure_calls", "Failed requests", "requests"),
        ("zero_token_calls", "Zero-token requests", "requests"),
        ("input_tokens", "Input tokens", "tokens"),
        ("output_tokens", "Output tokens", "tokens"),
        ("total_tokens", "Total tokens", "tokens"),
        ("cached_tokens", "Cached tokens", "tokens"),
        ("cache_read_tokens", "Cache read tokens", "tokens"),
        ("cache_creation_tokens", "Cache creation tokens", "tokens"),
        ("reasoning_tokens", "Reasoning tokens", "tokens"),
        ("success_rate", "Success rate", "%"),
        ("cache_hit_rate", "Cache hit rate", "%"),
        ("total_cost", "Estimated cost", "USD"),
        ("average_cost_per_call", "Average cost per request", "USD/request"),
        ("average_latency_ms", "Average latency", "ms"),
    ):
        _add(
            group,
            "summary." + field,
            f"{name} {label}",
            unit,
            enabled=field
            in {
                "total_calls",
                "failure_calls",
                "total_tokens",
                "input_tokens",
                "output_tokens",
                "total_cost",
                "success_rate",
            },
        )
for field, name, unit in (
    ("p95_latency_ms", "P95 latency today", "ms"),
    ("p95_ttft_ms", "P95 time to first token today", "ms"),
    ("rpm_30m", "Requests per minute (30 min)", "requests/min"),
    ("tpm_30m", "Tokens per minute (30 min)", "tokens/min"),
    ("approx_tasks", "Estimated tasks today", "tasks"),
    ("approx_task_failures", "Estimated task failures today", "tasks"),
    ("approx_task_success_rate", "Estimated task success rate today", "%"),
):
    _add("today", "summary." + field, name, unit, enabled=True)
_add("today", "summary.zero_token_models", "Zero-token models today", kind="length")
for field, name in (
    ("events", "Stored events"),
    ("deadLetters", "Dead letters"),
    ("collector.totalInserted", "Collector insertions"),
    ("collector.totalSkipped", "Collector skips"),
    ("dataMigration.processedRows", "Migration rows processed"),
    ("dataMigration.changedRows", "Migration rows changed"),
    ("dataMigration.appliedRows", "Migration rows applied"),
    ("databaseMaintenance.deferredIndexes", "Deferred indexes"),
    ("databaseMaintenance.offlineJobs", "Offline maintenance jobs"),
    ("database.checkpoint.logFrames", "WAL log frames"),
    ("database.checkpoint.checkpointedFrames", "Checkpointed frames"),
):
    _add("status", field, name, enabled=field in {"events", "deadLetters"})
for field, name in (
    ("collector.collector", "Collector state"),
    ("collector.mode", "Collection mode"),
    ("collector.transport", "Collector transport"),
    ("dataMigration.status", "Migration state"),
):
    _add("status", field, name, kind="text", enabled=field == "collector.collector")
for field, name in (
    ("database.databaseBytes", "Database size"),
    ("database.walBytes", "WAL size"),
    ("database.shmBytes", "Shared memory size"),
    ("database.totalBytes", "Total database disk usage"),
):
    _add("status", field, name, "B")
for field, name in (
    ("collector.lastConsumedAt", "Last event consumed"),
    ("collector.lastInsertedAt", "Last event inserted"),
    ("database.checkpoint.executedAtMs", "Last WAL checkpoint"),
):
    _add("status", field, name, kind="timestamp")
_add("status", "database.checkpoint.durationMs", "WAL checkpoint duration", "ms")
for field, name in (
    ("databaseMaintenance.required", "Database maintenance required"),
    ("databaseMaintenance.performanceDegraded", "Database performance degraded"),
):
    _add("status", field, name, kind="binary", enabled=True)
for field, name in (
    ("raw_archived_event_count", "Archived raw events"),
    ("raw_deleted_event_count", "Deleted raw events"),
    ("storage.freelist_count", "Reclaimable database pages"),
):
    _add("maintenance", field, name)
_add("maintenance", "storage.reclaimable_bytes", "Reclaimable database space", "B")
for field, name in (
    ("migration_ready", "Migration ready"),
    ("hourly_aggregate_ready", "Hourly aggregates ready"),
    ("archive_delete_enabled", "Archive deletion enabled"),
):
    _add("maintenance", "readiness." + field, name, kind="binary")
for field, name in (
    ("raw_min_timestamp_ms", "Oldest retained event"),
    ("raw_max_timestamp_ms", "Newest retained event"),
):
    _add("maintenance", field, name, kind="timestamp")
_add("archives", "total", "Archive runs")
_add("archives", "runs.0.status", "Latest archive state", kind="text")
for field, name, unit in (
    ("event_count", "target events", "events"),
    ("archived_event_count", "archived events", "events"),
    ("deleted_event_count", "deleted events", "events"),
    ("archived_compressed_bytes", "compressed size", "B"),
    ("archived_uncompressed_bytes", "uncompressed size", "B"),
):
    _add("archives", "runs.0." + field, "Latest archive " + name, unit)
_add("inspection", "items.0.status", "Latest inspection state", kind="text")
for field, name in (
    ("totalFiles", "files"),
    ("sampledCount", "sampled accounts"),
    ("probeSetCount", "probe set"),
    ("disabledCount", "disabled accounts"),
    ("enabledCount", "enabled accounts"),
    ("deleteCount", "delete actions"),
    ("disableCount", "disable actions"),
    ("enableCount", "enable actions"),
    ("reauthCount", "reauth actions"),
    ("keepCount", "keep actions"),
):
    _add("inspection", "items.0." + field, "Latest inspection " + name)
_add("inspection", "items.0.finishedAtMs", "Latest inspection finished", kind="timestamp")
_add("actions", "pendingCount", "Pending account actions")
_add("cooldowns", "items", "Active quota cooldowns", kind="length")
_add("prices", "prices", "Priced models", kind="length")
_add("aliases", "items", "API key aliases", kind="length")
_add("catalog", "data", "Advertised models", kind="length")
_add("model_usage", "models", "Observed models", kind="length", enabled=True)
_add("model_usage", "sampled_events", "Events in model sample")
_add("model_usage", "truncated", "Model sample truncated", kind="binary")
_add("credentials", "files", "Configured credentials", kind="length")
_add("provider_keys", "count", "Configured provider keys")

type Value = int | float | str | bool | datetime | None


def _lookup(data: object, path: str) -> Any:
    value = data
    for part in path.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part == "0" and value:
            value = value[0]
        else:
            return None
    return value


def scalar_value(metric: Metric, raw: Any) -> Value:
    """Convert a report field to its Home Assistant representation."""
    if metric.kind == "length":
        return len(raw) if isinstance(raw, (list, dict)) else None
    if metric.kind == "text":
        return raw if isinstance(raw, str) else None
    if metric.kind == "binary":
        return raw if isinstance(raw, bool) else None
    if type(raw) not in (int, float) or not isfinite(raw):
        return None
    if metric.kind == "timestamp":
        return datetime.fromtimestamp(raw / 1000, UTC) if 0 < raw < 253402300800000 else None
    if metric.unit == "%":
        return round(float(raw) * 100, 6)
    return int(raw) if type(raw) is int else float(raw)


def _provider_count(data: dict[str, Any]) -> int:
    count = 0
    for groups in data.values():
        if not isinstance(groups, list):
            raise InvalidReport("Unexpected provider groups")
        for provider in groups:
            if not isinstance(provider, dict) or not isinstance(
                keys := provider.get("keys") or [], list
            ):
                raise InvalidReport("Unexpected provider keys")
            count += sum(isinstance(key, dict) and bool(key.get("api-key")) for key in keys)
    return count


def project(group: str, data: dict[str, Any]) -> dict[str, Value]:
    """Discard raw records and respect CPAMP archive and pricing limitations."""
    coverage: dict[str, Any] = {}
    if group in {"today", "history"}:
        coverage = data.get("coverage") or {}
        if type(_lookup(data, "summary.total_calls")) is not int or not isinstance(coverage, dict):
            raise InvalidReport("Missing analytics summary")
    if group == "provider_keys":
        data = {"count": _provider_count(data)}
    limitations = coverage.get("fidelity_limitations") or []
    if not isinstance(limitations, list):
        raise InvalidReport("Unexpected coverage")
    values: dict[str, Value] = {}
    for metric in METRICS:
        if metric.group != group:
            continue
        value = scalar_value(metric, _lookup(data, metric.field))
        if (
            "core_metrics_require_raw_events" in limitations
            or (coverage.get("pricing_unavailable") and "cost" in metric.field)
            or (
                "extended_summary_metrics_require_raw_events" in limitations
                and metric.field.split(".")[-1]
                in {
                    "p95_latency_ms",
                    "p95_ttft_ms",
                    "approx_tasks",
                    "approx_task_failures",
                    "approx_task_success_rate",
                    "zero_token_models",
                }
            )
        ):
            value = None
        values[metric.key] = value
    return values
