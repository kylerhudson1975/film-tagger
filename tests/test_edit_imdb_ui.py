"""Layout and click-path tests for the Edit-window IMDb Load row.

Never opens a poster image: the form fixture uses a blank colored box
in place of the poster column, and the live checks use DOM/CSS only.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "static" / "index.html").read_text(encoding="utf-8")


def _slice_fn(start: str, end: str) -> str:
    i = INDEX.find(start)
    if i < 0:
        raise AssertionError(f"start not found: {start[:40]}")
    j = INDEX.find(end, i + len(start))
    if j < 0:
        raise AssertionError(f"end not found after {start[:40]}")
    return INDEX[i:j]


class EditImdbHtml(unittest.TestCase):
    def test_button_is_short_load_with_hint(self):
        self.assertNotIn(">Load from IAFD/AFDB<", INDEX)
        self.assertIn('id=e_imdb_load', INDEX)
        self.assertIn("onclick=\"loadImdbId(${f.id},null,${classic?'true':'false'})\"", INDEX)
        self.assertIn("With no IMDb id, Load searches IAFD, then Adult Film Database, by title and year.", INDEX)
        self.assertIn('class="row idrow"', INDEX)
        self.assertIn("#mbox .idrow>*{flex:1 1 240px;min-width:220px}", INDEX)
        self.assertIn("#mbox .idrow input{min-width:8em}", INDEX)

    def test_click_guard_does_not_rely_on_s_edit_alone(self):
        self.assertIn("async function loadImdbId(id,pick,catalog){", INDEX)
        self.assertIn("!!catalog||isClassicPornFilm(S.editOrig||S.edit||{})||isClassicPornFromPaths()", INDEX)
        self.assertIn("S.editOrig=f;S.edit=f;S.pendOpen=id;", INDEX)
        self.assertIn("function isClassicPornFromPaths()", INDEX)


def _stub_page() -> str:
    css = re.search(r"<style>(.*?)</style>", INDEX, re.S).group(1)
    js = "\n".join([
        _slice_fn("function imdbIdOf(", "function syncImdbLink("),
        _slice_fn("function isClassicPornFilm(", "function isClassicPornFromPaths("),
        _slice_fn("function isClassicPornFromPaths(", "function imdbFieldHtml("),
        _slice_fn("async function loadImdbId(", "async function saveFilm("),
    ])
    # Reproduce the movie Edit id layout without a poster image.
    return f"""<!doctype html>
<html><head><meta charset=utf-8><style>{css}
body{{margin:0;background:#111;color:#eee;font:14px sans-serif}}
#modal{{display:flex}}
</style></head>
<body>
<div id=modal>
<div id=mbox>
<div class=fg>
<div aria-hidden=true style="width:200px;height:280px;background:#2a2f3a;border-radius:6px"></div>
<div>
  <div class=row>
    <div><label>Storage location</label><input id=e_storage value=""></div>
    <div><label>Metacritic slug or URL</label><input id=e_mc_slug value="" placeholder="leave blank to match by title and year"></div>
  </div>
  <div class="row idrow">
    <div><label>TMDB id or URL</label><div class=row style="gap:4px"><input id=e_tmdb_id value="" placeholder="id or themoviedb.org/movie/… or /tv/… link" style="flex:1"><button class=sidebtn>Load</button></div></div>
    <div><label>IMDb id</label><div class=row style="gap:4px"><input id=e_imdb_id value="" placeholder="tt1234567 or imdb.com/title/… link" style="flex:1"><button type=button class=sidebtn id=e_imdb_load title="Look this Classic Porn film up on IAFD, then Adult Film Database, by its title, year and alternate titles." onclick="loadImdbId(534,null,true)">Load</button></div>
    <div class=muted style="margin-top:2px;font-size:12px">With no IMDb id, Load searches IAFD, then Adult Film Database, by title and year.</div>
    <div id=imdbLoadMsg class=muted style="margin-top:4px;font-size:12px"></div></div>
  </div>
  <label>File path(s), one per line</label>
  <textarea id=e_paths rows=2>D:\\\\Classic Porn\\\\Secretariat prive (1980)\\\\film.mkv</textarea>
</div>
</div>
</div>
</div>
<script>
var S={{}}; window.S=S;
function $(id){{return document.getElementById(id)}}
window._toasts=[];
window._apiCalls=[];
function toast(m){{window._toasts.push(String(m))}}
function esc(s){{return s}}
function formVals(){{return {{}}}}
function changedFields(){{return []}}
async function saveWithTmdb(){{return true}}
async function api(url, opts){{
  window._apiCalls.push({{url, body:opts&&opts.body}});
  return {{source:'iafd', filled:['director','studio','cast'], field_sources:{{}}, kept:[], iafd_status:'ok'}};
}}
function reload(){{}}
function refreshMeta(){{}}
function openFilm(){{}}
{js}
</script>
</body></html>"""


def _measure_and_click(page):
    page.set_content(_stub_page(), wait_until="load")
    measures = page.evaluate(
        """() => {
          const ids = ['e_imdb_id','e_tmdb_id','e_mc_slug','e_storage','e_imdb_load'];
          const out = {};
          for (const id of ids) {
            const el = document.getElementById(id);
            const r = el.getBoundingClientRect();
            out[id] = {w: Math.round(r.width), h: Math.round(r.height), x: Math.round(r.x), y: Math.round(r.y),
                       text: (el.tagName==='BUTTON'?el.textContent.trim():null)};
          }
          const row = document.querySelector('#mbox .idrow');
          const rr = row.getBoundingClientRect();
          out.idrow = {w: Math.round(rr.width), h: Math.round(rr.height)};
          out.mbox = {w: Math.round(document.getElementById('mbox').getBoundingClientRect().width)};
          out.imdbMsg = document.getElementById('imdbLoadMsg').textContent;
          return out;
        }"""
    )
    page.click("#e_imdb_load")
    page.wait_for_function("() => window._apiCalls.length > 0 || window._toasts.length > 0")
    click = page.evaluate(
        """() => ({
          toasts: window._toasts,
          apiCalls: window._apiCalls,
          msg: document.getElementById('imdbLoadMsg').innerText,
        })"""
    )
    return measures, click


class EditImdbUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls._pw = sync_playwright().start()
        launch = dict(headless=True, args=["--disable-images", "--blink-settings=imagesEnabled=false", "--no-sandbox"])
        try:
            cls._browser = cls._pw.chromium.launch(**launch)
        except Exception:
            launch["executable_path"] = "/usr/bin/google-chrome"
            cls._browser = cls._pw.chromium.launch(**launch)

    @classmethod
    def tearDownClass(cls):
        cls._browser.close()
        cls._pw.stop()

    def _page(self, width, height=900):
        ctx = self._browser.new_context(viewport={"width": width, "height": height}, java_script_enabled=True)
        page = ctx.new_page()
        page.route(re.compile(r".*\.(png|jpe?g|gif|webp|svg)(\?.*)?$", re.I), lambda r: r.abort())
        return ctx, page

    def test_inputs_keep_width_at_usual_modal_size(self):
        ctx, page = self._page(1400)
        try:
            m, click = _measure_and_click(page)
            # Design width of #mbox is min(900px, 96vw) = 900 here.
            self.assertGreaterEqual(m["mbox"]["w"], 880)
            self.assertLessEqual(m["mbox"]["w"], 900)
            for key in ("e_imdb_id", "e_tmdb_id", "e_storage", "e_mc_slug"):
                self.assertGreaterEqual(m[key]["w"], 128, f"{key} collapsed to {m[key]['w']}px")
            self.assertGreaterEqual(m["e_imdb_id"]["w"], 160)
            self.assertGreaterEqual(m["e_tmdb_id"]["w"], 160)
            self.assertEqual(m["e_imdb_load"]["text"], "Load")
            # The two id fields should sit on one row at this width.
            self.assertLess(abs(m["e_imdb_id"]["y"] - m["e_tmdb_id"]["y"]), 8)
        finally:
            ctx.close()
        self.assertNotIn("Enter an IMDb id first", click["msg"])
        self.assertFalse(any("Enter an IMDb id first" in t for t in click["toasts"]))
        self.assertEqual(len(click["apiCalls"]), 1)
        body = click["apiCalls"][0]["body"]
        self.assertNotIn("imdb_id", body or {})
        self.assertEqual(click["apiCalls"][0]["url"], "/api/films/534/imdb")

    def test_ids_wrap_instead_of_collapsing_when_narrow(self):
        ctx, page = self._page(700)
        try:
            m, click = _measure_and_click(page)
            for key in ("e_imdb_id", "e_tmdb_id"):
                self.assertGreaterEqual(m[key]["w"], 128, f"{key} collapsed to {m[key]['w']}px at 700px")
        finally:
            ctx.close()
        self.assertEqual(len(click["apiCalls"]), 1)
        self.assertNotIn("Enter an IMDb id first", click["msg"])

    def test_movie_without_catalog_still_requires_imdb_id(self):
        ctx, page = self._page(1400)
        try:
            page.set_content(_stub_page(), wait_until="load")
            page.evaluate(
                """() => {
                  document.getElementById('e_paths').value = 'D:\\\\Movies\\\\Some Film (1980)\\\\film.mkv';
                  document.getElementById('e_imdb_load').setAttribute('onclick','loadImdbId(99)');
                }"""
            )
            page.click("#e_imdb_load")
            page.wait_for_function("() => window._toasts.length > 0")
            click = page.evaluate("() => ({toasts: window._toasts, apiCalls: window._apiCalls, msg: document.getElementById('imdbLoadMsg').innerText})")
        finally:
            ctx.close()
        self.assertIn("Enter an IMDb id first", click["msg"])
        self.assertEqual(click["apiCalls"], [])

    def test_blank_id_works_from_editOrig_files_without_catalog_flag(self):
        ctx, page = self._page(1400)
        try:
            page.set_content(_stub_page(), wait_until="load")
            page.evaluate(
                """() => {
                  S.editOrig = {id:534, files:[{path:'D:\\\\Classic Porn\\\\Secretariat prive (1980)\\\\film.mkv'}]};
                  // Recreate the old S.edit bug: it is missing.
                  delete S.edit;
                  document.getElementById('e_paths').value = '';
                  document.getElementById('e_imdb_load').setAttribute('onclick','loadImdbId(534)');
                }"""
            )
            page.click("#e_imdb_load")
            page.wait_for_function("() => window._apiCalls.length > 0 || window._toasts.length > 0")
            click = page.evaluate("() => ({toasts: window._toasts, apiCalls: window._apiCalls, msg: document.getElementById('imdbLoadMsg').innerText})")
        finally:
            ctx.close()
        self.assertEqual(len(click["apiCalls"]), 1)
        self.assertNotIn("Enter an IMDb id first", click["msg"])


if __name__ == "__main__":
    unittest.main()
