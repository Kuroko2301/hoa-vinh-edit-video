"""Khung tiêu đề mở đầu kiểu anh Hoàng ("title": {"style": "the_do"}): bảng đỏ vát cạnh viền trắng bên trái,
3–5 thanh trắng xếp chồng, chữ đen in hoa, chữ "tỷ" vẽ bằng củ tỏi như 6 hình mẫu (02/01/2027).

Chữ chỉ lấy từ tin đăng và lời người nói. Câu kiểu "HẠ 500TR", "CẮT LỖ", "TẶNG FULL NỘI THẤT" chỉ hiện khi có ghi / có nói.
skill.json, mục title: duration, top (mép trên), exact_price, discount (false = không ghi số tiền giảm), unit ("toi" | "TỶ"),
max_lines, lines (ghi sẵn các dòng, {T} = tỷ).
"""
import functools
import math
import os
import re

from PIL import Image, ImageDraw, ImageFont

import houseinfo as hi

HERE = os.path.dirname(os.path.abspath(__file__))
N = hi.NUM
RED, WHITE, BLACK = (226, 27, 52, 255), (255, 255, 255, 255), (12, 12, 12, 255)
LEFT, RIGHT, RIGHT_LOW = 40, 1000, 920       # dưới RAIL là cột nút thả tim / bình luận của TikTok
RAIL, MIN_TOP, LOW = 1000, 148, 1245        # trên MIN_TOP là thanh tìm kiếm, dưới LOW là phụ đề
SIZE, SIZE_MIN, GON, MAX_LINES = 82, 56, 60, 5     # GON: dòng nào ở cỡ này vẫn tràn thì viết gọn lại
SS = 3


def on(cfg):
    t = cfg.get("title") or {}
    return bool(t.get("enabled")) and t.get("style") == "the_do"


# ------------------------------------------------------------ chữ ----
def _tien(v):
    """Số tỷ -> chữ ngắn: 0.5 -> 500TR, 1 -> 1{T}."""
    return f"{hi._fmt(v)}{{T}}" if v >= 1 else f"{round(v * 1000)}TR"


def _gia_tri(so, don_vi, le=None):
    v = hi._f(so)
    if don_vi[:1] == "t" and don_vi.startswith("tr"):
        return v / 1000
    return v + (0.5 if le == "rưỡi" else int(le) / 10 ** len(le) if le else 0)


TY = r"(?:tỷ|tỉ|ty|tỳ|đồng)(?!\w)"
LE = r"(?:\s*(rưỡi|\d{1,3})(?!\s*(?:[\d.,]*\s*(?:m|mét|tầng|lầu|phòng|triệu|tr)\b)))?"


def giam_gia(low, price):
    """("tu", giá cũ, có nói cắt lỗ) | ("ha", số tỷ giảm) | None. Con số nào không hợp lý so với giá đang chào thì bỏ."""
    if not price:
        return None
    lo = bool(re.search(r"(?<!không )(?<!chưa )cắt lỗ", low))
    for m in re.finditer(r"\btừ\s+" + N + r"\s*(?:" + TY + LE + r")?[^\d.?!\n]{0,24}?\b(?:xuống|còn|về)\b[^\d.?!\n]{0,14}"
                         + N + r"\s*" + TY + LE, low):
        cu, moi = _gia_tri(m.group(1), "tỷ", m.group(2)), _gia_tri(m.group(3), "tỷ", m.group(4))
        if abs(moi - price) < 0.051 and price * 1.01 < cu <= price * 3:
            return "tu", round(cu, 2), lo
    best = 0
    for m in re.finditer(r"\b(?:hạ|ha(?= \d+ tri)|giảm|bớt)(?:\s+(?:giá|mạnh|tiếp|thêm|ngay|liền|hẳn|tới|đến|sâu|luôn|gần|hơn|được|cho)){0,3}\s+"
                         + N + r"\s*(triệu|tr\b|" + TY + ")" + LE, low):
        truoc = low[max(0, m.start() - 14):m.start()]
        if re.search(r"(không|chưa|đừng|sẽ|có thể|thương lượng)\s*$", truoc):
            continue
        v = _gia_tri(m.group(1), m.group(2), m.group(3))
        if 0.05 <= v <= price * 0.5:
            best = max(best, v)
    return ("ha", round(best, 2), lo) if best else None


def _hem(low):
    """(rộng hẻm m, trải nhựa / bê tông, cách mặt tiền m) từ 1 nguồn chữ."""
    rong = nhua = cach = None
    plain = hi.strip_accents(low)
    for m in re.finditer(r"\bhem\b(?:\s+(?!hong|sau|ben|cut|cach|ra|toi)[a-z]+){0,3}\s+(\d+(?:[.,]\d+)?)\s*(?:m|met)\b(?!\s*(?:2|²|vuong|ra\b|la ra|toi))", plain):
        if re.search(r"(?:cach|ra|toi|sat|gan)\s+(?:\w+\s+){0,2}$", plain[max(0, m.start() - 20):m.start()]):
            continue            # "cách hẻm xe hơi 30m" là khoảng cách
        if 1.5 <= hi._f(m.group(1)) <= 20:
            rong = hi._f(m.group(1))
            break
    if re.search(r"\bhẻm\b[^.?!\n]{0,24}nhựa", low):
        nhua = "NHỰA"
    elif re.search(r"\bhẻm\b[^.?!\n]{0,24}bê tông", low):
        nhua = "BÊ TÔNG"
    so = r"(\d{1,3})\s*(?:mét|m)\b"
    mt = r"(?:mặt tiền|mặt phố|mtkd|mt)\b"
    chen = r"(?:\s+(?:chỉ|khoảng|hơn|gần|tầm|có|là|đường|kinh doanh))*\s*"
    m = re.search(r"\bcách\s+(?:ra\s+)?" + mt + chen + so, low) or re.search(r"\bcách" + chen + so + r"\s+(?:là\s+)?(?:ra|tới|đến)\s+" + mt, low) \
        or re.search(r"(?<!hẻm )(?<!rộng )" + so + r"\s+(?:là\s+)?(?:ra|tới|đến)\s+(?:ngay\s+)?" + mt, low)
    if m and 3 <= int(m.group(1)) <= 300:
        cach = int(m.group(1))
    return rong, nhua, cach


# (mẫu tìm trong tin đăng / lời nói, chữ trên thanh)
DIEM_CONG = [
    (r"(?:tặng|để lại)\s+(?:lại\s+)?(?:full|toàn bộ|hết|lại)\s+(?:\w+\s+){0,2}nội thất|tặng nội thất", "TẶNG FULL NỘI THẤT"),
    (r"full nội thất|đầy đủ nội thất|nội thất đầy đủ", "FULL NỘI THẤT"),
    (r"(?:nhà nát|nhà cũ)[^.?!\n]{0,20}xây mới", "NHÀ NÁT XÂY MỚI"),
    (r"sổ hồng riêng|\bshr\b", "SỔ HỒNG RIÊNG"),
]


def _co(pat, low):
    return any(not re.search(r"(không|chưa|ko)\s+(?:có\s+)?$", low[max(0, m.start() - 12):m.start()])
               for m in re.finditer(pat, low))


def dong_chu(words, highlights, tin, cfg, gon=False):
    """Các dòng tiêu đề (gon: tối đa 4 dòng, gộp số tầng vào dòng DT để chữ to hơn khi mặt đứng gần khung); mỗi dòng là danh sách cách viết từ đủ tới gọn (dòng dài quá thì lấy cách gọn hơn)."""
    t = cfg["title"]
    if t.get("lines"):
        return [[str(x).upper()] for x in t["lines"]]
    H = {}
    for h in highlights:
        if h["kind"] == "district" and h["text"].lower().startswith("phường"):
            H.setdefault("ward", h)
        elif h.get("src") == "info" or h["kind"] not in H:
            H[h["kind"]] = h
    noi = re.sub(r"\s+", " ", " ".join(w["w"].strip() for w in words)).lower()
    tin = (tin or "").lower()
    tin1 = re.sub(r"[ \t]+", " ", tin)
    txt = lambda k: (H.get(k) or {}).get("text", "")                                        # noqa: E731
    tran = lambda x: re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+(?=\D{4})", "", x).upper()      # noqa: E731

    price = (H.get("price") or {}).get("value")
    gia = ""
    if price:
        tron = abs(price - round(price)) < 1e-6
        gia = f"GIÁ {hi._fmt(price)}{{T}}" if t.get("exact_price") or tron or price < 1 else f"NHỈNH {math.floor(price)}{{T}}"
    strong, loai = txt("strong").upper(), ((H.get("strong") or {}).get("loai") or "").upper()
    land = txt("landmark").upper()

    # dòng vị trí: mặt tiền / hẻm
    vi_tri = []
    mat_tien = re.match(r"MẶT TIỀN|NHÀ MẶT TIỀN|CĂN GÓC", strong)
    if mat_tien:
        vi_tri = [strong] + (["MẶT TIỀN KD"] if "KINH DOANH" in strong else [])
    else:
        a, b = _hem(tin1), _hem(noi)
        rong, nhua, cach = (x if x is not None else y for x, y in zip(a, b))
        xe = next((x for x in ("XE TẢI", "XE HƠI", "Ô TÔ") if f"HẺM {x}" in (strong, loai)), "")
        r = f" {hi._fmt(rong)}M" if rong else ""
        if (r or xe) and cach:
            vi_tri += [f"HẺM {xe}{r} CÁCH MT {cach}M" if xe and not r else f"HẺM{r} CÁCH MT {cach}M"]
        if xe:
            vi_tri.append(f"HẺM {xe}{r}")
        elif r:
            vi_tri.append(f"HẺM {nhua}{r}" if nhua else f"HẺM{r}")
        elif cach:
            vi_tri.append(f"CÁCH MẶT TIỀN {cach}M")

    st, qu = tran(txt("street")), tran(txt("district")) or tran(txt("ward"))
    vua = lambda x: _rong(x, cfg, GON) <= _cho(GON, RIGHT)        # noqa: E731
    noi_o = [x for x in (f"{st} - {qu}" if st and qu else "", st or qu) if x]
    if qu and vi_tri and not (st and vua(noi_o[0])):    # "HẺM NHỰA 6M TÂN PHÚ" như mẫu: quận đi chung dòng hẻm
        if vua(f"{vi_tri[0]} {qu}"):
            vi_tri, noi_o = [f"{vi_tri[0]} {qu}"] + vi_tri, [st] if st else []
    dims = re.sub(r"/[\d.]+", "", txt("dims")).upper().replace("M", "")
    area = re.sub(r"\s*M²$", "M2", txt("area").upper())
    dt = [f"DT: {dims} - {area}", f"DT: {dims}"] if dims and area else [f"DT: {dims or area}"] if dims or area else []
    tang = txt("floors").upper()
    pn = re.sub(r"\s*PHÒNG NGỦ", "PN", txt("rooms").upper())

    # dòng mở đầu: giảm giá -> điểm mạnh / tiện ích -> giá
    hook, gia_o_hook = [], False
    gg = None if t.get("discount") is False else giam_gia(noi, price) or giam_gia(tin1, price)
    if gg and gg[0] == "tu":
        hook = [f"{'CẮT LỖ' if gg[2] else 'GIẢM'} {hi._fmt(gg[1])}{{T}} {'VỀ' if gg[2] else 'CÒN'} {hi._fmt(price)}{{T}}"]
        gia_o_hook = True
    elif gg:
        hook = [f"{'CẮT LỖ' if gg[2] else 'HẠ'} {_tien(gg[1])} - {gia}"]
        gia_o_hook = True
    elif not mat_tien and strong and not strong.startswith("HẺM") and (strong, loai) != ("SÁT MẶT TIỀN",) * 2:
        hook = [strong]
    elif land:
        hook = [land]
    cong = next((x for p, x in DIEM_CONG if _co(p, noi) or _co(p, tin1)), "")

    if gon:
        if dims and tang:
            dt, tang = [f"DT: {dims} - {tang}"], ""
        pn = ""
        if vi_tri and not gia_o_hook:
            hook = []
    cuoi = [x for x in (tang, pn if gia_o_hook else gia) if x]
    if not gia_o_hook and not tang and pn:
        cuoi = [x for x in (pn, gia) if x]
    rows = [hook, vi_tri, noi_o, dt, [" - ".join(cuoi)] if cuoi else []]
    rows = [r for r in rows if r]
    limit = 4 if gon else int(t.get("max_lines", MAX_LINES))
    if len(rows) < limit and not gon:       # còn chỗ: thêm tiện ích hoặc điểm cộng có thật
        them = land if land and [land] != hook else cong
        if them:
            rows.insert(-1 if cuoi and not gia_o_hook else len(rows), [them])
    while len(rows) > limit:
        rows.remove(vi_tri if vi_tri in rows and hook else rows[0])
    return rows


# ------------------------------------------------------------- vẽ ----
@functools.lru_cache(maxsize=64)
def _font_at(path, px):
    return ImageFont.truetype(path, px, layout_engine=ImageFont.Layout.BASIC)


def _font_path(cfg):
    fn = cfg["title"].get("font_file") or "MontserratHTN-ExtraBold.ttf"
    for d in list(cfg.get("_fonts_dirs") or []) + [os.path.join(HERE, "fonts")]:
        if os.path.exists(os.path.join(d, fn)):
            return os.path.join(d, fn)
    return os.path.join(HERE, "fonts", "MontserratHTN-ExtraBold.ttf")


def _manh(s, cfg):
    """Tách dòng thành các mảnh chữ / củ tỏi."""
    if cfg["title"].get("unit", "toi") != "toi":
        return [s.replace("{T}", " " + cfg["title"]["unit"])]
    out = []
    for i, x in enumerate(s.split("{T}")):
        out += ([None] if i else []) + ([x] if x else [])
    return out


def _rong(s, cfg, size):
    f = _font_at(_font_path(cfg), 200)
    return sum(0.98 * size if x is None else f.getlength(x) * size / 200 for x in _manh(s, cfg))


def _cho(size, right):
    """Bề ngang còn cho chữ: trừ mép đỏ và lề trong thanh."""
    return right - LEFT - size * (0.95 + 0.62)


def xep(rows, cfg, right):
    """Chọn cách viết + cỡ chữ chung cho mọi dòng. Trả về (các dòng, cỡ chữ)."""
    lines = []
    for r in rows:
        lines.append(next((x for x in r if _rong(x, cfg, GON) <= _cho(GON, right)), r[-1]))
    size = SIZE
    while size > SIZE_MIN and any(_rong(x, cfg, size) > _cho(size, right) for x in lines):
        size -= 1
    return lines, size


class Khung:
    """Kích thước khung theo cỡ chữ (tỉ lệ đo từ hình mẫu)."""

    def __init__(self, n, size):
        self.n, self.size = n, size
        self.bar, self.gap = round(size * 1.42), max(5, round(size * 0.085))
        self.tren, self.duoi = round(size * 0.62), round(size * 0.68)
        self.h = self.tren + n * (self.bar + self.gap) - self.gap + self.duoi
        self.x = LEFT + round(size * 0.95)

    def y(self, i):
        return self.tren + i * (self.bar + self.gap)


def _luu(im, path):
    im.resize((im.width // SS, im.height // SS), Image.LANCZOS).save(path)


def ve_bang(k, path):
    """Bảng đỏ vát cạnh, viền trắng dày bên trái và dưới."""
    s, h = k.size, k.h
    w = round(s * 0.95 + s * 1.0)
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dinh, day = s * 0.52, h - s * 1.15          # mép trái nghiêng: đỉnh lệch phải, chân lệch trái
    p = lambda *q: [(x * SS, y * SS) for x, y in q]                 # noqa: E731
    d.polygon(p((dinh - s * 0.1, 0), (w, s * 0.62), (w, h), (0, day)), fill=WHITE)
    d.polygon(p((dinh + s * 0.03, s * 0.02), (w, s * 0.66), (w, h - s * 0.13), (s * 0.12, day - s * 0.03)), fill=RED)
    _luu(im, path)


def ve_thanh(line, k, cfg, path):
    """1 thanh trắng + chữ đen. Trả về bề ngang."""
    s, le = k.size, k.size * 0.31
    w = math.ceil(_rong(line, cfg, s) + 2 * le)
    im = Image.new("RGBA", (w * SS, k.bar * SS), WHITE)
    d = ImageDraw.Draw(im)
    f = _font_at(_font_path(cfg), s * SS)
    tren, duoi = f.getbbox("H", anchor="ls")[1], 0
    base = k.bar * SS * 0.535 - (tren + duoi) / 2                   # chữ hoa nằm giữa thanh, chừa chỗ cho dấu mũ
    x = le * SS
    for m in _manh(line, cfg):
        if m is None:
            c = round(0.92 * s * SS)
            toi = Image.open(os.path.join(HERE, "assets", "cu-toi.png")).convert("RGBA").resize((c, c), Image.LANCZOS)
            im.alpha_composite(toi, (round(x + 0.03 * s * SS), round(base + tren / 2 - c * 0.53)))
            x += 0.98 * s * SS
        else:
            d.text((x, base), m, font=f, fill=BLACK, anchor="ls")
            x += f.getlength(m)
    _luu(im, path)
    return w


def cho_dat(n, size, band, top):
    """(mép trên, cỡ chữ) không đè mặt: giữ chỗ cũ -> trên đầu -> dưới cằm -> thu nhỏ bớt."""
    import macdinh
    if not band:
        return top, size
    a, b = band[0] - 16, band[1] + 30
    for s in range(size, SIZE_MIN - 1, -2):
        h = Khung(n, s).h - Khung(n, s).duoi       # đuôi nhọn nằm sát mép trái, không tính
        y = macdinh.free_y(band, h, MIN_TOP, LOW, top)
        if y + h <= a or y >= b:
            return y, s
    return macdinh.free_y(band, Khung(n, SIZE_MIN).h, MIN_TOP, LOW, top), SIZE_MIN


def mat(faces, t1, phu):
    """(giữa phần tóc, cằm) trong lúc tiêu đề hiện; bỏ 10% khung người nói nhún cao nhất / dò mặt lệch."""
    fs = [f for t, f in faces if f and t <= t1 and not any(a <= t <= b for a, b in phu)]
    if not fs:
        return None
    tops, cams, n = sorted(f[1] - 0.12 * f[3] for f in fs), sorted(f[1] + f[3] for f in fs), len(fs) // 10
    return tops[n], cams[-1 - n]


def plan(S, cfg, highlights, base, tmp, log):
    """Vẽ khung tiêu đề. Trả về các lớp cho ffmpeg (loại "cg" của pipeline)."""
    import macdinh
    t = cfg["title"]
    rows = dong_chu(S["new_words"], highlights, S.get("listing"), cfg)
    if not rows:
        log("Tiêu đề: không có thông tin căn nhà nên bỏ qua")
        return []
    tend = max(0.8, min(float(t.get("duration", 6)), S["new_dur"] - 0.5))
    phu = [(o[2], o[2] + o[3]) for o in S.get("overlays") or []]
    band = mat(macdinh.main_faces(base, log), tend, phu)
    top = int(t.get("top", 260))

    def thu(rows):
        for right in (RIGHT, RIGHT_LOW):
            lines, size = xep(rows, cfg, right)
            y, size = cho_dat(len(lines), size, band, top)
            if y + Khung(len(lines), size).h <= RAIL:
                break
        return lines, size, y

    lines, size, y = thu(rows)
    if size < GON + 2 and len(lines) > 4 and not t.get("lines"):     # mặt chiếm chỗ làm chữ nhỏ: bớt dòng cho chữ to
        it = thu(dong_chu(S["new_words"], highlights, S.get("listing"), cfg, True))
        if it[1] > size:
            lines, size, y = it
    k = Khung(len(lines), size)
    png = os.path.join(tmp, "hoang_bang.png")
    ve_bang(k, png)
    cards = [(0.0, tend, png, "cg", {"x": LEFT, "y": y, "dx": -80, "dy": 0, "fin": 0.12, "main": False})]
    for i, line in enumerate(lines):
        png = os.path.join(tmp, f"hoang_{i}.png")
        ve_thanh(line, k, cfg, png)
        cards.append((0.1 + 0.11 * i, tend, png, "cg",
                      {"x": k.x, "y": y + k.y(i), "dx": -110, "dy": 0, "fin": 0.14, "main": False}))
    cfg["_hoang"] = {"title_end": tend, "title": [0.05, 0.55]}
    log(f"Tiêu đề {tend:.0f} giây (cỡ chữ {size}, y {y}–{y + k.h}): " + " | ".join(x.replace("{T}", " tỷ") for x in lines))
    return cards
