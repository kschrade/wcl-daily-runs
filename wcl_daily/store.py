"""SQLite storage: raw parses, per-spec daily summaries, encounter names."""
import csv
import sqlite3
import statistics
from collections import defaultdict

SCHEMA = """
CREATE TABLE IF NOT EXISTS parses (
    snapshot_date TEXT NOT NULL, zone_id INTEGER NOT NULL, difficulty INTEGER NOT NULL,
    encounter_id INTEGER NOT NULL, metric TEXT NOT NULL, class TEXT NOT NULL, spec TEXT NOT NULL,
    name TEXT NOT NULL, server TEXT NOT NULL, region TEXT NOT NULL, amount REAL NOT NULL, duration INTEGER,
    start_time INTEGER, report_code TEXT NOT NULL, fight_id INTEGER NOT NULL, bracket_data REAL,
    UNIQUE (zone_id, difficulty, encounter_id, metric, report_code, fight_id, name, server)
);
CREATE INDEX IF NOT EXISTS parses_snapshot ON parses (snapshot_date, zone_id, difficulty);
CREATE TABLE IF NOT EXISTS spec_daily (
    snapshot_date TEXT NOT NULL, zone_id INTEGER NOT NULL, difficulty INTEGER NOT NULL,
    encounter_id INTEGER NOT NULL, metric TEXT NOT NULL, class TEXT NOT NULL, spec TEXT NOT NULL,
    parses INTEGER NOT NULL, p50 REAL, p75 REAL, p95 REAL, max_amount REAL, truncated INTEGER NOT NULL,
    PRIMARY KEY (snapshot_date, zone_id, difficulty, encounter_id, metric, class, spec)
);
CREATE TABLE IF NOT EXISTS zones (zone_id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS encounters (
    zone_id INTEGER NOT NULL, encounter_id INTEGER NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY (zone_id, encounter_id)
);
-- Persisted so spec_daily can be rebuilt from the database alone, even after a partial rerun.
CREATE TABLE IF NOT EXISTS truncations (
    snapshot_date TEXT NOT NULL, zone_id INTEGER NOT NULL, difficulty INTEGER NOT NULL,
    encounter_id INTEGER NOT NULL, metric TEXT NOT NULL, class TEXT NOT NULL, spec TEXT NOT NULL,
    PRIMARY KEY (snapshot_date, zone_id, difficulty, encounter_id, metric, class, spec)
);
"""


def connect(path):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def save_zone(conn, zone_id, name, encounters):
    with conn:
        conn.execute("INSERT OR REPLACE INTO zones VALUES (?, ?)", (zone_id, name))
        conn.executemany(
            "INSERT OR REPLACE INTO encounters VALUES (?, ?, ?)",
            [(zone_id, e["id"], e["name"]) for e in encounters],
        )


def save_parses(conn, snapshot_date, zone_id, difficulty, encounter_id, metric, class_slug, spec_slug, rankings, truncated):
    # Anonymous rankings have no server; NULL would never collide in the UNIQUE key, so reruns would duplicate them.
    rows = [
        (snapshot_date, zone_id, difficulty, encounter_id, metric, class_slug, spec_slug,
         r["name"], (r.get("server") or {}).get("name") or "", (r.get("server") or {}).get("region") or "",
         r["amount"], r.get("duration"), r.get("startTime"),
         r["report"]["code"], r["report"]["fightID"], r.get("bracketData"))
        for r in rankings
    ]
    with conn:
        conn.executemany("INSERT OR IGNORE INTO parses VALUES (%s)" % ",".join("?" * 16), rows)
        if truncated:
            conn.execute(
                "INSERT OR IGNORE INTO truncations VALUES (?, ?, ?, ?, ?, ?, ?)",
                (snapshot_date, zone_id, difficulty, encounter_id, metric, class_slug, spec_slug),
            )


def _percentiles(amounts):
    if len(amounts) == 1:
        return amounts * 3
    q = statistics.quantiles(amounts, n=100, method="inclusive")
    return q[49], q[74], q[94]


def recompute_spec_daily(conn, snapshot_date, zone_id, difficulty):
    """Rebuild spec_daily for one snapshot from parses; encounter_id 0 is the zone-wide row."""
    key = (snapshot_date, zone_id, difficulty)
    groups = defaultdict(list)
    for enc, metric, cls, spec, amount in conn.execute(
        "SELECT encounter_id, metric, class, spec, amount FROM parses WHERE snapshot_date=? AND zone_id=? AND difficulty=?", key
    ):
        groups[(enc, metric, cls, spec)].append(amount)
        groups[(0, metric, cls, spec)].append(amount)
    truncated = set(conn.execute(
        "SELECT encounter_id, metric, class, spec FROM truncations WHERE snapshot_date=? AND zone_id=? AND difficulty=?", key
    ))
    truncated |= {(0, m, c, s) for _, m, c, s in truncated}
    rows = []
    for (enc, metric, cls, spec), amounts in sorted(groups.items()):
        p50, p75, p95 = _percentiles(amounts)
        rows.append(key + (enc, metric, cls, spec, len(amounts), p50, p75, p95, max(amounts), int((enc, metric, cls, spec) in truncated)))
    with conn:
        conn.execute("DELETE FROM spec_daily WHERE snapshot_date=? AND zone_id=? AND difficulty=?", key)
        conn.executemany("INSERT INTO spec_daily VALUES (%s)" % ",".join("?" * 13), rows)


def export_csv(conn, zone_id, out):
    cur = conn.execute(
        """SELECT s.snapshot_date, s.zone_id, s.difficulty, s.encounter_id,
                  CASE WHEN s.encounter_id = 0 THEN 'All' ELSE e.name END AS encounter,
                  s.metric, s.class, s.spec, s.parses, s.p50, s.p75, s.p95, s.max_amount, s.truncated
           FROM spec_daily s LEFT JOIN encounters e ON e.zone_id = s.zone_id AND e.encounter_id = s.encounter_id
           WHERE s.zone_id = ?
           ORDER BY s.snapshot_date, s.difficulty DESC, s.encounter_id, s.metric, s.class, s.spec""",
        (zone_id,),
    )
    w = csv.writer(out)
    w.writerow([d[0] for d in cur.description])
    w.writerows(cur)
