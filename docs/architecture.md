# CPA Manager Plus reporting

Home Assistant connects only to the configured Manager Server. CPAMP owns queue consumption, persistence and reporting. Polls replace scalar snapshots. Repeating a query never increments a local counter. Removing or restarting Home Assistant leaves the manager's history intact.

The supplied Postman collection lists endpoint families without response examples. Concrete contracts follow [Manager Server source at 6ee54c1](https://github.com/cpamp-hq/cpamp/tree/6ee54c1/apps/manager-server/internal). Requests use `Authorization: Bearer <CPAMP admin key>` except for the forwarded model list. Redirects are disabled. The status check expects service ID `cpa-manager-plus` and an object-valued collector.

| Method and route | Use |
| --- | --- |
| GET /status | Authentication, collector and database metrics. Reuse the setup response for status sensors. |
| POST /v0/management/monitoring/analytics | Read today and all-time summaries. Send `from_ms`, `to_ms`, `now_ms`, `time_zone` and `include.summary=true`. The historical query starts at epoch millisecond 1 and uses `summary_profile=compact`. Today starts at local midnight. |
| GET /v0/management/model-prices/usage-summary | Count observed models, sampled events and the truncation flag. |
| GET /v0/management/model-prices and /v0/management/api-key-aliases | Count prices and aliases. The alias coordinator also resolves client device names from apiKeyHash and alias. |
| GET /usage-service/quota-cooldowns and /v0/management/account-action-candidates?limit=1 | Count cooldowns and server-reported pending actions. |
| GET /v0/management/codex-inspection/runs?limit=1 | Latest inspection counters. |
| GET /v0/management/usage/maintenance and /v0/management/usage/archives?limit=1 | Readiness, storage, archive run count and latest run statistics. |
| GET /v0/management/auth-files and /v8/management/config/api-keys | Optional Manager Server passthrough for configured credential and provider key counts. Requires compatible upstream routes. |
| GET /v1/models | Optional catalog through the manager's model-list proxy. This route forwards the caller's authorization upstream. Use a separate client API key or an anonymous request. |

Each report has one coordinator per entry. Enabled entities share its response. At most two requests per entry run concurrently. Reports without active listeners stay idle after setup. Failures affect the corresponding report and transient failures increase its refresh interval. The integration stores only projected scalars in coordinator data. Diagnostics report refresh health and omit credentials, URLs, raw event records and error messages.

The CPAMP domain requires a new entry because Manager Server has a different URL, authentication authority and accounting source. The upgrade procedure keeps old recorder history separate.

## Child devices

The local-day query includes `credential_stats` and `api_key_stats` when usage devices are enabled. All children subscribe to the same coordinator. The compact history query keeps its original size. The integration hashes the CPAMP credential row ID or client key hash and scopes each device identifier to the config entry and identity type. Rows without an attributable identity are skipped. The projection retains a display label, grouping source and scalar fields. Display names can change without altering device or sensor identifiers. A shared auth index across credential rows is flagged in the device model. The rows keep independent counters and history.

Home Assistant links children through `via_device`. On reload the device registry restores previously discovered identities. A complete daily response without a known identity resets its counters. Explicit archive coverage limitations leave the affected breakdown unknown.
