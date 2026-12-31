# DockOTLP operations

[Quick start](../README.md#quick-start) · [Upgrading](#upgrading) · [Endpoints](#endpoints) · [Remote exporters](#remote-exporters)

## Linux permissions

For a fresh install with rootful Docker and no user namespace remapping,
give each container user ownership of its empty data directory.

```sh
sudo chown 472 data/grafana
sudo chown 65534 data/prometheus
sudo chown 10001 data/tempo data/loki
```

## Choose services

The [base file](../docker-compose.yaml) starts Grafana and Prometheus without
dashboards. Each optional file adds its own dashboards and scrape jobs.
See the [startup commands](../README.md#optional-services).

| Selection | Compose files in order | Services |
| --- | --- | --- |
| Base | `docker-compose.yaml` | 2 |
| [Application telemetry](#send-and-explore-telemetry) | Base + `docker-compose.otel.yaml` | 5 |
| [Host monitoring](#host-monitoring) | Base + `docker-compose.monitoring.yaml` | 5 |
| [Combined stack](../README.md#combined-stack) | Base + both optional files | 8, or 9 with `--profile logs` |
| [Remote exporters](#remote-exporters) | `docker-compose.exporters.yaml` alone on a separate host | 3 |

To start one base service after setup, run `docker compose up -d --wait grafana`
or `docker compose up -d --wait prometheus`. Grafana checks only its own
`/api/health`. Its Prometheus queries work once Prometheus is ready.

## Switch or stop a stack

Keep the same files and profiles for `ps`, `logs` and `down`. Add groups with
`up`. Before dropping a group, run `down` with the old selection. For example,
to switch from telemetry to host monitoring, run

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml ps
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml down
docker compose -f docker-compose.yaml -f docker-compose.monitoring.yaml up -d --wait
```

Compose may recreate Grafana and Prometheus. Data stays in `data/`.
On startup without OTEL, Grafana removes the `Tempo` and `Loki` data sources
in organization 1 and the Prometheus exemplar link. See [Upgrading](#upgrading)
if you manage custom data sources.

### Set a default

To reuse a selection with `docker compose up -d --wait`, uncomment one
`COMPOSE_FILE` line from [`.env.sample`](../.env.sample) in `.env`.
For all nine services on Linux, use

```dotenv
COMPOSE_FILE=docker-compose.yaml:docker-compose.otel.yaml:docker-compose.monitoring.yaml
COMPOSE_PROFILES=logs
```

Check with `docker compose config --services`. Run `docker compose down`
before editing these settings. Remove both to restore the base stack.

## Endpoints

Published ports default to loopback. OTLP and Loki accept unauthenticated
traffic, so restrict access to trusted clients. Set `GF_SERVER_ROOT_URL` in
`.env` if you use a reverse proxy.

| Endpoint | Default host address | Bind address in `.env` | Port override |
| --- | --- | --- | --- |
| Grafana | `http://127.0.0.1:3000` | `GRAFANA_BIND_IP` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_BIND_IP` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_BIND_IP` | `OTLP_HTTP_PORT` |
| Loki | `http://127.0.0.1:3100` | `LOKI_BIND_IP` | Fixed at 3100 |

For remote Alloy, set `LOKI_BIND_IP` to the monitoring host’s private IP.
To avoid port conflicts, set `GRAFANA_PORT`, `OTLP_GRPC_PORT` or `OTLP_HTTP_PORT`.

The Collector health endpoint (13133) and dynamic Tempo ports stay on loopback.
Find the Tempo query port with
`docker compose -f docker-compose.yaml -f docker-compose.otel.yaml port tempo 3200`.

On `monitor-net`, Prometheus (9090) loads [monitoring jobs](../prometheus/monitoring.yaml)
and [OTLP jobs](../prometheus/otel.yaml) for the selected groups. Pushgateway
(9091), Node Exporter (9100), cAdvisor (8080) and Alloy (12345) use internal ports.
Standalone remote exporters use the host network.

## Send and explore telemetry

For the [telemetry](../README.md#application-telemetry) and
[combined](../README.md#combined-stack) stacks, `--wait` checks Grafana,
Prometheus and Tempo individually. It only waits for the Collector and Loki
containers to start. Check both on the Docker host before sending traffic.
Use your configured Loki address if you changed `LOKI_BIND_IP`.

```sh
curl -fsS --retry 30 --retry-connrefused --retry-delay 2 http://127.0.0.1:13133/
curl -fsS --retry 30 --retry-connrefused --retry-delay 2 http://127.0.0.1:3100/ready
```

Set these variables for an instrumented application on the host.

```sh
export OTEL_SERVICE_NAME=my-service
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
export OTEL_EXPORTER_OTLP_PROTOCOL=grpc
```

For OTLP/HTTP, use `http/protobuf` and the base URL `http://127.0.0.1:4318`.
On `monitor-net`, use the [Collector](../otel/otel-collector.yaml) hostname
`otel-collector` instead of `127.0.0.1`.

Open [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview).
Send repeated requests for server span rates, p95 duration and error rates.
The [dashboard](../grafana/dashboards/overview.json) lists traced services.
For applications with only metrics or logs, leave **All** selected or type a service name.

The OTEL file adds [Tempo and Loki](../grafana/provisioning/datasources/otel.yaml)
and [exemplar links](../grafana/provisioning/datasources/exemplars.yaml) to the
base [Prometheus configuration](../grafana/provisioning/datasources/prometheus.yaml).
Try these queries in [Explore](http://127.0.0.1:3000/explore).

| Source and UID | Query |
| --- | --- |
| Prometheus · `prometheus` | `count by (__name__) ({service_name="my-service"})` |
| Tempo · `tempo` | `{ resource.service.name = "my-service" }` |
| Loki · `loki` | `{service_name="my-service"}` |

Expand a correlated log and follow **Tempo** to its trace. A span links back
to logs by service and trace ID, and to span rates in Prometheus. Application
metrics use `service_name`. Tempo-generated metrics use `service` and link
exemplars to traces. Service graphs need matching client and server spans.

### Rust example

The [otel-kit microservices demo](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)
runs two Axum services with k6 and its own LGTM backend. It uses overlapping
default ports. Stop DockOTLP or choose alternate ports first.

[![HTTP traffic and response logs in the otel-kit demo](otel-kit.png)](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)

## Host monitoring

Keep [docker-compose.exporters.yaml](../docker-compose.exporters.yaml) alongside
[the monitoring file](../docker-compose.monitoring.yaml). Compose reuses the host
agents on `monitor-net`. Node Exporter reads the host filesystem and cAdvisor
needs privileged access, including `/dev/kmsg` and `/var/run`.

The `logs` profile starts [Alloy](../alloy/config.alloy) and forwards Docker logs
to `loki:3100`. With monitoring alone, enable this profile only when you set
`LOKI_HOST` to an external Loki address.

Open **Docker Host** or **Docker Containers** in [Grafana](http://127.0.0.1:3000/dashboards).
In Explore, select Prometheus and query `ALERTS{alertstate="firing"}`.
Prometheus evaluates [rules](../prometheus/alert.rules) locally without external
notifications. Memory alerts apply per host and disk alerts per writable,
non-virtual filesystem. Both fire above 85% usage for 30 seconds.

Run the [rule tests](../prometheus/alert.test.yaml) without starting the stack.

```sh
docker run --rm --network none -v "$PWD/prometheus:/etc/prometheus:ro" \
  --entrypoint /bin/promtool prom/prometheus:v3.17.0 test rules /etc/prometheus/alert.test.yaml
```

## Remote exporters

On another trusted Linux host, you only need
[docker-compose.exporters.yaml](../docker-compose.exporters.yaml) and
[alloy/config.alloy](../alloy/config.alloy) in their original relative locations.
On the monitoring host, enable both groups, set `LOKI_BIND_IP` to a
reachable private IP and limit port 3100 to trusted hosts. On the remote
host, Alloy defaults to `loki:3100`. If it cannot resolve `loki`,
set `LOKI_HOST=your-monitoring-host:3100` in its `.env` file for future
restarts and recreations, or override it for a single Compose command.

```sh
LOKI_HOST=your-monitoring-host:3100 docker compose -f docker-compose.exporters.yaml up -d
```

Add the remote host's Node Exporter (9100) and cAdvisor (8080) endpoints to
[the monitoring jobs](../prometheus/monitoring.yaml) and reload Prometheus with
`docker kill --signal=HUP prometheus` on the monitoring host. Restrict access
to those ports and the Alloy HTTP server (12345) to trusted hosts.

## Upgrading

1. **Check Grafana data sources.** Export or rename unrelated sources named
   `Prometheus`, `Tempo` or `Loki` in organization 1. Grafana deletes these names
   on startup and recreates only the selected sources. Update custom dashboards
   from generated UIDs such as `PBFA97CFB590B2093` to `prometheus`, `tempo` and
   `loki`. Set `GF_SECURITY_ADMIN_PASSWORD` in `.env`. This leaves existing
   account passwords unchanged.
2. **Back up before switching.** Pause writers, flush and stop the old stack
   from its checkout. Save `data/`, `grafana/grafana.ini`, `.env` and the old image
   references. The [Loki compactor](../loki/loki.yaml) now deletes existing logs
   older than 30 days. Change `limits_config.retention_period` before starting
   if you need longer retention. `reject_old_samples_max_age` controls incoming
   logs separately. Manual deletion requests are disabled.
3. [Tempo 3 monolithic mode](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/migrate-to-3/#migrate-a-monolithic-deployment)
   uses the live-store without Kafka. Remove old ingester, compactor,
   generator traces storage and local-blocks settings from custom overrides.
   The full stack retains `/var/tempo/blocks` and a one-hour retention setting.
   [Tempo 3.1 writes vParquet5](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/upgrade/).
   Test historical queries against a copy of your data before switching over.
4. **Choose services and ports.** Plain `docker compose up` starts only Grafana
   and Prometheus. For all nine services use the [combined stack](../README.md#combined-stack)
   with `--profile logs` or [set a default](#set-a-default). Review the new
   [loopback defaults](#endpoints) for remote clients. Collector debug ports
   1888, 8888, 8889 and 55679 are no longer published.
5. **Migrate notifications separately.** The standalone Alertmanager is gone.
   Its files remain in `data/alertmanager`.
6. **Verify the upgrade.** Run your startup command with `pull` in place of
   `up -d --wait`, then start the stack. Check Grafana login and dashboards.
   For OTEL, [check all three signals](#send-and-explore-telemetry) and look
   up a known historical trace.

**Rollback** requires the matching versions of the configuration, images and
data. Stop the new stack and restore all three from the pre-upgrade backup.
