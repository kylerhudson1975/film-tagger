"""Relocate file: the user moved or renamed an item's video file (or its folder) outside the app; point the item at it.

Only location data changes: the files row (path, size, fingerprint, missing flag), the storage drive when it was the old
drive, path-keyed caches (subtitle probe, MKV-tag record, the poster-written-by-Film-Tagger records of the old folder) and
the gallery link. Title, year, people, poster, tags, rating, watched, ids and every hand-edited field are left alone, and no
TMDB match / fill / smart-tag is started. A gallery folder still carrying the old video's name can be renamed to match
(only when asked). A duplicate item a scan created for the new file is merged away only when it is empty (nothing a person
added), and only when asked; its row is written to relocate.log first."""
import os, json, time
import db
import gallery as gallerymod

def _n(p): return os.path.normcase(os.path.abspath(p))

def clean_path(p):
    p = (p or "").strip().strip('"').strip("'").strip()
    return os.path.normpath(p) if p else ""

def empty_duplicate(c, other_fid):
    """None when the other item holds nothing a person added (safe to merge away), else the reason it isn't."""
    f = c.execute("SELECT * FROM films WHERE id=?", (other_fid,)).fetchone()
    if not f: return "it no longer exists"
    k = f.keys()
    if c.execute("SELECT COUNT(*) FROM files WHERE film_id=?", (other_fid,)).fetchone()[0] != 1: return "it has other files"
    if c.execute("SELECT COUNT(*) FROM film_tags WHERE film_id=?", (other_fid,)).fetchone()[0]: return "it has tags"
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        if t in ("films", "files", "film_tags", "smart_queue", "aznude_queue"): continue
        if "film_id" in [r[1] for r in c.execute(f'PRAGMA table_info("{t}")')] and \
                c.execute(f'SELECT 1 FROM "{t}" WHERE film_id=? LIMIT 1', (other_fid,)).fetchone(): return f"it has data in {t}"
    if "edited_fields" in k and json.loads(f["edited_fields"] or "[]"): return "it has hand-edited fields"
    for col, why in (("custom_poster", "a custom poster"), ("rating", "a rating"), ("watched", "a watched mark"),
                     ("notes", "notes"), ("user_akas", "your own titles"), ("last_watched", "watch history")):
        if col in k and f[col] not in (None, "", 0): return "it has " + why
    return None

def _gallery(old_video, new_video, cur_gallery):
    """(linked folder or None, rename offer {src, dst} or None)."""
    kind, folder = gallerymod.find(new_video, db.VIDEO_EXT)
    if folder: return folder, None
    nd = os.path.dirname(new_video)
    names = []
    if old_video: names.append(os.path.basename(gallerymod.full_dir(old_video)))
    if cur_gallery and gallerymod.is_gallery_dir(os.path.basename(cur_gallery)) and os.path.basename(cur_gallery).lower() != "gallery":
        names.append(os.path.basename(cur_gallery))
    for nm in dict.fromkeys(names):
        src = os.path.join(nd, nm)
        if os.path.isdir(src):
            dst = gallerymod.canonical_dir(new_video)
            if not os.path.exists(dst): return None, dict(src=src, dst=dst, count=len(gallerymod.images(src)))
    return None, None

def _posters(old_video, new_video):
    """(src, dst) to rename a '<old stem> - POSTERS' folder (Poster Gallery) beside the new file, or None."""
    if gallerymod.posters_find(new_video): return None
    nd = os.path.dirname(new_video)
    names = [os.path.basename(gallerymod.full_dir(old_video, gallerymod.PSUFFIX)), os.path.basename(gallerymod.canonical_dir(old_video, gallerymod.PSUFFIX))]
    for nm in dict.fromkeys(names):
        src = os.path.join(nd, nm)
        if os.path.isdir(src):
            dst = gallerymod.canonical_dir(new_video, gallerymod.PSUFFIX)
            if not os.path.exists(dst): return src, dst
    return None

def plan(c, fid, file_id, new_path):
    """What relocating would do (nothing changes). (plan, None) or (None, (error, http status))."""
    f = c.execute("SELECT * FROM films WHERE id=?", (fid,)).fetchone()
    if not f: return None, ("not found", 404)
    files = c.execute("SELECT id, path, size FROM files WHERE film_id=? ORDER BY id", (fid,)).fetchall()
    if not files: return None, ("This item has no file on record", 400)
    if file_id in (None, "") and len(files) == 1: file_id = files[0]["id"]
    try: file_id = int(file_id)
    except (TypeError, ValueError): return None, ("Choose which file was moved", 400)
    old = next((x for x in files if x["id"] == file_id), None)
    if not old: return None, ("That file does not belong to this item", 400)
    new_path = clean_path(new_path)
    if not new_path: return None, ("Choose the video file at its new location", 400)
    if not os.path.isabs(new_path): return None, ("Use the full path (e.g. D:\\Movies\\Film (1999)\\Film (1999).mkv)", 400)
    if not os.path.isfile(new_path): return None, ("The file was not found: " + new_path, 400)
    if os.path.splitext(new_path)[1].lower() not in db.VIDEO_EXT: return None, ("That is not a video file", 400)
    if _n(new_path) == _n(old["path"]): return None, ("That is already where this item points", 400)
    dup = None
    other = c.execute("SELECT x.film_id, f.title, f.year FROM files x JOIN films f ON f.id=x.film_id WHERE x.path=? COLLATE NOCASE", (new_path,)).fetchone()
    if other:
        if other[0] == fid: return None, ("That file is already one of this item's files", 400)
        why = empty_duplicate(c, other[0])
        if why: return None, (f"That file is already in the library as \"{other[1]}\" (item {other[0]}) and {why}, so it can't be merged "
                              "automatically. Open that item and remove it from the library if it's a duplicate, then try again.", 409)
        dup = dict(id=other[0], title=other[1], year=other[2])
    linked, offer = _gallery(old["path"], new_path, f["gallery_path"] if "gallery_path" in f.keys() else None)
    return dict(film=dict(id=fid, title=f["title"], year=f["year"]), file_id=file_id, old=dict(path=old["path"], exists=os.path.isfile(old["path"])),
                new=dict(path=new_path, size=os.path.getsize(new_path)), duplicate=dup, gallery=linked, gallery_rename=offer), None

def apply(c, fid, file_id, new_path, rename_gallery=False, merge_duplicate=False, log_dir=None):
    p, err = plan(c, fid, file_id, new_path)
    if err: return None, err
    if p["duplicate"] and not merge_duplicate:
        d = p["duplicate"]; return None, (f"A scan already added this file as \"{d['title']}\" (item {d['id']}). Confirm the merge to remove that empty duplicate.", 409)
    old, new = p["old"]["path"], p["new"]["path"]; fl = p["file_id"]
    log = os.path.join(log_dir or os.path.dirname(os.path.abspath(db.DB_PATH)), "relocate.log")
    entry = dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), film_id=fid, old=old, new=new)
    if p["duplicate"]:  # keep a full record of the empty duplicate before it goes (the file itself is never touched)
        did = p["duplicate"]["id"]
        entry["merged_duplicate"] = dict(film=dict(c.execute("SELECT * FROM films WHERE id=?", (did,)).fetchone()),
                                         files=[dict(r) for r in c.execute("SELECT * FROM files WHERE film_id=?", (did,))])
    gal_note = None
    if rename_gallery and p["gallery_rename"]:
        g = p["gallery_rename"]
        try: os.rename(g["src"], g["dst"]); entry["gallery_renamed"] = [g["src"], g["dst"]]
        except OSError as e: gal_note = f"The gallery folder could not be renamed: {e}"
    if rename_gallery:  # the Poster Gallery follows the video like the photo gallery does
        pr = _posters(old, new)
        if pr:
            try: os.rename(pr[0], pr[1]); entry["posters_renamed"] = [pr[0], pr[1]]
            except OSError as e: gal_note = (gal_note + " " if gal_note else "") + f"The POSTERS folder could not be renamed: {e}"
    try:
        with open(log, "a", encoding="utf-8") as fh: fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError: pass
    try:
        if p["duplicate"]: c.execute("DELETE FROM films WHERE id=?", (p["duplicate"]["id"],))
        size = os.path.getsize(new)
        c.execute("UPDATE files SET path=?, size=?, oshash=?, missing=0 WHERE id=? AND film_id=?", (new, size, db.file_hash(new), fl, fid))
        c.execute("UPDATE OR IGNORE sub_probe SET path=? WHERE path=?", (new, old))
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='mkv_meta'").fetchone():
            c.execute("UPDATE mkv_meta SET path=? WHERE file_id=?", (new, fl))
        od, nd = os.path.dirname(old), os.path.dirname(new)
        if _n(od) != _n(nd):  # poster files Film Tagger wrote into the folder: same files, new folder
            pre = "artexport:" + os.path.normcase(os.path.abspath(od)) + os.sep
            for (k,) in c.execute("SELECT key FROM settings WHERE key LIKE ? ESCAPE '\\'", (pre.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",)).fetchall():
                name = k[len(pre):]
                if os.sep in name or not os.path.isfile(os.path.join(nd, name)): continue
                c.execute("UPDATE OR IGNORE settings SET key=? WHERE key=?", ("artexport:" + os.path.normcase(os.path.abspath(os.path.join(nd, name))), k))
        odr, ndr = os.path.splitdrive(old)[0], os.path.splitdrive(new)[0]
        if odr and ndr and odr.upper() != ndr.upper():
            c.execute("UPDATE films SET storage=? WHERE id=? AND storage=?", (ndr, fid, odr))
        c.execute("UPDATE films SET missing=0 WHERE id=?", (fid,))
        c.commit()
    except Exception:
        c.rollback(); raise
    return dict(ok=True, old=old, new=new, merged=p["duplicate"], gallery_note=gal_note), None
