#!/usr/bin/env bash
# Rebuild the complete demo (AWS pipeline + local Superset with dashboards)
# from the scripts in this repository, e.g. before a presentation.
#
# Runs the existing scripts in order and stops at the first error:
#   data (generate if missing) -> 01 budget -> 02 to 08 pipeline
#   -> compare_kpis.py -> 09 tag coverage -> 14 Superset IAM user
#   -> superset/setup.sh, setup_rls.sh, build_dashboards.sh -> test_rls.py
# All steps are idempotent, so a re-run after an error continues safely.
#
# Duration: about 45 to 60 minutes (Glue run and Docker image build).
# Cost: well below 0.10 USD. Remove everything afterwards with
#   bash infra/16_demo_down.sh
#
# Usage: bash infra/15_demo_up.sh          (asks once, then runs all steps)
#        bash infra/15_demo_up.sh --plan   (only list the steps)
set -euo pipefail
cd "$(dirname "$0")/.."

STEPS=(
  "python ingestion/generate_sample_logs.py   (only if data is missing)"
  "bash infra/01_budget.sh"
  "bash infra/02_s3_bucket.sh"
  "bash infra/03_upload.sh"
  "bash infra/04_iam_glue_role.sh"
  "bash infra/05_glue_job.sh"
  "bash infra/06_run_glue_job.sh"
  "bash infra/07_athena.sh"
  "bash infra/08_athena_views.sh"
  "python ingestion/compare_kpis.py"
  "bash infra/09_tag_coverage.sh"
  "bash infra/14_superset_iam.sh"
  "bash superset/setup.sh"
  "wait for http://localhost:8088/health"
  "bash superset/setup_rls.sh"
  "bash superset/build_dashboards.sh"
  "python superset/test_rls.py"
)

echo "Demo rebuild, steps:"
for i in "${!STEPS[@]}"; do printf '  %2d. %s\n' "$((i + 1))" "${STEPS[$i]}"; done
[[ "${1:-}" == "--plan" ]] && exit 0

# Preflight: tools that the steps need
for tool in aws docker python; do
  command -v "$tool" > /dev/null || { echo "Missing tool: $tool (run this in Git Bash)" >&2; exit 1; }
done
python -c "import zoneinfo; zoneinfo.ZoneInfo('Europe/Zurich')" 2> /dev/null \
  || { echo "Python needs tzdata: pip install -r requirements.txt" >&2; exit 1; }
docker info > /dev/null 2>&1 || { echo "Docker is not running" >&2; exit 1; }
aws sts get-caller-identity > /dev/null || { echo "No valid AWS credentials" >&2; exit 1; }

echo
read -r -p "This creates AWS resources (cost < 0.10 USD). Type 'demo' to start: " answer < /dev/tty
[[ "$answer" == "demo" ]] || { echo "Cancelled."; exit 0; }

step() { echo; echo "######## $*"; }

step "Sample data"
days=$(find sample-data/raw -name queries.jsonl 2> /dev/null | wc -l)
if [[ "$days" -lt 90 ]]; then
  python ingestion/generate_sample_logs.py
else
  echo "90 days present, not regenerated."
fi

for s in 01_budget 02_s3_bucket 03_upload 04_iam_glue_role 05_glue_job \
         06_run_glue_job 07_athena 08_athena_views; do
  step "infra/$s.sh"
  bash "infra/$s.sh"
done

step "KPI check: Athena views vs. local validator"
python ingestion/compare_kpis.py

step "Tag coverage"
bash infra/09_tag_coverage.sh

step "Superset IAM user"
bash infra/14_superset_iam.sh

step "Superset"
bash superset/setup.sh

step "Wait until Superset answers"
for _ in $(seq 1 60); do
  curl -sf http://localhost:8088/health > /dev/null && break
  sleep 5
done
curl -sf http://localhost:8088/health > /dev/null || { echo "Superset did not start within 5 minutes" >&2; exit 1; }
echo "Superset is up."

step "Roles, users, row-level security"
bash superset/setup_rls.sh

step "Dashboards"
bash superset/build_dashboards.sh

step "RLS tests"
python superset/test_rls.py

echo
echo "Demo ready: http://localhost:8088"
echo "  admin password and READER_PASSWORD: superset/.env"
echo "Afterwards: bash infra/16_demo_down.sh"
