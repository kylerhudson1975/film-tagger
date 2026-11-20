"""Start over (re-add fresh): the item is dropped WITHOUT a Removed items entry and its file comes straight back as a new
item (title/year from the current name); plain Remove still keeps the file out of scans. Temp DB/files, no network.
Run: python -m pytest tests/test_readd.py"""
import os, sys, tempfile, time, unittest, shutil
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, ROOT)
import db, app as A

class Readd(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client(); self.t = tempfile.mkdtemp()
        d = os.path.join(self.t, "Wrong Reasons (2022)"); os.makedirs(d)
        self.p = os.path.join(d, "Wrong Reasons (2022).mp4"); open(self.p, "wb").write(os.urandom(200000))
        db.set_setting(self.c, "roots", [self.t])
        self.fid = self.c.execute("INSERT INTO films(title,year,rating,added_at) VALUES('Wrong Reasons',2013,3,?)", (time.time(),)).lastrowid
        self.c.execute("INSERT INTO files(film_id,path,size) VALUES(?,?,?)", (self.fid, self.p, 200000)); self.c.commit()
        self.m = mock.patch.object(A, "start_poster_job", lambda **k: None); self.m.start()
    def tearDown(self):
        self.m.stop(); self.c.execute("DELETE FROM excluded"); self.c.execute("DELETE FROM files WHERE path LIKE ?", (self.t + "%",)); self.c.commit()
        self.c.close(); shutil.rmtree(self.t, ignore_errors=True)

    def test_start_over_brings_file_back_fresh(self):
        r = self.cl.post(f"/api/films/{self.fid}/readd"); j = r.get_json()
        self.assertEqual(r.status_code, 200, j); self.assertEqual(len(j["new_ids"]), 1)
        f = self.c.execute("SELECT title, year, rating FROM films WHERE id=?", (j["new_ids"][0],)).fetchone()
        self.assertEqual((f["title"], f["year"], f["rating"]), ("Wrong Reasons", 2022, None))
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM excluded").fetchone()[0], 0)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM films WHERE title='Wrong Reasons'").fetchone()[0], 1)
        self.assertTrue(os.path.isfile(self.p))

    def test_plain_remove_still_keeps_it_out(self):
        self.assertEqual(self.cl.delete(f"/api/films/{self.fid}").status_code, 200)
        r = db.scan(self.c, [self.t]); self.assertEqual(r["added"], 0); self.assertEqual(r["skipped_removed"], 1)

if __name__ == "__main__": unittest.main()
