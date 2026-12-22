"""Kiểu chữ "Từ khoá 2 tầng" (skill "Từ khoá đỏ – review nhanh", làm theo 3 video mẫu Di gửi 18/12).

Mỗi câu nói thành 1 cụm chữ ở nửa trên khung hình:
  - chữ nhỏ có chân, trắng (Tinos) cho phần dẫn: "nhà mới", "có", "căn hộ hay"
  - TỪ KHOÁ to, nghiêng, rộng (Saira Expanded Black Italic), mỗi chữ có gạch chân:
    đỏ + gạch trắng cho số / giá / điểm mạnh (7 TỶ, 4 X 15.5, THANG MÁY, XE TẢI THÔNG),
    trắng + gạch đỏ cho phần còn lại (ĐƯỜNG XE HƠI, NHÀ PHỐ?, KẾT CẤU SẴN)
  - phần nói sau từ khoá (nếu có) hiện chữ nhỏ ngay dưới: "THANG MÁY / xây từ móng"
Chữ hiện lần lượt đúng lúc nói từng từ. Vài giây đầu có khối tiêu đề:
  TÊN ĐƯỜNG - QUẬN (đỏ) / 4 x 15 - 5 tầng - thang máy (chữ tròn trắng) / 7.X TỶ (đỏ),
lúc đó cụm chữ nói dời xuống dưới khối tiêu đề.
"""
import math
import re
import unicodedata

KEY_FONT = "Saira Expanded Black Italic"
KEY_FILE = "SairaExpanded-BlackItalic.ttf"
LEAD_FONT = "Tinos"
LEAD_FILE = "Tinos-Regular.ttf"
INFO_FONT = "Nunito Black Italic"
INFO_FILE = "Nunito-BlackItalic.ttf"

RED = "#E8232B"
WHITE = "#FFFFFF"


def _key(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9.]", "", s)


# Cụm từ khoá (viết không dấu). "hot" = chữ đỏ.
HOT = [
    "thang may", "xe tai", "xe tai thong", "xe hoi", "xe hoi ngu trong nha", "o to", "oto", "mat tien",
    "can goc", "so hong", "so hong rieng", "full noi that", "noi that", "ban gap", "gap ban", "chu ban gap",
    "giam gia", "da giam", "chot", "gia tot", "sat mat tien", "hem xe tai", "hem xe hoi", "hem o to",
    "dong tien", "cho thue", "thu nhap",
]
NORMAL = [
    "nha pho", "nha pho rieng", "nha pho rieng le", "can ho", "ket cau", "ket cau san", "trong nha",
    "nha moi", "nha dep", "xay moi", "be tong cot thep", "hoan cong", "cong nhan", "phap ly", "so sach",
    "san thuong", "ban cong", "gara", "san truoc", "san sau", "gieng troi", "phong tho", "bep",
    "phong ngu", "nha ve sinh", "ve sinh", "phong khach", "thang bo", "duong truoc nha", "duong xe",
    "hem thong", "hem rong", "khu trung tam", "trung tam", "nha pho trung tam", "hang hiem", "gia tri that",
    "xem nha", "xem so", "gap chu", "thuong luong", "an ninh", "khu an ninh", "dan tri cao",
    "cong vien", "truong hoc", "truong quoc te", "cho", "sieu thi", "benh vien", "aeon", "metro",
    "ngay cho", "trung tam thuong mai", "khu dan cu", "yen tinh", "thoang mat", "view", "dau tu",
    "mua o", "o ngay", "don vao o", "thong so", "chuan", "nha pho chuan", "dau tuyen", "cuoi tuyen",
]
# Chữ đi sau số để thành 1 cụm số: "4 x 15.5", "6 phòng ngủ", "1 trệt 3 lầu", "7.2 tỷ"
UNITS = {"ty", "trieu", "m", "met", "m2", "vuong", "phong", "ngu", "pn", "wc", "ve", "sinh", "tang",
         "lau", "tret", "lung", "x", "nhan", "cho", "dong", "san", "thuong", "can", "nha", "rui", "ruoi"}
LEADS_NUM = {"nhinh", "hon", "gan", "chi", "tam", "khoang", "ngang", "dai", "sau"}
STOP = {"nha", "ha", "nhe", "a", "luon", "roi", "nhi", "ne", "do", "the", "thoi", "ca", "cac", "la", "co",
        "thi", "ma", "va", "cua", "nay", "day", "em", "anh", "chi", "minh", "o", "di", "den", "voi", "nhung",
        "de", "duoc", "khi", "neu", "vay", "oi", "u", "da", "dang", "se", "nhieu", "rat", "lai", "ra", "vao",
        "trong", "ngoai", "tren", "duoi", "mot", "cung", "nen", "vi", "tai", "sao", "gi", "ai", "hay", "hoac",
        "cho", "nhu", "kia", "ve", "lam", "ay", "ah", "uh", "um", "noi", "biet", "xem", "thay",
        "qua", "sau", "truoc", "chac", "sang", "len", "xuong", "toi", "luc", "bay", "gio", "con", "chua", "het",
        "muon", "can", "phai", "rang", "tu", "ngay", "khu", "vuc", "kieu", "loai", "cai", "chiec", "nhat", "hon",
        "lon", "nho", "nao", "may", "bao", "nhieu", "tat", "deu", "van", "moi", "thuc", "su", "that", "khong"}


def _norm_words(words, rep):
    out = []
    for w in words:
        t = (w["w"] or "").strip()
        t = re.sub(r"[,.!…:;\"“”]+$", "", t)
        t = re.sub(r"^[,!…:;\"“”]+|^\.(?!\d)", "", t)
        if not t:
            continue
        if out and _key(t) == out[-1]["k"] and re.search(r"\d", t) and float(w["s"]) - out[-1]["e"] < 2.0:
            out[-1]["e"] = float(w["e"])  # nói lặp số ("84m2, 84m2") chỉ hiện 1 lần
            continue
        out.append({"w": t, "s": float(w["s"]), "e": float(w["e"]), "k": _key(t),
                    "brk": bool(re.search(r"[.,!?…]$", w["w"] or ""))})
    return out


def _patterns(extra_names, cfg_words):
    pats = []
    for p in HOT:
        pats.append((tuple(p.split()), True))
    for p in NORMAL + list(cfg_words or []):
        pats.append((tuple(_key(x) for x in p.split() if _key(x)), False))
    for n in extra_names or []:
        n = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", str(n), flags=re.I)
        toks = tuple(_key(x) for x in n.split() if _key(x))
        if toks and not all(t.isdigit() for t in toks):
            pats.append((toks, False))
    pats.sort(key=lambda p: -len(p[0]))
    return pats


def _num_span(ws, i):
    """Cụm số bắt đầu ở i: trả về chỉ số hết cụm (không gồm)."""
    if not re.search(r"\d", ws[i]["k"]):
        return None
    need = {"phong": {"ngu", "tho", "khach"}, "ve": {"sinh"}, "nha": {"ve"}, "san": {"thuong"}}
    j = i + 1
    while j < len(ws) and j - i < 8:
        k = ws[j]["k"]
        if not (re.search(r"\d", k) or k in UNITS):
            break
        if k in need and not (j + 1 < len(ws) and ws[j + 1]["k"] in need[k]):
            break
        if k in ("x", "nhan", "va", "dong") and not (j + 1 < len(ws) and re.search(r"\d", ws[j + 1]["k"])):
            if k != "dong":
                break
        if ws[j]["s"] - ws[j - 1]["e"] > 0.45:
            break
        if ws[j - 1]["k"] in ("ty", "trieu", "dong") and re.search(r"\d", k):
            # "7 tỷ 5" = 7.5 tỷ (giữ), "7 tỷ 84m2" = giá rồi diện tích (tách)
            nxt = ws[j + 1]["k"] if j + 1 < len(ws) else ""
            if not re.fullmatch(r"\d{1,3}", k) or nxt in UNITS:
                break
        j += 1
    return j


def _find_spans(ws, pats):
    """Các cụm từ khoá trong 1 câu: [(a, b, hot)]."""
    spans, i = [], 0
    while i < len(ws):
        j = _num_span(ws, i)
        if j:
            a = i - 1 if i > 0 and ws[i - 1]["k"] in ("ngang", "dai") else i
            spans.append([a, j, True])
            i = j
            continue
        hit = None
        for toks, hot in pats:
            n = len(toks)
            if n and tuple(w["k"] for w in ws[i:i + n]) == toks:
                hit = (i, i + n, hot)
                break
        if hit:
            spans.append(list(hit))
            i = hit[1]
        else:
            i += 1
    # gộp 2 cụm số nối bằng "x"/"nhân"/"và": "NGANG 4" + "x" + "DÀI 15"
    merged = []
    for s in spans:
        if merged and s[0] - merged[-1][1] == 1 and ws[merged[-1][1]]["k"] in ("x", "nhan", "va", "-"):
            merged[-1][1] = s[1]
            merged[-1][2] = merged[-1][2] or s[2]
        else:
            merged.append(s)
    return merged


def _fallback(ch):
    """Câu không có từ khoá: 1–2 chữ có nghĩa cuối câu thành chữ to (câu >= 3 chữ)."""
    if len(ch) < 3:
        return {"pre": ch, "key": [], "post": [], "hot": False}
    for i in range(len(ch) - 1, max(-1, len(ch) - 3), -1):
        if ch[i]["k"] not in STOP and len(ch[i]["k"]) >= 4 and not re.search(r"\d", ch[i]["k"]):
            return {"pre": ch[:i], "key": ch[i:i + 1], "post": ch[i + 1:], "hot": False}
    return {"pre": ch, "key": [], "post": [], "hot": False}


def plan_phrases(words, cfg, facts_names=(), rep=None):
    """Chia lời nói thành các cụm {pre, key, post, hot}: tối đa 3 chữ dẫn + từ khoá + tối đa 2 chữ sau.
    Không bao giờ cắt ngang 1 cụm số / từ khoá; ngắt câu ở chỗ nghỉ > gap giây hoặc dấu câu."""
    sub = cfg.get("subtitles", {})
    ws = _norm_words(words, rep or {})
    if not ws:
        return []
    pats = _patterns(facts_names, sub.get("keywords"))
    spans = _find_spans(ws, pats)
    gap = float(sub.get("gap", 0.4))
    max_pre, max_post, max_plain = int(sub.get("max_pre", 3)), int(sub.get("max_post", 2)), 5
    inside = set()
    for a, b, _ in spans:
        inside.update(range(a + 1, b))
    cuts = [0] + [i for i in range(1, len(ws)) if i not in inside and
                  (ws[i]["s"] - ws[i - 1]["e"] > gap or ws[i - 1]["brk"])] + [len(ws)]
    phrases = []

    def plain(seg):
        for k in range(0, len(seg), max_plain):
            part = seg[k:k + max_plain]
            if len(part) <= 2 and phrases and not phrases[-1]["key"] and k == 0:
                pass
            phrases.append(_fallback(part))

    for ca, cb in zip(cuts, cuts[1:]):
        sp = [s for s in spans if ca <= s[0] < cb]
        idx = ca
        for n, (a, b, hot) in enumerate(sp):
            pre = ws[idx:a]
            if len(pre) > max_pre:
                plain(pre[:-max_pre])
                pre = pre[-max_pre:]
            nxt = sp[n + 1][0] if n + 1 < len(sp) else cb
            between = b and nxt - b
            if n + 1 < len(sp) and between <= max_pre:
                post = []
            else:
                post = ws[b:b + min(max_post if n + 1 < len(sp) else max_post + 1, between)]
            phrases.append({"pre": pre, "key": ws[a:b], "post": post, "hot": hot})
            idx = b + len(post)
        if idx < cb:
            plain(ws[idx:cb])
    return phrases


def key_text(tokens):
    """Chữ hiện cho cụm từ khoá: 6 đồng 8 -> 6.8 TỶ, phòng ngủ -> PN, nhà vệ sinh -> WC."""
    s = " ".join(tokens)
    s = re.sub(r"(\d+)\s+đồng\s+(\d)\b", r"\1.\2 tỷ", s, flags=re.I)
    s = re.sub(r"(\d+)\s+đồng\b", r"\1 tỷ", s, flags=re.I)
    s = re.sub(r"\bphòng ngủ\b", "PN", s, flags=re.I)
    s = re.sub(r"\b(nhà )?vệ sinh\b", "WC", s, flags=re.I)
    s = re.sub(r"\bmét vuông\b|\bm2\b", "m²", s, flags=re.I)
    s = re.sub(r"(\d)\s*m2\b", r"\1 m²", s, flags=re.I)
    s = re.sub(r"\bnhân\b", "x", s, flags=re.I)
    s = re.sub(r"(\d)\s*mét\b", r"\1m", s, flags=re.I)
    s = re.sub(r"(\d) \.(\d)", r"\1.\2", s)
    s = re.sub(r"\b(\d[\d.,]*) và (\d)", r"\1 x \2", s)
    out = []
    for t in s.split():
        out.append(t if re.fullmatch(r"m²|[\d.,]+m", t) else t.upper())
    return out


def _price_title(v):
    if not v:
        return ""
    v = float(v)
    whole = int(math.floor(v))
    return f"{whole}.X TỶ" if v - whole >= 0.05 else f"{whole} TỶ"


class _Lay:
    def __init__(self, cfg, text_w, ass_color, ass_time, ass_escape, W):
        self.cfg, self.tw, self.col, self.tm, self.esc, self.W = cfg, text_w, ass_color, ass_time, ass_escape, W
        self.wfix = float(cfg.get("subtitles", {}).get("w_fix", 1.0))

    def widths(self, toks, font, file, size):
        ws = [self.tw(self.cfg, (file, font), size, t) * self.wfix for t in toks]
        sp = self.tw(self.cfg, (file, font), size, "a b") - self.tw(self.cfg, (file, font), size, "ab")
        return ws, max(size * 0.22, sp * self.wfix)

    def row(self, toks, font, file, size, max_w=990):
        ws, sp = self.widths(toks, font, file, size)
        total = sum(ws) + sp * (len(ws) - 1)
        if total > max_w:
            k = max_w / total
            size = int(size * k)
            ws, sp = [w * k for w in ws], sp * k
            total = max_w
        x = self.W / 2 - total / 2
        xs = []
        for w in ws:
            xs.append((x, w))
            x += w + sp
        return xs, size


def _key_word(ev, lay, t0, t1, cx, x0, w, y, size, txt, hot, bar_h, bar_dy, layer=4, pop=True):
    red, white = lay.col(RED), lay.col(WHITE)
    fg = red if hot else white
    bar = white if hot else red
    st, en = lay.tm(t0), lay.tm(t1)
    anim = "\\fscx122\\fscy122\\t(0,130,\\fscx100\\fscy100)" if pop else ""
    ev(f"Dialogue: {layer},{st},{en},Sub,,0,0,0,,{{\\an5\\pos({cx:.0f},{y})\\fn{KEY_FONT}\\fs{size}"
       f"\\c{fg}\\bord0\\shad3\\4c&H000000&\\4a&H60&\\fad(50,120){anim}}}{lay.esc(txt)}")
    bw = max(8, int(w))
    by = int(y + size * bar_dy)
    ev(f"Dialogue: {layer - 1},{st},{en},Sub,,0,0,0,,{{\\an7\\pos({x0 + size * 0.04:.0f},{by})\\c{bar}"
       f"\\bord0\\shad2\\4c&H000000&\\4a&H90&\\fad(50,120)\\fscx0\\t(40,200,\\fscx100)\\p1}}"
       f"m 0 0 l {bw} 0 {bw} {bar_h} 0 {bar_h}{{\\p0}}")


def title_events(ev, highlights, cfg, W, duration, form_t, info, ass_color, ass_time, ass_escape, text_w):
    """Khối tiêu đề 3 dòng đầu video. Trả về giờ kết thúc."""
    tit = cfg["title"]
    lay = _Lay(cfg, text_w, ass_color, ass_time, ass_escape, W)
    end = min(float(tit.get("duration", 5.0)), duration - 0.5)
    if form_t is not None:
        end = min(end, form_t - 0.3)
    if end <= 0.8:
        return 0.0

    def first(kind):
        return next((h for h in highlights if h["kind"] == kind), None)

    def bare(x):
        y = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", x or "", flags=re.I)
        return (x if (re.search(r"\d", y) or len(y) <= 3) else y)

    lines = list(tit.get("lines") or [])
    if not lines:
        st = first("street")
        dis = next((h for h in highlights if h["kind"] == "district"
                    and not h["text"].lower().startswith("phường")), None)
        l1 = " - ".join(bare(h["text"]) for h in (st, dis) if h)
        info_parts = []
        d = first("dims")
        if d:
            info_parts.append(d["text"].replace("x", " x ").replace("m", "").strip())
        fl = first("floors")
        if fl:
            info_parts.append(f"{fl.get('value') or fl['text'].split()[0]} tầng")
        r = first("rooms")
        if r:
            info_parts.append(r["text"].replace("Phòng ngủ", "PN"))
        strong = first("strong")
        if strong and len(info_parts) < 3:
            info_parts.append(strong["text"].lower())
        pr = first("price")
        l3 = (pr and (_fmt_price(pr["value"]) if tit.get("exact_price") else _price_title(pr["value"]))) or ""
        lines = [l1, " - ".join(info_parts), l3]
    lines = (lines + ["", "", ""])[:3]
    ys = tit.get("y") or [430, 500, 568]
    sizes = tit.get("sizes") or [66, 42, 70]
    end_ms = int(end * 1000)
    bar_h = int(cfg["subtitles"].get("bar_h", 7))
    shown = False
    ai = "" if tit.get("lines") else cfg.get("_ai_title") or ""
    if ai:
        # câu tiêu đề AI: 1 dòng chữ trắng gạch đỏ ngay trên TÊN ĐƯỜNG - QUẬN
        toks = ai.upper().split()
        xs, size = lay.row(toks, KEY_FONT, KEY_FILE, int(tit.get("ai_size", 66)), 980)
        for (x0, w), tk in zip(xs, toks):
            _key_word(ev, lay, 0.05, end, x0 + w / 2, x0, w, int(tit.get("ai_y", ys[0] - 90)), size, tk, False, bar_h,
                      float(cfg["subtitles"].get("bar_dy", 0.38)), layer=6)
    for i, txt in enumerate(lines):
        if not txt.strip():
            continue
        t0 = 0.05 + 0.22 * i
        if not shown:
            info["title"].append(t0)
            shown = True
        if i == 1:
            toks = [txt]
            xs, size = lay.row(toks, INFO_FONT, INFO_FILE, int(sizes[1]), 1000)
            ev(f"Dialogue: 5,{ass_time(t0)},{ass_time(end)},Sub,,0,0,0,,{{\\an5\\pos({W // 2},{ys[1]})"
               f"\\fn{INFO_FONT}\\fs{size}\\c{ass_color(WHITE)}\\3c&H000000&\\bord2\\shad3\\4a&H70&"
               f"\\fad(150,200)}}{ass_escape(txt)}")
            continue
        toks = txt.upper().split()
        xs, size = lay.row(toks, KEY_FONT, KEY_FILE, int(sizes[i]), 980)
        for (x0, w), tk in zip(xs, toks):
            if tk in ("-", "•"):
                ev(f"Dialogue: 5,{ass_time(t0)},{ass_time(end)},Sub,,0,0,0,,{{\\an5\\pos({x0 + w / 2:.0f},{ys[i]})"
                   f"\\fn{KEY_FONT}\\fs{size}\\c{ass_color(RED)}\\bord0\\shad3\\4a&H60&\\fad(150,200)}}{tk}")
                continue
            _key_word(ev, lay, t0, end, x0 + w / 2, x0, w, ys[i], size, tk, True, bar_h,
                      float(cfg["subtitles"].get("bar_dy", 0.38)), layer=6)
    info["title_end_ms"] = end_ms
    return end


def _fmt_price(v):
    s = f"{float(v):.2f}".rstrip("0").rstrip(".")
    return f"{s} TỶ"


def sub_events(ev, words, cfg, W, title_end, form_t, busy, facts_names, ass_color, ass_time, ass_escape,
               apply_replace, text_w):
    sub = cfg["subtitles"]
    rep = cfg.get("replace", {})
    lay = _Lay(cfg, text_w, ass_color, ass_time, ass_escape, W)
    if form_t is not None:
        words = [w for w in words if w["s"] < form_t - 0.05]
    phrases = plan_phrases(words, cfg, facts_names, rep)
    y_main = int(sub.get("y", 548))
    y_title = int(sub.get("y_title", 690))
    lead_size = int(sub.get("lead_size", 66))
    key_size = int(sub.get("size", 84))
    post_size = int(sub.get("post_size", 54))
    key_dy = int(sub.get("key_dy", 80))
    post_dy = int(sub.get("post_dy", 76))
    bar_h = int(sub.get("bar_h", 7))
    bar_dy = float(sub.get("bar_dy", 0.38))
    hold = float(sub.get("hold", 0.7))
    white = ass_color(WHITE)
    for pi, ph in enumerate(phrases):
        allw = ph["pre"] + ph["key"] + ph["post"]
        if not allw:
            continue
        s0 = allw[0]["s"]
        nxt = next((p for p in phrases[pi + 1:] if p["pre"] + p["key"] + p["post"]), None)
        e = allw[-1]["e"] + hold
        if nxt:
            e = min(e, (nxt["pre"] + nxt["key"] + nxt["post"])[0]["s"])
        e = max(e, allw[-1]["s"] + 0.25)
        if busy(s0, e):
            continue
        y = y_title if s0 < title_end + 0.05 else y_main
        e_ = min(e, title_end) if (s0 < title_end and e > title_end + 0.4) else e
        if e_ - s0 < 0.25:
            e_ = e
        e = e_

        def small_row(ws_, yy, size, font=LEAD_FONT, file=LEAD_FILE):
            toks = [apply_replace(w["w"], rep) for w in ws_]
            xs, size = lay.row(toks, font, file, size)
            for (x0, w), tk, wd in zip(xs, toks, ws_):
                ev(f"Dialogue: 4,{ass_time(max(s0, wd['s']))},{ass_time(e)},Sub,,0,0,0,,"
                   f"{{\\an5\\pos({x0 + w / 2:.0f},{yy})\\fn{font}\\fs{size}\\c{white}\\3c&H000000&\\3a&H80&"
                   f"\\bord1.5\\shad2\\4c&H000000&\\4a&H70&\\fad(70,120)}}{ass_escape(tk)}")

        pre_y = y if ph["key"] else y + key_dy // 2
        if ph["pre"]:
            small_row(ph["pre"], pre_y, lead_size)
        if ph["key"]:
            raw = [w["w"] for w in ph["key"]]
            disp = key_text(raw)
            # chữ hiện ra theo từ nói: chia đều mốc giờ các từ gốc cho các chữ hiển thị
            times = [w["s"] for w in ph["key"]]
            xs, size = lay.row(disp, KEY_FONT, KEY_FILE, key_size, 980)
            for j, ((x0, w), tk) in enumerate(zip(xs, disp)):
                ti = times[min(len(times) - 1, int(j * len(times) / max(1, len(disp))))]
                _key_word(ev, lay, max(s0, ti), e, x0 + w / 2, x0, w, y + key_dy, size, tk,
                          ph["hot"] or bool(re.search(r"\d", tk)), bar_h, bar_dy)
        if ph["post"]:
            small_row(ph["post"], y + key_dy + post_dy, post_size)


def watermark_events(ev, cfg, W, duration, ass_color, ass_time, ass_escape):
    wm = cfg.get("watermark") or {}
    txt = (wm.get("text") or "").strip()
    if not wm.get("enabled") or not txt:
        return
    a = max(0, min(255, int(round((1 - float(wm.get("opacity", 0.75))) * 255))))
    ev(f"Dialogue: 0,{ass_time(0)},{ass_time(duration)},Sub,,0,0,0,,{{\\an5\\pos({W // 2},{int(wm.get('y', 1460))})"
       f"\\fn{wm.get('font', KEY_FONT)}\\fs{int(wm.get('size', 46))}\\c{ass_color(wm.get('color', RED))}"
       f"\\alpha&H{a:02X}&\\bord0\\shad2\\4a&HA0&}}{ass_escape(txt.upper())}")
