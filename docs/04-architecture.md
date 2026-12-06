# Architecture

> **Status: Describes the implemented state on 2026-12-06.** Story S4.3.1
> (#39). Only components that exist in this repository and were run are
> shown; section 5 lists what is deliberately not implemented. All AWS
> resources and the local Superset were removed on 2026-12-06 after the UAT;
> the scripts in `infra/` and `superset/` rebuild this state.

## 1. Overview

A daily batch pipeline on AWS (region `eu-central-1`) turns synthetic query
logs into KPI views in Athena. A local Apache Superset reads these views and
shows three dashboards with row-level security.

```mermaid
flowchart LR
  subgraph local["Author's machine"]
    gen["generate_sample_logs.py<br/>synthetic logs, 90 days"]
    val["validate_sample_logs.py<br/>data checks, reference KPIs"]
    ss["Superset 6.1.0 (Docker)<br/>RLS, 3 dashboards"]
  end
  subgraph aws["AWS eu-central-1"]
    raw[("S3 raw/<br/>JSON Lines")]
    ref[("S3 reference/<br/>model_pricing.csv")]
    glue["Glue job<br/>JSON to Parquet"]
    proc[("S3 processed/<br/>Parquet, dt partitions")]
    cat["Glue Data Catalog<br/>rag_bot_obs"]
    ath["Athena workgroup<br/>KPI views"]
  end
  gen --> val
  gen -->|03_upload.sh| raw
  gen -->|03_upload.sh| ref
  raw --> glue --> proc
  proc --> cat
  ref --> cat
  cat --> ath
  ath -->|"IAM user, read-only"| ss
  val -. "compare_kpis.py: views = validator" .- ath
```

## 2. Components

| Component | Implementation | Key settings | Files |
|---|---|---|---|
| Data generator | Python, fixed seed 42 | 90 days (2026-08-01 to 2026-10-29), 27,548 queries, three incident scenarios | `ingestion/generate_sample_logs.py` |
| Local validator | Python | Data checks and the reference KPI values; exit code 1 on failure | `ingestion/validate_sample_logs.py` |
| Storage | One S3 bucket | Public access blocked, ACLs disabled, SSE-S3, project tag | `infra/02_s3_bucket.sh`, `infra/03_upload.sh` |
| Transformation | Glue job (Spark, Python) | Glue 6.0, 2 × G.1X workers, 10-minute timeout, no retries, no bookmarks; explicit schema; overwrites the target, so a re-run creates no duplicates | `glue/rag_query_log_json_to_parquet.py`, `infra/05_glue_job.sh`, `infra/06_run_glue_job.sh` |
| Catalog and tables | Glue Data Catalog, Athena DDL | Database `rag_bot_obs`; `rag_query_log` (Parquet, partition projection on `dt`), `model_pricing` (CSV) | `sql/01_*.sql`, `sql/02_*.sql`, `infra/07_athena.sh` |
| KPI layer | Athena views | One view per KPI (KPI-01 to KPI-07), combined in `v_kpi_all`; failures in `v_failures_by_type`; periods day, ISO week, month in Europe/Zurich | `sql/views/`, `infra/08_athena_views.sh` |
| Query engine | Athena workgroup `rag-bot-observability` | Enforced settings, results encrypted in `athena-results/`, scan limit 100 MB per query | `infra/athena/workgroup.template.json` |
| Dashboards | Apache Superset 6.1.0, local Docker, PyAthena | `127.0.0.1:8088` only; SQLite metadata; result cache 1 hour; roles and RLS filters on `user_group`; 3 dashboards, 13 charts, built as code | `superset/` |
| Superset identity | IAM user `superset-rag-bot-observability` | Least-privilege inline policy: queries only in the project workgroup, read `processed/` and `reference/`, write `athena-results/`; access key only in a local AWS profile | `infra/14_superset_iam.sh`, `infra/iam/superset-athena-policy.template.json` |
| Cost controls | AWS Budgets, Cost Explorer | Tag-filtered budget of 50 USD per month; tag coverage check; read-only cost report | `infra/01_budget.sh`, `infra/09_tag_coverage.sh`, `infra/10_cost_report.sh` |

## 3. S3 layout

| Prefix | Content | Written by | Read by |
|---|---|---|---|
| `raw/rag_query_log/dt=YYYY-MM-DD/` | JSON Lines, one file per day | `infra/03_upload.sh` | Glue job |
| `reference/model_pricing/` | Fictional model prices (CSV) | `infra/03_upload.sh` | Athena (KPI-06) |
| `scripts/` | Glue job script | `infra/03_upload.sh` | Glue job |
| `processed/rag_query_log/dt=YYYY-MM-DD/` | Parquet/Snappy, one file per day | Glue job | Athena |
| `athena-results/` | Query results | Athena | Athena, Superset |

`dt` is the local date in Europe/Zurich (`docs/01-requirements.md`,
assumption A-3).

## 4. Key decisions

| Decision | Reason | Reference |
|---|---|---|
| Parquet/Snappy, Hive-partitioned by `dt` | Columnar format and partition pruning keep Athena scans small | `glue/`, `sql/01_*.sql` |
| Table defined with Athena DDL and partition projection, no Glue crawler | The schema is known; a crawler costs DPU time, and projection needs no `MSCK REPAIR TABLE` | `research/notes/aws-pricing-2026-11.md` (rejected approaches), `sql/01_*.sql` |
| KPIs calculated only in Athena views; dashboards do not recalculate | One formula per KPI and one reference query (NFR-04); checked against the local validator | `docs/02-kpi-catalog.md`, `ingestion/compare_kpis.py` |
| Explicit schema in the Glue job | Types follow the data model; the job fails on unparsable required fields instead of loading wrong data | `glue/rag_query_log_json_to_parquet.py` |
| Infrastructure as plain AWS CLI scripts, no Terraform or CDK | Transparent and reproducible without an additional tool: every command is printed before it runs, `DRY_RUN=1` only prints | `infra/`, `infra/lib.sh` |
| Apache Superset instead of QuickSight | QuickSight charged its infrastructure fee although a free trial was expected; Superset meets row-level security (NFR-02) without a license | `research/architecture/bi-tool-after-quicksight.md` |
| Live queries with a 1-hour result cache instead of a scheduled import | Meets NFR-01 without a refresh job | `quicksight/specs/05-refresh.md` |
| Dedicated IAM user for Superset | Least privilege; the admin profile is never passed to the container | `superset/README.md` |

## 5. Not implemented

- **Orchestration and scheduling:** the Glue job is started by
  `infra/06_run_glue_job.sh`; there is no scheduler. The data is static.
- **Real-time processing and alerting** (out of scope,
  `docs/01-requirements.md`, section 6).
- **CI/CD:** no pipeline; checks run locally (`compare_kpis.py`,
  `tools/check_secrets.py` as pre-commit hook).
- **Infrastructure-as-code tool** (Terraform, CDK): see section 4.
- **Hosted dashboards:** Superset runs only on the author's machine, without
  TLS, backups or single sign-on (`docs/06-governance.md`, section 6).
- **QuickSight:** dashboards were specified and datasets built, then
  QuickSight was unsubscribed on 2026-12-05; definitions are kept in
  `quicksight/export/`.

## 6. Related documents

- Data model: `docs/01-requirements.md`, section 5.1
- KPI definitions: `docs/02-kpi-catalog.md`
- Acceptance test: `docs/05-uat.md`
- Governance, access and retention: `docs/06-governance.md`
- Cost: `research/notes/aws-pricing-2026-11.md`
- Removal of all resources: `infra/13_teardown.sh`
