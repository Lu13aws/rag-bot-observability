# Governance notes

> **Status: Describes the implemented state on 2026-12-06.** Story S4.2.1
> (#36). Requirements: NFR-02 (access control), NFR-05 (data protection).

## 1. Purpose and scope

Make transparent which data this project holds, who owns it, who can access
it and when it is deleted. Scope: all data and access paths of this
repository, the AWS resources tagged `Project=rag-bot-observability` and
the local Superset.

## 2. Data classification

Classes used in this project:

| Class | Meaning | Where it may be stored |
|---|---|---|
| Public | May be published | Public repository, AWS, Superset |
| Secret | Credentials and passwords | Only on the author's machine, git-ignored files |

There is **no personal data** in this project. All log data is synthetic
(`ingestion/generate_sample_logs.py`, fixed seed). A log row contains no user
ID, no name, no question or answer text, only technical fields and the team
(`user_group`), see `docs/01-requirements.md`, section 5.1. Models and
prices are fictional.

| Data | Location | Class | Notes |
|---|---|---|---|
| Synthetic query logs (JSON Lines) | `sample-data/raw/` (one example day committed, the rest regenerated locally); S3 `raw/` | Public | 90 days, 27,548 queries |
| Parquet table `rag_query_log` | S3 `processed/` | Public | Written by the Glue job |
| Model pricing | `sample-data/`; S3 `reference/` | Public | Fictional prices |
| KPI views | Athena database `rag_bot_obs` | Public | Precomputed; no new data |
| Athena query results | S3 `athena-results/` | Public | Result files of the views above |
| RLS rules | `quicksight/rls/*.csv` | Public | Group names only |
| QuickSight export | `quicksight/export/` | Public | Account ID masked; no user names |
| Superset metadata | Docker volume `superset_home` (local) | Secret | Contains password hashes and the connection URI with the bucket name |
| AWS keys, Superset secret key, passwords | `~/.aws/credentials`, `superset/.env`, `superset/.env.aws`, `infra/config.env` | Secret | Git-ignored; never printed by the scripts |

Account ID, bucket name and e-mail addresses are not secrets in the strict
sense, but they are kept out of the public repository (masked as
`<account-id>`, `<bucket>`, `<email>`). The credential check
(`tools/check_secrets.py`, pre-commit hook) blocks a commit that contains
them.

## 3. Ownership

| Object | Owner | Responsibility |
|---|---|---|
| Data, pipeline, Athena views, Superset | Author (data owner and technical owner) | Correctness, access, deletion |
| KPI-01 Response time, KPI-02 Error rate | Operations | Target values and interpretation |
| KPI-03 No-source share, KPI-04 Positive feedback, KPI-05 Feedback rate | AI Engineering | Target values and interpretation |
| KPI-06 Cost per query, KPI-07 Query volume | Management | Target values and interpretation |

KPI owners as in `docs/02-kpi-catalog.md`. The stakeholders are fictional
roles of the demo scenario (`docs/01-requirements.md`, section 2).

**Change rule:** a KPI is defined only in the KPI catalog. A change of
formula or target is made in the catalog first, then in the Athena view
(`sql/views/`) and the local validator, and is accepted only if
`python ingestion/compare_kpis.py` reports "Mismatches: none". The
dashboards never recalculate a KPI (NFR-04).

## 4. Access model

### AWS

| Identity | Used for | Permissions |
|---|---|---|
| Author's AWS profile | Running the `infra/` scripts | Administrative; not stored in the repository |
| IAM role `GlueETLRole-rag-bot-observability` | Glue job | `AWSGlueServiceRole`; read `raw/` and `scripts/`, write `processed/` |
| IAM user `superset-rag-bot-observability` | Superset queries | Queries only in the project workgroup; read the Glue catalog of `rag_bot_obs`, `processed/` and `reference/`; write `athena-results/`; no console access |

- S3 bucket: all public access blocked, ACLs disabled, encrypted (SSE-S3).
- Athena workgroup `rag-bot-observability`: enforced settings, results
  encrypted, scan limit 100 MB per query.
- All cost-relevant resources carry the project tag
  (`infra/09_tag_coverage.sh`).

### Superset (dashboards)

- Reachable only from the author's machine (`127.0.0.1:8088`).
- Readers (`Gamma` + `kpi_viewer`) can view the dashboards of the two KPI
  datasets; they have no SQL Lab and cannot see other data.
- Row-level security on `user_group` (NFR-02): Team A sees only `team_a`,
  Team B only `team_b`, management all rows including `all`. Users without
  a team role see no data. Details and test results:
  `quicksight/specs/04-access-and-rls.md`, `superset/README.md`.
- Test users exist only in the local Superset and use `@example.com`
  addresses.

### Repository

- Public. Only synthetic data and masked identifiers.
- Credential check before every commit (pre-commit hook,
  `bash tools/install_hooks.sh` once per clone).

## 5. Retention and deletion

The project runs for a few weeks. All data is kept until the project ends
and is then deleted completely. There are no automatic retention rules
(for example S3 lifecycle rules): with synthetic data of a few MB and a
short project duration they would add configuration without benefit.

| Data | Retention | Deletion |
|---|---|---|
| S3 `raw/`, `processed/`, `reference/`, `scripts/`, `athena-results/` | Until teardown | `bash infra/13_teardown.sh --execute` (objects, then bucket) |
| Glue database, tables, views, Glue job | Until teardown | `infra/13_teardown.sh` |
| Athena workgroup incl. query history | Until teardown (Athena keeps query history for 45 days) | `infra/13_teardown.sh` (recursive delete) |
| IAM role (Glue), IAM user (Superset) incl. access key | Until teardown | `infra/13_teardown.sh` |
| Local AWS profile `rag-bot-obs-superset` | Until teardown | Delete the profile in `~/.aws/credentials` |
| Superset (container, metadata, users, dashboards) | Until teardown | `docker compose -f superset/docker-compose.yml down -v` |
| AWS budget `rag-bot-observability-monthly` | Until the last invoice of the project is final | `infra/13_teardown.sh` (asks; keeping it is recommended) |
| QuickSight account, datasets, users | Deleted on 2026-12-05 (unsubscribe) | Done; definitions kept in `quicksight/export/` |
| Glue job logs in CloudWatch | Not managed by this project | Shared log groups `/aws-glue/*` (also used by other workloads); not deleted by the teardown |
| Repository content | Permanent (public portfolio) | Synthetic data only; nothing to delete |

The teardown deletes only after typing the name of each resource and
lists tagged resources it does not know without deleting them.

**Executed on 2026-12-06:** S3 bucket, Glue job and database, Athena
workgroup, IAM role and IAM user deleted; a dry run afterwards found none of
them and no tagged resource. The local Superset (container, volume, image)
and the local AWS profile were removed the same day. The budget is kept
until the last invoice is final. Athena query history is deleted with
the workgroup.

## 6. Open points

- The QuickSight service role and policies in IAM date from an earlier
  subscription (May 2026) and are not part of this project; they are not
  deleted by the teardown.
- The Superset setup is a local demo (SQLite metadata, no TLS, no backups).
  A shared or production use would need a managed database, HTTPS, single
  sign-on and a user lifecycle process.
- If real data were used, `event_ts` combined with `user_group` could
  allow conclusions about small teams; a data protection assessment would
  be required first. Not relevant for the synthetic data.
