# DockOTLP

Send traces, metrics and logs to one OpenTelemetry Collector. Explore them in
Grafana with Prometheus, Tempo and Loki.

| Choose | Start | Access |
| --- | --- | --- |
| [Full stack](#full-stack) | `docker compose up -d --wait` after setup | Ten services on a trusted Linux host |
| [Remote exporters](#remote-exporters) | `docker compose -f docker-compose.exporters.yaml up -d` | Three agents on another Linux host |

Already running DockOTLP? Read [Upgrading](#upgrading) before replacing containers.

## Full stack

Use a trusted Linux Docker host with a current Docker Compose plugin. cAdvisor
needs privileged access and `/dev/kmsg`. Node Exporter reads the host filesystem
and Alloy uses the Docker socket to collect container logs. Review these mounts
before starting.

[docker-compose.yaml](docker-compose.yaml) connects the services on
`monitor-net` and declares their startup dependencies. It loads service
definitions with Compose [`extends`](https://docs.docker.com/compose/how-tos/multiple-compose-files/extends/).

| Edit | Services |
| --- | --- |
| [docker-compose.monitoring.yaml](docker-compose.monitoring.yaml) | Prometheus, Alertmanager, Pushgateway and Grafana |
| [docker-compose.otel.yaml](docker-compose.otel.yaml) | OpenTelemetry Collector, Tempo and Loki |
| [docker-compose.exporters.yaml](docker-compose.exporters.yaml) | Node Exporter, cAdvisor and Alloy |

Keep all four Compose files together in the repository root. Run
`docker compose config --services` after setup to list the ten services.
The main file uses [`!reset` and `!override`](https://docs.docker.com/reference/compose-file/merge/)
to put exporters on the bridge network and omit the remote host's `/cgroup`
mount. The standalone exporter command below keeps host networking.

Clone the repository and prepare the data directories and configuration files.

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
mkdir -p data/{alertmanager,grafana,loki,prometheus,tempo}
cp grafana/grafana.ini.sample grafana/grafana.ini
cp .env.sample .env
```

Set a nonempty `GF_SECURITY_ADMIN_PASSWORD` in `.env` and optionally set
`GF_SERVER_ROOT_URL` for a reverse proxy. Ensure the data directories are
writable by the corresponding image users. Then start the stack.

```sh
docker compose up -d --wait
docker compose ps
```

Open [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview)
and sign in with your configured Grafana credentials. The initial username
defaults to `admin`. Grafana stores accounts and settings under `data/grafana`.

| Published endpoint | Address on the Docker host | Port override |
| --- | --- | --- |
| Grafana | `http://127.0.0.1:3000` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_HTTP_PORT` |

To avoid a port conflict, prefix the Compose command with
`GRAFANA_PORT=3400 OTLP_GRPC_PORT=24317 OTLP_HTTP_PORT=24318`.
Stop the stack with `docker compose down`.

Grafana, both OTLP ports and Loki (3100) are published on host interfaces.
Keep unauthenticated ingestion and Loki behind trusted network controls.
The Collector health endpoint (13133) and dynamically assigned Tempo ports
are loopback-only. Use `docker compose port tempo 3200` to find the latter.
Prometheus (9090), Alertmanager (9093), Pushgateway (9091), Node Exporter
(9100), cAdvisor (8080) and Alloy (12345) are internal to `monitor-net`.

- [Prometheus](prometheus/prometheus.yaml) receives OTLP metrics, accepts
  Tempo remote writes and scrapes six targets. [Host alerts](prometheus/alert.rules)
  are enabled.
- [Alertmanager](alertmanager/config.yaml) accepts alerts locally. Configure a
  receiver and route before expecting external notifications.
- [Alloy](alloy/config.alloy) sends Docker logs to `loki:3100` on the Compose network.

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
[provisioned data sources](grafana/provisioning/datasources/datasource.yaml).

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
[Prometheus](prometheus/prometheus.yaml). Restrict access to those ports and
the Alloy HTTP server (12345) to trusted hosts.

## Upgrading

1. Pause writers, let the old stack flush and stop it. Back up `data/`,
   `grafana/grafana.ini` and `.env`. Keep the old image references for rollback.
2. Review overrides. The full stack requires an explicit Grafana password.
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
4. Run `docker compose pull` and `docker compose up -d --wait`.
   Sign in to Grafana, verify all three signals in Explore and check a known historical trace.
   To roll back, stop the new stack and restore matching configuration,
   images and pre-upgrade backups together.

The full stack no longer publishes unused Collector debug ports 1888, 8888,
8889 and 55679. Check any port overrides before upgrading.

## Credits and license

Based on [dockprom](https://github.com/stefanprodan/dockprom) by Stefan Prodan.
[MIT](LICENSE)
