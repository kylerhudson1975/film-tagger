"""IMDb Load: TMDB /find first, then IMDb HTML fallback. Run: python tests/test_imdb_load.py
Uses a temp DB and mocked TMDB/IMDb responses; no network."""
import io, json, os, sys, tempfile, time, unittest, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(); os.environ["FILMTAGGER_DB"] = os.path.join(TMP, "test.db"); sys.path.insert(0, ROOT)
import db, imdbload, app as A

MOVIE = {"id": 334728, "title": "Naughty Nanny Diaries", "original_title": "Naughty Nanny Diaries",
         "release_date": "2010-05-01", "runtime": 95, "overview": "TMDB plot", "poster_path": "/nanny.jpg",
         "genres": [{"id": 18, "name": "Drama"}],
         "credits": {"cast": [{"name": "TMDB Actor", "character": "The Nanny"}],
                     "crew": [{"job": "Director", "name": "TMDB Director"}]},
         "external_ids": {"imdb_id": "tt1111111"}}

TITLE_HTML = """<html><script type="application/ld+json">
{"@type":"Movie","name":"Eros e Tanatos","datePublished":"1995-06-15","duration":"PT1H14M",
 "director":[{"@type":"Person","name":"Mario Salieri"}],
 "actor":[{"@type":"Person","name":"Selen"},{"@type":"Person","name":"Christoph Clark"}],
 "image":"https://m.media-amazon.com/images/M/example.jpg"}
</script>
<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"aboveTheFoldData":{
 "id":"tt0275330","titleText":{"text":"Eros e Tanatos"},
 "releaseDate":{"year":1995,"month":6,"day":15},"runtime":{"seconds":4440},
 "principalCredits":[
  {"category":{"id":"director","text":"Director"},"credits":[{"name":{"nameText":{"text":"Mario Salieri"}}}]},
  {"category":{"id":"cast","text":"Stars"},"credits":[
    {"name":{"nameText":{"text":"Selen"}},"characters":[{"name":"Lead"}]},
    {"name":{"nameText":{"text":"Christoph Clark"}},"characters":[{"name":"Guest"}]}
  ]}
 ],
 "primaryImage":{"url":"https://m.media-amazon.com/images/M/example.jpg"}
}}}}</script></html>"""

CREDITS_HTML = """<html><script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"aboveTheFoldData":{
 "id":"tt0275330",
 "principalCredits":[{"category":{"id":"cast","text":"Cast"},"credits":[
    {"name":{"nameText":{"text":"Selen"}},"characters":[{"name":"Lead"}]},
    {"name":{"nameText":{"text":"Christoph Clark"}},"characters":[{"name":"Guest"}]}
 ]}]
}}}}</script></html>"""

FIX = os.path.join(HERE, "fixtures")
CHALLENGE_HTML = open(os.path.join(FIX, "imdb_waf_challenge_tt0393653.html"), encoding="utf-8").read()
OG_HTML = open(os.path.join(FIX, "imdb_og_only.html"), encoding="utf-8").read()
SUGGEST_JSON = open(os.path.join(FIX, "imdb_suggestion_tt0393653.json"), encoding="utf-8").read()

FIND_HITS = {"tt1111111", "tt0111111"}


def fake_tmdb(path, key, **p):
    if path.startswith("find/"):
        iid = path.split("/", 1)[1]
        if iid in FIND_HITS:
            return {"movie_results": [{"id": 334728, "title": "Naughty Nanny Diaries"}], "tv_results": []}
        return {"movie_results": [], "tv_results": []}
    if path.startswith("movie/334728"):
        return dict(MOVIE)
    return {}


def fake_fetch(url):
    if "fullcredits" in url:
        return CREDITS_HTML
    if "tt0275330" in url or "tt9999999" in url:
        return TITLE_HTML
    raise urllib.error.HTTPError(url, 404, "Not Found", None, io.BytesIO())


def fake_fetch_fail(url):
    raise urllib.error.HTTPError(url, 503, "Unavailable", None, io.BytesIO())


class ImdbLoad(unittest.TestCase):
    def setUp(self):
        self._tmdb, self._after, self._fetch = A.tmdb, A.after_movie_apply, imdbload.fetch_url
        A.tmdb = fake_tmdb
        self.renames = []
        def _after(c, fid):
            self.renames.append(fid)
            return None, None
        A.after_movie_apply = _after
        imdbload.fetch_url = fake_fetch
        c = db.connect(); db.set_setting(c, "tmdb_key", "test")
        self.fid = c.execute(
            "INSERT INTO films(title,year,rating,watched,notes,director,custom_poster,mpaa,storage,user_akas,edited_fields,added_at,updated_at)"
            " VALUES('Placeholder',1990,8,1,'my notes','My Director','custom.jpg','X','Shelf 3','Aka',?,?,?)",
            (json.dumps(["director", "mpaa", "custom_poster", "user_akas"]), time.time(), time.time())).lastrowid
        c.commit(); c.close()
        self.cl = A.app.test_client()

    def tearDown(self):
        A.tmdb, A.after_movie_apply, imdbload.fetch_url = self._tmdb, self._after, self._fetch

    def film(self):
        return self.cl.get(f"/api/films/{self.fid}").get_json()

    def post(self, body, status=200):
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json=body)
        self.assertEqual(r.status_code, status, r.get_data(as_text=True))
        return r.get_json()

    def test_tmdb_find_path_and_url_id(self):
        j = self.post({"imdb_id": "https://www.imdb.com/title/tt1111111/"})
        self.assertEqual(j["source"], "tmdb")
        f = self.film()
        self.assertEqual(f["title"], "Naughty Nanny Diaries")
        self.assertEqual(f["year"], 2010)
        self.assertEqual(f["runtime"], 95)
        self.assertEqual(f["tmdb_id"], 334728)
        self.assertEqual(f["imdb_id"], "tt1111111")
        self.assertEqual(f["director"], "My Director")  # hand-edited
        self.assertEqual(f["mpaa"], "X")
        self.assertEqual(f["custom_poster"], "custom.jpg")
        self.assertEqual(f["user_akas"], "Aka")
        self.assertEqual(f["notes"], "my notes")
        self.assertIn("director", j["kept"])
        self.assertIn("title", j["filled"])
        self.assertEqual(self.renames, [self.fid])  # same rename path as TMDB Load

    def test_tmdb_dry_run_does_not_write(self):
        j = self.post({"imdb_id": "tt1111111", "dry_run": True})
        self.assertEqual(j["source"], "tmdb")
        self.assertTrue(j["dry_run"])
        self.assertEqual(j["fields"]["title"], "Naughty Nanny Diaries")
        self.assertEqual(j["tmdb_id"], 334728)
        f = self.film()
        self.assertEqual(f["title"], "Placeholder")
        self.assertFalse(f.get("tmdb_id"))
        self.assertEqual(self.renames, [])

    def test_imdb_fallback_parses_page_and_keeps_edits(self):
        j = self.post({"imdb_id": "tt0275330"})
        self.assertEqual(j["source"], "imdb")
        f = self.film()
        self.assertEqual(f["title"], "Eros e Tanatos")
        self.assertEqual(f["year"], 1995)
        self.assertEqual(f["release_date"], "1995-06-15")
        self.assertEqual(f["runtime"], 74)
        self.assertEqual(f["director"], "My Director")  # locked
        self.assertIn("Selen", f["cast_"] or "")
        self.assertIn("Christoph Clark", f["cast_"] or "")
        roles = f.get("cast_roles") or {}
        self.assertEqual(roles.get("Selen"), "Lead")
        self.assertEqual(f["custom_poster"], "custom.jpg")
        # custom poster present: do not write a poster URL
        self.assertFalse(f.get("poster"))
        self.assertNotIn("poster", j["filled"])
        self.assertFalse(f.get("tmdb_id"))
        self.assertEqual(f["imdb_id"], "tt0275330")
        self.assertEqual(self.renames, [])  # IMDb-direct does not auto-rename
        self.assertIn("director", j["kept"])

    def test_imdb_fallback_dry_run(self):
        j = self.post({"imdb_id": "https://www.imdb.com/title/tt0275330/?ref_=fn", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertEqual(j["fields"]["title"], "Eros e Tanatos")
        self.assertEqual(j["fields"]["runtime"], 74)
        f = self.film()
        self.assertEqual(f["title"], "Placeholder")
        self.assertFalse(f.get("imdb_id"))
        self.assertEqual(self.renames, [])

    def test_keep_blocks_title(self):
        j = self.post({"imdb_id": "tt0275330", "keep": ["title"]})
        f = self.film()
        self.assertEqual(f["title"], "Placeholder")
        self.assertIn("title", j["kept"])
        self.assertEqual(f["year"], 1995)

    def test_scene_rejected(self):
        c = db.connect()
        sid = c.execute("INSERT INTO films(title,kind,added_at,updated_at) VALUES('A scene','scene',?,?)",
                        (time.time(), time.time())).lastrowid
        c.commit(); c.close()
        r = self.cl.post(f"/api/films/{sid}/imdb", json={"imdb_id": "tt1111111"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("ThePornDB", r.get_json()["error"])

    def test_bad_id(self):
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"imdb_id": "not-an-id"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("IMDb id", r.get_json()["error"])

    def test_imdb_http_error_message(self):
        imdbload.fetch_url = fake_fetch_fail
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"imdb_id": "tt0000001"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("IMDb", r.get_json()["error"])

    def test_missing_film(self):
        r = self.cl.post("/api/films/999999/imdb", json={"imdb_id": "tt1111111"})
        self.assertEqual(r.status_code, 404)


    def test_waf_challenge_uses_suggestion_fixture(self):
        def get(url):
            if "suggestion" in url:
                return SUGGEST_JSON
            return {"status": 202, "body": CHALLENGE_HTML}
        imdbload.fetch_url = get
        j = self.post({"imdb_id": "tt0393653"})
        self.assertEqual(j["source"], "imdb")
        self.assertEqual(j.get("via"), "imdb_suggest")
        f = self.film()
        self.assertEqual(f["title"], "Rockin' Erotica")
        self.assertEqual(f["year"], 1987)
        self.assertIn("Bunny Bleu", f["cast_"] or "")
        self.assertIn("Kimberly Carson", f["cast_"] or "")
        self.assertEqual(f["director"], "My Director")  # locked
        self.assertEqual(f["mpaa"], "X")
        self.assertEqual(f["custom_poster"], "custom.jpg")
        self.assertFalse(f.get("tmdb_id"))
        self.assertEqual(self.renames, [])

    def test_waf_challenge_without_suggestion_names_bot_check(self):
        def get(url):
            return {"status": 202, "body": CHALLENGE_HTML}
        imdbload.fetch_url = get
        r = self.cl.post(f"/api/films/{self.fid}/imdb", json={"imdb_id": "tt0393653"})
        self.assertEqual(r.status_code, 502)
        err = r.get_json()["error"]
        self.assertIn("bot check", err)
        self.assertNotIn("layout may have changed", err)
        self.assertEqual(self.film()["title"], "Placeholder")

    def test_og_meta_and_title_tag_when_json_ld_missing(self):
        def get(url):
            if "suggestion" in url:
                return "{}"
            if "fullcredits" in url:
                return {"status": 202, "body": CHALLENGE_HTML}
            return OG_HTML
        imdbload.fetch_url = get
        j = self.post({"imdb_id": "tt0393653", "dry_run": True})
        self.assertEqual(j["source"], "imdb")
        self.assertEqual(j["fields"]["title"], "Rockin' Erotica")
        self.assertEqual(j["fields"]["year"], 1987)
        self.assertNotIn("poster", j["fields"])  # custom_poster is locked
        self.assertEqual(self.film()["title"], "Placeholder")  # dry_run


class ImdbParse(unittest.TestCase):
    def test_duration(self):
        self.assertEqual(imdbload.parse_duration("PT1H14M"), 74)
        self.assertEqual(imdbload.parse_duration("PT94M"), 94)
        self.assertEqual(imdbload.parse_duration("PT1H"), 60)
        self.assertEqual(imdbload.parse_duration(4440), 74)  # seconds

    def test_parse_json_ld_and_next(self):
        d = imdbload.parse_imdb_html(TITLE_HTML, CREDITS_HTML, "tt0275330")
        self.assertEqual(d["title"], "Eros e Tanatos")
        self.assertEqual(d["year"], 1995)
        self.assertEqual(d["release_date"], "1995-06-15")
        self.assertEqual(d["runtime"], 74)
        self.assertEqual(d["director"], "Mario Salieri")
        self.assertIn("Selen", d["cast_"])
        self.assertEqual(d["cast_roles"].get("Selen"), "Lead")
        self.assertTrue(d["poster"].startswith("https://"))

    def test_accepts_url(self):
        self.assertEqual(__import__("imdbyears").parse_imdb_id("https://www.imdb.com/title/tt0275330/"), "tt0275330")
        self.assertEqual(__import__("imdbyears").parse_imdb_id("tt0275330"), "tt0275330")



class ImdbParseMore(unittest.TestCase):
    def test_challenge_fixture_detected(self):
        self.assertTrue(imdbload.is_challenge(CHALLENGE_HTML, 202))
        self.assertEqual(imdbload.page_kind({"status": 202, "body": CHALLENGE_HTML}), "challenged")

    def test_og_fixture(self):
        d = imdbload.parse_imdb_html(OG_HTML, None, "tt0393653")
        self.assertEqual(d["title"], "Rockin' Erotica")
        self.assertEqual(d["year"], 1987)

    def test_suggestion_fixture(self):
        d = imdbload.parse_suggestion(SUGGEST_JSON, "tt0393653")
        self.assertEqual(d["title"], "Rockin' Erotica")
        self.assertIn("Bunny Bleu", d["cast_"])
        self.assertIsNone(imdbload.parse_suggestion(SUGGEST_JSON, "tt0000001").get("title"))


if __name__ == "__main__":
    unittest.main()
