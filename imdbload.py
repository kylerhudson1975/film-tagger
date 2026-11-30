"""Load film details from an IMDb id: try TMDB /find first, else parse IMDb's public title page.

No IMDb API key. fetch_url() is replaced in tests. Never downloads poster images."""
import html as htmlmod, io, json, re, urllib.error, urllib.request

import imdbyears as imdbmod

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
TITLE_URL = "https://www.imdb.com/title/{id}/"
MOBILE_URL = "https://m.imdb.com/title/{id}/"
CREDITS_URL = "https://www.imdb.com/title/{id}/fullcredits/"
SUGGEST_URL = "https://v2.sg.media-imdb.com/suggestion/t/{id}.json"
BROWSER_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "identity",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}
JSON_HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.imdb.com",
    "Referer": "https://www.imdb.com/",
}
_CHALLENGE = ("challenge-container", "awsWafCookieDomainList", "AwsWafIntegration",
              "token.awswaf.com", "gokuProps")

_ISO_DUR = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", re.I)
_NEXT = re.compile(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.I | re.S)
_LD = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.I | re.S)


def fetch_page(url, timeout=20, headers=None):
    """GET a URL and return {status, url, body}. HTTP errors become a result, not a raise.
    Network failures (timeout, DNS) still raise."""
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
    """GET a URL and return the decoded body. Raises URLError/HTTPError/OSError.
    HTTP 202 (IMDb's WAF interstitial) is returned as a body, not raised."""
    p = fetch_page(url, timeout)
    if p["status"] and p["status"] >= 400 and p["status"] != 202:
        raise urllib.error.HTTPError(url, p["status"], "Error", None,
                                    io.BytesIO((p["body"] or "").encode("utf-8", "replace")))
    return p["body"]


def as_page(val, url=""):
    """Normalize a get() result: a body string, or {status,url,body}."""
    if isinstance(val, dict) and "body" in val:
        return {"status": val.get("status") or 200, "url": val.get("url") or url, "body": val.get("body") or ""}
    return {"status": 200, "url": url, "body": val or ""}


def is_challenge(html, status=None):
    """True when the body (or a 202) is IMDb/AWS WAF's JS bot check, not a title page."""
    if status == 202:
        return True
    text = html or ""
    if any(m in text for m in _CHALLENGE):
        return True
    low = text.lower()
    return "javascript is disabled" in low and "not a robot" in low


def page_kind(page):
    status = page.get("status")
    body = page.get("body") or ""
    if status == 404:
        return "not_found"
    if is_challenge(body, status):
        return "challenged"
    if status and status >= 400:
        return "http_error"
    if not body.strip():
        return "empty"
    return "ok"


def _meta_content(html, *names):
    q = "[" + chr(34) + chr(39) + "]"
    notq = "[^" + chr(34) + chr(39) + "]+"
    for name in names:
        n = re.escape(name)
        pats = [
            r"<meta[^>]+(?:property|name)=" + q + n + q + r"[^>]*content=" + q + "(" + notq + ")",
            r"<meta[^>]+content=" + q + "(" + notq + ")" + q + r"[^>]*(?:property|name)=" + q + n + q,
        ]
        for pat in pats:
            m = re.search(pat, html or "", re.I)
            if m:
                return htmlmod.unescape(m.group(1)).strip()
    return None


_TITLE_YEAR = re.compile(
    r"^(?P<title>.+?)\s*\(\s*(?:(?:Video|TV Movie|TV Series|TV Mini-?Series|TV Mini Series|"
    r"TV Special|TV Episode|Short|Video Game|Music Video|Podcast Episode)\s+)?"
    r"(?P<year>\d{4})(?:[–\-]\d{2,4})?\s*\)(?:\s*[-–|:]\s*IMDb)?\s*$",
    re.I)


def _split_title_year(s):
    """'Rockin' Erotica (Video 1987) - IMDb' -> (title, year)."""
    if not s: return None, None
    s = htmlmod.unescape(s).strip()
    s = re.sub(r"\s+", " ", s)
    m = _TITLE_YEAR.match(s)
    if m:
        title = m.group("title").strip(" -–|")
        return (title or None), int(m.group("year"))
    if s.lower().endswith(" - imdb"):
        s = s[: s.lower().rfind(" - imdb")].strip()
        m = _TITLE_YEAR.match(s)
        if m:
            return (m.group("title").strip() or None), int(m.group("year"))
        return (s or None), None
    return (s or None), None


def parse_og_and_title(html):
    """og: meta tags and the <title> tag: title, year, poster URL (never fetched)."""
    out = {}
    og_title = _meta_content(html, "og:title", "twitter:title")
    mtitle = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    title_tag = htmlmod.unescape(re.sub(r"\s+", " ", mtitle.group(1))).strip() if mtitle else None
    for raw in (og_title, title_tag):
        title, year = _split_title_year(raw) if raw else (None, None)
        if title and title.lower() != "imdb" and not out.get("title"):
            out["title"] = title
        if year and not out.get("year"):
            out["year"] = year
            out["release_date"] = str(year)
        if out.get("title") and out.get("year"):
            break
    img = _image_url(_meta_content(html, "og:image", "twitter:image", "og:image:url"))
    if img:
        out["poster"] = img
    return out


def parse_duration(val):
    """ISO 8601 duration, seconds, or '1h 34m' / '94 min' -> minutes, or None."""
    if val in (None, ""): return None
    if isinstance(val, (int, float)):
        n = int(val)
        return max(1, n // 60) if n > 180 else (n if n > 0 else None)  # seconds if large
    s = str(val).strip()
    m = _ISO_DUR.match(s)
    if m:
        h, mi, sec = (int(x) if x else 0 for x in m.groups())
        tot = h * 60 + mi + (1 if sec >= 30 else 0)
        return tot or None
    if s.isdigit():
        n = int(s)
        return n if 0 < n < 1000 else (max(1, n // 60) if n >= 1000 else None)
    hm = re.search(r"(?:(\d+)\s*h(?:ours?)?)?\s*(?:(\d+)\s*m(?:in(?:utes?)?)?)?", s, re.I)
    if hm and (hm.group(1) or hm.group(2)):
        return (int(hm.group(1) or 0) * 60) + int(hm.group(2) or 0)
    return None


def _as_list(v):
    if v is None: return []
    return v if isinstance(v, list) else [v]


def _name(v):
    if isinstance(v, str): return v.strip()
    if isinstance(v, dict):
        for key in ("name", "text"):
            x = v.get(key)
            if isinstance(x, str) and x.strip(): return x.strip()
        if isinstance(v.get("nameText"), dict):
            t = v["nameText"].get("text")
            if t: return str(t).strip()
        if isinstance(v.get("name"), dict):
            return _name(v["name"])
    return ""


def _names(v):
    out, seen = [], set()
    for x in _as_list(v):
        n = _name(x)
        if n and n not in seen:
            seen.add(n); out.append(n)
    return out


def _walk(obj, *keys):
    """Return obj[k1][k2]... or None, tolerating missing dict keys."""
    cur = obj
    for k in keys:
        if not isinstance(cur, dict) or k not in cur: return None
        cur = cur[k]
    return cur


def parse_iso_ld(html):
    """Best Movie/TVSeries JSON-LD block on the page -> dict or {}."""
    best = {}
    for raw in _LD.findall(html or ""):
        try: data = json.loads(raw)
        except Exception: continue
        for item in _as_list(data):
            if not isinstance(item, dict): continue
            typ = str(item.get("@type") or "")
            if typ not in ("Movie", "TVSeries", "TVMovie", "VideoObject", "TVEpisode"): continue
            if typ == "Movie" or not best:
                best = item
                if typ == "Movie": return item
    return best


def _next_data(html):
    m = _NEXT.search(html or "")
    if not m: return None
    try: return json.loads(m.group(1))
    except Exception: return None


def _next_title_block(data):
    """IMDb's __NEXT_DATA__ title payload, if present."""
    p = _walk(data, "props", "pageProps") or {}
    for k in ("aboveTheFoldData", "mainColumnData", "title", "pageData"):
        v = p.get(k)
        if isinstance(v, dict) and (v.get("id") or v.get("titleText") or v.get("name")):
            return v
    return p if p else None


def _year_from(val):
    if val in (None, ""): return None, None
    if isinstance(val, int):
        return val, str(val) if val else None
    s = str(val).strip()
    if re.fullmatch(r"\d{4}", s): return int(s), s
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): return int(s[:4]), s
    if re.fullmatch(r"\d{4}-\d{2}", s): return int(s[:4]), s
    return None, None


def _image_url(v):
    if not v: return None
    if isinstance(v, str):
        s = v.strip()
        return s if s.startswith("http") else None
    if isinstance(v, dict):
        return _image_url(v.get("url") or v.get("image") or v.get("src"))
    if isinstance(v, list) and v:
        return _image_url(v[0])
    return None


def _release_from_next(block):
    rd = block.get("releaseDate") if isinstance(block, dict) else None
    if isinstance(rd, dict):
        y, mo, d = rd.get("year"), rd.get("month"), rd.get("day")
        if y and mo and d:
            try: return int(y), f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
            except (TypeError, ValueError): pass
        if y:
            try: return int(y), str(int(y))
            except (TypeError, ValueError): pass
    ry = block.get("releaseYear") if isinstance(block, dict) else None
    if isinstance(ry, dict) and ry.get("year"):
        try: return int(ry["year"]), str(int(ry["year"]))
        except (TypeError, ValueError): pass
    if isinstance(ry, int):
        return ry, str(ry)
    return None, None


def _runtime_from_next(block):
    rt = block.get("runtime") if isinstance(block, dict) else None
    if isinstance(rt, dict):
        if rt.get("seconds"):
            try: return max(1, int(rt["seconds"]) // 60)
            except (TypeError, ValueError): pass
        if rt.get("displayableProperty"):
            t = _walk(rt, "displayableProperty", "value", "plainText") or ""
            return parse_duration(t)
    return parse_duration(rt)


def _credits_from_next(block, kind):
    """kind is 'director' or 'cast'. Prefer principalCredits, else edges lists."""
    out_names, roles = [], {}
    pcs = block.get("principalCredits") if isinstance(block, dict) else None
    if isinstance(pcs, list):
        want = ("director",) if kind == "director" else ("cast", "stars")
        for pc in pcs:
            cat = ((_walk(pc, "category", "id") or _walk(pc, "category", "text") or "") or "").lower()
            if kind == "director" and "director" not in cat: continue
            if kind == "cast" and not any(w in cat for w in want): continue
            for edge in _as_list(pc.get("credits") or pc.get("edges")):
                node = edge.get("node") if isinstance(edge, dict) and "node" in edge else edge
                if not isinstance(node, dict): continue
                name = _name(node.get("name") or _walk(node, "name", "nameText") or node)
                if not name: continue
                out_names.append(name)
                if kind == "cast":
                    chs = []
                    for r in _as_list(node.get("characters") or node.get("creditedCharacters")):
                        ch = _name(r) or (r.get("name") if isinstance(r, dict) else "") or ""
                        if ch: chs.append(ch)
                    if chs: roles[name] = " / ".join(dict.fromkeys(chs))
    return out_names, roles


def parse_imdb_html(title_html, credits_html=None, imdb_id=None):
    """Pull title, year, date, runtime, directors, cast (+ characters), poster URL from IMDb HTML."""
    out = dict(imdb_id=imdb_id, title=None, original_title=None, year=None, release_date=None,
               runtime=None, director=None, cast_=None, cast_roles={}, poster=None)
    ld = parse_iso_ld(title_html or "")
    if ld:
        out["title"] = (ld.get("name") or "").strip() or None
        alt = ld.get("alternateName") or ld.get("alternativeHeadline")
        if isinstance(alt, list): alt = alt[0] if alt else None
        if isinstance(alt, str) and alt.strip() and alt.strip() != out["title"]:
            out["original_title"] = alt.strip()
        y, rd = _year_from(ld.get("datePublished") or ld.get("dateCreated"))
        if y: out["year"] = y
        if rd: out["release_date"] = rd
        out["runtime"] = parse_duration(ld.get("duration"))
        dirs = _names(ld.get("director"))
        if dirs: out["director"] = ", ".join(dirs)
        actors = _names(ld.get("actor") or ld.get("actors"))
        if actors: out["cast_"] = ", ".join(actors[:20])
        img = _image_url(ld.get("image"))
        if img: out["poster"] = img

    nxt = _next_title_block(_next_data(title_html or "") or {})
    if nxt:
        t = _walk(nxt, "titleText", "text") or _walk(nxt, "name", "nameText", "text")
        if t and not out["title"]: out["title"] = t.strip()
        ot = _walk(nxt, "originalTitleText", "text")
        if ot and ot.strip() and ot.strip() != (out["title"] or ""):
            out["original_title"] = out["original_title"] or ot.strip()
        y, rd = _release_from_next(nxt)
        if y and not out["year"]: out["year"] = y
        if rd and (not out["release_date"] or len(rd) > len(out["release_date"] or "")):
            out["release_date"] = rd
        rt = _runtime_from_next(nxt)
        if rt and not out["runtime"]: out["runtime"] = rt
        img = _image_url(nxt.get("primaryImage") or nxt.get("image"))
        if img and not out["poster"]: out["poster"] = img
        dirs, _ = _credits_from_next(nxt, "director")
        if dirs and not out["director"]: out["director"] = ", ".join(dirs)
        names, roles = _credits_from_next(nxt, "cast")
        if names and not out["cast_"]: out["cast_"] = ", ".join(names[:20])
        if roles: out["cast_roles"].update(roles)

    if credits_html:
        cld = parse_iso_ld(credits_html)
        if cld and not out["cast_"]:
            actors = _names(cld.get("actor") or cld.get("actors"))
            if actors: out["cast_"] = ", ".join(actors[:20])
        cnxt = _next_title_block(_next_data(credits_html) or {}) or {}
        # fullcredits often nests the credit list under contentData / categories
        blocks = [cnxt]
        for k in ("contentData", "categories", "fullCredits"):
            v = cnxt.get(k) if isinstance(cnxt, dict) else None
            if isinstance(v, dict): blocks.append(v)
            if isinstance(v, list): blocks.extend(x for x in v if isinstance(x, dict))
        for b in blocks:
            names, roles = _credits_from_next(b, "cast")
            if names and not out["cast_"]: out["cast_"] = ", ".join(names[:20])
            if roles: out["cast_roles"].update(roles)
            dirs, _ = _credits_from_next(b, "director")
            if dirs and not out["director"]: out["director"] = ", ".join(dirs)
        # HTML fallback: character next to an actor link
        if not out["cast_roles"]:
            for m in re.finditer(
                    r'href="/name/nm\d+/?[^"]*"[^>]*>\s*([^<]+?)\s*</a>.*?(?:<td[^>]*class="character"[^>]*>|<a[^>]*class="[^"]*character[^"]*"[^>]*>)\s*([^<]+)',
                    credits_html, re.I | re.S):
                name, ch = m.group(1).strip(), re.sub(r"\s+", " ", m.group(2)).strip()
                ch = re.sub(r"\(.*?\)", "", ch).strip(" -/\t")
                if name and ch and name not in out["cast_roles"]:
                    out["cast_roles"][name] = ch

    # og: / <title> last: used when JSON-LD and __NEXT_DATA__ are missing
    for blob in (title_html, credits_html):
        if not blob: continue
        og = parse_og_and_title(blob)
        if og.get("title") and not out["title"]: out["title"] = og["title"]
        if og.get("year") and not out["year"]:
            out["year"] = og["year"]
            if og.get("release_date") and not out["release_date"]:
                out["release_date"] = og["release_date"]
        if og.get("poster") and not out["poster"]: out["poster"] = og["poster"]

    if out["cast_roles"] and not out["cast_"]:
        out["cast_"] = ", ".join(list(out["cast_roles"].keys())[:20])
    return out


def _has_details(data):
    return bool(data and (data.get("title") or data.get("year") or data.get("cast_")))


def _merge_imdb(base, extra):
    """Copy missing fields from extra into base. Merge cast_roles."""
    if not extra: return base
    for k, v in extra.items():
        if k == "cast_roles":
            roles = dict(base.get("cast_roles") or {})
            roles.update(v or {})
            base["cast_roles"] = roles
            continue
        if k in ("imdb_id", "via"): continue
        if v not in (None, "", {}) and not base.get(k):
            base[k] = v
    return base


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


def parse_suggestion(raw, imdb_id):
    """v2.sg.media-imdb.com suggestion JSON (or JSONP) -> title, year, billed names, poster URL."""
    if not raw: return {}
    s = raw.strip() if isinstance(raw, str) else raw
    if not s: return {}
    if isinstance(s, bytes):
        s = s.decode("utf-8", "replace")
    if s.startswith("imdb$") or (s and not s.startswith("{") and "(" in s[:80]):
        s = s[s.find("(") + 1: s.rfind(")")]
    try: data = json.loads(s)
    except Exception: return {}
    want = (imdb_id or "").lower()
    for item in data.get("d") or []:
        if not isinstance(item, dict): continue
        if str(item.get("id") or "").lower() != want: continue
        out = {}
        if item.get("l"): out["title"] = str(item["l"]).strip()
        if item.get("y") not in (None, ""):
            try:
                out["year"] = int(item["y"])
                out["release_date"] = str(int(item["y"]))
            except (TypeError, ValueError): pass
        if item.get("s"): out["cast_"] = str(item["s"]).strip()
        img = _image_url((item.get("i") or {}) if isinstance(item.get("i"), dict) else item.get("i"))
        if img: out["poster"] = img
        return out
    return {}


def fetch_imdb_title(imdb_id, get=None):
    """Fetch details for an IMDb id. Tries the title page, m.imdb.com, /fullcredits,
    then IMDb's public suggestion feed (which is not behind the AWS WAF check).
    Returns (data, error_or_None)."""
    iid = imdbmod.parse_imdb_id(imdb_id)
    if not iid: return None, "Enter an IMDb id (tt1234567) or paste an imdb.com/title/… link"
    get = get or fetch_url
    kinds = []
    last_http = None
    title_html = credits_html = None

    def pull(url):
        nonlocal last_http
        page, err = _get_page(get, url)
        if err: return None, err
        last_http = page.get("status")
        kinds.append(page_kind(page))
        return page, None

    page, err = pull(TITLE_URL.format(id=iid))
    if err and not isinstance(err, urllib.error.HTTPError):
        # network error on the first request: still try other sources below
        kinds.append("network")
        page = None
        first_err = err
    else:
        first_err = err
    if page:
        kind = page_kind(page)
        if kind == "ok":
            title_html = page["body"]
        # 404 on www: still try other sources (suggestion may have the title)

    if not title_html or not _has_details(parse_imdb_html(title_html, None, iid)):
        mpage, merr = pull(MOBILE_URL.format(id=iid))
        if mpage and page_kind(mpage) == "ok" and (mpage.get("body") or "") != (title_html or ""):
            if not title_html or is_challenge(title_html):
                title_html = mpage["body"]
            elif not _has_details(parse_imdb_html(title_html, None, iid)):
                title_html = mpage["body"]

    cpage, cerr = pull(CREDITS_URL.format(id=iid))
    if cpage and page_kind(cpage) == "ok":
        credits_html = cpage["body"]
        if not title_html or is_challenge(title_html or ""):
            # credits page can also carry og:title / JSON-LD
            if _has_details(parse_imdb_html(cpage["body"], None, iid)):
                title_html = title_html or cpage["body"]

    data = parse_imdb_html(title_html, credits_html, iid) if (title_html or credits_html) else         dict(imdb_id=iid, title=None, original_title=None, year=None, release_date=None,
             runtime=None, director=None, cast_=None, cast_roles={}, poster=None)
    via = "imdb_page" if _has_details(data) else None

    if not _has_details(data) or not data.get("title") or not data.get("year"):
        sug_page, sug_err = _get_page(get, SUGGEST_URL.format(id=iid))
        if not sug_err and sug_page:
            # suggestion is JSON; treat 200 JSON as ok even if page_kind would call HTML empty of tags
            if (sug_page.get("status") or 200) < 400 and sug_page.get("body"):
                sug = parse_suggestion(sug_page["body"], iid)
                if sug:
                    _merge_imdb(data, sug)
                    via = "imdb_page+suggest" if via else "imdb_suggest"

    data["imdb_id"] = iid
    if via: data["via"] = via
    if _has_details(data):
        return data, None

    # Nothing usable. Name the real cause.
    if "not_found" in kinds and not any(k == "ok" for k in kinds) and last_http == 404:
        return None, f"IMDb has no title {iid}"
    if "challenged" in kinds or (first_err is None and is_challenge(title_html or "", last_http)):
        return None, ("IMDb blocked the title page with a bot check, so its details could not be read. "
                      "Tried the mobile page, the credits page, and IMDb's suggestion feed.")
    if "http_error" in kinds and last_http:
        return None, (f"IMDb returned an error ({last_http}). Try again in a moment, "
                      "or load from TMDB if it has this film.")
    if first_err:
        return None, f"Could not reach IMDb: {first_err}"
    return None, "Could not read title details from the IMDb page (the page layout may have changed)."
