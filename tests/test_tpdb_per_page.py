"""ThePornDB rejects per_page above 25 with HTTP 422. Insights must still load every scene.
Run: python tests/test_tpdb_per_page.py   or   pytest tests/test_tpdb_per_page.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolated DB for the person-page tests
_TMP = tempfile.mkdtemp()
os.environ.setdefault("FILMTAGGER_DB", os.path.join(_TMP, "films.db"))


def _http_422(url="https://api.theporndb.net/x", body=None):
    raw = body if isinstance(body, (bytes, bytearray)) else (
        body or json.dumps({
            "message": "The per page field must not be greater than 25.",
            "errors": {"per_page": ["The per page field must not be greater than 25."]},
        })
    )
    if isinstance(raw, str):
        raw = raw.encode()
    return urllib.error.HTTPError(url, 422, "Unprocessable Entity", hdrs=None, fp=io.BytesIO(raw))


class PerPageHelpers(unittest.TestCase):
    def test_cap_and_parse(self):
        import tpdb
        self.assertEqual(tpdb.TPDB_MAX_PER_PAGE, 25)
        self.assertEqual(tpdb.cap_per_page(100), 25)
        self.assertEqual(tpdb.cap_per_page(0), 1)
        self.assertEqual(tpdb.cap_per_page("25"), 25)
        self.assertEqual(tpdb.per_page_limit_from_422(
            b'{"message":"The per page field must not be greater than 25.","errors":{"per_page":["The per page field must not be greater than 25."]}}'
        ), 25)
        self.assertIsNone(tpdb.per_page_limit_from_422(b'{"message":"nope"}'))

    def test_call_caps_per_page_before_request(self):
        import tpdb
        seen = {}

        class Resp:
            def read(self):
                return b'{"data":[],"meta":{"per_page":25,"total":0,"last_page":0}}'
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            return Resp()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            j = tpdb.call("/performers/x/scenes", "tok", per_page=100, page=1)
        self.assertIn("per_page=25", seen["url"])
        self.assertNotIn("per_page=100", seen["url"])
        self.assertEqual((j.get("meta") or {}).get("per_page"), 25)

    def test_call_retries_422_with_parsed_limit(self):
        import tpdb
        # Start with a high cap so the first request can send 40, then the 422 lowers it.
        orig = tpdb.TPDB_MAX_PER_PAGE
        tpdb.TPDB_MAX_PER_PAGE = 40
        urls = []

        class Resp:
            def read(self):
                return b'{"data":[{"id":"a"}],"meta":{"per_page":10,"total":1,"last_page":1}}'
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            urls.append(req.full_url)
            if "per_page=40" in req.full_url or "per_page=25" in req.full_url:
                raise _http_422(req.full_url, json.dumps({
                    "message": "The per page field must not be greater than 10.",
                    "errors": {"per_page": ["The per page field must not be greater than 10."]},
                }))
            return Resp()

        try:
            with mock.patch("urllib.request.urlopen", fake_urlopen):
                j = tpdb.call("/performers/x/scenes", "tok", per_page=40, page=1)
            self.assertTrue(any("per_page=10" in u for u in urls), urls)
            self.assertEqual(len(j.get("data") or []), 1)
            self.assertEqual(tpdb.TPDB_MAX_PER_PAGE, 10)
        finally:
            tpdb.TPDB_MAX_PER_PAGE = orig


class InsightsLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import db, app, people
        people.TPDB_PAGE_SLEEP = False
        cls._sleep = time.sleep
        time.sleep = lambda s: None
        c = db.connect()
        db.set_setting(c, "tpdb_key", "t")
        db.set_setting(c, "scene_roots", [r"D:\S"])
        c.execute("INSERT INTO films(id,title,kind,cast_,release_date) VALUES(1,'Owned','scene','Casey Star','2020-01-01')")
        c.commit()
        cls.app = app
        cls.people = people
        cls.db = db

    @classmethod
    def tearDownClass(cls):
        time.sleep = cls._sleep

    def setUp(self):
        import tpdb
        self.tpdb = tpdb
        self.tpdb.TPDB_MAX_PER_PAGE = 25

    def _client_and_pid(self):
        cl = self.app.app.test_client()
        pid = cl.get("/api/person/lookup?name=Casey Star").json["id"]
        c = self.db.connect()
        c.execute(
            "UPDATE people SET tpdb_scenes_json=NULL, tpdb_scenes_at=NULL, tpdb_scenes_total=NULL, "
            "tpdb_movies_total=NULL, tpdb_performer_id=NULL WHERE id=?",
            (pid,),
        )
        c.commit()
        return cl, pid

    def _wait(self, cl, pid, pred, loops=200):
        j = None
        for _ in range(loops):
            j = cl.get(f"/api/person/{pid}").json
            if pred(j):
                return j
            self._sleep(0.01)
        raise AssertionError(
            "timeout",
            {k: j.get(k) for k in ("scenes_loading", "scenes_error", "scenes_tpdb_total", "scenes_total")} if j else None,
            "scenes",
            len(j.get("scenes") or []) if j else None,
        )

    def test_load_succeeds_when_api_rejects_per_page_above_25(self):
        N, PER = 80, 25
        calls = []

        def tp(path, tok, **k):
            if path == "/performers":
                return {"data": [{"id": "cs", "name": "Casey Star", "extras": {}, "aliases": []}]}
            if path.endswith("/movies"):
                # same catalogue as scenes (current ThePornDB behaviour)
                p = int(k.get("page") or 1)
                pp = int(k.get("per_page") or PER)
                if pp > 25:
                    calls.append(("movies", p, pp, "422"))
                    raise _http_422()
                ids = range((p - 1) * PER, min(p * PER, N))
                calls.append(("movies", p, pp, "200"))
                return {
                    "data": [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "type": "Scene", "site": {"name": "S"}} for i in ids],
                    "meta": {"total": N, "last_page": (N + PER - 1) // PER, "current_page": p, "per_page": pp},
                }
            if path.endswith("/scenes"):
                p = int(k.get("page") or 1)
                pp = int(k.get("per_page") or PER)
                if pp > 25:
                    calls.append(("scenes", p, pp, "422"))
                    raise _http_422()
                ids = range((p - 1) * PER, min(p * PER, N))
                calls.append(("scenes", p, pp, "200"))
                return {
                    "data": [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "type": "Scene", "site": {"name": "S"}} for i in ids],
                    "meta": {"total": N, "last_page": (N + PER - 1) // PER, "current_page": p, "per_page": pp},
                }
            return {"data": {"id": "cs", "name": "Casey Star", "aliases": [], "extras": {}}}

        # start_scene_load uses call_retry(..., tries=1). People also uses call_retry for profile.
        # If a test double still asked for 100, the 422 would fire — the loader must request 25.
        self.tpdb.call_retry = tp
        cl, pid = self._client_and_pid()
        j = self._wait(
            cl,
            pid,
            lambda x: not x.get("scenes_loading") and not x.get("scenes_error") and len([z for z in (x.get("scenes") or []) if not z.get("film_id")]) == N,
        )
        self.assertIsNone(j.get("scenes_error"), j.get("scenes_error"))
        sc = [x for x in j["scenes"] if not x.get("film_id")]
        self.assertEqual(len(sc), N)
        self.assertEqual(j.get("scenes_tpdb_total"), N)
        # No 422s, no request above 25, movies alias must not be walked past page 1
        self.assertFalse(any(c[3] == "422" or c[2] > 25 for c in calls), calls)
        movie_pages = [c[1] for c in calls if c[0] == "movies"]
        self.assertEqual(movie_pages, [1], calls)
        scene_pages = [c[1] for c in calls if c[0] == "scenes"]
        self.assertEqual(sorted(set(scene_pages)), [1, 2, 3, 4], calls)

    def test_retry_after_422_cache_completes(self):
        """A partial cache left by the old per_page=100 422 is finished by Retry."""
        N, PER = 80, 25
        calls = []

        def tp(path, tok, **k):
            if path == "/performers":
                return {"data": [{"id": "cs", "name": "Casey Star", "extras": {}, "aliases": []}]}
            if path.endswith("/movies"):
                p = int(k.get("page") or 1)
                pp = int(k.get("per_page") or PER)
                if pp > 25:
                    raise _http_422()
                calls.append(("movies", p, pp))
                ids = range((p - 1) * PER, min(p * PER, N))
                return {
                    "data": [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "type": "Scene", "site": {"name": "S"}} for i in ids],
                    "meta": {"total": N, "last_page": (N + PER - 1) // PER, "current_page": p, "per_page": pp},
                }
            if path.endswith("/scenes"):
                p = int(k.get("page") or 1)
                pp = int(k.get("per_page") or PER)
                if pp > 25:
                    raise _http_422()
                calls.append(("scenes", p, pp))
                ids = range((p - 1) * PER, min(p * PER, N))
                return {
                    "data": [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "type": "Scene", "site": {"name": "S"}} for i in ids],
                    "meta": {"total": N, "last_page": (N + PER - 1) // PER, "current_page": p, "per_page": pp},
                }
            return {"data": {"id": "cs", "name": "Casey Star", "aliases": [], "extras": {}}}

        self.tpdb.call_retry = tp
        cl, pid = self._client_and_pid()
        # Pretend the old loader saved the first 50 (two 25-page-equivalents) and stalled with HTTP 422
        c = self.db.connect()
        partial = [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "kind": "scene", "site": {"name": "S"}} for i in range(50)]
        c.execute(
            "UPDATE people SET tpdb_performer_id=?, tpdb_scenes_json=?, tpdb_scenes_at=0, tpdb_scenes_total=?, tpdb_movies_total=NULL WHERE id=?",
            ("cs", json.dumps(partial), N, pid),
        )
        c.commit()
        j = cl.get(f"/api/person/{pid}?scenes_retry=1").json
        j = self._wait(
            cl,
            pid,
            lambda x: not x.get("scenes_loading") and not x.get("scenes_error") and len([z for z in (x.get("scenes") or []) if not z.get("film_id")]) == N,
        )
        self.assertIsNone(j.get("scenes_error"))
        sc = [x for x in j["scenes"] if not x.get("film_id")]
        self.assertEqual(len(sc), N)
        # Resume should start at page 3, not re-fetch everything
        scene_pages = [c[1] for c in calls if c[0] == "scenes"]
        self.assertTrue(scene_pages and min(scene_pages) >= 3, calls)

    def test_movies_alias_does_not_double_count_when_cache_has_holes(self):
        """Movies returns the same Scene list; a few ids missing from a partial cache
        must not start a second 21-page crawl or double the total."""
        N, PER = 80, 25
        calls = []

        def tp(path, tok, **k):
            if path == "/performers":
                return {"data": [{"id": "cs", "name": "Casey Star", "extras": {}, "aliases": []}]}
            p = int(k.get("page") or 1)
            pp = int(k.get("per_page") or PER)
            ids = list(range((p - 1) * PER, min(p * PER, N)))
            data = [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "type": "Scene", "site": {"name": "S"}} for i in ids]
            meta = {"total": N, "last_page": (N + PER - 1) // PER, "current_page": p, "per_page": pp}
            if path.endswith("/movies"):
                calls.append(("movies", p, pp))
                return {"data": data, "meta": meta}
            if path.endswith("/scenes"):
                calls.append(("scenes", p, pp))
                return {"data": data, "meta": meta}
            return {"data": {"id": "cs", "name": "Casey Star", "aliases": [], "extras": {}}}

        self.tpdb.call_retry = tp
        cl, pid = self._client_and_pid()
        # Cache is missing 8 early ids (as if an older 100-per-page fetch was short)
        partial = [{"id": f"s{i:04d}", "title": f"Scene {i}", "date": "2020-01-01", "kind": "scene", "site": {"name": "S"}} for i in range(8, 72)]
        # leftover from a previous movies-alias crawl
        for i in range(8, 14):
            partial[i - 8]["kind"] = "movie"
        c = self.db.connect()
        c.execute(
            "UPDATE people SET tpdb_performer_id=?, tpdb_scenes_json=?, tpdb_scenes_at=0, tpdb_scenes_total=?, tpdb_movies_total=NULL WHERE id=?",
            ("cs", json.dumps(partial), N, pid),
        )
        c.commit()
        j = cl.get(f"/api/person/{pid}?scenes_retry=1").json
        j = self._wait(
            cl,
            pid,
            lambda x: not x.get("scenes_loading") and not x.get("scenes_error") and (x.get("scenes_tpdb_total") == N),
        )
        self.assertIsNone(j.get("scenes_error"), j.get("scenes_error"))
        self.assertEqual(j.get("scenes_tpdb_total"), N)
        movie_pages = [c[1] for c in calls if c[0] == "movies"]
        self.assertEqual(movie_pages, [1], calls)
        sc = [x for x in j["scenes"] if not x.get("film_id")]
        self.assertGreaterEqual(len(sc), 64)


if __name__ == "__main__":
    unittest.main()
