"""Product-first zoning floor plans (300 m2 and 500 m2).

Usage: python plan_product.py <out_dir> [300|500 ...]
Needs Pillow. Coordinates are metres; origin at the front-left corner (entrance side),
y grows toward the back wall.

Concept: a wide central boulevard runs from the entrance to the back. Every gondola in the
middle zones runs perpendicular to it, so its end cap (hero products) faces the boulevard.
Each health brand gets its own island. The live studios sit quietly in the back-right corner
(stacked along the right wall for 500 m2). The floor outside the studios and the entrance band
is split 40 % health / 30 % READY YOUNG / 30 % K-Beauty, solved numerically.
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

STUDIO = 4.0
VARIANTS = {
    300: dict(W=13.856, D=21.651, studios=1, front=3.0, island=(2.0, 1.0)),
    500: dict(W=18.0, D=27.78, studios=3, front=3.2, island=(2.5, 1.1)),
}
BRANDS = ["종근당건강", "WZBIO", "데이즈온", "뉴메드", "에버콜라겐", "비에날씬", "익스트림"]
BRAND_SUB = ["락토핏·아임비타·프로메가·아이클리어", "옵티젠·려원담·자연관·테론", "파라다이스그레인·원데이 유산균·알파CD",
             "키클래오·뇌보", "인앤업·타임 프라임", "비에날씬·비에날씬 프로", "트리플 아르기닌·블랙마카"]
COLORS = {"health": "#f1e3bf", "ready": "#d6e4f2", "beauty": "#ecd9ec", "live": "#dcd8d1", "front": "#e9e4da"}
FILL = {"wall": "#77746a", "gondola": "#77746a", "table": "#a59c88", "counter": "#4d4b45", "cap": "#c8962e",
        "brand": "#9a6a24", "hero": "#b9874a"}
F, FB = r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\malgunbd.ttf"
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)


def overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def bisect(f, lo, hi):
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0: hi = mid
        else: lo = mid
    return (lo + hi) / 2


def layout(W, D, studios, front, island):
    st = [(W - STUDIO, D - STUDIO * (k + 1), W, D - STUDIO * k) for k in range(studios)]
    live = STUDIO * STUDIO * studios
    net = lambda r: (r[2] - r[0]) * (r[3] - r[1]) - sum(overlap(r, s) for s in st)
    sales = W * (D - front) - live
    yb = bisect(lambda y: net((0, y, W, D)) - .4 * sales, front + 2, D - 2)
    xs = bisect(lambda x: net((0, front, x, yb)) - net((x, front, W, yb)), 1, W - 1)
    zones = {"front": (0, 0, W, front), "beauty": (0, front, xs, yb), "ready": (xs, front, W, yb), "health": (0, yb, W, D)}
    area = {k: net(r) for k, r in zones.items()}
    blocked_x = lambda y0, y1: min([s[0] for s in st if s[1] < y1 + .9 and s[3] > y0 - .9] or [W])   # studio edge near a row
    R, lab, H = [], [], []
    BW = 2.6 if W > 16 else 2.2                         # boulevard width
    bl, br = xs - BW / 2, xs + BW / 2

    # --- middle zones: gondolas perpendicular to the boulevard, end caps facing it ---
    rows, y = [], front + 1.3
    while y + .9 <= yb - 1.3:
        rows.append(y); y += 2.3
    for i, y in enumerate(rows):
        if i == 0:
            R.append(("table", (1.6, y, bl - .3, y + .7))); lab.append(("테스터 바", (1.6 + bl - .3) / 2, y + .35, "mm", 13, "#fbfaf6"))
            R.append(("counter", (br + .3, y, min(W - 1.6, br + 3.6), y + .7)))
            lab.append(("약사 상담 카운터", (br + .3 + min(W - 1.6, br + 3.6)) / 2, y + .35, "mm", 13, "#fbfaf6"))
            continue
        R.append(("gondola", (1.6, y, bl - .3, y + .9))); R.append(("cap", (bl - .75, y, bl - .3, y + .9)))
        right = min(W - 1.6, blocked_x(y, y + .9) - 1.4)
        if right - (br + .3) > 1.5:
            R.append(("gondola", (br + .3, y, right, y + .9))); R.append(("cap", (br + .3, y, br + .75, y + .9)))
    R.append(("wall", (0, front + .9, .6, yb - .9)))
    rw_top = min([s[1] for s in st if s[1] < yb] or [yb]) - .9
    if rw_top - (front + .9) > 1: R.append(("wall", (W - .6, front + .9, W, rw_top)))
    hero = [(bl + .35, front + .35, br - .35, front + 1.0)]   # entrance hero table straddles the boulevard start
    for h in hero: R.append(("hero", h))
    lab.append(("베스트 · 신제품", xs, front + .68, "mm", 13, "#fbfaf6"))

    # --- health: seven brand islands in two rows + brand walls ---
    iw, ih = island
    deep = D - yb > 10                                  # deep band (500 m2): spread rows and add a tasting table
    r1 = yb + (2.0 if deep else 1.5)
    r2 = r1 + ih + (2.2 if deep else 1.6)
    if deep:
        ty = r2 + ih + 2.0
        tr = min([s[0] for s in st if s[1] < ty + 1 and s[3] > ty] or [W]) - 1.2
        R.append(("table", ((.6 + tr) / 2 - 1.6, ty, (.6 + tr) / 2 + 1.6, ty + .9)))
        lab.append(("브랜드 체험·시음 테이블", (.6 + tr) / 2, ty + .45, "mm", 13, "#fbfaf6"))
    lim1, lim2 = blocked_x(r1, r1 + ih) - .9, blocked_x(r2, r2 + ih) - .9
    def row(n, y, xmax, start):
        for k in range(n):
            cx = .6 + (xmax - .6) * (k + .5) / n
            H.append((start + k, (cx - iw / 2, y, cx + iw / 2, y + ih)))
    row(4, r1, min(W - .6, lim1), 0)
    row(3, r2, min(W - .6, lim2), 4)
    back_r = min([s[0] for s in st if s[3] >= D - .1] or [W]) - .3
    R.append(("wall", (.7, D - .6, back_r, D)))
    R.append(("wall", (0, yb + .9, .6, D - .1)))
    rh_top = min([s[1] for s in st if s[3] > yb] or [D]) - .3
    if rh_top - (yb + .9) > 1: R.append(("wall", (W - .6, yb + .9, W, rh_top)))

    # --- entrance band: checkout + packing on the right, new-in tables on the left ---
    R.append(("counter", (W - 4.4, 1.0, W - 1.4, 1.7))); lab.append(("결제 카운터", W - 2.9, 1.35, "mm", 13, "#fbfaf6"))
    R.append(("table", (W - 4.4, 2.1, W - 2.8, 2.5))); lab.append(("포장대", W - 2.6, 2.3, "lm", 13, "#3e3a32"))
    for x0 in (1.0, 3.4):
        if x0 + 1.8 < bl - .3:
            R.append(("hero", (x0, 1.0, x0 + 1.8, 2.0)))
    lab.append(("시즌 기획 테이블", 1.0, .75, "lm", 13, "#3e3a32"))

    route = [(xs - .3, .2), (xs - .3, front - .2), (xs - .5, yb - .5), (xs - 1.2, yb + .75), (1.15, yb + .9),
             (1.15, D - 1.2), (back_r - .8, D - 1.2), (min(lim2, W - 1.2) - .1, r2 - .8 + ih), (xs + 1.0, r2 - .8),
             (xs + .6, yb - .4), (xs + .55, front + 1.4), (W - 2.9, front - .55), (W - .9, .2)]
    gap_rows = [(a + .9 + b) / 2 for a, b in zip(rows, rows[1:])]
    return dict(zones=zones, area=area, studios=st, rects=R, brands=H, labels=lab, route=route, sales=sales, live=live,
                yb=yb, xs=xs, bl=bl, br=br, rows=rows, gaps=gap_rows, r1=r1, r2=r2, ih=ih, entrance=xs - .3, exit=W - .9)


def spline(pts, n=40):
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t +
                                   (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in range(2)))
    return out + [pts[-1]]


def draw(size, out):
    v = VARIANTS[size]; W, D, studios = v["W"], v["D"], v["studios"]
    L = layout(**v); area = L["area"]
    S = min(814 / W, 1270 / D)
    PW, PH, ox, oy = 1414, 2000, 158, 347
    img = Image.new("RGB", (PW, PH), "#f5f3ee"); d = ImageDraw.Draw(img)
    X = lambda x: ox + x * S
    Y = lambda y: oy + (D - y) * S
    rect = lambda r: (X(r[0]), Y(r[3]), X(r[2]), Y(r[1]))
    d.rectangle((0, 40, PW, 220), fill="#1c1c1e"); d.rectangle((0, 220, PW, 226), fill="#c49a55")
    d.text((72, 82), "한국우수상품전용관 · 제품 중심안", font=font(26), fill="#e9e3d6")
    d.text((70, 122), f"{size}㎡ 공간 구성 평면도 (안)", font=font(54, True), fill="#fbe8bf")
    for k, r in L["zones"].items():
        d.rectangle(rect(r), fill=COLORS[k])
    yb, xs = L["yb"], L["xs"]
    d.rectangle(rect((L["bl"], 0, L["br"], yb)), fill="#f7efe0")          # boulevard paving
    for k, r in L["zones"].items():
        d.rectangle(rect(r), outline="#a08a62", width=2)
    for s in L["studios"]:
        d.rectangle(rect(s), fill=COLORS["live"], outline="#5a5750", width=3)
        d.rectangle((X(s[0]) - 4, Y(s[1] + 2.6), X(s[0]) + 4, Y(s[1] + 1.6)), fill=COLORS["live"])   # door on the store side
        d.rectangle(rect((s[2] - .6, s[1] + .3, s[2] - .1, s[3] - .3)), fill="#8f8b82")              # backdrop stands
        d.rectangle(rect((s[0] + 1.3, s[1] + 1.4, s[0] + 1.9, s[1] + 2.6)), fill="#b3ab9a")          # host desk
        d.text((X(s[0] + 2.0), Y((s[1] + s[3]) / 2) - 10), "LIVE", font=font(16, True), fill="#5a5750", anchor="mm")
        d.text((X(s[0] + 2.0), Y((s[1] + s[3]) / 2) + 10), "4×4 m", font=font(13), fill="#6b6455", anchor="mm")
    for kind, r in L["rects"]:
        d.rectangle(rect(r), fill=FILL[kind])
    for i, r in L["brands"]:
        d.rounded_rectangle(rect(r), 6, fill=FILL["brand"], outline="#e7c27a", width=2)
        cx, cy = X((r[0] + r[2]) / 2), Y((r[1] + r[3]) / 2)
        d.text((cx, cy - 9), f"H{i+1}", font=font(16, True), fill="#fff2d6", anchor="mm")
        d.text((cx, cy + 11), BRANDS[i], font=font(12, True), fill="#fff2d6", anchor="mm")
    for txt, x, y, anchor, sz, col in L["labels"]:
        d.text((X(x), Y(y)), txt, font=font(sz), fill=col, anchor=anchor)
    pts = [(X(x), Y(y)) for x, y in spline(L["route"])]
    dense = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / 2))
        dense += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    for i in range(len(dense) - 1):
        if (i // 5) % 2 == 0: d.line((dense[i], dense[i + 1]), fill="#b07a2a", width=3)
    for f in (.2, .62):
        j = int(len(dense) * f); (x0, y0), (x1, y1) = dense[j], dense[j + 6]
        a = math.atan2(y1 - y0, x1 - x0)
        d.polygon([(x1, y1), (x1 - 13 * math.cos(a - .45), y1 - 13 * math.sin(a - .45)), (x1 - 13 * math.cos(a + .45), y1 - 13 * math.sin(a + .45))], fill="#b07a2a")
    d.rectangle((ox, oy, X(W), Y(0)), outline="#3b3b3d", width=3)

    def tag(title, sub, mx, my, sz=24):
        cx, cy = X(mx), Y(my)
        for txt, fo, col, off in ((title, font(sz, True), "#2b2b2d", -sz + 2), (sub, font(15), "#5c5546", 13)):
            w = d.textlength(txt, font=fo)
            d.rounded_rectangle((cx - w / 2 - 7, cy + off - 3, cx + w / 2 + 7, cy + off + fo.size + 5), 6, fill="#fbfaf6")
            d.text((cx - w / 2, cy + off), txt, font=fo, fill=col)
    g = L["gaps"]; gy = g[len(g) // 2] if g else (L["zones"]["beauty"][1] + yb) / 2
    tag("K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%", (1.6 + L["bl"] - .3) / 2, gy, 22)
    gy2 = g[max(0, len(g) // 2 - 1)] if len(g) > 1 else gy
    tag("레디영 READY YOUNG", f"{area['ready']:.1f}㎡ · 30%", (L["br"] + .3 + W - 1.6) / 2 - (1.2 if studios > 1 else 0), gy2, 20)
    tag("건강기능식품 7개 브랜드", f"{area['health']:.1f}㎡ · 40%", xs - 1.2, (L["r1"] + L["ih"] + L["r2"]) / 2, 20)
    tag("입구 · 결제/포장", f"{area['front']:.1f}㎡", (L["br"] + W - 4.4) / 2 + .2, 2.6 if W - L["br"] > 7 else 2.75, 16)
    # boulevard caption
    cap = Image.new("RGBA", (260, 24), (0, 0, 0, 0)); ImageDraw.Draw(cap).text((130, 12), "중앙 제품 대로", font=font(14, True), fill="#9a6a24", anchor="mm")
    cap = cap.rotate(90, expand=True)
    cy_ = (L["zones"]["beauty"][1] + yb) / 2
    img.paste(cap, (int(X(xs) - cap.width / 2), int(Y(cy_) - cap.height / 2)), cap)
    for txt, x in (("입구", L["entrance"]), ("출구", L["exit"])):
        d.rectangle((X(x - .7), Y(0) - 3, X(x + .7), Y(0) + 3), fill="#f5f3ee")
        d.text((X(x), Y(0) + 26), txt, font=font(22, True), fill="#2b2b2d", anchor="mm")
    d.line((ox, 295, X(W), 295), fill="#8a8578", width=2)
    d.text(((ox + X(W)) / 2, 275), f"{W:.2f} m", font=font(20), fill="#3e3a32", anchor="mm")
    d.line((116, oy, 116, Y(0)), fill="#8a8578", width=2)
    dim = Image.new("RGBA", (140, 30), (0, 0, 0, 0)); ImageDraw.Draw(dim).text((0, 0), f"{D:.2f} m", font=font(20), fill="#3e3a32")
    rot = dim.rotate(90, expand=True); img.paste(rot, (82, int((oy + Y(0)) / 2 - 50)), rot)

    lx, ly = 1028, 340
    d.text((lx, ly), "공간 구성", font=font(34, True), fill="#2b2b2d"); ly += 66
    for sw, name, info in (("health", "건강기능식품 7개 브랜드", f"{area['health']:.1f}㎡ · 40%"),
                           ("ready", "레디영", f"{area['ready']:.1f}㎡ · 30%"),
                           ("beauty", "K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%"),
                           ("live", "라이브 촬영실" + (f" × {studios}" if studios > 1 else ""), f"{L['live']:.1f}㎡ · 실당 4×4 m"),
                           ("front", "입구 · 결제/포장", f"{area['front']:.1f}㎡")):
        d.rectangle((lx, ly + 5, lx + 26, ly + 31), fill=COLORS[sw], outline="#a08a62")
        d.text((lx + 40, ly), name, font=font(22, True), fill="#2b2b2d"); d.text((lx + 40, ly + 32), info, font=font(17), fill="#6b6455")
        ly += 72
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 24
    d.text((lx, ly), "건강기능식품 브랜드 아일랜드", font=font(23, True), fill="#2b2b2d"); ly += 46
    for i, (name, sub) in enumerate(zip(BRANDS, BRAND_SUB)):
        d.rounded_rectangle((lx - 2, ly, lx + 34, ly + 30), 5, fill=FILL["brand"])
        d.text((lx + 16, ly + 15), f"H{i+1}", font=font(14, True), fill="#fff2d6", anchor="mm")
        d.text((lx + 46, ly - 3), name, font=font(20, True), fill="#2b2b2d")
        d.text((lx + 46, ly + 25), sub, font=font(14), fill="#6b6455"); ly += 58
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 20
    for sw, name in (("#77746a", "곤돌라·벽면 진열"), ("#c8962e", "엔드캡 (대표 제품)"), ("#b9874a", "베스트·기획 테이블"),
                     ("#4d4b45", "카운터"), ("#a59c88", "테스터 바·포장대")):
        d.rectangle((lx, ly + 4, lx + 40, ly + 22), fill=sw); d.text((lx + 56, ly - 2), name, font=font(18), fill="#2b2b2d"); ly += 33
    d.line((lx, ly + 12, lx + 40, ly + 12), fill="#b07a2a", width=3); d.text((lx + 56, ly), "권장 동선", font=font(18), fill="#2b2b2d")

    ny = 1700
    d.line((70, ny, 1345, ny), fill="#b8ab90", width=2)
    live_note = ("라이브 촬영실은 뒤쪽 오른편 모서리에 두어 매장 흐름에 방해되지 않게 함" if studios == 1 else
                 f"라이브 촬영실 {studios}개는 오른쪽 벽을 따라 뒤쪽에 세로로 붙여 매장 흐름에 방해되지 않게 함")
    notes = [f"· 배분 기준: 촬영실({L['live']:.0f}㎡)과 입구·결제 구역을 뺀 판매 면적 {L['sales']:.1f}㎡를 건강기능식품 40% · 레디영 30% · K-Beauty 30%로 나눔",
             f"· 입구에서 안쪽까지 폭 {2.6 if W > 16 else 2.2} m 중앙 대로를 두고, 모든 곤돌라 끝면(엔드캡)이 대로를 향하게 해 대표 제품이 바로 보이게 함",
             "· 건강기능식품 7개 브랜드는 브랜드별 단독 아일랜드(H1–H7)를 두어 각 제품이 독립적으로 드러나게 함",
             "· " + live_note]
    for i, n in enumerate(notes):
        d.text((72, ny + 22 + i * 34), n, font=font(17), fill="#4a4538")
    for k, col in enumerate(("#3b3b3d", "#c2b28f", "#3b3b3d")):
        d.rectangle((76 + k * S, 1915, 76 + (k + 1) * S, 1921), fill=col)
    d.text((72, 1930), "0", font=font(16), fill="#3e3a32"); d.text((76 + 3 * S - 14, 1930), "3 m", font=font(16), fill="#3e3a32")
    base = os.path.join(out, f"floor-plan-{size}-product")
    img.save(base + ".png"); img.save(base + ".pdf", resolution=150)
    print(size, {k: round(a, 1) for k, a in area.items()}, "live", L["live"], "sales", round(L["sales"], 1),
          "yb", round(yb, 2), "xs", round(xs, 2), "rows", len(L["rows"]))


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for s in (sys.argv[2:] or VARIANTS):
        draw(int(s), out)
