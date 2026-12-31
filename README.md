# DockOTLP

Choose the services you need. The three Compose files live in the repository
root. There is no default Compose file. Select one with `-f` or
[set a default in `.env`](#set-a-default).

| Use case | Services | Docker host access |
| --- | --- | --- |
| [Application telemetry](#application-telemetry) | Collector, Tempo, Loki, Prometheus and Grafana | No privileged containers or Docker socket |
| [Host monitoring](#host-monitoring) | Prometheus, Grafana, Alertmanager, Pushgateway, Node Exporter and cAdvisor | Linux host mounts and privileged cAdvisor |
| [Combined stack](#combined-stack) | Both groups share Prometheus and Grafana. The `logs` profile adds Alloy for ten services total | Host monitoring plus Docker socket access for Alloy |
| [Remote exporters](#remote-exporters) | Node Exporter, cAdvisor and Alloy on a separate host | Linux host networking, host mounts and Docker socket |

Already running DockOTLP? Read [Upgrading](#upgrading) before replacing containers.

## Setup

Use a current Docker Compose plugin with `up --wait`, [`!reset` and `!override`](https://docs.docker.com/reference/compose-file/merge/).
For application telemetry, host monitoring or the combined stack, start from
a fresh checkout. Remote hosts can skip directly to [Remote exporters](#remote-exporters).

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
mkdir -p data/alertmanager data/grafana data/loki data/prometheus data/tempo
cp grafana/grafana.ini.sample grafana/grafana.ini
cp .env.sample .env
```

Set a nonempty `GF_SECURITY_ADMIN_PASSWORD` in `.env`. The initial username
defaults to `admin`. Set `GF_SERVER_ROOT_URL` for a reverse proxy if needed.
Keep Grafana, OTLP and Loki behind trusted network controls. OTLP and Loki
accept unauthenticated traffic.

The container users need write access to their data directories. For a fresh
installation on Linux with rootful Docker and no user namespace remapping,
set ownership on the empty directories using the pinned images' user IDs.

```sh
sudo chown 472 data/grafana
sudo chown 65534 data/prometheus data/alertmanager
sudo chown 10001 data/tempo data/loki
```

## Application telemetry

Start the five services in [docker-compose.otel.yaml](docker-compose.otel.yaml).
This group accepts OTLP metrics, traces and logs without collecting host data.

```sh
docker compose -f docker-compose.otel.yaml up -d --wait
```

Open [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview)
and [send telemetry](#send-and-explore-telemetry). Prometheus scrapes itself,
Tempo and Loki. The Collector also forwards application metrics to Prometheus.
This group has no Alertmanager. A `promtool check config` warning about an
unmatched `alertmanagers*.yaml` pattern is expected here.

## Host monitoring

On a trusted Linux host, start [docker-compose.monitoring.yaml](docker-compose.monitoring.yaml).
Keep [docker-compose.exporters.yaml](docker-compose.exporters.yaml) alongside it.
Compose reuses the host agents on `monitor-net`. Node Exporter reads the host
filesystem and cAdvisor needs privileged access and `/dev/kmsg`.

```sh
docker compose -f docker-compose.monitoring.yaml up -d --wait
```

Open [Grafana dashboards](http://127.0.0.1:3000/dashboards) and select **Docker Host**
or **Docker Containers**. Prometheus scrapes itself, Node Exporter, cAdvisor and
Pushgateway. [Alertmanager](alertmanager/config.yaml) accepts [alerts](prometheus/alert.rules)
locally. Configure a notification receiver and route for external delivery.
This group does not start an OTLP endpoint or Loki.

## Combined stack

Keep all three files in the checkout. Put the monitoring file first so the
OTLP readiness check also covers the Collector, Tempo and Loki. Compose merges
Grafana and Prometheus by service name. One Prometheus scrapes all six targets.

```sh
docker compose -f docker-compose.monitoring.yaml -f docker-compose.otel.yaml --profile logs up -d --wait
```

Omit `--profile logs` to run nine services without Alloy. cAdvisor still has
privileged access to the host, including `/var/run`.
The `logs` profile starts [Alloy](alloy/config.alloy) and forwards Docker logs
to `loki:3100`. With monitoring alone, enable this profile only when you set
`LOKI_HOST` to an external Loki address.

## Switch or stop a stack

Use the same files and profiles for `ps`, `logs` and `down` as for `up`.
Stop the current selection before switching. The groups share container names
and store data under `data/`. For example, to switch from application telemetry
to host monitoring, run the following commands.

```sh
docker compose -f docker-compose.otel.yaml ps
docker compose -f docker-compose.otel.yaml down
docker compose -f docker-compose.monitoring.yaml up -d --wait
```

To stop the combined stack with Docker log collection enabled, run

```sh
docker compose -f docker-compose.monitoring.yaml -f docker-compose.otel.yaml --profile logs down
```

Run the standalone exporters on a different host to avoid name and port conflicts.

### Set a default

To keep using `docker compose up -d --wait` without `-f`, choose a `COMPOSE_FILE`
line in [`.env.sample`](.env.sample) and uncomment it in `.env`. For the full
ten-service stack on Linux, use both lines below.

```dotenv
COMPOSE_FILE=docker-compose.monitoring.yaml:docker-compose.otel.yaml
COMPOSE_PROFILES=logs
```

Verify the selection with `docker compose config --services`. Use
`docker compose down` before changing the defaults. Clear `COMPOSE_PROFILES`
when switching away from Docker log collection.

## Endpoints

| Published endpoint | Address on the Docker host | Port override |
| --- | --- | --- |
| Grafana | `http://127.0.0.1:3000` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_HTTP_PORT` |

To avoid a port conflict, prefix the Compose command with
`GRAFANA_PORT=3400 OTLP_GRPC_PORT=24317 OTLP_HTTP_PORT=24318`.

Grafana is published on the host for both groups. The OTLP group also publishes
both OTLP ports and Loki (3100). The Collector health endpoint (13133) and
dynamic Tempo ports are loopback-only. Use
`docker compose -f docker-compose.otel.yaml port tempo 3200` to find the query port.
Prometheus (9090), Alertmanager (9093), Pushgateway (9091), Node Exporter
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

In [Explore](http://127.0.0.1:3000/explore), try these queries with the
provisioned [Prometheus](grafana/provisioning/datasources/prometheus.yaml),
[Tempo and Loki](grafana/provisioning/datasources/datasource.yaml) data sources.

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
Set the monitoring host's address so Alloy can reach Loki.

```sh
LOKI_HOST=your-monitoring-host:3100 docker compose -f docker-compose.exporters.yaml up -d
```

Add the remote host's Node Exporter (9100) and cAdvisor (8080) endpoints to
[the monitoring jobs](prometheus/monitoring.yaml) and reload Prometheus with
`docker kill --signal=HUP prometheus` on the monitoring host. Restrict access
to those ports and the Alloy HTTP server (12345) to trusted hosts.

## Upgrading

1. Pause writers, let the old stack flush and stop it using the old checkout.
   Back up `data/`, `grafana/grafana.ini` and `.env`. Keep the old image
   references for rollback.
2. Choose the files above or [set a default](#set-a-default). The previous
   `docker-compose.yaml` entry point has been removed. Use the combined stack
   with `--profile logs` to retain the original ten services. Set a Grafana password.
   Setting the variable does not reset an existing account. Prometheus and
   Loki are reprovisioned by name on full-stack startup. Update custom dashboards
   that refer to generated UIDs such as `PBFA97CFB590B2093` to use `prometheus`
   and `loki`.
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
