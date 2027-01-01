"""Kiểu chữ "Hiếu Thích Nhà" (làm theo 28 video mẫu CTV Hiếu, 01/12–29/12/2026, bám các bản mới nhất).

  - Khối tiêu đề ~5 giây đầu: TÊN ĐƯỜNG – QUẬN (vàng) / 5 x 7.5 - hẻm xe hơi (nghiêng trắng) / 4.x Ty (vàng)
  - Chữ nhấn theo lời nói: dòng dẫn nhỏ nghiêng trắng + 1–3 dòng TỪ KHOÁ to (vàng: số, giá, điểm mạnh;
    trắng: địa danh, công năng) + dòng nhỏ phía sau. Từng từ hiện ra (mờ -> rõ) đúng lúc nói, cả cụm mờ dần rồi tắt.
  - Lời thừa ("đó", "anh chị", "nha"...) không lên chữ, giống mẫu.
  - Cả khối chữ canh giữa ở x = 475, rộng tối đa 690: chừa cột nút bên phải của TikTok.
  - Người nói đứng gần máy thì khối chữ tự dời lên, không đủ chỗ thì dời xuống ngực, không đè mặt.

Âm thanh theo mẫu: "gia" (chuông tiền lúc nói giá), "so" (sổ hồng / xem nhà), "ten" (chuông nhỏ lúc xưng tên).
"""
import math
import re

import tukhoa
from tukhoa import _key

KEY = ("Montserrat HTN Black", "MontserratHTN-Black.ttf")
KEYW = ("Montserrat HTN ExtraBold", "MontserratHTN-ExtraBold.ttf")      # từ khoá trắng: mảnh hơn 1 nấc
LEAD = ("Montserrat HTN Bold Italic", "MontserratHTN-BoldItalic.ttf")
EM = 1.219          # libass: cỡ \fs = ascent + descent của font
CAP = 0.70          # chiều cao chữ hoa / em
YELLOW, WHITE = "#FFFF00", "#FFFFFF"

HOT = ["2 mat tien", "hai mat tien", "sat mat tien", "so hong rieng", "so hong", "nhinh", "hoan cong du", "day du tien ich", "sam uat",
       "sam uat nhat", "dong tien", "full noi that", "noi that cao cap", "xay moi", "nha moi", "o ngay",
       "vo o ngay", "don vao o", "xe hoi", "hem xe hoi", "o to", "hem o to", "thang may", "gap ban",
       "kinh doanh sam uat", "thuong luong", "con thuong luong", "nha goc", "can goc", "hem xe tai", "duong lon"]
COOL = ["mat tien", "trung tam", "quan trung tam", "cac quan trung tam", "rat thuan tien", "thuan tien", "an ninh",
        "yen tinh", "phap ly chuan", "phap ly", "cong chung trong ngay", "cong chung", "cho", "truong hoc", "sieu thi",
        "sieu thi mini", "benh vien", "cong vien", "be tong cot thep", "hoan cong", "cong nhan du", "san thuong",
        "ban cong", "gieng troi", "phong tho", "phong khach", "bep", "noi that", "xem nha thuc te", "xem nha", "xem thuc te", "gap chu thuong luong",
        "nhan thong tin", "gap chu", "nhan em", "nha ga t3", "ga t3", "san bay", "aeon tan phu", "aeon mall", "aeon",
        "sieu thi aeon", "sieu thi nhat", "sieu thi nhat aeon", "sieu thi nhat ban", "luy ban bich", "au co", "nguyen son", "van cao", "vuon lai", "doc lap", "hoa binh",
        "tan ky tan quy", "truong chinh", "cach mang thang tam", "cong hoa", "dam sen", "etown", "kinh doanh",
        "tan phu", "tan binh", "binh tan", "go vap", "quan 6", "quan 11", "quan 10", "rong rai", "thoang mat",
        "kien co", "bai xe", "hang xom", "cua so", "phong ngu tret", "o lien", "vo o lien", "mo spa", "van phong",
        "nha dep", "rat dep", "hem thong", "hem rong", "nha pho", "ket noi", "khu dan cu"]
# Lời thừa: bỏ ở đầu / cuối dòng
FILL1 = {"da", "a", "nha", "nhe", "ne", "do", "thi", "ma", "va", "roi", "luon", "ha", "nghe", "ah", "u", "uh", "um", "vay",
         "oi", "nua", "thoi", "nay", "day", "cung", "nhu", "la", "de", "voi", "nhi", "o", "cua", "co", "nao", "minh"}
FILL2 = {("anh", "chi"), ("cung", "nhu"), ("nhu", "la"), ("tat", "ca"), ("cam", "on"), ("hay", "la"), ("cua", "minh"),
         ("gia", "chi"), ("cac", "anh")}
# Ý đi liền sau từ khoá: viết nhỏ ngay dưới thay vì mở khối mới ("4.2 TỶ / còn thương lượng")
TAILS = {"gia": {"con thuong luong", "thuong luong"}, "so": {"cong chung", "cong chung trong ngay", "gap chu",
         "gap chu thuong luong", "hoan cong", "hoan cong du"}}
ROWPRE = {"duong", "quan", "cho", "ra", "ngang", "dai", "sau", "hem"}      # chữ được đi cùng từ khoá ở dòng to thứ 2, 3
KEEP_TAIL = {"co", "de", "o", "voi", "cua"}      # "kết cấu là", "đặc biệt là có": giữ ở dòng dẫn


def _fill(w):
    return w["k"] in FILL1 and w["w"].lower() != "nhà"


def _strip(ws, tail):
    ws = list(ws)
    while ws:
        if len(ws) > 1 and (ws[0]["k"], ws[1]["k"]) in FILL2:
            ws = ws[2:]
        elif _fill(ws[0]):
            ws = ws[1:]
        else:
            break
    while ws:
        if len(ws) > 1 and (ws[-2]["k"], ws[-1]["k"]) in FILL2:
            ws = ws[:-2]
        elif [w["k"] for w in ws[-2:]] == ["em", "la"]:
            break
        elif _fill(ws[-1]) and (tail or ws[-1]["k"] not in KEEP_TAIL):
            ws = ws[:-1]
        else:
            break
    return ws


def _num(tok):
    """Chữ số viết liền kiểu Whisper: 7m5 / 7m50 -> 7.5M, 38m2 -> 38M²."""
    t = tok.lower().replace(",", ".")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)m(?:2|²)", t)
    if m:
        return m.group(1) + "M²"
    m = re.fullmatch(r"(\d+)m(\d{1,2})", t)
    if m:
        return f"{m.group(1)}.{m.group(2).rstrip('0') or '0'}M".replace(".0M", "M")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)m", t)
    return m.group(1) + "M" if m else tok


def key_text(tokens):
    """4 đồng 2 / 4 tỷ 2 -> 4.2 TỶ; 4 đồng rưỡi -> 4.5 TỶ; 5 mét -> 5M; 38 mét vuông -> 38M²."""
    s = " ".join(_num(t) for t in tokens)
    s = re.sub(r"\b(\d+)\s+(?:đồng|tỷ|tỉ)\s+(\d{1,3})\b(?!\s*(?:m\b|M|mét|phòng|tầng|lầu|x\b))", r"\1.\2 tỷ", s, flags=re.I)
    s = re.sub(r"\b(\d+)\s+(?:đồng|tỷ|tỉ)\s+rưỡi", r"\1.5 tỷ", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s+(?:đồng|tỉ)\b", r"\1 tỷ", s, flags=re.I)
    s = re.sub(r"(\d)\s*(?:mét|m)\s*(?:vuông|2)\b", r"\1M²", s, flags=re.I)
    s = re.sub(r"(\d)\s*mét\b", r"\1M", s, flags=re.I)
    s = re.sub(r"\b(?:nhân|x)\b", "x", s, flags=re.I)
    s = re.sub(r"triệu (?:1|một)? ?(M²|tháng)", r"triệu/\1", s, flags=re.I)
    s = re.sub(r"(\.\d+?)0+ tỷ", r"\1 tỷ", s)
    s = re.sub(r"^(ngang|dài|sâu) (\d+(?:\.\d+)?)$", r"\1 \2M", s, flags=re.I)
    s = re.sub(r"(\d)\s*-\s*(\d)", r"\1 - \2", s)
    s = re.sub(r"(\d) \.(\d)", r"\1.\2", s)
    return ["x" if t == "x" else t.upper() for t in s.split()]


# Cặp chữ không tách rời khi cắt bớt dòng dẫn ("quan tâm căn", "diện tích là")
PAIRS = {("quan", "tam"), ("di", "chuyen"), ("dien", "tich"), ("vi", "tri"), ("ket", "cau"), ("ban", "kinh"),
         ("xung", "quanh"), ("sang", "ten"), ("dac", "biet"), ("yeu", "cau"), ("chu", "dang"), ("nha", "nam"),
         ("chua", "toi"), ("vai", "buoc"), ("mat", "tien"), ("nha", "minh"), ("can", "nha"), ("cach", "nga")}
# Từ khoá dễ trùng khi bỏ dấu ("cho", "nhà mọi", "nói thật"): phải đúng dấu mới tính
DAU = {"cho": "chợ", "nha moi": "nhà mới", "xay moi": "xây mới", "noi that": "nội thất", "bep": "bếp", "o to": "ô tô"}
WORDNUM = {"mot": ("1", ("một",)), "hai": ("2", ("hai",)), "ba": ("3", ("ba",)), "bon": ("4", ("bốn",)),
           "nam": ("5", ("năm",)), "sau": ("6", ("sáu",)), "bay": ("7", ("bảy",)), "tam": ("8", ("tám",))}
DROP2 = {("ca", "nha"), ("phai", "noi"), ("noi", "chung"), ("voi", "gia"), ("chi", "co"), ("anh", "chi"), ("cua", "minh"), ("cac", "ban")}
# đơn vị đi liền sau số; đơn vị "đóng" thì số kế tiếp là ý mới, xuống dòng to khác
UNIT = {"ty", "dong", "trieu", "m", "met", "m2", "vuong", "tang", "lau", "tret", "lung", "x", "ruoi", "phut", "km",
        "cay", "can", "phong", "ngu", "nha", "ve", "sinh", "pn", "wc", "thang", "nhan", "nam"}
NEED = {"phong": {"ngu"}, "ve": {"sinh"}, "nha": {"ve"}, "x": None, "nhan": None}


def _clean(words):
    """Bỏ tiếng đệm giữa câu ("anh chị", "nha", "của mình") và chữ lặp vì nói vấp."""
    ws, out, i = tukhoa._norm_words(words, {}), [], 0
    while i < len(ws):
        w = ws[i]
        two = (w["k"], ws[i + 1]["k"]) if i + 1 < len(ws) else None
        n = 2 if two in DROP2 else 0
        if w["w"].lower() in ("nha", "nhé", "nè", "ạ", "á", "dạ", "ờ", "ừ", "à", "ha", "hen", "nghen") or \
                (w["w"].lower() == "nghe" and two and two[1] == "anh"):
            n = 1
        if n:
            if out:
                if ws[i]["s"] - out[-1]["e"] < 0.3 and two in (("voi", "gia"), ("chi", "co")):
                    out[-1]["e"] = ws[i + n - 1]["e"]
                out[-1]["brk"] = out[-1]["brk"] or ws[i + n - 1]["brk"]
            i += n
            continue
        if two and w["k"] in WORDNUM and w["w"].lower() in WORDNUM[w["k"]][1] and (
                two[1] in ("phong", "tret", "lau", "tang", "ty", "phut", "mat", "lung")
                or (two[1] == "nha" and i + 2 < len(ws) and ws[i + 2]["k"] == "ve")):
            w["w"] = w["k"] = WORDNUM[w["k"]][0]
        if w["w"].lower() == "sau" and two and re.fullmatch(r"\d[\d.,m]*", two[1]) and any(
                q["k"] == "ngang" for q in out[-5:]):
            w["w"] = "sâu"
        if w["k"] == "vo" and out and out[-1]["k"] == "sau":
            i += 1                                     # "sâu vô 11 mét" -> "sâu 11 mét"
            continue
        if w["w"].lower() in ("nhỉ", "nhỉn", "nhĩnh", "nhịn", "nhịnh") and two and re.match(r"\d", two[1]):
            w["w"], w["k"] = "nhỉnh", "nhinh"
        if out and out[-1]["k"] == w["k"] and w["s"] - out[-1]["e"] < 1.2:
            out[-1].update(e=w["e"], brk=w["brk"])
        else:
            out.append(w)
        i += 1
    return out


def _num_span(ws, i):
    if not re.search(r"\d", ws[i]["k"]):
        return None
    j = i + 1
    while j < len(ws) and j - i < 8:
        k, nx = ws[j]["k"], ws[j + 1]["k"] if j + 1 < len(ws) else ""
        if ws[j]["s"] - ws[j - 1]["e"] > 0.45:
            break
        if re.search(r"\d", k):
            before = ws[j - 1]["k"]
            if before in ("ngu", "sinh", "pn", "wc", "m2", "vuong", "phut", "can", "thang"):
                break                                  # "2 phòng ngủ | 2 vệ sinh"
            if re.search(r"\d", before) and ws[j]["w"][:1] != "-":
                break                                  # "sâu 10 | 40m2"
            if before in ("ty", "dong") and (nx in UNIT - {"ty"} or not re.fullmatch(r"\d{1,2}|\d[1-9]0|\d{2}5", k)):
                break                                  # "4 tỷ | 38 mét vuông"
            if nx == "phong" and before in ("lung", "lau", "tret", "tang"):
                break                                  # "1 trệt 2 lầu | 4 phòng ngủ"
            if before in ("tang", "lau") and nx not in UNIT:
                break                                  # "5 tầng | 1 giếng trời"
            if before in ("m", "met") and not re.fullmatch(r"\d{1,2}", k):
                break
        elif k not in UNIT:
            break
        elif k in NEED and not (nx in NEED[k] if NEED[k] else re.search(r"\d", nx)):
            break
        elif k == "can" and not (i and ws[i - 1]["k"] == "cach"):
            break
        elif k == "nam" and ws[j - 1]["k"] != "trieu":
            break
        j += 1
    return j


def _spans(ws, hot, cool):
    pats = sorted([(p, True) for p in hot] + [(p, False) for p in cool], key=lambda p: (-len(p[0]), not p[1]))
    out, i = [], 0
    while i < len(ws):
        hit = next(((len(p), h) for p, h in pats if tuple(w["k"] for w in ws[i:i + len(p)]) == p
                    and all(ws[q]["s"] - ws[q - 1]["e"] < 0.5 for q in range(i + 1, min(len(ws), i + len(p))))), None)
        j = _num_span(ws, i)
        if j and not (hit and hit[0] >= j - i):
            if j - i == 1 and not re.search(r"m", ws[i]["k"]) and not (i and ws[i - 1]["k"] in ("ngang", "dai", "sau")):
                i += 1                                 # số trơ trọi: không làm chữ to
                continue
            a = i
            if i and ws[i - 1]["k"] in ("ngang", "dai", "nhinh", "hem", "sau") and (not out or out[-1][1] <= i - 1) \
                    and ws[i]["s"] - ws[i - 1]["e"] < 0.45:
                a = i - 1
            out.append((a, j, True))
            i = j
        elif hit:
            said = " ".join(w["w"].lower() for w in ws[i:i + hit[0]])
            if DAU.get(" ".join(w["k"] for w in ws[i:i + hit[0]]), said) != said:
                i += 1                                 # trùng không dấu nhưng khác nghĩa
                continue
            if hit != (1, True) or ws[i]["k"] != "nhinh":
                out.append((i, i + hit[0], hit[1]))
            i += hit[0]
        else:
            i += 1
    return out


def _phrases(words, cfg, names):
    """[{pre, key, post, hot}]: tối đa 4 chữ dẫn + từ khoá + 4 chữ sau; ngắt ở dấu câu / chỗ nghỉ."""
    sub = cfg.get("subtitles", {})
    ws = _clean(words)
    brand = _key_words(sub.get("brand", ""))
    hot = {tuple(x.split()) for x in HOT} | ({tuple(brand), tuple(brand[:2])} if len(brand) > 1 else set())
    sp = _spans(ws, hot, _cool(names, sub))
    inside = {q for a, b, _ in sp for q in range(a + 1, b)}
    gap, npre, npost = float(sub.get("gap", 0.45)), int(sub.get("max_pre", 4)), int(sub.get("max_post", 4))
    cuts = [0] + [i for i in range(1, len(ws)) if i not in inside
                  and (ws[i]["s"] - ws[i - 1]["e"] > gap or ws[i - 1]["brk"])] + [len(ws)]
    out = []

    def plain(seg):
        if len(seg) <= 6:
            out.append({"pre": seg, "key": [], "post": [], "hot": False})
            return
        out.append({"pre": seg[:5], "key": [], "post": [], "hot": False})
        plain(seg[5:])

    for ca, cb in zip(cuts, cuts[1:]):
        inn = [s for s in sp if ca <= s[0] < cb]
        idx = ca
        for n, (a, b, h) in enumerate(inn):
            pre = _strip(ws[idx:a], False)
            if len(pre) > npre:
                c = len(pre) - npre
                if (pre[c - 1]["k"], pre[c]["k"]) in PAIRS:
                    c -= 1
                pre = _strip(pre[c:], False)
            last = n + 1 == len(inn)
            stop = cb if last else inn[n + 1][0]
            post = ws[b:stop] if last and stop - b <= npost else []
            out.append({"pre": pre, "key": ws[a:b], "post": post, "hot": h})
            idx = b + len(post)
        if idx < cb and (not inn or cb - idx > npost):
            plain(ws[idx:cb])
    return out, brand


def _key_words(s):
    return [_key(x) for x in (s or "").split() if _key(x)]


def _is_price(ks):
    t = " ".join(ks)
    return bool(re.search(r"\d", t) and re.search(r"\b(ty|dong)\b", t) and "dong tien" not in t)


def plan(words, cfg, names=()):
    """Các cụm chữ: [{"rows": [(loại, [(chữ, giờ)], vàng?)], "t0", "t1", "tag"}]. Loại: lead | key | post."""
    sub = cfg.get("subtitles", {})
    phs, brand = _phrases(words, cfg, names)
    max_key = int(sub.get("max_rows", 3))
    out = []
    for p in phs:
        key = p["key"]
        ks = [w["k"] for w in key]
        pre, post = _strip(p["pre"], False), _strip(p["post"], True)
        if not key:
            ws = _strip(p["pre"], True)
            if len(ws) >= 3:
                out.append({"rows": [("lead", _tok(ws), False)], "t0": ws[0]["s"], "t1": ws[-1]["e"], "tag": "",
                            "nk": 0})
            continue
        txt = key_text([w["w"] for w in key])
        times = [w["s"] for w in key]
        kt = [(t, times[min(len(times) - 1, int(j * len(times) / max(1, len(txt))))]) for j, t in enumerate(txt)]
        if brand and ks == brand[:2] and len(kt) == 2:   # Whisper hụt chữ cuối của tên
            kt += [(t.upper(), kt[-1][1] + 0.2) for t in str(sub.get("brand", "")).split()[2:]]
        tag = ""
        if _is_price(ks):
            tag = "gia"
        elif brand and ks == brand[:max(2, len(ks))]:
            tag = "ten"
        elif ks[:2] in (["so", "hong"], ["xem", "nha"]):
            tag = "so"
        first = (pre or key)[0]["s"]
        prev = out[-1] if out else None
        if (prev and prev["tag"] in TAILS and " ".join(ks) in TAILS[prev["tag"]] and first - prev["t1"] < 1.3
                and prev["rows"][-1][0] == "key"):
            prev["rows"].append(("post", _tok(pre + key + post), False))
            prev["t1"] = (post or key)[-1]["e"]
            continue
        # gộp cụm liền nhau thành 1 khối 2–3 dòng to ("NGANG 5M / SÂU 7.5M", "2 PHÒNG NGỦ / 2 VỆ SINH", chuỗi địa danh)
        if (prev and prev["nk"] and prev["nk"] < max_key and first - prev["t1"] < 0.75 and len(pre) <= 1
                and prev["rows"][-1][0] == "key" and not tag and not prev["tag"]
                and p["hot"] == prev["hot"] and prev["t1"] - prev["t0"] < 4.5):
            if kt and [t for t, _ in kt] == [t for t, _ in prev["rows"][-1][1]]:
                prev["t1"] = key[-1]["e"]
                continue
            pre = [w for w in pre if w["k"] in ROWPRE]
            prev["rows"].append(("key", _tok(pre, True) + kt, p["hot"]))
            prev["nk"] += 1
            prev["t1"] = (post or key)[-1]["e"]
            if post:
                prev["rows"].append(("post", _tok(post), False))
            continue
        rows = [("lead", _tok(pre), False)] if pre else []
        rows.append(("key", kt, p["hot"]))
        if post:
            rows.append(("post", _tok(post), False))
        out.append({"rows": rows, "t0": first, "t1": (post or key)[-1]["e"], "tag": tag, "nk": 1, "hot": p["hot"],
                    "tk": key[0]["s"]})
    for g in out:                        # khối nhiều dòng toàn số: dòng trên trắng, dòng cuối vàng
        ki = [i for i, r in enumerate(g["rows"]) if r[0] == "key"]
        if len(ki) > 1 and g["hot"]:
            for i in ki[:-1]:
                g["rows"][i] = ("key", g["rows"][i][1], False)
    # chữ nhỏ không có từ khoá mà ngay sau đó là khối khác: bỏ nếu quá ngắn để đọc
    res = []
    for i, g in enumerate(out):
        nx = out[i + 1]["t0"] if i + 1 < len(out) else 1e9
        if g["nk"] == 0 and nx - g["t0"] < 0.7:
            continue
        res.append(g)
    return res


def _cool(names, sub):
    s = {tuple(x.split()) for x in COOL}
    for n in list(names or []) + list(sub.get("keywords") or []):
        n = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", str(n), flags=re.I)
        k = tuple(_key_words(n))
        if k and not all(x.isdigit() for x in k):
            s.add(k)
    return s


def _tok(ws, up=False):
    return [((_num(w["w"]).upper() if up else _num(w["w"])), w["s"]) for w in ws]


def _low(toks):
    """Dòng nhỏ viết thường, giữ tên riêng (chữ hoa giữa câu)."""
    out = []
    for i, (t, s) in enumerate(toks):
        out.append((t[:1].lower() + t[1:] if i == 0 and not t.isupper() else t, s))
    return out


def _don_vi(t, unit):
    """"7.5 TỶ" -> "7.5 ĐỒNG" khi skill ghi subtitles.unit; không ghi thì giữ nguyên."""
    if not unit or not re.fullmatch(r"(?:tỷ|tỉ|ty)[.,!]?", t, re.I):
        return t
    return unit.upper() if t[:2].isupper() else unit.capitalize() if t[:1].isupper() else unit.lower()


def _gia_tat(words, highlights):
    """Người nói nói tắt giá ("chỉ 7.8 thôi", "7 đồng 8" mà máy nghe "708"): thêm đơn vị để lên chữ nhấn."""
    p = next((h for h in highlights if h["kind"] == "price" and h.get("value")), None)
    a, _, b = f"{float(p['value']):.3f}".rstrip("0").partition(".") if p else ("", "", "")
    if not b:
        return words
    out = []
    for i, w in enumerate(words):
        t = w["w"].strip().rstrip(".,!?").replace(",", ".")
        nx = _key(words[i + 1]["w"]) if i + 1 < len(words) else ""
        if t in (f"{a}.{b}", f"{a}0{b}") and nx not in UNIT - {"nha", "can", "phong"}:
            g = (w["s"] + w["e"]) / 2
            out += [dict(w, w=f"{a}.{b}", e=g), dict(w, w="đồng" + w["w"].strip()[len(t):], s=g)]
        else:
            out.append(w)
    return out


class _Ve:
    def __init__(self, ev, cfg, text_w, col, tm, esc):
        self.ev, self.cfg, self.tw, self.col, self.tm, self.esc = ev, cfg, text_w, col, tm, esc
        s = cfg.get("subtitles", {})
        self.cx, self.mw = float(s.get("x", 475)), float(s.get("max_w", 690))

    def fit(self, text, font, em, max_w=None):
        w = self.tw(self.cfg, (font[1], font[0]), 1000, text) / 1000.0 * EM      # bề rộng / em
        return min(em, (max_w or self.mw) / max(w, 0.01))

    def row(self, toks, font, em, y, color, t1, t_in=0.18, t_out=0.22):
        """Vẽ 1 dòng, tâm chữ hoa ở y, từng từ hiện (mờ -> rõ) lúc nói."""
        fs = em * EM
        w = lambda s: self.tw(self.cfg, (font[1], font[0]), 1000, s) / 1000.0 * fs  # noqa: E731
        total = w(" ".join(t for t, _ in toks))
        x = self.cx - total / 2
        # \an4 canh giữa theo ascent/descent: tâm chữ hoa nằm cao hơn tâm dòng (0.968 - 0.35) - 1.219/2 = 0.0085 em
        yy = y - 0.0085 * em
        sofar = ""
        out = int(t_out * 1000)
        for t, s in toks:
            x0 = x + w(sofar) if sofar else x
            sofar += t + " "
            s = min(s, t1 - 0.12)
            dur = int((t1 - s) * 1000)
            o = min(out, dur // 2)
            i_ = min(int(t_in * 1000), max(1, dur - o))
            bl = max(3, int(em * 0.10))
            self.ev(f"Dialogue: 5,{self.tm(s)},{self.tm(t1)},Sub,,0,0,0,,{{\\an4\\pos({x0:.1f},{yy:.1f})\\fn{font[0]}"
                    f"\\fs{fs:.1f}\\c{self.col(color)}\\3c&H000000&\\3a&H58&\\4c&H000000&\\4a&H50&"
                    f"\\bord{max(1.0, em * 0.016):.1f}\\shad{max(1.5, em * 0.03):.1f}"
                    f"\\blur{bl}\\t(0,{i_},\\blur0.8)\\t({dur - o},{dur},\\blur{bl})\\fad({i_},{o})}}{self.esc(t)}")


def _first(hs, kind, ok=lambda h: True):
    return next((h for h in hs if h["kind"] == kind and ok(h)), None)


_QUAN = ("Tân Phú|Tân Bình|Bình Tân|Bình Thạnh|Gò Vấp|Phú Nhuận|Thủ Đức|Bình Chánh|Hóc Môn|Nhà Bè|Củ Chi|Cần Giờ").split("|")
_DI_XA = re.compile(r"\b(di chuyển|đi|về|qua|sang|bằng|gần|như là|các quận|đến|kết nối)\b", re.I)


def _dia_chi(highlights, facts=None, words=()):
    """(đường, quận) của chính căn nhà. Tin đăng là chuẩn; không có tin đăng thì chỉ lấy theo lời nói khi
    đó không phải nơi "di chuyển về..." ("các quận trung tâm như là quận Tân Bình" không phải quận của nhà)."""
    facts = facts or {}

    def truoc(t):
        return " ".join(w["w"] for w in words if t - 2.2 <= w["s"] < t - 0.01)

    def duong_ok(h):
        x = re.sub(r"^(Đường|Phố)\s+", "", h["text"], flags=re.I)
        if re.match(r"\d+([.,]\d+)?\s*m", x) or (x[:1].islower() and not re.search(r"\d", x)):
            return False        # "Đường 16m", "Đường độc đạo": không phải tên đường
        return bool(facts.get("street")) or not _DI_XA.search(truoc(h["t"]))
    st = _first(highlights, "street", duong_ok)
    dis = _first(highlights, "district", lambda h: not h["text"].lower().startswith("phường")
                 and (facts.get("district") or not _DI_XA.search(truoc(h["t"]))))
    if not dis:
        cau = " ".join(re.sub(r"[,.!?]+$", "", w["w"]) for w in words)
        m = re.search(r"(?:trung tâm|ngay tại|nằm ngay|tại|ở) (?:quận )?(" + "|".join(_QUAN) + r")\b", cau, re.I)
        if m and not _DI_XA.search(cau[max(0, m.start() - 12):m.start()]):
            t = next(q for q in _QUAN if q.lower() == m.group(1).lower())
            pre = "Huyện" if t in ("Bình Chánh", "Hóc Môn", "Nhà Bè", "Củ Chi", "Cần Giờ") else "TP" if t == "Thủ Đức" else "Quận"
            dis = {"kind": "district", "t": 0.0, "text": f"{pre} {t}"}
    return st, dis


def title_lines(highlights, tit, facts=None, words=()):
    if tit.get("lines"):
        return (list(tit["lines"]) + ["", "", ""])[:3]

    def bare(x):
        y = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", x or "", flags=re.I)
        return x if (re.search(r"\d", y) or len(y) <= 3) else y
    st, dis = _dia_chi(highlights, facts, words)
    l1 = " – ".join(bare(h["text"]) for h in (st, dis) if h).upper()
    parts = []
    d = _first(highlights, "dims")
    if d:
        parts.append(re.sub(r"\s*x\s*", " x ", d["text"].replace("m", "")).strip())
    s = _first(highlights, "strong")
    fl = _first(highlights, "floors")
    if s:
        t = (s.get("loai") or s["text"]).strip()
        parts.append(t[:1].lower() + t[1:].lower())
    elif fl:
        parts.append(f"{fl.get('value') or fl['text'].split()[0]} tầng")
    l3, p = "", _first(highlights, "price")
    if p and p.get("value"):
        v = float(p["value"])
        dv = tit.get("unit", "Ty")
        l3 = f"{int(math.floor(v))}.x {dv}" if v - math.floor(v) >= 0.05 else f"{int(v)} {dv}"
        if tit.get("exact_price"):
            l3 = f"{v:.2f}".rstrip("0").rstrip(".") + f" {dv}"
    return [l1, " - ".join(parts), l3]


def events(ev, words, highlights, cfg, duration, form_t, info, names, ass_color, ass_time, ass_escape, text_w):
    """Vẽ tiêu đề + chữ nhấn. Trả về giờ tắt tiêu đề."""
    sub, tit = cfg["subtitles"], cfg["title"]
    v = _Ve(ev, cfg, text_w, ass_color, ass_time, ass_escape)
    st = cfg.get("_htn") or {}
    lines = title_lines(highlights, tit, cfg.get("_facts"), words) if tit.get("enabled") else ["", "", ""]
    title_end = 0.0
    if any(lines):
        title_end = min(float(tit.get("duration", 4.8)), duration - 0.5)
        ys, ems = tit.get("y") or [250, 292, 345], tit.get("sizes") or [42, 35, 64]
        for i, t in enumerate(lines):
            if t:
                f = LEAD if i == 1 else KEY
                em = v.fit(t, f, float(ems[i]), 640)
                v.row([(t, 0.0)], f, em, ys[i], WHITE if i == 1 else YELLOW, title_end, 0.12, 0.25)
        info["title"].append(0.0)
    end = form_t if form_t is not None and not sub.get("through_form") else duration
    unit = sub.get("unit", "")
    groups = [g for g in plan([w for w in (_gia_tat(words, highlights) if unit else words) if w["s"] < end - 0.05], cfg, names)]
    if unit:
        for g in groups:
            g["rows"] = [(k, [(_don_vi(t, unit), x) for t, x in toks], hot) for k, toks, hot in g["rows"]]
    key_em, lead_em = float(sub.get("key_size", 118)), float(sub.get("lead_size", 58))
    gap, hold = float(sub.get("row_gap", 26)), float(sub.get("hold", 0.7))
    sfx = info.setdefault("sfx", {})
    for i, g in enumerate(groups):
        t1 = g["t1"] + hold
        if i + 1 < len(groups):
            t1 = min(t1, groups[i + 1]["t0"] - 0.02)
        t1 = min(max(t1, g["t0"] + 0.35), end - 0.02)
        rows = []
        for kind, toks, hot in g["rows"]:
            if kind != "key":
                toks = _low(toks)
            txt = " ".join(t for t, _ in toks)
            f = (KEY if hot else KEYW) if kind == "key" else LEAD
            em = v.fit(txt, f, key_em if kind == "key" else lead_em * (0.92 if kind == "post" else 1.0))
            if kind == "key" and g["nk"] > 1:
                em = min(em, key_em * 0.80)
            rows.append((toks, f, em, YELLOW if hot and kind == "key" else WHITE))
        hs = [r[2] * CAP for r in rows]
        gs = [gap * (1.4 if a[1] is not LEAD and b[1] is not LEAD else 1.0) for a, b in zip(rows, rows[1:])] + [0.0]
        H = sum(hs) + sum(gs)
        in_title = g["t0"] < title_end
        lo = float(sub.get("y_min_title", 416)) if in_title else float(sub.get("y_min", 250))
        top = max(lo, float(sub.get("y", 535)) - H / 2)
        face = st.get(i)
        if face:
            f0, f1 = face
            if top + H > f0 - 24:
                top = f0 - 24 - H if f0 - 24 - H >= lo else max(lo, f1 + 50)
                top = min(top, float(sub.get("y_max", 1330)) - H)
        y = top
        for (toks, f, em, col), h, gp in zip(rows, hs, gs):
            v.row(toks, f, em, y + h / 2, col, t1)
            y += h + gp
        if g["tag"]:
            sfx.setdefault(g["tag"], []).append(max(0.0, g.get("tk", g["t0"])))
        if g["nk"]:
            info["emphasis"].append(g.get("tk", g["t0"]))
    for k, q in (("gia", -1), ("so", 0), ("ten", -1)):       # mẫu chỉ có 2–4 tiếng cho cả video
        if sfx.get(k):
            sfx[k] = [sfx[k][q]]
    info["groups"] = groups
    info["title_end_ms"] = int(title_end * 1000)
    return title_end


def faces(base, words, cfg, names, overlays, form_t, duration, log, highlights=()):
    """Vị trí mặt người nói (đỉnh, cằm) lúc mỗi khối chữ hiện, để khối chữ né mặt. Lúc đang chiếu B-roll thì bỏ qua."""
    import subprocess
    import cv2
    import numpy as np
    import extras
    sub = cfg["subtitles"]
    end = form_t if form_t is not None and not sub.get("through_form") else duration
    det = cv2.FaceDetectorYN.create(extras.YUNET, "", (540, 960), 0.6)
    out, moved = {}, 0
    if sub.get("unit"):
        words = _gia_tat(words, highlights)
    for i, g in enumerate(plan([w for w in words if w["s"] < end - 0.05], cfg, names)):
        fs = []
        for t in (g["t0"] + 0.1, (g["t0"] + g["t1"]) / 2, g["t1"] + 0.2):
            if t >= duration or any(o[2] <= t <= o[2] + o[3] for o in overlays):
                continue
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", base, "-frames:v", "1", "-vf",
                                  "scale=540:960", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                 capture_output=True).stdout
            if len(raw) != 540 * 960 * 3:
                continue
            _, d = det.detect(np.frombuffer(raw, np.uint8).reshape(960, 540, 3))
            if d is not None and len(d):
                f = max(d, key=lambda r: r[2] * r[3])
                if f[2] > 20:
                    fs.append((2 * float(f[1]) - 0.35 * 2 * float(f[3]), 2 * float(f[1] + f[3])))
        if fs:
            out[i] = (min(a for a, _ in fs), max(b for _, b in fs))
            moved += out[i][0] < 640
    cfg["_htn"] = out
    log(f"Né mặt: dò {len(out)} khối chữ, {moved} khối có mặt ở gần chỗ chữ")


# ===================================================== bảng giá cuối video ====
# Vẽ theo ảnh chụp video của Hiếu (rộng 881 px, khung video bắt đầu từ y = 146), nhân FK ra khung 1080.
FK, FY = 1080 / 881, 146
F_TEN, F_GIA = "BarlowCondensed-BlackItalic.ttf", "Anton-Regular.ttf"
_GOLD = [(0, (222, 122, 8)), (.3, (250, 170, 22)), (.55, (255, 226, 70)), (.8, (255, 246, 160)), (1, (255, 255, 238))]
_TREN = [(14, .6), (40, 1), (75, .2), (150, 1), (165, .95), (230, .4), (300, .05), (400, .05), (480, .6), (540, 1), (580, .75),
         (640, .35), (700, .15), (755, .9), (790, .5)]
_DUOI = [(14, .2), (40, .95), (70, .3), (130, .05), (215, .1), (255, 1), (290, .6), (370, .1), (470, .9), (500, 1), (560, .3),
         (720, .05), (765, .9), (790, .5)]
_RUY = [(914, .3), (945, .62), (965, .5), (982, .26), (1003, .2), (1030, .95), (1036, .9), (1050, .3), (1064, .12),
        (1090, .42), (1103, .6)]
_XANH = [(914, (0, 30, 125)), (922, (4, 50, 175)), (938, (12, 84, 243)), (958, (4, 92, 252)), (975, (4, 70, 218)),
         (1000, (4, 54, 172)), (1030, (6, 42, 138)), (1060, (5, 33, 114)), (1086, (4, 30, 108))]
_RUY_T = [(207, 914), (191, 938), (183.5, 964), (191, 990), (207, 1018), (219, 1042), (219, 1064), (209, 1084), (186, 1102.5)]
_RUY_P = [(251, 914), (229, 934), (219, 960), (227, 984), (245, 1014), (259, 1040), (260, 1060), (250, 1085), (233, 1102.5)]


def _noi(x, stops):
    """Nội suy màu (hoặc số) theo các mốc."""
    import numpy as np
    xs = [s[0] for s in stops]
    if isinstance(stops[0][1], tuple):
        return np.stack([np.interp(x, xs, [s[1][k] for s in stops]) for k in range(3)], -1)
    return np.interp(x, xs, [s[1] for s in stops])


def _khung(k):
    """Khung xanh viền vàng + dải ruy băng. k = số px cho 1 px ảnh mẫu. Trả ảnh RGBA, gốc (8, 893)."""
    import numpy as np
    from PIL import Image
    w, h = int(788 * k), int(216 * k)
    X, Y = np.meshgrid((np.arange(w) + .5) / k + 8, (np.arange(h) + .5) / k + 893)

    def sdf(x0, y0, x1, y1, r):
        qx = np.abs(X - (x0 + x1) / 2) - (x1 - x0) / 2 + r
        qy = np.abs(Y - (y0 + y1) / 2) - (y1 - y0) / 2 + r
        return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    ngoai, trong = sdf(14.5, 899, 790, 1102.5, 46), sdf(25.5, 916, 780, 1085.5, 36)

    def phu(d):
        return np.clip(.5 - d * k, 0, 1)[..., None]
    # viền vàng: sáng tối chạy dọc theo cạnh, mép ngoài và mép trong có gờ sáng
    ty = np.clip((Y - 930) / 140, 0, 1)
    g = _noi(X, _TREN) * (1 - ty) + _noi(X, _DUOI) * ty
    canh = np.clip((np.abs(X - 402) - 358) / 14, 0, 1) * np.clip((96 - np.abs(Y - 1000)) / 30, 0, 1)
    g = g * (1 - canh) + canh * _noi(Y, [(930, .85), (965, .45), (1000, .1), (1035, .15), (1065, .8)])
    vi_tri = np.clip(-ngoai / np.maximum(trong - ngoai, 1e-3), 0, 1)        # 0 mép ngoài, 1 mép trong
    g = np.clip(g + _noi(vi_tri, [(0, .1), (.16, .2), (.26, 0), (.68, 0), (.76, -.3), (.84, -.25), (.9, .5), (1, .6)]), 0, 1)
    vang = _noi(g, _GOLD)
    xanh = _noi(Y, _XANH) * np.clip(.45 + .55 * (-trong) / 9, .45, 1)[..., None]
    img = vang * (1 - phu(trong)) + xanh * phu(trong)
    # ruy băng chữ S, đổ bóng nhẹ xuống nền xanh

    def cong(q, y):
        """Đường cong trơn (Hermite bậc 3) qua các điểm (x, y)."""
        px, py = np.array(q, float).T
        doc = np.gradient(px, py)
        i = np.clip(np.searchsorted(py, y) - 1, 0, len(py) - 2)
        c = py[i + 1] - py[i]
        u = (y - py[i]) / c
        return ((2 * u ** 3 - 3 * u ** 2 + 1) * px[i] + (u ** 3 - 2 * u ** 2 + u) * c * doc[i]
                + (3 * u ** 2 - 2 * u ** 3) * px[i + 1] + (u ** 3 - u ** 2) * c * doc[i + 1])
    yy = np.clip(Y[:, 0], 914, 1102.5)
    tr, ph = (cong(q, yy)[:, None] for q in (_RUY_T, _RUY_P))
    d = np.maximum(np.maximum(tr - X, X - ph) * .86, 914.5 - Y)
    bong = np.clip(1 - d / 7, 0, 1) * .5 * phu(trong)[..., 0]
    img = img * (1 - bong[..., None])
    gr = _noi(Y + (X - 220) * -.35 * np.clip((Y - 1000) / 40, 0, 1), _RUY)
    gr = np.clip(gr + .45 * np.clip(1 - np.abs(d + 1) / 1.1, 0, 1), 0, 1)
    a = phu(d)
    img = img * (1 - a) + _noi(gr, _GOLD) * a
    out = np.concatenate([np.clip(img, 0, 255), phu(ngoai) * 255], -1).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def gia_form(highlights, facts=None, words=()):
    """Số giá trên bảng, không kèm đơn vị: 3.8, 3.58, 4.X (khi chỉ nghe "hơn 4 tỷ"). "" = không biết giá."""
    ps = [h for h in highlights if h["kind"] == "price" and h.get("value")]
    if not ps:
        return ""
    le = [h for h in ps if abs(h["value"] - round(h["value"])) > 1e-6]
    v = float((ps[0] if (facts or {}).get("price") else (le or ps)[-1])["value"])     # câu chốt giá nói sau cùng và rõ nhất
    if abs(v - round(v)) < 1e-6 and not (facts or {}).get("price"):
        cau = " ".join(w["w"] for w in words)
        if re.search(rf"\b(hơn|trên|nhỉnh|nhỉn|nhỉ|nhĩ|nhích) {int(v)} (tỷ|tỉ|đồng)|\b{int(v)} (tỷ|tỉ|đồng) (mấy|hơn)\b", cau, re.I):
            return f"{int(v)}.X"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def bang_gia(gia, ten, quan, font_dirs):
    """Ảnh RGBA của bảng ở cỡ 1080 (rộng ~966 px)."""
    import extras
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
    import numpy as np
    k = FK * 2
    im = _khung(k)

    def xy(x, y):
        return (x - 8) * k, (y - 893) * k

    def lop(fnt, txt, cx, day, cao, rong, ss=""):
        """Mặt nạ chữ: chữ in cao `cao`, chân chữ ở y = day, giữa cx, rộng tối đa `rong` (px ảnh mẫu)."""
        f = extras.find_font(font_dirs, (fnt,))
        em = 400
        ft = ImageFont.truetype(f, em)
        b = ft.getbbox("H", anchor="ls")
        em = em * cao * k / -b[1]
        for _ in range(3):
            ft = ImageFont.truetype(f, int(em))
            q = ft.getbbox(txt, anchor="ls")
            if q[2] - q[0] <= rong * k:
                break
            em *= rong * k / (q[2] - q[0]) * .995
        # chữ bị thu nhỏ thì nâng chân chữ lên cho vẫn nằm giữa dòng
        cap = -ft.getbbox("H", anchor="ls")[1]
        x, y = xy(cx, day)
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).text((x - (q[0] + q[2]) / 2, y - (cao * k - cap) / 2), txt, font=ft, fill=255, anchor="ls")
        return m

    def doi(m, dx, dy):
        return ImageChops.offset(m, int(round(dx * k)), int(round(dy * k)))
    # giá: vàng cam có ánh sáng, viền sáng góc trái trên, bóng đen mềm
    m = lop(F_GIA, gia, 112, 1035.5, 79, 134) if gia else \
        ImageChops.lighter(lop(F_GIA, "LIÊN", 112, 985, 34, 110), lop(F_GIA, "HỆ", 112, 1037, 34, 110))
    b = doi(m, 2, 2.5).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3 * k))
    im.paste((0, 0, 12), (0, 0), b.point(lambda v: min(255, int(v * 1.5))))
    yy = np.arange(im.height) / k + 893
    mau = _noi(yy, [(955, (255, 176, 22)), (990, (253, 172, 18)), (1003, (255, 232, 10)), (1014, (255, 222, 20)),
                    (1026, (253, 178, 30)), (1037, (252, 190, 40))])
    nen = Image.fromarray(np.repeat(mau[:, None, :], im.width, 1).astype(np.uint8), "RGB")
    im.paste(nen, (0, 0), m)
    im.paste((255, 250, 222), (0, 0), ImageChops.subtract(m, doi(m, 1.1, 1.1)))
    # tên đường + quận: trắng, bóng xanh đậm cứng
    dong = [(ten, 998, 47, 480), (quan, 1077, 43, 430)] if ten and quan else [(ten or quan, 1024, 54, 470)]
    for txt, day, cao, rong in dong:
        m = lop(F_TEN, txt, 513 if day < 1030 else 504, day, cao, rong)
        for s in range(1, 9):
            im.paste((8, 20, 74), (0, 0), doi(m, s * .5, s * .5))
        im.paste((250, 252, 255), (0, 0), m)
    return im.resize((int(788 * FK), int(216 * FK)), Image.LANCZOS)


def _mat(base, times):
    """(đỉnh đầu, cằm) của mặt lớn nhất lúc form hiện, hoặc None."""
    import subprocess
    import cv2
    import numpy as np
    import extras
    det = cv2.FaceDetectorYN.create(extras.YUNET, "", (540, 960), 0.6)
    out = []
    for t in times:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", base, "-frames:v", "1", "-vf",
                              "scale=540:960", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
        if len(raw) != 540 * 960 * 3:
            continue
        d = det.detect(np.frombuffer(raw, np.uint8).reshape(960, 540, 3))[1]
        if d is not None and len(d):
            f = max(d, key=lambda r: r[2] * r[3])
            out.append((2 * float(f[1]) - .7 * float(f[3]), 2 * float(f[1] + f[3])))
    return (min(a for a, _ in out), max(b for _, b in out)) if out else None


def make_form(cfg, highlights, path, base, times, log, facts=None, words=()):
    """Bảng giá xanh viền vàng ở câu chào cuối: giá | TÊN ĐƯỜNG / QUẬN. Nằm ngang bụng, né mặt."""
    from PIL import Image
    fc = cfg["form"]
    gia = gia_form(highlights, facts, words)
    st, dis = _dia_chi(highlights, facts, words)
    ten = ""
    if st:
        t = re.sub(r"^(Đường|Phố)\s+", "", st["text"], flags=re.I)
        ten = st["text"] if re.search(r"\d", t) or len(t) <= 3 else t
    ten, quan = ten.upper(), (dis["text"] if dis else "").upper()
    if not ten:
        log("CẢNH BÁO: form cuối không có tên đường. Bỏ ảnh chụp tin đăng vào thư mục căn nhà để form điền đủ")
    if not (ten or quan):
        ten = str(fc.get("name") or "").upper()      # không biết địa chỉ: ghi tên thương hiệu
        if not (ten and gia):
            return False
    im = bang_gia(gia, ten, quan, cfg["_fonts_dirs"])
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    y, cao = float(fc.get("y", 924)), 204 * FK
    try:
        mat = _mat(base, times)
    except Exception as e:  # noqa: BLE001
        mat = None
        log(f"Form cuối: không dò được mặt ({e})")
    if mat and y < mat[1] + 30 and y + cao > mat[0] - 20:
        duoi, tren = mat[1] + 30, mat[0] - 20 - cao
        y = duoi if duoi + cao <= float(fc.get("y_max", 1440)) else max(float(fc.get("y_min", 240)), tren)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(im, (int(8 * FK), int(y - 6 * FK)))
    out.save(path)
    log(f"Form cuối: {gia or 'liên hệ'} | {ten} | {quan} ở y = {int(y)}")
    return True
