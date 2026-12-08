"""Find Gallery: the download job records the gallery (films.gallery_path/count) BEFORE it reports finished, and the Edit
window updates BOTH gallery buttons ('From Gallery' under the poster and 'Open stills folder' in the left column) when the
download finishes or the Find Gallery window is closed. Run: python -m pytest tests/test_gallery_button_refresh.py"""
import os, sys, tempfile, pathlib, re
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app, db, findgallery

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

def test_gallery_recorded_before_job_reports_finished():
    src = (ROOT / "findgallery.py").read_text(encoding="utf-8")
    i_done = src.index("if on_done:")
    i_fin = src.index('DL["running"] = False; DL["finished_at"] = time.time()')
    assert i_done < i_fin

def test_download_done_callback_sets_gallery_path(monkeypatch):
    root = tempfile.mkdtemp(); c = db.connect(); db.set_setting(c, "scene_roots", [root])
    vid = os.path.join(root, "S", "S - 2024-01-26 - A - T.mp4"); os.makedirs(os.path.dirname(vid)); open(vid, "wb").write(b"x")
    fid = c.execute("INSERT INTO films(title,kind,studio) VALUES('T','scene','S')").lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, vid)); c.commit()
    gal = vid[:-4] + " - GALLERY"; os.makedirs(gal)
    for i in range(3): open(os.path.join(gal, f"i8.vipr.im_i_09076_{i}.jpg"), "wb").write(b"j")
    seen = {}
    def fake_run(url, dest, on_done=None, **kw):
        findgallery.DL.update(running=True, files=3)
        if on_done: on_done()
        findgallery.DL.update(running=False, finished_at=1)
        seen["path"] = db.connect().execute("SELECT gallery_path FROM films WHERE id=?", (fid,)).fetchone()[0]
    monkeypatch.setattr(findgallery, "run_download", fake_run)
    monkeypatch.setattr(findgallery, "prepare", lambda: None)
    r = app.app.test_client().post(f"/api/films/{fid}/findgallery/download", json={"url": "https://vipergirls.to/threads/1-x", "overwrite": True})
    assert r.status_code == 200, r.json
    import time
    for _ in range(50):
        if "path" in seen: break
        time.sleep(0.1)
    assert seen.get("path") == gal
    j = app.app.test_client().get(f"/api/films/{fid}").json
    assert j["gallery_path"] == gal and j["gallery_count"] == 3

def test_edit_window_refreshes_both_gallery_buttons():
    assert 'id=galOpenWrap' in INDEX and "function galOpenBtnHtml(" in INDEX and "async function refreshEditGallery(" in INDEX
    body = INDEX[INDEX.index("async function refreshEditGallery("):INDEX.index("function fgClose(){")]
    assert "posterBoxHtml(f)" in body and "galOpenWrap" in body and "galOpenBtnHtml(f,id)" in body
    for start in ("function fgClose(){", "function fgCancel(){"):
        seg = INDEX[INDEX.index(start):INDEX.index(start) + 900]
        assert "refreshEditGallery(g.id)" in seg, start
    assert INDEX.count("await refreshEditGallery(") >= 3  # fgPoll finished + cancelled, Make stills
