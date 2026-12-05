"""S3.3.1: roles, test users and row-level security in Superset (spec 04).

Runs inside the Superset container (app context); started by
superset/setup_rls.sh. Idempotent: re-running updates roles, users and
filters to the state below.

Access model (NFR-02):
- Marker roles team_a, team_b, management (no permissions of their own).
- kpi_viewer: datasource access to the two KPI datasets only.
- Test users (password from READER_PASSWORD, git-ignored superset/.env):
  reader_team_a, reader_team_b, reader_management, and reader_no_team
  (no team role, for test T4). Each has Gamma + kpi_viewer + at most one
  team role. The admin is added to management (sees all data).
- RLS filters on v_kpi_all and v_failures_by_type:
  Regular "team_a only": user_group = 'team_a' for role team_a
  Regular "team_b only": user_group = 'team_b' for role team_b
  Base "deny without team": 1 = 0 for everyone except team_a, team_b,
  management -> users without a team role see no data (T4).
  Superset combines all filters that apply to a user with AND: a user in
  two team roles sees no data. Every user has exactly one team role.
"""
import os

from superset.app import create_app

app = create_app()

with app.app_context():
    from superset import db, security_manager as sm
    from superset.connectors.sqla.models import RowLevelSecurityFilter, SqlaTable
    from superset.utils.core import RowLevelSecurityFilterType

    SCHEMA = "rag_bot_obs"
    DATASETS = ["v_kpi_all", "v_failures_by_type"]
    TEAM_ROLES = ["team_a", "team_b", "management"]
    USERS = {
        "reader_team_a": "team_a",
        "reader_team_b": "team_b",
        "reader_management": "management",
        "reader_no_team": None,
    }

    tables = [db.session.query(SqlaTable).filter_by(table_name=name, schema=SCHEMA).one()
              for name in DATASETS]

    def get_role(name):
        return sm.find_role(name) or sm.add_role(name)

    # Roles
    viewer = get_role("kpi_viewer")
    for table in tables:
        pvm = sm.add_permission_view_menu("datasource_access", table.perm)
        sm.add_permission_role(viewer, pvm)
    teams = {name: get_role(name) for name in TEAM_ROLES}
    gamma = sm.find_role("Gamma")

    # Users
    password = os.environ["READER_PASSWORD"]
    for username, team in USERS.items():
        roles = [gamma, viewer] + ([teams[team]] if team else [])
        user = sm.find_user(username=username)
        if user:
            user.roles = roles
        else:
            user = sm.add_user(username, "Test", username, f"{username}@example.com",
                               roles, password=password)
            if not user:
                raise SystemExit(f"Could not create user {username}")
    admin = sm.find_user(username="admin")
    if teams["management"] not in admin.roles:
        admin.roles.append(teams["management"])

    # Row-level security filters
    def upsert_filter(name, filter_type, clause, roles, description):
        rls = db.session.query(RowLevelSecurityFilter).filter_by(name=name).one_or_none()
        if rls is None:
            rls = RowLevelSecurityFilter(name=name)
            db.session.add(rls)
        rls.filter_type = filter_type
        rls.clause = clause
        rls.roles = roles
        rls.tables = tables
        rls.group_key = None
        rls.description = description

    upsert_filter("team_a only", RowLevelSecurityFilterType.REGULAR,
                  "user_group = 'team_a'", [teams["team_a"]],
                  "Spec 04: Team A sees only its own rows, not the 'all' rows.")
    upsert_filter("team_b only", RowLevelSecurityFilterType.REGULAR,
                  "user_group = 'team_b'", [teams["team_b"]],
                  "Spec 04: Team B sees only its own rows, not the 'all' rows.")
    upsert_filter("deny without team", RowLevelSecurityFilterType.BASE,
                  "1 = 0", list(teams.values()),
                  "Spec 04, T4: everyone except the listed team roles sees no data.")
    db.session.commit()

    # Summary
    for username in list(USERS) + ["admin"]:
        user = sm.find_user(username=username)
        print(f"user {username:<18} roles: {', '.join(sorted(r.name for r in user.roles))}")
    for rls in db.session.query(RowLevelSecurityFilter).order_by(RowLevelSecurityFilter.name):
        print(f"rls  {rls.name:<18} {rls.filter_type:<8} {rls.clause:<24} "
              f"roles: {', '.join(r.name for r in rls.roles)} | "
              f"tables: {', '.join(t.table_name for t in rls.tables)}")
