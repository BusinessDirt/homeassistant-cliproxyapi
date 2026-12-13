# CLIProxyAPI for Home Assistant

Copy `custom_components/cliproxyapi-integration` into Home Assistant's `custom_components` directory and restart. Add **CLIProxyAPI Integration** in Settings → Devices & services. Enter the proxy base URL and its management key. Remote installations require remote management access. Enable usage statistics in CLIProxyAPI and configure queue retention to cover your polling interval.

The integration uses Bearer authentication under `/v8/management`. It validates the deployment with `/server/server-id`, accumulates requests, failures and tokens from `/observability/usage/queue`, and retains credential and model counts. Options control polling and entity selection. Use a single queue consumer. Completed batches survive Home Assistant restarts. A lost response, expired event, or crash before a batch reaches disk can leave a gap. See [architecture and verified routes](docs/architecture.md).
