"""A gallery downloaded with Find Gallery counts as an edit: films.updated_at is bumped so the scene rises in the 'Last edited'
sort. Plain detection (opening a scene, startup refresh, a gallery added by hand) still does not bump it (tests/test_gallery.py).
Run: python -m pytest tests/test_gallery_bumps_last_edited.py"""
import os, sys, tempfile, time
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app, db

def test_find_gallery_download_bumps_updated_at(monkeypatch):
    import findgallery
    root = tempfile.mkdtemp(); c = db.connect(); db.set_setting(c, "scene_roots", [root])
    vid = os.path.join(root, "S", "S - 2024-01-26 - A - T.mp4"); os.makedirs(os.path.dirname(vid)); open(vid, "wb").write(b"x")
    old = time.time() - 86400 * 40
    fid = c.execute("INSERT INTO films(title,kind,studio,updated_at) VALUES('T','scene','S',?)", (old,)).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, vid)); c.commit()
    gal = vid[:-4] + " - GALLERY"
    def fake_run(url, dest, on_done=None, **kw):
        os.makedirs(gal, exist_ok=True)
        for i in range(3): open(os.path.join(gal, f"img{i}.jpg"), "wb").write(b"j")
        findgallery.DL.update(files=3)
        if on_done: on_done()
    monkeypatch.setattr(findgallery, "run_download", fake_run)
    monkeypatch.setattr(findgallery, "prepare", lambda: None)
    r = app.app.test_client().post(f"/api/films/{fid}/findgallery/download", json={"url": "https://vipergirls.to/threads/1-x"})
    assert r.status_code == 200, r.json
    for _ in range(50):
        row = db.connect().execute("SELECT updated_at, gallery_count FROM films WHERE id=?", (fid,)).fetchone()
        if row[0] > old + 86400: break
        time.sleep(0.1)
    assert row[0] > old + 86400 and row[1] == 3
    ids = [f["id"] for f in app.app.test_client().get("/api/films", query_string={"sort": "edited", "order": "desc", "limit": 5}).json["films"]]
    assert ids[0] == fid
