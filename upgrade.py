"""Upgrade file: swap one of an item's video files for a better copy (e.g. a 1080p release replacing a 720p one).

The item keeps its id, tags, cast, poster, hand edits and watch data: only its files row is repointed to the new file
(size, fingerprint, missing flag) and the file-derived fields are refreshed (resolution and its pixel size, runtime when
it came from the old file; hand-edited values are kept). After the new file is verified in place and the database points
at it, the old video file is permanently deleted. If the copy or move of the new file fails, the old file is left alone.
Exclusion records that would match the new file are forgotten. Subtitle and NFO files named after the old file are only
listed here; rename_sidecars() renames them once the user confirms. Those sidecars are never deleted."""
import os, time, shutil, json, threading
import db
import resolution as resmod
import subtitles as submod

LOCK = threading.Lock()  # one upgrade at a time

# Subtitles plus NFO, named after the old video (e.g. 'Film 720p.en.srt', 'Film 720p.nfo'). Never deleted.
SIDE_EXT = dict(submod.SUB_EXT)
SIDE_EXT[".nfo"] = "NFO"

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
        if ext not in SIDE_EXT or not os.path.isfile(p): continue
        if not x.lower().startswith(st.lower() + "."): continue
        t = os.path.join(nd, nst + x[len(st):])
        it = dict(path=p, target=t, ok=True, reason=None, kind=SIDE_EXT[ext])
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

# ---------- plan (also the dry run) ----------
def plan(c, fid, file_id, new_path):
    """What an upgrade would do, without changing anything. Returns (plan dict, None) or (None, (error, http status))."""
    f = c.execute("SELECT id, title, kind FROM films WHERE id=?", (fid,)).fetchone()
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
    old_dir = os.path.dirname(old["path"]); target = os.path.join(old_dir, os.path.basename(new_path))
    move_ok, move_note = False, None
    if not inside:
        if not os.path.isdir(old_dir): move_note = "The old file's folder is not reachable"
        elif os.path.exists(target) and _n(target) != _n(old["path"]): move_note = "A file with that name is already in the old file's folder"
        else:
            move_ok = True
            if not db.same_drive(new_path, target): move_note = "Another drive: the file is copied, then removed from its current folder"
    o, n = probe(old["path"]), probe(new_path)
    return dict(film=dict(id=f["id"], title=f["title"], kind=f["kind"]), file_id=file_id,
                files=[dict(id=x["id"], path=x["path"]) for x in files], old=o, new=n,
                inside_library=inside, move_target=None if inside else target, move_possible=move_ok, move_note=move_note,
                same_name_as_old=_n(target) == _n(old["path"]),
                delete=dict(permanent=True, warning="The old file will be permanently deleted. This cannot be undone."),
                sidecars=sidecars(old["path"], target if (not inside and move_ok) else new_path),
                blockers=len(blockers(c, new_path, n["size"])), ffprobe=bool(resmod.ffprobe_path()),
                summary=summary(o, n)), None

def _label(p):
    return p.get("resolution") or (f"{p['width']}×{p['height']}" if p.get("width") else "unknown")

def summary(o, n):
    return f"Upgraded {_label(o)} → {_label(n)}"

def _move(src, dst):
    if os.path.exists(dst): raise OSError(f"{dst} already exists")
    if db.same_drive(src, dst): os.rename(src, dst)
    else:
        shutil.copy2(src, dst)
        if os.path.getsize(dst) != os.path.getsize(src): os.remove(dst); raise OSError("The copy is incomplete")
        os.remove(src)

def _cleanup_tmp(tmp):
    if tmp and os.path.exists(tmp):
        try: os.remove(tmp)
        except OSError: pass

def apply(c, fid, file_id, new_path, move=False, deleter=None):
    """Do the upgrade. Returns (result dict, None) or (None, (error, http status)). Order keeps every stop safe:
    copy or move the new file (if asked) and verify it -> repoint the files row and refresh fields (one commit) ->
    permanently delete the old video file. The old file is never deleted if the copy or move fails. When the new file
    would take the old file's name, it lands on a temporary name first so the old file can be deleted after the new
    copy is verified and recorded."""
    deleter = deleter or delete_permanent
    with LOCK:
        p, err = plan(c, fid, file_id, new_path)
        if err: return None, err
        file_id = p["file_id"]; src = p["new"]["path"]; old = p["old"]["path"]; final = src; notes = []
        if move and p["inside_library"]: move = False
        if move and not p["move_possible"]: return None, (p["move_note"] or "The file can't be moved there", 400)
        tmp = None
        if move and p["same_name_as_old"] and p["old"]["exists"] and os.path.exists(old):
            try: tmp = _temp_beside(p["move_target"])
            except OSError as e: return None, (f"Could not move the new file: {e}", 500)
            try:
                _move(src, tmp); final = tmp
            except OSError as e:
                _cleanup_tmp(tmp)
                return None, (f"Could not move the new file: {e}", 500)
        elif move:
            try: _move(src, p["move_target"]); final = p["move_target"]
            except OSError as e:
                return None, (f"Could not move the new file: {e}", 500)
        if not os.path.isfile(final):
            _cleanup_tmp(tmp)
            return None, ("The new file was not found after the move", 500)
        size = os.path.getsize(final); h = db.file_hash(final)
        f = c.execute("SELECT runtime, edited_fields, storage FROM films WHERE id=?", (fid,)).fetchone()
        ed = set(json.loads(f["edited_fields"] or "[]"))
        try:
            c.execute("UPDATE files SET path=?, size=?, oshash=?, missing=0 WHERE id=? AND film_id=?", (final, size, h, file_id, fid))
            c.execute("DELETE FROM sub_probe WHERE path=? COLLATE NOCASE", (old,))
            gone = blockers(c, final, size, h) + (blockers(c, src, size, h) if final != src else [])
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
            intended = p["move_target"]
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
        n = dict(p["new"], path=final)
        gal = None
        if p["film"]["kind"] == "scene":
            import gallery as gallerymod
            k, g = gallerymod.find(old, db.VIDEO_EXT)
            if g and k == "canonical": gal = g  # named after the old file: left as is (galleries are never touched here)
        return dict(ok=True, film_id=fid, file_id=file_id, old=p["old"], new=n, moved=_n(final) != _n(p["new"]["path"]),
                    path=final, deleted=deleted, delete_error=delete_err, blockers_removed=len(dict.fromkeys(gone)),
                    resolution_kept_hand_edit=res_kept, runtime=runtime_set, sidecars=sidecars(old, final),
                    gallery_left=gal, notes=notes, summary=summary(p["old"], n)), None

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
        try: os.rename(it["path"], it["target"]); done.append(dict(path=it["path"], target=it["target"]))
        except OSError as e: errors.append(f"{it['path']}: {e.strerror or e}")
    return done, errors
