"""Aggregate usage without retaining credential or request details."""

from dataclasses import asdict, dataclass, fields, replace


@dataclass(frozen=True, slots=True)
class Totals:
    """Absolute per-entry usage checkpoint."""

    requests: int = 0
    failed: int = 0
    tokens: int = 0
    malformed: int = 0

    @classmethod
    def restore(cls, data: object) -> "Totals":
        """Reject incomplete checkpoints before consuming more events."""
        if not isinstance(data, dict) or set(data) != {f.name for f in fields(cls)}:
            raise ValueError("Invalid checkpoint")
        if any(type(n) is not int or n < 0 for n in data.values()):
            raise ValueError("Invalid checkpoint counter")
        return cls(**data)

    def counters(self) -> dict[str, int]:
        """Serialize only numeric counters."""
        return asdict(self)

    def accumulate(self, events: list[object]) -> "Totals":
        """Add each valid event and count unrecognized records separately."""
        requests = failed = tokens = malformed = 0
        for event in events:
            if isinstance(event, dict) and isinstance(event.get("tokens"), dict):
                total = event["tokens"].get("total_tokens")
                failure = event.get("failed")
                if type(total) is int and total >= 0 and isinstance(failure, bool):
                    requests += 1
                    failed += int(failure)
                    tokens += total
                    continue
            malformed += 1
        return replace(
            self,
            requests=self.requests + requests,
            failed=self.failed + failed,
            tokens=self.tokens + tokens,
            malformed=self.malformed + malformed,
        )
