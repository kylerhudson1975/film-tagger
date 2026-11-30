"""Look up Classic Porn details on IAFD (iafd.com) after TMDB and IMDb.

Free, no API key. Never downloads or returns poster/box-cover images.
If IAFD serves a Cloudflare/403 bot check, report it; do not try to bypass it.
"""
import html as htmlmod, re, urllib.error, urllib.parse, urllib.request

SEARCH_URL = "https://www.iafd.com/results.asp?searchtype=comprehensive&searchstring={q}"
TITLE_URL = "https://www.iafd.com/title.rme/id={id}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
BROWSER_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "identity",
    "Upgrade-Insecure-Requests": "1",
    "Referer": "https://www.iafd.com/",
}
# Do not use "challenge-platform" or "cloudflare" alone: successful IAFD pages
# still load /cdn-cgi/challenge-platform/scripts/jsd/main.js and email-decode.
_CHALLENGE = ("just a moment", "cf-browser-verification", "attention required!",
              "cf-chl-bypass", "enable javascript and cookies to continue")
_EMPTY = re.compile(r"^(?:no data|n/?a|none|unknown|-|—|–)?$", re.I)
_BIO = re.compile(
    r'<p class="bioheading">\s*([^<]+?)\s*</p>\s*<p class="biodata">(.*?)</p>',
    re.I | re.S)
_TITLE_ID = re.compile(r"title\.rme/id=([0-9a-fA-F-]+)", re.I)
_H1_YEAR = re.compile(
    r"^(?P<title>.+?)\s*\(\s*(?P<year>\d{4})\s*\)\s*$")
_IMDB_URL = re.compile(r"imdb\.com/title/(tt\d{5,})", re.I)
_IMDB_TT = re.compile(r"\b(tt\d{5,})\b", re.I)
_PERSON = re.compile(
    r'<a[^>]+href=["\']([^"\']*person\.rme[^"\']*)["\'][^>]*>(.*?)</a>',
    re.I | re.S)
_ROW = re.compile(
    r'<a[^>]+href=["\']([^"\']*title\.rme/id=([0-9a-fA-F-]+)[^"\']*)["\'][^>]*>'
    r'(.*?)</a>\s*</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>',
    re.I | re.S)


def fetch_page(url, timeout=20, headers=None):
    """GET a URL and return {status, url, body}. HTTP errors become a result, not a raise."""
    req = urllib.request.Request(url, headers=headers or BROWSER_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            charset = r.headers.get_content_charset() if hasattr(r, "headers") else None
            return {"status": getattr(r, "status", None) or r.getcode() or 200,
                    "url": r.geturl(), "body": raw.decode(charset or "utf-8", "replace")}
    except urllib.error.HTTPError as e:
        raw = e.read() if e.fp else b""
        return {"status": e.code, "url": url, "body": raw.decode("utf-8", "replace")}


def fetch_url(url, timeout=20):
    """GET a URL and return the body, or a {status,url,body} dict for tests."""
    return fetch_page(url, timeout)


def as_page(val, url=""):
    if isinstance(val, dict) and "body" in val:
        return {"status": val.get("status") or 200, "url": val.get("url") or url, "body": val.get("body") or ""}
    return {"status": 200, "url": url, "body": val or ""}


def is_blocked(page):
    """True for a Cloudflare/WAF interstitial or an HTTP 401/403/429 (do not bypass).
    A normal 200 results/title page is not blocked just because Cloudflare scripts are present."""
    status = (page or {}).get("status")
    body = (page or {}).get("body") or ""
    low = body.lower()
    if status in (401, 403, 429):
        return True
    if 'id="titleresult"' in low or 'class="bioheading"' in low:
        return False
    if any(m in low for m in _CHALLENGE):
        return True
    if status == 503 and "just a moment" in low:
        return True
    return False


def _text(blob):
    if not blob: return ""
    s = re.sub(r"(?is)<br\s*/?>", "\n", blob)
    s = re.sub(r"(?is)<[^>]+>", " ", s)
    s = htmlmod.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _empty(s):
    return not s or bool(_EMPTY.match(s.strip()))


def title_key(s):
    """Fold case/accents, drop punctuation (including apostrophes) for title comparison."""
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("'", "").replace("\u2019", "").replace("\u2018", "")
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def _title_parts(s):
    """Split a title/AKA blob on slashes, semicolons and newlines; also drop a trailing '(...)' ."""
    if s is None:
        return []
    if isinstance(s, (list, tuple)):
        raw = []
        for x in s:
            raw.extend(_title_parts(x))
        return raw
    parts = []
    for chunk in re.split(r"[\n;/]+", str(s)):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts.append(chunk)
        bare = re.sub(r"\s*\([^)]*\)\s*$", "", chunk).strip()
        if bare and bare != chunk:
            parts.append(bare)
    return parts


def query_titles(title, original_title=None, akas=None):
    """Unique search strings: stored title, original title, then user/AKA titles."""
    out, seen = [], set()
    for part in _title_parts(title) + _title_parts(original_title) + _title_parts(akas):
        k = title_key(part)
        if k and k not in seen:
            seen.add(k)
            out.append(part)
    return out


def parse_search(html):
    """Movie-title rows from an IAFD search results page (table#titleresult)."""
    out = []
    seen = set()
    for m in _ROW.finditer(html or ""):
        href, tid, name, year, dist, aka = m.groups()
        name, year_s, dist, aka = _text(name), _text(year), _text(dist), _text(aka)
        try: year_n = int(year_s) if re.fullmatch(r"\d{4}", year_s or "") else None
        except ValueError: year_n = None
        url = href if href.startswith("http") else "https://www.iafd.com" + (href if href.startswith("/") else "/" + href)
        key = (tid.lower(), year_n, title_key(name))
        if key in seen: continue
        seen.add(key)
        out.append({"id": tid, "title": name, "year": year_n, "distributor": dist or None,
                    "aka": aka or None, "url": url})
    return out


def parse_title(html, iafd_id=None):
    """Director, runtime, studio/distributor, release date, billed cast, AKAs. Never posters."""
    data = dict(title=None, year=None, release_date=None, runtime=None, director=None,
                cast_=None, studio=None, user_akas=None, imdb_id=None, iafd_id=iafd_id)
    if not html: return data
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.I | re.S)
    if h1:
        heading = _text(h1.group(1))
        m = _H1_YEAR.match(heading)
        if m:
            data["title"] = m.group("title").strip()
            data["year"] = int(m.group("year"))
        elif heading:
            data["title"] = heading
    bios = {}
    for m in _BIO.finditer(html):
        bios[_text(m.group(1)).casefold()] = m.group(2)
    def bio(*names):
        for n in names:
            raw = bios.get(n.casefold())
            if raw is None: continue
            # Prefer people/studio links, else text
            links = [_text(x) for x in re.findall(r"<a[^>]+>(.*?)</a>", raw, re.I | re.S)]
            links = [x for x in links if x and not _empty(x)]
            if links:
                return ", ".join(dict.fromkeys(links))
            t = _text(raw)
            return None if _empty(t) else t
        return None
    mins = bio("Minutes", "Runtime", "Length")
    if mins:
        mm = re.search(r"(\d+)", mins)
        if mm:
            n = int(mm.group(1))
            if 0 < n < 1000: data["runtime"] = n
    data["director"] = bio("Director", "Directors")
    studio = bio("Studio") or bio("Distributor")
    data["studio"] = studio
    rd = bio("Release Date", "Released")
    if rd:
        y, iso = _parse_date(rd)
        if iso: data["release_date"] = iso
        if y and not data["year"]: data["year"] = y
    akas = bio("AKA", "Also Known As", "Alternate Title", "Alternate Titles")
    if akas: data["user_akas"] = akas
    imdb_bio = bio("IMDb", "IMDB", "IMDb Code", "IMDb ID", "IMDb Number", "IMDb Title")
    imdb_src = imdb_bio or ""
    m = _IMDB_URL.search(html or "") or _IMDB_URL.search(imdb_src) or _IMDB_TT.search(imdb_src)
    if m:
        data["imdb_id"] = m.group(1).lower()
    # Performers section only (avoid nav / ads)
    perf = re.search(r"(?is)<h[1-6][^>]*>\s*Performers\s*</h[1-6]>(.*?)(?:Usage Notice|<footer|id=\"footer|$)", html)
    section = perf.group(1) if perf else ""
    names = []
    for _href, inner in _PERSON.findall(section):
        n = _text(inner)
        if n and n not in names and not _empty(n):
            names.append(n)
    if names:
        data["cast_"] = ", ".join(names)
    data["iafd_id"] = iafd_id
    return data


def _parse_date(s):
    """'Jan 15, 1987' / '1987-01-15' / '1987' -> (year, stored date)."""
    s = (s or "").strip()
    if _empty(s): return None, None
    if re.fullmatch(r"\d{4}", s): return int(s), s
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): return int(s[:4]), s
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        months = {n.lower(): i for i, n in enumerate(
            "January February March April May June July August September October November December".split(), 1)}
        months.update({n[:3].lower(): i for n, i in list(months.items())})
        mo = months.get(m.group(1).lower())
        if mo:
            y, d = int(m.group(3)), int(m.group(2))
            return y, f"{y:04d}-{mo:02d}-{d:02d}"
    m = re.search(r"(\d{4})", s)
    if m: return int(m.group(1)), m.group(1)
    return None, None


def pick_match(candidates, title, year, aka_titles=None):
    """Return (candidate, 'ok') or (None, 'uncertain'|'none'). Exact year when a year is known.
    aka_titles are other acceptable names (original title, user AKAs). Candidate AKAs are split
    on slashes and trailing '(...)' so 'Une femme honnête (French original, …)' can match."""
    if not candidates:
        return None, "none"
    wants = {title_key(x) for x in query_titles(title, akas=aka_titles)}
    wants.discard("")
    if not wants:
        return None, "uncertain"

    def cand_keys(c):
        keys = {title_key(c.get("title") or "")}
        for part in _title_parts(c.get("aka")):
            keys.add(title_key(part))
        keys.discard("")
        return keys

    hits = [c for c in candidates if cand_keys(c) & wants]
    if year not in (None, ""):
        try: year = int(year)
        except (TypeError, ValueError):
            year = None
    if year:
        year_hits = [c for c in hits if c.get("year") == year]
        if len(year_hits) == 1:
            return year_hits[0], "ok"
        if hits:
            return None, "uncertain"
        return None, "none"
    if len(hits) == 1:
        return hits[0], "ok"
    if len(hits) > 1:
        return None, "uncertain"
    return None, "none"


def _get_page(get, url):
    try:
        return as_page(get(url), url), None
    except urllib.error.HTTPError as e:
        raw = b""
        try: raw = e.read() if e.fp else b""
        except Exception: pass
        return {"status": e.code, "url": url, "body": raw.decode("utf-8", "replace")}, None
    except Exception as e:
        return None, e


def _brief(cands):
    return [{"title": c["title"], "year": c.get("year"), "distributor": c.get("distributor"),
             "aka": c.get("aka"), "url": c.get("url"), "id": c.get("id")} for c in cands]


def _finish_title(get, pick, brief):
    tid = pick["id"]
    turl = pick.get("url") or TITLE_URL.format(id=tid)
    tpage, terr = _get_page(get, turl)
    if terr:
        return None, f"Could not reach IAFD: {terr}", brief, "error"
    if is_blocked(tpage):
        code = tpage.get("status")
        why = f"HTTP {code}" if code in (401, 403, 429, 503) else "a bot check"
        return None, (f"IAFD blocked the title page ({why}). "
                      "The details were not loaded. Try again later, or enter them by hand."), brief, "blocked"
    data = parse_title(tpage.get("body") or "", tid)
    if not data.get("title"):
        data["title"] = pick.get("title")
    if not data.get("year"):
        data["year"] = pick.get("year")
    if not data.get("studio") and pick.get("distributor"):
        data["studio"] = pick["distributor"]
    if not data.get("user_akas") and pick.get("aka"):
        data["user_akas"] = pick["aka"]
    if not data.get("title") and not data.get("cast_") and not data.get("studio"):
        return None, "Could not read the IAFD title page (the page layout may have changed).", brief, "error"
    data["url"] = turl
    return data, None, brief, "ok"


def lookup(title, year=None, get=None, original_title=None, akas=None):
    """Search IAFD for title/year, then original title and AKAs if needed.

    status is 'ok', 'uncertain', 'blocked', 'none', or 'error'.
    data is only set on a confident match. Never includes poster images.
    """
    queries = query_titles(title, original_title, akas)
    if not queries:
        return None, "No title to look up on IAFD", [], "none"
    get = get or fetch_url
    all_cands, seen = [], set()
    last_none_brief = []
    for q in queries[:4]:
        url = SEARCH_URL.format(q=urllib.parse.quote(q))
        page, err = _get_page(get, url)
        if err:
            return None, f"Could not reach IAFD: {err}", _brief(all_cands), "error"
        if is_blocked(page):
            code = page.get("status")
            why = f"HTTP {code}" if code in (401, 403, 429, 503) else "a bot check"
            return None, (f"IAFD blocked the request ({why}). "
                          "The details were not loaded. Try again later, or enter them by hand."), _brief(all_cands), "blocked"
        cands = parse_search(page.get("body") or "")
        for c in cands:
            k = (c.get("id") or "").lower()
            if k and k not in seen:
                seen.add(k); all_cands.append(c)
        pick, status = pick_match(cands, title, year, aka_titles=queries)
        brief = _brief(cands)
        if status == "ok":
            return _finish_title(get, pick, brief)
        if status == "uncertain":
            desc = ", ".join(f"{c['title']} ({c['year'] or '?'})" for c in cands[:8]) or "no close title"
            year_bit = f" for {year}" if year not in (None, "") else ""
            return None, (f"IAFD has more than one possible match{year_bit}, so nothing was taken from it. "
                          f"Candidates: {desc}."), brief, "uncertain"
        last_none_brief = brief
    label = queries[0] + (f" ({year})" if year else "")
    return None, f"IAFD has no matching title for {label}.", last_none_brief or _brief(all_cands), "none"


def allowed_title_url(url):
    """True if url is an IAFD title.rme page we may fetch when the user picks a candidate."""
    try:
        u = urllib.parse.urlparse(url or "")
    except Exception:
        return False
    host = (u.netloc or "").lower()
    if host not in ("www.iafd.com", "iafd.com"):
        return False
    if u.scheme != "https":
        return False
    path = (u.path or "").lower()
    if "/title.rme" not in path:
        return False
    qs = urllib.parse.parse_qs(u.query or "")
    # path form /title.rme/id=uuid or query id=
    if "id=" in (u.path or "").lower() or qs.get("id"):
        return True
    return "id=" in (url or "").lower()


def fetch_picked(url, get=None):
    """Load one IAFD title page the user picked. Never posters. Does not re-run year matching."""
    if not allowed_title_url(url):
        return None, "That is not an IAFD title page.", [], "error"
    get = get or fetch_url
    # Normalize to https://www.iafd.com/...
    if url.lower().startswith("http://"):
        url = "https://" + url[7:]
    if url.lower().startswith("https://iafd.com"):
        url = "https://www.iafd.com" + url[16:]
    mid = re.search(r"id=([0-9a-fA-F-]+)", url)
    tid = mid.group(1) if mid else None
    pick = {"id": tid, "url": url, "title": None, "year": None, "distributor": None, "aka": None}
    return _finish_title(get, pick, _brief([{"title": "picked", "year": None, "distributor": None, "aka": None, "url": url, "id": tid}]))
