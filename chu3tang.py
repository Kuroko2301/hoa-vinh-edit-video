"""Chữ 3 tầng cho skill Selfie (title.look "3_tang"), làm theo 6 video mẫu Di gửi 31/12/2026.

Mỗi cụm chữ có 3 tầng, hiện lần lượt rồi tan cùng lúc:
  1. dòng dẫn nhỏ màu trắng   2. TỪ KHOÁ rất to, tô chuyển sắc, từ mờ nhoè rõ dần   3. dòng viết tay trắng, hơi nghiêng.
Tiêu đề màu cam; chữ nhấn xoay vòng tím viền trắng / đồng / cam; giá luôn màu vàng và nằm sau lưng người nói nếu tách được.
Phụ đề nhỏ màu trắng, tên thương hiệu trong viên thuốc tối, nút đỏ "Nhắn tin..." lúc mời liên hệ.
Chỉ dùng thông tin có trong tin đăng hoặc lời nói, thiếu thì bỏ dòng đó.
"""
import re

import phatnhangon as pnn

F_COND = ("Anton", "Anton-Regular.ttf")
F_WIDE = ("Montserrat Black", "Montserrat-Black.ttf")
F_LEAD = ("Be Vietnam Pro Bold", "BeVietnamPro-Bold.ttf")
F_HAND = ("Dancing Script Bold", "DancingScript-Bold.ttf")
pnn.W_FIX.update({"Montserrat-Black.ttf": 0.78, "BeVietnamPro-Bold.ttf": 0.829, "DancingScript-Bold.ttf": 0.856})
# (cỡ em, đỉnh chữ, chiều cao chữ hoa) theo cỡ chữ của libass
MET = {"Anton-Regular.ttf": (0.5769, 0.8101, 0.4958), "Montserrat-Black.ttf": (0.6402, 0.71, 0.4481)}
LOOK = {  # font, cỡ, màu trên, màu dưới, viền, độ dày viền
    "cam": (F_COND, 330, "#FFD2A8", "#FF8A1E", "#4A1C02", 3),
    "vang": (F_COND, 330, "#FFF0A0", "#E9A400", "#4A2C00", 3),
    "tim": (F_WIDE, 210, "#B98BFF", "#7A35F2", "#FFFFFF", 5),
    "dong": (F_WIDE, 210, "#F7B26E", "#B9621F", "#3A1804", 3),
}
VONG = ("tim", "dong", "cam")


def bat(cfg):
    t = cfg.get("title") or {}
    if t.get("look") != "3_tang":
        return False
    _phong(t.get("fonts") or {}, cfg.get("_fonts_dirs") or [])
    return True


def _so_do(path):
    """(cỡ em, đỉnh chữ, chiều cao chữ hoa, hệ số bề rộng) theo cỡ chữ của libass, đo từ tệp font."""
    from fontTools.ttLib import TTFont
    f = TTFont(path)
    o, h, u = f["OS/2"], f["hhea"], f["head"].unitsPerEm
    w = o.usWinAscent + o.usWinDescent
    return u / w, o.usWinAscent / w, (getattr(o, "sCapHeight", 0) or 0.7 * u) / w, (h.ascent - h.descent) / w


def _phong(fonts, dirs):
    """Đổi phông bằng skill.json: "title": {"fonts": {"key": [tên, tệp, cỡ], "lead": [tên, tệp], "hand": [tên, tệp]}}.
    "key" dùng chung cho mọi từ khoá để cả video cùng một kiểu chữ."""
    global F_COND, F_LEAD, F_HAND, LOOK
    import extras
    for k in ("key", "lead", "hand"):
        v = fonts.get(k)
        p = extras.find_font(dirs, (v[1],)) if v else None
        if not p:
            continue
        try:
            em, asc, cap, rong = _so_do(p)
        except Exception:  # noqa: BLE001  tệp font lạ: giữ phông mặc định
            continue
        MET[v[1]] = (em, asc, cap)
        pnn.W_FIX[v[1]] = rong
        f = (v[0], v[1])
        if k == "lead":
            F_LEAD = f
        elif k == "hand":
            F_HAND = f
        else:
            F_COND = f
            co = int(v[2]) if len(v) > 2 else 230
            LOOK = {m: (f, co) + x[2:] for m, x in LOOK.items()}


def _d(x):
    return (x or "").replace(",", ".")


def _hoa(x):
    return (x or "").title()


def gia(v):
    """7.5 -> 7 ĐỒNG 5, 9.48 -> 9 ĐỒNG 48, 8 -> 8 ĐỒNG."""
    v = float(v)
    whole = int(v + 1e-6)
    frac = f"{v - whole:.3f}"[2:].rstrip("0")
    return f"{whole} ĐỒNG" + (f" {frac}" if frac else "")


def tieu_de(s, hook=""):
    """(dòng dẫn, từ khoá, dòng viết tay) của tiêu đề mở đầu."""
    noi = ", ".join(_hoa(x) for x in ((s["ward"], s["district"]) if s["street"] else (s["ward"],)) if x)
    big = s["street"] or s["district"] or s["ward"] or (f"{_d(s['area'])}M²" if s["area"] else "")
    hand = hook or s["alley"].lower() or (f"ngang {_d(s['w'])}m, dài {_d(s['l'])}m" if s["dims"] else "")
    hand = re.sub(r"(\d)M\b", r"\1m", hand)
    return (f"Nhà bán {noi}" if noi and noi.upper() != big else "Nhà bán"), big, hand


def khoi(kind, s, **kw):
    """Chữ 3 tầng cho từng loại thông số."""
    dt = f"Diện tích {_d(s['area'])}m²" if s["area"] else ""
    if kind == "gia":
        return "Giá chủ chào", gia(s["price"]), "còn thương lượng" if s["nego"] else ""
    if kind == "dims":
        return dt or "Kích thước", f"NGANG {_d(s['w'])}M", f"dài {_d(s['l'])}m" + (f", nở hậu {_d(s['back'])}m" if s["back"] else "")
    if kind == "area":
        return (f"Ngang {_d(s['w'])}m, dài {_d(s['l'])}m" if s["dims"] else "Diện tích"), f"{_d(s['area'])}M²", \
            ("nở hậu" if s["no_hau"] else "diện tích" if s["dims"] else "")
    if kind == "alley":
        return ("Đường vào nhà" if s["alley"].startswith("HẺM") else "Vị trí"), s["alley"], \
            f"đường {_hoa(s['street'])}" if s["street"] else ""
    if kind == "ketcau":
        fl, rooms = s.get("floors_short", ""), s["rooms"]
        cau = s["floors"].lower() if s["floors"] and s["floors"] != fl else ""
        if fl:
            return (cau[:1].upper() + cau[1:] if cau else "Kết cấu"), fl, rooms.lower()
        return "Kết cấu", rooms.upper(), ""
    return kw.get("lead", ""), kw.get("big", ""), kw.get("hand", "")


def xep(words, s, first, pins, points, low, tend, lim, items, num, dur, place):
    """Xếp lịch các cụm chữ 3 tầng theo lời nói."""
    def them(t, L, late, kind, txt):
        if txt[1] and not any(i.get("txt", ("", ""))[1] == txt[1] for i in items):
            place(items, t, L, lim, late, "lop", txt=txt, gia=kind == "gia")
    if s["price"] and s["price_said"] and s["price_said"][-1] > tend and (not num or s["price_said"][-1] - num["t1"] > 8):
        them(s["price_said"][-1], 3.4, 4.0, "gia", khoi("gia", s))
    if "dims" in first and s["dims"]:
        them(first["dims"], 3.2, 3.5, "dims", khoi("dims", s))
    if "alley" in first and s["alley"]:
        them(first["alley"], 3.0, 2.5, "alley", khoi("alley", s))
    t = min([first[k] for k in ("floors", "rooms") if k in first] or [-1])
    if t > 0:
        them(t, 3.0, 2.5, "ketcau", khoi("ketcau", s))
    if "area" in first and s["area"]:
        them(first["area"], 2.8, 2.5, "area", khoi("area", s))
    for t, names, _ in pins:
        b = re.sub(r"^gần ", "", names[0], flags=re.I)
        more = [re.sub(r"^gần ", "", n, flags=re.I) for n in names[1:]]
        them(t, 2.8, 1.0, "pin", ("Vị trí" if b.isupper() else "Gần", b.upper(), ", ".join(more)))
    for t, big, small in points:
        if t > tend:
            them(t, 2.6, 0.8, "diem", ("Điểm cộng", big, (small or "").lower()))
    for i in range(len(low) - 1):
        if (low[i], low[i + 1]) in (("theo", "dõi"), ("theo", "dỗi")) or low[i] == "follow":
            t = words[i]["s"]
            L = min(3.0, dur - t - 0.2)
            if L >= 1.5:
                items.append({"kind": "follow", "t0": t, "t1": t + L})
            break
    k = 0
    for it in sorted(items, key=lambda i: i["t0"]):
        if it["kind"] == "lop":
            it["mau"] = "vang" if it["gia"] else VONG[k % 3]
            k += 0 if it["gia"] else 1


# ------------------------------------------------------------------ vẽ ----
def _mix(a, b, k):
    p = [int(a[i:i + 2], 16) * (1 - k) + int(b[i:i + 2], 16) * k for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(round(x)) for x in p)


def co_chu(v, text, mau, max_w=930):
    f, size = LOOK[mau][:2]
    return v.fit(v.cfg, (f[1],), size, text, max_w)


def tu_khoa(v, t0, t1, cx, y, text, mau, size=None):
    """TỪ KHOÁ tô chuyển sắc: xếp nhiều dải màu ngang; vào thì mờ nhoè, trôi nhẹ xuống rồi rõ nét."""
    f, _, c0, c1, vien, bo = LOOK[mau]
    size = size or co_chu(v, text, mau)
    _, asc, cap = MET[f[1]]
    day = y - size / 2 + size * asc          # chân chữ
    dinh = day - size * cap
    mv = f"\\an5\\move({cx},{y - 16:.0f},{cx},{y:.0f},0,300)\\fn{f[0]}\\fs{size}\\fad(260,220)"
    txt = v.esc(text)

    def ev(layer, tags):
        v.ev(f"Dialogue: {layer},{v.tm(t0)},{v.tm(t1)},Title,,0,0,0,,{{{mv}{tags}}}{txt}")
    ev(3, "\\c&H000000&\\3c&H000000&\\1a&H70&\\3a&H70&\\bord8\\shad0\\blur16")
    ev(4, f"\\c{v.col(vien)}\\3c{v.col(vien)}\\4c&H000000&\\4a&H60&\\bord{bo}\\shad4\\blur14\\t(0,300,\\blur0.7)")
    n = 16
    for i in range(n):
        a = -400 if i == 0 else dinh + (day - dinh) * i / n
        b = v.cfg["output"]["height"] if i == n - 1 else dinh + (day - dinh) * (i + 1) / n
        ev(5, f"\\c{v.col(_mix(c0, c1, i / (n - 1)))}\\bord0\\shad0\\blur14\\t(0,300,\\blur0.4)"
              f"\\clip(0,{max(0, round(a))},{v.W},{round(b)})")
    return size, dinh, day


def dan(v, t0, t1, cx, y, text, size=62):
    size = v.fit(v.cfg, (F_LEAD[1],), size, text, 820)
    v.ev(f"Dialogue: 6,{v.tm(t0)},{v.tm(t1)},Title,,0,0,0,,{{\\an5\\pos({cx},{y:.0f})\\fn{F_LEAD[0]}\\fs{size}\\fad(200,220)"
         f"\\c&HFFFFFF&\\3c&H101010&\\4c&H000000&\\4a&H50&\\bord3\\shad3}}{v.esc(text)}")


def viet_tay(v, t0, t1, x, y, text, size=142):
    size = v.fit(v.cfg, (F_HAND[1],), size, text, 720)
    x = min(x, v.W - 90 - v.text_w(v.cfg, (F_HAND[1],), size, text) / 2)
    v.ev(f"Dialogue: 7,{v.tm(t0)},{v.tm(t1)},Title,,0,0,0,,{{\\an5\\move({x:.0f},{y - 12:.0f},{x:.0f},{y:.0f},0,300)"
         f"\\fn{F_HAND[0]}\\fs{size}\\frz4\\fad(260,220)\\c&HFFFFFF&\\3c&H1A1008&\\4c&H000000&\\4a&H40&\\bord4\\shad4}}{v.esc(text)}")


def cum(v, t0, t1, y, txt, mau, t_big=None, hand_first=False):
    """Một cụm 3 tầng, y là tâm từ khoá."""
    lead, big, hand = txt
    cx = v.W // 2
    size = co_chu(v, big, mau)
    _, asc, cap = MET[LOOK[mau][0][1]]
    day = y - size / 2 + size * asc
    dinh = day - size * cap
    if lead:
        dan(v, t0, t1, cx, dinh - size * 0.14 - 52, lead)
    tb = t_big if t_big is not None else t0 + (0.22 if lead else 0)
    tu_khoa(v, tb, t1, cx, y, big, mau, size)
    if hand:
        viet_tay(v, t0 if hand_first else tb + 0.3, t1, cx + 130, day + 46, hand)


def cao(v, txt, mau):
    """(phần trên, phần dưới) của cụm tính từ tâm từ khoá."""
    size = co_chu(v, txt[1], mau)
    _, asc, cap = MET[LOOK[mau][0][1]]
    duoi = size * (asc - 0.5)
    return size * cap - duoi + size * 0.14 + 90, duoi + (105 if txt[2] else 10)


def _tron(w, h):
    """Hình viên thuốc (hai đầu tròn đều)."""
    r_, k = h / 2, h / 2 * 0.4477
    return (f"m {r_:.0f} 0 l {w - r_:.0f} 0 b {w - k:.0f} 0 {w} {k:.0f} {w} {r_:.0f} b {w} {h - k:.0f} {w - k:.0f} {h} {w - r_:.0f} {h} "
            f"l {r_:.0f} {h} b {k:.0f} {h} 0 {h - k:.0f} 0 {r_:.0f} b 0 {k:.0f} {k:.0f} 0 {r_:.0f} 0")


def vien_thuoc(v, t0, t1, y, text, size, nen, chu, mo=0, layer=2):
    size = v.fit(v.cfg, (F_LEAD[1],), size, text, 820)
    w, h = int(v.text_w(v.cfg, (F_LEAD[1],), size, text) + size * 0.95), int(size * 1.12)
    v.path(t0, t1, (v.W - w) // 2, y - h // 2, _tron(w, h), nen, mo, layer, "\\fad(200,200)")
    v.ev(f"Dialogue: {layer + 1},{v.tm(t0)},{v.tm(t1)},Title,,0,0,0,,{{\\an5\\pos({v.W // 2},{y})\\fn{F_LEAD[0]}\\fs{size}"
         f"\\fad(200,200)\\c{v.col(chu)}\\bord0\\shad0}}{v.esc(text)}")


def ve(v, cfg, s, items, t0, tend, ft, info, ding, sfx, words, form_t, duration):
    b = cfg.get("brand") or {}
    if b.get("name") and b.get("watermark", True):
        vien_thuoc(v, 0.0, duration, int(b.get("y", 1475)), _hoa(b["name"]), int(b.get("size", 50)), "#101010", "#FFE12B", 0x50)

    def dat(txt, mau, hi):
        tren, duoi = cao(v, txt, mau)
        return int(max(170 + tren, min(500, hi - 24 - duoi)))
    txt = tieu_de(s, (cfg["title"].get("script") or "").strip())
    if txt[1]:
        # từ khoá hiện đúng lúc nói tên đường, trễ nhất 1.2 giây
        k = txt[1].split()[0].lower()
        noi = [w["s"] for w in words if w["w"].strip(" .,").lower() == k and t0 < w["s"] < t0 + 1.2]
        tb = noi[0] if noi else t0 + 0.9
        cum(v, t0, tend, dat(txt, "cam", ft or 1200), txt, "cam", tb, True)
        info["title"].append(tb)
        ding.append(tb)
    follow = None
    for it in items:
        a, e = it["t0"], it["t1"]
        if it["kind"] == "num":
            lead, _, hand = khoi("gia", s)
            # mặt người nằm ngay dưới chữ nên không đặt dòng viết tay ở đó
            dan(v, a, e, v.W // 2, it["top"] - it["cao"] * 0.32 - 40, lead + (", " + hand if hand else ""))
            ding.append(a + 0.22)
        elif it["kind"] == "follow":
            follow = (a, e)
            import moigioiduy
            top_ = (it.get("ft") or 0) - 130
            moigioiduy._follow(v, a, e, int(top_) if top_ >= 700 else 1235)
            continue
        else:
            cum(v, a, e, dat(it["txt"], it["mau"], it.get("ft") or 1200), it["txt"], it["mau"])
            if it["gia"]:
                ding.append(a + 0.22)
        info["emphasis"].append(a)
    if form_t is not None and b.get("cta"):
        y = int(b.get("cta_y", 1265))
        fy = (cfg.get("_mgd") or {}).get("ft_form")
        if fy and y - 330 < fy < y + 60:      # người đứng xa, mặt rơi đúng chỗ nút: đưa nút lên trên đầu
            y = int(fy - 95)
        doan = [(form_t + 0.3, duration)]
        if follow and follow[1] > form_t:
            doan = [(form_t + 0.3, follow[0] - 0.1), (follow[1] + 0.1, duration)]
        for a, e in doan:
            if e - a > 1.2:
                vien_thuoc(v, a, e, y, b["cta"], 62, "#E3202E", "#FFFFFF", 0, 6)


def lop_so(s, fdirs, W, H, ft):
    """Từ khoá giá màu vàng để đặt sau lưng người: (ảnh RGBA, đỉnh chữ, chiều cao)."""
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    import extras
    text = gia(s["price"])
    fp = extras.find_font(fdirs, (F_COND[1],))
    f = extras.pil_font(fp, 400)
    b = f.getbbox(text)
    f = extras.pil_font(fp, int(400 * min(1.0, 960 / (b[2] - b[0]), 330 / (b[3] - b[1]))))
    b = f.getbbox(text)
    cb = f.getbbox("H")
    cao_ = cb[3] - cb[1]
    # đầu người che khoảng 1/4 dưới của chữ, như mẫu "NGỦ NGON"
    top = max(330.0, min(ft - cao_ * 0.72, 900.0))
    x, y = (W - (b[2] - b[0])) // 2 - b[0], int(top) - cb[1]
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).text((x, y), text, font=f, fill=255)
    vien = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vien).text((x, y), text, font=f, fill=255, stroke_width=4, stroke_fill=255)
    bong = vien.filter(ImageFilter.GaussianBlur(16)).point(lambda p: int(p * 0.6))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.putalpha(bong)
    out.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), c) for c in (0x4A, 0x2C, 0)] + [vien]))
    k = np.clip((np.arange(H) - top) / cao_, 0, 1)[:, None, None]
    c0, c1 = np.array([255, 226, 150]), np.array([238, 142, 0])   # bù bước chỉnh màu phía sau
    g = np.repeat(c0 * (1 - k) + c1 * k, W, axis=1).astype(np.uint8)
    out.alpha_composite(Image.merge("RGBA", list(Image.fromarray(g, "RGB").split()) + [m]))
    return out, top, cao_
