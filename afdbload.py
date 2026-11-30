"""Look up Classic Porn details on Adult Film Database (adultfilmdatabase.com) after IAFD.

Free, no API key. Never downloads or returns poster/box-cover images.
If AFDB serves a 403 or a bot check, report it; do not try to bypass it.
Search is a POST to /lookup.cfm (a GET lands on the generic title browse page).
"""
import html as htmlmod, re, urllib.error, urllib.parse, urllib.request
from iafdload import as_page, pick_match, query_titles, title_key

SEARCH_URL = "https://www.adultfilmdatabase.com/lookup.cfm"
TITLE_URL = "https://www.adultfilmdatabase.com/video/{id}/{slug}/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
BROWSER_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "identity",
    "Upgrade-Insecure-Requests": "1",
    "Referer": "https://www.adultfilmdatabase.com/",
}
# Do not treat a "Captcha" field on the Submit Correction form as a block.
_CHALLENGE = ("just a moment", "cf-browser-verification", "attention required!",
              "cf-chl-bypass", "enable javascript and cookies to continue")
_EMPTY = re.compile(r"^(?:unknown|no data|n/?a|none|-|—|–)?$", re.I)
_VIDEO = re.compile(
    r'<a[^>]+href=["\']((?:https?://(?:www\.)?adultfilmdatabase\.com)?/video/(\d+)/([^"\'/]+)/?)["\'][^>]*>(.*?)</a>',
    re.I | re.S)


def fetch_page(url, timeout=20, headers=None, data=None):
    """GET a URL, or POST if data is set. HTTP errors become a result, not a raise."""
    hdrs = dict(headers or BROWSER_HEADERS)
    if data is not None:
        raw = urllib.parse.urlencode(data).encode()
        hdrs = dict(hdrs, **{"Content-Type": "application/x-www-form-urlencoded"})
        req = urllib.request.Request(url, data=raw, headers=hdrs, method="POST")
    else:
        req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            charset = r.headers.get_content_charset() if hasattr(r, "headers") else None
            return {"status": getattr(r, "status", None) or r.getcode() or 200,
                    "url": r.geturl(), "body": body.decode(charset or "utf-8", "replace")}
    except urllib.error.HTTPError as e:
        raw = e.read() if e.fp else b""
        return {"status": e.code, "url": url, "body": raw.decode("utf-8", "replace")}


def fetch_url(url, timeout=20, data=None):
    return fetch_page(url, timeout, data=data)


def is_blocked(page):
    """True for a Cloudflare/WAF interstitial or an HTTP 401/403/429 (do not bypass).
    A normal 200 search or title page is not blocked because the correction form has a captcha."""
    status = (page or {}).get("status")
    body = (page or {}).get("body") or ""
    low = body.lower()
    if status in (401, 403, 429):
        return True
    if 'itemprop="name"' in low or 'itemprop="actor"' in low or "title results" in low:
        return False
    if any(m in low for m in _CHALLENGE):
        return True
    if status == 503 and "just a moment" in low:
        return True
    return False


def _text(blob):
    if not blob:
        return ""
    s = re.sub(r"(?is)<br\s*/?>", "\n", blob)
    s = re.sub(r"(?is)<[^>]+>", " ", s)
    s = htmlmod.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _empty(s):
    return not s or bool(_EMPTY.match(s.strip()))


def parse_runtime(s):
    """'1:14:00', '1:14', '74 min', or '74' -> minutes."""
    s = _text(s)
    if not s:
        return None
    m = re.search(r"(\d+):(\d{2})(?::(\d{2}))?", s)
    if m:
        a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
        if c is not None:
            return a * 60 + b
        if a <= 9:
            return a * 60 + b
        return a
    m = re.search(r"(\d+)\s*(?:min(?:ute)?s?)?\b", s, re.I)
    if m:
        n = int(m.group(1))
        if 0 < n < 1000:
            return n
    return None


def parse_search(html):
    """Title cards from an AFDB lookup.cfm results page. Never looks at images."""
    out, seen = [], set()
    for m in _VIDEO.finditer(html or ""):
        href, vid, slug, inner = m.groups()
        name = _text(inner)
        if not name or vid in seen:
            continue
        window = html[m.end():m.end() + 1800]
        nxt = re.search(r"/video/(\d+)/", window, re.I)
        if nxt and nxt.group(1) != vid:
            window = window[:nxt.start()]
        text = _text(window)
        studio, year_n = None, None
        ym = re.search(r"([^|]{1,80})\|\s*(\d{4})\b", text)
        if ym:
            studio = ym.group(1).strip(" :-") or None
            year_n = int(ym.group(2))
        else:
            ym = re.search(r"\((\d{4})\)", text)
            if ym:
                year_n = int(ym.group(1))
        url = href if href.startswith("http") else "https://www.adultfilmdatabase.com" + href
        seen.add(vid)
        out.append({"id": vid, "slug": slug, "title": name, "year": year_n,
                    "studio": studio, "url": url})
    return out


def parse_title(html, afdb_id=None):
    """Director, runtime, studio, year, billed cast. Never posters."""
    data = dict(title=None, year=None, release_date=None, runtime=None, director=None,
                cast_=None, studio=None, user_akas=None, afdb_id=afdb_id)
    if not html:
        return data
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.I | re.S)
    if h1:
        heading = _text(h1.group(1))
        if heading:
            data["title"] = heading
    sm = re.search(
        r"Studio:\s*(?:<a[^>]*>(.*?)</a>)?\s*(?:\((\d{4})\))?",
        html, re.I | re.S)
    if sm:
        studio = _text(sm.group(1) or "")
        if studio:
            data["studio"] = studio
        if sm.group(2):
            data["year"] = int(sm.group(2))
            if not data.get("release_date"):
                data["release_date"] = sm.group(2)
    dm = re.search(r"Director:\s*(.*?)(?:<br\s*/?>)", html, re.I | re.S)
    if dm:
        director = _text(dm.group(1))
        if director and not _empty(director):
            data["director"] = director
    rm = re.search(r'itemprop="duration"[^>]*>(.*?)</span>', html, re.I | re.S)
    if not rm:
        rm = re.search(r"Runtime:\s*([^<]+)", html, re.I)
    if rm:
        data["runtime"] = parse_runtime(rm.group(1))
    section = html
    sm = re.search(
        r"(?is)Starring\s*</[^>]+>(.*?)(?:"
        r"Related Videos|Where to Watch:|Submit Correction|\bGenres\b|$)", html)
    if sm:
        section = sm.group(1)
    names = []
    for inner in re.findall(
            r'itemprop="actor"[^>]*>.*?itemprop="name"[^>]*>(.*?)</p>',
            section, re.I | re.S):
        n = _text(inner)
        if n and n not in names and not _empty(n):
            names.append(n)
    if not names:
        for _href, inner in re.findall(
                r'<a[^>]+href=["\']([^"\']*/actor/[^"\']*)["\'][^>]*>(.*?)</a>',
                section, re.I | re.S):
            n = _text(inner)
            if n and n not in names and not _empty(n):
                names.append(n)
    if names:
        data["cast_"] = ", ".join(names)
    data["afdb_id"] = afdb_id
    return data


def _get_page(get, url, data=None):
    try:
        if data is not None:
            try:
                val = get(url, data=data)
            except TypeError:
                val = get(url)
        else:
            val = get(url)
        return as_page(val, url), None
    except urllib.error.HTTPError as e:
        raw = b""
        try:
            raw = e.read() if e.fp else b""
        except Exception:
            pass
        return {"status": e.code, "url": url, "body": raw.decode("utf-8", "replace")}, None
    except Exception as e:
        return None, e


def _brief(cands):
    return [{"title": c["title"], "year": c.get("year"), "studio": c.get("studio"),
             "url": c.get("url"), "id": c.get("id")} for c in cands]


def _finish_title(get, pick, brief):
    turl = pick.get("url") or TITLE_URL.format(id=pick.get("id") or "", slug=pick.get("slug") or "")
    tpage, terr = _get_page(get, turl)
    if terr:
        return None, f"Could not reach Adult Film Database: {terr}", brief, "error"
    if is_blocked(tpage):
        code = tpage.get("status")
        why = f"HTTP {code}" if code in (401, 403, 429, 503) else "a bot check"
        return None, (f"Adult Film Database blocked the title page ({why}). "
                      "The details were not loaded. Try again later, or enter them by hand."), brief, "blocked"
    data = parse_title(tpage.get("body") or "", pick.get("id"))
    if not data.get("title"):
        data["title"] = pick.get("title")
    if not data.get("year"):
        data["year"] = pick.get("year")
    if not data.get("studio") and pick.get("studio"):
        data["studio"] = pick["studio"]
    if not data.get("title") and not data.get("cast_") and not data.get("studio"):
        return None, "Could not read the Adult Film Database title page (the page layout may have changed).", brief, "error"
    data["url"] = turl
    return data, None, brief, "ok"


def lookup(title, year=None, get=None, original_title=None, akas=None):
    """Search AFDB for title/year, then original title and AKAs if needed.

    status is 'ok', 'uncertain', 'blocked', 'none', or 'error'.
    data is only set on a confident match. Never includes poster images.
    """
    queries = query_titles(title, original_title, akas)
    if not queries:
        return None, "No title to look up on Adult Film Database", [], "none"
    get = get or fetch_url
    all_cands, seen = [], set()
    last_none_brief = []
    for q in queries[:4]:
        page, err = _get_page(get, SEARCH_URL, data={"searchType": "All", "find": q})
        if err:
            return None, f"Could not reach Adult Film Database: {err}", _brief(all_cands), "error"
        if is_blocked(page):
            code = page.get("status")
            why = f"HTTP {code}" if code in (401, 403, 429, 503) else "a bot check"
            return None, (f"Adult Film Database blocked the request ({why}). "
                          "The details were not loaded. Try again later, or enter them by hand."), _brief(all_cands), "blocked"
        cands = parse_search(page.get("body") or "")
        for c in cands:
            k = str(c.get("id") or "")
            if k and k not in seen:
                seen.add(k); all_cands.append(c)
        pick, status = pick_match(cands, title, year, aka_titles=queries)
        brief = _brief(cands)
        if status == "ok":
            return _finish_title(get, pick, brief)
        if status == "uncertain":
            desc = ", ".join(f"{c['title']} ({c['year'] or '?'})" for c in cands[:8]) or "no close title"
            year_bit = f" for {year}" if year not in (None, "") else ""
            return None, (f"Adult Film Database has more than one possible match{year_bit}, so nothing was taken from it. "
                          f"Candidates: {desc}."), brief, "uncertain"
        last_none_brief = brief
    label = queries[0] + (f" ({year})" if year else "")
    return None, f"Adult Film Database has no matching title for {label}.", last_none_brief or _brief(all_cands), "none"


def allowed_title_url(url):
    """True if url is an AFDB /video/ page we may fetch when the user picks a candidate."""
    try:
        u = urllib.parse.urlparse(url or "")
    except Exception:
        return False
    host = (u.netloc or "").lower()
    if host not in ("www.adultfilmdatabase.com", "adultfilmdatabase.com"):
        return False
    if u.scheme != "https":
        return False
    return bool(re.match(r"^/video/\d+/", u.path or "", re.I))


def fetch_picked(url, get=None):
    """Load one AFDB title page the user picked. Never posters. Does not re-run year matching."""
    if not allowed_title_url(url):
        return None, "That is not an Adult Film Database title page.", [], "error"
    get = get or fetch_url
    if url.lower().startswith("http://"):
        url = "https://" + url[7:]
    if url.lower().startswith("https://adultfilmdatabase.com"):
        url = "https://www.adultfilmdatabase.com" + url[len("https://adultfilmdatabase.com"):]
    mid = re.search(r"/video/(\d+)/", url, re.I)
    pick = {"id": mid.group(1) if mid else None, "url": url, "title": None, "year": None, "studio": None, "slug": ""}
    return _finish_title(get, pick, _brief([{"title": "picked", "year": None, "studio": None, "url": url, "id": pick["id"]}]))
