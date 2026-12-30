"""Câu hook tò mò cho dòng giữa tiêu đề (kiểu "HẺM BA GÁC: ĐÁNG KHÔNG?"), ghép theo mẫu, miễn phí.

Nguyên tắc (bộ EVA Di duyệt):
- chỉ dựa vào điều CÓ THẬT: tin đăng trong Drive + lời người review nói; không chê bai, không gây hoảng
- dạng câu hỏi / so sánh để người xem tò mò; giá chỉ ghi "nhỉnh X Ty" (làm tròn xuống), không ghi giá thật
- ngắn (<= 28 ký tự) để vừa 1 dòng chữ to
- nhiều mẫu cho cùng 1 ý, chọn xoay vòng theo căn nhà để các video không lặp 1 câu

skill.json: "title": {"hook_mode": "auto"} (mặc định "strong" = giữ cách cũ: điểm mạnh trong tin đăng).
Có thể thêm mẫu riêng: "title": {"hook_templates": {"alley_small": ["..."], ...}}.
"""
import hashlib
import math
import re
import unicodedata

MAX_LEN = 28

# Mỗi ý: (tên, danh sách mẫu). {n} số mét, {p} giá nhỉnh, {q} quận giáp, {a} m², {st} tên đường,
# {d} quận của căn, {b} nở hậu, {lm} tiện ích kế bên, {w} đường vào (m)
TEMPLATES = {
    "alley_small": [
        "HẺM BA GÁC: ĐÁNG KHÔNG?",
        "HẺM BA GÁC MÀ GIÁ NÀY?",
        "HẺM BA GÁC: CÓ NÊN MUA?",
        "ĐƯỜNG VÀO {w}m: CÓ ĐÁNG?",
    ],
    "near_front": [
        "CÁCH MẶT TIỀN {n}m: MUA KHÔNG?",
        "{n}m RA MẶT TIỀN, GIÁ NÀY?",
        "SÁT MẶT TIỀN MÀ NHỈNH {p} TY?",
        "SÁT {st}: CÓ ĐÁNG?",
    ],
    "near_car": [
        "{n}m RA HẺM Ô TÔ: ĐÁNG KHÔNG?",
        "CÁCH HẺM Ô TÔ {n}m, MUA KHÔNG?",
    ],
    "car_alley": [
        "HẺM Ô TÔ MÀ NHỈNH {p} TY?",
        "Ô TÔ VÀO NHÀ, GIÁ NÀY?",
        "HẺM XE HƠI: GIÁ THẬT KHÔNG?",
    ],
    "truck_alley": [
        "HẺM XE TẢI MÀ NHỈNH {p} TY?",
        "XE TẢI TỚI CỬA, GIÁ NÀY?",
    ],
    "front": [
        "MẶT TIỀN MÀ NHỈNH {p} TY?",
        "MẶT TIỀN {st}: GIÁ NÀY?",
        "MẶT TIỀN GIÁ NÀY CÒN KHÔNG?",
    ],
    "corner": [
        "CĂN GÓC MÀ NHỈNH {p} TY?",
        "CĂN GÓC 2 MẶT THOÁNG: ĐÁNG?",
        "CĂN GÓC: CÓ NÊN XUỐNG TIỀN?",
    ],
    "border": [
        "GIÁP {q} MÀ NHỈNH {p} TY?",
        "SÁT {q}, GIÁ NÀY ĐƯỢC KHÔNG?",
        "GIÁP {q}: CÓ NÊN MUA?",
    ],
    "area_price": [
        "{a}m² CHỈ NHỈNH {p} TY?",
        "{a}m² GIÁ NÀY THẬT KHÔNG?",
    ],
    "back": [
        "NỞ HẬU {b}m: ĐÁNG KHÔNG?",
        "NHÀ NỞ HẬU, GIÁ NÀY?",
    ],
    "landmark": [
        "{lm}: GIÁ BAO NHIÊU?",
        "{lm}, MUA KHÔNG?",
    ],
    "building": [
        "NHÀ ĐANG XÂY: NÊN MUA?",
        "MUA NHÀ ĐANG XÂY: LỜI GÌ?",
        "XEM TẬN MẮT CỐT THÉP?",
    ],
    "cashflow": [
        "NHÀ DÒNG TIỀN: ĐÁNG KHÔNG?",
        "VỪA Ở VỪA THU TIỀN?",
    ],
    "district": [
        "{d} CÒN CĂN GIÁ NÀY?",
        "NHỈNH {p} TY Ở {d}?",
    ],
    "price": [
        "NHỈNH {p} TY MUA ĐƯỢC GÌ?",
        "CHỈ NHỈNH {p} TY: THẬT KHÔNG?",
    ],
}

# ý mạnh hơn đứng trước (được ưu tiên khi xoay vòng: ý mạnh có nhiều "vé" hơn)
WEIGHT = {"alley_small": 3, "near_front": 3, "near_car": 2, "front": 3, "corner": 3, "truck_alley": 3,
          "car_alley": 2, "border": 2, "building": 4, "landmark": 3, "area_price": 1, "back": 1, "cashflow": 2,
          "district": 1, "price": 1}


def _ascii(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")


def _fmt(v):
    return f"{float(v):.2f}".rstrip("0").rstrip(".")


def _last(highlights, kind):
    hs = [h for h in highlights or [] if h.get("kind") == kind]
    return hs[-1] if hs else None


def facts_for_hook(words, highlights, facts=None):
    """Các ý có thật để ghép hook: {ý: {biến}}."""
    facts = facts or {}
    low = " ".join(w["w"] for w in words or []).lower()
    pr = _last(highlights, "price")
    p = int(math.floor(float(pr["value"]))) if pr and pr.get("value") else None
    area = _last(highlights, "area")
    a = re.sub(r"\s*m²$", "", area["text"]) if area else None
    st = _last(highlights, "street")
    st = re.sub(r"^(Đường|Phố)\s+", "", st["text"]).upper() if st else ""
    di = _last(highlights, "district")
    d = ""
    if di and not di["text"].lower().startswith("phường"):
        d = di["text"].upper()
        d = d if re.search(r"\d", d) else re.sub(r"^(QUẬN|HUYỆN)\s+", "", d)
    strong = ((_last(highlights, "strong") or {}).get("text") or "").upper()
    lm = ((_last(highlights, "landmark") or {}).get("text") or "").upper()
    ex = ((_last(highlights, "extras") or {}).get("text") or "").lower()
    ok = {}
    base = {"p": p, "a": a, "st": st, "d": d}
    if re.search(r"hẻm (?:3|ba) gác|hẻm xe máy|hẻm nhỏ", low):
        m = re.search(r"đường vào[^.?!]{0,30}?(\d+(?:[.,]\d+)?)\s*(?:mét|m)\b", low)
        ok["alley_small"] = dict(base, w=_fmt(m.group(1).replace(",", ".")) if m else None)
    m = re.search(r"cách mặt tiền[^.?!]{0,40}?(\d+)\s*(?:mét|m)\b", low)
    if m or "SÁT MẶT TIỀN" in strong:
        ok["near_front"] = dict(base, n=m.group(1) if m else None)
    m = re.search(r"cách (?:hẻm ô tô|hẻm xe hơi)[^.?!]{0,30}?(\d+)\s*(?:mét|m)\b|(\d+)\s*(?:mét|m)\s*ra hẻm ô tô", low)
    if m:
        ok["near_car"] = dict(base, n=m.group(1) or m.group(2))
    if "XE TẢI" in strong:
        ok["truck_alley"] = dict(base)
    elif "XE HƠI" in strong or "Ô TÔ" in strong:
        ok["car_alley"] = dict(base)
    if strong.startswith("MẶT TIỀN") or strong == "NHÀ MẶT TIỀN":
        ok["front"] = dict(base)
    if "CĂN GÓC" in strong:
        ok["corner"] = dict(base)
    if re.search(r"đang (?:được )?xây|đang hoàn thiện|tiến độ xây", low):
        ok["building"] = dict(base)
    if "DÒNG TIỀN" in strong:
        ok["cashflow"] = dict(base)
    qs = []
    for m in re.finditer(r"giáp (quận \d{1,2})", low):
        if m.group(1).upper() not in qs:
            qs.append(m.group(1).upper())
    if qs:
        ok["border"] = dict(base, q=qs[0])
    if a and p:
        ok["area_price"] = dict(base)
    if facts.get("dims_back") or "nở hậu" in ex:
        ok["back"] = dict(base, b=_fmt(facts["dims_back"]) if facts.get("dims_back") else None)
    if lm:
        ok["landmark"] = dict(base, lm=lm)
    if d and p:
        ok["district"] = dict(base)
    if p:
        ok["price"] = dict(base)
    return ok


def candidates(words, highlights, facts=None, extra_templates=None, no_price=False):
    """Mọi câu hook hợp lệ (đủ biến, đủ ngắn), kèm trọng số. no_price: bỏ mẫu có giá (dòng 3 tiêu đề đã có giá)."""
    tpl = {k: list(v) for k, v in TEMPLATES.items()}
    for k, v in (extra_templates or {}).items():
        tpl.setdefault(k, [])
        tpl[k] = list(v) + tpl[k]
    out = []
    for idea, vars_ in facts_for_hook(words, highlights, facts).items():
        for t in tpl.get(idea, []):
            need = re.findall(r"\{(\w+)\}", t)
            if any(not vars_.get(n) for n in need) or (no_price and "p" in need):
                continue
            s = t.format(**{n: vars_[n] for n in need})
            s = re.sub(r"\s+", " ", s).strip()
            if len(s) <= MAX_LEN:
                out.append((idea, s, WEIGHT.get(idea, 1)))
    return out


def pick(words, highlights, facts=None, seed="", extra_templates=None, no_price=False):
    """Chọn 1 câu hook. seed (vd tên tệp video + tên đường) quyết định câu nào: cùng căn thì ra cùng câu,
    căn khác ra câu khác. Ý mạnh (hẻm, mặt tiền, căn góc...) có nhiều phần hơn ý chung chung (giá, quận)."""
    cands = candidates(words, highlights, facts, extra_templates, no_price)
    if not cands:
        return ""
    top = max(w for _, _, w in cands)
    cands = [c for c in cands if c[2] >= top - 1]          # chỉ xoay trong nhóm ý mạnh nhất
    tickets = [c for c in cands for _ in range(c[2])]
    h = int(hashlib.sha1(_ascii(seed).encode()).hexdigest(), 16)
    return tickets[h % len(tickets)][1]
