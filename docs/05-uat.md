# User acceptance test (UAT)

> **Status: Executed on 2026-12-06: 9 passed, 1 passed with deviation, 1
> deviation accepted (UAT-05).** Story S4.1.1 (#34). The tests
> were planned for the QuickSight free trial. QuickSight was unsubscribed on
> 2026-12-05 because of unexpected charges; the dashboards were then built in
> a local Apache Superset (`superset/README.md`). The test cases still use
> the sheet names of the specifications (sheet = Superset dashboard).

## Scope

All functional and non-functional requirements of
`docs/01-requirements.md` (FR-01 to FR-06, NFR-01 to NFR-05), tested on the
Superset dashboards and the Athena reference views.

## Rules

- Expected values come from the local validator
  (`ingestion/validate_sample_logs.py`) and the specifications in
  `quicksight/specs/`. Default selection: team, model and version = `all`.
- Tolerances: `docs/01-requirements.md`, section 3.1 (latency ±50 ms;
  ratios and cost ±1 % relative; error rate alternatively ±0.2 percentage
  points; query volume and counts exact).
- A test passes only if every expected value is met. A deviation is recorded
  with its cause; values are never adjusted to make a test pass.

## Entry criteria

- `python ingestion/compare_kpis.py` -> "Mismatches: none"
- `bash infra/09_tag_coverage.sh` -> 0 untagged cost-relevant resources
- Sheets built per `quicksight/specs/01` to `05`; specs updated to what was
  built
- Readers set up per `quicksight/specs/04-access-and-rls.md`

## Test cases

| ID | Requirement | Steps | Expected | Result | Evidence |
|---|---|---|---|---|---|
| UAT-01 | FR-01 All KPIs for a selected period | Management sheet, grain week, period 2026-W43 | KPI-01 6,288 ms · KPI-02 0.89 % · KPI-03 6.25 % · KPI-04 87.58 % · KPI-05 7.13 % · KPI-06 0.007983 USD · KPI-07 2,146. KPI-03 to KPI-05 evaluated, none breached; KPI-01, KPI-02, KPI-06 not evaluated at week grain | **Pass** | Screenshot (author, 2026-12-06): all seven values as expected; KPI-06 shown as 0.0080 USD (display rounding of 0.007983, within ±1 %); status as expected |
| UAT-02 | FR-02 Time grain switch | Management sheet: (a) day 2026-09-16, (b) week 2026-W38, (c) month 2026-09 | (a) KPI-01 6,145 ms, KPI-02 5.61 % (breach), KPI-07 374 · (b) KPI-03 5.62 %, KPI-04 87.90 %, KPI-05 7.60 %, KPI-07 2,066 · (c) KPI-06 0.008079 USD (evaluated), KPI-07 9,302 | **Pass** | Screenshot (author, 2026-12-06) for (a), (b), (c): all values as expected; KPI-06 in (c) 0.0081 USD "ok" (0.008079 rounded) |
| UAT-03 | FR-03 Filters model and version | AI engineering sheet, model = model-small, week 2026-W42; Operations sheet, version = 1.1.0, day 2026-09-15 | W42 model-small: KPI-03 25.20 % (breach), KPI-04 70.83 % (breach) · 2026-09-15 version 1.1.0: KPI-02 5.00 % (breach) | **Pass** | Screenshot (author, 2026-12-06) of both selections; exact values via Chart data API with the dashboard filters (`superset/test_rls.py` helpers): 25.20 %, 70.83 %, 5.00 % |
| UAT-04 | FR-04 Trends | Operations sheet O1, O2; AI engineering sheet A1 to A3 | 90 daily points in O1 and O2; 14 weekly points in A1 to A3 (W31 and W44 marked as not evaluated) | **Pass with deviation** | Chart data API with the dashboard filters (`superset/test_rls.py` helpers): 90 / 90 daily and 14 / 14 / 14 weekly points. Deviation: W31 and W44 are not marked in the lines (same cause and decision as UAT-05); the status is in M1 |
| UAT-05 | FR-05 Highlight target breaches | Operations sheet O1, O2 | KPI-02 2026-09-16 red; KPI-02 2026-09-08 not red (0.98 %); KPI-01 2026-08-01 grey "not evaluated" (5,906 ms, fewer than 100 successful queries); KPI-01 2026-09-29 red (12,556 ms) | **Deviation accepted** | Superset line charts cannot colour single points. Breaches are highlighted in M1 (red BREACH cell), O5 (table of breaching days), M2 (heatmap) and by the target lines in O1 and O2; "not evaluated" is shown in M1. Accepted by the author on 2026-12-06; FR-05 is met through these visuals |
| UAT-06 | FR-06 Failure breakdown | Operations sheet O3: (a) team all, day 2026-09-16; (b) team = team_a, same day | (a) llm_api 19, timeout 2, sum 21 = KPI-02 numerator · (b) llm_api 12, sum 12 = KPI-02 numerator in O2 (both datasets show the same selection) | **Pass** | Chart data API with the dashboard filters (`superset/test_rls.py` helpers): (a) llm_api 19 + llm_timeout 2 = 21, KPI-02 numerator 21 · (b) llm_api 12, numerator 12; screenshot team_a (2026-12-05) |
| UAT-07 | NFR-01 Data freshness | `superset/superset_config.py` (result cache); row counts in SQL Lab | Cache timeout 1 hour; `v_kpi_all` 13,734 rows (incl. 54 KPI-04 day rows without a value: no rated queries in that selection) and `v_failures_by_type` 2,176 rows; "How to read" text with the data period on every dashboard | **Pass** | `CACHE_DEFAULT_TIMEOUT: 3600`; row counts through Superset 13,734 / 2,176 (`docs/images/superset-sql-lab-row-counts.png`); "How to read" with the data period on every dashboard |
| UAT-08 | NFR-02 Row-level security | Tests T0 to T7 in `quicksight/specs/04-access-and-rls.md` | All tests pass; **T4 (reader without group sees no data) is mandatory**. Team A: September volume 5,620; Team B: 3,682; Management: 9,302 | **Pass** | `python superset/test_rls.py`: 20 of 20 checks passed (T1 to T5, incl. T4); T0, T6, T7 covered as described in spec 04 |
| UAT-09 | NFR-03 Cost | Project budget, Cost Explorer filtered on `Project`, `infra/09_tag_coverage.sh` | Budget alerts in state OK; tag-filtered month-to-date cost ≤ 50 USD; QuickSight charges stopped after the cancellation on 2026-12-05; tag coverage exit code 0 | **Pass** | `infra/09_tag_coverage.sh`: 0 untagged; budget 0.12 of 50 USD; tag-filtered month-to-date 0.12 USD; QuickSight 0.00 USD on 2026-12-06 (17.19 USD before, see the research note) |
| UAT-10 | NFR-04 Traceability | Review all visual titles; run `ingestion/compare_kpis.py` | Every visual names its KPI IDs; compare_kpis: "Mismatches: none" | **Pass** | All 13 chart titles contain KPI IDs; `compare_kpis.py`: "Mismatches: none" |
| UAT-11 | NFR-05 Data protection | Search the repository for credentials, account IDs and e-mail addresses; check `quicksight/rls/*.csv`, `quicksight/export/` and `superset/` | No findings; RLS files contain group names only | **Pass** | `python tools/check_secrets.py quicksight/export`: no findings (88 files); RLS files contain group names only |

## Exit criteria

- All test cases pass, or a deviation is documented with its cause and an
  accepted decision.
- Superset needs no cancellation; after the UAT the project resources are
  removed with `infra/13_teardown.sh` and the local Superset with
  `docker compose down -v` (`superset/README.md`). Done on 2026-12-06.

## Protocol

| Date | Tester | Test cases | Result | Notes |
|---|---|---|---|---|
| 2026-12-06 | Author (business owner); automated checks run by the AI assistant | UAT-01 to UAT-11 | 9 pass, UAT-04 pass with deviation, UAT-05 deviation accepted | Entry criteria met: compare_kpis "Mismatches: none", tag coverage 0. Values compared within the tolerances of section 3.1. Dashboard values read from screenshots; exact values for UAT-03, 04 and 06 through the chart data API, which applies the same filters and row-level security as the dashboards. Deviation decision UAT-05 (also covers UAT-04): accepted by the author. |
