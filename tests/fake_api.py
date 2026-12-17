"""Fake HTTP transport that answers like the Warcraft Logs API."""
import json
import re

from wcl_daily import api


class FakeTransport:
    def __init__(self, rankings=None, rate=None, error=None, statuses=None):
        # rankings(query) -> (rows, hasMorePages); error -> characterRankings {"error": ...}
        self.rankings = rankings or (lambda q: ([], False))
        self.rate = rate or {"limitPerHour": 3600, "pointsSpentThisHour": 0, "pointsResetIn": 1000}
        self.error = error
        self.statuses = list(statuses or [])
        self.queries = []

    def __call__(self, url, data, headers):
        if url == api.TOKEN_URL:
            return 200, b'{"access_token": "t"}'
        if self.statuses:
            return self.statuses.pop(0), b""
        q = json.loads(data)["query"]
        self.queries.append(q)
        out = {"rateLimitData": self.rate}
        if "characterRankings" in q:
            if self.error:
                cr = {"error": self.error}
            else:
                rows, more = self.rankings(q)
                cr = {"page": int(re.search(r"page:(\d+)", q).group(1)), "hasMorePages": more, "count": len(rows), "rankings": rows}
            out["worldData"] = {"encounter": {"characterRankings": cr}}
        elif "zone(" in q:
            out["worldData"] = {"zone": {"name": "Z", "encounters": [{"id": 1, "name": "Boss One"}, {"id": 2, "name": "Boss Two"}]}}
        elif "classes" in q:
            out["gameData"] = {"classes": [
                {"slug": "DemonHunter", "specs": [{"slug": "Havoc"}]},
                {"slug": "Priest", "specs": [{"slug": "Holy"}]},
            ]}
        return 200, json.dumps({"data": out}).encode()


def page_of(q):
    return int(re.search(r"page:(\d+)", q).group(1))
