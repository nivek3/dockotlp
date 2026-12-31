# DockOTLP

Run **Grafana and Prometheus** with Docker Compose. Add OpenTelemetry, Linux
host monitoring or both. All combinations share one Grafana and one Prometheus.

**Upgrading?** [Back up your data first](docs/operations.md#upgrading).
Loki now deletes logs older than 30 days, including existing logs.

## Quick start

Use a recent Docker Compose plugin with `up --wait`, [`!reset` and `!override`](https://docs.docker.com/reference/compose-file/merge/).

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
mkdir -p data/grafana data/prometheus data/tempo data/loki
cp grafana/grafana.ini.sample grafana/grafana.ini
cp .env.sample .env
```

Set `GF_SECURITY_ADMIN_PASSWORD` in `.env`. On Linux, check
[data directory permissions](docs/operations.md#linux-permissions) before starting.

```sh
docker compose up -d --wait
```

Sign in to [Grafana Explore](http://127.0.0.1:3000/explore) as `admin`.
Select **Prometheus** and run `up{job="prometheus"}`. Expect `1` after the first scrape.
To start Grafana alone, use `docker compose up -d --wait grafana`.

## Optional services

Keep `docker-compose.yaml` first. Choose one command below or
[save the selection in `.env`](docs/operations.md#set-a-default).

### Application telemetry

Add the OpenTelemetry Collector, Tempo and Loki for metrics, traces and logs.

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml up -d --wait
```

[Check Collector and Loki readiness](docs/operations.md#send-and-explore-telemetry)
before sending OTLP to `127.0.0.1:4317` (gRPC) or `127.0.0.1:4318` (HTTP).
Open the [OTLP service overview](http://127.0.0.1:3000/d/dockotlp/otlp-service-overview).

### Host monitoring

Add Node Exporter, cAdvisor and Pushgateway for the [host and container dashboards](http://127.0.0.1:3000/dashboards).
Use a trusted Linux host because cAdvisor runs privileged.

```sh
docker compose -f docker-compose.yaml -f docker-compose.monitoring.yaml up -d --wait
```

### Combined stack

Run both groups on a trusted Linux host. Omit `--profile logs` to skip Alloy and Docker logs.

```sh
docker compose -f docker-compose.yaml -f docker-compose.otel.yaml \
  -f docker-compose.monitoring.yaml --profile logs up -d --wait
```

To [switch or stop](docs/operations.md#switch-or-stop-a-stack), use the same files
and profiles with `down`. Data stays in `data/`.

## Operations

Collect from another Linux host with [`docker-compose.exporters.yaml`](docs/operations.md#remote-exporters).

[Ports](docs/operations.md#endpoints) · [Alerts](docs/operations.md#host-monitoring) · [Rust demo](docs/operations.md#rust-example) · [Upgrade and rollback](docs/operations.md#upgrading)

Based on [dockprom](https://github.com/stefanprodan/dockprom) by Stefan Prodan. [MIT](LICENSE)
