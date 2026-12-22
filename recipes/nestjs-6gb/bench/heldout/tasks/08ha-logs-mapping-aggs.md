OpenSearch: an index for application logs and a dashboard query. Output exactly two ```json code blocks containing only
the request bodies (no `PUT`/`GET` lines inside the blocks).

1. Body for `PUT /app-logs`: `settings.number_of_shards: 1`; mappings: `@timestamp` date, `level` keyword, `service` keyword,
   `message` text with a keyword sub-field named `raw` (`ignore_above: 256`), `latency_ms` integer, `trace_id` keyword.
2. Body for `GET /app-logs/_search`: `size: 0`; only documents from the last 24 hours (`range` on `@timestamp`, `gte: "now-24h"`),
   with `level` = `ERROR` (term) and `service` one of `api`, `worker` (terms) — all as non-scoring filters; aggregations:
   `per_service` (terms on `service`) and inside it `per_hour` (`date_histogram` on `@timestamp`, `fixed_interval: "1h"`) and
   `avg_latency` (avg of `latency_ms`).
