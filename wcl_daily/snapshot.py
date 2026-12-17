"""Fetch one day of rankings for a zone and store raw parses plus the per-spec summary."""
import datetime
import sys

from wcl_daily import store

# The site ranks DPS specs by dps and healers by hps; we keep both for healers.
HEALERS = {
    ("Druid", "Restoration"), ("Shaman", "Restoration"), ("Priest", "Holy"), ("Priest", "Discipline"),
    ("Paladin", "Holy"), ("Monk", "Mistweaver"), ("Evoker", "Preservation"),
}
METRICS = {"dps": lambda cls, spec: True, "hps": lambda cls, spec: (cls, spec) in HEALERS}


def day_window(date):
    """[00:00, 24:00) of a UTC date, in epoch milliseconds."""
    start = datetime.datetime.combine(date, datetime.time(), tzinfo=datetime.timezone.utc)
    end = start + datetime.timedelta(days=1)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def run_snapshot(client, conn, zone_id, difficulties, date, encounter_ids=None):
    """Returns the list of (difficulty, encounter, metric, class, spec) that hit the page cap."""
    from_ms, to_ms = day_window(date)
    snapshot_date = date.isoformat()
    zone = client.query("worldData { zone(id:%d) { name encounters { id name } } }" % zone_id)["worldData"]["zone"]
    encounters = zone["encounters"]
    store.save_zone(conn, zone_id, zone["name"], encounters)
    if encounter_ids:
        encounters = [e for e in encounters if e["id"] in encounter_ids]
    classes = client.query("gameData { classes { slug specs { slug } } }")["gameData"]["classes"]
    jobs = [(m, c["slug"], s["slug"]) for m, wants in METRICS.items() for c in classes for s in c["specs"] if wants(c["slug"], s["slug"])]
    truncated = []
    for difficulty in difficulties:
        for enc in encounters:
            rows = 0
            for metric, cls, spec in jobs:
                rankings, cut = client.character_rankings(enc["id"], difficulty, metric, cls, spec, from_ms, to_ms)
                store.save_parses(conn, snapshot_date, zone_id, difficulty, enc["id"], metric, cls, spec, rankings, cut)
                rows += len(rankings)
                if cut:
                    truncated.append((difficulty, enc["id"], metric, cls, spec))
                    print(f"  TRUNCATED at page 20: difficulty {difficulty} {enc['name']} {metric} {cls} {spec}", file=sys.stderr)
            print(f"{snapshot_date} difficulty {difficulty} {enc['name']}: {rows} rankings, {client.calls} calls so far", file=sys.stderr)
        store.recompute_spec_daily(conn, snapshot_date, zone_id, difficulty)
    return truncated
