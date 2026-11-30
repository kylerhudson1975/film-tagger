"""Full TMDB credits cast: apply_movie stores everyone, never drops existing or
hand-edited names, IAFD/IMDb merges, and the resumable backfill expands top-N lists.
Run: python -m unittest tests.test_full_cast"""
import json, os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(); os.environ["FILMTAGGER_DB"] = os.path.join(TMP, "test.db"); sys.path.insert(0, ROOT)
import db, app as A


def credits(n, start=0, extra=None):
    rows = [{"id": i + 1, "name": f"Actor {i:02d}", "character": f"Role {i:02d}", "order": i}
            for i in range(start, start + n)]
    if extra:
        rows.extend(extra)
    return {"cast": rows, "crew": [{"job": "Director", "name": "A Director"}]}


def movie(tid, title, year, cred, **more):
    m = {
        "id": tid, "title": title, "release_date": f"{year}-01-01", "runtime": 100,
        "overview": "…", "poster_path": "/p.jpg", "genres": [{"id": 18, "name": "Drama"}],
        "credits": cred, "release_dates": {"results": []},
        "production_countries": [], "production_companies": [],
    }
    m.update(more)
    return m


class FullCast(unittest.TestCase):
    def setUp(self):
        c = db.connect(); db.set_setting(c, "tmdb_key", "test")
        self.fid = c.execute(
            "INSERT INTO films(title, year, added_at, updated_at) VALUES('Big Cast', 1999, ?, ?)",
            (time.time(), time.time())).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)",
                  (self.fid, os.path.join(TMP, f"{self.fid}.mkv"), 20))
        c.commit(); c.close()

    def _row(self, fid=None):
        c = db.connect()
        r = dict(c.execute("SELECT * FROM films WHERE id=?", (fid or self.fid,)).fetchone())
        if r.get("cast_roles"):
            try: r["cast_roles"] = json.loads(r["cast_roles"]) or {}
            except Exception: pass
        c.close(); return r

    def test_tmdb_cast_names_full_and_ordered(self):
        cred = credits(3)
        cred["cast"].append({"id": 99, "name": "Zed Last", "character": "Z", "order": 1})
        names = A.tmdb_cast_names(cred)
        # order 0, then 1 (Actor 01 and Zed Last — Actor 01 comes first at same order by original index)
        self.assertEqual(names[0], "Actor 00")
        self.assertIn("Zed Last", names)
        self.assertEqual(len(names), 4)
        self.assertTrue(names.index("Zed Last") < names.index("Actor 02"))

    def test_apply_movie_stores_all_18(self):
        c = db.connect()
        A.apply_movie(c, self.fid, movie(10, "Big Cast", 1999, credits(18)))
        c.commit(); c.close()
        f = self._row()
        names = A.split_people(f["cast_"])
        self.assertEqual(len(names), 18)
        self.assertEqual(names[0], "Actor 00")
        self.assertEqual(names[14], "Actor 14")
        self.assertEqual(names[17], "Actor 17")
        self.assertEqual(f["cast_roles"]["Actor 17"], "Role 17")

    def test_apply_movie_merges_existing_and_never_drops(self):
        c = db.connect()
        c.execute("UPDATE films SET cast_=? WHERE id=?",
                  ("Actor 00, Actor 01, Iafd Only", self.fid))
        c.commit()
        A.apply_movie(c, self.fid, movie(10, "Big Cast", 1999, credits(12)))
        c.commit(); c.close()
        names = A.split_people(self._row()["cast_"])
        self.assertEqual(names[:12], [f"Actor {i:02d}" for i in range(12)])
        self.assertIn("Iafd Only", names)
        self.assertEqual(names[-1], "Iafd Only")

    def test_apply_movie_leaves_hand_edited_cast(self):
        c = db.connect()
        c.execute("UPDATE films SET cast_=?, edited_fields=? WHERE id=?",
                  ("Only Him", json.dumps(["cast_"]), self.fid))
        c.commit()
        A.apply_movie(c, self.fid, movie(10, "Big Cast", 1999, credits(18)))
        c.commit(); c.close()
        f = self._row()
        self.assertEqual(f["cast_"], "Only Him")
        self.assertNotIn("Actor 00", f["cast_"] or "")

    def test_apply_imdb_page_merges_never_drops(self):
        c = db.connect()
        c.execute("UPDATE films SET cast_=? WHERE id=?",
                  ("Actor 00, Actor 01, Actor 02, Actor 03, Actor 04, Actor 05, "
                   "Actor 06, Actor 07, Actor 08, Actor 09, Actor 10, Actor 11", self.fid))
        c.commit()
        A.apply_imdb_page(c, self.fid, {"cast_": "Actor 00, New Imdb Name", "imdb_id": "tt1234567"})
        c.commit(); c.close()
        names = A.split_people(self._row()["cast_"])
        self.assertEqual(len(names), 13)
        self.assertEqual(names[0], "Actor 00")
        self.assertIn("Actor 11", names)
        self.assertIn("New Imdb Name", names)

    def test_apply_iafd_still_merges(self):
        c = db.connect()
        c.execute("UPDATE films SET cast_=? WHERE id=?", ("Star One, Star Two", self.fid))
        c.commit()
        A.apply_iafd_blanks(c, self.fid, {"cast_": "Star Two, Star Three"})
        c.commit(); c.close()
        self.assertEqual(A.split_people(self._row()["cast_"]), ["Star One", "Star Two", "Star Three"])

    def test_fullcast_job_updates_skips_hand_and_resumes(self):
        c = db.connect()
        short = c.execute(
            "INSERT INTO films(title, year, tmdb_id, tmdb_kind, cast_, added_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            ("Short List", 1999, 101, "movie",
             ", ".join(f"Actor {i:02d}" for i in range(10)), time.time(), time.time())
        ).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)", (short, os.path.join(TMP, "s.mkv"), 20))
        hand = c.execute(
            "INSERT INTO films(title, year, tmdb_id, tmdb_kind, cast_, edited_fields, added_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
            ("Hand List", 1999, 102, "movie", "My Star", json.dumps(["cast_"]), time.time(), time.time())
        ).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)", (hand, os.path.join(TMP, "h.mkv"), 20))
        same = c.execute(
            "INSERT INTO films(title, year, tmdb_id, tmdb_kind, cast_, added_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            ("Already Full", 1999, 103, "movie",
             ", ".join(f"Actor {i:02d}" for i in range(18)), time.time(), time.time())
        ).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)", (same, os.path.join(TMP, "a.mkv"), 20))
        # Other tests in this class leave TMDB-matched rows in the shared temp DB; ignore them here.
        c.execute("UPDATE films SET cast_full_checked=1 WHERE id NOT IN (?,?,?)", (short, hand, same))
        c.commit(); c.close()

        payloads = {
            101: movie(101, "Short List", 1999, credits(18)),
            102: movie(102, "Hand List", 1999, credits(18)),
            103: movie(103, "Already Full", 1999, credits(18)),
        }
        orig = A.tmdb_get
        A.tmdb_get = lambda key, tid, kind="movie", append=None, **p: payloads[int(tid)]
        try:
            A.FCJ.update(cancel=False, error=None)
            A.run_fullcast_job("test", wait=0, tmdb_gap=0.05, sync=True)
        finally:
            A.tmdb_get = orig

        self.assertIsNone(A.FCJ.get("error"), A.FCJ.get("error"))
        self.assertEqual(A.FCJ["skipped_hand"], 1)
        self.assertEqual(A.FCJ["updated"], 1)
        self.assertGreaterEqual(A.FCJ["skipped_same"], 1)
        self.assertEqual(len(A.split_people(self._row(short)["cast_"])), 18)
        self.assertEqual(self._row(hand)["cast_"], "My Star")
        self.assertEqual(self._row(hand)["cast_full_checked"], 1)
        self.assertEqual(self._row(same)["cast_full_checked"], 1)

        # Resume: only unchecked rows are picked up.
        c = db.connect()
        c.execute("UPDATE films SET cast_full_checked=NULL, cast_=? WHERE id=?",
                  (", ".join(f"Actor {i:02d}" for i in range(10)), short))
        c.commit()
        pending = A._fullcast_pending(c); c.close()
        self.assertEqual(pending, [short])
        A.tmdb_get = lambda key, tid, kind="movie", append=None, **p: payloads[int(tid)]
        try:
            A.FCJ.update(cancel=False, error=None)
            A.run_fullcast_job("test", wait=0, tmdb_gap=0.05, sync=True)
        finally:
            A.tmdb_get = orig
        self.assertEqual(A.FCJ["total"], 1)
        self.assertEqual(A.FCJ["updated"], 1)
        self.assertEqual(len(A.split_people(self._row(short)["cast_"])), 18)

    def test_pending_skips_scenes(self):
        c = db.connect()
        sid = c.execute(
            "INSERT INTO films(title, year, tmdb_id, kind, added_at, updated_at) VALUES(?,?,?,?,?,?)",
            ("A Scene", 1999, 999, "scene", time.time(), time.time())
        ).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)", (sid, os.path.join(TMP, "sc.mp4"), 20))
        c.commit()
        pending = A._fullcast_pending(c); c.close()
        self.assertNotIn(sid, pending)



    def test_fill_missing_roles_adds_saldana_gamora(self):
        leads = [{"id": i + 1, "name": f"Lead {i:02d}", "character": f"Hero {i:02d}", "order": i} for i in range(10)]
        leads.append({"id": 200, "name": "Zoe Saldaña", "character": "Gamora", "order": 10})
        cred = {"cast": leads, "crew": []}
        names = [x["name"] for x in leads]
        stale = {x["name"]: x["character"] for x in leads[:10]}
        c = db.connect()
        c.execute("UPDATE films SET cast_=?, cast_roles=?, tmdb_id=?, tmdb_kind=?, cast_full_checked=1 WHERE id=?",
                  (", ".join(names), json.dumps(stale), 299534, "movie", self.fid))
        c.commit()
        got = A.fill_missing_cast_roles(c, self.fid, cred, names=", ".join(names),
                                        cur_roles=stale, edited=set())
        self.assertIsInstance(got, dict)
        self.assertEqual(got["Zoe Saldaña"], "Gamora")
        # Existing characters stay put
        self.assertEqual(got["Lead 00"], "Hero 00")
        # Accented lookup works even if the stored key lacks the tilde
        got2 = A.merged_roles_from_credits(c, cred, ["Zoe Saldana"], {})
        self.assertEqual(got2.get("Zoe Saldana"), "Gamora")
        c.close()

    def test_fill_missing_roles_respects_hand_lock(self):
        cred = {"cast": [{"id": 1, "name": "Zoe Saldaña", "character": "Gamora", "order": 0}], "crew": []}
        c = db.connect()
        locked = {"Zoe Saldaña": "My Character"}
        c.execute("UPDATE films SET cast_=?, cast_roles=?, edited_fields=?, tmdb_id=?, cast_full_checked=1 WHERE id=?",
                  ("Zoe Saldaña", json.dumps(locked), json.dumps(["cast_roles"]), 299534, self.fid))
        c.commit()
        got = A.fill_missing_cast_roles(c, self.fid, cred)
        self.assertIs(got, False)
        row = c.execute("SELECT cast_roles FROM films WHERE id=?", (self.fid,)).fetchone()
        c.close()
        self.assertEqual(json.loads(row["cast_roles"]), locked)

    def test_job_repairs_already_checked_stale_roles(self):
        leads = [{"id": i + 1, "name": f"Lead {i:02d}", "character": f"Hero {i:02d}", "order": i} for i in range(10)]
        leads.append({"id": 200, "name": "Zoe Saldaña", "character": "Gamora", "order": 10})
        cred = {"cast": leads, "crew": []}
        names = ", ".join(x["name"] for x in leads)
        stale = {x["name"]: x["character"] for x in leads[:10]}
        c = db.connect()
        fid = c.execute(
            "INSERT INTO films(title, year, tmdb_id, tmdb_kind, cast_, cast_roles, cast_full_checked, added_at, updated_at) "
            "VALUES(?,?,?,?,?,?,1,?,?)",
            ("Avengers: Endgame", 2019, 299534, "movie", names, json.dumps(stale), time.time(), time.time())
        ).lastrowid
        c.execute("INSERT INTO files(film_id, path, size) VALUES(?,?,?)", (fid, os.path.join(TMP, "endgame.mkv"), 20))
        # Don't re-process other leftover rows in this shared temp DB.
        c.execute("UPDATE films SET cast_full_checked=1 WHERE id!=?", (fid,))
        c.execute("DELETE FROM settings WHERE key=?", ("fullcast_roles_repair_done",))
        c.commit(); c.close()

        payload = movie(299534, "Avengers: Endgame", 2019, cred)
        orig = A.tmdb_get
        A.tmdb_get = lambda key, tid, kind="movie", append=None, **p: payload
        try:
            A.FCJ.update(cancel=False, error=None)
            A.run_fullcast_job("test", wait=0, tmdb_gap=0.05, sync=True)
        finally:
            A.tmdb_get = orig
        self.assertIsNone(A.FCJ.get("error"), A.FCJ.get("error"))
        self.assertGreaterEqual(A.FCJ.get("roles_filled") or 0, 1)
        f = self._row(fid)
        self.assertEqual(f["cast_"], names)
        self.assertEqual(f["cast_roles"]["Zoe Saldaña"], "Gamora")
        self.assertEqual(f["cast_roles"]["Lead 00"], "Hero 00")


if __name__ == "__main__":
    unittest.main()
