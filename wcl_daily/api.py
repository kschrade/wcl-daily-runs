"""Warcraft Logs v2 GraphQL client: auth, retries, rate-limit pacing, ranking pages."""
import base64
import json
import sys
import time
import urllib.error
import urllib.request

TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
API_URL = "https://www.warcraftlogs.com/api/v2/client"
MAX_PAGE = 20
RATE_FIELDS = "rateLimitData { limitPerHour pointsSpentThisHour pointsResetIn }"


class WclError(Exception):
    pass


def http_post(url, data, headers):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Client:
    def __init__(self, client_id, client_secret, transport=http_post, sleep=time.sleep, margin=100, retries=5):
        self._basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self._transport = transport
        self._sleep = sleep
        self._margin = margin
        self._retries = retries
        self._token = None
        self.calls = 0
        self.rate = None  # last rateLimitData seen; piggybacks on every query so pacing costs no extra calls

    def _fetch_token(self):
        status, body = self._transport(
            TOKEN_URL,
            b"grant_type=client_credentials",
            {"Authorization": "Basic " + self._basic, "Content-Type": "application/x-www-form-urlencoded"},
        )
        if status != 200:
            raise WclError(f"token request failed with HTTP {status}")
        return json.loads(body)["access_token"]

    def _gate(self):
        r = self.rate
        if r and r["pointsSpentThisHour"] >= r["limitPerHour"] - self._margin:
            wait = r["pointsResetIn"] + 5
            print(f"rate limit: {r['pointsSpentThisHour']:.0f}/{r['limitPerHour']} points spent, sleeping {wait}s", file=sys.stderr)
            self._sleep(wait)
            self.rate = None

    def query(self, fields):
        """Run `{ <fields> rateLimitData {...} }` and return its data dict."""
        self._gate()
        body = json.dumps({"query": "{ %s %s }" % (fields, RATE_FIELDS)}).encode()
        for attempt in range(self._retries):
            if self._token is None:
                self._token = self._fetch_token()
            status, raw = self._transport(
                API_URL, body, {"Authorization": "Bearer " + self._token, "Content-Type": "application/json"}
            )
            self.calls += 1
            if status == 401:
                self._token = None
                continue
            if status == 429 or status >= 500:
                wait = 5 * 2**attempt
                print(f"HTTP {status}, retrying in {wait}s", file=sys.stderr)
                self._sleep(wait)
                continue
            if status != 200:
                raise WclError(f"HTTP {status}: {raw[:200]!r}")
            payload = json.loads(raw)
            if payload.get("errors"):
                raise WclError(f"GraphQL errors: {payload['errors']}")
            data = payload["data"]
            self.rate = data.get("rateLimitData") or self.rate
            return data
        raise WclError(f"gave up after {self._retries} attempts")

    def character_rankings(self, encounter_id, difficulty, metric, class_slug, spec_slug, from_ms, to_ms):
        """Return (rankings, truncated). truncated means page 20 still had more rows."""
        rows = []
        for page in range(1, MAX_PAGE + 1):
            data = self.query(
                "worldData { encounter(id:%d) { characterRankings(difficulty:%d, metric:%s, className:%s, specName:%s, page:%d, filter:%s) } }"
                % (encounter_id, difficulty, metric, json.dumps(class_slug), json.dumps(spec_slug), page, json.dumps(f"date.{from_ms}.{to_ms}"))
            )
            result = data["worldData"]["encounter"]["characterRankings"]
            if "error" in result:
                raise WclError(f"characterRankings error: {result['error']}")
            rows.extend(result["rankings"])
            if not result["hasMorePages"]:
                return rows, False
        return rows, True
