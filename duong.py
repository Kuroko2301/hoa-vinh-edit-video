"""Chính tả TÊN ĐƯỜNG: đối chiếu tên AI nghe được / máy đọc ảnh tin đăng với danh sách đường thật của TP.HCM
(assets/duong_hcm.json). "đường Tân Bà Đông" (Bình Tân) -> "đường Tân Hòa Đông".

Chỉ sửa khi chắc: tên đã có thật thì giữ nguyên, không có tên nào đủ giống hoặc có 2 tên giống ngang nhau cũng giữ nguyên.
"""
import difflib
import functools
import json
import os
import re
import unicodedata

from houseinfo import DISTRICTS, strip_accents

HERE = os.path.dirname(os.path.abspath(__file__))
TONES = "\u0300\u0301\u0303\u0309\u0323"
ONSETS = ("ngh", "ng", "nh", "ch", "tr", "th", "ph", "gh", "gi", "kh", "qu")
# phụ âm đầu hay nghe lẫn nhau
CLOSE = [{"tr", "ch"}, {"s", "x"}, {"d", "gi", "r", "v"}, {"l", "n"}, {"t", "th"}, {"c", "k", "qu", "kh"}, {"ng", "ngh"},
         {"g", "gh"}, {"b", "ph", "v"}, {"đ", "t"}]


def _plain(s):
    return strip_accents(s).lower()


def _split(syl):
    """(phụ âm đầu, vần, thanh) của 1 chữ: "Hòa" = "Hoà" = ("h", "oa", huyền)."""
    d = unicodedata.normalize("NFD", syl.lower())
    tone = "".join(c for c in d if c in TONES)
    base = unicodedata.normalize("NFC", "".join(c for c in d if c not in TONES))
    for o in ONSETS:
        if base.startswith(o) and len(base) > len(o):
            return o, base[len(o):], tone
    m = re.match(r"[bcdđghklmnpqrstvx]", base)
    return (m.group(0), base[1:], tone) if m and len(base) > 1 else ("", base, tone)


def _same_key(name):
    return tuple(_split(w) for w in name.split())


def syl_sim(a, b):
    """Hai chữ đọc lên giống nhau cỡ nào (0..1)."""
    (o1, r1, t1), (o2, r2, t2) = _split(a), _split(b)
    on = 1.0 if o1 == o2 else (0.7 if any(o1 in g and o2 in g for g in CLOSE) else 0.0)
    rh = difflib.SequenceMatcher(None, strip_accents(r1), strip_accents(r2)).ratio()
    return 0.35 * on + 0.45 * rh + 0.2 * (t1 == t2)


@functools.lru_cache(maxsize=1)
def _data():
    try:
        with open(os.path.join(HERE, "assets", "duong_hcm.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


@functools.lru_cache(maxsize=32)
def _index(district):
    """{tên bỏ dấu: {các cách viết}} của 1 quận (None = cả thành phố)."""
    data = _data()
    names = data.get(district, []) if district else {n for v in data.values() for n in v}
    idx = {}
    for n in names:
        idx.setdefault(_plain(n), set()).add(n)
    return idx


def known(name):
    """Tên đường có thật, đúng cả dấu (không kể "Hoà" / "Hòa")."""
    k = _same_key(name)
    return any(_same_key(n) == k for n in _index(None).get(_plain(name), ()))


def spell(name, district=None):
    """Sửa dấu: "Tan Hoa Dong" -> "Tân Hòa Đông". Tên lạ, hoặc bỏ dấu trùng 2 đường khác nhau: giữ nguyên."""
    if not name or known(name):
        return name
    for d in ([district] if district else []) + [None]:
        got = _index(d).get(_plain(name), ())
        if len(got) == 1:
            return next(iter(got))
        if got:
            return name
    return name


def nearest(name, district):
    """Đường thật trong quận (không biết quận: cả thành phố) đọc gần giống `name`, chỉ khác đúng 1 chữ.
    None nếu không chắc. "Nguyễn Văn ..." có hàng trăm đường nên phải gần như trùng âm mới sửa."""
    ws = name.split()
    if len(ws) < 3:
        return None
    pw, hits = _plain(name).split(), []
    for key, names in _index(district).items():
        kw = key.split()
        if len(kw) != len(ws) or len(names) > 1:
            continue
        diff = [i for i in range(len(ws)) if kw[i] != pw[i]]
        if len(diff) == 1:
            real = next(iter(names))
            hits.append((syl_sim(ws[diff[0]], real.split()[diff[0]]), real))
    hits.sort(reverse=True)
    # cả quận chỉ có đúng 1 đường như vậy và chữ sai cùng vần: "Dương Kiều Tước" -> "Dương Thiệu Tước"
    if district and len(hits) == 1 and not (len(ws) == 3 and pw[1] in ("van", "thi")):
        i = next(i for i in range(len(ws)) if _plain(hits[0][1]).split()[i] != pw[i])
        if strip_accents(_split(ws[i])[1]) == strip_accents(_split(hits[0][1].split()[i])[1]):
            return hits[0][1]
    need = 0.8 if len(ws) == 3 and pw[1] in ("van", "thi") else 0.5
    if not hits or hits[0][0] < need or (len(hits) > 1 and hits[0][0] - hits[1][0] < 0.12):
        return None
    return hits[0][1]


def district_of(text):
    """Quận nhắc trong lời nói; None nếu không có hoặc nhắc nhiều quận."""
    low = _plain(text)
    got = {d for d in DISTRICTS if re.search(r"\b" + _plain(d) + r"\b", low)}
    got |= {m for m in re.findall(r"\bquan (\d{1,2})\b", low) if 1 <= int(m) <= 12}
    return got.pop() if len(got) == 1 else None


def fix_speech(words, facts=None, log=None, listing=""):
    """Sửa tên đường trong lời AI nghe (words: [{"w","s","e"}]), trước khi làm phụ đề, tiêu đề, ảnh bìa và form."""
    if not words or not _data():
        return words
    district = (facts or {}).get("district") or district_of(" ".join(w["w"] for w in words))
    in_list = " " + re.sub(r"\W+", " ", (listing or "").lower()) + " "
    core = [re.sub(r"^\W+|\W+$", "", w["w"]) for w in words]
    for i, c in enumerate(core):
        if c.lower() not in ("đường", "phố") or (c.lower() == "phố" and i and core[i - 1].lower() == "thành"):
            continue
        run = []                                # các chữ viết hoa liền sau "đường", dừng ở dấu câu
        for j in range(i + 1, min(i + 6, len(words))):
            if not core[j][:1].isupper() or not core[j].isalpha():
                break
            run.append(core[j])
            if re.search(r"[.,;:!?]$", words[j]["w"]):
                break
        new = None
        for n in range(len(run), 1, -1):
            name = " ".join(run[:n])
            if known(name) or f" {name.lower()} " in in_list:
                break
            got = spell(name, district)
            new = got if got != name else (nearest(name, district) if n == len(run) else None)
            if new:
                break
        if new:
            for k, part in enumerate(new.split()):
                w = words[i + 1 + k]
                w["w"] = w["w"].replace(core[i + 1 + k], part, 1)
                core[i + 1 + k] = part
            if log:
                log(f"Chính tả tên đường: nghe “{name}” → “{new}”")
        elif len(run) >= 2 and log and not any(known(" ".join(run[:n])) for n in range(2, len(run) + 1)) \
                and f" {' '.join(run).lower()} " not in in_list:
            log(f"CẢNH BÁO: tên đường “{' '.join(run)}” không có trong danh sách đường TP.HCM, xem lại chính tả giúp nhé")
    return words


NOT_STREET = {"phuong", "quan", "huyen", "tp", "tphcm", "ty", "ti", "trieu", "tang", "lau", "hdmg", "gia", "ban", "moi", "can", "nha"}


def from_title(title):
    """Tên đường trong tên thư mục Drive: "Giá mới 5.99 18.45 Nguyễn Nhữ Lãm" -> "Nguyễn Nhữ Lãm". None nếu không có.
    Ưu tiên tên có trong danh sách đường; tên lạ chỉ nhận khi viết hoa và đứng ngay sau số nhà."""
    toks = re.split(r"\s+", unicodedata.normalize("NFC", re.split(r"[·|]", title or "")[0]).strip())
    toks = [re.sub(r"^[^\w]+|[^\w]+$", "", t) for t in toks]
    plain = [_plain(t) for t in toks]
    for i in range(len(toks)):
        if not toks[i].isalpha() or (i and plain[i - 1] in ("phuong", "quan", "huyen", "p", "q", "tp")):
            continue
        for n in range(min(5, len(toks) - i), 1, -1):
            part = toks[i:i + n]
            if not all(p.isalpha() for p in part) or plain[i] in NOT_STREET:
                continue
            got = spell(" ".join(p[:1].upper() + p[1:].lower() for p in part))
            # "Căn nhà Tân Phú": tên quận, không phải đường; "12 Tân Phú" có số đứng trước thì nhận
            quan = _plain(got) in {_plain(d) for d in DISTRICTS} and not (i and re.match(r"\d", toks[i - 1]))
            if known(got) and not quan:
                return got
    for i in range(1, len(toks)):
        run = []
        for t in toks[i:i + 4]:
            if not t.isalpha() or not t[0].isupper() or _plain(t) in NOT_STREET:
                break
            run.append(t)
        if len(run) >= 2 and re.fullmatch(r"\d[\w./-]*", toks[i - 1]):
            return " ".join(run)
    return None


def new_price(title):
    """"Giá mới 5.9 12.34A Tên Đường" -> 5.9 (tỷ). None nếu không ghi giá mới. Sau giá phải còn "tỷ" hoặc số nhà,
    để "Giá mới 18.45 Gò Dầu" không thành giá 18.45 tỷ."""
    m = re.search(r"gi[aá]\s*m[oơ]i\D{0,4}(\d{1,3}(?:[.,]\d{1,3})?)(?![\d.])(?=\s*(?:tỷ|tỉ|ty|đồng)|\D{1,6}\d)", unicodedata.normalize("NFC", title or "").lower().replace("mới", "moi"))
    v = float(m.group(1).replace(",", ".")) if m else 0
    return v if 0.5 <= v <= 300 else None


def pick_spoken(highlights, log=None):
    """Tin đăng không có tên đường: chọn 1 tên trong lời nói để đưa lên ảnh bìa / bản đồ. Tên không có trong danh sách
    đường TP.HCM thì bỏ (thà để phường, quận còn hơn ghi sai). Nhắc nhiều đường ngang nhau
    ("ra Nguyễn Sơn, qua Đỗ Đức Dục") thì không đoán."""
    sts = [h for h in highlights if h["kind"] == "street"]
    if not sts or any(h.get("src") == "info" for h in sts) or not _data():
        return highlights
    ok = []
    for h in sts:
        ws = re.sub(r"^(Đường|Phố)\s+", "", h["text"]).split()
        while len(ws) > 1 and not ws[-1][0].isupper():      # "Nguyễn Sơn đó" -> "Nguyễn Sơn"
            ws.pop()
        if known(" ".join(ws)):
            ok.append((dict(h, text="Đường " + " ".join(ws)), " ".join(ws)))
    dem = sorted(((sum(b == x for _, b in ok), x) for x in {b for _, b in ok}), reverse=True)
    best = dem[0][1] if dem and (len(dem) == 1 or dem[0][0] > dem[1][0]) else None
    if log:
        log(f"Tên đường trên ảnh bìa lấy theo lời nói: {best}" if best else
            "CẢNH BÁO: không chắc căn nhà ở đường nào, ảnh bìa chỉ ghi phường / quận (ghi tên đường vào tên thư mục Drive là chắc nhất)")
    out = [h for h in highlights if h["kind"] != "street"] + [h for h, b in ok if b == best]
    return sorted(out, key=lambda h: h.get("t") or 0.0)
