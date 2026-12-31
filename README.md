# DockOTLP

By default, [docker-compose.yaml](docker-compose.yaml) starts **Grafana and
Prometheus**. Add application telemetry, host monitoring or both by passing
the base file first and each optional file with another `-f`. All combinations
use one Grafana and one Prometheus.

| Use case | Files to load | Total services |
| --- | --- | --- |
| [Grafana and Prometheus](#grafana-and-prometheus) | `docker-compose.yaml` (default) | 2 |
| [Application telemetry](#application-telemetry) | Base + `docker-compose.otel.yaml` | 5 |
| [Host monitoring](#host-monitoring) | Base + `docker-compose.monitoring.yaml` | 5 |
| [Combined stack](#combined-stack) | Base + both optional files | 8, or 9 with `--profile logs` |
| [Remote exporters](#remote-exporters) | `docker-compose.exporters.yaml` alone on a separate host | 3 |

The OTEL and monitoring files extend the base and cannot run on their own.
To reuse a selection without typing `-f` each time, [set a default in `.env`](#set-a-default).

Already running DockOTLP? Read [Upgrading](#upgrading) before replacing containers.

## Setup

Use a current Docker Compose plugin with `up --wait`, [`!reset` and `!override`](https://docs.docker.com/reference/compose-file/merge/).
Start from a fresh checkout. Remote hosts can skip to [Remote exporters](#remote-exporters).

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
mkdir -p data/grafana data/loki data/prometheus data/tempo
cp grafana/grafana.ini.sample grafana/grafana.ini
cp .env.sample .env
```

Set a nonempty `GF_SECURITY_ADMIN_PASSWORD` in `.env`. The initial username
defaults to `admin`. Set `GF_SERVER_ROOT_URL` for a reverse proxy if needed.
Published ports default to loopback. For remote clients, set the relevant
[bind address](#endpoints) before starting. OTLP and Loki accept unauthenticated
traffic, so restrict access to trusted clients.

The container users need write access to their data directories. For a fresh
installation on Linux with rootful Docker and no user namespace remapping,
set ownership on the empty directories using the pinned images' user IDs.

```sh
sudo chown 472 data/grafana
sudo chown 65534 data/prometheus
sudo chown 10001 data/tempo data/loki
```

## Grafana and Prometheus

After setup, choose one startup command. For the two base services, run

```sh
docker compose up -d --wait
```

To run just one service after setup, choose one of these commands.

```sh
docker compose up -d --wait grafana
docker compose up -d --wait prometheus
```

Grafana checks only its own `/api/health`. It starts even when Prometheus
is offline. The Prometheus data source remains configured and queries work
once Prometheus is ready.

With both services running, open [Grafana Explore](http://127.0.0.1:3000/explore),
select **Prometheus** and query `up{job="prometheus"}`. The value should be `1` after the first scrape.
The base starts with no provisioned dashboards. The optional files add
dashboards, data sources and scrape jobs for their services.

## Application telemetry

Add the [OpenTelemetry Collector, Tempo and Loki](docker-compose.otel.yaml)
to receive OTLP metrics, traces and logs. This setup needs no privileged
containers or Docker socket.

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml up -d --wait
```

`--wait` checks Grafana, Prometheus and Tempo individually. It only waits
for the Collector and Loki containers to start. Before sending test traffic
to this or the combined stack, check both endpoints on the Docker host.
Use the configured Loki address if you changed `LOKI_BIND_IP`.

```sh
curl -fsS --retry 30 --retry-connrefused --retry-delay 2 http://127.0.0.1:13133/
curl -fsS --retry 30 --retry-connrefused --retry-delay 2 http://127.0.0.1:3100/ready
```

Open [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview)
and [send telemetry](#send-and-explore-telemetry). Prometheus scrapes itself,
Tempo and Loki. The Collector also forwards application metrics to Prometheus.

## Host monitoring

On a trusted Linux host, add [Pushgateway, Node Exporter and cAdvisor](docker-compose.monitoring.yaml).
Keep [docker-compose.exporters.yaml](docker-compose.exporters.yaml) alongside it.
Compose reuses the host agents on `monitor-net`. Node Exporter reads the host
filesystem and cAdvisor needs privileged access and `/dev/kmsg`.

```sh
docker compose -f docker-compose.yaml -f docker-compose.monitoring.yaml up -d --wait
```

Open [Grafana dashboards](http://127.0.0.1:3000/dashboards) and select **Docker Host**
or **Docker Containers**. Prometheus scrapes itself, Node Exporter, cAdvisor and
Pushgateway. Prometheus evaluates [alert rules](prometheus/alert.rules) locally.
To see firing alerts, select **Prometheus** in [Grafana Explore](http://127.0.0.1:3000/explore)
and query `ALERTS{alertstate="firing"}`. An empty result means no alerts
are currently firing. The stack sends no external notifications.

The base Prometheus accepts OTLP metrics on the internal network. This group
leaves the Collector and Loki off and does not publish ports 4317 or 4318.

Memory alerts evaluate each host separately. Disk alerts evaluate each
writable filesystem, excluding virtual filesystems such as tmpfs and overlay.
Both fire above 85% usage for 30 seconds. To run the [alert tests](prometheus/alert.test.yaml)
without starting the stack, run

```sh
docker run --rm --network none -v "$PWD/prometheus:/etc/prometheus:ro" \
  --entrypoint /bin/promtool prom/prometheus:v3.17.0 test rules /etc/prometheus/alert.test.yaml
```

## Combined stack

Keep all four files in the checkout. The monitoring file reuses definitions
from the exporters file, so leave the exporters file out of the command.
The combined stack loads both sets of dashboards and all six scrape targets.

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml -f docker-compose.monitoring.yaml --profile logs up -d --wait
```

Omit `--profile logs` to run eight services without Alloy. cAdvisor still has
privileged access to the host, including `/var/run`.
The `logs` profile starts [Alloy](alloy/config.alloy) and forwards Docker logs
to `loki:3100`. With monitoring alone, enable this profile only when you set
`LOKI_HOST` to an external Loki address.

## Switch or stop a stack

Use the same files and profiles for `ps`, `logs` and `down` as for `up`.
You can add services by running `up` with the expanded file list. Compose may
recreate Grafana and Prometheus to load new mounts. Data stays in `data/`.
When you leave the OTEL group, Grafana removes the data sources named
`Tempo` and `Loki` in organization 1 and drops the Prometheus exemplar link.
The log and trace data remains on disk. See [Upgrading](#upgrading) if you
manage custom data sources.

Before dropping a file or profile, stop the current selection to avoid
leaving containers behind. To switch from telemetry to host monitoring, run

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml ps
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml down
docker compose -f docker-compose.yaml -f docker-compose.monitoring.yaml up -d --wait
```

To stop the combined stack with Docker log collection enabled, run

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml -f docker-compose.monitoring.yaml --profile logs down
```

Run the standalone exporters on a different host to avoid name and port conflicts.

### Set a default

To start extra services with plain `docker compose up -d --wait`, uncomment
one `COMPOSE_FILE` line from [`.env.sample`](.env.sample) in `.env`. Keep the
base file first. For the full nine-service stack on Linux, use both lines below.

```dotenv
COMPOSE_FILE=docker-compose.yaml:docker-compose.otel.yaml:docker-compose.monitoring.yaml
COMPOSE_PROFILES=logs
```

Verify the selection with `docker compose config --services`. Use
`docker compose down` before changing the defaults. Clear `COMPOSE_PROFILES`
when switching away from Docker log collection. Remove both settings to
return to the two base services.

## Endpoints

| Endpoint | Default host address | Bind address in `.env` | Port override |
| --- | --- | --- | --- |
| Grafana | `http://127.0.0.1:3000` | `GRAFANA_BIND_IP` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_BIND_IP` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_BIND_IP` | `OTLP_HTTP_PORT` |
| Loki | `http://127.0.0.1:3100` | `LOKI_BIND_IP` | Fixed at 3100 |

Set a bind variable to an IP assigned to the Docker host to allow remote
access to that endpoint. For example, `LOKI_BIND_IP=192.168.1.20` lets
remote Alloy instances reach Loki on that interface while Grafana and OTLP
stay on loopback. Use `0.0.0.0` only if you intend to publish on all IPv4
interfaces. Container-to-container traffic still uses service names.

To avoid a port conflict, prefix the Compose command with
`GRAFANA_PORT=3400 OTLP_GRPC_PORT=24317 OTLP_HTTP_PORT=24318`.

The base publishes Grafana on the host. The OTLP group also publishes
both OTLP ports and Loki (3100). The Collector health endpoint (13133) and
dynamic Tempo ports are loopback-only. Use
`docker compose -f docker-compose.yaml -f docker-compose.otel.yaml port tempo 3200` to find the query port.
Prometheus (9090), Pushgateway (9091), Node Exporter
(9100), cAdvisor (8080) and Alloy (12345) use internal ports on `monitor-net`
when present. Remote exporters use the host network.

[Prometheus](prometheus/prometheus.yaml) loads [monitoring jobs](prometheus/monitoring.yaml)
and [OTLP backend jobs](prometheus/otel.yaml) only when the corresponding
Compose file is selected. Add remote scrape targets to the monitoring jobs.

## Send and explore telemetry

Set these variables for an instrumented application on the host.

```sh
export OTEL_SERVICE_NAME=my-service
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
export OTEL_EXPORTER_OTLP_PROTOCOL=grpc
```

For OTLP/HTTP, use `http/protobuf` and the base URL `http://127.0.0.1:4318`.
On `monitor-net`, use the [Collector](otel/otel-collector.yaml) hostname
`otel-collector` instead of `127.0.0.1`.

The [dashboard](grafana/dashboards/overview.json) shows server span rate, p95 duration, error rate, recent traces,
active metric series and logs. Tempo generates the top row from server spans.
Allow time for a few exports and send repeated requests to see rates. The
service menu lists traced services. Leave **All** selected or type a service
name for applications that only export logs or metrics.

The OTEL file adds [Tempo and Loki](grafana/provisioning/datasources/otel.yaml)
and [exemplar links](grafana/provisioning/datasources/exemplars.yaml) to the
base [Prometheus configuration](grafana/provisioning/datasources/prometheus.yaml).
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

[![HTTP traffic and response logs in the otel-kit demo](docs/otel-kit.png)](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)

## Remote exporters

On another trusted Linux host, you only need
[docker-compose.exporters.yaml](docker-compose.exporters.yaml) and
[alloy/config.alloy](alloy/config.alloy) in their original relative locations.
On the monitoring host, enable the OTEL group, set `LOKI_BIND_IP` to a
reachable private IP and limit port 3100 to trusted hosts. On the remote
host, Alloy defaults to `loki:3100`. If it cannot resolve `loki`,
set `LOKI_HOST=your-monitoring-host:3100` in its `.env` file for future
restarts and recreations, or override it for a single Compose command.

```sh
LOKI_HOST=your-monitoring-host:3100 docker compose -f docker-compose.exporters.yaml up -d
```

Add the remote host's Node Exporter (9100) and cAdvisor (8080) endpoints to
[the monitoring jobs](prometheus/monitoring.yaml) and reload Prometheus with
`docker kill --signal=HUP prometheus` on the monitoring host. Restrict access
to those ports and the Alloy HTTP server (12345) to trusted hosts.

## Upgrading

**Review the startup changes before switching.**

- The standalone Alertmanager service has been removed. Stop the previous
  stack from its old checkout first. Existing `data/alertmanager` files are
  left untouched. Migrate any custom notification routing separately.
- Host ports now bind to `127.0.0.1` by default. Configure the [bind addresses](#endpoints)
  for remote access, including remote Alloy, before restarting.
- DockOTLP manages the names `Prometheus`, `Tempo` and `Loki` in Grafana
  organization 1. Rename or export any unrelated data sources with those
  names first. Starting without OTEL explicitly removes `Tempo` and `Loki`
  by name, including any custom entries with those names.

**Check log retention before starting Loki.** The [Loki compactor](loki/loki.yaml)
now enforces the 30-day retention period on stored logs, including existing
data. Back up historical logs first. To keep logs longer, adjust
`limits_config.retention_period` before startup. The separate
`reject_old_samples_max_age` setting controls incoming timestamps.
Manual deletion requests are disabled.

1. Pause writers, let the old stack flush and stop it using the old checkout.
   Back up `data/`, `grafana/grafana.ini` and `.env`. Keep the old image
   references for rollback.
2. Plain `docker compose up` now starts only Grafana and Prometheus. For all
   nine services, use the [combined stack](#combined-stack) with
   `--profile logs` or [set a default](#set-a-default). If you already use
   `COMPOSE_FILE`, put `docker-compose.yaml` first. Set a Grafana password.
   Setting the variable does not reset an existing account. Grafana recreates
   the managed data sources by name on startup. Update custom dashboards
   that refer to generated UIDs such as `PBFA97CFB590B2093` to use `prometheus`,
   `tempo` or `loki` as appropriate.
3. [Tempo 3 monolithic mode](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/migrate-to-3/#migrate-a-monolithic-deployment)
   uses the live-store without Kafka. Remove old ingester, compactor,
   generator traces storage and local-blocks settings from custom overrides.
   The full stack retains `/var/tempo/blocks` and a one-hour retention setting.
   [Tempo 3.1 writes vParquet5](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/upgrade/).
   Test historical queries against a copy of your data before switching over.
4. Run the selected startup command with `pull` in place of `up -d --wait`,
   then run the startup command itself.
   Sign in to Grafana and check the selected dashboards. For OTLP, verify all
   three signals in Explore and check a known historical trace.
   To roll back, stop the new stack and restore matching configuration,
   images and pre-upgrade backups together.

The full stack no longer publishes unused Collector debug ports 1888, 8888,
8889 and 55679. Check any port overrides before upgrading.

## Credits and license

Based on [dockprom](https://github.com/stefanprodan/dockprom) by Stefan Prodan.
[MIT](LICENSE)
