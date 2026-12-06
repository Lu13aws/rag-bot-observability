# rag-bot-observability

Requirements-first KPI monitoring for a RAG assistant on AWS: S3, Glue and Athena, with dashboards and row-level security in Apache Superset.

> Status: complete. UAT on 2026-12-06, exit criteria met (`docs/05-uat.md`). All AWS
> resources were removed afterwards; the scripts below rebuild them.

## Goal
Show how business needs for an AI bot are turned into clear reporting
requirements, a KPI catalog and management dashboards. The monitored
system is a fictional RAG assistant inspired by my own RAG platform
([ai-platform-project-v1](https://github.com/Lu13aws/ai-platform-project-v1)).
All data is synthetic.

## Approach
1. Requirements and stakeholder needs: `docs/01-requirements.md`
2. KPI definitions: `docs/02-kpi-catalog.md`
3. Data pipeline: logs -> S3 -> Glue -> Athena
4. Dashboards in Apache Superset (local), after QuickSight was cancelled
5. Validation and acceptance testing

## Architecture

| Step | Component | Status |
|---|---|---|
| 1 | Synthetic query logs (JSON Lines, one file per day) | implemented |
| 2 | S3 `raw/` | implemented |
| 3 | Glue job: JSON to Parquet/Snappy, partitioned by `dt` | implemented |
| 4 | S3 `processed/` and Glue Data Catalog | implemented |
| 5 | Athena tables and KPI reference views (`sql/`) | implemented |
| 6 | Superset (local Docker) with least-privilege IAM user: datasets, row-level security, three dashboards (`superset/`) | implemented; RLS tests and UAT passed (2026-12-06) |

All AWS resources and the local Superset were removed on 2026-12-06 after
the UAT (`infra/13_teardown.sh`); the scripts below rebuild them.

```mermaid
flowchart LR
  gen["Synthetic logs<br/>(local generator)"] --> raw[("S3 raw/")]
  raw --> glue["Glue job<br/>JSON to Parquet"]
  glue --> proc[("S3 processed/")]
  proc --> ath["Athena<br/>KPI views"]
  ath --> ss["Superset (local)<br/>RLS, 3 dashboards"]
  gen -. "compare_kpis.py" .- ath
```

Components, S3 layout, key decisions and what is not implemented:
`docs/04-architecture.md`. The dashboards are specified in
`quicksight/specs/` and built as code (`superset/build_dashboards.py`);
setup, checks and deviations: `superset/README.md`.

Why not QuickSight: it was subscribed on 2026-12-03 for its free trial,
but the trial was not applied and the infrastructure fee was charged. After
the datasets were built and exported (`quicksight/export/`), QuickSight was
unsubscribed on 2026-12-05. Details: `research/notes/aws-pricing-2026-11.md`
("Actual billing") and `research/architecture/bi-tool-after-quicksight.md`.

## Dashboards

Screenshots of the local Superset, signed in as management (all teams).

**Management overview**, day 2026-09-16: target status of all KPIs, breaches
over time, monthly volume and cost.
![Management overview](docs/images/superset-management.png)

Target status table of the same day: the error rate (KPI-02) breaches its
target during the faulty release.
![M1 target status 2026-09-16](docs/images/superset-management-m1-day-breach.png)

**Operations**: daily response time, error rate, failures by type, volume and
the days that breach a target.
![Operations](docs/images/superset-operations.png)

**AI engineering**, model-small, week 2026-W42: no-source share and feedback
per week and the model comparison during the knowledge gap.
![AI engineering](docs/images/superset-ai-engineering.png)

Row-level security: the same Operations dashboard for a Team A user shows only
`team_a` data (build of 2026-12-05, before the final formatting).
![Operations for Team A](docs/images/superset-operations-rls-team-a.png)

## KPIs
Response time (p95), error rate, share of queries without sources,
positive feedback, feedback rate, cost per query, query volume.
Defined in `docs/02-kpi-catalog.md` and implemented as Athena views
(`sql/views/`); the view results match the local validator for every
period and dimension combination (`ingestion/compare_kpis.py`).

## Roadmap
- [x] Requirements and KPI templates
- [x] Fill in requirements and KPI targets
- [x] Synthetic sample data
- [x] Pipeline (S3, Glue, Athena)
- [x] Dashboards in Superset (management, operations, AI engineering)
- [x] Row-level security (tests T1 to T5 passed) and data freshness
- [x] UAT executed on 2026-12-06: 9 passed, 1 passed with deviation, 1 deviation accepted (`docs/05-uat.md`)
- [x] Governance notes: classification, ownership, access, retention (`docs/06-governance.md`)
- [x] Credential check as pre-commit hook
- [x] Architecture documentation (`docs/04-architecture.md`)
- [x] Teardown of all AWS resources and the local Superset on 2026-12-06; budget kept until the final invoice

## Data
Only synthetic data. No personal data.

### Synthetic sample data
The generator creates 90 days of query logs (2026-08-01 to 2026-10-29) for
a fictional RAG assistant, including three built-in incident scenarios
(see `docs/01-requirements.md`, section 5.3). Only one example day
(`sample-data/raw/dt=2026-08-03/`) is committed; the full set is
regenerated from a fixed seed, so it is identical on every machine.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python ingestion/generate_sample_logs.py   # writes sample-data/raw/dt=*/queries.jsonl
python ingestion/validate_sample_logs.py   # data checks + KPI results, exit code 1 on failure
```

Options: `--seed`, `--start`, `--days`, `--out`. Changing them produces a
different data set.

## Pipeline (AWS)

Prerequisites: AWS CLI v2, bash (Git Bash on Windows), an AWS profile for
region `eu-central-1`. Copy `infra/config.env.example` to `infra/config.env`
(git-ignored) and fill in bucket name and alert e-mail. The account ID is
read at runtime and never stored in the repository.

Run the scripts in this order. Each script checks first whether a resource
already exists, prints every AWS command before it runs, and supports
`DRY_RUN=1` to only print the commands.

| Script | Step |
|---|---|
| `infra/00_check_identity.sh` | Show the AWS identity and its permissions (read-only) |
| `infra/01_budget.sh` | Monthly project budget filtered on the tag `Project`, e-mail alerts |
| `infra/02_s3_bucket.sh` | Private, encrypted project bucket |
| `infra/03_upload.sh` | Validate the sample data locally, then upload data and Glue script |
| `infra/04_iam_glue_role.sh` | Least-privilege IAM role for the Glue job |
| `infra/05_glue_job.sh` | Glue database and job (2 workers, 10-minute timeout) |
| `infra/06_run_glue_job.sh` | Run the Glue job and check partitions and row count |
| `infra/07_athena.sh` | Athena workgroup (scan limit 100 MB), tables, row-count checks |
| `infra/08_athena_views.sh` | KPI reference views |
| `infra/09_tag_coverage.sh` | Check that all cost-relevant resources carry the project tag (read-only) |

Checks after the pipeline:

```bash
python ingestion/compare_kpis.py   # Athena views vs. local validator, exit code 1 on mismatch
bash infra/09_tag_coverage.sh      # exit code 1 if a cost-relevant resource is untagged
```

Optional read-only reports: `infra/10_cost_report.sh` (Cost Explorer,
0.01 USD per request) and `infra/11_inventory.sh` (resource inventory).
Pricing basis: `research/notes/aws-pricing-2026-11.md`.

Dashboards (details in `superset/README.md`):

| Script | Step |
|---|---|
| `infra/14_superset_iam.sh` | Least-privilege IAM user for Superset; access key goes straight into a local AWS profile, never printed |
| `superset/setup.sh` | Build and start Superset 6.1.0 on `http://localhost:8088` |
| `superset/setup_rls.sh` | Roles, test users, row-level security filters |
| `superset/test_rls.py` | RLS tests T1 to T5 through the Superset API |
| `superset/build_dashboards.sh` | The three dashboards, as code |

Demo (whole setup in one run, e.g. before a presentation):

| Script | Step |
|---|---|
| `infra/15_demo_up.sh` | Runs all steps above in order, from the sample data to the RLS tests; asks once, stops at the first error; about 45 to 60 minutes, cost below 0.10 USD. `--plan` only lists the steps |
| `infra/16_demo_down.sh` | Teardown (asks per resource), then removes the local Superset and the local AWS profile of the Superset user |

`15_demo_up.sh` has not yet been run end to end; the single scripts have.

After testing:

| Script | Step | Status |
|---|---|---|
| `infra/12_quicksight_export.sh` | Read-only export of the QuickSight dashboard, analysis and dataset definitions before QuickSight is cancelled; account ID, e-mail addresses and bucket name are masked | run on 2026-12-05 (`quicksight/export/`) |
| `infra/13_teardown.sh` | List all project resources by tag and delete them, incl. the Superset IAM user; dry run by default, `--execute` asks for confirmation per resource | run on 2026-12-06; all resources deleted except the budget (kept until the final invoice) |

## Credential check (before each commit)

This repository is public. Before each commit, check that no AWS account
ID, ARN, access key, private key or e-mail address is included:

```bash
bash tools/install_hooks.sh                      # once per clone: run the check as pre-commit hook
python tools/check_secrets.py                    # manual run: all files git would commit
python tools/check_secrets.py quicksight/export  # also the QuickSight export
```

With the hook installed, a finding blocks the commit.

The check scans tracked and untracked (not ignored) files, plus any extra
files or folders given as arguments, e.g. the output of
`describe-dashboard-definition`. Placeholders such as `${ACCOUNT_ID}` or
`__BUCKET__`, AWS-managed policy ARNs and `example.com` addresses are
allowed. If `infra/config.env` exists, the real bucket name is checked too.
On findings it lists each one (file, line, type, masked value) and exits
with code 1.

## Author
Luciano Sulaimon, Business Analyst / Requirements Engineer
[LinkedIn](https://www.linkedin.com/in/luciano-sulaimon/)
