"""Kiểu "Chị Hằng – Nhà Chính Chủ" (làm theo 8 video mẫu Di gửi 31/12/2026).

- Tiêu đề (title.style "chi_hang"): TÊN ĐƯỜNG vàng kem viền xanh đậm / quận · loại nhà chữ viết tay / câu hook chữ đen trên
  thanh vàng chanh / diện tích, ngang x dài + giá đỏ viền trắng "8.xT". Khối chữ tự né mặt.
- Chữ nhấn: 2 dòng khác kiểu chữ xếp lệch bậc, hiện đúng lúc nói; địa điểm hiện thành danh sách có ghim đỏ.
- Phụ đề (subtitles.style "o_do"): chữ in hoa nghiêng 1–2 dòng, ô đỏ chạy theo từ đang nói; "8 tỷ 9" viết gọn "8T9".
- Form cuối: bảng kem trong mờ, 4 ô vuông màu ở góc, thông tin căn canh giữa, giá đỏ.
- Chữ mờ tên thương hiệu (watermark.style "chi_hang"). Không bao giờ hiện mã số căn.
Thiếu thông tin nào thì bỏ dòng đó, không tự bịa.
"""
import re

import moigioiduy as mgd
import phatnhangon as pnn

F_COND = ("Anton", "Anton-Regular.ttf")
F_SCRIPT = ("Lobster", "Lobster-Regular.ttf")
F_SUB = ("Barlow Semi Condensed ExtraBold Italic", "BarlowSemiCondensed-ExtraBoldItalic.ttf")
# libass lấy cỡ chữ theo winAscent + winDescent, PIL theo hhea
pnn.W_FIX.update({"Lobster-Regular.ttf": 0.839, "BarlowSemiCondensed-ExtraBoldItalic.ttf": 0.889})
CREAM, NAVY, LIME, YELLOW, RED, WINE, INK = "#FFF6A8", "#12346E", "#DFFF2E", "#FFD91A", "#E0121B", "#8E1420", "#101010"
UNITS = ("tầng", "lầu", "phòng", "m", "m2", "m²", "mét", "triệu", "trăm", "tr", "pn", "wc", "toilet", "mặt", "căn", "chiếc",
         "xe", "phút", "đồng", "người", "nhà")


def on(cfg):
    t = cfg.get("title") or {}
    return bool(t.get("enabled")) and t.get("style") == "chi_hang"


def gia_t(v, exact=True):
    """8.9 -> 8.9T; exact=False -> 8.xT (Di chọn: chữ Tỷ viết thành T)."""
    v = float(v)
    return (f"{v:.3f}".rstrip("0").rstrip(".") if exact or v == int(v) else f"{int(v)}.x") + "T"


def _hoa(x):
    """"HẺM Ô TÔ 6M" -> "Hẻm Ô Tô 6m" (chữ viết tay in hoa hết rất khó đọc)."""
    x = " ".join(w[:1].upper() + w[1:].lower() for w in (x or "").split())
    return re.sub(r"(\d)M\b", r"\1m", x)


def _dims(s):
    return f"{mgd._dot(s['w'])}x{mgd._dot(s['l'])}" if s["w"] and s["l"] else ""


# ================================================= xếp lịch chữ nhấn ====
def ne_mat(cfg, faces, covered, log):
    """Phụ đề giữ 1 độ cao suốt video; người nói đứng xa làm mặt rơi đúng vào phụ đề thì chọn độ cao ít đè mặt nhất."""
    sub = cfg["subtitles"]
    if sub.get("style") != "o_do":
        return
    fs = [f for t, f in faces if f and not any(a <= t <= b for a, b in covered)]
    if len(fs) < 3:
        return
    y0, half = int(sub["y"]), int(sub["size"]) + 14
    best = None
    for y in (y0, y0 + 60, y0 - 130, y0 - 260):
        bad = sum(1 for f in fs if f[1] - 0.25 * f[3] < y + half and f[1] + f[3] > y - half) / len(fs)
        if best is None or bad < best[0] - 0.05:
            best = (bad, y)
    if best[1] != y0:
        log(f"Phụ đề dời từ {y0} sang {best[1]} để khỏi đè mặt")
        sub["y"] = best[1]
        wm = cfg.get("watermark") or {}
        if wm.get("style") == "chi_hang":      # chữ mờ luôn nằm dưới phụ đề, không chạm nhau
            wm["y"] = max(int(wm.get("y", 1520)), best[1] + int(sub["size"]) + 98)


def plan(S, cfg, highlights, base, form_t, log):
    """Chọn chữ nhấn + dò mặt. Kết quả nằm ở cfg["_ch"]."""
    import extras
    words, dur = S["new_words"], S["new_dur"]
    s = pnn.specs(highlights, words)
    lim = (form_t if form_t is not None else dur) - 0.2
    tend = max(0.5, min(float(cfg["title"].get("duration", 5.0)), lim - 0.3))
    items, first = [], {}
    if (cfg.get("emphasis") or {}).get("enabled"):
        for h in mgd._said(words, ["area", "dims", "floors", "rooms", "alley", "price"], s["area"]):
            if h["t"] > tend:
                first[h["kind"]] = h["t"] if h["kind"] == "price" else first.get(h["kind"], h["t"])
        low = [re.sub(r"[.,!?]", "", w["w"].strip().lower()) for w in words]
        ng = [w["s"] for w, a, b in zip(words, low, low[1:]) if a == "ngang" and re.match(r"\d", b) and w["s"] > tend]
        if ng:
            first["dims"] = min(ng[0], first.get("dims", 1e9))
        put = mgd._place
        if s["price"] and "price" in first:
            put(items, first["price"], 3.2, lim, 3.0, "gia", a="Chủ chào", b=gia_t(s["price"]),
                c="Còn thương lượng" if s["nego"] else "")
        if s["w"] and s["l"] and "dims" in first:
            put(items, first["dims"], 3.0, lim, 3.0, "cap", a=f"Ngang {mgd._dot(s['w'])}m", b=f"Dài {mgd._dot(s['l'])}m", look=0)
        if s["area"] and "area" in first:
            put(items, first["area"], 2.6, lim, 2.0, "cap", a="Diện tích", b=f"{mgd._dot(s['area'])}m²", look=1)
        if s["floors"] and "floors" in first:
            put(items, first["floors"], 2.6, lim, 2.5, "cap", a="Kết cấu", b=_hoa(s["floors_short"]), look=2)
        if s["rooms"] and "rooms" in first:
            put(items, first["rooms"], 2.6, lim, 2.0, "cap", a="Rộng rãi", b=_hoa(s["rooms"]), look=3)
        if s["alley"] and "alley" in first:
            put(items, first["alley"], 2.6, lim, 2.5, "cap", a="Đường vào", b=_hoa(s["alley"]), look=0)
        for t, names, _ in pnn.pins(words, tend + 0.1, lim - 1.3):
            put(items, t, 1.8 + 0.6 * len(names), lim, 1.2, "ghim", names=names[:3])
        seen = set()
        for t, big, small in pnn.points(words):
            if t > tend and big not in seen and put(items, t, 2.4, lim, 0.9, "cap", a=small or "Điểm cộng", b=_hoa(big),
                                                    look=len(seen) % 4):
                seen.add(big)
        items.sort(key=lambda i: i["t0"])
        for it in items:
            it["ft"] = extras.face_top(base, [it["t0"] + 0.2, (it["t0"] + it["t1"]) / 2, it["t1"] - 0.2])
    import macdinh
    ne_mat(cfg, macdinh.main_faces(base, log), [(o[2], o[2] + o[3]) for o in S.get("overlays") or []], log)
    ft = extras.face_top(base, [0.3, tend * 0.35, tend * 0.65, tend - 0.2])
    cfg["_ch"] = {"s": s, "items": items, "tend": tend, "ft": ft}
    log("Chữ nhấn: " + (", ".join(f"{i.get('b') or ' / '.join(i['names'])} {i['t0']:.1f}s" for i in items) or "không có"))


# ================================================= chữ (ASS) ====
def _bar(v, t0, t1, cx, y, text, size, max_w):
    """Thanh vàng chanh chạy ra từ trái, chữ đen hiện theo."""
    size = v.fit(v.cfg, (F_COND[1],), size, text, max_w)
    w, h = int(v.width(F_COND, size, text) + size * 0.42), int(size * 0.84)
    x = cx - w // 2
    v.path(t0, t1, x, y - h // 2, f"m 0 5 l {w} 0 {w - 7} {h} 6 {h - 4}", LIME, 0, 5,
           f"\\clip({x - 4},0,{x},1920)\\t(0,240,\\clip({x - 4},0,{x + w + 4},1920))\\fad(0,160)")
    v.line(t0 + 0.14, t1, cx, y, text, F_COND, size, [f"\\c{v.col(INK)}\\bord0\\shad0"], 6, 2000)
    return h


def _title(v, cfg, s, hook, t0, t1, ft, info, ding):
    cx, mw = v.W // 2, 880
    top = s["street"] or s["district"] or s["ward"]
    sub = " · ".join(_hoa(x) for x in (s["district"] if s["street"] else "", s["alley"]) if x)
    spec = "  ".join(x for x in (f"{mgd._dot(s['area'])}m²" if s["area"] else "", _dims(s)) if x)
    price = gia_t(s["price"], bool(cfg["title"].get("exact_price"))) if s["price"] else ""
    rows = [(k, h) for k, h, ok in (("top", 178, top), ("sub", 112, sub), ("hook", 128, hook), ("spec", 158, spec or price)) if ok]
    H = sum(h for _, h in rows)
    y0 = 238
    room = (ft - 25 - y0) if ft else 760       # chỗ trống trên đầu người nói
    k = max(0.64, min(1.0, room / H)) if H else 1.0
    if room > H + 60:
        y0 += int(min(90, (room - H) / 2))
    y, t = float(y0), t0
    for kind, h in rows:
        h *= k
        c = int(y + h / 2)
        if kind == "top":
            v.out(t, t1, cx, c, top, F_COND, 196 * k, CREAM, NAVY, 10, 5, max_w=mw, shcol="#061733")
            info["title"].append(t)
        elif kind == "sub":
            v.out(t, t1, cx, c, sub, F_SCRIPT, 116 * k, "#FFFFFF", NAVY, 6, 4, max_w=800, shcol="#061733")
        elif kind == "hook":
            _bar(v, t, t1, cx, c, hook, 128 * k, 800)
        else:
            sz, pz = int(120 * k), int(190 * k)
            a, b = (v.width(F_COND, sz, spec) if spec else 0), (v.width(F_SCRIPT, pz, price) if price else 0)
            gap = 44 if spec and price else 0
            q = min(1.0, 860 / max(1.0, a + b + gap))
            x = cx - (a + b + gap) * q / 2
            if spec:
                v.out(t, t1, x, c, spec, F_COND, sz * q, "#FFFFFF", INK, 7, 4, an=4)
            if price:
                p0 = t + 0.35
                v.out(p0, t1, x + (a + gap + b / 2) * q, c, price, F_SCRIPT, pz * q, RED, "#FFFFFF", 9, 4, max_w=700, pop=False,
                      extra="\\fscx260\\fscy260\\t(0,220,0.6,\\fscx94\\fscy94)\\t(220,320,\\fscx100\\fscy100)")
                ding.append(p0 + 0.15)
        y += h
        t += 0.32


# dòng trên (chữ, viền, font) + dòng dưới; mỗi cặp 2 kiểu chữ khác nhau như mẫu
LOOKS = [((LIME, INK, F_COND), (YELLOW, NAVY, F_COND)),
         (("#FFFFFF", NAVY, F_SCRIPT), (CREAM, WINE, F_COND)),
         ((LIME, "#1E3A0A", F_SCRIPT), (YELLOW, INK, F_COND)),
         (("#FFFFFF", "#D61F7C", F_SCRIPT), (CREAM, NAVY, F_COND))]


def _pin(v, t0, t1, x, y):
    p = "m 0 -26 b 15 -26 23 -16 23 -5 b 23 9 8 20 0 34 b -8 20 -23 9 -23 -5 b -23 -16 -15 -26 0 -26"
    v.path(t0, t1, x, y, p, RED, 0, 6, "\\fad(80,160)", 3, "#FFFFFF")
    v.path(t0, t1, x, y - 5, "m -8 0 b -8 -11 8 -11 8 0 b 8 11 -8 11 -8 0", "#FFFFFF", 0, 7, "\\fad(80,160)")


def _items(v, items, info, ding):
    cx = v.W // 2
    for it in items:
        a, b, kind = it["t0"], it["t1"], it["kind"]
        info["emphasis"].append(a)
        hi = (it.get("ft") or 1000) - 30
        if kind == "ghim":
            n = len(it["names"])
            y = max(300, min(430, hi - 96 * n))
            w = max(v.width(F_COND, v.fit(v.cfg, (F_COND[1],), 100, x, 740), x) for x in it["names"])
            x0 = cx - (w + 70) / 2
            for i, name in enumerate(it["names"]):
                t = a + 0.35 * i
                _pin(v, t, b, x0 + 23, y + 96 * i)
                v.out(t, b, x0 + 70, y + 96 * i, name, F_COND, 100, "#FFFFFF", INK, 6, 3, max_w=740, an=4, pop=False)
            continue
        if kind == "gia":
            y = int(max(300, min(400, hi - 330)))
            v.out(a, b, 400, y, it["a"], F_SCRIPT, 130, "#FFFFFF", NAVY, 7, 4, max_w=520, shcol="#061733")
            v.out(a + 0.15, b, cx + 20, y + 158, it["b"], F_SCRIPT, 290, RED, "#FFFFFF", 12, 6, max_w=800)
            if it.get("c"):
                _bar(v, a + 0.5, b, cx, y + 318, it["c"], 92, 620)
            ding.append(a + 0.15)
            continue
        l1, l2 = LOOKS[it["look"]]
        y = int(max(310, min(430, hi - 230)))
        s1 = v.fit(v.cfg, (l1[2][1],), 122, it["a"], 560)
        s2 = v.fit(v.cfg, (l2[2][1],), 184, it["b"], 760)
        w1, w2 = v.width(l1[2], s1, it["a"]), v.width(l2[2], s2, it["b"])
        # dòng dưới thụt vào nửa bậc so với dòng trên, cả khối vẫn nằm giữa khung
        x1 = cx - max(w1, w2 + 80) / 2
        v.out(a, b, x1, y, it["a"], l1[2], s1, l1[0], l1[1], 7, 4, an=4)
        v.out(a + 0.22, b, x1 + 80, y + 150, it["b"], l2[2], s2, l2[0], l2[1], 9, 5, an=4)
        if it["look"] in (0, 1):
            ding.append(a + 0.22)


def events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time, ass_escape, text_w):
    v = mgd._V(ev, cfg, W, ass_time, ass_color, ass_escape, text_w)
    P = cfg.get("_ch") or {"s": pnn.specs(highlights, words), "items": [], "tend": 5.0, "ft": None}
    tit = cfg["title"]
    hook = (tit.get("hook") or cfg.get("_ai_title") or "").strip()
    if not hook and tit.get("hook_mode") == "auto":
        import hooks
        hook = hooks.pick(words, highlights, cfg.get("_facts") or {}, cfg.get("_hook_seed", ""), tit.get("hook_templates"),
                          no_price=True) or ""
        info["hook"] = hook
    ding = info.setdefault("sfx", {}).setdefault("ding", [])
    _title(v, cfg, P["s"], gon_ty(hook), 0.0, P["tend"], P["ft"], info, ding)
    _items(v, P["items"], info, ding)
    return P["tend"]


def watermark(ev, cfg, W, duration, ass_color, ass_time, ass_escape):
    wm = cfg.get("watermark") or {}
    txt = (wm.get("text") or "").strip()
    if not txt:
        return
    a = max(0, min(255, int(round((1 - float(wm.get("opacity", 0.5))) * 255))))
    ev(f"Dialogue: 0,{ass_time(0)},{ass_time(duration)},Title,,0,0,0,,{{\\an5\\pos({int(wm.get('x', W // 2))},{int(wm.get('y', 1520))})"
       f"\\fn{F_SCRIPT[0]}\\fs{int(wm.get('size', 80))}\\c{ass_color(wm.get('color', '#FFFFFF'))}\\3c{ass_color('#303030')}"
       f"\\alpha&H{a:02X}&\\bord2\\shad0}}{ass_escape(txt)}")


# ================================================= phụ đề ô đỏ ====
def gon_ty(text):
    """"8 TỶ 9" -> "8T9", "8.9 tỷ" -> "8.9T" trong một câu chữ có sẵn."""
    text = re.sub(r"(\d)\s*(?:tỷ|tỉ|ty)(?![\wÀ-ỹ])\s*(\d)(?![\d.,])(?!\s*(?:" + "|".join(UNITS) + r")\b)", r"\1T\2", text, flags=re.I)
    return re.sub(r"(\d)\s*(?:tỷ|tỉ|ty)(?![\wÀ-ỹ])(?!\s*lệ)", r"\1T", text, flags=re.I)


def _core(w):
    return re.sub(r"[.,!?…:;]+$", "", w.strip()).lower()


def gop_ty(words):
    """Gộp "8" "tỷ" "9" thành một từ "8T9" (giữ mốc giờ) để số tiền không bị tách dòng."""
    out, i = [], 0
    while i < len(words):
        w = dict(words[i])
        nx = _core(words[i + 1]["w"]) if i + 1 < len(words) else ""
        if re.fullmatch(r"\d+(?:[.,]\d+)?", w["w"].strip()) and nx in ("tỷ", "tỉ", "ty"):
            end = re.search(r"[.,!?…:;]*$", words[i + 1]["w"].strip()).group()
            w.update(w=w["w"].strip() + "T" + end, e=words[i + 1]["e"])
            i += 2
            if i < len(words) and not end and re.fullmatch(r"\d", _core(words[i]["w"])) \
                    and (i + 1 >= len(words) or _core(words[i + 1]["w"]) not in UNITS):
                w.update(w=w["w"] + words[i]["w"].strip(), e=words[i]["e"])
                i += 1
            out.append(w)
            continue
        out.append(w)
        i += 1
    return out


def _xe_so(toks, c):
    """Phạt khi xuống dòng trước từ thứ c mà làm rời con số khỏi đơn vị ("4 | mét", "4 mét | 1")."""
    le = ("mét", "đồng", "m")
    if re.match(r"\d", toks[c]) and toks[c - 1].lower() in le:
        return 300
    lam_le = c > 1 and toks[c - 2].lower() in le      # "4 mét 1 | dài": số lẻ đã trọn nghĩa
    return 300 if re.search(r"\d$", toks[c - 1]) and not lam_le else 0


def sub_events(ev, words, cfg, W, busy, ass_color, ass_time, ass_escape, apply_replace, text_w):
    import macdinh
    sub, rep = cfg["subtitles"], cfg.get("replace", {})
    v = mgd._V(ev, cfg, W, ass_time, ass_color, ass_escape, text_w)
    font = (sub["font"], sub["font_file"])
    words = gop_ty(words)
    groups = macdinh.groups(words, int(sub.get("words_min", 4)), int(sub.get("words_per_line", 7)))
    mw, y0 = float(sub.get("max_w", 760)), int(sub["y"])
    for gi, g in enumerate(groups):
        toks = []
        for i, w in enumerate(g):
            nx = _core(g[i + 1]["w"]) if i + 1 < len(g) else (_core(groups[gi + 1][0]["w"]) if gi + 1 < len(groups) else "")
            keep = _core(w["w"]) in ("tỷ", "tỉ") and nx in ("lệ", "mỉ", "phú", "số")   # "tỷ lệ": không phải giá tiền
            t = re.sub(r"[.,!?…:;]+$", "", w["w"].strip() if keep else apply_replace(w["w"].strip(), rep))
            toks.append(t.upper() if sub.get("uppercase") else t)
        size = int(sub["size"])

        def wid(a, b, fs):
            return v.width(font, fs, " ".join(toks[a:b])) if b > a else 0.0
        n = len(toks)
        cut = n
        if wid(0, n, size) > 0.66 * mw:      # 2 dòng: chọn chỗ ngắt cho 2 dòng dài gần bằng nhau, không xé số tiền
            cut = min(range(1, n), key=lambda c: abs(wid(0, c, size) - wid(c, n, size)) + _xe_so(toks, c)) if n > 1 else n
        rows = [r for r in ((0, cut), (cut, n)) if r[1] > r[0]]
        wide = max(wid(a, b, size) for a, b in rows)
        size = int(size * min(1.0, mw / wide)) if wide else size
        lh = int(size * 0.98)
        x0 = W / 2 - max(wid(a, b, size) for a, b in rows) / 2
        end = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 0.5
        end = min(end, g[-1]["e"] + 0.8)
        if end <= g[0]["s"] or busy(g[0]["s"], end):
            continue
        sp = v.width(font, size, " ")
        for r, (a, b) in enumerate(rows):
            y = int(y0 + (r - (len(rows) - 1) / 2) * lh)
            ev(f"Dialogue: 2,{ass_time(g[0]['s'])},{ass_time(end)},Sub,,0,0,0,,{{\\an4\\pos({x0:.0f},{y})\\fs{size}"
               f"\\shad3\\4a&H40&}}" + ass_escape(" ".join(toks[a:b])))
            for i in range(a, b):
                s, e = g[i]["s"], (g[i + 1]["s"] if i + 1 < n else end)
                if e - s < 0.02:
                    continue
                x = x0 + wid(a, i, size) + (sp if i > a else 0)
                w, h = int(v.width(font, size, toks[i]) + size * 0.2), int(size * 0.8)
                v.path(s, e, x - size * 0.1, y - h // 2, f"m 0 0 l {w} 0 {w} {h} 0 {h}", sub["highlight"], 0, 1)


# ================================================= bảng thông tin cuối ====
def make_form(S, cfg, highlights, path, face_y, log):
    from PIL import Image, ImageDraw, ImageFilter
    s = pnn.specs(highlights, S["new_words"])
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    dt = " ".join(x for x in (f"{mgd._dot(s['area'])}m²" if s["area"] else "", f"({_dims(s)})" if _dims(s) else "") if x)
    nha = " • ".join(_hoa(x) for x in (s.get("floors_short", ""), s["rooms"]) if x)
    rows = [(t, f, z, c) for t, f, z, c in (
        (s["street"] or s["district"], F_COND, 96, NAVY),
        (" · ".join(_hoa(x) for x in (s["district"] if s["street"] else "", s["alley"]) if x), F_SCRIPT, 62, WINE),
        (dt, F_COND, 62, INK), (nha, F_COND, 58, INK),
        (gia_t(s["price"]) if s["price"] else "", F_SCRIPT, 150, RED)) if t]
    if len(rows) < 2:
        return False
    bw, pad = 760, 34
    fonts = [mgd._fit(cfg, f, z, t, bw - 90) for t, f, z, _ in rows]
    # đo chiều cao thật của từng dòng để dấu tiếng Việt không chạm nhau
    boxes = [f.getbbox(t) for (t, *_), f in zip(rows, fonts)]
    gap = 24
    bh = int(sum(b[3] - b[1] for b in boxes) + gap * (len(rows) - 1) + 2 * pad + 12)
    x, y = (W - bw) // 2, int((cfg.get("form") or {}).get("y", 300))
    if face_y is not None and y + bh > face_y - 20:
        y = max(230, int(face_y - 20 - bh))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([x + 6, y + 12, x + bw + 6, y + bh + 12], fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im)
    d.rectangle([x, y, x + bw, y + bh], fill=(255, 252, 240, 232), outline=NAVY, width=4)
    for (cx, cy), c in zip(((x, y), (x + bw, y), (x, y + bh), (x + bw, y + bh)), ("#1C9BE8", YELLOW, "#F2542D", "#E83E8C")):
        d.rectangle([cx - 15, cy - 15, cx + 15, cy + 15], fill=c, outline="white", width=3)
    yy = y + pad
    for (t, _, _, c), f, b in zip(rows, fonts, boxes):
        d.text((W / 2 - (b[0] + b[2]) / 2, yy - b[1]), t, font=f, fill=c)
        yy += b[3] - b[1] + gap
    im.save(path)
    return True
