"""S3.3.1: automated row-level security tests T1 to T5 (spec 04) in Superset.

Signs in to the running Superset as each test user through the REST API and
queries both datasets through the chart data API, which applies row-level
security exactly as dashboards do. Expected values come from the local
validator (spec 04, "Tests").

Cost: about 20 small Athena queries (minimum 10 MB each), about 0.001 USD;
Superset caches results for one hour.

Usage: python superset/test_rls.py   (Superset on http://localhost:8088)
Exit code 0: all checks passed. Exit code 1: at least one check failed.
"""
import json
import sys
import urllib.request
from pathlib import Path

BASE = "http://localhost:8088"
ENV = Path(__file__).with_name(".env")
KPI_ALL, FAILURES = "v_kpi_all", "v_failures_by_type"

# user -> expected visible user_group values, September query volume
# (KPI-07) per group, KPI-02 on 2026-09-16 per group, failures on 2026-09-16
EXPECTED = {
    "reader_team_a": {"groups": {"team_a"}, "volume": {"team_a": 5620},
                      "error_rate": {"team_a": 0.0538}, "failures": {"team_a": 12}},
    "reader_team_b": {"groups": {"team_b"}, "volume": {"team_b": 3682},
                      "error_rate": {"team_b": 0.0596}, "failures": {"team_b": 9}},
    "reader_management": {"groups": {"team_a", "team_b", "all"},
                          "volume": {"team_a": 5620, "team_b": 3682, "all": 9302},
                          "error_rate": {"all": 0.0561}, "failures": {"team_a": 12, "team_b": 9}},
    "reader_no_team": {"groups": set(), "volume": {}, "error_rate": {}, "failures": {}},
}


def env_value(key: str) -> str:
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    sys.exit(f"{key} missing in {ENV}")


def post(path: str, body: dict, token: str | None = None) -> dict:
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def get(path: str, token: str) -> dict:
    req = urllib.request.Request(BASE + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def login(user: str, password: str) -> str:
    return post("/api/v1/security/login",
                {"username": user, "password": password, "provider": "db", "refresh": False})["access_token"]


def query(token: str, dataset_id: int, columns: list, metric_sql: str, filters: list) -> list:
    body = {
        "datasource": {"id": dataset_id, "type": "table"},
        "queries": [{
            "columns": columns,
            "metrics": [{"expressionType": "SQL", "sqlExpression": metric_sql, "label": "m"}],
            "filters": [{"col": c, "op": "==", "val": v} for c, v in filters],
            "row_limit": 1000,
        }],
        "result_format": "json",
        "result_type": "full",
    }
    return post("/api/v1/chart/data", body, token)["result"][0]["data"]


def main() -> int:
    admin = login("admin", env_value("ADMIN_PASSWORD"))
    ids = {d["table_name"]: d["id"] for d in
           get("/api/v1/dataset/?q=(page_size:100)", admin)["result"]}
    reader_pw = env_value("READER_PASSWORD")
    failed = 0

    def check(test: str, user: str, what: str, actual, expected) -> None:
        nonlocal failed
        ok = actual == expected
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {test:<3} {user:<18} {what:<30} "
              f"actual={actual} expected={expected}")

    all_dims = [("model_id", "all"), ("app_version", "all")]
    for user, exp in EXPECTED.items():
        token = login(user, reader_pw)
        test = {"reader_team_a": "T1", "reader_team_b": "T2",
                "reader_management": "T3", "reader_no_team": "T4"}[user]

        groups = {r["user_group"] for r in query(token, ids[KPI_ALL], ["user_group"], "COUNT(*)", [])}
        check("T5" if test != "T4" else test, user, f"{KPI_ALL}: visible groups", groups, exp["groups"])
        groups = {r["user_group"] for r in query(token, ids[FAILURES], ["user_group"], "COUNT(*)", [])}
        check("T5" if test != "T4" else test, user, f"{FAILURES}: visible groups", groups, exp["groups"])

        rows = query(token, ids[KPI_ALL], ["user_group"], "SUM(kpi_value)",
                     [("kpi_id", "KPI-07"), ("grain", "month"), ("period_label", "2026-09")] + all_dims)
        check(test, user, "query volume 2026-09",
              {r["user_group"]: round(r["m"]) for r in rows if r["user_group"] in exp["volume"]},
              exp["volume"])

        rows = query(token, ids[KPI_ALL], ["user_group"], "SUM(kpi_value)",
                     [("kpi_id", "KPI-02"), ("grain", "day"), ("period_label", "2026-09-16")] + all_dims)
        check(test, user, "KPI-02 error rate 2026-09-16",
              {r["user_group"]: round(r["m"], 4) for r in rows if r["user_group"] in exp["error_rate"]},
              exp["error_rate"])

        rows = query(token, ids[FAILURES], ["user_group"], "SUM(failed_queries)",
                     [("grain", "day"), ("period_label", "2026-09-16")] + all_dims)
        check(test, user, "failed queries 2026-09-16",
              {r["user_group"]: round(r["m"]) for r in rows if r["user_group"] in exp["failures"]},
              exp["failures"])

    print(f"\n{'All checks passed.' if not failed else f'{failed} check(s) FAILED.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
