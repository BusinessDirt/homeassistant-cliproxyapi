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
