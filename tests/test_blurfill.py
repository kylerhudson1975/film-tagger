"""Blur fill to 2:3 (blurfill.py + Edit poster endpoints): 2:3 canvas at the original's resolution (width cap 2000),
wide images get space above/below, tall-narrow ones left/right, position top/center/bottom, already-2:3 refused,
save = protected custom poster with the previous one backed up (Restore previous) and Last edited bumped.
Synthetic images only, temp DB. Run: python tests/test_blurfill.py"""
import io, json, os, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
os.environ["FILMTAGGER_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, ROOT)
from PIL import Image
import db, app as A, blurfill
A.kick_focus = lambda: None

def png(w, h, color=(200, 40, 40)):
    b = io.BytesIO(); Image.new("RGB", (w, h), color).save(b, "PNG"); return b.getvalue()
def size(data): return Image.open(io.BytesIO(data)).size

class BlurFill(unittest.TestCase):
    def test_wide_canvas_keeps_width(self):
        out, info = blurfill.blur_fill(png(1200, 500))
        self.assertEqual(size(out), (1200, 1800)); self.assertEqual(info["axis"], "y")
        self.assertEqual((info["sharp_w"], info["sharp_h"]), (1200, 500))
    def test_tall_narrow_canvas_keeps_height(self):
        out, info = blurfill.blur_fill(png(300, 900))
        self.assertEqual(size(out), (600, 900)); self.assertEqual(info["axis"], "x")
    def test_width_cap(self):
        out, _ = blurfill.blur_fill(png(3000, 1000)); self.assertEqual(size(out), (2000, 3000))
        out, _ = blurfill.blur_fill(png(500, 4000)); self.assertEqual(size(out)[0], 2000); self.assertAlmostEqual(size(out)[0] / size(out)[1], 2 / 3, places=2)
    def test_already_23_refused(self):
        with self.assertRaises(ValueError): blurfill.blur_fill(png(600, 900))
    def test_original_is_sharp_and_positioned(self):
        src = png(1200, 600, (250, 10, 10))
        for pos, y0 in (("top", 0), ("center", 600), ("bottom", 1200)):
            out, _ = blurfill.blur_fill(src, pos); im = Image.open(io.BytesIO(out)).convert("RGB")
            mid = im.getpixel((600, y0 + 300)); self.assertTrue(all(abs(a - b) <= 6 for a, b in zip(mid, (250, 10, 10))), (pos, mid))
            outside_y = 1700 if pos == "top" else 100
            bg = im.getpixel((600, outside_y)); self.assertLess(bg[0], 200, (pos, bg))   # darkened background
    def test_bad_image(self):
        with self.assertRaises(ValueError): blurfill.blur_fill(b"not an image")

class Endpoints(unittest.TestCase):
    def setUp(self):
        self.c = db.connect(); self.cl = A.app.test_client()
        self.fid = self.c.execute("INSERT INTO films(title,kind,edited_fields,updated_at,added_at) VALUES('BF','movie','[]',1000.0,?)", (time.time(),)).lastrowid
        os.makedirs(A.POSTERS_DIR, exist_ok=True)
        name = f"film-{self.fid}-src.png"; open(os.path.join(A.POSTERS_DIR, name), "wb").write(png(1200, 500))
        self.c.execute("UPDATE films SET custom_poster=? WHERE id=?", ("/posters/" + name, self.fid)); self.c.commit(); self.orig = "/posters/" + name
    def row(self): return self.c.execute("SELECT custom_poster, edited_fields, updated_at FROM films WHERE id=?", (self.fid,)).fetchone()
    def test_preview_does_not_change_anything(self):
        r = self.cl.get(f"/api/films/{self.fid}/posteredit/blurfill?pos=top")
        self.assertEqual(r.status_code, 200); self.assertEqual(size(r.data), (1200, 1800))
        self.assertEqual(json.loads(r.headers["X-FT-Blurfill"])["position"], "top")
        self.assertEqual(self.row()[0], self.orig); self.assertEqual(self.row()[2], 1000.0)
    def test_save_protects_backs_up_and_bumps(self):
        r = self.cl.post(f"/api/films/{self.fid}/posteredit/blurfill", json={"pos": "center"})
        self.assertEqual(r.status_code, 200)
        cp, ed, upd = self.row()
        self.assertNotEqual(cp, self.orig); self.assertIn("custom_poster", json.loads(ed)); self.assertGreater(upd, 1000.0)
        self.assertEqual(size(open(os.path.join(A.POSTERS_DIR, os.path.basename(cp)), "rb").read()), (1200, 1800))
        self.assertTrue(db.get_setting(self.c, A._fp_prev_key(self.fid)))
        self.assertEqual(size(open(os.path.join(A.POSTERS_DIR, "backup", os.path.basename(self.orig)), "rb").read()), (1200, 500))
        j = self.cl.post(f"/api/films/{self.fid}/findposters/restore", json={}); self.assertEqual(j.status_code, 200)
        self.assertEqual(self.row()[0], self.orig)   # Restore previous put the pre-blur-fill poster back

class Ui(unittest.TestCase):
    def test_button_in_poster_editor_only(self):
        h = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
        self.assertIn("opt.mode=='poster'?bfBtnHtml(opt.W,opt.H):''", h)
        for s in ("Blur fill to 2:3", "Save as poster", "function bfCancel", "bfPos('"): self.assertIn(s, h)

if __name__ == "__main__": unittest.main()
