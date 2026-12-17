import datetime
import re
import unittest

from tests.fake_api import FakeTransport, page_of
from wcl_daily import store
from wcl_daily.api import Client
from wcl_daily.snapshot import day_window, run_snapshot


class DayWindowTest(unittest.TestCase):
    def test_window(self):
        cases = [
            (datetime.date(2024, 1, 1), 1704067200000, 1704153600000),
            (datetime.date(2024, 2, 29), 1709164800000, 1709251200000),
            (datetime.date(2024, 12, 31), 1735603200000, 1735689600000),
        ]
        for date, start, end in cases:
            with self.subTest(date):
                self.assertEqual(day_window(date), (start, end))


def two_pages(q):
    page = page_of(q)
    spec = re.search(r'specName:"(\w+)"', q).group(1)
    rows = [{"name": f"{spec}-p{page}-{i}", "amount": 100 * page + i, "duration": 1, "startTime": 1,
             "report": {"code": "R", "fightID": i}, "server": {"name": "S", "region": "US"}} for i in range(3)]
    return rows, page < 2


class RunSnapshotTest(unittest.TestCase):
    def test_rerun_converges(self):
        conn = store.connect(":memory:")
        client = Client("id", "secret", transport=FakeTransport(rankings=two_pages), sleep=lambda s: None)
        counts = []
        for _ in range(2):
            run_snapshot(client, conn, 53, [5, 4], datetime.date(2024, 1, 1))
            counts.append([conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("parses", "spec_daily", "encounters", "zones")])
        # 2 difficulties x 2 encounters x (Havoc dps, Holy dps, Holy hps) x 6 rows; spec_daily adds a zone-wide row per job.
        self.assertEqual(counts[0], [2 * 2 * 3 * 6, 2 * (2 + 1) * 3, 2, 1])
        self.assertEqual(counts[0], counts[1])


if __name__ == "__main__":
    unittest.main()
