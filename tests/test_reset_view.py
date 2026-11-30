"""Home and Dashboard reset every piece of view state to the startup defaults.
DOM/CSS only: no screenshots and no poster/gallery images.
Run: python tests/test_reset_view.py   or   pytest tests/test_reset_view.py
"""
from __future__ import annotations

import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_TMP = tempfile.mkdtemp()
os.environ["FILMTAGGER_DB"] = os.path.join(_TMP, "films.db")

HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")


def _fn(name: str) -> str:
    i = HTML.find(f"function {name}(")
    if i < 0:
        i = HTML.find(f"async function {name}(")
    assert i >= 0, name
    ends = [x for x in (HTML.find("\nfunction ", i + 1), HTML.find("\nasync function ", i + 1)) if x > i]
    return HTML[i : min(ends) if ends else i + 12000]


class ResetViewHtml(unittest.TestCase):
    def test_reset_view_is_the_home_and_dashboard_reset(self):
        self.assertIn("function resetView()", HTML)
        self.assertIn("resetView()", _fn("goHome"))
        self.assertIn("resetView()", _fn("dashHome"))
        self.assertIn("resetView()", _fn("resetSearch"))
        # Refresh recounts the current dashboard; it must not call resetView
        i = HTML.find("Recount now")
        self.assertGreater(i, 0)
        self.assertIn("showDash({keep:true,nohist:true,force:true})", HTML)
        self.assertNotIn("resetView()", HTML[i - 120 : i + 40])

    def test_reset_view_covers_the_main_state(self):
        body = _fn("resetView")
        for needle in (
            "S.loadSeq=(S.loadSeq||0)+1",
            "closeM()",
            "fgClose",
            "setLib('')",
            "setIn('')",
            "$('sort').value='title'",
            "S.order='asc'",
            "S.view=localStorage.view='grid'",
            "S.ppFav=false",
            "S.ppBuilt=false",
            "S.ppUnop=false",
            "S.ppOnly=false",
            "S.ppDesc=false",
            "S.uSort={k:'years',d:-1}",
            "S.bSort={k:'busiest_n',d:-1}",
            "S.pfTab='fav'",
            "DSH.scope='films'",
            "DSH.ex=null",
            "localStorage.removeItem('dshChart')",
            "setAllCats(true)",
            "$('content').scrollTop=0",
            "$('side').scrollTop=0",
            "S.sel.clear()",
        ):
            self.assertIn(needle, body, needle)

    def test_tag_groups_collapse_even_if_they_load_late(self):
        self.assertIn("S.tcWantCollapse", _fn("setAllCats"))
        self.assertIn("S.tcWantCollapse", _fn("renderTagCloud"))

    def test_stale_dashboard_response_is_ignored(self):
        self.assertIn("seq!==S.loadSeq", _fn("showDash"))
        self.assertIn("seq!==S.loadSeq", _fn("showEx"))


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _state(page):
    return page.evaluate(
        """() => {
          const heads = [...document.querySelectorAll('#tagcloud .cathead')].map(e => e.textContent.trim());
          const arrows = [...document.querySelectorAll('#tagcloud .cathead span')]
            .map(e => e.textContent.trim()).filter(t => t==='▸'||t==='▾');
          const filmsSel = [...document.querySelectorAll('.dsh-stat')]
            .find(e => ((e.querySelector('.dsh-sl')||{}).textContent||'')==='Films');
          return {
            q: document.getElementById('q').value,
            inn: document.getElementById('f_in').value,
            lib: document.getElementById('f_lib').value,
            libBtn: document.getElementById('libBtn').textContent,
            sort: document.getElementById('sort').value,
            order: S.order,
            ord: document.getElementById('ord').textContent,
            view: S.view,
            hasGrid: !!document.querySelector('#content .grid'),
            hasTable: !!document.querySelector('#content table'),
            hasDash: !!document.querySelector('#content .dsh'),
            dashOn: document.getElementById('dashBtn').classList.contains('on'),
            page: S.page,
            scope: DSH && DSH.scope,
            ex: DSH && DSH.ex,
            filmsSel: !!(filmsSel && filmsSel.classList.contains('sel')),
            scopeBar: (document.querySelector('.dsh-scope')||{}).textContent || '',
            all: document.getElementById('f_all').value,
            any: document.getElementById('f_any').value,
            none: document.getElementById('f_none').value,
            yearMin: document.getElementById('f_year_min').value,
            yearMax: document.getElementById('f_year_max').value,
            ratingMin: document.getElementById('f_rating_min').value,
            runtimeMin: document.getElementById('f_runtime_min').value,
            country: document.getElementById('f_country').value,
            studio: document.getElementById('f_studio').value,
            pgenre: document.getElementById('f_pgenre').value,
            watched: document.getElementById('f_watched').value,
            special: document.getElementById('f_special').value,
            mpaa: document.getElementById('f_mpaa').value,
            decade: document.getElementById('f_decade').value,
            res: document.getElementById('f_res').value,
            person: document.getElementById('f_person').value,
            modal: document.getElementById('modal').style.display,
            libPop: document.getElementById('libPop').classList.contains('open'),
            ctx: document.getElementById('ctx').style.display,
            personHdr: document.getElementById('personHdr').style.display,
            sel: S.sel.size,
            contentScroll: document.getElementById('content').scrollTop,
            sideScroll: document.getElementById('side').scrollTop,
            ppFav: !!S.ppFav,
            ppBuilt: !!S.ppBuilt,
            ppUnop: !!S.ppUnop,
            ppOnly: !!S.ppOnly,
            ppDesc: !!S.ppDesc,
            pfTab: S.pfTab,
            nethMode: S.nethMode,
            bGroup: S.bGroup,
            lsView: localStorage.view,
            lsSearchIn: localStorage.searchIn,
            lsLib: localStorage.lib,
            lsPpFav: localStorage.ppFav,
            lsPpBuilt: localStorage.ppBuilt,
            azCol: !!S.azCol,
            azChk: document.getElementById('azColChk').checked,
            tagHeads: heads,
            tagArrows: arrows,
            mpaaOn: [...document.querySelectorAll('#mpaaChips .chip.on')].map(e => e.textContent.trim()),
          };
        }"""
    )


def _assert_defaults(test, st, *, page):
    test.assertEqual(st["q"], "")
    test.assertEqual(st["inn"], "")
    test.assertEqual(st["lib"], "")
    test.assertIn("All libraries", st["libBtn"])
    test.assertEqual(st["sort"], "title")
    test.assertEqual(st["order"], "asc")
    test.assertEqual(st["ord"], "↑")
    test.assertEqual(st["view"], "grid")
    test.assertEqual(st["lsView"], "grid")
    test.assertEqual(st["lsSearchIn"], "")
    test.assertEqual(st["lsLib"], "")
    for k in (
        "all", "any", "none", "yearMin", "yearMax", "ratingMin", "runtimeMin",
        "country", "studio", "pgenre", "watched", "special", "mpaa", "decade", "res", "person",
    ):
        test.assertEqual(st[k], "", k)
    test.assertNotEqual(st["modal"], "flex")
    test.assertFalse(st["libPop"])
    test.assertTrue(st["ctx"] in ("", "none"))
    test.assertTrue(st["personHdr"] in ("", "none"))
    test.assertEqual(st["sel"], 0)
    test.assertEqual(st["contentScroll"], 0)
    test.assertEqual(st["sideScroll"], 0)
    test.assertFalse(st["ppFav"])
    test.assertFalse(st["ppBuilt"])
    test.assertFalse(st["ppUnop"])
    test.assertFalse(st["ppOnly"])
    test.assertFalse(st["ppDesc"])
    test.assertEqual(st["pfTab"], "fav")
    test.assertEqual(st["nethMode"], "one")
    test.assertEqual(st["bGroup"], "")
    test.assertEqual(st["lsPpFav"], "0")
    test.assertEqual(st["lsPpBuilt"], "0")
    test.assertEqual(st["mpaaOn"], [])
    if st["tagArrows"]:
        test.assertTrue(all(a == "▸" for a in st["tagArrows"]), st["tagArrows"])
        test.assertGreater(len(st["tagHeads"]), 0)
    if page == "home":
        test.assertTrue(st["hasGrid"], "Home shows the library grid")
        test.assertFalse(st["hasTable"])
        test.assertFalse(st["hasDash"])
        test.assertFalse(st["dashOn"])
        test.assertTrue(st["page"] in (None, "null", "", "None"))
    else:
        test.assertTrue(st["hasDash"], "Dashboard is showing")
        test.assertTrue(st["dashOn"])
        test.assertEqual(st["page"], "dash")
        test.assertEqual(st["scope"], "films")
        test.assertTrue(st["ex"] in (None, "null") or st["ex"] is None)
        test.assertTrue(st["filmsSel"], "Films tile is selected")
        test.assertIn("Showing", st["scopeBar"])
        test.assertIn("Films", st["scopeBar"])
    # genuine setting left alone
    test.assertTrue(st["azCol"])
    test.assertTrue(st["azChk"])


def _dirt(page):
    """Change every piece of view state the reset is supposed to clear."""
    page.evaluate(
        """() => {
          setView('table');
          setIn('people');
          $('q').value='Katrina';
          pickLib((S.libs[0]&&S.libs[0].path)||'D:\\\\Movies');
          $('sort').value='year'; S.order='desc'; $('ord').textContent='↓';
          $('f_all').value='Action';
          $('f_any').value='Drama';
          $('f_none').value='Horror';
          $('f_year_min').value='1990';
          $('f_year_max').value='1999';
          $('f_rating_min').value='6';
          $('f_runtime_min').value='80';
          $('f_country').value='USA';
          $('f_studio').value='Acme';
          $('f_pgenre').value='Drama';
          $('f_watched').value='1';
          $('f_special').value='untagged';
          $('f_mpaa').value='R';
          $('f_decade').value='1990';
          $('f_res').value='1080p';
          $('f_person').value='Ann Example';
          renderMpaa();
          S.ppFav=true; S.ppBuilt=true; S.ppUnop=true; S.ppOnly=true; S.ppDesc=true; S.ppScOnly=true;
          localStorage.ppFav='1'; localStorage.ppBuilt='1'; localStorage.ppUnop='1';
          localStorage.ppOnly='1'; localStorage.ppDesc='1';
          S.pfTab='studios'; localStorage.pfTab='studios';
          S.nethMode='grid'; localStorage.nethMode='grid';
          S.bGroup='label'; localStorage.bGroup='label';
          S.uSort={k:'name',d:1}; localStorage.uSort=JSON.stringify(S.uSort);
          S.bSort={k:'name',d:1}; localStorage.bSort=JSON.stringify(S.bSort);
          S.sel.add((S.films[0]&&S.films[0].id)||1);
          $('libPop').classList.add('open');
          $('ctx').style.display='block';
          $('personHdr').style.display='block';
          $('content').scrollTop=200;
          $('side').scrollTop=200;
          setAllCats(false);
          localStorage.dshChart='line';
          localStorage.acView='table';
          localStorage.slSort='name'; localStorage.slDir=1;
          localStorage.stChart='line'; localStorage.stShow='all'; localStorage.stTl='all';
          localStorage.ppInsChart='line'; localStorage.ppInsMode='all'; localStorage.ppInsOpen='0';
          if (typeof openAbout==='function') openAbout();
        }"""
    )
    page.wait_for_timeout(80)


class ResetViewUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("playwright not installed")
        from werkzeug.serving import make_server
        import app, db

        c = db.connect()
        db.set_setting(c, "roots", [r"D:\Movies", r"D:\Scenes"])
        def add(title, path, year, kind="film"):
            fid = c.execute(
                "INSERT INTO films(title,kind,year) VALUES(?,?,?)", (title, kind, year)
            ).lastrowid
            c.execute("INSERT INTO files(film_id,path) VALUES(?,?)", (fid, path))
            return fid
        f1 = add("Alpha Movie", r"D:\Movies\Alpha\Alpha.mkv", 1995)
        add("Beta Movie", r"D:\Movies\Beta\Beta.mkv", 2001)
        for i in range(8):
            add(f"Extra {i}", rf"D:\Movies\E{i}\E{i}.mkv", 1990 + i)
        add("A Scene", r"D:\Scenes\A\A.mp4", 2020, "scene")
        db.add_tag(c, f1, "Action", "Genre")
        db.add_tag(c, f1, "Drama", "Genre")
        db.add_tag(c, f1, "1960s", "Decade")
        c.commit()
        cls._port = _free_port()
        cls._srv = make_server("127.0.0.1", cls._port, app.app, threaded=True)
        threading.Thread(target=cls._srv.serve_forever, daemon=True).start()
        cls._pw = sync_playwright().start()
        chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
        launch = dict(headless=True, args=["--disable-images", "--blink-settings=imagesEnabled=false", "--no-sandbox"])
        if os.path.exists(chrome):
            launch["executable_path"] = chrome
        cls._browser = cls._pw.chromium.launch(**launch)

    @classmethod
    def tearDownClass(cls):
        try:
            cls._browser.close()
        except Exception:
            pass
        try:
            cls._pw.stop()
        except Exception:
            pass
        try:
            cls._srv.shutdown()
        except Exception:
            pass

    def _page(self):
        ctx = self._browser.new_context(viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        page.route("**/*", lambda r: r.abort() if r.request.resource_type in ("image", "media") else r.continue_())
        page.goto(f"http://127.0.0.1:{self._port}/")
        page.wait_for_function("() => document.querySelector('#content .dsh, #content .grid')")
        page.wait_for_timeout(400)
        # genuine setting that must survive the reset
        page.evaluate("S.azCol=true;localStorage.azCol='1';document.getElementById('azColChk').checked=true")
        return ctx, page

    def test_home_and_dashboard_reset_every_view_state(self):
        ctx, page = self._page()
        try:
            page.evaluate("goHome()")
            page.wait_for_function("() => !!document.querySelector('#content .grid')")
            page.wait_for_function("() => document.querySelectorAll('#tagcloud .cathead').length > 0")
            _dirt(page)
            dirty = _state(page)
            self.assertEqual(dirty["q"], "Katrina")
            self.assertEqual(dirty["inn"], "people")
            self.assertNotEqual(dirty["lib"], "")
            self.assertEqual(dirty["view"], "table")
            self.assertTrue(dirty["ppFav"] and dirty["ppBuilt"])
            self.assertEqual(dirty["modal"], "flex")
            self.assertTrue(any(a == "▾" for a in dirty["tagArrows"]), dirty["tagArrows"])

            page.evaluate("document.getElementById('homeBtn').click()")
            page.wait_for_function("() => !!document.querySelector('#content .grid') && !document.querySelector('#content .dsh')")
            page.wait_for_timeout(300)
            _assert_defaults(self, _state(page), page="home")

            _dirt(page)
            page.evaluate("document.getElementById('dashBtn').click()")
            page.wait_for_function("() => !!document.querySelector('#content .dsh-stat')")
            page.wait_for_timeout(300)
            _assert_defaults(self, _state(page), page="dash")

            # Refresh must keep the Films dashboard (not jump Home, not clear the tile)
            page.click("button[title='Recount now']")
            page.wait_for_function("() => !!document.querySelector('#content .dsh-stat')")
            page.wait_for_timeout(300)
            after = _state(page)
            self.assertTrue(after["hasDash"])
            self.assertEqual(after["scope"], "films")
            self.assertTrue(after["filmsSel"])
            self.assertTrue(after["azCol"])
        finally:
            ctx.close()

    def test_in_flight_dashboard_does_not_overwrite_home(self):
        ctx, page = self._page()
        try:
            def handle(route):
                if "/api/dashboard" in route.request.url and "force" not in route.request.url:
                    time.sleep(1.2)
                route.continue_()
            page.route("**/api/dashboard*", handle)
            page.evaluate("dashHome()")
            page.wait_for_timeout(120)
            page.evaluate("goHome()")
            page.wait_for_timeout(2500)
            st = _state(page)
            self.assertTrue(st["hasGrid"], st)
            self.assertFalse(st["hasDash"])
            self.assertNotEqual(st["page"], "dash")
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
