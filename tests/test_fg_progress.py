"""Find Gallery live file count: the download loop must not stall on full-file hashes, and the panel must keep
polling after a status blip and show kept/removed/failed when the job finishes.
Run: python -m pytest tests/test_fg_progress.py"""
import os, sys, tempfile, inspect
if "FILMTAGGER_DB" not in os.environ: os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "films.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import findgallery as fg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "static", "index.html")

def test_cheap_placeholders_is_size_only(tmp_path, monkeypatch):
    d = str(tmp_path)
    open(os.path.join(d, "tiny.jpg"), "wb").write(b"x" * 100)
    open(os.path.join(d, "known.jpg"), "wb").write(b"x" * 8183)
    open(os.path.join(d, "half.jpg.part"), "wb").write(b"x" * 20000)
    payload = os.urandom(20000)
    for i in range(5):
        open(os.path.join(d, f"photo_{i}.jpg"), "wb").write(payload)
    def boom(*a, **k):
        raise AssertionError("live placeholder check must not hash file contents")
    monkeypatch.setattr(fg.hashlib, "sha256", boom)
    assert fg.cheap_placeholders(d) == 3  # tiny, known size, .part; not the five same-size photos
    with pytest.raises(AssertionError, match="must not hash"):
        fg.placeholders(d)

def test_live_loop_updates_count_without_hashing(tmp_path, monkeypatch):
    fg.DL.clear(); fg.DL["running"] = False
    monkeypatch.setattr(fg, "set_links", lambda url: ([], []))
    monkeypatch.setattr(fg, "expected_count", lambda url: None)
    monkeypatch.setattr(fg.time, "sleep", lambda s: None)
    # Skip the 1 s folder-check throttle so every poll also refreshes the count
    t = {"n": 1000.0}
    monkeypatch.setattr(fg.time, "time", lambda: t.__setitem__("n", t["n"] + 10) or t["n"])
    monkeypatch.setattr(fg.CANCEL, "wait", lambda s=None: False)
    hashed = {"during": 0}
    real = fg.placeholders
    class Proc:
        def __init__(self, cmd, **k):
            self.n = 0; self.returncode = None; self.pid = 1
            self.dest = cmd[cmd.index("-D") + 1]; self.running = True
        def poll(self):
            self.n += 1
            if self.n <= 12:
                # same size, unique bytes: hashing would be slow and unnecessary in the live loop
                open(os.path.join(self.dest, f"image_{self.n}.jpg"), "wb").write(os.urandom(20000))
                return None
            self.running = False; self.returncode = 0; return 0
        def wait(self, timeout=None): return self.returncode
        def terminate(self): self.returncode = -1; self.running = False
        def kill(self): self.running = False
    proc_holder = {"p": None}
    def popen(cmd, **k):
        proc_holder["p"] = Proc(cmd, **k); return proc_holder["p"]
    def guarded(d):
        p = proc_holder["p"]
        if p is not None and p.running:
            hashed["during"] += 1
            raise AssertionError("live download loop must not call placeholders()")
        return real(d)
    monkeypatch.setattr(fg, "placeholders", guarded)
    dest = os.path.join(str(tmp_path), "S - GALLERY")
    seen = []
    real_cheap = fg.cheap_placeholders
    def track(d):
        seen.append(fg.DL["files"]); return real_cheap(d)
    monkeypatch.setattr(fg, "cheap_placeholders", track)
    fg.run_download("https://vipergirls.to/threads/5", dest, popen=popen)
    assert not fg.DL["error"] and fg.DL["files"] == 12 and not fg.DL["running"]
    assert hashed["during"] == 0
    assert any(n >= 10 for n in seen)  # after DEAD_SET_N the loop used the cheap check and the count kept climbing

def test_fgpoll_retries_and_reports_totals():
    src = inspect.getsource(fg.run_download) if False else open(INDEX, encoding="utf-8").read()
    start = src.find("async function fgPoll()")
    end = src.find("\n/* Make stills", start)
    body = src[start:end]
    assert "catch(e)" in body
    catch = body[body.find("catch(e)"):]
    assert "setTimeout(fgPoll,1500)" in catch.split("return")[0] or "setTimeout(fgPoll,1500)" in catch[:280]
    assert "g.seenDl" in body
    assert "Download status was lost" in body
    assert "j.failed" in body
    assert "files kept" in body or "file${j.files==1?'':'s'} kept" in body
    # the live loop itself must use the cheap check, not the hashing one
    loop = inspect.getsource(fg.run_download)
    assert "cheap_placeholders(dest)" in loop
    assert "ph = len(placeholders(dest))" not in loop

if __name__ == "__main__":
    import pathlib
    class MP:
        def __init__(self): self.undo = []
        def setattr(self, o, n, v): self.undo.append((o, n, getattr(o, n))); setattr(o, n, v)
        def restore(self):
            for o, n, v in reversed(self.undo): setattr(o, n, v)
    for name, fn in list(globals().items()):
        if not name.startswith("test_"): continue
        mp = MP(); args = {"tmp_path": pathlib.Path(tempfile.mkdtemp()), "monkeypatch": mp}
        try: fn(**{k: args[k] for k in fn.__code__.co_varnames[:fn.__code__.co_argcount]})
        finally: mp.restore()
    print("OK")
