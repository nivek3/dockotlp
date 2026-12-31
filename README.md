# DockOTLP

Run a local OpenTelemetry backend with Docker Compose. Send metrics, traces
and logs to one OTLP endpoint and explore them in Grafana. For host and
container monitoring, use the [full stack](#full-stack) instead.

## Local OTLP stack

Use Docker with a current Compose plugin that supports `up --wait`.

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
docker compose -f compose.local.yaml up -d --wait
```

This starts the [OpenTelemetry Collector](local/collector.yaml), Prometheus,
Tempo, Loki and Grafana. No `.env` file, Docker socket, privileged containers
or host monitoring agents are required. The health check waits for all
five services.

| Endpoint | Default | Override |
| --- | --- | --- |
| [Grafana Explore](http://127.0.0.1:3000/explore) | `http://127.0.0.1:3000` | `GRAFANA_PORT` |
| OTLP/gRPC | `http://127.0.0.1:4317` | `OTLP_GRPC_PORT` |
| OTLP/HTTP | `http://127.0.0.1:4318` | `OTLP_HTTP_PORT` |

Only loopback ports are published. Grafana requires sign-in. On a fresh
installation, sign in with `admin` / `admin` and change the password when
prompted. To choose initial credentials, set `GF_SECURITY_ADMIN_USER` and
`GF_SECURITY_ADMIN_PASSWORD` before the first start. Grafana keeps accounts
in the `grafana-data` volume across restarts. The OTLP receivers are for
local development only.

For an instrumented application on the host, set these variables before
launching it. Replace `my-service` with the application's name.

```sh
export OTEL_SERVICE_NAME=my-service
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
export OTEL_EXPORTER_OTLP_PROTOCOL=grpc
```

In Explore, use the [provisioned data sources](local/datasources.yaml).
Prometheus promotes `service.name` to `service_name`. In Tempo, search
for `{ resource.service.name = "my-service" }`. In Loki, use
`{service_name="my-service"}` and follow the TraceID link on a correlated log.

### Try it with a Rust application

The [otel-kit microservices demo](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)
runs two Axum services and drives requests with k6. See HTTP latency in
Grafana, follow an Articles request into Users in Tempo and find both
responses in Loki by trace ID.

[![Articles request rate, latency, traces and response logs in Grafana](docs/otel-kit.png)](https://github.com/nivek3/otel-kit/tree/main/examples/microservices#grafana-demo)

The demo starts its own copy of this stack with an HTTP dashboard and
a log processor. Stop the standalone stack first to free the ports.
Use this command from the DockOTLP directory when finished.

```sh
docker compose -f compose.local.yaml down
```

## Full stack

> This project is based on [dockprom](https://github.com/stefanprodan/dockprom) by Stefan Prodan, with additional OpenTelemetry integration and enhanced observability features.

### Overview

DockOTLP provides a complete observability stack for Docker hosts and containers, featuring:

- **Grafana**: Visualization and analytics platform
- **Prometheus**: Time-series database for metrics
- **AlertManager**: Alert management and notification system
- **Loki**: Log aggregation system
- **Tempo**: Distributed tracing backend
- **Alloy**: Modern observability pipeline for logs and metrics collection
- **Cadvisor**: Container resource usage and performance monitoring
- **Node Exporter**: Host system metrics collection
- **PushGateway**: Metrics gateway for short-lived jobs
- **OpenTelemetry Collector**: Unified telemetry data collection and processing

### Quick start

Clone the repository if needed, then set up the full stack from its root.

```sh
git clone https://github.com/nivek3/dockotlp.git
cd dockotlp
mkdir -p data/{alertmanager,alloy,grafana,loki,prometheus,tempo}
cp grafana/grafana.ini.sample grafana/grafana.ini
cp .env.sample .env
```

The data directories must be writable by their respective containers.
Configure your environment variables in `.env` before starting the services.

```bash
GF_SECURITY_ADMIN_USER=admin
GF_SECURITY_ADMIN_PASSWORD=changeme
GF_USERS_ALLOW_SIGN_UP=false
GF_SERVER_ROOT_URL=https://grafana.example.com
```

```sh
docker compose up -d
```

### Service Endpoints

- **Grafana**: `http://<host-ip>:3000`
- **Prometheus**: `http://<host-ip>:9090`
- **AlertManager**: `http://<host-ip>:9093`
- **Loki**: `http://<host-ip>:3100`
- **Tempo**: `http://<host-ip>:3200`
- **OpenTelemetry Collector**:
  - OTLP gRPC: `http://<host-ip>:4317`
  - OTLP HTTP: `http://<host-ip>:4318`
  - Health Check: `http://<host-ip>:13133`
  - Metrics: `http://<host-ip>:8888`
- **Alloy**: `http://<host-ip>:12345`
- **Node Exporter**: `http://<host-ip>:9100`
- **PushGateway**: `http://<host-ip>:9091`
- **cAdvisor**: `http://<host-ip>:8080`

## Configuration

### Grafana Setup

1. Access Grafana at `http://<host-ip>:3000`
2. Default credentials:
   - Username: admin
   - Password: changeme

You can customize Grafana settings in the docker-compose file:

```yaml
grafana:
  image: grafana/grafana:10.2.2
  restart: unless-stopped
  environment:
    - GF_SERVER_ROOT_URL=${GF_SERVER_ROOT_URL}
    - GF_SECURITY_ADMIN_USER=${GF_SECURITY_ADMIN_USER:-admin}
    - GF_SECURITY_ADMIN_PASSWORD=${GF_SECURITY_ADMIN_PASSWORD:-changepass}
    - GF_USERS_ALLOW_SIGN_UP=${GF_USERS_ALLOW_SIGN_UP:-false}
```

### Loki Configuration

Loki settings can be configured in `loki/loki.yaml`. For detailed configuration options, refer to the [official documentation](https://grafana.com/docs/loki/latest/configure/examples/).

### Tempo Configuration

Tempo settings can be configured in `tempo/tempo.yaml`. For detailed configuration options, refer to the [official documentation](https://grafana.com/docs/tempo/latest/configuration/manifest/).

### OpenTelemetry Collector Configuration

The full stack uses [otel/otel-collector.yaml](otel/otel-collector.yaml)
for OTLP traces and logs. Prometheus scrapes metrics separately. To send
application metrics over OTLP, use the [local stack](#local-otlp-stack).

### Alloy Configuration

Alloy is a modern observability pipeline that replaces Promtail for log collection. It provides:
- **Docker Log Collection**: Automatic container log discovery
- **Log Processing**: Parsing, filtering, and transformation
- **Multiple Outputs**: Loki, Prometheus, and other backends

Configuration is managed in `alloy/config.alloy`. Key features:
- Automatic Docker container log discovery
- Log parsing and enrichment
- Metrics extraction from logs
- Flexible routing and filtering

### Node Exporter

Node Exporter collects host system metrics including:
- CPU, memory, and disk usage
- Network statistics
- File system metrics
- System load and processes

The exporter runs with host network access to collect system-level metrics and is automatically discovered by Prometheus.

### PushGateway

PushGateway is used for metrics from short-lived jobs that cannot be scraped by Prometheus. It:
- Accepts metrics via HTTP POST requests
- Stores metrics until they are scraped by Prometheus
- Supports batch job monitoring
- Provides a bridge for ephemeral services

### AlertManager Setup

AlertManager handles alert routing and notifications. Configure notification receivers in `alertmanager/config.yaml`.

#### Slack Integration Example

To set up Slack notifications:

1. Create a custom integration in your Slack workspace using "incoming webhooks"
2. Update the AlertManager configuration:

```yaml
route:
  receiver: "slack"

receivers:
  - name: "slack"
    slack_configs:
      - send_resolved: true
        text: "{{ .CommonAnnotations.description }}"
        username: "Prometheus"
        channel: "#<channel>"
        api_url: "https://hooks.slack.com/services/<webhook-id>"
```

## Related Projects

- [dockprom](https://github.com/stefanprodan/dockprom) - Original Docker monitoring solution by Stefan Prodan
- [OpenTelemetry](https://github.com/open-telemetry) - Cloud-native observability framework

## License

[MIT](LICENSE)
