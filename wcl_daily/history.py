"""One committed JSON file per zone and day: the site's only input, so CI can start from an empty database."""
import json
from pathlib import Path

COLUMNS = ["difficulty", "encounter", "metric", "class", "spec", "parses", "p50", "p75", "p95", "max", "truncated"]


def day_document(conn, zone_id, snapshot_date):
    row = conn.execute("SELECT name FROM zones WHERE zone_id = ?", (zone_id,)).fetchone()
    if row is None:
        raise ValueError(f"zone {zone_id} has no stored name; run the snapshot first")
    encounters = conn.execute("SELECT encounter_id, name FROM encounters WHERE zone_id = ? ORDER BY encounter_id", (zone_id,))
    rows = conn.execute(
        """SELECT difficulty, encounter_id, metric, class, spec, parses, p50, p75, p95, max_amount, truncated
           FROM spec_daily WHERE zone_id = ? AND snapshot_date = ?
           ORDER BY difficulty DESC, encounter_id, metric, class, spec""",
        (zone_id, snapshot_date),
    )
    return {
        "zone": {"id": zone_id, "name": row[0]},
        "date": snapshot_date,
        "encounters": {str(i): name for i, name in encounters},
        "columns": COLUMNS,
        "rows": [list(r[:6]) + [round(v) for v in r[6:10]] + [r[10]] for r in rows],
    }


def write_day(conn, zone_id, snapshot_date, root):
    path = Path(root) / f"zone-{zone_id}" / f"{snapshot_date}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(day_document(conn, zone_id, snapshot_date), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return path
