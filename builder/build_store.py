import os
"""Builds the walk-through stores (100/300/500 m2) from the final brand-street floor plans.

Usage: python builder/build_store.py [100 300 500]
Needs Pillow only. Writes assets/store-<size>.js, the sign atlas, floor and ceiling textures and
their base64 copies in assets/embed (the tour also opens from file://).

Coordinates are metres, origin at the front-left inside corner, y toward the back, z up — the
same frame as drafts/plan_street.py, whose layout() supplies every zone edge and fixture rect.
"""
import base64, gzip, heapq, io, json, math, os, random, struct, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "drafts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_street import VARIANTS, BRANDS, BRAND_SUB, STUDIO, layout  # noqa: E402
import packs  # noqa: E402

H = 3.1                     # ceiling height (render.js reflects inside a W x D x 3.1 box)
CELL = .07                  # collision grid
FB, FR = r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf"
GI, GB = r"C:\Windows\Fonts\georgiai.ttf", r"C:\Windows\Fonts\georgiab.ttf"
SEG = r"C:\Windows\Fonts\segoeuib.ttf"
# Light brand palettes taken from each logo colour: accent (logo) and light (fixture body).
BRAND_COLORS = ["#e9a800", "#2b4c94", "#5b3fa6", "#3f9a4a", "#e3197c", "#2f8a4c", "#d7262b"]   # LACTO-FIT yellow, OPTIZEN navy, DAYS ON purple, KeyCleo green, EVERCOLLAGEN magenta, BNRThin green, EXTREME red
BRAND_LIGHT = ["#fbe7a6", "#cdd8ef", "#ddd3f1", "#cfe8cf", "#f9cfe3", "#cfe6d4", "#f3cfcf"]
RY, RY_DARK = "#1d5bab", "#14427e"                      # Ready Young logo blue
# K-Beauty uses the ver01 HEY! BEAUTY lavender with dark serif lettering
KB, KB_DARK, KB_INK = "#d9ccf3", "#b9a3e6", "#2a2438"
GZ = r"C:\Windows\Fonts\georgiaz.ttf"
# Brand identity: English wordmark and the typeface that reads closest to each logo
BRAND_BI = [("CKD HEALTHCARE", GB), ("WZBIO", SEG), ("DAYS ON", GB), ("NeuMed", SEG), ("EVERCOLLAGEN", GZ), ("BNRThin", SEG), ("EXTREME", SEG)]
ZONE_NAMES = {"front": "입구", "health": "건강기능식품 스트리트", "live": "라이브 스튜디오",
              "beauty": "K-Beauty Zone", "ready": "레디영", "checkout": "결제·포장"}
ZONE_COLORS = {"front": "#aaa69b", "health": "#e0b250", "live": "#a49dba", "beauty": "#d9a3b4",
               "ready": "#1d5bab", "checkout": "#c5b49a"}
# Catalog ids in the original packages atlas (kept from ver01).
BEAUTY_SKUS = list(range(0, 12)) + list(range(25, 33))
CKD_SKUS = [12, 13, 21, 22, 23, 24]
WZ_SKUS = [14, 15, 16, 17, 18, 19, 20]


def font(path, size):
    return ImageFont.truetype(path, max(6, int(size)))


def lin(hexcol):
    """sRGB hex -> linear rgb (render.js converts the group colour back to sRGB)."""
    h = hexcol.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
    return out


def norm(v):
    l = math.sqrt(sum(c * c for c in v)) or 1
    return [c / l for c in v]


# --------------------------------------------------------------------------------------------
# Sign atlas
class Atlas:
    def __init__(self, w=4096, h=4096):
        self.img = Image.new("RGB", (w, h), "#ffffff")
        self.w, self.h = w, h
        self.x = self.y = self.row = 0
        self.rects = {}

    def add(self, key, img):
        if key in self.rects:
            return self.rects[key]
        iw, ih = img.size
        if self.x + iw > self.w:
            self.x, self.y, self.row = 0, self.y + self.row + 4, 0
        if self.y + ih > self.h:
            raise RuntimeError("atlas full")
        self.img.paste(img, (self.x, self.y))
        r = [(self.x + .5) / self.w, (self.y + .5) / self.h, (iw - 1) / self.w, (ih - 1) / self.h]
        self.rects[key] = r
        self.x += iw + 4
        self.row = max(self.row, ih)
        return r


def fit(d, text, path, max_w, size):
    while size > 7 and d.textlength(text, font=font(path, size)) > max_w:
        size -= 1
    return font(path, size)


def panel(w_m, h_m, bg, lines, ppm=260, max_px=1800, border=None, align="mm", stripe=None):
    """A printed panel sized to its physical aspect. lines: (text, fontpath, rel_size, colour, rel_y)."""
    s = min(ppm, max_px / max(w_m, h_m))
    w, h = max(8, round(w_m * s)), max(8, round(h_m * s))
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    if stripe:
        col, frac, where = stripe
        if where == "bottom":
            d.rectangle((0, h * (1 - frac), w, h), fill=col)
        elif where == "left":
            d.rectangle((0, 0, w * frac, h), fill=col)
        else:
            d.rectangle((0, 0, w, h * frac), fill=col)
    if border:
        d.rectangle((2, 2, w - 3, h - 3), outline=border, width=max(2, h // 40))
    for text, path, rel, col, ry, *rest in lines:
        rx = rest[0] if rest else .5
        anchor = rest[1] if len(rest) > 1 else "mm"
        f = fit(d, text, path, w * (.9 if anchor == "mm" else .9 - rx), h * rel)
        d.text((w * rx, h * ry), text, font=f, fill=col, anchor=anchor)
    return img


BRAND_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand_assets")
BRAND_PHOTOS = [["ckd_1.png", "ckd_2.png", "ckd_3.png", "ckd_4.jpg"], ["wz_1.png", "wz_2.png", "wz_3.png", "wz_4.png"],
                ["days_1.png", "days_2.png", "days_3.png"], ["neu_1.png", "neu_2.png"], ["ever_1.jpg"],
                ["bnr_1.png"], ["ext_1.png"]]
PHOTO_CROP = {"bnr_1.png": (10, 95, 235, 470), "ext_1.png": (30, 600, 705, 1005)}


def brand_photo(name):
    im = Image.open(os.path.join(BRAND_ASSETS, name)).convert("RGBA")
    if name in PHOTO_CROP:
        im = im.crop(PHOTO_CROP[name])
    bg = Image.new("RGBA", im.size, "#ffffff")
    bg.alpha_composite(im)
    return bg.convert("RGB")


def paste_fit(img, photo, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    p = photo.copy()
    p.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
    img.paste(p, (x0 + (x1 - x0 - p.width) // 2, y0 + (y1 - y0 - p.height) // 2))


def brand_header(i, w_m, h_m, col, name, wordmark, wfont, sub, ppm=320):
    """Header sign: official brand name in the packaging colour, with the real product shots either side."""
    s = min(ppm, 1800 / max(w_m, h_m))
    w, h = max(8, round(w_m * s)), max(8, round(h_m * s))
    img = Image.new("RGB", (w, h), "#ffffff")
    d = ImageDraw.Draw(img)
    d.rectangle((0, h * .9, w, h), fill=col)
    ph = BRAND_PHOTOS[i]
    paste_fit(img, brand_photo(ph[0]), (w * .02, h * .06, w * .2, h * .86))
    paste_fit(img, brand_photo(ph[-1] if len(ph) > 1 else ph[0]), (w * .8, h * .06, w * .98, h * .86))
    fw = fit(d, name, FB, w * .56, int(h * .42))
    d.text((w / 2, h * .36), name, font=fw, fill=col, anchor="mm")
    fs = fit(d, f"{wordmark}  ·  {sub}", FB, w * .56, int(h * .15))
    d.text((w / 2, h * .74), f"{wordmark}  ·  {sub}", font=fs, fill="#5d574b", anchor="mm")
    return img


def brand_counter_face(i, w_m, h_m, col, name, wordmark, ppm=300):
    """Counter front: a row of the brand's real product shots over a colour band with the brand name."""
    s = min(ppm, 1800 / max(w_m, h_m))
    w, h = max(8, round(w_m * s)), max(8, round(h_m * s))
    img = Image.new("RGB", (w, h), "#ffffff")
    d = ImageDraw.Draw(img)
    ph = BRAND_PHOTOS[i]
    n = len(ph)
    for k, f in enumerate(ph):
        paste_fit(img, brand_photo(f), (w * k / n + 4, 4, w * (k + 1) / n - 4, h * .66))
    d.rectangle((0, h * .7, w, h), fill=col)
    ft = fit(d, f"{name}  {wordmark}", FB, w * .9, int(h * .2))
    d.text((w / 2, h * .85), f"{name}  {wordmark}", font=ft, fill="#ffffff", anchor="mm")
    return img


def ry_logo(w_m, h_m, bg, fg, sub=None, ppm=300):
    """Ready Young sign after its logo: blue rounded-cross badge followed by the word 레디영."""
    s = min(ppm, 1800 / max(w_m, h_m))
    w, h = max(8, round(w_m * s)), max(8, round(h_m * s))
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    cy = h * (.4 if sub else .5)
    f = fit(d, "레디영", FB, w * .5, int(h * (.46 if sub else .62)))
    tw = d.textlength("레디영", font=f)
    r = h * (.2 if sub else .26)
    x0 = (w - (2 * r + r * .6 + tw)) / 2
    cx = x0 + r
    t = r * .42
    lw = max(2, int(r * .2))
    d.rounded_rectangle((cx - t, cy - r, cx + t, cy + r), t * .6, outline=fg, width=lw)
    d.rounded_rectangle((cx - r, cy - t, cx + r, cy + t), t * .6, outline=fg, width=lw)
    d.rectangle((cx - t + lw, cy - t + lw, cx + t - lw, cy + t - lw), fill=bg)
    d.text((x0 + 2 * r + r * .6, cy), "레디영", font=f, fill=fg, anchor="lm")
    if sub:
        fs = fit(d, sub, FB, w * .86, int(h * .17))
        d.text((w / 2, h * .8), sub, font=fs, fill=fg, anchor="mm")
    return img


# --------------------------------------------------------------------------------------------
# Geometry
class Mesh:
    def __init__(self):
        self.groups = {}
        self.order = []

    def g(self, color, mode=0, rect=None, finish="matte", e=0.0, feature=None):
        key = (tuple(round(c, 5) for c in color), mode, tuple(rect) if rect else None, finish, e, feature)
        if key not in self.groups:
            self.groups[key] = []
            self.order.append(key)
        return key

    def tri(self, key, verts):
        self.groups[key].extend(verts)

    def quad(self, key, p0, ux, uy, n=None, ao=None, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        p1 = [p0[i] + ux[i] for i in range(3)]
        p2 = [p0[i] + ux[i] + uy[i] for i in range(3)]
        p3 = [p0[i] + uy[i] for i in range(3)]
        if n is None:
            n = norm([ux[1] * uy[2] - ux[2] * uy[1], ux[2] * uy[0] - ux[0] * uy[2], ux[0] * uy[1] - ux[1] * uy[0]])
        pts = [p0, p1, p2, p3]
        v = [(*p, *n, *uv[i], ao if ao is not None else ambient(p, n)) for i, p in enumerate(pts)]
        self.tri(key, [v[0], v[1], v[2], v[0], v[2], v[3]])

    def box(self, key, x0, y0, z0, x1, y1, z1, skip=(), top=None):
        if x1 < x0: x0, x1 = x1, x0
        if y1 < y0: y0, y1 = y1, y0
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        faces = {
            "-y": ([x0, y0, z0], [dx, 0, 0], [0, 0, dz], [0, -1, 0]),
            "+y": ([x1, y1, z0], [-dx, 0, 0], [0, 0, dz], [0, 1, 0]),
            "-x": ([x0, y1, z0], [0, -dy, 0], [0, 0, dz], [-1, 0, 0]),
            "+x": ([x1, y0, z0], [0, dy, 0], [0, 0, dz], [1, 0, 0]),
            "+z": ([x0, y0, z1], [dx, 0, 0], [0, dy, 0], [0, 0, 1]),
            "-z": ([x0, y1, z0], [dx, 0, 0], [0, -dy, 0], [0, 0, -1]),
        }
        for name, (p, ux, uy, n) in faces.items():
            if name in skip:
                continue
            self.quad(top if (top and name == "+z") else key, p, ux, uy, n)

    def cyl(self, key, cx, cy, z0, z1, r, seg=16, caps=True):
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            p0 = [cx + r * math.cos(a0), cy + r * math.sin(a0), z0]
            p1 = [cx + r * math.cos(a1), cy + r * math.sin(a1), z0]
            n0 = [math.cos(a0), math.sin(a0), 0]
            n1 = [math.cos(a1), math.sin(a1), 0]
            v = [(*p0, *n0, i / seg, 0, ambient(p0, n0)), (*p1, *n1, (i + 1) / seg, 0, ambient(p1, n1)),
                 (p1[0], p1[1], z1, *n1, (i + 1) / seg, 1, 1.), (p0[0], p0[1], z1, *n0, i / seg, 1, 1.)]
            self.tri(key, [v[0], v[1], v[2], v[0], v[2], v[3]])
            if caps:
                for z, nz in ((z1, 1), (z0, -1)):
                    self.tri(key, [(cx, cy, z, 0, 0, nz, .5, .5, 1.), (p0[0], p0[1], z, 0, 0, nz, 0, 0, 1.),
                                   (p1[0], p1[1], z, 0, 0, nz, 1, 0, 1.)])

    def pack(self, origin, extent):
        groups, buf = [], bytearray()
        for key in self.order:
            verts = self.groups[key]
            if not verts:
                continue
            color, mode, rect, finish, e, feature = key
            g = {"n": len(verts), "c": list(color), "m": mode, "tex": "", "wood": False, "e": e, "finish": finish}
            if rect:
                g["rect"] = list(rect)
            if feature:
                g["feature"] = feature
            groups.append(g)
            for x, y, z, nx, ny, nz, u, v, ao in verts:
                q = [min(65535, max(0, round((p - o) / s * 65535))) for p, o, s in zip((x, y, z), origin, extent)]
                nb = [max(-127, min(127, round(c * 127))) for c in (nx, ny, nz)]
                buf += struct.pack("<3H3bB2H", *q, *nb, max(0, min(255, round(ao * 255))),
                                   min(65535, max(0, round(u * 65535))), min(65535, max(0, round(v * 65535))))
        return groups, bytes(buf)


def ambient(p, n):
    """Cheap occlusion: darker toward the floor and on faces looking down."""
    z = p[2]
    a = .42 + .58 * min(1, max(0, z) / .55)
    if n[2] < -.5:
        a *= .72
    if z > H - .05:
        a = .95
    return max(.25, min(1, a))


# --------------------------------------------------------------------------------------------
class Store:
    def __init__(self, size):
        self.size = size
        self.v = VARIANTS[size]
        self.W, self.D = self.v["W"], self.v["D"]
        self.L = layout(**self.v)
        self.mesh = Mesh()
        self.atlas = Atlas()
        self.products = []
        self.foot = []          # fixture footprints (x0,y0,x1,y1) for the map, shadows and collision
        self.lights = []
        self.rng = random.Random(size)
        self.skus = None

    # ---- helpers
    def col(self, hexcol, mode=0, finish="matte", e=0.0, feature=None):
        return self.mesh.g(lin(hexcol), mode, None, finish, e, feature)

    def printed(self, key, img, feature=None, finish="matte"):
        rect = self.atlas.add(key, img)
        return self.mesh.g([.8, .8, .8], 1, rect, finish, .35, feature)

    def footprint(self, x0, y0, x1, y1):
        self.foot.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def sign_face(self, key, img, cx, cy, z0, w, h, facing, depth=0.0, feature=None):
        """Printed rectangle centred at (cx,cy) facing direction 'facing' (unit 2D vector)."""
        fx, fy = facing
        sx, sy = -fy, fx                      # to the viewer's right when looking at the face
        p0 = [cx - sx * w / 2 + fx * depth, cy - sy * w / 2 + fy * depth, z0]
        self.mesh.quad(self.printed(key, img, feature), p0, [sx * w, sy * w, 0], [0, 0, h], [fx, fy, 0], ao=1.)

    # ---- products
    def sku_dims(self, sid, max_h):
        sku = self.skus[sid]
        shape, aspect = sku["shape"], sku["aspect"]
        base = {"drop": .11, "toner": .16, "jar": .065, "tube": .15, "pump": .15, "tin": .125,
                "box": .12 if aspect > 1 else .16, "vial": .11, "airless": .14}[shape]
        h = min(base, max_h)
        w = h * aspect
        if shape == "box" and w > .2:
            w, h = .2, .2 / aspect
        dfac = {"tube": .5, "pump": .65, "box": .38}.get(shape, .95)
        return w, w * dfac if shape != "box" else max(.04, w * dfac), h

    def row(self, x0, y0, x1, y1, z, angle, pool, depth=.36, max_h=.26, gap=.012, facings=(2, 5), rows=2):
        """Fill a shelf whose front edge runs (x0,y0)->(x1,y1); products face (sin a, cos a)."""
        fx, fy = math.sin(angle), math.cos(angle)
        length = math.hypot(x1 - x0, y1 - y0)
        if length < .05:
            return
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        t = .03
        while t < length - .03:
            sid = self.rng.choice(pool)
            w, d, h = self.sku_dims(sid, max_h)
            n = self.rng.randint(*facings)
            for _ in range(n):
                if t + w > length - .02:
                    break
                for r in range(rows):
                    back = .02 + d / 2 + r * (d + .01)
                    if back + d / 2 > depth:
                        break
                    cx = x0 + ux * (t + w / 2) - fx * back
                    cy = y0 + uy * (t + w / 2) - fy * back
                    self.products.append([sid, round(cx, 4), round(cy, 4), round(z, 4), round(w, 4), round(d, 4),
                                          round(h, 4), round(angle, 5), .82, 1.0])
                t += w + gap * .5
            t += gap * 2.5

    # ---- fixtures
    def shelf_unit(self, x0, y0, x1, y1, facing, pool, height=2.45, levels=(.12, .5, .88, 1.26, 1.64, 2.02),
                   back_col="#f2efe9", shelf_col="#f7f5f1", edge_col=None, depth=None, header=None, fluted=False,
                   max_h=.27, plinth="#d9d4ca", bulkhead=True):
        """Wall bay: back panel on the wall side, shelves facing 'facing' (+x,-x,-y)."""
        fx, fy = facing
        self.footprint(x0, y0, x1, y1)
        bx0, by0, bx1, by1 = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        depth = depth or ((bx1 - bx0) if fx else (by1 - by0))
        # back panel (against the wall)
        bp = .04
        if fx > 0: back = (bx0, by0, bx0 + bp, by1)
        elif fx < 0: back = (bx1 - bp, by0, bx1, by1)
        else: back = (bx0, by1 - bp, bx1, by1)
        self.mesh.box(self.col(back_col), back[0], back[1], 0, back[2], back[3], height)
        if fluted:
            # fluted face: st.x runs across the bay so the shader draws vertical flutes
            key = self.col(back_col, 28)
            if fx:
                xf = (back[2] + .002) if fx > 0 else (back[0] - .002)
                y_a, y_b = (by0, by1) if fx > 0 else (by1, by0)
                self.mesh.quad(key, [xf, y_a, 0], [0, y_b - y_a, 0], [0, 0, height], [fx, 0, 0])
            else:
                self.mesh.quad(key, [bx1, back[1] - .002, 0], [bx0 - bx1, 0, 0], [0, 0, height], [0, -1, 0])
        # plinth
        if fx > 0: pl = (bx0 + bp, by0, bx0 + depth - .02, by1)
        elif fx < 0: pl = (bx1 - depth + .02, by0, bx1 - bp, by1)
        else: pl = (bx0, by1 - depth + .02, bx1, by1 - bp)
        upl = pl                                          # uprights use the full depth; the plinth is set back 5 mm inside them
        if fx: pl = (pl[0] + (.005 if fx < 0 else 0), pl[1] + .027, pl[2] - (.005 if fx > 0 else 0), pl[3] - .027)
        else: pl = (pl[0] + .027, pl[1] + .005, pl[2] - .027, pl[3])
        self.mesh.box(self.col(plinth), *pl[:2], 0, *pl[2:], .1)
        # side uprights
        up = self.col("#d8d3ca")
        if fx:
            for yy in (by0, by1 - .025):
                self.mesh.box(up, upl[0], yy, 0, upl[2], yy + .025, height - .02)
        else:
            for xx in (bx0, bx1 - .025):
                self.mesh.box(up, xx, upl[1], 0, xx + .025, upl[3], height - .02)
        shelf = self.col(shelf_col, 11)
        edge = self.col(edge_col or "#c9c3b7")
        for lv in levels:
            sd = .36 if lv > .3 else depth - .06
            if fx > 0: s = (bx0 + bp, by0 + .025, bx0 + bp + sd, by1 - .025)
            elif fx < 0: s = (bx1 - bp - sd, by0 + .025, bx1 - bp, by1 - .025)
            else: s = (bx0 + .025, by1 - bp - sd, bx1 - .025, by1 - bp)
            self.mesh.box(shelf, s[0], s[1], lv - .025, s[2], s[3], lv)
            # price rail
            # price rail sits proud of the shelf front and top (no coplanar faces, so no z-fighting while walking)
            if fx > 0: self.mesh.box(edge, s[2], s[1] + .002, lv - .05, s[2] + .012, s[3] - .002, lv + .006)
            elif fx < 0: self.mesh.box(edge, s[0] - .012, s[1] + .002, lv - .05, s[0], s[3] - .002, lv + .006)
            else: self.mesh.box(edge, s[0] + .002, s[1] - .012, lv - .05, s[2] - .002, s[1], lv + .006)
            if pool:
                clearance = (levels[levels.index(lv) + 1] - lv - .06) if lv != levels[-1] else max_h
                angle = math.atan2(fx, fy)
                if fx > 0: self.row(s[2], s[3] - .03, s[2], s[1] + .03, lv, angle, pool, depth=sd, max_h=min(max_h, clearance))
                elif fx < 0: self.row(s[0], s[1] + .03, s[0], s[3] - .03, lv, angle, pool, depth=sd, max_h=min(max_h, clearance))
                else: self.row(s[0] + .03, s[1], s[2] - .03, s[1], lv, angle, pool, depth=sd, max_h=min(max_h, clearance))
        if bulkhead:
            self.bulkhead(bx0, by0, bx1, by1, facing, height, header)

    def globe(self, cx, cy, cz, r, group, seg=18):
        """Sphere from stacked cylinder slices (the mesh only offers boxes, quads and cylinders)."""
        n = 6
        for k in range(n):
            a0, a1 = math.pi * k / n, math.pi * (k + 1) / n
            rr = r * math.sin((a0 + a1) / 2)
            self.mesh.cyl(group, cx, cy, cz - r * math.cos(a0), cz - r * math.cos(a1), rr, seg)

    LEAF_GREENS = ["#8fc06a", "#a3c98a", "#9dbfa4", "#7fb36a", "#b3d08f"]

    def leaf(self, x, y, z, ang, tilt, length, width, color=None):
        """One leaf card (the mode 5 shader cuts the blade out of the quad and tints it)."""
        key = self.mesh.g(lin(color or "#8fc06a"), 5, None, "matte", 0.0, None)
        ca, sa, ct, stt = math.cos(ang), math.sin(ang), math.cos(tilt), math.sin(tilt)
        ux = [sa * ct * length, ca * ct * length, stt * length]
        uy = [ca * width, -sa * width, 0]
        self.mesh.quad(key, [x - uy[0] / 2, y - uy[1] / 2, z], ux, uy)

    def foliage(self, x0, y0, x1, y1, z, count, rng, size=1.0, color=None):
        for _ in range(count):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            self.leaf(x, y, z, rng.uniform(0, 2 * math.pi), math.radians(rng.uniform(25, 70)),
                      rng.uniform(.22, .38) * size, rng.uniform(.07, .11) * size, color or rng.choice(self.LEAF_GREENS))

    def potted(self, x, y, z, kind, rng):
        """A small light ceramic pot with one of five airy plant types."""
        m = self.mesh
        pot = rng.choice(["#fbfaf7", "#f3ede3", "#efe6d8", "#f6f1f7"])
        r = rng.uniform(.085, .11)
        m.cyl(self.col(pot, 24), x, y, z, z + .15, r, 20)
        m.cyl(self.col("#d9cbb4", 24), x, y, z + .145, z + .155, r + .008, 20)       # rim
        top = z + .15
        g = rng.choice(self.LEAF_GREENS)
        if kind == 0:                                     # rosette: short, wide, low leaves
            for k in range(14):
                self.leaf(x, y, top, 2 * math.pi * k / 14 + rng.uniform(-.2, .2), math.radians(rng.uniform(15, 45)), .12, .06, g)
        elif kind == 1:                                   # grass: slim upright blades
            for k in range(18):
                self.leaf(x + rng.uniform(-.03, .03), y + rng.uniform(-.03, .03), top, rng.uniform(0, 6.28),
                          math.radians(rng.uniform(62, 84)), rng.uniform(.28, .42), .025, "#a9cf7f")
        elif kind == 2:                                   # trailing pothos: leaves spill over the rim
            for k in range(12):
                a = rng.uniform(0, 6.28)
                self.leaf(x + math.sin(a) * r * .8, y + math.cos(a) * r * .8, top, a, math.radians(rng.uniform(-55, -10)), rng.uniform(.14, .22), .07, g)
            for k in range(5):
                self.leaf(x, y, top, rng.uniform(0, 6.28), math.radians(rng.uniform(30, 60)), .12, .06, g)
        elif kind == 3:                                   # flowering: leaves plus pink / white petals
            for k in range(8):
                self.leaf(x, y, top, rng.uniform(0, 6.28), math.radians(rng.uniform(20, 50)), .13, .05, g)
            petal = rng.choice(["#f7c9d6", "#ffffff", "#f6d9a8", "#e4d4f6"])
            for f in range(5):
                fx, fy, fz = x + rng.uniform(-.06, .06), y + rng.uniform(-.06, .06), top + rng.uniform(.12, .22)
                m.cyl(self.col("#7fa860", 0), fx, fy, top, fz, .004, 4)
                for k in range(5):
                    self.leaf(fx, fy, fz, 2 * math.pi * k / 5, math.radians(20), .045, .035, petal)
        else:                                             # eucalyptus: airy stems with round sage leaves
            for s_ in range(4):
                a = rng.uniform(0, 6.28)
                for k in range(5):
                    h = top + .05 + k * .06
                    self.leaf(x + math.sin(a) * k * .015, y + math.cos(a) * k * .015, h, a + rng.uniform(-1, 1),
                              math.radians(rng.uniform(10, 40)), .06, .05, "#a8c3b0")

    def trough(self, x0, y0, x1, y1, z):
        """Light pots spaced along the gondola top (airy, not a heavy hedge)."""
        rng = random.Random(int(x0 * 100 + y0 * 7))
        n = max(2, int((y1 - y0) / .7))
        for k in range(n):
            yy = y0 + (y1 - y0) * (k + .5) / n
            self.potted((x0 + x1) / 2 + rng.uniform(-.1, .1), yy, z, rng.randrange(5), rng)

    def floor_plant(self, x, y, h=1.6, pot="#f1eee8"):
        """Potted tree: glossy pot, trunk and three leafy crowns."""
        rng = random.Random(int(x * 31 + y * 17))
        self.footprint(x - .24, y - .24, x + .24, y + .24)
        self.mesh.cyl(self.col(pot, 24), x, y, 0, .46, .24, 24)
        self.mesh.cyl(self.col("#cdbfa8", 0), x, y, .44, .46, .22, 20)
        self.mesh.cyl(self.col("#9a7a5c", 32), x, y, .46, h - .3, .022, 8)
        for k in range(3):
            cz = h - .45 + k * .2
            self.foliage(x - .26, y - .26, x + .26, y + .26, cz, 16, rng, 1.15, rng.choice(["#8fc06a", "#9dc77a", "#a3c98a"]))

    def small_plant(self, x, y, z):
        rng = random.Random(int(x * 53 + y * 11))
        self.potted(x, y, z, 3, rng)

    def pendant(self, x, y, z, r=.15):
        """Opal globe on a black cord, as hung in ver01."""
        cord = self.mesh.g(lin("#1d1d1f"), 12, None, "matte", 0.0, "ceiling")
        shell = self.mesh.g([1, 1, 1], 37, None, "matte", 0.0, "ceiling")
        self.mesh.cyl(cord, x, y, z + r, H, .006, 6)
        self.mesh.cyl(cord, x, y, z + r - .01, z + r + .05, .035, 12)
        self.globe(x, y, z, r, shell)

    def bulkhead(self, bx0, by0, bx1, by1, facing, height, header=None):
        """Closes a wall bay from the shelf top to the ceiling: header sign on the front, LED strip below."""
        fx, fy = facing
        m = self.mesh
        m.box(self.col("#fbfaf7"), bx0, by0, height, bx1, by1, H)
        led = self.col("#fff6e6", 8, e=2.4)
        if fx > 0: m.box(led, bx1 - .05, by0 + .02, height - .012, bx1 - .02, by1 - .02, height)
        elif fx < 0: m.box(led, bx0 + .02, by0 + .02, height - .012, bx0 + .05, by1 - .02, height)
        else: m.box(led, bx0 + .02, by0 + .02, height - .012, bx1 - .02, by0 + .05, height)
        if header:
            key, img = header
            hz, hh = height + .08, .42
            if fx > 0: self.sign_face(key, img, bx1, (by0 + by1) / 2, hz, by1 - by0, hh, (1, 0), .002)
            elif fx < 0: self.sign_face(key, img, bx0, (by0 + by1) / 2, hz, by1 - by0, hh, (-1, 0), .002)
            else: self.sign_face(key, img, (bx0 + bx1) / 2, by0, hz, bx1 - bx0, hh, (0, -1), .002)

    def gondola(self, x0, y0, x1, y1, pool, height=1.45, color="#f4f1ec", caps=(), cap_pool=None, cap_sign=None):
        """Island running along y with shelves on both long sides (faces -x and +x)."""
        self.footprint(x0, y0, x1, y1)
        cx = (x0 + x1) / 2
        body = self.col(color)
        self.mesh.box(self.col("#d4cec3"), x0 + .03, y0 + .03, 0, x1 - .03, y1 - .03, .1)
        self.mesh.box(body, cx - .03, y0, 0, cx + .03, y1, height)                 # spine
        self.mesh.box(self.col("#e6e1d8"), x0, y0, height, x1, y1, height + .03)    # top
        if y1 - y0 > 1.0:
            self.trough(x0, y0, x1, y1, height + .03)
        for yy in (y0, y1 - .03):
            self.mesh.box(body, x0, yy, 0, x1, yy + .03, height)
        levels = (.12, .45, .78, 1.11)
        half = (x1 - x0) / 2 - .03
        shelf = self.col("#fbfaf8", 11)
        for lv in levels:
            for side in (-1, 1):
                xa = cx + side * .03
                xb = cx + side * (.03 + half)
                self.mesh.box(shelf, min(xa, xb), y0 + .03, lv - .02, max(xa, xb), y1 - .03, lv)
                ang = math.pi / 2 * side
                clearance = (.33 - .05) if lv != levels[-1] else height - lv - .04
                if side > 0: self.row(xb, y0 + .05, xb, y1 - .05, lv, ang, pool, depth=half, max_h=clearance)
                else: self.row(xb, y1 - .05, xb, y0 + .05, lv, ang, pool, depth=half, max_h=clearance)

    def end_cap(self, x0, y0, x1, y1, facing_y, pool, height=1.45, sign=None, color="#c8962e"):
        self.footprint(x0, y0, x1, y1)
        self.mesh.box(self.col(color, 24), x0 + .006, y0 + .006, 0, x1 - .006, y1 - .006, .1)   # inset: no shared faces with the gondola
        back = (y1 - .04, y1) if facing_y < 0 else (y0, y0 + .04)
        self.mesh.box(self.col("#f4f1ec"), x0, back[0], 0, x1, back[1], height)
        shelf = self.col("#fbfaf8", 11)
        for lv in (.12, .45, .78, 1.11):
            if facing_y < 0:
                self.mesh.box(shelf, x0, y0, lv - .02, x1, back[0], lv)
                self.row(x0 + .04, y0, x1 - .04, y0, lv, math.pi, pool, depth=back[0] - y0, max_h=.28)
            else:
                self.mesh.box(shelf, x0, back[1], lv - .02, x1, y1, lv)
                self.row(x1 - .04, y1, x0 + .04, y1, lv, 0, pool, depth=y1 - back[1], max_h=.28)
        if sign:                                          # header board flush with the end cap (nothing sticks out)
            key, img = sign
            z0, hh = height, .3
            yy = y0 if facing_y < 0 else y1
            self.mesh.box(self.col("#fbfaf7"), x0, y0, z0, x1, y1, z0 + hh)
            self.mesh.box(self.col(color, 24), x0, y0, z0 - .02, x1, y1, z0)                      # thin colour line under the board
            self.sign_face(key, img, (x0 + x1) / 2, yy, z0 + .01, x1 - x0 - .02, hh - .02, (0, facing_y), .002)

    def counter(self, x0, y0, x1, y1, face_y, body="#3f3d39", top="#f2f0ec", h=.95, front=None):
        self.footprint(x0, y0, x1, y1)
        self.mesh.box(self.col(body), x0, y0, 0, x1, y1, h - .04)
        self.mesh.box(self.col(top, 24), x0 - .03, y0 - .03, h - .04, x1 + .03, y1 + .03, h)
        if front:
            key, img = front
            yy = y1 if face_y > 0 else y0
            self.sign_face(key, img, (x0 + x1) / 2, yy, .18, (x1 - x0) * .86, h - .34, (0, face_y), .003)

    def hanging_sign(self, key, img_front, img_back, cx, cy, w, h, facing=(0, -1), z0=2.3):
        fx, fy = facing
        t = .06
        x0, x1 = (cx - w / 2, cx + w / 2) if fx == 0 else (cx - t / 2, cx + t / 2)
        y0, y1 = (cy - t / 2, cy + t / 2) if fx == 0 else (cy - w / 2, cy + w / 2)
        self.mesh.box(self.col("#ffffff"), x0, y0, z0, x1, y1, z0 + h)
        self.sign_face(key + "f", img_front, cx + fx * t / 2, cy + fy * t / 2, z0, w, h, (fx, fy), .002)
        self.sign_face(key + "b", img_back, cx - fx * t / 2, cy - fy * t / 2, z0, w, h, (-fx, -fy), .002)
        rod = self.col("#3a3a3c", 12)
        for k in (-.42, .42):
            rx, ry = cx + (k * w if fx == 0 else 0), cy + (k * w if fx != 0 else 0)
            self.mesh.box(rod, rx - .006, ry - .006, z0 + h, rx + .006, ry + .006, H)

    # ---- whole store
    def build(self):
        L, W, D, v = self.L, self.W, self.D, self.v
        front, xr, ys, sy, aisle = v["front"], L["xr"], L["ys"], L["sy"], L["aisle"]
        studios = L["studios"]
        m = self.mesh
        self.skus = list(BASE_SKUS) + [NEW_SKUS[k] for k in NEW_ORDER]
        sid = {k: len(BASE_SKUS) + i for i, k in enumerate(NEW_ORDER)}
        brand_pools = [CKD_SKUS, WZ_SKUS] + [[sid[k], sid[k + "2"], sid[k + "3"]] for k in ("dayson", "numed", "ever", "bnr", "xtreme")]
        ry_pool = [sid[k] for k in ("ry_multi", "ry_bio", "ry_cream", "ry_omega", "ry_serum", "ry_sun", "ry_coll")]
        ry_health = [sid["ry_multi"], sid["ry_bio"]]
        health_mix = CKD_SKUS + WZ_SKUS + [sid[k + s] for k in ("dayson", "numed", "ever", "bnr", "xtreme") for s in ("", "2", "3")]

        self.leaf_key = m.g([.3, .45, .2], 5, None, "matte", 0.0, None)
        # ---- shell: floor, outside mall floor, walls, ceiling
        m.quad(m.g([.8, .8, .8], 2), [0, 0, 0], [W, 0, 0], [0, D, 0], [0, 0, 1], ao=1.)
        m.quad(self.col("#d9d6cf", 6, "porcelain", feature="outside"), [-1.2, -4, -.002], [W + 2.4, 0, 0], [0, 4, 0], [0, 0, 1], ao=1.)
        wall = self.col("#efebe4")
        m.box(self.mesh.g(lin("#efebe4"), 0, None, "matte", 0.0, "wall-left"), -.15, -.15, 0, 0, D + .15, H)
        m.box(self.mesh.g(lin("#efebe4"), 0, None, "matte", 0.0, "wall-right"), W, -.15, 0, W + .15, D + .15, H)
        m.box(self.mesh.g(lin("#efebe4"), 0, None, "matte", 0.0, "wall-back"), -.15, D, 0, W + .15, D + .15, H)
        # skirting
        sk = self.col("#c9c2b5")
        m.box(sk, 0, 0, 0, .02, D, .08); m.box(sk, W - .02, 0, 0, W, D, .08); m.box(sk, 0, D - .02, 0, W, D, .08)
        # ceiling as in ver01: charcoal open ceiling with white rails and hanging spot cans over the
        # READY YOUNG / K-Beauty side and the entrance band, a warm wood ceiling with light coves over
        # the brand street. Spots and downlights sit on the grid the shader lights from.
        ceil = m.g([.8, .8, .8], 3, None, "matte", 0.0, "ceiling")
        m.quad(ceil, [0, D, H], [W, 0, 0], [0, -D, 0], [0, 0, -1], ao=1.)
        nx, ny = max(1, round(W / 2.4)), max(1, round(D / 2.4))
        px, py = W / nx, D / ny
        lamp = m.g([1, 1, 1], 8, None, "matte", 3.6, "ceiling")
        trim = m.g(lin("#d9d6d0"), 10, None, "metal", 0.0, "ceiling")
        can = m.g(lin("#1d1d1f"), 12, None, "matte", 0.0, "ceiling")
        rail = m.g(lin("#f4f2ee"), 11, None, "matte", 0.0, "ceiling")
        street_top = sy if studios else D - .6
        in_street = lambda x, y: x > xr and front < y < street_top
        for j in range(ny):
            ly = (j + .5) * py
            x_end = W if ly < front else xr
            m.box(rail, 0, ly - .035, H - .16, x_end, ly + .035, H - .06)             # white suspended rail
        for i in range(nx):
            for j in range(ny):
                lx, ly = (i + .5) * px, (j + .5) * py
                if in_street(lx, ly):
                    m.cyl(trim, lx, ly, H - .012, H - .002, .085, 18, caps=False)
                    m.cyl(lamp, lx, ly, H - .014, H - .01, .062, 18)
                else:                                                          # spot can hanging from the rail
                    m.cyl(can, lx, ly, H - .42, H - .16, .06, 16)
                    m.cyl(lamp, lx, ly, H - .43, H - .42, .047, 16)
                self.lights.append([round(lx, 3), round(ly, 3), round(H - .012, 3), .044, 0, 0, -1])
        # linear LED pendants above the aisles between the left gondola columns
        gx = sorted({round((r[0] + r[2]) / 2, 2) for k, r in L["rects"] if k == "gondola" and r[2] <= xr + .01})
        led = m.g([1, 1, 1], 8, None, "matte", 3.0, "ceiling")
        for a, c in zip(gx, gx[1:]):
            if c - a < 1.2: continue
            x = (a + c) / 2
            for y0, y1 in ((front + .8, ys - .6), (ys + .6, (sy if L["sx0"] < xr else D) - 1.0)):
                if y1 - y0 < 1.5: continue
                m.box(can, x - .03, y0, 2.74, x + .03, y1, 2.8)
                m.box(led, x - .02, y0 + .02, 2.735, x + .02, y1 - .02, 2.742)
                for yy in (y0 + .3, y1 - .3):
                    m.box(can, x - .004, yy - .004, 2.8, x + .004, yy + .004, H)
        self.street_top = street_top
        # storefront: glass with mullions, two openings, fascia sign outside
        ent, ext = L["entrance"], L["exit"]
        openings = sorted([(ent - .75, ent + .75), (ext - .65, ext + .65)])
        glass = m.g(lin("#c9dcd8"), 9, None, "matte", 0.0, "front")
        mull = m.g(lin("#2f2f31"), 12, None, "matte", 0.0, "front")
        x = 0.0
        segs = []
        for a, b in openings + [(W, W)]:
            if a > x + .05:
                segs.append((x, a))
            x = b
        for a, b in segs:
            n = max(1, round((b - a) / 1.5))
            for k in range(n):
                g0, g1 = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
                m.quad(glass, [g0, 0, .05], [g1 - g0, 0, 0], [0, 0, 2.45], [0, -1, 0], ao=1.)
                m.box(mull, g0 - .025, -.04, 0, g0 + .025, .04, 2.55)
            m.box(mull, b - .025, -.04, 0, b + .025, .04, 2.55)
            m.box(mull, a, -.04, 0, b, .04, .06)
        for a, b in openings:
            m.box(mull, a - .04, -.05, 0, a, .05, 2.55); m.box(mull, b, -.05, 0, b + .04, .05, 2.55)
        m.box(mull, 0, -.05, 2.5, W, .05, 2.58)
        fascia = m.g(lin("#1c1c1e"), 0, None, "matte", 0.0, "front")
        m.box(fascia, -.15, -.25, 2.58, W + .15, 0, H + .25)
        m.box(m.g(lin("#efebe4"), 0, None, "matte", 0.0, "front"), -.15, 0, 2.58, W + .15, .02, H)
        fw = min(W * .62, 7.5)
        fimg = panel(fw, .44, "#1c1c1e", [("한국우수상품전용관", FB, .5, "#fbe8bf", .42),
                                         ("K-HEALTH  ·  K-BEAUTY  ·  LIVE COMMERCE", SEG, .2, "#c49a55", .85)], ppm=300)
        self.sign_face("fascia", fimg, W / 2, -.25, 2.68, fw, .44, (0, -1), .003, feature="front")
        gold = m.g(lin("#c49a55"), 7, None, "metal", 0.0, "front")
        m.box(gold, -.15, -.27, 2.58, W + .15, -.25, 2.6)

        # ---- brand street (right column)
        bx0 = xr + aisle + .15
        pitch = L["pitch"]
        b0 = front
        for i in range(7):
            y0 = b0 + i * pitch
            ya, yb = y0 + .02, y0 + pitch - .02
            bc, bl = BRAND_COLORS[i], BRAND_LIGHT[i]
            bi, bif = BRAND_BI[i]
            head = brand_header(i, yb - ya, .42, bc, BRANDS[i], bi, bif, BRAND_SUB[i])
            self.shelf_unit(W - .6, ya, W, yb, (-1, 0), brand_pools[i], height=2.45,
                            back_col=bl, fluted=True, header=(f"head{i}", head), edge_col=bc, max_h=.27)
            # brand display counter: long side across the column (as the original 1.8 x 0.7 m
            # stations), standing 1.5 m in front of the bay so shoppers reach the wall shelves
            r = L["boxes"][i]
            cx0, cy0, cx1, cy1 = r
            ch = .9 if cx1 - cx0 > 1.2 else .85
            self.footprint(*r)
            m.box(self.col(bc), cx0 + .04, cy0 + .04, 0, cx1 - .04, cy1 - .04, .08)
            m.box(self.col(bl), cx0, cy0, .08, cx1, cy1, ch - .04)
            m.box(self.col("#f6f3ee", 24), cx0 - .02, cy0 - .02, ch - .04, cx1 + .02, cy1 + .02, ch)
            long = cx1 - cx0
            for side, yy in ((1, cy1), (-1, cy0)):
                img = brand_counter_face(i, long * .86, .42, bc, BRANDS[i], bi)
                self.sign_face(f"ctr{i}{side}", img, (cx0 + cx1) / 2, yy, .22, long * .86, .42, (0, side), .003)
            if L["towers"]:                                                   # 500 m2: lit brand tower on the aisle end
                tx0, ty0, tx1, ty1 = L["towers"][i]
                self.footprint(tx0, ty0, tx1, ty1)
                m.box(self.col(bc), tx0, ty0, 0, tx1, ty1, 1.9)
                m.box(self.col("#c49a55", 7, "metal"), tx0 - .01, ty0 - .01, 1.9, tx1 + .01, ty1 + .01, 1.94)
                img = panel(.7, 1.3, bc, [(f"H{i + 1}", SEG, .16, "#fbe8bf", .16), (BRANDS[i], FB, .1, "#ffffff", .42),
                                          ("건강기능식품", FR, .06, "#f3e6c8", .58)], ppm=300, stripe=("#c49a55", .03, "bottom"))
                self.sign_face(f"tw{i}", img, tx0, (ty0 + ty1) / 2, .45, .7, 1.3, (-1, 0), .003)
                m.box(self.col("#fff7e6", 8, e=2.4), tx0 - .012, ty0 + .02, .3, tx0 - .002, ty0 + .05, 1.85)
                m.box(self.col("#fff7e6", 8, e=2.4), tx0 - .012, ty1 - .05, .3, tx0 - .002, ty1 - .02, 1.85)
            else:
                img = panel(cy1 - cy0, .42, bc, [(BRAND_BI[i][0], BRAND_BI[i][1], .34, "#ffffff", .5)], ppm=300)  # brand tag on the aisle end
                self.sign_face(f"end{i}", img, cx0, (cy0 + cy1) / 2, .22, (cy1 - cy0) * .8, .42, (-1, 0), .003)
            for px_ in (cx0 + .55, cx1 - .55):
                self.pendant(px_, (cy0 + cy1) / 2, 2.25)
            mcx, mcy = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            m.box(self.col("#f6f3ee", 24), mcx - .22, mcy - .03, ch + .14, mcx + .22, mcy + .03, ch + .17)
            plate = panel(.4, .16, bc, [(bi, bif, .62, "#ffffff", .5)], ppm=400)
            for f in (-1, 1):
                self.sign_face(f"bi{i}{f}", plate, mcx, mcy + f * .012, ch + .17, .4, .16, (0, f), .002)
            # a riser down the middle; packs face both long sides
            mid = (cy0 + cy1) / 2
            m.box(self.col("#ffffff", 11), cx0 + .12, mid - .07, ch, cx1 - .12, mid + .07, ch + .14)
            self.row(cx1 - .06, cy1 - .02, cx0 + .06, cy1 - .02, ch, 0, brand_pools[i], depth=(cy1 - cy0) / 2 - .1, max_h=.2, rows=1, facings=(1, 3))
            self.row(cx0 + .06, cy0 + .02, cx1 - .06, cy0 + .02, ch, math.pi, brand_pools[i], depth=(cy1 - cy0) / 2 - .1, max_h=.2, rows=1, facings=(1, 3))
            self.row(cx1 - .14, mid + .07, cx0 + .14, mid + .07, ch + .14, 0, brand_pools[i], depth=.07, max_h=.22, rows=1, facings=(1, 2))
            self.row(cx0 + .14, mid - .07, cx1 - .14, mid - .07, ch + .14, math.pi, brand_pools[i], depth=.07, max_h=.22, rows=1, facings=(1, 2))        # back wall of the street when no studio closes it (100 m2)
        for kind, rr in L["rects"]:
            if kind == "island" and rr[0] > xr - .01:                         # street 'health pick' island
                self.feature_island(*rr, "health", ry_pool, health_mix)
            elif kind == "lounge":
                self.live_lounge(*rr)
            if kind == "wall" and rr[1] > D - .7 and rr[0] >= xr - .01:
                img = panel(rr[2] - rr[0], .42, "#ffffff", [("건강기능식품 브랜드 스트리트", FB, .5, "#9a6a24", .5)], ppm=320, stripe=("#c49a55", .08, "bottom"))
                self.shelf_unit(rr[0], rr[1], rr[2], rr[3], (0, -1), health_mix, back_col="#efe2c4", header=("hback", img))
        # street sign at the entrance end
        hs_w = min(aisle + 1.6, W - xr - .6)
        img = panel(hs_w, .46, "#9a6a24", [("건강기능식품 브랜드 스트리트", FB, .42, "#fff2d6", .38),
                                          ("KOREA HEALTH BRANDS", SEG, .2, "#f3d9a4", .78)], ppm=300)
        img2 = panel(hs_w, .46, "#9a6a24", [("출구 · 결제 →", FB, .42, "#fff2d6", .45)], ppm=300)
        self.hanging_sign("hs", img, img2, xr + aisle / 2 + .3, front + .9, hs_w, .46, (0, -1), 2.3)

        # ---- live studios
        for k, s in enumerate(studios):
            x0, y0, x1, y1 = s
            self.footprint(x0, y0, x0 + .1, y1); self.footprint(x1 - .1, y0, x1, y1)
            sw = self.col("#f4f1ec")                                        # bright white studio shell
            m.box(sw, x0, y0, 0, x0 + .1, y1, H); m.box(sw, x1 - .1, y0, 0, x1, y1, H)
            m.box(self.col("#fbf8f3"), x0 + .1, y1 - .05, 0, x1 - .1, y1, H)
            d0, d1 = x0 + 1.3, x0 + 2.5
            m.box(sw, x0, y0, 0, d0 - 1.0, y0 + .1, H)                      # solid jamb left of the glass
            m.quad(glass, [d0 - 1.0, y0 + .05, .05], [1.0, 0, 0], [0, 0, 2.3], [0, -1, 0], ao=1.)
            m.quad(glass, [d1, y0 + .05, .05], [x1 - .1 - d1, 0, 0], [0, 0, 2.3], [0, -1, 0], ao=1.)
            for xx in (d0 - 1.0, d0, d1, x1 - .1):
                m.box(mull, xx - .02, y0 - .006, 0, xx + .02, y0 + .106, 2.4)                 # proud of the shell faces (no z-fighting)
            m.box(sw, x0, y0, 2.4, x1, y0 + .1, H)                           # header over the front
            self.footprint(x0, y0, d0, y0 + .1); self.footprint(d1, y0, x1, y0 + .1)
            name = "LIVE STUDIO" if len(studios) == 1 else f"LIVE {k + 1}"
            img = panel(3.6, .5, "#ffffff", [(name, SEG, .5, "#2b2b2d", .5, .06, "lm"), ("● ON AIR", SEG, .34, "#ff4a3d", .5, .94, "rm")], ppm=300, stripe=("#c49a55", .08, "bottom"))
            self.sign_face(f"live{k}", img, (x0 + x1) / 2, y0, 2.48, 3.6, .5, (0, -1), .003)
            # interior: backdrop, host desk, ring light, soft boxes
            bimg = panel(x1 - x0 - .6, 2.2, ["#f6e3dc", "#e3eef3"][k % 2],
                         [("LIVE COMMERCE", SEG, .07, "#b5546b" if k % 2 == 0 else "#2b5f8a", .32), ("한국우수상품전용관", FB, .05, "#6b6455", .42)], ppm=200)
            m.box(self.col("#ffffff"), x0 + .3, y1 - .55, 0, x1 - .3, y1 - .45, 2.3)
            for lx in (x0 + 1.0, x1 - 1.0):                               # warm ceiling key lights
                m.box(self.col("#fff6e6", 8, e=2.2), lx - .35, y0 + 1.2, H - .03, lx + .35, y0 + 1.9, H - .01)
            self.sign_face(f"bd{k}", bimg, (x0 + x1) / 2, y1 - .55, .05, x1 - x0 - .6, 2.2, (0, -1), .003)
            m.box(self.col("#f2efe9"), x0 + 1.3, y0 + 1.2, 0, x0 + 2.7, y0 + 1.8, .8)
            m.box(self.col("#b9874a", 24), x0 + 1.25, y0 + 1.15, .8, x0 + 2.75, y0 + 1.85, .84)
            self.row(x0 + 1.4, y0 + 1.25, x0 + 2.6, y0 + 1.25, .84, math.pi, health_mix + BEAUTY_SKUS[:6], depth=.5, max_h=.18, rows=2, facings=(1, 2))
            stand = self.col("#d9dde0", 14)
            for lx in (x0 + .7, x1 - .7):
                m.cyl(stand, lx, y0 + 2.4, 0, 1.75, .02, 8)
                m.box(self.col("#ffffff", 8, e=2.6), lx - .3, y0 + 2.37, 1.6, lx + .3, y0 + 2.43, 2.1)
            m.cyl(stand, x0 + 2.0, y0 + .7, 0, 1.45, .02, 8)
            m.cyl(self.col("#fff4e0", 8, e=2.8), x0 + 2.0, y0 + .7, 1.45, 1.47, .22, 24)
            self.footprint(x0 + 1.3, y0 + 1.2, x0 + 2.7, y0 + 1.8)
            self.footprint(x0 + .3, y1 - .6, x1 - .3, y1 - .1)

        # ---- left side: READY YOUNG (front) and K-Beauty (back)
        for kind, rr in L["rects"]:
            x0, y0, x1, y1 = rr
            cy = (y0 + y1) / 2
            in_ready = front < cy < ys and x1 <= xr + .01
            in_beauty = cy > ys and x1 <= xr + .01
            if kind == "wall" and x1 <= .61:                                  # left wall bays
                if in_ready:
                    img = ry_logo(y1 - y0, .42, "#ffffff", RY, "약사가 고른 건강기능식품 · 기능성 화장품")
                    self.wall_run(x0, y0, x1, y1, (1, 0), ry_pool, "#fdf3ec", ("ryw", img), "#f5d6c4")
                elif in_beauty:
                    img = panel(y1 - y0, .42, KB_DARK, [("HEY! BEAUTY", GZ, .58, KB_INK, .42), ("K-BEAUTY · SKIN CARE · MAKEUP", SEG, .17, KB_INK, .82)], ppm=300)
                    self.wall_run(x0, y0, x1, y1, (1, 0), BEAUTY_SKUS, "#f2eefa", ("kbw", img), KB_DARK)
            elif kind == "wall" and y0 > D - .7 and x1 <= xr + .01:           # K-Beauty back wall
                img = panel(x1 - x0, .42, KB_DARK, [("HEY! BEAUTY  ·  K-BEAUTY ZONE", GZ, .52, KB_INK, .48)], ppm=300)
                self.wall_run(x0, y0, x1, y1, (0, -1), BEAUTY_SKUS, "#f2eefa", ("kbb", img), KB_DARK)
            elif kind == "gondola":
                pool = ry_pool if in_ready else BEAUTY_SKUS
                self.gondola(x0, y0, x1, y1, pool, height=1.45 if (x1 - x0) > .7 else 1.3,
                             color="#e9e7ee" if in_beauty else "#fbf5f0")
            elif kind == "cap":
                facing = -1 if (in_ready) else 1
                if in_ready:
                    img = ry_logo(x1 - x0, .3, "#ffffff", RY)
                    self.end_cap(x0, y0, x1, y1, 1, ry_pool, sign=(f"cap{x0:.1f}r", img), color=RY)
                else:
                    word = ["SKIN CARE", "BEST PICKS", "NEW IN", "SUN CARE", "CLEAN BEAUTY", "MAKEUP"][int(x0 * 3) % 6]
                    img = panel(x1 - x0, .3, KB_DARK, [(word, GZ, .52, KB_INK, .42), ("HEY! BEAUTY", SEG, .2, KB_INK, .84)], ppm=300)
                    self.end_cap(x0, y0, x1, y1, -1, BEAUTY_SKUS, sign=(f"cap{x0:.1f}b", img), color=KB_DARK)
            elif kind == "counter" and y1 <= front + .01:                     # checkout
                img = panel(x1 - x0, .6, "#fbf8f2", [("CHECKOUT", SEG, .36, "#9a6a24", .38), ("결제 · 포장", FB, .24, "#6b6455", .74)], ppm=300,
                            stripe=("#c49a55", .06, "bottom"))
                self.counter(x0, y0, x1, y1, 1, body="#efe6d6", top="#fdfcf9", front=("chk", img))     # light oak-cream counter
                m.box(self.col("#2b2b2d", 12), x0 + .4, y1 - .3, .95, x0 + .7, y1 - .1, 1.05)   # POS
                m.box(self.col("#111111", 12), x0 + .45, y1 - .25, 1.05, x0 + .65, y1 - .23, 1.3)
                self.row(x1 - .9, y1 + .0, x1 - .1, y1 + .0, .95, 0, health_mix, depth=.25, max_h=.14, rows=1, facings=(1, 2))
                self.checkout = (x0, y0, x1, y1)
            elif kind == "counter":                                           # pharmacist
                img = panel(x1 - x0, .6, "#ffffff", [("약사 상담", FB, .38, RY_DARK, .4), ("READY YOUNG PHARMACIST", SEG, .17, "#6b6455", .76)],
                            ppm=300, stripe=(RY, .1, "bottom"))
                self.counter(x0, y0, x1, y1, 1, body="#fbf7f2", top=RY, front=("phm", img))
                for k in range(2):
                    sx = x0 + .5 + k * (x1 - x0 - 1.0)
                    m.cyl(self.col("#2b2b2d", 12), sx, y1 + .45, 0, .62, .02, 8)
                    m.cyl(self.col(RY, 35), sx, y1 + .45, .62, .68, .19, 18)
                self.footprint(x0, y1 + .2, x1, y1 + .7)
            elif kind == "table" and y1 <= front + .01:                       # packing
                self.counter(x0, y0, x1, y1, 1, body="#a59c88", top="#f3efe7", h=.88)
            elif kind == "table":                                             # K-Beauty tester bar
                self.footprint(x0, y0, x1, y1)
                m.box(self.col("#f4ecee"), x0, y0, 0, x1, y1, .86)
                m.box(self.col("#ffffff", 24), x0 - .02, y0 - .02, .86, x1 + .02, y1 + .02, .9)
                mx = (x0 + x1) / 2
                m.box(self.col("#d9dde0", 14), mx - .015, y0 + .1, .9, mx + .015, y1 - .1, 1.32)
                for side in (-1, 1):
                    xx = mx + side * .2
                    self.row(xx, y0 + .15 if side > 0 else y1 - .15, xx, y1 - .15 if side > 0 else y0 + .15, .9,
                             side * math.pi / 2, BEAUTY_SKUS, depth=.18, max_h=.16, rows=1, facings=(1, 1))
            elif kind == "island":                                            # 500 m2 feature island
                if x1 <= xr + .01:
                    self.feature_island(x0, y0, x1, y1, "ready" if in_ready else "beauty", ry_pool, health_mix)
            elif kind == "hero":
                self.footprint(x0, y0, x1, y1)
                for k, (hh, ins) in enumerate(((.45, 0), (.65, .2), (.85, .4))):
                    m.box(self.col(["#b9874a", "#c99a5e", "#ddb47a"][k], 24), x0 + ins, y0 + ins * .5, 0, x1 - ins, y1 - ins * .5, hh)
                    self.row(x0 + ins + .05, y0 + ins * .5, x1 - ins - .05, y0 + ins * .5, hh, math.pi, health_mix + ry_pool, depth=.18, max_h=.2, rows=1, facings=(1, 3))
        # zone hanging signs
        kb_w = min(2.8, xr - 1.2)
        img = panel(kb_w, .5, KB_DARK, [("HEY! BEAUTY", GZ, .5, KB_INK, .4), ("K-BEAUTY ZONE · 한국 화장품", FB, .19, KB_INK, .8)], ppm=300)
        self.hanging_sign("kbz", img, img, xr / 2, ys + .45, kb_w, .5, (0, -1), 2.35)
        img = ry_logo(kb_w, .5, RY, "#ffffff", "약사가 고른 건강기능식품 · 기능성 화장품")
        self.hanging_sign("ryz", img, img, xr / 2, front + .55, kb_w, .5, (0, -1), 2.35)

        # ---- potted plants and small decor (ver01 dressing)
        self.floor_plant(.45, .45, 1.7)
        self.floor_plant(W - .45, .45, 1.5)
        self.floor_plant(W - 1.1, front - .45, 1.8, "#d9c7a8")
        for s in studios:
            self.floor_plant(s[0] + .4, s[3] - .95, 1.5)
            self.small_plant(s[0] + 2.55, s[1] + 1.5, .84)
        if self.checkout:
            c = self.checkout
            self.small_plant(c[2] - .2, c[1] + .2, .95)
        # ---- shoppers, route, maps
        self.make_grids()
        self.make_route()
        self.make_shoppers()

    def live_lounge(self, x0, y0, x1, y1):
        """Low stage in front of the studios: a double-sided screen showing the live feed and two benches."""
        m = self.mesh
        self.footprint(x0 + .1, y0 + .1, x1 - .1, y1 - .1)
        m.box(self.col("#c9a77c", 24), x0, y0, 0, x1, y1, .12)
        m.box(self.col("#c49a55", 7, "metal"), x0, y0, .12, x1, y0 + .03, .14)
        cx = (x0 + x1) / 2
        m.box(self.col("#d9dde0", 14), cx - .05, (y0 + y1) / 2 - .05, .12, cx + .05, (y0 + y1) / 2 + .05, 1.4)
        m.box(self.col("#ffffff"), cx - .95, (y0 + y1) / 2 - .06, 1.35, cx + .95, (y0 + y1) / 2 + .06, 2.45)
        for f in (-1, 1):
            img = panel(1.8, 1.0, "#fff3f0", [("● LIVE NOW", SEG, .16, "#ff4a3d", .2), ("한국우수상품 라이브 커머스", FB, .1, "#2b2b2d", .5),
                                           ("STUDIO 1 · STUDIO 2", SEG, .08, "#b5546b", .78)], ppm=260, stripe=("#c49a55", .04, "bottom"))
            self.sign_face(f"lng{f}", img, cx, (y0 + y1) / 2 + f * .061, 1.4, 1.8, 1.0, (0, f), .002)
        for bx in (x0 + .25, x1 - 1.05):
            m.box(self.col("#f3ece2", 35), bx, y0 + .25, .12, bx + .8, y0 + .65, .52)
            m.box(self.col(RY, 35), bx, y1 - .65, .12, bx + .8, y1 - .25, .52)

    def feature_island(self, x0, y0, x1, y1, style, ry_pool, health_mix):
        """Round three-tier display with a lit canopy ring: the focal point of a 500 m2 zone."""
        m = self.mesh
        cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
        self.footprint(cx - r * .85, cy - r * .85, cx + r * .85, cy + r * .85)
        ready = style != "beauty"
        accent, light, pool = {"ready": (RY, "#eef4fb", ry_pool), "beauty": (KB_DARK, "#efe9fb", BEAUTY_SKUS),
                               "health": ("#9a6a24", "#f6ecd8", health_mix)}[style]
        tiers = ((r, .32), (r * .72, .62), (r * .45, .92))
        for k, (rr, hh) in enumerate(tiers):
            m.cyl(self.col([light, "#ffffff", light][k], 24), cx, cy, 0 if k == 0 else tiers[k - 1][1], hh, rr, 32)
            m.cyl(self.col(accent, 24), cx, cy, hh, hh + .03, rr + .02, 32)
            n = max(6, int(2 * math.pi * rr * .82 / .16))
            for j in range(n):
                a = 2 * math.pi * j / n
                px, py = cx + math.sin(a) * (rr - .1), cy + math.cos(a) * (rr - .1)
                tx, ty = math.cos(a) * .08, -math.sin(a) * .08
                self.row(px - tx, py - ty, px + tx, py + ty, hh + .03, a, pool if k != 1 or ready else BEAUTY_SKUS, depth=.1, max_h=.2, rows=1, facings=(1, 1))
        for k in range(3):                                                       # pendant trio above the canopy
            a = 2 * math.pi * k / 3
            self.pendant(cx + math.cos(a) * r * .55, cy + math.sin(a) * r * .55, 2.62, .12)
        m.cyl(self.col("#d9dde0", 14), cx, cy, .92, 2.25, .03, 10)               # mast
        m.cyl(self.col(accent, 24), cx, cy, 2.25, 2.4, r * .95, 40)              # canopy disc
        m.cyl(self.col("#fff6e6", 8, e=2.6), cx, cy, 2.23, 2.25, r * .8, 40)      # lit underside
        img = panel(1.2, .3, accent, [({"ready": "WELLNESS PICK", "beauty": "HEY! BEAUTY PICK", "health": "HEALTH PICK"}[style], SEG, .5, KB_INK if style == "beauty" else "#ffffff", .5)], ppm=300)
        for f in ((0, -1), (0, 1)):
            self.sign_face(f"isl{cx:.1f}{cy:.1f}{f[1]}", img, cx, cy + f[1] * (r * .95 + .005), 2.25, 1.2, .3, f, .003)

    def wall_run(self, x0, y0, x1, y1, facing, pool, back, header, edge):
        """Split a long wall into ~1.2 m bays sharing one header strip."""
        fx, fy = facing
        length = (y1 - y0) if fx else (x1 - x0)
        n = max(1, round(length / 1.2))
        for k in range(n):
            if fx:
                a, b = y0 + length * k / n, y0 + length * (k + 1) / n
                self.shelf_unit(x0, a, x1, b, facing, pool, back_col=back, edge_col=edge, bulkhead=False)
            else:
                a, b = x0 + length * k / n, x0 + length * (k + 1) / n
                self.shelf_unit(a, y0, b, y1, facing, pool, back_col=back, edge_col=edge, bulkhead=False)
        self.bulkhead(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), facing, 2.45, header)

    # ---- occupancy
    def make_grids(self):
        W, D = self.W, self.D
        self.gw, self.gh = math.ceil(W / CELL), math.ceil(D / CELL)
        occ = bytearray(self.gw * self.gh)
        for x0, y0, x1, y1 in self.foot:
            for r in range(max(0, int(y0 / CELL)), min(self.gh, math.ceil(y1 / CELL))):
                for c in range(max(0, int(x0 / CELL)), min(self.gw, math.ceil(x1 / CELL))):
                    occ[r * self.gw + c] = 1
        self.occ = occ
        # distance (m) to the nearest fixture or wall, chamfer approximation
        INF = 1e9
        dist = [INF] * (self.gw * self.gh)
        for i in range(len(occ)):
            r, c = divmod(i, self.gw)
            if occ[i]:
                dist[i] = 0
            else:
                dist[i] = min(dist[i], (c + .5) * CELL, (self.gw - c - .5) * CELL, (self.gh - r - .5) * CELL)
        gw, gh = self.gw, self.gh
        for passes in ((range(gh), range(gw), -1), (range(gh - 1, -1, -1), range(gw - 1, -1, -1), 1)):
            rows, cols, s = passes
            for r in rows:
                for c in cols:
                    i = r * gw + c
                    d = dist[i]
                    for dr, dc, w in ((s, 0, CELL), (0, s, CELL), (s, s, CELL * 1.414), (s, -s, CELL * 1.414)):
                        rr, cc = r + dr, c + dc
                        if 0 <= rr < gh and 0 <= cc < gw:
                            nd = dist[rr * gw + cc] + w
                            if nd < d:
                                d = nd
                    dist[i] = d
        self.dist = dist
        self.solid = bytearray(1 if dist[i] < .2 else 0 for i in range(len(dist)))
        # the storefront openings stay walkable up to the glass line
        for a, b in ((self.L["entrance"] - .6, self.L["entrance"] + .6), (self.L["exit"] - .5, self.L["exit"] + .5)):
            for r in range(0, 4):
                for c in range(max(0, int(a / CELL)), min(gw, math.ceil(b / CELL))):
                    if not occ[r * gw + c] and dist[r * gw + c] >= .2 - (4 - r) * CELL:
                        self.solid[r * gw + c] = 0

    def free(self, x, y, margin=.3):
        c, r = int(x / CELL), int(y / CELL)
        return 0 <= c < self.gw and 0 <= r < self.gh and self.dist[r * self.gw + c] >= margin

    def astar(self, a, b):
        gw, gh = self.gw, self.gh
        def cell(p):
            c = min(gw - 1, max(0, int(p[0] / CELL))); r = min(gh - 1, max(0, int(p[1] / CELL)))
            if self.solid[r * gw + c]:
                best, bi = 1e9, None
                for rr in range(max(0, r - 15), min(gh, r + 16)):
                    for cc in range(max(0, c - 15), min(gw, c + 16)):
                        if not self.solid[rr * gw + cc]:
                            dd = (rr - r) ** 2 + (cc - c) ** 2
                            if dd < best: best, bi = dd, (cc, rr)
                return bi
            return (c, r)
        s, t = cell(a), cell(b)
        openq = [(0, s)]
        g = {s: 0}
        came = {}
        while openq:
            _, u = heapq.heappop(openq)
            if u == t:
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                v = (u[0] + dc, u[1] + dr)
                if not (0 <= v[0] < gw and 0 <= v[1] < gh) or self.solid[v[1] * gw + v[0]]:
                    continue
                d = self.dist[v[1] * gw + v[0]]
                cost = (1.414 if dc and dr else 1) * (1 + 3 * max(0, .75 - d))
                ng = g[u] + cost
                if ng < g.get(v, 1e18):
                    g[v] = ng; came[v] = u
                    heapq.heappush(openq, (ng + math.hypot(v[0] - t[0], v[1] - t[1]), v))
        path, u = [], t
        while u in came:
            path.append(((u[0] + .5) * CELL, (u[1] + .5) * CELL)); u = came[u]
        path.append(((s[0] + .5) * CELL, (s[1] + .5) * CELL))
        return path[::-1]

    def make_route(self):
        L, W, D = self.L, self.W, self.D
        wps = [(x, y) for x, y in L["route"]]
        inside = [p for p in wps if p[1] > .25]
        pts = []
        for a, b in zip(inside, inside[1:]):
            seg = self.astar(a, b)
            pts.extend(seg if not pts else seg[1:])
        # smooth (moving average keeps the path inside the cleared aisles)
        for _ in range(6):
            sm = [pts[0]]
            for i in range(1, len(pts) - 1):
                cand = ((pts[i - 1][0] + 2 * pts[i][0] + pts[i + 1][0]) / 4, (pts[i - 1][1] + 2 * pts[i][1] + pts[i + 1][1]) / 4)
                sm.append(cand if self.free(*cand, .2) else pts[i])
            sm.append(pts[-1])
            pts = sm
        ent, ext = L["entrance"], L["exit"]
        pts = [(ent, -.6), (ent, .05)] + pts + [(ext, .05), (ext, -.6)]
        # resample at a strolling 0.42 m/s, five poses per second
        step = .42 / 5
        out, carry = [pts[0]], 0.0
        for a, b in zip(pts, pts[1:]):
            seg = math.dist(a, b)
            t = step - carry
            while t <= seg:
                out.append((a[0] + (b[0] - a[0]) * t / seg, a[1] + (b[1] - a[1]) * t / seg))
                t += step
            carry = seg - (t - step)
        route = []
        for i, p in enumerate(out):
            q0, q1 = out[max(0, i - 6)], out[min(len(out) - 1, i + 6)]
            yaw = math.degrees(math.atan2(q1[0] - q0[0], q1[1] - q0[1]))
            route.append([round(p[0], 3), round(p[1], 3), round(yaw, 1), -2])
        self.route = route
        # zones in route order; a zone starts when the route first enters it
        v, xr, ys, sy = self.v, L["xr"], L["ys"], L["sy"]
        regions = [("health", lambda x, y: x > xr and v["front"] < y < sy - .2)]
        if L["studios"]:
            regions.append(("live", lambda x, y: y > sy - 1.7 and x > xr - .3))
        regions += [("beauty", lambda x, y: x < xr and y > ys), ("ready", lambda x, y: x < xr and v["front"] < y < ys),
                    ("checkout", lambda x, y: y < v["front"] and route_index_ok(x, y))]
        starts, k = [0], 0
        keys = ["front"]
        for name, test in regions:
            for i in range(starts[-1] + 3, len(route)):
                if test(route[i][0], route[i][1]):
                    starts.append(i); keys.append(name); break
        self.zone_keys = keys
        self.breaks = [round(i / 5, 2) for i in starts[1:]]
        self.stops = [0] + [round(min(len(route) - 1, i + 6) / 5, 2) for i in starts[1:]]
        self.views = self.make_views(keys)

    def make_views(self, keys):
        L, v, W, D = self.L, self.v, self.W, self.D
        xr, ys, sy, front, aisle = L["xr"], L["ys"], L["sy"], v["front"], L["aisle"]
        views = []
        for k in keys:
            if k == "front":
                views.append([round(L["entrance"] - .2, 2), .35, -12, -3])
            elif k == "health":
                views.append([round(xr + aisle * .35, 2), round(front + .7, 2), 12, -4])
            elif k == "live":
                sx0 = min(s[0] for s in L["studios"])
                views.append([round(xr + .6, 2), round(sy - 5.0, 2), 24, 2] if W > 15 else [round(xr + aisle * .5, 2), round(sy - 4.6, 2), 22, 2])
            elif k == "beauty":
                views.append([round(L["mid_gap"], 2), round(ys + .35, 2), 8, -6])
            elif k == "ready":
                views.append([round(L["mid_gap"], 2), round(ys - .2, 2), 186, -6])
            elif k == "checkout":
                c = self.checkout
                views.append([round(min(self.W - .8, c[2] + 1.2), 2), round(c[3] + 2.4, 2), 222, -10])
        return views

    @staticmethod
    def near_view(qx, qy, v):
        """True when a figure at (qx, qy) would stand within 3.2 m in front of view v, or within 1.2 m of it at all."""
        vx, vy, yaw = v[0], v[1], math.radians(v[2])
        dx, dy = qx - vx, qy - vy
        d = math.hypot(dx, dy)
        if d < 1.2:
            return True
        ahead = dx * math.sin(yaw) + dy * math.cos(yaw)
        side = abs(dx * math.cos(yaw) - dy * math.sin(yaw))
        return 0 < ahead < 3.2 and side < ahead * .75 + .4

    def make_shoppers(self):
        """Up to 20 figures standing in front of fixtures, clear of the tour route."""
        rng = random.Random(self.size * 7)
        route = self.route
        cands = []
        for x0, y0, x1, y1 in self.foot:
            if (x1 - x0) * (y1 - y0) < .15:
                continue
            for side, (px, py, fa) in enumerate((((x0 + x1) / 2, y0 - .42, 0), ((x0 + x1) / 2, y1 + .42, 180),
                                                  (x0 - .42, (y0 + y1) / 2, 90), (x1 + .42, (y0 + y1) / 2, 270))):
                for t in (-.3, 0, .3):
                    qx = px + (t * (x1 - x0) if side < 2 else 0)
                    qy = py + (t * (y1 - y0) if side >= 2 else 0)
                    if not self.free(qx, qy, .3):
                        continue
                    if any(s[0] - .2 < qx < s[2] + .2 and s[1] - .2 < qy < s[3] + .2 for s in self.L["studios"]):
                        continue                                      # shoppers stay out of the live studios
                    if self.L["studios"] and qy > self.L["sy"] - 1.6 and qx > self.L["xr"] - .2:
                        continue                                      # and keep the studio glass in view
                    if self.size == 500 and qx > self.L["xr"] and qy < self.L["boxes"][0][3] + .7:
                        continue                                      # nobody around the first brand counter (500 m2)
                    if any(self.near_view(qx, qy, v) for v in getattr(self, "views", None) or []):
                        continue                                      # nobody planted right in front of a camera viewpoint
                    dr = min(math.hypot(qx - r[0], qy - r[1]) for r in route[::3])
                    if dr < .55:
                        continue
                    cands.append((qx, qy, fa))
        rng.shuffle(cands)
        chosen = []
        for c in cands:
            if all(math.hypot(c[0] - o[0], c[1] - o[1]) > 1.6 for o in chosen):
                chosen.append(c)
        # live hosts: existing figures (2: tall woman in a pink top and satin skirt offering a product, 19: two vitamin jars)
        st = self.L["studios"]
        hosts = {2: st[0], 19: st[1]} if len(st) > 1 else ({2: st[0]} if st else {})
        count = {100: 12, 300: 17, 500: 20}[self.size]
        people = []
        heights = [1.64, 1.63, 1.67, 1.04, 1.67, 1.61, 1.69, 1.71, 1.66, 1.65, 1.82, 1.80, 1.66, 1.68, 1.69, 1.64, 1.69, 1.67, 1.66, 1.82]
        ch = self.checkout
        checkout_pose = {"x": round(ch[0] + .55, 2), "y": round(ch[3] + .45, 2), "facing": 180, "height": 1.65}
        it = iter(chosen)
        for look in range(count):
            if look == 9:
                people.append(checkout_pose); continue
            if look in hosts:                                 # behind the host desk, facing the studio glass
                s = hosts[look]
                people.append({"x": round(s[0] + 2.0, 2), "y": round(s[1] + 2.15, 2), "facing": 180, "height": 1.74 if look == 2 else heights[look]}); continue
            if look == 18:                                    # pale-pink-top figure is not used: park it far off-site
                people.append({"x": -80.0, "y": -80.0, "facing": 0, "height": heights[look]}); continue
            try:
                x, y, fa = next(it)
            except StopIteration:
                break
            people.append({"x": round(x, 2), "y": round(y, 2), "facing": round(fa + rng.uniform(-12, 12)), "height": heights[look]})
        self.shoppers = people

    # ---- textures
    def floor_texture(self):
        """ver01 floor: light oak herringbone across the store, large light porcelain tile carpets under
        the READY YOUNG / K-Beauty gondolas and the checkout band, baked contact shadows."""
        L, v, W, D = self.L, self.v, self.W, self.D
        ppm = 110
        w, h = round(W * ppm), round(D * ppm)
        X = lambda x: x * ppm
        Y = lambda y: (D - y) * ppm
        rng = random.Random(3)
        # herringbone drawn axis-aligned on a larger canvas, then turned 45 degrees
        pw, pl = .09, .45
        side = int(math.hypot(w, h)) + 40
        hb = Image.new("RGB", (side, side), "#b98d5c")
        hd = ImageDraw.Draw(hb)
        P = lambda m_: m_ * ppm
        tones = ["#d3ad7c", "#cfa775", "#d8b385", "#c99f6c", "#d6b080", "#cca370"]
        span = int(side / P(pw)) + 4
        for k in range(-span // 5 - 4, span // 5 + 4):
            tx, ty = -k * pl, k * pl
            for i in range(-span, span):
                for rx, ry, rw, rh in ((tx + i * pw, ty + i * pw, pw, pl), (tx + i * pw + pw, ty + i * pw, pl, pw)):
                    x0_, y0_ = P(rx) + side / 2, P(ry) + side / 2
                    if -40 < x0_ < side + 40 and -40 < y0_ < side + 40:
                        hd.rectangle((x0_ + .6, y0_ + .6, x0_ + P(rw) - .6, y0_ + P(rh) - .6), fill=rng.choice(tones))
        hb = hb.rotate(45, resample=Image.BICUBIC)
        img = hb.crop(((side - w) // 2, (side - h) // 2, (side - w) // 2 + w, (side - h) // 2 + h))
        d = ImageDraw.Draw(img)
        z = L["zones"]
        def tiles(rect, base="#e7e5e1", grout="#cdc9c2", tw=.6, th=1.2):
            x0, y0, x1, y1 = rect
            d.rectangle((X(x0) - 3, Y(y1) - 3, X(x1) + 3, Y(y0) + 3), fill="#c6a46c")          # brass edge
            d.rectangle((X(x0), Y(y1), X(x1), Y(y0)), fill=grout)
            yy, row = y0, 0
            while yy < y1:
                xx = x0 - (tw / 2 if row % 2 else 0)
                while xx < x1:
                    sh = rng.randint(-4, 4)
                    c = tuple(max(0, min(255, int(base[i:i + 2], 16) + sh)) for i in (1, 3, 5))
                    bx = (max(X(x0), X(xx) + 1), Y(min(y1, yy + th)) + 1, min(X(x1), X(xx + tw) - 1), Y(yy) - 1)
                    if bx[2] > bx[0] and bx[3] > bx[1]:
                        d.rectangle(bx, fill=c)
                    xx += tw
                yy += th; row += 1
        xr, ys = L["xr"], L["ys"]
        tiles((.9, v["front"] + .5, xr - .45, ys - .45))                     # READY YOUNG carpet
        tiles((.9, ys + .45, xr - .45, D - 1.0), "#ebe6e4")                   # K-Beauty carpet
        tiles((.4, .35, W - .4, v["front"] - .3), "#e3e0da")                  # entrance / checkout band
        for s in L["studios"]:
            d.rectangle((X(s[0]), Y(s[3]), X(s[2]), Y(s[1])), fill="#e9e3d8")
        # contact shadows under fixtures
        sh = Image.new("L", (w, h), 0)
        sd = ImageDraw.Draw(sh)
        for x0, y0, x1, y1 in self.foot:
            sd.rectangle((X(x0) - 4, Y(y1) - 4, X(x1) + 4, Y(y0) + 4), fill=150)
        sd.rectangle((0, 0, w, 6), fill=120); sd.rectangle((0, 0, 6, h), fill=120); sd.rectangle((w - 6, 0, w, h), fill=120)
        sh = sh.filter(ImageFilter.GaussianBlur(ppm * .09))
        dark = Image.new("RGB", (w, h), "#4f463b")
        img = Image.composite(dark, img, sh.point(lambda p: int(p * .55)))
        return img

    def ceiling_texture(self):
        """Charcoal open ceiling (rows run from y=0 at the top, the shader samples without a flip) with a
        wood ceiling and glowing coves over the brand street."""
        L, W, D = self.L, self.W, self.D
        ppm = 60
        w, h = round(W * ppm), round(D * ppm)
        rng = random.Random(5)
        img = Image.new("RGB", (w, h), "#2f2e2c")
        d = ImageDraw.Draw(img)
        for _ in range(int(W * D * 18)):                                       # sprayed slab texture
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            c = rng.choice(["#353331", "#2a2927", "#33312f"])
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=c)
        x = .3
        while x < W:                                                           # service ducts / joists
            d.line((x * ppm, 0, x * ppm, h), fill="#262523", width=3); x += 1.2
        xr, front, top = L["xr"], self.v["front"], self.street_top
        x0, y0, x1, y1 = xr, front, W, top
        d.rectangle((x0 * ppm, y0 * ppm, x1 * ppm, y1 * ppm), fill="#c4955f")
        xx = x0
        while xx < x1:                                                         # wood planks along the street
            yy = y0 - rng.uniform(0, 1.5)
            while yy < y1:
                ln = rng.uniform(1.2, 2.4)
                c = rng.choice(["#c99b65", "#bf8f5a", "#cfa26d", "#c69660"])
                rb = (xx * ppm + 1, max(y0, yy) * ppm + 1, min(x1, xx + .15) * ppm - 1, min(y1, yy + ln) * ppm - 1)
                if rb[2] > rb[0] and rb[3] > rb[1]:
                    d.rectangle(rb, fill=c)
                yy += ln
            xx += .15
        d.rectangle((x0 * ppm, y0 * ppm, x1 * ppm, y1 * ppm), outline="#e7c27a", width=3)
        glow = Image.new("L", (w, h), 0)
        gd = ImageDraw.Draw(glow)
        for bx0, by0, bx1, by1 in L["boxes"]:                                  # light coves over the counters
            r = (bx0 - .35, by0 - .45, bx1 + .35, by1 + .45)
            d.rectangle((r[0] * ppm - 4, r[1] * ppm - 4, r[2] * ppm + 4, r[3] * ppm + 4), fill="#e8c48a")
            d.rectangle((r[0] * ppm, r[1] * ppm, r[2] * ppm, r[3] * ppm), fill="#fffaf0")
            gd.rectangle((r[0] * ppm - 6, r[1] * ppm - 6, r[2] * ppm + 6, r[3] * ppm + 6), fill=110)
        glow = glow.filter(ImageFilter.GaussianBlur(ppm * .25))
        img = Image.composite(Image.new("RGB", (w, h), "#ffe9c4"), img, glow.point(lambda p: int(p * .6)))
        return img


def size_ok(v, m):
    return v >= m


def route_index_ok(x, y):
    return True


def save_webp(img, rel, quality=86):
    """Writes assets/<rel>.webp and the base64 script the tour uses from file://."""
    path = os.path.join(ROOT, "assets", rel + ".webp")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, quality=quality, method=6)
    data = base64.b64encode(open(path, "rb").read()).decode()
    embed = os.path.join(ROOT, "assets", "embed", rel + ".js")
    os.makedirs(os.path.dirname(embed), exist_ok=True)
    for attempt in range(6):                 # OneDrive can hold the file briefly while syncing
        try:
            with open(embed, "w", encoding="utf8") as f:
                f.write(f'(window.embeddedImages=window.embeddedImages||{{}})["assets/{rel}.webp"]="data:image/webp;base64,{data}";')
            break
        except OSError:
            import time; time.sleep(1.5)
    return f"assets/{rel}.webp"


def tiny(color, size=4):
    buf = io.BytesIO()
    Image.new("RGB", (size, size), color).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def load_base_catalog():
    t = open(os.path.join(ROOT, "ver01", "assets", "store-300.js"), encoding="utf8").read()
    return json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))["catalog"]


BASE_CATALOG = load_base_catalog()
BASE_SKUS = BASE_CATALOG["skus"]
for _s in BASE_SKUS:                       # the shared atlas grew from 4000 to 4800 px high
    _r = _s["rect"]
    _s["rect"] = [_r[0], _r[1] * 4000 / 4800, _r[2], _r[3] * 4000 / 4800]
NEW_SKUS = None
NEW_ORDER = ["dayson", "numed", "ever", "bnr", "xtreme", "ry_multi", "ry_bio", "ry_cream",
             "dayson2", "dayson3", "numed2", "numed3", "ever2", "ever3", "bnr2", "bnr3", "xtreme2", "xtreme3", "ry_omega", "ry_serum", "ry_sun", "ry_coll"]


def build(size, version):
    st = Store(size)
    st.build()
    W, D = st.W, st.D
    origin = [-1.5, -4.5, -.5]
    extent = [W + 3, D + 5, 4.5]
    groups, buf = st.mesh.pack(origin, extent)
    geo = base64.b64encode(gzip.compress(buf, 9)).decode()
    graphics = st.atlas.img
    gpath = save_webp(graphics, f"graphics-{size}", 88)
    mpath = save_webp(graphics.resize((2048, 2048), Image.LANCZOS), f"mobile-graphics-{size}", 86)
    fpath = save_webp(st.floor_texture(), f"floor-{size}", 84)
    cpath = save_webp(st.ceiling_texture(), f"ceiling-{size}", 84)
    v = f"?v={version}"
    images = [gpath + v, fpath + v, cpath + v, tiny("#bdb6aa"), "assets/reflection-300.webp", "assets/packages.webp" + v,
              tiny("#808080"), tiny("#bdb6aa"), tiny("#bdb6aa"), tiny("#808080"), tiny("#ffffff", 1)]
    L = st.L
    zone_rects = []
    for k in ("ready", "beauty", "health"):
        x0, y0, x1, y1 = L["zones"][k]
        zone_rects.append([round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3), ZONE_COLORS[k]])
    for s in L["studios"]:
        zone_rects.append([*[round(c, 3) for c in s], ZONE_COLORS["live"]])
    data = {
        "W": W, "D": D, "groups": groups, "grid": [st.gw, st.gh, CELL],
        "walls": base64.b64encode(bytes(st.occ)).decode(), "solid": base64.b64encode(bytes(st.solid)).decode(),
        "images": images, "geo": geo, "route": st.route, "stops": st.stops, "breaks": st.breaks, "views": st.views,
        "zones": [{"name": ZONE_NAMES[k], "color": ZONE_COLORS[k], "key": k} for k in st.zone_keys],
        "zoneRects": zone_rects, "shoppers": st.shoppers, "procedural": True,
        "extent": extent, "origin": origin,
        "catalog": {"skus": BASE_SKUS + [NEW_SKUS[k] for k in NEW_ORDER], "profiles": BASE_CATALOG["profiles"]},
        "products": st.products, "ceilingLights": st.lights,
        "mobileImages": {"0": mpath + v, "5": "assets/mobile-packages.webp" + v},
    }
    out = os.path.join(ROOT, "assets", f"store-{size}.js")
    with open(out, "w", encoding="utf8") as f:
        f.write(f"window.storeData[{size}]=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";")
    print(size, "groups", len(groups), "verts", sum(g["n"] for g in groups), "products", len(st.products),
          "route", len(st.route), "stops", st.stops, st.zone_keys, "shoppers", len(st.shoppers),
          "file %.1f MB" % (os.path.getsize(out) / 1e6))
    return st


if __name__ == "__main__":
    NEW_SKUS = packs.build()
    sizes = [int(s) for s in sys.argv[1:]] or [100, 300, 500]
    for s in sizes:
        build(s, 50)
