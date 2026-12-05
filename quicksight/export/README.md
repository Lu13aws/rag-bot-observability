# QuickSight export (2026-12-05)

Read-only export of what was built in AWS Quick (QuickSight) between
2026-12-03 and 2026-12-05, created with `infra/12_quicksight_export.sh`
right before the subscription was cancelled. It is the evidence of the
built state; the QuickSight resources themselves no longer exist.

| File | Content |
|---|---|
| `datasets/<id>.json` | `describe-data-set`: columns, Athena source, SPICE import mode, row-level security |
| `datasets/<id>.refresh-schedules.json` | `list-refresh-schedules` |
| `groups.txt` | Group names only (no members, no user names) |

Datasets:

| Dataset | Use | Row-level security | Refresh |
|---|---|---|---|
| `v_kpi_all` | KPI values (19 columns) | `rls-rules`, enabled, grant access | Daily 07:00 Europe/Zurich, full |
| `v_failures_by_type` | Failures by type (11 columns) | `rls-rules`, enabled, grant access | Daily 07:05 Europe/Zurich, full |
| `rls-rules` | Rules dataset (`UseAs: RLS_RULES`), from `quicksight/rls/rls-rules.csv` | – | – |
| `team-defaults` | Default team per user, from `quicksight/rls/team-defaults.csv` | none | – |

No dashboards or analyses existed at the time of the export.

Notes:

- The account ID is replaced by `<account-id>`; e-mail addresses and the
  bucket name would be replaced too (none occurred). The export passed
  `python tools/check_secrets.py quicksight/export`.
- Row-level security is returned under `SemanticModelConfiguration` ->
  `RowLevelPermissionConfiguration`, not in the top-level field
  `RowLevelPermissionDataSet`.
- Why the subscription was cancelled: `research/notes/aws-pricing-2026-11.md`,
  section "Actual billing".
