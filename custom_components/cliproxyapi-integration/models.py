"""Aggregate usage without retaining credential or request details."""

from dataclasses import asdict, dataclass, fields, replace


@dataclass(frozen=True, slots=True)
class Totals:
    """Absolute per-entry usage checkpoint."""

    requests: int = 0
    failed: int = 0
    tokens: int = 0
    malformed: int = 0

    input_tokens: int = 0
    output_tokens: int = 0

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
        requests = failed = tokens = malformed = inputs = outputs = 0
        for event in events:
            if isinstance(event, dict) and isinstance(event.get("tokens"), dict):
                total = event["tokens"].get("total_tokens")
                failure = event.get("failed")
                if type(total) is int and total >= 0 and isinstance(failure, bool):
                    requests += 1
                    failed += int(failure)
                    tokens += total
                    input_count = event["tokens"].get("input_tokens", 0)
                    output_count = event["tokens"].get("output_tokens", 0)
                    valid_input = type(input_count) is int and input_count >= 0
                    valid_output = type(output_count) is int and output_count >= 0
                    inputs += input_count if valid_input else 0
                    outputs += output_count if valid_output else 0
                    malformed += int(not (valid_input and valid_output))
                    continue
            malformed += 1
        return replace(
            self,
            requests=self.requests + requests,
            failed=self.failed + failed,
            input_tokens=self.input_tokens + inputs,
            output_tokens=self.output_tokens + outputs,
            tokens=self.tokens + tokens,
            malformed=self.malformed + malformed,
        )
