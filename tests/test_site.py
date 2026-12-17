import json
import tempfile
import unittest
from pathlib import Path

from wcl_daily import history, site

COLS = history.COLUMNS


def day(date, rows, encounters):
    return {"zone": {"id": 53, "name": "Abyss"}, "date": date, "encounters": encounters, "columns": COLS, "rows": rows}


# The 16th sorts after the 15th even though it is written first; Fire has no parses on the 16th.
DAYS = [
    day("2024-01-16", [
        [3, 0, "dps", "Mage", "Frost", 4, 1, 110, 3, 4, 0],
    ], {"1": "Boss One", "2": "Boss Two"}),
    day("2024-01-15", [
        [3, 0, "dps", "Mage", "Fire", 2, 1, 200, 3, 4, 1],
        [3, 0, "dps", "Mage", "Frost", 3, 1, 100, 3, 4, 0],
    ], {"1": "Boss One"}),
]


class BuildTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        hist, self.out = Path(tmp.name, "history"), Path(tmp.name, "site")
        for doc in DAYS:
            site.write_json(hist / "zone-53" / f"{doc['date']}.json", doc)
        site.build(hist, self.out)

    def read(self, rel):
        return json.loads((self.out / rel).read_text(encoding="utf-8"))

    def test_trends(self):
        t = self.read("data/zone-53/trends.json")
        self.assertEqual(t["dates"], ["2024-01-15", "2024-01-16"])
        self.assertEqual(t["encounters"], {"1": "Boss One", "2": "Boss Two"})
        got = {(s["difficulty"], s["encounter"], s["metric"], s["class"], s["spec"]): s["points"] for s in t["series"]}
        cases = [
            ((3, 0, "dps", "Mage", "Fire"), [["2024-01-15", 200, 2]]),
            ((3, 0, "dps", "Mage", "Frost"), [["2024-01-15", 100, 3], ["2024-01-16", 110, 4]]),
        ]
        self.assertEqual(set(got), {k for k, _ in cases})
        for key, points in cases:
            with self.subTest(key):
                self.assertEqual(got[key], points)

    def test_index_and_copies(self):
        self.assertEqual(self.read("data/index.json"),
                         {"zones": [{"id": 53, "name": "Abyss", "dates": ["2024-01-15", "2024-01-16"]}]})
        self.assertEqual(self.read("data/zone-53/2024-01-15.json"), DAYS[1])
        for name in ("index.html", "app.js", "style.css"):
            with self.subTest(name):
                self.assertTrue((self.out / name).is_file())


if __name__ == "__main__":
    unittest.main()
