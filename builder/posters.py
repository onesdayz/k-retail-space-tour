"""Fictional Korean cosmetics campaign posters for the empty walls (PIL only).

Each poster is a quiet, editorial beauty ad: a soft tonal backdrop, one hero product rendered as glass /
cream jar / tube with real-looking highlights and a contact shadow, a serif English wordmark and short
Korean copy. The brands (SEORAE, ONHWA, MUNÉ) are invented for the tour.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont

SERIF, SERIF_I = r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\georgiai.ttf"
KR_SERIF = r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"
KR_LIGHT, KR = r"C:\Windows\Fonts\malgunsl.ttf", r"C:\Windows\Fonts\malgun.ttf"


def _font(path, size, weight=None):
    f = ImageFont.truetype(path, int(size))
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _solid(size, col, a=255):
    return Image.new("RGBA", size, _rgb(col) + (a,) if isinstance(col, str) else col)


def vgrad(size, top, bottom):
    w, h = size
    m = Image.linear_gradient("L").resize((w, h))
    return Image.composite(_solid(size, bottom), _solid(size, top), m)


def hband(size, edge, mid, power=1.0):
    """Horizontal profile: 'edge' at both sides, 'mid' in the centre (cylinder shading mask, L mode)."""
    w, h = size
    row = Image.new("L", (w, 1))
    px = row.load()
    for x in range(w):
        t = abs(x / max(w - 1, 1) * 2 - 1) ** power
        px[x, 0] = int(mid + (edge - mid) * t)
    return row.resize((w, h))


def glow(size, cx, cy, r, col, a=255):
    m = Image.new("L", size, 0)                       # blurred disc: no square edge anywhere
    ImageDraw.Draw(m).ellipse((cx - r * .55, cy - r * .55, cx + r * .55, cy + r * .55), fill=a)
    m = m.filter(ImageFilter.GaussianBlur(r * .35))
    layer = Image.new("RGBA", size, _rgb(col) + (0,))
    layer.putalpha(m)
    return layer


def rrect_mask(size, box, r):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle(box, r, fill=255)
    return m


def shade_body(size, box, r, base_top, base_bot, edge_dark=.55, power=1.6):
    """A rounded body filled with a vertical gradient and darkened towards its silhouette sides."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    body = vgrad((w, h), base_top, base_bot)
    dark = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    shade = hband((w, h), int(255 * edge_dark), 0, power)
    body = Image.composite(dark, body, shade)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    body.putalpha(m)
    out.alpha_composite(body, (x0, y0))
    return out


def highlight(size, box, r, a=200, blur=6):
    a, blur = int(a * .7), blur * 1.8                 # soft sheen, not a white bar
    m = rrect_mask(size, box, r).filter(ImageFilter.GaussianBlur(blur))
    layer = Image.new("RGBA", size, (255, 255, 255, 0))
    layer.putalpha(m.point(lambda p: p * a // 255))
    return layer


def contact_shadow(size, cx, cy, rx, ry, a=120, blur=18, col=(60, 40, 30)):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=a)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    layer = Image.new("RGBA", size, col + (0,))
    layer.putalpha(m)
    return layer


def text_c(d, cx, y, s, f, fill, spacing=0):
    if spacing:
        widths = [d.textlength(ch, font=f) for ch in s]
        total = sum(widths) + spacing * (len(s) - 1)
        x = cx - total / 2
        for ch, wd in zip(s, widths):
            d.text((x, y), ch, font=f, fill=fill)
            x += wd + spacing
    else:
        d.text((cx, y), s, font=f, fill=fill, anchor="ma")


def plinth(img, cx, top, w, h, col_top, col_side):
    W, H = img.size
    side = vgrad((int(w), int(h)), col_side[0], col_side[1])
    img.alpha_composite(side, (int(cx - w / 2), int(top)))
    ell = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(ell).ellipse((cx - w / 2, top - h * .18, cx + w / 2, top + h * .18), fill=_rgb(col_top) + (255,))
    img.alpha_composite(ell)


# ------------------------------------------------------------------ products
def dropper_bottle(img, cx, base, w, h, liquid_top, liquid_bot, glass="#f6eef0"):
    W, H = img.size
    bw, bh = w, h * .62
    bx0, by0 = cx - bw / 2, base - bh
    img.alpha_composite(contact_shadow(img.size, cx, base + 4, bw * .62, bw * .09, 150, bw * .06))
    # glass shell, then liquid inside
    img.alpha_composite(shade_body(img.size, (bx0, by0, bx0 + bw, base), bw * .16, glass, glass, .28, 2.4))
    li = bw * .07
    img.alpha_composite(shade_body(img.size, (bx0 + li, by0 + bh * .16, bx0 + bw - li, base - li), bw * .1, liquid_top, liquid_bot, .5, 1.8))
    # shoulder + collar + rubber bulb
    nw = bw * .42
    img.alpha_composite(shade_body(img.size, (cx - nw / 2, by0 - h * .05, cx + nw / 2, by0 + 6), 6, "#e9d3a8", "#b88f52", .55, 1.4))
    cw = bw * .5
    img.alpha_composite(shade_body(img.size, (cx - cw / 2, by0 - h * .16, cx + cw / 2, by0 - h * .045), 10, "#f1dfbd", "#c69b5c", .6, 1.3))
    bwid = bw * .34
    img.alpha_composite(shade_body(img.size, (cx - bwid / 2, by0 - h * .38, cx + bwid / 2, by0 - h * .15), bwid * .5, "#fbf7f2", "#e9dfd6", .35, 1.6))
    # glass highlights
    img.alpha_composite(highlight(img.size, (bx0 + bw * .16, by0 + bh * .1, bx0 + bw * .25, base - bh * .14), bw * .04, 210, bw * .015))
    img.alpha_composite(highlight(img.size, (bx0 + bw * .8, by0 + bh * .2, bx0 + bw * .84, base - bh * .3), bw * .02, 110, bw * .012))
    img.alpha_composite(highlight(img.size, (cx - bwid * .28, by0 - h * .36, cx - bwid * .12, by0 - h * .2), bwid * .1, 170, bwid * .05))
    # label
    d = ImageDraw.Draw(img)
    f = _font(SERIF, bw * .13)
    text_c(d, cx, by0 + bh * .42, "SEORAE", f, (122, 70, 82, 230), bw * .02)
    text_c(d, cx, by0 + bh * .58, "HYDRA GLOW", _font(KR, bw * .065), (122, 70, 82, 200), bw * .01)


def cream_jar(img, cx, base, w, h):
    img.alpha_composite(contact_shadow(img.size, cx, base + 4, w * .6, w * .08, 160, w * .05))
    jh, lh = h * .58, h * .42
    # glass jar body (deep amber-red)
    img.alpha_composite(shade_body(img.size, (cx - w / 2, base - jh, cx + w / 2, base), w * .12, "#8a2c24", "#4a120e", .55, 1.9))
    img.alpha_composite(highlight(img.size, (cx - w * .36, base - jh * .86, cx - w * .3, base - jh * .16), w * .02, 170, w * .012))
    img.alpha_composite(highlight(img.size, (cx + w * .3, base - jh * .8, cx + w * .33, base - jh * .3), w * .01, 90, w * .01))
    # brushed gold lid
    lid = (cx - w * .52, base - jh - lh, cx + w * .52, base - jh + 4)
    img.alpha_composite(shade_body(img.size, lid, w * .06, "#f3deac", "#b68a45", .62, 1.25))
    for k in range(0, int(lh), 3):                        # fine brushed lines
        ImageDraw.Draw(img).line((lid[0] + w * .05, lid[1] + k, lid[2] - w * .05, lid[1] + k), fill=(255, 245, 220, 18))
    img.alpha_composite(highlight(img.size, (cx - w * .4, lid[1] + lh * .12, cx - w * .3, lid[3] - lh * .14), w * .02, 200, w * .012))
    d = ImageDraw.Draw(img)
    text_c(d, cx, lid[1] + lh * .36, "ONHWA", _font(SERIF, w * .11), (98, 66, 28, 230), w * .025)
    text_c(d, cx, base - jh * .56, "홍삼 크림", _font(KR_SERIF, w * .085, 500), (238, 205, 160, 220))


def sun_tube(img, cx, base, w, h):
    img.alpha_composite(contact_shadow(img.size, cx, base + 4, w * .7, w * .1, 140, w * .06))
    cap_h = h * .16
    body = (cx - w / 2, base - h, cx + w / 2, base - cap_h)
    # tube flares toward the crimp (top), cap at bottom
    tube = Image.new("RGBA", img.size, (0, 0, 0, 0))
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).polygon([(cx - w * .62, base - h), (cx + w * .62, base - h), (cx + w / 2, base - cap_h), (cx - w / 2, base - cap_h)], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(1.2))
    shaded = shade_body(img.size, (cx - w * .62, base - h, cx + w * .62, base - cap_h), 4, "#fbfdfd", "#e3eeee", .32, 2.0)
    tube.alpha_composite(shaded)
    tube.putalpha(ImageChops.multiply(tube.getchannel("A"), m))
    img.alpha_composite(tube)
    ImageDraw.Draw(img).rectangle((cx - w * .62, base - h, cx + w * .62, base - h + h * .03), fill=(214, 228, 228, 255))
    img.alpha_composite(shade_body(img.size, (cx - w * .44, base - cap_h - 2, cx + w * .44, base), 8, "#9cc9c4", "#5f9892", .55, 1.4))
    img.alpha_composite(highlight(img.size, (cx - w * .36, base - h * .9, cx - w * .26, base - cap_h - h * .06), w * .03, 200, w * .02))
    d = ImageDraw.Draw(img)
    text_c(d, cx, base - h * .7, "MUNÉ", _font(SERIF, w * .2), (70, 118, 114, 235), w * .03)
    text_c(d, cx, base - h * .55, "DAILY SUN ESSENCE", _font(KR, w * .075), (70, 118, 114, 210), w * .01)
    text_c(d, cx, base - h * .47, "SPF50+  PA++++", _font(KR, w * .075), (70, 118, 114, 210))


# ------------------------------------------------------------------ posters
def _frame(img, ink):
    d = ImageDraw.Draw(img)
    W, H = img.size
    m = int(W * .045)
    d.rectangle((m, m, W - m, H - m), outline=ink, width=max(1, W // 600))


def poster_seorae(W=1000, H=1400):
    img = vgrad((W, H), "#f7e9e6", "#ecd2d0").convert("RGBA")
    img.alpha_composite(glow((W, H), W * .5, H * .5, W * .55, "#fff8f3", 230))
    # water ripples behind the bottle
    rip = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rip)
    for k in range(6):
        rx, ry = W * (.16 + k * .07), W * (.035 + k * .016)
        rd.ellipse((W / 2 - rx, H * .76 - ry, W / 2 + rx, H * .76 + ry), outline=(255, 255, 255, 120 - k * 16), width=3)
    img.alpha_composite(rip.filter(ImageFilter.GaussianBlur(1.5)))
    # petals
    pet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pet)
    for (px, py, r, a) in ((.21, .6, .03, 90), (.79, .52, .025, 80), (.72, .75, .022, 100)):
        pd.ellipse((W * px - W * r, H * py - W * r * .62, W * px + W * r, H * py + W * r * .62), fill=(232, 168, 176, a))
    img.alpha_composite(pet.filter(ImageFilter.GaussianBlur(5)))
    dropper_bottle(img, W * .5, H * .77, W * .27, H * .48, "#f3b7bf", "#d9818f")
    d = ImageDraw.Draw(img)
    ink = (110, 62, 72)
    text_c(d, W / 2, H * .085, "SEORAE", _font(SERIF, W * .09), ink + (255,), W * .03)
    text_c(d, W / 2, H * .17, "맑게 차오르는 수분광", _font(KR_SERIF, W * .056, 400), ink + (255,))
    text_c(d, W / 2, H * .225, "HYDRA GLOW SERUM", _font(KR_LIGHT, W * .026), ink + (220,), W * .012)
    text_c(d, W / 2, H * .885, "NEW  ·  히알루론 7중 앰플 세럼  30ml", _font(KR_LIGHT, W * .026), ink + (220,))
    _frame(img, ink + (90,))
    return img.convert("RGB")


def poster_onhwa(W=1000, H=1400):
    img = vgrad((W, H), "#efe3cf", "#d8c3a2").convert("RGBA")
    # a soft light beam from the top right
    beam = Image.new("L", (W, H), 0)
    ImageDraw.Draw(beam).polygon([(W * .55, 0), (W * .95, 0), (W * .62, H * .8), (W * .3, H * .8)], fill=90)
    beam = beam.filter(ImageFilter.GaussianBlur(W * .06))
    lay = Image.new("RGBA", (W, H), (255, 248, 232, 0)); lay.putalpha(beam)
    img.alpha_composite(lay)
    img.alpha_composite(glow((W, H), W * .5, H * .62, W * .42, "#fff6e4", 200))
    plinth(img, W * .5, H * .74, W * .56, H * .26, "#e8dcc8", ("#d8cab2", "#cbbb9f"))
    cream_jar(img, W * .5, H * .74, W * .34, H * .3)
    d = ImageDraw.Draw(img)
    ink = (92, 64, 34)
    text_c(d, W / 2, H * .085, "ONHWA", _font(SERIF, W * .09), ink + (255,), W * .035)
    text_c(d, W / 2, H * .17, "깊은 윤기의 시작", _font(KR_SERIF, W * .058, 400), ink + (255,))
    text_c(d, W / 2, H * .225, "RED GINSENG ROYAL CREAM", _font(KR_LIGHT, W * .026), ink + (220,), W * .012)
    text_c(d, W / 2, H * .885, "6년근 홍삼 · 탄력 영양 크림  50ml", _font(KR_LIGHT, W * .026), ink + (220,))
    _frame(img, ink + (90,))
    return img.convert("RGB")


def poster_mune(W=1000, H=1400):
    img = vgrad((W, H), "#e4f0ef", "#c9e0df").convert("RGBA")
    img.alpha_composite(glow((W, H), W * .66, H * .36, W * .3, "#fff3d6", 255))      # the sun
    img.alpha_composite(glow((W, H), W * .66, H * .36, W * .12, "#fffaf0", 255))
    # shadow of leaves across the backdrop
    sh = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(sh)
    for k in range(7):
        x = W * (.05 + k * .05); y = H * (.42 + k * .035)
        sd.ellipse((x, y, x + W * .22, y + W * .06), fill=70)
    sh = sh.filter(ImageFilter.GaussianBlur(W * .02))
    lay = Image.new("RGBA", (W, H), (80, 130, 126, 0)); lay.putalpha(sh)
    img.alpha_composite(lay)
    sun_tube(img, W * .5, H * .8, W * .26, H * .5)
    d = ImageDraw.Draw(img)
    ink = (52, 96, 92)
    text_c(d, W / 2, H * .085, "MUNÉ", _font(SERIF, W * .09), ink + (255,), W * .035)
    text_c(d, W / 2, H * .17, "가볍게 지키는 맑은 피부", _font(KR_SERIF, W * .054, 400), ink + (255,))
    text_c(d, W / 2, H * .225, "DAILY SUN ESSENCE  SPF50+", _font(KR_LIGHT, W * .026), ink + (220,), W * .012)
    text_c(d, W / 2, H * .885, "끈적임 없는 수분 선 에센스  50ml", _font(KR_LIGHT, W * .026), ink + (220,))
    _frame(img, ink + (90,))
    return img.convert("RGB")


POSTERS = [poster_seorae, poster_onhwa, poster_mune]


if __name__ == "__main__":
    import sys, os
    out = sys.argv[1]
    for k, f in enumerate(POSTERS):
        f().save(os.path.join(out, f"poster{k}.jpg"), quality=92)
