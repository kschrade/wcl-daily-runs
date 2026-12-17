import json
import tempfile
import unittest

from tests.test_store import ranking
from wcl_daily import history, store


def seeded():
    conn = store.connect(":memory:")
    store.save_zone(conn, 53, "Abyss", [{"id": 2, "name": "Boss Two"}, {"id": 1, "name": "Boss One"}])
    store.save_parses(conn, "2024-01-01", 53, 3, 1, "dps", "Mage", "Fire",
                      [ranking("a", 10.4, 1), ranking("b", 20.6, 2)], False)
    store.save_parses(conn, "2024-01-01", 53, 5, 2, "hps", "Priest", "Holy", [ranking("c", 7.5, 3)], True)
    for difficulty in (3, 5):
        store.recompute_spec_daily(conn, "2024-01-01", 53, difficulty)
    return conn


class WriteDayTest(unittest.TestCase):
    def test_rewrite_is_byte_identical(self):
        conn = seeded()
        with tempfile.TemporaryDirectory() as d:
            path = history.write_day(conn, 53, "2024-01-01", d)
            first = path.read_bytes()
            history.write_day(conn, 53, "2024-01-01", d)
            self.assertEqual(path.read_bytes(), first)
            self.assertEqual(path.name, "2024-01-01.json")
            self.assertEqual(path.parent.name, "zone-53")

    def test_document(self):
        doc = history.day_document(seeded(), 53, "2024-01-01")
        self.assertEqual(doc["zone"], {"id": 53, "name": "Abyss"})
        self.assertEqual(list(doc["encounters"].items()), [("1", "Boss One"), ("2", "Boss Two")])
        # Mythic first, then by encounter (0 is zone-wide), metric, class, spec; amounts rounded half-to-even.
        expected = [
            [5, 0, "hps", "Priest", "Holy", 1, 8, 8, 8, 8, 1],
            [5, 2, "hps", "Priest", "Holy", 1, 8, 8, 8, 8, 1],
            [3, 0, "dps", "Mage", "Fire", 2, 16, 18, 20, 21, 0],
            [3, 1, "dps", "Mage", "Fire", 2, 16, 18, 20, 21, 0],
        ]
        self.assertEqual(doc["rows"], expected)
        for row in doc["rows"]:
            self.assertTrue(all(isinstance(v, int) for v in row[5:]), row)
        self.assertEqual(json.loads(json.dumps(doc)), doc)

    def test_unknown_zone(self):
        with self.assertRaises(ValueError):
            history.day_document(store.connect(":memory:"), 99, "2024-01-01")


if __name__ == "__main__":
    unittest.main()
