"""Write tableau/nyc_sanitation_311.twb: the Tableau workbook described in
docs/TABLEAU_BUILD.md, generated as XML rather than clicked together.

The file connects to data/tableau/ by relative path, defines the calculated
fields, and builds the six worksheets and the dashboard. What it deliberately
does not contain is listed in docs/TABLEAU_BUILD.md under "What the .twb does
not carry", because those parts of the format could not be written with
confidence without Tableau on the machine to test against.

    python src/build_twb.py && python src/validate_twb.py
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tableau" / "nyc_sanitation_311.twb"
VERSION = "18.1"

CUBE = "federated.cube"
BACKLOG = "federated.backlog"

# name -> (tableau datatype, remote-type code, role)
CUBE_COLS = [
    ("created_month", "date", "133", "dimension"),
    ("complaint_type", "string", "130", "dimension"),
    ("descriptor", "string", "130", "dimension"),
    ("borough", "string", "130", "dimension"),
    ("community_board", "string", "130", "dimension"),
    ("channel", "string", "130", "dimension"),
    ("requests", "integer", "20", "measure"),
    ("closed", "integer", "20", "measure"),
    ("still_open", "integer", "20", "measure"),
    ("sla_met", "integer", "20", "measure"),
    ("met_72h", "integer", "20", "measure"),
    ("breached", "integer", "20", "measure"),
    ("repeats", "integer", "20", "measure"),
    ("target_hours", "real", "5", "measure"),
    ("median_hours", "real", "5", "measure"),
    ("p90_hours", "real", "5", "measure"),
    ("total_hours", "real", "5", "measure"),
]
BACKLOG_COLS = [
    ("date", "date", "133", "dimension"),
    ("open_requests", "integer", "20", "measure"),
    ("created_that_day", "integer", "20", "measure"),
    ("closed_that_day", "integer", "20", "measure"),
]

# calc name -> (caption, formula, number format, base columns it reads)
CALCS = {
    "Calculation_SlaAttainment": (
        "SLA attainment", "SUM([sla_met]) / SUM([requests])", "p0.0%",
        ["sla_met", "requests"]),
    "Calculation_Within3Days": (
        "Within 3 days", "SUM([met_72h]) / SUM([requests])", "p0.0%",
        ["met_72h", "requests"]),
    "Calculation_BreachRate": (
        "Breach rate", "SUM([breached]) / SUM([requests])", "p0.0%",
        ["breached", "requests"]),
    "Calculation_RepeatRate": (
        "Repeat rate", "SUM([repeats]) / SUM([closed])", "p0.0%",
        ["repeats", "closed"]),
    "Calculation_StillOpenRate": (
        "Still open rate", "SUM([still_open]) / SUM([requests])", "p0.0%",
        ["still_open", "requests"]),
    "Calculation_AvgHoursToClose": (
        "Avg hours to close", "SUM([total_hours]) / SUM([closed])", "n#,##0.0",
        ["total_hours", "closed"]),
    "Calculation_TargetVsActual": (
        "Target vs actual",
        "AVG([target_hours]) - (SUM([total_hours]) / SUM([closed]))", "n#,##0.0",
        ["target_hours", "total_hours", "closed"]),
    "Calculation_CumPctBreaches": (
        "Cumulative % of breaches",
        "RUNNING_SUM(SUM([breached])) / TOTAL(SUM([breached]))", "p0.0%",
        ["breached"]),
}


def sub(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace("_", "-"): str(v)
                                       for k, v in attrs.items()})


def datasource(parent, ds_name, caption, conn_name, filename, cols):
    ds = sub(parent, "datasource", caption=caption, inline="true",
             name=ds_name, version=VERSION)
    conn = sub(ds, "connection", **{"class": "federated"})
    named = sub(conn, "named-connections")
    nc = sub(named, "named-connection", caption=filename, name=conn_name)
    ET.SubElement(nc, "connection", {
        "class": "textscan", "directory": "../data/tableau",
        "filename": filename, "password": "", "server": ""})
    rel = sub(conn, "relation", connection=conn_name, name=filename,
              table=f"[{filename.replace('.csv', '')}#csv]", type="table")
    colset = sub(rel, "columns", header="yes", separator=",")
    colset.set("character-set", "UTF-8")
    colset.set("locale", "en_US")
    for i, (name, dtype, _code, _role) in enumerate(cols):
        sub(colset, "column", datatype=dtype, name=name, ordinal=i)
    recs = sub(conn, "metadata-records")
    for i, (name, dtype, code, _role) in enumerate(cols):
        r = sub(recs, "metadata-record", **{"class": "column"})
        for tag, text in [("remote-name", name), ("remote-type", code),
                          ("local-name", f"[{name}]"),
                          ("parent-name", f"[{filename}]"),
                          ("remote-alias", name), ("ordinal", str(i)),
                          ("local-type", dtype),
                          ("aggregation", "Year" if dtype == "date" else "Sum"),
                          ("contains-null", "true")]:
            ET.SubElement(r, tag).text = text
    for name, dtype, _code, role in cols:
        sub(ds, "column", datatype=dtype, name=f"[{name}]", role=role,
            type="ordinal" if dtype == "date" else
                 ("nominal" if dtype == "string" else "quantitative"))
    if ds_name == CUBE:
        for cname, (caption_, formula, fmt, _base) in CALCS.items():
            c = sub(ds, "column", caption=caption_, datatype="real",
                    name=f"[{cname}]", role="measure", type="quantitative")
            c.set("default-format", fmt)
            sub(c, "calculation", **{"class": "tableau", "formula": formula})
    sub(ds, "layout", dim_ordering="alphabetic", dim_percentage="0.5",
        measure_ordering="alphabetic", measure_percentage="0.4",
        show_structure="true")
    return ds


def pill(ds, kind, field):
    """Shelf reference for a pill, matching the column-instance names below."""
    if kind == "dim":
        return f"[{ds}].[none:{field}:nk]"
    if kind == "month":
        return f"[{ds}].[mn:{field}:qk]"
    if kind == "day":
        return f"[{ds}].[tdy:{field}:qk]"
    if kind == "sum":
        return f"[{ds}].[sum:{field}:qk]"
    if kind == "calc":
        return f"[{ds}].[usr:{field}:qk]"
    raise ValueError(kind)


def dependencies(view, ds_name, cols, dims, months, days, sums, calcs):
    dep = sub(view, "datasource-dependencies", datasource=ds_name)
    types = {n: (d, r) for n, d, _c, r in cols}
    emitted = set()

    def base_column(name):
        if name in emitted:
            return
        emitted.add(name)
        dtype, role = types[name]
        sub(dep, "column", datatype=dtype, name=f"[{name}]", role=role,
            type="ordinal" if dtype == "date" else
                 ("nominal" if dtype == "string" else "quantitative"))

    for f in dims:
        base_column(f)
        sub(dep, "column-instance", column=f"[{f}]", derivation="None",
            name=f"[none:{f}:nk]", pivot="key", type="nominal")
    for f in months:
        base_column(f)
        sub(dep, "column-instance", column=f"[{f}]", derivation="Month",
            name=f"[mn:{f}:qk]", pivot="key", type="quantitative")
    for f in days:
        base_column(f)
        sub(dep, "column-instance", column=f"[{f}]", derivation="Day-Trunc",
            name=f"[tdy:{f}:qk]", pivot="key", type="quantitative")
    for f in sums:
        base_column(f)
        sub(dep, "column-instance", column=f"[{f}]", derivation="Sum",
            name=f"[sum:{f}:qk]", pivot="key", type="quantitative")
    for cname in calcs:
        caption_, formula, fmt, base = CALCS[cname]
        for b in base:
            base_column(b)
        c = sub(dep, "column", caption=caption_, datatype="real",
                name=f"[{cname}]", role="measure", type="quantitative")
        c.set("default-format", fmt)
        sub(c, "calculation", **{"class": "tableau", "formula": formula})
        sub(dep, "column-instance", column=f"[{cname}]", derivation="User",
            name=f"[usr:{cname}:qk]", pivot="key", type="quantitative")
    return dep


def worksheet(parent, name, ds_name, cols, rows_expr, cols_expr, marks,
              dims=(), months=(), days=(), sums=(), calcs=(), sort=None,
              text=None):
    ws = sub(parent, "worksheet", name=name)
    tbl = sub(ws, "table")
    view = sub(tbl, "view")
    dss = sub(view, "datasources")
    sub(dss, "datasource", caption=name, name=ds_name)
    dependencies(view, ds_name, cols, dims, months, days, sums, calcs)
    if sort:
        column, using, direction = sort
        sub(view, "sort", **{"class": "computed", "column": column,
                             "direction": direction, "using": using})
    sub(view, "aggregation", value="true")
    sub(ws, "style")
    panes = sub(ws, "panes")
    for mark in marks:
        pane = sub(panes, "pane")
        pv = sub(pane, "view")
        sub(pv, "breakdown", value="auto")
        sub(pane, "mark", **{"class": mark})
        if text:
            enc = sub(pane, "encodings")
            sub(enc, "text", column=text)
    ET.SubElement(ws, "rows").text = rows_expr
    ET.SubElement(ws, "cols").text = cols_expr
    return ws


def build():
    wb = ET.Element("workbook", {
        "source-build": "2021.1.0", "source-platform": "mac",
        "version": VERSION,
        "xmlns:user": "http://www.tableausoftware.com/xml/user"})
    prefs = sub(wb, "preferences")
    sub(prefs, "preference", name="ui.encoding.shelf.height", value="24")
    sub(prefs, "preference", name="ui.shelf.height", value="26")

    dss = sub(wb, "datasources")
    datasource(dss, CUBE, "requests monthly cube", "textscan.cube",
               "requests_monthly_cube.csv", CUBE_COLS)
    datasource(dss, BACKLOG, "backlog daily", "textscan.backlog",
               "backlog_daily.csv", BACKLOG_COLS)

    wss = sub(wb, "worksheets")

    worksheet(
        wss, "SLA trend", CUBE, CUBE_COLS,
        rows_expr=f"({pill(CUBE, 'calc', 'Calculation_SlaAttainment')} + "
                  f"{pill(CUBE, 'calc', 'Calculation_Within3Days')})",
        cols_expr=pill(CUBE, "month", "created_month"),
        marks=["Line", "Line"], months=["created_month"],
        calcs=["Calculation_SlaAttainment", "Calculation_Within3Days"])

    worksheet(
        wss, "Backlog", BACKLOG, BACKLOG_COLS,
        rows_expr=pill(BACKLOG, "sum", "open_requests"),
        cols_expr=pill(BACKLOG, "day", "date"),
        marks=["Area"], days=["date"], sums=["open_requests"])

    worksheet(
        wss, "Attainment by complaint type", CUBE, CUBE_COLS,
        rows_expr=pill(CUBE, "dim", "complaint_type"),
        cols_expr=pill(CUBE, "calc", "Calculation_SlaAttainment"),
        marks=["Bar"], dims=["complaint_type"], sums=["requests"],
        calcs=["Calculation_SlaAttainment"],
        sort=(pill(CUBE, "dim", "complaint_type"),
              pill(CUBE, "sum", "requests"), "DESC"))

    worksheet(
        wss, "Repeat rate by complaint type", CUBE, CUBE_COLS,
        rows_expr=pill(CUBE, "dim", "complaint_type"),
        cols_expr=pill(CUBE, "calc", "Calculation_RepeatRate"),
        marks=["Bar"], dims=["complaint_type"], sums=["requests"],
        calcs=["Calculation_RepeatRate"],
        sort=(pill(CUBE, "dim", "complaint_type"),
              pill(CUBE, "sum", "requests"), "DESC"))

    worksheet(
        wss, "Breach Pareto", CUBE, CUBE_COLS,
        rows_expr=f"({pill(CUBE, 'sum', 'breached')} + "
                  f"{pill(CUBE, 'calc', 'Calculation_CumPctBreaches')})",
        cols_expr=f"({pill(CUBE, 'dim', 'complaint_type')} + "
                  f"{pill(CUBE, 'dim', 'borough')})",
        marks=["Bar", "Line"], dims=["complaint_type", "borough"],
        sums=["breached"], calcs=["Calculation_CumPctBreaches"],
        sort=(pill(CUBE, "dim", "complaint_type"),
              pill(CUBE, "sum", "breached"), "DESC"))

    worksheet(
        wss, "Drilldown", CUBE, CUBE_COLS,
        rows_expr=f"({pill(CUBE, 'dim', 'complaint_type')} + "
                  f"{pill(CUBE, 'dim', 'descriptor')} + "
                  f"{pill(CUBE, 'dim', 'borough')})",
        cols_expr=f"({pill(CUBE, 'sum', 'requests')} + "
                  f"{pill(CUBE, 'calc', 'Calculation_SlaAttainment')} + "
                  f"{pill(CUBE, 'calc', 'Calculation_RepeatRate')} + "
                  f"{pill(CUBE, 'calc', 'Calculation_AvgHoursToClose')})",
        marks=["Text", "Text", "Text", "Text"],
        dims=["complaint_type", "descriptor", "borough"], sums=["requests"],
        calcs=["Calculation_SlaAttainment", "Calculation_RepeatRate",
               "Calculation_AvgHoursToClose"])

    dbs = sub(wb, "dashboards")
    db = sub(dbs, "dashboard", name="NYC Sanitation 311 service desk")
    sub(db, "style")
    sub(db, "size", maxheight="1400", maxwidth="1200", minheight="1400",
        minwidth="1200")
    zones = sub(db, "zones")
    root = sub(zones, "zone", h="100000", id="1", w="100000", x="0", y="0")
    root.set("type-v2", "layout-basic")
    title = sub(root, "zone", h="7000", id="2", w="100000", x="0", y="0")
    title.set("type-v2", "title")
    grid = [("SLA trend", 0, 7000), ("Backlog", 50000, 7000),
            ("Attainment by complaint type", 0, 38000),
            ("Repeat rate by complaint type", 50000, 38000),
            ("Breach Pareto", 0, 69000), ("Drilldown", 50000, 69000)]
    for i, (sheet, x, y) in enumerate(grid, start=3):
        sub(root, "zone", h="31000", id=str(i), name=sheet, w="50000",
            x=str(x), y=str(y))

    wins = sub(wb, "windows", source_height="30")
    for sheet in [g[0] for g in grid]:
        w = sub(wins, "window", **{"class": "worksheet", "name": sheet})
        sub(w, "cards")
    w = sub(wins, "window", **{"class": "dashboard", "maximized": "true",
                               "name": "NYC Sanitation 311 service desk"})
    sub(w, "viewpoints")
    sub(w, "active", id="-1")
    return wb


def main() -> int:
    wb = build()
    ET.indent(wb, space="  ")
    OUT.parent.mkdir(exist_ok=True)
    xml = ET.tostring(wb, encoding="unicode")
    OUT.write_text("<?xml version='1.0' encoding='utf-8' ?>\n\n" + xml + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}  {OUT.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
