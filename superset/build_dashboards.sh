#!/usr/bin/env bash
# S3.2.1 to S3.2.3: build the dashboards in the running Superset
# (see build_dashboards.py). Re-running recreates them.
# Usage: bash superset/build_dashboards.sh
set -euo pipefail
cd "$(dirname "$0")"
if ! out="$(docker compose exec -T superset python - < build_dashboards.py 2>&1)"; then
  echo "$out" | tail -n 25 >&2
  exit 1
fi
echo "$out" | grep -E '^dashboard '
echo "Open: http://localhost:8088/superset/dashboard/management-overview/"
