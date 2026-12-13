# CPA Manager Plus for Home Assistant

Track CPA Manager Plus (CPAMP) traffic, estimated USD cost, token usage, cache efficiency, latency and collector health. The integration provides 97 manager sensors and 6 binary sensors. It enables 27 common metrics by default and shares four reports between them.

## Install

Configure [CPAMP Manager Server](https://cpamp-docs.seakee.dev/en/operations/manager-server.html) in full mode and confirm that the monitoring page shows usage. If upgrading from 0.x, read the migration notes below first.

### With HACS

1. Open **HACS → ⋮ → Custom repositories**. Add `https://github.com/BusinessDirt/homeassistant-cliproxyapi` as an **Integration**.
2. Find **CPA Manager Plus** in HACS and select **Download**.
3. Restart Home Assistant and follow the setup steps below.

### Manual installation

Copy the repository's `custom_components/cpamp` folder into your Home Assistant configuration directory under `custom_components/`. No release is required. Alternatively, download `cpamp.zip` from [GitHub Releases](https://github.com/BusinessDirt/homeassistant-cliproxyapi/releases) once published and extract it **inside** `/config/custom_components/cpamp/`. Check that `manifest.json` is directly inside `cpamp/`, then restart Home Assistant.

### Setup

Open **Settings → Devices & services → Add integration → CPA Manager Plus**. Enter the Manager Server base URL (usually `http://<host>:18317`) and CPAMP admin key. Use a host reachable from Home Assistant and HTTPS across untrusted networks.

## Upgrade from 0.x

Disable the old CLIProxyAPI entry before starting the CPAMP collector. Both consumers draw from the same queue and can split usage events. Install the new directory and add a fresh CPAMP entry. Existing recorder history belongs to the old entities. New totals reflect CPAMP's available history, including events collected while Home Assistant was offline. Update dashboards and automations to use the new entity IDs.

## Credential and API key devices

Open the CPA Manager Plus integration's device list. Each credential and client API key with recorded traffic today has its own device linked to the manager. New devices appear on the next daily analytics refresh. Known devices survive restarts. An idle device shows zero daily counters after midnight, with unknown latency, success rate and last activity.

Each device enables six sensors by default — requests, failures, input tokens, output tokens, total tokens and estimated cost. Enable successful requests, success rate, cached tokens, cache reads, cache creation, average latency, last activity and model count from the device page.

Credential names use the provider and CPAMP label, with a masked account or credential filename as a fallback. Client keys use CPAMP’s API key aliases. Unnamed keys appear as **Client API key**, **Client API key (2)** and so on. The integration checks aliases every 30 minutes while key devices are present. You can give a device a custom name in Home Assistant, which takes precedence over automatic updates.

**Client and provider devices** show two sides of each request. A client API key authenticates an application to the proxy. The proxy uses a provider credential to reach a service such as Gemini or Codex. One client using both a Gemini AI Studio key and a Codex OAuth account can therefore produce three devices. Use the manager totals for overall usage.

**Why are there more devices than configured credentials?** These devices represent usage groups. CPAMP groups events by credential filename, then falls back to the auth index or usage source when metadata is missing. Check the device’s **Model** field for the grouping source. A *shared auth index* marker means multiple groups in the current report reference the same index. Earlier devices stay registered across days, so check **Requests today** for activity. Credential and client key reports describe the same traffic from two perspectives. Adding their totals together would double count requests.

Turn off **Create daily usage devices** in integration options to omit these breakdowns. Large deployments can use this setting to reduce the number of entities and the size of the analytics response.

## Sensors and polling

Enable optional sensors from the device's entity list. Integration options can increase the minimum polling interval across reports.

| Report | Measurements | Minimum interval |
| --- | --- | --- |
| Today's analytics | Requests by outcome, token breakdown, estimated cost, success and cache-hit rates, average and p95 latency, p95 time to first token, approximate tasks and failures | 1 min |
| Recent throughput | Requests and tokens per minute over the past 30 minutes, supplied with today's analytics | 1 min |
| Historical analytics | All-time requests, failures, tokens, estimated costs, rates and average latency | 15 min |
| Server status | Collector state, transport, ingestion times, insertions, skips, dead letters, migration, SQLite size and checkpoint health | 1 min |
| Accounts | Pending account actions and active quota cooldowns | 5 min |
| Inspection | Latest run status, sample and account action counts | 10 min |
| Inventory and archives | Observed models and sample coverage, advertised models, credentials, provider keys, archive totals and latest run | 15 min |
| Pricing and maintenance | Priced model and key alias counts, reclaimable space, archive readiness and retained event dates | 30 min |

**Observed models** counts models in the manager's usage sample. Check **Model sample truncated** for coverage. **Advertised models** reads the model catalog through the manager's model-list proxy. If the catalog requires authentication, enter a CPA client API key in integration options. The model-list proxy forwards that credential to CPA. Keep your CPAMP admin key in the setup form only.

Today follows Home Assistant's timezone. CPAMP supplies historical totals directly. Costs depend on configured model prices. Missing percentiles, incomplete archive coverage and unavailable pricing can produce unknown states. Imports, archive maintenance and repricing can revise history.

## Development

Use Python 3.13 and the pinned Home Assistant test dependencies. From a virtual environment run `pip install -r requirements-dev.txt`, `pytest`, `ruff check .`, `ruff format --check .`, and `mypy -p custom_components.cpamp`. See [architecture](docs/architecture.md).

## Publish a release

Merge the workflow and intended changes into the default branch (`master`) and push to GitHub. Set `version` in `custom_components/cpamp/manifest.json` to a new `MAJOR.MINOR.PATCH` value for each release. The first release is ready as `1.0.0`.

On GitHub, open **Actions → Release CPA Manager Plus → Run workflow**, select **master**, and click **Run workflow**. This publishes immediately after lint, formatting, type checks, tests and packaging succeed. The workflow uses the repository's GitHub token to create the tag (for example `v1.0.0`) at the selected commit and publish generated notes with `cpamp.zip` for HACS and manual installs. Existing tags are rejected. Pushing commits alone never publishes a release.
