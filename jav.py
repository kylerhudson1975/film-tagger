"""JAV (Japanese adult video) metadata by product code. ThePornDB stays the source for everything else.

Code in a file/folder name (ABP-123, abp123, SSIS-001-C, 259LUXU-1000, FC2-PPV-1234567, HEYZO-1234) -> canonical code ->
  1) R18.dev public JSON (English + Japanese; FANZA catalogue):  /videos/vod/movies/detail/-/dvd_id=<CODE>/json  -> content_id,
     then /videos/vod/movies/detail/-/combined=<content_id>/json (titles, maker/label/series, director, cast with FANZA ids, cover)
  2) FANZA/DMM GraphQL (api.video.dmm.co.jp/graphql, ppvContent; Japanese only) when R18.dev has no entry
  3) JavDB (javdb.com search + /v/<id>; Japanese titles) for non-FANZA lines (MGStage amateur labels, FC2, uncensored).
     MGStage itself answers 403 outside Japan (CloudFront geo block), so it is not queried.
Actress profiles: Minnano-AV (minnano-av.com) by Japanese name, checked against the FANZA actress id on the page.
Ideas (no code) from Javinizer (MIT), MetaTube and mdcx: R18.dev dvd_id lookups, DMM content-id padding, Minnano profile fields.
Matched scenes store tpdb_id = 'jav:<CODE>' so every "matched" rule (flag, scan, rename) treats them like ThePornDB matches."""
import html as _html, json, os, re, time, urllib.error, urllib.parse, urllib.request

ID_PREFIX = "jav:"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
R18 = "https://r18.dev/videos/vod/movies/detail/-"
DMM_GQL = "https://api.video.dmm.co.jp/graphql"
MINNANO = "https://www.minnano-av.com"
JAVDB = "https://javdb.com"
SOURCE_NAMES = {"r18": "R18.dev", "dmm": "FANZA", "javdb": "JavDB"}


def http(url, data=None, headers=None, timeout=20):
    """GET (or POST `data` bytes) -> bytes. HTTPError propagates (404 = not there)."""
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8,ja;q=0.6"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

fetch = http  # tests replace this


def _get_json(url, **kw):
    try: return json.loads(fetch(url, **kw).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise
    except ValueError:
        return None  # an HTML 404/notice page instead of JSON


def _get_text(url, **kw):
    try: return fetch(url, **kw).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise


def is_jav_id(v): return isinstance(v, str) and v.lower().startswith(ID_PREFIX)
def code_of_id(v): return v[len(ID_PREFIX):] if is_jav_id(v) else None

# ---------------------------------------------------------------- product codes
NOT_PREFIX = {"mp", "hd", "fhd", "uhd", "sd", "cd", "dvd", "part", "pt", "vol", "ep", "web", "hevc", "avc", "aac", "dts", "av",
              "xxx", "no", "rd", "th", "nd", "st", "scene", "disc", "top", "in", "at", "on", "of", "to", "the", "and", "fps",
              "bit", "kbps", "mbps", "ch", "ver", "dl", "raw", "sub", "subs", "rip", "bd", "br", "sp", "episode", "season", "chapter",
              "pov", "vr", "ac", "mpeg", "divx", "xvid", "opus", "flac", "ddp", "atmos", "imax", "remux", "hdr", "sdr", "dv", "jav",
              "cam", "ts", "vts", "hq", "lq", "pt", "day", "room", "page", "act", "scene", "clip", "take", "pic", "pics", "img", "vid"}
_FC2 = re.compile(r"(?i)(?<![a-z0-9])fc2[\s_-]*(?:ppv[\s_-]*)?(\d{5,8})(?!\d)")
_HEYZO = re.compile(r"(?i)(?<![a-z0-9])heyzo[\s_-]*(\d{4})(?!\d)")
_STD = re.compile(r"(?i)(?<![a-z0-9])(\d{3})?([a-z]{2,6})([-_]?)(\d{2,6})(?:[-_]?(?:[a-e]|ch?|hhb\d?|uncensored|leak(?:ed)?|4k))?(?![a-z0-9])")


def _canon_std(num_prefix, letters, num):
    n = num.lstrip("0") or "0"
    n = n.zfill(3)
    return f"{num_prefix or ''}{letters.upper()}-{n}"


def parse_code(text):
    """Canonical JAV code in a file/folder name or typed text, else None.
    'abp123.mp4' / 'ABP-0123-C' -> 'ABP-123'; 'fc2-ppv-1234567' -> 'FC2-PPV-1234567'; '259luxu1000' -> '259LUXU-1000'."""
    if not text: return None
    s = os.path.basename(str(text).replace("\\", "/"))
    s = re.sub(r"\.(mp4|mkv|avi|wmv|mov|m4v|ts|flv|webm|mpg|mpeg|iso|rmvb|srt|ass|nfo|jpg|png)$", "", s, flags=re.I)
    s = re.sub(r"(?i)\b(2160|1080|720|480|360)[pi]\b|\b[hx]\.?26[45]\b|\b4k\b", " ", s)
    m = _FC2.search(s)
    if m: return f"FC2-PPV-{m.group(1)}"
    m = _HEYZO.search(s)
    if m: return f"HEYZO-{m.group(1)}"
    for m in _STD.finditer(s):
        pre, letters, sep, num = m.group(1), m.group(2), m.group(3), m.group(4)
        if letters.lower() in NOT_PREFIX: continue
        if not sep and not pre and len(num) < 3: continue  # 'ab12' is too weak without a separator
        if len(num.lstrip("0")) > 5: continue
        if re.fullmatch(r"(?i)(19|20)\d\d", num) and sep != "-": continue  # 'mom2022' / 'Brazzers_2021': a year, not a code
        return _canon_std(pre, letters, num)
    return None


def content_id_to_code(cid):
    """DMM content id -> code: 'ssis00001' -> 'SSIS-001', '118abp00123' -> 'ABP-123', 'h_443hmn00001' -> 'HMN-001'."""
    m = re.fullmatch(r"(?i)(?:h_)?\d*([a-z]{2,8})0*(\d{2,5})[a-z]?", cid or "")
    return f"{m.group(1).upper()}-{(m.group(2).lstrip('0') or '0').zfill(3)}" if m else None


def parse_input(v):
    """Load box text -> dict(code=, cid=, javdb=) for a JAV code, 'jav:<code>', or an R18.dev / DMM / FANZA / JavDB link; else None."""
    s = (v or "").strip()
    if not s: return None
    if is_jav_id(s): s = s[len(ID_PREFIX):]
    m = re.search(r"r18\.dev/\S*?(?:combined|content_id|id)=([a-z0-9_]+)", s, re.I)
    if m: return dict(code=content_id_to_code(m.group(1)), cid=m.group(1).lower())
    m = re.search(r"r18\.dev/\S*?dvd_id=([A-Za-z0-9-]+)", s, re.I)
    if m: return dict(code=parse_code(m.group(1)) or m.group(1).upper())
    m = re.search(r"dmm\.(?:co\.jp|com)/\S*?(?:cid=|[?&]id=)([a-z0-9_]+)", s, re.I)
    if m: return dict(code=content_id_to_code(m.group(1)), cid=m.group(1).lower())
    m = re.search(r"javdb\d*\.com/v/([A-Za-z0-9]+)", s)
    if m: return dict(code=None, javdb=m.group(1))
    if re.search(r"[/\s]", s) and not re.fullmatch(r"(?i)fc2[\s-]*ppv[\s-]*\d+", s): return None
    if re.fullmatch(r"(?i)(fc2[\s_-]*(ppv[\s_-]*)?\d{5,8}|heyzo[\s_-]*\d{4}|(\d{3})?[a-z]{2,6}-?\d{2,5}(-?[a-e]|-?c)?)", s):
        c = parse_code(s)
        if c: return dict(code=c)
    return None

# ---------------------------------------------------------------- name helpers
def western_order(romaji):
    """Minnano gives 'Family Given' ('Misono Waka'); the library uses 'Given Family' ('Waka Misono')."""
    w = (romaji or "").split()
    return " ".join([w[1], w[0]] + w[2:]) if len(w) == 2 else " ".join(w)


def nice_studio(name):
    """Maker's English name with all-caps words tamed: 'S1 NO.1 STYLE' -> 'S1 No.1 Style', 'MOODYZ' -> 'Moodyz'; 'SOD Create',
    'KMP', 'DAS' stay. Japanese-only makers come back unchanged."""
    out = []
    for w in (name or "").split():
        core = re.sub(r"[^A-Za-z]", "", w)
        if len(core) >= 4 and core.isupper(): w = w[0] + w[1:].lower()
        elif re.fullmatch(r"NO\.\d+", w): w = "No." + w[3:]
        out.append(w)
    return " ".join(out).strip() or None


def _strip_cast_from_title(title, names):
    """R18.dev titles often end with the cast ('... Tsukasa Aoi Sayaka Otoshiro'); the standard file name already has them."""
    t = (title or "").strip()
    for _ in range(len(names) + 1):
        hit = False
        for n in names:
            if n and t.lower().endswith(" " + n.lower()) and len(t) > len(n) + 1:
                t = t[: -len(n)].rstrip(" ,.-"); hit = True
        if not hit: break
    return t

# ---------------------------------------------------------------- R18.dev
def _r18_by_cid(cid):
    return _get_json(f"{R18}/combined={urllib.parse.quote(cid)}/json", timeout=45)  # R18.dev can take ~30 s from some networks


def r18_lookup(code=None, cid=None):
    """-> normalised release or None."""
    d, brief = None, None
    if cid: d = _r18_by_cid(cid)
    if not d and code:
        brief = _get_json(f"{R18}/dvd_id={urllib.parse.quote(code)}/json")
        if brief and brief.get("content_id"):
            try: d = _r18_by_cid(brief["content_id"])
            except Exception:  # slow full record: one retry before falling back to FANZA
                try: d = _r18_by_cid(brief["content_id"])
                except Exception: d = None
    if not d and code and not (brief and brief.get("content_id")):
        for g in guess_content_ids(code):
            try: d = _r18_by_cid(g)
            except Exception: d = None
            if d: break
    if not d or not (d.get("content_id") or d.get("dvd_id")): return None
    acts = [dict(fanza_id=str(a.get("id")) if a.get("id") else None, name=" ".join((a.get("name_romaji") or "").split()) or None,
                 name_ja=a.get("name_kanji") or None, name_kana=a.get("name_kana") or None,
                 image=("https://pics.dmm.co.jp/mono/actjpgs/" + a["image_url"]) if a.get("image_url") else None)
            for a in d.get("actresses") or []]
    title = d.get("title_en_uncensored") or d.get("title_en") or None
    names = [a["name"] for a in acts if a["name"]]
    return dict(_source="jav", source="r18", code=(d.get("dvd_id") or code or content_id_to_code(d.get("content_id"))).upper(),
                content_id=d.get("content_id"), title=_strip_cast_from_title(title, names) if title else None,
                title_machine=bool(d.get("title_en_is_machine_translation")), title_ja=d.get("title_ja") or None,
                release_date=(d.get("release_date") or "")[:10] or None, runtime=d.get("runtime_mins") or None,
                maker=d.get("maker_name_en") or None, maker_ja=d.get("maker_name_ja") or None,
                label=d.get("label_name_en") or d.get("label_name_ja") or None,
                series=(d.get("series_name_en") or d.get("series_name_ja")) if d.get("series_id") else None,
                director=", ".join(x.get("name_romaji") or x.get("name_kanji") or "" for x in d.get("directors") or [] if x.get("name_romaji") or x.get("name_kanji")) or None,
                genres=[g.get("name_en") for g in d.get("categories") or [] if g.get("name_en")],
                maker_id=str(d.get("maker_id") or "") or None, label_id=str(d.get("label_id") or "") or None,
                series_id=str(d.get("series_id") or "") or None,
                director_ids=[str(x.get("id")) for x in d.get("directors") or [] if x.get("id")],
                director_ja=", ".join(x.get("name_kanji") or "" for x in d.get("directors") or [] if x.get("name_kanji")) or None,
                genre_ids=[str(g.get("id") or "") for g in d.get("categories") or [] if g.get("name_en")],
                genres_ja=[g.get("name_ja") for g in d.get("categories") or [] if g.get("name_ja")],
                cover=d.get("jacket_full_url") or None, cover_thumb=d.get("jacket_thumb_url") or None,
                plot=(d.get("comment_en") or "").strip() or None, actresses=acts,
                url=f"https://r18.dev/videos/vod/movies/detail/-/id={d.get('content_id')}/")


def guess_content_ids(code):
    """DMM content ids to try for a code: 'ABP-123' -> abp00123, 118abp00123, 1abp00123, abp123 (max 4 guesses)."""
    m = re.fullmatch(r"(\d{3})?([A-Z]{2,8})-(\d+)", code or "")
    if not m: return []
    p, n = m.group(2).lower(), int(m.group(3))
    out = [f"{p}{n:05d}", f"118{p}{n:05d}", f"1{p}{n:05d}", f"{p}{n:03d}"]
    return list(dict.fromkeys(out))

# ---------------------------------------------------------------- FANZA / DMM (backup, Japanese only)
_GQL = ("query($id:ID!){ppvContent(id:$id){id title description makerReleasedAt duration makerContentId "
        "packageImage{largeUrl mediumUrl} actresses{id name nameRuby imageUrl} directors{id name} series{id name} "
        "maker{id name} label{id name} genres{id name}}}")


def dmm_lookup(code=None, cid=None):
    ids = [cid] if cid else guess_content_ids(code)
    for i in ids:
        try:
            raw = fetch(DMM_GQL, data=json.dumps({"query": _GQL, "variables": {"id": i}}).encode(),
                        headers={"Content-Type": "application/json", "Origin": "https://video.dmm.co.jp", "Cookie": "age_check_done=1"})
            d = ((json.loads(raw.decode("utf-8", "replace")) or {}).get("data") or {}).get("ppvContent")
        except (urllib.error.HTTPError, ValueError):
            d = None
        if not d: continue
        dur = d.get("duration")
        lab = (d.get("label") or {}).get("name"); mk = (d.get("maker") or {}).get("name")
        ascii_ = lambda s: bool(s) and all(ord(ch) < 128 for ch in s)
        rd = (d.get("makerReleasedAt") or "")[:19]
        if rd:  # JST release day (the API gives UTC 15:00 the day before)
            try: rd = time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(rd, "%Y-%m-%dT%H:%M:%S")) + 9 * 3600))
            except ValueError: rd = rd[:10]
        return dict(_source="jav", source="dmm", code=(d.get("makerContentId") or code or content_id_to_code(i)).upper(), content_id=d.get("id"),
                    title=None, title_ja=d.get("title"), release_date=rd or None, runtime=round(dur / 60) if isinstance(dur, (int, float)) and dur else None,
                    maker=lab if ascii_(lab) and not ascii_(mk) else (mk if ascii_(mk) else None), maker_ja=mk, label=lab,
                    series=(d.get("series") or {}).get("name"), director=", ".join(x.get("name") for x in d.get("directors") or [] if x.get("name")) or None,
                    genres=[], genres_ja=[g.get("name") for g in d.get("genres") or [] if g.get("name")],
                    cover=(d.get("packageImage") or {}).get("largeUrl"), cover_thumb=(d.get("packageImage") or {}).get("mediumUrl"),
                    plot=None, plot_ja=d.get("description"),
                    actresses=[dict(fanza_id=str(a.get("id")), name=None, name_ja=a.get("name"), name_kana=a.get("nameRuby"), image=a.get("imageUrl"))
                               for a in d.get("actresses") or []],
                    maker_id=str((d.get("maker") or {}).get("id") or "") or None, label_id=str((d.get("label") or {}).get("id") or "") or None,
                    series_id=str((d.get("series") or {}).get("id") or "") or None,
                    director_ids=[str(x.get("id")) for x in d.get("directors") or [] if x.get("id")],
                    genre_ids=[str(g.get("id")) for g in d.get("genres") or [] if g.get("name")],
                    url=f"https://video.dmm.co.jp/av/content/?id={d.get('id')}")
    return None

# ---------------------------------------------------------------- JavDB (non-FANZA lines)
JAVDB_MAKERS = {"ラグジュTV": "Luxu TV", "シロウトTV": "Shirouto TV", "ナンパTV": "Nanpa TV", "プレステージプレミアム(PRESTIGE PREMIUM)": "Prestige Premium",
                "プレステージ": "Prestige", "ARA": "ARA", "素人ホイホイ": "Shirouto Hoihoi", "なまなま.net": "Namanama.net", "MGS動画": "MGStage",
                "一本道": "1pondo", "カリビアンコム": "Caribbeancom", "HEYZO": "HEYZO", "東京熱": "Tokyo Hot", "FC2": "FC2"}
JAVDB_GENRES = {"巨乳": "Big Tits", "中出": "Creampie", "中出し": "Creampie", "顏射": "Facial", "口交": "Blowjob", "業餘": "Amateur", "素人": "Amateur",
                "美乳": "Natural Tits", "美臀": "Big Ass", "潮吹": "Squirting", "乳交": "Titty Fuck", "3P": "Threesome", "女同性戀": "Lesbian",
                "肛交": "Anal", "人妻": "Wife", "熟女": "MILF (30+)", "眼鏡": "Glasses", "按摩": "Massage", "苗條": "Slim", "女上位": "Cowgirl",
                "吞精": "Cum Swallowing", "口內射精": "Cum In Mouth", "顏面騎乘": "Facesitting", "制服": "Uniform", "女學生": "Schoolgirl"}


def _txt(s): return _html.unescape(re.sub(r"<[^>]+>", "", s or "")).replace("\xa0", " ").strip()


def javdb_lookup(code=None, vid=None):
    hdr = {"Cookie": "over18=1; locale=zh"}
    if not vid:
        h = _get_text(f"{JAVDB}/search?q={urllib.parse.quote(code)}&f=all", headers=hdr)
        if not h: return None
        if re.search(r"<title>\s*(?:Sign in|登入|登录)\s*\|", h):  # anonymous search limit per IP: detail pages (/v/<id>) still load
            raise RuntimeError("JavDB search asked for a sign-in (anonymous search limit); try later or paste the javdb.com/v/ link")
        want = {code.upper(), re.sub(r"^\d{3}", "", code.upper())}
        for m in re.finditer(r'<a href="/v/(\w+)" class="box"[^>]*>(.*?)</a>', h, re.S):
            sm = re.search(r"<strong>([^<]+)</strong>", m.group(2))
            if sm and sm.group(1).strip().upper() in want: vid = m.group(1); break
        if not vid: return None
    h = _get_text(f"{JAVDB}/v/{vid}", headers=hdr)
    if not h: return None
    info = {}
    for blk in h.split('<div class="panel-block')[1:]:  # one labelled field per panel block
        m = re.search(r'<strong>([^<:]+):\s*</strong>\s*(?:&nbsp;)?\s*<span class="value">(.*)', blk, re.S)
        if m: info.setdefault(m.group(1).strip(), m.group(2).split("</span>\n")[0] if "</span>\n" in m.group(2) else m.group(2))
    tm = re.search(r'<strong class="current-title">(.*?)</strong>', h, re.S)
    cv = re.search(r'<img src="([^"]+)" class="video-cover"', h)
    real = _txt(info.get("番號", "")) or code
    acts = [dict(fanza_id=None, name=None, name_ja=_txt(a), name_kana=None, image=None)
            for a in re.findall(r'<a class="actor-female"[^>]*>(.*?)</a>', info.get("演員", ""))]
    mk = _txt(info.get("片商", "")) or _txt(info.get("賣家", "")) or None
    gj = [g.strip() for g in _txt(info.get("類別", "")).split(",") if g.strip()]
    rt = re.search(r"(\d+)", _txt(info.get("時長", "")))
    return dict(_source="jav", source="javdb", code=(code or real).upper(), content_id=None, title=None, title_ja=_txt(tm.group(1)) if tm else None,
                release_date=_txt(info.get("日期", ""))[:10] or None, runtime=int(rt.group(1)) if rt else None,
                maker=JAVDB_MAKERS.get(mk or "", mk if mk and all(ord(ch) < 128 for ch in mk) else None), maker_ja=mk,
                label=_txt(info.get("發行", "")) or None, series=_txt(info.get("系列", "")) or None, director=_txt(info.get("導演", "")) or None,
                genres=[], genres_ja=gj, cover=cv.group(1) if cv else None, cover_thumb=None,  # genres -> English in englishify
                plot=None, actresses=acts, url=f"{JAVDB}/v/{vid}")

# ---------------------------------------------------------------- English always (Kyle's rule, 2026-12-07)
# JAV metadata is filled in English. Japanese stays only as the Original Title (title_ja) next to the English title.
# Order for names (studio, label, series, director, performer): English from the source -> learned/seeded English-name table
# (jav_names, filled from every R18.dev record by FANZA id and Japanese name) -> romaji of the kana reading -> Google Translate.
# Titles: English from the source, else Google Translate's public endpoint (client=gtx, no key), cached in jav_tr.
JP_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f\u3005\u3006]")
KANA_ONLY = re.compile(r"^[\u3040-\u30ff\u30fc\s\u3000・･]+$")

def has_jp(s): return bool(s) and bool(JP_RE.search(str(s)))

# Seeded English names (R18.dev maker/label English names) for common makers, used before anything is learned.
SEED_NAMES = {
    "SODクリエイト": "SOD Create", "エスワン ナンバーワンスタイル": "S1 No.1 Style", "ムーディーズ": "Moodyz", "アイデアポケット": "Idea Pocket",
    "プレステージ": "Prestige", "マドンナ": "Madonna", "アタッカーズ": "Attackers", "ワンズファクトリー": "Wanz Factory", "本中": "Honnaka",
    "ダスッ！": "Das!", "ダスッ!": "Das!", "ワープエンタテインメント": "Waap Entertainment", "溜池ゴロー": "Tameike Goro",
    "オーロラプロジェクト・アネックス": "Aurora Project Annex", "ケイ・エム・プロデュース": "KMP", "ドグマ": "Dogma", "ピーターズ": "Peters",
    "クリスタル映像": "Crystal", "アリスJAPAN": "Alice JAPAN", "マックスエー": "Max-A", "マックス・エー": "Max-A", "セレブの友": "Serebu No Tomo",
    "グローリークエスト": "Glory Quest", "プラネットプラス": "Planet Plus", "kawaii*": "kawaii*", "プレミアム": "Premium", "Fitch": "Fitch",
    "ながえSTYLE": "Nagae Style", "マザー": "Mother", "エムズビデオグループ": "M's Video Group", "h.m.p": "h.m.p", "ビーフリー": "Befree",
    "溜池ゴロー ": "Tameike Goro", "ROOKIE": "ROOKIE", "ヒビノ": "Hibino", "サディスティックヴィレッジ": "Sadistic Village",
    "ワープ": "Waap Entertainment", "hmp": "h.m.p", "桃太郎映像出版": "Momotaro Eizo", "ビビアン": "Vivian",
}
SEED_GENRES = {  # Japanese (FANZA) / Chinese (JavDB) genre -> R18.dev English genre
    "巨乳": "Big Tits", "爆乳": "Huge Tits", "美乳": "Big Tits", "貧乳・微乳": "Small Tits", "中出し": "Creampie", "中出": "Creampie",
    "ごっくん": "Cum Swallowing", "顔射": "Facials", "顏射": "Facials", "ぶっかけ": "Bukkake", "潮吹き": "Squirting", "パイズリ": "Titty Fuck",
    "フェラ": "Blowjob", "イラマチオ": "Deep Throating", "手コキ": "Handjob", "騎乗位": "Cowgirl", "ドキュメンタリー": "Documentary",
    "単体作品": "Featured Actress", "ハイビジョン": "Hi-Def", "4時間以上作品": "Over 4 Hours", "デジモ": "Digital Mosaic", "独占配信": "Exclusive Distribution",
    "ドラマ": "Drama", "人妻・主婦": "Married Woman", "人妻": "Married Woman", "熟女": "Mature Woman", "素人": "Amateur", "アマチュア": "Amateur",
    "女子校生": "Schoolgirl", "制服": "School Uniform", "OL": "Office Lady", "看護婦・ナース": "Nurse", "女教師": "Teacher", "メイド": "Maid",
    "姉・妹": "Older Sister", "近親相姦": "Incest", "寝取り・寝取られ・NTR": "NTR", "3P・4P": "Threesome / Foursome", "乱交": "Orgy",
    "レズキス": "Lesbian Kiss", "レズビアン": "Lesbian", "アナル": "Anal", "淫語": "Dirty Words", "主観": "POV", "企画": "Variety",
    "ベスト・総集編": "Best, Omnibus", "デビュー作品": "Debut Production", "美少女": "Beautiful Girl", "スレンダー": "Slender", "尻フェチ": "Big Asses",
    "脚フェチ": "Leg Fetish", "パンスト・タイツ": "Pantyhose", "ボンテージ": "Bondage", "縛り・緊縛": "Bondage", "辱め": "Humiliation", "羞恥": "Shame",
    "ナンパ": "Nampa", "ハメ撮り": "POV", "ローション・オイル": "Lotion", "コスプレ": "Cosplay", "水着": "Swimsuits", "めがね": "Glasses",
    "お姉さん": "Older Sister", "姉": "Older Sister", "妹": "Younger Sister", "ギャル": "Gal",
    "業餘": "Amateur", "美臀": "Big Asses", "苗條": "Slim", "姐姐": "Older Sister", "アイドル・芸能人": "Idol & Celebrity", "女優ベスト・総集編": "Best, Omnibus", "キス・接吻": "Kiss Kiss",
}
_KANA = {
"きゃ":"kya","きゅ":"kyu","きょ":"kyo","しゃ":"sha","しゅ":"shu","しょ":"sho","ちゃ":"cha","ちゅ":"chu","ちょ":"cho",
"にゃ":"nya","にゅ":"nyu","にょ":"nyo","ひゃ":"hya","ひゅ":"hyu","ひょ":"hyo","みゃ":"mya","みゅ":"myu","みょ":"myo",
"りゃ":"rya","りゅ":"ryu","りょ":"ryo","ぎゃ":"gya","ぎゅ":"gyu","ぎょ":"gyo","じゃ":"ja","じゅ":"ju","じょ":"jo",
"びゃ":"bya","びゅ":"byu","びょ":"byo","ぴゃ":"pya","ぴゅ":"pyu","ぴょ":"pyo",
"ふぁ":"fa","ふぃ":"fi","ふぇ":"fe","ふぉ":"fo","てぃ":"ti","でぃ":"di","うぃ":"wi","うぇ":"we","うぉ":"wo",
"ゔぁ":"va","ゔぃ":"vi","ゔぇ":"ve","ゔぉ":"vo","ゔ":"vu","しぇ":"she","ちぇ":"che","じぇ":"je",
"あ":"a","い":"i","う":"u","え":"e","お":"o","か":"ka","き":"ki","く":"ku","け":"ke","こ":"ko",
"さ":"sa","し":"shi","す":"su","せ":"se","そ":"so","た":"ta","ち":"chi","つ":"tsu","て":"te","と":"to",
"な":"na","に":"ni","ぬ":"nu","ね":"ne","の":"no","は":"ha","ひ":"hi","ふ":"fu","へ":"he","ほ":"ho",
"ま":"ma","み":"mi","む":"mu","め":"me","も":"mo","や":"ya","ゆ":"yu","よ":"yo",
"ら":"ra","り":"ri","る":"ru","れ":"re","ろ":"ro","わ":"wa","ゐ":"i","ゑ":"e","を":"o","ん":"n",
"が":"ga","ぎ":"gi","ぐ":"gu","げ":"ge","ご":"go","ざ":"za","じ":"ji","ず":"zu","ぜ":"ze","ぞ":"zo",
"だ":"da","ぢ":"ji","づ":"zu","で":"de","ど":"do","ば":"ba","び":"bi","ぶ":"bu","べ":"be","ぼ":"bo",
"ぱ":"pa","ぴ":"pi","ぷ":"pu","ぺ":"pe","ぽ":"po","ぁ":"a","ぃ":"i","ぅ":"u","ぇ":"e","ぉ":"o","ゎ":"wa",
}

def kana_romaji(s):
    """Hiragana/katakana -> Hepburn-ish romaji (built in; pykakasi is used for kanji when installed)."""
    s = "".join(chr(ord(c) - 0x60) if 0x30A1 <= ord(c) <= 0x30F6 else c for c in (s or ""))
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "っ":
            nxt = next((K_[s[i + 1:i + 1 + L]] for L in (2, 1) if s[i + 1:i + 1 + L] in _KANA), None) if (K_ := _KANA) else None
            if nxt: out.append("t" if nxt.startswith("ch") else nxt[0])
            i += 1; continue
        if c == "ー":
            v = next((ch for ch in reversed("".join(out)) if ch in "aeiou"), "")
            out.append(v); i += 1; continue
        if s[i:i + 2] in _KANA: out.append(_KANA[s[i:i + 2]]); i += 2; continue
        out.append(_KANA.get(c, c)); i += 1
    return "".join(out)

def pykakasi_romaji(s):
    """Romaji via pykakasi (optional, pure Python); None when not installed or it fails."""
    try:
        import pykakasi
        parts = [x.get("hepburn") or "" for x in pykakasi.kakasi().convert(s)]
        out = " ".join(p for p in parts if p).strip()
        return out or None
    except Exception:
        return None

def _title_words(s):
    """'SOD create' -> 'SOD Create'; keeps all-caps acronyms."""
    return " ".join(w[:1].upper() + w[1:] if w[:1].islower() else w for w in (s or "").split())

# ---- Google Translate public endpoint (no key) ----
GT_URL = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=en&dt=t&dt=rm&q="
GT_TIMEOUT = 10

def google_translate(text):
    """-> (english, romaji) from Google Translate's public endpoint, or (None, None)."""
    try:
        d = json.loads(fetch(GT_URL + urllib.parse.quote(text), timeout=GT_TIMEOUT).decode("utf-8", "replace"))
        segs = d[0] if isinstance(d, list) and d else []
        en = "".join(x[0] for x in segs if isinstance(x, list) and x and isinstance(x[0], str)).strip() or None
        rom = next((x[3] for x in reversed(segs) if isinstance(x, list) and len(x) > 3 and isinstance(x[3], str) and x[3]), None)
        return en, (rom.strip() if rom else None)
    except Exception:
        return None, None

# ---- cache tables ----
_CACHE_READY = False
MEM = {}  # (kind, key) -> (en, romaji, via)

def _cache_db():
    global _CACHE_READY
    try:
        import db
        c = db.connect()
        if not _CACHE_READY:
            c.execute("CREATE TABLE IF NOT EXISTS jav_tr(src TEXT PRIMARY KEY, en TEXT, romaji TEXT, at REAL)")
            c.execute("CREATE TABLE IF NOT EXISTS jav_names(kind TEXT, key TEXT, ja TEXT, en TEXT, src TEXT, at REAL, PRIMARY KEY(kind, key))")
            c.commit(); _CACHE_READY = True
        return c
    except Exception:
        return None

def tr_cached(text):
    """Translation (and romaji) of a Japanese text, cached in jav_tr so repeat lookups don't re-hit Google."""
    key = " ".join((text or "").split())
    if not key: return None, None
    if ("tr", key) in MEM: return MEM[("tr", key)][:2]
    c = _cache_db()
    if c is not None:
        try:
            r = c.execute("SELECT en, romaji FROM jav_tr WHERE src=?", (key,)).fetchone()
            if r and (r[0] or r[1]): MEM[("tr", key)] = (r[0], r[1], "cache"); return r[0], r[1]
        except Exception: pass
    en, rom = google_translate(key)
    if (en or rom) and c is not None:
        try: c.execute("INSERT OR REPLACE INTO jav_tr(src, en, romaji, at) VALUES(?,?,?,?)", (key, en, rom, time.time())); c.commit()
        except Exception: pass
    if en or rom: MEM[("tr", key)] = (en, rom, "google")
    return en, rom

def name_lookup(kind, ids=(), ja=None):
    """English name from the learned/seeded table: by FANZA id (kind:id) first, then by the Japanese name."""
    c = _cache_db()
    keys = [f"id:{i}" for i in ids if i] + ([f"ja:{ja}"] if ja else [])
    for k in keys:
        if (kind, k) in MEM: return MEM[(kind, k)][0]
        if c is not None:
            try:
                r = c.execute("SELECT en FROM jav_names WHERE kind=? AND key=?", (kind, k)).fetchone()
                if r and r[0]: MEM[(kind, k)] = (r[0], None, "table"); return r[0]
            except Exception: pass
    if ja and kind in ("maker", "label", "series") and ja.strip() in SEED_NAMES: return SEED_NAMES[ja.strip()]
    if ja and kind == "genre" and ja in SEED_GENRES: return SEED_GENRES[ja]
    return None

def name_learn(kind, en, ids=(), ja=None, src="r18"):
    """Remember an English name seen on R18.dev (by FANZA id and by Japanese name)."""
    if not en or has_jp(en): return
    if kind in ("maker", "label"): en = nice_studio(en)
    c = _cache_db()
    if c is None: return
    for k in [f"id:{i}" for i in ids if i] + ([f"ja:{ja}"] if ja and has_jp(ja) else []):
        try:
            c.execute("INSERT OR REPLACE INTO jav_names(kind, key, ja, en, src, at) VALUES(?,?,?,?,?,?)", (kind, k, ja, en, src, time.time()))
        except Exception: pass
    try: c.commit()
    except Exception: pass

def learn_from_r18(r):
    if r.get("source") != "r18": return
    name_learn("maker", r.get("maker"), [r.get("maker_id")], r.get("maker_ja"))
    if r.get("label") and not has_jp(r.get("label")): name_learn("label", r.get("label"), [r.get("label_id")])
    if r.get("series") and not has_jp(r.get("series")): name_learn("series", r.get("series"), [r.get("series_id")])
    dj = [x.strip() for x in (r.get("director_ja") or "").split(",") if x.strip()]
    de = [x.strip() for x in (r.get("director") or "").split(",") if x.strip()]
    if len(dj) == len(de):
        for j, e in zip(dj, de): name_learn("director", e, [], j)
    gj = r.get("genres_ja") or []
    ge = r.get("genres") or []
    ids = r.get("genre_ids") or []
    if len(gj) == len(ge):
        for i, (j, e) in enumerate(zip(gj, ge)): name_learn("genre", e, [ids[i]] if i < len(ids) and ids[i] else [], j)
    for a in r.get("actresses") or []:
        if a.get("name"): name_learn("actress", a["name"], [a.get("fanza_id")], a.get("name_ja"))

def _personish(s):
    """Google translated a name as a name ('Waka Misono'), not a word ('giraffe')."""
    w = (s or "").split()
    return 1 <= len(w) <= 3 and all(x[:1].isupper() for x in w)

def english_name(kind, value, ids=(), kana=None, person=False):
    """English/romaji for a name that may be Japanese. person=True: romaji reading (people, directors), else a translation is
    fine for descriptive studio/series names. Returns the value unchanged when it is already English."""
    if not value or not has_jp(value): return value
    en = name_lookup(kind, ids, value)
    if en: return en
    if KANA_ONLY.match(value):
        rom = _title_words(kana_romaji(value))
        if rom and not has_jp(rom): return rom
    g_en, g_rom = tr_cached(value)
    if person:  # Google's translation gives names in library order ('Waka Misono'); its romaji is family-first, sometimes mis-split
        if g_en and not has_jp(g_en) and _personish(g_en): return _title_words(g_en)
        if g_rom and not has_jp(g_rom): return western_order(_title_words(g_rom))
        if g_en and not has_jp(g_en): return _title_words(g_en)
    else:
        if g_en and not has_jp(g_en): return _title_words(g_en)
        if g_rom and not has_jp(g_rom): return _title_words(g_rom)
    if kana and KANA_ONLY.match(kana):  # offline: romaji of the kana reading (FANZA nameRuby)
        rom = _title_words(kana_romaji(kana))
        if rom and not has_jp(rom): return rom
    pk = pykakasi_romaji(value)
    if pk and not has_jp(pk): return _title_words(pk)
    return value  # nothing worked (offline): left as is, reported by english_notes

def english_title(title_ja):
    if not title_ja: return None
    if not has_jp(title_ja): return title_ja
    en, _ = tr_cached(title_ja)
    return en if en and not has_jp(en) else None

def englishify(r):
    """Make a JAV release English (in place): title, maker, label, series, director, actress names, genres. Learns English
    names from R18.dev records. r['english_notes'] lists fields that could not be made English."""
    if not r: return r
    learn_from_r18(r)
    notes = []
    for kind, k, idk in (("maker", "maker", "maker_id"), ("label", "label", "label_id"), ("series", "series", "series_id")):
        v = r.get(k)
        if has_jp(v):
            if not r.get(k + "_ja"): r[k + "_ja"] = v
            r[k] = english_name(kind, v, [r.get(idk)])
            if has_jp(r[k]): r[k] = None; notes.append(k)  # never store a Japanese studio/label/series
    if (not r.get("maker") or has_jp(r.get("maker"))) and r.get("maker_ja"):
        m = english_name("maker", r["maker_ja"], [r.get("maker_id")])
        if m and not has_jp(m): r["maker"] = m
    if (not r.get("maker") or has_jp(r.get("maker"))) and r.get("label") and not has_jp(r.get("label")): r["maker"] = r["label"]
    for k in ("maker", "label"):
        if r.get(k) and not has_jp(r[k]): r[k] = nice_studio(r[k])
    if has_jp(r.get("director")):
        ids = r.get("director_ids") or []
        parts = [x.strip() for x in r["director"].split(",") if x.strip()]
        r["director"] = ", ".join(english_name("director", x, [ids[i]] if i < len(ids) else [], person=True) for i, x in enumerate(parts))
        if has_jp(r["director"]): notes.append("director")
    for a in r.get("actresses") or []:
        if not a.get("name") or has_jp(a.get("name")):
            a["name"] = english_name("actress", a.get("name") or a.get("name_ja"), [a.get("fanza_id")], kana=a.get("name_kana"), person=True)
            if a.get("name") and has_jp(a["name"]): a["name"] = None  # no English/romaji: credit stays Japanese-free (omitted)
    if not r.get("title") and r.get("title_ja"):
        r["title"] = english_title(r["title_ja"])
        if r["title"]:
            r["title_translated"] = True
            names = [a.get("name") for a in r.get("actresses") or [] if a.get("name")]
            names += [" ".join(reversed(n.split())) for n in names if len(n.split()) == 2]
            names += [a.get("name_ja") for a in r.get("actresses") or [] if a.get("name_ja")]
            r["title"] = _strip_cast_from_title(r["title"], names)
            r["title"] = r["title"][:1].upper() + r["title"][1:]
    # genres: Japanese genre names -> English (by FANZA genre id, seeded table, translation), then Kyle's tag map
    ge, gj, gids = list(r.get("genres") or []), list(r.get("genres_ja") or []), list(r.get("genre_ids") or [])
    if len(ge) < len(gj):
        known = {g.lower() for g in ge}
        for i, j in enumerate(gj):
            if not has_jp(j):
                if j.lower() not in known: ge.append(j)
                continue
            e = name_lookup("genre", [gids[i]] if i < len(gids) and gids[i] else [], j) or JAVDB_GENRES.get(j)
            if not e and re.search(r"[\u3040-\u30ff]", j):  # Japanese only: machine translation of Chinese genres is noisy
                e = english_name("genre", j)
                if has_jp(e): e = None
            if e and e.lower() not in known: ge.append(e); known.add(e.lower())
    r["genres"] = ge
    if not r.get("title") or has_jp(r.get("title")): notes.append("title")
    r["english_notes"] = notes or None
    return r

# ---------------------------------------------------------------- one call
def lookup(code=None, cid=None, javdb=None, sources=("r18", "dmm", "javdb")):
    """R18.dev, then FANZA, then JavDB. Returns the first hit (normalised dict, `_source`='jav') or None. Network errors on one
    source move on to the next; the last error is kept in LAST_ERRORS for the caller's message."""
    LAST_ERRORS.clear()
    for s in sources:
        try:
            if javdb and s != "javdb": continue
            r = (r18_lookup(code, cid) if s == "r18" else dmm_lookup(code, cid) if s == "dmm" else javdb_lookup(code, javdb) if (code or javdb) else None)
        except Exception as e:  # blocked / offline: try the next source
            LAST_ERRORS[s] = f"{type(e).__name__}: {e}"; r = None
        if r:
            r["source_name"] = SOURCE_NAMES[r["source"]]
            try: englishify(r)  # Kyle's rule: JAV metadata is always filled in English
            except Exception as e: LAST_ERRORS["english"] = f"{type(e).__name__}: {e}"
            return r
    return None

LAST_ERRORS = {}


def brief(r, images=True):
    """Candidate-picker summary (same keys as tpdb.brief)."""
    d = dict(id=ID_PREFIX + r["code"], title=f'{r["code"]} {r.get("title") or ""}'.strip(), studio=next((x for x in (nice_studio(r.get("maker")), nice_studio(r.get("label"))) if x and not has_jp(x)), None),
             date=r.get("release_date") or "", performers=[a["name"] for a in r.get("actresses") or [] if a.get("name") and not has_jp(a["name"])],
             duration=(r.get("runtime") or 0) * 60 or None, url=r.get("url"), source=r.get("source_name"))
    if images: d["thumb"] = r.get("cover_thumb") or r.get("cover")
    return d

# ---------------------------------------------------------------- genres -> Kyle's tags
GENRE_TAGS = {"big tits": "Big Tits", "huge tits": "Huge Tits", "small tits": "Small Tits", "beautiful tits": "Natural Tits",
              "creampie": "Creampie", "titty fuck": "Titty Fuck", "blow": "Blowjob", "blowjob": "Blowjob", "deep throating": "Deepthroat",
              "facials": "Facial", "facial": "Facial", "cum swallowing": "Cum Swallowing", "gokkun": "Cum Swallowing", "bukkake": "Bukkake",
              "squirting": "Squirting", "lesbian": "Lesbian", "lesbian kiss": "Lesbian", "anal": "Anal", "anal sex": "Anal",
              "threesome / foursome": "Threesome", "orgy": "Group Sex", "gangbang": "Group Sex", "cheating wife": "Cheating",
              "married woman": "Wife", "mature woman": "MILF (30+)", "amateur": "Amateur", "schoolgirl": "Schoolgirl",
              "school uniform": "Schoolgirl Outfit", "uniform": "Uniform", "massage": "Massage", "glasses": "Glasses", "cowgirl": "Cowgirl",
              "shaved pussy": "Hairless Pussy", "hairy pussy": "Hairy Pussy", "slender": "Slim", "masturbation": "Masturbation",
              "handjob": "Handjob", "fingering": "Fingering", "kiss kiss": "Kissing", "kiss": "Kissing", "pov": "POV", "pantyhose": "Pantyhose",
              "stockings": "Stockings", "lingerie": "Lingerie", "swimsuits": "Swimsuit", "big asses": "Big Ass", "butt": "Ass Fetish",
              "foot fetish": "Foot Fetish", "female college student": "College", "college student": "College", "teacher": "Teacher",
              "nurse": "Nurse", "voyeur": "Voyeur", "bondage": "Bondage", "rough sex": "Rough", "drama": "Narrative", "outdoors": "Outdoors",
              "tall": "Tall", "petite": "Tiny Woman", "short": "Short Woman", "older sister": "Family Roleplay", "incest": "Taboo",
              "documentary": "Reality", "nampa": "Reality", "dirty words": "Dirty Talk", "urination": "Golden Shower", "piss drinking": "Golden Shower",
              "69": "69", "featured actress": None, "hi-def": None, "exclusive distribution": None, "4k": None, "digital mosaic": None,
              "minimal mosaic": None, "sample video": None, "vr": None, "best, omnibus": None, "subtitles": None, "beautiful girl": None,
              "club hostess & sex worker": None, "idol & celebrity": None, "debut production": None, "solowork": None}


def genre_tags(genres, existing=()):
    """R18.dev English genres -> tag names in Kyle's vocabulary. Unmapped genres are kept only if Kyle already has that tag."""
    have = {x.lower(): x for x in existing}
    out = []
    for g in genres or []:
        k = g.strip().lower()
        t = GENRE_TAGS[k] if k in GENRE_TAGS else have.get(k)
        if t and t not in out: out.append(t)
    return out

# ---------------------------------------------------------------- Minnano-AV actress profiles
PREFS = {"北海道": "Hokkaido", "青森県": "Aomori", "岩手県": "Iwate", "宮城県": "Miyagi", "秋田県": "Akita", "山形県": "Yamagata", "福島県": "Fukushima",
         "茨城県": "Ibaraki", "栃木県": "Tochigi", "群馬県": "Gunma", "埼玉県": "Saitama", "千葉県": "Chiba", "東京都": "Tokyo", "神奈川県": "Kanagawa",
         "新潟県": "Niigata", "富山県": "Toyama", "石川県": "Ishikawa", "福井県": "Fukui", "山梨県": "Yamanashi", "長野県": "Nagano", "岐阜県": "Gifu",
         "静岡県": "Shizuoka", "愛知県": "Aichi", "三重県": "Mie", "滋賀県": "Shiga", "京都府": "Kyoto", "大阪府": "Osaka", "兵庫県": "Hyogo",
         "奈良県": "Nara", "和歌山県": "Wakayama", "鳥取県": "Tottori", "島根県": "Shimane", "岡山県": "Okayama", "広島県": "Hiroshima",
         "山口県": "Yamaguchi", "徳島県": "Tokushima", "香川県": "Kagawa", "愛媛県": "Ehime", "高知県": "Kochi", "福岡県": "Fukuoka", "佐賀県": "Saga",
         "長崎県": "Nagasaki", "熊本県": "Kumamoto", "大分県": "Oita", "宮崎県": "Miyazaki", "鹿児島県": "Kagoshima", "沖縄県": "Okinawa"}


def parse_minnano(h, url=None):
    """Minnano-AV actress page -> profile dict, or None if it is not a profile page."""
    m = re.search(r"<h1>([^<]+)<span>([^<]*)</span></h1>", h or "")
    if not m or '<div class="act-profile">' not in h: return None
    kana, _, rom = m.group(2).partition("/")
    prof = dict(name_ja=m.group(1).strip(), name_kana=kana.strip() or None, romaji=western_order(rom.strip()) or None, url=url,
                minnano_id=None, fanza_id=None, aliases=[], aliases_ja=[], birthday=None, height=None, measurements=None, cup=None,
                place=None, career=None, debut=None, agency=None, links={}, photo=None)
    im = re.search(r"actress(\d+)\.html", url or "") or re.search(r'name="actress_id" value="(\d+)"', h)
    if im: prof["minnano_id"] = im.group(1)
    fm = re.search(r"actress(?:%3D|=)(\d+)", h)
    if fm: prof["fanza_id"] = fm.group(1)
    pm = re.search(r'<div class="thumb"><img src="([^"]+)"', h)
    if pm: prof["photo"] = urllib.parse.urljoin(MINNANO + "/", pm.group(1).split("?")[0])
    j = h.find('<div class="act-profile">'); seg = h[j:h.find("</table>", j)] if j >= 0 else ""
    for k, v in re.findall(r"<span>([^<]+)</span>\s*<p>(.*?)</p>", seg, re.S):
        k = k.strip(); t = re.sub(r"\s+", " ", _txt(v))
        if k == "別名":
            am = re.match(r"(.+?)\s*（\s*([^/）]*)/\s*([^）]*)）", t)
            ja, rr = (am.group(1).strip(), am.group(3).strip()) if am else (t, "")
            ja = re.sub(r"[（(][^）)]*[）)]$", "", ja).strip()
            if ja: prof["aliases_ja"].append(ja)
            if rr and len(rr.split()) >= 2: prof["aliases"].append(western_order(rr))
        elif k == "生年月日":
            dm = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", t)
            if dm: prof["birthday"] = f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}"
        elif k == "サイズ":
            hm = re.search(r"T(\d{3})", t); b = re.search(r"B(\d{2,3})\s*\(?\s*([A-Z])?", t); w = re.search(r"W(\d{2,3})", t); hp = re.search(r"H(\d{2,3})", t)
            if hm: prof["height"] = f"{hm.group(1)}cm"
            if b and w and hp: prof["measurements"] = f"{b.group(1)}{b.group(2) or ''}-{w.group(1)}-{hp.group(1)} cm"
            if b and b.group(2): prof["cup"] = b.group(2)
        elif k == "出身地":
            prof["place"] = (PREFS.get(t, t) + ", Japan") if t else None
        elif k == "AV出演期間":
            ys = re.findall(r"(\d{4})年", t)
            if ys: prof["career"] = f"{ys[0]}–{ys[1]}" if len(ys) > 1 else (f"{ys[0]}–present" if "-" in t else ys[0])
        elif k == "デビュー作品":
            dm = re.match(r"(.*)（(\d{4})年(\d{1,2})月\s*(\d{1,2})日）\s*$", t)
            prof["debut"] = dict(title=dm.group(1).strip(), date=f"{dm.group(2)}-{int(dm.group(3)):02d}-{int(dm.group(4)):02d}") if dm else dict(title=t, date=None)
        elif k == "所属事務所":
            prof["agency"] = t or None
        elif k in ("ブログ", "公式サイト"):
            um = re.search(r'href="(https?://[^"]+)"', v)
            if um: prof["links"]["Blog / X" if k == "ブログ" else "Official site"] = um.group(1)
    seen = {prof["romaji"].lower() if prof["romaji"] else None}
    prof["aliases"] = [a for a in prof["aliases"] if not (a.lower() in seen or seen.add(a.lower()))]
    if url: prof["links"]["Minnano-AV"] = url
    if prof["fanza_id"]: prof["links"]["FANZA"] = f"https://video.dmm.co.jp/av/list/?actress={prof['fanza_id']}"
    return prof


class MinnanoBlocked(Exception):
    """Minnano-AV's search page refused this client (Cloudflare answers 403 to HTTP/1.1 clients there; HTTP/2 works)."""


def _h2_get(url):
    """GET over HTTP/2 with httpx (only if httpx[http2] is installed in the app's Python) -> (status, final url, text)."""
    import httpx  # optional dependency
    with httpx.Client(http2=True, follow_redirects=True, timeout=20, headers={"User-Agent": UA}) as cl:
        r = cl.get(url)
        return r.status_code, str(r.url), r.text


def _minnano_search(url):
    """-> (final url, html). Uses httpx over HTTP/2 when available, else urllib; MinnanoBlocked on a 403."""
    try:
        import httpx, h2  # noqa: F401
        have_h2 = True
    except Exception:
        have_h2 = False
    if have_h2 and fetch is http:
        st, fu, txt = _h2_get(url)
        if st == 403: raise MinnanoBlocked("Minnano-AV search refused the request (403)")
        return fu, (txt if st == 200 else None)
    try:
        return url, fetch(url).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 403: raise MinnanoBlocked("Minnano-AV search refused the request (403); paste the actress's minnano-av.com link instead")
        if e.code == 404: return url, None
        raise


def minnano_by_url(url):
    """A pasted Minnano-AV actress link (actressNNN.html) -> profile dict or None. Profile pages are not blocked."""
    m = re.search(r"minnano-av\.com/(actress\d+\.html)", url or "")
    if not m: return None
    u = f"{MINNANO}/{m.group(1)}"
    return parse_minnano(_get_text(u) or "", u)


def minnano_profile(name_ja, fanza_id=None, max_pages=3):
    """Search Minnano-AV by Japanese name; follow to the profile. With several hits, only an exact name match whose page links
    the same FANZA actress id (when known) is taken. Returns profile dict or None; MinnanoBlocked if the search is refused."""
    if not name_ja: return None
    url = f"{MINNANO}/search_result.php?search_scope=actress&search_word={urllib.parse.quote(name_ja)}"
    fu, h = _minnano_search(url)
    if not h: return None
    p = parse_minnano(h, fu if re.search(r"actress\d+\.html", fu or "") else None)
    if p:
        im = re.search(r"actress(\d+)\.html", fu or "") or re.search(r'name="actress_id" value="(\d+)"', h)
        if im:
            p["minnano_id"] = im.group(1); p["url"] = p["links"]["Minnano-AV"] = f"{MINNANO}/actress{im.group(1)}.html"
        return p if not fanza_id or not p["fanza_id"] or p["fanza_id"] == str(fanza_id) else None
    hits = [(a, _txt(n)) for a, n in re.findall(r'<h2[^>]*><a href="(actress\d+\.html)[^"]*">(.*?)</a>', h)]
    exact = [a for a, n in hits if re.sub(r"[【(（].*$", "", n).strip() == name_ja][:max_pages]
    for a in exact:
        u = f"{MINNANO}/{a}"; ph = _get_text(u)
        p = parse_minnano(ph or "", u)
        if not p: continue
        if fanza_id and p["fanza_id"] == str(fanza_id): return p
        if not fanza_id and len(exact) == 1 and p["name_ja"] == name_ja: return p  # list hit: only an unambiguous primary-name match
    return None


def dmm_actress(fanza_id):
    """FANZA actress profile (GraphQL): name, kana, height, B/W/H, photo. Used when Minnano-AV is not reachable."""
    if not fanza_id: return None
    q = 'query($id:ID!){actress(id:$id){id name nameRuby height bust waist hip imageUrl}}'
    try:
        raw = fetch(DMM_GQL, data=json.dumps({"query": q, "variables": {"id": str(fanza_id)}}).encode(),
                    headers={"Content-Type": "application/json", "Origin": "https://video.dmm.co.jp", "Cookie": "age_check_done=1"})
        a = ((json.loads(raw.decode("utf-8", "replace")) or {}).get("data") or {}).get("actress")
    except (urllib.error.HTTPError, ValueError):
        return None
    if not a: return None
    bm = re.match(r"(\d{2,3})\s*\(?([A-Z])?", a.get("bust") or "")
    meas = f"{bm.group(1)}{bm.group(2) or ''}-{a['waist']}-{a['hip']} cm" if bm and a.get("waist") and a.get("hip") else None
    return dict(name_ja=a.get("name"), name_kana=a.get("nameRuby"), height=f"{a['height']}cm" if a.get("height") else None,
                measurements=meas, photo=a.get("imageUrl"), fanza_id=str(a.get("id")))


def download_photo(url, referer=None):
    """Minnano photos need a Referer from the site (403 otherwise)."""
    return fetch(url, headers={"Referer": referer or MINNANO + "/"})

# ---------------------------------------------------------------- library people (JAV performers)
JAV_PEOPLE_COLS = [("name_ja", "TEXT"), ("name_kana", "TEXT"), ("fanza_actress_id", "TEXT"), ("minnano_id", "TEXT"), ("jav_fetched_at", "REAL")]
JAV_FILM_COLS = [("jav_label", "TEXT"), ("jav_series", "TEXT"), ("jav_genres", "TEXT")]


def migrate_people(c):
    have = {r[1] for r in c.execute("PRAGMA table_info(people)")}
    if not have: return
    for col, typ in JAV_PEOPLE_COLS:
        if col not in have: c.execute(f"ALTER TABLE people ADD COLUMN {col} {typ}")


def _follow(c, r):
    hops = 0
    while r is not None and r["merged_into"] and hops < 5:
        t = c.execute("SELECT * FROM people WHERE id=?", (r["merged_into"],)).fetchone()
        if not t: break
        r = t; hops += 1
    return r


def find_person(c, a, prof=None):
    """Library person for a JAV actress: FANZA actress id first, then the romaji name or an exact alias, then the Japanese name."""
    import db
    fid = (a or {}).get("fanza_id") or (prof or {}).get("fanza_id")
    if fid:
        r = c.execute("SELECT * FROM people WHERE fanza_actress_id=? ORDER BY merged_into IS NOT NULL, id LIMIT 1", (str(fid),)).fetchone()
        if r: return _follow(c, r)
    names = [n for n in ((a or {}).get("name"), (prof or {}).get("romaji")) if n]
    for n in names:
        r = c.execute("SELECT * FROM people WHERE name_norm=?", (db.fold(" ".join(n.split())),)).fetchone()
        if r and not (fid and r["fanza_actress_id"] and r["fanza_actress_id"] != str(fid)): return _follow(c, r)
    ks = {db.fold(" ".join(n.split())) for n in names}
    if ks:
        for r in c.execute("SELECT * FROM people WHERE aliases IS NOT NULL AND aliases LIKE '%' || ? || '%'", (names[0].split()[-1],)):
            try: als = json.loads(r["aliases"] or "[]")
            except ValueError: als = []
            if any(isinstance(x, str) and db.fold(" ".join(x.split())) in ks for x in als) and not (fid and r["fanza_actress_id"] and r["fanza_actress_id"] != str(fid)):
                return _follow(c, r)
    ja = (a or {}).get("name_ja") or (prof or {}).get("name_ja")
    if ja:
        r = c.execute("SELECT * FROM people WHERE name_ja=? ORDER BY merged_into IS NOT NULL, id LIMIT 1", (ja,)).fetchone()
        if r and not (fid and r["fanza_actress_id"] and r["fanza_actress_id"] != str(fid)): return _follow(c, r)
    return None


def merged_aliases(c, row, name, new):
    """Add-only alias merge (Kyle's rule: an alias may never make matching or Find Gallery harder): keeps every existing alias,
    adds multi-word romaji aliases that are not the person's own name and not another library person's name.
    -> (aliases list, skipped list)."""
    import db
    try: cur = [x for x in json.loads(row["aliases"] or "[]") if isinstance(x, str)] if row is not None else []
    except ValueError: cur = []
    have = {db.fold(" ".join(x.split())) for x in cur} | {db.fold(" ".join((name or "").split()))}
    out, skipped = list(cur), []
    for x in new:
        x = " ".join((x or "").split()); k = db.fold(x)
        if not x or k in have or len(x.split()) < 2 or not re.fullmatch(r"[A-Za-z][A-Za-z .'\-]+", x): continue
        o = c.execute("SELECT id FROM people WHERE name_norm=?", (k,)).fetchone()
        if o and (row is None or o[0] != row["id"]): skipped.append(x); continue  # another person already has this name
        out.append(x); have.add(k)
    return out, skipped


def profile_for(a, cache=None):
    """Minnano-AV profile for an actress (by Japanese name, checked against her FANZA id); FANZA's own profile when Minnano
    is unreachable or has no page. -> (profile dict or None, 'minnano'|'fanza'|None, note or None)."""
    key = a.get("fanza_id") or a.get("name_ja")
    if cache is not None and key in cache: return cache[key]
    out, note = (None, None, None), None
    try:
        p = minnano_profile(a.get("name_ja"), a.get("fanza_id")) if a.get("name_ja") else None
        if p: out = (p, "minnano", None)
    except MinnanoBlocked as e:
        note = str(e)
    except Exception as e:
        note = f"Minnano-AV: {type(e).__name__}"
    if not out[0] and a.get("fanza_id"):
        try:
            d = dmm_actress(a["fanza_id"])
            if d: out = (d, "fanza", note)
        except Exception:
            pass
    if not out[0]: out = (None, None, note)
    if cache is not None and key: cache[key] = out
    return out


def apply_actress(c, a, prof=None, src=None, photo_dir=None, allow_photo=True, save_photo=None):
    """Create/update the library person for a JAV actress. Hand-edited fields (edited_fields) and a hand-set photo are never
    replaced; gender/ethnicity are add-only; aliases are add-only (merged_aliases). Returns dict(id, name, skipped_aliases)."""
    import db
    migrate_people(c)
    prof = prof or {}
    row = find_person(c, a, prof)
    name = (row["name"] if row is not None else None) or a.get("name") or prof.get("romaji")
    if not name or has_jp(name):  # English/romaji name only; the Japanese name is stored in name_ja
        ja = a.get("name_ja") or prof.get("name_ja")
        en = english_name("actress", ja, [a.get("fanza_id")], kana=a.get("name_kana") or prof.get("name_kana"), person=True) if ja else None
        name = en if en and not has_jp(en) else (name if name and not has_jp(name) else None)
    if not name: return None
    if row is None:
        name = " ".join(name.split())
        if c.execute("SELECT 1 FROM people WHERE name_norm=?", (db.fold(name),)).fetchone() and (a.get("name_ja") or prof.get("name_ja")):
            name = f"{name} ({a.get('name_ja') or prof.get('name_ja')})"  # another actress already has this romaji name
        c.execute("INSERT INTO people(name, name_norm) VALUES(?,?)", (name, db.fold(name)))
        row = c.execute("SELECT * FROM people WHERE name_norm=?", (db.fold(name),)).fetchone()
    try: edited = set(json.loads(row["edited_fields"] or "[]"))
    except ValueError: edited = set()
    locked_photo = "photo" in edited or (row["photo_file"] or "").startswith("manual-")
    sets = dict(name_ja=a.get("name_ja") or prof.get("name_ja") or row["name_ja"], name_kana=a.get("name_kana") or prof.get("name_kana") or row["name_kana"],
                fanza_actress_id=str(a.get("fanza_id") or prof.get("fanza_id") or row["fanza_actress_id"] or "") or None,
                minnano_id=prof.get("minnano_id") or row["minnano_id"], jav_fetched_at=time.time())
    def put(k, v):
        if v not in (None, "") and k not in edited: sets[k] = v
    put("height", prof.get("height")); put("measurements", prof.get("measurements"))
    put("place", prof.get("place")); put("career", prof.get("career")); put("nationality", "Japanese")
    if prof.get("birthday") and "birthday" not in edited:
        sets["birthday"] = prof["birthday"]
        if prof["birthday"] != row["birthday"]: sets["birth_date_source"] = f"minnano-av {prof.get('minnano_id') or ''}".strip()
    if not row["gender"] and "gender" not in edited: sets["gender"] = "Female"
    if not row["ethnicity"] and "ethnicity" not in edited: sets.update(ethnicity="Asian", ethnicity_source="JAV actress (Japanese)")
    if not (row["bio"] or "").strip() and "bio" not in edited:
        bits = []
        if sets.get("name_ja"): bits.append(f"Japanese name: {sets['name_ja']}" + (f" ({sets['name_kana']})" if sets.get("name_kana") else "") + ".")
        d = prof.get("debut") or {}
        if d.get("title"): bits.append(f"AV debut: {d['title']}" + (f" ({d['date']})" if d.get("date") else "") + ".")
        if prof.get("agency"): bits.append(f"Agency: {prof['agency']}.")
        if bits: sets["bio"] = " ".join(bits)
    skipped = []
    if "aliases" not in edited:
        w = (prof.get("romaji") or a.get("name") or "").split()
        new = list(prof.get("aliases") or []) + ([f"{w[1]} {w[0]}"] if len(w) == 2 else [])
        if prof.get("romaji") and db.fold(prof["romaji"]) != db.fold(name): new.insert(0, prof["romaji"])
        if a.get("name") and db.fold(a["name"]) != db.fold(name): new.insert(0, a["name"])
        als, skipped = merged_aliases(c, row, name, new)
        try: cur = json.loads(row["aliases"] or "[]")
        except ValueError: cur = []
        if als != cur: sets["aliases"] = json.dumps(als) if als else None
    if "links" not in edited and prof.get("links"):
        try: links = json.loads(row["links_json"] or "{}") or {}
        except ValueError: links = {}
        have = {k.lower() for k in links} | {str(v).rstrip("/").lower() for v in links.values()}
        for k, v in prof["links"].items():
            if k.lower() not in have and v.rstrip("/").lower() not in have: links[k] = v
        sets["links_json"] = json.dumps(links)
    if row["source"] != "manual": sets["source"] = "jav"
    if allow_photo and not locked_photo and prof.get("photo"):
        if src == "minnano" and save_photo and photo_dir:
            try:
                data = download_photo(prof["photo"], prof.get("url"))
                if data and len(data) > 1000:
                    fn = f"jav-minnano-{prof.get('minnano_id') or row['id']}.jpg"
                    os.makedirs(photo_dir, exist_ok=True)
                    with open(os.path.join(photo_dir, fn + ".tmp"), "wb") as fh: fh.write(data)
                    os.replace(os.path.join(photo_dir, fn + ".tmp"), os.path.join(photo_dir, fn))
                    sets.update(photo_file=fn, image_url=prof["photo"], photo_orig=None)
            except Exception:
                pass
        elif not (row["image_url"] or row["photo_file"] or row["profile_path"]):
            sets["image_url"] = prof["photo"]  # FANZA's small actress photo, only when there is nothing better
    c.execute("UPDATE people SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE id=?", list(sets.values()) + [row["id"]])
    db._AG["key"] = None
    return dict(id=row["id"], name=row["name"], skipped_aliases=skipped)
