"""Per-film poster copies in shared folders: a scene (or a film sharing its folder with another film) gets its own
'<video name>-poster.<ext>' so many custom posters can live in one studio folder; a film alone in its folder keeps
poster.<ext>. Renames (scene Rename, Hard Match), Upgrade file and Not-a-scene carry the copy along.
Synthetic bytes, temp DB + folders. Run: python -m pytest tests/test_poster_per_film.py"""
import io, os, sys, tempfile, time, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, ROOT)
import db, app as A, artexport, upgrade

def jpg(tag): return b"\xff\xd8\xff\xe0" + tag.encode() * 50
def touch(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)

class PerFilmPoster(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client(); self.root = tempfile.mkdtemp()
        db.set_setting(self.c, "scene_roots", [self.root]); self.c.execute("DELETE FROM films"); self.c.execute("DELETE FROM files"); self.c.commit()
        self.p = mock.patch.object(A, "kick_focus", lambda: None); self.p.start()
    def tearDown(self): self.p.stop()
    def film(self, path, kind="scene", **kw):
        fid = self.c.execute("INSERT INTO films(title,kind,studio,release_date,cast_,added_at) VALUES(?,?,?,?,?,?)",
                             (kw.get("title", "T"), kind, kw.get("studio", "Studio X"), kw.get("date", "2020-01-02"), kw.get("cast", "Ann Roe"), time.time())).lastrowid
        self.c.execute("INSERT INTO files(film_id,path,size) VALUES(?,?,5)", (fid, path)); self.c.commit(); touch(path, b"video"); return fid
    def upload(self, fid, data):
        r = self.cl.post(f"/api/films/{fid}/poster", data={"file": (io.BytesIO(data), "p.jpg", "image/jpeg")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200); return r.get_json()
    def rd(self, *p): return open(os.path.join(*p), "rb").read()

    def test_scenes_in_one_folder_each_keep_their_poster(self):
        d = os.path.join(self.root, "Studio X"); a = self.film(os.path.join(d, "Scene A.mkv")); b = self.film(os.path.join(d, "Scene B.mp4"))
        self.upload(a, jpg("a")); self.upload(b, jpg("b"))
        self.assertEqual(self.rd(d, "Scene A-poster.jpg"), jpg("a")); self.assertEqual(self.rd(d, "Scene B-poster.jpg"), jpg("b"))
        self.assertFalse(os.path.exists(os.path.join(d, "poster.jpg")))          # the folder's shared poster is never written
        self.upload(a, jpg("a2")); self.assertEqual(self.rd(d, "Scene A-poster.jpg"), jpg("a2")); self.assertEqual(self.rd(d, "Scene B-poster.jpg"), jpg("b"))
        self.assertTrue(all(x["status"] == "same" for x in self.cl.post(f"/api/films/{b}/artwork/export").get_json()["art_export"]))

    def test_existing_shared_poster_jpg_is_left_alone(self):
        d = os.path.join(self.root, "Studio X"); touch(os.path.join(d, "poster.jpg"), jpg("old")); a = self.film(os.path.join(d, "Scene A.mkv"))
        self.upload(a, jpg("a")); self.assertEqual(self.rd(d, "poster.jpg"), jpg("old")); self.assertEqual(self.rd(d, "Scene A-poster.jpg"), jpg("a"))

    def test_foreign_per_film_poster_never_overwritten(self):
        d = os.path.join(self.root, "Studio X"); a = self.film(os.path.join(d, "Scene A.mkv")); touch(os.path.join(d, "Scene A-poster.jpg"), jpg("user"))
        self.upload(a, jpg("a")); self.assertEqual(self.rd(d, "Scene A-poster.jpg"), jpg("user")); self.assertEqual(self.rd(d, "Scene A-poster-filmtagger.jpg"), jpg("a"))

    def test_single_movie_keeps_poster_jpg_but_shared_folder_movies_do_not(self):
        d1 = os.path.join(self.root, "Solo (1980)"); m = self.film(os.path.join(d1, "Solo (1980).mkv"), kind="movie")
        self.upload(m, jpg("m")); self.assertEqual(self.rd(d1, "poster.jpg"), jpg("m")); self.assertFalse(os.path.exists(os.path.join(d1, "Solo (1980)-poster.jpg")))
        d2 = os.path.join(self.root, "Mixed"); m1 = self.film(os.path.join(d2, "One.mkv"), kind="movie"); self.film(os.path.join(d2, "Two.mkv"), kind="movie")
        self.upload(m1, jpg("1")); self.assertEqual(self.rd(d2, "One-poster.jpg"), jpg("1")); self.assertFalse(os.path.exists(os.path.join(d2, "poster.jpg")))

    def test_scene_rename_carries_poster_and_ownership(self):
        d = os.path.join(self.root, "Studio X"); a = self.film(os.path.join(d, "old name.mkv")); self.upload(a, jpg("a"))
        self.assertTrue(os.path.exists(os.path.join(d, "old name-poster.jpg")))
        n, note, _ = A.rename_scene_file(self.c, a)
        new = self.c.execute("SELECT path FROM files WHERE film_id=?", (a,)).fetchone()[0]; self.assertNotEqual(new, os.path.join(d, "old name.mkv"))
        stem = os.path.splitext(new)[0]
        self.assertEqual(self.rd(stem + "-poster.jpg"), jpg("a")); self.assertFalse(os.path.exists(os.path.join(d, "old name-poster.jpg")))
        r = self.cl.post(f"/api/films/{a}/artwork/export").get_json()["art_export"]; self.assertTrue(all(x["status"] == "same" for x in r))
        self.upload(a, jpg("a3")); self.assertEqual(self.rd(stem + "-poster.jpg"), jpg("a3"))   # still recognised as ours: replaced, not -filmtagger
        self.assertFalse(os.path.exists(stem + "-poster-filmtagger.jpg"))

    def test_upgrade_lists_poster_as_sidecar(self):
        d = os.path.join(self.root, "Studio X"); old = os.path.join(d, "Scene A 720p.mkv"); new = os.path.join(d, "Scene A 1080p.mkv")
        touch(old); touch(new); touch(os.path.join(d, "Scene A 720p-poster.jpg"), jpg("a")); touch(os.path.join(d, "Scene A 720p.en.srt"), b"s"); touch(os.path.join(d, "Scene A 720p-poster-x.jpg"), b"no")
        its = {os.path.basename(i["path"]): i for i in upgrade.sidecars(old, new)}
        self.assertEqual(os.path.basename(its["Scene A 720p-poster.jpg"]["target"]), "Scene A 1080p-poster.jpg"); self.assertEqual(its["Scene A 720p-poster.jpg"]["kind"], "Poster")
        self.assertNotIn("Scene A 720p-poster-x.jpg", its); self.assertIn("Scene A 720p.en.srt", its)

    def test_poster_name_match(self):
        m = artexport.poster_name_match
        self.assertTrue(m("S-poster.jpg", "S")); self.assertTrue(m("s-POSTER.PNG", "S")); self.assertTrue(m("S-poster-filmtagger.webp", "S"))
        self.assertFalse(m("S-poster.txt", "S")); self.assertFalse(m("S2-poster.jpg", "S")); self.assertFalse(m("poster.jpg", "S"))

if __name__ == "__main__": unittest.main()
