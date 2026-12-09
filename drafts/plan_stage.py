"""Draft zoning floor plans for the store (300 m2 and 500 m2 variants).

Usage: python plan.py <out_dir> [300|500 ...]
Needs Pillow. Coordinates are metres; origin at the front-left corner (entrance side),
y grows toward the back wall.

Concept: the live studios are a glass stage at the back centre. The seven health brands
stand as round pods on an arc facing that stage, and a diagonal promenade runs from the
entrance to the stage, splitting K-Beauty (left) from READY YOUNG (right). The sales floor
outside the studios and the entrance band is split 40 % health / 30 % / 30 %.
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

STUDIO = 4.0
VARIANTS = {
    300: dict(W=13.856, D=21.651, studios=1, front=3.0, pod=.62, shift=1.43),
    500: dict(W=18.0, D=27.78, studios=3, front=3.5, pod=.78, shift=1.40),
}
BRANDS = ["종근당건강", "WZBIO", "데이즈온", "뉴메드", "에버콜라겐", "비에날씬", "익스트림"]
BRAND_SUB = ["락토핏·아임비타·프로메가·아이클리어", "옵티젠·려원담·자연관·테론", "파라다이스그레인·원데이 유산균·알파CD",
             "키클래오·뇌보", "인앤업·타임 프라임", "비에날씬·비에날씬 프로", "트리플 아르기닌·블랙마카"]
COLORS = {"health": "#f1e3bf", "ready": "#d6e4f2", "beauty": "#ecd9ec", "live": "#e2e9ee", "front": "#e9e4da"}
FILL = {"wall": "#77746a", "island": "#77746a", "table": "#a59c88", "counter": "#4d4b45", "pod": "#9a6a24", "round": "#b07aa8",
        "kiosk": "#5d7fa6"}
F, FB = r"C:\Windows\Fonts\malgun.ttf", r"C:\Windows\Fonts\malgunbd.ttf"
font = lambda s, b=False: ImageFont.truetype(FB if b else F, s)


def poly_area(p):
    return abs(sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p)))) / 2


def layout(W, D, studios, front, pod, shift):
    sw = STUDIO * studios
    sx0, sx1, sy0 = (W - sw) / 2, (W + sw) / 2, D - STUDIO
    live = STUDIO * STUDIO * studios
    sales = W * (D - front) - live
    yb = D - (sales * .40 + live) / W                  # health band starts here
    cx = W / 2
    bx, tx = cx - shift, cx + shift                    # promenade: bottom-left to top-right; average x = W/2
    zones = {
        "front": [(0, 0), (W, 0), (W, front), (0, front)],
        "beauty": [(0, front), (bx, front), (tx, yb), (0, yb)],
        "ready": [(bx, front), (W, front), (W, yb), (tx, yb)],
        "health": [(0, yb), (W, yb), (W, D), (sx1, D), (sx1, sy0), (sx0, sy0), (sx0, D), (0, D)],
    }
    studios_r = [(sx0 + i * STUDIO, sy0, sx0 + (i + 1) * STUDIO, D) for i in range(studios)]
    edge = lambda y: bx + (tx - bx) * (y - front) / (yb - front)   # promenade x at depth y
    R, C = [], []                                       # rectangles, circles
    lab = []                                            # (text, x, y, anchor, size)

    # --- health: arc of brand pods facing the stage, brand walls on the sides ---
    acx, acy = cx, sy0
    rx, ry = min(sw / 2 + 2.4, W / 2 - 2.4), sy0 - yb - 1.45   # keep a walkway between pods and side walls
    for i in range(7):
        a = math.radians(195 + i * 25)
        C.append(("pod", acx + rx * math.cos(a), acy + ry * math.sin(a), pod, f"H{i+1}"))
    R.append(("wall", (0, yb + .9, .6, D - .1)))
    R.append(("wall", (W - .6, yb + .9, W, D - .1)))
    R.append(("wall", (.7, D - .6, sx0 - .3, D)))
    R.append(("wall", (sx1 + .3, D - .6, W - .7, D)))
    lab.append(("· 라이브 관람 광장 ·", cx, sy0 - .4, "mm", 14))

    # --- studios: glass fronts, two backdrop stands, host desk ---
    for (l, b, r, t) in studios_r:
        R.append(("wall", (l + .15, t - .7, l + 1.85, t - .15)))
        R.append(("wall", (l + 2.15, t - .7, l + 3.85, t - .15)))
        R.append(("table", (l + 1.2, b + 1.3, l + 2.8, b + 1.9)))

    # --- K-Beauty: wall shelves, gondolas, round tester islands, vanity bar ---
    R.append(("wall", (0, front + .9, .6, yb - .9)))
    mid = (front + yb) / 2
    R.append(("island", (1.5, front + 1.4, 2.4, mid - .5)))
    R.append(("island", (1.5, mid + .5, 2.4, yb - 1.6)))
    for k, fy in enumerate((.13, .33, .85)):
        y = front + (yb - front) * fy
        x = min(edge(y) - 1.6, 3.9 + k * .9)
        C.append(("round", x, y, .72, ""))
    R.append(("table", (1.5, yb - 1.1, min(edge(yb - 1.1) - 1.0, 6.0), yb - .55)))
    lab.append(("테스터 아일랜드", 3.9, front + (yb - front) * .13 - 1.05, "mm", 13))
    lab.append(("뷰티 바니티 바", 1.5, yb - .83, "lm", 13))

    # --- READY YOUNG: pharmacy counter, health check kiosk, gondolas, split wall ---
    R.append(("wall", (W - .6, front + 1.2, W, yb - .9)))
    R.append(("counter", (edge(front + 1.0) + 1.3, front + .9, edge(front + 1.0) + 4.3, front + 1.6)))
    lab.append(("약사 상담 카운터", edge(front + 1.0) + 1.3, front + 1.9, "lb", 13))
    gx = [W - 2.6, W - 4.6] + ([W - 6.6] if W > 16 else [])
    for x in gx:
        R.append(("island", (x, front + 3.0, x + .9, mid + .2)))
        R.append(("island", (x, mid + 1.2, x + .9, yb - 1.0)))
    ky = mid - 1.9
    C.append(("kiosk", edge(ky) + 1.6, ky, .55, ""))
    lab.append(("건강 측정 키오스크", edge(ky) + 1.75, ky + .95, "mm", 13))

    # --- entrance band: show window, centre entrance, checkout on the right ---
    R.append(("table", (.5, .25, bx - 1.2, .75)))
    lab.append(("시즌 쇼윈도", .5, .95, "lb", 13))
    R.append(("counter", (W - 4.2, 1.2, W - 1.2, 1.9)))
    R.append(("table", (W - 4.2, 2.3, W - 2.6, 2.7)))
    lab.append(("결제 카운터", W - 4.2, 1.0, "lt", 13))
    lab.append(("포장대", W - 2.45, 2.5, "lm", 13))

    # --- suggested route (entrance -> promenade -> stage -> loop -> checkout) ---
    pods_low = acy - ry
    route = [(cx - .8, .2), (cx - .8, front - .3), (edge(front + 1.6) + .5, front + 1.6), (edge(mid) + .45, mid),
             (edge(yb - .5) + .4, yb - .5), (cx - rx * .55, pods_low - .25), (1.25, yb + 2.0), (1.25, D - 1.5),
             (sx0 - .9, sy0 + .4), (cx, sy0 - 1.2), (sx1 + .9, sy0 + .4), (W - 1.25, D - 1.5), (W - 1.25, yb + 2.0),
             (W - 1.2, mid), (W - 1.2, front + 1.2), (W - 2.8, front - .6), (W - 1.1, .2)]
    return dict(zones=zones, studios=studios_r, rects=R, circles=C, labels=lab, route=route, sales=sales, yb=yb,
                edge=edge, front=front, mid=mid, live=live, entrance=cx - .8, exit=W - 1.1, acx=acx, acy=acy, rx=rx, ry=ry)


def spline(pts, n=14):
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
    L = layout(**v)
    area = {k: poly_area(p) for k, p in L["zones"].items()}
    S = min(814 / W, 1270 / D)
    PW, PH, ox, oy = 1414, 2000, 158, 347
    img = Image.new("RGB", (PW, PH), "#f5f3ee"); d = ImageDraw.Draw(img)
    X = lambda x: ox + x * S
    Y = lambda y: oy + (D - y) * S
    P = lambda pts: [(X(x), Y(y)) for x, y in pts]
    rect = lambda r: (X(r[0]), Y(r[3]), X(r[2]), Y(r[1]))
    d.rectangle((0, 40, PW, 220), fill="#1c1c1e"); d.rectangle((0, 220, PW, 226), fill="#c49a55")
    d.text((72, 82), "한국우수상품전용관", font=font(26), fill="#e9e3d6")
    d.text((70, 122), f"{size}㎡ 공간 구성 평면도 (안)", font=font(54, True), fill="#fbe8bf")

    for k, p in L["zones"].items():
        d.polygon(P(p), fill=COLORS[k])
    # promenade: a paved strip along the diagonal boundary
    e, fr, yb = L["edge"], L["front"], L["yb"]
    walk = [(e(fr) - .55, fr), (e(fr) + .55, fr), (e(yb) + .55, yb), (e(yb) - .55, yb)]
    d.polygon(P(walk), fill="#f7efe0")
    for k, p in L["zones"].items():
        d.polygon(P(p), outline="#a08a62", width=2)
    # plaza in front of the stage
    acx, acy, rx, ry = L["acx"], L["acy"], L["rx"], L["ry"]
    d.chord((X(acx - rx + .9), Y(acy + ry - .9), X(acx + rx - .9), Y(acy - ry + .9)), 0, 180, fill="#f7efe0")
    for l, b, r, t in L["studios"]:
        d.rectangle(rect((l, b, r, t)), fill=COLORS["live"], outline="#3b3b3d", width=4)
        d.line((X(l) + 3, Y(b), X(r) - 3, Y(b)), fill="#7fb0cf", width=7)       # glass front
        d.rectangle((X(l + 1.5), Y(b) - 5, X(l + 2.5), Y(b) + 5), fill=COLORS["live"])  # door
    for kind, r in L["rects"]:
        d.rectangle(rect(r), fill=FILL[kind])
    for kind, x, y, rad, txt in L["circles"]:
        d.ellipse((X(x - rad), Y(y + rad), X(x + rad), Y(y - rad)), fill=FILL[kind], outline="#f5f3ee", width=2)
        if txt:
            fo = font(17 if S > 50 else 16, True); w = d.textlength(txt, font=fo)
            d.text((X(x) - w / 2, Y(y) - 12), txt, font=fo, fill="#fff2d6")
    pts = [(X(x), Y(y)) for x, y in spline(L["route"], 40)]
    dense = [pts[0]]                                   # resample every 2 px so dashes are even
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / 2))
        dense += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    for i in range(0, len(dense) - 1):
        if (i // 5) % 2 == 0: d.line((dense[i], dense[i + 1]), fill="#b07a2a", width=3)
    pts = dense
    for (x0, y0), (x1, y1) in ((pts[len(pts) // 4], pts[len(pts) // 4 + 2]), (pts[len(pts) * 3 // 4], pts[len(pts) * 3 // 4 + 2])):
        ang = math.atan2(y1 - y0, x1 - x0)
        tip = (x1, y1)
        d.polygon([tip, (x1 - 13 * math.cos(ang - .45), y1 - 13 * math.sin(ang - .45)),
                   (x1 - 13 * math.cos(ang + .45), y1 - 13 * math.sin(ang + .45))], fill="#b07a2a")
    d.rectangle((ox, oy, X(W), Y(0)), outline="#3b3b3d", width=3)

    def tag(title, sub, mx, my, sz=26):
        cx, cy = X(mx), Y(my)
        for txt, fo, col, off in ((title, font(sz, True), "#2b2b2d", -20), (sub, font(16), "#5c5546", sz - 8)):
            w = d.textlength(txt, font=fo)
            d.rounded_rectangle((cx - w / 2 - 8, cy + off - 4, cx + w / 2 + 8, cy + off + fo.size + 6), 6, fill="#fbfaf6")
            d.text((cx - w / 2, cy + off), txt, font=fo, fill=col)
    mid = L["mid"]
    tag("K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%", 2.0 + (e(mid) - 2.6) / 2 + .6, mid + .5, 24)
    tag("레디영 READY YOUNG", f"{area['ready']:.1f}㎡ · 30%", (e(mid) + W - 2.6) / 2 + .3, mid + .5 + (1.3 if W > 16 else 0), 22)
    tag("건강기능식품 7개 브랜드", f"{area['health']:.1f}㎡ · 40%", W / 2, L["acy"] - 1.45, 22)
    for i, (l, b, r, t) in enumerate(L["studios"]):
        tag("LIVE " + (str(i + 1) if studios > 1 else "STUDIO"), "4×4 m · 16㎡", (l + r) / 2, b + 2.75, 20)
    tag("입구 · 결제/포장", f"{area['front']:.1f}㎡", W - 6.2 if W > 16 else W / 2 + 1.6, 2.15, 18)
    d.text((X(e(mid)) - 10, Y(mid)), "", font=font(12))
    for txt, x, y, anchor, sz in L["labels"]:
        d.text((X(x), Y(y)), txt, font=font(sz), fill="#3e3a32", anchor=anchor)
    # promenade caption, rotated along the diagonal
    ang = math.degrees(math.atan2((Y(yb) - Y(fr)), (X(e(yb)) - X(e(fr)))))
    cap = Image.new("RGBA", (200, 24), (0, 0, 0, 0)); ImageDraw.Draw(cap).text((100, 12), "메인 프롬나드", font=font(14, True), fill="#9a6a24", anchor="mm")
    cap = cap.rotate(-ang if ang < 0 else 180 - ang, expand=True, resample=Image.BICUBIC)
    cy_ = fr + (yb - fr) * .3
    img.paste(cap, (int(X(e(cy_)) - cap.width / 2), int(Y(cy_) - cap.height / 2)), cap)
    for txt, x in (("입구", L["entrance"]), ("출구", L["exit"])):
        d.rectangle((X(x - .7), Y(0) - 3, X(x + .7), Y(0) + 3), fill="#f5f3ee")
        w = d.textlength(txt, font=font(22, True)); d.text((X(x) - w / 2, Y(0) + 14), txt, font=font(22, True), fill="#2b2b2d")
    d.line((ox, 295, X(W), 295), fill="#8a8578", width=2); t = f"{W:.2f} m"
    d.text(((ox + X(W)) / 2 - d.textlength(t, font=font(20)) / 2, 262), t, font=font(20), fill="#3e3a32")
    d.line((116, oy, 116, Y(0)), fill="#8a8578", width=2)
    dim = Image.new("RGBA", (140, 30), (0, 0, 0, 0)); ImageDraw.Draw(dim).text((0, 0), f"{D:.2f} m", font=font(20), fill="#3e3a32")
    rot = dim.rotate(90, expand=True); img.paste(rot, (82, int((oy + Y(0)) / 2 - 50)), rot)

    lx, ly = 1028, 340
    d.text((lx, ly), "공간 구성", font=font(34, True), fill="#2b2b2d"); ly += 66
    live_name = "라이브 촬영실" + (f" × {studios}" if studios > 1 else "")
    for sw, name, info in (("health", "건강기능식품 7개 브랜드", f"{area['health']:.1f}㎡ · 40%"),
                           ("ready", "레디영", f"{area['ready']:.1f}㎡ · 30%"),
                           ("beauty", "K-Beauty Zone", f"{area['beauty']:.1f}㎡ · 30%"),
                           ("live", live_name, f"{L['live']:.1f}㎡ · 실당 4×4 m"),
                           ("front", "입구 · 결제/포장", f"{area['front']:.1f}㎡")):
        d.rectangle((lx, ly + 5, lx + 26, ly + 31), fill=COLORS[sw], outline="#a08a62")
        d.text((lx + 40, ly), name, font=font(22, True), fill="#2b2b2d"); d.text((lx + 40, ly + 32), info, font=font(17), fill="#6b6455")
        ly += 72
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 24
    d.text((lx, ly), "건강기능식품 브랜드 부스", font=font(24, True), fill="#2b2b2d"); ly += 48
    for i, (name, sub) in enumerate(zip(BRANDS, BRAND_SUB)):
        d.ellipse((lx - 2, ly - 1, lx + 32, ly + 33), fill=FILL["pod"])
        t = f"H{i+1}"; d.text((lx + 15 - d.textlength(t, font=font(14, True)) / 2, ly + 6), t, font=font(14, True), fill="#fff2d6")
        d.text((lx + 44, ly - 2), name, font=font(21, True), fill="#2b2b2d")
        d.text((lx + 44, ly + 28), sub, font=font(14), fill="#6b6455"); ly += 62
    ly += 6; d.line((lx, ly, 1355, ly), fill="#cfc9bc", width=2); ly += 22
    for sw, name, shape in (("#77746a", "매대·벽면 진열", "r"), ("#4d4b45", "카운터", "r"), ("#a59c88", "테이블·쇼윈도", "r"),
                            ("#b07aa8", "테스터 아일랜드", "c"), ("#5d7fa6", "건강 측정 키오스크", "c")):
        if shape == "r": d.rectangle((lx, ly + 4, lx + 40, ly + 22), fill=sw)
        else: d.ellipse((lx + 11, ly + 2, lx + 29, ly + 20), fill=sw)
        d.text((lx + 56, ly - 2), name, font=font(19), fill="#2b2b2d"); ly += 36
    d.line((lx, ly + 12, lx + 40, ly + 12), fill="#b07a2a", width=3)
    d.text((lx + 56, ly), "권장 동선", font=font(19), fill="#2b2b2d"); ly += 36
    d.line((lx, ly + 12, lx + 40, ly + 12), fill="#7fb0cf", width=6)
    d.text((lx + 56, ly), "촬영실 유리벽", font=font(19), fill="#2b2b2d")

    ny = 1700
    d.line((70, ny, 1345, ny), fill="#b8ab90", width=2)
    stage = "라이브 촬영실을 안쪽 가운데 유리 부스로 두어 입구에서 정면으로 보이는 '무대'로 사용" if studios == 1 else \
        f"라이브 촬영실 {studios}개를 안쪽 가운데에 나란히 붙여 'LIVE 스트리트' 무대로 구성 (각 실 유리벽·출입문은 광장 쪽)"
    notes = [f"· 배분 기준: 촬영실({L['live']:.0f}㎡)과 입구·결제 구역을 뺀 판매 면적 {L['sales']:.1f}㎡를 건강기능식품 40% · 레디영 30% · K-Beauty 30%로 나눔",
             "· " + stage,
             "· 건강기능식품 7개 브랜드는 무대를 바라보는 반원형 브랜드 부스(H1–H7)로 두고, 양옆 벽면에 브랜드 진열",
             "· 입구에서 무대까지 대각선 메인 프롬나드를 내어 왼쪽 K-Beauty, 오른쪽 레디영으로 자연스럽게 나눔"]
    for i, n in enumerate(notes):
        d.text((72, ny + 22 + i * 34), n, font=font(17), fill="#4a4538")
    seg = S
    for k, col in enumerate(("#3b3b3d", "#c2b28f", "#3b3b3d")):
        d.rectangle((76 + k * seg, 1915, 76 + (k + 1) * seg, 1921), fill=col)
    d.text((72, 1930), "0", font=font(16), fill="#3e3a32"); d.text((76 + 3 * seg - 14, 1930), "3 m", font=font(16), fill="#3e3a32")

    base = os.path.join(out, f"floor-plan-{size}-stage")
    img.save(base + ".png"); img.save(base + ".pdf", resolution=150)
    print(size, {k: round(a, 1) for k, a in area.items()}, "live", L["live"], "sales", round(L["sales"], 1),
          "yb", round(L["yb"], 2))


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for s in (sys.argv[2:] or VARIANTS):
        draw(int(s), out)
