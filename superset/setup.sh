#!/usr/bin/env bash
# S3.1.1: build and start the local Superset.
# 1. superset/.env with a random secret key and admin password (once)
# 2. superset/.env.aws with the keys of the AWS profile rag-bot-obs-superset
#    (created by infra/14_superset_iam.sh); only this profile, never the
#    admin profile, is passed to the container
# 3. build the image, initialise the metadata database, create the admin
#    user, start the container on http://localhost:8088
# Both .env files are git-ignored. Re-running is safe.
# Usage: bash superset/setup.sh
set -euo pipefail
cd "$(dirname "$0")"
PROFILE="${SUPERSET_PROFILE:-rag-bot-obs-superset}"

if [[ ! -f .env ]]; then
  {
    echo "SUPERSET_SECRET_KEY=$(python -c 'import secrets; print(secrets.token_urlsafe(42))')"
    echo "ADMIN_PASSWORD=$(python -c 'import secrets; print(secrets.token_urlsafe(12))')"
  } > .env
  echo "Created superset/.env (secret key and admin password)."
fi

aws configure export-credentials --profile "$PROFILE" --format env-no-export \
  | tr -d '\r' > .env.aws
echo "Wrote superset/.env.aws from profile $PROFILE (keys not printed)."

docker compose build
# shellcheck disable=SC2016
docker compose run --rm superset sh -c '
  superset db upgrade &&
  (superset fab list-users | grep -q "username:admin" ||
   superset fab create-admin --username admin --firstname Admin --lastname User \
     --email admin@example.com --password "$ADMIN_PASSWORD") &&
  superset init'
docker compose up -d
echo "Superset: http://localhost:8088  user: admin  password: see ADMIN_PASSWORD in superset/.env"
