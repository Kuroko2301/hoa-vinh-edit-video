"""Kiểu "Phát Nhà Ngon" (làm theo 7 video mẫu Di gửi 29/12/2026, bám bản mới nhất: xanh dương + trắng).

- Tiêu đề mở đầu: thanh trắng KHU / ĐƯỜNG - P. PHƯỜNG (chữ đen Anton rơi xuống từng chữ) / DT 102M2 to, xanh viền trắng /
  chữ viết tay / 4,3M x 23M - NỞ HẬU; phía dưới ngực: HẺM Ô TÔ 6M.
- Chữ nhấn đi cặp: 1 dòng to xanh nghiêng + 1 dòng viết tay trắng, hiện đúng lúc nói.
- Ghim đỏ + tên chợ, trường, chung cư... khi người nói nhắc tới.
- Bảng trắng mờ tóm tắt ngay trước form.
- Form cuối: khung xanh có ô lục giác giá, chữ gõ ra dần, giữ tới hết video.
Mọi chữ nằm trong vùng TikTok không che (y 240–1436, chừa cột nút bên phải ở nửa dưới).
"""
import os
import re
import unicodedata

BLUE = "#0B8BE3"
F_BAR = ("Anton", "Anton-Regular.ttf")
F_BIG = ("Montserrat PNN Black Italic", "MontserratPNN-BlackItalic.ttf")
F_BOLD = ("Montserrat PNN ExtraBold", "MontserratPNN-ExtraBold.ttf")
F_SCRIPT = ("Allura", "Allura-Regular.ttf")
# libass lấy cỡ chữ theo winAscent + winDescent, PIL theo hhea: hệ số để đo đúng bề rộng thật
W_FIX = {"Anton-Regular.ttf": 0.868, "MontserratPNN-BlackItalic.ttf": 0.78, "MontserratPNN-ExtraBold.ttf": 0.78,
         "Allura-Regular.ttf": 0.727}
MIN_TOP = 250   # mép trên của vùng chữ (TikTok che khoảng 220–240 px đầu)


def _num(v):
    return f"{float(v):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _bare(x):
    y = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", x or "", flags=re.I)
    return x if (re.search(r"\d", y) or len(y) <= 3) else y


def _price(v, form):
    v = float(v)
    whole = int(v + 1e-6)
    frac = f"{v - whole:.2f}"[2:].rstrip("0")
    if not frac:
        return f"{whole} TỶ"
    return f"{whole}T{frac}" if form else f"{whole} Đ {frac}"


def specs(highlights, words):
    """Gom thông số căn nhà thành chữ hiển thị. Không có thì để chuỗi rỗng, không tự bịa."""
    def last(kind, ok=lambda h: True):
        return next((h for h in reversed(highlights) if h["kind"] == kind and ok(h)), None)
    low = unicodedata.normalize("NFC", " ".join(w["w"] for w in words)).lower()
    ward = last("ward") or last("district", lambda h: h["text"].lower().startswith("phường"))
    dis = last("district", lambda h: not h["text"].lower().startswith("phường"))
    st, area, fl, rooms, pr, strong, alley = (last(k) for k in
                                              ("street", "area", "floors", "rooms", "price", "strong", "alley"))
    s = {"street": _bare(st["text"]).upper() if st else "",
         "ward": re.sub(r"^Phường\s+", "", ward["text"], flags=re.I).upper() if ward else "",
         "district": _bare(dis["text"]).upper() if dis else "",
         "area": "", "w": "", "back": "", "l": "", "floors": "", "rooms": "", "price": pr and pr.get("value"),
         "alley": "", "nego": bool(re.search(r"thương lượng|bớt lộc|còn bớt", low))}
    if area:
        m = re.search(r"[\d.,]+", area["text"])
        s["area"] = _num(m.group().replace(",", ".")) if m else ""
    d = last("dims")
    m = d and re.match(r"([\d.]+)(?:/([\d.]+))?x([\d.]+)", d["text"])
    if m:
        s["w"], s["back"], s["l"] = _num(m.group(1)), _num(m.group(2)) if m.group(2) else "", _num(m.group(3))
    s["no_hau"] = bool(s["back"]) or "nở hậu" in low
    if s["back"] and s["w"] and float(s["back"].replace(",", ".")) <= float(s["w"].replace(",", ".")):
        s["back"], s["no_hau"] = "", False
    if fl:
        s["floors"] = (fl.get("structure") or fl["text"]).replace(" • ", " ").upper()
        s["floors_short"] = fl["text"].upper()
    if rooms:
        s["rooms"] = rooms["text"]
    kind = ((strong or {}).get("loai") or (strong or {}).get("text") or "").upper()
    if alley and (alley.get("car") or "HẺM" in kind):
        car = f" {alley['car'].upper()}" if alley.get("car") else kind.replace("HẺM", "", 1).rstrip()
        s["alley"] = f"HẺM{car} {_num(alley['value'])}M"
    else:
        s["alley"] = kind
    s["dims"] = f"{s['w']}M x {s['l']}M" if s["w"] and s["l"] else ""
    return s


# ------------------------------------------------------------- ghim địa điểm ----
PLACES = ["trung tâm thương mại", "trường đại học", "đại học", "bệnh viện", "công viên", "siêu thị", "chung cư",
          "cư xá", "nhà ga", "sân bay", "vòng xoay", "trường học", "trường", "nhà thờ", "chợ", "metro", "aeon", "coopmart", "lotte"]


def _cap(tok):
    t = tok.strip(".,!?…:;")
    return bool(t) and (t[0].isupper() or t[0].isdigit())


def pins(words, lo, hi):
    """[(giây, [dòng chữ])]: tên địa điểm người nói nhắc tới; các chỗ nhắc sát nhau gom chung 1 ghim (tối đa 3 dòng)."""
    toks = [unicodedata.normalize("NFC", w["w"].strip()) for w in words]
    low = [t.strip(".,!?…:;").lower() for t in toks]
    hits, i = [], 0
    while i < len(toks):
        n = next((len(p.split()) for p in PLACES if low[i:i + len(p.split())] == p.split()), 0)
        if not n:
            i += 1
            continue
        j = i + n
        while j < len(toks) and j - i - n < 4 and _cap(toks[j]) and not re.search(r"[.,!?…]$", toks[j - 1]) \
                and words[j]["s"] - words[j - 1]["e"] < 0.4:
            j += 1
        named = j > i + n or low[i] in ("aeon", "coopmart", "lotte")
        near = i > 0 and low[i - 1] in ("gần", "sát", "cạnh")   # "gần chợ, gần trường học" không nói tên riêng
        if (named or near) and lo <= words[i]["s"] <= hi:
            name = " ".join(t.strip(".,!?…:;") for t in toks[i if named else i - 1:j])
            hits.append((words[i]["s"], name[0].upper() + name[1:]))
        i = max(j, i + 1)
    text = " ".join(low)
    m = re.search(r"(?:đầy đủ|đủ các|đủ)\s+tiện ích", text)
    if m:
        t = words[len(text[:m.start()].split())]["s"]
        if lo <= t <= hi and not any(abs(t - h[0]) < 3 for h in hits):
            hits.append((t, "ĐẦY ĐỦ TIỆN ÍCH"))
    hits.sort()
    out = []
    for t, name in hits:
        if out and t - out[-1][2] < 2.6 and len(out[-1][1]) < 3:
            if name not in out[-1][1]:
                out[-1][1].append(name)
            out[-1][2] = t
        elif not any(name in o[1] for o in out):
            out.append([t, [name], t])
    return [(t, names, t_last) for t, names, t_last in out]


# ------------------------------------------------------------------- chữ ----
class _Ve:
    def __init__(self, ev, cfg, W, tm, col, esc, text_w):
        self.ev, self.cfg, self.W, self.tm, self.col, self.esc = ev, cfg, W, tm, col, esc
        self._tw = text_w

    def text_w(self, cfg, files, size, text):
        return self._tw(cfg, files, size, text) * W_FIX.get(files[0], 1.0)

    def fit(self, cfg, files, size, text, max_w):
        w = self.text_w(cfg, files, size, text)
        return int(size * min(1.0, max_w / w)) if w > 0 else size

    def line(self, t0, t1, x, y, text, font, size, look, layer=5, max_w=880, an=5, type_ms=0, pop=False, tail=None):
        """1 dòng chữ. type_ms > 0: gõ ra từng chữ cái. tail: thẻ ASS riêng cho phần in to (chuỗi con)."""
        size = self.fit(self.cfg, (font[1],), int(size), text, max_w)
        anim = "\\fscx70\\fscy70\\t(0,150,\\fscx106\\fscy106)\\t(150,240,\\fscx100\\fscy100)" if pop else ""
        body, k, big = "", 0, False
        for ch in text:
            if tail and k == tail[0]:
                body, big = body + f"{{\\fs{int(size * tail[2])}}}", True
            if big and k == tail[1]:
                body, big = body + f"{{\\fs{size}}}", False
            if type_ms:
                a = k * type_ms
                body += f"{{\\alpha&HFF&\\t({a},{a + 60},\\alpha&H00&)}}"
            body += self.esc(ch)
            k += 1
        for i, lk in enumerate(look):
            b = body
            self.ev(f"Dialogue: {layer + i},{self.tm(t0)},{self.tm(t1)},Title,,0,0,0,,"
                    f"{{\\an{an}\\pos({x},{y})\\fn{font[0]}\\fs{size}\\fad(80,180){lk}{anim}}}{b}")
        return size

    def big(self, t0, t1, y, text, size=192, tail=None, max_w=860, layer=5):
        blue, wh = self.col(BLUE), self.col("#FFFFFF")
        look = [f"\\c{wh}\\3c{wh}\\4c&H000000&\\4a&H90&\\bord9\\shad3", f"\\c{blue}\\bord0\\shad0"]
        return self.line(t0, t1, self.W // 2, y, text, F_BIG, size, look, layer, max_w, type_ms=28, tail=tail)

    def script(self, t0, t1, y, text, size=168, layer=5):
        wh = self.col("#FFFFFF")
        look = ["\\c&H202020&\\3c&H202020&\\bord7\\blur10\\shad0\\1a&H60&\\3a&H60&",
                f"\\c{wh}\\3c{wh}\\4c&H000000&\\4a&H00&\\bord1.2\\shad3"]
        return self.line(t0, t1, self.W // 2, y, text, F_SCRIPT, size, look, layer, 800)

    def white(self, t0, t1, x, y, text, size, layer=5, max_w=860, an=5, type_ms=0):
        wh = self.col("#FFFFFF")
        look = ["\\c&H202020&\\3c&H202020&\\bord8\\blur10\\shad0\\3a&H50&",
                f"\\c{wh}\\4c&H101010&\\4a&H00&\\bord0\\shad4"]
        return self.line(t0, t1, x, y, text, F_BOLD, size, look, layer, max_w, an, type_ms)

    def rect(self, t0, t1, x, y, w, h, color, alpha=0, layer=3, extra=""):
        self.ev(f"Dialogue: {layer},{self.tm(t0)},{self.tm(t1)},Title,,0,0,0,,{{\\an7\\pos({x},{y})"
                f"\\c{self.col(color)}\\1a&H{alpha:02X}&\\bord0\\shad0{extra}\\p1}}m 0 0 l {w} 0 {w} {h} 0 {h}{{\\p0}}")


def _bar(v, t0, t1, y, text):
    """Thanh trắng chạy ra từ trái rồi chữ đen rơi xuống từng chữ (giống mẫu)."""
    size = v.fit(v.cfg, (F_BAR[1],), 138, text, 770)
    tw = v.text_w(v.cfg, (F_BAR[1],), size, text)
    bw, bh = int(tw + 90), int(size * 0.56)
    x0 = (v.W - bw) // 2
    v.rect(t0, t1, x0, y - bh // 2, bw, bh, "#FFFFFF", 0, 3,
           f"\\clip({x0},0,{x0 + 1},1920)\\t(0,260,\\clip({x0},0,{x0 + bw + 2},1920))\\fad(0,180)")
    n = len(text)
    step = min(0.035, 0.7 / max(1, n))
    x = v.W / 2 - tw / 2
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        # đo cả đoạn đầu để giữ đúng khoảng cách giữa các chữ
        cx = x + v.text_w(v.cfg, (F_BAR[1],), size, text[:i + 1]) - v.text_w(v.cfg, (F_BAR[1],), size, ch) / 2
        a = t0 + 0.22 + i * step
        v.ev(f"Dialogue: 4,{v.tm(a)},{v.tm(t1)},Title,,0,0,0,,{{\\an5\\move({cx:.1f},{y - 46},{cx:.1f},{y - 4},0,150)"
             f"\\fn{F_BAR[0]}\\fs{size}\\c&H000000&\\bord0\\shad0\\fad(60,180)}}{v.esc(ch)}")
    return x0, bw


def _pin(v, t0, t1, y, names):
    x = 190
    drop = f"\\move({x},{y - 60},{x},{y},0,180)\\fad(80,180)"
    pin = "m 0 -62 b 34 -62 52 -38 52 -14 b 52 18 18 44 0 74 b -18 44 -52 18 -52 -14 b -52 -38 -34 -62 0 -62"
    ring = "m -58 0 b -58 -26 58 -26 58 0 b 58 26 -58 26 -58 0 m -46 0 b -46 16 46 16 46 0 b 46 -16 -46 -16 -46 0"
    dot = "m -22 0 b -22 -29 22 -29 22 0 b 22 29 -22 29 -22 0"
    st, en = v.tm(t0), v.tm(t1)
    v.ev(f"Dialogue: 4,{st},{en},Title,,0,0,0,,{{\\an7\\pos({x},{y + 74})\\c{v.col('#F2B21B')}\\bord0\\shad0"
         f"\\fad(180,180)\\p1}}{ring}{{\\p0}}")
    v.ev(f"Dialogue: 5,{st},{en},Title,,0,0,0,,{{\\an7{drop}\\c{v.col('#E8192C')}\\bord0\\shad2\\4a&H90&\\p1}}{pin}{{\\p0}}")
    drop2 = drop.replace(f"{y - 60}", f"{y - 76}").replace(f",{y},0", f",{y - 16},0")
    v.ev(f"Dialogue: 6,{st},{en},Title,,0,0,0,,{{\\an7{drop2}\\c&HFFFFFF&\\bord0\\shad0\\p1}}{dot}{{\\p0}}")
    n = len(names)
    for i, name in enumerate(names):
        v.white(t0 + 0.12 + 0.12 * i, t1, x + 88, int(y + (i - (n - 1) / 2) * 80), name, 100, max_w=640, an=4, type_ms=14)


# Điểm mạnh người nói nhắc tới: (mẫu câu, dòng to, dòng viết tay). Không có trong lời nói thì không hiện.
POINTS = [
    (r"(\d) (?:chiếc )?(?:ô tô|xe hơi|chiếc) (?:tránh|chánh)", r"\1 Ô TÔ TRÁNH", "Thoải mái"),
    (r"(?:ô tô|xe hơi) (?:ngủ|đậu|đỗ|vào)(?: \w+){0,2} nhà", "Ô TÔ NGỦ NHÀ", ""),
    (r"hẻm thông", "HẺM THÔNG", ""),
    (r"(?:2|hai) mặt tiền", "2 MẶT TIỀN", ""),
    (r"dân trí|an ninh", "KHU DÂN TRÍ", "An ninh"),
    (r"bê tông cốt thép|btct", "BÊ TÔNG CỐT THÉP", "Nhà cứng"),
    (r"sổ vuông", "SỔ VUÔNG", "Pháp lý"),
    (r"thang máy", "THANG MÁY", "Có sẵn"),
    (r"giếng trời", "GIẾNG TRỜI", "Thông thoáng"),
    (r"căn hộ dịch vụ|chdv", "XÂY CHDV", "Phù hợp"),
    (r"(?:cho thuê|thuê)[^.]{0,20}(?:dòng tiền|có dòng|giữ sổ)", "CHO THUÊ", "Có dòng tiền"),
    (r"(?:full|tặng)[^.]{0,12}nội thất", "TẶNG NỘI THẤT", ""),
    (r"xây (?:được )?cao tầng", "XÂY CAO TẦNG", "Khu vực"),
]


def points(words, bang=None):
    low, starts = "", []
    for w in words:
        starts.append(len(low))
        low += unicodedata.normalize("NFC", w["w"].strip()).lower() + " "
    out = []
    for pat, big, small in bang or POINTS:
        for m in re.finditer(pat, low):
            if re.search(r"(?:không|chưa|chẳng)(?: \w+){0,2} $", low[max(0, m.start() - 22):m.start()]):
                continue
            i = max(k for k, st in enumerate(starts) if st <= m.start())
            out.append((words[i]["s"], m.expand(big), small))
    return sorted(out)


def schedule(highlights, s, words, title_end, form_t, duration, block):
    """Chữ nhấn đi cặp [(t0, t1, dòng to, dòng viết tay, viết tay nằm trên?, loại)], đúng lúc nói, không chồng nhau."""
    end = (form_t if form_t is not None else duration) - 0.3
    items, used = [], set()
    rm = s["rooms"][:1].upper() + s["rooms"][1:].lower() if s["rooms"] else ""
    # giá: lấy lần nói cuối trước form (lúc chốt giá), không lấy câu mồi đầu video
    import pipeline
    said = [h["t"] for h in pipeline.find_highlights(words) if h["kind"] == "price" and title_end < h["t"] < end - 1.2]
    hs = [dict(h, t=said[-1]) if h["kind"] == "price" and said else h for h in highlights]
    for h in sorted(hs, key=lambda h: h["t"] or 0):
        t, k = float(h["t"] or 0), h["kind"]
        if t <= 0:
            continue
        if k == "dims" and s["dims"]:
            it = (s["dims"], f"Nở hậu {s['back']}m" if s["back"] else ("Nở hậu đẹp" if s["no_hau"] else
                                                                        (f"Diện tích {s['area']}m²" if s["area"] else "")), False)
        elif k == "area" and s["area"]:
            it = (f"{s['area']}M2", "Diện tích", True)
        elif k == "floors" and s["floors"]:
            it = (s["floors"], rm or "Kết cấu", not rm)
        elif k == "rooms" and rm:
            it = (rm.upper(), "", False)
        elif k == "price" and s["price"]:
            it = (_price(s["price"], False), "Còn thương lượng" if s["nego"] else "Giá chủ gửi", True)
        else:
            continue
        if k in used or (k == "rooms" and "floors" in used):
            continue
        items.append([t, k] + list(it))
        used.add(k)
    out, last = [], title_end
    for t, k, big, small, above in items:
        t0 = max(t - 0.05, last + 0.15)
        if t0 - t > {"price": 6.0, "dims": 4.0}.get(k, 2.5) or t0 > end - 1.2:
            continue
        t1 = min(end, t0 + (3.4 if k == "price" else 2.8))
        out.append((t0, t1, big, small, above, k))
        last = t1
    for t, big, small in points(words):   # điểm mạnh: chỉ chen vào chỗ trống
        t1 = min(end, t + 2.4)
        if t > title_end + 0.1 and t1 - t >= 1.5 and big not in [o[2] for o in out] and all(t > o[1] + 0.2 or t1 < o[0] - 0.2 for o in out):
            out.append((t, t1, big, small, False, "point"))
    return sorted(out)


def events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time, ass_escape, text_w):
    """Vẽ tiêu đề, chữ nhấn, ghim, bảng tóm tắt, chữ trong form. Trả về giờ kết thúc tiêu đề."""
    v = _Ve(ev, cfg, W, ass_time, ass_color, ass_escape, text_w)
    s = specs(highlights, words)
    st = cfg.get("_pnn") or {}
    tit, emp = cfg["title"], cfg["emphasis"]
    sfx = info.setdefault("sfx", {})
    stop = form_t if form_t is not None else duration
    # ---- tiêu đề
    end = min(float(tit.get("duration", 8.0)), stop - 0.4)
    dy = int(st.get("title_dy", 0))
    y = [n + dy for n in (tit.get("y") or [458, 592, 716, 812])]
    top = " - ".join(x for x in (s["street"], f"P. {s['ward']}" if s["ward"] else s["district"]) if x)
    big = f"DT {s['area']}M2" if s["area"] else (s["dims"] or s.get("floors_short", ""))
    low = " - ".join(x for x in (s["dims"] if s["area"] else "", "NỞ HẬU" if s["no_hau"] else s.get("floors_short", "")) if x)
    if low == big:
        low = ""
    mid = tit.get("script") or ("Diện tích khủng" if s["area"] and float(s["area"].replace(",", ".")) >= 100 else
                                (s["rooms"][:1].upper() + s["rooms"][1:].lower() if s["rooms"] else ""))
    if top:
        _bar(v, 0.2, end, y[0], top)
        info["title"].append(0.25)
    if big:
        m = re.match(r"DT (\S+)M2$", big)
        v.big(0.75, end, y[1], big, 192, (3, 3 + len(m.group(1)), 1.28) if m else None, 640 if m else 860)
        sfx.setdefault("ding", []).append(0.8)
    if mid:
        v.script(1.0, end, y[2], mid, 158)
    if low:
        v.white(1.1, end, W // 2, y[3], low, 111, max_w=850)
    if s["alley"]:
        v.white(0.45, end, W // 2, int(tit.get("y_alley", 1190)), s["alley"], 142, max_w=740)
    # ---- chữ nhấn theo cặp
    edy = int(st.get("emp_dy", 0))
    ey = int(emp.get("y", 592)) + edy
    pairs = schedule(highlights, s, words, end, form_t, duration, []) if emp.get("enabled") else []
    for t0, t1, b, small, above, kind in pairs:
        v.big(t0, t1, ey, b, int(emp.get("size", 192)))
        if small:
            v.script(t0 + 0.25, t1, ey - 122 if above else ey + 124, small, 168)
        info["emphasis"].append(t0)
        if kind == "price":
            sfx.setdefault("ding", []).append(t0)
    # ---- ghim địa điểm: chỗ trống giữa các chữ nhấn
    busy = [(a, b) for a, b, *_ in pairs]
    if (cfg.get("pins") or {}).get("enabled", True):
        for t, names, t_last in pins(words, end + 0.2, stop - 1.6):
            t0, t1 = t, min(stop - 0.3, max(t + 2.4, t_last + 1.6))
            for a, b in busy:
                if t0 < b + 0.15 and t1 > a - 0.15:
                    if a > t0 + 1.3:
                        t1 = a - 0.15
                    else:
                        t0 = b + 0.15
            if t0 - t > 1.5 or t1 - t0 < 1.2 or any(t0 < b and t1 > a for a, b in busy):
                continue
            _pin(v, t0, t1, ey - 30, names)
            busy.append((t0, t1))
            sfx.setdefault("pin", []).append(t0)
    # ---- bảng tóm tắt trước form
    rc = cfg.get("recap") or {}
    if rc.get("enabled", True) and form_t is not None:
        # ngay trước form; nếu lúc đó đang chốt giá thì đặt ngay trước chữ giá
        a, t1 = 0.0, 0.0
        for stop_ in [form_t - 0.05] + [p[0] - 0.15 for p in pairs if p[5] == "price"]:
            a = max([b for _, b in busy if b <= stop_ + 0.3] + [end]) + 0.15
            a, t1 = max(a, stop_ - float(rc.get("duration", 4.5))), stop_
            if t1 - a >= 2.0:
                break
        rows = [" - ".join(x for x in (f"{s['area']} M2" if s["area"] else "",
                                        s["dims"].replace("M x ", "Mx") + (" NỞ HẬU" if s["no_hau"] else "")) if x),
                " - ".join(x for x in (s["street"], s["alley"]) if x),
                " - ".join(x for x in (s["floors"], s["rooms"].upper()) if x)]
        rows = [r for r in rows if r.strip()]
        if len(rows) >= 2 and t1 - a >= 2.0:
            gap = 104
            size = min(v.fit(cfg, (F_BAR[1],), 108, r, 760) for r in rows)
            h = gap * len(rows) + 44
            y0 = int(st.get("form_y", 303)) + 30
            v.rect(a, t1, 110, y0, 860, h, "#F1F1F3", 0x38, 3, "\\fad(150,120)")
            for i, r in enumerate(rows):
                v.line(a + 0.15 + 0.45 * i, t1, 160, y0 + 22 + gap // 2 + i * gap - 4, r, F_BAR, size,
                       ["\\c&H000000&\\bord0\\shad0"], 4, 770, 4, 16)
            sfx.setdefault("recap", []).append(a)
    # ---- chữ trong form
    if form_t is not None and st.get("form"):
        _form_text(v, s, st["form"], form_t + 0.2, duration)
    return max(0.0, end)


# ------------------------------------------------------------------ form ----
def make_form(cfg, path, frame_path, face_y=None, log=print):
    """Khung form (chưa có chữ). Mặt người ở cao thì dời khung lên, không quá mép trên vùng an toàn."""
    from PIL import Image
    f = cfg.get("form") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    fr = Image.open(frame_path).convert("RGBA")
    fr = fr.crop(fr.getchannel("A").getbbox())
    fw = int(f.get("width", 880))
    fr = fr.resize((fw, round(fr.height * fw / fr.width)), Image.LANCZOS)
    x, y = (W - fw) // 2, int(f.get("y", 303))
    if face_y is not None and y + fr.height > face_y - 15:
        y = max(MIN_TOP, int(face_y - 15 - fr.height))
        log(f"Form cuối: dời lên y={y} để không đè mặt")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.alpha_composite(fr, (x, y))
    img.save(path)
    st = cfg.setdefault("_pnn", {})
    st["form"], st["form_y"] = [x, y, fw, fr.height], y
    return True


def _form_text(v, s, box, t0, t1):
    x, y, w, h = box
    k = w / 915
    wh = v.col("#FFFFFF")
    look = [f"\\c{wh}\\4c&H101010&\\4a&H00&\\bord0\\shad4"]
    dims = f"{s['w']}x{s['l']}" if s["w"] and s["l"] else ""
    rows = [s["street"] or s["district"],
            " - ".join(z for z in (f"{s['area']} M2" if s["area"] else "", dims) if z),
            s.get("floors_short", "") or s["rooms"].upper()]
    rows = [r for r in rows if r]
    t = t0
    for i, r in enumerate(rows[:3]):
        # dòng cuối phải né ô lục giác giá
        mw = w * (0.46 if i == 2 else 0.575)
        v.line(t, t1, int(x + w * .063), int(y + h * (.19 + .195 * i)), r, F_BOLD, 94 * k, look, 5, mw, 4, 22)
        t += 0.022 * len(r) + 0.08
    dis = s["district"].split() if s["street"] else []
    if len(dis) == 1 and dis[0].isdigit():
        dis = ["QUẬN", dis[0]]
    if len(dis) > 2:
        dis = [" ".join(dis[:-1]), dis[-1]]
    if dis:
        size = min(v.fit(v.cfg, (F_BOLD[1],), int(94 * k), d, w * .215) for d in dis)
        for i, d in enumerate(dis):
            v.line(t0 + 0.3, t1, int(x + w * .84), int(y + h * (.19 + .195 * i)), d, F_BOLD, size, look, 5, w * .23, 5, 22)
    if s["price"]:
        v.line(t0 + 0.15, t1, int(x + w * .6945), int(y + h * .675), _price(s["price"], True), F_BOLD, 140 * k,
               [f"\\c{v.col('#0B1A33')}\\3c{v.col('#0B1A33')}\\bord2\\shad4\\4c&H101010&\\4a&H00&",
                f"\\c{v.col('#4DB4F5')}\\3c{v.col('#0B1A33')}\\bord1.5\\shad0"], 6, w * .235, 5, 0, True)


# -------------------------------------------------- B-roll nửa trên khung ----
def split_top(overlays, words, base, cfg, nguon, tmp, log):
    """Cảnh trám lúc nhắc tới địa điểm: chỉ nằm nửa trên, mép dưới mờ dần vào người đang nói (giống mẫu)."""
    import pipeline
    import extras
    sp = cfg["broll"].get("split") or {}
    if not overlays or not sp.get("enabled"):
        return overlays
    W, H, FPS = (int(cfg["output"][k]) for k in ("width", "height", "fps"))
    h0, n, out = int(sp.get("height", 800)), 0, []
    feather = max(1, int(sp.get("feather", 70)))   # bề dày mép dưới mờ dần
    marks = [t for t, _, _ in pins(words, 0, 1e9)]
    for j, o in enumerate(overlays):
        t0, L = o[2], o[3]
        near = sp.get("all") or any(t0 - 1.2 <= t <= t0 + L for t in marks)
        if not near or n >= int(sp.get("max", 2)):
            out.append(o)
            continue
        ft = extras.face_top(base, [t0 + 0.2, t0 + L / 2, t0 + L - 0.2], W, H)
        h = h0
        if sp.get("fit_face") and ft is not None:   # thu thấp lại cho phần đậm dừng ngay trên đầu người nói
            h = max(int(sp.get("min_height", 560)), min(h0, ft + feather // 2))
        if ft is None or ft < h - max(60, feather * 0.6):   # không thấy mặt hoặc mặt ở cao: để toàn khung như thường
            out.append(o)
            continue
        try:
            ins, flt = nguon(j, "0:v", "s")
            dst = os.path.join(tmp, f"nua_tren{j}.mp4")
            fc = (f"{flt};[s]scale={W}:{H},crop={W}:{h}:0:{(H - h) // 3},format=yuva420p,"
                  f"geq=lum='p(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='255*min(1,(H-Y)/{feather})'[t];"
                  f"[1:v]setpts=PTS-STARTPTS[b];[b][t]overlay=0:0:shortest=1,format=yuv420p[v]")
            pipeline.run(["ffmpeg", "-y", "-v", "error"] + ins + ["-ss", f"{t0:.3f}", "-t", f"{L:.3f}", "-i", base,
                         "-filter_complex", fc, "-map", "[v]", "-an", "-r", str(FPS), "-c:v", "libx264",
                         "-preset", "ultrafast", "-crf", "14", dst])
            out.append((dst, dict(pipeline.probe(dst), kind="video"), t0, L, 0.0))
            n += 1
            log(f"Cảnh trám nửa trên lúc {t0:.1f}s")
        except Exception as e:  # noqa: BLE001
            log(f"Cảnh trám nửa trên bị lỗi, để toàn khung ({e})")
            out.append(o)
    return out


def face_shift(base, new_dur, title_dur, cfg, highlights, log):
    """Người nói đứng gần máy: dời khối chữ lên để không đè mặt."""
    import extras
    st = cfg.setdefault("_pnn", {})
    f1 = extras.face_top(base, [0.8, title_dur * 0.35, title_dur * 0.6, title_dur * 0.85])
    if f1 is not None:
        st["title_dy"] = max(-150, min(0, f1 - 15 - 865))
    ts = [h["t"] for h in highlights if h["kind"] in ("dims", "area", "floors", "price") and (h["t"] or 0) > title_dur]
    f2 = extras.face_top(base, [t + 0.8 for t in ts[:6] if t + 0.8 < new_dur]) if ts else None
    if f2 is not None:
        st["emp_dy"] = max(-150, min(0, f2 - 15 - 780))
    if st.get("title_dy") or st.get("emp_dy"):
        log(f"Dời chữ lên để không đè mặt: tiêu đề {st.get('title_dy', 0)}px, chữ nhấn {st.get('emp_dy', 0)}px")
