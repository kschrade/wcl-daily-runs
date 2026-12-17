import unittest

from tests.fake_api import FakeTransport, page_of
from wcl_daily.api import Client, WclError


def client(transport, sleeps=None):
    return Client("id", "secret", transport=transport, sleep=(sleeps.append if sleeps is not None else lambda s: None))


class PagingTest(unittest.TestCase):
    def test_paging(self):
        cases = [
            # (name, last page with more rows, expected calls, expected truncated)
            ("single page", 1, 1, False),
            ("stops when hasMorePages false", 3, 3, False),
            ("truncated at page 20", 99, 20, True),
        ]
        for name, last, calls, truncated in cases:
            with self.subTest(name):
                t = FakeTransport(rankings=lambda q, last=last: ([{"page": page_of(q)}], page_of(q) < last))
                rows, trunc = client(t).character_rankings(1, 5, "dps", "DemonHunter", "Havoc", 0, 1)
                self.assertEqual(len(t.queries), calls)
                self.assertEqual(len(rows), calls)
                self.assertEqual(trunc, truncated)

    def test_error_payload_raises(self):
        t = FakeTransport(error="The maximum page value supported by the API is 20.")
        with self.assertRaises(WclError):
            client(t).character_rankings(1, 5, "dps", "DemonHunter", "Havoc", 0, 1)


class RateGateTest(unittest.TestCase):
    def test_gate(self):
        cases = [
            # (name, points spent, expected sleeps)
            ("far from cap", 100, []),
            ("near cap sleeps until reset", 3550, [1005]),
        ]
        for name, spent, expected in cases:
            with self.subTest(name):
                sleeps = []
                t = FakeTransport(rate={"limitPerHour": 3600, "pointsSpentThisHour": spent, "pointsResetIn": 1000})
                c = client(t, sleeps)
                c.query("worldData { zone(id:1) { name } }")
                self.assertEqual(sleeps, [])  # nothing known before the first call
                c.query("worldData { zone(id:1) { name } }")
                self.assertEqual(sleeps, expected)


class RetryTest(unittest.TestCase):
    def test_retries_then_succeeds(self):
        cases = [("429", [429]), ("5xx twice", [502, 503]), ("401 refreshes token", [401])]
        for name, statuses in cases:
            with self.subTest(name):
                t = FakeTransport(statuses=statuses)
                data = client(t).query("worldData { zone(id:1) { name } }")
                self.assertEqual(data["worldData"]["zone"]["name"], "Z")

    def test_gives_up(self):
        with self.assertRaises(WclError):
            client(FakeTransport(statuses=[500] * 5)).query("worldData { zone(id:1) { name } }")


if __name__ == "__main__":
    unittest.main()
