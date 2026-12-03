"""Compute the three KPI families from the raw 311 extract and write
  results/*.csv, results/metrics.json  (every number quoted in the README)
  data/tableau/*.csv                   (the extracts the Tableau workbook reads)

Definitions, all set in config.yaml:
  SLA      target per complaint type = that type's median hours to close in the
           baseline year. A request counts as met only if it actually closed inside
           the target; a request still open past its target counts as breached.
  Quality  repeat rate = share of closed requests followed by another request of the
           same complaint type at the same coordinates within 30 days of closing.
  Backlog  open requests on each day, and the age of what is open at the as-of date.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "dsny_311.parquet"
RESULTS = ROOT / "results"
TABLEAU = ROOT / "data" / "tableau"


def load(cfg):
    df = pd.read_parquet(RAW)
    df["hours_to_close"] = (df.closed_date - df.created_date).dt.total_seconds() / 3600
    # a handful of records close before they are created; treat as unusable timing
    df.loc[df.hours_to_close < 0, "hours_to_close"] = np.nan
    df["complaint_type"] = df.complaint_type.str.strip()
    df["descriptor"] = df.descriptor.fillna("(none given)").str.strip()
    df["borough"] = df.borough.replace("Unspecified", "(unspecified)")
    df["channel"] = df.open_data_channel_type.fillna("UNKNOWN")
    return df


def sla_targets(df, cfg):
    base = df[df.window == "baseline"]
    closed = base[base.closed_date.notna() & base.hours_to_close.notna()]
    g = closed.groupby("complaint_type").hours_to_close.agg(
        baseline_closed="size", target_hours="median")
    vol = base.groupby("complaint_type").size().rename("baseline_volume")
    t = g.join(vol)
    thin = t.baseline_volume < cfg["sla"]["min_baseline_volume"]
    t["target_source"] = np.where(thin, "fallback", "baseline median")
    t.loc[thin, "target_hours"] = cfg["sla"]["fallback_target_hours"]
    t["target_hours"] = t.target_hours.round(1)
    t["target_days"] = (t.target_hours / 24).round(2)
    return t.reset_index()


def flag(df, targets, cfg):
    as_of = pd.Timestamp(cfg["as_of"])
    m = df[df.window == "measurement"].merge(
        targets[["complaint_type", "target_hours", "target_source"]],
        on="complaint_type", how="left")
    m["target_hours"] = m.target_hours.fillna(cfg["sla"]["fallback_target_hours"])
    m["is_open"] = m.closed_date.isna()
    m["age_hours"] = np.where(m.is_open,
                              (as_of - m.created_date).dt.total_seconds() / 3600,
                              m.hours_to_close)
    m["sla_met"] = (~m.is_open) & (m.hours_to_close <= m.target_hours)
    # a flat three-day target, reported alongside so there is one absolute number
    m["met_72h"] = (~m.is_open) & (m.hours_to_close <= 72)
    m["sla_breached"] = ~m.sla_met & (m.age_hours > m.target_hours)
    m["sla_pending"] = ~m.sla_met & ~m.sla_breached
    m["created_month"] = m.created_date.values.astype("datetime64[M]")
    return m


def repeat_flags(df, cfg):
    """One sort and a merge_asof: for each closure, the next same-location request."""
    d = cfg["quality"]["location_decimals"]
    w = pd.Timedelta(days=cfg["quality"]["repeat_window_days"])
    x = df[["unique_key", "complaint_type", "created_date", "closed_date",
            "latitude", "longitude"]].copy()
    x["lat"] = pd.to_numeric(x.latitude, errors="coerce").round(d)
    x["lon"] = pd.to_numeric(x.longitude, errors="coerce").round(d)
    x = x[x.lat.notna() & x.lon.notna()].copy()
    x["loc_key"] = (x.complaint_type + "|" + x.lat.astype(str) + "|"
                    + x.lon.astype(str))

    closed = (x[x.closed_date.notna()][["unique_key", "loc_key", "closed_date"]]
              .sort_values("closed_date").reset_index(drop=True))
    creations = (x[["loc_key", "created_date"]]
                 .sort_values("created_date").reset_index(drop=True))
    # for each closure, the first same-location request created after it
    nxt = pd.merge_asof(closed, creations.rename(columns={"created_date": "next_created"}),
                        left_on="closed_date", right_on="next_created",
                        by="loc_key", direction="forward", allow_exact_matches=False)
    nxt["repeat_30d"] = (nxt.next_created.notna()
                         & (nxt.next_created - nxt.closed_date <= w))
    return nxt[["unique_key", "repeat_30d", "next_created"]]


def backlog_daily(df, cfg):
    """Open requests on each day of the measurement window."""
    start = pd.Timestamp(cfg["measurement"]["start"])
    end = pd.Timestamp(cfg["measurement"]["end"])
    days = pd.date_range(start, end - pd.Timedelta(days=1), freq="D")
    created = df.created_date.values.astype("datetime64[D]")
    closed = df.closed_date.values.astype("datetime64[D]")
    rows = []
    for day in days:
        d64 = np.datetime64(day, "D")
        opened = created <= d64
        still = np.isnat(closed) | (closed > d64)
        rows.append({"date": day, "open_requests": int((opened & still).sum()),
                     "created_that_day": int((created == d64).sum()),
                     "closed_that_day": int((closed == d64).sum())})
    return pd.DataFrame(rows)


def main() -> int:
    if not RAW.exists():
        print("data/raw is empty. Run: python src/download.py", file=sys.stderr)
        return 1
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    RESULTS.mkdir(exist_ok=True)
    TABLEAU.mkdir(parents=True, exist_ok=True)

    df = load(cfg)
    targets = sla_targets(df, cfg)
    m = flag(df, targets, cfg)

    rep = repeat_flags(df, cfg)
    m = m.merge(rep[["unique_key", "repeat_30d"]], on="unique_key", how="left")
    m["repeat_30d"] = m.repeat_30d.fillna(False).astype(bool)

    # ---- headline
    total = len(m)
    closed = int((~m.is_open).sum())
    met = int(m.sla_met.sum())
    breached = int(m.sla_breached.sum())
    closed_rep = m[(~m.is_open) & m.latitude.notna()]
    repeat_rate = 100 * closed_rep.repeat_30d.mean()

    # ---- tables
    by_type = (m.groupby("complaint_type")
               .agg(requests=("unique_key", "size"),
                    target_hours=("target_hours", "max"),
                    median_hours=("hours_to_close", "median"),
                    p90_hours=("hours_to_close", lambda s: s.quantile(0.90)),
                    sla_met_pct=("sla_met", lambda s: 100 * s.mean()),
                    met_72h_pct=("met_72h", lambda s: 100 * s.mean()),
                    breached=("sla_breached", "sum"),
                    repeat_pct=("repeat_30d", lambda s: 100 * s.mean()),
                    open_now=("is_open", "sum"))
               .round(1).sort_values("requests", ascending=False).reset_index())

    by_borough = (m.groupby("borough")
                  .agg(requests=("unique_key", "size"),
                       sla_met_pct=("sla_met", lambda s: 100 * s.mean()),
                       median_hours=("hours_to_close", "median"),
                       repeat_pct=("repeat_30d", lambda s: 100 * s.mean()),
                       open_now=("is_open", "sum"))
                  .round(1).sort_values("requests", ascending=False).reset_index())

    by_channel = (m.groupby("channel")
                  .agg(requests=("unique_key", "size"),
                       sla_met_pct=("sla_met", lambda s: 100 * s.mean()),
                       median_hours=("hours_to_close", "median"),
                       repeat_pct=("repeat_30d", lambda s: 100 * s.mean()))
                  .round(1).sort_values("requests", ascending=False).reset_index())

    by_month = (m.groupby("created_month")
                .agg(requests=("unique_key", "size"),
                     sla_met_pct=("sla_met", lambda s: 100 * s.mean()),
                     met_72h_pct=("met_72h", lambda s: 100 * s.mean()),
                     median_hours=("hours_to_close", "median"),
                     repeat_pct=("repeat_30d", lambda s: 100 * s.mean()),
                     still_open=("is_open", "sum"))
                .round(1).reset_index())

    drill = (m.groupby(["complaint_type", "descriptor"])
             .agg(requests=("unique_key", "size"),
                  sla_met_pct=("sla_met", lambda s: 100 * s.mean()),
                  breached=("sla_breached", "sum"),
                  median_hours=("hours_to_close", "median"),
                  repeat_pct=("repeat_30d", lambda s: 100 * s.mean()))
             .round(1).reset_index())
    drill = drill[drill.requests >= 500].sort_values("breached", ascending=False)

    pareto = (m[m.sla_breached].groupby(["complaint_type", "borough"])
              .size().rename("breaches").reset_index()
              .sort_values("breaches", ascending=False))
    pareto["cum_pct_of_breaches"] = (100 * pareto.breaches.cumsum()
                                     / pareto.breaches.sum()).round(1)

    buckets = cfg["backlog"]["aging_buckets_days"]
    edges = [0] + buckets + [10**6]
    labels = ([f"0-{buckets[0]}d"]
              + [f"{buckets[i]}-{buckets[i+1]}d" for i in range(len(buckets) - 1)]
              + [f"{buckets[-1]}d+"])
    open_now = m[m.is_open].copy()
    open_now["age_days"] = open_now.age_hours / 24
    aging = (open_now.assign(bucket=pd.cut(open_now.age_days, edges, labels=labels))
             .groupby("bucket", observed=False)
             .agg(open_requests=("unique_key", "size"))
             .reset_index())
    aging["pct_of_open"] = (100 * aging.open_requests / aging.open_requests.sum()).round(1)

    bl = backlog_daily(df, cfg)

    for name, frame in [("sla_targets", targets), ("by_complaint_type", by_type),
                        ("by_borough", by_borough), ("by_channel", by_channel),
                        ("by_month", by_month), ("drilldown_descriptor", drill),
                        ("breach_pareto", pareto), ("backlog_aging", aging),
                        ("backlog_daily", bl)]:
        frame.to_csv(RESULTS / f"{name}.csv", index=False)

    # ---- Tableau extracts
    # Committed: a monthly cube small enough to live in the repo, plus the daily
    # backlog and the target table. The row-level file is written too but is
    # gitignored; src/download.py + src/build_kpis.py rebuild it in one command.
    cube = (m.groupby(["created_month", "complaint_type", "descriptor", "borough",
                       "community_board", "channel"], observed=True)
            .agg(requests=("unique_key", "size"),
                 closed=("is_open", lambda s: int((~s).sum())),
                 still_open=("is_open", "sum"),
                 sla_met=("sla_met", "sum"),
                 met_72h=("met_72h", "sum"),
                 breached=("sla_breached", "sum"),
                 repeats=("repeat_30d", "sum"),
                 target_hours=("target_hours", "max"),
                 median_hours=("hours_to_close", "median"),
                 p90_hours=("hours_to_close", lambda s: s.quantile(0.90)),
                 total_hours=("hours_to_close", "sum"))
            .reset_index())
    cube["created_month"] = pd.to_datetime(cube.created_month).dt.strftime("%Y-%m-%d")
    for c in ("median_hours", "p90_hours", "total_hours", "target_hours"):
        cube[c] = cube[c].round(1)
    cube.to_csv(TABLEAU / "requests_monthly_cube.csv", index=False)

    ext = m[["unique_key", "created_date", "closed_date", "complaint_type",
             "descriptor", "borough", "community_board", "channel", "incident_zip",
             "hours_to_close", "target_hours", "sla_met", "sla_breached",
             "met_72h", "is_open", "repeat_30d"]].copy()
    ext["created_date"] = ext.created_date.dt.strftime("%Y-%m-%d")
    ext["closed_date"] = ext.closed_date.dt.strftime("%Y-%m-%d")
    ext["hours_to_close"] = ext.hours_to_close.round(1)
    for c in ("sla_met", "sla_breached", "met_72h", "is_open", "repeat_30d"):
        ext[c] = ext[c].astype(int)
    ext.to_csv(TABLEAU / "fact_requests_rowlevel.csv", index=False)
    targets.to_csv(TABLEAU / "dim_sla_targets.csv", index=False)
    bl.to_csv(TABLEAU / "backlog_daily.csv", index=False)

    worst = by_type[by_type.requests >= 2000].nsmallest(1, "sla_met_pct").iloc[0]
    best = by_type[by_type.requests >= 2000].nlargest(1, "sla_met_pct").iloc[0]
    metrics = {
        "source": "NYC Open Data 311 Service Requests (erm2-nwe9), agency DSNY",
        "measurement_window": [cfg["measurement"]["start"], cfg["measurement"]["end"]],
        "baseline_window": [cfg["baseline"]["start"], cfg["baseline"]["end"]],
        "as_of": cfg["as_of"],
        "requests": total,
        "closed": closed,
        "still_open": total - closed,
        "sla_met": met,
        "sla_met_pct": round(100 * met / total, 1),
        "met_72h_pct": round(100 * float(m.met_72h.mean()), 1),
        "sla_breached": breached,
        "sla_breached_pct": round(100 * breached / total, 1),
        "sla_pending_pct": round(100 * int(m.sla_pending.sum()) / total, 1),
        "median_hours_to_close": round(float(m.hours_to_close.median()), 1),
        "p90_hours_to_close": round(float(m.hours_to_close.quantile(0.90)), 1),
        "repeat_rate_pct": round(float(repeat_rate), 1),
        "repeat_requests": int(closed_rep.repeat_30d.sum()),
        "complaint_types": int(m.complaint_type.nunique()),
        "types_with_measured_target": int((targets.target_source == "baseline median").sum()),
        "worst_type": {"complaint_type": worst.complaint_type,
                       "requests": int(worst.requests),
                       "sla_met_pct": float(worst.sla_met_pct),
                       "target_hours": float(worst.target_hours),
                       "median_hours": float(worst.median_hours)},
        "best_type": {"complaint_type": best.complaint_type,
                      "requests": int(best.requests),
                      "sla_met_pct": float(best.sla_met_pct)},
        "top3_breach_pairs": pareto.head(3)[
            ["complaint_type", "borough", "breaches"]].to_dict("records"),
        "pairs_for_half_of_breaches": int(
            (pareto.cum_pct_of_breaches <= 50).sum() + 1),
        "breach_pairs_total": int(len(pareto)),
        "open_at_as_of": int(open_now.shape[0]),
        "open_over_180_days": int((open_now.age_days > 180).sum()),
        "backlog_min": int(bl.open_requests.min()),
        "backlog_max": int(bl.open_requests.max()),
        "backlog_peak_date": str(bl.loc[bl.open_requests.idxmax(), "date"].date()),
        "backlog_start": int(bl.open_requests.iloc[0]),
        "backlog_end": int(bl.open_requests.iloc[-1]),
        "worst_month_sla": {
            "month": str(by_month.loc[by_month.sla_met_pct.idxmin(), "created_month"])[:7],
            "sla_met_pct": float(by_month.sla_met_pct.min())},
        "best_month_sla": {
            "month": str(by_month.loc[by_month.sla_met_pct.idxmax(), "created_month"])[:7],
            "sla_met_pct": float(by_month.sla_met_pct.max())},
        "rowlevel_extract_rows": len(ext),
        "cube_rows": len(cube),
    }
    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str) + "\n")
    print(json.dumps(metrics, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
