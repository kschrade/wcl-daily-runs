"""Build the static site from history/ alone: copy web/ and the day files, and derive per-zone trend series."""
import json
import shutil
from collections import defaultdict
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
KEY = ("difficulty", "encounter", "metric", "class", "spec")


def load_days(history_dir):
    """{zone_id: [day documents, oldest first]}"""
    zones = defaultdict(list)
    for path in Path(history_dir).glob("zone-*/*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        zones[doc["zone"]["id"]].append(doc)
    for days in zones.values():
        days.sort(key=lambda d: d["date"])
    return dict(zones)


def trends(days):
    """One series per KEY with [date, p75, parses] points; a spec with no parses on a day has no point that day."""
    series = defaultdict(list)
    encounters = {}
    for doc in days:
        encounters.update(doc["encounters"])
        for row in doc["rows"]:
            r = dict(zip(doc["columns"], row))
            series[tuple(r[k] for k in KEY)].append([doc["date"], r["p75"], r["parses"]])
    return {
        "zone": days[-1]["zone"],
        "dates": [d["date"] for d in days],
        "encounters": dict(sorted(encounters.items(), key=lambda kv: int(kv[0]))),
        "series": [dict(zip(KEY, k), points=points) for k, points in sorted(series.items())],
    }


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build(history_dir, out):
    out = Path(out)
    shutil.copytree(WEB, out, dirs_exist_ok=True)
    # Only data/ is ours to clear; out may hold anything else the caller put there.
    shutil.rmtree(out / "data", ignore_errors=True)
    index = []
    for zone_id, days in sorted(load_days(history_dir).items()):
        for doc in days:
            write_json(out / "data" / f"zone-{zone_id}" / f"{doc['date']}.json", doc)
        write_json(out / "data" / f"zone-{zone_id}" / "trends.json", trends(days))
        index.append({"id": zone_id, "name": days[-1]["zone"]["name"], "dates": [d["date"] for d in days]})
    write_json(out / "data" / "index.json", {"zones": index})
