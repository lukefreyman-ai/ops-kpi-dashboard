# Walkthrough

Written so the project can be explained out loud without opening the code. Each step
says what was done, why, and what came out of it.

## The one-paragraph version

New York City publishes every 311 service request it receives. I took
363,392 of them from the Sanitation Department over the
12 months to
2026-12-01 and built the three measures an operations manager
actually runs on: are we hitting turnaround, does the work stay done, and is the
queue growing. The desk met last year's pace on 48.1% of requests,
22.8% of closed work came back within 30 days at the same
address, and the backlog never recovered from one snowstorm in January. Four
complaint-type and borough combinations account for 26.6% of all breaches,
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
24 requests, 685,148 rows, four minutes.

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
20 of 26 complaint types had
enough baseline volume to earn a measured target.

The cost of that choice is that it is a relative measure, so I report a flat
three-day target next to it as the absolute read:
68.9% of requests closed inside three days.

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

Overall the rate is 22.8%. The interesting part is the spread:
Dead Animal is 3.3 percent
and Vendor Enforcement is 66.3%.

## Step 4: backlog

For every day in the window, count requests created on or before that day that were
not yet closed. That gives the open queue at the end of each day. Then take
everything still open at the as-of date and bucket it by age.

The backlog chart is the one that tells the story on its own. It starts at
5,107, spikes to 23,024 on 2026-01-30
during the January snow, and settles at 9,569, which is higher
than it started, nine months later.

## Step 5: find the root cause, not just the number

A dashboard that says "attainment is 48.1%" is useless to the
person who has to fix it. So every measure is cut by complaint type, then descriptor,
then borough, then community board, then intake channel.

The cut that matters is the Pareto: rank every complaint-type and borough pair by how
many breaches it produced. 11 of
129 pairs produce half of them. That turns "we are missing half
our targets" into a list of 11 things to go and look at.

## Step 6: get it into Tableau without shipping a 40 MB file

Tableau Public can read a CSV directly, but a row-level extract of
363,392 requests is about 40 MB, which does not belong in a
git repository.

So the committed extract is a cube: one row per month, complaint type, descriptor,
borough, community board and channel, carrying counts rather than rates.
48,168 rows, 5 MB, and it supports every drilldown in the dashboard.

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

**Why is attainment only 48.1%? That looks terrible.**
It is a relative measure. 50 percent is last year's pace by construction, so
48.1% means the desk is slightly slower than last year, not that it
fails half its commitments. On the absolute three-day measure it is
68.9%.

**Is the repeat rate really quality, or is it just how cities work?**
Both, which is why the spread matters more than the level. Dead Animal at
3.3 percent and Vendor
Enforcement at 66.3% are the same city and the same residents. The
difference is the work.

**What would you do first with this?**
Audit Vendor Enforcement closures. A 0.3 hour median close with
a 66.3% repeat rate is the clearest signal in the data that a
closure code is being used to clear a queue rather than record a result.

**What is the weakest part?**
The target. It is derived from the data it measures, which makes it an index rather
than a commitment. I would replace it with the city's published service levels if I
could get them as data.
