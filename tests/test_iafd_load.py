"""IAFD follows IMDb when TMDB has no match, Classic Porn only. Run: python tests/test_iafd_load.py
Uses a temp DB and fixtures; no network, no images."""
import json, os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures")
TMP = tempfile.mkdtemp(); os.environ["FILMTAGGER_DB"] = os.path.join(TMP, "test.db"); sys.path.insert(0, ROOT)
import db, iafdload, imdbload, afdbload, app as A

SEARCH_HTML = open(os.path.join(FIX, "iafd_search_rockin.html"), encoding="utf-8").read()
TITLE_HTML = open(os.path.join(FIX, "iafd_title_rockin_1987.html"), encoding="utf-8").read()
CF_HTML = open(os.path.join(FIX, "iafd_cloudflare_403.html"), encoding="utf-8").read()
SUGGEST_JSON = open(os.path.join(FIX, "imdb_suggestion_tt0393653.json"), encoding="utf-8").read()
CHALLENGE_HTML = open(os.path.join(FIX, "imdb_waf_challenge_tt0393653.html"), encoding="utf-8").read()


def fake_tmdb(path, key, **p):
    if path.startswith("find/"):
        return {"movie_results": [], "tv_results": []}
    return {}


def fake_imdb(url):
    if "suggestion" in url:
        return SUGGEST_JSON
    return {"status": 202, "body": CHALLENGE_HTML}


def fake_iafd(url):
    if "results.asp" in url:
        return SEARCH_HTML
    if "2e9abc3c-3d21-4557-9f90-a95f3184f3ed" in url:
        return TITLE_HTML
    return {"status": 404, "body": ""}


def fake_iafd_blocked(url):
    return {"status": 403, "body": CF_HTML}


class IafdLoad(unittest.TestCase):
    def setUp(self):
        self._tmdb, self._after = A.tmdb, A.after_movie_apply
        self._imdb, self._iafd, self._afdb = imdbload.fetch_url, iafdload.fetch_url, afdbload.fetch_url
        A.tmdb = fake_tmdb
        self.renames = []
        A.after_movie_apply = lambda c, fid: (self.renames.append(fid), None)[1] or (None, None)
        imdbload.fetch_url = fake_imdb
        iafdload.fetch_url = fake_iafd
        afdbload.fetch_url = lambda url, data=None, timeout=20: {"status": 200, "body": "<html><title>adult film database</title><div>Title Results</div></html>"}
        c = db.connect(); db.set_setting(c, "tmdb_key", "test")
        self.fid = c.execute(
            "INSERT INTO films(title,year,runtime,director,cast_,mpaa,imdb_id,edited_fields,added_at,updated_at)"
            " VALUES('Rockin'' Erotica',1987,81,'','','X','tt0393653',?,?,?)",
            (json.dumps(["imdb_id", "mpaa"]), time.time(), time.time())).lastrowid
        c.execute("INSERT INTO files(film_id,path) VALUES(?,?)",
                  (self.fid, "D:\\Classic Porn\\X (%s)\\film.mp4" % self.fid))
        c.commit(); c.close()
        self.cl = A.app.test_client()

    def tearDown(self):
        A.tmdb, A.after_movie_apply = self._tmdb, self._after
        imdbload.fetch_url, iafdload.fetch_url, afdbload.fetch_url = self._imdb, self._iafd, self._afdb

    def film(self):
        return self.cl.get(f"/api/films/{self.fid}").get_json()

    def post(self, body=None, status=200):
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json=body or {"imdb_id": "tt0393653"})
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r.get_json()

    def test_classic_porn_dry_run_fills_blanks_and_merges_cast(self):
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb+iafd")
        self.assertEqual(j["iafd_status"], "ok")
        self.assertEqual(j["via"], "imdb_suggest")
        # IMDb suggestion: title, year, release_date, two names; IAFD adds the rest + studio
        self.assertEqual(j["fields"]["title"], "Rockin' Erotica")
        self.assertEqual(j["fields"]["year"], 1987)
        self.assertEqual(j["fields"]["release_date"], "1987")
        self.assertEqual(j["fields"]["studio"], "Essex Video / Electric Hollywood")
        self.assertIn("Bunny Bleu", j["fields"]["cast_"])
        self.assertIn("Hyapatia Lee", j["fields"]["cast_"])
        self.assertIn("Ron Jeremy", j["fields"]["cast_"])
        self.assertIn("Kimberly Carson", j["fields"]["cast_"])
        self.assertNotIn("runtime", j["fields"])  # already 81; IAFD's 75 must not overwrite
        self.assertNotIn("director", j["fields"])  # IAFD has No Data
        self.assertIn("imdb_id", j["kept"])
        f = self.film()
        self.assertEqual(f["runtime"], 81)
        self.assertEqual(f["studio"], None)  # dry_run
        self.assertEqual(f["cast_"] or "", "")
        self.assertEqual(self.renames, [])

    def test_apply_writes_blanks_only(self):
        j = self.post({"imdb_id": "tt0393653"})
        f = self.film()
        self.assertEqual(f["title"], "Rockin' Erotica")
        self.assertEqual(f["year"], 1987)
        self.assertEqual(f["release_date"], "1987")
        self.assertEqual(f["runtime"], 81)
        self.assertEqual(f["director"] or "", "")
        self.assertEqual(f["studio"], "Essex Video / Electric Hollywood")
        self.assertEqual(f["mpaa"], "X")
        self.assertEqual(f["imdb_id"], "tt0393653")
        names = f["cast_"]
        self.assertTrue(names.startswith("Bunny Bleu"))
        self.assertIn("Kimberly Carson", names)
        self.assertIn("Nina Hartley", names)
        # first two from IMDb kept at the front, no duplicates
        self.assertEqual(names.count("Bunny Bleu"), 1)
        self.assertFalse(f.get("tmdb_id"))
        self.assertEqual(self.renames, [])

    def test_uncertain_year_does_not_fill_iafd(self):
        c = db.connect()
        c.execute("UPDATE films SET year=1990 WHERE id=?", (self.fid,)); c.commit(); c.close()
        # IMDb suggestion still has 1987, which IAFD will use as the query year — that's a match.
        # Force the query year by also making IMDb return nothing useful... actually suggestion has 1987.
        # Instead, patch IMDb to fail completely so lookup uses stored year 1990.
        imdbload.fetch_url = lambda url: {"status": 202, "body": CHALLENGE_HTML}
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j.get("iafd_status"), "uncertain")
        self.assertEqual(len(j.get("iafd_candidates") or []), 2)
        self.assertIn("1987", j["iafd_note"] and j["iafd_note"] or "")
        self.assertNotIn("studio", j.get("fields") or {})
        self.assertEqual(self.film()["studio"], None)

    def test_not_classic_porn_skips_iafd(self):
        c = db.connect()
        c.execute("UPDATE files SET path=? WHERE film_id=?", ("D:\\Movies\\X (%s)\\film.mkv" % self.fid, self.fid))
        c.commit(); c.close()
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertNotIn("iafd_status", j)
        self.assertNotIn("studio", j.get("fields") or {})

    def test_iafd_blocked_after_imdb_keeps_imdb_and_reports(self):
        iafdload.fetch_url = fake_iafd_blocked
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertEqual(j["iafd_status"], "blocked")
        self.assertIn("403", j["iafd_note"])
        self.assertIn("Bunny Bleu", j["fields"]["cast_"])  # IMDb names still used
        self.assertNotIn("studio", j.get("fields") or {})
        self.assertEqual(self.film()["title"], "Rockin' Erotica")  # dry_run

    def test_iafd_blocked_without_imdb_is_error(self):
        imdbload.fetch_url = lambda url: {"status": 202, "body": CHALLENGE_HTML}
        iafdload.fetch_url = fake_iafd_blocked
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"imdb_id": "tt0393653"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("IAFD blocked", r.get_json()["error"])


class IafdParse(unittest.TestCase):
    def test_search_and_year_match(self):
        cands = iafdload.parse_search(SEARCH_HTML)
        self.assertEqual([c["year"] for c in cands], [1987, 1997])
        pick, st = iafdload.pick_match(cands, "Rockin' Erotica", 1987)
        self.assertEqual(st, "ok")
        self.assertEqual(pick["year"], 1987)
        _, st = iafdload.pick_match(cands, "Rockin' Erotica", None)
        self.assertEqual(st, "uncertain")
        _, st = iafdload.pick_match(cands, "Rockin' Erotica", 1990)
        self.assertEqual(st, "uncertain")

    def test_title_page_skips_no_data_and_has_no_poster(self):
        d = iafdload.parse_title(TITLE_HTML)
        self.assertEqual(d["runtime"], 75)
        self.assertIsNone(d["director"])
        self.assertNotIn("poster", d)
        self.assertIn("Nina Hartley", d["cast_"])

    def test_403_is_blocked(self):
        self.assertTrue(iafdload.is_blocked({"status": 403, "body": CF_HTML}))
        self.assertFalse(iafdload.is_blocked({"status": 200, "body": SEARCH_HTML}))


if __name__ == "__main__":
    unittest.main()
