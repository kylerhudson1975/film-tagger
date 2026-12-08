"""Find Gallery: prefix parsing/matching, search strategy, result parsing, ranking, URL normalising, review block,
download job (subprocess mocked: nothing is downloaded). Run: python -m pytest tests/test_findgallery.py"""
import os, sys, tempfile, time, json
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import app, db, findgallery as fg, gallery
REAL_EXPECTED = fg.expected_count; REAL_SET_LINKS = fg.set_links

FORM = '''<form id="searchform"><select class="primary" id="prefixchoice" name="prefixchoice[]" multiple>
<option value="" selected>(any prefix)</option><option value="SunsetStudios_com" class="" >SunsetStudios</option>
<option value="angels_love" class="" >Angels.Love</option><option value="Other_net" class="" >Other</option></select></form>'''
def post(tid, pid, title):
    return (f'<li id="post_{pid}"><h2>Thread: <a href="threads/{tid}-slug-here" title="{title}">{title}</a></h2>'
            f'<h3 class="posttitle">X <a href="threads/{tid}-slug-here?p={pid}&amp;highlight=a#post{pid}">{title}</a></h3></li>')
RESULTS = ("<html>" + post(111, 9001, "2024.03.09 - Ann Example &amp; Bea Sample - Whatever (x50)")
           + post(222, 9002, "SunsetStudios.com - Ann Example - Something (Mar 1, 2024)")
           + post(111, 9003, "2024.03.09 - Ann Example &amp; Bea Sample - Whatever (x50)") + post(333, 9004, "Unrelated Person set") + "</html>")

@pytest.fixture(autouse=True)
def reset(monkeypatch):
    fg._CACHE.clear(); fg._STATE["last"] = 0; fg._PREFIX.update(at=0, list=[], forum=None); fg.DL.clear(); fg.DL["running"] = False
    monkeypatch.setattr(fg, "MIN_GAP_S", 0)
    monkeypatch.setattr(fg, "expected_count", lambda url: None)  # no real forum fetch from downloads
    monkeypatch.setattr(fg, "set_links", lambda url: ([], []))
    import tpdb; monkeypatch.setattr(tpdb, "call", lambda *a, **k: {"data": []})  # never reach the real ThePornDB
    app.FG_KNOWN.clear(); app.FG_ALIAS.clear()
    pf = os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "vg_prefixes.json")
    if os.path.exists(pf): os.remove(pf)

def test_prefixes_and_match():
    pl = fg.parse_prefixes(FORM)
    assert pl == [("SunsetStudios_com", "SunsetStudios"), ("angels_love", "Angels.Love"), ("Other_net", "Other")]
    assert fg.match_prefix(["Sunset Studios"], pl) == "SunsetStudios_com"
    assert fg.match_prefix(["Angels Love", "angels.love"], pl) == "angels_love"
    assert fg.match_prefix(["Nope Studio"], pl) is None

def test_parse_results_dedup_and_post_url():
    r = fg.parse_results(RESULTS)
    assert [x["thread_id"] for x in r] == ["111", "222", "333"]
    assert r[0]["title"] == "2024.03.09 - Ann Example & Bea Sample - Whatever (x50)"
    assert r[0]["url"] == "https://vipergirls.to/threads/111" and r[0]["post_url"] == "https://vipergirls.to/threads/111?p=9001#post9001"
    th = '<a href="threads/444-x" id="thread_title_444">Thread view title</a>'
    assert fg.parse_results(th)[0]["thread_id"] == "444"

def test_rank_by_performers_studio_date_not_title():
    r = fg.rank(fg.parse_results(RESULTS), ["Ann Example", "Bea Sample"], ["Sunset Studios"], "2024-03-09")
    assert r[0]["thread_id"] == "111" and r[0]["performers_found"] == 2 and r[0]["date_boost"] == 0.5
    assert r[1]["thread_id"] == "222" and r[1]["studio_found"] and r[1]["performers_found"] == 1
    assert r[-1]["thread_id"] == "333" and r[-1]["score"] == 0

def test_normalize_url():
    n = fg.normalize_url
    assert n("https://vipergirls.to/threads/7705029-Some-Thread-(x56)") == "https://vipergirls.to/threads/7705029"
    assert n("https://vipergirls.to/threads/7604008-2017-x?s=0e1f3aa568e4dd9b25d0af5b05a50072") == "https://vipergirls.to/threads/7604008"
    assert n("vipergirls.to/threads/7705029-x?p=122855466&highlight=a#post122855466") == "https://vipergirls.to/threads/7705029?p=122855466#post122855466"
    assert n("https://vipergirls.to/threads/1-x?s=abc&amp;p=55#post55") == "https://vipergirls.to/threads/1?p=55#post55"
    assert n("https://vipergirls.to/posts/42") is None and n("https://example.com/threads/1") is None and n("") is None

# gallery-dl's own vipergirls extractor regexes (copied from gallery-dl 1.32.17; checked live against the installed package when available)
_VG_BASE = r"(?:https?://)?(?:www\.)?(?:viper(?:(?:girls)?\.to|bb\.rocks|kats\.eu|ohilia\.art|proxy\.org|vault\.link)|planetviper\.club)"
VG_PATTERNS = [_VG_BASE + r"/threads/(\d+)(?:-[^/?#]+)?(/page\d+)?(?:$|#|\?(?!p=))",
               _VG_BASE + r"/threads/(\d+)(?:-[^/?#]+)?\?p=\d+[^#]*#post(\d+)"]
try:
    from gallery_dl.extractor import vipergirls as _vg  # test only; the app never imports gallery_dl
    VG_PATTERNS = [_vg.VipergirlsThreadExtractor.pattern, _vg.VipergirlsPostExtractor.pattern]
except Exception: pass

def test_built_urls_match_gallery_dl_extractor():
    import re
    built = [x[k] for x in fg.parse_results(RESULTS) + fg.parse_results(WGP_RES) for k in ("url", "post_url") if x.get(k)]
    built += [fg.normalize_url(u) for u in ("https://vipergirls.to/threads/7604008-2017-05-22-A?s=0e1f",
              "https://vipergirls.to/threads/7604008-x?s=0e1f&amp;p=120524599#post120524599", "vipergirls.to/threads/5#post9")]
    assert "https://vipergirls.to/threads/7604008?p=120524599#post120524599" in built
    for u in built:
        assert any(re.match(p, u) for p in VG_PATTERNS), u

def scene(cl, notes=None, studio="Sunset Studios", cast="Ann Example, Bea Sample", tid="m1"):
    root = tempfile.mkdtemp(); p = os.path.join(root, "v.mp4"); open(p, "wb").write(b"x")
    c = db.connect()
    fid = c.execute("INSERT INTO films(title,kind,studio,cast_,release_date,notes,tpdb_id) VALUES('T','scene',?,?,'2024-03-09',?,?)", (studio, cast, notes, tid)).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, p)); c.commit()
    return fid, p

def test_search_endpoint_strategy(monkeypatch):
    calls = []
    def http(url, data=None, timeout=30):
        if data is None: return FORM
        calls.append((data["query"], data.get("prefixchoice[]")))
        return "<html></html>" if data.get("prefixchoice[]") else RESULTS
    monkeypatch.setattr(fg, "http", http)
    cl = app.app.test_client(); fid, _ = scene(cl)
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    P = ["SunsetStudios_com"]
    # prefix steps empty -> no-prefix performer retry (studio name left out) finds results and stops
    assert calls == [("Ann Example", P), ("Bea Sample", P), ("Ann Example", None)]
    assert d["default_query"] == "Ann Example Bea Sample Sunset Studios" and d["prefix"] == "SunsetStudios_com"
    assert d["results"][0]["thread_id"] == "111" and len(d["tried"]) == 3
    # cached: no new HTTP call
    cl.post(f"/api/films/{fid}/findgallery/search", json={}); assert len(calls) == 3
    # custom query, prefix off
    cl.post(f"/api/films/{fid}/findgallery/search", json={"query": "Ann Example", "prefix": False})
    assert calls[-1] == ("Ann Example", None)

def test_rate_limit(monkeypatch):
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=30: FORM if data is None else RESULTS)
    monkeypatch.setattr(fg, "MIN_GAP_S", 20)
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Unknown Studio")
    assert cl.post(f"/api/films/{fid}/findgallery/search", json={"query": "a b"}).status_code == 200
    r = cl.post(f"/api/films/{fid}/findgallery/search", json={"query": "c d"})
    assert r.status_code == 429 and r.json["wait"] > 0

def test_review_blocked(monkeypatch):
    monkeypatch.setattr(fg, "http", lambda *a, **k: pytest.fail("no HTTP for review scenes"))
    cl = app.app.test_client(); fid, _ = scene(cl, notes="Review by hand")
    assert cl.post(f"/api/films/{fid}/findgallery/search", json={}).status_code == 403
    assert cl.post(f"/api/films/{fid}/findgallery/download", json={"url": "https://vipergirls.to/posts/1"}).status_code == 403

class FakeProc:
    def __init__(self, cmd, **kw):
        self.cmd = cmd; self.returncode = None; self.pid = 1; self.stderr = None
        dest = cmd[cmd.index("-D") + 1]; os.makedirs(dest, exist_ok=True)
        open(os.path.join(dest, "a.jpg"), "wb").write(b"\xff" * 20000)   # kept
        open(os.path.join(dest, "removed.png"), "wb").write(b"\x00" * 503)  # placeholder, removed
        FakeProc.last = self
    def poll(self): self.returncode = 0; return 0
    def wait(self, timeout=None): return 0
    def terminate(self): pass

def test_download_job_mocked(monkeypatch):
    cl = app.app.test_client(); fid, p = scene(cl)
    monkeypatch.setattr(fg.subprocess, "Popen", FakeProc)
    r = cl.post(f"/api/films/{fid}/findgallery/download", json={"url": "https://vipergirls.to/threads/5-x?p=77#post77"}).json
    assert r["ok"] and r["url"] == "https://vipergirls.to/threads/5?p=77#post77"
    for _ in range(50):
        if not fg.DL.get("running"): break
        time.sleep(0.1)
    cmd = FakeProc.last.cmd
    assert cmd[1:3] == ["-m", "gallery_dl"] and cmd[cmd.index("-D") + 1] == gallery.canonical_dir(p) and cmd[-1] == "https://vipergirls.to/threads/5?p=77#post77"
    assert fg.DL["files"] == 1 and fg.DL["removed"] == 1 and not fg.DL["error"]
    assert cl.get(f"/api/films/{fid}").json["gallery_count"] == 1
    # existing non-empty gallery needs confirmation
    r = cl.post(f"/api/films/{fid}/findgallery/download", json={"url": "https://vipergirls.to/threads/5"})
    assert r.status_code == 409 and r.json["confirm"] and r.json["existing"] == 1
    assert cl.post(f"/api/films/{fid}/findgallery/download", json={"url": "https://bad.example/x"}).status_code == 400

# Kyle's first real test: unlinked scene (cast is the run-on title), guest links carry ?s=<session>.
WGP_FORM = '<select name="prefixchoice[]" multiple><option value="" selected>(any prefix)</option><option value="WhenGirlsPlay_com" class="" >WhenGirlsPlay</option></select>'
def guest_post(tid, slug, pid, title):
    return (f'<li class="imodselector postbit" id="post_{pid}"><div class="username_container"><h2>Thread: '
            f'<a href="threads/{tid}-{slug}?s=0e1f3aa568e4dd9b25d0af5b05a50072" title="{title}">{title}</a></h2></div>'
            f'<h3 class="posttitle"><a href="threads/{tid}-{slug}?s=0e1f3aa568e4dd9b25d0af5b05a50072&amp;p={pid}#post{pid}">{title}</a></h3></li>')
WGP_RES = ("<html>" + guest_post(7700001, "2018-02-26-Other-Girl-amp-Elena-Koshka-X", 122389504, "2018.02.26 - Other Girl &amp; Elena Koshka - X (x107)")
           + guest_post(7604008, "2017-05-22-Aubrey-Sinclair-amp-Elena-Koshka-Painting-Her-Pussy-(x104)", 120524599,
                        "2017.05.22 - Aubrey Sinclair &amp; Elena Koshka - Painting Her Pussy (x104)") + "</html>")

def test_guest_session_links_parse():
    r = fg.parse_results(WGP_RES)
    assert [x["thread_id"] for x in r] == ["7700001", "7604008"]
    assert r[1]["post_url"] == "https://vipergirls.to/threads/7604008?p=120524599#post120524599"

def test_guess_names():
    assert fg.guess_names("Elena Koshka Aubrey Sinclair", ["When Girls Play"]) == ["Elena Koshka", "Aubrey Sinclair"]
    assert fg.guess_names("WhenGirlsPlay Elena Koshka Aubrey Sinclair", ["When Girls Play"]) == ["Elena Koshka", "Aubrey Sinclair"]

def test_unlinked_scene_finds_thread(monkeypatch):
    calls = []
    def http(url, data=None, timeout=30):
        if data is None: return WGP_FORM
        calls.append((data["query"], data.get("prefixchoice[]")))
        return WGP_RES if data["query"] == "Elena Koshka" else "<html>no matches</html>"
    monkeypatch.setattr(fg, "http", http)
    c = db.connect(); c.executescript(app.peoplemod.PEOPLE_SCHEMA); app.peoplemod.migrate(c)
    for n in ("Elena Koshka", "Aubrey Sinclair"):
        c.execute("INSERT OR IGNORE INTO people(name, name_norm) VALUES(?,?)", (n, db.fold(n)))
    c.commit()
    cl = app.app.test_client(); fid, _ = scene(cl, studio="When Girls Play", cast="Elena Koshka Aubrey Sinclair", tid=None)
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert d["prefix"] == "WhenGirlsPlay_com"
    assert calls == [("Elena Koshka", ["WhenGirlsPlay_com"])]
    assert d["results"][0]["thread_id"] == "7604008" and d["results"][0]["performers_found"] == 2

# Hang fix: timeouts, lock always released, capped steps, time budget, progress status.
def test_http_timeout_passed_and_lock_released_on_error(monkeypatch):
    seen = []
    def http(url, data=None, timeout=None):
        seen.append(timeout); raise TimeoutError("timed out")
    monkeypatch.setattr(fg, "http", http)
    with pytest.raises(TimeoutError): fg.search("a b", None)
    assert seen == [fg.HTTP_TIMEOUT_S] and fg.HTTP_TIMEOUT_S <= 20
    assert not fg._LOCK.locked()

def test_endpoint_timeout_gives_502_and_releases(monkeypatch):
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else (_ for _ in ()).throw(TimeoutError("timed out")))
    cl = app.app.test_client(); fid, _ = scene(cl)
    r = cl.post(f"/api/films/{fid}/findgallery/search", json={})
    assert r.status_code == 502 and "did not answer" in r.json["error"]
    assert not fg._LOCK.locked() and cl.get("/api/findgallery/status").json["search"] is None

def test_held_lock_gives_429_not_hang(monkeypatch):
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else pytest.fail("no search while locked"))
    fg._LOCK.acquire()
    try:
        t = time.time(); cl = app.app.test_client(); fid, _ = scene(cl)
        r = cl.post(f"/api/films/{fid}/findgallery/search", json={"query": "x y"})
        assert r.status_code == 429 and time.time() - t < 5
    finally: fg._LOCK.release()

def test_steps_capped(monkeypatch):
    calls = []
    def http(url, data=None, timeout=None):
        if data is None: return FORM
        calls.append(data["query"]); return "<html></html>"
    monkeypatch.setattr(fg, "http", http)
    cl = app.app.test_client(); fid, _ = scene(cl, cast="Ann Example, Bea Sample, Cat Third, Dee Fourth")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert len(calls) <= fg.MAX_STEPS == 7 and d["results"] == []

def test_time_budget_stops_new_steps(monkeypatch):
    calls = []
    def http(url, data=None, timeout=None):
        if data is None: return FORM
        calls.append(data["query"]); return "<html></html>"
    monkeypatch.setattr(fg, "http", http); monkeypatch.setattr(fg, "SEARCH_BUDGET_S", -1)
    cl = app.app.test_client(); fid, _ = scene(cl)
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert len(calls) == 1 and d["tried"][-1].get("skipped") == "time limit"

def test_single_performer_charity_case(monkeypatch):
    form = '<select name="prefixchoice[]"><option value="Cum4K_com" class="" >Cum4K</option></select>'
    res = "<html>" + guest_post(4228056, "Charity-Crawford-Creampies-For-Charity-50x-1500x1000-01-15-2019", 41239419,
                                "Charity Crawford - Creampies For Charity  50x 1500x1000 01-15-2019") + "</html>"
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: form if data is None else res)
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Cum 4K", cast="Charity Crawford")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert d["prefix"] == "Cum4K_com" and d["results"][0]["thread_id"] == "4228056"

# Stall fix: gallery-dl writing lots of warnings must not block (a full, unread stderr pipe froze it at 0 files).
def test_noisy_subprocess_does_not_stall(monkeypatch, tmp_path):
    script = ("import sys,os\nd=sys.argv[1]\nfor i in range(5000): sys.stderr.write('[vipr][warning] noisy line %d\\n' % i)\n"
              "os.makedirs(d, exist_ok=True); open(os.path.join(d,'a.jpg'),'wb').write(b'x'*20000)\nsys.stderr.write('done\\n')\n")
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script, dest, url])  # URL last, like gallery-dl (a retry inserts --sleep-request before it)
    dest = str(tmp_path / "v - GALLERY"); t = time.time()
    fg.run_download("https://vipergirls.to/threads/1", dest, timeout=30)
    assert time.time() - t < 20 and not fg.DL["error"] and fg.DL["files"] == 1 and fg.DL["rc"] == 0
    assert fg.log_tail(fg.DL["log"]) == "done"

def test_dead_set_stops_early_with_plain_message(monkeypatch, tmp_path):
    script = ("import sys,time\nfor i in range(200):\n sys.stderr.write('[vipr][error] NotFoundError: Requested image could not be found\\n'); sys.stderr.flush(); time.sleep(0.01)\n")
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script, dest, url])  # URL last, like gallery-dl (a retry inserts --sleep-request before it)
    dest = tmp_path / "v - GALLERY"
    fg.run_download("https://vipergirls.to/threads/1", str(dest), timeout=30)
    assert fg.DL["files"] == 0 and fg.DL["error"] == fg.MISSING_MSG and "missing" in fg.DL["error"]
    assert not dest.exists()  # empty folder removed

def test_zero_files_other_error_message(monkeypatch, tmp_path):
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", "import sys; sys.stderr.write('[x][error] boom\\n'); sys.exit(1)"])
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "w - GALLERY"), timeout=30)
    assert fg.DL["error"].startswith("No images were downloaded") and "boom" in fg.DL["error"]

def test_placeholders_removed_and_dead_set_message(monkeypatch, tmp_path):
    # 12 Imagetwist 'deleted' placeholders (8183 bytes) and 4 identical 30 KB placeholders -> nothing real kept
    script = ("import sys,os,time\nd=sys.argv[1]; os.makedirs(d, exist_ok=True)\n"
              "for i in range(12): open(os.path.join(d,'it%d.jpg'%i),'wb').write(b'\\x01'*8183)\n"
              "for i in range(4): open(os.path.join(d,'dup%d.jpg'%i),'wb').write(b'\\x02'*30000)\n")
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script, dest, url])  # URL last, like gallery-dl (a retry inserts --sleep-request before it)
    dest = tmp_path / "p - GALLERY"
    fg.run_download("https://vipergirls.to/threads/1", str(dest), timeout=30)
    assert fg.DL["files"] == 0 and fg.DL["removed"] == 16 and fg.DL["error"] == fg.MISSING_MSG and "deleted" in fg.DL["error"]
    assert not dest.exists()

def test_real_photos_kept_next_to_placeholders(tmp_path):
    d = tmp_path / "g"; d.mkdir()
    for i in range(3): (d / f"real{i}.jpg").write_bytes(bytes([i]) * 40000)  # same size, different content: kept
    (d / "ph.jpg").write_bytes(b"\x00" * 8183)
    assert fg.cleanup(str(d)) == 1 and sorted(x.name for x in d.iterdir()) == ["real0.jpg", "real1.jpg", "real2.jpg"]


# Search only in 'Adult Photo Sets' (+ subforums), id read from the search form
FORUM_FORM = (FORM.replace("</form>", "") + '<select name="forumchoice[]" multiple><option value="" selected>Search All Open Forums</option>'
              '<option value="235" class="d0" > Adult Photo Sets</option><option value="304" class="d1" > Hardcore Photo Sets</option></select></form>')

def test_parse_forum_id():
    assert fg.parse_forum_id(FORUM_FORM) == "235" and fg.parse_forum_id("<html></html>") is None

def test_every_step_restricted_to_forum(monkeypatch):
    sent = []
    def http(url, data=None, timeout=None):
        if data is None: return FORUM_FORM.replace('value="235"', 'value="999"')
        sent.append((data["forumchoice[]"], data["childforums"])); return "<html></html>"
    monkeypatch.setattr(fg, "http", http)
    cl = app.app.test_client(); fid, _ = scene(cl)
    cl.post(f"/api/films/{fid}/findgallery/search", json={})
    assert len(sent) == 6 and all(x == (["999"], "1") for x in sent)  # every step (incl. noprefix + last name) stays in the forum

def test_forum_fallback_with_warning(monkeypatch, caplog):
    sent = []
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else sent.append(data["forumchoice[]"]) or "<html></html>")
    cl = app.app.test_client(); fid, _ = scene(cl)
    with caplog.at_level("WARNING"): cl.post(f"/api/films/{fid}/findgallery/search", json={"query": "a b"})
    assert sent == [[fg.FORUM_FALLBACK]] and "Adult Photo Sets" in caplog.text


# 'Cum Fetish' (Octavia Red, Brad Sterling): the thread title leaves out the male co-star, so ANDing both names found nothing.
def test_first_performer_alone_first_and_wide_last(monkeypatch):
    form = '<select name="prefixchoice[]"><option value="Cum4K_com" class="" >Cum4K</option></select>'
    res = "<html>" + guest_post(7578943, "Octavia-Red-Cum-Fetish-06-Dec", 1, "Octavia Red - Cum Fetish 06 Dec") + "</html>"
    sent = []
    def http(url, data=None, timeout=None):
        if data is None: return form
        sent.append((data["query"], data.get("prefixchoice[]"), data["forumchoice[]"]))
        return res if data["query"] == "Octavia Red" else "<html></html>"
    monkeypatch.setattr(fg, "http", http)
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Cum 4K", cast="Octavia Red, Brad Sterling")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert sent == [("Octavia Red", ["Cum4K_com"], [fg.FORUM_FALLBACK])] and d["results"][0]["thread_id"] == "7578943"

def test_no_all_forums_step_and_cache_key_has_forum(monkeypatch):
    sent = []
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else sent.append(data["forumchoice[]"]) or "<html></html>")
    cl = app.app.test_client(); fid, _ = scene(cl, cast="Ann Example")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert sent and all(x == [fg.FORUM_FALLBACK] for x in sent) and not any(t.get("all_forums") for t in d["tried"])
    fg._PREFIX["forum"] = "777"; n = len(sent)
    fg.search("Ann Example", "SunsetStudios_com")
    assert len(sent) == n + 1  # different forum -> not served from the old cache

# Thread 10331171: the search hit was a reply post with no images; the set is in post 1, so retry with the whole thread.
def test_empty_post_retries_whole_thread(monkeypatch, tmp_path):
    script = ("import sys,os\nd,u=sys.argv[1],sys.argv[2]\nos.makedirs(d, exist_ok=True)\n"
              "if '?p=' not in u:\n for i in range(3): open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i])*20000)\n")
    urls = []
    def cmd(url, dest): urls.append(url); return [sys.executable, "-c", script, dest, url]
    monkeypatch.setattr(fg, "gallery_dl_cmd", cmd)
    fg.run_download("https://vipergirls.to/threads/10331171?p=170849740#post170849740", str(tmp_path / "g"), timeout=30)
    assert urls == ["https://vipergirls.to/threads/10331171?p=170849740#post170849740", "https://vipergirls.to/threads/10331171"]
    assert fg.DL["files"] == 3 and not fg.DL["error"]

def test_thread_url_not_retried(monkeypatch, tmp_path):
    urls = []
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: urls.append(url) or [sys.executable, "-c", "pass"])
    fg.run_download("https://vipergirls.to/threads/5", str(tmp_path / "h"), timeout=30)
    assert urls == ["https://vipergirls.to/threads/5"] and fg.DL["error"].startswith("No images")

# Aliases: 'Semen Desires' (Tori Mack) is posted under her alias 'Tiana Blow'.
SD_FORM = '<select name="prefixchoice[]"><option value="Cum4K_com" class="" >Cum4K</option></select>'
SD_RES = "<html>" + guest_post(7830780, "Semen-Desires-Tiana-Blow-14-Feb", 1, "Semen Desires - Tiana Blow 14 Feb") + "</html>"

def _sd_http(sent):
    def http(url, data=None, timeout=None):
        if data is None: return SD_FORM
        sent.append((data["query"], data.get("prefixchoice[]"), data["forumchoice[]"]))
        return SD_RES if data["query"] == "Tiana Blow" else "<html></html>"
    return http

def test_alias_from_tpdb_cached_add_only(monkeypatch):
    sent = []; app.FG_ALIAS.clear()
    monkeypatch.setattr(fg, "http", _sd_http(sent))
    import tpdb
    monkeypatch.setattr(tpdb, "call", lambda path, token, **q: {"data": [{"id": "p1", "name": "Tori Mack", "aliases": ["Tiana Blow", "Tori"]}]})
    c = db.connect(); db.set_setting(c, "tpdb_key", "dummy"); c.executescript(app.peoplemod.PEOPLE_SCHEMA); app.peoplemod.migrate(c)
    c.execute("INSERT INTO people(name, name_norm, aliases) VALUES('Tori Mack', ?, ?)", (db.fold("Tori Mack"), '["Kyle Set Alias X"]')); c.commit()
    db._AG["key"] = None
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Cum 4K", cast="Tori Mack, Quinton James")
    # DB alias 'Kyle Set Alias X' exists, so the DB is used first; drop it to exercise ThePornDB
    c.execute("UPDATE people SET aliases='[\"Tori\"]' WHERE name_norm=?", (db.fold("Tori Mack"),)); c.commit(); db._AG["key"] = None
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    P = ["Cum4K_com"]; F = [fg.FORUM_FALLBACK]
    assert sent == [("Tori Mack", P, F), ("Quinton James", P, F), ("Tiana Blow", P, F)]
    assert d["results"][0]["thread_id"] == "7830780" and d["results"][0]["matched"] == ["Tiana Blow"]
    assert d["aliases"]["Tori Mack"] == {"names": ["Tiana Blow"], "source": "tpdb"}
    al = json.loads(c.execute("SELECT aliases FROM people WHERE name_norm=?", (db.fold("Tori Mack"),)).fetchone()[0])
    assert al == ["Tori", "Tiana Blow"]  # add-only: the existing entry stays

def test_alias_from_db_no_tpdb(monkeypatch):
    sent = []; app.FG_ALIAS.clear()
    monkeypatch.setattr(fg, "http", _sd_http(sent))
    import tpdb
    monkeypatch.setattr(tpdb, "call", lambda *a, **k: pytest.fail("DB alias known: no ThePornDB call"))
    c = db.connect(); c.executescript(app.peoplemod.PEOPLE_SCHEMA); app.peoplemod.migrate(c)
    c.execute("INSERT INTO people(name, name_norm, aliases) VALUES('Tori Mackk', ?, ?)", (db.fold("Tori Mackk"), '["Tiana Blow"]')); c.commit(); db._AG["key"] = None
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Cum 4K", cast="Tori Mackk")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert d["aliases"]["Tori Mackk"]["source"] == "db" and d["results"][0]["thread_id"] == "7830780"

def test_rank_alias_counts_as_performer():
    r = fg.rank([dict(title="Semen Desires - Tiana Blow 14 Feb")], [["Tori Mack", "Tiana Blow"], ["Quinton James"]], ["Cum 4K"])
    assert r[0]["performers_found"] == 1 and r[0]["matched"] == ["Tiana Blow"]

# Last-name fallback: ThePornDB only knows 'Tianna Blow'/'Tatiana Blow'; the thread says 'Tiana Blow'. 'Blow' + Cum4K finds it.
def test_last_name_fallback(monkeypatch):
    sent = []; app.FG_ALIAS.clear()
    def http(url, data=None, timeout=None):
        if data is None: return SD_FORM
        sent.append((data["query"], data.get("prefixchoice[]"), data["forumchoice[]"]))
        return SD_RES if data["query"] == "Blow" else "<html></html>"
    monkeypatch.setattr(fg, "http", http)
    import tpdb
    monkeypatch.setattr(tpdb, "call", lambda path, token, **q: {"data": [{"id": "p", "name": "Tori Macke", "aliases": ["Tianna Blow", "Tatiana Blow"]}]})
    c = db.connect(); db.set_setting(c, "tpdb_key", "dummy"); c.executescript(app.peoplemod.PEOPLE_SCHEMA); app.peoplemod.migrate(c)
    c.execute("INSERT INTO people(name, name_norm, aliases) VALUES('Quinton Jamez', ?, ?)", (db.fold("Quinton Jamez"), '["James Quintonz", "Quintin Jamez"]')); c.commit(); db._AG["key"] = None
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Cum 4K", cast="Tori Macke, Quinton Jamez")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    P = ["Cum4K_com"]
    assert [x[0] for x in sent] == ["Tori Macke", "Quinton Jamez", "Tianna Blow", "Tatiana Blow", "Tori Macke Quinton Jamez Cum 4K", "Macke", "Blow"]
    assert len(sent) <= fg.MAX_STEPS == 7 and all(x[2] == [fg.FORUM_FALLBACK] for x in sent)  # co-star aliases trimmed, forum kept
    assert all(x[1] == P for x in sent if x[0] in ("Macke", "Blow"))
    r = d["results"][0]
    assert r["thread_id"] == "7830780" and r["last_name_match"] and d["tried"][-1]["last_name"]

def test_no_last_name_step_without_prefix(monkeypatch):
    sent = []
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else sent.append(data["query"]) or "<html></html>")
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Unknown Studio", cast="Al Bo")
    cl.post(f"/api/films/{fid}/findgallery/search", json={})
    assert sent == ["Al Bo Unknown Studio"]  # no prefix -> no last-name step ('Bo' would be too short anyway)

# Titles never become keywords: run-on casts keep only known performer pairs; unknown -> empty query with a hint.
def _no_title_words(queries, title):
    tw = {w.lower() for w in title.split() if len(w) > 2}
    return all(not (set(q.lower().split()) & tw) for q in queries)

def test_runon_cast_keeps_only_known_pairs(monkeypatch):
    sent = []; app.FG_KNOWN.clear(); app.FG_ALIAS.clear()
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else sent.append(data["query"]) or "<html></html>")
    import tpdb
    monkeypatch.setattr(tpdb, "call", lambda path, token, **q: {"data": [{"id": 1, "name": "Chloe Rosey", "aliases": []}]} if q.get("q") == "Chloe Rosey" else {"data": []})
    c = db.connect(); db.set_setting(c, "tpdb_key", "dummy"); c.commit()
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Sunset Studios", cast="SunsetStudios Chloe Rosey Come Fetch Me", tid=None)
    c.execute("UPDATE films SET title='SunsetStudios Chloe Rosey Come Fetch Me' WHERE id=?", (fid,)); c.commit()
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert d["default_query"] == "Chloe Rosey Sunset Studios"
    assert sent and _no_title_words(sent, "Come Fetch Me")

def test_unknown_names_give_empty_query_and_hint(monkeypatch):
    app.FG_KNOWN.clear()
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else pytest.fail("no search without names"))
    import tpdb
    monkeypatch.setattr(tpdb, "call", lambda *a, **k: {"data": []})
    c = db.connect(); db.set_setting(c, "tpdb_key", "dummy"); c.commit()
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Sunset Studios", cast="Some Random Title Words Here", tid=None)
    r = cl.post(f"/api/films/{fid}/findgallery/search", json={})
    assert r.status_code == 400 and r.json["default_query"] == "" and "add performers or type a name" in r.json["error"]

def test_matched_scene_trusts_cast_and_no_title(monkeypatch):
    sent = []
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: FORM if data is None else sent.append(data["query"]) or "<html></html>")
    cl = app.app.test_client(); fid, _ = scene(cl, cast="Ann Example, Bea Sample")
    c = db.connect(); c.execute("UPDATE films SET tpdb_id='x1', title='Painting Party Time' WHERE id=?", (fid,)); c.commit()
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert d["default_query"] == "Ann Example Bea Sample Sunset Studios" and _no_title_words(sent, "Painting Party Time")

def test_rank_has_no_title_word_boost():
    a = fg.rank([dict(title="Ann Example - Painting Party Time")], ["Ann Example"], [], None)[0]
    b = fg.rank([dict(title="Ann Example - something else")], ["Ann Example"], [], None)[0]
    assert a["score"] == b["score"]

# Thread 2358460: posts embed promo images from images.passionhdfan.com (NXDOMAIN) before the real imx.to set;
# gallery-dl retried every dead image and saved nothing. Stop on repeated DNS failures and skip that host.
DNS_LINE = "[downloader.http][warning] NameResolutionError: Failed to resolve 'images.deadfan.com' ([Errno 11001] getaddrinfo failed)\\n"

def test_dead_host_skipped_and_rest_downloaded(monkeypatch, tmp_path):
    hang = "import sys,time\nfor i in range(500): sys.stderr.write(%r); sys.stderr.flush(); time.sleep(0.05)\n" % DNS_LINE.replace("\\n", "\n")
    ok = "import sys,os\nd=sys.argv[1]; os.makedirs(d, exist_ok=True)\nfor i in range(3): open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i+1])*20000)\n"
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", hang])
    files = {}
    def ifc(path, dest): files["urls"] = open(path).read().split(); return [sys.executable, "-c", ok, dest]
    monkeypatch.setattr(fg, "input_file_cmd", ifc)
    monkeypatch.setattr(fg, "list_urls", lambda u: ["http://images.deadfan.com/a.jpg", "https://imx.to/img-1.html", "https://imx.to/img-2.html"])
    monkeypatch.setattr(fg, "resolves", lambda h: h != "images.deadfan.com")
    t = time.time(); fg.run_download("https://vipergirls.to/threads/2358460", str(tmp_path / "g"), timeout=60)
    assert time.time() - t < 15 and files["urls"] == ["https://imx.to/img-1.html", "https://imx.to/img-2.html"]
    assert fg.DL["files"] == 3 and not fg.DL["error"]

def test_only_dead_host_clear_message(monkeypatch, tmp_path):
    hang = "import sys,time\nfor i in range(500): sys.stderr.write(%r); sys.stderr.flush(); time.sleep(0.05)\n" % DNS_LINE.replace("\\n", "\n")
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", hang])
    monkeypatch.setattr(fg, "list_urls", lambda u: ["http://images.deadfan.com/a.jpg"])
    fg.run_download("https://vipergirls.to/threads/9", str(tmp_path / "g"), timeout=60)
    assert fg.DL["files"] == 0 and "no longer exists (images.deadfan.com)" in fg.DL["error"]

def test_live_urls_filters_unresolvable():
    keep, dead = fg.live_urls(["http://x.dead/1.jpg", "https://imx.to/i.html"], ok=lambda h: h == "imx.to")
    assert keep == ["https://imx.to/i.html"] and dead == {"x.dead"}

# Thread 7285707: vipr.im answered 'not found' for 37 of 75 pages; the set must continue past each failure, the failed
# ones are retried (slower), the dead-set stop only applies while nothing is saved, and the panel says how many failed.
def test_failures_after_successes_retried_and_counted(monkeypatch, tmp_path):
    script = ("import sys,os\nd=sys.argv[1]; slow='--sleep-request' in sys.argv; os.makedirs(d, exist_ok=True)\n"
              "for i in range(75):\n"
              " bad = (i%2 and not slow) or i in (40,50,60)\n"
              " if bad: sys.stderr.write('[vipr][error] NotFoundError: Requested image could not be found\\n')\n"
              " elif not os.path.exists(os.path.join(d,'%d.jpg'%i)): open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i+1])*20000)\n"
              "sys.exit(4)\n")
    cmds = []
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script, dest, url])
    real = fg.subprocess.Popen
    monkeypatch.setattr(fg.subprocess, "Popen", lambda c, **k: cmds.append(c) or real(c, **k))
    fg.run_download("https://vipergirls.to/threads/7285707", str(tmp_path / "g"), timeout=60)
    assert fg.DL["files"] == 72 and fg.DL["failed"] == 3 and fg.DL["error"] == "3 failed (image removed from host)"
    assert len(cmds) == 3 and "--sleep-request" in cmds[1]

def test_partial_set_not_stopped_as_dead(monkeypatch, tmp_path):
    script = ("import sys,os\nd=sys.argv[1]; os.makedirs(d, exist_ok=True)\n"
              "for i in range(3): open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i+1])*20000)\n"
              "for i in range(30): sys.stderr.write('[vipr][error] NotFoundError: Requested image could not be found\\n')\n"
              "open(os.path.join(d,'last.jpg'),'wb').write(b'z'*20000)\n")
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script, dest, url])  # URL last, like gallery-dl (a retry inserts --sleep-request before it)
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "g"), timeout=60)
    assert fg.DL["files"] == 4 and fg.DL["error"] == "30 failed (image removed from host)"

def test_expected_count_from_title(monkeypatch):
    monkeypatch.setattr(fg, "expected_count", REAL_EXPECTED)
    for title, n in [("BadMILFS JC Wilds - Keeping Her Happy 75x 1620x1080 08-17-2022", 75), ("Janice - 250x - 1500px", 250), ("x 1620x1080", None)]:
        monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None, t=title: f"<title>{t}</title>")
        assert fg.expected_count("https://vipergirls.to/threads/7285707") == n

# Thread 7285707 posts the 75 photos twice: failed links whose photo came from the other post are not 'failed'.
def test_failed_counted_against_title_count(monkeypatch, tmp_path):
    script = ("import sys,os\nd=sys.argv[1]; os.makedirs(d, exist_ok=True)\n"
              "for i in range(74): open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i+1])*20000)\n"
              "for i in range(41): sys.stderr.write('[vipr][error] NotFoundError: Requested image could not be found\\n')\nsys.exit(4)\n")
    n = []
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: n.append(1) or [sys.executable, "-c", script, dest, url])  # URL last, like gallery-dl (a retry inserts --sleep-request before it)
    monkeypatch.setattr(fg, "expected_count", lambda url: 75)
    fg.run_download("https://vipergirls.to/threads/7285707", str(tmp_path / "g"), timeout=60)
    assert fg.DL["files"] == 74 and fg.DL["failed"] == 1 and fg.DL["error"] == "1 failed (image removed from host)" and len(n) == 3

# Link mode (thread 7285707, set posted twice): only failed links are retried, the second upload fills gaps by
# position, and the failed count is unique photos still missing.
def _post(pid, links): return f'<div id="post_message_{pid}"><blockquote>' + "".join(f'<a href="{u}" target="_blank"><img src="t.jpg" /></a>' for u in links) + '<img src="http://promo.dead/x.jpg" /><a href="https://vipergirls.to/x"><img src="y" /></a></blockquote>'

def test_parse_posts_and_set_links(monkeypatch):
    page = _post(1, ["https://vipr.im/a", "https://vipr.im/b", "https://vipr.im/a"]) + _post(2, []) + _post(3, ["https://vipr.im/c", "https://vipr.im/d"])
    assert fg.parse_posts(page) == [("1", ["https://vipr.im/a", "https://vipr.im/b"]), ("3", ["https://vipr.im/c", "https://vipr.im/d"])]
    monkeypatch.setattr(fg, "set_links", REAL_SET_LINKS); monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: page)
    assert fg.set_links("https://vipergirls.to/threads/7") == (["https://vipr.im/a", "https://vipr.im/b"], ["https://vipr.im/c", "https://vipr.im/d"])
    # a search hit on the later re-upload still keeps the earlier post as the alternate
    assert fg.set_links("https://vipergirls.to/threads/7?p=3#post3") == (["https://vipr.im/c", "https://vipr.im/d"], ["https://vipr.im/a", "https://vipr.im/b"])
    page2 = _post(1, ["https://imgbox.com/cover", "https://vipr.im/a", "https://vipr.im/b"]) + _post(2, ["https://vipr.im/c", "https://vipr.im/d"])
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: page2)
    assert fg.set_links("https://vipergirls.to/threads/7")[1] == ["", "https://vipr.im/c", "https://vipr.im/d"]
    # starting on the second post of a mixed first post (cover + set) still finds the set photos as the alt
    assert fg.set_links("https://vipergirls.to/threads/7?p=2#post2") == (
        ["https://vipr.im/c", "https://vipr.im/d"],
        ["https://vipr.im/a", "https://vipr.im/b"],
    )

def test_set_links_earlier_reupload_is_alt(monkeypatch):
    """Thread 7872860: first post is imx.to, second is vipr.im. A Download from the later post must still
    keep the live imx.to set as the alternate."""
    page = _post(1, ["https://imx.to/i/a", "https://imx.to/i/b"]) + _post(3, ["https://vipr.im/c", "https://vipr.im/d"])
    monkeypatch.setattr(fg, "set_links", REAL_SET_LINKS)
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: page)
    assert fg.set_links("https://vipergirls.to/threads/7872860?p=3#post3") == (
        ["https://vipr.im/c", "https://vipr.im/d"],
        ["https://imx.to/i/a", "https://imx.to/i/b"],
    )
    assert fg.set_links("https://vipergirls.to/threads/7872860") == (
        ["https://imx.to/i/a", "https://imx.to/i/b"],
        ["https://vipr.im/c", "https://vipr.im/d"],
    )

def test_dead_main_host_uses_other_upload(monkeypatch, tmp_path):
    """When the matched post's host serves only deleted placeholders, use the thread's other upload
    instead of telling the user the gallery was deleted."""
    main = [f"https://i6.vipr.im/i/1/{i}.jpg" for i in range(12)]
    alt = [f"https://image.imx.to/u/i/2023/02/22/{i}.jpg" for i in range(12)]
    monkeypatch.setattr(fg, "set_links", lambda url: (main, alt))
    script = (
        "import sys,os\n"
        "a=sys.argv; d=a[a.index('-D')+1]; e=a[a.index('-e')+1]; urls=open(a[a.index('-i')+1]).read().split()\n"
        "os.makedirs(d, exist_ok=True)\n"
        "for u in urls:\n"
        "    name=u.rsplit('/',1)[1]\n"
        "    if 'vipr.im' in u: open(os.path.join(d,name),'wb').write(b'\\x01'*8183)\n"
        "    else: open(os.path.join(d,name),'wb').write(bytes([int(name.split('.')[0])+1])*20000)\n"
        "open(e,'w').write('')\nsys.exit(0)\n"
    )
    runs = []
    def lc(path, dest, err, slow=False, **kw):
        runs.append(open(path).read().split())
        return [sys.executable, "-c", script, "-D", dest, "-e", err, "-i", path]
    monkeypatch.setattr(fg, "links_cmd", lc)
    dest = tmp_path / "g"
    fg.run_download("https://vipergirls.to/threads/7872860?p=3#post3", str(dest), timeout=60)
    assert len(runs) == 2, runs
    assert all("vipr.im" in u for u in runs[0]) and all("imx.to" in u for u in runs[1])
    assert fg.DL["files"] == 12 and not fg.DL["error"]

def test_link_mode_retries_only_failed(monkeypatch, tmp_path):
    main = [f"https://vipr.im/m{i}" for i in range(75)]; alt = [f"https://vipr.im/a{i}" for i in range(75)]
    monkeypatch.setattr(fg, "set_links", lambda url: (main, alt))
    # host: main links fail on odd i the first time; m10, m20, m30 always fail; alt fills a10, a20 (a30 also gone)
    script = ("import sys,os\na=sys.argv; d=a[a.index('-D')+1]; e=a[a.index('-e')+1]; urls=open(a[a.index('-i')+1]).read().split()\n"
              "slow='--sleep-request' in a; os.makedirs(d, exist_ok=True); bad=[]\n"
              "for u in urls:\n i=int(u.rsplit('/',1)[1][1:]); m=u.rsplit('/',1)[1][0]=='m'\n"
              " if (m and (i in (10,20,30) or (i%2 and not slow))) or (not m and i==30): bad.append(u); continue\n"
              " open(os.path.join(d,'%d.jpg'%i),'wb').write(bytes([i+1])*20000)\n"
              "open(e,'w').write('\\n'.join(bad)+('\\n' if bad else ''))\nsys.exit(4 if bad else 0)\n")
    runs = []
    def lc(path, dest, err, slow=False, **kw): runs.append(len(open(path).read().split())); return [sys.executable, "-c", script, "-D", dest, "-e", err, "-i", path] + (["--sleep-request", "1"] if slow else [])
    monkeypatch.setattr(fg, "links_cmd", lc)
    fg.run_download("https://vipergirls.to/threads/7285707", str(tmp_path / "g"), timeout=60)
    assert runs == [75, 40, 3, 3]  # (2nd retry still recovers nothing here, but the 1st did)  # all, then only the failed ones, then the other upload for the 3 still missing
    assert fg.DL["files"] == 74 and fg.DL["failed"] == 1 and fg.DL["error"] == "1 failed (image removed from host)"

def test_stuck_retry_stops_and_title_caps(monkeypatch, tmp_path):
    main = ["https://imgbox.com/cover"] + [f"https://vipr.im/m{i}" for i in range(75)]
    monkeypatch.setattr(fg, "set_links", lambda url: (main, [""] + [f"https://vipr.im/a{i}" for i in range(75)]))
    monkeypatch.setattr(fg, "expected_count", lambda url: 75)
    script = ("import sys,os\na=sys.argv; d=a[a.index('-D')+1]; e=a[a.index('-e')+1]; urls=open(a[a.index('-i')+1]).read().split()\n"
              "os.makedirs(d, exist_ok=True); bad=[u for u in urls if 'cover' in u or u.endswith(('m5','a5','m6'))]\n"
              "[open(os.path.join(d,u.rsplit('/',1)[1][1:]+'.jpg'),'wb').write(b'q'*20000+u.encode()) for u in urls if u not in bad]\n"
              "open(e,'w').write('\\n'.join(bad)+'\\n')\n")
    runs = []
    monkeypatch.setattr(fg, "links_cmd", lambda path, dest, err, slow=False, **kw: runs.append(len(open(path).read().split())) or [sys.executable, "-c", script, "-D", dest, "-e", err, "-i", path])
    fg.run_download("https://vipergirls.to/threads/7285707", str(tmp_path / "g"), timeout=60)
    assert runs == [76, 3, 2] and fg.DL["files"] == 74 and fg.DL["error"] == "1 failed (image removed from host)"

# ---------- imx.to continue-gate / HTML layout (Nov 2026): gallery-dl still expects the old <a href> markup ----------
IMX_CONTINUE = """<!DOCTYPE html><html><head><title>IMX.to / x.jpg</title></head><body>
<form action="" method="POST"><input type="hidden" name="imgToken" value="tok123" />
<input id="continuebutton" type="submit" name="imgContinue" value="Continue to your image..." /></form></body></html>"""
IMX_VIEW_NEW = """<!DOCTYPE html><html><head><title>IMX.to / becca.jpg</title></head><body>
<a target="_blank"><img class="centred img-full" src="https://image.imx.to/u/i/2026/07/04/6vv4df.jpg" alt="becca.jpg"></a>
<div class='img-meta'>[ FILESIZE <span class='img-meta-v'>397.53 KB</span> ]</div></body></html>"""
IMX_VIEW_OLD = """<!DOCTYPE html><html><body><div style="text-align:center;"><a href="https://imx.to/upload/img/old.jpg">
<img src="https://imx.to/upload/img/old.jpg" title="old.jpg"></a></div>
<div>[ FILESIZE <span>10 KB</span> ]</div></body></html>"""
IMX_REMOVED = """<!DOCTYPE html><html><head><title>IMX.to</title></head><body>
<p class="error">This image has been removed or is missing.</p></body></html>"""

def test_parse_imx_image_url_new_and_old_layouts():
    assert fg.parse_imx_image_url(IMX_VIEW_NEW) == "https://image.imx.to/u/i/2026/07/04/6vv4df.jpg"
    assert fg.parse_imx_image_url(IMX_VIEW_OLD) == "https://imx.to/upload/img/old.jpg"
    assert fg.parse_imx_image_url(IMX_CONTINUE) is None
    assert fg.parse_imx_image_url(IMX_REMOVED) is None

def test_resolve_imx_posts_continue_and_reads_new_layout(monkeypatch):
    calls = []
    def http(url, data=None, timeout=None):
        calls.append((url, data))
        if data is None: return IMX_CONTINUE
        assert data.get("imgToken") == "tok123"
        return IMX_VIEW_NEW
    monkeypatch.setattr(fg, "http", http)
    assert fg.resolve_imx("https://imx.to/i/6vv4df") == "https://image.imx.to/u/i/2026/07/04/6vv4df.jpg"
    assert calls[0][0] == "https://imx.to/i/6vv4df" and calls[0][1] is None
    assert calls[1][1]["imgContinue"] == "Continue to your image..."
    assert fg.resolve_imx("https://vipr.im/abc") == "https://vipr.im/abc"
    monkeypatch.setattr(fg, "http", lambda *a, **k: IMX_REMOVED)
    assert fg.resolve_imx("https://imx.to/i/gone") is None

def test_resolve_links_keeps_positions(monkeypatch):
    monkeypatch.setattr(fg, "resolve_imx", lambda u: "https://image.imx.to/u/i/x.jpg" if "6vv4df" in u else None)
    assert fg.resolve_links(["https://imx.to/i/6vv4df", "https://vipr.im/a", "https://imx.to/i/gone"]) == [
        "https://image.imx.to/u/i/x.jpg", "https://vipr.im/a", ""]

def test_noprefix_fallback_finds_network_prefix_thread(monkeypatch):
    """Step Siblings maps to StepSiblings_com, but TeamSkeet network threads use the TeamSkeet prefix."""
    form = ('<select name="prefixchoice[]"><option value="StepSiblings_com">StepSiblings</option>'
            '<option value="TeamSkeet_com">TeamSkeet</option></select>')
    title = "Becca Blair &amp; Ali Jones - What If We Just did it Together - 24x - (July 04, 2026)"
    res = "<html>" + guest_post(16305350, "Becca-Blair-amp-Ali-Jones", 264129180, title) + "</html>"
    sent = []
    def http(url, data=None, timeout=None):
        if data is None: return form
        sent.append((data["query"], data.get("prefixchoice[]")))
        if data.get("prefixchoice[]"): return "<html></html>"
        return res if data["query"] == "Ali Jones" else "<html></html>"
    monkeypatch.setattr(fg, "http", http)
    cl = app.app.test_client(); fid, _ = scene(cl, studio="Step Siblings", cast="Ali Jones, Becca Blair")
    d = cl.post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert ("Ali Jones", ["StepSiblings_com"]) in sent and ("Becca Blair", ["StepSiblings_com"]) in sent
    assert ("Ali Jones", None) in sent
    assert d["results"][0]["thread_id"] == "16305350"
    assert d["results"][0]["performers_found"] == 2 and d["results"][0]["score"] >= 2.0

def test_run_download_resolves_imx_before_gallery_dl(monkeypatch, tmp_path):
    """Link mode must feed gallery-dl the direct image.imx.to URL, not the host page gallery-dl can't parse."""
    thread = "https://vipergirls.to/threads/16305350"
    # Patch the helpers run_download calls (they run inside a worker thread).
    monkeypatch.setattr(fg, "set_links", lambda url: (["https://imx.to/i/6vv4df"], []))
    monkeypatch.setattr(fg, "resolve_links", lambda urls: [
        "https://image.imx.to/u/i/2026/07/04/6vv4df.jpg" if u else "" for u in urls])
    seen = []
    def popen(cmd, **kw):
        if "-i" in cmd:
            path = cmd[cmd.index("-i") + 1]
            seen.extend([x.strip() for x in open(path, encoding="utf-8") if x.strip()])
        dest = cmd[cmd.index("-D") + 1]
        os.makedirs(dest, exist_ok=True)
        open(os.path.join(dest, "a.jpg"), "wb").write(b"\xff" * 20000)
        class P:
            returncode = None; pid = 1
            def poll(self): self.returncode = 0; return 0
            def wait(self, timeout=None): return 0
            def terminate(self): pass
        return P()
    dest = tmp_path / "g"
    fg.prepare()
    fg.run_download(thread, str(dest), popen=popen, timeout=30, fresh=False)
    assert seen == ["https://image.imx.to/u/i/2026/07/04/6vv4df.jpg"], seen
    assert fg.DL["files"] == 1 and not fg.DL["error"]

def test_imx_full_from_thumb_rewrites_t_to_i():
    href = "https://imx.to/i/3udroa"
    thumb = "https://image.imx.to/u/t/2023/04/11/3udroa.jpg"
    assert fg.imx_full_from_thumb(href, thumb) == "https://image.imx.to/u/i/2023/04/11/3udroa.jpg"
    assert fg.imx_full_from_thumb(href, "https://image.imx.to/u/t/2023/04/11/OTHER.jpg") is None
    assert fg.imx_full_from_thumb("https://vipr.im/x", thumb) is None

def test_parse_posts_rewrites_imx_thumbs_to_fullsize():
    body = ('<div id="post_message_1">'
            '<a href="https://imx.to/i/3udroa"><img src="https://image.imx.to/u/t/2023/04/11/3udroa.jpg"></a>'
            '<a href="https://imx.to/i/3udrob"><img src="https://image.imx.to/u/t/2023/04/11/3udrob.jpg"></a>'
            '</blockquote>')
    posts = fg.parse_posts(body)
    assert posts[0][1] == [
        "https://image.imx.to/u/i/2023/04/11/3udroa.jpg",
        "https://image.imx.to/u/i/2023/04/11/3udrob.jpg",
    ]

def test_resolve_failure_duplicate_urls_are_format_error_not_deleted():
    fg.DL["imx_removed"] = 0
    msg = fg.resolve_failure(["https://image.imx.to/u/i/2026/10/23/77mpw2.jpg"] * 89)
    assert msg and "page format" in msg and "deleted" not in msg.lower()
    assert fg.resolve_failure(["https://a/1.jpg", "https://a/2.jpg", "https://a/3.jpg"]) is None

def test_resolve_all_empty_without_removed_is_format_error(monkeypatch, tmp_path):
    monkeypatch.setattr(fg, "set_links", lambda url: (["https://imx.to/i/a"] * 5, []))
    monkeypatch.setattr(fg, "resolve_links", lambda urls: [""] * len(urls))
    fg.DL["imx_removed"] = 0
    called = []
    def popen(cmd, **kw):
        called.append(cmd); raise AssertionError("gallery-dl should not run")
    fg.prepare()
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "g"), popen=popen, timeout=30, fresh=False)
    assert "page format" in (fg.DL["error"] or "") and fg.DL["files"] == 0
    assert called == []

def test_resolve_all_empty_with_host_removed_is_deleted(monkeypatch, tmp_path):
    monkeypatch.setattr(fg, "set_links", lambda url: (["https://imx.to/i/a"] * 5, []))
    def resolve(urls):
        fg.DL["imx_removed"] = len(urls); return [""] * len(urls)
    monkeypatch.setattr(fg, "resolve_links", resolve)
    fg.prepare()
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "h"), popen=lambda *a, **k: (_ for _ in ()).throw(AssertionError()), timeout=30, fresh=False)
    assert fg.DL["error"] == fg.MISSING_MSG


def test_direct_from_thumb_rewrites_common_hosts():
    """URL-string only: verified thumb->full patterns (imx, pixhost, imagetwist, vipr.im) and already-direct hrefs."""
    assert fg.direct_from_thumb(
        "https://imx.to/i/3udroa", "https://image.imx.to/u/t/2023/04/11/3udroa.jpg"
    ) == "https://image.imx.to/u/i/2023/04/11/3udroa.jpg"
    assert fg.direct_from_thumb(
        "https://pixhost.cc/show/7059/802458240_teenpornstorage-cover.jpg",
        "https://t3.pixhost.cc/thumbs/7059/802458240_teenpornstorage-cover.jpg",
    ) == "https://img3.pixhost.cc/images/7059/802458240_teenpornstorage-cover.jpg"
    assert fg.direct_from_thumb(
        "https://pixhost.to/show/7059/802458240_teenpornstorage-cover.jpg",
        "https://t3.pixhost.to/thumbs/7059/802458240_teenpornstorage-cover.jpg",
    ) == "https://img3.pixhost.to/images/7059/802458240_teenpornstorage-cover.jpg"
    # imagetwist: /i/{dir}/{id}.jpg — never /i/{dir}/{id}/{name}.jpg (that path is the 8183-byte placeholder)
    assert fg.direct_from_thumb(
        "http://imagetwist.com/8n6ri2l4r8f4/sveta0053.jpg",
        "http://img65.imagetwist.com/th/21510/8n6ri2l4r8f4.jpg",
    ) == "https://img65.imagetwist.com/i/21510/8n6ri2l4r8f4.jpg"
    assert fg.direct_from_thumb(
        "https://vipr.im/7s25wp11fcer",
        "https://i7.vipr.im/th/13605/7s25wp11fcer.jpg",
    ) == "https://i7.vipr.im/i/13605/7s25wp11fcer.jpg"
    # imagevenue href is already the full file (cdn path differs from the thumb — do not rewrite the thumb)
    venue = "https://cdn-images.imagevenue.com/7f/02/d7/ME1AFGWZ_o.jpg"
    assert fg.direct_from_thumb(venue, "https://cdn-thumbs.imagevenue.com/99/ca/3f/ME1AFGWZ_t.jpg") == venue
    # mismatched ids must not rewrite
    assert fg.direct_from_thumb("https://imx.to/i/other", "https://image.imx.to/u/t/2023/04/11/3udroa.jpg") is None
    assert fg.direct_from_thumb(
        "https://vipr.im/otherid", "https://i7.vipr.im/th/13605/7s25wp11fcer.jpg") is None
    # turboimagehost: no derivable full-size URL (the old /t1/ -> /sp/ rewrite 404s)
    assert fg.turbo_full_from_thumb(
        "https://www.turboimagehost.com/p/131823392/emm0044629667_1.jpg.html",
        "https://s8d10.turboimg.net/t1/131823392_emm0044629667_1.jpg",
    ) is None
    assert fg.direct_from_thumb(
        "https://www.turboimagehost.com/p/131823392/emm0044629667_1.jpg.html",
        "https://s8d10.turboimg.net/t1/131823392_emm0044629667_1.jpg",
    ) is None


def test_parse_posts_rewrites_pixhost_imagetwist_vipr_and_keeps_imagevenue():
    body = (
        '<div id="post_message_1">'
        '<a href="https://pixhost.cc/show/7059/802458240_cover.jpg">'
        '<img src="https://t3.pixhost.cc/thumbs/7059/802458240_cover.jpg"></a>'
        '<a href="http://imagetwist.com/8n6ri2l4r8f4/sveta0053.jpg">'
        '<img src="http://img65.imagetwist.com/th/21510/8n6ri2l4r8f4.jpg"></a>'
        '<a href="https://vipr.im/7s25wp11fcer">'
        '<img src="https://i7.vipr.im/th/13605/7s25wp11fcer.jpg"></a>'
        '<a href="https://cdn-images.imagevenue.com/7f/02/d7/ME1AFGWZ_o.jpg">'
        '<img src="https://cdn-thumbs.imagevenue.com/99/ca/3f/ME1AFGWZ_t.jpg"></a>'
        '</blockquote>'
    )
    posts = fg.parse_posts(body)
    assert posts[0][1] == [
        "https://img3.pixhost.cc/images/7059/802458240_cover.jpg",
        "https://img65.imagetwist.com/i/21510/8n6ri2l4r8f4.jpg",
        "https://i7.vipr.im/i/13605/7s25wp11fcer.jpg",
        "https://cdn-images.imagevenue.com/7f/02/d7/ME1AFGWZ_o.jpg",
    ]


def test_elena_lux_imx_thumbs_still_rewrite_from_url_strings():
    """Teen Fidelity Elena Lux (thread 8088710): /u/t/ -> /u/i/ still works. URL strings only; do not download."""
    href = "https://imx.to/i/3udroa"
    thumb = "https://image.imx.to/u/t/2023/04/11/3udroa.jpg"
    assert fg.imx_full_from_thumb(href, thumb) == "https://image.imx.to/u/i/2023/04/11/3udroa.jpg"
    body = (
        '<div id="post_message_1">'
        '<a href="https://imx.to/i/3udroa"><img src="https://image.imx.to/u/t/2023/04/11/3udroa.jpg"></a>'
        '<a href="https://imx.to/i/3udrob"><img src="https://image.imx.to/u/t/2023/04/11/3udrob.jpg"></a>'
        '</blockquote>'
    )
    assert fg.parse_posts(body)[0][1] == [
        "https://image.imx.to/u/i/2023/04/11/3udroa.jpg",
        "https://image.imx.to/u/i/2023/04/11/3udrob.jpg",
    ]


def test_lingerie_lounging_imx_thumbs_rewrite_from_url_strings():
    """Current ViperGirls page for thread 15210836 is a 2025-08-17 imx re-upload, not the original turbo set."""
    body = (
        '<div id="post_message_1">'
        '<a href="https://imx.to/i/69akpy"><img src="https://image.imx.to/u/t/2025/08/17/69akpy.jpg"></a>'
        '<a href="https://imx.to/i/69akqb"><img src="https://image.imx.to/u/t/2025/08/17/69akqb.jpg"></a>'
        '</blockquote>'
    )
    assert fg.parse_posts(body)[0][1] == [
        "https://image.imx.to/u/i/2025/08/17/69akpy.jpg",
        "https://image.imx.to/u/i/2025/08/17/69akqb.jpg",
    ]


def test_turbo_html_pages_are_not_sent_to_gallery_dl(monkeypatch, tmp_path):
    urls = [f"https://www.turboimagehost.com/p/{78447917+i}/135881_{i+1:03d}.jpg.html" for i in range(5)]
    monkeypatch.setattr(fg, "set_links", lambda url: (urls, []))
    called = []
    def popen(cmd, **kw):
        called.append(cmd); raise AssertionError("must not send Cloudflare HTML pages to gallery-dl")
    fg.prepare()
    fg.run_download("https://vipergirls.to/threads/15210836", str(tmp_path / "g"), popen=popen, timeout=30, fresh=False)
    assert called == []
    assert fg.DL["files"] == 0
    err = fg.DL["error"] or ""
    assert "turboimagehost" in err and "Cloudflare" in err
    assert "open the thread to save manually" in err
    assert "No images were downloaded" not in err
    assert "deleted" not in err.lower() and "page format" not in err


def test_gallery_dl_challenge_error_maps_to_cloudflare_message(monkeypatch, tmp_path):
    script = (
        "import sys\n"
        "sys.stderr.write(\"[turboimagehost][error] ChallengeError: Cloudflare challenge "
        "(403 Forbidden) for 'https://www.turboimagehost.com/p/78448120/135881_191.jpg.html'\\n\")\n"
        "sys.exit(1)\n"
    )
    monkeypatch.setattr(fg, "gallery_dl_cmd", lambda url, dest: [sys.executable, "-c", script])
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "w - GALLERY"), timeout=30)
    err = fg.DL["error"] or ""
    assert "Cloudflare" in err and "turboimagehost" in err
    assert "open the thread to save manually" in err
    assert "No images were downloaded" not in err
    assert fg.DL["files"] == 0


def test_cf_host_from_gallery_dl_log(tmp_path):
    p = tmp_path / "gdl.log"
    p.write_text(
        "[turboimagehost][error] ChallengeError: Cloudflare challenge (403 Forbidden) "
        "for 'https://www.turboimagehost.com/p/78448120/135881_191.jpg.html'\n",
        encoding="utf-8",
    )
    assert fg.cf_count(str(p)) == 1
    assert fg.cf_hosts_in_log(str(p)) == ["turboimagehost.com"]
    assert "turboimagehost is blocking" in fg.cf_msg(fg.cf_hosts_in_log(str(p))[0])


# ---------- Find Gallery fix (Dec 2026): old imx layout, resolve step, alias search ----------
def test_imx_old_layout_thumb_rewrite_and_bare_img_page():
    # 2015 Passion-HD thread: page id != file id; full file is image.imx.to/u/i/<dir>/<file id>.jpg
    assert fg.direct_from_thumb("http://imx.to/img-55ff82d6d8289.html", "http://imx.to/upload/small/2015/09/21/55ff82d6d8251.jpg") \
        == "https://image.imx.to/u/i/2015/09/21/55ff82d6d8251.jpg"
    assert fg.imx_old_full_from_thumb("http://other.example/x.html", "http://imx.to/upload/small/2015/09/21/a.jpg") is None
    # the page after "Continue" is a bare <img> with no class
    bare = '<img src="https://image.imx.to/u/i/2015/09/21/55ff82d6d8251.jpg" alt="x" width="1500" height="1000" />'
    assert fg.parse_imx_image_url(bare) == "https://image.imx.to/u/i/2015/09/21/55ff82d6d8251.jpg"
    assert fg.parse_imx_image_url('<img src="https://image.imx.to/u/t/2015/09/21/a.jpg">') is None  # never a thumbnail

def test_resolve_links_hung_and_failing_links_are_skipped_not_fatal(monkeypatch):
    def one(u):
        if "hang" in u: time.sleep(30)
        if "boom" in u: raise RuntimeError("x")
        return "https://image.imx.to/u/i/" + u[-3:] + ".jpg"
    monkeypatch.setattr(fg, "resolve_imx", one)
    urls = ["https://imx.to/i/a01", "https://imx.to/i/hang", "https://imx.to/i/boom", "", "https://vipr.im/zz", "https://imx.to/i/a02"]
    t = time.time(); fg.DL.clear(); fg.DL["running"] = True
    out = fg.resolve_links(urls, workers=3, per_link_s=1.0, budget_s=60)
    assert time.time() - t < 8
    assert out == ["https://image.imx.to/u/i/a01.jpg", "", "", "", "https://vipr.im/zz", "https://image.imx.to/u/i/a02.jpg"]
    assert fg.DL["resolve"] == dict(network=4, done=4, ok=2, skipped=2, timeouts=1)
    assert fg.DL["last_msg"] == "Resolving image host links (4/4)"

def test_resolve_links_budget_skips_the_rest_and_says_so(monkeypatch):
    monkeypatch.setattr(fg, "resolve_imx", lambda u: time.sleep(0.4) or "https://image.imx.to/u/i/x.jpg")
    fg.DL.clear(); fg.DL["running"] = True
    out = fg.resolve_links([f"https://imx.to/i/n{i}" for i in range(6)], workers=1, per_link_s=5, budget_s=0.7)
    assert fg.DL["resolve"]["done"] == 6 and fg.DL["resolve"]["ok"] < 6 and fg.DL["resolve"]["skipped"] == 6 - fg.DL["resolve"]["ok"]
    assert out.count("") == fg.DL["resolve"]["skipped"]

def test_all_links_time_out_reports_host_silent_not_format(monkeypatch, tmp_path):
    monkeypatch.setattr(fg, "set_links", lambda url: (["https://imx.to/i/a", "https://imx.to/i/b"], []))
    monkeypatch.setattr(fg, "RESOLVE_LINK_S", 0.3)
    monkeypatch.setattr(fg, "resolve_imx", lambda u: time.sleep(5))
    real = fg.resolve_links
    monkeypatch.setattr(fg, "resolve_links", lambda urls: real(urls, per_link_s=0.3))
    fg.prepare()
    fg.run_download("https://vipergirls.to/threads/1", str(tmp_path / "g"), popen=lambda *a, **k: (_ for _ in ()).throw(AssertionError()), timeout=30, fresh=False)
    assert "did not answer in time" in fg.DL["error"] and "page format" not in fg.DL["error"]

def test_generic_fallback_unknown_host_picks_og_image_then_largest(monkeypatch):
    page = ('<html><head><meta property="og:image" content="/media/full.jpg"></head><body><img src="/img/logo.png" width="900" height="900">'
            '<img src="/media/thumb.jpg" width="100" height="100"></body></html>')
    monkeypatch.setattr(fg, "http", lambda url, data=None, timeout=None: page)
    sizes = {"https://img.example/media/full.jpg": 400_000, "https://img.example/media/thumb.jpg": 9_000}
    monkeypatch.setattr(fg, "head_info", lambda u, timeout=None: ("text/html", 0) if u.endswith("/v/1") else ("image/jpeg", sizes.get(u, 0)))
    assert fg.generic_image_candidates(page, "https://img.example/v/1")[0] == "https://img.example/media/full.jpg"
    assert fg.resolve_generic("https://img.example/v/1") == "https://img.example/media/full.jpg"
    assert fg.resolve_generic.__doc__
    monkeypatch.setattr(fg, "head_info", lambda u, timeout=None: ("image/jpeg", 12_000) if "/media" in u else ("text/html", 0))
    assert fg.resolve_generic("https://img.example/v/1") is None  # only thumbnails: skipped, not downloaded
    monkeypatch.setattr(fg, "head_info", lambda u, timeout=None: ("image/jpeg", 50_000))
    assert fg.resolve_generic("https://img.example/direct") == "https://img.example/direct"

def test_unknown_host_goes_to_generic_but_known_hosts_do_not(monkeypatch):
    monkeypatch.setattr(fg, "known_to_gallery_dl", lambda u: "weirdhost" not in u)
    assert fg.needs_generic("https://weirdhost.example/view/9")
    assert not fg.needs_generic("https://weirdhost.example/a.jpg")        # already a file
    assert not fg.needs_generic("https://imgbox.com/abc")                 # gallery-dl reads it
    assert not fg.needs_generic("https://vipr.im/abc")                    # known view page
    monkeypatch.setattr(fg, "known_to_gallery_dl", lambda u: None)         # gallery-dl not importable: leave links alone
    assert not fg.needs_generic("https://weirdhost.example/view/9")

def test_alias_search_finds_thread_posted_under_other_name_even_if_first_step_has_hits(monkeypatch):
    """Adria Rae's set 'Shameless Teen' (2015-09-21) was posted as 'Aspen Reign'. 'Adria Rae' lists her other sets, so the
    old search stopped there; the alias steps must still run, and last-name steps must not eat their room."""
    form = '<select name="prefixchoice[]"><option value="Passion-HD_com" class="" >Passion-HD</option></select>'
    other = "<html>" + guest_post(1, "Adria-Rae-Fight", 11, "Adria Rae - Fight &amp; Fuck - 250x - 1500px - [Jan 15, 2018]") + "</html>"
    hit = "<html>" + guest_post(1267154, "Aspen-Reign-Shameless-Teen", 12, "Aspen Reign - Shameless Teen 245 Photos - 1500px | Sep 21, 2015") + "</html>"
    sent = []
    def http(url, data=None, timeout=None):
        if data is None: return form
        sent.append(data["query"])
        return {"Adria Rae": other, "Aspen Reign": hit}.get(data["query"], "<html></html>")
    monkeypatch.setattr(fg, "http", http)
    c = db.connect(); c.executescript(app.peoplemod.PEOPLE_SCHEMA); app.peoplemod.migrate(c)
    c.execute("INSERT INTO people(name, name_norm, aliases) VALUES('Adria Rae', ?, ?)",
              (db.fold("Adria Rae"), json.dumps(["Aspen Rain", "Aspen Reign", "Aspen Rains", "Aspen Reigh", "Aspen Reigns", "Adria Raye", "Adira Rae"])))
    c.execute("INSERT INTO people(name, name_norm, aliases) VALUES('Aspen Reign', ?, '[]')", (db.fold("Aspen Reign"),)); c.commit(); db._AG["key"] = None
    root = tempfile.mkdtemp(); p = os.path.join(root, "v.mp4"); open(p, "wb").write(b"x")
    fid = c.execute("INSERT INTO films(title,kind,studio,cast_,release_date,tpdb_id) VALUES('Shameless Teen','scene','Passion HD','Adria Rae','2015-09-21','x1')").lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, p)); c.commit()
    d = app.app.test_client().post(f"/api/films/{fid}/findgallery/search", json={}).json
    assert sent[:2] == ["Adria Rae", "Aspen Reign"]  # the real-name alias comes first, before typo variants and last names
    assert d["results"][0]["thread_id"] == "1267154" and d["results"][0]["title_found"] and d["results"][0]["date_boost"] == 0.5
    assert len(sent) == 2  # confirmed by date + scene title: stop

def test_rank_scene_title_boost_and_per_result_prefix():
    r = fg.rank([dict(title="Aspen Reign - Shameless Teen 245 Photos"), dict(title="Aspen Reign - Other Thing", _prefix=True)],
                [["Adria Rae", "Aspen Reign"]], [], None, False, "Shameless Teen")
    assert r[0]["title_found"] and r[0]["score"] == 1.5 and r[1]["score"] == 2 and not r[1]["title_found"] or r[0]["score"] >= r[1]["score"] - 0.5
