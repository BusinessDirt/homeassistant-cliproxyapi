"""Checkpoint model tests."""

from importlib import import_module

import pytest

Totals = import_module("custom_components.cliproxyapi-integration.models").Totals


def test_mixed_batch_and_restart():
    record = {"failed": True, "tokens": {"total_tokens": 5}, "request_id": "shared"}
    totals = Totals().accumulate([record, "broken", record])
    assert Totals.restore(totals.counters()) == Totals(2, 2, 10, 1)
    with pytest.raises(ValueError):
        Totals.restore({"requests": 1})


def test_upgrade_preserves_aggregate_and_starts_breakdown(tmp_path):
    import json

    checkpoint = import_module("custom_components.cliproxyapi-integration.storage").Checkpoint(
        tmp_path / "store"
    )
    checkpoint.path.write_text(
        json.dumps(
            {"version": 1, "totals": {"requests": 2, "failed": 1, "tokens": 31, "malformed": 0}}
        )
    )
    updated = checkpoint.load().accumulate(
        [{"failed": False, "tokens": {"total_tokens": 12, "input_tokens": 8, "output_tokens": 3}}]
    )
    checkpoint.save(updated)
    assert checkpoint.load() == Totals(3, 1, 43, 0, 8, 3)
    assert json.loads(checkpoint.path.read_text())["version"] == 2
