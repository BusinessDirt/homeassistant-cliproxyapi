# Management API and accounting

Verified against [upstream v8 routes](https://github.com/router-for-me/CLIProxyAPI/blob/60c4f9a7395c20c140d244740a766158137efbae/docs/management-api-v8.md), the [HTTP queue handler](https://github.com/router-for-me/CLIProxyAPI/blob/60c4f9a7395c20c140d244740a766158137efbae/internal/api/handlers/management/usage.go), and the [event encoder](https://github.com/router-for-me/CLIProxyAPI/blob/60c4f9a7395c20c140d244740a766158137efbae/internal/redisqueue/plugin.go).

All paths below are GET requests relative to `/v8/management`. Send the plaintext management secret in `Authorization: Bearer <key>`. The server also accepts `X-Management-Key: <key>`. Use HTTPS across untrusted networks. Configure a management secret and allow remote management when HA connects from another host or container. Home mode disables local management. See the [access guide](https://help.router-for.me/management/api).

| Path | Consumer and response |
| --- | --- |
| /server/server-id | Setup checks the deployment UUID in the server-id field without consuming telemetry. Aliases of the same deployment share a unique ID. |
| /observability/usage/queue?count=100 | Polls return an array of up to 100 oldest events. An empty array indicates an empty queue. Each valid event contributes one request, its boolean failed flag and tokens.total_tokens. Input and output sensors separately accumulate tokens.input_tokens and tokens.output_tokens. Missing breakdown fields contribute zero. |
| /config/api-keys | Upstream provider groups and their key entries. An omitted subtree returns 404. Project the response to a count and effective model policies in memory. |
| /config/routing/force-model-prefix | Determines whether prefixed routes also publish a bare ID. An omitted setting defaults to false. |
| /routing/model-definitions/<channel> | Supplies a channel catalog when native provider keys inherit their model list. |
| /credentials | Existing diagnostic gauge counts entries in files. |
| /credentials/models?name=… | Union the registered credential model IDs with the provider inventory before counting. |

The v8 config tree includes observability.usage. Enable usage-statistics-enabled and set redis-usage-queue-retention-seconds above the polling interval and anticipated downtime (default 60 seconds, maximum 3600). Application and request logs under /observability/logs can contain sensitive data. The integration uses only the fields above. Diagnostics expose aggregate counts and polling health.

## Delivery and restart behavior

Run one consumer per proxy. The in-memory queue expires records and pops events before sending its response. A process crash between pop and disk commit, an ambiguous network failure, competing readers or an outage longer than retention can cause undercounts. Exactly-once delivery would require upstream acknowledgement or replay.

Restore entry-specific totals before the first pop. Process bounded batches per refresh, save each absolute checkpoint atomically before fetching more or publishing states, and retain an unsaved checkpoint in memory for retry. Retry failed saves before touching the queue. Track malformed records separately while counting valid siblings. Never deduplicate by request ID because several usage events can share one. Options select visible metrics independently of accumulation. Storage contains only numeric counters.

## Runtime behavior

A config entry owns one coordinator and service device. Legacy entries acquire the proxy UUID on their next setup. The entry ID remains the prefix of entity unique IDs and the checkpoint filename. Reauthentication verifies the deployment UUID before replacing credentials. Setup and reauthentication use the shared Home Assistant HTTP session. Polling uses a Home Assistant-managed session with additional middleware to suppress aiohttp's automatic retry after a dropped connection. Requests disable redirects.

The checkpoint under `.storage/cliproxyapi-integration.<entry_id>` records a schema version and six counters. The coordinator serializes writes, flushes a temporary file and atomically replaces the previous checkpoint. A missing file starts a new counter set. Invalid or unreadable storage stops polling. An outstanding absolute checkpoint survives setup retries in process memory. Removing the config entry deletes its checkpoint.

The coordinator processes at most ten batches of 100 per refresh. Transport and storage failures mark sensors unavailable and double the poll interval up to 60 seconds (or the configured interval if longer). A successful refresh restores the configured interval. Authorization failures start Home Assistant reauthentication. Inventory queries run after usage checkpointing. Enabling only usage sensors skips inventory queries.

Version 2 checkpoints add input and output token counters. Loading version 1 preserves all four old counters. Historical events have already been popped, so the two new counters start at zero.
