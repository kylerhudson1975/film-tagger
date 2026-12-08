"""Upgrade file: swap one of an item's video files for a better copy (e.g. a 1080p release replacing a 720p one).

The item keeps its id, tags, cast, poster, hand edits and watch data: only its files row is repointed to the new file
(size, fingerprint, missing flag) and the file-derived fields are refreshed (resolution and its pixel size, runtime when
it came from the old file; hand-edited values are kept). The new file is always moved into the old file's folder and
named after the film (Title (Year), plus a CD/DISC/PART suffix when the old file had one). After the new file is
verified in place and the database points at it, the old video file is permanently deleted. If the copy or move of the
new file fails, the old file is left alone. An identical copy already in the folder (same size and a quick hash of the
first and last chunks) is used and the extra source is deleted. A different file already using the intended name gets a
'(2)' suffix. Exclusion records that would match the new file are forgotten. Subtitle and NFO files named after the old
file are only listed here; rename_sidecars() renames them once the user confirms. Those sidecars are never deleted."""
import hashlib, os, time, shutil, json, threading, re
import db
import resolution as resmod
import subtitles as submod
import artexport

LOCK = threading.Lock()  # one upgrade at a time
PROGRESS_LOCK = threading.Lock()
PROGRESS = {}  # live copy/move status, read by GET /upgrade-file/progress
COPY_CHUNK = 8 * 1024 * 1024
HASH_CHUNK = 1024 * 1024

# Subtitles plus NFO, named after the old video (e.g. 'Film 720p.en.srt', 'Film 720p.nfo'). Never deleted.
SIDE_EXT = dict(submod.SUB_EXT)
SIDE_EXT[".nfo"] = "NFO"

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_CD_SUF = re.compile(r"(?i)(?:[\s._-])((?:CD|DISC|DISK|PART)[\s._-]*[A-Z0-9]+)$")

def _n(p): return os.path.normcase(os.path.abspath(p))

def lib_roots(c):
    rs = list(db.get_setting(c, "roots", []) or []) + list(db.get_setting(c, "scene_roots", []) or [])
    return [r for r in dict.fromkeys(rs) if r and str(r).strip()]

def inside_roots(p, roots):
    """True when p lies strictly inside one of the library folders."""
    np_ = os.path.normcase(os.path.realpath(os.path.abspath(p)))
    for r in roots:
        nr = os.path.normcase(os.path.realpath(os.path.abspath(r)))
        try:
            if np_ != nr and os.path.commonpath([np_, nr]) == nr: return True
        except ValueError: continue  # other drive
    return False

def in_dir(p, folder):
    """True when p is a file directly in folder (same directory)."""
    if not p or not folder: return False
    return os.path.normcase(os.path.dirname(os.path.abspath(p))) == os.path.normcase(os.path.abspath(folder))

def clean_path(p):
    p = (p or "").strip().strip('"').strip("'").strip()
    return os.path.normpath(p) if p else ""

def probe(path):
    """{path, exists, size, width, height, resolution, duration (seconds), method} for one video file (read-only)."""
    out = dict(path=path, exists=bool(path) and os.path.isfile(path), size=None, width=None, height=None,
               resolution=None, duration=None, method=None)
    if not out["exists"]: return out
    try: out["size"] = os.path.getsize(path)
    except OSError: pass
    wh, how = resmod.probe_ffprobe(path), "ffprobe"
    if not wh: wh, how = resmod.probe_builtin(path), "header"
    if wh: out.update(width=wh[0], height=wh[1], resolution=resmod.bucket(*wh), method=how)
    else:
        g = resmod.guess_from_name(path)
        if g: out.update(resolution=g, method="filename")
    d = resmod.probe_duration(path)
    out["duration"] = round(d, 2) if d else None
    return out

def sidecars(old_video, new_video):
    """Subtitle and NFO files beside the old video whose name starts with the old file name (e.g. 'Film 720p.en.srt'),
    each with the name it would get next to the new video. [{path, target, ok, reason, kind}]."""
    d = os.path.dirname(old_video); st = os.path.splitext(os.path.basename(old_video))[0]
    nd = os.path.dirname(new_video); nst = os.path.splitext(os.path.basename(new_video))[0]
    try: names = sorted(os.listdir(d))
    except OSError: return []
    out = []
    for x in names:
        p = os.path.join(d, x)
        ext = os.path.splitext(x)[1].lower()
        poster = artexport.poster_name_match(x, st)  # '<old name>-poster.jpg': the per-film poster copy goes with the new file
        if (ext not in SIDE_EXT and not poster) or not os.path.isfile(p): continue
        if not (poster or x.lower().startswith(st.lower() + ".")): continue
        t = os.path.join(nd, nst + x[len(st):])
        it = dict(path=p, target=t, ok=True, reason=None, kind="Poster" if poster else SIDE_EXT[ext])
        if _n(t) == _n(p): it.update(ok=False, reason="Already matches the new file")
        elif os.path.exists(t): it.update(ok=False, reason="A file with the new name is already there")
        elif not db.same_drive(p, t): it.update(ok=False, reason="On another drive")
        out.append(it)
    return out

def blockers(c, path, size, h=None):
    """Exclusion (Removed items) rows that match this file: same path, same name + size, or same size + fingerprint."""
    ids = [r[0] for r in c.execute("SELECT id FROM excluded WHERE path=? COLLATE NOCASE", (path,))]
    if size:
        name = os.path.basename(path).lower()
        for r in c.execute("SELECT id, path, oshash FROM excluded WHERE size=?", (size,)).fetchall():
            if os.path.basename((r[1] or "").replace("\\", "/")).lower() == name: ids.append(r[0]); continue
            if r[2]:
                h = h or db.file_hash(path)
                if h and r[2] == h: ids.append(r[0])
    return list(dict.fromkeys(ids))

def delete_permanent(path):
    """Permanently delete one file. Returns None when done, else the error text (the file is then left alone)."""
    try: os.remove(path)
    except OSError as e: return e.strerror or str(e)
    return None if not os.path.exists(path) else "Still there afterwards"

def _temp_beside(dest):
    """A unique path in dest's folder, same extension, used when the new file would take the old file's name."""
    d, name = os.path.dirname(dest), os.path.basename(dest)
    stem, ext = os.path.splitext(name)
    for i in range(1, 1000):
        t = os.path.join(d, f"{stem}.upgrade-tmp{'' if i == 1 else '-' + str(i)}{ext}")
        if not os.path.exists(t): return t
    raise OSError("Could not find a temporary name for the new file")

def _cleanup_tmp(tmp):
    if tmp and os.path.exists(tmp):
        try: os.remove(tmp)
        except OSError: pass

def _safe(s, n=120):
    s = _UNSAFE.sub("", s or "").strip().rstrip(". ")
    return s[:n].rstrip(". ") if len(s) > n else s

def dest_stem(c, fid, old_path):
    """Folder/file stem the new video should use: 'Title (Year)' for movies, the standard scene name for scenes,
    plus a CD/DISC/PART suffix when the old file had one."""
    f = c.execute("SELECT title, year, kind, studio, release_date, cast_ FROM films WHERE id=?", (fid,)).fetchone()
    old_stem = os.path.splitext(os.path.basename(old_path or ""))[0]
    if not f:
        stem = old_stem
    elif (f["kind"] or "") == "scene":
        perf = [x.strip() for x in (f["cast_"] or "").split(",") if x.strip()]
        ps = ", ".join(perf[:4]) + (" et al" if len(perf) > 4 else "")
        stem = " - ".join(x for x in [_safe(f["studio"], 60), f["release_date"] or "", _safe(ps, 90), _safe(f["title"], 90)] if x) or old_stem
    else:
        t = _safe(f["title"], 120)
        try:
            stem = f"{t} ({int(f['year'])})" if t and f["year"] not in (None, "") else (t or old_stem)
        except (TypeError, ValueError):
            stem = t or old_stem
    mcd = _CD_SUF.search(old_stem)
    if mcd and not _CD_SUF.search(stem):
        stem = f"{stem} {mcd.group(1).replace('_', ' ').replace('.', ' ').strip()}"
    return stem

def quick_hash(path, chunk=HASH_CHUNK):
    """SHA-256 of the first and last chunks (and the size), for a cheap same-file check."""
    size = os.path.getsize(path)
    h = hashlib.sha256()
    h.update(str(size).encode())
    with open(path, "rb") as fh:
        h.update(fh.read(min(chunk, size)))
        if size > chunk:
            fh.seek(size - chunk)
            h.update(fh.read(chunk))
    return h.hexdigest()

def same_bytes(a, b):
    """True when a and b exist, have the same size, and match on a quick first/last-chunk hash."""
    if not a or not b or not os.path.isfile(a) or not os.path.isfile(b): return False
    if os.path.getsize(a) != os.path.getsize(b): return False
    if _n(a) == _n(b): return True
    return quick_hash(a) == quick_hash(b)

def find_identical(src, folder, ignore=None):
    """Video files in folder that match src by size and a quick hash, skipping ignore paths (e.g. the old file)."""
    if not os.path.isdir(folder) or not os.path.isfile(src): return []
    size = os.path.getsize(src)
    skip = {_n(p) for p in (ignore or []) if p}
    skip.add(_n(src))
    src_hash = None
    hits = []
    try: names = os.listdir(folder)
    except OSError: return []
    for name in names:
        p = os.path.join(folder, name)
        if _n(p) in skip or not os.path.isfile(p): continue
        if os.path.splitext(name)[1].lower() not in db.VIDEO_EXT: continue
        try:
            if os.path.getsize(p) != size: continue
        except OSError: continue
        if src_hash is None: src_hash = quick_hash(src)
        try:
            if quick_hash(p) == src_hash: hits.append(p)
        except OSError: continue
    return hits

def unique_dest(intended, reusable):
    """intended, or 'stem (2).ext' if a different file already has that name. reusable paths may be overwritten."""
    ok = {_n(p) for p in (reusable or []) if p}
    if not os.path.exists(intended) or _n(intended) in ok: return intended
    stem, ext = os.path.splitext(intended)
    for i in range(2, 1000):
        cand = f"{stem} ({i}){ext}"
        if not os.path.exists(cand) or _n(cand) in ok: return cand
    raise OSError("Could not find a free name for the new file")

def set_progress(**kw):
    with PROGRESS_LOCK:
        if kw.get("reset"):
            PROGRESS.clear()
        PROGRESS.update(kw)
        PROGRESS.pop("reset", None)
        PROGRESS["updated"] = time.time()

def get_progress(fid=None):
    with PROGRESS_LOCK:
        p = dict(PROGRESS)
    if fid is not None and p.get("fid") not in (None, int(fid) if str(fid).isdigit() else fid):
        return dict(state="idle")
    return p or dict(state="idle")

def _copy_to_temp(src, dest, progress_fid=None):
    """Copy src to a temp name beside dest, verify size, leave dest itself untouched. Cleans up the temp on failure."""
    tmp = _temp_beside(dest)
    total = os.path.getsize(src)
    copied = 0
    set_progress(fid=progress_fid, state="moving", bytes=0, total=total, src=src, dst=dest, error=None)
    try:
        with open(src, "rb") as inf, open(tmp, "wb") as outf:
            while True:
                buf = inf.read(COPY_CHUNK)
                if not buf: break
                outf.write(buf)
                copied += len(buf)
                set_progress(bytes=copied, total=total, state="moving")
            outf.flush()
            os.fsync(outf.fileno())
        if os.path.getsize(tmp) != total:
            raise OSError("The copy is incomplete")
        try: shutil.copystat(src, tmp)
        except OSError: pass
        set_progress(bytes=total, total=total, state="moving")
        return tmp
    except Exception:
        _cleanup_tmp(tmp)
        raise

# ---------- plan (also the dry run) ----------
def plan(c, fid, file_id, new_path):
    """What an upgrade would do, without changing anything. Returns (plan dict, None) or (None, (error, http status))."""
    f = c.execute("SELECT id, title, kind, year FROM films WHERE id=?", (fid,)).fetchone()
    if not f: return None, ("not found", 404)
    files = c.execute("SELECT id, path, size FROM files WHERE film_id=? ORDER BY id", (fid,)).fetchall()
    if not files: return None, ("This item has no file on record to replace", 400)
    if file_id in (None, "") and len(files) == 1: file_id = files[0]["id"]
    try: file_id = int(file_id)
    except (TypeError, ValueError): return None, ("Choose which file to replace", 400)
    old = next((x for x in files if x["id"] == file_id), None)
    if not old: return None, ("That file does not belong to this item", 400)
    new_path = clean_path(new_path)
    if not new_path: return None, ("Choose the new video file", 400)
    if not os.path.isabs(new_path): return None, ("Use the full path of the new file (e.g. D:\\Movies\\Film (1999).mkv)", 400)
    if not os.path.isfile(new_path): return None, ("The new file was not found: " + new_path, 400)
    if os.path.splitext(new_path)[1].lower() not in db.VIDEO_EXT: return None, ("That is not a video file", 400)
    if _n(new_path) == _n(old["path"]): return None, ("That is the file the item already uses", 400)
    other = c.execute("SELECT x.film_id, f.title FROM files x JOIN films f ON f.id=x.film_id WHERE x.path=? COLLATE NOCASE", (new_path,)).fetchone()
    if other:
        if other[0] == fid: return None, ("That file is already one of this item's files", 400)
        return None, (f"That file is already in the library as \"{other[1]}\" (item {other[0]})", 400)
    roots = lib_roots(c); inside = inside_roots(new_path, roots)
    old_dir = os.path.dirname(old["path"])
    ext = os.path.splitext(new_path)[1]
    stem = dest_stem(c, fid, old["path"])
    intended = os.path.join(old_dir, stem + ext)
    move_ok, move_note, action, use_existing, delete_source = False, None, "move", None, True
    if not os.path.isdir(old_dir):
        move_note = "The old file's folder is not reachable"
    else:
        identical = find_identical(new_path, old_dir, ignore=[old["path"]])
        reusable = [old["path"]] + identical
        if _n(new_path) not in {_n(p) for p in reusable} and in_dir(new_path, old_dir):
            reusable.append(new_path)
        target = unique_dest(intended, reusable)
        same_as_old = _n(target) == _n(old["path"])
        if identical:
            use_existing = identical[0]
            # Prefer an identical file that already has the intended name
            for p in identical:
                if _n(p) == _n(target): use_existing = p; break
            if _n(use_existing) == _n(target):
                action = "use_existing"
                delete_source = _n(new_path) != _n(use_existing)
                move_note = ("An identical copy is already in the old file's folder at the film's name. "
                             "That copy will be used" + (" and the extra source file will be deleted" if delete_source else "") + ".")
            else:
                action = "use_existing"
                delete_source = _n(new_path) != _n(use_existing)
                move_note = (f"An identical copy is already in the old file's folder. It will be renamed to {os.path.basename(target)}"
                             + (" and the extra source file will be deleted" if delete_source else "") + ".")
        elif in_dir(new_path, old_dir):
            use_existing = new_path
            delete_source = False
            if _n(new_path) == _n(target):
                action = "already_there"
                move_note = "The new file is already in the old file's folder under the film's name."
            else:
                action = "rename"
                move_note = f"The new file is already in the old file's folder and will be renamed to {os.path.basename(target)}."
        else:
            action = "move"
            delete_source = True
            if target != intended:
                move_note = f"A different file already uses {os.path.basename(intended)}, so this one will be saved as {os.path.basename(target)}."
            elif same_as_old:
                move_note = "The new file will replace the old file under the film's name. The new copy is written under a temporary name first; the old file is permanently deleted only after that copy is in place."
            else:
                move_note = f"The new file will be moved into the old file's folder as {os.path.basename(target)}."
            if not db.same_drive(new_path, target):
                move_note = (move_note + " " if move_note else "") + "Another drive: the file is copied, then removed from its current folder only after the copy is verified."
        cross = action == "move" and not db.same_drive(new_path, target)
        move_ok = True
    if not move_ok:
        target = intended
        same_as_old = _n(target) == _n(old["path"]) if old_dir else False
        cross = False
    o, n = probe(old["path"]), probe(new_path)
    return dict(film=dict(id=f["id"], title=f["title"], kind=f["kind"], year=f["year"]), file_id=file_id,
                files=[dict(id=x["id"], path=x["path"]) for x in files], old=o, new=n,
                inside_library=inside, in_film_folder=in_dir(new_path, old_dir),
                move_target=target, move_possible=move_ok, move_note=move_note,
                move_action=action if move_ok else None, use_existing=use_existing if move_ok else None,
                delete_source=bool(move_ok and delete_source),
                same_name_as_old=same_as_old, cross_drive=bool(move_ok and cross),
                delete=dict(permanent=True, warning="The old file will be permanently deleted. This cannot be undone."),
                sidecars=sidecars(old["path"], target if move_ok else new_path),
                blockers=len(blockers(c, new_path, n["size"])), ffprobe=bool(resmod.ffprobe_path()),
                summary=summary(o, n)), None

def _label(p):
    return p.get("resolution") or (f"{p['width']}×{p['height']}" if p.get("width") else "unknown")

def summary(o, n):
    return f"Upgraded {_label(o)} → {_label(n)}"

def _place(src, dest, action, use_existing, old, progress_fid=None, already_final=None):
    """Get the new file onto dest (or a temp name if dest is the old file). Returns (final_or_temp, source_to_delete_or_None).
    already_final, if set, is a path that is already a verified copy (same-drive rename of use_existing, etc.)."""
    src_del = src if (src and _n(src) != _n(dest) and (not use_existing or _n(src) != _n(use_existing))) else None
    # File already sitting at the destination
    if os.path.isfile(dest) and (_n(dest) == _n(src) or (use_existing and _n(dest) == _n(use_existing)) or (already_final and _n(dest) == _n(already_final))):
        return dest, (src_del if src_del and _n(src_del) != _n(dest) else None)
    # Use an identical copy (or the new file itself) already in the folder: rename, never recopy
    take = use_existing or (src if action in ("rename", "already_there", "use_existing") and in_dir(src, os.path.dirname(dest)) else None)
    if take and os.path.isfile(take):
        if _n(take) == _n(dest):
            return dest, (src_del if src_del and _n(src_del) != _n(dest) else None)
        if os.path.exists(dest) and _n(dest) == _n(old) and os.path.exists(old):
            tmp = _temp_beside(dest)
            os.rename(take, tmp)
            if src_del and _n(src_del) == _n(take): src_del = None  # path is gone
            return tmp, src_del
        if os.path.exists(dest):
            raise OSError(f"{dest} already exists")
        os.rename(take, dest)
        if src_del and _n(src_del) == _n(take): src_del = None
        return dest, src_del
    # Copy or same-drive move from src into the folder
    dest_occupied_by_old = os.path.exists(dest) and _n(dest) == _n(old) and os.path.exists(old)
    land = _temp_beside(dest) if dest_occupied_by_old or os.path.exists(dest) else dest
    if land != dest and os.path.exists(dest) and not dest_occupied_by_old:
        raise OSError(f"{dest} already exists")
    if db.same_drive(src, land) and not os.path.exists(land):
        set_progress(fid=progress_fid, state="moving", bytes=0, total=os.path.getsize(src), src=src, dst=dest, error=None)
        os.rename(src, land)
        set_progress(bytes=os.path.getsize(land), total=os.path.getsize(land), state="moving")
        return land, None  # source is gone (renamed)
    tmp = _copy_to_temp(src, dest if land == dest else land, progress_fid=progress_fid)
    # If we didn't need a different land name, tmp is already a unique name; use it as final-or-temp
    return tmp, src

def apply(c, fid, file_id, new_path, move=True, deleter=None):
    """Do the upgrade. Returns (result dict, None) or (None, (error, http status)). The new file is always moved into
    the old file's folder under the film's name when the folder is reachable (move= is accepted for compatibility and
    ignored). Order keeps every stop safe: copy or rename the new file and verify it -> repoint the files row and
    refresh fields (one commit) -> permanently delete the old video file -> rename a temp name to the film's name ->
    delete an extra source copy. The old file is never deleted if the copy or move fails."""
    deleter = deleter or delete_permanent
    with LOCK:
        set_progress(reset=True, fid=fid, state="starting", bytes=0, total=0, error=None)
        p, err = plan(c, fid, file_id, new_path)
        if err:
            set_progress(state="error", error=err[0]); return None, err
        if not p["move_possible"]:
            msg = p["move_note"] or "The file can't be moved into the old file's folder"
            set_progress(state="error", error=msg); return None, (msg, 400)
        file_id = p["file_id"]; src = p["new"]["path"]; old = p["old"]["path"]; dest = p["move_target"]
        notes = []; tmp = None; src_del = None
        try:
            try:
                placed, src_del = _place(src, dest, p.get("move_action"), p.get("use_existing"), old, progress_fid=fid)
                tmp = placed if _n(placed) != _n(dest) else None
                final = placed
            except OSError as e:
                set_progress(state="error", error=str(e))
                return None, (f"Could not move the new file: {e}", 500)
            if not os.path.isfile(final):
                _cleanup_tmp(tmp)
                set_progress(state="error", error="The new file was not found after the move")
                return None, ("The new file was not found after the move", 500)
            size = os.path.getsize(final); h = db.file_hash(final)
            f = c.execute("SELECT runtime, edited_fields, storage FROM films WHERE id=?", (fid,)).fetchone()
            ed = set(json.loads(f["edited_fields"] or "[]"))
            try:
                c.execute("UPDATE files SET path=?, size=?, oshash=?, missing=0 WHERE id=? AND film_id=?", (final, size, h, file_id, fid))
                c.execute("DELETE FROM sub_probe WHERE path=? COLLATE NOCASE", (old,))
                gone = blockers(c, final, size, h) + (blockers(c, src, size, h) if _n(final) != _n(src) else [])
                if p.get("use_existing") and _n(p["use_existing"]) != _n(src):
                    gone += blockers(c, p["use_existing"], size, h)
                for x in dict.fromkeys(gone): c.execute("DELETE FROM excluded WHERE id=?", (x,))
                paths = [r[0] for r in c.execute("SELECT path FROM files WHERE film_id=? ORDER BY id", (fid,))]
                r = resmod.detect(paths) or {}
                res_kept = None
                if r.get("width"): c.execute("UPDATE films SET res_width=?, res_height=? WHERE id=?", (r["width"], r["height"], fid))
                if r.get("resolution"):
                    if "resolution" in ed: res_kept = r["resolution"]
                    else: c.execute("UPDATE films SET resolution=? WHERE id=?", (r["resolution"], fid))
                c.execute("UPDATE films SET res_checked=1, missing=0 WHERE id=?", (fid,))
                runtime_set = None
                od = p["old"]["duration"]; nrt = resmod.runtime_minutes(paths)
                if nrt and "runtime" not in ed and (not f["runtime"] or (od and abs(f["runtime"] - max(1, round(od / 60))) <= 1)):
                    if nrt != f["runtime"]: c.execute("UPDATE films SET runtime=? WHERE id=?", (nrt, fid)); runtime_set = nrt
                od_, nd_ = os.path.splitdrive(old)[0], os.path.splitdrive(final)[0]
                if od_ and nd_ and os.path.normcase(od_) != os.path.normcase(nd_) and "storage" not in ed and (f["storage"] or "") == od_:
                    c.execute("UPDATE films SET storage=? WHERE id=?", (nd_, fid))
                c.commit()
            except Exception:
                c.rollback(); raise
            deleted, delete_err = False, None
            if p["old"]["exists"] and os.path.exists(old) and _n(old) != _n(final):
                delete_err = deleter(old)
                deleted = not delete_err
                if delete_err:
                    notes.append(f"The old file could not be deleted ({delete_err}) and is still at {old}")
            if tmp and os.path.isfile(tmp) and _n(final) == _n(tmp):
                intended = dest
                if not os.path.exists(intended):
                    try:
                        os.rename(tmp, intended)
                        final = intended
                        size = os.path.getsize(final); h = db.file_hash(final)
                        c.execute("UPDATE files SET path=?, size=?, oshash=? WHERE id=? AND film_id=?", (final, size, h, file_id, fid))
                        c.commit()
                    except OSError as e:
                        notes.append(f"The new file is in place as {final} (could not rename it to the old file's name: {e})")
                elif _n(intended) != _n(final):
                    notes.append(f"The new file is in place as {final} (the old name is still taken)")
            if src_del and os.path.isfile(src_del) and _n(src_del) != _n(final) and _n(src_del) != _n(old):
                err_s = deleter(src_del)
                if err_s:
                    notes.append(f"The extra source file could not be deleted ({err_s}) and is still at {src_del}")
            n = dict(p["new"], path=final)
            gal = None
            if p["film"]["kind"] == "scene":
                import gallery as gallerymod
                k, g = gallerymod.find(old, db.VIDEO_EXT)
                if g and k == "canonical": gal = g  # named after the old file: left as is (galleries are never touched here)
            set_progress(state="done", path=final, bytes=size, total=size)
            return dict(ok=True, film_id=fid, file_id=file_id, old=p["old"], new=n, moved=_n(final) != _n(p["new"]["path"]),
                        path=final, deleted=deleted, delete_error=delete_err, blockers_removed=len(dict.fromkeys(gone)),
                        resolution_kept_hand_edit=res_kept, runtime=runtime_set, sidecars=sidecars(old, final),
                        gallery_left=gal, notes=notes, summary=summary(p["old"], n)), None
        except Exception as e:
            set_progress(state="error", error=str(e))
            raise
        finally:
            # If we failed before recording the new file, don't leave a half-copied temp
            pass

def rename_sidecars(c, fid, file_id, old_path, paths):
    """Rename the confirmed sidecar files (named after the replaced file) to match the item's current file.
    Only files that sidecars() itself lists as renamable are touched; never overwrites. -> (renamed, errors)."""
    r = c.execute("SELECT path FROM files WHERE id=? AND film_id=?", (file_id, fid)).fetchone()
    if not r: return None, ["That file does not belong to this item"]
    old_path = clean_path(old_path)
    if not old_path or c.execute("SELECT 1 FROM files WHERE path=? COLLATE NOCASE", (old_path,)).fetchone():
        return None, ["That is not a replaced file"]
    if os.path.dirname(_n(old_path)) != os.path.dirname(_n(r[0])) and not inside_roots(old_path, lib_roots(c)):
        return None, ["That is not a replaced file"]
    want = {_n(p) for p in (paths or [])}
    done, errors = [], []
    for it in sidecars(old_path, r[0]):
        if _n(it["path"]) not in want: continue
        if not it["ok"]: errors.append(f"{it['path']}: {it['reason']}"); continue
        try: os.rename(it["path"], it["target"]); artexport.carry_key(c, it["path"], it["target"]); done.append(dict(path=it["path"], target=it["target"]))
        except OSError as e: errors.append(f"{it['path']}: {e.strerror or e}")
    return done, errors
