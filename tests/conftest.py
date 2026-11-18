"""Lets `pytest tests` run the whole suite in one go.

About half the test files are plain scripts (`python tests/test_x.py`): they point FILMTAGGER_DB at a temp folder and run
at import time. Imported together in one pytest process they share the already-imported app modules and database
connections, so one file's background threads hold SQLite locks and the next file's import hangs; pytest-style files
also leak module state (settings, monkeypatched clients) into each other. So every test file runs in its own Python
process (from a temp working folder, with a time limit): scripts as `python file`, pytest-style files as
`python -m pytest file`. Running one file directly (`pytest tests/test_x.py`) collects it normally."""
import os, re, subprocess, sys, tempfile
import pytest

SCRIPT_TIMEOUT_S = 300

def _is_script(path):
    try: txt = path.read_text(encoding="utf-8", errors="ignore")
    except OSError: return False
    return not re.search(r"^\s*def test_", txt, re.M)

class ScriptFailed(Exception):
    pass

class ScriptItem(pytest.Item):
    def runtest(self):
        with tempfile.TemporaryDirectory() as cwd:
            cmd = [sys.executable, str(self.path)] if _is_script(self.path) else \
                  [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(self.path)]
            try:
                r = subprocess.run(cmd, cwd=cwd, env=dict(os.environ, FT_TEST_ISOLATED="1"), capture_output=True, text=True, timeout=SCRIPT_TIMEOUT_S)
            except subprocess.TimeoutExpired as e:
                raise ScriptFailed(f"timed out after {SCRIPT_TIMEOUT_S}s\n{(e.stderr or '')[-3000:] if isinstance(e.stderr, str) else ''}")
        if r.returncode != 0:
            raise ScriptFailed(f"exit {r.returncode}\n--- stdout ---\n{r.stdout[-2000:]}\n--- stderr ---\n{r.stderr[-4000:]}")

    def repr_failure(self, excinfo, style=None):
        return str(excinfo.value) if excinfo.errisinstance(ScriptFailed) else super().repr_failure(excinfo)

    def reportinfo(self):
        return self.path, None, self.path.name

class ScriptFile(pytest.File):
    def collect(self):
        yield ScriptItem.from_parent(self, name=self.path.stem)

def pytest_pycollect_makemodule(module_path, parent):
    if not module_path.name.startswith("test_") or os.environ.get("FT_TEST_ISOLATED"):
        return None
    if _is_script(module_path) or len(parent.session.config.args) != 1 or os.path.isdir(parent.session.config.args[0]):
        return ScriptFile.from_parent(parent, path=module_path)
