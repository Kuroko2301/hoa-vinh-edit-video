"""Thẻ motion + chữ nhấn kiểu bản Claude edit (bộ EVA của Di), bật bằng skill.json:

    "mograph":  {"enabled": true, ...}   bảng tối viền vàng phát sáng ở nửa trên khung:
                route  (cách mặt tiền / hẻm ô tô N mét), floors (nhà 1 trệt 1 lửng, có hình ngôi nhà),
                dims   (lô đất ngang x dài, nở hậu, m²), price (CHỦ CHÀO 5.5 TY)
    "emphasis": {"style": "board"}       chữ nhấn 2 tầng: nhãn nhỏ trắng + ý chính to vàng (Anton)
                "CÁCH HẺM Ô TÔ / CHỈ 30m", "76m² / CÔNG NHẬN ĐỦ", "GIÁP QUẬN 11 / QUẬN 5 • QUẬN 6"...

Mọi con số lấy theo tin đăng (đã gộp vào highlights / facts), lời nói chỉ cho biết LÚC NÀO hiện.
Mỗi ~6 giây có 1 điểm mới, không 2 thứ chồng nhau, không đè tiêu đề và form.
"""
import math
import re

from extras import find_font, hexc, pil_font, last_of

NUM = r"(\d+(?:[.,]\d+)?)"


def _f(x):
    return float(str(x).replace(",", "."))


def _fmt(v):
    return f"{float(v):.2f}".rstrip("0").rstrip(".")


def _text(words):
    text, starts = "", []
    for w in words:
        starts.append(len(text))
        text += w["w"] + " "
    return text, text.lower(), starts


def _time_at(words, starts, pos):
    idx = 0
    for i, st in enumerate(starts):
        if st <= pos:
            idx = i
    return words[idx]["s"] if words else 0.0


def _fact(highlights, kind):
    h = last_of(highlights, kind)
    return h["text"] if h else ""


# ------------------------------------------------------------ tìm ý ----
def find_points(words, highlights, facts=None):
    """Các ý đáng nhấn trong lời nói, có mốc giờ. Trả về [{kind, t, ...}] (chưa xếp lịch)."""
    facts = facts or {}
    text, low, starts = _text(words)
    at = lambda pos: _time_at(words, starts, pos)  # noqa: E731
    pts = []

    def add(kind, pos, **kw):
        pts.append(dict(kind=kind, t=at(pos), **kw))

    area = _fact(highlights, "area").replace(" m²", "m²")
    pr = last_of(highlights, "price")
    price_v = float(pr["value"]) if pr and pr.get("value") else None

    # --- thẻ motion ---
    m = re.search(r"cách (mặt tiền|hẻm ô tô|hẻm xe hơi|đường lớn)[^.?!]{0,40}?" + NUM + r"\s*(?:mét|m)\b", low)
    if m:
        add("mg_route", m.start(), n=_fmt(_f(m.group(2))), what=m.group(1))
    m = re.search(r"\d\s*trệt|\d\s*tầng|\d\s*lầu", low)
    if m and (facts.get("structure") or facts.get("floors") or last_of(highlights, "floors")):
        add("mg_floors", m.start())
    m = re.search(r"công nhận|" + NUM + r"\s*(?:m2|m²|mét vuông)(?!\s*\w*\s*triệu)|ngang\s*\d", low)
    if m and (facts.get("dims") or area):
        add("mg_dims", m.start())
    prices = [mm for mm in re.finditer(r"(chủ chào|chủ trào|chào|giá)[^.?!]{0,16}?\d+(?:[.,]\d+)?\s*(?:tỷ|tỉ|đồng)", low)]
    if prices and price_v:
        add("mg_price", prices[-1].start())

    # --- chữ nhấn 2 tầng ---
    for m in re.finditer(r"cách (hẻm ô tô|hẻm xe hơi|mặt tiền)[^.?!]{0,30}?" + NUM + r"\s*(?:mét|m)\b", low):
        add("tx", m.start(), top="CÁCH " + m.group(1).upper(), main=f"CHỈ {_fmt(_f(m.group(2)))}m")
    for m in re.finditer(NUM + r"\s*(?:mét|m)\b\s*ra\s*(hẻm ô tô|hẻm xe hơi|mặt tiền)", low):
        add("tx", m.start(), top=f"CÁCH {_fmt(_f(m.group(1)))}m", main="RA " + m.group(2).upper())
    m = re.search(r"công nhận", low)
    if m and area:
        add("tx", m.start(), main=area, sub="CÔNG NHẬN ĐỦ" if "đủ" in low[m.start():m.end() + 6] else "CÔNG NHẬN")
    gq = list(re.finditer(r"giáp (quận \d{1,2}|quận [a-zà-ỹ]+(?: [a-zà-ỹ]+)?)", low))
    if gq:
        names = []
        for g in gq:
            n = g.group(1).upper()
            if n not in names:
                names.append(n)
        add("tx", gq[0].start(), main="GIÁP " + names[0], sub=" • ".join(names[1:3]))
    m = re.search(r"(khoảng sân|có sân|sân trước|sân rộng)", low)
    if m:
        add("tx", m.start(), main="CÓ SÂN", sub="RỘNG RÃI" if "rộng" in low[m.start():m.end() + 30] else "")
    m = re.search(r"hẻm (?:3|ba) gác", low)
    if m:
        w = re.search(r"đường vào[^.?!]{0,30}?" + NUM + r"\s*(?:mét|m)\b", low[max(0, m.start() - 80):m.end()])
        add("tx", m.start(), top=f"ĐƯỜNG VÀO {_fmt(_f(w.group(1)))}m" if w else "", main="HẺM BA GÁC")
    m = re.search(r"(?<!cách )hẻm (xe tải|ô tô|xe hơi)[^.?!]{0,12}?" + NUM + r"\s*(?:mét|m)\b", low)
    if m:
        add("tx", m.start(), main=f"HẺM {m.group(1).upper()} {_fmt(_f(m.group(2)))}m")
    m = re.search(r"đơn giá[^.?!]{0,20}?(tốt|rẻ|mềm|hời)", low)
    if m:
        add("tx", m.start(), top="ĐƠN GIÁ", main="CỰC " + m.group(1).upper())
    m = re.search(r"(nhỉnh|nhĩnh|nhính|chỉ có|chỉ hơn)\s*\d", low) or re.search(r"\d\s*(?:tỷ|tỉ|đồng)\s*(nhỉnh|nhĩnh|nhính)", low)
    if m and price_v:
        add("tx", m.start(), top="CHỈ NHỈNH", main=f"{int(math.floor(price_v))} Ty")
    m = re.search(r"nở hậu", low)
    if m and facts.get("dims_back"):
        add("tx", m.start(), main=f"NỞ HẬU {_fmt(facts['dims_back'])}m")
    m = re.search(r"sổ hồng riêng|sổ riêng|pháp lý chuẩn", low)
    if m:
        add("tx", m.start(), top="SỔ HỒNG", main="RIÊNG" if "riêng" in low[m.start():m.end()] else "CHUẨN")
    m = re.search(r"(còn|có) (được )?thương lượng|thương lượng", low)
    if m:
        add("tx", m.start(), top="CÒN", main="THƯƠNG LƯỢNG")
    m = re.search(r"(\d)\s*phòng ngủ", low)
    if m:
        add("tx", m.start(), main=f"{m.group(1)} PHÒNG NGỦ")
    m = re.search(r"hướng\s+(đông nam|đông bắc|tây nam|tây bắc|đông|tây|nam|bắc)", low)
    if m:
        add("tx", m.start(), top="HƯỚNG", main=m.group(1).upper())
    pts.sort(key=lambda p: p["t"])
    return pts


def schedule(points, title_end, form_t, duration, mcfg, ecfg, blocked=()):
    """Xếp lịch: không chồng nhau, cách nhau >= gap, thẻ motion ưu tiên hơn chữ, mỗi loại thẻ 1 lần,
    chữ trùng nội dung bỏ. Trả về [{..., t0, t1}]."""
    end_lim = (form_t - 0.1) if form_t is not None else duration - 0.3
    gap = float(ecfg.get("gap", 0.25))
    d_mg = float(mcfg.get("duration", 2.8))
    d_tx = float(ecfg.get("duration", 2.2))
    used, seen, out = set(), set(), []
    mg_on = mcfg.get("enabled", False)
    kinds_on = set(mcfg.get("kinds") or ["mg_route", "mg_floors", "mg_dims", "mg_price"])
    # thẻ motion xếp trước, chữ chen vào chỗ trống
    order = sorted(points, key=lambda p: (0 if p["kind"].startswith("mg_") else 1, p["t"]))
    for p in order:
        if p["kind"].startswith("mg_"):
            if not mg_on or p["kind"] not in kinds_on or p["kind"] in used:
                continue
            L = d_mg + (1.0 if p["kind"] == "mg_price" else 0.0)
        else:
            key = (p.get("top", ""), p.get("main", ""))
            if key in seen:
                continue
            L = d_tx
        t0 = max(p["t"] - 0.05, title_end + 0.15)
        if t0 - p["t"] > 1.2:
            continue
        t1 = min(t0 + L, end_lim)
        if t1 - t0 < 1.3:
            continue
        clash = [q for q in out if t0 < q["t1"] + gap and t1 > q["t0"] - gap]
        if clash:
            # chữ: thử dời ra sau thẻ đang hiện (tối đa 1s sau lúc nói)
            nt0 = max(q["t1"] for q in clash) + gap
            if p["kind"].startswith("mg_") or nt0 - p["t"] > 1.0:
                continue
            t0, t1 = nt0, min(nt0 + L, end_lim)
            if t1 - t0 < 1.3 or any(t0 < q["t1"] + gap and t1 > q["t0"] - gap for q in out):
                continue
        if any(t0 < b and t1 > a for a, b in blocked):
            continue
        it = dict(p, t0=round(t0, 3), t1=round(t1, 3))
        out.append(it)
        if p["kind"].startswith("mg_"):
            used.add(p["kind"])
        else:
            seen.add((p.get("top", ""), p.get("main", "")))
    out.sort(key=lambda x: x["t0"])
    return out


# ---------------------------------------------------------- vẽ thẻ ----
def _board(W, H, x0, y0, bw, bh, mcfg):
    """Bảng nền tối bo góc, viền vàng phát sáng. Trả về (ảnh RGBA cả khung, ImageDraw)."""
    from PIL import Image, ImageDraw, ImageFilter
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    acc = hexc(mcfg.get("accent", "#FFD400"))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([x0 - 4, y0 - 4, x0 + bw + 4, y0 + bh + 4], 34, outline=acc[:3] + (230,),
                                           width=18)
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], 30, fill=hexc(mcfg.get("bg", "#2B2716"), int(mcfg.get("bg_alpha", 232))),
                        outline=acc, width=7)
    return img, d


def _anton(dirs, size):
    return pil_font(find_font(dirs, ("Anton-Regular.ttf", "Anton")), size)


def _bvp(dirs, size):
    return pil_font(find_font(dirs, ("BeVietnamPro-Black.ttf", "BeVietnamPro-ExtraBold.ttf")), size)


def _fit(fontf, dirs, text, size, max_w):
    f = fontf(dirs, size)
    while size > 20 and f.getlength(text) > max_w:
        size -= 4
        f = fontf(dirs, size)
    return f


def _txt(d, xy, text, font, fill, stroke=4, anchor="mm", sfill=(0, 0, 0, 255)):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=sfill)


def card_data(item, highlights, facts, cfg):
    """Nội dung 1 thẻ motion (dùng chung cho thẻ tĩnh ở dưới và thẻ động ở motion.py). None nếu thiếu số liệu."""
    k = item["kind"]
    if k == "mg_price":
        pr = last_of(highlights, "price")
        if not pr:
            return None
        return {"label": (cfg.get("mograph") or {}).get("price_label", "CHỦ CHÀO"),
                "value": f"{_fmt(pr['value'])} TY" if pr.get("value") else pr["text"].upper()}
    if k == "mg_floors":
        fl = last_of(highlights, "floors")
        struct = (fl.get("structure") if fl else None) or facts.get("structure") or ""
        parts = [p.strip() for p in struct.split("•") if p.strip()] or ([fl["text"]] if fl else [])
        if not parts:
            return None
        parts = [("1 LỬNG" if p.upper() == "LỬNG" else p.upper()) for p in parts]
        levels = []
        for p in parts:
            m = re.match(r"(\d+)\s*(TRỆT|LỬNG|LẦU)", p)
            if m and m.group(2) == "LẦU":
                levels += [f"LẦU {i + 1}" for i in range(int(m.group(1)))]
            elif m:
                levels.append(m.group(2))
            else:
                levels.append(p)
        rooms = last_of(highlights, "rooms")
        return {"levels": levels[:5], "lines": parts if len(parts) <= 3 else [" • ".join(parts)],
                "rooms": rooms["text"].upper() if rooms else ""}
    if k == "mg_dims":
        dims = facts.get("dims")
        area = _fact(highlights, "area").replace(" m²", "m²")
        if not (dims or area):
            return None
        return {"area": area, "width": _fmt(dims[0]) if dims else "", "length": _fmt(dims[1]) if dims else "",
                "back": _fmt(facts["dims_back"]) if dims and facts.get("dims_back") else "",
                "flare": (facts["dims_back"] - dims[0]) / max(dims[0], 0.1)
                if dims and facts.get("dims_back") else 0}
    if k == "mg_route":
        st = re.sub(r"^(Đường|Phố)\s+", "", _fact(highlights, "street")).upper()
        what = item.get("what", "mặt tiền").upper()
        return {"label": (what + (" " + st if st and what == "MẶT TIỀN" else "")).strip(),
                "value": f"CHỈ {item.get('n', '')}m"}
    return None


def draw_card(item, highlights, facts, cfg, path, dirs):
    """Vẽ 1 thẻ motion ra PNG trong suốt cỡ khung. Trả về True nếu vẽ được."""
    from PIL import ImageDraw
    c = card_data(item, highlights, facts, cfg)
    if not c:
        return False
    mc = cfg.get("mograph") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    bw, bh = int(mc.get("width", 940)), int(mc.get("height", 380))
    x0, y0 = (W - bw) // 2, int(mc.get("y", 190))
    img, d = _board(W, H, x0, y0, bw, bh, mc)
    yel = hexc(mc.get("accent", "#FFD400"))
    wh = (255, 255, 255, 255)
    k = item["kind"]
    cx, cy = x0 + bw // 2, y0 + bh // 2
    if k == "mg_price":
        val = c["value"]
        _txt(d, (cx, y0 + 70), c["label"], _bvp(dirs, 52), wh, 3)
        _txt(d, (cx, cy + 40), val, _fit(_anton, dirs, val, 200, bw - 80), yel, 6)
    elif k == "mg_floors":
        # ngôi nhà: mỗi tầng 1 ô, mái đỏ
        levels, lines = c["levels"], c["lines"]
        hx0, hx1 = x0 + 50, x0 + 330
        fh = min(70, int((bh - 150) / max(1, len(levels))))
        base_y = y0 + bh - 40
        for i, lv in enumerate(levels):
            yb = base_y - i * fh
            fill = yel if i == 0 else wh
            d.rectangle([hx0, yb - fh + 6, hx1, yb], fill=fill, outline=(30, 30, 30, 255), width=4)
            for wx in (hx0 + 18, hx1 - 52):
                d.rectangle([wx, yb - fh + 20, wx + 34, yb - 14], fill=(120, 160, 220, 255), outline=(30, 30, 30, 255),
                            width=3)
            _txt(d, ((hx0 + hx1) // 2, yb - fh // 2 + 3), lv, _bvp(dirs, max(20, int(fh * 0.42))), (30, 30, 30, 255), 0)
        top = base_y - len(levels) * fh + 6
        d.polygon([(hx0 - 22, top), ((hx0 + hx1) // 2, top - 80), (hx1 + 22, top)], fill=(225, 40, 40, 255),
                  outline=(255, 255, 255, 255))
        tx = (hx1 + x0 + bw) // 2 + 10
        big = _fit(_anton, dirs, max(lines, key=len), 120, x0 + bw - hx1 - 70)
        rooms = c["rooms"]
        n = len(lines)
        lh = int(big.size * 1.05)
        y = cy - (lh * n) // 2 + lh // 2 - (24 if rooms else 0)
        for i, ln in enumerate(lines):
            _txt(d, (tx, y + i * lh), ln, big, yel if i == 0 else wh, 5)
        if rooms:
            _txt(d, (tx, y + n * lh - lh // 2 + 34), rooms, _bvp(dirs, 40), wh, 3)
    elif k == "mg_dims":
        area = c["area"]
        rx0, ry0, rx1, ry1 = x0 + 150, y0 + 95, x0 + bw - 170, y0 + bh - 85
        if c["back"]:   # nở hậu: hình thang, cạnh sau rộng hơn
            k_ = c["flare"] * (ry1 - ry0) / 2
            poly = [(rx0, ry0), (rx1, ry0 - k_), (rx1, ry1 + k_), (rx0, ry1)]
        else:
            poly = [(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)]
        d.polygon(poly, outline=yel, width=6)
        _txt(d, ((rx0 + rx1) // 2, (ry0 + ry1) // 2), area or "", _fit(_anton, dirs, area or "0", 130, rx1 - rx0 - 40),
             wh, 5)
        f2 = _bvp(dirs, 36)
        if c["width"]:
            _txt(d, ((rx0 + rx1) // 2, ry0 - 38), f"DÀI {c['length']}m", f2, yel, 3)
            # ngang: chữ dọc bên trái
            from PIL import Image
            lab = f"NGANG {c['width']}m"
            tmp = Image.new("RGBA", (int(f2.getlength(lab)) + 20, 60), (0, 0, 0, 0))
            _txt(ImageDraw.Draw(tmp), (tmp.width // 2, 30), lab, f2, yel, 3)
            tmp = tmp.rotate(90, expand=True)
            img.alpha_composite(tmp, (rx0 - 70, int((ry0 + ry1) / 2 - tmp.height / 2)))
            if c["back"]:
                _txt(d, (x0 + bw - 90, cy), "NỞ HẬU", _bvp(dirs, 30), wh, 3)
                _txt(d, (x0 + bw - 90, cy + 40), f"{c['back']}m", _bvp(dirs, 40), yel, 3)
    elif k == "mg_route":
        # lưới mờ
        for gx in range(x0 + 40, x0 + bw - 20, 70):
            d.line([(gx, y0 + 20), (gx, y0 + bh - 20)], fill=(255, 255, 255, 40), width=2)
        for gy in range(y0 + 40, y0 + bh - 20, 70):
            d.line([(x0 + 20, gy), (x0 + bw - 20, gy)], fill=(255, 255, 255, 40), width=2)
        road_y = y0 + bh - 95
        d.line([(x0 + 30, road_y), (x0 + bw - 30, road_y)], fill=yel, width=22)
        lab = c["label"]
        _txt(d, (x0 + 60, road_y + 46), lab, _fit(_bvp, dirs, lab, 34, bw - 120), wh, 3, anchor="lm")
        hx = x0 + bw - 230
        d.line([(hx, road_y), (hx, y0 + 120)], fill=wh, width=14)
        # nhà ở đầu hẻm
        d.rectangle([hx - 34, y0 + 70, hx + 34, y0 + 122], fill=wh, outline=(30, 30, 30, 255), width=3)
        d.polygon([(hx - 46, y0 + 72), (hx, y0 + 34), (hx + 46, y0 + 72)], fill=(225, 40, 40, 255))
        txt = c["value"]
        _txt(d, (x0 + 60, y0 + 140), txt, _fit(_anton, dirs, txt, 140, bw - 380), yel, 6, anchor="lm")
    else:
        return False
    img.save(path)
    return True


# ------------------------------------------------------ chữ nhấn ASS ----
def ass_events(ev, items, cfg, W, rep, info, ass_color, ass_time, ass_escape, apply_replace, fit):
    """Chữ nhấn 2 tầng kiểu bản Claude edit: nhãn nhỏ trắng trên, ý chính to vàng Anton giữa, dòng phụ trắng dưới."""
    emp = cfg.get("emphasis") or {}
    y = int(emp.get("y", 500))
    size = int(emp.get("size", 132))
    yel = ass_color(emp.get("color", "#FFE000"))
    glow = ass_color(emp.get("glow", "#FFC800"))
    wh = "&H00FFFFFF&"
    fmain = emp.get("font", "Anton")
    fsmall = emp.get("font_small", "Be Vietnam Pro Black")
    kmain = (emp.get("font_file") or "Anton-Regular.ttf", "Anton")
    ksmall = (emp.get("font_small_file") or "BeVietnamPro-Black.ttf",)
    dark = "\\bord6\\shad4\\3c&H00101010&\\4c&H70000000&"
    halo = f"\\bord18\\blur16\\shad0\\3c{glow}\\3a&H60&\\1a&HFF&"
    for it in items:
        if it["kind"] != "tx":
            continue
        t0, t1 = it["t0"], it["t1"]
        info["emphasis"].append(t0)
        main = apply_replace(ass_escape(it["main"]), rep)
        s = fit(cfg, kmain, size, main, 960)
        T = f"{ass_time(t0)},{ass_time(t1)},Emp,,0,0,0,,"
        pop = "\\fscx30\\fscy30\\t(0,150,\\fscx112\\fscy112)\\t(150,260,\\fscx100\\fscy100)\\fad(40,180)"
        for layer, look in ((2, halo), (3, dark)):
            ev(f"Dialogue: {layer},{T}"
               f"{{\\an5\\pos({W // 2},{y})\\fn{fmain}\\fs{s}\\c{yel}{look}{pop}}}{main}")
        if it.get("top"):
            top = apply_replace(ass_escape(it["top"]), rep)
            s2 = fit(cfg, ksmall, int(size * 0.36), top, 900)
            ev(f"Dialogue: 3,{T}"
               f"{{\\an2\\pos({W // 2},{y - int(s * 0.5) - 4})\\fn{fsmall}\\fs{s2}\\c{wh}\\bord4\\shad3"
               f"\\3c&H00101010&\\4c&H70000000&\\fad(80,180)}}{top}")
        if it.get("sub"):
            sub = apply_replace(ass_escape(it["sub"]), rep)
            s3 = fit(cfg, ksmall, int(size * 0.36), sub, 900)
            ev(f"Dialogue: 3,{ass_time(t0 + 0.2)},{ass_time(t1)},Emp,,0,0,0,,"
               f"{{\\an8\\pos({W // 2},{y + int(s * 0.5) + 6})\\fn{fsmall}\\fs{s3}\\c{wh}\\bord4\\shad3"
               f"\\3c&H00101010&\\4c&H70000000&\\fad(120,180)}}{sub}")
