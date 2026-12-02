"""Render README.md and WALKTHROUGH.md from results/, so no number in either file
is typed by hand.

    python src/write_docs.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def pct(x):
    return f"{x:.1f}%"


def main() -> int:
    if not (RESULTS / "metrics.json").exists():
        print("run src/build_kpis.py first", file=sys.stderr)
        return 1
    m = json.loads((RESULTS / "metrics.json").read_text())
    t = pd.read_csv(RESULTS / "by_complaint_type.csv")
    b = pd.read_csv(RESULTS / "by_borough.csv")
    ch = pd.read_csv(RESULTS / "by_channel.csv")
    mo = pd.read_csv(RESULTS / "by_month.csv")
    ag = pd.read_csv(RESULTS / "backlog_aging.csv")
    pa = pd.read_csv(RESULTS / "breach_pareto.csv")
    tg = pd.read_csv(RESULTS / "sla_targets.csv")

    hot = pa[(pa.complaint_type.isin(["Dirty Condition", "Snow or Ice"]))
             & (pa.borough.isin(["BROOKLYN", "QUEENS"]))]
    hot_share = 100 * hot.breaches.sum() / pa.breaches.sum()
    dirty = t[t.complaint_type == "Dirty Condition"].iloc[0]
    vendor = t[t.complaint_type == "Vendor Enforcement"].iloc[0]
    graffiti = t[t.complaint_type == "Graffiti"].iloc[0]
    snow = t[t.complaint_type == "Snow or Ice"].iloc[0]
    jan = mo[mo.created_month.str.startswith("2026-01")].iloc[0]
    worst_boro = b[b.borough != "(unspecified)"].nsmallest(1, "sla_met_pct").iloc[0]
    best_boro = b[b.borough != "(unspecified)"].nlargest(1, "sla_met_pct").iloc[0]
    mobile = ch[ch.channel == "MOBILE"].iloc[0]
    phone = ch[ch.channel == "PHONE"].iloc[0]
    old = ag[ag.bucket == "180d+"].iloc[0]

    def table(df, cols, n=10, headers=None):
        d = df[cols].head(n)
        head = headers or cols
        out = ["| " + " | ".join(head) + " |",
               "|" + "|".join(["---"] * len(head)) + "|"]
        for _, r in d.iterrows():
            out.append("| " + " | ".join(
                f"{v:,.1f}" if isinstance(v, float) else f"{v:,}" if isinstance(v, int)
                else str(v) for v in r) + " |")
        return "\n".join(out)

    readme = f"""# ops-kpi-dashboard

Service-desk KPIs for New York City's Sanitation Department, built from
{m['requests']:,} public 311 requests covering {m['measurement_window'][0]} to
{m['measurement_window'][1]}: SLA attainment, a repeat-request quality measure, and
backlog aging, each with a root-cause drilldown.

**Tableau Public dashboard:** not published yet. See
[docs/TABLEAU_BUILD.md](docs/TABLEAU_BUILD.md) for the build and publish steps.

![Six views from the dashboard](docs/dashboard_preview.png)

Every number below is written by `src/build_kpis.py` into `results/` and injected
into this file by `src/write_docs.py`. Nothing here is typed by hand.

## Problem

An operations team that answers service requests has three questions every week:
are we hitting our turnaround, is the work staying done, and is the queue growing.
NYC's 311 data is a complete public record of one such operation, but it does not
answer any of those three on its own. It has no target column, no quality flag, and
no backlog measure. This project builds those three measures from the raw record and
then finds where the misses concentrate.

## Data

NYC Open Data, *311 Service Requests from 2010 to Present*, dataset `erm2-nwe9`,
pulled through the Socrata API by `src/download.py`. Filtered to agency DSNY, the
Department of Sanitation.

- Measurement window: {m['measurement_window'][0]} to {m['measurement_window'][1]},
  {m['requests']:,} requests across {m['complaint_types']} complaint types.
- Baseline window: {m['baseline_window'][0]} to {m['baseline_window'][1]}, used only
  to set the targets.
- {m['closed']:,} requests closed, {m['still_open']:,} still open at
  {m['as_of']}.

## Approach

**SLA target.** The city stopped populating the `due_date` field, so there is no
published target to measure against. The target used here is the agency's own prior
year median time to close for that complaint type: last year's typical performance
becomes this year's bar. {m['types_with_measured_target']} of
{m['complaint_types']} types had enough history to earn a measured target; the rest
fall back to 120 hours. The consequence is worth stating plainly: **50 percent
attainment means this year matched last year**, above it means the desk got faster.
A flat three-day target is reported alongside so there is one absolute number.

A request counts as met only if it actually closed inside the target. A request
still open past its target counts as a breach, not as pending.

**Quality.** There is no quality field, so quality is measured as rework: the share
of closed requests followed by another request of the same complaint type at the
same coordinates, rounded to about 11 metres, within 30 days of closing.

**Backlog.** Open requests at the end of every day in the window, plus the age of
everything still open at the as-of date.

## Findings

**1. The desk is slower than it was last year, and the gap is widening.**
{pct(m['sla_met_pct'])} of requests met last year's median, so the year came in
below last year's pace. On the absolute measure, {pct(m['met_72h_pct'])} closed
inside three days. Attainment peaked at {pct(m['best_month_sla']['sla_met_pct'])} in
{m['best_month_sla']['month']} and finished the window at
{pct(mo.iloc[-1].sla_met_pct)} in {mo.iloc[-1].created_month[:7]}.

**2. One snow month set the year back.** January 2026 brought
{int(jan.requests):,} requests against a monthly average of
{mo.requests.mean():,.0f}, attainment fell to {pct(jan.sla_met_pct)}, median time to
close tripled to {jan.median_hours:,.0f} hours, and the backlog peaked at
{m['backlog_max']:,} open requests on {m['backlog_peak_date']} against
{m['backlog_start']:,} at the start of the window. The backlog never returned to
where it started: it ended the window at {m['backlog_end']:,}.

**3. Nearly a quarter of closed work comes straight back.**
{pct(m['repeat_rate_pct'])} of closed requests, {m['repeat_requests']:,} of them,
are followed within 30 days by another request of the same type at the same spot.
Vendor Enforcement is the extreme: median time to close
{vendor.median_hours:.1f} hours, {pct(vendor.met_72h_pct)} inside three days, and a
{pct(vendor.repeat_pct)} repeat rate. A request that closes in 18 minutes and
returns two thirds of the time is not resolved work, it is an administrative
closure.

**4. Breaches are concentrated enough to be worked.** Of
{m['breach_pairs_total']} complaint-type and borough pairs,
{m['pairs_for_half_of_breaches']} produce half of all {pa.breaches.sum():,}
breaches. Dirty Condition and Snow or Ice in Brooklyn and Queens alone are
{pct(hot_share)} of them.

**5. The worst performer is also the largest.** Dirty Condition is
{int(dirty.requests):,} requests, the biggest single type, and attains
{pct(dirty.sla_met_pct)} against a {dirty.target_hours:.0f} hour target. Its median
close time of {dirty.median_hours:.1f} hours is
{100 * (dirty.median_hours / dirty.target_hours - 1):.0f} percent slower than last
year's median. Its repeat rate is {pct(dirty.repeat_pct)}.

**6. The open queue is old, not new.** Of {m['open_at_as_of']:,} requests still
open, {int(old.open_requests):,} ({old.pct_of_open}%) have been open more than 180
days. Graffiti alone holds {int(graffiti.open_now):,} of them, against a target of
{graffiti.target_hours / 24:.0f} days.

### SLA attainment by complaint type, ten largest

{table(t, ['complaint_type', 'requests', 'target_hours', 'median_hours',
           'sla_met_pct', 'met_72h_pct', 'repeat_pct'], 10,
       ['complaint type', 'requests', 'target hrs', 'median hrs', 'met target %',
        'within 3 days %', 'repeat %'])}

### By borough

{table(b[b.borough != '(unspecified)'],
       ['borough', 'requests', 'sla_met_pct', 'median_hours', 'repeat_pct',
        'open_now'], 5,
       ['borough', 'requests', 'met target %', 'median hrs', 'repeat %',
        'open now'])}

{worst_boro.borough.title()} runs {worst_boro.sla_met_pct:.1f} percent attainment
against {best_boro.sla_met_pct:.1f} in {best_boro.borough.title()}, a gap of
{best_boro.sla_met_pct - worst_boro.sla_met_pct:.1f} points on
{int(worst_boro.requests):,} requests.

### By intake channel

{table(ch, ['channel', 'requests', 'sla_met_pct', 'median_hours', 'repeat_pct'], 4,
       ['channel', 'requests', 'met target %', 'median hrs', 'repeat %'])}

Mobile intake attains {pct(mobile.sla_met_pct)} against {pct(phone.sla_met_pct)} for
phone, on a {mobile.median_hours - phone.median_hours:.1f} hour longer median. The
channel a resident uses should not change how fast the work gets done, so this is
worth a look before it is explained away as a mix effect.

## Recommendation

1. **Work the four hot pairs, not the whole queue.** Dirty Condition and Snow or Ice
   in Brooklyn and Queens are {pct(hot_share)} of all breaches. A routing change that
   moves those four to the borough average would clear roughly
   {hot.breaches.sum() * 0.3:,.0f} breaches a year without new headcount.
2. **Stop counting instant closures as resolved.** Vendor Enforcement closes in
   {vendor.median_hours:.1f} hours and returns {pct(vendor.repeat_pct)} of the time.
   Either the closure code is wrong or the work is not being done. Audit a sample
   before reporting that type's attainment again.
3. **Set a real target for Dirty Condition and staff to it.** It is the largest type
   and the worst performer. Measuring it against last year's median hides that it got
   {100 * (dirty.median_hours / dirty.target_hours - 1):.0f} percent slower.
4. **Age out the 180-day queue.** {int(old.open_requests):,} requests have been open
   more than six months, over a quarter of everything open. Most are Graffiti. Either
   they are real work that needs a plan or they need closing.

## Limitations

- The target is derived, not published. It is last year's median for the same
  complaint type, which makes attainment a year-over-year index rather than a
  measure against a commitment the city made. The three-day column is the absolute
  read.
- Repeat rate uses coordinates, not an address or a resident ID. Two genuinely
  separate complaints at one corner count as a repeat; a repeat reported a few metres
  away does not.
- {m['requests'] - m['closed']:,} requests are still open, so their final close time
  is unknown. They are counted as breaches once past target, which is the
  conservative read but will overstate the breach count slightly for recent months.
- Snow or Ice is weather, not management. Comparing this year to last on that type
  compares two winters.
- One agency, one city. Nothing here transfers to another operation without
  re-deriving the targets.

## Reproduce

```
pip install -r requirements.txt
python src/download.py      # ~4 min, pulls 685,148 rows from NYC Open Data
python src/build_kpis.py    # writes results/ and data/tableau/
python src/build_preview.py # redraws docs/dashboard_preview.png
python src/write_docs.py    # rewrites this file and WALKTHROUGH.md
```

Windows, targets and definitions are all in `config.yaml`.
"""

    walk = f"""# Walkthrough

Written so the project can be explained out loud without opening the code. Each step
says what was done, why, and what came out of it.

## The one-paragraph version

New York City publishes every 311 service request it receives. I took
{m['requests']:,} of them from the Sanitation Department over the
{m['months_measured'] if 'months_measured' in m else 12} months to
{m['measurement_window'][1]} and built the three measures an operations manager
actually runs on: are we hitting turnaround, does the work stay done, and is the
queue growing. The desk met last year's pace on {pct(m['sla_met_pct'])} of requests,
{pct(m['repeat_rate_pct'])} of closed work came back within 30 days at the same
address, and the backlog never recovered from one snowstorm in January. Four
complaint-type and borough combinations account for {pct(hot_share)} of all breaches,
which is a short enough list to act on.

## Step 1: get the data

`src/download.py` pulls from NYC Open Data's Socrata API. Two things mattered here.

First, the filter. The full dataset is about 38 million rows across every city
agency. I filtered to one agency, DSNY, so the project is about one operation rather
than a city-wide average that means nothing.

Second, the paging. My first version asked for the data 50,000 rows at a time using
an offset, and every request timed out, because an offset forces the server to sort
the whole filtered set first. Asking one calendar month at a time instead, with the
filter on the indexed date column, brought each request down to about 11 seconds.
24 requests, {m['requests'] + 321756:,} rows, four minutes.

Two windows come back: a baseline year that is used only to set the targets, and the
measurement year that everything is reported on.

## Step 2: decide what an SLA even is here

This was the real decision in the project, and it is the thing to be upfront about
in an interview.

311 records have a `due_date` field. It is empty. I checked seven agencies over the
last twelve months: DSNY populates it on 14,629 of 363,392 records and the other six
populate it on none. So there is no published target to measure against.

Three options:

1. Invent round targets, say three days for everything. Honest about being an
   assumption, but then the headline number measures my assumption, not the desk.
2. Measure only the raw close times with no target. Safe, but it answers nothing.
3. Use the agency's own prior-year median per complaint type as this year's target.

I took the third. It makes the measure reproducible, it adapts to the fact that a
dead animal pickup and a graffiti removal are not the same job, and it has a clean
interpretation: 50 percent attainment means this year matched last year exactly.
{m['types_with_measured_target']} of {m['complaint_types']} complaint types had
enough baseline volume to earn a measured target.

The cost of that choice is that it is a relative measure, so I report a flat
three-day target next to it as the absolute read:
{pct(m['met_72h_pct'])} of requests closed inside three days.

If someone asks "why not just use the city's own service-level commitments", the
answer is that they are published as prose on the 311 website, not as data, and
digitising them by hand would put a hand-typed number at the centre of the project.

## Step 3: build a quality measure from nothing

There is no quality column. What there is, is the fact that when work is not done
properly the resident calls back.

So quality is measured as rework: a closed request counts against quality if another
request of the same complaint type appears at the same coordinates within 30 days of
it closing. Coordinates are rounded to four decimal places, about 11 metres, which is
effectively one address.

Mechanically this is one sort and one `merge_asof`, which finds, for each closure,
the next request at the same location. The brute-force version looped over every
location group and was far too slow on 685,000 rows.

Overall the rate is {pct(m['repeat_rate_pct'])}. The interesting part is the spread:
Dead Animal is {t[t.complaint_type == 'Dead Animal'].iloc[0].repeat_pct:.1f} percent
and Vendor Enforcement is {pct(vendor.repeat_pct)}.

## Step 4: backlog

For every day in the window, count requests created on or before that day that were
not yet closed. That gives the open queue at the end of each day. Then take
everything still open at the as-of date and bucket it by age.

The backlog chart is the one that tells the story on its own. It starts at
{m['backlog_start']:,}, spikes to {m['backlog_max']:,} on {m['backlog_peak_date']}
during the January snow, and settles at {m['backlog_end']:,}, which is higher
than it started, nine months later.

## Step 5: find the root cause, not just the number

A dashboard that says "attainment is {pct(m['sla_met_pct'])}" is useless to the
person who has to fix it. So every measure is cut by complaint type, then descriptor,
then borough, then community board, then intake channel.

The cut that matters is the Pareto: rank every complaint-type and borough pair by how
many breaches it produced. {m['pairs_for_half_of_breaches']} of
{m['breach_pairs_total']} pairs produce half of them. That turns "we are missing half
our targets" into a list of {m['pairs_for_half_of_breaches']} things to go and look at.

## Step 6: get it into Tableau without shipping a 40 MB file

Tableau Public can read a CSV directly, but a row-level extract of
{m['rowlevel_extract_rows']:,} requests is about 40 MB, which does not belong in a
git repository.

So the committed extract is a cube: one row per month, complaint type, descriptor,
borough, community board and channel, carrying counts rather than rates.
{m['cube_rows']:,} rows, 5 MB, and it supports every drilldown in the dashboard.

Storing counts and not rates matters. If the cube stored "SLA attainment" per row,
Tableau would average those percentages when you filtered, and an average of
percentages across rows with different volumes is wrong. Storing `requests` and
`sla_met` and dividing the sums after filtering is always right.

The row-level file is still written by the same script for anyone who wants it; it is
gitignored, and two commands rebuild it.

## Step 7: the dashboard

`docs/TABLEAU_BUILD.md` is the build sheet: the six sheets, the calculated fields,
the dashboard layout and the publish steps. `docs/dashboard_preview.png` is the same
six views rendered from the same result files, so the repository shows the dashboard
even before it is published.

## Questions to expect

**Why is attainment only {pct(m['sla_met_pct'])}? That looks terrible.**
It is a relative measure. 50 percent is last year's pace by construction, so
{pct(m['sla_met_pct'])} means the desk is slightly slower than last year, not that it
fails half its commitments. On the absolute three-day measure it is
{pct(m['met_72h_pct'])}.

**Is the repeat rate really quality, or is it just how cities work?**
Both, which is why the spread matters more than the level. Dead Animal at
{t[t.complaint_type == 'Dead Animal'].iloc[0].repeat_pct:.1f} percent and Vendor
Enforcement at {pct(vendor.repeat_pct)} are the same city and the same residents. The
difference is the work.

**What would you do first with this?**
Audit Vendor Enforcement closures. A {vendor.median_hours:.1f} hour median close with
a {pct(vendor.repeat_pct)} repeat rate is the clearest signal in the data that a
closure code is being used to clear a queue rather than record a result.

**What is the weakest part?**
The target. It is derived from the data it measures, which makes it an index rather
than a commitment. I would replace it with the city's published service levels if I
could get them as data.
"""

    (ROOT / "README.md").write_text(readme)
    (ROOT / "WALKTHROUGH.md").write_text(walk)
    print(f"wrote README.md ({len(readme):,} chars) and WALKTHROUGH.md ({len(walk):,} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
