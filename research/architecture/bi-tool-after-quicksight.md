# BI tool after QuickSight

- **Date:** 2026-12-05
- **Status:** Decided on 2026-12-05: Apache Superset (not built yet)
- **Context:** QuickSight was unsubscribed on 2026-12-05 because the free
  trial was not applied (`research/notes/aws-pricing-2026-11.md`, "Actual
  billing"). The datasets, row-level security and refresh were built and
  exported (`quicksight/export/`); no dashboard was built. The data layer
  (S3, Glue, Athena views) and the dashboard specifications
  (`quicksight/specs/01` to `05`) are not affected.

## Requirements for the replacement

| # | Requirement | Source |
|---|---|---|
| R1 | Reads the existing Athena views (`v_kpi_all`, `v_failures_by_type`) without changes to the pipeline | Architecture |
| R2 | Management, operations and AI engineering sheets with KPI tiles, time series, filters | Specs 01 to 03 |
| R3 | Row-level security per user group: `team_a`, `team_b`, management sees all; a user without a group sees no data | Spec 04, NFR-02 |
| R4 | Data current by 08:00 Europe/Zurich | Spec 05, NFR-01 |
| R5 | No license cost; AWS cost within NFR-03 (50 USD per month) | NFR-03 |
| R6 | Reproducible from the public repository, no secrets in the repository | Project rules |

## Options

| Criterion | Apache Superset | Metabase (open source) | Grafana (open source) |
|---|---|---|---|
| Athena connection (R1) | Yes, PyAthena driver [1] | Yes, official connector in all editions [3] | Yes, official plugin by Grafana Labs [5] |
| BI dashboards (R2) | Yes: datasets, charts, dashboards, native filters | Yes, very easy to use | Built for time series and operations monitoring; KPI tiles and tables possible, management views less natural |
| **Row-level security (R3)** | **Yes, in the open-source version:** RLS filters as SQL clauses per table and role; "Base" filters apply to everyone except listed roles [2] | **No:** row and column security only in the Pro and Enterprise plans [4] | No row-level security feature found in the documentation; dashboard variables are not an access control (assumption, not verified) |
| Freshness (R4) | Live queries against Athena, optional cache; no import like SPICE | Live queries, optional cache | Live queries, optional cache (default 60 min) [5] |
| Cost (R5) | 0 USD license; local Docker; Athena per query | 0 USD license; local Docker | 0 USD license; local Docker |
| Setup | Docker Compose with several containers (web, metadata DB, cache); for local use only, not production [6] | One container | One container |
| Fit with the specs | High: groups, RLS rules and datasets map almost 1:1 | Medium: everything except R3 | Low to medium: operations sheet fits, management sheet less so |

## Mapping of spec 04 to Superset (to be verified when building)

| QuickSight (built) | Superset |
|---|---|
| Groups `team-a`, `team-b`, `management` | Roles `team_a`, `team_b`, `management`, each combined with the built-in read role |
| Rules dataset `rls-rules` (`user_group` per group, empty = all) | Regular RLS filter `user_group = 'team_a'` for role `team_a`, `user_group = 'team_b'` for `team_b`; no filter for `management` |
| Test T4: user without a group sees no data | Base filter `1 = 0` for everyone except the three roles |
| `team-defaults` (default team per user) | Open: default filter value per role; possibly a fallback as in spec 04 |

Note: Superset combines all RLS filters that apply to a user with AND [2].
A user in two team roles would therefore see no data. This is the opposite
of QuickSight, which combines the rules of all groups (a user in `team-a`
and `management` sees all data). The spec rule "every user belongs to
exactly one group" still applies.

## Deviations from the specs (with Superset)

| Spec | Deviation |
|---|---|
| 05 Refresh | No SPICE and no refresh schedule. Every dashboard load queries Athena; freshness follows the data. NFR-01 is met by the data, not by a refresh history. Spec and UAT-07 must be rewritten. |
| 01 to 03 | Visual names and some controls differ (for example, parameters instead of QuickSight controls). To be adjusted when building. |
| Hosting | Local only (Docker on the author's machine). Evidence for the repository: dashboard export (YAML) and screenshots, not a public URL. |

## Cost estimate

- Superset: 0 USD (local Docker).
- Athena: each query costs at least 10 MB scanned, which is about 0.00005 USD
  (5 USD per TB, `research/notes/aws-pricing-2026-11.md`). Even 2,000
  dashboard queries cost about 0.10 USD. The existing workgroup scan limit
  (100 MB per query) stays active.

## Risks

- **Credentials:** Superset needs AWS access to Athena. Use a
  least-privilege IAM identity, read-only for the views and write only to
  `athena-results/`. Do not use access keys in the connection string, which
  is stored in Superset's metadata database. The Docker setup and its
  `.env` stay out of the repository.
- **Setup effort:** several containers and a learning curve for a new tool;
  plan about one day for setup and the first sheet.
- **Exported dashboards** contain database and connection details; run
  `tools/check_secrets.py` on them before committing.

## Decision

**Apache Superset** (decided by the author on 2026-12-05). It is the only one of the three that meets R3
(row-level security) without a license. That keeps spec 04 and the RLS
tests T1 to T7, which carry most of the requirements work in this project.
Metabase is the fallback if the Superset setup takes too long; R3 would
then be documented as a deviation.

## Rejected

- **QuickSight beyond the trial:** infrastructure fee of 250 USD per month,
  five times the budget.
- **Amazon Managed Grafana:** costs per user, and no RLS benefit over the
  open-source Grafana.
- **Streamlit (custom app):** shows programming rather than requirements to
  BI; RLS would have to be built by hand.

## Next steps

1. Local Superset with Docker Compose; connection to Athena with a
   least-privilege identity (script in `infra/`, without secrets).
2. Datasets on `v_kpi_all` and `v_failures_by_type`; roles and RLS filters
   per the mapping above; test T4 first.
3. Sheets per specs 01 to 03; update specs 04 and 05 to the actual build.
4. Export the dashboards, run the credential check, commit.

## Sources (retrieved 2026-12-05)

1. Superset, Amazon Athena connection: <https://superset.apache.org/user-docs/6.1.0/databases/supported/amazon-athena>
2. Superset, security and row-level security: <https://superset.apache.org/admin-docs/security/>
3. Metabase, Amazon Athena connector: <https://www.metabase.com/data-sources/amazon-athena>, <https://www.metabase.com/docs/latest/databases/connections/athena>
4. Metabase, row and column security (Pro and Enterprise only): <https://www.metabase.com/docs/latest/permissions/row-and-column-security>
5. Grafana, Amazon Athena data source: <https://grafana.com/docs/plugins/grafana-athena-datasource/latest/>
6. Superset, Docker Compose installation: <https://superset.apache.org/admin-docs/installation/docker-compose>
