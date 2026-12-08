"""Adding a gallery (Find Gallery / Make stills) counts as an edit: films.updated_at is bumped so the scene rises in the
'Last edited' sort. Unchanged galleries don't bump it (startup refresh). Run: python -m pytest tests/test_gallery_bumps_last_edited.py"""
import os, sys, tempfile, time
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app, db

def test_new_gallery_bumps_updated_at_once():
    root = tempfile.mkdtemp(); c = db.connect(); db.set_setting(c, "scene_roots", [root])
    vid = os.path.join(root, "S", "S - 2024-01-26 - A - T.mp4"); os.makedirs(os.path.dirname(vid)); open(vid, "wb").write(b"x")
    old = time.time() - 86400 * 40
    fid = c.execute("INSERT INTO films(title,kind,studio,updated_at) VALUES('T','scene','S',?)", (old,)).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, vid)); c.commit()
    app.scene_gallery(c, fid)   # no gallery yet: nothing changes
    assert c.execute("SELECT updated_at FROM films WHERE id=?", (fid,)).fetchone()[0] == old
    gal = vid[:-4] + " - GALLERY"; os.makedirs(gal)
    for i in range(3): open(os.path.join(gal, f"img{i}.jpg"), "wb").write(b"j")
    app.scene_gallery(c, fid)   # gallery appeared
    t1 = c.execute("SELECT updated_at, gallery_count FROM films WHERE id=?", (fid,)).fetchone()
    assert t1[0] > old + 86400 and t1[1] == 3
    app.scene_gallery(c, fid)   # unchanged: no bump
    assert c.execute("SELECT updated_at FROM films WHERE id=?", (fid,)).fetchone()[0] == t1[0]
    ids = [f["id"] for f in app.app.test_client().get("/api/films", query_string={"sort": "edited", "order": "desc", "limit": 5}).json["films"]]
    assert ids[0] == fid
