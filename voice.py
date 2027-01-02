"""Sửa GIỌNG khi người review nói sai thông số so với tin đăng (skill.json "voice_fix").

Cách làm:
1. Tìm trong lời nói (Whisper, đã cắt) các cụm số: giá "5 tỷ 8", "5 tầng", "8 phòng ngủ",
   "ngang 4 mét 3", "dài 12", "49 mét vuông".
2. So với thông tin căn đọc từ tin đăng (houseinfo). Chỉ sửa khi CHẮC là khác
   (số đọc kiểu "43" = 4.3, "5 tỷ 8 50" = 5.85 đều coi là đúng).
3. Tạo câu đúng bằng giọng nhái từ chính video (VieNeu-TTS, chạy CPU, miễn phí),
   co giãn cho vừa chỗ cũ, chỉnh to nhỏ bằng giọng gốc rồi thay vào.
4. Trả về các khoảng đã thay để pipeline đặt B-roll che miệng (nếu skill bật cover).

Không bao giờ đọc số nhà / số điện thoại.
"""
import os
import re
import subprocess

import numpy as np

SR = 48000
NUMW = r"\d+(?:[.,]\d+)?"


def _f(x):
    return float(str(x).replace(",", "."))


def _fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------- tìm số nói ----
def _tokens(words):
    text, spans = "", []
    for w in words:
        a = len(text)
        text += w["w"] + " "
        spans.append((a, a + len(w["w"])))
    return text, spans


def _widx(spans, pos, end=False):
    for i, (a, b) in enumerate(spans):
        if (pos < b if not end else pos <= b):
            return i
    return len(spans) - 1


def _scaled_eq(spoken, truth, tol=0.011):
    """'43' nói cho 4.3, '850' cho .85 ... coi là bằng nhau."""
    for k in (1, 10, 100, 1000):
        if abs(spoken / k - truth) <= tol * max(1.0, truth / 10):
            return True
    return False


def spoken_facts(words):
    """[(kind, i0, i1, [các cách hiểu giá trị], câu nói)] theo chỉ số từ trong words."""
    from pipeline import is_discount
    text, spans = _tokens(words)
    low = text.lower()
    out = []

    def add(kind, m, vals):
        i0, i1 = _widx(spans, m.start()), _widx(spans, m.end() - 1, end=True)
        out.append({"kind": kind, "i0": i0, "i1": i1, "vals": vals, "said": text[m.start():m.end()].strip()})

    # giá: "5 tỷ", "5 tỷ 8", "5 tỷ 850", "5 tỷ 8 50", "5 tỷ rưỡi", "5,85 tỷ"; nói tắt "6 đồng 8" (= 6.8 tỷ),
    # "6 đồng nhỉnh" (= hơn 6 tỷ một chút)
    # Whisper hay nghe "8 đồng 9" thành "8 tồng 9" / "8 tầng 9": số + "tầng" + ngay sau là 1 số trơn (không phẩy,
    # không có phòng/lầu/m theo sau) là giá, không phải số tầng (căn Quách Đình Bảo 19/12 bị đọc đè thành "5 tầng")
    price_tang = []
    for m in re.finditer(r"(?<![\d.,])(" + NUMW + r")\s*(tỷ|tỉ|tỏi|đồng(?!\s*hồ)|tồng|tổng|tộng|tầng(?=\s\d{1,3}(?!\d|[.,]\d|\s*(?:tầng|lầu|phòng|pn|m\b|mét|x\b|wc|toilet|trệt|lửng))))((?:\s*[,.]?\s*\d{1,3}(?!\d|\s*(?:tầng|lầu|phòng|pn|m\b|mét|x\b))){0,2})(?:\s*triệu)?(?:\s*rưỡi)?(\s*(?:nhỉnh|nhĩnh|nhính|hơn)\b)?", low):
        base = _f(m.group(1))
        if m.group(2) in ("đồng", "tồng", "tổng", "tộng", "tầng") and not (1 <= base < 100):
            continue
        if is_discount(low, m.start()):   # "giảm sâu tới 4 đồng" là mức giảm, đọc lại thành giá bán là sai hẳn nghĩa
            continue
        if m.group(2) == "tầng":
            price_tang.append(m.start())
        if m.group(4):
            # "6 đồng nhỉnh": khớp mọi giá từ 6 tới dưới 7 tỷ
            add("price", m, [base + k / 100 for k in range(0, 100)])
            out[-1]["tang"] = m.group(2) == "tầng"
            continue
        tail = re.findall(r"\d{1,3}", m.group(3) or "")
        vals = {base}
        if "rưỡi" in m.group(0):
            vals.add(base + 0.5)
        digits = ""
        for t in tail:   # "8" -> .8 ; "8 50" -> .85 ; "850" -> .85
            digits += t
            vals.add(base + int(digits) / (10 ** len(digits)))
            vals.add(base + int(t) / (10 ** len(t)))
        if m.group(2) != "tỷ" and m.group(2) != "tỉ" and re.match(r"\s*\d", m.group(3) or "") and len(vals) > 1 and \
                not re.match(r"\s*(?:mặt|căn|nhân|chỗ|hẻm|xe|năm|tháng|bên|tấm|triệu)\b", low[m.end():]):
            vals.discard(base)   # "6 đồng 2" là 6.2 tỷ, không phải 6 tỷ: tin ghi 6 thì phải sửa
        add("price", m, sorted(vals))
        if m.group(2) == "tầng":
            out[-1]["tang"] = True
    # "1 trệt 1 lửng 1 lầu" = 2–3 tầng: không lấy riêng "1 lầu" ra so với số tầng
    struct = []
    for m in re.finditer(r"(\d)\s*trệt(?:[\s,]{0,3}(\d)\s*lửng)?(?:[\s,]{0,3}(\d)\s*(?:tầng\s*)?lầu)?", low):
        if m.group(2) or m.group(3):
            struct.append((m.start(), m.end()))
            n = int(m.group(1)) + int(m.group(2) or 0) + int(m.group(3) or 0)
            add("floors", m, [n, n - int(m.group(2) or 0)])
    for m in re.finditer(r"(?<![\d.,])(\d{1,2})\s*(?:tầng|lầu)\b", low):
        if any(a <= m.start() < b for a, b in struct) or m.start() in price_tang:
            continue
        # "còn 3 tầng trên lầu nữa và 1 tầng dưới đất": đếm từng phần của nhà, không phải tổng số tầng
        if re.match(r"\s*(?:ở\s+|bên\s+|phía\s+)?(?:trên|dưới|lửng|hầm|trệt|nữa|như vậy|như thế)\b", low[m.end():]) or \
                re.search(r"\b(?:còn|thêm|mỗi|từng|lên|tới|cách)\s*$", low[max(0, m.start() - 8):m.start()]):
            continue
        add("floors", m, [int(m.group(1))])
    for m in re.finditer(r"(?<![\d.,])(\d{1,2})\s*(?:phòng ngủ|pn\b|phòng\b)", low):
        add("rooms", m, [int(m.group(1))])
    for m in re.finditer(r"ngang\s*(\d{1,3})(?![\d])(?:\s*(?:mét|m)\s*(\d{1,2})|[.,](\d{1,2}))?(?:\s*(?:mét|m))?", low):
        a = int(m.group(1))
        frac = m.group(2) or m.group(3)
        vals = [a + int(frac) / (10 ** len(frac))] if frac else [a]
        add("width", m, vals)
    for m in re.finditer(r"(?:dài|sâu)\s*(\d{1,3})(?![\d])(?:\s*(?:mét|m)\s*(\d{1,2})|[.,](\d{1,2}))?(?:\s*(?:mét|m))?", low):
        a = int(m.group(1))
        frac = m.group(2) or m.group(3)
        vals = [a + int(frac) / (10 ** len(frac))] if frac else [a]
        add("length", m, vals)
    for m in re.finditer(r"(" + NUMW + r")\s*(?:m2|m²|mét vuông)", low):
        # "90 triệu trên 1 mét vuông" là đơn giá, không phải diện tích
        if re.search(r"(trên|mỗi|/)\s*$", low[max(0, m.start() - 8):m.start()]):
            continue
        # "chưa tới 100 triệu 1 mét vuông" cũng là đơn giá
        if _f(m.group(1)) <= 5 or re.search(r"triệu[\s,]*$", low[max(0, m.start() - 8):m.start()]):
            continue
        # "ban công ... 16m2", "phòng này 20 mét vuông": diện tích 1 phần của nhà
        cau = re.split(r"[.!?]\s", low[max(0, m.start() - 110):m.start()])[-1]
        if re.search(r"b[aà]n công|phòng|sân|bếp|lửng|giếng trời|gara|nhà vệ sinh|toilet", cau) and \
                not re.search(r"căn này|căn nhà|nhà này|nhà mình|diện tích|công nhận|phòng ngủ", cau):
            continue
        add("area", m, [_f(m.group(1))])
    # đơn giá "78 triệu 1 mét vuông": chỉ đọc lại khi giá bán đã đổi (xem find_fixes)
    for m in re.finditer(r"(?<![\d.,])(\d{2,3})\s*triệu(?=\s*(?:/|trên|mỗi|1|một)?\s*(?:mét vuông|m2|m²))", low):
        add("unit", m, [int(m.group(1))])
    out.sort(key=lambda x: x["i0"])
    return out


def _truth(kind, F):
    if kind == "price":
        return F.get("price")
    if kind == "floors":
        return F.get("floors")
    if kind == "rooms":
        return F.get("rooms")
    if kind == "width":
        return (F.get("dims") or (None, None))[0]
    if kind == "length":
        return (F.get("dims") or (None, None))[1]
    if kind == "area":
        return F.get("area")
    return None


def say(kind, v, style="short"):
    """Câu đúng để đọc lại (chữ số để VieNeu tự đọc thành lời)."""
    if kind == "price":
        whole = int(v)
        frac = round((v - whole) * 1000)
        if frac == 0:
            return f"{whole} tỷ"
        if style == "short" and frac % 10 == 0 and frac >= 100:
            s = str(frac).rstrip("0")
            return f"{whole} tỷ {s}"           # 5.85 -> "5 tỷ 85" (kiểu nói của người review)
        return f"{whole} tỷ {frac} triệu"
    if kind == "floors":
        return f"{int(v)} tầng"
    if kind == "rooms":
        return f"{int(v)} phòng ngủ"
    if kind in ("width", "length"):
        lead = "ngang" if kind == "width" else "dài"
        whole = int(v)
        frac = round((v - whole) * 10)
        return f"{lead} {whole} mét {frac}" if frac else f"{lead} {whole} mét"
    if kind == "unit":
        return f"{int(v)} triệu"
    if kind == "area":
        return f"{_fmt(v)} mét vuông"
    return ""


_CHU = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def cach_doc(text):
    """Các cách viết để máy đọc giá: "5 đồng 85" -> nguyên văn, "năm đồng tám lăm" (kiểu nói quen miệng),
    "năm đồng tám mươi lăm". Cách này nghe chưa rõ thì thử cách kia."""
    m = re.match(r"(.*?)(\d{1,2}) (đồng|tỷ) (\d)(\d?)(?!\d)(.*)$", text)
    if not m:
        return [text]
    truoc, a, don, b, c, sau = m.groups()
    dau = truoc + _CHU[int(a)] if int(a) < 10 else truoc + a
    if not c:
        return [text, f"{dau} {don} {_CHU[int(b)]}{sau}"]
    cuoi = {"5": "lăm", "1": "mốt" if b > "1" else "một", "4": "tư" if b > "1" else "bốn"}.get(c, _CHU[int(c)])
    chuc = "mười" if b == "1" else f"{_CHU[int(b)]} mươi"
    return [text] + ([] if b in "01" else [f"{dau} {don} {_CHU[int(b)]} {cuoi}{sau}"]) + ([] if b == "0" else [f"{dau} {don} {chuc} {cuoi}{sau}"])


def find_fixes(words, F, vcfg):
    kinds = vcfg.get("kinds") or ["price", "floors", "rooms", "width", "length", "area"]
    fixes = []
    for sp in spoken_facts(words):
        if sp["kind"] not in kinds:
            continue
        t = _truth(sp["kind"], F)
        if t is None:
            continue
        # "1 trệt 2 lầu" đúng kết cấu trong tin, còn tin ghi 4 tầng vì tính cả sân thượng: nói đúng, không đọc đè "4 tầng"
        if sp["kind"] == "floors" and "trệt" in sp["said"].lower() and F.get("structure") and \
                sum(int(x) for x in re.findall(r"\d", F["structure"])) in sp["vals"]:
            continue
        # tin đăng ghi "dài gần 20m": số gần đúng, người nói có thể nói 19.x — không sửa
        if sp["kind"] == "length" and F.get("dims_approx"):
            continue
        if any(_scaled_eq(float(v), float(t)) for v in sp["vals"]):
            continue
        # "8 tầng 9" chỉ coi là giá khi phần tỷ gần giá tin đăng; xa quá thì không chắc, để nguyên giọng gốc
        if sp.get("tang") and abs(int(min(sp["vals"])) - int(t)) > 1:
            continue
        # giá nói tròn "hơn 5 tỷ" / "5 tỷ" mà tin đăng 5.85: cố ý nói tròn, không sửa
        if sp["kind"] == "price" and len(sp["vals"]) == 1 and int(sp["vals"][0]) == int(t) \
                and float(sp["vals"][0]).is_integer():
            continue
        # "gửi ngân hàng 2 tỷ" với nhà 4.55 tỷ: đang nói số tiền khác, không phải giá bán
        if sp["kind"] == "price" and all(not 0.5 <= float(v) / float(t) <= 2 for v in sp["vals"]):
            continue
        # lệch quá xa (16 m2 với nhà 49 m2): đang nói thứ khác, không phải nói sai diện tích nhà
        if sp["kind"] == "area" and not 0.5 <= float(sp["vals"][0]) / float(t) <= 2:
            continue
        sp = dict(sp, truth=t, text=say(sp["kind"], t, vcfg.get("price_style", "short")))
        if sp["kind"] == "price" and "đồng" in sp["said"].lower() and "triệu" not in sp["text"]:
            sp["text"] = sp["text"].replace("tỷ", "đồng", 1)   # người nói quen "7 đồng 6": đọc lại "7 đồng 5"
        if sp["kind"] == "length" and sp["said"].lower().startswith("sâu"):   # giữ đúng chữ người nói dùng
            sp["text"] = sp["text"].replace("dài", "sâu", 1)
        fixes.append(sp)
    # giá mới thì đơn giá mỗi mét vuông cũng phải theo: 6.1 tỷ / 78 m2 = 78 triệu -> 5.9 tỷ = 76 triệu
    cu = [x for x in fixes if x["kind"] == "price"]
    if cu and F.get("area") and F.get("price"):
        moi = round(float(F["price"]) * 1000 / float(F["area"]))
        for sp in spoken_facts(words):
            if sp["kind"] == "unit" and sp["vals"][0] != moi and \
                    any(abs(float(v) * 1000 / float(F["area"]) - sp["vals"][0]) <= 1.5 for x in cu for v in x["vals"]):
                fixes.append(dict(sp, truth=moi, text=say("unit", moi)))
    # nhiều chỗ sai quá thì sửa thứ quan trọng trước: giá, diện tích, kết cấu
    rank = {"price": 0, "unit": 1, "area": 1, "floors": 2}
    keep = sorted(fixes, key=lambda x: rank.get(x["kind"], 3))[: int(vcfg.get("max_fixes", 5))]
    return sorted(keep, key=lambda x: x["i0"])


def merge_near(fixes, words, gap=0.6):
    """Các số sai nói liền nhau ("ngang 4, sâu 21, 84 mét vuông") đọc lại thành 1 câu: giọng liền mạch hơn
    và có đủ chỗ hơn là vá từng mẩu ngắn. Phần gộp giữ các mẩu cũ trong "parts"."""
    out = []
    for fx in fixes:
        p = out[-1] if out else None
        if p and fx["i0"] == p["i1"] + 1 and words[fx["i0"]]["s"] - words[p["i1"]]["e"] < gap:
            parts = p.get("parts", [p]) + [fx]
            out[-1] = {"kind": "multi", "i0": p["i0"], "i1": fx["i1"], "parts": parts,
                       "said": ", ".join(x["said"] for x in parts), "text": ", ".join(x["text"] for x in parts)}
        else:
            out.append(fx)
    return out


# --------------------------------------------------------------- âm thanh ----
def _read(path, sr=SR, ch=1):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", str(ch), "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32).copy()
    return a.reshape(-1, ch) if ch > 1 else a


def _write(path, a, sr=SR):
    ch = a.shape[1] if a.ndim > 1 else 1
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", str(ch), "-ar", str(sr), "-i", "-",
                        "-c:a", "pcm_s16le", path], input=np.ascontiguousarray(a, np.float32).tobytes(),
                       capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[-400:])


def _trim_silence(a, sr=SR, thr_db=-50):
    if len(a) == 0:
        return a
    win = int(sr * 0.01)
    n = len(a) // win
    if n == 0:
        return a
    e = np.sqrt((a[: n * win].reshape(n, win) ** 2).mean(1) + 1e-12)
    on = np.where(20 * np.log10(e) > thr_db)[0]
    if len(on) == 0:
        return a
    return a[max(0, on[0] - 4) * win: min(n, on[-1] + 6) * win]   # chừa 40–60ms, không cắt mất phụ âm cuối


def _tempo(a, factor, tmp):
    """Co giãn tốc độ (giữ cao độ) bằng ffmpeg atempo."""
    if abs(factor - 1) < 0.02:
        return a
    src, dst = os.path.join(tmp, "vf_in.wav"), os.path.join(tmp, "vf_out.wav")
    _write(src, a)
    chain = []
    f = factor
    while f > 2.0:
        chain.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        chain.append("atempo=0.5")
        f /= 0.5
    chain.append(f"atempo={f:.4f}")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", ",".join(chain), dst], check=True)
    return _read(dst)


def pick_reference(words, voice_wav, avoid, tmp, sec=(4.0, 8.0)):
    """Lấy 1 đoạn nói liền mạch 4–8 giây (không trùng chỗ sai) làm mẫu giọng."""
    best = None
    i = 0
    while i < len(words):
        j = i
        while j + 1 < len(words) and words[j + 1]["s"] - words[j]["e"] < 0.45 \
                and words[j + 1]["e"] - words[i]["s"] <= sec[1]:
            j += 1
        s, e = words[i]["s"], words[j]["e"]
        bad = any(s < b and e > a for a, b in avoid)
        if not bad and e - s >= sec[0] and (best is None or e - s > best[1] - best[0]):
            best = (s, e)
        i = j + 1
    if best is None:   # không có đoạn liền: lấy 8 giây đầu
        best = (0.0, min(8.0, words[-1]["e"] if words else 8.0))
    ref = os.path.join(tmp, "voice_ref.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, best[0] - 0.05):.3f}", "-to", f"{best[1] + 0.1:.3f}",
                    "-i", voice_wav, "-ac", "1", "-ar", "44100", ref], check=True)
    return ref, best


def _patch(audio, fx, gen, tmp, nhanh=1.2):
    """Ghép tiếng mới vào bản sao của audio (stereo 48k). Trả về (audio mới, số mẫu đã chèn)."""
    out = audio.copy()
    D = fx["t1"] - fx["t0"]
    room = fx["room"] - fx["t0"]
    g = len(gen) / SR
    # co giãn thật ít (0.9–1.2x) để giọng còn rõ; dài hơn thì lấn vào khoảng lặng phía sau,
    # ngắn hơn thì để 1 nhịp nghỉ tự nhiên
    target = min(max(D, g / nhanh), max(room, D)) if g > D else min(D, g / 0.9)
    factor = min(nhanh, max(0.9, g / max(0.2, target)))
    gen = _tempo(gen, factor, tmp)
    a0 = int(fx["t0"] * SR)
    a1 = int(fx["t1"] * SR)
    seg = out[a0:a1].mean(1)
    rms_o = float(np.sqrt((seg ** 2).mean() + 1e-12))
    rms_g = float(np.sqrt((gen ** 2).mean() + 1e-12))
    gen = gen * min(4.0, rms_o / rms_g)
    L = min(len(gen), max(a1, int(fx["room"] * SR)) - a0, len(out) - a0)
    gen = gen[:L]
    fade = int(0.012 * SR)
    env = np.ones(L, np.float32)
    if L > 2 * fade:
        env[:fade] = np.linspace(0, 1, fade)
        env[-fade:] = np.linspace(1, 0, fade)
    cut_end = max(a1, a0 + L)
    mute = np.ones(cut_end - a0, np.float32)
    if len(mute) > 2 * fade:
        mute[:fade] = np.linspace(1, 0, fade)
        mute[fade:-fade] = 0
        mute[-fade:] = np.linspace(0, 1, fade)
    out[a0:cut_end] *= mute[:, None]
    out[a0:a0 + L] += (gen * env)[:, None]
    return out, L


_DIG = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6,
        "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9, "mười": 10}


def _words_to_digits(t):
    """'sáu tầng' -> '6 tầng', 'mười hai' -> '12' (đủ dùng để kiểm số nhỏ)."""
    toks = t.split()
    out, i = [], 0
    while i < len(toks):
        w = toks[i].lower().strip(",.")
        if w in _DIG:
            v = _DIG[w]
            nxt = toks[i + 1].lower().strip(",.") if i + 1 < len(toks) else ""
            if toks[i][-1:] in ",.":
                pass
            elif w == "mười" and nxt in _DIG and _DIG[nxt] < 10:
                v, i = 10 + _DIG[nxt], i + 1
            elif v < 10 and nxt == "mươi":
                n2 = toks[i + 2].lower().strip(",.") if i + 2 < len(toks) else ""
                if n2 in _DIG and _DIG[n2] < 10 and toks[i + 1][-1:] not in ",.":
                    v, i = v * 10 + _DIG[n2], i + 2
                else:
                    v, i = v * 10, i + 1
            out.append(str(v) + ("," if toks[i].endswith(",") else ""))
        else:
            out.append(toks[i])
        i += 1
    return " ".join(out)


_BIA = re.compile(r"subscribe|đăng ký kênh|cảm ơn các bạn|hẹn gặp lại|ghiền mì gõ|theo dõi", re.I)


def _verify(audio, fx, check):
    """Nghe lại đoạn đã ghép (kèm vài giây trước/sau) xem có đúng số mới không."""
    c0, c1 = fx.get("ctx") or (fx["t0"] - 1.5, fx["room"] + 1.5)
    heard = ""
    # Whisper có lúc bịa câu "subscribe kênh" cho đoạn ngắn: đổi điểm bắt đầu rồi nghe lại, đừng vội chê giọng
    for d0, d1 in ((0.0, 0.0), (-0.7, 0.4), (0.8, 0.0)):
        a0 = max(0, int(min(c0 + d0, fx["t0"] - 0.3) * SR))
        a1 = min(len(audio), int((c1 + d1) * SR))
        mono = audio[a0:a1].mean(1)
        try:
            import soxr
            a16 = soxr.resample(mono, SR, 16000).astype(np.float32)
        except Exception:  # noqa: BLE001
            a16 = mono[::3].astype(np.float32)
        pk = float(np.abs(a16).max()) if len(a16) else 0.0
        if 0.001 < pk < 0.6:     # mic thu nhỏ quá Whisper hay bịa chữ: kéo to lên rồi mới nghe lại
            a16 = a16 * (0.6 / pk)
        try:
            heard = check(a16) or ""
        except Exception:  # noqa: BLE001
            return True
        if heard.strip() and not _BIA.search(heard):
            break
    fx["heard"] = heard.strip()
    heard = _words_to_digits(heard)
    if not fx.get("next_num") and _stray(heard, fx["text"]):   # "7 tỷ 5 6 thôi": còn sót số cũ
        return False
    return all(_heard_ok(heard, p) for p in fx.get("parts") or [fx])


def _stray(heard, text):
    """Ngay sau con số mới còn nghe thấy 1 con số lạ = tiếng cũ chưa bị che hết."""
    nums = re.findall(r"\d+", text)
    if not nums:
        return False
    pat = r"(?<!\d)" + r"\D{0,9}".join(nums[-2:]) + r"(?!\d)(?:\s*(?:tỷ|tỉ|đồng|mét vuông|m2|m²|mét|m|tầng|phòng ngủ))*[\s,.]+\d"
    return bool(re.search(pat, heard.lower()))


def _longer(fx, words):
    """Bản đọc dài thêm 1 chữ ("7 tỷ 5" -> "7 tỷ 5 thôi"): mốc giữa 2 chữ nói liền hay lệch, thay luôn chữ sau
    thì không còn sót đuôi số cũ, mà máy đọc câu dài cũng rõ hơn. Trả về None nếu chữ sau không nói liền."""
    j = fx["i1"] + 1
    if j >= len(words) or re.search(r"[,.!?…]$", words[fx["i1"]]["w"]) or re.search(r"\d", words[j]["w"]) \
            or words[j]["s"] - words[fx["i1"]]["e"] > 0.12:
        return None
    w = words[j]["w"].strip().strip(",.!?…")
    return dict(fx, i1=j, text=f"{fx['text']} {w}", said=f"{fx['said']} {w}")


def _vua(gen, fx, nhanh):
    """Giọng mới tăng tốc tối đa `nhanh` lần thì có đủ chỗ không (thiếu thì chữ cuối bị cắt cụt)."""
    return len(gen) / SR / nhanh <= max(fx["room"], fx["t1"]) - fx["t0"] + 0.05


def _heard_ok(heard, fx):
    ws = [{"w": x, "s": 0.0, "e": 0.0} for x in heard.replace(",", " , ").split()]
    for sp in spoken_facts(ws):
        if sp["kind"] == fx["kind"] and any(_scaled_eq(float(v), float(fx["truth"])) for v in sp["vals"]):
            return True
    # kiểu Whisper viết "5.85 tỷ" / "6 tầng" liền
    want = {"price": r"tỷ|tỉ", "floors": r"tầng|lầu", "rooms": r"phòng", "width": r"ngang", "unit": r"triệu",
            "length": r"dài|sâu", "area": r"vuông|m2|m²|(?:m|mét)\b(?!\s*\d)"}.get(fx["kind"], "")
    num = _fmt(float(fx["truth"])).replace(".", "[.,]?")
    return bool(re.search(num + r"\s*(" + want + ")", heard.lower()) or
                re.search("(" + want + r")\s*" + num, heard.lower()))


_TTS = None


def _tts():
    global _TTS
    if _TTS is None:
        from vieneu import Vieneu
        _TTS = Vieneu()
    return _TTS


def synth(text, ref):
    tts = _tts()
    a = tts.infer(text, ref_audio=ref)
    a = np.asarray(a, np.float32).reshape(-1)
    sr = int(getattr(tts, "sample_rate", 0) or 48000)
    if sr != SR:
        import soxr
        a = soxr.resample(a, sr, SR).astype(np.float32)
    return a


def apply_fixes(words, F, voice_wav, vcfg, tmp, log=print, check=None, gian=None):
    """check(audio16k) -> chữ Whisper nghe được, để tự kiểm tra câu đã ghép (None = không kiểm)."""
    """gian: list nhận các chỗ phải nới thời gian [(giây, thêm mấy giây)]; None = không được nới."""
    """Sửa trực tiếp voice_wav. Trả về [(t0, t1, câu cũ, câu mới)]."""
    fixes = merge_near(find_fixes(words, F, vcfg), words)
    if not fixes:
        log("Sửa giọng: lời nói khớp tin đăng, không cần sửa")
        return []
    spans = []

    def place(fx):
        t0 = words[fx["i0"]]["s"]
        t1 = words[fx["i1"]]["e"]
        nxt = words[fx["i1"] + 1]["s"] if fx["i1"] + 1 < len(words) else t1 + 0.3
        # đoạn nghe lại bắt đầu và kết thúc đúng ranh giới chữ, dài khoảng 3s mỗi bên: đoạn quá ngắn hoặc bị cắt
        # giữa chữ làm Whisper bịa ra câu "subscribe kênh". Dừng trước chữ có cùng con số để không nhận nhầm.
        nums = set(re.findall(r"\d+", fx["text"]))
        a, b = fx["i0"], fx["i1"]
        b0 = b
        while a > 0 and t0 - words[a - 1]["s"] < 3.2 and not nums & set(re.findall(r"\d+", words[a - 1]["w"])):
            a -= 1
        while b + 1 < len(words) and words[b + 1]["e"] - t1 < 3.2 \
                and not nums & set(re.findall(r"\d+", words[b + 1]["w"])):
            b += 1
        fx.update(t0=t0, t1=t1, room=max(t1, nxt - 0.03),
                  next_num=b0 + 1 < len(words) and bool(re.search(r"\d", words[b0 + 1]["w"])),
                  ctx=(words[a]["s"] - 0.03, max(words[b]["e"], nxt - 0.03) + 0.05))

    for fx in fixes:
        place(fx)
        spans.append((fx["t0"] - 0.3, fx["room"] + 0.3))
    ref, rs = pick_reference(words, voice_wav, spans, tmp, (4.0, min(7.8, float(vcfg.get("ref_sec", 7.8)))))
    log(f"Sửa giọng: mẫu giọng lấy từ giây {rs[0]:.1f}–{rs[1]:.1f}")
    audio = _read(voice_wav, SR, 2)
    done = []
    ok_fx = []
    tries0 = max(1, int(vcfg.get("tries", 5)))
    todo = list(fixes)
    da_dat = {}      # giá đã đọc rõ ở 1 chỗ thì dùng lại y giọng đó cho các chỗ khác: cả video không sót giá cũ
    while todo:
        first = todo.pop(0)
        longer = _longer(first, words)
        if longer:
            place(longer)
        best = None
        la_gia = first["kind"] == "price"
        nhanh = 1.3 if la_gia else 1.2
        san = da_dat.get(first["text"], []) if la_gia else []
        tries = len(san) + (tries0 * 2 if la_gia else tries0)     # giá là quan trọng nhất: kiên trì hơn
        for k in range(tries):
            fx = longer if longer and k % 2 == 0 else first   # xen kẽ bản dài hơn 1 chữ và bản gốc
            try:
                if k < len(san):
                    fx = dict(first, text=san[k][0])
                    gen = san[k][1].copy()
                else:
                    doc = cach_doc(fx["text"]) if la_gia else [fx["text"]]
                    gen = _trim_silence(synth(doc[(k - len(san)) // 2 % len(doc)], ref))
            except Exception as e:  # noqa: BLE001
                log(f"Sửa giọng: không tạo được giọng cho “{fx['text']}” ({e})")
                break
            if len(gen) / SR < 0.55 * (fx["t1"] - fx["t0"]) and k < tries - 1:
                continue   # máy đọc vội / nuốt chữ: tạo lại
            nen, them_gio = audio, 0.0
            if la_gia and gian is not None and not _vua(gen, fx, 1.12):
                # "5 đồng 9" -> "5 đồng 85" dài hơn mà câu sau nói liền: nới thêm chút thời gian ngay sau giá cũ,
                # không thì chữ cuối bị cắt cụt ("5 đồng tám"). Hình được kéo giãn theo (pipeline.gian_hinh).
                them_gio = min(1.0, len(gen) / SR / 1.12 - (fx["room"] - fx["t0"]) + 0.03)
                p = int(fx["t1"] * SR)
                nen = np.concatenate([audio[:p], np.zeros((int(them_gio * SR), audio.shape[1]), audio.dtype), audio[p:]])
                fx = dict(fx, t1=fx["t1"] + them_gio, room=fx["room"] + them_gio, cho_them=fx["t1"],
                          ctx=(fx["ctx"][0], fx["ctx"][1] + them_gio))
            patched, L = _patch(nen, fx, gen, tmp, nhanh)
            ok = True if check is None else _verify(patched, fx, check)
            if ok:
                best = (patched, L)
                them = fx["text"][len(first["text"]):].strip().lower()
                if la_gia and k >= len(san) and them in ("", "thôi", "luôn", "ha", "nha", "nè", "đó", "nhé", "lận"):
                    da_dat.setdefault(first["text"], []).append((fx["text"], gen))
                break
            if la_gia:
                log(f"Sửa giọng lúc {fx['t0']:.1f}s: lần {k + 1} nghe ra “{fx.get('heard', '')}”, thử lại")
            if k < tries - 1 and not fx.get("next_num") and _stray(_words_to_digits(fx.get("heard", "")), fx["text"]):
                # còn nghe đuôi số cũ ("6 đồng" + "2"): mốc chữ lệch, che rộng thêm một chút rồi thử lại
                fx["t1"] = fx["t1"] + 0.1
                fx["room"] = max(fx["room"], fx["t1"])
        if best is None:
            fx = first if first.get("heard") or not longer else dict(first, heard=longer.get("heard", ""))
        if best is None and fx.get("parts"):   # cả câu không được thì thử từng số
            for p in fx["parts"]:
                place(p)
            todo = fx["parts"] + todo
            continue
        if best is None and la_gia and not first.get("lai"):
            place(first)
            first["lai"] = True        # làm các chỗ khác trước, có giọng đọc rõ rồi quay lại chỗ này
            todo.append(first)
            continue
        if best is None and san and _vua(san[0][1], first, 1.4):
            # giọng này đã nghe rõ ở chỗ khác trong video, chỉ là Whisper nghe lại đoạn này chưa ra: vẫn thay, miễn giá cũ đã mất
            fx = dict(first, text=san[0][0])
            best = _patch(audio, fx, san[0][1].copy(), tmp, 1.4)
            _verify(best[0], fx, check)
            con = _words_to_digits(fx.get("heard", ""))
            if _stray(con, fx["text"]) or any(
                    x["kind"] == "price" and x["vals"] == first["vals"]
                    for x in spoken_facts([{"w": z, "s": 0.0, "e": 0.0} for z in con.replace(",", " , ").split()])):
                best = None
        if best is None:
            log(f"Sửa giọng lúc {fx['t0']:.1f}s: giọng tạo ra nghe chưa rõ “{fx['text']}” "
                f"(nghe ra “{fx.get('heard', '')}”), giữ nguyên giọng gốc")
            continue
        audio, L = best
        if fx.get("cho_them"):
            moc, n = fx["cho_them"], them_gio
            gian.append((moc - sum(b for a, b in gian if a < moc), n))     # mốc theo video lúc chưa giãn
            for j, w in enumerate(words):
                if j > fx["i1"]:
                    w["s"], w["e"] = w["s"] + n, w["e"] + n
            words[fx["i1"]]["e"] += n
            for x in todo:
                place(x)
            done = [(a + n, b + n, c, d) if a >= moc else (a, b, c, d) for a, b, c, d in done]
            for x in ok_fx:
                if x["t0"] >= moc:
                    x["t0"], x["t1"], x["t_new"] = x["t0"] + n, x["t1"] + n, x["t_new"] + n
        D = fx["t1"] - fx["t0"]
        done.append((fx["t0"], fx["t0"] + max(D, L / SR), fx["said"], fx["text"]))
        fx["t_new"] = fx["t0"] + max(D, L / SR)
        ok_fx.append(fx)
        log(f"Sửa giọng lúc {fx['t0']:.1f}s: nói “{fx['said']}” → đọc lại “{fx['text']}” (theo tin đăng, thử {k + 1} lần)")
    if done:
        _write(voice_wav, np.clip(audio, -1, 1), SR)
        _relabel(words, ok_fx)
    return done


def _relabel(words, fixes):
    """Phụ đề theo câu đã sửa ("90 mét vuông" -> "76 mét vuông"), không để chữ cũ sai trên màn hình."""
    for fx in sorted(fixes, key=lambda x: -x["i0"]):
        toks = fx["text"].split()
        if not toks:
            continue
        tail = re.sub(r"^.*?([,.!?…]*)$", r"\1", words[fx["i1"]]["w"])
        t0, t1 = fx["t0"], max(fx["t_new"], fx["t0"] + 0.2 * len(toks))
        step = (t1 - t0) / len(toks)
        new = [{"w": t, "s": round(t0 + k * step, 3), "e": round(t0 + (k + 1) * step, 3)} for k, t in enumerate(toks)]
        new[-1]["w"] += tail
        words[fx["i0"]:fx["i1"] + 1] = new
