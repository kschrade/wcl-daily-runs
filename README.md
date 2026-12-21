# wcl-daily-runs

A daily snapshot of Warcraft Logs character rankings for one raid zone, stored in SQLite so you can graph per-spec trends over time.

Live site: https://kschrade.github.io/wcl-daily-runs/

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
python3 -m wcl_daily history --date 2026-12-01  # write history/zone-53/2026-12-01.json
python3 -m wcl_daily site                        # build site/ from history/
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
- `zones`: zone names, for labeling the site.

## History and the site

`history/zone-<id>/<date>.json` holds one day of `spec_daily` with encounter names, amounts rounded to integers. It is committed and is the only thing that persists between scheduled runs, because each day's summary needs only that day's parses. Rerunning `history` for a day writes a byte-identical file.

`site` reads nothing but `history/`. It copies `web/` (plain HTML, CSS and JS, with Chart.js from jsDelivr) and the day files into `site/`, and writes `data/index.json` plus `data/zone-<id>/trends.json`. To preview it:

```
python3 -m wcl_daily site && python3 -m http.server -d site 8000
```

The page has three views: a ranking of specs by p75 for one day, p75 by day, and parse counts by day. Each filters by difficulty, boss and metric, and the URL holds the current selection, so links can be shared.

## Publishing with GitHub Actions

`.github/workflows/daily.yml` runs at 06:00 UTC, or by hand with an optional date. It fetches yesterday (UTC), writes the history file, commits it to main if it changed, then builds the site and deploys it to GitHub Pages. One-time setup:

1. Add the repository secrets `WARCRAFT_LOGS_CLIENT_ID` and `WARCRAFT_LOGS_CLIENT_SECRET` (Settings > Secrets and variables > Actions).
2. Set Settings > Pages > Source to "GitHub Actions".
3. On GitHub Free, Pages only works for public repositories. Private repositories need Pro, Team or Enterprise.

To backfill a missed day, run the workflow by hand with that date.

To set the secrets from your local `.env`, load it in the same command. Each shell starts without it, and `gh secret set` happily stores an empty value, which then fails with `token request failed with HTTP 401`.

```
set -a; . ./.env; set +a; gh secret set WARCRAFT_LOGS_CLIENT_ID --body "$WARCRAFT_LOGS_CLIENT_ID" && gh secret set WARCRAFT_LOGS_CLIENT_SECRET --body "$WARCRAFT_LOGS_CLIENT_SECRET"
```

What to expect from a scheduled run (measured over 2026-12-17 to 2026-12-20):

- GitHub delays scheduled workflows under load. The 06:00 UTC run has actually started between 11:30 and 12:30 UTC.
- A full day takes about 2,300 API calls and 23 to 40 minutes. The free client's 3,600 points per hour runs out partway, so expect one pause of about 10 minutes while the budget resets.
- Each day adds a history file of about 100 KB. The bot commits to main every day, so `git pull` before committing locally.
- Logs for a day keep arriving after midnight UTC, so rerunning a day can raise its parse counts. The rerun replaces that day's file.

## Changing the zone

Zone IDs change with each raid tier. Find the new one with:

```
{ worldData { expansions { zones { id name } } } }
```

Then pass `--zone <id>` to `run`, `export` and `history`, and change `ZONE` in `.github/workflows/daily.yml`. Older zones stay on the site, since it shows every zone in `history/`. Encounters and specs are read from the API, so no other change is needed.

## Running daily without GitHub Actions

The workflow above is the main schedule. To run the job on your own machine instead, use cron (`crontab -e`), at 06:00 local time:

```
0 6 * * * cd /path/to/wcl-daily-runs && /usr/bin/python3 -m wcl_daily run >> data/run.log 2>&1
```

A Mac that is asleep at the scheduled time skips the cron run. Fill the gap afterwards with `--date YYYY-MM-DD` for each missed day. launchd (`~/Library/LaunchAgents` with `StartCalendarInterval`) runs a missed job once the Mac wakes up, which avoids most gaps.
