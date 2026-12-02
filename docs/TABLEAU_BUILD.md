# Building the Tableau Public workbook

The repo ships the data and the calculations. This file is the build sheet for the
workbook itself, which has to be assembled in Tableau Public Desktop and published
from there. Allow about 40 minutes the first time.

## 0. Before you start

Download Tableau Public Desktop (free) from https://public.tableau.com/app/discover
and create a Tableau Public account. Anything you publish from the free desktop app
is public, so do not add anything to this workbook that is not already in this repo.

## 1. Connect the data

Open Tableau Public Desktop, choose **Text file**, and pick
`data/tableau/requests_monthly_cube.csv`.

Then drag `data/tableau/dim_sla_targets.csv` onto the canvas and relate it to the
cube on `complaint_type = complaint_type`. Leave it as a relationship, not a join.

`data/tableau/backlog_daily.csv` is a separate source. Add it with
**Data > New Data Source** so the backlog sheet has its own daily grain.

The cube is one row per month, complaint type, descriptor, borough, community
board and channel. It holds counts, not rates, which is what Tableau needs: a rate
has to be computed after the filters are applied, never averaged.

## 2. Calculated fields

Create these on the cube source. The pattern is always sum over sum.

| Name | Formula |
|---|---|
| SLA attainment | `SUM([Sla Met]) / SUM([Requests])` |
| Within 3 days | `SUM([Met 72H]) / SUM([Requests])` |
| Breach rate | `SUM([Breached]) / SUM([Requests])` |
| Repeat rate | `SUM([Repeats]) / SUM([Closed])` |
| Still open rate | `SUM([Still Open]) / SUM([Requests])` |
| Avg hours to close | `SUM([Total Hours]) / SUM([Closed])` |
| Target vs actual | `AVG([Target Hours]) - [Avg hours to close]` |

Format the first five as percentages with one decimal.

On the backlog source create nothing; `Open Requests` is already a measure.

## 3. Sheets

Build six. Each one is listed as: rows, columns, marks, then anything else.

1. **SLA trend.** Columns `MONTH(Created Month)`, rows `SLA attainment` and
   `Within 3 days` as a dual axis, synchronised, both as lines. Add a constant
   reference line at 0.5 and label it "last year's pace".
2. **Backlog.** From the backlog source. Columns `DAY(Date)`, rows
   `SUM(Open Requests)`, mark type area, opacity 15 percent with a line on top.
   Annotate the maximum point.
3. **Attainment by complaint type.** Rows `Complaint Type` sorted descending by
   `SUM(Requests)` and filtered to the top 10, columns `SLA attainment`, bar marks.
   Put `SUM(Requests)` on label. Add a reference line at 0.5.
4. **Repeat rate by complaint type.** Same shape as sheet 3 with `Repeat rate` on
   columns. Colour a single flat colour; do not use a diverging palette here.
5. **Breach Pareto.** Columns `Complaint Type` and `Borough` as a combined
   dimension sorted descending by `SUM(Breached)`, rows `SUM(Breached)` as bars with
   a second axis carrying a running total of `SUM(Breached)` as a percent of total,
   drawn as a line. Filter to the top 10.
6. **Drilldown.** Rows `Complaint Type` then `Descriptor` then `Borough` as a
   hierarchy, columns `SUM(Requests)`, `SLA attainment`, `Repeat rate`,
   `Avg hours to close`. Text table. This is the sheet an operations manager
   actually uses, so leave every level collapsed by default.

## 4. Dashboard

One dashboard, fixed size 1200 by 1400, tiled, in this order: the two trend sheets
across the top, the two complaint-type bars in the middle, the Pareto and the
drilldown at the bottom.

Add three dashboard filters applied to all sheets using this data source: `Borough`,
`Channel`, and `MONTH(Created Month)`. Use `Complaint Type` from the Pareto sheet as
a filter action on the drilldown so clicking a bar drills into it.

Title: `NYC Sanitation 311 service desk`. Subtitle, as a text object:
`SLA target is the prior year's median close time for that complaint type, so 50 percent means this year matched last year. Source: NYC Open Data, 311 Service Requests (erm2-nwe9).`

## 5. Publish

**Server > Tableau Public > Save to Tableau Public As**, name it
`NYC Sanitation 311 service desk`. Copy the published URL into the top of the repo
README, replacing the placeholder line.

## 6. If you want the row-level data instead

The committed cube cannot answer questions below month grain. Run
`python src/download.py && python src/build_kpis.py` and point Tableau at
`data/tableau/fact_requests_rowlevel.csv` instead, which is one row per request.
It is gitignored because it is about 40 MB. Every field in the cube exists there,
plus `created_date`, `closed_date`, `hours_to_close` and `incident_zip`.
