import argparse
import datetime
import os
import sys
import time
from pathlib import Path

from wcl_daily import history, site, store
from wcl_daily.api import Client
from wcl_daily.snapshot import run_snapshot

ROOT = Path(__file__).resolve().parent.parent


def load_env(path):
    """Fill os.environ from KEY=VALUE lines without overriding variables already set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip().removeprefix("export ").strip(), value.strip().strip("'\""))


def main(argv=None):
    yesterday = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)
    p = argparse.ArgumentParser(prog="wcl_daily")
    p.add_argument("--db", default=str(ROOT / "data" / "wcl.sqlite"))
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="fetch one UTC day of rankings")
    run.add_argument("--zone", type=int, default=53)
    run.add_argument("--difficulty", type=int, nargs="+", default=[5, 4, 3])
    run.add_argument("--date", type=datetime.date.fromisoformat, default=yesterday)
    run.add_argument("--encounter", type=int, nargs="+", help="limit to these encounter ids")
    exp = sub.add_parser("export", help="write spec_daily as CSV to stdout")
    exp.add_argument("--zone", type=int, default=53)
    hist = sub.add_parser("history", help="write one day of spec_daily to history/zone-<id>/<date>.json")
    hist.add_argument("--zone", type=int, default=53)
    hist.add_argument("--date", type=datetime.date.fromisoformat, default=yesterday)
    hist.add_argument("--out", default=str(ROOT / "history"))
    web = sub.add_parser("site", help="build the static site from history/")
    web.add_argument("--history", default=str(ROOT / "history"))
    web.add_argument("--out", default=str(ROOT / "site"))
    args = p.parse_args(argv)

    if args.cmd == "site":
        site.build(args.history, args.out)
        return 0

    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    conn = store.connect(args.db)
    if args.cmd == "export":
        store.export_csv(conn, args.zone, sys.stdout)
        return 0
    if args.cmd == "history":
        print(history.write_day(conn, args.zone, args.date.isoformat(), args.out), file=sys.stderr)
        return 0

    load_env(ROOT / ".env")
    client = Client(os.environ["WARCRAFT_LOGS_CLIENT_ID"], os.environ["WARCRAFT_LOGS_CLIENT_SECRET"])
    started = time.monotonic()
    first = client.query("worldData { zone(id:%d) { name } }" % args.zone)
    spent_before = client.rate["pointsSpentThisHour"]
    truncated = run_snapshot(client, conn, args.zone, args.difficulty, args.date, args.encounter)
    spent = client.rate["pointsSpentThisHour"] - spent_before
    print(f"done: {first['worldData']['zone']['name']} {args.date} difficulties {args.difficulty}, "
          f"{client.calls} calls, ~{spent:.1f} points (negative if the hour reset), "
          f"{len(truncated)} truncated, {time.monotonic() - started:.0f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
