---
name: observability
description: Logging, health endpoints, tracing, graceful shutdown, and error-handling shape for services. Use when adding or modifying a logger, `/health` or `/ready` endpoint, `SIGTERM` / shutdown code, trace-id propagation, or the user-facing error envelope. Also use when the task mentions LOG_LEVEL, structured logs, stdout/stderr logging, Loki / Promtail / Alloy, traceparent, request id, or "what should we log here?". Covers log-level semantics (trace/debug/info/warn/error), what never to log (secrets, raw headers, full bodies, PII), `/health` vs `/ready` distinction, trace-id conventions, SIGTERM budgets, and 4xx vs 5xx error handling.
---

# observability

applies to every service. not all services are http - the rules below say which sections are conditional.

## logs go to stdout / stderr. full stop

the app writes to stdout and stderr. that's it. ingestion happens outside the app:

- in k8s, loki + promtail / alloy scrape container stdout automatically
- locally, `docker compose logs` / `make logs` tail the same stream

do not make the app push logs to a log service, a file, or a syslog socket. if you need a different destination, handle it at the infra layer (sidecar, log driver), not in the app. one code path, one stream.

exception: short-lived cli tools can write to `stderr` only. no log ingestion needed.

## log level via env, with these exact semantics

```
LOG_LEVEL=trace|debug|info|warn|error
```

default: `info`. configurable per deploy. never hardcoded in source.

| level | use for | prod default? |
|---|---|---|
| `error` | a broken invariant or an operation that failed and the caller needs to know. always include context for debugging | yes |
| `warn` | something the operator should look at. **prod must run clean of warnings**. if a warning is noise, either fix the cause or drop the log line | yes |
| `info` | high-level lifecycle events: startup, shutdown, config loaded, job N completed, migration applied. more verbose than warn, but never enough to drown a prod tail | yes (default) |
| `debug` | detailed flow for troubleshooting: which branch taken, which cache hit, which query ran. never full request/response bodies | only when debugging a specific issue |
| `trace` | every single detail - use when nothing else is enough. may include full bodies in local/dev, never in prod | never in prod |

prod running at `warn` is a signal that `info` got noisy. either clean the info lines up or accept the loss of lifecycle visibility.

## structure

- structured logs (one json-like object per line) are strongly preferred. use whatever the language ecosystem considers standard (pino / slog / zap / structlog / tracing / etc.)
- **consistency within a service beats any specific shape**. pick one logger + one shape at the start of the project and stick to it
- include at minimum: timestamp, level, message. include request/trace id when a request context exists (see "tracing" below)
- errors include the stack trace in a dedicated field, not as a multi-line message

for a non-network service (daemon, cli, pipeline worker), a plain human-readable line log to stderr is fine if structured logging is overkill - consistency still applies.

## never log

- passwords, api keys, bearer tokens, session cookies, auth headers, service account jsons
- **raw request or response headers** - they include auth. if you need to log a request, log a curated subset (method, route, status, duration) and redact the rest
- full request bodies that may contain any of the above. log the key set, or a truncated safe summary
- pii in full form - hash or truncate
- database connection strings with creds

## prometheus metrics

covered in the `prometheus-instrumentation` skill. required metric names and labels by layer, histogram strategy (native by default), cardinality rules, pipeline / worker instrumentation, and the `service` label that makes one grafana dashboard work across every service from this template.

skip metrics entirely for a cli tool, a migration script, or a daemon whose state is captured fully in logs.

## health endpoints (http services only)

if the service accepts http, expose:

- `GET /health` - 200 if the process is alive. no dep checks. cheap. used by docker `HEALTHCHECK` and k8s `livenessProbe`
- `GET /ready` - 200 if the service can serve a real request (db reachable, migrations run). used by k8s `readinessProbe`. during shutdown return non-200 so traffic stops

`/health` and `/ready` are different on purpose. a service draining during shutdown is healthy but not ready. a service whose db is down is ready to handle requests but not ready to serve correct results - choose based on what the orchestrator does with each signal.

non-http services (workers, daemons, cli) don't need these. the orchestrator uses process liveness or a custom probe instead.

## tracing

propagate one trace id across service hops so a cross-service bug isn't a needle in seven logfiles.

- if the platform or sibling services already use `traceparent` (w3c) - match that
- if there's no existing convention - `x-trace-id` is fine, pick once, use everywhere
- include the id in every log emitted during that request's context
- never invent per-service ids; that breaks correlation

skip this for standalone cli tools and for daemons that don't have a request model.

## graceful shutdown

services that handle requests or hold state:

- trap `SIGTERM`: stop accepting new work, finish in-flight work, close db / queue connections, exit 0
- default shutdown budget: 30 seconds. if the service needs more, document it (and k8s `terminationGracePeriodSeconds` needs to match)
- `SIGKILL` means the orchestrator ran out of patience. fix the shutdown path; don't raise the timeout to hide a slow drain

## error handling

- catch only where you can do something. log with stack + context and rethrow, or log and return a user-facing error. do not swallow
- uncaught exceptions / unhandled rejections: log, exit non-zero, let the orchestrator restart. do not continue with corrupted state
- user-facing errors have a stable shape within a service - pick one at the start (e.g. `{error: {code, message}}` or rfc 7807 `application/problem+json`) and hold the line. do not leak stack traces in responses
- 4xx for user input, 5xx for server errors. include a trace id on 5xx responses so the user can reference it in a ticket
