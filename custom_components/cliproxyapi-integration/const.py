"""Integration settings."""

DOMAIN = "cliproxyapi-integration"
DEFAULT_INTERVAL = 15
METRICS = (
    "requests",
    "failed",
    "tokens",
    "input_tokens",
    "output_tokens",
    "malformed",
    "credentials_count",
    "models_count",
    "provider_keys_count",
)
