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


def project_devices(data: dict[str, Any]) -> dict[str, Value]:
    """Use only opaque device identifiers and scalar measurements in snapshots."""
    values: dict[str, Value] = {}
    coverage = data.get("coverage") or {}
    limits = coverage.get("fidelity_limitations") or []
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
            digest = sha256(identity.strip().encode()).hexdigest()[:24]
            device = f"{kind}-{digest}"
            # Expose only a short prefix of CPAMP's opaque index or key hash.
            reference = row.get("auth_index") if kind == "credential" else identity
            fingerprint = digest[:8]
            if isinstance(reference, str) and re.fullmatch(r"[a-fA-F0-9]{12,128}", reference):
                fingerprint = reference[:8].lower()
            label = "Credential" if kind == "credential" else "API key"
            values[f"device:{device}"] = f"{label} {fingerprint}"
            for field, metric in DEVICE_METRICS.items():
                raw = row.get(field)
                if field == "cost" and coverage.get("pricing_unavailable"):
                    raw = None
                values[f"{device}:{field}"] = scalar_value(metric, raw)
    return values
