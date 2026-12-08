"""Regression: every ThePornDB match path (scan, Fetch, Load of an id, Use) is ONE pass through app.hard_match:
apply the scene (studio included) -> rename + move to <scenes root>/<Studio>/<standard name> -> flag from soft_match_info.
A match that is not renamed is Soft; a Hard Match always renames. Real case: a Sis Loves Me scene filed under
'Family Strokes' (ThePornDB lists Family Strokes as Sis Loves Me's parent). ThePornDB HTTP is mocked at urlopen level,
so tpdb.call/identify/get_scene run for real. Run: python -m pytest tests/test_tpdb_hard_match.py"""
import os, sys, tempfile, json, io, urllib.parse, urllib.error
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import app, db, tpdb

SID = "21259a67-dfdb-4fa0-a146-51dcbff1d8fc"
SLUG = "sislovesme-i-have-exclusive-rights-to-your-cock-sex-war-with-my-bully-stepsis"
SLM = {"id": SID, "slug": SLUG, "title": '"I Have Exclusive Rights To Your Cock" Sex War With My Bully Stepsis', "date": "2025-10-18",
       "site": {"name": "Sis Loves Me", "short_name": "sislovesme", "parent": {"name": "Family Strokes"}, "network": {"name": "Team Skeet"}},
       "performers": [{"name": "Ally Summers"}, {"name": "Austin Pierce"}], "tags": [{"name": "Stepsister"}], "duration": 2392}
FS = {"id": "fs-1", "slug": "familystrokes-wrong-one", "title": "Wrong Family Strokes Scene", "date": "2024-01-02",
      "site": {"name": "Family Strokes", "network": {"name": "Team Skeet"}}, "performers": [{"name": "Someone Else"}], "tags": []}
STD = "Sis Loves Me - 2025-10-18 - Ally Summers, Austin Pierce - I Have Exclusive Rights To Your Cock Sex War With My Bully Stepsis.mp4"
CALLS = []

class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False

def fake_urlopen(req, timeout=None):
    """Minimal api.theporndb.net: /sites?q=, /scenes?hash= (no fingerprint hit), /scenes?q|parse|site=, /scenes/<id|slug>."""
    u = urllib.parse.urlparse(req.full_url); q = dict(urllib.parse.parse_qsl(u.query)); CALLS.append((u.path, q))
    assert req.headers.get("Authorization") == "Bearer test-token"
    if u.path == "/sites": data = [{"name": "Sis Loves Me", "short_name": "sislovesme"}] if "sis" in q.get("q", "").lower() else []
    elif u.path == "/scenes" and "hash" in q: data = []
    elif u.path == "/scenes":
        text = " ".join(q.values()).lower()
        data = [SLM] if ("exclusive" in text or "sis loves me" in text) else []
    elif u.path.startswith("/scenes/"):
        k = urllib.parse.unquote(u.path.split("/scenes/", 1)[1])
        data = SLM if k in (SID, SLUG) else FS if k in ("fs-1", FS["slug"]) else None
        if data is None:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    else: data = []
    return _Resp(json.dumps({"data": data}).encode())

@pytest.fixture()
def env(monkeypatch):
    root = tempfile.mkdtemp(); c = db.connect()
    db.set_setting(c, "scene_roots", [root]); db.set_setting(c, "tpdb_key", "test-token")
    c.execute("DELETE FROM files"); c.execute("DELETE FROM films"); c.commit()
    monkeypatch.setattr(tpdb.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(tpdb.time, "sleep", lambda s: None)
    monkeypatch.setattr(app, "kick_focus", lambda: None)
    monkeypatch.setattr(app, "RateLimiter", lambda *a, **k: type("R", (), {"wait": lambda self: None})())
    tpdb._STUDIO_CACHE.clear(); CALLS.clear(); app.TPC.clear()
    yield c, root
    c.close()

def scene(c, root, folder, name, **cols):
    p = os.path.join(root, folder, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(b"x" * 100)
    cols = dict(dict(title=os.path.splitext(name)[0], kind="scene"), **cols)
    fid = c.execute(f"INSERT INTO films({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(cols.values())).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, p)); c.commit(); return fid, p

def state(fid):
    c = db.connect()
    f = c.execute("SELECT studio, tpdb_id, COALESCE(rename_pending,0) rp, title FROM films WHERE id=?", (fid,)).fetchone()
    p = c.execute("SELECT path FROM files WHERE film_id=?", (fid,)).fetchone()[0]
    return dict(studio=f[0], tpdb_id=f[1], pending=f[2], title=f[3], path=p, soft=app.soft_match_info(c, [fid]).get(fid))

def assert_hard(st, root, studio="Sis Loves Me", name=STD):
    assert st["studio"] == studio and st["tpdb_id"] == SID
    assert st["path"] == os.path.join(root, studio, name) and os.path.exists(st["path"])
    assert st["soft"] is None and st["pending"] == 0

def test_initial_scan_match_is_hard_and_renamed(env):
    """Scan/auto-match: a confident match that is not 'rename_safe' (one of two performers in the name, no date) used to be
    applied without a rename = orange Soft Match. Now it is applied AND renamed into the ThePornDB site's folder."""
    c, root = env
    os.makedirs(os.path.join(root, "Sis Loves Me"))  # Kyle files Sis Loves Me separately
    fid, p = scene(c, root, "Family Strokes", "SisLovesMe - Ally Summers I Have Exclusive Rights To Your Cock.mp4", studio="Family Strokes")
    assert app.start_tpdb_job([fid], wait=True)
    assert app.TP["matched"] == 1 and app.TP.get("renamed") == 1 and not app.TP.get("rename_waiting"), app.TP
    assert_hard(state(fid), root); assert not os.path.exists(p)
    assert not os.path.isdir(os.path.join(root, "Family Strokes"))  # emptied old folder removed

def test_scan_keeps_kyles_parent_studio_but_still_renames(env):
    """No 'Sis Loves Me' studio/folder in the library: background matching keeps Kyle's own studio (the ThePornDB parent)
    and the file is still renamed to that studio's standard name, so it is a Hard Match, not Soft."""
    c, root = env
    fid, p = scene(c, root, "Family Strokes", "SisLovesMe - Ally Summers I Have Exclusive Rights To Your Cock.mp4", studio="Family Strokes")
    assert app.start_tpdb_job([fid], wait=True)
    assert_hard(state(fid), root, studio="Family Strokes", name=STD.replace("Sis Loves Me - ", "Family Strokes - ", 1))

def test_load_new_id_updates_studio_path_name_and_flag_in_one_pass(env):
    """Edit > ThePornDB id > Load: the scene was wrongly matched to a Family Strokes scene and filed there (studio
    hand-locked too). Loading the Sis Loves Me URL ONCE sets the studio from ThePornDB (even though ThePornDB calls Family
    Strokes its parent), moves the file to <root>/Sis Loves Me/<standard name> and clears the flag."""
    c, root = env
    old = "Family Strokes - 2024-01-02 - Someone Else - Wrong Family Strokes Scene.mp4"
    fid, p = scene(c, root, "Family Strokes", old, studio="Family Strokes", tpdb_id="fs-1", release_date="2024-01-02",
                   cast_="Someone Else", title="Wrong Family Strokes Scene", edited_fields=json.dumps(["studio"]))
    assert state(fid)["soft"] is None  # Hard (but wrong) match before
    cl = app.app.test_client()
    r = cl.post(f"/api/films/{fid}/tpdb", json={"tpdb_id": "https://theporndb.net/scenes/" + SLUG, "keep": ["tpdb_id"]})
    assert r.status_code == 200, r.json
    st = state(fid); assert_hard(st, root)
    assert r.json["soft_why"] is None and r.json["renamed"] == 1 and "rename_note" not in r.json
    assert r.json["studio"] == "Sis Loves Me" and not os.path.exists(p)

def test_fetch_unmatched_scene_mocked_tpdb(env):
    """Fetch from ThePornDB (blank id = look up from the file name) through the real tpdb.call/identify/get_scene against a
    mocked HTTP API: matched, renamed, not Soft."""
    c, root = env
    fid, p = scene(c, root, "Sis Loves Me", "SisLovesMe Ally Summers Austin Pierce I Have Exclusive Rights To Your Cock.mp4")
    r = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": ""})
    assert r.status_code == 200, r.json
    assert_hard(state(fid), root)
    paths = {x[0] for x in CALLS}
    assert "/sites" in paths and "/scenes" in paths and f"/scenes/{SID}" in paths
    assert all(int(q.get("per_page", 1)) <= tpdb.TPDB_MAX_PER_PAGE for _, q in CALLS)

def test_fetch_matched_soft_scene_refreshes_and_renames(env):
    """Fetch on an already-matched but never-renamed (orange) scene: the UI posts the current id with override:false.
    Hand-edited fields stay, the file is renamed, the flag clears."""
    c, root = env
    fid, p = scene(c, root, "Sis Loves Me", "SisLovesMe Ally Summers.mp4", tpdb_id=SID, studio="Sis Loves Me", release_date="2025-10-18",
                   cast_="Ally Summers, Austin Pierce", title="My Own Title", edited_fields=json.dumps(["title"]), rename_pending=1)
    assert state(fid)["soft"] == "not renamed"
    r = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": SID, "override": False})
    assert r.status_code == 200, r.json
    st = state(fid); assert st["title"] == "My Own Title"
    assert_hard(st, root, name="Sis Loves Me - 2025-10-18 - Ally Summers, Austin Pierce - My Own Title.mp4")

def test_not_renamed_match_stays_soft_with_reason(env):
    """If the rename cannot happen (here: the file is gone), the match is Soft, rename_pending=1, and the reason is returned."""
    c, root = env
    fid, p = scene(c, root, "Family Strokes", "whatever.mp4")
    os.remove(p)
    r = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": SID})
    assert r.status_code == 200 and r.json["soft_why"] == "not renamed" and "missing on disk" in r.json["rename_note"]
    assert state(fid)["pending"] == 1

def test_ambiguous_scan_result_is_not_half_applied(env, monkeypatch):
    c, root = env
    fid, p = scene(c, root, "Sis Loves Me", "SisLovesMe Ally Summers Exclusive.mp4")
    monkeypatch.setattr(tpdb, "identify", lambda tok, path: dict(scene=SLM, score=8, why=["studio", "title"], confident=True, runner_up=8))
    assert app.start_tpdb_job([fid], wait=True)
    st = state(fid); assert st["tpdb_id"] is None and st["soft"] == "unmatched" and st["path"] == p
    assert app.TP.get("ambiguous") == 1
