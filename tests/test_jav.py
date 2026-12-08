"""JAV metadata source (jav.py): product codes in file names, R18.dev -> FANZA -> JavDB lookups, Minnano-AV performer
profiles, and the app routing (Load box, Fetch, scan) through the same app.hard_match pass as ThePornDB
(apply -> studio -> rename/move -> flag). All HTTP is mocked: jav.fetch for the JAV sites, urlopen for ThePornDB.
Fixtures in tests/fixtures/jav are real (trimmed) R18.dev JSON and Minnano-AV pages. Run: python -m pytest tests/test_jav.py"""
import os, sys, tempfile, json, io, urllib.parse, urllib.error
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import app, db, tpdb, jav

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "jav")
def fx(n, mode="r"):
    with open(os.path.join(FX, n), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f: return f.read()

STD_START = "S1 No.1 Style - 2021-02-19 - Tsukasa Aoi, Sayaka Otoshiro - SSIS-001 After Abstaining From Sex"
JCALLS, TCALLS = [], []
STATE = {"minnano_blocked": False, "r18_down": False}

def http_err(url, code): return urllib.error.HTTPError(url, code, "x", {}, None)

def fake_fetch(url, data=None, headers=None, timeout=20):
    JCALLS.append(url)
    if "r18.dev" in url:
        if STATE["r18_down"]: raise http_err(url, 404)
        if url.endswith("dvd_id=SSIS-001/json"): return fx("r18_dvd_SSIS-001.json").encode()
        if url.endswith("combined=ssis00001/json"): return fx("r18_combined_ssis00001.json").encode()
        raise http_err(url, 404)
    if "api.video.dmm.co.jp" in url:
        q = json.loads(data.decode())
        if "actress(id" in q["query"]:
            return json.dumps({"data": {"actress": {"id": q["variables"]["id"], "name": "葵つかさ", "nameRuby": "あおいつかさ", "height": "163",
                                                     "bust": "88(E)", "waist": "58", "hip": "86", "imageUrl": "https://example.invalid/aoi.jpg"}}}).encode()
        if q["variables"]["id"] == "ssis00001":
            return json.dumps({"data": {"ppvContent": {"id": "ssis00001", "title": "一ヶ月間の禁欲の果てに", "description": "説明", "makerReleasedAt": "2021-02-18T15:00:00Z",
                "duration": 8826, "makerContentId": "SSIS-001", "packageImage": {"largeUrl": "https://example.invalid/ssis00001pl.jpg", "mediumUrl": None},
                "actresses": [{"id": "1006229", "name": "葵つかさ", "nameRuby": "あおいつかさ", "imageUrl": None}], "directors": [{"id": "1", "name": "苺原"}],
                "series": None, "maker": {"id": "3152", "name": "エスワン ナンバーワンスタイル"}, "label": {"id": "3474", "name": "S1 NO.1 STYLE"},
                "genres": [{"id": "102", "name": "美乳"}]}}}).encode()
        return json.dumps({"data": {"ppvContent": None}}).encode()
    if "minnano-av.com/search_result.php" in url:
        if STATE["minnano_blocked"]: raise http_err(url, 403)
        w = urllib.parse.unquote(url.split("search_word=")[1])
        if w == "葵つかさ": return fx("minnano_actress7254.html").encode()
        return b"<html><h1>x<span>0</span></h1></html>"
    if "minnano-av.com/actress113949.html" in url: return fx("minnano_actress113949.html").encode()
    if "minnano-av.com/actress7254.html" in url: return fx("minnano_actress7254.html").encode()
    if "minnano-av.com/p_actress" in url:
        assert (headers or {}).get("Referer", "").startswith("https://www.minnano-av.com/")
        return b"\xff\xd8\xff" + b"0" * 4000
    if "translate.googleapis.com" in url:
        q = urllib.parse.unquote(url.split("&q=")[1])
        GT = {"一ヶ月間の禁欲の果てに": ("After a month of abstinence", None), "苺原": ("strawberry field", "Ichigohara"),
              "葵つかさ": ("Aoi Tsukasa", "Aoi tsukasa"), "エスワン ナンバーワンスタイル": ("S-1 number one style", None)}
        en, rom = GT.get(q, (None, None))
        segs = [[en, q]] if en else []
        if rom: segs.append([None, None, None, rom])
        return json.dumps([segs]).encode()
    if "javdb.com/search" in url and "LUXU-1000" in url: return fx("javdb_search_LUXU-1000.html").encode()
    if "javdb.com/v/QnV88" in url: return fx("javdb_v_QnV88.html").encode()
    if "javdb.com" in url: return b"<html></html>"
    raise http_err(url, 404)

class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False

def fake_tpdb(req, timeout=None):
    TCALLS.append(req.full_url)
    return _Resp(json.dumps({"data": []}).encode())

@pytest.fixture()
def env(monkeypatch):
    root = tempfile.mkdtemp(); c = db.connect()
    db.set_setting(c, "scene_roots", [root]); db.set_setting(c, "tpdb_key", "test-token")
    c.execute("DELETE FROM files"); c.execute("DELETE FROM films"); c.execute("DELETE FROM people"); c.commit()
    monkeypatch.setattr(jav, "fetch", fake_fetch)
    monkeypatch.setattr(tpdb.urllib.request, "urlopen", fake_tpdb)
    monkeypatch.setattr(tpdb.time, "sleep", lambda s: None)
    monkeypatch.setattr(app, "kick_focus", lambda: None)
    monkeypatch.setattr(app, "RateLimiter", lambda *a, **k: type("R", (), {"wait": lambda self: None})())
    JCALLS.clear(); TCALLS.clear(); app.TPC.clear(); app.JAVP.clear(); STATE.update(minnano_blocked=False, r18_down=False)
    yield c, root
    c.close()

def scene(c, root, folder, name, **cols):
    p = os.path.join(root, folder, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(b"x" * 100)
    cols = dict(dict(title=os.path.splitext(name)[0], kind="scene"), **cols)
    fid = c.execute(f"INSERT INTO films({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(cols.values())).lastrowid
    c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, p)); c.commit(); return fid, p

def film(fid):
    c = db.connect(); f = dict(c.execute("SELECT * FROM films WHERE id=?", (fid,)).fetchone())
    f["path"] = c.execute("SELECT path FROM files WHERE film_id=?", (fid,)).fetchone()[0]
    f["soft"] = app.soft_match_info(c, [fid]).get(fid)
    f["tags"] = sorted(r[0] for r in c.execute("SELECT t.name FROM film_tags ft JOIN tags t ON t.id=ft.tag_id WHERE ft.film_id=?", (fid,)))
    return f

# ---------------------------------------------------------------- codes
@pytest.mark.parametrize("name,code", [
    ("ABP-123.mp4", "ABP-123"), ("abp123.mp4", "ABP-123"), ("SSIS-001-C.mkv", "SSIS-001"), ("ssis00001hhb.mp4", "SSIS-001"),
    ("[site]midv-001.mp4", "MIDV-001"), ("259LUXU-1000.mp4", "259LUXU-1000"), ("fc2-ppv-1234567.mp4", "FC2-PPV-1234567"),
    ("FC2PPV 1234567", "FC2-PPV-1234567"), ("HEYZO-1234.mp4", "HEYZO-1234"), ("STARS-1234 Rin Asuka.mp4", "STARS-1234"),
    (r"D:\Porn Scenes\JAV\SSIS-001\video.mp4", None),
    ("Family Strokes - 2018-03-01 - Jade Amber - Top-10.mp4", None), ("Mature NL - 2026-05-30 - Lauren De Graaf - Skinny.mp4", None),
    ("maturenl.24.12.14.dana.levy.breakfast.with.my.stepmom.xxx.mp4", None), ("Mom 2022 hot.mp4", None), ("Mom_2022.mp4", None),
    ("Brazzers Office Pt.2 1080p x264.mp4", None), ("SOD Create - 2020-02-18 - Waka Misono - 242 Gokkun AV History Record.mp4", None)])
def test_parse_code(name, code):
    assert jav.parse_code(name) == code

def test_parse_input_and_tpdb_parse_id():
    assert jav.parse_input("ssis-001") == dict(code="SSIS-001")
    assert jav.parse_input("https://r18.dev/videos/vod/movies/detail/-/id=118abp00123/") == dict(code="ABP-123", cid="118abp00123")
    assert jav.parse_input("https://video.dmm.co.jp/av/content/?id=ssis00001") == dict(code="SSIS-001", cid="ssis00001")
    assert jav.parse_input("https://www.dmm.co.jp/digital/videoa/-/detail/=/cid=ssis00001/")["cid"] == "ssis00001"
    for v in ("55c3a6d9-0470-4b7d-b9d6-3f6592b6d1e7", "sislovesme-i-have-exclusive-rights", "12345", "https://theporndb.net/scenes/x"):
        assert jav.parse_input(v) is None
    assert tpdb.parse_id("abp123") == "jav:ABP-123" and tpdb.parse_id("jav:SSIS-001") == "jav:SSIS-001"
    assert tpdb.parse_id("https://theporndb.net/scenes/some-slug") == "some-slug"
    assert tpdb.get_scene("tok", "jav:SSIS-001") == {}  # never sent to ThePornDB

def test_nice_studio_and_names():
    assert jav.nice_studio("S1 NO.1 STYLE") == "S1 No.1 Style" and jav.nice_studio("MOODYZ") == "Moodyz"
    assert jav.nice_studio("SOD Create") == "SOD Create" and jav.nice_studio("KMP") == "KMP"
    assert jav.western_order("Misono Waka") == "Waka Misono"
    assert jav.content_id_to_code("118abp00123") == "ABP-123" and jav.content_id_to_code("h_443hmn00001") == "HMN-001"

# ---------------------------------------------------------------- sources
def test_r18_lookup(env):
    r = jav.lookup("SSIS-001")
    assert r["source"] == "r18" and r["source_name"] == "R18.dev" and r["code"] == "SSIS-001" and r["content_id"] == "ssis00001"
    assert r["title"].startswith("After Abstaining From Sex") and not r["title"].endswith("Sayaka Otoshiro")  # cast stripped
    assert r["title_ja"].startswith("一ヶ月間") and r["maker"] == "S1 No.1 Style" and r["director"] == "Ichigohara"
    assert r["release_date"] == "2021-02-19" and r["runtime"] == 147
    assert r["cover"].endswith("ssis00001pl.jpg")
    assert [(a["name"], a["name_ja"], a["fanza_id"]) for a in r["actresses"]] == [("Tsukasa Aoi", "葵つかさ", "1006229"), ("Sayaka Otoshiro", "乙白さやか", "1060823")]
    assert jav.genre_tags(r["genres"]) == ["Natural Tits", "Cheating", "Narrative", "Threesome"]

def test_dmm_backup_when_r18_has_nothing(env):
    STATE["r18_down"] = True
    r = jav.lookup("SSIS-001")
    assert r["source"] == "dmm" and r["source_name"] == "FANZA" and r["title_ja"] == "一ヶ月間の禁欲の果てに"
    assert r["release_date"] == "2021-02-19" and r["runtime"] == 147 and r["maker"] == "S1 No.1 Style"  # ASCII label when the maker is Japanese
    assert r["actresses"][0]["fanza_id"] == "1006229"

def test_unknown_code_returns_none(env):
    assert jav.lookup("ZZZZ-999") is None

def test_parse_minnano_profile():
    p = jav.parse_minnano(fx("minnano_actress113949.html"), "https://www.minnano-av.com/actress113949.html")
    assert p["name_ja"] == "美園和花" and p["romaji"] == "Waka Misono" and p["fanza_id"] == "1044099" and p["minnano_id"] == "113949"
    assert p["birthday"] == "1999-03-03" and p["height"] == "155cm" and p["measurements"] == "100G-60-91 cm" and p["place"] == "Kagawa, Japan"
    assert p["career"] == "2018–present" and p["debut"]["date"] == "2018-02-08"
    assert p["aliases"] == ["Yui Yada", "Waka Matsuoka"]  # Western order, romaji-less aliases left out
    assert "巨乳女子プロレスラー珠莉" in p["aliases_ja"]
    assert p["photo"] == "https://www.minnano-av.com/p_actress_125_125/018/113949.jpg"
    assert jav.parse_minnano("<html><h1>「ゆい」のAV女優検索結果<span>598 名</span></h1></html>") is None  # a results page is not a profile

# ---------------------------------------------------------------- app: Load / scan / Fetch
def test_load_code_is_one_hard_match_pass(env):
    """Load 'SSIS-001' on a scene filed under the wrong studio: studio, title (code first), cast, cover, tags and people in one
    pass, file moved to <root>/S1 No.1 Style/<standard name>, no orange flag, ThePornDB never asked."""
    c, root = env
    fid, p = scene(c, root, "Family Strokes", "some random name.mp4", studio="Family Strokes")
    r = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": "SSIS-001"})
    assert r.status_code == 200, r.get_json()
    j = r.get_json(); assert j["source"] == "jav" and j["source_name"] == "R18.dev" and j["renamed"] == 1
    f = film(fid)
    assert f["tpdb_id"] == "jav:SSIS-001" and f["studio"] == "S1 No.1 Style" and f["release_date"] == "2021-02-19" and f["year"] == 2021
    assert f["title"].startswith("SSIS-001 After Abstaining") and f["original_title"].startswith("一ヶ月間")
    assert f["cast_"] == "Tsukasa Aoi, Sayaka Otoshiro" and f["director"] == "Ichigohara" and f["runtime"] == 147
    assert f["poster"].endswith("ssis00001pl.jpg") and f["poster_focus_x"] == 1.0 and f["poster_focus_method"] == "jav cover"
    assert f["jav_label"] == "S1 No.1 Style" and json.loads(f["jav_genres"])["content_id"] == "ssis00001"
    assert {"Natural Tits", "Cheating", "Narrative", "Threesome"} <= set(f["tags"])
    assert os.path.dirname(f["path"]) == os.path.join(root, "S1 No.1 Style") and os.path.basename(f["path"]).startswith(STD_START)
    assert f["path"].endswith(".mp4") and os.path.exists(f["path"]) and not os.path.exists(p)
    assert f["soft"] is None and f["rename_pending"] == 0
    assert not TCALLS
    pr = dict(c.execute("SELECT * FROM people WHERE fanza_actress_id='1006229'").fetchone())
    assert pr["name"] == "Tsukasa Aoi" and pr["name_ja"] == "葵つかさ" and pr["minnano_id"] == "7254" and pr["source"] == "jav"
    assert pr["birthday"] == "1990-08-14" and pr["measurements"] == "88G-58-86 cm" and pr["height"] == "163cm" and pr["place"] == "Osaka, Japan"
    assert "Aoi Tsukasa" in json.loads(pr["aliases"]) and pr["photo_file"] == "jav-minnano-7254.jpg"
    assert os.path.exists(os.path.join(app.POSTERS_DIR, "people", "jav-minnano-7254.jpg"))
    assert json.loads(pr["links_json"])["Minnano-AV"].endswith("actress7254.html")

def test_scan_routes_jav_codes_and_skips_theporndb(env):
    c, root = env
    fid, p = scene(c, root, "_inbox", "ssis001hhb.mp4")
    assert app.start_tpdb_job([fid], wait=True)
    f = film(fid)
    assert f["tpdb_id"] == "jav:SSIS-001" and f["soft"] is None and os.path.basename(f["path"]).startswith(STD_START)
    assert app.TP.get("jav") == 1 and not TCALLS

def test_fetch_on_jav_match_keeps_hand_edits(env):
    c, root = env
    fid, p = scene(c, root, "_inbox", "SSIS-001.mp4")
    cl = app.app.test_client()
    assert cl.post(f"/api/films/{fid}/tpdb", json={"tpdb_id": ""}).status_code == 200  # blank: code from the file name
    c.execute("UPDATE films SET title='SSIS-001 My Own Title', edited_fields=? WHERE id=?", (json.dumps(["title"]), fid)); c.commit()
    r = cl.post(f"/api/films/{fid}/tpdb", json={"tpdb_id": "jav:SSIS-001", "override": False})
    assert r.status_code == 200 and film(fid)["title"] == "SSIS-001 My Own Title" and r.get_json()["source"] == "jav"

def test_candidates_show_jav_hit_first(env):
    c, root = env
    fid, p = scene(c, root, "_inbox", "SSIS-001 something.mp4")
    j = app.app.test_client().get(f"/api/films/{fid}/tpdb/candidates").get_json()
    assert j["results"][0]["id"] == "jav:SSIS-001" and j["results"][0]["source"] == "R18.dev"

def test_unknown_explicit_code_is_a_clear_404(env):
    c, root = env
    fid, p = scene(c, root, "_inbox", "x.mp4")
    r = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": "ZZZZ-999"})
    assert r.status_code == 404 and "No JAV source has ZZZZ-999" in r.get_json()["error"] and not TCALLS

# ---------------------------------------------------------------- people
def test_existing_person_aliases_are_add_only_and_hand_edits_kept(env):
    c, root = env
    c.execute("INSERT INTO people(name, name_norm, aliases, birthday, edited_fields) VALUES('Tsukasa Aoi','tsukasa aoi',?, '1990-01-01', ?)",
              (json.dumps(["Kyle Alias One"]), json.dumps(["birthday"])))
    c.execute("INSERT INTO people(name, name_norm) VALUES('Aoi Tsukasa','aoi tsukasa')")  # someone else already has the reversed name
    c.commit()
    r = jav.lookup("SSIS-001")
    res = jav.apply_actress(c, r["actresses"][0], *jav.profile_for(r["actresses"][0])[:2], photo_dir=tempfile.mkdtemp(), save_photo=True)
    pr = c.execute("SELECT * FROM people WHERE id=?", (res["id"],)).fetchone()
    assert pr["name"] == "Tsukasa Aoi" and pr["fanza_actress_id"] == "1006229"
    assert json.loads(pr["aliases"]) == ["Kyle Alias One"] and res["skipped_aliases"] == ["Aoi Tsukasa"]
    assert pr["birthday"] == "1990-01-01"  # hand-edited birthday untouched
    # matched by FANZA id next time even if R18.dev spells the name differently
    a = dict(r["actresses"][0], name="Tukasa Aoi")
    assert jav.find_person(c, a)["id"] == res["id"]

def test_minnano_blocked_falls_back_to_fanza_profile(env):
    c, root = env
    STATE["minnano_blocked"] = True
    prof, src, note = jav.profile_for(dict(fanza_id="1006229", name_ja="葵つかさ"))
    assert src == "fanza" and prof["measurements"] == "88E-58-86 cm" and prof["height"] == "163cm" and "403" in note

def test_person_load_minnano_link(env):
    c, root = env
    c.execute("INSERT INTO people(name, name_norm, fanza_actress_id, name_ja) VALUES('Waka Misono','waka misono','1044099','美園和花')"); c.commit()
    pid = c.execute("SELECT id FROM people WHERE name='Waka Misono'").fetchone()[0]
    cl = app.app.test_client()
    r = cl.post(f"/api/person/{pid}/jav", json={"url": "https://www.minnano-av.com/actress113949.html"})
    assert r.status_code == 200 and r.get_json()["source"] == "minnano"
    pr = c.execute("SELECT * FROM people WHERE id=?", (pid,)).fetchone()
    assert pr["birthday"] == "1999-03-03" and json.loads(pr["aliases"]) == ["Yui Yada", "Waka Matsuoka", "Misono Waka"]
    assert pr["minnano_id"] == "113949" and pr["photo_file"] == "jav-minnano-113949.jpg"
    r = cl.post(f"/api/person/{pid}/jav", json={"url": "https://www.minnano-av.com/actress7254.html"})  # a different actress
    assert r.status_code == 409

def test_javdb_for_non_fanza_lines_and_amateur_credit_only(env):
    """MGStage-only amateur labels (259LUXU) are not on R18.dev/FANZA: JavDB fills code, date, runtime, maker (English name from
    the small maker table) and cover. A single-name amateur with no actress id is credited but gets no person row."""
    c, root = env
    r = jav.lookup("259LUXU-1000")
    assert r["source"] == "javdb" and r["release_date"] == "2018-08-06" and r["runtime"] == 74 and r["maker"] == "Luxu TV"
    assert r["cover"].endswith("QnV88.jpg") and "Amateur" in r["genres"] and [a["name_ja"] for a in r["actresses"]] == ["YURI"]
    fid, p = scene(c, root, "_inbox", "259luxu1000.mp4")
    rr = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": ""})
    assert rr.status_code == 200 and rr.get_json()["source_name"] == "JavDB"
    f = film(fid)
    assert f["studio"] == "Luxu TV" and f["cast_"] == "YURI" and f["soft"] is None and os.path.dirname(f["path"]) == os.path.join(root, "Luxu TV")
    assert c.execute("SELECT COUNT(*) FROM people WHERE name_norm='yuri'").fetchone()[0] == 0

def test_tpdb_matched_scene_with_code_like_name_stays_tpdb(env, monkeypatch):
    """A western scene already matched on ThePornDB whose name looks like a code ("Madeline (Bic_876)") is never re-matched to
    JAV by a blank Fetch; DVD VOB names (VTS_01_1.VOB) are not codes."""
    c, root = env
    assert jav.parse_code("VTS_01_1.VOB") is None
    fid, p = scene(c, root, "Girls Got Cream", "Girls Got Cream - 2019-07-31 - Madeline - Madeline (Bic_876).mp4")
    c.execute("UPDATE films SET tpdb_id='girlsgotcream-madeline-bic-876' WHERE id=?", (fid,)); c.commit()
    called = []
    monkeypatch.setattr(jav, "lookup", lambda *a, **k: called.append(a) or None)
    assert app.jav_for_film(c, fid, "") == (None, False, None) and not called

def test_javdb_signin_wall_is_reported(env, monkeypatch):
    monkeypatch.setattr(jav, "fetch", lambda url, **k: "<html><head><title> 登入 | JavDB 成人影片數據庫</title></head></html>".encode() if "javdb" in url else fake_fetch(url, **k))
    assert jav.lookup("259LUXU-1000", sources=("javdb",)) is None and "sign-in" in jav.LAST_ERRORS["javdb"]

def test_fanza_fallback_is_english(env, monkeypatch):
    """Kyle's rule: JAV metadata is always filled in English. With R18.dev down, the FANZA (Japanese-only) record is made
    English: title translated (Google Translate public endpoint, cached), studio from the seeded English-name table,
    director/actress romaji, genres English. The Japanese title is kept only as the Original Title."""
    c, root = env
    monkeypatch.setattr(jav, "fetch", fake_fetch)
    STATE["r18_down"] = True
    try:
        jav.MEM.clear()
        con = jav._cache_db()
        if con is not None: con.execute("DELETE FROM jav_tr"); con.commit()  # earlier tests may have translated this title
        JCALLS.clear()
        r = jav.lookup("SSIS-001")
        assert r["source"] == "dmm"
        assert r["title"] == "After a month of abstinence" and r["title_ja"] == "一ヶ月間の禁欲の果てに"
        assert r["maker"] == "S1 No.1 Style" and r["director"] == "Ichigohara"
        assert [a["name"] for a in r["actresses"]] == ["Tsukasa Aoi"]
        assert "Beautiful Tits" in r["genres"] and not any(jav.has_jp(g) for g in r["genres"])
        n_gt = sum(1 for u in JCALLS if "translate.googleapis.com" in u)
        assert n_gt >= 1
        r2 = jav.lookup("SSIS-001")  # cached: no new Google request for the same texts
        assert r2["title"] == r["title"] and sum(1 for u in JCALLS if "translate.googleapis.com" in u) == n_gt
        fid, p = scene(c, root, "_inbox", "ssis001.mp4")
        rr = app.app.test_client().post(f"/api/films/{fid}/tpdb", json={"tpdb_id": "SSIS-001"})
        assert rr.status_code == 200
        f = film(fid)
        assert f["title"] == "SSIS-001 After a month of abstinence" and f["original_title"] == "一ヶ月間の禁欲の果てに"
        assert f["studio"] == "S1 No.1 Style" and not jav.has_jp(f["title"]) and not jav.has_jp(os.path.basename(f["path"]))
        assert "S1 No.1 Style - 2021-02-19 - Tsukasa Aoi - SSIS-001 After a month of abstinence" in os.path.basename(f["path"])
    finally:
        STATE["r18_down"] = False

def test_r18_teaches_english_names_and_offline_romaji(env, monkeypatch):
    """An R18.dev record stores its English names (by FANZA id and Japanese name); later Japanese-only records use them.
    With Google unreachable and nothing learned, the kana reading gives romaji."""
    c, root = env
    monkeypatch.setattr(jav, "fetch", fake_fetch)
    jav.lookup("SSIS-001", sources=("r18",))
    assert jav.name_lookup("maker", [], "エスワン ナンバーワンスタイル") == "S1 No.1 Style"
    assert jav.name_lookup("actress", ["1006229"]) == "Tsukasa Aoi"
    def no_google(url, **k):
        if "translate.googleapis.com" in url: raise http_err(url, 429)
        return fake_fetch(url, **k)
    monkeypatch.setattr(jav, "fetch", no_google)
    jav.MEM.clear()
    assert jav.english_name("actress", "新人女優", [], kana="しんじんじょゆう", person=True) == "Shinjinjoyuu"
    assert jav.kana_romaji("みそのわか") == "misonowaka"
