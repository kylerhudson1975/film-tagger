"""Find Gallery: search ViperGirls (as a guest, no login) for a scene's photo set and download it with gallery-dl.

gallery-dl (GPL-2.0, https://github.com/mikf/gallery-dl) is used only as a separate program via subprocess
(`python -m gallery_dl`); it is never imported. Search strategy (thread titles are unreliable, so the scene title is
never used): performer keyword(s) limited to the studio's prefix tag, else performers + studio as plain text.
Results are ranked by how many of the scene's performers and its studio appear in the thread title, with a small
boost when a date in the title is close to the release date."""
import os, re, sys, hashlib, json, time, html, threading, subprocess, tempfile, urllib.request, urllib.parse, datetime
import db, logging
log = logging.getLogger("filmtagger.findgallery")

BASE = "https://vipergirls.to/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FilmTagger"
MIN_GAP_S = 20          # at least 20 s between searches (be polite to the forum)
CACHE_S = 3600          # cache results for an hour
PREFIX_TTL_S = 7 * 86400
MIN_FILE_BYTES = 10 * 1024
PLACEHOLDER_SIZES = {8090, 9584, 503, 2142, 8183}  # 8183 = Imagetwist 'deleted or moved' image (HEAD Content-Length)  # known 'image removed' / placeholder sizes (anything < 10 KB is dropped anyway)
DL_TIMEOUT_S = 45 * 60
HTTP_TIMEOUT_S = 15     # every request to the forum gives up after this
LOCK_WAIT_S = 30        # a search waits at most this long for another search to finish
MAX_STEPS = 7           # most forum searches one Find Gallery search may make
SEARCH_BUDGET_S = 150   # a Find Gallery search stops starting new steps after this
SEARCH = {"step": "", "started": 0.0, "n": 0}  # progress of the current search, shown by the panel

_LOCK = threading.Lock(); _STATE = {"last": 0.0}; _CACHE = {}; _PREFIX = {"at": 0, "list": []}

def http(url, data=None, timeout=HTTP_TIMEOUT_S):
    """GET (or POST form data) -> text. Patched in tests."""
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def key(s): return db.studio_key(s)

# ---------- prefixes (from the Advanced Search form) ----------
def parse_prefixes(page):
    i = page.find('name="prefixchoice[]"')
    if i < 0: return []
    j = page.find("</select>", i)
    return [(html.unescape(v), html.unescape(t).strip()) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', page[i:j]) if v]

FORUM_NAME = "Adult Photo Sets"
FORUM_FALLBACK = "235"  # its id on vipergirls.to (Oct 2026), used if the form can't be parsed

def parse_forum_id(page, name=FORUM_NAME):
    """Forum id of the option labelled exactly `name` in the search form's forum list, or None."""
    for m in re.finditer(r'<option[^>]*value="(\d+)"[^>]*>([^<]*)<', page or ""):
        if html.unescape(m.group(2)).strip().lower() == name.lower(): return m.group(1)
    return None

def forum_id():
    return _PREFIX.get("forum") or FORUM_FALLBACK

def prefixes(cache_file=None):
    if _PREFIX["list"] and time.time() - _PREFIX["at"] < PREFIX_TTL_S: return _PREFIX["list"]
    if cache_file and os.path.exists(cache_file):
        try:
            d = json.load(open(cache_file, encoding="utf-8"))
            if time.time() - d["at"] < PREFIX_TTL_S and d.get("forum"):
                _PREFIX.update(at=d["at"], list=[tuple(x) for x in d["list"]], forum=str(d["forum"])); return _PREFIX["list"]
        except Exception: pass
    page = http(BASE + "search.php?search_type=1")
    lst = parse_prefixes(page); fid = parse_forum_id(page)
    if not fid: log.warning("Find Gallery: 'Adult Photo Sets' forum not found in the search form; using id %s", FORUM_FALLBACK)
    _PREFIX["forum"] = fid or FORUM_FALLBACK
    if lst:
        _PREFIX.update(at=time.time(), list=lst)
        if cache_file:
            try: json.dump({"at": _PREFIX["at"], "list": lst, "forum": _PREFIX["forum"]}, open(cache_file, "w", encoding="utf-8"))
            except OSError: pass
    return lst

def match_prefix(studio_names, plist):
    """Prefix value whose label or value matches the studio or an alias (spaces, case, punctuation and .com ignored)."""
    want = {key(n) for n in studio_names if n} - {""}
    want |= {re.sub(r"(com|net|org)$", "", k) for k in want}
    for v, label in plist:
        ks = {key(label), key(v), re.sub(r"(com|net|org)$", "", key(v)), re.sub(r"(com|net|org)$", "", key(label))}
        if ks & want: return v
    return None

# ---------- search ----------
def parse_results(page):
    """Search results page (posts or threads view) -> [{thread_id, title, url, post_url}] in page order, one per thread."""
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="(threads/(\d+)[^"]*)"[^>]*title="([^"]*)"', page):
        tid = m.group(2)
        if tid in seen: continue
        seen.add(tid)
        pm = re.search(r'href="(threads/' + tid + r'[^"]*[?&](?:amp;)?p=(\d+)[^"]*)"', page[m.end():m.end() + 6000])
        out.append(dict(thread_id=tid, title=html.unescape(m.group(3)).strip(), url=BASE + "threads/" + tid,
                        post_url=post_link(tid, pm.group(2)) if pm else None))
    for m in re.finditer(r'<a[^>]+href="(threads/(\d+)[^"]*)"[^>]*id="thread_title_\d+"[^>]*>([^<]*)</a>', page):  # threads view
        tid = m.group(2)
        if tid not in seen:
            seen.add(tid); out.append(dict(thread_id=tid, title=html.unescape(m.group(3)).strip(), url=BASE + "threads/" + tid, post_url=None))
    return out

def guess_names(text, studio_names=()):
    """Unlinked scene: 'Elena Koshka Aubrey Sinclair' (title/cast/file name) -> ['Elena Koshka', 'Aubrey Sinclair'].
    Drops studio words and dates/numbers, then pairs words up (first + last name)."""
    t = re.sub(r"[._]+", " ", text or "")
    for n in sorted(studio_names, key=len, reverse=True):
        for v in {n, n.replace(" ", "")}:
            t = re.sub(re.escape(v), " ", t, flags=re.I)
    w = [x for x in re.split(r"[\s,&+/()\[\]-]+", t) if x and not re.search(r"\d", x) and x.lower() not in ("and", "with", "x", "mp4")]
    if len(w) >= 4 and len(w) % 2 == 0: return [" ".join(w[i:i + 2]) for i in range(0, len(w), 2)]
    return [" ".join(w)] if w else []

def form(query, prefix=None, all_forums=False):
    d = {"do": "process", "securitytoken": "guest", "searchfromtype": "vBForum:Post", "contenttypeid": "1", "query": query,
         "titleonly": "0", "showposts": "1", "childforums": "1", "forumchoice[]": [""] if all_forums else [forum_id()], "sortby": "dateline", "order": "descending",
         "searchdate": "0", "beforeafter": "after", "dosearch": "Search Now"}
    if prefix: d["prefixchoice[]"] = [prefix]
    return d

def wait_s():
    return max(0.0, MIN_GAP_S - (time.time() - _STATE["last"]))

def search(query, prefix=None, block=False, all_forums=False):
    """One forum search (cached). Raises Busy(seconds) if another search ran less than 20 s ago (unless block)."""
    ck = (query.strip().lower(), prefix or "", "" if all_forums else forum_id())  # forum is part of the key
    hit = _CACHE.get(ck)
    if hit and time.time() - hit[0] < CACHE_S: return hit[1], True
    if search_cancelled(): raise SearchCancelled()
    t_lock = time.time()
    while not _LOCK.acquire(timeout=0.2):  # one search at a time, never wait forever; wakes on cancel
        if search_cancelled(): raise SearchCancelled()
        if time.time() - t_lock > (LOCK_WAIT_S if block else 0.5): raise Busy(max(wait_s(), 5))
    try:
        w = wait_s()
        if w > 0:
            if not block: raise Busy(w)
            if SEARCH_CANCEL.wait(w): raise SearchCancelled()  # the 20 s spacing wait ends at once on cancel
        if search_cancelled(): raise SearchCancelled()
        try: page = _search_http(BASE + "search.php?do=process", form(query, prefix, all_forums))
        finally: _STATE["last"] = time.time()
    finally:
        _LOCK.release()
    res = parse_results(page)
    _CACHE[ck] = (time.time(), res)
    return res, False

SEARCH_CANCEL = threading.Event()  # set by cancel_search(): the running search stops before its next forum request

class SearchCancelled(Exception): pass

def cancel_search(): SEARCH_CANCEL.set()
def search_cancelled(): return SEARCH_CANCEL.is_set()

def _search_http(url, data):
    """http() in a helper thread; raises SearchCancelled at once on cancel (the abandoned read ends by its timeout)."""
    box = {}
    def run():
        try: box["r"] = http(url, data, timeout=HTTP_TIMEOUT_S)
        except BaseException as e: box["e"] = e
    t = threading.Thread(target=run, daemon=True); t.start()
    while t.is_alive():
        if search_cancelled(): raise SearchCancelled()
        t.join(0.2)
    if "e" in box: raise box["e"]
    return box["r"]

class Busy(Exception):
    def __init__(self, s): super().__init__(f"wait {s:.0f}s"); self.seconds = s

# ---------- ranking ----------
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
def title_dates(t):
    out = []
    for y, mo, d in re.findall(r"\b((?:19|20)\d\d)[.\-/ ](\d{1,2})[.\-/ ](\d{1,2})\b", t): out.append((int(y), int(mo), int(d)))
    for d, mo, y in re.findall(r"\b(\d{1,2})[.\-/](\d{1,2})[.\-/]((?:19|20)\d\d)\b", t): out.append((int(y), int(mo), int(d)))
    for mo, d, y in re.findall(r"\b([A-Za-z]{3})[a-z]*\.? (\d{1,2}),? ((?:19|20)\d\d)\b", t):
        if mo.lower() in MONTHS: out.append((int(y), MONTHS[mo.lower()], int(d)))
    res = []
    for y, mo, d in out:
        try: res.append(datetime.date(y, mo, d))
        except ValueError: pass
    return res

def rank(results, performers, studio_names, release_date=None, prefix_used=False, scene_title=None):
    """Score = performers found + 1 for the studio (or alias / prefix search) + up to 0.5 when a title date is close
    + 0.5 when the scene's own title is in the thread title (sets are often posted under another performer name)."""
    stk = key(scene_title) if scene_title else ""
    if len(stk) < 5: stk = ""  # too short to mean anything
    rd = None
    try: rd = datetime.date.fromisoformat(release_date[:10]) if release_date else None
    except ValueError: pass
    groups = [[n] if isinstance(n, str) else list(n) for n in performers]  # each performer: name, then aliases
    groups = [[x for x in g if x and x.strip()] for g in groups]; groups = [g for g in groups if g]
    sk = {key(s) for s in studio_names if s} - {""}
    for r in results:
        t = db.fold(r["title"]); tk = key(r["title"])
        found = []
        for g in groups:  # an alias counts as that performer
            hit = next((n for n in g if db.fold(" ".join(n.split())) in t or key(n) in tk), None)
            if hit: found.append(hit)
        st = bool(prefix_used) or bool(r.get("_prefix")) or any(k and k in tk for k in sk)
        tf = bool(stk and stk in tk)
        boost = 0.0
        if rd:
            ds = [abs((d - rd).days) for d in title_dates(r["title"])]
            if ds: boost = 0.5 if min(ds) == 0 else 0.3 if min(ds) <= 7 else 0.1 if min(ds) <= 31 else 0.0
        r.update(score=round(len(found) + (1 if st else 0) + boost + (0.5 if tf else 0), 2), performers_found=len(found), matched=found, studio_found=st, date_boost=boost, title_found=tf)
    return sorted(results, key=lambda r: -r["score"])

# ---------- URLs ----------
def post_link(tid, pid):
    """The post form gallery-dl's vipergirls extractor accepts: threads/<id>?p=<pid>#post<pid>."""
    return f"{BASE}threads/{tid}?p={pid}#post{pid}"

def normalize_url(u):
    """A pasted ViperGirls thread or post URL -> URL gallery-dl accepts (session code etc. dropped), or None.
    threads/<id>[-slug][?...] -> threads/<id>;  ...?p=<pid> or #post<pid> -> threads/<id>?p=<pid>#post<pid>.
    Bare posts/<pid> links carry no thread id, which gallery-dl needs, so they are refused."""
    u = (u or "").strip().replace("&amp;", "&")
    m = re.match(r"^(?:https?://)?(?:www\.)?vipergirls\.to/threads/(\d+)(?:-[^\s/?#]*)?/?(?:page\d+)?(\?[^\s#]*)?(#post(\d+))?$", u, re.I)
    if not m: return None
    q = urllib.parse.parse_qs((m.group(2) or "")[1:])
    pid = (q.get("p") or [None])[0] or m.group(4)
    if pid and pid.isdigit(): return post_link(m.group(1), pid)  # one post = one photo set
    return BASE + "threads/" + m.group(1)

# ---------- learning from a hand-pasted thread URL ----------
def thread_url(u):
    """Normalized thread/post URL -> the thread page URL (no post id), or None."""
    m = re.match(r"(https://vipergirls\.to/threads/\d+)", u or "")
    return m.group(1) if m else None

def thread_info(page):
    """Thread page -> dict(title, slug, forums) (text only). title is the thread title as shown (prefix included);
    slug is the URL slug (vBulletin leaves the prefix out of it); forums are the breadcrumb forum names. None if unreadable."""
    page = page or ""
    m = re.search(r'<span class="threadtitle"><a href="threads/\d+-?([^"?#]*)[^"]*"[^>]*>([^<]*)</a>', page)
    if m: slug, title = m.group(1), m.group(2)
    else:
        t = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
        if not t: return None
        slug, title = "", t.group(1)
    title = " ".join(html.unescape(title).split())
    if not title: return None
    forums = [" ".join(html.unescape(x).split()) for x in re.findall(r'<li class="navbit"><a href="forums/[^"]*">([^<]*)</a>', page)]
    return dict(title=title, slug=urllib.parse.unquote(slug), forums=forums)

def title_prefix(title, slug, plist):
    """The forum prefix a thread was posted under -> (value, label) or None. The prefix is the title's leading text that
    the slug leaves out ('BadMILFS JC Wilds, ...' vs slug 'JC-Wilds-...'); else the longest prefix label the title starts with."""
    words = (title or "").split(); sk = key(slug.replace("-", " "))[:12]
    if sk:
        for i in range(1, min(len(words), 6)):
            if key(" ".join(words[i:])).startswith(sk):
                v = match_prefix([" ".join(words[:i])], plist)
                if v: return v, dict(plist).get(v, v)
                break
    tk = key(title)
    for v, label in sorted(plist, key=lambda x: -len(key(x[1]))):
        if key(label) and tk.startswith(key(label)): return v, label
    return None

def names_in_title(title, performers):
    """True if any performer (or alias) appears in the title, False if none do, None if the scene has no performers."""
    groups = [[n] if isinstance(n, str) else list(n) for n in performers]
    groups = [[x for x in g if x and x.strip()] for g in groups]; groups = [g for g in groups if g]
    if not groups: return None
    t, tk = db.fold(title), key(title)
    return any(db.fold(" ".join(n.split())) in t or key(n) in tk for g in groups for n in g)

def learn(page, studio, performers, plist):
    """Rule learned from a hand-pasted thread page for `studio` -> dict(prefix, prefix_label, names_in_title, notes) or None.
    Only threads in Adult Photo Sets (or its subforums) count, since searches only look there. Nothing here builds a search."""
    info = thread_info(page)
    if not info or not studio: return None
    if info["forums"] and not any(f.lower() == FORUM_NAME.lower() for f in info["forums"]): return None
    pre = title_prefix(info["title"], info["slug"], plist)
    nit = names_in_title(info["title"], performers)
    if not pre and nit is not False: return None
    notes = []
    if pre: notes.append(f"{studio} threads are posted under prefix '{pre[1]}'")
    if nit is False: notes.append("thread titles leave performer names out, so searches lean on the prefix + last names and aliases")
    return dict(prefix=pre[0] if pre else None, prefix_label=pre[1] if pre else None, names_in_title=nit,
                notes="; ".join(notes)[:1].upper() + "; ".join(notes)[1:] + ".")


# ---------- image-host page -> direct URL (gallery-dl's imx.to extractor still expects the old HTML) ----------
IMX_PAGE_RE = re.compile(r"^https?://(?:www\.)?(?:imx\.to|img\.yt)/(?:i/|img-)(\w+)", re.I)
IMX_REMOVED_RE = re.compile(r"This image has been removed or is missing", re.I)
IMX_THUMB_RE = re.compile(
    r"(?i)^https?://(?:image\.)?imx\.to/u/t/(\d{4}/\d{2}/\d{2}/)(\w+)(\.[A-Za-z0-9]+)$")
# 2015-era threads (e.g. Passion-HD): <a href=imx.to/img-<pageid>.html><img src=imx.to/upload/small/YYYY/MM/DD/<fileid>.jpg>.
# The file id differs from the page id; the full file is image.imx.to/u/i/YYYY/MM/DD/<fileid>.jpg (verified 2026-12).
IMX_OLD_THUMB_RE = re.compile(
    r"(?i)^https?://(?:image\.)?imx\.to/upload/small/(\d{4}/\d{2}/\d{2}/)(\w+)(\.[A-Za-z0-9]+)$")
# many resolved links pointing at one URL = our parser grabbed a shared placeholder / ad, not the set
DUP_RESOLVE_N = 3

def format_msg(host="the image host"):
    """Shown when we cannot read a host's page format. Never used for a confirmed deletion."""
    return f"Couldn't read {host}'s page format — please report this gallery."

def imx_full_from_thumb(href, thumb_src):
    """ViperGirls posts imx thumbs as image.imx.to/u/t/YYYY/MM/DD/<id>.jpg next to href imx.to/i/<id>.
    Full-size is the same path with /u/t/ -> /u/i/. Returns None when the thumb does not match the href id."""
    m = IMX_PAGE_RE.match((href or "").strip())
    if not m: return None
    token = m.group(1)
    src = html.unescape(thumb_src or "").strip()
    tm = IMX_THUMB_RE.match(src)
    if not tm or tm.group(2).lower() != token.lower(): return None
    return f"https://image.imx.to/u/i/{tm.group(1)}{tm.group(2)}{tm.group(3)}"

def imx_old_full_from_thumb(href, thumb_src):
    """Old-layout imx thumb (imx.to/upload/small/...) next to an imx.to page link -> image.imx.to/u/i/... (None if no match)."""
    if not IMX_PAGE_RE.match((href or "").strip()): return None
    tm = IMX_OLD_THUMB_RE.match(html.unescape(thumb_src or "").strip())
    if not tm: return None
    return f"https://image.imx.to/u/i/{tm.group(1)}{tm.group(2)}{tm.group(3)}"

# Other ViperGirls hosts: only thumb->full rewrites verified by HTTP status, content-type, and size
# (full-size larger than the thumb). Never treat a thumbnail as the download target.
PIXHOST_THUMB_RE = re.compile(r"(?i)^https?://t(\d+)\.pixhost\.(cc|to)/thumbs/(.+)$")
PIXHOST_PAGE_RE = re.compile(r"(?i)^https?://(?:www\.)?pixhost\.(cc|to)/show/(.+)$")
IT_THUMB_RE = re.compile(r"(?i)^https?://img(\d+)\.imagetwist\.com/th/(\d+)/(\w+)\.(jpe?g|png|webp)$")
IT_PAGE_RE = re.compile(r"(?i)^https?://(?:www\.)?imagetwist\.com/(\w+)(?:/|$)")
VIPR_THUMB_RE = re.compile(r"(?i)^https?://i(\d+)\.vipr\.im/th/(\d+)/(\w+)\.(jpe?g|png|webp)$")
VIPR_PAGE_RE = re.compile(r"(?i)^https?://(?:www\.)?vipr\.im/(\w+)/?$")
TURBO_THUMB_RE = re.compile(r"(?i)^https?://s\d+d\d+\.turboimg\.net/t1/(\d+)_(.+)$")
TURBO_PAGE_RE = re.compile(r"(?i)^https?://(?:www\.)?turboimagehost\.com/p/(\d+)/")
DIRECT_IMG_RE = re.compile(r"(?i)\.(?:jpe?g|png|webp|gif)$")

def pixhost_full_from_thumb(href, thumb_src):
    """tN.pixhost.cc/thumbs/X/file -> imgN.pixhost.cc/images/X/file (same for .to)."""
    tm = PIXHOST_THUMB_RE.match(html.unescape(thumb_src or "").strip())
    if not tm: return None
    hm = PIXHOST_PAGE_RE.match((href or "").strip())
    if hm and hm.group(2).rstrip("/").lower() != tm.group(3).rstrip("/").lower(): return None
    return f"https://img{tm.group(1)}.pixhost.{tm.group(2)}/images/{tm.group(3)}"

def imagetwist_full_from_thumb(href, thumb_src):
    """imgN.imagetwist.com/th/{dir}/{id}.jpg -> .../i/{dir}/{id}.jpg.
    Do not append the original filename: /i/{dir}/{id}/{name}.jpg is the 8183-byte 'deleted' placeholder."""
    tm = IT_THUMB_RE.match(html.unescape(thumb_src or "").strip())
    if not tm: return None
    hm = IT_PAGE_RE.match((href or "").strip())
    if hm and hm.group(1).lower() != tm.group(3).lower(): return None
    return f"https://img{tm.group(1)}.imagetwist.com/i/{tm.group(2)}/{tm.group(3)}.{tm.group(4)}"

def vipr_full_from_thumb(href, thumb_src):
    """iN.vipr.im/th/{dir}/{id}.jpg -> iN.vipr.im/i/{dir}/{id}.jpg."""
    tm = VIPR_THUMB_RE.match(html.unescape(thumb_src or "").strip())
    if not tm: return None
    hm = VIPR_PAGE_RE.match((href or "").strip())
    if hm and hm.group(1).lower() != tm.group(3).lower(): return None
    return f"https://i{tm.group(1)}.vipr.im/i/{tm.group(2)}/{tm.group(3)}.{tm.group(4)}"

def turbo_full_from_thumb(href, thumb_src):
    """turboimagehost full-size is not derivable from the VG thumb in 2026: the old /t1/ -> /sp/
    path 404s, and other CDN guesses return 404 or a 5027-byte missing gif. Never use the ~16 KB
    /t1/ thumb as a stand-in for a full-size set, and never open the Cloudflare-protected HTML page."""
    return None

def is_html_view_page(url):
    """Host view/HTML pages (not a direct file). Includes turboimagehost.com/p/*.html."""
    u = (url or "").strip()
    if not u: return False
    if TURBO_PAGE_RE.match(u) or IMX_PAGE_RE.match(u): return True
    if PIXHOST_PAGE_RE.match(u) or IT_PAGE_RE.match(u) or VIPR_PAGE_RE.match(u): return True
    if re.match(r"(?i)^https?://(?:www\.)?imagebam\.com/image/", u): return True
    if re.match(r"(?i)^https?://(?:www\.)?pimpandhost\.com/", u): return True
    return False

def is_direct_image_url(url):
    """True when href already points at a file (e.g. imagevenue cdn-images ..._o.jpg)."""
    u = (url or "").strip()
    if not u or is_html_view_page(u): return False
    return bool(DIRECT_IMG_RE.search(urllib.parse.urlsplit(u).path))

def direct_from_thumb(href, thumb_src):
    """ViperGirls <a href> + thumb src -> direct full-size URL, or None if no verified rewrite applies."""
    for fn in (imx_full_from_thumb, imx_old_full_from_thumb, pixhost_full_from_thumb, imagetwist_full_from_thumb, vipr_full_from_thumb):
        u = fn(href, thumb_src)
        if u: return u
    if is_direct_image_url(href):
        return href
    return None

def cf_host_name(host):
    h = (host or "the image host").lower()
    if h.startswith("www."): h = h[4:]
    h = h.split(":")[0]
    if "turboimagehost" in h or "turboimg" in h: return "turboimagehost"
    for name in ("pixhost", "imagebam", "imagetwist", "vipr.im", "pimpandhost", "postimg", "imagevenue", "imx.to"):
        if name in h: return name
    return h or "the image host"

def cf_msg(host="the image host"):
    """Shown when a host blocks automated downloads with Cloudflare. Never try to solve the challenge."""
    return (f"{cf_host_name(host)} is blocking automated downloads (Cloudflare) — "
            "open the thread to save manually.")

def is_cf_blocked_page(url):
    """HTML pages we know will 403 behind Cloudflare; do not send them to gallery-dl."""
    return bool(TURBO_PAGE_RE.match((url or "").strip()))

def host_referer(url):
    """Parent-site Referer for a direct CDN URL (hotlink-friendly). None if unknown."""
    h = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    if h.startswith("www."): h = h[4:]
    if "turboimg.net" in h or "turboimagehost.com" in h: return "https://www.turboimagehost.com/"
    if h.endswith(".pixhost.cc") or h.endswith(".pixhost.to") or h in ("pixhost.cc", "pixhost.to"):
        return "https://pixhost.to/"
    if "imagetwist.com" in h: return "https://imagetwist.com/"
    if h.endswith("vipr.im"): return "https://vipr.im/"
    if "imx.to" in h: return "https://imx.to/"
    if "imagevenue.com" in h: return "https://www.imagevenue.com/"
    return None

def common_referer(urls):
    """A single Referer shared by every URL, or None when the set is mixed/unknown."""
    refs = {host_referer(u) for u in (urls or []) if u}
    return next(iter(refs)) if len(refs) == 1 and next(iter(refs)) else None

def parse_imx_image_url(page):
    """Full-size image URL from an imx.to view page (text only). Prefers classed full-size images; skips tiny
    UI icons. Supports the old centred <a href> layout and <img class="centred img-full">. Never opens bytes."""
    page = page or ""
    for pat in (
        r'<img[^>]+class="[^"]*\bimg-full\b[^"]*"[^>]*\bsrc="(https?://[^"]+)"',
        r'<img[^>]+class="[^"]*\bcentred\b[^"]*"[^>]*\bsrc="(https?://[^"]+)"',
        r'<img[^>]+\bsrc="(https?://[^"]+)"[^>]*class="[^"]*\b(?:img-full|centred)\b[^"]*"',
        r'<div style="text-align:center;"><a href="(https?://[^"]+)"',
        # 2026 layout: the page after "Continue" is just <img src="https://image.imx.to/u/i/YYYY/MM/DD/<id>.jpg" ...> (no class)
        r'<img[^>]+\bsrc="(https?://[^"]*imx\.to/(?:u/i|upload/(?:big|img))/[^"]+)"',
    ):
        m = re.search(pat, page, re.I)
        if not m: continue
        u = html.unescape(m.group(1))
        # never accept a thumbnail path as the download target
        if re.search(r"/u/t/", u, re.I): continue
        if "/css/" in u or u.endswith(".png") and "imx.to/u/" not in u: continue
        return u
    return None

_DL_LOCK = threading.Lock()
def _dl_inc(key):
    with _DL_LOCK: DL[key] = DL.get(key, 0) + 1

def resolve_imx(url):
    """imx.to / img.yt image-page URL -> direct image URL, or None if the host reports it missing/unreadable.
    Other URLs are returned unchanged. Uses the continue form (imgToken when present). Text / headers only.
    Increments DL['imx_removed'] when the host says the image was removed (positive deletion evidence)."""
    m = IMX_PAGE_RE.match((url or "").strip())
    if not m: return url
    page_url = "https://imx.to/i/" + m.group(1)
    try: page = http(page_url, timeout=RESOLVE_HTTP_S)
    except Exception: return None
    if IMX_REMOVED_RE.search(page or ""):
        _dl_inc("imx_removed"); return None
    direct = parse_imx_image_url(page)
    if direct: return direct
    data = {"imgContinue": "Continue to your image..."}
    tok = re.search(r'name="imgToken"\s+value="([^"]+)"', page or "")
    if tok: data["imgToken"] = tok.group(1)
    try: page2 = http(page_url, data=data, timeout=RESOLVE_HTTP_S)
    except Exception: return None
    if IMX_REMOVED_RE.search(page2 or ""):
        _dl_inc("imx_removed"); return None
    return parse_imx_image_url(page2)

def resolve_failure(urls):
    """If every link failed, or many resolved to the same URL (shared placeholder/ad), return format_msg; else None."""
    nonempty = [u for u in (urls or []) if u]
    if not nonempty:
        host = "imx.to" if any(IMX_PAGE_RE.match(u or "") for u in (urls or []) or [""]) else "the image host"
        # positive deletion evidence from resolve_imx
        if DL.get("imx_removed"): return None  # caller uses MISSING_MSG
        return format_msg(host)
    from collections import Counter
    url, n = Counter(nonempty).most_common(1)[0]
    if n >= DUP_RESOLVE_N and n * 2 >= len(nonempty):
        return format_msg(urllib.parse.urlsplit(url).hostname or "the image host")
    return None

RESOLVE_WORKERS = 6        # links resolved at the same time
RESOLVE_HTTP_S = 10        # one page request while resolving gives up after this
RESOLVE_LINK_S = 35        # one link (all its requests) is abandoned after this and reported as skipped
RESOLVE_BUDGET_S = 240     # resolving stops starting new links after this; the rest are skipped and reported

GENERIC_SKIP_RE = re.compile(r"(?i)(logo|banner|icon|sprite|avatar|favicon|button|/ads?/|spacer|pixel|blank|loading|emoji|smil)")
OG_IMAGE_RES = (
    re.compile(r'(?is)<meta[^>]+(?:property|name)=["\'](?:og:image(?::url|:secure_url)?|twitter:image(?::src)?)["\'][^>]*?content=["\']([^"\']+)'),
    re.compile(r'(?is)<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image(?::url|:secure_url)?|twitter:image(?::src)?)["\']'),
    re.compile(r'(?is)<link[^>]+rel=["\']image_src["\'][^>]*?href=["\']([^"\']+)'),
)

def head_info(url, timeout=RESOLVE_HTTP_S):
    """(content-type, content-length) of a URL by HEAD (falling back to a ranged GET); (\'\', 0) when unknown."""
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Range": "bytes=0-0"} if method == "GET" else {"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                n = r.headers.get("Content-Length") or "0"
                cr = r.headers.get("Content-Range") or ""
                if "/" in cr and cr.rsplit("/", 1)[-1].isdigit(): n = cr.rsplit("/", 1)[-1]
                return ct, int(n) if str(n).isdigit() else 0
        except Exception: continue
    return "", 0

def generic_image_candidates(page, base):
    """Image URLs on an unknown host's view page, best guess first: og:image / twitter:image / image_src, then the
    <img> tags (largest declared size first; logos, banners and icons dropped). Absolute URLs, no duplicates."""
    out = []
    def add(u):
        u = html.unescape((u or "").strip())
        if not u or u.startswith("data:"): return
        u = urllib.parse.urljoin(base, u)
        if u.startswith(("http://", "https://")) and u not in out: out.append(u)
    for rx in OG_IMAGE_RES:
        for m in rx.finditer(page or ""): add(m.group(1))
    imgs = []
    for m in re.finditer(r"(?is)<img\b[^>]*>", page or ""):
        tag = m.group(0)
        sm = re.search(r'\bsrc=["\']([^"\']+)', tag)
        if not sm or GENERIC_SKIP_RE.search(sm.group(1)): continue
        w = re.search(r'\bwidth=["\']?(\d+)', tag); h = re.search(r'\bheight=["\']?(\d+)', tag)
        area = int(w.group(1)) * int(h.group(1)) if w and h else 0
        imgs.append((-area, len(imgs), sm.group(1)))
    for _a, _i, u in sorted(imgs): add(u)
    return out

def resolve_generic(url):
    """Unknown image host: follow the link and take the picture it shows. A direct image answers as itself; otherwise
    og:image (or the largest <img>) from the page, choosing by real size (HEAD) among at most 6 candidates and
    refusing anything under 20 KB (thumbnails, ads). None when nothing usable is found. Never raises past the caller's guard."""
    ct, n = head_info(url)
    if ct.startswith("image/"): return url
    page = http(url, timeout=RESOLVE_HTTP_S)
    if IMX_REMOVED_RE.search(page or "") or re.search(r"(?i)(image|file|picture)[^<]{0,40}(not found|has been removed|was deleted|no longer exists)", page or ""):
        _dl_inc("generic_removed"); return None
    cands = generic_image_candidates(page, url)[:6]
    best, best_n = None, 0
    for u in cands:
        ct, n = head_info(u)
        if ct and not ct.startswith("image/"): continue
        if n > best_n: best, best_n = u, n
        if n >= 200 * 1024: break  # a real photo; no need to look further
    if best and best_n >= 20 * 1024: return best
    return None

def known_to_gallery_dl(url):
    """True when gallery-dl has an extractor for this URL (host pages it can read itself). None if it can't be asked."""
    try:
        from gallery_dl import extractor
        return extractor.find(url) is not None
    except Exception: return None

def needs_generic(url):
    """True for a link we cannot rewrite and gallery-dl would not accept (an image host we don't know)."""
    u = (url or "").strip()
    if not u or IMX_PAGE_RE.match(u) or is_html_view_page(u) or is_direct_image_url(u): return False
    return known_to_gallery_dl(u) is False

def _resolve_one(u):
    """One link -> direct URL, or '' (unreadable / removed / host silent). Never raises."""
    try:
        if IMX_PAGE_RE.match(u): return resolve_imx(u) or ""
        if needs_generic(u): return resolve_generic(u) or ""
        return u
    except Exception as e:
        log.warning("Find Gallery: could not resolve %s: %s", u, type(e).__name__)
        return ""

def resolve_links(urls, workers=RESOLVE_WORKERS, per_link_s=RESOLVE_LINK_S, budget_s=RESOLVE_BUDGET_S):
    """Turn host-page URLs into direct file URLs, several at a time. Direct / already-rewritten links are kept as they
    are (no request). imx.to pages go through resolve_imx, unknown hosts through resolve_generic. Keeps positions
    ('' = skipped: removed, unreadable, or the host did not answer within per_link_s / budget_s). A link that fails
    never stops the others. Progress is DL['last_msg'] ('Resolving image host links (n/N)') and DL['resolve'] = dict(
    network, done, ok, skipped, timeouts)."""
    urls = list(urls or []); out = [""] * len(urls)
    todo = []
    for i, u in enumerate(urls):
        if not u: continue
        if IMX_PAGE_RE.match(u) or needs_generic(u): todo.append(i)
        else: out[i] = u
    st = dict(network=len(todo), done=0, ok=0, skipped=0, timeouts=0)
    DL["resolve"] = st
    if not todo: return out
    def progress():
        DL["last_msg"] = f"Resolving image host links ({st['done']}/{st['network']})"
    progress()
    running, nxt, t0 = {}, 0, time.time()
    def finish(i, r, timed_out=False):
        running.pop(i, None); st["done"] += 1
        if r: out[i] = r; st["ok"] += 1
        else:
            st["skipped"] += 1
            if timed_out: st["timeouts"] += 1
        progress()
    while nxt < len(todo) or running:
        if cancelled(): break
        now = time.time()
        for i, (t, ts, box) in list(running.items()):
            if "r" in box: finish(i, box["r"])
            elif not t.is_alive(): finish(i, "")
            elif now - ts > per_link_s: finish(i, "", True)  # abandoned: its thread is a daemon and ends on its own timeout
        while nxt < len(todo) and len(running) < workers and now - t0 < budget_s:
            i = todo[nxt]; nxt += 1; box = {}
            t = threading.Thread(target=lambda i=i, box=box: box.update(r=_resolve_one(urls[i])), daemon=True); t.start()
            running[i] = (t, time.time(), box)
        if nxt < len(todo) and now - t0 >= budget_s and not running:
            while nxt < len(todo):  # out of time: skip the rest, and say so
                st["done"] += 1; st["skipped"] += 1; st["timeouts"] += 1; nxt += 1
            progress(); break
        CANCEL.wait(0.05)
    log.info("Find Gallery: resolved %d of %d host links (%d skipped, %d timed out)", st["ok"], st["network"], st["skipped"], st["timeouts"])
    return out


DL = {"running": False}
CANCEL = threading.Event()  # set by cancel(); every wait in a download wakes up on it

def cancel():
    DL["cancel"] = True; CANCEL.set()

def cancelled(): return bool(DL.get("cancel")) or CANCEL.is_set()

def kill_tree(p):
    """Stop gallery-dl and everything it started. On Windows the venv's python/pythonw.exe is a launcher that runs the
    real interpreter as a child, so terminating only the launcher leaves the download running: kill the whole tree."""
    if p is None or p.poll() is not None: return
    pid = getattr(p, "pid", None)
    if os.name == "nt" and pid:
        try: subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception: pass
    elif pid:
        try: subprocess.run(["pkill", "-KILL", "-P", str(pid)], capture_output=True, timeout=5)  # its children first
        except Exception: pass
    try: p.terminate()
    except Exception: pass
    try: p.wait(timeout=3)
    except Exception:
        try: p.kill()
        except Exception: pass

def _unless_cancelled(fn, default):
    """Run fn() (a forum page read, up to HTTP_TIMEOUT_S) in a helper thread; return default at once on cancel."""
    box = {}
    t = threading.Thread(target=lambda: box.update(r=fn()), daemon=True); t.start()
    while t.is_alive():
        if cancelled(): return default
        t.join(0.2)
    return box.get("r", default)

def drop_partials(d):
    """Remove half-written files (gallery-dl's '.part'/'.tmp') left by a stopped download. Returns how many."""
    n = 0
    try: names = os.listdir(d)
    except OSError: return 0
    for x in names:
        if x.endswith((".part", ".tmp")):
            try: os.remove(os.path.join(d, x)); n += 1
            except OSError: pass
    return n

def gallery_dl_cmd(url, dest):
    return [sys.executable, "-m", "gallery_dl", "--no-mtime", "-D", dest, url]

DNS_FAIL_N = 2  # this many 'Failed to resolve' lines for one host = that host is gone; stop and skip it
DNS_RE = re.compile(r"Failed to resolve '?([A-Za-z0-9.-]+)")

def dns_failed_hosts(path, n=DNS_FAIL_N):
    """Hosts gallery-dl could not resolve at least n times (text only)."""
    try:
        with open(path, "rb") as f: t = f.read().decode("utf-8", "replace")
    except (OSError, TypeError): return set()
    c = {}
    for h in DNS_RE.findall(t): c[h.lower()] = c.get(h.lower(), 0) + 1
    return {h for h, k in c.items() if k >= n}

def resolves(host, _cache={}):
    if host not in _cache:
        import socket
        try: socket.getaddrinfo(host, 443); _cache[host] = True
        except OSError: _cache[host] = False
    return _cache[host]

def list_urls(url, run=None, timeout=300):
    """`gallery-dl -g` (list only, nothing saved) -> the file/page URLs of a thread. Stops at once on cancel."""
    if run:
        r = run([sys.executable, "-m", "gallery_dl", "-g", url], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [x.strip() for x in (r.stdout or "").splitlines() if x.strip().startswith("http")]
    out = tempfile.TemporaryFile(); t0 = time.time()
    p = subprocess.Popen([sys.executable, "-m", "gallery_dl", "-g", url], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    while p.poll() is None:
        if cancelled() or time.time() - t0 > timeout: kill_tree(p); out.close(); return []
        CANCEL.wait(0.25)
    out.seek(0); txt = out.read().decode("utf-8", "replace"); out.close()
    return [x.strip() for x in txt.splitlines() if x.strip().startswith("http")]

def live_urls(urls, bad=(), ok=resolves):
    """Drop URLs whose host is in bad or does not resolve (e.g. dead promo images embedded next to the real set)."""
    out, dead = [], set()
    for u in urls:
        h = (urllib.parse.urlsplit(u).hostname or "").lower()
        if h in bad or not ok(h): dead.add(h)
        else: out.append(u)
    return out, dead

def dead_host_msg(hosts):
    return f"This gallery's images are hosted on a site that no longer exists ({', '.join(sorted(hosts))}). Try another result."

def input_file_cmd(path, dest):
    return [sys.executable, "-m", "gallery_dl", "--no-mtime", "-D", dest, "-i", path]

POST_RE = re.compile(r'<div id="post_message_(\d+)">(.*?)</blockquote>', re.S)
LINK_RE = re.compile(r'<a href="(https?://[^"]+)"[^>]*>\s*<img\s', re.I)  # kept for tests / fallback
PAIR_RE = re.compile(r'<a href="(https?://[^"]+)"[^>]*>\s*<img[^>]+src="([^"]+)"', re.I)

def parse_posts(page):
    """Thread page -> [(post id, [download URLs])] for posts with linked thumbnails, in order.
    Prefer a direct full-size URL when a verified thumb rewrite exists (imx, pixhost, imagetwist, vipr.im) or the href is already a file; else the host page.
    Bare <img src> promo banners and forum links are left out; repeated hrefs are kept once."""
    out = []
    for pid, body in POST_RE.findall(page or ""):
        seen, links = set(), []
        pairs = PAIR_RE.findall(body)
        if not pairs:  # older markup without a parseable src on the same <img>
            pairs = [(u, "") for u in LINK_RE.findall(body)]
        for href, src in pairs:
            href = html.unescape(href)
            if "vipergirls.to" in href or href in seen: continue
            seen.add(href)
            links.append(direct_from_thumb(href, src) or href)
        if links: out.append((pid, links))
    return out

def set_links(url):
    """(main links, alternate links) for a thread/post URL: the first image post (or the linked post) is the set;
    another post with the same number of images is the same set uploaded again (thread 7285707: 75 + 75; thread
    7872860: 103 imx.to then 103 vipr.im), used only to fill photos that fail in the main one, by position,
    whether that other post is earlier or later. Search hits often point at the later re-upload. ([], []) when
    the page can't be read."""
    m = re.match(r"(https://vipergirls\.to/threads/\d+)(?:\?p=(\d+))?", url or "")
    if not m: return [], []
    try: posts = parse_posts(http(m.group(1) + (f"?p={m.group(2)}" if m.group(2) else "")))
    except Exception: return [], []
    if not posts: return [], []
    i = next((k for k, (pid, _) in enumerate(posts) if pid == m.group(2)), 0)
    main = posts[i][1]
    # match by the set's main host (thread 7285707: post 1 = 75 vipr.im + 1 imgbox cover, post 2 = 75 vipr.im)
    host = lambda u: urllib.parse.urlsplit(u).hostname or ""
    hosts = [host(u) for u in main]; top = max(set(hosts), key=hosts.count)
    mains = [u for u in main if host(u) == top]
    def alt_urls(l):
        if not l: return []
        h0 = max(set(host(u) for u in l), key=lambda h: sum(host(u) == h for u in l))
        oth = [u for u in l if host(u) == h0]
        return oth if len(oth) >= len(mains) else []
    other = next((alt_urls(l) for j, (_pid, l) in enumerate(posts) if j != i and alt_urls(l)), None)
    if not other: return main, []
    it = iter(other)
    alt = [next(it) if host(u) == top else "" for u in main]  # same position in the set; "" = no counterpart
    return main, alt

def links_cmd(path, dest, err, slow=False, referer=None):
    cmd = [sys.executable, "-m", "gallery_dl", "--no-mtime", "-D", dest, "-e", err, "--user-agent", UA]
    if referer:
        cmd += ["-o", f"downloader.http.headers.Referer={referer}"]
    if slow:
        cmd += ["--sleep-request", RETRY_SLEEP_S, "-R", "2", "--http-timeout", "20"]
    return cmd + ["-i", path]

def read_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f: return [x.strip() for x in f if x.strip()]
    except OSError: return []

def count_files(d):
    try: return sum(1 for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)) and not n.endswith((".part", ".tmp")))
    except OSError: return 0

def _size(p):
    """File size, or None if it is gone/unreadable (gallery-dl renames 'x.jpg.part' -> 'x.jpg' while we look)."""
    try: return os.path.getsize(p) if os.path.isfile(p) else None
    except OSError: return None

DUP_N = 3  # this many byte-identical files in one set = a host placeholder, not photos

def cheap_placeholders(d):
    """How many obvious placeholders are in d, by name and size only (no full-file reads).
    Used in the live download loop so a busy drive or same-sized photos can't stall the file count."""
    n = 0
    try: names = os.listdir(d)
    except OSError: return 0
    for x in names:
        sz = _size(os.path.join(d, x))
        if sz is None: continue
        if sz < MIN_FILE_BYTES or sz in PLACEHOLDER_SIZES or x.endswith((".part", ".tmp")):
            n += 1
    return n

def placeholders(d):
    """Files in d that are placeholders, by name/size/content only (never opened as images):
    under 10 KB, a known 'removed' size, .part/.tmp leftovers, or DUP_N+ byte-identical copies."""
    out, by_size = [], {}
    try: names = os.listdir(d)
    except OSError: return []
    for x in names:
        p = os.path.join(d, x)
        sz = _size(p)
        if sz is None: continue
        if sz < MIN_FILE_BYTES or sz in PLACEHOLDER_SIZES or x.endswith((".part", ".tmp")): out.append(p)
        else: by_size.setdefault(sz, []).append(p)
    for group in by_size.values():
        if len(group) < DUP_N: continue
        by_hash = {}
        for p in group:
            try:
                with open(p, "rb") as f: by_hash.setdefault(hashlib.sha256(f.read()).hexdigest(), []).append(p)
            except OSError: pass
        for same in by_hash.values():
            if len(same) >= DUP_N: out += same
    return out

def cleanup(d):
    """Remove placeholders (see placeholders()). Returns files removed."""
    n = 0
    for p in placeholders(d):
        try: os.remove(p); n += 1
        except OSError: pass
    return n

DEAD_SET_N = 10  # this many 'not found' errors with nothing saved = the set is gone from the host
MISSING_MSG = "The image host deleted this gallery's images (it reports them missing or serves 'deleted' placeholders). Nothing was kept. Try another result."

def missing_count(path):
    """How many 'image not found' errors gallery-dl has logged (text only)."""
    try:
        with open(path, "rb") as f: t = f.read().decode("utf-8", "replace")
        return len(re.findall(r"NotFoundError|could not be found|404 Not Found", t))
    except (OSError, TypeError): return 0

CF_LINE_RE = re.compile(r"ChallengeError|Cloudflare challenge|cloudflare", re.I)

def cf_count(path):
    """How many Cloudflare / ChallengeError log lines gallery-dl has written (text only)."""
    try:
        with open(path, "rb") as f: t = f.read().decode("utf-8", "replace")
        return sum(1 for line in t.splitlines() if CF_LINE_RE.search(line))
    except (OSError, TypeError): return 0

def cf_hosts_in_log(path):
    """Hosts named on Cloudflare / ChallengeError log lines, in first-seen order."""
    try:
        with open(path, "rb") as f: t = f.read().decode("utf-8", "replace")
    except (OSError, TypeError):
        return []
    out, seen = [], set()
    for line in t.splitlines():
        if not CF_LINE_RE.search(line): continue
        m = re.search(r"https?://(?:www\.)?([^/\s?]+)", line)
        h = (m.group(1) if m else "").lower()
        if h and h not in seen:
            seen.add(h); out.append(h)
    return out

FAIL_RE = re.compile(r"\]\[error\] ")
RETRY_PASSES = 2       # extra passes over the same links when some images failed but others downloaded
RETRY_SLEEP_S = "1.0"  # gallery-dl --sleep-request on retry passes (vipr.im answers 'not found' when hit fast)

def failed_count(path):
    """How many images gallery-dl reported as failed ([error] lines: not found, HTTP error, timeout). Text only."""
    try:
        with open(path, "rb") as f: return len(FAIL_RE.findall(f.read().decode("utf-8", "replace")))
    except (OSError, TypeError): return 0

def expected_count(url):
    """Photo count from the thread title ('... 75x 1620x1080 ...'), or None. One guest page fetch; patched in tests."""
    m = re.match(r"(https://vipergirls\.to/threads/\d+)", url or "")
    if not m: return None
    try: t = re.search(r"<title>(.*?)</title>", http(m.group(1)), re.S | re.I)
    except Exception: return None
    n = re.search(r"(?<![\dx])(\d{1,4})\s*x(?!\d)", html.unescape(t.group(1))) if t else None
    return int(n.group(1)) if n else None

def failed_msg(n, log_path):
    why = "image removed from host" if missing_count(log_path) >= n else "image removed or host error"
    return f"{n} failed ({why})"

def log_tail(path, n=300):
    """Last non-empty line of gallery-dl's log (text only)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2); f.seek(max(0, f.tell() - 4096)); lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return lines[-1][:n] if lines else ""
    except OSError: return ""

def prepare():
    """Reset the cancel flag when a download is accepted (before its thread starts), so a Cancel clicked right after
    Download is never wiped out by the thread starting late."""
    CANCEL.clear(); DL.update(cancel=False, cancelled=False)

def run_download(url, dest, on_done=None, popen=None, timeout=DL_TIMEOUT_S, fresh=True):
    popen = popen or subprocess.Popen; log = None; log_path = ""; p = None
    os.makedirs(dest, exist_ok=True)
    if fresh: prepare()
    DL.update(running=True, url=url, dest=dest, files=count_files(dest), error=None, cancel=cancelled(), started_at=time.time(), removed=0, rc=None, dead=set(), passes=0, failed=0, expected=None, partial_removed=0, cancelled=False, resolve=None, skipped=0)
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # gallery-dl's messages go to a log file, never a pipe: an unread pipe fills up (~4 KB on Windows) and
        # gallery-dl then blocks forever writing a warning, so the download stalls at 0 files.
        log_path = os.path.join(tempfile.gettempdir(), "filmtagger_gallerydl.log")
        # A search hit often points at a reply post with no images (the photo set is in the thread's first post),
        # so if a post link yields nothing, retry with the whole thread.
        tm = re.match(r"(https://vipergirls\.to/threads/\d+)\?p=\d+", url)
        tries = [url] + ([tm.group(1)] if tm else [])
        # Link mode: download the set's host-page links ourselves (one gallery-dl run with a URL file), so only the
        # links that fail are retried and a set posted twice is downloaded once. Falls back to the whole URL.
        DL["last_msg"] = "Reading image links from the thread"; DL["imx_removed"] = 0
        main, alt = _unless_cancelled(lambda: set_links(url), ([], [])) if url.startswith(BASE) else ([], [])
        # Rewrite any remaining imx.to/i/ host pages (thumbs already became image.imx.to/u/i/ in parse_posts)
        main_in = list(main)  # the links as read from the thread (before resolving), for messages
        if main and not cancelled():
            need = sum(1 for u in main if u and (IMX_PAGE_RE.match(u) or needs_generic(u)))
            if need:
                DL["last_msg"] = f"Resolving image host links (0/{need})"
            main = _unless_cancelled(lambda: resolve_links(main), main) or main
            if alt and not cancelled():
                alt = _unless_cancelled(lambda: resolve_links(alt), alt) or alt
            rs = DL.get("resolve") or {}
            DL["skipped"] = rs.get("skipped", 0)
            fail = resolve_failure(main)
            if fail and rs.get("network") and rs.get("timeouts", 0) * 2 >= rs["network"]:  # the host went silent, not a format change
                fail = (f"{cf_host_name(urllib.parse.urlsplit(next((u for u in main_in if u), '')).hostname)} did not answer in time "
                        f"({rs['timeouts']} of {rs['network']} links timed out). Try again later.")
            if fail:
                DL["error"] = fail; main, alt = [], []; tries = []
            elif main and not any(main):
                # every link empty: deleted only when the host said so during resolve
                DL["error"] = MISSING_MSG if DL.get("imx_removed") else format_msg("imx.to")
                main, alt = [], []; tries = []
            elif main and not DL.get("error"):
                # turboimagehost.com/p/*.html is Cloudflare-protected; never send it to gallery-dl
                blocked = [u for u in main if is_cf_blocked_page(u)]
                if blocked and not any(u for u in main if u and not is_cf_blocked_page(u)):
                    DL["error"] = cf_msg(urllib.parse.urlsplit(blocked[0]).hostname or "turboimagehost")
                    main, alt = [], []; tries = []
                elif blocked:
                    main = ["" if is_cf_blocked_page(u) else u for u in main]
                    if alt:
                        alt = ["" if is_cf_blocked_page(u) else u for u in alt]
        tmpd = tempfile.gettempdir(); LK = {"main": main, "alt": alt, "todo": list(range(len(main))), "used_alt": False}
        if main:
            DL["expected"] = len(main); tries = ["&"] + tries
        def write_links(urls, name):
            lf = os.path.join(tmpd, name)
            with open(lf, "w", encoding="utf-8") as f: f.write("\n".join(urls) + "\n")
            return lf
        for k, u in enumerate(tries):
            if cancelled(): DL["error"] = "cancelled"; break
            if k and not u.startswith(("@", "%", "&")): DL.update(url=u, last_msg="That post has no images; trying the whole thread")
            log = open(log_path, "wb"); DL["log"] = log_path
            err = os.path.join(tmpd, "filmtagger_gallerydl_failed.txt")
            if u.startswith("&"):  # link mode: LK['todo'] = positions still to get; '&&' = from the alternate post
                src = LK["alt"] if u.startswith("&&") else LK["main"]
                urls = [src[i] for i in LK["todo"] if src[i]]
                if not urls: break
                try: os.remove(err)
                except OSError: pass
                cmd = links_cmd(write_links(urls, "filmtagger_gallerydl_urls.txt"), dest, err,
                                slow=LK.get("passes_done", 0) > 0, referer=common_referer(urls))
                LK["passes_done"] = LK.get("passes_done", 0) + 1
            else:
                uu = u.lstrip("%"); cmd = input_file_cmd(uu[1:], dest) if uu.startswith("@") else gallery_dl_cmd(uu, dest)
                if u.startswith("%"): cmd = cmd[:-1] + ["--sleep-request", RETRY_SLEEP_S] + cmd[-1:]
            p = popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, creationflags=flags)
            DL["pid"] = getattr(p, "pid", None); last_check = 0.0
            while p.poll() is None:
                if cancelled(): kill_tree(p); DL["error"] = "cancelled"; break
                if time.time() - last_check < 1: CANCEL.wait(0.2); continue  # wake on cancel; folder checks once a second
                last_check = time.time()
                try:  # watching the folder must never end the download: a file can vanish/rename between list and stat
                    DL["files"] = count_files(dest); DL["last_msg"] = log_tail(log_path)
                    ph = cheap_placeholders(dest) if DL["files"] >= DEAD_SET_N else 0
                except OSError as e:
                    log_w = globals()["log"]; log_w.warning("Find Gallery: folder check skipped: %s", type(e).__name__)
                    continue
                if DL["files"] == 0 and missing_count(log_path) >= DEAD_SET_N:  # dead set: stop early
                    kill_tree(p)
                    # another post may still have the photos (don't call this "deleted" until that upload is tried)
                    if not (str(u).startswith("&") and not str(u).startswith("&&") and LK.get("alt") and any(LK["alt"])):
                        DL["error"] = MISSING_MSG
                    break
                if DL["files"] == 0 and cf_count(log_path) >= DEAD_SET_N:  # Cloudflare: stop, do not keep retrying
                    kill_tree(p); DL["error"] = cf_msg((cf_hosts_in_log(log_path) or ["the image host"])[0]); break
                if DL["files"] >= DEAD_SET_N and ph >= DL["files"]:  # only placeholder images so far
                    kill_tree(p)
                    if not (str(u).startswith("&") and not str(u).startswith("&&") and LK.get("alt") and any(LK["alt"])):
                        DL["error"] = MISSING_MSG
                    break
                if DL["files"] == 0 and not str(u).startswith(("@", "&")) and dns_failed_hosts(log_path):  # dead host: stop, skip it
                    kill_tree(p); DL["dead"] = dns_failed_hosts(log_path); break
                if time.time() - DL["started_at"] > timeout: kill_tree(p); DL["error"] = "timed out"; break
            try: p.wait(timeout=20)
            except Exception:
                try: p.kill()
                except Exception: pass
            DL["rc"] = p.returncode
            log.close(); log = None
            if u.startswith("&") and not DL["error"] and not DL["cancel"]:
                src = LK["alt"] if u.startswith("&&") else LK["main"]
                before = len(LK["todo"])
                bad = set(read_lines(err)); LK["todo"] = [i for i in LK["todo"] if src[i] in bad or not src[i]]
                # This host served only deleted placeholders: those are not keepers. Try the thread's other
                # upload when there is one, and only then say the gallery was deleted.
                if count_files(dest) and len(placeholders(dest)) >= count_files(dest):
                    cleanup(dest)
                    LK["todo"] = list(range(len(LK["main"])))
                    if LK["alt"] and any(LK["alt"]) and not u.startswith("&&"):
                        DL["last_msg"] = "This host's images are gone; trying the thread's other upload"
                        tries.insert(k + 1, "&&"); continue
                    DL["error"] = MISSING_MSG; break
                stuck = LK.get("passes_done", 0) > 1 and len(LK["todo"]) == before  # a slow retry got nothing back
                if not LK["todo"]: break
                if count_files(dest) == 0 and not u.startswith("&&"):  # nothing at all from the links: old way
                    DL["expected"] = None; continue
                if u.count("&") == 1 and LK.get("passes_done", 0) < 1 + RETRY_PASSES and not stuck:
                    DL["passes"] = LK["passes_done"]
                    DL["last_msg"] = f"{len(LK['todo'])} images failed; retrying just those (pass {DL['passes']})"
                    tries.insert(k + 1, "&"); continue
                if LK["alt"] and not u.startswith("&&"):
                    DL["last_msg"] = f"{len(LK['todo'])} images failed; trying the same photos from the thread's other upload"
                    tries.insert(k + 1, "&&"); continue
                break
            # gallery-dl exits non-zero when any image failed; that is only an error when nothing was saved
            if p.returncode not in (0, None) and not DL["error"] and not count_files(dest) and not (DL.get("dead") and not u.startswith("@")):
                DL["error"] = log_tail(log_path) or f"gallery-dl exit code {p.returncode}"
            if DL.get("dead") and not DL["error"] and not str(u).startswith("@"):
                # Posts often embed promo images from a host that is gone (thread 2358460: images.passionhdfan.com,
                # NXDOMAIN) before the real set (imx.to). gallery-dl retries each dead image, so list the URLs, drop
                # the dead hosts, and download the rest from a URL file.
                DL["last_msg"] = "Skipping dead host " + ", ".join(sorted(DL["dead"]))
                try: keep, dead = live_urls(list_urls(u), DL["dead"])
                except Exception: keep, dead = [], set()
                DL["dead"] = set(DL["dead"]) | dead
                if not keep: DL["error"] = dead_host_msg(DL["dead"]); break
                lf = os.path.join(tempfile.gettempdir(), "filmtagger_gallerydl_urls.txt")
                with open(lf, "w", encoding="utf-8") as f: f.write("\n".join(keep) + "\n")
                tries.insert(k + 1, "@" + lf); continue
            # Some images failed but others downloaded: gallery-dl already went on past each error, but the host often
            # answers 'not found' only because it was hit fast (thread 7285707: 37 of 75 vipr.im pages). Go over the
            # same links again, slower; files already saved are skipped by gallery-dl.
            if cancelled(): DL["error"] = "cancelled"; break  # no more forum reads or downloads after Cancel
            if DL.get("expected") is None and count_files(dest) and failed_count(log_path): DL["expected"] = expected_count(url) or 0
            if not DL["error"] and not DL["cancel"] and count_files(dest) and failed_count(log_path) and \
                    not (DL.get("expected") and count_files(dest) >= DL["expected"]) and \
                    DL.get("passes", 0) < RETRY_PASSES:
                DL["passes"] = DL.get("passes", 0) + 1
                DL["last_msg"] = f"{failed_count(log_path)} images failed; retrying them (pass {DL['passes']})"
                tries.insert(k + 1, "%" + u.lstrip("%")); continue
            if DL["error"] or DL["cancel"] or count_files(dest) or missing_count(log_path): break
    except Exception as e:
        DL["error"] = f"{type(e).__name__}: {e}"
        # never leave gallery-dl running on its own (it would keep writing while cleanup() removes its .part files)
        try:
            if p and p.poll() is None: kill_tree(p)
        except Exception: pass
    finally:
        try: log and log.close()
        except Exception: pass
        if cancelled():  # stopped by the user: drop half-written files, keep finished ones, skip the slow wrap-up checks
            try:
                if p and p.poll() is None: kill_tree(p)
            except Exception: pass
            DL["partial_removed"] = drop_partials(dest); DL["error"] = "cancelled"; DL["cancelled"] = True
        DL["removed"] = cleanup(dest); DL["files"] = count_files(dest)
        if main and DL["files"] and not DL.get("error") and DL.get("expected"):  # link mode: exact unique count
            DL["failed"] = min(len(LK["todo"]), max(0, len(main) - DL["files"]))
            t = expected_count(url) if DL["failed"] else None  # title photo count, when given, caps it (a cover link is extra)
            if t: DL["failed"] = min(DL["failed"], max(0, t - DL["files"]))
            if DL["failed"]: DL["error"] = f"{DL['failed']} failed (image removed from host)"
        elif DL["files"] and not DL.get("error") and failed_count(log_path):  # partial set: say how many failed
            # threads often post the set twice (two hosts), so a failed link may be a photo already saved from the
            # other post: with a photo count in the title, failed = expected - kept
            n = failed_count(log_path); e = DL.get("expected") or 0
            DL["failed"] = max(0, e - DL["files"]) if e else n
            if DL["failed"]: DL["error"] = failed_msg(DL["failed"], log_path) if not e else f"{DL['failed']} failed (image removed from host)"
        if DL["files"] == 0 and DL.get("dead") and not DL.get("error"): DL["error"] = dead_host_msg(DL["dead"])
        if DL["files"] == 0 and DL.get("error") != "cancelled" and not (DL.get("dead") and DL.get("error") == dead_host_msg(DL["dead"])):
            err = DL.get("error") or ""
            # keep an explicit format-failure; use "deleted" only with positive evidence (placeholders removed, or
            # many NotFound after we already resolved to direct URLs / host said removed)
            if "page format" in err and "Cloudflare" not in err:
                pass
            elif "did not answer in time" in err:
                pass  # the resolve step's own message: the host went silent
            elif "blocking automated downloads (Cloudflare)" in err:
                pass  # already the user-facing Cloudflare message (e.g. turbo HTML pages never sent to gallery-dl)
            elif "Cloudflare" in err or cf_hosts_in_log(log_path) or cf_count(log_path):
                DL["error"] = cf_msg((cf_hosts_in_log(log_path) or ["the image host"])[0])
            elif err == MISSING_MSG or DL.get("imx_removed") or DL["removed"] or missing_count(log_path) >= DEAD_SET_N:
                DL["error"] = MISSING_MSG
            else:
                DL["error"] = "No images were downloaded" + (f" ({err})" if err else "") + ". Try another result."
        if DL["files"] and not DL.get("cancelled") and main:
            sk = DL.get("skipped") or 0
            DL["last_msg"] = f"Saved {DL['files']} of {len(main)} photos" + (f" ({sk} links skipped while resolving)" if sk else "")
        if DL["files"] == 0:
            try: os.rmdir(dest)
            except OSError: pass
        if on_done:  # record the gallery (films.gallery_path/count) BEFORE the job reports finished, so the page's
            try: on_done()  # status poll never reads the film while it still says "no gallery"
            except Exception: pass
        DL["running"] = False; DL["finished_at"] = time.time()
