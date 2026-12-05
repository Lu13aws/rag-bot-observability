# Data freshness

> **Status: Implemented in Superset (2026-12-05).** Originally specified as a
> SPICE refresh in QuickSight (story S3.3.2, #31). QuickSight was cancelled
> on 2026-12-05; the SPICE refresh was set up there (daily 07:00 / 07:05
> Europe/Zurich, see `quicksight/export/`) but never ran a scheduled
> refresh. This document describes the Superset implementation.

## Purpose

Dashboard users work with current numbers: all queries up to the end of the
previous day are available by 08:00 Europe/Zurich (NFR-01).

- Requirement: NFR-01
- Demo data is static (2026-08-01 to 2026-10-29); the values do not change.

## Implementation (Superset)

| Item | Setting | Reason |
|---|---|---|
| Data access | Live queries against the Athena views; no import | Superset has no in-memory import like SPICE |
| Result cache | One hour (`DATA_CACHE_CONFIG` in `superset/superset_config.py`) | Repeated views do not re-query Athena; data is never older than one hour |
| Freshness | Determined by the pipeline: new data is visible at most one hour after it reaches the Athena tables | No refresh schedule to maintain or monitor |

NFR-01 is therefore met as long as the daily pipeline run (logs -> S3 -> Glue
-> Athena) finishes before 07:00 Europe/Zurich. With static demo data there
is no daily pipeline run; this is documented, not simulated.

## Text on every dashboard

The "How to read" text states: "Data: synthetic, 2026-08-01 to
2026-10-29."

## Cost

Every chart load runs a small Athena query (at least 10 MB billed, about
0.00005 USD). With the one-hour cache, even heavy demo use stays far below
1 USD (NFR-03). The queries run in the tagged workgroup, so the cost is part
of the project budget.

## Acceptance (S3.3.2)

| Criterion | Check | Result |
|---|---|---|
| Data current by 08:00 Europe/Zurich (NFR-01) | Dashboards query Athena directly; cache timeout below 24 hours | Met: cache 1 hour |
| Spec updated to the actual setup | This document | Met |
| Note "demo data is static" | "How to read" text on every dashboard, and this document | Met |
