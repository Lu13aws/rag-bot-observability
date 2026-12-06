# Superset dashboards

Local Apache Superset 6.1.0 on the Athena KPI views. It replaces QuickSight,
which was cancelled on 2026-12-05 (decision:
`research/architecture/bi-tool-after-quicksight.md`). The dashboard
specifications are in `quicksight/specs/` (folder name kept for history).

Status: built and checked on 2026-12-05. The formal UAT (`docs/05-uat.md`)
is not executed yet.

## Architecture

```
Athena views (v_kpi_all, v_failures_by_type)
   ^  PyAthena, IAM user superset-rag-bot-observability (least privilege)
Superset 6.1.0 in Docker (one container, SQLite metadata, localhost only)
   -> 3 dashboards with native filters and row-level security
```

- **Local only:** the container listens on `127.0.0.1:8088`; there is no
  public URL.
- **No secrets in the repository:** `superset/.env` (secret key, admin and
  test user passwords) and `superset/.env.aws` (keys of the Superset IAM
  user only, never the admin profile) are git-ignored.
- **Access to AWS:** IAM user from `infra/14_superset_iam.sh`. It can only
  run queries in the project workgroup, read the Glue catalog of
  `rag_bot_obs`, read `processed/` and `reference/`, and write
  `athena-results/`.

## Setup

Prerequisites: pipeline and Athena views (see the main README), Docker
Desktop, AWS CLI.

```bash
bash infra/14_superset_iam.sh        # IAM user + local profile rag-bot-obs-superset
bash superset/setup.sh               # build, initialise, start on http://localhost:8088
```

Then, in Superset as `admin` (password: `ADMIN_PASSWORD` in `superset/.env`):

1. Settings -> Database Connections -> + Database -> Amazon Athena, display
   name `athena-rag-bot-obs`, SQLAlchemy URI (replace `<bucket>`; no keys
   in the URI):
   ```
   awsathena+rest://@athena.eu-central-1.amazonaws.com:443/rag_bot_obs?s3_staging_dir=s3%3A%2F%2F<bucket>%2Fathena-results%2F&work_group=rag-bot-observability&catalog_name=AwsDataCatalog
   ```
2. Datasets -> + Dataset: `rag_bot_obs.v_kpi_all` and
   `rag_bot_obs.v_failures_by_type`.

Then:

```bash
bash superset/setup_rls.sh           # roles, test users, row-level security filters
python superset/test_rls.py          # RLS tests T1 to T5 through the API (about 0.001 USD)
bash superset/build_dashboards.sh    # the three dashboards
```

## Dashboards

| Dashboard | Spec | Charts |
|---|---|---|
| Management overview | `quicksight/specs/01-management-overview.md` | M1 target status table, M2 breach heatmap, M3 volume and cost per month, "How to read" |
| Operations | `quicksight/specs/02-operations.md` | O1 p95 latency, O2 error rate, O3 failures by error type, O4 query volume, O5 days breaching targets |
| AI engineering | `quicksight/specs/03-ai-engineering.md` | A1 to A3 weekly KPI-03 to KPI-05, A4 model comparison, A5 KPI-03 and KPI-04 combined |

All charts read precomputed rows; no KPI is recalculated (NFR-04). Every
chart title names its KPI IDs.

## Access model (spec 04)

| Role | Purpose |
|---|---|
| `Gamma` + `kpi_viewer` | View dashboards; datasource access to the two datasets only; no SQL Lab |
| `team_a`, `team_b`, `management` | Marker roles for row-level security; each user has at most one |

| RLS filter | Type | Clause | Applies to |
|---|---|---|---|
| `team_a only` | Regular | `user_group = 'team_a'` | role `team_a` |
| `team_b only` | Regular | `user_group = 'team_b'` | role `team_b` |
| `deny without team` | Base | `1 = 0` | everyone except `team_a`, `team_b`, `management` |

Test users: `reader_team_a`, `reader_team_b`, `reader_management`,
`reader_no_team` (password: `READER_PASSWORD` in `superset/.env`). The
admin is in `management`.

## Checks done on 2026-12-05

| Check | Result |
|---|---|
| Row counts through Superset | `v_kpi_all` 13,734, `v_failures_by_type` 2,176 |
| `test_rls.py` (T1 to T5, 20 checks) | all passed; `reader_no_team` sees no rows in both datasets (T4) |
| Management, week 2026-W43 | KPI-03 6.25 %, KPI-04 87.58 %, KPI-05 7.13 % |
| Management, day 2026-09-16 | KPI-02 5.61 % BREACH (red), KPI-01 6,145 ms, KPI-07 374 |
| Operations, team_a, 2026-09-16 | O2 tooltip 5.4 % (one decimal at that time; spec 5.38 %), O3 12 (llm_api): both datasets show the same selection |
| AI engineering, 2026-W42 | A1 peak at about 25.6 % above the 10 % line (spec 25.57 %); with model-small 25.2 %; A4 model-small 25.20 % / 70.83 % (both breach), model-large 26.49 % (breach) / 77.78 % |
| `reader_team_a` in the browser | team filter starts with `team_a`; no SQL Lab |

## Lessons learned (Superset 6.1 with Athena)

- **Catalog name:** PyAthena sends `awsdatacatalog` (lower case). With a
  policy scoped to `datacatalog/AwsDataCatalog`, Athena denies
  `ListDatabases`. Fix: `catalog_name=AwsDataCatalog` in the URI, not a
  wider policy.
- **"Select first filter value by default"** needs `requiredFirst` in the
  filter configuration and *no* default value; a default of `null` counts as
  an explicitly empty selection, and the query gets `1 = 0`.
- **Calculated columns** are expanded when used as columns, not inside the
  SQL of an ad-hoc metric; repeat the expression there.
- **Native filters** apply to every chart in scope whose dataset has a
  column of the same name, so one team filter covers both datasets.
- **Debugging:** `SUPERSET_LOG_QUERIES=1` in `superset/.env` prints every
  query sent to Athena to the container log.

## Deviations from the specs

| Spec | Deviation | Reason |
|---|---|---|
| 01 V1, V2 | One target status table (red row cell for breaches) instead of seven KPI tiles plus a table | One visual for value, target, sample and status; less to maintain |
| 01 V5 | Small multiples of all KPI trends not built | Trends are on the operations and AI engineering dashboards |
| 01 guard `rows_per_kpi` | Not needed | Filters are single-select and required |
| 01 to 03 markers | No hollow grey markers for "not evaluated" in line charts | Not supported by the Superset line chart; the status is shown in the tables and explained in "How to read" |
| 04 `team-defaults` | Replaced by "first filter value by default" | RLS hides the other values, so a team lead's first value is the own team |
| 05 SPICE refresh | No import; live queries with a one-hour result cache | Superset has no SPICE; see spec 05 |

## Cost

Superset itself: 0 USD (local). Every chart load runs a small Athena query
(at least 10 MB billed, about 0.00005 USD); results are cached for one hour.
While the filters resolve, Superset also sends a few short-lived queries,
which are replaced immediately.

## Stop and remove

```bash
docker compose -f superset/docker-compose.yml stop        # stop, keep dashboards
docker compose -f superset/docker-compose.yml down -v     # remove container and metadata
```

The IAM user is deleted by `infra/13_teardown.sh`.

Done on 2026-12-06 after the UAT: container, volume and the local image
removed, IAM user and local AWS profile `rag-bot-obs-superset` deleted.
Screenshots of the final dashboards: `docs/images/`.
