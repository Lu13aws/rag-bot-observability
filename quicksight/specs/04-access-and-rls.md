# Access control: row-level security and team defaults

> **Status: Implemented in Superset (2026-12-05), tests T1 to T5 passed.**
> Story S3.3.1 (#30). The access model was first built in QuickSight
> (2026-12-03, exported to `quicksight/export/`, not tested before the
> cancellation on 2026-12-05). The sections below "Implementation in
> Superset" describe the original QuickSight design.

## Implementation in Superset

| QuickSight design | Superset implementation (`superset/setup_rls.py`) |
|---|---|
| Groups `team-a`, `team-b`, `management` | Marker roles `team_a`, `team_b`, `management` |
| Reader role | `Gamma` + `kpi_viewer` (datasource access to the two datasets only, no SQL Lab) |
| Rules dataset `rls-rules` | Regular filters `user_group = 'team_a'` (role `team_a`) and `user_group = 'team_b'` (role `team_b`); no filter for `management` |
| Users without a rule see no data | Base filter `1 = 0` for everyone except `team_a`, `team_b`, `management` |
| Author in `management` | `admin` in `management` |
| Dynamic default `pTeam` from `team-defaults` | Team filter "first value by default": own team for team leads, `all` for management |
| Three readers (e-mail aliases) | Local test users `reader_team_a`, `reader_team_b`, `reader_management`, `reader_no_team` (`@example.com`, no real addresses) |

Difference to QuickSight: Superset combines all RLS filters of a user with
**AND**. A user in `team_a` and `team_b` would see no data (QuickSight would
show both teams). The rule "every user has exactly one team role" still
applies; `setup_rls.py` assigns at most one.

Test results (2026-12-05, `superset/test_rls.py`, 20 checks, all passed):

| Test | User | Result |
|---|---|---|
| T1 | `reader_team_a` | Only `team_a` visible; September volume 5,620; KPI-02 2026-09-16 5.38 %; 12 failures |
| T2 | `reader_team_b` | Only `team_b`; 3,682; 5.96 %; 9 failures |
| T3 | `reader_management` | `team_a`, `team_b`, `all`; 9,302; KPI-02 `all` 5.61 % |
| **T4** | `reader_no_team` | **No rows in both datasets** |
| T5 | team users | No `team_b` or `all` rows for Team A (and vice versa) in both datasets |
| T0 | – | Replaced by the "first value by default" team filter; checked in the browser as `reader_team_a` (filter starts with `team_a`) |
| T6, T7 | – | T6 covered by T1 to T3 (values equal the validator); T7 by the setup script (at most one team role per user) |

## Purpose

Each team lead sees only the data of their own team; management sees all
data (need-to-know principle).

- Stakeholders: Team A / Team B leads, Management
  (`docs/01-requirements.md`, section 2)
- Requirement: NFR-02

## Groups and users

| QuickSight group | Members | Role |
|---|---|---|
| `team-a` | 1 reader | Team A lead |
| `team-b` | 1 reader | Team B lead |
| `management` | 1 reader and the author | Management |

- **Every reader belongs to exactly one group.** QuickSight combines the
  rules of all groups a user belongs to; a reader in `team-a` and
  `management` would see all data.
- The author must be in `management`; otherwise the author sees no data once
  row-level security is active.
- Reader accounts use e-mail aliases of the author. **E-mail addresses are
  not stored in this repository.**
- Roles (AWS Quick names): readers have the role **Reader**, not Reader Pro
  (Pro roles trigger the infrastructure fee after the trial). The author
  had Admin Pro (Enterprise) at the start and the standard Admin role from
  2026-12-04.
- Export note: in the Quick API, the row-level security of a dataset is
  returned under `SemanticModelConfiguration` ->
  `RowLevelPermissionConfiguration`, not in the top-level field
  `RowLevelPermissionDataSet` (see `quicksight/export/`).

## Row-level security rules

File: [`quicksight/rls/rls-rules.csv`](../rls/rls-rules.csv), uploaded to
QuickSight as rules dataset `rls-rules` ("Create rules dataset", file upload).

| GroupName | user_group | Sees |
|---|---|---|
| `team-a` | `team_a` | rows of Team A only |
| `team-b` | `team_b` | rows of Team B only |
| `management` | *(empty = all values)* | all rows, incl. `all` |

- Applied to **both** datasets: `v_kpi_all` and `v_failures_by_type` (both
  have the column `user_group`).
- Users that are not covered by a rule see no data.
- **Why team readers must not see `all` rows:** the overall values would
  reveal the other team. Example (query volume, September 2026): Team A
  5,620, all 9,302, so Team B = 9,302 - 5,620 = 3,682.

## Default team per user

Problem: the team filter defaults to `all`. After row-level security,
Team A and Team B readers have no `all` rows, so their sheets would open
empty.

Solution: **dynamic default value** for the team parameter `pTeam`.

- File: [`quicksight/rls/team-defaults.csv`](../rls/team-defaults.csv),
  uploaded as dataset `team-defaults` (normal dataset, no RLS).
- Mapping: `team-a` -> `team_a`, `team-b` -> `team_b`, `management` -> `all`;
  static fallback `all`.
- The team control takes its values from the dataset field `user_group`, so
  after row-level security a team reader can only select their own team.
- **To be confirmed first in the trial (test T0).** If dynamic defaults are
  not available, the fallback is a text box on every sheet: "Team leads:
  select your team in the Team filter."

Rejected: separate sheets per team (duplicated visuals to maintain); a text
box only (sheets still open empty).

## Setup steps (QuickSight console, during the trial)

1. Create the groups `team-a`, `team-b`, `management`.
2. Invite three readers (e-mail aliases) and add each to exactly one group;
   add the author to `management`.
3. Upload `rls-rules.csv` as rules dataset `rls-rules` (Data -> Create dataset
   -> Create rules dataset).
4. On `v_kpi_all` and on `v_failures_by_type`: Access -> Row-level security
   -> "User-based rules" -> select `rls-rules` -> Apply Rules Dataset -> ON.
   "Tag-based rules" stay off (only for embedded dashboards).
5. Upload `team-defaults.csv` as dataset `team-defaults` (normal dataset).
6. Parameter `pTeam`: dynamic default from `team-defaults`, fallback `all`;
   the team control lists the values of the field `user_group`.

## Tests (NFR-02)

Expected values from the local validator. T4 is the most important test:
access must be denied by default.

| Test | Signed in as | Expected |
|---|---|---|
| T0 | Author | Dynamic default for `pTeam` can be configured. If not: fallback text box. |
| T1 | Team A reader | Team control shows only `team_a`, default `team_a`. Query volume September 5,620. 2026-09-16: KPI-02 5.38 %, red; failure sum in O3 is 12. |
| T2 | Team B reader | Only `team_b`. Query volume September 3,682. 2026-09-16: KPI-02 5.96 %, grey "not evaluated" (fewer than 200 queries); failure sum in O3 is 9. |
| T3 | Management reader | `team_a`, `team_b` and `all` selectable, default `all`. Query volume September 9,302. 2026-09-16: KPI-02 5.61 %, red. |
| **T4** | **Reader without a group** (temporarily removed from their group) | **No data on any sheet and in both datasets.** |
| T5 | Team A reader | No row with `team_b` or `all` is selectable or visible, also not in tables or tooltips. |
| T6 | All readers | Values of T1 to T3 equal `v_kpi_all` with the same filter (Athena values are verified by `ingestion/compare_kpis.py`). |
| T7 | Author | Each reader is a member of exactly one group (group membership list). |

## Cost

Readers are free during the trial (up to 25 users). No cost after the
cancellation.
