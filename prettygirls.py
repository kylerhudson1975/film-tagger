r"""Pretty Girls: download ViperGirls photo sets into a performer's profile gallery.

The user pastes ViperGirls thread / post links they already know work (rows in a window on the person profile). Each set is saved to
'<Porn Stars root>\<Person>\<set name>\' (the set name comes from the thread title and can be edited). The person's own folder is
the one already linked as her profile gallery (people.gallery_dir); a person without one gets '<root>\<Person>' created and linked.
The sets are subfolders of that gallery, so they show up in the profile gallery (one shoot group per set).

Downloading reuses findgallery.run_download (link resolving for vipr.im, imx.to, pixhost, imagetwist, ... and gallery-dl). It always
downloads into a private staging folder first; only files whose names are not already in the set folder are moved in. Nothing in a
set folder is ever deleted, overwritten or renamed. Which URLs were downloaded is remembered per person (pg_sets), so a set is not
fetched twice; a re-check only adds files that are missing. No login or Cloudflare bypass: if the forum or an image host blocks the
download, the row reports it. No in-app AI."""
import os, re, html, json, time, shutil, threading, logging
import db, gallery as gallerymod, findgallery as fg
import persongallery as pgmod

log = logging.getLogger("filmtagger.prettygirls")

SCHEMA = ("CREATE TABLE IF NOT EXISTS pg_sets(id INTEGER PRIMARY KEY AUTOINCREMENT, person_id INTEGER NOT NULL, url TEXT NOT NULL, "
          "title TEXT, folder TEXT NOT NULL, film_id INTEGER, expected INTEGER, files INTEGER NOT NULL DEFAULT 0, "
          "status TEXT, error TEXT, added_at REAL, last_at REAL, UNIQUE(person_id, url))")
ROOT_KEY = "pg_root"
ROOT_NAME = "Porn Stars"
IMG_EXT = gallerymod.IMG_EXT

def stage_root():
    return os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "pg_stage")

# ---------- names ----------
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}

def sanitize(name, maxlen=100):
    r"""A Windows-safe single folder name: no <>:"/\|?* or control characters, no trailing dots/spaces, no reserved device names."""
    s = html.unescape(name or "")
    s = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", s)
    s = " ".join(s.split()).strip(" .")
    if len(s) > maxlen: s = s[:maxlen].rstrip(" .-,")
    if s.split(".")[0].lower() in RESERVED: s = "_" + s
    return s

MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
NOISE = [re.compile(p, re.I) for p in (
    r"^\(?\s*\d{1,4}\s*x\s*\)?$", r"^\(?\s*x\s*\d{1,4}\s*\)?$", r"^\d{1,2}[-./]\d{1,2}[-./]\d{2,4}$", r"^\d{4}[-./]\d{1,2}[-./]\d{1,2}$", r"^\d{3,5}\s*x\s*\d{3,5}\s*(px)?$", r"^\(?\s*\d{1,4}\s*(pics|photos|images|pix|jpgs?)\s*\)?$",
    rf"^(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}$", rf"^\d{{1,2}}\s+(?:{MONTHS})\.?,?\s+\d{{4}}$",
    r"^\d{4}[-./]\d{1,2}[-./]\d{1,2}$", r"^\d{1,2}[-./]\d{1,2}[-./]\d{2,4}$", r"^\d+(\.\d+)?\s*(mb|gb)$", r"^(hq|hd|uhq|mq|fhd|4k|8k)$")]
INLINE = [re.compile(p, re.I) for p in (r"\(?(?<![\w.])x\s*\d{2,4}(?![\w.])\)?", r"\b\d{1,2}[-./]\d{1,2}[-./]\d{2,4}\b", r"\b\d{4}[-./]\d{1,2}[-./]\d{1,2}\b",
                                         rf"\(\s*(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\s*\)",r"\(?\b\d{3,5}\s*x\s*\d{3,5}\s*(?:px)?\b\)?", r"\(?(?<![\dx])\b\d{1,4}\s*x\b(?!\s*\d)\)?",
                                         r"\(\s*\d{1,4}\s*(?:pics|photos|images)\s*\)",
                                         r"\[\s*(?:hq|hd|uhq|mq|fhd|4k|8k|\d{1,4}\s*x?)\s*\]", r"\b\d{4}-\d{2}-\d{2}\b", r"\b\d{1,4}\s*(?:pics|photos|images)\b")]

def clean_title(title):
    """ViperGirls thread title -> a folder name without the photo count, resolution and date noise.
    'NewSensations Vanessa Moon - Stepsister Falls For It - 95x - 5760 x 3840px - September 09, 2022' -> 'NewSensations Vanessa Moon - Stepsister Falls For It'."""
    t = " ".join(html.unescape(title or "").split())
    segs = [s.strip() for s in re.split(r"\s+[-\u2013\u2014|]\s+", t) if s.strip()]
    keep = []
    for s in segs:
        if any(p.match(s.strip(" ()[]")) for p in NOISE): continue
        for p in INLINE: s = p.sub(" ", s)
        s = re.sub(r"\(\s*\)|\[\s*\]", " ", s)
        s = " ".join(s.split()).strip(" ,;-([")
        if s and not any(p.match(s.strip(" ()[]")) for p in NOISE): keep.append(s)
    return sanitize(" - ".join(keep)) or sanitize(t)

def expected_from_title(title):
    t = html.unescape(title or "")
    m = re.search(r"(?<![\dx])(\d{1,4})\s*x(?!\d)", t) or re.search(r"(?<![\w.])x\s*(\d{2,4})(?![\w.])", t)
    return int(m.group(1)) if m else None

def thread_id(url):
    m = re.search(r"threads/(\d+)", url or "")
    return m.group(1) if m else ""

def inspect_url(raw):
    """One pasted link -> dict(ok, url, title, folder, expected, error). Reads one guest page of the thread (no login)."""
    url = fg.normalize_url(raw)
    if not url:
        return dict(ok=False, url=(raw or "").strip(), error="Paste a vipergirls.to thread or post link (https://vipergirls.to/threads/…). Bare /posts/ links can't be downloaded.")
    tu = fg.thread_url(url) or url
    try:
        page = fg.http(tu)
    except Exception as e:
        code = getattr(e, "code", None)
        why = (f"ViperGirls answered HTTP {code} (a login or Cloudflare check; Film Tagger does not bypass those)" if code in (401, 403, 429, 503)
               else f"Could not read the thread ({type(e).__name__})")
        return dict(ok=True, url=url, title=None, folder="Set " + thread_id(url), expected=None, error=why)
    info = fg.thread_info(page)
    if not info: return dict(ok=True, url=url, title=None, folder="Set " + thread_id(url), expected=None, error="Could not read the thread title")
    return dict(ok=True, url=url, title=info["title"], folder=clean_title(info["title"]) or "Set " + thread_id(url),
                expected=expected_from_title(info["title"]), error=None)

# ---------- folders ----------
def home_desktop():
    return os.path.join(os.path.expanduser("~"), "Desktop")

def root_candidates():
    d = home_desktop(); tail = os.path.join("06 Images & Memes", ROOT_NAME)
    return [os.path.join(d, "Projects and misc", "Misc 67", tail), os.path.join(d, "Misc 67", tail),
            os.path.join(d, "Misc 69", "Desktop Archive", "Projects", "Projects and misc", "Misc 67", tail)]

def find_root(c):
    """(root, source). The saved setting if it exists; else the folder where most linked person galleries live
    (a 'Porn Stars' folder); else the first known candidate that exists; else (None, None)."""
    v = (db.get_setting(c, ROOT_KEY) or "").strip()
    if v and os.path.isdir(v): return os.path.normpath(v), "setting"
    votes = {}
    for (g,) in c.execute("SELECT gallery_dir FROM people WHERE gallery_dir IS NOT NULL AND gallery_dir!=''"):
        par = os.path.dirname(os.path.normpath(g))
        if os.path.basename(par).lower() == ROOT_NAME.lower() and os.path.isdir(par):
            votes[par] = votes.get(par, 0) + 1
    if votes: return max(votes, key=votes.get), "linked galleries"
    for p in root_candidates():
        if os.path.isdir(p): return p, "known location"
    return None, None

def person_dir(c, row, root, create=True):
    r"""(folder, how): where this person's sets go. An existing linked gallery folder is reused; a stale link (folder gone) falls back
    to '<root>\<same folder name>' when that exists; otherwise '<root>\<Name>' (created, and linked as the profile gallery)."""
    g = (row["gallery_dir"] or "").strip()
    if g and os.path.isdir(g): return os.path.normpath(g), "linked"
    name = sanitize(os.path.basename(g.rstrip("\\/"))) if g else ""
    if name and root and os.path.isdir(os.path.join(root, name)): return os.path.join(root, name), "relinked"
    if not root: return None, "no-root"
    d = os.path.join(root, sanitize(row["name"], 80) or ("Person " + str(row["id"])))
    return d, "new"

def unique_folder(c, pid, pdir, name, url):
    """The set folder name: not used by another URL of this person (' (2)' etc.), short enough for MAX_PATH."""
    room = max(20, 190 - len(pdir)); base = sanitize(name, min(100, room)) or "Set " + thread_id(url)
    used = {r[0].lower() for r in c.execute("SELECT folder FROM pg_sets WHERE person_id=? AND url!=?", (pid, url))}
    cand, n = base, 2
    while cand.lower() in used:
        cand = f"{base[:max(1, room - 5)].rstrip()} ({n})"; n += 1
    return cand

def count_images(d):
    try: return sum(1 for n in os.listdir(d) if os.path.splitext(n)[1].lower() in IMG_EXT and os.path.isfile(os.path.join(d, n)))
    except OSError: return 0

def merge_staged(stage, dest):
    """Move staged files whose names are not in dest yet. Existing files are never replaced. -> (moved, skipped).
    Skipped staged copies (same name already saved) are our own temporary duplicates and are dropped with the staging folder."""
    moved = skipped = 0
    try: names = sorted(os.listdir(stage))
    except OSError: return 0, 0
    for n in names:
        src = os.path.join(stage, n)
        if not os.path.isfile(src) or n.endswith((".part", ".tmp")): continue
        os.makedirs(dest, exist_ok=True)
        dst = os.path.join(dest, n)
        if os.path.exists(dst): skipped += 1; continue
        shutil.move(src, dst); moved += 1
    return moved, skipped

def drop_stage(stage):
    """Remove our own staging folder (only temporary leftovers are in it once merge_staged ran)."""
    try:
        for n in os.listdir(stage):
            p = os.path.join(stage, n)
            if os.path.isfile(p): os.remove(p)
        os.rmdir(stage)
    except OSError: pass

# ---------- records ----------
def get_set(c, pid, url):
    return c.execute("SELECT * FROM pg_sets WHERE person_id=? AND url=?", (pid, url)).fetchone()

def downloaded(row):
    """A set counts as downloaded once any photo was saved from it."""
    return bool(row and (row["files"] or 0) > 0)

def set_view(row, pdir=None):
    d = dict(id=row["id"], url=row["url"], title=row["title"], folder=row["folder"], film_id=row["film_id"], expected=row["expected"],
             files=row["files"] or 0, status=row["status"], error=row["error"], last_at=row["last_at"])
    if pdir:
        p = os.path.join(pdir, row["folder"]); d["present"] = count_images(p) if os.path.isdir(p) else 0; d["exists"] = os.path.isdir(p)
    return d

def person_films(c, ids):
    ids = list(ids); out = []
    for i in range(0, len(ids), 800):
        part = ids[i:i + 800]
        out += [dict(id=r[0], title=r[1], year=r[2], kind=r[3]) for r in c.execute(
            f"SELECT id, title, year, kind FROM films WHERE id IN ({','.join('?' * len(part))})", part)]
    return sorted(out, key=lambda f: ((f["title"] or "").lower(), f["year"] or 0))

# ---------- set cards on the profile: studio / title parsed from the folder (or thread) name ----------
GENERIC_TAIL = {"labs", "lab", "selects", "singles", "studios", "studio", "productions", "production", "network", "pictures", "films", "originals", "media"}
_KNOWN = {"at": 0, "keys": set(), "names": []}

def known_studios(c):
    """Studio names from the library (films.studio), as a set of letters-and-digits keys. Cached for a minute."""
    if time.time() - _KNOWN["at"] < 60 and _KNOWN["keys"]: return _KNOWN["keys"]
    keys = set()
    try:
        for (v,) in c.execute("SELECT DISTINCT studio FROM films WHERE studio IS NOT NULL AND studio!=''"):
            for part in (v or "").split(","):
                part = " ".join(part.split())
                if not part: continue
                keys.add(db.studio_key(part))
                w = part.split()
                while len(w) > 1 and w[-1].lower() in GENERIC_TAIL:
                    w = w[:-1]; keys.add(db.studio_key(" ".join(w)))
    except Exception: pass
    keys.discard("")
    _KNOWN.update(at=time.time(), keys=keys)
    return keys

def parse_set(name, person_names=(), known=()):
    r"""'Reptyle Celestina Blooms & Lexi Luna - Therapist Lexi Luna Brings Celestina…' -> (studio, title).
    The title is what follows the first ' - ' (the first part is 'Studio Performers'). The studio is the longest leading
    1-3 words that is a studio in the library (letters/digits only, so 'TeamSkeet' = 'Team Skeet'), else the words before
    the person's own name, else ''. Either part may be ''. Always shows something: the title falls back to the whole name."""
    s = " ".join(html.unescape(name or "").split())
    s = re.sub(r"^[\(\[]?\d{2,4}[-./]\d{1,2}[-./]\d{1,4}[\)\]]?\s*[-\u2013]?\s*", "", s)
    segs = [x.strip() for x in re.split(r"\s+[-\u2013\u2014]\s+", s) if x.strip()]
    head = segs[0] if segs else s; rest = " - ".join(segs[1:])
    words = head.split(); studio = ""
    for n in (3, 2, 1):
        if len(words) >= n and db.studio_key(" ".join(words[:n])) in known:
            studio = " ".join(words[:n]); break
    if not studio:
        hl = head.lower()
        for pn in person_names:
            i = hl.find((pn or "").lower()) if pn else -1
            if i > 0:
                cand = head[:i].strip(" .,-:")
                if cand and len(cand.split()) <= 3: studio = cand; break
    if not rest:
        rest = head[len(studio):].strip(" .,-:") if studio else head
    elif studio and head.strip() == studio and len(segs) > 2:
        rest = " - ".join(segs[1:])
    return studio, (rest or s)

def person_names(row):
    out = [row["name"]]
    try:
        al = json.loads(row["aliases"] or "[]")
        out += [a for a in al if isinstance(a, str) and len(a.split()) >= 2]
    except Exception: pass
    return [n for n in out if n]

def build_cards(c, row):
    """One card per set subfolder of the person's gallery folder: cover, studio, title, photo count, linked film, thread info."""
    f = row["gallery_dir"]; hid = pgmod.hidden_set(c, row["id"])
    known = known_studios(c); names = person_names(row)
    recs = {r["folder"].lower(): r for r in c.execute("SELECT * FROM pg_sets WHERE person_id=?", (row["id"],))}
    cards = []
    for sub in gallerymod.subfolders(f):
        d = os.path.join(f, sub); imgs = gallerymod._imgs_in(d)
        vis = [n for n in imgs if sub + "/" + n not in hid]
        rec = recs.get(sub.lower()); studio = title = None
        if rec is not None:
            studio, title = rec["studio"], rec["set_title"]
        if studio is None or title is None:
            ps, pt = parse_set(sub, names, known)
            studio = ps if studio is None else studio; title = pt if title is None else title
            if rec is not None:
                try: c.execute("UPDATE pg_sets SET studio=?, set_title=? WHERE id=?", (studio, title, rec["id"])); c.commit()
                except Exception: pass
        film = None
        if rec is not None and rec["film_id"]:
            fr = c.execute("SELECT id, title, year, kind, studio FROM films WHERE id=?", (rec["film_id"],)).fetchone()
            if fr:
                film = dict(id=fr[0], title=fr[1], year=fr[2], kind=fr[3])
                if fr[4]: studio = fr[4].split(",")[0].strip() or studio
        try: mt = os.stat(d).st_mtime
        except OSError: mt = 0
        cards.append(dict(folder=sub, count=len(vis), hidden=len(imgs) - len(vis), cover=(sub + "/" + (vis or imgs)[0]) if imgs else None,
                          studio=studio or "", title=title or sub, film=film, url=rec["url"] if rec is not None else None,
                          status=rec["status"] if rec is not None else None, pg=rec is not None, mtime=mt))
    cards.sort(key=lambda x: (not x["studio"], x["studio"].casefold(), x["title"].casefold(), x["folder"].casefold()))
    return cards

# ---------- the download job (one at a time; sets run one after the other) ----------
JOB = {"running": False, "rows": [], "stop": False}
JOB_LOCK = threading.Lock()

def job_view():
    j = {k: v for k, v in JOB.items() if k != "rows"}
    rows = []
    for r in JOB.get("rows") or []:
        r = dict(r)
        if r["status"] == "downloading":
            r["files"] = fg.DL.get("files") or 0
            r["expected"] = fg.DL.get("expected") or r.get("expected")
            r["msg"] = fg.DL.get("last_msg") or ""
        rows.append(r)
    j["rows"] = rows
    return j

def stop_job():
    JOB["stop"] = True
    if JOB.get("running"): fg.cancel()

def _finish_row(c, r, dest, stage):
    moved, skipped = merge_staged(stage, dest)
    drop_stage(stage)
    n = count_images(dest) if os.path.isdir(dest) else 0
    dl = fg.DL; err = dl.get("error")
    stopped = bool(JOB["stop"] or dl.get("cancelled") or err == "cancelled")
    if stopped: status, err = "stopped", None
    elif err and n == 0: status = "failed"
    elif err: status = "partial"
    else: status = "done"  # the count in the title is only a hint: failures are what the downloader reports
    msg = err or (f"Saved {n} photo{'s' if n != 1 else ''}" + (f" ({moved} new)" if r.get("recheck") else "") if n else "")
    if status == "stopped": msg = f"Stopped with {n} photo{'s' if n != 1 else ''} saved"
    c.execute("UPDATE pg_sets SET files=?, status=?, error=?, last_at=?, expected=COALESCE(?, expected) WHERE id=?",
              (n, status, err, time.time(), dl.get("expected"), r["set_id"])); c.commit()
    r.update(status=status, files=n, error=err, msg=msg, moved=moved)

def _run(pid, pdir, rows):
    c = db.connect()
    try:
        for r in rows:
            if JOB["stop"]:
                r.update(status="stopped", msg="Not started (stopped)")
                c.execute("UPDATE pg_sets SET status='stopped', last_at=? WHERE id=? AND COALESCE(files,0)=0", (time.time(), r["set_id"])); c.commit()
                continue
            dest = os.path.join(pdir, r["folder"]); stage = os.path.join(stage_root(), str(r["set_id"]))
            JOB["cur"] = r["set_id"]; r.update(status="downloading", msg="Starting")
            fg.prepare(); fg.DL.update(running=True, film_id=None, files=0, error=None)
            if JOB["stop"]: fg.cancel()
            try:
                os.makedirs(stage, exist_ok=True)
                fg.run_download(r["url"], stage, fresh=False)
            except Exception as e:
                fg.DL.update(error=f"{type(e).__name__}: {e}")
            fg.DL["running"] = True  # keep Find Gallery out while this set is merged and the next one starts
            try: _finish_row(c, r, dest, stage)
            except Exception as e:
                r.update(status="failed", error=f"{type(e).__name__}: {e}", msg=str(e)); log.warning("Pretty Girls: finishing %s failed: %s", r["url"], e)
    finally:
        JOB.update(running=False, finished_at=time.time(), cur=None)
        fg.DL["running"] = False
        c.close()

def start_job(c, pid, pdir, items, names=()):
    """items: [{url (normalized), folder, title, film_id, expected, recheck}] -> (rows queued, rows skipped, error).
    Called with the person's folder already decided. Sets already downloaded are skipped unless recheck is asked for."""
    with JOB_LOCK:
        if JOB.get("running") or fg.DL.get("running"): return None, None, "A download is already running (Pretty Girls or Find Gallery). Wait for it to finish or press Stop."
        queued, skipped = [], []
        for it in items:
            url = it["url"]; old = get_set(c, pid, url)
            if old and downloaded(old) and old["status"] == "done" and not it.get("recheck"):
                skipped.append(dict(url=url, folder=old["folder"], status="already", msg=f"Already downloaded ({old['files']} photos). Tick re-check to look for missing files."))
                continue
            folder = old["folder"] if old else unique_folder(c, pid, pdir, it.get("folder") or it.get("title") or "", url)
            if old is None:
                ps, pt = parse_set(folder, names, known_studios(c))
                c.execute("INSERT INTO pg_sets(person_id,url,title,folder,film_id,expected,files,status,added_at,studio,set_title) VALUES(?,?,?,?,?,?,0,'queued',?,?,?)",
                          (pid, url, it.get("title"), folder, it.get("film_id"), it.get("expected"), time.time(), ps, pt))
            else:
                c.execute("UPDATE pg_sets SET film_id=COALESCE(?, film_id), status='queued' WHERE id=?", (it.get("film_id"), old["id"]))
            sid = get_set(c, pid, url)["id"]
            queued.append(dict(set_id=sid, url=url, folder=folder, status="queued", files=0, expected=it.get("expected"), msg="Waiting",
                               recheck=bool(old and downloaded(old))))
        c.commit()
        if not queued: return [], skipped, None
        fg.prepare(); fg.DL.update(running=True, film_id=None, files=0, error=None)
        JOB.update(running=True, stop=False, pid=pid, started_at=time.time(), finished_at=None, rows=queued, cur=None)
        threading.Thread(target=_run, args=(pid, pdir, queued), daemon=True).start()
        return queued, skipped, None

# ---------- routes ----------
def register(app, C, pg_row, pg_review, person_entry):
    from flask import request, jsonify
    c0 = C(); c0.execute(SCHEMA)
    have = {r[1] for r in c0.execute("PRAGMA table_info(pg_sets)")}
    for col in ("studio", "set_title"):  # parsed studio and clean title of a set (added later; NULL = not parsed yet)
        if col not in have: c0.execute(f"ALTER TABLE pg_sets ADD COLUMN {col} TEXT")
    c0.commit()

    def _person(pid):
        c = C(); row = pg_row(c, pid)
        if not row: return c, None, (jsonify(error="Unknown person"), 404)
        if pg_review(c, row): return c, None, (jsonify(error="Hidden: this person is in a title flagged for review by hand"), 403)
        return c, row, None

    @app.get("/api/person/<int:pid>/pretty-girls")
    def pg_info(pid):
        """Window data: root folder, this person's folder, downloaded sets, and her films/scenes for the optional link."""
        c, row, err = _person(pid)
        if err: return err
        root, src = find_root(c); pdir, how = person_dir(c, row, root)
        sets = [set_view(r, pdir) for r in c.execute("SELECT * FROM pg_sets WHERE person_id=? ORDER BY id", (row["id"],))]
        try: films = person_films(c, person_entry(c, row)["films"])
        except Exception: films = []
        return jsonify(person=dict(id=row["id"], name=row["name"]), root=root, root_source=src, folder=pdir, how=how, sets=sets, films=films,
                       job=job_view() if JOB.get("pid") == row["id"] else None, busy=bool(JOB.get("running") or fg.DL.get("running")))

    @app.post("/api/person/<int:pid>/pretty-girls/inspect")
    def pg_inspect(pid):
        """{url}: read the thread title (one guest page) -> suggested folder name, photo count, and whether it was downloaded already."""
        c, row, err = _person(pid)
        if err: return err
        r = inspect_url((request.json or {}).get("url"))
        if r.get("ok"):
            old = get_set(c, row["id"], r["url"])
            r["existing"] = set_view(old) if old else None
            if old: r["folder"] = old["folder"]
        return jsonify(r), (200 if r.get("ok") else 400)

    @app.post("/api/person/<int:pid>/pretty-girls/download")
    def pg_download(pid):
        """{rows: [{url, folder, title?, film_id?, expected?, recheck?}]}: download the sets one after the other into the person's folder."""
        c, row, err = _person(pid)
        if err: return err
        root, _ = find_root(c)
        pdir, how = person_dir(c, row, root)
        if not pdir: return jsonify(error="Pick the Porn Stars folder first (Folder… in this window)."), 400
        items, bad = [], []
        for it in (request.json or {}).get("rows") or []:
            u = fg.normalize_url(it.get("url"))
            if not u: bad.append(it.get("url")); continue
            fid = it.get("film_id")
            try: fid = int(fid) if fid not in (None, "") else None
            except (TypeError, ValueError): fid = None
            if fid is not None and not c.execute("SELECT 1 FROM films WHERE id=?", (fid,)).fetchone(): fid = None
            items.append(dict(url=u, folder=sanitize(it.get("folder") or "") or None, title=it.get("title"), expected=it.get("expected"),
                              film_id=fid, recheck=bool(it.get("recheck"))))
        if not items: return jsonify(error="No valid ViperGirls links", bad=bad), 400
        if how == "new":
            try: os.makedirs(pdir, exist_ok=True)
            except OSError as e: return jsonify(error=f"Could not create {pdir}: {e}"), 500
        if how in ("new", "relinked") and (row["gallery_dir"] or "") != pdir:
            c.execute("UPDATE people SET gallery_dir=? WHERE id=?", (pdir, row["id"])); c.commit()  # profile gallery = her folder
        q, sk, e = start_job(c, row["id"], pdir, items, person_names(row))
        if e: return jsonify(error=e), 409
        return jsonify(ok=True, queued=len(q), skipped=sk, bad=bad, folder=pdir, linked=how in ("new", "relinked"), how=how)

    @app.get("/api/person/<int:pid>/pretty-girls/sets")
    def pg_sets_cards(pid):
        """Cards for the profile: one per set subfolder of her gallery folder (cover, studio, title, count, linked film)."""
        c, row, err = _person(pid)
        if err: return err
        f = row["gallery_dir"]
        if not f or not os.path.isdir(f): return jsonify(folder=f, sets=[])
        return jsonify(folder=f, sets=build_cards(c, row))

    @app.post("/api/person/<int:pid>/pretty-girls/open")
    def pg_open_folder(pid):
        """{folder?}: open her gallery folder, or one of its set subfolders, in Explorer."""
        c, row, err = _person(pid)
        if err: return err
        f = row["gallery_dir"]
        if not f or not os.path.isdir(f): return jsonify(error="No gallery folder"), 404
        sub = str((request.json or {}).get("folder") or "")
        target = f
        if sub:
            if sub not in gallerymod.subfolders(f): return jsonify(error="No such set folder"), 404
            target = os.path.join(f, sub)
        if os.name != "nt": return jsonify(error="Only available on Windows"), 400
        os.startfile(target)
        return jsonify(ok=True, path=target)

    @app.get("/api/pretty-girls/status")
    def pg_status():
        return jsonify(job_view())

    @app.post("/api/pretty-girls/stop")
    def pg_stop():
        stop_job()
        return jsonify(ok=True)

    @app.post("/api/pretty-girls/root")
    def pg_root_set():
        """{path}: the 'Porn Stars' folder (must exist). Empty clears the setting (auto-detect again)."""
        c = C(); p = str((request.json or {}).get("path") or "").strip().strip('"').strip()
        if p:
            p = os.path.normpath(p)
            if not os.path.isdir(p): return jsonify(error="That folder doesn't exist: " + p), 400
        db.set_setting(c, ROOT_KEY, p)
        try: c.commit()
        except Exception: pass
        root, src = find_root(c)
        return jsonify(ok=True, root=root, root_source=src)
