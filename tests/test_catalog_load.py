"""Classic Porn Load without an IMDb id: IAFD then AFDB by title, year and AKAs.
Run: python tests/test_catalog_load.py
Uses a temp DB and fixtures; no network, no images."""
import json, os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures")
TMP = tempfile.mkdtemp(); os.environ["FILMTAGGER_DB"] = os.path.join(TMP, "test.db"); sys.path.insert(0, ROOT)
import db, iafdload, imdbload, afdbload, app as A

SEC_SEARCH = open(os.path.join(FIX, "iafd_search_secretariat.html"), encoding="utf-8").read()
SEC_TITLE = open(os.path.join(FIX, "iafd_title_secretariat_1980.html"), encoding="utf-8").read()
FF_SEARCH = open(os.path.join(FIX, "iafd_search_french_flesh.html"), encoding="utf-8").read()
FF_TITLE = open(os.path.join(FIX, "iafd_title_french_flesh_1982.html"), encoding="utf-8").read()
AFDB_EMPTY = "<html><title>adult film database</title><div>Title Results</div></html>"


def fake_tmdb(path, key, **p):
    if path.startswith("find/"):
        return {"movie_results": [], "tv_results": []}
    return {}


def fake_iafd_secretariat(url):
    if "results.asp" in url:
        return SEC_SEARCH
    if "1c89434a-bde3-4562-9c8d-cbccfa6093a5" in url:
        return SEC_TITLE
    return {"status": 404, "body": ""}


def fake_iafd_french_flesh(url):
    if "results.asp" in url:
        return FF_SEARCH
    if "2b494ddb-cae1-4efe-aff9-b4285c269fee" in url:
        return FF_TITLE
    return {"status": 404, "body": ""}


def fake_afdb_empty(url, data=None, timeout=20):
    return {"status": 200, "body": AFDB_EMPTY}


class CatalogLoad(unittest.TestCase):
    def setUp(self):
        self._tmdb, self._after = A.tmdb, A.after_movie_apply
        self._imdb, self._iafd, self._afdb = imdbload.fetch_url, iafdload.fetch_url, afdbload.fetch_url
        A.tmdb = fake_tmdb
        self.renames = []
        A.after_movie_apply = lambda c, fid: (self.renames.append(fid), None)[1] or (None, None)
        imdbload.fetch_url = lambda url: {"status": 202, "body": "<html>Just a moment...</html>"}
        iafdload.fetch_url = fake_iafd_secretariat
        afdbload.fetch_url = fake_afdb_empty
        c = db.connect(); db.set_setting(c, "tmdb_key", "test")
        self.fid = c.execute(
            "INSERT INTO films(title,year,runtime,director,cast_,mpaa,edited_fields,added_at,updated_at)"
            " VALUES('Secrétariat privé',1980,68,'','','X',?,?,?)",
            (json.dumps(["mpaa"]), time.time(), time.time())).lastrowid
        c.execute("INSERT INTO files(film_id,path) VALUES(?,?)",
                  (self.fid, "D:\\Classic Porn\\Sec (%s)\\film.mp4" % self.fid))
        c.commit(); c.close()
        self.cl = A.app.test_client()

    def tearDown(self):
        A.tmdb, A.after_movie_apply = self._tmdb, self._after
        imdbload.fetch_url, iafdload.fetch_url, afdbload.fetch_url = self._imdb, self._iafd, self._afdb

    def film(self):
        return self.cl.get(f"/api/films/{self.fid}").get_json()

    def post(self, body=None, status=200):
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json=body if body is not None else {"dry_run": True})
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r.get_json()

    def test_no_imdb_id_dry_run_fills_iafd_blanks(self):
        j = self.post({"dry_run": True})
        self.assertEqual(j["source"], "iafd")
        self.assertEqual(j["iafd_status"], "ok")
        self.assertEqual(j["fields"]["director"], "Burd Tranbaree")
        self.assertEqual(j["fields"]["studio"], "Alpha France")
        self.assertIn("Dominique Saint Claire", j["fields"]["cast_"])
        self.assertEqual(j["fields"]["imdb_id"], "tt0081234")
        self.assertNotIn("runtime", j["fields"])  # already 68
        self.assertEqual(j["field_sources"]["director"], "iafd")
        self.assertEqual(j["field_sources"]["imdb_id"], "iafd")
        f = self.film()
        self.assertEqual(f["studio"], None)
        self.assertFalse(f.get("imdb_id"))
        self.assertEqual(self.renames, [])

    def test_no_imdb_id_apply_writes_and_does_not_rename(self):
        j = self.post({})
        f = self.film()
        self.assertEqual(f["director"], "Burd Tranbaree")
        self.assertEqual(f["studio"], "Alpha France")
        self.assertEqual(f["imdb_id"], "tt0081234")
        self.assertEqual(f["runtime"], 68)
        self.assertEqual(f["mpaa"], "X")
        self.assertIn("Richard Allan", f["cast_"])
        self.assertEqual(self.renames, [])
        self.assertEqual(j["source"], "iafd")

    def test_honnete_wrong_year_stays_uncertain(self):
        iafdload.fetch_url = fake_iafd_french_flesh
        c = db.connect()
        c.execute("UPDATE films SET title=?, year=? WHERE id=?",
                  ("Une Femme honnête", 1981, self.fid))
        c.commit(); c.close()
        j = self.post({"dry_run": True})
        self.assertEqual(j["iafd_status"], "uncertain")
        self.assertTrue(j.get("iafd_candidates"))
        self.assertEqual(j["iafd_candidates"][0]["title"], "French Flesh")
        self.assertEqual(j["iafd_candidates"][0]["year"], 1982)
        self.assertNotIn("director", j.get("fields") or {})
        self.assertNotIn("studio", j.get("fields") or {})
        self.assertEqual(self.film()["director"] or "", "")
        self.assertEqual(self.renames, [])

    def test_pick_candidate_applies_without_year_match(self):
        iafdload.fetch_url = fake_iafd_french_flesh
        c = db.connect()
        c.execute("UPDATE films SET title=?, year=? WHERE id=?",
                  ("Une Femme honnête", 1981, self.fid))
        c.commit(); c.close()
        url = "https://www.iafd.com/title.rme/id=2b494ddb-cae1-4efe-aff9-b4285c269fee"
        j = self.post({"dry_run": True, "pick": {"source": "iafd", "url": url}})
        self.assertEqual(j["source"], "iafd")
        self.assertEqual(j["fields"]["studio"], "Classic X")
        self.assertEqual(j["fields"]["director"], "Someone")
        self.assertEqual(self.film()["studio"], None)
        self.assertEqual(self.renames, [])

    def test_pick_rejects_foreign_url(self):
        r = self.cl.post(f"/api/films/{self.fid}/imdb",
                         json={"dry_run": True, "pick": {"source": "iafd", "url": "https://example.com/title"}})
        self.assertEqual(r.status_code, 400)

    def test_not_classic_porn_requires_imdb_id(self):
        c = db.connect()
        c.execute("UPDATE files SET path=? WHERE film_id=?",
                  ("D:\\Movies\\X (%s)\\film.mkv" % self.fid, self.fid))
        c.commit(); c.close()
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"dry_run": True})
        self.assertEqual(r.status_code, 400)
        self.assertIn("IMDb id", r.get_json()["error"])

    def test_existing_tmdb_id_skips_catalog_without_imdb(self):
        c = db.connect()
        c.execute("UPDATE films SET tmdb_id=12345 WHERE id=?", (self.fid,))
        c.commit(); c.close()
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"dry_run": True})
        self.assertEqual(r.status_code, 400)
        self.assertIn("TMDB", r.get_json()["error"])
        self.assertEqual(self.film()["studio"], None)

    def test_user_akas_finds_title_when_stored_title_differs(self):
        c = db.connect()
        c.execute("UPDATE films SET title=?, user_akas=? WHERE id=?",
                  ("Private Secretarial Services", "Secrétariat privé", self.fid))
        c.commit(); c.close()
        j = self.post({"dry_run": True})
        self.assertEqual(j["iafd_status"], "ok")
        self.assertEqual(j["fields"]["studio"], "Alpha France")


class CatalogParse(unittest.TestCase):
    def test_aka_parenthetical_wrong_year_is_uncertain(self):
        cands = iafdload.parse_search(FF_SEARCH)
        pick, st = iafdload.pick_match(cands, "Une Femme honnête", 1981)
        self.assertEqual(st, "uncertain")
        self.assertIsNone(pick)
        pick, st = iafdload.pick_match(cands, "Une Femme honnête", 1982)
        self.assertEqual(st, "ok")
        self.assertEqual(pick["title"], "French Flesh")

    def test_parse_iafd_imdb_link(self):
        d = iafdload.parse_title(SEC_TITLE)
        self.assertEqual(d["imdb_id"], "tt0081234")
        self.assertEqual(d["director"], "Burd Tranbaree")
        self.assertNotIn("poster", d)

    def test_query_titles_include_akas(self):
        qs = iafdload.query_titles("Secrétariat privé", akas="Private Secretarial Services")
        self.assertTrue(any(iafdload.title_key(q) == iafdload.title_key("Private Secretarial Services") for q in qs))


if __name__ == "__main__":
    unittest.main()
