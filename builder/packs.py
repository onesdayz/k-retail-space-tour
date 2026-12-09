"""Adds packshots for the seven health brands and READY YOUNG to the shared packages atlas.

The original atlas (ver01/assets/packages.webp) keeps every existing cell. New artwork goes into
cells that were empty, so the old normalized rects stay valid. Writes assets/packages.webp,
assets/mobile-packages.webp and returns the new SKU entries for the catalog.
"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FB, FR = r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf"
GI = r"C:\Windows\Fonts\georgiab.ttf"
AW, AH = 2400, 4800          # the ver01 atlas (2400x4000) on top, a new 800 px band below

# (key, brand, product, shape, aspect w/h, colours, cell px rect)
PACKS = [
    ("dayson", "DAYS ON", "데이즈온", "원데이 유산균", "tin", .56, ("#f4efe2", "#4f7a3a", "#c49a3a"), (404, 2404, 392, 592)),
    ("numed", "NUMED", "뉴메드", "키클래오", "box", 1.30, ("#1f3d63", "#f08a24", "#ffffff"), (804, 2404, 392, 592)),
    ("ever", "EVERCOLLAGEN", "에버콜라겐", "인앤업", "box", .80, ("#f6dfe4", "#b5546b", "#6b2b3b"), (1204, 2404, 392, 592)),
    ("bnr", "BNR17", "비에날씬", "비에날씬 프로", "tin", .60, ("#e7f4f4", "#2a8c8c", "#174f5a"), (1604, 2404, 392, 592)),
    ("xtreme", "XTREME", "익스트림", "트리플 아르기닌", "tin", .55, ("#1d1d1f", "#d23a2a", "#f2f2f2"), (2004, 2404, 392, 592)),
    ("ry_multi", "READY YOUNG", "레디영", "데일리 멀티비타민", "box", 1.20, ("#f2f6fc", "#1d5bab", "#2f4f7a"), (2004, 3004, 392, 592)),
    ("ry_bio", "READY YOUNG", "레디영", "장건강 유산균", "tin", .58, ("#ecf8f3", "#3fae8a", "#2f5d55"), (1904, 3604, 240, 392)),
    ("ry_cream", "READY YOUNG", "레디영", "링클 기능성 크림", "jar", 1.20, ("#ffffff", "#e79ab4", "#7a5a66"), (2152, 3604, 240, 392)),
    # second and third products per brand, in the new band (two rows of six 392 px cells)
    ("dayson2", "DAYS ON", "데이즈온", "파라다이스그레인", "box", 1.10, ("#fbf6e6", "#5c9a3c", "#c49a3a"), (4, 4004, 392, 392)),
    ("dayson3", "DAYS ON", "데이즈온", "알파CD", "tin", .56, ("#5c9a3c", "#f4efe2", "#ffffff"), (404, 4004, 392, 392)),
    ("numed2", "NUMED", "뉴메드", "뇌보", "box", 1.25, ("#fff4e8", "#f08a24", "#1f3d63"), (804, 4004, 392, 392)),
    ("numed3", "NUMED", "뉴메드", "키클래오 츄어블", "tin", .58, ("#f08a24", "#fff4e8", "#ffffff"), (1204, 4004, 392, 392)),
    ("ever2", "EVERCOLLAGEN", "에버콜라겐", "타임 프라임", "box", .85, ("#ffffff", "#d0607e", "#6b2b3b"), (1604, 4004, 392, 392)),
    ("ever3", "EVERCOLLAGEN", "에버콜라겐", "인앤업 젤리", "box", 1.30, ("#fbe5eb", "#d0607e", "#6b2b3b"), (2004, 4004, 392, 392)),
    ("bnr2", "BNR17", "비에날씬", "비에날씬", "tin", .60, ("#ffffff", "#2a9c9c", "#174f5a"), (4, 4404, 392, 392)),
    ("bnr3", "BNR17", "비에날씬", "비에날씬 슬림", "box", 1.15, ("#dcf2f1", "#2a9c9c", "#174f5a"), (404, 4404, 392, 392)),
    ("xtreme2", "XTREME", "익스트림", "블랙마카", "tin", .55, ("#eeeeef", "#d23a2a", "#2b2b2d"), (804, 4404, 392, 392)),
    ("xtreme3", "XTREME", "익스트림", "아르기닌 샷", "box", .90, ("#ffffff", "#d23a2a", "#2b2b2d"), (1204, 4404, 392, 392)),
    # READY YOUNG: pharmacist-picked supplements and functional cosmetics in light colours (fictional products)
    ("ry_omega", "READY YOUNG", "레디영", "알티지 오메가3", "tin", .50, ("#eaf4fb", "#4f9ad6", "#2f5d7c"), (1604, 4404, 192, 392)),
    ("ry_serum", "READY YOUNG", "레디영", "미백 기능성 세럼", "tin", .45, ("#f3effb", "#9b86d6", "#5a4d7a"), (1800, 4404, 192, 392)),
    ("ry_sun", "READY YOUNG", "레디영", "데일리 선크림", "tin", .42, ("#fffbe8", "#f2c94c", "#6b5a2a"), (1996, 4404, 192, 392)),
    ("ry_coll", "READY YOUNG", "레디영", "저분자 콜라겐", "box", .55, ("#fff1ec", "#f2a08a", "#7a4a3e"), (2192, 4404, 192, 392)),
]


def font(path, size):
    return ImageFont.truetype(path, size)


def fit_text(d, text, path, max_w, size):
    while size > 8 and d.textlength(text, font=font(path, size)) > max_w:
        size -= 1
    return font(path, size)


def artwork(brand, kor, product, shape, aspect, colors, w, h):
    """Front label filling the whole cell. Column x=.974 is the stock colour used for the sides."""
    bg, accent, ink = colors
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    if shape == "tin":
        d.rectangle((0, 0, w, h * .10), fill=accent)                      # lid band
        d.rectangle((0, h * .90, w, h), fill=accent)
        d.rectangle((0, h * .30, w, h * .62), fill=accent)
        f = fit_text(d, brand, GI, w * .82, int(h * .07))
        d.text((w / 2, h * .2), brand, font=f, fill=accent if bg != accent else ink, anchor="mm")
        f = fit_text(d, product, FB, w * .84, int(h * .075))
        d.text((w / 2, h * .42), product, font=f, fill=bg, anchor="mm")
        f = fit_text(d, kor, FB, w * .7, int(h * .05))
        d.text((w / 2, h * .54), kor, font=f, fill=bg, anchor="mm")
        f = font(FR, max(9, int(h * .032)))
        d.text((w / 2, h * .74), "건강기능식품", font=f, fill=ink, anchor="mm")
        d.text((w / 2, h * .80), "60 캡슐 · 30일분", font=f, fill=ink, anchor="mm")
    elif shape == "box":
        d.rectangle((0, 0, w * .09, h), fill=accent)
        d.rectangle((0, h * .78, w, h), fill=accent)
        f = fit_text(d, brand, GI, w * .7, int(h * .11))
        d.text((w * .14, h * .2), brand, font=f, fill=accent if bg != accent else ink, anchor="lm")
        f = fit_text(d, product, FB, w * .78, int(h * .13))
        d.text((w * .14, h * .44), product, font=f, fill=ink, anchor="lm")
        f = fit_text(d, kor + " · 건강기능식품", FR, w * .78, int(h * .065))
        d.text((w * .14, h * .62), kor + " · 건강기능식품", font=f, fill=ink, anchor="lm")
        f = font(FR, max(9, int(h * .055)))
        d.text((w * .14, h * .89), "1일 1회 · 30일분", font=f, fill=bg, anchor="lm")
    else:                                                                    # jar
        d.rectangle((0, 0, w, h * .34), fill=accent)                       # cap
        d.rectangle((0, h * .34, w, h * .37), fill=ink)
        f = fit_text(d, brand, GI, w * .8, int(h * .1))
        d.text((w / 2, h * .55), brand, font=f, fill=accent, anchor="mm")
        f = fit_text(d, product, FB, w * .8, int(h * .08))
        d.text((w / 2, h * .72), product, font=f, fill=ink, anchor="mm")
        f = font(FR, max(9, int(h * .055)))
        d.text((w / 2, h * .86), "주름개선 기능성 · 50ml", font=f, fill=ink, anchor="mm")
    d.rectangle((int(w * .955), 0, w, h), fill=accent if shape != "jar" else bg)
    return img


def build():
    old = Image.open(os.path.join(ROOT, "ver01", "assets", "packages.webp")).convert("RGB")
    assert old.size == (AW, 4000)
    src = Image.new("RGB", (AW, AH), "#ffffff")
    src.paste(old, (0, 0))
    skus = {}
    for key, brand, kor, product, shape, aspect, colors, (x, y, cw, ch) in PACKS:
        # Keep the artwork in the same proportion as the vessel front so text is not stretched.
        if shape == "box":
            w, h = cw, min(ch, round(cw / aspect))
        elif shape == "jar":
            w, h = cw, min(ch, round(cw / aspect))
        else:
            h, w = ch, min(cw, round(ch * aspect * 1.35))
        art = artwork(brand, kor, product, shape, aspect, colors, w, h)
        src.paste(Image.new("RGB", (cw, ch), colors[0]), (x, y))
        src.paste(art, (x, y))
        skus[key] = {"name": f"{kor} {product}", "shape": shape, "aspect": aspect,
                     "rect": [x / AW, y / AH, w / AW, h / AH]}
    src.save(os.path.join(ROOT, "assets", "packages.webp"), quality=88, method=6)
    src.resize((1229, round(1229 * AH / AW)), Image.LANCZOS).save(os.path.join(ROOT, "assets", "mobile-packages.webp"), quality=86, method=6)
    # the tour reads the base64 copies in assets/embed (so it also opens from file://): keep them in step
    import base64
    for rel in ("packages", "mobile-packages"):
        with open(os.path.join(ROOT, "assets", rel + ".webp"), "rb") as f:
            data = base64.b64encode(f.read()).decode()
        with open(os.path.join(ROOT, "assets", "embed", rel + ".js"), "w", encoding="utf8") as f:
            f.write(f'(window.embeddedImages=window.embeddedImages||{{}})["assets/{rel}.webp"]="data:image/webp;base64,{data}";')
    return skus


if __name__ == "__main__":
    print(build())
