# CLIProxyAPI for Home Assistant

Copy `custom_components/cliproxyapi-integration` into Home Assistant's `custom_components` directory and restart. Add **CLIProxyAPI Integration** in Settings → Devices & services. Enter the proxy base URL and its management key. Remote installations require remote management access. Enable usage statistics in CLIProxyAPI and configure queue retention to cover your polling interval.

The integration uses Bearer authentication under `/v8/management`. It validates the deployment with `/server/server-id`, accumulates requests, failures and tokens from `/observability/usage/queue`, and retains credential and model counts. Options control polling and entity selection. Use a single queue consumer. Completed batches survive Home Assistant restarts. A lost response, expired event, or crash before a batch reaches disk can leave a gap. See [architecture and verified routes](docs/architecture.md).

## Proxy configuration

These keys use the nested configuration schema from the [verified upstream example](https://github.com/router-for-me/CLIProxyAPI/blob/60c4f9a7395c20c140d244740a766158137efbae/config.example.yaml). Supply your own secret. Enable remote access only when Home Assistant connects from outside the proxy's loopback interface.

```yaml
management:
  allow-remote: true
  secret-key: "replace-with-your-management-secret"
observability:
  usage:
    usage-statistics-enabled: true
    redis-usage-queue-retention-seconds: 300
```

The default poll interval is 15 seconds. Each refresh consumes up to 1,000 records in batches of 100. Choose a polling interval and retention period that can accommodate peak traffic. Totals begin with events still available at installation. The malformed-record counter reports events the integration could not interpret. Sensor selection controls visibility while accounting continues for all usage metrics.

## Development

The test environment uses Python 3.13 and Home Assistant 2026.2.3. From an activated virtual environment, run:

```sh
python -m pip install -r requirements-dev.txt
pytest
ruff check .
ruff format --check .
mypy -p custom_components.cliproxyapi-integration
```

The HTTP transport tests start a temporary server on the loopback interface.
