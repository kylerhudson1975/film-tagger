"""Edit-window Cast: top-billed 15 plus a Show all N scrollable, filterable list.
DOM/CSS measurements only; no screenshots and no poster images."""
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


class FullCastHtml(unittest.TestCase):
    def test_show_all_markup_exists(self):
        self.assertIn("const CAST_SHOW=15;", INDEX)
        self.assertIn("function toggleCastAll()", INDEX)
        self.assertIn("function filterCastAll()", INDEX)
        self.assertIn("Show all ${names.length}", INDEX)
        self.assertIn("id=castAllQ", INDEX)
        self.assertIn("#castAllList{max-height:240px;overflow:auto}", INDEX)


def _names(n=22):
    return [f"Actor {i:02d}" for i in range(n)]


def _stub_page(n=22):
    css = re.search(r"<style>(.*?)</style>", INDEX, re.S).group(1)
    js = "\n".join([
        "const $=id=>document.getElementById(id), esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));",
        "const jsq=s=>esc(String(s??'').replace(/\\\\/g,'\\\\\\\\').replace(/'/g,\"\\\\'\"));",
        "const ROLES={director:['director','Director'],cast:['actor','Cast']};",
        "function filterPerson(){}",
        _slice_fn("function castRoleMap(", "function splitPeople("),
        _slice_fn("function splitPeople(", "function peopleNameKey("),
        _slice_fn("function peopleNameKey(", "function castRoleFor("),
        _slice_fn("function castRoleFor(", "const CAST_SHOW=15;"),
        _slice_fn("const CAST_SHOW=15;", "async function pAC("),
    ])
    names = _names(n)
    roles = {names[i]: f"Role {i:02d}" for i in range(n)}
    # Build the field the same way the Edit window does.
    return f"""<!doctype html>
<html><head><meta charset=utf-8><style>{css}
body{{margin:0;background:#111;color:#eee;font:14px sans-serif}}
#mbox{{position:relative;width:min(900px,96vw);padding:18px;background:#1a1d24}}
</style></head>
<body>
<div id=mbox>
<div id=castMount></div>
</div>
<script>
{js}
const NAMES = {names!r};
const FILM = {{cast_: NAMES.join(', '), cast_roles: {roles!r}}};
document.getElementById('castMount').innerHTML = peopleField(FILM, 'cast_', 'cast');
</script>
</body></html>"""


class FullCastUi(unittest.TestCase):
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

    def _page(self, n=22, width=1400):
        ctx = self._browser.new_context(viewport={"width": width, "height": 900})
        page = ctx.new_page()
        page.route(re.compile(r".*\\.(png|jpe?g|gif|webp|svg)(\\?.*)?$", re.I), lambda r: r.abort())
        page.set_content(_stub_page(n), wait_until="load")
        return ctx, page

    def test_preview_is_15_and_show_all_opens_filterable_list(self):
        ctx, page = self._page(22)
        try:
            info = page.evaluate(
                """() => {
                  const prev = document.getElementById('pv_cast_');
                  const hidden = document.getElementById('e_cast_');
                  const btn = document.getElementById('castShowAll');
                  const box = document.getElementById('castAllBox');
                  const links = [...prev.querySelectorAll('a')].map(a => a.textContent.trim());
                  const listH = getComputedStyle(document.getElementById('castAllList')).maxHeight;
                  return {
                    previewNames: links.filter(t => !/^Show all/.test(t)),
                    btn: btn && btn.textContent.trim(),
                    boxDisplay: box && box.style.display,
                    hiddenCount: (hidden.value.split(',').map(s=>s.trim()).filter(Boolean)).length,
                    listMaxHeight: listH,
                    previewHas16: prev.textContent.includes('Actor 15'),
                    previewHas16thLink: links.includes('Actor 15'),
                  };
                }"""
            )
            self.assertEqual(info["btn"], "Show all 22")
            self.assertEqual(len(info["previewNames"]), 15)
            self.assertEqual(info["previewNames"][0], "Actor 00")
            self.assertEqual(info["previewNames"][-1], "Actor 14")
            self.assertFalse(info["previewHas16thLink"])
            self.assertEqual(info["hiddenCount"], 22)
            self.assertEqual(info["boxDisplay"], "none")
            self.assertEqual(info["listMaxHeight"], "240px")

            page.click("#castShowAll")
            opened = page.evaluate(
                """() => ({
                  display: document.getElementById('castAllBox').style.display,
                  btn: document.getElementById('castShowAll').textContent.trim(),
                  rows: document.querySelectorAll('#castAllList .cast-all-row').length,
                  focused: document.activeElement && document.activeElement.id,
                  listOverflow: getComputedStyle(document.getElementById('castAllList')).overflow,
                  listH: Math.round(document.getElementById('castAllList').getBoundingClientRect().height),
                  has16: !!Array.from(document.querySelectorAll('#castAllList .cast-all-row')).find(r => r.textContent.includes('Actor 15')),
                  role17: (Array.from(document.querySelectorAll('#castAllList .cast-all-row')).find(r => r.textContent.includes('Actor 17'))||{}).textContent || '',
                })"""
            )
            self.assertNotEqual(opened["display"], "none")
            self.assertEqual(opened["btn"], "Hide full list")
            self.assertEqual(opened["rows"], 22)
            self.assertEqual(opened["focused"], "castAllQ")
            self.assertIn(opened["listOverflow"], ("auto", "scroll", "overlay"))
            self.assertLessEqual(opened["listH"], 250)
            self.assertTrue(opened["has16"])
            self.assertIn("as Role 17", opened["role17"])

            page.fill("#castAllQ", "actor 17")
            filtered = page.evaluate(
                """() => {
                  const rows = [...document.querySelectorAll('#castAllList .cast-all-row')];
                  return {
                    visible: rows.filter(r => !r.classList.contains('hid')).map(r => r.textContent.trim()),
                    hidden: rows.filter(r => r.classList.contains('hid')).length,
                  };
                }"""
            )
            self.assertEqual(len(filtered["visible"]), 1)
            self.assertIn("Actor 17", filtered["visible"][0])
            self.assertEqual(filtered["hidden"], 21)

            # Filter by character name too
            page.fill("#castAllQ", "role 03")
            by_role = page.evaluate(
                """() => [...document.querySelectorAll('#castAllList .cast-all-row')]
                    .filter(r => !r.classList.contains('hid')).map(r => r.textContent.trim())"""
            )
            self.assertEqual(len(by_role), 1)
            self.assertIn("Actor 03", by_role[0])
        finally:
            ctx.close()

    def test_short_cast_has_no_show_all(self):
        ctx, page = self._page(8)
        try:
            info = page.evaluate(
                """() => ({
                  btn: document.getElementById('castShowAll'),
                  box: document.getElementById('castAllBox'),
                  links: [...document.querySelectorAll('#pv_cast_ a')].map(a => a.textContent.trim()),
                })"""
            )
            self.assertIsNone(info["btn"])
            self.assertIsNone(info["box"])
            self.assertEqual(len(info["links"]), 8)
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
