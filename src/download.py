"""Download NYC 311 Sanitation (DSNY) service requests from NYC Open Data.

Source: NYC Open Data, "311 Service Requests from 2010 to Present",
dataset erm2-nwe9, https://data.cityofnewyork.us/d/erm2-nwe9
Accessed via the Socrata API. No API key required for this volume.

Two windows are pulled:
  baseline     2024-12-01 .. 2025-11-30   used only to set SLA targets
  measurement  2025-12-01 .. 2026-11-30   the 12 months the dashboard reports on

Writes data/raw/dsny_311.parquet (gitignored; re-run to rebuild).
"""
import sys, time
from pathlib import Path
import pandas as pd
import requests

RESOURCE = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
AGENCY = "DSNY"
BASELINE_START, BASELINE_END = "2024-12-01", "2025-12-01"
MEASURE_START, MEASURE_END = "2025-12-01", "2026-12-01"
PAGE = 60000

COLS = [
    "unique_key", "created_date", "closed_date", "resolution_action_updated_date",
    "agency", "complaint_type", "descriptor", "status", "location_type",
    "incident_zip", "borough", "community_board", "open_data_channel_type",
    "latitude", "longitude",
]

OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "dsny_311.parquet"


def month_starts(start: str, end: str):
    cur = pd.Timestamp(start)
    stop = pd.Timestamp(end)
    while cur < stop:
        nxt = cur + pd.offsets.MonthBegin(1)
        yield cur.strftime("%Y-%m-%d"), min(nxt, stop).strftime("%Y-%m-%d")
        cur = nxt


def fetch_month(start: str, end: str) -> pd.DataFrame:
    """One request per calendar month. Filtering on created_date is indexed, so
    this is far faster than $offset paging over the full 38M-row dataset."""
    params = {
        "$select": ",".join(COLS),
        "$where": (
            f"agency='{AGENCY}' and created_date >= '{start}T00:00:00' "
            f"and created_date < '{end}T00:00:00'"
        ),
        "$limit": PAGE,
    }
    for attempt in range(4):
        try:
            r = requests.get(RESOURCE, params=params, timeout=300)
            r.raise_for_status()
            rows = r.json()
            break
        except Exception as exc:
            if attempt == 3:
                raise
            print(f"  retry {attempt + 1} after {exc}", flush=True)
            time.sleep(5 * (attempt + 1))
    if len(rows) >= PAGE:
        raise RuntimeError(f"{start}: hit the {PAGE} row cap, raise PAGE")
    return pd.DataFrame(rows)


def fetch_window(start: str, end: str, label: str) -> pd.DataFrame:
    frames = []
    for m_start, m_end in month_starts(start, end):
        df = fetch_month(m_start, m_end)
        print(f"  {label} {m_start}: {len(df):,} rows", flush=True)
        frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["window"] = label
    return out


def main() -> int:
    base = fetch_window(BASELINE_START, BASELINE_END, "baseline")
    meas = fetch_window(MEASURE_START, MEASURE_END, "measurement")
    df = pd.concat([base, meas], ignore_index=True)
    for c in COLS:
        if c not in df.columns:
            df[c] = pd.NA
    for c in ("created_date", "closed_date", "resolution_action_updated_date"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df = df.drop_duplicates(subset="unique_key")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"wrote {OUT} rows={len(df):,} baseline={(df['window']=='baseline').sum():,} "
          f"measurement={(df['window']=='measurement').sum():,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
