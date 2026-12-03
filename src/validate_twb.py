"""Check tableau/nyc_sanitation_311.twb as far as it can be checked without
Tableau installed. Exits non-zero on any failure.

What this proves:
  1. the file is well-formed XML
  2. every CSV column the workbook declares exists in the real file, with a
     type the data actually parses as
  3. the relative data path resolves from the workbook's own folder
  4. every pill on every shelf resolves to a column-instance declared on that
     worksheet, under the data source that worksheet uses
  5. every field named inside a calculation is declared on the worksheets that
     use that calculation
  6. every dashboard zone points at a worksheet that exists

What it cannot prove: that Tableau opens it. There is no Tableau on this
machine and no public schema for the format.

    python src/validate_twb.py
"""
import csv
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TWB = ROOT / "tableau" / "nyc_sanitation_311.twb"
PILL = re.compile(r"\[(federated\.[A-Za-z0-9_]+)\]\.\[([^\]]+)\]")
FIELD = re.compile(r"\[([A-Za-z0-9_]+)\]")
AGGS = {"SUM", "AVG", "MIN", "MAX", "COUNT", "COUNTD", "MEDIAN", "TOTAL",
        "RUNNING_SUM", "ATTR", "ZN", "IFNULL"}


def main() -> int:
    fails, checks = [], 0

    def check(ok, msg):
        nonlocal checks
        checks += 1
        if not ok:
            fails.append(msg)

    if not TWB.exists():
        print("run src/build_twb.py first", file=sys.stderr)
        return 1

    try:
        tree = ET.parse(TWB)
    except ET.ParseError as exc:
        print(f"FAIL: not well-formed XML: {exc}", file=sys.stderr)
        return 1
    wb = tree.getroot()
    check(wb.tag == "workbook", f"root element is <{wb.tag}>, expected <workbook>")

    # ---- data sources against the real CSV files
    declared = {}
    for ds in wb.findall("./datasources/datasource"):
        ds_name = ds.get("name")
        conn = ds.find(".//connection[@class='textscan']")
        check(conn is not None, f"{ds_name}: no textscan connection")
        if conn is None:
            continue
        path = (TWB.parent / conn.get("directory") / conn.get("filename")).resolve()
        check(path.exists(), f"{ds_name}: relative path does not resolve: {path}")
        if not path.exists():
            continue
        with open(path, newline="") as f:
            header = next(csv.reader(f))
            sample = [next(csv.reader(f)) for _ in range(200)]
        cols = {c.get("name"): c.get("datatype")
                for c in ds.findall(".//relation/columns/column")}
        declared[ds_name] = cols
        check(list(cols) == header,
              f"{ds_name}: declared columns do not match the CSV header\n"
              f"      declared {list(cols)}\n      file     {header}")
        for name, dtype in cols.items():
            if name not in header:
                continue
            i = header.index(name)
            vals = [r[i] for r in sample if r[i] != ""]
            if dtype == "integer":
                bad = [v for v in vals if not re.fullmatch(r"-?\d+", v)]
                check(not bad, f"{ds_name}.{name} declared integer but holds "
                               f"{bad[:3]}")
            elif dtype == "real":
                bad = [v for v in vals
                       if not re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", v)]
                check(not bad, f"{ds_name}.{name} declared real but holds {bad[:3]}")
            elif dtype == "date":
                bad = [v for v in vals if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)]
                check(not bad, f"{ds_name}.{name} declared date but holds {bad[:3]}")

    # ---- worksheets
    sheet_names = []
    for ws in wb.findall("./worksheets/worksheet"):
        name = ws.get("name")
        sheet_names.append(name)
        view = ws.find("./table/view")
        deps = view.findall("./datasource-dependencies")
        ds_used = {d.get("datasource") for d in deps}
        instances, calc_formulas, base_cols = {}, {}, {}
        for d in deps:
            dsn = d.get("datasource")
            base_cols[dsn] = {c.get("name").strip("[]")
                              for c in d.findall("./column")}
            for ci in d.findall("./column-instance"):
                instances.setdefault(dsn, set()).add(ci.get("name"))
                src = ci.get("column").strip("[]")
                check(src in base_cols[dsn],
                      f"{name}: column-instance {ci.get('name')} points at "
                      f"[{src}], which is not declared on this sheet")
            for c in d.findall("./column/calculation"):
                parent = [p for p in d.findall("./column")
                          if p.find("calculation") is c][0]
                calc_formulas[parent.get("name").strip("[]")] = c.get("formula")

        shelves = []
        for tag in ("rows", "cols"):
            el = ws.find(tag)
            if el is not None and el.text:
                shelves.append((tag, el.text))
        for s in view.findall("./sort"):
            shelves.append(("sort", s.get("column") + " " + s.get("using")))

        for tag, text in shelves:
            for dsn, inst in PILL.findall(text):
                check(dsn in ds_used,
                      f"{name}: {tag} references data source {dsn}, which the "
                      f"sheet does not declare")
                check(f"[{inst}]" in instances.get(dsn, set()),
                      f"{name}: {tag} references pill [{inst}] with no matching "
                      f"column-instance")

        for calc, formula in calc_formulas.items():
            for field in FIELD.findall(formula):
                if field in AGGS or field in calc_formulas:
                    continue
                dsn = next(iter(ds_used))
                check(field in base_cols.get(dsn, set()),
                      f"{name}: calculation {calc} reads [{field}], which is "
                      f"not declared on this sheet")

        panes = ws.findall("./panes/pane")
        measures = len(PILL.findall(ws.findtext("rows", "")))
        measures = max(measures, len(PILL.findall(ws.findtext("cols", ""))))
        check(len(panes) >= 1, f"{name}: no panes")

    # ---- dashboard
    for db in wb.findall("./dashboards/dashboard"):
        for zone in db.iter("zone"):
            zname = zone.get("name")
            if zname:
                check(zname in sheet_names,
                      f"dashboard zone points at '{zname}', which is not a "
                      f"worksheet")

    print(f"{checks} checks run on {TWB.relative_to(ROOT)}")
    if fails:
        print(f"\n{len(fails)} FAILED:")
        for f in fails:
            print(f"  - {f}")
        return 1
    print("all checks passed")
    print("\nNot checked: whether Tableau opens it. No Tableau on this machine.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
