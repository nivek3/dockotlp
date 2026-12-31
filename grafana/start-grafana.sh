#!/bin/sh
set -eu

# Grafana expects a single definition per UID. Append mounted options under
# the final jsonData key without modifying the read-only source files.
{
  cat /etc/dockotlp/prometheus.yaml
  for options in /etc/dockotlp/prometheus.d/*.yaml; do
    [ -f "$options" ] || continue
    sed 's/^/      /' "$options"
  done
} > /etc/grafana/provisioning/datasources/base.yaml

exec /run.sh "$@"
