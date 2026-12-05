"""S3.2.1 to S3.2.3: build the three dashboards in Superset (specs 01 to 03).

Runs inside the Superset container (app context); started by
superset/build_dashboards.sh. Idempotent: the charts and dashboards defined
here are deleted and recreated on every run.

- No KPI is recalculated (NFR-04): every chart reads precomputed rows of
  v_kpi_all or the additive counts of v_failures_by_type with MAX/SUM over
  exactly one row per point.
- Calculated columns on v_kpi_all (display only): kpi_name, value_display,
  target_display, status, breached.
- Native filters are single-select and required. The team and model filters
  default to their first value: "all" for management (sorted before
  team_a/model-*), the own team for team leads (row-level security hides
  the other values). This replaces the team-defaults dataset of spec 04.
- Native filters apply to every chart in their scope whose dataset has the
  filtered column, so team, model and version filter both datasets.
"""
import json
import uuid

from superset.app import create_app

app = create_app()

KPI_NAMES = {
    "KPI-01": "Response time p95", "KPI-02": "Error rate", "KPI-03": "No-source share",
    "KPI-04": "Positive feedback", "KPI-05": "Feedback rate", "KPI-06": "Cost per query",
    "KPI-07": "Query volume",
}


def fmt_sql(expr: str) -> str:
    """SQL that formats a KPI value per KPI unit."""
    return (f"CASE kpi_id "
            f"WHEN 'KPI-01' THEN format('%,.0f ms', {expr}) "
            f"WHEN 'KPI-06' THEN format('%.4f USD', {expr}) "
            f"WHEN 'KPI-07' THEN format('%,.0f', {expr}) "
            f"ELSE format('%.2f %%', {expr} * 100) END")


CALCULATED = {
    "kpi_name": "CASE kpi_id " + " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in KPI_NAMES.items())
                + " END",
    "value_display": fmt_sql("kpi_value"),
    "target_display": f"CASE WHEN target_value IS NULL THEN 'none' "
                      f"ELSE target_operator || ' ' || {fmt_sql('target_value')} END",
    "status": "CASE WHEN target_value IS NULL THEN 'context' "
              "WHEN NOT is_evaluated THEN 'not evaluated' "
              "WHEN target_breached THEN 'BREACH' ELSE 'ok' END",
    "breached": "CASE WHEN target_breached THEN 1 ELSE 0 END",
}

TEXT_HOW_TO_READ = """### How to read
- **Single selection:** team, model and version show one precomputed row
  per KPI; values are never added up (NFR-04).
- **Target grain:** a KPI is evaluated against its target only at its
  target grain: KPI-01 and KPI-02 per day, KPI-03 to KPI-05 per week,
  KPI-06 per month. At other grains it shows "not evaluated".
- **Not evaluated** also means fewer queries than the minimum sample (KPI-01: 100
  successful queries per day, KPI-02: 200 queries per day, KPI-04: 30 rated
  queries per week) or an incomplete edge period (2026-W31, 2026-W44,
  August and October partly).
- **Team leads** see only their own team (row-level security); the team
  filter starts with the own team.
- **Model note:** KPI-01 has one target for all models. model-large is
  slower by design (median daily p95 about 7.3 s), so single days above
  8 s are expected for this model and not an incident.
- Data: synthetic, 2026-08-01 to 2026-10-29. Definitions:
  `docs/02-kpi-catalog.md`.
"""

TEXT_AI = """### How to read
- **Not evaluated:** KPI-04 needs at least 30 rated queries; 2026-W31 and
  2026-W44 are incomplete edge weeks.
- **Comparing versions:** versions were live in different weeks. 1.1.1
  shows a higher no-source share only because the knowledge gap in
  2026-W42 happened while 1.1.1 was live. Compare versions only in weeks
  without incidents.
- **Comparing models:** the synthetic data simulates different latency
  but the same answer quality per model; KPI-03 to KPI-05 are therefore
  almost equal. This is a property of the simulation.
- **A5:** missing sources and lower satisfaction are linked in the
  synthetic data by design; the chart shows that both move together, it
  does not prove a cause.
"""


def adhoc_eq(col, val):
    op, comp = ("IN", val) if isinstance(val, list) else ("==", val)
    return {"expressionType": "SIMPLE", "subject": col, "operator": op, "comparator": comp,
            "clause": "WHERE", "isExtra": False, "filterOptionName": f"f_{uuid.uuid4().hex[:12]}"}


def adhoc_sql(sql):
    return {"expressionType": "SQL", "sqlExpression": sql, "clause": "WHERE", "isExtra": False,
            "filterOptionName": f"f_{uuid.uuid4().hex[:12]}"}


def metric(sql, label):
    return {"expressionType": "SQL", "sqlExpression": sql, "label": label,
            "optionName": f"m_{uuid.uuid4().hex[:12]}", "hasCustomLabel": True}


def target_line(value, label="Target"):
    return {"name": label, "annotationType": "FORMULA", "sourceType": "", "value": str(value),
            "show": True, "showLabel": True, "hideLine": False, "style": "dashed", "color": None,
            "opacity": "", "width": 1, "showMarkers": False, "overrides": {}, "titleColumn": "",
            "descriptionColumns": [], "timeColumn": "", "intervalEndColumn": ""}


def line(ds, kpi, grain, y_format, target, label):
    return {"viz_type": "echarts_timeseries_line", "datasource": f"{ds}__table",
            "x_axis": "period_start", "time_grain_sqla": "P1D", "time_range": "No filter",
            "metrics": [metric("MAX(kpi_value)", label)], "groupby": [],
            "adhoc_filters": [adhoc_eq("kpi_id", kpi), adhoc_eq("grain", grain)],
            "annotation_layers": [target_line(target)] if target is not None else [],
            "y_axis_format": y_format, "markerEnabled": True, "markerSize": 4,
            "rich_tooltip": True, "show_legend": False, "row_limit": 10000}


def table_raw(ds, columns, filters, order_by, formatting=None):
    return {"viz_type": "table", "datasource": f"{ds}__table", "query_mode": "raw",
            "all_columns": columns, "adhoc_filters": filters,
            "order_by_cols": [json.dumps([c, True]) for c in order_by],
            "row_limit": 1000, "server_pagination": False, "include_search": False,
            "show_cell_bars": False,
            "conditional_formatting": formatting or [], "time_range": "No filter"}


RED_IF_BREACHED = [{"column": "breached", "operator": "=", "targetValue": 1, "colorScheme": "#E04355"}]


def native_filter(fid, name, ds, column, default=None, first=False, excluded=(),
                  parents=(), prefilter=None, description=""):
    value = [default] if default is not None else None
    extra = {"filters": [{"col": column, "op": "IN", "val": value}]} if value else {}
    return {
        "id": fid, "name": name, "filterType": "filter_select", "type": "NATIVE_FILTER",
        # Superset 6.1 applies "Select first filter value by default" only
        # with this top-level flag in addition to controlValues.
        "requiredFirst": {"defaultToFirstItem": first},
        "targets": [{"datasetId": ds, "column": {"name": column}}],
        "controlValues": {"enableEmptyFilter": True, "defaultToFirstItem": first,
                          "multiSelect": False, "searchAllOptions": False,
                          "inverseSelection": False, "sortAscending": True},
        # For "first value by default" the value must be absent, not null:
        # null counts as an explicitly empty selection (query gets 1 = 0).
        "defaultDataMask": ({"filterState": {}, "extraFormData": {}} if first
                            else {"filterState": {"value": value}, "extraFormData": extra}),
        "cascadeParentIds": list(parents),
        "scope": {"rootPath": ["ROOT_ID"], "excluded": list(excluded)},
        "adhoc_filters": prefilter or [], "time_range": "No filter",
        "description": description,
    }


with app.app_context():
    from superset import db, security_manager as sm
    from superset.connectors.sqla.models import SqlaTable, TableColumn
    from superset.models.dashboard import Dashboard
    from superset.models.slice import Slice

    admin = sm.find_user(username="admin")
    kpi = db.session.query(SqlaTable).filter_by(table_name="v_kpi_all").one()
    fail = db.session.query(SqlaTable).filter_by(table_name="v_failures_by_type").one()
    K, F = kpi.id, fail.id

    # Calculated columns and column types
    existing = {c.column_name: c for c in kpi.columns}
    for name, expr in CALCULATED.items():
        col = existing.get(name) or TableColumn(column_name=name, table=kpi)
        col.expression = expr
        col.type = "INTEGER" if name == "breached" else "VARCHAR"
        db.session.add(col)
    for table in (kpi, fail):
        for col in table.columns:
            if col.column_name in ("kpi_id", "grain", "target_grain") and col.type == "UNKNOWN":
                col.type = "VARCHAR"
    db.session.flush()

    # Charts per dashboard: key -> (title, params)
    kpi_ids_06 = [f"KPI-0{i}" for i in range(1, 7)]
    DASHBOARDS = {
        "management-overview": {
            "title": "Management overview",
            "charts": {
                "M1": ("M1 Target status of the selected period (KPI-01 to KPI-07)", table_raw(
                    K, ["kpi_id", "kpi_name", "value_display", "target_display", "sample_size",
                        "min_sample", "status", "breached"],
                    [], ["kpi_id"], RED_IF_BREACHED)),
                "M2": ("M2 Target breaches over time (KPI-01 to KPI-06)", {
                    "viz_type": "heatmap_v2", "datasource": f"{K}__table",
                    "x_axis": "period_label", "groupby": "kpi_id",
                    # Calculated columns are not resolved inside SQL metrics.
                    "metric": metric(f"MAX({CALCULATED['breached']})", "breached"),
                    "adhoc_filters": [adhoc_eq("kpi_id", kpi_ids_06), adhoc_sql("is_evaluated")],
                    "linear_color_scheme": "schemeReds", "left_margin": 70, "sort_x_axis": "alpha_asc",
                    "sort_y_axis": "alpha_desc", "normalize_across": "heatmap",
                    "show_legend": False, "show_values": False, "row_limit": 10000,
                    "time_range": "No filter"}),
                "M3": ("M3 Query volume and cost per query per month, October incomplete (KPI-07, KPI-06)", {
                    "viz_type": "mixed_timeseries", "datasource": f"{K}__table",
                    "x_axis": "period_start", "time_grain_sqla": "P1D", "time_range": "No filter",
                    "metrics": [metric("MAX(kpi_value)", "Query volume (KPI-07)")], "groupby": [],
                    "adhoc_filters": [adhoc_eq("kpi_id", "KPI-07"), adhoc_eq("grain", "month")],
                    "metrics_b": [metric("MAX(kpi_value)", "Cost per query USD (KPI-06)")],
                    "groupby_b": [],
                    "adhoc_filters_b": [adhoc_eq("kpi_id", "KPI-06"), adhoc_eq("grain", "month")],
                    "seriesType": "bar", "seriesTypeB": "line", "yAxisIndex": 0, "yAxisIndexB": 1,
                    "color_scheme": "supersetColors", "opacity": 0.6, "markerSizeB": 8,
                    "y_axis_format": ",d", "y_axis_format_secondary": ".4f",
                    "markerEnabled": True, "markerEnabledB": True, "show_legend": True,
                    "rich_tooltip": True, "row_limit": 10000, "row_limit_b": 10000}),
            },
            "text": TEXT_HOW_TO_READ,
            "layout": [[("M1", 12, 55)], [("M2", 12, 60)], [("M3", 7, 55), ("TEXT", 5, 55)]],
        },
        "operations": {
            "title": "Operations",
            "charts": {
                "O1": ("O1 Response time p95 per day, target 8,000 ms (KPI-01)",
                       line(K, "KPI-01", "day", ",d", 8000, "p95 latency ms")),
                "O2": ("O2 Error rate per day, target 2 % (KPI-02)",
                       line(K, "KPI-02", "day", ".2%", 0.02, "Error rate")),
                "O3": ("O3 Failed queries per day by error type (KPI-02)", {
                    "viz_type": "echarts_timeseries_bar", "datasource": f"{F}__table",
                    "x_axis": "period_start", "time_grain_sqla": "P1D", "time_range": "No filter",
                    "metrics": [metric("SUM(failed_queries)", "Failed queries")],
                    "groupby": ["error_type"], "adhoc_filters": [adhoc_eq("grain", "day")],
                    "stack": "Stack", "show_legend": True, "rich_tooltip": True,
                    "y_axis_format": ",d", "row_limit": 10000}),
                "O4": ("O4 Query volume per day (KPI-07)", {
                    **line(K, "KPI-07", "day", ",d", None, "Queries"),
                    "viz_type": "echarts_timeseries_bar"}),
                "O5": ("O5 Days breaching targets (KPI-01, KPI-02)", table_raw(
                    K, ["period_label", "kpi_id", "kpi_name", "value_display", "target_display",
                        "sample_size"],
                    [adhoc_eq("kpi_id", ["KPI-01", "KPI-02"]), adhoc_eq("grain", "day"),
                     adhoc_sql("is_evaluated AND target_breached")],
                    ["period_label", "kpi_id"])),
            },
            "text": TEXT_HOW_TO_READ,
            "layout": [[("O1", 6, 50), ("O2", 6, 50)], [("O3", 6, 50), ("O4", 6, 50)],
                       [("O5", 7, 50), ("TEXT", 5, 50)]],
        },
        "ai-engineering": {
            "title": "AI engineering",
            "charts": {
                "A1": ("A1 No-source share per week, target below 10 % (KPI-03)",
                       line(K, "KPI-03", "week", ".2%", 0.10, "No-source share")),
                "A2": ("A2 Positive feedback per week, target at least 75 % (KPI-04)",
                       line(K, "KPI-04", "week", ".2%", 0.75, "Positive feedback")),
                "A3": ("A3 Feedback rate per week, target at least 5 % (KPI-05)",
                       line(K, "KPI-05", "week", ".2%", 0.05, "Feedback rate")),
                "A4": ("A4 Model comparison for the selected week (KPI-03, KPI-04, KPI-05)", table_raw(
                    K, ["kpi_id", "kpi_name", "model_id", "value_display", "target_display",
                        "sample_size", "status", "breached"],
                    [adhoc_eq("kpi_id", ["KPI-03", "KPI-04", "KPI-05"]), adhoc_eq("grain", "week"),
                     adhoc_eq("model_id", ["model-small", "model-large"])],
                    ["kpi_id", "model_id"], RED_IF_BREACHED)),
                "A5": ("A5 Drop in positive feedback coincides with more answers without sources (KPI-03, KPI-04)", {
                    **line(K, ["KPI-03", "KPI-04"], "week", ".2%", None, "Value"),
                    "groupby": ["kpi_id"], "show_legend": True}),
            },
            "text": TEXT_AI,
            "layout": [[("A1", 4, 50), ("A2", 4, 50), ("A3", 4, 50)],
                       [("A5", 7, 55), ("TEXT", 5, 55)], [("A4", 12, 45)]],
        },
    }

    # Delete previous versions
    titles = [t for d in DASHBOARDS.values() for t, _ in d["charts"].values()]
    for dash in db.session.query(Dashboard).filter(Dashboard.slug.in_(list(DASHBOARDS))).all():
        db.session.delete(dash)
    for chart in db.session.query(Slice).filter(Slice.slice_name.in_(titles)).all():
        db.session.delete(chart)
    db.session.flush()

    for slug, spec in DASHBOARDS.items():
        charts = {}
        for key, (title, params) in spec["charts"].items():
            ds_id = int(params["datasource"].split("__")[0])
            chart = Slice(slice_name=title, viz_type=params["viz_type"], datasource_type="table",
                          datasource_id=ds_id, params=json.dumps(params), owners=[admin])
            db.session.add(chart)
            charts[key] = chart
        db.session.flush()
        cid = {k: c.id for k, c in charts.items()}

        # Native filters
        filters = [
            native_filter("NATIVE_FILTER-team", "Team", K, "user_group", first=True,
                          description="Team leads see only their own team (row-level security)."),
            native_filter("NATIVE_FILTER-model", "Model", K, "model_id", first=True),
            native_filter("NATIVE_FILTER-version", "Version", K, "app_version", default="all"),
        ]
        if slug == "management-overview":
            filters = [
                native_filter("NATIVE_FILTER-grain", "Time grain", K, "grain", default="week",
                              excluded=[cid["M3"]]),
                native_filter("NATIVE_FILTER-period", "Period", K, "period_label", default="2026-W43",
                              excluded=[cid["M2"], cid["M3"]], parents=["NATIVE_FILTER-grain"]),
            ] + filters
        if slug == "ai-engineering":
            filters[1]["scope"]["excluded"] = [cid["A4"]]
            filters.append(native_filter(
                "NATIVE_FILTER-week", "Week (A4)", K, "period_label", default="2026-W42",
                excluded=[cid[k] for k in ("A1", "A2", "A3", "A5")],
                prefilter=[adhoc_eq("grain", "week")]))

        # Layout
        pos = {"DASHBOARD_VERSION_KEY": "v2",
               "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
               "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
               "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER", "meta": {"text": spec["title"]}}}
        for r, row in enumerate(spec["layout"]):
            rid = f"ROW-{r}"
            pos["GRID_ID"]["children"].append(rid)
            pos[rid] = {"type": "ROW", "id": rid, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                        "meta": {"background": "BACKGROUND_TRANSPARENT"}}
            for key, width, height in row:
                parents = ["ROOT_ID", "GRID_ID", rid]
                if key == "TEXT":
                    eid = f"MARKDOWN-{r}"
                    pos[eid] = {"type": "MARKDOWN", "id": eid, "children": [], "parents": parents,
                                "meta": {"width": width, "height": height, "code": spec["text"]}}
                else:
                    eid = f"CHART-{key}"
                    pos[eid] = {"type": "CHART", "id": eid, "children": [], "parents": parents,
                                "meta": {"width": width, "height": height, "chartId": cid[key],
                                         "sliceName": charts[key].slice_name,
                                         "uuid": str(charts[key].uuid)}}
                pos[rid]["children"].append(eid)

        metadata = {"native_filter_configuration": filters, "chart_configuration": {},
                    "cross_filters_enabled": False, "refresh_frequency": 0,
                    "timed_refresh_immune_slices": [], "expanded_slices": {},
                    "color_scheme": "", "label_colors": {}, "shared_label_colors": [],
                    "default_filters": "{}", "positions": pos}
        dash = Dashboard(dashboard_title=spec["title"], slug=slug, published=True,
                         position_json=json.dumps(pos), json_metadata=json.dumps(metadata),
                         owners=[admin], slices=list(charts.values()))
        db.session.add(dash)
        db.session.flush()
        print(f"dashboard {slug:<20} id={dash.id} charts={len(charts)} filters={len(filters)}")

    db.session.commit()
