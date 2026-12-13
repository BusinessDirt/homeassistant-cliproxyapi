"""Atomic, versioned checkpoints for already consumed telemetry."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .models import Totals


class Checkpoint:
    """Load and commit counters on Home Assistant's executor."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Totals:
        """Distinguish first use from damaged storage."""
        try:
            with self.path.open(encoding="utf-8") as handle:
                record = json.load(handle)
        except FileNotFoundError:
            return Totals()
        if not isinstance(record, dict) or record.get("version") != 1:
            raise ValueError("Invalid checkpoint version")
        return Totals.restore(record.get("totals"))

    def save(self, totals: Totals) -> None:
        """Synchronously replace the checkpoint, propagating write failures."""
        self.path.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent, mode="w", delete=False) as handle:
            temp = Path(handle.name)
            try:
                json.dump({"version": 1, "totals": totals.counters()}, handle)
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                temp.replace(self.path)
            finally:
                temp.unlink(missing_ok=True)
