---
name: prometheus-instrumentation
description: Adding or modifying Prometheus metrics. Use when instrumenting a new endpoint, worker, pipeline, or client call, when editing metric registration code, or when a task mentions histograms, counters, gauges, `service` label, cardinality, exemplars, Grafana, or metric naming like `_total` / `_seconds` / `_bytes`. Covers required metric names and labels by layer (HTTP server, HTTP client, DB client, queue, RPC, pipelines, workers, runtime), native-histogram defaults, exemplars on latency histograms, cardinality rules, and what to NOT expose. This is the shape of instrumentation when you add it - not a mandate to add instrumentation to every change.
---

# prometheus metrics

the app's numeric observability layer. companion to the `observability` skill (logs, health endpoints, tracing, shutdown). logs are for narrative, traces are for causality, metrics are for numbers - this file is about numbers.

**this file is the *shape* of instrumentation when you add it, not a mandate to add instrumentation to every change.** most changes do not introduce a new metric surface. a bugfix, a refactor, a copy tweak, a config pass - none of these require new metrics. this file is the reference for *when* a change adds a new endpoint, worker, pipeline, or client call, so the new surface matches the rest of the service. if the task does not touch a metric surface, do not read past this section.

applies to every service that exports metrics. skip for one-shot clis and migration scripts.

## scope

- **in**: what metrics to emit when instrumenting a new surface, names, labels, histogram shape, what not to emit
- **out**: how to scrape (prometheus config / servicemonitors - infra), alerting rules (per-service), grafana dashboard jsonnet (separate artifact), whether the service needs metrics at all (that is a service-design decision, not an incremental-change decision)

## methodology per layer

| layer | frame | why |
|---|---|---|
| http / grpc server endpoints | red (rate, errors, duration) - per endpoint | request-driven; no saturation at this layer |
| outbound client calls (http, db, cache, queue, rpc) | red - per target | "how long does my service wait on theirs" |
| background workers, queue consumers | red + saturation | duration per job, plus queue depth / consumer lag |
| pipelines with n steps | per-step red + e2e duration + `failing_step` counter | answers "where does it fail" and "is step k drifting" |
| internal resources (pools, semaphores, event loop) | use (utilization, saturation, errors) | not request-driven |
| language runtime (gc, heap) | gauges only | leak indicators, no slo attached |

## naming

- use the **opentelemetry semantic convention name** where otel defines one. http server, http client, db client are stable. rpc is release candidate, messaging is development - both acceptable; pin the adoption date in the service readme so upstream renames don't surprise anyone
- where otel has no convention (pipelines, workers, domain counters), use prometheus-native naming
- metric names are **ascii `snake_case`**. if otel gives a dotted name, translate dots → underscores at instrumentation time. some third-party tooling still lags utf-8 metric names even though prometheus 3 supports them
- **label values may be utf-8** - routes, topics, and pipeline names can include non-latin characters and should be preserved verbatim
- **unit suffix required**, from the prometheus base units: `_seconds`, `_bytes`, `_ratio`. counters end in `_total`. never `_ms`, `_mb`, `_kb`
- **suffix order**: unit before type - `http_server_request_duration_seconds`, not `http_server_request_seconds_duration`

## the `service` label is required on every metric

every service emits a common label `service="<name>"` on every metric it owns. the value matches the service key in `docker-compose.yml` and the `com.<project>.service` docker label. this is what lets a single grafana dashboard template work across every service from this template - the primary dashboard variable is `$service`, populated from `label_values(up, service)`.

the scrape `job` label is not a substitute. replicas of the same service can share `service` while having different `job` values depending on how scrape targets are registered.

## required metrics by layer

**when a service emits metrics for layer X, these are the names and labels to use.** a service that does not emit layer X metrics at all is not "incomplete" by virtue of that - service-level instrumentation scope is a design decision. this section does not argue for adding a metric surface that isn't there; it defines the shape when one is.

if a layer is already instrumented and one of the metrics below is missing while the others are present, that is a real gap - the service committed to the layer and is now inconsistent. fill it in the same change that surfaces it.

### http / grpc server

| metric | type | labels |
|---|---|---|
| `http_server_request_duration_seconds` | histogram | `service`, `http_request_method`, `http_route`, `http_response_status_code`, `url_scheme` |
| `http_server_active_requests` | gauge | `service`, `http_request_method`, `url_scheme` |
| `rpc_server_call_duration_seconds` | histogram | `service`, `rpc_system_name`, `rpc_service`, `rpc_method`, `rpc_response_status_code`, `error_type` |

`http_route` must be the **templated path** (`/users/:id`), never the literal (`/users/42`). every framework has a way to get the matched template - express `req.route.path`, fastapi `request.scope["route"].path`, go mux `mux.CurrentRoute(r).GetPathTemplate()`, asp.net `HttpContext.GetEndpoint().RoutePattern`. if the framework can't give you a template, normalize with a regex at the metric boundary before labelling.

### http / db / cache / queue / rpc client (outbound)

| metric | type | labels |
|---|---|---|
| `http_client_request_duration_seconds` | histogram | `service`, `http_request_method`, `server_address`, `server_port`, `http_response_status_code`, `error_type` |
| `http_client_active_requests` | gauge | `service`, `server_address`, `server_port` |
| `db_client_operation_duration_seconds` | histogram | `service`, `db_system_name` (postgres/redis/...), `db_operation_name` (select/insert/ping), `db_collection_name` (bounded), `db_response_status_code`, `error_type`, `server_address` |
| `db_client_connection_count` | gauge | `service`, `db_client_connection_pool_name` |
| `db_client_connection_wait_time_seconds` | histogram | `service`, pool name |
| `db_client_connection_use_time_seconds` | histogram | `service`, pool name |
| `rpc_client_call_duration_seconds` | histogram | `service`, rpc system/service/method, status, error_type, server_address |
| `messaging_client_operation_duration_seconds` | histogram | `service`, `messaging_system`, `messaging_operation_name`, `messaging_destination_name` (bounded), `error_type`, `server_address` |
| `messaging_client_sent_messages_total` | counter | same |
| `messaging_client_consumed_messages_total` | counter | same |
| `messaging_process_duration_seconds` | histogram | same - consumer-side handler time, distinct from delivery latency |

cache clients reuse `db_client_*` with `db_system_name=redis` (or `valkey`) - cache is a db-system in otel.

### pipelines

not covered by otel. use these exact names so the template dashboard's pipeline row works:

| metric | type | labels |
|---|---|---|
| `pipeline_run_duration_seconds` | histogram | `service`, `pipeline`, `outcome` |
| `pipeline_runs_total` | counter | `service`, `pipeline`, `outcome` |
| `pipeline_runs_in_flight` | gauge | `service`, `pipeline` |
| `pipeline_run_memory_peak_bytes` | histogram | `service`, `pipeline`, `outcome` |
| `pipeline_step_duration_seconds` | histogram | `service`, `pipeline`, `step`, `outcome` |
| `pipeline_steps_total` | counter | `service`, `pipeline`, `step`, `outcome` |
| `pipeline_failures_total` | counter | `service`, `pipeline`, `failing_step`, `error_class` |

rules:

- `step` is the **function name** (`step="fetch_doc"`), never the ordinal (`step="4"`). reordering preserves history
- `outcome` is a bounded enum: `success`, `failure`, `cancelled`, `timeout`. nothing else
- `error_class` is a bounded enum picked per-pipeline: `timeout`, `upstream_5xx`, `validation`, `auth`, `unknown`. never a raw exception message
- `run_id` is **never a label**. to link a specific run to a trace, emit an exemplar on the histogram (see below)
- `pipeline_step_memory_delta_bytes` (histogram, same labels as step duration) is **opt-in, gated on `LOG_LEVEL=trace`**. measurement overhead is non-trivial: `tracemalloc` has overhead in python, `runtime.ReadMemStats` is stw in go, node's `process.memoryUsage()` is noisy against gc timing. leave it off by default, turn on when hunting a specific leak

example queries these metrics enable:

- "where does it fail most": `topk(5, sum by (failing_step) (increase(pipeline_failures_total[1h])))`
- "is step k slowly drifting": per-step p99 over days, looking for upward trend on one `step`

### background workers / non-pipeline jobs

if the work isn't a multi-step pipeline, use the simpler form:

| metric | type | labels |
|---|---|---|
| `job_duration_seconds` | histogram | `service`, `job`, `outcome` |
| `jobs_total` | counter | `service`, `job`, `outcome` |
| `jobs_in_flight` | gauge | `service`, `job` |

plus **at least one business-level counter** (`documents_indexed_total`, `prints_started_total`, ...) so a dashboard can tell "service that responds" from "service that does the work".

### saturation (app-level, not cadvisor)

| metric | type | labels |
|---|---|---|
| `<component>_queue_depth` | gauge | `service`, `component` |
| `<component>_workers_active`, `_workers_max` | gauge | `service`, `component` |
| `<component>_semaphore_wait_duration_seconds` | histogram | `service`, `component` |
| `nodejs_eventloop_lag_seconds` | gauge | `service` (node only, via `prom-client` defaults) |

### language runtime (client library defaults)

register the default collectors at boot. do not hand-roll equivalents.

| runtime | metrics |
|---|---|
| go | `go_goroutines`, `go_memstats_heap_inuse_bytes`, `go_memstats_heap_alloc_bytes`, `go_gc_duration_seconds`, `process_resident_memory_bytes` |
| node | `nodejs_heap_size_used_bytes`, `nodejs_heap_size_total_bytes`, `nodejs_eventloop_lag_seconds`, `nodejs_active_handles`, `process_resident_memory_bytes` |
| python | `process_resident_memory_bytes`, `python_gc_objects_collected_total`, `python_gc_duration_seconds` |
| jvm | `jvm_memory_used_bytes`, `jvm_gc_pause_seconds`, `jvm_threads_live` |

## histograms

**default: native histograms.** prometheus 3.8 went ga on native histograms in october 2025; grafana cloud, mimir, and grafana metrics drilldown shipped ga support at the same promcon. one series per labelset (not one per bucket), arbitrary percentile accuracy, p99.9 reliable at default resolution.

- all new histograms emit native
- client library must be a version that supports native (`client_golang` ≥ 1.19, `prom-client` ≥ 15.1, `prometheus_client` ≥ 0.20 - check upstream at the time of adding)
- prometheus server: `--enable-feature=native-histograms`
- content-negotiation for native format is automatic in the mainline client libraries via protobuf

**classic-histogram fallback** - only when a downstream consumer blocks native (legacy thanos / cortex receiver, external alerting that can't read native). bucket set for http / rpc / messaging in seconds:

```
[0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 7.5, 10]
```

for db clients (tighter, most queries are sub-100ms):

```
[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 5, 10]
```

align bucket boundaries with the service's slo. if you emit both native and classic during a transition, document the transition end date in the service readme.

**summaries: forbidden.** pre-computed quantiles cannot be aggregated across replicas. averaging quantiles is statistically meaningless. always use a histogram.

**percentile reality:**

| percentile | requires |
|---|---|
| p50, p90, p99 | any histogram, reasonable sample count |
| p99.9 | native histogram, >1k samples per scrape window |
| p99.99 and above | native histogram, >100k samples per scrape window - opt in per service |

p99.999 is only meaningful on the highest-throughput services in the stack and is not a default target. request it explicitly when the slo calls for it.

## exemplars are mandatory on latency histograms

every histogram with `_duration_seconds` in the name is observed with an exemplar carrying the current `trace_id` (and `span_id` where easy). this makes "view trace from metric" in grafana work against tempo with no per-service config.

- go: `histogram.(prometheus.ExemplarObserver).ObserveWithExemplar(d.Seconds(), prometheus.Labels{"trace_id": traceID})`
- node (`prom-client`): `histogram.observe({labels}, d, {trace_id})`
- python (`prometheus_client`): `histogram.observe(d, exemplar={"trace_id": trace_id})`
- prometheus server: `--enable-feature=exemplar-storage`
- grafana prometheus data source: enable "exemplars", link to tempo

cost is one line per `observe`. payoff in incidents is large - the alternative is grepping logs for a request id that lines up with a latency spike.

## cardinality rules

**safe label values** (bounded enum, fits in a dashboard dropdown):

- http method, status code, status class (`2xx` / `4xx` / `5xx`)
- route template, rpc method
- error class enum (`timeout`, `auth_failed`, `upstream_5xx`)
- service name, region, pod (cluster-bounded)
- pipeline name, step name, job name (code-bounded)
- `db_system_name`, `messaging_system`, `rpc_system_name`
- queue / topic name **if the topic list is bounded**
- `db_collection_name` (table) **if the table list is bounded** - tenant-per-table schemas are not bounded

**never label values** (unbounded, incident-grade):

- user id, account id, tenant id (when tenants >1k), email
- session id, request id, trace id, span id - these are exemplars, not labels
- ip address, url path with an id in it
- raw error message or exception string
- sql query text, filename, line number, timestamp
- any user-supplied free text

**per-service budget:**

| active series | verdict |
|---|---|
| `< 1 000` | healthy |
| `1 000 – 10 000` | fine for a complex service |
| `10 000 – 100 000` | justify each metric, add recording rules |
| `> 100 000` | bug. usually a user-id-as-label leak |

run `count({__name__=~".+", service="<name>"})` against the dev prometheus before shipping a new service. if you see a value you can't explain, find it before merging.

## do not expose infra duplicates

these already exist from cadvisor / kubelet / node-exporter / kube-state-metrics. emitting them from the app is noise:

- container cpu usage, container memory working set, container memory rss
- container network bytes / packets, container disk i/o
- container uptime, oom-kill events, restart count, liveness probe status

**do** expose `process_resident_memory_bytes` plus the language's heap and gc metrics. these tell leak stories cadvisor cannot: growing heap with flat rss indicates fragmentation or pinning, growing rss with flat heap indicates a native-allocation leak. both look identical at the container layer.

## instrumentation sdk

the template points every service at its language's **native prometheus client library** (`client_golang`, `prom-client`, `prometheus_client`, `micrometer` → prometheus registry). lower overhead than the opentelemetry metrics sdk, preserves the pull model's `up` target-health signal, and avoids the otlp-metrics push path.

the opentelemetry sdk is fine for tracing, and fine for metrics in services whose org standards already require otel. the names and labels in this file still apply verbatim in that case - the distinction is sdk choice, not naming.

## relation to other skills and rules

- logs, `/health` / `/ready`, trace propagation, graceful shutdown, error-handling shape: `observability` skill
- env vars for metric config (`PROMETHEUS_PORT`, `METRICS_ENABLED` - if used): `config-and-env` skill
- docker service requirements (resource limits, healthcheck): `docker-services` skill
