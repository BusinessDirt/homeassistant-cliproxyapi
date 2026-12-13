"""Per-credential and client-key daily reports without raw account data."""

import re
from hashlib import sha256
from typing import Any

from .reports import METRICS, Metric, Value, scalar_value

KINDS = {"credential": "credential_stats", "key": "api_key_stats"}
# Reuse the daily sensor metadata and translations for matching fields.
FIELDS = {
    "total_calls": "calls",
    "success_calls": "success_calls",
    "failure_calls": "failure_calls",
    "success_rate": "success_rate",
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "total_tokens": "total_tokens",
    "cached_tokens": "cached_tokens",
    "cache_read_tokens": "cache_read_tokens",
    "cache_creation_tokens": "cache_creation_tokens",
    "total_cost": "cost",
    "average_latency_ms": "average_latency_ms",
}
DEVICE_METRICS = {
    FIELDS[m.field.removeprefix("summary.")]: m
    for m in METRICS
    if m.group == "today" and m.field.removeprefix("summary.") in FIELDS
}
DEVICE_METRICS["last_seen_ms"] = Metric(
    "today", "last_seen_ms", "Last activity today", kind="timestamp"
)
DEVICE_METRICS["models"] = Metric("today", "models", "Models used today", kind="length")


def _device_id(kind: str, identity: str) -> str:
    return f"{kind}-{sha256(identity.strip().encode()).hexdigest()[:24]}"


def _label(value: Any) -> str:
    """Filter opaque identifiers, URLs and secret-shaped values from display text."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if not text or len(text) > 100 or text in {"-", "unknown"}:
        return ""
    if re.search(
        r"(?i)(://|[/\\]|bearer |sk-|cmp_admin_|AIza|[a-f0-9]{12,}|[A-Za-z0-9_-]{32,})", text
    ):
        return ""
    return re.sub(r"([^@\s])[^@\s]*@", r"\1…@", text)


def project_aliases(data: dict[str, Any]) -> dict[str, Value]:
    """Associate CPAMP aliases with existing opaque key-device identifiers."""
    names: dict[str, Value] = {}
    items = data.get("items")
    if not isinstance(items, list):
        return names
    names["aliases_complete"] = True
    for item in items:
        if not isinstance(item, dict):
            continue
        key_hash = item.get("apiKeyHash")
        alias = _label(item.get("alias"))
        if isinstance(key_hash, str) and key_hash.strip() and alias and alias != key_hash:
            names[_device_id("key", key_hash.lower())] = f"Client API key · {alias}"
    return names


def _credential_name(row: dict[str, Any]) -> tuple[str, str]:
    filename = row.get("auth_file_snapshot")
    if filename:
        source = "Credential file"
    elif row.get("auth_index"):
        source = "Credential index"
    else:
        source = "Usage source"
    label = _label(row.get("auth_label_snapshot")) or _label(row.get("account_snapshot"))
    if not label and isinstance(filename, str):
        label = _label(filename.replace(chr(92), "/").rsplit("/", 1)[-1].removesuffix(".json"))
    provider = _label(row.get("auth_provider_snapshot"))
    if provider and provider.casefold() != label.casefold():
        label = f"{provider} · {label}" if label else provider
    return (f"Provider credential · {label}" if label else source, source)


def project_devices(data: dict[str, Any]) -> dict[str, Value]:
    """Use only opaque device identifiers and scalar measurements in snapshots."""
    values: dict[str, Value] = {}
    coverage = data.get("coverage") or {}
    limits = coverage.get("fidelity_limitations") or []
    indices: dict[str, list[str]] = {}
    for kind, section in KINDS.items():
        rows = data.get(section, [])
        limitation = (
            "credential_metrics_require_raw_events"
            if kind == "credential"
            else "identity_metrics_require_raw_events"
        )
        if not isinstance(rows, list) or limitation in limits:
            continue
        values[f"complete:{kind}"] = True
        for row in rows:
            if not isinstance(row, dict):
                continue
            identity = row.get("id" if kind == "credential" else "api_key_hash")
            if not isinstance(identity, str) or identity.strip() in {"", "-"}:
                continue
            device = _device_id(kind, identity)
            if kind == "credential":
                name, source = _credential_name(row)
                index = row.get("auth_index")
                if isinstance(index, str) and index.strip() not in {"", "-"}:
                    indices.setdefault(index.strip(), []).append(device)
            else:
                name, source = "Client API key", "Client API key"
                values[f"alias_ref:{device}"] = _device_id("key", identity.lower())
            values[f"device:{device}"] = name
            values[f"source:{device}"] = source
            for field, metric in DEVICE_METRICS.items():
                raw = row.get(field)
                if field == "cost" and coverage.get("pricing_unavailable"):
                    raw = None
                values[f"{device}:{field}"] = scalar_value(metric, raw)
    for members in indices.values():
        if len(set(members)) > 1:
            for device in set(members):
                values[f"source:{device}"] = f"{values[f'source:{device}']} (shared auth index)"
    return values
