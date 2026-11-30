"""AFDB follows IAFD when TMDB has no match, Classic Porn only. Run: python tests/test_afdb_load.py
Uses a temp DB and fixtures; no network, no images."""
import json, os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures")
TMP = tempfile.mkdtemp(); os.environ["FILMTAGGER_DB"] = os.path.join(TMP, "test.db"); sys.path.insert(0, ROOT)
import db, iafdload, imdbload, afdbload, app as A

SEARCH_HTML = open(os.path.join(FIX, "afdb_search_rockin.html"), encoding="utf-8").read()
SEARCH_TWO = open(os.path.join(FIX, "afdb_search_two_years.html"), encoding="utf-8").read()
TITLE_HTML = open(os.path.join(FIX, "afdb_title_rockin_1987.html"), encoding="utf-8").read()
CF_HTML = open(os.path.join(FIX, "afdb_cloudflare_403.html"), encoding="utf-8").read()
IAFD_SEARCH = open(os.path.join(FIX, "iafd_search_rockin.html"), encoding="utf-8").read()
IAFD_TITLE = open(os.path.join(FIX, "iafd_title_rockin_1987.html"), encoding="utf-8").read()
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
        return IAFD_SEARCH
    if "2e9abc3c-3d21-4557-9f90-a95f3184f3ed" in url:
        return IAFD_TITLE
    return {"status": 404, "body": ""}


def fake_iafd_none(url):
    return {"status": 200, "body": "<html><table id='titleresult'></table></html>"}


def fake_afdb(url, data=None, timeout=20):
    if data or "lookup.cfm" in (url or ""):
        return SEARCH_HTML
    if "27575" in (url or ""):
        return TITLE_HTML
    return {"status": 404, "body": ""}


def fake_afdb_two(url, data=None, timeout=20):
    if data or "lookup.cfm" in (url or ""):
        return SEARCH_TWO
    return {"status": 404, "body": ""}


def fake_afdb_blocked(url, data=None, timeout=20):
    return {"status": 403, "body": CF_HTML}


class AfdbLoad(unittest.TestCase):
    def setUp(self):
        self._tmdb, self._after = A.tmdb, A.after_movie_apply
        self._imdb, self._iafd, self._afdb = imdbload.fetch_url, iafdload.fetch_url, afdbload.fetch_url
        A.tmdb = fake_tmdb
        self.renames = []
        A.after_movie_apply = lambda c, fid: (self.renames.append(fid), None)[1] or (None, None)
        imdbload.fetch_url = fake_imdb
        iafdload.fetch_url = fake_iafd
        afdbload.fetch_url = fake_afdb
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

    def test_dry_run_iafd_fills_first_afdb_adds_nothing_new(self):
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb+iafd")
        self.assertEqual(j["iafd_status"], "ok")
        self.assertEqual(j["afdb_status"], "ok")
        self.assertEqual(j["fields"]["studio"], "Essex Video / Electric Hollywood")
        self.assertNotIn("runtime", j["fields"])
        self.assertEqual(j["field_sources"]["studio"], "iafd")
        self.assertEqual(j["field_sources"]["title"], "imdb")
        self.assertIn("imdb", j["field_sources"]["cast_"])
        self.assertIn("iafd", j["field_sources"]["cast_"])
        self.assertNotIn("afdb", j["field_sources"]["studio"])
        self.assertNotIn("afdb", (j["field_sources"].get("cast_") or ""))
        self.assertIn("nothing new", (j.get("afdb_note") or "").lower())
        self.assertEqual(self.film()["studio"], None)
        self.assertEqual(self.renames, [])

    def test_afdb_fills_when_iafd_has_no_match(self):
        iafdload.fetch_url = fake_iafd_none
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb+afdb")
        self.assertEqual(j["iafd_status"], "none")
        self.assertEqual(j["afdb_status"], "ok")
        self.assertEqual(j["fields"]["studio"], "Essex Home Video")
        self.assertIn("Hyapatia Lee", j["fields"]["cast_"])
        self.assertIn("Ron Jeremy", j["fields"]["cast_"])
        self.assertNotIn("runtime", j["fields"])  # already 81; AFDB's 74 must not overwrite
        self.assertEqual(j["field_sources"]["studio"], "afdb")
        self.assertIn("afdb", j["field_sources"]["cast_"])
        self.assertIn("imdb", j["field_sources"]["cast_"])
        f = self.film()
        self.assertEqual(f["studio"], None)
        self.assertEqual(self.renames, [])

    def test_apply_writes_afdb_blanks_when_iafd_misses(self):
        iafdload.fetch_url = fake_iafd_none
        self.post({"imdb_id": "tt0393653"})
        f = self.film()
        self.assertEqual(f["studio"], "Essex Home Video")
        self.assertEqual(f["runtime"], 81)
        self.assertEqual(f["director"] or "", "")
        self.assertEqual(f["mpaa"], "X")
        self.assertIn("Bunny Bleu", f["cast_"])
        self.assertIn("Ron Jeremy", f["cast_"])
        self.assertEqual(f["cast_"].count("Bunny Bleu"), 1)
        self.assertFalse(f.get("tmdb_id"))
        self.assertEqual(self.renames, [])

    def test_uncertain_year_does_not_fill_afdb(self):
        iafdload.fetch_url = fake_iafd_none
        afdbload.fetch_url = fake_afdb_two
        c = db.connect()
        c.execute("UPDATE films SET year=1990 WHERE id=?", (self.fid,)); c.commit(); c.close()
        imdbload.fetch_url = lambda url: {"status": 202, "body": CHALLENGE_HTML}
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j.get("afdb_status"), "uncertain")
        self.assertEqual(len(j.get("afdb_candidates") or []), 2)
        self.assertNotIn("studio", j.get("fields") or {})
        self.assertEqual(self.film()["studio"], None)

    def test_not_classic_porn_skips_afdb(self):
        c = db.connect()
        c.execute("UPDATE files SET path=? WHERE film_id=?", ("D:\\Movies\\X (%s)\\film.mkv" % self.fid, self.fid))
        c.commit(); c.close()
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertNotIn("afdb_status", j)
        self.assertNotIn("studio", j.get("fields") or {})

    def test_afdb_blocked_after_imdb_keeps_imdb_and_reports(self):
        iafdload.fetch_url = fake_iafd_none
        afdbload.fetch_url = fake_afdb_blocked
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertEqual(j["afdb_status"], "blocked")
        self.assertIn("403", j["afdb_note"])
        self.assertIn("Bunny Bleu", j["fields"]["cast_"])
        self.assertNotIn("studio", j.get("fields") or {})


class AfdbParse(unittest.TestCase):
    def test_search_and_year_match(self):
        cands = afdbload.parse_search(SEARCH_HTML)
        self.assertEqual([c["year"] for c in cands], [1987])
        self.assertEqual(cands[0]["studio"], "Essex Home Video")
        pick, st = afdbload.pick_match(cands, "Rockin' Erotica", 1987)
        self.assertEqual(st, "ok")
        two = afdbload.parse_search(SEARCH_TWO)
        self.assertEqual([c["year"] for c in two], [1987, 1997])
        _, st = afdbload.pick_match(two, "Rockin' Erotica", 1987)
        self.assertEqual(st, "ok")
        _, st = afdbload.pick_match(two, "Rockin' Erotica", None)
        self.assertEqual(st, "uncertain")
        _, st = afdbload.pick_match(two, "Rockin' Erotica", 1990)
        self.assertEqual(st, "uncertain")

    def test_title_page_skips_unknown_and_related_and_has_no_poster(self):
        d = afdbload.parse_title(TITLE_HTML)
        self.assertEqual(d["title"], "Rockin' Erotica")
        self.assertEqual(d["runtime"], 74)
        self.assertIsNone(d["director"])
        self.assertEqual(d["studio"], "Essex Home Video")
        self.assertNotIn("poster", d)
        self.assertIn("Nina Hartley", d["cast_"])
        self.assertIn("Ron Jeremy", d["cast_"])
        self.assertNotIn("Dixie Ray", d["cast_"] or "")

    def test_403_is_blocked_but_title_page_captcha_form_is_not(self):
        self.assertTrue(afdbload.is_blocked({"status": 403, "body": CF_HTML}))
        self.assertFalse(afdbload.is_blocked({"status": 200, "body": TITLE_HTML}))
        self.assertFalse(afdbload.is_blocked({"status": 200, "body": SEARCH_HTML}))


if __name__ == "__main__":
    unittest.main()
