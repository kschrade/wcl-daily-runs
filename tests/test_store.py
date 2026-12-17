import unittest

from wcl_daily import store


def ranking(name, amount, fight):
    return {"name": name, "amount": amount, "duration": 1, "startTime": 1,
            "report": {"code": "R", "fightID": fight}, "server": {"name": "S", "region": "US"}}


class SpecDailyTest(unittest.TestCase):
    def setUp(self):
        self.conn = store.connect(":memory:")
        args = ("2024-01-01", 53, 5)
        store.save_parses(self.conn, *args, 1, "dps", "DemonHunter", "Havoc",
                          [ranking("a", 10, 1), ranking("b", 20, 1), ranking("c", 30, 1)], False)
        store.save_parses(self.conn, *args, 2, "dps", "DemonHunter", "Havoc",
                          [ranking("d", 40, 2), ranking("e", 50, 2)], True)
        store.save_parses(self.conn, *args, 1, "hps", "Priest", "Holy", [ranking("f", 7, 1)], False)
        store.recompute_spec_daily(self.conn, *args)

    def test_rows(self):
        rows = {r[0:4]: r[4:] for r in self.conn.execute(
            "SELECT encounter_id, metric, class, spec, parses, p50, p75, p95, max_amount, truncated FROM spec_daily")}
        # Inclusive linear interpolation: index (n-1)*p into the sorted amounts.
        expected = {
            (1, "dps", "DemonHunter", "Havoc"): (3, 20, 25, 29, 30, 0),
            (2, "dps", "DemonHunter", "Havoc"): (2, 45, 47.5, 49.5, 50, 1),
            (0, "dps", "DemonHunter", "Havoc"): (5, 30, 40, 48, 50, 1),
            (1, "hps", "Priest", "Holy"): (1, 7, 7, 7, 7, 0),
            (0, "hps", "Priest", "Holy"): (1, 7, 7, 7, 7, 0),
        }
        self.assertEqual(rows.keys(), expected.keys())
        for k, want in expected.items():
            with self.subTest(k):
                got = rows[k]
                self.assertEqual((got[0], got[4], got[5]), (want[0], want[4], want[5]))
                for g, w in zip(got[1:4], want[1:4]):
                    self.assertAlmostEqual(g, w)


class SaveParsesTest(unittest.TestCase):
    def test_resaving_is_idempotent(self):
        named = ranking("a", 10, 1)
        anonymous = {"name": "Anonymous", "amount": 5, "report": {"code": "a:x", "fightID": 2}, "server": None}
        for label, r in [("named", named), ("anonymous, no server", anonymous)]:
            with self.subTest(label):
                conn = store.connect(":memory:")
                for _ in range(2):
                    store.save_parses(conn, "2024-01-01", 53, 5, 1, "dps", "Mage", "Frost", [r], False)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM parses").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
