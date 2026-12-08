"""Favorites on films and scenes: migration, toggle endpoint (no Last-edited bump), ?fav=1 filter with library/search/sort,
dashboard counts per library, merge keeps a hearted duplicate's heart. Run: python -m pytest tests/test_film_favorites.py"""
import os, sys, tempfile, time, unittest, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, ROOT)
import db, app as A

class Favorites(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client(); self.c.execute("DELETE FROM films"); self.c.execute("DELETE FROM files"); self.c.commit(); A.DASH.clear()
    def mk(self, title, kind="movie", path=None, genre=None):
        fid = self.c.execute("INSERT INTO films(title,kind,primary_genre,updated_at,added_at) VALUES(?,?,?,?,?)", (title, kind, genre, 1000.0, time.time())).lastrowid
        if path: self.c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, path))
        self.c.commit(); return fid
    def ids(self, **q): return {f["title"] for f in self.cl.get("/api/films", query_string=q).get_json()["films"]}

    def test_columns_exist_and_default_zero(self):
        cols = {r[1] for r in self.c.execute("PRAGMA table_info(films)")}; self.assertTrue({"favorite", "favorite_at"} <= cols)
        a = self.mk("A"); self.assertFalse(self.cl.get(f"/api/films/{a}").get_json()["favorite"])
        db.connect().close()  # migration is idempotent

    def test_toggle_and_explicit_set_do_not_touch_last_edited(self):
        a = self.mk("A")
        j = self.cl.post(f"/api/films/{a}/favorite").get_json(); self.assertTrue(j["favorite"])
        self.assertTrue(self.cl.get(f"/api/films/{a}").get_json()["favorite"])
        self.assertEqual(self.c.execute("SELECT updated_at FROM films WHERE id=?", (a,)).fetchone()[0], 1000.0)
        self.assertTrue(self.cl.post(f"/api/films/{a}/favorite", json={"favorite": True}).get_json()["favorite"])
        self.assertFalse(self.cl.post(f"/api/films/{a}/favorite", json={"favorite": False}).get_json()["favorite"])
        self.assertEqual(self.c.execute("SELECT updated_at, favorite_at FROM films WHERE id=?", (a,)).fetchone()[:], (1000.0, None))
        self.assertEqual(self.cl.post("/api/films/99999/favorite").status_code, 404)

    def test_edit_save_keeps_heart(self):
        a = self.mk("A"); self.cl.post(f"/api/films/{a}/favorite")
        self.cl.put(f"/api/films/{a}", json={"notes": "n"}); self.assertTrue(self.cl.get(f"/api/films/{a}").get_json()["favorite"])

    def test_filter_works_with_search_sort_and_library(self):
        a = self.mk("Alpha", path=r"X:\Movies\Alpha\a.mkv"); b = self.mk("Beta", path=r"X:\Movies\Beta\b.mkv"); c_ = self.mk("Gamma", path=r"X:\Other\g.mkv")
        for i in (a, c_): self.cl.post(f"/api/films/{i}/favorite")
        self.assertEqual(self.ids(fav="1"), {"Alpha", "Gamma"}); self.assertEqual(self.ids(), {"Alpha", "Beta", "Gamma"})
        self.assertEqual(self.ids(fav="1", q="alp"), {"Alpha"})
        self.assertEqual(self.ids(fav="1", lib=r"X:\Movies"), {"Alpha"})
        r = self.cl.get("/api/films", query_string=dict(fav="1", sort="title", order="desc")).get_json()["films"]; self.assertEqual([f["title"] for f in r], ["Gamma", "Alpha"])
        self.assertEqual(self.cl.get("/api/films", query_string=dict(fav="1")).get_json()["total"], 2)

    def test_dashboard_counts_per_library(self):
        s = self.mk("S1", kind="scene"); s2 = self.mk("S2", kind="scene"); m = self.mk("M", genre="Hardcore"); self.mk("Plain")
        for i in (s, s2, m): self.cl.post(f"/api/films/{i}/favorite")
        f = self.cl.get("/api/dashboard?force=1").get_json()["favorites"]
        self.assertEqual(f["scenes"]["n"], 2); self.assertEqual(f["classic"]["n"], 1); self.assertEqual(f["scenes"]["filter"]["fav"], "1")
        self.cl.post(f"/api/films/{s}/favorite"); self.assertEqual(self.cl.get("/api/dashboard").get_json()["favorites"]["scenes"]["n"], 1)  # cache dropped on toggle

    def test_merge_keeps_duplicates_heart(self):
        a = self.mk("A"); b = self.mk("A2"); self.cl.post(f"/api/films/{b}/favorite")
        self.assertTrue(self.cl.post("/api/films/merge", json={"ids": [a, b]}).get_json()["favorite"])

class UiWiring(unittest.TestCase):
    """The page must reset Favorites with every other filter (standing rule) and wire the buttons."""
    def setUp(self): self.h = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    def test_filter_key_and_reset(self):
        self.assertRegex(self.h, r"const FK=\[[^\]]*'fav'[^\]]*\]"); self.assertIn('id="f_fav"', self.h)
        rv = self.h[self.h.index("function resetView()"):]; rv = rv[:rv.index("\nfunction resetSearch")]
        self.assertIn("FK.forEach(k=>{if(k!='in'&&k!='lib')$('f_'+k).value=''})", rv); self.assertIn("$('f_fav').value=''", rv); self.assertIn("favSync()", rv)
        self.assertIn("function dashHome(){resetView()", self.h); self.assertIn("function goHome(){resetView()", self.h)
    def test_buttons_present(self):
        for s in ('id="favBtn"', "function toggleFavFilter", "function toggleFilmFav", "function hrtBtn", "id=filmFavBtn", "function favCard", "${hrtBtn(f)}"): self.assertIn(s, self.h)


class BulkFavorites(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client(); self.c.execute("DELETE FROM films"); self.c.commit()
    def mk(self, t): return self.c.execute("INSERT INTO films(title,updated_at,added_at) VALUES(?,1000.0,?)", (t, time.time())).lastrowid
    def fav(self, i): return bool(self.c.execute("SELECT COALESCE(favorite,0) FROM films WHERE id=?", (i,)).fetchone()[0])
    def upd(self, i): return self.c.execute("SELECT updated_at FROM films WHERE id=?", (i,)).fetchone()[0]
    def test_bulk_set_and_unset_without_last_edited(self):
        a, b, c_ = self.mk("A"), self.mk("B"), self.mk("C"); self.c.commit()
        j = self.cl.post("/api/films/favorites", json={"ids": [a, b], "favorite": True}).get_json(); self.assertEqual(j["updated"], 2)
        self.assertTrue(self.fav(a) and self.fav(b)); self.assertFalse(self.fav(c_))
        self.cl.post("/api/films/favorites", json={"ids": [a, b], "favorite": False})
        self.assertFalse(self.fav(a) or self.fav(b))
        self.assertEqual(self.upd(a), 1000.0)

class CtxMenuWiring(unittest.TestCase):
    def test_menu_and_edit_heart(self):
        h = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
        i = h.index(">Mark watched</div>"); j = h.index("Copy file path", i)
        self.assertIn("ctxFav([${ids}])", h[i:j])            # right after Mark watched
        for s in ("function ctxFavHtml", "Add to Favorites", "Remove from Favorites", "#filmFavBtn{font-size:21px"): self.assertIn(s, h)

if __name__ == "__main__": unittest.main()
