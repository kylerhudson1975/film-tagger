"""Rename waiting: after rename-apply the waiting count (server) and the panel label (UI) both drop to zero.
Run: python -m pytest tests/test_rename_waiting_clears.py"""
import os, sys, tempfile, pathlib
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app, db

def mk(c, root, n):
    p = os.path.join(root, "Some Studio", f"junk name {n}.mp4"); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"x")
    fid = c.execute("INSERT INTO films(title,kind,tpdb_id,studio,release_date,cast_,rename_pending) VALUES(?,'scene',?,?,?,?,1)",
                    (f"Title {n}", f"id{n}", "Some Studio", "2021-01-0%d" % n, "Ann Example")).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, p)); c.commit(); return fid, p

def test_rename_apply_clears_waiting_and_flag(monkeypatch):
    monkeypatch.setattr(app, "kick_focus", lambda: None)
    root = tempfile.mkdtemp(); c = db.connect(); db.set_setting(c, "scene_roots", [root])
    c.execute("DELETE FROM files"); c.execute("DELETE FROM films"); c.commit()
    ids = [mk(c, root, i)[0] for i in (1, 2, 3)]
    cl = app.app.test_client()
    d = cl.get("/api/scenes/rename-waiting").json
    assert (d["count"], d["scenes"], d["flagged"]) == (3, 3, 3)
    r = cl.post("/api/scenes/rename-apply", json={"ids": ids}).json   # also what 'Rename selected' sends
    assert r["renamed"] == 3 and not r["errors"]
    d = cl.get("/api/scenes/rename-waiting").json
    assert (d["count"], d["scenes"], d["flagged"]) == (0, 0, 0)
    c = db.connect()
    assert c.execute("SELECT COUNT(*) FROM films WHERE rename_pending=1").fetchone()[0] == 0
    assert app.soft_match_info(c, ids) == {}
    assert all(os.path.basename(p[0]).startswith("Some Studio - 2021-01-0") for p in c.execute("SELECT path FROM files"))

def test_panel_label_refreshes_after_rename():
    html = (pathlib.Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")
    assert "function rwLabel(" in html and "async function rwRefreshLabel(" in html
    for fn in ("async function renameSelected(", "async function renameOne("):
        body = html[html.index(fn):html.index("\nasync function", html.index(fn) + 10)] if fn != "async function renameOne(" else html[html.index(fn):html.index("async function renameSelected(")]
        assert "rwRefreshLabel()" in body, fn
    assert "const e=$('rwRes');if(e)rwLabel(" in html  # rwDrop updates the label live
