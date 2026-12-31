"""Send one correlated OTLP/HTTP sample and read all three signals via Grafana."""

import base64
import json
import os
import secrets
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

grafana = "http://127.0.0.1:" + os.getenv("GRAFANA_PORT", "3000")
collector = "http://127.0.0.1:" + os.getenv("OTLP_HTTP_PORT", "4318")
user = os.getenv("GF_SECURITY_ADMIN_USER", "admin")
password = os.getenv("GF_SECURITY_ADMIN_PASSWORD", "admin")
auth = base64.b64encode(f"{user}:{password}".encode()).decode()
trace_id = secrets.token_hex(16)
span_id = secrets.token_hex(8)
now = time.time_ns()
probe = str(now // 1_000_000)
service = "dockotlp-smoke"
resource = {"attributes": [{"key": "service.name", "value": {"stringValue": service}}]}


def emit(signal, records):
    name = "Spans" if signal == "traces" else signal.capitalize()
    payload = {"resource" + name: [{"resource": resource, "scope" + name: [records]}]}
    req = Request(collector + "/v1/" + signal, json.dumps(payload).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as response:
        result = json.load(response)
        if result.get("partialSuccess"):
            raise RuntimeError(result)


def query(path, **params):
    req = Request(grafana + "/api/datasources/proxy/uid/" + path + "?" + urlencode(params),
                  headers={"Authorization": "Basic " + auth, "Accept": "application/json"})
    with urlopen(req, timeout=5) as response:
        return json.load(response)


emit("metrics", {"metrics": [{"name": "dockotlp_probe", "gauge": {"dataPoints": [
    {"timeUnixNano": str(now), "asInt": probe}
]}}]})
emit("traces", {"spans": [{
    "traceId": trace_id, "spanId": span_id, "name": "dockotlp.probe", "kind": 2,
    "startTimeUnixNano": str(now - 25_000_000), "endTimeUnixNano": str(now)
}]})
emit("logs", {"logRecords": [{
    "timeUnixNano": str(now), "traceId": trace_id, "spanId": span_id,
    "severityText": "INFO", "body": {"stringValue": "DockOTLP probe " + trace_id}
}]})


def metric_exists():
    expression = f'dockotlp_probe{{service_name="{service}"}} == {probe}'
    return query("prometheus/api/v1/query", query=expression)["data"]["result"]


def log_exists():
    expression = f'{{service_name="{service}"}} | trace_id="{trace_id}"'
    streams = query("loki/loki/api/v1/query_range", query=expression)["data"]["result"]
    return any(trace_id in line for stream in streams for _, line, *_ in stream["values"])


def span_metrics_exist():
    expression = f'traces_spanmetrics_latency_bucket{{service="{service}"}}'
    results = query("prometheus/api/v1/query_exemplars", query=expression)["data"]
    return any(
        sample["labels"].get("traceID") == trace_id
        for series in results for sample in series["exemplars"]
    )


checks = {
    "metrics": metric_exists,
    "traces": lambda: "dockotlp.probe" in json.dumps(query("tempo/api/traces/" + trace_id)),
    "logs": log_exists,
    "span metrics and exemplar": span_metrics_exist,
}
deadline = time.monotonic() + 60
while checks:
    for name, check in list(checks.items()):
        try:
            if check():
                print(name, "OK", flush=True)
                del checks[name]
        except TimeoutError:
            continue
        except HTTPError as error:
            if error.code not in (404, 502, 503):
                raise
    if time.monotonic() > deadline and checks:
        raise SystemExit("Timed out waiting for " + ", ".join(checks))
    if checks:
        time.sleep(2)
print("Trace ID:", trace_id)
