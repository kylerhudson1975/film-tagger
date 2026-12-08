"""Blur fill to 2:3: put a poster that is not 2:3 (wide, or tall and narrow) on a 2:3 canvas whose background is a
heavily blurred, darkened, cover-scaled copy of the same image, with the original sharp and unchanged in the middle.
No AI. Pillow only. Run by the Edit poster tool (preview, then Save as poster)."""
import io
from PIL import Image, ImageFilter, ImageOps

RATIO = 2 / 3          # width / height of a poster
MAX_W = 2000           # canvas width cap
BLUR_AT_2000 = 40      # Gaussian radius in px when the canvas is 2000 px wide (scaled with the canvas)
DARKEN = 0.60          # background brightness (0.60 = 40% darker)
POSITIONS = ("top", "center", "bottom")
TOL = 0.01             # within 1% of 2:3 counts as already 2:3

def is_23(w, h):
    return abs(w / h - RATIO) <= RATIO * TOL

def plan(w, h):
    """-> dict(cw, ch, ow, oh, axis): canvas size, the size the (possibly shrunk) original is pasted at, and the axis
    the extra space is added on ('y' = above/below a wide image, 'x' = left/right of a tall-narrow one)."""
    if w / h > RATIO:          # wide: keep the width, grow the height
        cw, ch, axis = w, round(w * 1.5), "y"
    else:                      # tall-narrow: keep the height, grow the width
        cw, ch, axis = round(h * RATIO), h, "x"
    s = min(1.0, MAX_W / cw)
    cw, ch = round(cw * s), round(ch * s)
    return dict(cw=cw, ch=ch, ow=min(cw, round(w * s)), oh=min(ch, round(h * s)), axis=axis)

def _cover(im, cw, ch):
    s = max(cw / im.width, ch / im.height)
    bg = im.resize((max(cw, round(im.width * s)), max(ch, round(im.height * s))), Image.LANCZOS)
    x, y = (bg.width - cw) // 2, (bg.height - ch) // 2
    return bg.crop((x, y, x + cw, y + ch))

def _offset(free, position):
    return 0 if position == "top" else free if position == "bottom" else free // 2

def blur_fill(data, position="center"):
    """Original image bytes -> (jpeg bytes, info dict). Raises ValueError if it is already 2:3 or unreadable."""
    position = position if position in POSITIONS else "center"
    try:
        im = Image.open(io.BytesIO(data)); im = ImageOps.exif_transpose(im)
    except Exception:
        raise ValueError("Could not read the poster")
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); base = Image.new("RGB", im.size, (0, 0, 0)); base.paste(im, mask=im.split()[-1]); im = base
    else:
        im = im.convert("RGB")
    w, h = im.size
    if is_23(w, h): raise ValueError("This poster is already 2:3")
    p = plan(w, h); cw, ch = p["cw"], p["ch"]
    bg = _cover(im, cw, ch).filter(ImageFilter.GaussianBlur(BLUR_AT_2000 * cw / 2000))
    bg = Image.eval(bg, lambda v: int(v * DARKEN))
    fg = im if (im.width, im.height) == (p["ow"], p["oh"]) else im.resize((p["ow"], p["oh"]), Image.LANCZOS)
    if p["axis"] == "y":
        x, y = (cw - fg.width) // 2, _offset(ch - fg.height, position)
    else:
        x, y = _offset(cw - fg.width, position), (ch - fg.height) // 2
    # soft drop shadow behind the sharp image, then a short feather so the edge is not a hard sticker line
    unit = cw / 1000
    sh = Image.new("L", (cw, ch), 0)
    sh.paste(150, (x, y, x + fg.width, y + fg.height))
    sh = sh.filter(ImageFilter.GaussianBlur(max(6, 14 * unit)))
    bg = Image.composite(Image.new("RGB", (cw, ch), (0, 0, 0)), bg, sh)
    f = max(2, round(5 * unit))
    mask = Image.new("L", fg.size, 255)
    if p["axis"] == "y":   # feather the top and bottom edges (and the sides only if they are not the canvas edge)
        for i in range(f):
            a = int(255 * (i + 0.5) / f)
            if y > 0: mask.paste(a, (0, i, fg.width, i + 1))
            if y + fg.height < ch: mask.paste(a, (0, fg.height - 1 - i, fg.width, fg.height - i))
    else:
        for i in range(f):
            a = int(255 * (i + 0.5) / f)
            if x > 0: mask.paste(a, (i, 0, i + 1, fg.height))
            if x + fg.width < cw: mask.paste(a, (fg.width - 1 - i, 0, fg.width - i, fg.height))
    bg.paste(fg, (x, y), mask)
    out = io.BytesIO(); bg.save(out, "JPEG", quality=95, subsampling=0)
    return out.getvalue(), dict(width=cw, height=ch, orig_w=w, orig_h=h, axis=p["axis"], position=position,
                                sharp_w=fg.width, sharp_h=fg.height)
