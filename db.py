"""Shared database layer for Film Tagger (used by app.py and smarttag.py)."""
import os, re, sqlite3, json, time, unicodedata, shutil

BASE = os.path.dirname(os.path.abspath(__file__))

def user_data_dir():
    """Library folder (films.db + posters/) kept outside the install tree so an update, reinstall, or install
    move never wipes custom posters or person photos. Override with FILMTAGGER_DATA. On Windows the default is
    %LOCALAPPDATA%\\Film Tagger Data; elsewhere (and for manual installs) it is <code>\\data when that exists."""
    env = os.environ.get("FILMTAGGER_DATA")
    if env: return os.path.abspath(env)
    la = os.environ.get("LOCALAPPDATA")
    if la: return os.path.join(la, "Film Tagger Data")
    return os.path.join(BASE, "data")

def _copy_library(src, dest):
    """Copy an existing library folder into dest (files only copied when missing). Never deletes or overwrites.
    films.db is copied last so a half-finished run is retried (missing films.db) on the next launch."""
    os.makedirs(dest, exist_ok=True)
    delayed = []
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        target_root = dest if rel == "." else os.path.join(dest, rel)
        os.makedirs(target_root, exist_ok=True)
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            s, t = os.path.join(root, name), os.path.join(target_root, name)
            if rel == "." and name.lower() == "films.db":
                delayed.append((s, t)); continue
            if not os.path.exists(t):
                shutil.copy2(s, t)
    for s, t in delayed:
        if not os.path.exists(t):
            shutil.copy2(s, t)

def migrate_library_if_needed():
    """One-time: if the library still lives under the install folder (BASE\\data) and the external user-data
    folder has no films.db yet, copy it there. Returns the destination path when a copy ran, else None."""
    la = os.environ.get("LOCALAPPDATA")
    if not la and not os.environ.get("FILMTAGGER_DATA"):
        return None
    dest = user_data_dir()
    src = os.path.join(BASE, "data")
    if not os.path.isfile(os.path.join(src, "films.db")):
        return None
    if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dest)):
        return None
    if os.path.isfile(os.path.join(dest, "films.db")):
        return None
    _copy_library(src, dest)
    if not os.path.isfile(os.path.join(dest, "films.db")):
        raise OSError(f"Library copy to {dest} did not produce films.db")
    return dest

def _default_db():
    """FILMTAGGER_DB wins. Else prefer the external user-data library (migrating from install\\data once),
    then legacy install\\data\\films.db, then films.db next to the code (manual / dev)."""
    try: migrate_library_if_needed()
    except OSError: pass
    external = os.path.join(user_data_dir(), "films.db")
    if os.path.exists(external): return external
    legacy = os.path.join(BASE, "data", "films.db")
    if os.path.exists(legacy): return legacy
    return os.path.join(BASE, "films.db")

DB_PATH = os.environ.get("FILMTAGGER_DB") or _default_db()  # FILMTAGGER_DB always wins
VIDEO_EXT = {".mkv", ".mp4", ".avi", ".mov", ".wmv", ".m4v", ".mpg", ".mpeg", ".ts", ".m2ts",
             ".webm", ".flv", ".vob", ".divx", ".ogv", ".3gp", ".rmvb", ".rm", ".asf", ".mts", ".iso"}
DEFAULT_CATEGORIES = ["Genre", "Content", "Themes", "Mood", "Setting", "Era", "Style", "People", "Other", "Kink", "Fetish"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS films(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, year INTEGER, director TEXT, cast_ TEXT,
  runtime INTEGER, plot TEXT, poster TEXT, rating INTEGER, watched INTEGER DEFAULT 0,
  notes TEXT, storage TEXT, tmdb_id INTEGER, missing INTEGER DEFAULT 0,
  added_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS files(
  id INTEGER PRIMARY KEY, film_id INTEGER REFERENCES films(id) ON DELETE CASCADE,
  path TEXT UNIQUE COLLATE NOCASE, size INTEGER, missing INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_files_film ON files(film_id);
CREATE TABLE IF NOT EXISTS categories(name TEXT PRIMARY KEY COLLATE NOCASE, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tags(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, category TEXT);
CREATE TABLE IF NOT EXISTS film_tags(
  film_id INTEGER REFERENCES films(id) ON DELETE CASCADE,
  tag_id INTEGER REFERENCES tags(id) ON DELETE CASCADE,
  source TEXT DEFAULT 'user', status TEXT DEFAULT 'approved', added_at REAL,
  PRIMARY KEY(film_id, tag_id));
CREATE INDEX IF NOT EXISTS ix_ft_tag ON film_tags(tag_id, status);
CREATE TABLE IF NOT EXISTS smart_queue(film_id INTEGER PRIMARY KEY REFERENCES films(id) ON DELETE CASCADE, added_at REAL);
CREATE TABLE IF NOT EXISTS aznude_queue(film_id INTEGER PRIMARY KEY REFERENCES films(id) ON DELETE CASCADE, added_at REAL);
CREATE TABLE IF NOT EXISTS saved_searches(id INTEGER PRIMARY KEY, name TEXT, query TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_films_title ON films(title COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS ix_films_year ON films(year);
CREATE TABLE IF NOT EXISTS sub_probe(path TEXT PRIMARY KEY COLLATE NOCASE, size INTEGER, mtime INTEGER, streams TEXT);
"""

PEOPLE_COLS = ["writers", "producers", "cinematographer", "composer"]
# role key -> films column holding a comma-separated list of names
PEOPLE_ROLES = {"director": "director", "cast": "cast_", "writer": "writers", "producer": "producers",
                "cinematographer": "cinematographer", "composer": "composer"}

def norm_person(s):
    return " ".join((s or "").split()).casefold()

import unicodedata
def fold(s):
    """Accent- and case-insensitive form: 'Les Démons' -> 'les demons'."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()

def title_match(title, original, alts, word):
    """1 if `word` (accent/case-insensitive) occurs in the title, original title or alternative titles."""
    w = fold(word)
    if not w: return 0
    return 1 if any(w in fold(x) for x in (title, original, alts) if x) else 0

def fold_in(field, word):
    """1 if `word` occurs (accent/case-insensitive) anywhere in `field`."""
    w = fold(word)
    return 1 if w and field and w in fold(field) else 0

def person_in(field, name):
    """1 if `name` exactly equals (case/whitespace-insensitive) one comma-separated entry of `field`."""
    if not field or not name: return 0
    n = norm_person(name)
    return 1 if any(norm_person(x) == n for x in field.split(",")) else 0

# ---------- performer aliases: people.name + people.aliases (+ merges) form one identity ----------
ALIAS_SEP = "\x1f"
_AG = {"key": None, "groups": {}}

def _alias_ok(a):
    """Aliases used to link credits: at least two words (single first names like 'Anna' would match strangers)."""
    return isinstance(a, str) and len(a.split()) >= 2

BATCH_GEN = [0]  # bumped at the start of every outer batch: per-batch memos (people.adult_film_ids) key on it
_BATCH = [0]  # > 0 inside batch_cache(): cached alias groups / known performers are reused without re-checking the tables

class batch_cache:
    """with db.batch_cache(): ... - read-only loops over many films (birth-date queue, export-queue) check the alias /
    known-performer caches once instead of once per name (each check scans the people table)."""
    def __enter__(self):
        if not _BATCH[0]: _AG["batch_ok"] = False; _KP["batch_ok"] = False; BATCH_GEN[0] += 1  # checked once more at the start of every batch
        _BATCH[0] += 1; return self
    def __exit__(self, *a): _BATCH[0] -= 1

def alias_groups(c):
    """fold(name) -> sorted list of every name of that person (name, multi-word aliases, merged people). Cached."""
    if _BATCH[0] and _AG.get("key") is not None and _AG.get("batch_ok"): return _AG["groups"]
    try:
        cols = {r[1] for r in c.execute("PRAGMA table_info(people)")}
        if "aliases" not in cols: return {}
        mi = "merged_into" if "merged_into" in cols else "NULL"
        key = tuple(c.execute(f"SELECT COUNT(*), MAX(id), SUM(LENGTH(COALESCE(aliases,''))), SUM(COALESCE({mi},0)) FROM people").fetchone())
        if _AG["key"] == key:
            _AG["batch_ok"] = bool(_BATCH[0]); return _AG["groups"]
        rows = c.execute(f"SELECT id, name, aliases, {mi} FROM people WHERE aliases IS NOT NULL OR {mi} IS NOT NULL").fetchall()
        extra = {}
        if any(r[3] for r in rows):
            ids = {r[3] for r in rows if r[3]}
            extra = {r[0]: r[1] for r in c.execute(f"SELECT id, name FROM people WHERE id IN ({','.join('?' * len(ids))})", list(ids))}
    except Exception:
        return {}
    parent, disp = {}, {}
    def find(x):
        while parent.setdefault(x, x) != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def node(n):
        n = " ".join(n.split()); k = fold(n); disp.setdefault(k, n); find(k); return k
    for pid, name, als, into in rows:
        if not name: continue
        a = node(name)
        try: lst = json.loads(als or "[]")
        except Exception: lst = []
        for x in lst:
            if _alias_ok(x): parent[find(node(x))] = find(a)
        if into and extra.get(into): parent[find(a)] = find(node(extra[into]))
    members = {}
    for k in parent: members.setdefault(find(k), []).append(k)
    groups = {}
    for ks in members.values():
        if len(ks) < 2: continue
        names = sorted({disp[k] for k in ks}, key=fold)
        for k in ks: groups[k] = names
    _AG.update(key=key, groups=groups, batch_ok=bool(_BATCH[0]))
    return groups

def expand_person(c, name):
    """Every name the person `name` is known by (itself first)."""
    n = " ".join((name or "").split())
    g = alias_groups(c).get(fold(n))
    return [n] + [x for x in g if fold(x) != fold(n)] if g else [n]

def search_alias_names(c, text):
    """Names of every aliased person where some name/alias contains all words of `text` (accent/case-insensitive)."""
    ws = fold(text).split()
    if not ws or len("".join(ws)) < 3: return []
    out = []
    for k, names in alias_groups(c).items():
        if all(w in k for w in ws): out += names
    return sorted(set(out), key=fold)

def alias_nrm_map(c):
    """For ThePornDB matching: alnum-lowercase name -> alnum-lowercase other names of the same person."""
    nr = lambda s: re.sub(r"[^a-z0-9]", "", fold(s))
    m = {}
    for names in alias_groups(c).values():
        ns = {nr(x) for x in names if nr(x)}
        for x in ns: m[x] = ns - {x}
    return m

def person_in_any(field, names):
    """1 if any comma-separated entry of `field` equals any of the ALIAS_SEP-joined `names`."""
    if not field or not names: return 0
    want = {norm_person(x) for x in names.split(ALIAS_SEP)}
    return 1 if any(norm_person(x) in want for x in field.split(",")) else 0

# ---------- studio aliases: hidden spellings (e.g. 'angels.love') -> one main name ('Angels Love') ----------
def studio_key(s):
    """Case-, accent- and punctuation-insensitive studio key: 'angels.love' == 'Angels Love' == 'ANGELS-LOVE'."""
    return re.sub(r"[^0-9a-z]", "", fold(s or ""))

_SA = {"key": None, "map": {}}

def studio_alias_map(c=None):
    """studio_key(alias) -> canonical name. Cached; reloaded when the table changes."""
    own = c is None
    if own: c = connect()
    try:
        try: key = tuple(c.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(alias_key)+LENGTH(canonical)),0) FROM studio_aliases").fetchone())
        except sqlite3.Error: return {}
        if _SA["key"] != key:
            _SA.update(key=key, map={r[0]: r[1] for r in c.execute("SELECT alias_key, canonical FROM studio_aliases")})
        return _SA["map"]
    finally:
        if own: c.close()

def canon_studio(v, c=None):
    """Map every entry of a comma-separated studio value to its main name (unknown names unchanged)."""
    if not v or not isinstance(v, str): return v
    m = studio_alias_map(c)
    if not m: return v
    parts = [x for x in v.split(",") if x.strip()]
    if not any(studio_key(x) in m for x in parts): return v  # no alias involved: leave the value exactly as it is
    out = [m.get(studio_key(x), x.strip()) for x in parts]
    return ", ".join(dict.fromkeys(out)) or None

def studio_names(name, c=None):
    """A studio's main name followed by all its aliases (for search and ThePornDB matching)."""
    m = studio_alias_map(c); k = studio_key(name)
    main = m.get(k, name.strip() if name else name)
    mk = studio_key(main)
    rows = [main]
    if c is None: c2 = connect()
    else: c2 = c
    try: rows += [r[0] for r in c2.execute("SELECT alias FROM studio_aliases WHERE canonical=? OR alias_key=?", (main, mk))]
    except sqlite3.Error: pass
    finally:
        if c is None: c2.close()
    return list(dict.fromkeys(x for x in rows if x))

def studio_key_in(value, keys):
    """True when any entry of a comma-separated studio value has one of the '|'-joined studio keys."""
    ks = set((keys or "").split("|")) - {""}
    return 1 if value and any(studio_key(x) in ks for x in value.split(",")) else 0

def folder_studio(path, roots):
    """The <Studio> folder name of <scene root>/<Studio>/... (None for root-level files and '_' folders)."""
    for r in roots:
        if under(path, r):
            parts = re.split(r"[\\/]", path[len(r.rstrip("\\/")) + 1:])
            if len(parts) > 1 and parts[0] and not parts[0].startswith("_"): return parts[0]
    return None

def path_studio_key(path, roots):
    """studio_key of a file's <Studio> folder under any of the '|'-joined scene roots ('' if none)."""
    f = folder_studio(path or "", [r for r in (roots or "").split("|") if r])
    return studio_key(f) if f else ""

def fill_folder_studios(c):
    """Add-only: scenes with a blank studio get it from their <scene root>/<Studio> folder (hand-edited studios untouched)."""
    roots = scene_roots(c); n = 0
    if not roots: return 0
    for fid, path, ef in c.execute("""SELECT f.id, fi.path, f.edited_fields FROM films f JOIN files fi ON fi.film_id=f.id
                                      WHERE f.kind='scene' AND COALESCE(TRIM(f.studio),'')='' ORDER BY fi.id""").fetchall():
        if ef and "studio" in ef: continue
        st = folder_studio(path, roots)
        if st and c.execute("UPDATE films SET studio=?, updated_at=? WHERE id=? AND COALESCE(TRIM(studio),'')=''",
                            (canon_studio(st, c), time.time(), fid)).rowcount: n += 1
    c.commit(); return n

def studio_alias_search(text, c=None):
    """Main names of studios with an alias whose key contains the search text's key (e.g. 'angels.love')."""
    k = studio_key(text)
    if len(k) < 3: return []
    return sorted({main for ak, main in studio_alias_map(c).items() if k in ak or k in studio_key(main)}, key=fold)

def add_studio_alias(c, alias, canonical, apply=True):
    """Make `alias` a hidden spelling of `canonical`; optionally rewrite existing films. Returns films updated."""
    import time as _t
    alias, canonical = " ".join((alias or "").split()), " ".join((canonical or "").split())
    ak, ck = studio_key(alias), studio_key(canonical)
    if not ak or not ck: raise ValueError("Both names are required")
    if alias == canonical: raise ValueError("Those are the same studio name")
    if ak != ck: c.execute("DELETE FROM studio_aliases WHERE alias_key=?", (ck,))  # the new main name is no longer an alias
    c.execute("UPDATE studio_aliases SET canonical=? WHERE canonical=? OR alias_key IN (SELECT alias_key FROM studio_aliases WHERE canonical=?)", (canonical, alias, alias))
    c.execute("INSERT OR REPLACE INTO studio_aliases(alias_key, alias, canonical) VALUES(?,?,?)", (ak, alias, canonical))
    _SA["key"] = None
    n = 0
    if apply:
        now = _t.time()  # numeric, like every other updated_at
        for fid, st in c.execute("SELECT id, studio FROM films WHERE studio IS NOT NULL AND studio<>''").fetchall():
            new = canon_studio(st, c)
            if new != st:
                c.execute("UPDATE films SET studio=?, updated_at=? WHERE id=?", (new, now, fid)); n += 1
    c.commit()
    return n

def remove_studio_alias(c, alias):
    """Forget a studio alias (films keep their current main name)."""
    c.execute("DELETE FROM studio_aliases WHERE alias_key=?", (studio_key(alias),)); c.commit(); _SA["key"] = None

# ---------- learned ViperGirls rules (Find Gallery): learned only from thread URLs Kyle pastes by hand ----------
VG_SCHEMA = ("CREATE TABLE IF NOT EXISTS vg_learned(studio_key TEXT PRIMARY KEY, studio TEXT, prefix TEXT, prefix_label TEXT, "
             "names_in_title INTEGER, notes TEXT, source_url TEXT, created REAL)")

def vg_learned_list(c):
    c.execute(VG_SCHEMA)
    return [dict(r) for r in c.execute("SELECT * FROM vg_learned ORDER BY studio COLLATE NOCASE")]

def vg_learned_get(c, names):
    """The learned rule for a studio (any of its names/aliases, case and punctuation ignored), or None."""
    c.execute(VG_SCHEMA)
    for n in names or []:
        k = studio_key(n)
        if not k: continue
        r = c.execute("SELECT * FROM vg_learned WHERE studio_key=?", (k,)).fetchone()
        if r: return dict(r)
    return None

def vg_learned_set(c, studio, prefix, prefix_label, names_in_title, notes, source_url):
    """Store (replace) the rule for `studio`: the latest hand-pasted URL always wins."""
    import time as _t
    k = studio_key(studio)
    if not k: raise ValueError("studio required")
    c.execute(VG_SCHEMA)
    c.execute("INSERT OR REPLACE INTO vg_learned(studio_key, studio, prefix, prefix_label, names_in_title, notes, source_url, created) "
              "VALUES(?,?,?,?,?,?,?,?)", (k, " ".join(studio.split()), prefix, prefix_label,
                                          None if names_in_title is None else int(bool(names_in_title)), notes, source_url, _t.time()))
    c.commit()

def vg_learned_delete(c, key):
    c.execute(VG_SCHEMA); n = c.execute("DELETE FROM vg_learned WHERE studio_key=?", (studio_key(key),)).rowcount; c.commit(); return n

# ---------- related studios: Kyle-defined 'sub-label of' links (e.g. 'Out of the Family' -> "Devil's Film") ----------
def _links_table(c):
    c.execute("CREATE TABLE IF NOT EXISTS studio_links(child_key TEXT PRIMARY KEY, child TEXT NOT NULL, parent TEXT NOT NULL)")

def studio_links(c=None):
    own = c is None
    if own: c = connect()
    try:
        _links_table(c)
        return [dict(child=r[0], parent=r[1]) for r in c.execute("SELECT child, parent FROM studio_links ORDER BY parent COLLATE NOCASE, child COLLATE NOCASE")]
    finally:
        if own: c.close()

def related_studios(name, c=None):
    """Studios linked to `name` as sub-label or parent (one level each way), for ThePornDB matching only."""
    if not name: return []
    keys = {studio_key(n) for n in studio_names(name, c)}
    out = []
    for l in studio_links(c):
        if studio_key(l["parent"]) in keys: out.append(l["child"])
        if studio_key(l["child"]) in keys: out.append(l["parent"])
    return list(dict.fromkeys(out))

def add_studio_link(c, child, parent):
    child, parent = " ".join((child or "").split()), " ".join((parent or "").split())
    if not studio_key(child) or not studio_key(parent): raise ValueError("Both studio names are required")
    if studio_key(child) == studio_key(parent): raise ValueError("Those are the same studio")
    _links_table(c)
    c.execute("INSERT OR REPLACE INTO studio_links(child_key, child, parent) VALUES(?,?,?)", (studio_key(child), child, parent)); c.commit()

def remove_studio_link(c, child):
    _links_table(c); c.execute("DELETE FROM studio_links WHERE child_key=?", (studio_key(child),)); c.commit()

def tag_norm(s):
    """Spelling-tolerant tag key: casefold, strip accents, drop spaces/hyphens/underscores, and drop one trailing
    's' when at least 4 chars remain. 'Cum play' == 'cumplay' == 'Cum-Play'; 'Cumshots' == 'Cumshot';
    'Ass' stays 'ass'. Other punctuation is kept, so 'Cum (Kink)' != 'Cum'."""
    k = re.sub(r"[\s\-_]+", "", fold(s or ""))
    return k[:-1] if k.endswith("s") and len(k) - 1 >= 4 else k

def fold_key(s):
    """Sort key: strip diacritics (NFKD) and casefold, so 'Élan' sorts with E, not after Z."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()

def fold_collate(a, b):
    ka, kb = fold_key(a), fold_key(b)
    return (ka > kb) - (ka < kb) or (a > b) - (a < b)

_READY = set()  # DB paths whose schema/migrations already ran in this process (they only need to run once)

def _functions(c):
    import subtitles as _subs
    c.create_collation("FOLD", fold_collate)
    for name, n, fn in (("tag_norm", 1, tag_norm), ("title_match", 4, title_match), ("person_in", 2, person_in),
                        ("person_in_any", 2, person_in_any), ("fold_in", 2, fold_in), ("studio_key_in", 2, studio_key_in),
                        ("path_studio_key", 2, path_studio_key), ("sub_lang_in", 2, _subs.lang_in)):
        c.create_function(name, n, fn, deterministic=True)

def connect():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    key = os.path.abspath(DB_PATH)
    if key in _READY and os.path.exists(DB_PATH):  # fast path: no schema script / migrations (which can wait on write locks)
        _functions(c); c.execute("PRAGMA foreign_keys=ON"); return c
    c.create_collation("FOLD", fold_collate)
    c.create_function("tag_norm", 1, tag_norm, deterministic=True)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS excluded(id INTEGER PRIMARY KEY, path TEXT, size INTEGER, oshash TEXT, title TEXT, kind TEXT, removed_at REAL)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_excluded_size ON excluded(size)")
    fcols = {r[1] for r in c.execute("PRAGMA table_info(files)")}
    if "oshash" not in fcols: c.execute("ALTER TABLE files ADD COLUMN oshash TEXT")  # fingerprint, for relinking files renamed/moved outside the app
    c.execute("CREATE INDEX IF NOT EXISTS ix_files_size ON files(size)")
    xcols = {r[1] for r in c.execute("PRAGMA table_info(excluded)")}
    for col in ("studio", "cast_", "release_date"):  # shown and sorted in Settings > Removed items
        if col not in xcols: c.execute(f"ALTER TABLE excluded ADD COLUMN {col} TEXT")
    cols = {r[1] for r in c.execute("PRAGMA table_info(films)")}
    if "edited_fields" not in cols: c.execute("ALTER TABLE films ADD COLUMN edited_fields TEXT")
    if "tmdb_status" not in cols: c.execute("ALTER TABLE films ADD COLUMN tmdb_status TEXT")
    if "mpaa" not in cols: c.execute("ALTER TABLE films ADD COLUMN mpaa TEXT")
    if "mpaa_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN mpaa_checked INTEGER")
    for col in ("original_title", "alt_titles", "user_akas"):  # nullable; existing rows untouched
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} TEXT")
    c.create_function("title_match", 4, title_match, deterministic=True)
    if "custom_poster" not in cols: c.execute("ALTER TABLE films ADD COLUMN custom_poster TEXT")  # user art; TMDB never touches it
    if "favorite" not in cols: c.execute("ALTER TABLE films ADD COLUMN favorite INTEGER DEFAULT 0")  # heart on a film/scene card; only the heart toggle changes it
    if "favorite_at" not in cols: c.execute("ALTER TABLE films ADD COLUMN favorite_at REAL")
    c.execute("CREATE INDEX IF NOT EXISTS ix_films_favorite ON films(favorite) WHERE favorite=1")
    for col, typ in (("poster_focus_x", "REAL"), ("poster_focus_src", "TEXT"), ("poster_focus_method", "TEXT"), ("poster_wide", "TEXT")):  # smart crop of wide scene covers
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} {typ}")
    for col in PEOPLE_COLS:  # extra crew roles (nullable; existing rows untouched)
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} TEXT")
    c.create_function("person_in", 2, person_in, deterministic=True)
    c.create_function("person_in_any", 2, person_in_any, deterministic=True)
    c.create_function("fold_in", 2, fold_in, deterministic=True)
    c.create_function("studio_key_in", 2, studio_key_in, deterministic=True)
    c.create_function("path_studio_key", 2, path_studio_key, deterministic=True)
    if "country" not in cols: c.execute("ALTER TABLE films ADD COLUMN country TEXT")  # comma-separated country names
    if "country_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN country_checked INTEGER")  # backfill tried
    if "studio" not in cols: c.execute("ALTER TABLE films ADD COLUMN studio TEXT")  # comma-separated production company names
    if "studio_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN studio_checked INTEGER")  # backfill tried
    if "gallery_path" not in cols: c.execute("ALTER TABLE films ADD COLUMN gallery_path TEXT")  # scene photo gallery folder (gallery.py)
    if "gallery_count" not in cols: c.execute("ALTER TABLE films ADD COLUMN gallery_count INTEGER")
    c.execute("CREATE TABLE IF NOT EXISTS studio_aliases(alias_key TEXT PRIMARY KEY, alias TEXT NOT NULL, canonical TEXT NOT NULL)")  # hidden studio spellings
    c.execute(VG_SCHEMA)  # learned ViperGirls rules (Find Gallery)
    for col, typ in (("resolution", "TEXT"), ("res_width", "INTEGER"), ("res_height", "INTEGER"), ("res_checked", "INTEGER")):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} {typ}")  # nullable; existing rows untouched
    if "primary_genre" not in cols: c.execute("ALTER TABLE films ADD COLUMN primary_genre TEXT")  # single main genre; hand edits protected
    for col, typ in (("aznude_status", "TEXT"), ("aznude_checked", "REAL"), ("aznude_url", "TEXT"), ("aznude_note", "TEXT")):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} {typ}")  # AZNude Status; NULL status = Unchecked
    if "tmdb_genres" not in cols: c.execute("ALTER TABLE films ADD COLUMN tmdb_genres TEXT")  # JSON list of TMDB genre names, in TMDB order
    # Subtitles: text summary, manual-override flag (scans never overwrite while set), last-detected marker
    for col, typ in (("subtitles", "TEXT"), ("subs_manual", "INTEGER DEFAULT 0"), ("subs_checked", "REAL")):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} {typ}")  # existing rows untouched (NULL/0)
    # Scenes libraries: kind='scene' rows never use TMDB; release_date YYYY-MM-DD; tpdb_id = ThePornDB scene id
    if "tpdb_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN tpdb_checked REAL")
    if "rename_pending" not in cols: c.execute("ALTER TABLE films ADD COLUMN rename_pending INTEGER DEFAULT 0")  # matched by the scan, file not auto-renamed
    for col in ("kind", "release_date", "tpdb_id"):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} TEXT")
    # JAV releases (jav.py; tpdb_id = 'jav:<CODE>'): label, series, and the source's genre lists (JSON)
    for col in ("jav_label", "jav_series", "jav_genres"):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} TEXT")
    # Cast character names (TMDB cast[].character / NFO <actor><role>); JSON {actor name: character}
    if "cast_roles" not in cols: c.execute("ALTER TABLE films ADD COLUMN cast_roles TEXT")
    if "cast_roles_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN cast_roles_checked INTEGER")  # backfill tried
    if "cast_full_checked" not in cols: c.execute("ALTER TABLE films ADD COLUMN cast_full_checked INTEGER")  # full TMDB credits cast stored
    for col, typ in (("mc_slug", "TEXT"), ("mc_metascore", "INTEGER"), ("mc_critic_count", "INTEGER"),
                     ("mc_user_score", "REAL"), ("mc_user_count", "INTEGER"), ("mc_fetched_at", "REAL"),
                     ("mc_match_ver", "INTEGER")):
        if col not in cols: c.execute(f"ALTER TABLE films ADD COLUMN {col} {typ}")  # Metacritic scores; cached ~30 days
    if "imdb_id" not in cols: c.execute("ALTER TABLE films ADD COLUMN imdb_id TEXT")  # tt…; from TMDB or an applied IMDb year fix
    if "tmdb_kind" not in cols: c.execute("ALTER TABLE films ADD COLUMN tmdb_kind TEXT")  # "movie" or "tv"; which TMDB endpoint later fetches should use
    import subtitles as _subs
    c.create_function("sub_lang_in", 2, _subs.lang_in, deterministic=True)
    if not c.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
        c.executemany("INSERT OR IGNORE INTO categories(name,sort) VALUES(?,?)",
                      [(n, i) for i, n in enumerate(DEFAULT_CATEGORIES)])
        c.commit()
    _READY.add(key)
    return c

def get_setting(c, k, default=None):
    r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
    return json.loads(r[0]) if r else default

def set_setting(c, k, v):
    c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v)))

# ---------- filename guessing ----------
JUNK = re.compile(r"\b(2160p|1080p|720p|480p|4k|uhd|hdr|bluray|blu-ray|brrip|bdrip|dvdrip|dvd|webrip|web-dl|web|hdtv|x264|x265|h264|h265|hevc|xvid|divx|aac|ac3|dts|remux|proper|repack|extended|unrated|directors cut|criterion|yify|rarbg)\b.*$", re.I)
GENERIC = re.compile(r"^(movie|film|video|main|title\d*|vts_\d+_\d+|disc\d*|cd\d+|feature|sample)$", re.I)

def guess_title_year(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    d = os.path.dirname(path)
    while os.path.basename(d).upper() in ("VIDEO_TS", "BDMV", "STREAM", "SUBS", "EXTRAS", "FEATURETTES") and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    parent = os.path.basename(d)
    cands = [stem, parent] if not (GENERIC.match(stem.strip()) or os.path.basename(os.path.dirname(path)).upper() == "VIDEO_TS") else [parent, stem]
    for name in cands:
        s = re.sub(r"[._]+", " ", name)
        s = re.sub(r"\[((?:19|20)\d\d)\]", r" \1 ", s); s = re.sub(r"\[[^\]]*\]", " ", s)
        year = None
        m = None
        for m_ in re.finditer(r"(?:^|[\s(\-])((?:19|20)\d\d)(?=$|[\s)\-])", s):
            m = m_
        if m and m.start(1) > 0:
            year = int(m.group(1)); s = s[:m.start(1)]
        s = JUNK.sub("", s)
        s = re.sub(r"[\s(\-]+$", "", re.sub(r"\s+", " ", s)).strip(" -()")
        if s and not GENERIC.match(s):
            if year is None and name is cands[0] and len(cands) > 1:
                # try year from the parent folder if it names the same film
                p = re.sub(r"[._]+", " ", cands[1]); pm = re.search(r"\b((?:19|20)\d\d)\b", p)
                if pm and s.lower() in p.lower(): year = int(pm.group(1))
            return s, year
    return stem, None

# ---------- removed items: never re-added by scans (files are not touched) ----------
def file_hash(p):
    try:
        import tpdb
        return tpdb.oshash(p)
    except Exception: return None

def exclude_film(c, fid):
    """Remember a film's files before it is removed from the library, so later scans skip them (also after a rename/move)."""
    f = c.execute("SELECT title, kind, studio, cast_, release_date FROM films WHERE id=?", (fid,)).fetchone()
    if not f: return 0
    n = 0
    for x in c.execute("SELECT path, size FROM files WHERE film_id=?", (fid,)).fetchall():
        size = x["size"]
        try: size = os.path.getsize(x["path"])
        except OSError: pass
        c.execute("INSERT INTO excluded(path,size,oshash,title,kind,removed_at,studio,cast_,release_date) VALUES(?,?,?,?,?,?,?,?,?)",
                  (x["path"], size, file_hash(x["path"]) if os.path.exists(x["path"]) else None, f["title"], f["kind"], time.time(),
                   f["studio"], f["cast_"], f["release_date"])); n += 1
    c.execute("DELETE FROM files WHERE film_id=?", (fid,))
    c.execute("DELETE FROM films WHERE id=?", (fid,))
    return n

def is_excluded(c, p, size):
    """Same path, same file name + size (moved), or same size + OpenSubtitles hash (renamed or moved copy)."""
    # same path only counts when it is still the same file: a different copy (e.g. a 1080p replacement saved
    # under the old 720p name) has another size and must be added, not skipped
    for xs, xh in c.execute("SELECT size, oshash FROM excluded WHERE path=? COLLATE NOCASE", (p,)).fetchall():
        if not size or not xs or xs == size or (xh and file_hash(p) == xh): return True
    if size:
        rows = c.execute("SELECT path, oshash FROM excluded WHERE size=?", (size,)).fetchall()
        name = os.path.basename(p).lower()
        if any(os.path.basename((r[0] or "").replace("\\", "/")).lower() == name for r in rows): return True  # moved: same file name + size
        hs = [r[1] for r in rows if r[1]]
        if hs and file_hash(p) in hs: return True
    return False

# ---------- scanning (read-only) ----------
def scene_roots(c):
    return [r.rstrip("\\/") for r in (get_setting(c, "scene_roots", []) or []) if r and r.strip()]

def same_drive(a, b):
    """True when both paths are on the same drive/share (moves never cross drives)."""
    da, dbb = os.path.splitdrive(os.path.abspath(a))[0], os.path.splitdrive(os.path.abspath(b))[0]
    return os.path.normcase(da) == os.path.normcase(dbb)

def lib_prefixes(c, lib):
    """A library filter value -> path prefixes. All scene roots form ONE library: picking any scene root (or a
    studio folder under one) matches the same place under every scene root."""
    lib = (lib or "").strip().rstrip("\\/")
    if not lib: return []
    for sr in scene_roots(c):
        if os.path.normcase(lib) == os.path.normcase(sr): return scene_roots(c)
        if under(lib, sr):
            rel = lib[len(sr) + 1:]
            return [r + ("\\" if "\\" in r or re.match(r"^[A-Za-z]:", r) else "/") + rel for r in scene_roots(c)]
    return [lib]

def under(path, root):
    p, r = os.path.normcase(path), os.path.normcase(root.rstrip("\\/"))
    return p.startswith(r) and len(p) > len(r) and p[len(r)] in "\\/"

_KP = {"key": None, "kp": None}

def known_performers(c):
    """tpdb.KnownPerformers for splitting scene file names: performers credited on ThePornDB-matched scenes, hand-edited
    scene casts and adult films, people with a ThePornDB profile, their multi-word aliases and merged names (-> the
    main name). Title words come from matched scene titles and film titles. Cached until people or matched scenes change."""
    import tpdb
    if _BATCH[0] and _KP.get("batch_ok") and _KP["kp"] is not None: return _KP["kp"]
    try:
        key = tuple(c.execute("SELECT COUNT(*), MAX(id), SUM(LENGTH(COALESCE(aliases,''))), SUM(COALESCE(merged_into,0)) FROM people").fetchone()) + \
              tuple(c.execute("SELECT COUNT(*), MAX(updated_at) FROM films WHERE kind='scene' AND COALESCE(tpdb_id,'')<>''").fetchone())
    except sqlite3.Error: return tpdb.KnownPerformers()
    _KP["batch_ok"] = bool(_BATCH[0])
    if _KP["key"] == key: return _KP["kp"]
    names, vocab = {}, set()
    for r in c.execute("SELECT cast_, title, kind, tpdb_id, edited_fields, primary_genre FROM films WHERE (kind='scene' AND (COALESCE(tpdb_id,'')<>'' "
                       "OR edited_fields LIKE '%cast_%')) OR (COALESCE(kind,'')<>'scene' AND primary_genre IN ('Hardcore','Softcore'))"):
        for n in (r["cast_"] or "").split(","):
            n = " ".join(n.split())
            if 2 <= len(n.split()) <= 4 and not re.search(r"\d", n): names.setdefault(fold(n), n)
        if r["kind"] == "scene" and r["tpdb_id"]: vocab |= {w.lower() for w in re.findall(r"[A-Za-z']+", r["title"] or "")}
    for (t,) in c.execute("SELECT title FROM films WHERE COALESCE(kind,'')<>'scene'"):  # film titles: everyday title words
        vocab |= {w.lower() for w in re.findall(r"[A-Za-z']+", t or "")}
    for r in c.execute("SELECT name FROM people WHERE tpdb_performer_id IS NOT NULL AND merged_into IS NULL"):
        n = " ".join(r[0].split())
        if len(n.split()) >= 2: names.setdefault(fold(n), n)
    aliases = {}
    for r in c.execute("SELECT p.name, p.aliases, p.merged_into, t.name AS main FROM people p LEFT JOIN people t ON t.id=p.merged_into "
                       "WHERE p.aliases IS NOT NULL OR p.merged_into IS NOT NULL"):
        main = " ".join((r["main"] or r["name"]).split())
        if fold(main) not in names and fold(r["name"]) not in names: continue
        if r["main"]: aliases[r["name"]] = main
        try: al = json.loads(r["aliases"] or "[]")
        except ValueError: al = []
        for a in al if isinstance(al, list) else []:
            if isinstance(a, str) and len(a.split()) >= 2 and not re.search(r"\d", a): aliases[a] = main
    kp = tpdb.KnownPerformers(list(names.values()), aliases, title_vocab=vocab)
    _KP.update(key=key, kp=kp)
    return kp

def new_scene(c, p, size, root, now):
    """Insert a scene found in a scenes library, prefilled from its filename (studio/date/performers/title)."""
    import tpdb
    n = tpdb.parse_name(p, known_performers(c))  # only names already known: never the whole title as a person
    t = tpdb.default_title(n) or os.path.splitext(os.path.basename(p))[0]
    cur = c.execute("INSERT INTO films(title,year,release_date,studio,cast_,storage,kind,primary_genre,added_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (t, int(n["date"][:4]) if n["date"] else None, n["date"], canon_studio(n["studio"] or folder_studio(p, scene_roots(c)), c), ", ".join(n["performers"]) or None,
                     os.path.splitdrive(p)[0] or root, "scene", "Hardcore", now, now))
    c.execute("INSERT INTO files(film_id,path,size) VALUES(?,?,?)", (cur.lastrowid, p, size))
    return cur.lastrowid

QUOTE_PAIRS = {'"': '"', "\u201c": "\u201d", "\u201e": "\u201c", "'": "'", "\u2018": "\u2019", "\u00ab": "\u00bb"}

def strip_title_quotes(t):
    """Remove double quotation marks (straight, curly, guillemets) anywhere in a title; apostrophes are kept."""
    if not t: return t
    s = re.sub(r'["\u201c\u201d\u201e\u00ab\u00bb]', '', t)
    return re.sub(r'\s{2,}', ' ', s).strip()

def is_gallery_dir(name):
    import gallery
    return gallery.is_gallery_dir(name)

def _root_of(p, roots):
    return next((r for r in roots if under(p, r.rstrip("\\/"))), None)

def relink(c, p, size, h, roots, sroots, seen):
    """A file found by the scan that is not in the library: is it an existing item's file renamed/moved outside the app?
    Candidates: files rows with the same size whose path is gone from disk (and not seen in this scan). With a stored
    fingerprint it must equal this file's; without one (rows from before fingerprints were stored) only when it is the
    sole same-size candidate overall, under the same library root, with the same extension and the same kind (scene or
    not). Exactly one candidate must qualify, else None (added as new like before). Returns the files row id or None."""
    if not size: return None
    cands = [r for r in c.execute("SELECT x.id, x.path, x.oshash, f.kind FROM files x JOIN films f ON f.id=x.film_id WHERE x.size=?", (size,))
             if os.path.normcase(r["path"]) not in seen and not os.path.exists(r["path"])
             and _root_of(r["path"], roots) and os.path.isdir(_root_of(r["path"], roots))]  # its library is reachable (not an unplugged drive)
    if not cands: return None
    ok = [r for r in cands if r["oshash"] and h and r["oshash"] == h]
    if not ok and len(cands) == 1 and not cands[0]["oshash"]:
        o = cands[0]; scene = any(under(p, sr) for sr in sroots)
        same_root = _root_of(p, roots) and _root_of(o["path"], roots) == _root_of(p, roots)
        if (same_root and os.path.splitext(o["path"])[1].lower() == os.path.splitext(p)[1].lower()
                and (o["kind"] == "scene") == scene):
            ok = [o]
    return ok[0]["id"] if len(ok) == 1 else None

def _scan_roots(roots, sroots):
    """Film libraries plus scene libraries. Trailing slashes and duplicate spellings are ignored."""
    out, seen = [], set()
    for r in list(roots or []) + list(sroots or []):
        r = (r or "").strip().rstrip("\\/")
        if not r: continue
        k = os.path.normcase(os.path.normpath(r))
        if k in seen: continue
        seen.add(k); out.append(r)
    return out

def _auto_film_title(path, title):
    """True when a title is blank or still the automatic film guess (folder name, or the text before the year)."""
    title = (title or "").strip()
    if not title: return True
    guessed, _ = guess_title_year(path)
    parent = os.path.basename(os.path.dirname(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    return title in (guessed, parent, stem)

def promote_to_scene(c, film_id, path):
    """A file already in the library sits in a scenes folder. Mark the row a scene and, unless that field was
    edited by hand, fill title, studio, date and performers from the filename when they are still the film guess
    or blank. A row that already has a ThePornDB id only gets its kind corrected."""
    f = c.execute("SELECT kind, title, year, studio, cast_, release_date, primary_genre, tpdb_id, edited_fields FROM films WHERE id=?", (film_id,)).fetchone()
    if not f: return False
    edited = set(json.loads(f["edited_fields"] or "[]"))
    sets = {}
    if f["kind"] != "scene": sets["kind"] = "scene"
    if not f["tpdb_id"]:
        import tpdb
        n = tpdb.parse_name(path, known_performers(c))
        title = tpdb.default_title(n)
        if title and "title" not in edited and _auto_film_title(path, f["title"]): sets["title"] = title
        if n.get("date") and "release_date" not in edited and not (f["release_date"] or "").strip():
            sets["release_date"] = n["date"]
            if "year" not in edited: sets["year"] = int(n["date"][:4])
        studio = n.get("studio") or folder_studio(path, scene_roots(c))
        if studio and "studio" not in edited and not (f["studio"] or "").strip(): sets["studio"] = canon_studio(studio, c)
        cast = ", ".join(n.get("performers") or [])
        if cast and "cast_" not in edited and not (f["cast_"] or "").strip(): sets["cast_"] = cast
        if "primary_genre" not in edited and not (f["primary_genre"] or "").strip(): sets["primary_genre"] = "Hardcore"
    if not sets: return False
    c.execute("UPDATE films SET " + ", ".join(f"{k}=?" for k in sets) + ", updated_at=? WHERE id=?",
              list(sets.values()) + [time.time(), film_id])
    return True

def iter_videos(root, dirs_in, progress, errors):
    """Every video under root, in the root and in every subfolder. Hidden folders and photo galleries are the only ones not entered."""
    stack = [root]
    while stack:
        if progress.get("cancel"): return
        folder = stack.pop()
        dirs_in[root] = dirs_in.get(root, 0) + 1
        progress.update(current=folder, folders=sum(dirs_in.values()))
        try:
            entries = list(os.scandir(folder))
        except OSError as e:
            errors.append(f"Cannot read folder {folder}: {e}")
            continue
        subdirs = []
        for ent in entries:
            name = ent.name
            try: is_dir = ent.is_dir(follow_symlinks=False)
            except OSError as e:
                errors.append(f"{ent.path}: {e}")
                continue
            if is_dir:
                if name.startswith((".", "$")) or is_gallery_dir(name): continue
                subdirs.append(ent.path)
            elif os.path.splitext(name)[1].lower() in VIDEO_EXT and not re.search(r"\bsample\b", name, re.I):
                yield ent.path
        stack.extend(reversed(subdirs))

def scan(c, roots, progress=None):
    progress = progress if progress is not None else {}
    sroots = scene_roots(c)
    now = time.time(); added = 0; relinked = 0; seen = set(); errors = []; skipped_removed = 0
    found_in = {}; dirs_in = {}; missing_roots = []
    allroots = _scan_roots(sroots, roots)  # scene folders first, so a big film library cannot hide them
    for root in allroots:
        if not os.path.isdir(root):
            missing_roots.append(root)
            if not any(os.path.normcase(root.rstrip("\\/")) == os.path.normcase(sr) for sr in sroots):
                errors.append(f"Not a folder or not reachable: {root}")
            continue
        found_in.setdefault(root, 0)
        for p in iter_videos(root, dirs_in, progress, errors):
            if progress.get("cancel"): break
            seen.add(os.path.normcase(p)); found_in[root] = found_in.get(root, 0) + 1
            progress.update(found=len(seen), added=added, relinked=relinked)
            r = c.execute("SELECT id, film_id FROM files WHERE path=?", (p,)).fetchone()
            try: size = os.path.getsize(p)
            except OSError: size = None
            is_scene = any(under(p, sr) for sr in sroots)
            if not r and is_excluded(c, p, size): skipped_removed += 1; continue  # removed by hand earlier
            if r:
                if is_scene: promote_to_scene(c, r["film_id"], p)
                c.execute("UPDATE files SET missing=0, size=? WHERE id=?", (size, r["id"]))
                if size and not c.execute("SELECT oshash FROM files WHERE id=?", (r["id"],)).fetchone()[0]:  # store fingerprint once
                    c.execute("UPDATE files SET oshash=? WHERE id=?", (file_hash(p), r["id"]))
                c.execute("UPDATE films SET missing=0 WHERE id=?", (r["film_id"],))
                continue
            h = file_hash(p) if size else None
            rid = relink(c, p, size, h, allroots, sroots, seen)
            if rid:  # renamed/moved outside the app: keep the item (metadata, tags, locks), just update its path
                o = c.execute("SELECT film_id, path FROM files WHERE id=?", (rid,)).fetchone()
                c.execute("UPDATE files SET path=?, size=?, oshash=?, missing=0 WHERE id=?", (p, size, h, rid))
                c.execute("UPDATE OR IGNORE sub_probe SET path=? WHERE path=?", (p, o["path"]))
                c.execute("UPDATE films SET missing=0 WHERE id=?", (o["film_id"],)); relinked += 1
                try:
                    import csv
                    with open(os.path.join(root, "_filmtagger_relinks.csv"), "a", newline="", encoding="utf-8-sig") as fh:
                        csv.writer(fh).writerow([time.strftime("%Y-%m-%d %H:%M:%S"), o["film_id"], o["path"], p])
                except OSError as e: errors.append(f"relink log: {e}")
                continue
            if is_scene:
                fid = new_scene(c, p, size, root, now); c.execute("UPDATE files SET oshash=? WHERE film_id=? AND path=?", (h, fid, p)); added += 1
                if added % 10 == 0: c.commit()
                continue
            t, y = guess_title_year(p)
            drive = os.path.splitdrive(p)[0] or root
            cur = c.execute("INSERT INTO films(title,year,storage,added_at,updated_at) VALUES(?,?,?,?,?)",
                            (t, y, drive, now, now))
            c.execute("INSERT INTO files(film_id,path,size,oshash) VALUES(?,?,?,?)", (cur.lastrowid, p, size, h))
            added += 1
            if added % 10 == 0: c.commit()
        if progress.get("cancel"): break
        c.commit()  # keep this folder even if a later one fails
    # flag missing: files under scanned roots that weren't seen (skipped if the scan was cancelled)
    missing = 0
    for root in ([] if progress.get("cancel") else allroots):
        if not os.path.isdir(root): continue
        pref = os.path.join(root, "")
        for r in c.execute("SELECT id, path FROM files WHERE path LIKE ? ESCAPE '\\'",
                           (pref.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",)).fetchall():
            if os.path.normcase(r["path"]) not in seen and not os.path.exists(r["path"]):
                c.execute("UPDATE files SET missing=1 WHERE id=?", (r["id"],)); missing += 1
    c.execute("UPDATE films SET missing = CASE WHEN EXISTS(SELECT 1 FROM files f WHERE f.film_id=films.id AND f.missing=0) THEN 0 ELSE 1 END WHERE EXISTS(SELECT 1 FROM files f WHERE f.film_id=films.id)")
    c.commit()
    try: fill_folder_studios(c)  # add-only studio from the <Studio> folder
    except sqlite3.Error as e: errors.append(f"studio from folder: {e}")
    return {"added": added, "relinked": relinked, "found": len(seen), "missing_files": missing, "errors": errors[:50],
            "skipped_removed": skipped_removed, "missing_roots": missing_roots,
            "roots_found": [{"path": k, "videos": found_in.get(k, 0), "folders": dirs_in.get(k, 0)} for k in list(dict.fromkeys(list(found_in) + list(dirs_in)))]}

# ---------- tags ----------
# Decade vs year share a tag_norm ("1970s" == "1970") but mean different things; never auto-reuse them.
TAG_NORM_SKIP = frozenset({"1970", "1980", "2000"})

def get_tag_id(c, name, category=None, set_category=False):
    """Tag id by name (names are unique, case-insensitive). A missing category is filled in; with set_category=True
    (a category the user explicitly chose) an existing exact-name tag is moved to that category, for every film that has it.
    Spelling, plural, accent, hyphen or space variants (same tag_norm) reuse the existing tag and keep its category, so
    scans, smart tagging and later adds cannot recreate an old variant or overwrite a manual category edit."""
    name = re.sub(r"\s+", " ", (name or "")).strip()
    if not name: return None
    r = c.execute("SELECT id, category FROM tags WHERE name=?", (name,)).fetchone()
    exact = bool(r)
    if not r:
        kn = tag_norm(name)
        if kn and kn not in TAG_NORM_SKIP:
            r = c.execute("SELECT id, category FROM tags WHERE tag_norm(name)=? ORDER BY id", (kn,)).fetchone()
    if r:
        if category and (not r["category"] or (exact and set_category and r["category"] != category)):
            c.execute("INSERT OR IGNORE INTO categories(name,sort) VALUES(?,99)", (category,))
            c.execute("UPDATE tags SET category=? WHERE id=?", (category, r["id"]))
        return r["id"]
    if category: c.execute("INSERT OR IGNORE INTO categories(name,sort) VALUES(?,99)", (category,))
    return c.execute("INSERT INTO tags(name,category) VALUES(?,?)", (name, category or None)).lastrowid

def add_tag_if_absent(c, film_id, name, category=None, source="tmdb"):
    """Add an approved tag only if the film doesn't have it yet. Never promotes/removes a pending tag and never
    changes an existing tag's category (used by TMDB genre import)."""
    name = re.sub(r"\s+", " ", (name or "")).strip()
    if not name: return
    r = c.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
    tid = r[0] if r else get_tag_id(c, name, category)
    if c.execute("SELECT 1 FROM film_tags WHERE film_id=? AND tag_id=?", (film_id, tid)).fetchone(): return
    c.execute("INSERT INTO film_tags VALUES(?,?,?,?,?)", (film_id, tid, source, "approved", time.time()))

def add_tag(c, film_id, name, category=None, source="user"):
    tid = get_tag_id(c, name, category, set_category=(source == "user" and bool(category)))
    if not tid: return
    status = "pending" if source == "ai" else "approved"
    ex = c.execute("SELECT status FROM film_tags WHERE film_id=? AND tag_id=?", (film_id, tid)).fetchone()
    if ex:
        if source != "ai" and ex["status"] == "pending":
            c.execute("UPDATE film_tags SET status='approved' WHERE film_id=? AND tag_id=?", (film_id, tid))
        return
    c.execute("INSERT INTO film_tags VALUES(?,?,?,?,?)", (film_id, tid, source, status, time.time()))

# ---------- primary genre ----------
PG_RE = re.compile(r"^\s*primary[\s_-]*genre\s*[:=]\s*(.+?)\s*$", re.I | re.M)

def genre_tag_name(c, name):
    """Map a genre name to an existing Genre-category tag (case/accent-insensitive); else return the name as given."""
    name = re.sub(r"\s+", " ", (name or "")).strip().strip('"').strip()
    if not name: return None
    k = fold(name)
    for (t,) in c.execute("SELECT name FROM tags WHERE category='Genre' COLLATE NOCASE"):
        if fold(t) == k: return t
    return name

def custom_primary_genres(c):
    """Primary genres the user typed in the edit window that are not Genre tags (settings key custom_primary_genres)."""
    return [x for x in (get_setting(c, "custom_primary_genres", []) or []) if isinstance(x, str) and x.strip()]

def remember_primary_genre(c, name):
    """Normalise a hand-entered primary genre to an existing Genre tag / known custom genre spelling (case/accent-
    insensitive); a brand-new name is added to custom_primary_genres so it shows in the list and filter. Returns the name."""
    name = re.sub(r"\s+", " ", (name or "")).strip()
    if not name: return None
    k = fold(name)
    for (t,) in c.execute("SELECT name FROM tags WHERE category='Genre' COLLATE NOCASE"):
        if fold(t) == k: return t
    custom = custom_primary_genres(c)
    for t in custom:
        if fold(t) == k: return t
    for (t,) in c.execute("SELECT DISTINCT primary_genre FROM films WHERE COALESCE(primary_genre,'')<>''"):
        if fold(t) == k: name = t; break
    set_setting(c, "custom_primary_genres", custom + [name])
    return name

def pg_user_edited(c, fid):
    r = c.execute("SELECT edited_fields FROM films WHERE id=?", (fid,)).fetchone()
    return bool(r) and "primary_genre" in set(json.loads(r[0] or "[]"))

CLASSIC_PORN_SQL = "lower(replace(path,'/','\\')) LIKE '%classic porn%'"
PORN_PRIMARY = ("Hardcore", "Softcore")
SOFTCORE_TAGS = {"softcore", "softcore sex", "pink film", "not hardcore porn"}

def is_classic_porn(c, fid):
    """True if any of the film's files lives under a 'Classic Porn' folder (e.g. D:\\Classic Porn\\)."""
    return c.execute("SELECT 1 FROM files WHERE film_id=? AND " + CLASSIC_PORN_SQL + " LIMIT 1", (fid,)).fetchone() is not None

def is_nc17(cert):
    """True for NC-17 in any common casing/spacing/dash variant (NC-17, nc17, NC 17, NC_17...)."""
    return bool(cert) and re.sub(r"[\s\-_]+", "", str(cert)).upper() == "NC17"


MC_ELIGIBLE_SQL = "COALESCE(kind,'')<>'scene' AND id NOT IN (SELECT film_id FROM files WHERE " + CLASSIC_PORN_SQL + ")"

def is_metacritic_film(c, fid):
    """Mainstream Movies library only: not a porn scene, and not under a Classic Porn folder."""
    r = c.execute("SELECT kind FROM films WHERE id=?", (fid,)).fetchone()
    if not r or (r["kind"] or "") == "scene": return False
    return not is_classic_porn(c, fid)

def classic_porn_mpaa(c, fid, cert):
    """Classic Porn standing rule: NC-17 becomes X. Other certs (and non-Classic-Porn films) unchanged."""
    if cert and is_classic_porn(c, fid) and is_nc17(cert):
        return "X"
    return cert

def porn_primary_genre(c, fid):
    """'Softcore' if the film has a Softcore / Softcore sex / Pink film / Not hardcore porn tag, else 'Hardcore'."""
    names = {(r[0] or "").strip().lower() for r in c.execute(
        "SELECT t.name FROM film_tags ft JOIN tags t ON t.id=ft.tag_id WHERE ft.film_id=?", (fid,))}
    return "Softcore" if names & SOFTCORE_TAGS else "Hardcore"

def set_porn_primary_genre(c, fid):
    """Fill an empty, non-hand-edited primary genre of a Classic Porn film with Hardcore/Softcore from its tags."""
    return set_primary_genre(c, fid, porn_primary_genre(c, fid), only_if_empty=True)

def set_primary_genre(c, fid, name, only_if_empty=True):
    """Set films.primary_genre unless the user hand-edited it (and, if only_if_empty, unless it is already set).
    Returns True if the value changed."""
    if name and is_classic_porn(c, fid) and (name or "").strip().lower() not in ("hardcore", "softcore"):
        name = porn_primary_genre(c, fid)  # Classic Porn films: primary genre is only ever Hardcore or Softcore
    name = genre_tag_name(c, name)
    if not name or pg_user_edited(c, fid): return False
    cond = " AND COALESCE(primary_genre,'')=''" if only_if_empty else " AND COALESCE(primary_genre,'')<>?"
    args = [name, fid] + ([] if only_if_empty else [name])
    return c.execute("UPDATE films SET primary_genre=? WHERE id=?" + cond, args).rowcount > 0

def primary_genre_of_item(it):
    """Primary genre from one smart-tag reply item: {"primary_genre": X}, {"Primary genre": X}, a "Primary genre: X"
    line, or a tag/string "Primary genre: X". Returns (genre or None, tags without the primary-genre pseudo-tag)."""
    pg = None
    for k, v in it.items():
        if isinstance(v, str) and re.sub(r"[\s_-]+", "", k).lower() == "primarygenre" and v.strip(): pg = v
    tags = []
    for t in it.get("tags", []) or []:
        nm = t if isinstance(t, str) else (t.get("name") if isinstance(t, dict) else None)
        m = PG_RE.match(nm or "")
        if m: pg = pg or m.group(1); continue
        tags.append(t)
    for k in ("text", "notes", "comment"):
        m = isinstance(it.get(k), str) and PG_RE.search(it[k])
        if m and not pg: pg = m.group(1)
    if isinstance(pg, str): pg = PG_RE.sub(r"\1", pg).strip() or None
    return pg, tags

def backfill_primary_genre(c):
    """Fill empty, non-hand-edited primary_genre from stored TMDB data only (no network):
    1) films.tmdb_genres (TMDB genre list saved by fetches since v1.0.18), else
    2) the film's TMDB-sourced Genre tags in the order TMDB gave them.
    Films with neither are left blank and counted as no_cache."""
    out = dict(filled=0, from_tmdb_genres=0, from_tmdb_tags=0, no_cache=0, no_cache_with_tmdb_id=0, already_set=0, user_edited=0)
    for r in c.execute("SELECT id, tmdb_id, primary_genre, edited_fields, tmdb_genres FROM films ORDER BY id").fetchall():
        if "primary_genre" in set(json.loads(r["edited_fields"] or "[]")): out["user_edited"] += 1; continue
        if (r["primary_genre"] or "").strip(): out["already_set"] += 1; continue
        g, src = None, None
        try: gl = json.loads(r["tmdb_genres"] or "[]")
        except ValueError: gl = []
        if gl: g, src = gl[0], "from_tmdb_genres"
        else:
            t = c.execute("SELECT t.name FROM film_tags ft JOIN tags t ON t.id=ft.tag_id WHERE ft.film_id=? AND ft.source='tmdb'"
                          " AND t.category='Genre' COLLATE NOCASE ORDER BY ft.added_at, ft.rowid LIMIT 1", (r["id"],)).fetchone()
            if t: g, src = t[0], "from_tmdb_tags"
        if g and set_primary_genre(c, r["id"], g):
            out["filled"] += 1; out[src] += 1
        else:
            out["no_cache"] += 1
            if r["tmdb_id"]: out["no_cache_with_tmdb_id"] += 1
    c.commit()
    return out

# ---------- AZNude Status (never touches primary_genre or tags) ----------
AZNUDE_STATUSES = ("Hardcore", "Softcore", "Not found")

def norm_aznude_status(v):
    """'hardcore' -> 'Hardcore', 'not found'/'notfound'/'not_found' -> 'Not found'; ''/None/'unchecked' -> None.
    Anything else raises ValueError."""
    if v is None: return None
    k = re.sub(r"[\s_\-]+", "", str(v)).casefold()
    if k in ("", "unchecked", "none", "null"): return None
    for s in AZNUDE_STATUSES:
        if k == s.replace(" ", "").casefold(): return s
    raise ValueError(f"AZNude status must be one of {', '.join(AZNUDE_STATUSES)} or Unchecked, not {v!r}")

def _lines(v, sep=None):
    if not v: return []
    parts = v.split(sep) if sep else v.splitlines()
    return [x for x in (" ".join(p.split()) for p in parts) if x]

def export_aznude_queue(c):
    out = []
    for r in c.execute("SELECT f.* FROM aznude_queue q JOIN films f ON f.id=q.film_id ORDER BY q.added_at, f.id").fetchall():
        paths = [x[0] for x in c.execute("SELECT path FROM files WHERE film_id=? ORDER BY id", (r["id"],))]
        out.append(dict(id=r["id"], title=r["title"], original_title=r["original_title"],
                        alt_titles=_lines(r["alt_titles"], ";"),
                        akas=_lines(r["user_akas"]), year=r["year"], director=r["director"], cast=_lines(r["cast_"], ","),
                        path=paths[0] if paths else None, paths=paths,
                        current_status=r["aznude_status"], current_url=r["aznude_url"]))
    return out

def set_aznude(c, fid, status, url=None, note=None, manual=False, force=False, now=None):
    """Write AZNude fields for one film. Returns 'set', 'protected' (status hand-edited: status kept, url/note
    still filled when given) or 'missing'. manual=True marks aznude_status as hand-edited. Never touches
    primary_genre or tags. Raises ValueError for an unknown status."""
    st = norm_aznude_status(status); now = now or time.time()
    r = c.execute("SELECT edited_fields FROM films WHERE id=?", (fid,)).fetchone()
    if not r: return "missing"
    ed = set(json.loads(r[0] or "[]"))
    url = (url or "").strip() or None; note = (note or "").strip() or None
    if "aznude_status" in ed and not manual and not force:
        if url or note:
            c.execute("UPDATE films SET aznude_url=COALESCE(?,aznude_url), aznude_note=COALESCE(?,aznude_note), updated_at=? WHERE id=?", (url, note, now, fid))
        return "protected"
    if manual: ed.add("aznude_status")
    c.execute("UPDATE films SET aznude_status=?, aznude_checked=?, aznude_url=?, aznude_note=?, edited_fields=?, updated_at=? WHERE id=?",
              (st, now, url, note, json.dumps(sorted(ed)), now, fid))
    return "set"

def import_aznude(c, items, dequeue=True):
    """items: [{film_id, status, url, note}]. Hand-edited statuses are kept. Imported films leave the AZNude queue."""
    res = {"set": 0, "protected": [], "skipped_film_ids": [], "errors": []}
    for it in items:
        fid = it.get("film_id", it.get("id"))
        try: fid = int(fid)
        except (TypeError, ValueError): res["errors"].append(f"bad film_id {fid!r}"); continue
        try: r = set_aznude(c, fid, it.get("status", it.get("aznude_status")), it.get("url"), it.get("note"))
        except ValueError as e: res["errors"].append(f"film {fid}: {e}"); continue
        if r == "missing": res["skipped_film_ids"].append(fid); continue
        if r == "set": res["set"] += 1
        else: res["protected"].append(fid)
        if dequeue: c.execute("DELETE FROM aznude_queue WHERE film_id=?", (fid,))
    c.commit()
    return res

def _bd_person(c, name):
    """(has a birth date, birthday hand-edited) for one name, following merges and aliases."""
    seen = 0
    for n in expand_person(c, name):
        r = c.execute("SELECT birthday, edited_fields, merged_into FROM people WHERE name_norm=?", (fold(" ".join(n.split())),)).fetchone()
        while r is not None and r["merged_into"] and seen < 5:
            r = c.execute("SELECT birthday, edited_fields, merged_into FROM people WHERE id=?", (r["merged_into"],)).fetchone(); seen += 1
        if r is None: continue
        if r["birthday"]: return True, False
        if n == name and "birthday" in (r["edited_fields"] or ""): return False, True
    return False, False

def cast_missing_birthdates(c, cast, scene=False):
    """[{name, status}] for the cast (comma-separated) with no birth date. status: the birth-date lookup state
    ('not_looked_up', 'not_found', 'no_birthday', 'ambiguous' = in review, 'reviewed_none', 'error', ...), 'hand_edited'
    (birth date cleared by hand: never looked up), or for scenes 'title_as_name' (a title stored as a person: fix the cast)."""
    import tpdb
    out, seen = [], set()
    kp = known_performers(c) if scene else None
    for n in (cast or "").split(","):
        n = " ".join(n.split()); k = fold(n)
        if not n or k in seen: continue
        seen.add(k)
        try: has, hand = _bd_person(c, n)
        except sqlite3.OperationalError: has, hand = False, False  # no people table yet
        if has: continue
        st = "hand_edited" if hand else None
        if not st and scene and tpdb.looks_like_title(n, kp): st = "title_as_name"
        if not st:
            try: r = c.execute("SELECT status FROM birthdate_lookup WHERE name_norm=?", (k,)).fetchone()
            except sqlite3.OperationalError: r = None
            st = r[0] if r else "not_looked_up"
        out.append(dict(name=n, status=st))
    return out

def _birthday_of(c, name):
    """A person's birth date (YYYY-MM-DD) following aliases and merges, or None."""
    for n in expand_person(c, name):
        r = c.execute("SELECT birthday, merged_into FROM people WHERE name_norm=?", (fold(" ".join(n.split())),)).fetchone(); hops = 0
        while r is not None and r["merged_into"] and hops < 5:
            r = c.execute("SELECT birthday, merged_into FROM people WHERE id=?", (r["merged_into"],)).fetchone(); hops += 1
        if r is not None and r["birthday"]: return r["birthday"][:10]
    return None

def age_check(c, r):
    """For scenes and Hardcore/Softcore films: every performer's age on the release date. -> dict(status, date, cast)
    status: 'ok' (all 18+ on that date), 'underage' (someone under 18), 'no_scene_date' (birth dates known but no date
    to compare: age at filming unverified), 'missing_birthdate'. None for other films."""
    if not (r["kind"] == "scene" or (r["primary_genre"] or "") in ("Hardcore", "Softcore")): return None
    d = (r["release_date"] or "")[:10] or (f"{r['year']}-01-01" if r["year"] else "")  # year only: its first day (youngest case)
    cast, st = [], "ok"
    for n in [" ".join(x.split()) for x in (r["cast_"] or "").split(",") if x.strip()]:
        b = _birthday_of(c, n); age = None
        if b and re.match(r"^\d{4}-\d\d-\d\d$", d):
            age = int(d[:4]) - int(b[:4]) - ((d[5:10]) < (b[5:10]))
        cast.append(dict(name=n, birthday=b, age=age))
        if not b: st = "missing_birthdate"
        elif age is not None and age < 18: st = "underage"
    if not cast: st = "missing_birthdate"
    if st == "ok" and not d: st = "no_scene_date"
    return dict(status=st, date=d or None, cast=cast)

def export_queue(c, film_ids=None):
    with batch_cache(): return _export_queue(c, film_ids)

def _export_queue(c, film_ids=None):
    out = []
    if film_ids is None: rows = c.execute("SELECT f.* FROM smart_queue q JOIN films f ON f.id=q.film_id ORDER BY q.added_at").fetchall()
    else: rows = [r for i in film_ids for r in c.execute("SELECT * FROM films WHERE id=?", (i,))]
    for r in rows:
        tags = [dict(name=t["name"], category=t["category"], status=t["status"]) for t in c.execute(
            "SELECT t.name, t.category, ft.status FROM film_tags ft JOIN tags t ON t.id=ft.tag_id WHERE ft.film_id=?", (r["id"],))]
        paths = [x["path"] for x in c.execute("SELECT path FROM files WHERE film_id=?", (r["id"],))]
        miss = cast_missing_birthdates(c, r["cast_"], scene=r["kind"] == "scene")  # still without a birth date after the lookup
        if r["kind"] == "scene" and not (r["cast_"] or "").strip():
            miss.append(dict(name="(no performers listed)", status="no_cast"))  # unknown performers: never treated as all-adult
        out.append(dict(id=r["id"], title=r["title"], year=r["year"], path=paths[0] if paths else None,
                        paths=paths, director=r["director"], plot=r["plot"], existing_tags=tags, cast=r["cast_"],
                        cast_missing_birthdate=miss, release_date=r["release_date"], age_check=age_check(c, r)))
    return out

def import_ai_tags(c, items, dequeue=True):
    n = 0; skipped = []; pg_set = 0
    for it in items:
        fid = it.get("film_id", it.get("id"))
        if not c.execute("SELECT 1 FROM films WHERE id=?", (fid,)).fetchone():
            skipped.append(fid); continue
        pg, tags = primary_genre_of_item(it)
        if pg and set_primary_genre(c, fid, pg, only_if_empty=False): pg_set += 1
        for t in tags:
            if isinstance(t, str): t = {"name": t}
            before = c.total_changes
            add_tag(c, fid, t.get("name"), t.get("category"), source="ai")
            n += c.total_changes > before
        if dequeue: c.execute("DELETE FROM smart_queue WHERE film_id=?", (fid,))
    c.commit()
    return {"tags_added": n, "skipped_film_ids": skipped, "primary_genres_set": pg_set}
