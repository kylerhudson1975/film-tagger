"""Relocate file: repoints only location data (path, size, fingerprint, gallery link, path caches); metadata, tags, poster
and hand edits are untouched; refuses files linked to a real item; merges an empty scan duplicate only when asked;
renames an old-named gallery only when asked. Temp DB + temp files, no network. Run: python -m pytest tests/test_relocate.py"""
import json, os, sys, tempfile, time, unittest, shutil
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, ROOT)
import db, app as A

META = ("title", "year", "director", "cast_", "rating", "watched", "custom_poster", "tmdb_id", "edited_fields", "user_akas", "plot")

class Relocate(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client(); self.t = tempfile.mkdtemp()
        old_dir = os.path.join(self.t, "Film (1995)"); self.new_dir = os.path.join(self.t, "Film (1992)")
        os.makedirs(os.path.join(self.new_dir, "Film (1995) - GALLERY"))
        for i in range(3): open(os.path.join(self.new_dir, "Film (1995) - GALLERY", f"s{i}.jpg"), "wb").write(b"\xff\xd8x")
        open(os.path.join(self.new_dir, "poster-filmtagger.jpg"), "wb").write(b"\xff\xd8p")
        self.new = os.path.join(self.new_dir, "Film (1992).mp4"); open(self.new, "wb").write(os.urandom(300000))
        self.old = os.path.join(old_dir, "Film (1995).mp4")
        self.fid = self.c.execute("INSERT INTO films(title,year,director,cast_,rating,watched,custom_poster,tmdb_id,edited_fields,user_akas,plot,gallery_path,gallery_count,added_at) "
            "VALUES('L''Ereditiera',1992,'Alessandro del Mar','A, B',9,1,'/posters/film-x.jpg',690961,'[\"title\",\"year\"]','Una Ricca vergine','p',?,3,?)",
            (os.path.join(old_dir, "Film (1995) - GALLERY"), time.time())).lastrowid
        self.file_id = self.c.execute("INSERT INTO files(film_id,path,size,oshash) VALUES(?,?,?,?)", (self.fid, self.old, 1, "dead")).lastrowid
        self.c.execute("INSERT OR IGNORE INTO tags(name,category) VALUES('RelocTag','Other')")
        tid = self.c.execute("SELECT id FROM tags WHERE name='RelocTag'").fetchone()[0]
        self.c.execute("INSERT INTO film_tags(film_id,tag_id) VALUES(?,?)", (self.fid, tid))
        db.set_setting(self.c, "artexport:" + os.path.normcase(os.path.abspath(os.path.join(old_dir, "poster-filmtagger.jpg"))), {"sha": "s"})
        self.c.commit()
    def tearDown(self): self.c.rollback(); self.c.close(); shutil.rmtree(self.t, ignore_errors=True)
    def meta(self, fid=None): return {k: self.c.execute(f"SELECT {k} FROM films WHERE id=?", (fid or self.fid,)).fetchone()[0] for k in META}
    def post(self, **b): r = self.cl.post(f"/api/films/{self.fid}/relocate", json=b); return r.status_code, r.get_json()

    def test_dry_run_changes_nothing_and_offers_gallery_rename(self):
        before = self.meta(); s, j = self.post(path=self.new)
        self.assertEqual(s, 200, j); self.assertTrue(j["dry_run"]); self.assertIsNone(j["gallery"])
        self.assertTrue(j["gallery_rename"]["dst"].endswith("Film (1992) - GALLERY")); self.assertEqual(j["gallery_rename"]["count"], 3)
        self.assertEqual(self.c.execute("SELECT path FROM files WHERE id=?", (self.file_id,)).fetchone()[0], self.old)
        self.assertEqual(self.meta(), before)

    def test_relocate_only_location_changes(self):
        before = self.meta(); tags = self.c.execute("SELECT COUNT(*) FROM film_tags WHERE film_id=?", (self.fid,)).fetchone()[0]
        with mock.patch.object(A, "start_tpdb_job", side_effect=AssertionError("no lookups")):
            s, j = self.post(path=self.new, dry_run=False, rename_gallery=True)
        self.assertEqual(s, 200, j)
        r = self.c.execute("SELECT path,size,oshash,missing FROM files WHERE id=?", (self.file_id,)).fetchone()
        self.assertEqual(r["path"], self.new); self.assertEqual(r["size"], 300000); self.assertEqual(r["oshash"], db.file_hash(self.new)); self.assertEqual(r["missing"], 0)
        g = os.path.join(self.new_dir, "Film (1992) - GALLERY")
        self.assertTrue(os.path.isdir(g)); self.assertEqual(j["gallery"], g); self.assertEqual(j["gallery_count"], 3)
        self.assertEqual(self.c.execute("SELECT gallery_path FROM films WHERE id=?", (self.fid,)).fetchone()[0], g)
        self.assertIsNotNone(db.get_setting(self.c, "artexport:" + os.path.normcase(os.path.abspath(os.path.join(self.new_dir, "poster-filmtagger.jpg")))))
        self.assertEqual(self.meta(), before)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM film_tags WHERE film_id=?", (self.fid,)).fetchone()[0], tags)

    def test_gallery_not_renamed_unless_asked(self):
        s, j = self.post(path=self.new, dry_run=False)
        self.assertEqual(s, 200, j); self.assertTrue(os.path.isdir(os.path.join(self.new_dir, "Film (1995) - GALLERY")))

    def test_refuses_file_of_real_item(self):
        o = self.c.execute("INSERT INTO films(title,rating,added_at) VALUES('Other',7,?)", (time.time(),)).lastrowid
        self.c.execute("INSERT INTO files(film_id,path,size) VALUES(?,?,?)", (o, self.new, 300000)); self.c.commit()
        s, j = self.post(path=self.new, dry_run=False, merge_duplicate=True)
        self.assertEqual(s, 409); self.assertIn("rating", j["error"])
        self.assertEqual(self.c.execute("SELECT path FROM files WHERE id=?", (self.file_id,)).fetchone()[0], self.old)
        self.assertIsNotNone(self.c.execute("SELECT 1 FROM films WHERE id=?", (o,)).fetchone())

    def test_empty_duplicate_merged_only_when_asked(self):
        o = self.c.execute("INSERT INTO films(title,year,added_at) VALUES('Film',1992,?)", (time.time(),)).lastrowid
        self.c.execute("INSERT INTO files(film_id,path,size) VALUES(?,?,?)", (o, self.new, 300000)); self.c.commit()
        s, j = self.post(path=self.new); self.assertEqual(s, 200); self.assertEqual(j["duplicate"]["id"], o)
        s, j = self.post(path=self.new, dry_run=False); self.assertEqual(s, 409)
        self.assertIsNotNone(self.c.execute("SELECT 1 FROM films WHERE id=?", (o,)).fetchone())
        s, j = self.post(path=self.new, dry_run=False, merge_duplicate=True); self.assertEqual(s, 200, j)
        self.assertIsNone(self.c.execute("SELECT 1 FROM films WHERE id=?", (o,)).fetchone())
        self.assertEqual(self.c.execute("SELECT path FROM files WHERE id=?", (self.file_id,)).fetchone()[0], self.new)
        self.assertTrue(os.path.isfile(self.new))
        log = os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "relocate.log")
        self.assertIn('"merged_duplicate"', open(log, encoding="utf-8").read())

    def test_validation(self):
        self.assertEqual(self.post(path=os.path.join(self.t, "nope.mp4"))[0], 400)
        self.assertEqual(self.post(path="relative.mp4")[0], 400)
        self.assertEqual(self.post(path=os.path.join(self.new_dir, "poster-filmtagger.jpg"))[0], 400)

if __name__ == "__main__": unittest.main()
