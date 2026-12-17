# wcl-daily-runs

A daily snapshot of Warcraft Logs character rankings for one raid zone, stored in SQLite so you can graph per-spec trends over time.

Each run fetches one UTC day (00:00 to 24:00) of rankings for every encounter in the zone, for Mythic (5), Heroic (4) and Normal (3). It queries every class and spec separately, because an unsplit query hits the API's 20-page cap within a day. DPS specs are ranked by `dps`. Healer specs are ranked by `hps` and by `dps`.

It uses only the official v2 GraphQL API and the Python 3 standard library.

## Setup

Create an API client at https://www.warcraftlogs.com/api/clients and put its credentials in `.env` at the repo root. This file is gitignored.

```
WARCRAFT_LOGS_CLIENT_ID=...
WARCRAFT_LOGS_CLIENT_SECRET=...
```

Environment variables that are already set take precedence over `.env`.

## Commands

```
python3 -m wcl_daily run                         # zone 53, difficulties 5 4 3, yesterday (UTC)
python3 -m wcl_daily run --difficulty 3          # Normal only
python3 -m wcl_daily run --date 2026-12-01       # backfill a specific UTC day
python3 -m wcl_daily run --encounter 3470 3445   # limit to some encounter ids
python3 -m wcl_daily export --zone 53 > out.csv  # spec_daily as CSV
python3 -m unittest                              # tests
```

Progress goes to stderr. A free API client gets 3600 points per hour, and a full three-difficulty run costs well under that. If the budget runs low, the client sleeps until the hour resets and says so on stderr.

Reruns are safe. Raw rows are deduplicated, and the summary for a day is rebuilt from scratch on every run.

## Data

`data/wcl.sqlite` (gitignored) holds:

- `parses`: one row per ranking (character, amount, duration, report and fight).
- `spec_daily`: per snapshot date, difficulty, encounter, metric and spec, the parse count, p50, p75, p95 and max. `encounter_id = 0` is the zone-wide row. `truncated = 1` means the API's 20-page cap cut the data off, so the numbers cover only the top 2000 parses.
- `encounters`: encounter names for labeling graphs.
- `truncations`: the fetches that hit the page cap. `spec_daily.truncated` is derived from it.

## Changing the zone

Zone IDs change with each raid tier. Find the new one with:

```
{ worldData { expansions { zones { id name } } } }
```

Then pass `--zone <id>` to both `run` and `export`. Encounters and specs are read from the API, so no other change is needed.

## Running daily

cron (`crontab -e`), at 06:00 local time:

```
0 6 * * * cd /path/to/wcl-daily-runs && /usr/bin/python3 -m wcl_daily run >> data/run.log 2>&1
```

A Mac that is asleep at the scheduled time skips the cron run. Fill the gap afterwards with `--date YYYY-MM-DD` for each missed day. launchd (`~/Library/LaunchAgents` with `StartCalendarInterval`) runs a missed job once the Mac wakes up, which avoids most gaps.
