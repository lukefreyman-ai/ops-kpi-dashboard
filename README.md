# ops-kpi-dashboard

Service-desk KPIs for New York City's Sanitation Department, built from
363,392 public 311 requests covering 2025-12-01 to
2026-12-01: SLA attainment, a repeat-request quality measure, and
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

- Measurement window: 2025-12-01 to 2026-12-01,
  363,392 requests across 26 complaint types.
- Baseline window: 2024-12-01 to 2025-12-01, used only
  to set the targets.
- 356,955 requests closed, 6,437 still open at
  2026-12-01.

## Approach

**SLA target.** The city stopped populating the `due_date` field, so there is no
published target to measure against. The target used here is the agency's own prior
year median time to close for that complaint type: last year's typical performance
becomes this year's bar. 20 of
26 types had enough history to earn a measured target; the rest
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
48.1% of requests met last year's median, so the year came in
below last year's pace. On the absolute measure, 68.9% closed
inside three days. Attainment peaked at 61.8% in
2026-02 and finished the window at
40.0% in 2026-11.

**2. One snow month set the year back.** January 2026 brought
41,322 requests against a monthly average of
30,283, attainment fell to 31.3%, median time to
close tripled to 91 hours, and the backlog peaked at
23,024 open requests on 2026-01-30 against
5,107 at the start of the window. The backlog never returned to
where it started: it ended the window at 9,569.

**3. Nearly a quarter of closed work comes straight back.**
22.8% of closed requests, 79,167 of them,
are followed within 30 days by another request of the same type at the same spot.
Vendor Enforcement is the extreme: median time to close
0.3 hours, 100.0% inside three days, and a
66.3% repeat rate. A request that closes in 18 minutes and
returns two thirds of the time is not resolved work, it is an administrative
closure.

**4. Breaches are concentrated enough to be worked.** Of
129 complaint-type and borough pairs,
11 produce half of all 187,302
breaches. Dirty Condition and Snow or Ice in Brooklyn and Queens alone are
26.6% of them.

**5. The worst performer is also the largest.** Dirty Condition is
70,671 requests, the biggest single type, and attains
33.2% against a 23 hour target. Its median
close time of 31.7 hours is
38 percent slower than last
year's median. Its repeat rate is 26.7%.

**6. The open queue is old, not new.** Of 6,437 requests still
open, 1,688 (26.2%) have been open more than 180
days. Graffiti alone holds 1,081 of them, against a target of
15 days.

### SLA attainment by complaint type, ten largest

| complaint type | requests | target hrs | median hrs | met target % | within 3 days % | repeat % |
|---|---|---|---|---|---|---|
| Dirty Condition | 70,671 | 23.0 | 31.7 | 33.2 | 75.2 | 26.7 |
| Snow or Ice | 63,935 | 53.7 | 52.6 | 50.5 | 59.0 | 21.0 |
| Illegal Dumping | 38,686 | 69.1 | 53.6 | 57.0 | 59.8 | 15.6 |
| Missed Collection | 35,606 | 55.7 | 48.9 | 63.2 | 70.1 | 11.9 |
| Derelict Vehicles | 35,556 | 20.8 | 21.4 | 48.5 | 90.0 | 18.5 |
| Vendor Enforcement | 23,823 | 0.3 | 0.3 | 44.3 | 100.0 | 66.3 |
| Obstruction | 22,241 | 29.3 | 35.1 | 44.7 | 73.9 | 24.3 |
| Graffiti | 16,128 | 352.0 | 249.0 | 53.0 | 23.6 | 9.4 |
| Residential Disposal Complaint | 13,591 | 25.5 | 39.4 | 35.0 | 70.6 | 20.0 |
| Dead Animal | 11,154 | 49.3 | 43.7 | 59.1 | 76.6 | 3.3 |

### By borough

| borough | requests | met target % | median hrs | repeat % | open now |
|---|---|---|---|---|---|
| BROOKLYN | 119,331 | 43.0 | 50.2 | 17.9 | 1,940 |
| QUEENS | 98,735 | 51.2 | 35.8 | 20.2 | 1,738 |
| MANHATTAN | 59,854 | 49.5 | 26.0 | 32.3 | 851 |
| BRONX | 49,327 | 47.7 | 36.0 | 21.2 | 1,184 |
| STATEN ISLAND | 35,895 | 55.2 | 33.2 | 22.7 | 703 |

Brooklyn runs 43.0 percent attainment
against 55.2 in Staten Island, a gap of
12.2 points on
119,331 requests.

### By intake channel

| channel | requests | met target % | median hrs | repeat % |
|---|---|---|---|---|
| ONLINE | 161,425 | 48.3 | 37.4 | 26.9 |
| PHONE | 128,408 | 49.9 | 33.3 | 15.7 |
| MOBILE | 56,953 | 42.1 | 44.7 | 24.7 |
| UNKNOWN | 16,606 | 53.1 | 228.3 | 9.5 |

Mobile intake attains 42.1% against 49.9% for
phone, on a 11.4 hour longer median. The
channel a resident uses should not change how fast the work gets done, so this is
worth a look before it is explained away as a mix effect.

## Recommendation

1. **Work the four hot pairs, not the whole queue.** Dirty Condition and Snow or Ice
   in Brooklyn and Queens are 26.6% of all breaches. A routing change that
   moves those four to the borough average would clear roughly
   14,947 breaches a year without new headcount.
2. **Stop counting instant closures as resolved.** Vendor Enforcement closes in
   0.3 hours and returns 66.3% of the time.
   Either the closure code is wrong or the work is not being done. Audit a sample
   before reporting that type's attainment again.
3. **Set a real target for Dirty Condition and staff to it.** It is the largest type
   and the worst performer. Measuring it against last year's median hides that it got
   38 percent slower.
4. **Age out the 180-day queue.** 1,688 requests have been open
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
- 6,437 requests are still open, so their final close time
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
