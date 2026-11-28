Full name: Your Full Name
Email: your.email@example.com
Video: link to be added
Run: `python checker.py PATH_TO_DATA_PACK`

# Ridgeline weather network checker

Reads the data pack and writes `flags.csv` into the folder you run it from. It needs Python 3.9 or newer and no extra libraries. On the 8-station pack it takes under a minute.

## Files

| File | What it is |
|---|---|
| `checker.py` | The one command. Runs the checks in order |
| `qc/` | The checks. All thresholds are in `qc/config.py` |
| `flags.csv` | Output for the given pack (22 rows) |
| `report.html` | Two-page report for the coordinator, prints on A4 |
| `DECISIONS.md` | The visit, my least certain call, AI mistakes, scaling, solar noon |
| `tools/s04_chart.py` | Redraws the chart in the report: `python tools/s04_chart.py PACK` |
| `tests/` | `python -m unittest discover tests` (14 tests on a made-up pack) |
| `ai_logs/` | Record of the AI-assisted work, including what went wrong |

The data pack is not in this repository.

## How it works

The main idea: weather changes all the time, but the **difference between a healthy sensor and its neighbours** stays about the same. Most checks look for that difference changing. The order matters: clocks are fixed first so stations line up, and values already rejected are hidden from later comparisons.

| Check | What it does | Action |
|---|---|---|
| Clock | Logger time against GPS time. Splits the record where the offset changes and finds the row where it happens | correct |
| Clock from sunlight | Only for stations without GPS: how far must its sunshine be shifted to match the others? | correct |
| Position | Median GPS position and height against `stations.csv` | correct / exclude |
| Repeats | Same time twice: identical rows are de-duplicated, conflicting rows excluded | correct / exclude |
| Gaps and blanks | One hour or more missing, or empty values | exclude |
| Impossible values | Physical limits, including the -40 and 85 error codes and humidity above 100.5% | exclude |
| Spikes | One reading far from both neighbours | exclude |
| Frozen sensor | Identical values far longer than seen naturally | exclude |
| Stuck humidity | Near 100% for 12 h or more while the others are dry | exclude |
| Pressure step | A jump between two readings against every other station that is still there two days later | correct |
| Pressure offset | With no step, a large sea-level mismatch over the whole record | exclude |
| Wind scale | Lasting change in wind against the network; matched to unit factors (3.6 etc.) | correct / exclude |
| Temperature step | Whole-day gap to the network moves by 4 °C and stays | exclude |
| Warm in sunshine | Sunny-hour gap rises while the night gap does not | exclude |
| Blocked rain gauge | Nothing recorded while others collect 15 mm on two or more days, plus any sudden release | exclude |
| Rain with none nearby | 5 mm in ten minutes while the others are dry | exclude |
| Night sunlight, dim sensor | Light with the sun well down, or under 60% of the network for 5 days | exclude |
| Cold fall, warm wind | Odd but real weather, marked so nobody deletes it | keep |

Volunteer notes are only quoted in the `note` column as supporting evidence. No flag is ever created from them.

## Assumptions

- `start_utc` and `end_utc` are true UTC. For the station with the wrong clock, the note also gives the logger stamps.
- When a pressure or wind relationship changes, the side that agrees better with the network is taken as correct.
- A repeated identical day is "correct" (keep one copy), not "exclude".
- For the warm-in-sunshine fault the row covers whole days, but only daytime values are affected. The note says so.
- One row per separate episode, so single bad readings get their own rows.

## What I did not get to, and known weak points

- Tuned on one pack and one made-up pack. The thresholds may need changes for another climate or season.
- A fault present from the first day (a sensor that was always 2 °C warm) will mostly not be seen, because most checks look for change.
- Only one wind-scale change and one sunshine-bias onset are found per station.
- Several rules assume roughly 10-minute data.
- Wind direction is only checked for impossible or frozen values, not for a vane mounted at the wrong angle.
- Slow sensor drift in pressure or humidity has no dedicated check.
- Every station is compared with every other one. That is fine for 8 and too slow and unfair for hundreds (see `DECISIONS.md`).
