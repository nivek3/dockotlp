# DockOTLP

Send traces, metrics and logs to one OpenTelemetry Collector. Explore them in
Grafana with Prometheus, Tempo and Loki.

| Choose | Start | Access |
| --- | --- | --- |
| [Local development](#local-development) | `docker compose -f compose.local.yaml up -d --wait` | Five services, loopback only |
| [Full stack](#full-stack) | `docker compose up -d --wait` after setup | Adds Linux host metrics, Docker logs, alerts and Pushgateway |
| [Remote exporters](#remote-exporters) | `docker compose -f docker-compose.exporters.yaml up -d` | Three agents on another Linux host |

The local and full stacks use the same [Collector](otel/otel-collector.yaml), [Tempo](tempo/tempo.yaml),
[Loki](loki/loki.yaml), [data sources](grafana/provisioning/datasources/datasource.yaml)
and [service dashboard](grafana/dashboards/overview.json). The separate entry
points keep the existing full-stack command and keep privileged containers and
the Docker socket out of local development.

Already running DockOTLP? Read [Upgrading](#upgrading) before replacing containers.

## Local development

Use Docker with a Compose plugin that supports `up --wait`.

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
docker compose -f compose.local.yaml up -d --wait
```

Open [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview).
On a fresh installation, sign in with `admin` / `admin` and change the password.
To choose initial credentials, set `GF_SECURITY_ADMIN_USER` and
`GF_SECURITY_ADMIN_PASSWORD` before the first start. Anonymous access and sign-up
are disabled. No environment file is required.

| Published endpoint | Default address | Port override |
| --- | --- | --- |
| Grafana | `http://127.0.0.1:3000` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_HTTP_PORT` |

To avoid a port conflict, prefix the Compose command with
`GRAFANA_PORT=3400 OTLP_GRPC_PORT=24317 OTLP_HTTP_PORT=24318`.
Stop with `docker compose -f compose.local.yaml down`. Grafana accounts and
settings persist in the `grafana-data` volume. Treat local telemetry as
disposable. Removing the volume also removes the Grafana database.

## Send and explore telemetry

Set these variables for an instrumented application on the host.

```sh
export OTEL_SERVICE_NAME=my-service
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
export OTEL_EXPORTER_OTLP_PROTOCOL=grpc
```

For OTLP/HTTP, use `http/protobuf` and the base URL `http://127.0.0.1:4318`.
In the Compose network the Collector hostname is `collector` locally and
`otel-collector` in the full stack.

The dashboard shows server span rate, p95 duration, error rate, recent traces,
active metric series and logs. Tempo generates the top row from server spans.
Allow time for a few exports and send repeated requests to see rates. The
service menu lists traced services. Leave **All** selected or type a service
name for applications that only export logs or metrics.

In [Explore](http://127.0.0.1:3000/explore), try these queries.

| Source and UID | Query |
| --- | --- |
| Prometheus · `prometheus` | `count by (__name__) ({service_name="my-service"})` |
| Tempo · `tempo` | `{ resource.service.name = "my-service" }` |
| Loki · `loki` | `{service_name="my-service"}` |

Expand a correlated log and follow **Tempo** to its trace. A span links back
to logs by service and trace ID, and to span rates in Prometheus. Application
metrics use `service_name`. Tempo-generated metrics use `service` and link
exemplars to traces. Service graphs need matching client and server spans.

### Smoke test

With Python 3.8+ and the stack ready, run `python3 tests/smoke.py`. Set
`GF_SECURITY_ADMIN_USER` and `GF_SECURITY_ADMIN_PASSWORD` in the shell to
the **current** Grafana credentials if different from `admin` / `admin`.
Export any `GRAFANA_PORT` and `OTLP_HTTP_PORT` overrides too. The script does
not read Compose's `.env` file.

The test writes one metric, server span and correlated log for
`dockotlp-smoke`. It reads them through Grafana and checks that Tempo sent
a latency exemplar with the same trace ID to Prometheus. It prints the ID
on success and exits nonzero on failure.

### Rust example

The [otel-kit microservices demo](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)
runs two Axum services with k6 and its own LGTM backend. It uses overlapping
default ports. Stop the standalone stack or choose alternate ports first.

[![HTTP traffic and response logs in the otel-kit demo](docs/otel-kit.png)](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)

## Full stack

Use a trusted Linux Docker host. cAdvisor needs privileged access and
`/dev/kmsg`. Node Exporter reads the host filesystem and Alloy uses the
Docker socket to collect container logs. Review these mounts before starting.

[docker-compose.yaml](docker-compose.yaml) connects the services on
`monitor-net` and declares their startup dependencies. It loads service
definitions with Compose [`extends`](https://docs.docker.com/compose/how-tos/multiple-compose-files/extends/).

| Edit | Services |
| --- | --- |
| [compose/monitoring.yaml](compose/monitoring.yaml) | Prometheus, Alertmanager, Pushgateway and Grafana |
| [compose/telemetry.yaml](compose/telemetry.yaml) | OpenTelemetry Collector, Tempo and Loki |
| [compose/exporters.yaml](compose/exporters.yaml) | Node Exporter, cAdvisor and Alloy |

Run Compose from the repository root. Keep the `compose/` directory alongside
the entry files when copying a deployment. Use `docker compose config --services`
to list the assembled stack after configuration.

On a fresh checkout, create writable data directories and configuration files.

```sh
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

Grafana, both OTLP ports and Loki (3100) are published on host interfaces.
Keep unauthenticated ingestion and Loki behind trusted network controls.
The Collector health endpoint (13133) and dynamically assigned Tempo ports
are loopback-only. Use `docker compose port tempo 3200` to find the latter.
Prometheus (9090), Alertmanager (9093), Pushgateway (9091), Node Exporter
(9100), cAdvisor (8080) and Alloy (12345) are internal to `monitor-net`.

- [Prometheus](prometheus/prometheus.yaml) receives OTLP metrics, accepts
  Tempo remote writes and scrapes six targets. [Host alerts](prometheus/alert.rules)
  are enabled. Enable `jenkins.rules` only on hosts running Jenkins.
- [Alertmanager](alertmanager/config.yaml) accepts alerts locally. Configure a
  receiver and route before expecting external notifications.
- [Alloy](alloy/config.alloy) sends Docker logs to `loki:3100` on the Compose network.

## Remote exporters

On another trusted Linux host, [docker-compose.exporters.yaml](docker-compose.exporters.yaml)
reuses [the three exporter definitions](compose/exporters.yaml) with host
networking. Keep [alloy/config.alloy](alloy/config.alloy) in the checkout.
Set the monitoring host's address so Alloy can reach Loki.

```sh
LOKI_HOST=your-monitoring-host:3100 docker compose -f docker-compose.exporters.yaml up -d
```

Add the remote host's Node Exporter (9100) and cAdvisor (8080) endpoints to
[Prometheus](prometheus/prometheus.yaml). Restrict access to those ports and
the Alloy HTTP server (12345) to trusted hosts.

## Upgrading

1. Pause writers and let the old stack flush. Back up the stopped full-stack
   `data/` directory, Grafana configuration and `.env`, or the local
   `grafana-data` volume. Keep the old image references for rollback. Avoid
   `down -v` when preserving local accounts.
2. Review overrides. The full stack requires an explicit Grafana password.
   Setting the variable does not reset an existing account. Prometheus and
   Loki are reprovisioned by name on full-stack startup. Update custom dashboards
   that refer to generated UIDs such as `PBFA97CFB590B2093` to use `prometheus`
   and `loki`. The local stack already uses these UIDs.
3. [Tempo 3 monolithic mode](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/migrate-to-3/#migrate-a-monolithic-deployment)
   uses the live-store without Kafka. Remove old ingester, compactor,
   generator traces storage and local-blocks settings from custom overrides.
   The full stack retains `/var/tempo/blocks` and a one-hour retention setting.
   [Tempo 3.1 writes vParquet5](https://grafana.com/docs/tempo/latest/set-up-for-tracing/setup-tempo/upgrade/).
   Test historical queries against a copy of your data before switching over.
4. Pull the selected Compose file's images and start with its command above.
   Verify sign-in, run the smoke test and check a known historical trace.
   To roll back, stop the new stack and restore matching configuration,
   images and pre-upgrade backups together.

The active Compose files now share the top-level service configurations.
Only `local/prometheus.yaml` is specific to the five-service stack.
The older standalone files under `local/` remain for existing bind mounts.
The full stack no longer publishes unused Collector debug ports 1888, 8888,
8889 and 55679. Check any port overrides before upgrading.

## Credits and license

Based on [dockprom](https://github.com/stefanprodan/dockprom) by Stefan Prodan.
[MIT](LICENSE)
