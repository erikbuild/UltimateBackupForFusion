---
name: docker-services
description: Creating or modifying a Docker Compose service, Dockerfile, or anything under `docker/`. Use when editing `docker-compose*.yml`, `docker/**`, `Dockerfile*`, `kustomize/**`, `helm/**`, or when adding a new containerized service. Also use when the task mentions healthcheck, `security_opt`, `cap_drop`, resource limits, bind-mount permissions, compose `include:`, base-image bumps, or the safe rebuild cycle. Covers required service-block keys, scaled-service naming (`container_name` caveat), host ports only in `.local.yml`, per-service-type healthcheck probes, resource-limit starting points, non-root `USER`, volume-permission testing, and the safe `stop / build / up --no-deps` rebuild cycle.
---

# docker services

when adding or modifying a docker compose service, follow this exactly. these are not suggestions.

## file layout

match the deployment's actual complexity. a single internal service may stay
in one compose file. use the split layout below when production and local
topologies differ, several services need independent ownership, or overrides
would otherwise obscure the deployed configuration.

| path | purpose |
|---|---|
| `docker-compose.yml` | base composition. includes service files via `include:` |
| `docker-compose.local.yml` | local override layer. includes base + per-service local override files |
| `docker/<service>/<service>.yml` | base service definition. no host port bindings |
| `docker/<service>/<service>.local.yml` | local overrides only: host ports, smaller resources, verbose logging |
| `docker/<service>/Dockerfile` | image build, when the service needs a custom image |
| `docker/<service>/config/` | mounted config files |

in a split production/local layout, host port bindings belong in the local
override. a deliberately single-file internal deployment may keep its required
host port in the base file; document that the file is the deployed topology.

## required keys for every service

every service block must include all of these. if any is missing, the change is not done.

```yaml
services:
  <project>-<service>:
    container_name: <project>_<service>     # use _ in container name, - in service key
    image: <pinned-image>:<pinned-tag>      # never `latest`. always pin
    env_file:
      - ../../.env
    restart: unless-stopped
    healthcheck:
      test: ["CMD-SHELL", "<probe>"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "5"
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    # cap_add: only the specific caps the process actually needs
    deploy:
      resources:
        limits:
          cpus: "<n>"
          memory: <n>G
```

labels, explicit networks, and resource reservations are useful when the
deployment platform consumes them; they are not security controls and are not
mandatory for a one-service composition.

## scaled services omit container_name

if a service runs more than one replica (worker pool, scaled api, scaled background processor), omit `container_name`. why: `up --scale=N` fails with "container name already in use" when the name is fixed.

## host ports in split layouts

```yaml
# docker/postgres/postgres.local.yml
services:
  myproject-postgres:
    ports:
      - "${POSTGRES_PORT:-5432}:5432"
```

every configurable development port reads from `.env` with a default. two devs
running different ports must not need to edit yaml. a fixed port that is part of
the deployed single-file interface may remain literal.

## env vars

how compose services consume env; for how the **application** reads it, see the `config-and-env` skill.

- one `.env` at the repo root. every service reads it via `env_file: [../../.env]`
- never inline secrets in yaml
- per-service `environment:` blocks set computed values from `.env` (`POSTGRES_DB: ${POSTGRES_DB}`)
- when adding a new var, add it to `.env.example` in the same commit

## logging (container side)

for what the app logs and in what shape, see the `observability` skill. this section covers only the container-driver settings.

set log level via env var, never hardcoded:

```yaml
environment:
  LOG_LEVEL: ${LOG_LEVEL:-info}
```

production default: `info`. local default: `debug` is fine. noisy services: `warn`.

the json-file driver above caps disk use at 50 mb per container (10m × 5 files). raise it for high-volume services, never lower it without a reason.

## healthchecks

every service. without one, `make status` cannot tell if the service is up and `depends_on: condition: service_healthy` does not work.

| service | probe |
|---|---|
| postgres | `pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB` |
| redis / valkey / kv-store | `redis-cli ping \| grep -q PONG` (works for valkey too - wire-compatible) |
| http api | `curl -fsS http://localhost:<port>/health` (image must include curl or wget) |
| custom | a script in the image that exits 0 when ready |

`start_period` is the grace window before failed health checks count against the container. set it to cover the longest first-boot path the service has: schema migrations, asset precompile, jit compile, asset/model downloads, cache warm. typical range 10-90 s. shorter than reality means flapping restarts. longer than reality means slow failure detection. measure on a cold start and round up.

## resource limits

every service has limits. add reservations when the deployment scheduler uses
them. starting points:

| service type | starting point |
|---|---|
| relational db (postgres / mysql) | local 4 cpu / 4 g, prod 8+ cpu / 32 g, set `shm_size: 1g+` |
| in-memory store (redis / valkey) | local 1 cpu / 512m, prod 2 cpu / 4 g |
| http api | local 1 cpu / 512m, prod 2 cpu / 2 g |
| background worker | local 1 cpu / 1 g, prod 2 cpu / 4 g |
| gpu inference (if applicable) | gpu reservation + 8-24 g memory |

these are starting points, not targets. measure under realistic load and adjust. local overrides shrink production numbers so a 16 g dev box can run the full stack.

## security keys

every service:

- `security_opt: [no-new-privileges:true]`
- `cap_drop: [ALL]`. add back only the specific caps the process needs. postgres needs `CHOWN, SETUID, SETGID, DAC_OVERRIDE, FOWNER`. most node / python services need none
- `read_only: true` plus an explicit `tmpfs:` for writable scratch is preferred when the image supports it
- never `privileged: true`. never `pid: host`. never `network: host`
- run as non-root inside the container (`USER <name>`) when the base image allows

## volumes

bind mounts to the workspace, never docker named volumes. named volumes default to the host's c: drive on windows and fill it up.

```yaml
volumes:
  - ./docker/postgres/data:/var/lib/postgresql/data
  - ./docker/postgres/config:/etc/postgresql:ro
```

create the host directories before first `up` (a `make init-local-dirs` target is the standard pattern).

### volume permissions are not optional to test

never assume the uid/gid the container runs as can read/write a bind-mounted host directory. it routinely cannot. typical failure modes:

- container process is uid 999 (postgres) or 1000 (node), host directory is owned by your user
- on linux without rootless docker, files written by the container end up owned by root
- on docker desktop (mac/windows), the file-sharing layer hides the issue locally and surfaces it on the linux ci runner
- on selinux hosts (rhel, fedora), bind mounts need `:Z` or the container gets `permission denied` with no obvious cause

before you commit a new volume mount:

1. start the container, do a real write into the mount: `docker exec <c> sh -c 'touch /data/perm-test && rm /data/perm-test'`
2. confirm exit 0. if it fails, do not "chmod 777 and move on" - that is the forbidden answer
3. instead: research the right uid/gid for the image (check the upstream dockerfile's `USER` directive), set it explicitly, and either chown the host dir in `make init-local-dirs` or build a thin custom dockerfile that fixes ownership at build time:

```dockerfile
# docker/<service>/Dockerfile - example: postgres needs uid 999 to own /var/lib/postgresql/data
FROM postgres:18
RUN install -d -o postgres -g postgres -m 700 /var/lib/postgresql/data
```

for images that download or generate files at runtime (model caches, temp dirs), an `entrypoint.sh` that `chown`s the mount to the right uid before dropping privileges is the canonical fix. document the reason in a comment next to the chown line.

if you cannot prove the mount works for read AND write under the container's actual uid, the change is not done.

## networks

multi-service projects use an explicit bridge network. a single service using
only the default network does not need a named network. cross-service comms use
container dns, not host ip.

```yaml
networks:
  <project>_backend:
    name: <project>_backend
    driver: bridge
```

## image hygiene

- pin to specific tags or digests. never `latest`
- multi-stage builds for any service that compiles. prod stage installs only runtime deps
- minimize layers, but do not sacrifice readability
- `.dockerignore` excludes `node_modules`, `.git`, `*.env`, `dist`, `coverage`, anything not needed in the build context

## include layout

```yaml
# docker-compose.yml - production composition
include:
  - path: docker/postgres/postgres.yml
  - path: docker/api/api.yml

# docker-compose.local.yml - local dev composition
include:
  - path:
      - docker/postgres/postgres.yml
      - docker/postgres/postgres.local.yml
  - path:
      - docker/api/api.yml
      - docker/api/api.local.yml
```

`docker compose -f docker-compose.local.yml ...` for dev. plain `docker compose ...` for prod-shaped builds.

## the safe rebuild cycle

never tear down infra (db, cache, queue) just to update an app image. data loss + minutes wasted.

```bash
docker compose -f docker-compose.local.yml stop <service>
docker compose -f docker-compose.local.yml build <service>
docker compose -f docker-compose.local.yml up -d --no-deps <service>
docker compose -f docker-compose.local.yml ps    # confirm healthy
```

`--no-deps` keeps already-healthy deps from restarting.

if a service comes up `unhealthy` or `restarting`, read `docker logs <name>` before doing anything else. do not destroy the volume to "try again clean" unless the user asked for it.

## when bumping a base image

1. update the pinned tag in the service's `.yml` or `Dockerfile`
2. read the upstream changelog for breaking changes
3. rebuild locally, run smoke tests, confirm migrations and config still load
4. commit with `infra:` prefix, mention the upstream version in the message
5. update the corresponding kubernetes manifest in the same logical change
