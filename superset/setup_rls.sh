#!/usr/bin/env bash
# S3.3.1: create roles, test users and row-level security filters in the
# running Superset (see setup_rls.py). Adds a random READER_PASSWORD to the
# git-ignored superset/.env on the first run. Re-running is safe.
# Usage: bash superset/setup_rls.sh
set -euo pipefail
cd "$(dirname "$0")"

if ! grep -q '^READER_PASSWORD=' .env; then
  echo "READER_PASSWORD=$(python -c 'import secrets; print(secrets.token_urlsafe(12))')" >> .env
  echo "Added READER_PASSWORD to superset/.env."
fi
READER_PASSWORD="$(grep '^READER_PASSWORD=' .env | cut -d= -f2- | tr -d '\r')"
export READER_PASSWORD

if ! out="$(docker compose exec -T -e READER_PASSWORD superset python - < setup_rls.py 2>&1)"; then
  echo "$out" | tail -n 20 >&2
  exit 1
fi
echo "$out" | grep -E '^(user|rls) '
echo "Test users: reader_team_a, reader_team_b, reader_management, reader_no_team"
echo "Password: READER_PASSWORD in superset/.env"
