"""Brand-street floor plans based on the original 300 m2 shell, plus a 500 m2 version.

Usage: python plan_street.py <out_dir> [300|500 ...]
Needs Pillow. Coordinates are metres; origin at the front-left corner, y grows toward the back.

Layout: the right column lines up the seven health brands front to back and ends at the live
studio(s). The left side holds K-Beauty at the back and READY YOUNG at the front. For 500 m2 the
three studios sit side by side along the back wall at the end of the street (the brand column is
narrower than three studios, so the row reaches into the K-Beauty corner). Zone edges are solved
numerically so the floor outside the studios and the entrance band splits 40/30/30.
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

STUDIO = 4.0
# Brand display counter per bay: length across the column, depth, gap to the wall shelving.
# The original 300 m2 plan used 1.8 x 0.7 m stations about 1.5 m in front of the wall.
COUNTER = {100: (1.0, .45, .75), 300: (1.8, .7, 1.5), 500: (3.0, .8, 1.5)}
VARIANTS = {
    100: dict(W=8.0, D=12.5, front=2.2, studios=0, aisle=1.0, entrance_dx=.9, exit_dx=.8, narrow=True),
    300: dict(W=13.856, D=21.651, front=3.0, studios=1, aisle=1.9, entrance_dx=2.1, exit_dx=1.256),
    500: dict(W=18.0, D=27.78, front=3.5, studios=2, aisle=2.4, entrance_dx=2.3, exit_dx=1.5),
}
BRANDS = ["종근당건강", "WZBIO", "데이즈온", "뉴메드", "에버콜라겐", "비에날씬", "익스트림"]
BRAND_SUB = ["락토핏·아임비타·프로메가·아이클리어", "옵티젠·려원담·자연관·테론", "파라다이스그레인·원데이 유산균·알파CD",
             "키클래오·뇌보", "인앤업·타임 프라임", "비에날씬·비에날씬 프로", "트리플 아르기닌·블랙마카"]
COLORS = {"health": "#f1e3bf", "ready": "#d6e4f2", "beauty": "#ecd9ec", "live": "#dcd8d1", "front": "#e9e4da"}
FILL = {"lounge": "#8a7a66", "wall": "#77746a", "gondola": "#77746a", "table": "#a59c88", "counter": "#4d4b45", "cap": "#c8962e", "hero": "#b9874a"}
F, FB = r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\malgunbd.ttf"
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def bisect(f, lo, hi):
    for _ in range(80):
        m = (lo + hi) / 2
        if f(lo) * f(m) <= 0: hi = m
        else: lo = m
    return (lo + hi) / 2


def split(a, b, seg=2.0, gap=1.4):
    """Break a run from a to b into pieces of about 'seg' metres with 'gap' between them."""
    length = b - a
    if length <= seg * 1.35:
        return [(a, b)]
    n = max(1, round((length + gap) / (seg + gap)))
    piece = (length - (n - 1) * gap) / n
    return [(a + k * (piece + gap), a + k * (piece + gap) + piece) for k in range(n)]


def layout(W, D, front, studios, aisle, entrance_dx, exit_dx, narrow=False):
    st = [(W - STUDIO * (k + 1), D - STUDIO, W - STUDIO * k, D) for k in range(studios)]
    net = lambda r: (r[2] - r[0]) * (r[3] - r[1]) - sum(overlap(r, s) for s in st)
    live = STUDIO * STUDIO * studios
    sales = W * (D - front) - live
    xr = bisect(lambda x: net((x, front, W, D)) - .4 * sales, 1, W - 1)
    ys = bisect(lambda y: net((0, front, xr, y)) - net((0, y, xr, D)), front + 1, D - 1)
    zones = {"front": (0, 0, W, front), "ready": (0, front, xr, ys), "beauty": (0, ys, xr, D), "health": (xr, front, W, D)}
    area = {k: net(r) for k, r in zones.items()}
    sy = D - STUDIO if studios else D - 1.0               # studio fronts (or the back cross aisle)
    R, lab = [], []
    # brand column: right-wall bay + display counter per brand, H1 nearest the entrance
    # the seven bays run wall-to-wall: from the entrance band to the studio fronts (or the back shelving)
    b0, b1 = front, (sy if studios else D - .6)
    pitch = (b1 - b0) / 7
    cl, cd, cg = COUNTER[100 if narrow else (500 if W > 15 else 300)]
    cx1 = W - .6 - cg
    cx0 = cx1 - cl
    big = W > 15 and not narrow                           # 500 m2: brand towers, street islands, live lounge
    tw = 0                                                # no brand towers in front of the counters
    aisle = cx0 - tw - xr                                 # main street aisle up to the counters
    boxes, towers = [], []
    for i in range(7):
        y0 = b0 + i * pitch
        R.append(("wall", (W - .6, y0, W, y0 + pitch)))
        cy = y0 + pitch / 2
        boxes.append((cx0, cy - cd / 2, cx1, cy + cd / 2))
    sx0 = min([s[0] for s in st] or [W])
    if sx0 < xr + .3: sx0 = min(sx0, xr)                 # a row flush with the column edge counts as inside it
    if sx0 > xr + 1: R.append(("wall", (xr, D - .6, sx0 - (.1 if studios else 0), D)))
    # left side gondola columns (end caps face the cross aisle between READY YOUNG and K-Beauty)
    if narrow:                                            # 100 m2: two columns, 1.1 m from the wall
        cols = [1.7, xr - 1.2]
    else:
        # spread the columns evenly between the left wall aisle and the slim gondola / tester bar
        span = xr - 2.0 - 2.4 - .9
        count = max(1, int(span / 2.3) + 1)
        cols = [2.0 + k * (span / (count - 1) if count > 1 else 0) for k in range(count)]
    GI = .1                                               # slimmer 0.7 m centre gondolas (inset 0.1 m each side)
    R.append(("wall", (0, front, .6, ys)))
    gy0 = front + (1.3 if narrow else 1.6)                # gondolas start just past the entrance band
    # Gondolas come in short runs like the original plan (about 0.85-0.9 x 2.0 m, 1.4 m apart)
    # instead of one long island; the end cap sits on the run next to the cross aisle.
    for x in cols:
        for a, b in split(gy0, ys - 1.4):
            R.append(("gondola", (x + GI, a, x + .9 - GI, b)))
        R.append(("cap", (x + GI, ys - 1.4, x + .9 - GI, ys - 1.0)))
    if not narrow:
        for a, b in split(front + 1.6, ys - 1.0, 1.6):
            R.append(("gondola", (xr - 1.3, a, xr - .8, b)))
    R.append(("wall", (0, ys, .6, D)))
    kb_back_r = min(xr, sx0)
    R.append(("wall", (.6, D - .6, kb_back_r, D)))
    for x in (cols[:1] if narrow else cols):
        top = (D - 2.0 if narrow else D - 2.6) if x + .9 < sx0 - .3 else sy - 1.2
        R.append(("cap", (x + GI, ys + 1.0, x + .9 - GI, ys + 1.4)))
        for a, b in split(ys + 1.4, top):
            R.append(("gondola", (x + GI, a, x + .9 - GI, b)))
    if narrow:                                            # the second K-Beauty column is the tester bar
        tr = (cols[1] + .05, ys + 1.0, cols[1] + .85, D - 2.0)
    else:
        tx = max(xr - 1.7, cols[-1] + 2.0)
        tr = (tx, ys + 1.6, tx + .8, D - 3.0 if tx + .8 < sx0 - .3 else sy - 1.3)
    # 500 m2: a round feature island in the middle of each left zone replaces the centre runs
    if not narrow and W > 15 and len(cols) >= 3:
        cx = cols[1] + .45
        for name, lo, hi in (("ready", gy0, ys - 1.4), ("beauty", ys + 1.4, D - 2.6)):
            cy, rr = (lo + hi) / 2, 1.05
            R[:] = [e for e in R if not (e[0] == "gondola" and e[1][0] < cx + rr + .6 and e[1][2] > cx - rr - .6
                                         and e[1][1] < cy + rr + .5 and e[1][3] > cy - rr - .5 and lo - .1 <= e[1][1] <= hi + .1)]
            R.append(("island", (cx - rr, cy - rr, cx + rr, cy + rr)))
            lab.append(("웰니스 아일랜드" if name == "ready" else "뷰티 아일랜드", cx, cy, 13, "#fbfaf6"))
    runs = split(tr[1], tr[3], 1.8, 1.2)
    for a, b in runs:
        R.append(("table", (tr[0], a, tr[2], b)))
    tester = ("테스터 바", (tr[0] + tr[2]) / 2, sum(runs[0]) / 2)
    # entrance band
    if narrow:
        R.append(("counter", (.8, .6, 3.0, 1.2))); lab.append(("결제·포장 카운터", 1.9, .9, 13, "#fbfaf6"))
    else:
        R.append(("counter", (4.2, 1.0, 7.2, 1.7))); lab.append(("결제·포장 카운터", 5.7, 1.35, 13, "#fbfaf6"))
        R.append(("hero", (.8, 1.0, 2.9, 2.0))); lab.append(("시즌 기획 테이블", 1.85, .7, 13, "#3e3a32"))
    entrance, exit_ = xr + entrance_dx, W - exit_dx
    mid_gap = (cols[0] + .9 + cols[1]) / 2 if len(cols) > 1 else (cols[0] - .9 if narrow else 3.7)
    walk = xr + (.5 if big else aisle / 2 + .05)        # 500 m2: the walk keeps left of the street islands
    if big:
        for iy in (b0 + 2 * pitch, b0 + 4 * pitch, b0 + 6 * pitch):  # round islands on brand boundaries, right of the walk
            ix, ir = xr + 1.6, .55
            R.append(("island", (ix - ir, iy - ir, ix + ir, iy + ir))); lab.append(("헬스 픽", ix, iy, 12, "#fbfaf6"))
    route = [(entrance, .2), (entrance - .4, front + .5), (walk, front + 2.2), (walk, b1 - 1.6 if big else b1 - .6),
             (xr + aisle / 2, b1 - .6),
             (xr + aisle / 2, sy - .75), (xr - .9, sy - .75)]
    if sx0 < xr:                                          # walk along the studio row into K-Beauty
        route += [(sx0 - .3, sy - .75)]
    if narrow:
        route = route[:-2] + [(xr + aisle / 2, sy - .9), (xr - .3, sy - .6), (xr - .35, D - 1.5), (cols[0] - .5, D - 1.3), (cols[0] - .55, ys + .5), (cols[0] - .6, front + 1.6),
                              (cols[0] - .8, front + .2), (3.6, 1.4), (exit_, .2)]
    else:
        route += [(mid_gap + 1.0, D - 1.15) if sx0 >= xr else (mid_gap + 1.0, sy - 1.0), (mid_gap, D - 1.7 if sx0 >= xr else sy - 1.6),
                  (mid_gap, ys + .5), (mid_gap - .3, ys - .4), (mid_gap - .1, front + 2.0), (5.7, front - .3), (8.6, 1.0), (exit_, .2)]
    return dict(zones=zones, area=area, studios=st, rects=R, boxes=boxes, labels=lab, tester=tester, route=route,
                towers=towers, sales=sales, live=live, xr=xr, ys=ys, pitch=pitch, b1=b1, sy=sy, entrance=entrance, exit=exit_, aisle=aisle,
                mid_gap=mid_gap, sx0=sx0)


def spline(pts, n=40):
    out, P = [], [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t +
                                   (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in range(2)))
    return out + [pts[-1]]


def draw(size, out):
    v = VARIANTS[size]; W, D, front, studios = v["W"], v["D"], v["front"], v["studios"]
    L = layout(**v); area, xr, ys = L["area"], L["xr"], L["ys"]
    S = min(814 / W, 1270 / D)
    PW, PH, ox, oy = 1414, 2000, 158, 347
    img = Image.new("RGB", (PW, PH), "#f5f3ee"); d = ImageDraw.Draw(img)
    X = lambda x: ox + x * S
    Y = lambda y: oy + (D - y) * S
    rect = lambda r: (X(r[0]), Y(r[3]), X(r[2]), Y(r[1]))
    d.rectangle((0, 40, PW, 220), fill="#1c1c1e"); d.rectangle((0, 220, PW, 226), fill="#c49a55")
    d.text((72, 82), "한국우수상품전용관", font=font(26), fill="#e9e3d6")
    d.text((70, 122), f"{size}㎡ 공간 구성 평면도", font=font(54, True), fill="#fbe8bf")
    for k, r in L["zones"].items():
        d.rectangle(rect(r), fill=COLORS[k])
    for k, r in L["zones"].items():
        d.rectangle(rect(r), outline="#a08a62", width=2)
    for i, s in enumerate(L["studios"]):
        d.rectangle(rect(s), fill=COLORS["live"], outline="#5a5750", width=3)
        d.rectangle((X(s[0] + 1.3), Y(s[1]) - 4, X(s[0] + 2.5), Y(s[1]) + 4), fill=COLORS["live"])      # door toward the store
        d.rectangle(rect((s[0] + .3, s[3] - .6, s[2] - .3, s[3] - .1)), fill="#8f8b82")                # backdrop stands
        d.rectangle(rect((s[0] + 1.3, s[1] + 1.2, s[0] + 2.7, s[1] + 1.8)), fill="#b3ab9a")            # host desk
        name = "LIVE STUDIO" if studios == 1 else f"LIVE {i + 1}"
        d.text((X(s[0] + 2), Y(s[1] + 2.75)), name, font=font(17, True), fill="#5a5750", anchor="mm")
        d.text((X(s[0] + 2), Y(s[1] + 2.25)), "4×4 m · 16㎡", font=font(13), fill="#6b6455", anchor="mm")
    for kind, r in L["rects"]:
        if kind == "island":
            d.ellipse(rect(r), fill="#b9874a", outline="#e7c27a", width=3)
        elif kind == "lounge":
            d.rounded_rectangle(rect(r), 10, fill=FILL[kind], outline="#e7c27a", width=2)
        else:
            d.rectangle(rect(r), fill=FILL[kind])
    t = L["tester"]
    tl = Image.new("RGBA", (120, 22), (0, 0, 0, 0)); ImageDraw.Draw(tl).text((60, 11), t[0], font=font(13), fill="#fbfaf6", anchor="mm")
    tl = tl.rotate(90, expand=True); img.paste(tl, (int(X(t[1]) - tl.width / 2), int(Y(t[2]) - tl.height / 2)), tl)
    d.line((X(0), Y(ys), X(.6), Y(ys)), fill="#fbfaf6", width=3)        # READY YOUNG | K-Beauty wall boundary
    for i in range(8):                                    # brand boundaries on the continuous wall run
        yb = front + i * L["pitch"]
        d.line((X(W - .6), Y(yb), X(W), Y(yb)), fill="#fbfaf6", width=3)
    for tr in L["towers"]:                                # lit brand tower at the aisle end of each counter
        d.rectangle(rect(tr), fill="#5b3c12", outline="#e7c27a", width=2)
    for i, r in enumerate(L["boxes"]):
        d.rounded_rectangle(rect(r), 6, fill="#9a6a24", outline="#e7c27a", width=2)
        cx, cy = X((r[0] + r[2]) / 2), Y((r[1] + r[3]) / 2)
        bw = X(r[2]) - X(r[0])
        fs = 13
        while fs > 8 and d.textlength(BRANDS[i], font=font(fs, True)) > bw - 8: fs -= 1
        d.text((cx, cy), BRANDS[i], font=font(fs, True), fill="#fff2d6", anchor="mm")
    for txt, x, y, sz, col in L["labels"]:
        d.text((X(x), Y(y)), txt, font=font(sz), fill=col, anchor="mm")
    pts = [(X(x), Y(y)) for x, y in spline(L["route"])]
    dense = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / 2))
        dense += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    for i in range(len(dense) - 1):
        if (i // 5) % 2 == 0: d.line((dense[i], dense[i + 1]), fill="#b07a2a", width=3)
    for f in (.18, .55, .8):
        j = int(len(dense) * f); (x0, y0), (x1, y1) = dense[j], dense[j + 6]
        a = math.atan2(y1 - y0, x1 - x0)
        d.polygon([(x1, y1), (x1 - 13 * math.cos(a - .45), y1 - 13 * math.sin(a - .45)), (x1 - 13 * math.cos(a + .45), y1 - 13 * math.sin(a + .45))], fill="#b07a2a")
    d.rectangle((ox, oy, X(W), Y(0)), outline="#3b3b3d", width=3)

    def tag(title, sub, mx, my, sz=22):
        cx, cy = X(mx), Y(my)
        for txt, fo, col, off in ((title, font(sz, True), "#2b2b2d", -sz + 2), (sub, font(15), "#5c5546", 13)):
            w = d.textlength(txt, font=fo)
            d.rounded_rectangle((cx - w / 2 - 7, cy + off - 3, cx + w / 2 + 7, cy + off + fo.size + 5), 6, fill="#fbfaf6")
            d.text((cx - w / 2, cy + off), txt, font=fo, fill=col)
    tag("레디영 READY YOUNG", f"{area['ready']:.1f}㎡ · 30%", xr / 2 - .1, ys - .45, 20)
    inside = L["sx0"] >= xr                                # studios (if any) stay inside the brand column
    kb_y = D - 2.05 if inside else ys + (L["sy"] - ys) * .55
    kb_x = (xr / 2 if size == 500 else 3.75) if inside else L["mid_gap"]
    if size == 100: kb_x, kb_y = xr / 2, D - 1.25
    tag("K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%", kb_x, kb_y, 20 if size == 100 else 22)
    cap = Image.new("RGBA", (420, 26), (0, 0, 0, 0))
    ImageDraw.Draw(cap).text((210, 13), f"건강기능식품 브랜드 스트리트 · {area['health']:.1f}㎡ · 40%", font=font(15, True), fill="#9a6a24", anchor="mm")
    cap = cap.rotate(90, expand=True)
    img.paste(cap, (int(X(xr + (.2 if size == 100 else .45)) - cap.width / 2), int(Y((front + L["sy"]) / 2) - cap.height / 2)), cap)
    tag("입구 · 결제/포장", f"{area['front']:.1f}㎡", 10.9 if size == 300 else (L["entrance"] + L["exit"]) / 2 + .2, front - .7, 16)
    for txt, x in (("입구", L["entrance"]), ("출구", L["exit"])):
        d.rectangle((X(x - .7), Y(0) - 3, X(x + .7), Y(0) + 3), fill="#f5f3ee")
        d.text((X(x), Y(0) + 26), txt, font=font(22, True), fill="#2b2b2d", anchor="mm")
    d.line((ox, 295, X(W), 295), fill="#8a8578", width=2)
    d.text(((ox + X(W)) / 2, 275), f"{W:.2f} m", font=font(20), fill="#3e3a32", anchor="mm")
    d.line((116, oy, 116, Y(0)), fill="#8a8578", width=2)
    dim = Image.new("RGBA", (140, 30), (0, 0, 0, 0)); ImageDraw.Draw(dim).text((0, 0), f"{D:.2f} m", font=font(20), fill="#3e3a32")
    rot = dim.rotate(90, expand=True); img.paste(rot, (82, int((oy + Y(0)) / 2 - 50)), rot)
    d.line((X(xr), oy - 18, X(W), oy - 18), fill="#b07a2a", width=2)
    d.text(((X(xr) + X(W)) / 2, oy - 32), f"{W - xr:.2f} m", font=font(15), fill="#9a6a24", anchor="mm")

    lx, ly = 1028, 340
    d.text((lx, ly), "공간 구성", font=font(34, True), fill="#2b2b2d"); ly += 66
    rows = [("health", "건강기능식품 7개 브랜드", f"{area['health']:.1f}㎡ · 40%"),
            ("ready", "레디영", f"{area['ready']:.1f}㎡ · 30%"),
            ("beauty", "K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%")]
    if studios:
        rows.append(("live", "라이브 촬영실" + (f" × {studios}" if studios > 1 else ""), f"{L['live']:.1f}㎡ · 실당 4×4 m"))
    rows.append(("front", "입구 · 결제/포장", f"{area['front']:.1f}㎡"))
    for sw, name, info in rows:
        d.rectangle((lx, ly + 5, lx + 26, ly + 31), fill=COLORS[sw], outline="#a08a62")
        d.text((lx + 40, ly), name, font=font(22, True), fill="#2b2b2d"); d.text((lx + 40, ly + 32), info, font=font(17), fill="#6b6455")
        ly += 72
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 24
    d.text((lx, ly), "브랜드 스트리트 (입구 → 안쪽)", font=font(22, True), fill="#2b2b2d"); ly += 46
    for i, (name, sub) in enumerate(zip(BRANDS, BRAND_SUB)):
        d.rounded_rectangle((lx - 2, ly, lx + 34, ly + 30), 5, fill="#9a6a24")
        d.text((lx + 16, ly + 15), str(i + 1), font=font(14, True), fill="#fff2d6", anchor="mm")
        d.text((lx + 46, ly - 3), name, font=font(20, True), fill="#2b2b2d")
        d.text((lx + 46, ly + 25), sub, font=font(14), fill="#6b6455"); ly += 58
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 20
    for sw, name in (("#9a6a24", "브랜드 진열대"), ("#77746a", "곤돌라·벽면 진열"), ("#c8962e", "엔드캡 (대표 제품)"),
                     ("#4d4b45", "카운터"), ("#a59c88", "테스터 바"), ("#b9874a", "기획 테이블")):
        d.rectangle((lx, ly + 4, lx + 40, ly + 22), fill=sw); d.text((lx + 56, ly - 2), name, font=font(18), fill="#2b2b2d"); ly += 33
    d.line((lx, ly + 12, lx + 40, ly + 12), fill="#b07a2a", width=3); d.text((lx + 56, ly), "권장 동선", font=font(18), fill="#2b2b2d")

    ny = 1700
    d.line((70, ny, 1345, ny), fill="#b8ab90", width=2)
    live_note = {
        0: "· 라이브 촬영실 없이 브랜드 스트리트를 안쪽 끝까지 이어 브랜드별 진열 면적을 최대한 확보",
        1: "· 브랜드 스트리트 맨 안쪽 모서리에 라이브 촬영실을 두어 마지막 브랜드(익스트림) 바로 뒤에서 촬영",
        2: "· 브랜드 스트리트 끝 안쪽 벽을 따라 라이브 촬영실 2개를 나란히 배치 (문은 모두 매장 쪽)",
        3: "· 브랜드 스트리트 끝 안쪽 벽을 따라 라이브 촬영실 3개를 나란히 배치 (3번째 실은 K-Beauty 안쪽 모서리까지, 문은 모두 매장 쪽)",
    }[studios]
    basis = f"촬영실({L['live']:.0f}㎡)과 입구·결제 구역" if studios else "입구·결제 구역"
    notes = [f"· 배분 기준: {basis}을 뺀 판매 면적 {L['sales']:.1f}㎡를 건강기능식품 40% · 레디영 30% · K-Beauty 30%로 나눔",
             f"· 오른쪽 {W - xr:.2f} m 폭 구역에 7개 브랜드를 입구부터 안쪽까지 차례로 배치 (브랜드별 벽면 {L['pitch']:.2f} m + 전면 진열대)",
             live_note,
             "· 왼쪽은 앞쪽 레디영, 안쪽 K-Beauty Zone" + (" · 입구와 출구 위치는 기존 평면도와 같음" if size == 300 else "")]
    for i, n in enumerate(notes):
        d.text((72, ny + 22 + i * 34), n, font=font(17), fill="#4a4538")
    for k, col in enumerate(("#3b3b3d", "#c2b28f", "#3b3b3d")):
        d.rectangle((76 + k * S, 1915, 76 + (k + 1) * S, 1921), fill=col)
    d.text((72, 1930), "0", font=font(16), fill="#3e3a32"); d.text((76 + 3 * S - 14, 1930), "3 m", font=font(16), fill="#3e3a32")
    base = os.path.join(out, f"floor-plan-{size}-final")
    img.save(base + ".png"); img.save(base + ".pdf", resolution=150)
    return img
    print(size, {k: round(a, 1) for k, a in area.items()}, "xr", round(xr, 2), "ys", round(ys, 2), "pitch", round(L["pitch"], 2))


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    pages = [draw(int(s), out) for s in (sys.argv[2:] or (500, 300, 100))]
    if len(pages) > 1:                                    # one PDF with every size, smallest first
        pages[0].save(os.path.join(out, "floor-plans-final.pdf"), save_all=True, append_images=pages[1:], resolution=150)
