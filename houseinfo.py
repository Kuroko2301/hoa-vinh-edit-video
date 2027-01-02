"""Đọc THÔNG TIN CĂN NHÀ trong thư mục Drive (ảnh tin đăng IMG_xxxx.PNG, tệp .txt/.md)
để làm 3 dòng tiêu đề, form cuối, khung giá... cho đúng với tin đăng (không chỉ dựa vào lời nói).

Không bao giờ lấy số nhà hay số điện thoại.
"""
import os
import re
import subprocess
import unicodedata

NUM = r"(\d+(?:[.,]\d+)?)"

# Quận / huyện / TP Thủ Đức của TP.HCM (tên có dấu chuẩn)
DISTRICTS = ["Tân Phú", "Tân Bình", "Bình Tân", "Bình Thạnh", "Gò Vấp", "Phú Nhuận", "Thủ Đức",
             "Bình Chánh", "Hóc Môn", "Củ Chi", "Nhà Bè", "Cần Giờ"]

def strip_accents(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D")


# Tên phường có chữ của TP.HCM (cả tên cũ trước 7/2025 lẫn tên phường mới sau sáp nhập), viết đúng dấu.
# Dùng để sửa dấu OCR đọc thiếu ("Tây Thanh" -> "Tây Thạnh") và cắt đúng chỗ tên phường dừng
# ("P.Tây Thạnh Tân Phú" không được thành phường "Tây Thanh Tân").
WARDS = """
Tân Sơn Nhì, Tây Thạnh, Sơn Kỳ, Tân Quý, Tân Thành, Phú Thọ Hòa, Phú Thạnh, Phú Trung, Hòa Thạnh, Hiệp Tân,
Tân Thới Hòa, An Lạc, An Lạc A, Bình Hưng Hòa, Bình Hưng Hòa A, Bình Hưng Hòa B, Bình Trị Đông, Bình Trị Đông A,
Bình Trị Đông B, Tân Tạo, Tân Tạo A, Linh Xuân, Bình Chiểu, Linh Trung, Tam Bình, Tam Phú, Hiệp Bình Phước,
Hiệp Bình Chánh, Linh Chiểu, Linh Tây, Linh Đông, Bình Thọ, Trường Thọ, Long Bình, Long Thạnh Mỹ, Hiệp Phú,
Tăng Nhơn Phú A, Tăng Nhơn Phú B, Phước Long A, Phước Long B, Phước Bình, Long Trường, Long Phước, Trường Thạnh,
Phú Hữu, Thảo Điền, An Phú, An Khánh, Bình Trưng Đông, Bình Trưng Tây, Cát Lái, Thạnh Mỹ Lợi, An Lợi Đông, Thủ Thiêm,
Tân Thuận Đông, Tân Thuận Tây, Tân Kiểng, Tân Hưng, Bình Thuận, Tân Quy, Phú Thuận, Tân Phong, Phú Mỹ,
Thạnh Xuân, Thạnh Lộc, Hiệp Thành, Thới An, Tân Chánh Hiệp, An Phú Đông, Tân Thới Hiệp, Trung Mỹ Tây,
Tân Hưng Thuận, Đông Hưng Thuận, Tân Thới Nhất, Tân Định, Đa Kao, Bến Nghé, Bến Thành, Nguyễn Thái Bình,
Phạm Ngũ Lão, Cầu Ông Lãnh, Cô Giang, Nguyễn Cư Trinh, Cầu Kho, Bình An, Bình Khánh,
Tân Sơn Nhất, Tân Bình, Bảy Hiền, Tân Hòa, Tân Sơn, Tân Phú, Bình Tân, Gò Vấp, Hạnh Thông, An Nhơn, An Hội Đông,
An Hội Tây, Thông Tây Hội, Phú Nhuận, Đức Nhuận, Cầu Kiệu, Gia Định, Bình Thạnh, Bình Lợi Trung, Thạnh Mỹ Tây,
Bình Quới, Sài Gòn, Bàn Cờ, Xuân Hòa, Nhiêu Lộc, Chợ Lớn, Chợ Quán, An Đông, Bình Tây, Bình Tiên, Bình Phú,
Phú Lâm, Tân Thuận, Tân Mỹ, Chánh Hưng, Phú Định, Bình Đông, Diên Hồng, Vườn Lài, Hòa Hưng, Minh Phụng, Bình Thới,
Hòa Bình, Phú Thọ, Hiệp Bình, Thủ Đức, Tăng Nhơn Phú, Bình Trưng, Phước Long, Tân Tạo, Bình Hưng Hòa, An Lạc
"""
_WARD_KEYS = {}
for _w in (x.strip() for x in WARDS.replace("\n", " ").split(",")):
    if _w:
        _WARD_KEYS.setdefault(strip_accents(_w).lower(), set()).add(_w)


# tên phường bỏ dấu trùng nhau: chọn theo quận (Tân Quý ở Tân Phú, Tân Quy ở quận 7)
WARD_BY_DISTRICT = {("tan quy", "tan phu"): "Tân Quý", ("tan quy", "7"): "Tân Quy"}


def canon_ward(tokens):
    """Tên phường đúng dấu ở đầu dãy chữ: trả (tên, số chữ dùng) hoặc (None, 0).
    Lấy tên dài nhất khớp (bỏ dấu); tên bỏ dấu trùng 2 phường khác dấu (Tân Thành / Tân Thạnh) thì giữ chữ OCR."""
    for n in range(min(4, len(tokens)), 0, -1):
        got = " ".join(t.strip(".,;:()") for t in tokens[:n])
        names = _WARD_KEYS.get(strip_accents(got).lower())
        if names:
            name = next(iter(names)) if len(names) == 1 else got
            # OCR đã đọc đủ dấu (chỉ khác kiểu bỏ dấu "Hoà"/"Hòa"): giữ cách viết trong tin đăng
            return (got if _accents(got) >= _accents(name) else name), n
    return None, 0


def fix_ward(w, district=None):
    """Sửa tên phường OCR: đúng dấu theo danh sách, bỏ chữ đầu tên quận dính vào cuối ("Tây Thanh Tân")."""
    if not w or w.isdigit():
        return w
    toks = w.split()
    name, n = canon_ward(toks)
    if name:
        return WARD_BY_DISTRICT.get((strip_accents(name).lower(), strip_accents(district or "").lower()), name)
    if district and len(toks) > 1:
        dk = strip_accents(district).lower().split()
        while len(toks) > 1 and strip_accents(toks[-1]).lower() in dk[:1]:
            toks = toks[:-1]
    return " ".join(toks)


# (mẫu tìm, dòng tiêu đề giữa, nhãn loại nhà trong form). Ưu tiên từ trên xuống.
STRONG = [
    (r"mặt tiền kinh doanh|\bmtkd\b", "MẶT TIỀN KINH DOANH", "MẶT TIỀN KD"),
    (r"mặt tiền đường\s*(\d+)\s*m\b", "MẶT TIỀN ĐƯỜNG {0}M", "MẶT TIỀN"),
    (r"góc 2 mặt hẻm", "CĂN GÓC 2 MẶT HẺM", "CĂN GÓC"),
    (r"lô góc|căn góc|2 mặt tiền|hai mặt tiền", "CĂN GÓC 2 MẶT TIỀN", "CĂN GÓC"),
    (r"mặt tiền|mặt phố", "NHÀ MẶT TIỀN", "MẶT TIỀN"),
    (r"hẻm xe tải|hẻm ô tô tải|xe tải (?:vào|tận|né|tránh)", "HẺM XE TẢI", "HẺM XE TẢI"),
    # "HXT" = hẻm xe thông / xe tránh / xe tải tuỳ người đăng: ghi "HẺM Ô TÔ" là đúng cho mọi trường hợp
    (r"hẻm ô tô|\bhxt\b|ô tô tránh", "HẺM Ô TÔ", "HẺM Ô TÔ"),
    (r"hẻm xe hơi|\bhxh\b|xe hơi tránh", "HẺM XE HƠI", "HẺM XE HƠI"),
    (r"xe hơi ngủ trong nhà|ô tô ngủ trong nhà", "XE HƠI NGỦ TRONG NHÀ", "HẺM XE HƠI"),
    (r"lô đất|đất nền|đất trống", "LÔ ĐẤT ĐẸP", "ĐẤT"),
    (r"dòng tiền|cho thuê", "NHÀ DÒNG TIỀN", "DÒNG TIỀN"),
]
# "25m ra MTKD", "cách MT 25m", "vài bước chân ra mặt tiền", "sát mặt tiền": nói KHOẢNG CÁCH tới mặt tiền,
# tức nhà trong hẻm chứ KHÔNG phải nhà mặt tiền. Tương tự "cách hẻm ô tô 30m" không phải nhà hẻm ô tô.
_DIST = r"\d+(?:[.,]\d+)?\s*(?:mét|m)\b"
_LINK = rf"(?:\s+(?:{_DIST}|ra|tới|đến|đường|trục|ngay|chỉ|khoảng|hơn|gần|tầm|có|vài|mấy|bước|chân|là|cái|con|một))*\s+"
_NEAR = rf"(?:{_DIST}\s*)?\b(?:vài bước|bước chân|sát|gần|cách|ra|tới){_LINK}"
NEAR_FRONT = re.compile(rf"{_NEAR}(?:mặt tiền|mặt phố|mtkd|mt)\b(?:\s+kinh doanh)?(?:\s*(?:chỉ|khoảng|hơn|gần|tầm)?\s*{_DIST})?")
NEAR_ALLEY = re.compile(rf"{_NEAR}(?:hẻm (?:ô tô|xe hơi|xe tải)|hxh|hxt)\b(?:\s*(?:chỉ|khoảng|hơn|gần|tầm)?\s*{_DIST})?")


def strip_distance(low):
    """Bỏ các cụm chỉ khoảng cách tới mặt tiền / hẻm ô tô, còn lại mới là loại nhà thật."""
    return NEAR_ALLEY.sub(" ", NEAR_FRONT.sub(" ", low))


def house_type(low):
    """(điểm mạnh cho tiêu đề, chữ loại nhà ở form) hoặc None. Nhà gần mặt tiền mà biết loại hẻm thì form ghi
    loại hẻm ("HẺM Ô TÔ"); không biết hẻm gì mới ghi "SÁT MẶT TIỀN"."""
    near = False
    for m in NEAR_FRONT.finditer(low):
        n = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:mét|m)\b", m.group(0))
        near = near or not n or _f(n.group(1)) <= 100
    rest = strip_distance(low)
    if not re.search(r"mặt tiền|\bmtkd\b", rest) and re.search(r"\bhẻm\b(?!\s*(?:hông|sau|bên))", rest):
        rest = rest.replace("mặt phố", " ")   # nút "Mặt phố" của app, còn mô tả ghi rõ nhà trong hẻm
    for pat, label, loai in STRONG:
        m = re.search(pat, rest)
        if near and not label.startswith(("HẺM", "XE HƠI")):
            continue
        if m:
            return ("SÁT MẶT TIỀN" if near else label.format(*m.groups()).upper()), loai
    return ("SÁT MẶT TIỀN", "SÁT MẶT TIỀN") if near else None


EXTRAS = [(r"hẻm xe tải\s*(\d+(?:[.,]\d+)?)\s*m\b", "Hẻm xe tải {0}m"), (r"hẻm xe hơi\s*(\d+(?:[.,]\d+)?)\s*m\b", "Hẻm xe hơi {0}m"),
          (r"hẻm\s*(\d+(?:[.,]\d+)?)\s*m\b", "Hẻm {0}m"), (r"(?<!lắp )(?<!lắp đặt )(?<!chỗ )(?<!chờ )(?<!làm )(?<!hộc )thang máy", "Thang máy"), (r"sân thượng", "Sân thượng"), (r"nở hậu", "Nở hậu"),
          (r"sân để xe|sân xe", "Sân để xe"), (r"hồ bơi", "Hồ bơi"), (r"gara|garage", "Gara ô tô"),
          (r"sổ hồng riêng|shr\b", "Sổ hồng riêng"), (r"bê tông cốt thép|\bbtct\b", "BTCT"),
          (r"(\d)\s*wc\b", "{0}WC")]


def _f(x):
    return float(x.replace(",", "."))


def _fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------ đọc tệp ----
def ocr_image(path, log=None):
    """Đọc chữ trong ảnh tin đăng bằng Tesseract tiếng Việt."""
    try:
        from PIL import Image
        im = Image.open(path)
        im.load()
        src = path
        if im.width < 2000:
            # ảnh chụp màn hình điện thoại (~1300px): phóng to 2 lần + xám thì Tesseract đọc đủ dấu dòng chữ xanh
            # ("Pham Quy Thich" -> "Phạm Quý Thích") và đúng số (5.9 -> 3.9)
            src = path + ".ocr.png"
            im.convert("L").resize((im.width * 2, im.height * 2), Image.LANCZOS).save(src)
        elif path.lower().endswith((".heic", ".heif", ".webp")):
            src = path + ".ocr.png"
            im.convert("RGB").save(src)
        r = subprocess.run(["tesseract", src, "-", "-l", "vie+eng"], capture_output=True, text=True, timeout=240,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1"))   # nhiều luồng giành nhau có lúc treo quá 2 phút
        return r.stdout
    except Exception as e:  # noqa: BLE001
        if log:
            log(f"Thông tin căn: không đọc được ảnh {os.path.basename(path)} ({e})")
        return ""


def read_texts(paths, log=None):
    parts = []
    for p in paths or []:
        ext = os.path.splitext(p)[1].lower()
        if ext in (".txt", ".md"):
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    parts.append(f.read())
            except OSError:
                pass
        elif ext in (".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"):
            parts.append(ocr_image(p, log))
    # chữ Việt dựng sẵn (NFC): OCR / tệp từ iPhone có thể tách dấu (NFD), làm font vẽ rơi dấu ("TÂN PHU")
    text = unicodedata.normalize("NFC", "\n".join(parts))
    # OCR hay đọc nhầm chữ O thành số 0 trong con số (2Om, O3/11)
    text = re.sub(r"(?<=\d)[Oo](?=[\dm\s/.,])", "0", text)
    text = re.sub(r"(?<=[\s(])[Oo](?=\d)", "0", text)
    return text


# ----------------------------------------------------------- tách ý ----
# dòng tiêu đề của tin ĐTK: "74 Đường S1 99 4 5 20 13 tỷ Tây Thạnh ..." (số nhà, tên đường, các số đo rồi tới giá)
TITLE_PRICE_RE = r"(?m)^\W*\d[\w./]*[ \t]+[^\W\d_][^\n]*?\d(?:m|m2|m²)?[ \t]+" + NUM + r"\s*(?:tỷ|tỉ|ty|tỳ)(?!\w)"


def _price(low, log=None):
    """Giá trên dòng tiêu đề là giá đang chào, đúng hơn các dòng trong mô tả (có giá cũ, và máy đọc ảnh
    có thể nhầm số: "Giá mới 13 tỷ" thành 15 tỷ)."""
    other = _price_body(low)
    m = re.search(TITLE_PRICE_RE, low)
    title = _f(m.group(1)) if m else None
    if title and 0.5 <= title <= 300:
        if log and other and abs(other - title) > 0.05:
            log(f"Giá trong ảnh tin không khớp nhau: tiêu đề {_fmt(title)} tỷ, mô tả {_fmt(other)} tỷ. Lấy giá tiêu đề")
        return round(title, 2)
    return other


def _price_body(low):
    # 1) ngay sau chữ "giá"
    for m in re.finditer(r"giá[^\d\n]{0,25}" + NUM + r"\s*(?:tỷ|tỉ|ty|tỳ)(?:[ \t]*(\d{1,3})(?![ \t]*(?:\d|m|tầng|pn|phòng|lầu|[x×*]|[.,]\d)))?", low):
        return _val(m)
    # 2) mọi "N tỷ", bỏ "giảm 1 tỷ", lấy số hay gặp nhất (bằng nhau thì số lớn nhất)
    cands = []
    for m in re.finditer(NUM + r"\s*(?:tỷ|tỉ|tỳ)(?:[ \t]*(\d{1,3})(?![ \t]*(?:\d|m|tầng|pn|phòng|lầu|[x×*]|[.,]\d)))?", low):
        before = low[max(0, m.start() - 18):m.start()]
        if re.search(r"(?:giảm|bớt|hạ|chênh|lỗ)(?!.*\bcòn\b)", before):
            continue
        cands.append(_val(m))
    if not cands:
        return None
    return max(set(cands), key=lambda v: (cands.count(v), v))


def _val(m):
    v = _f(m.group(1))
    if m.group(2):
        v += int(m.group(2)) / (10 ** len(m.group(2)))
    return round(v, 2)


def _street(text):
    """Tên đường sau chữ 'đường/phố/mặt tiền': từ viết hoa hoặc mã chữ+số (S1, D2), dừng ở số thuần."""
    stop = {"mọi", "và", "có", "nhà", "giá", "quận", "phường", "thông", "lên", "ra", "vào", "rộng", "nhựa"}
    found = []
    # "Mặt phố" + "Kinh doanh" (hoặc "Ô tô", "Thang máy"...) là các nút của app nhà nằm cạnh nhau, không phải tên phố "Kinh"
    for m in re.finditer(r"(?i)\b(đường|phố)[ \t]+(?!(?:kinh doanh|[ôo] ?tô|dòng tiền|thang máy|lô góc|căn góc)\b)([^\n,.;:()\-–]+)", text):
        toks = []
        for t in m.group(2).split():
            tl = t.lower()
            if tl in stop or re.fullmatch(r"\d+([.,]\d+)?m?", tl) or tl in ("số",):
                break
            if t[0].isupper() or (re.search(r"[A-Za-z]", t) and re.search(r"\d", t)):
                toks.append(t)
            else:
                break
            if len(toks) >= 4:
                break
        if not toks:
            continue
        name = " ".join(toks)
        if len(name) < 2 or name.upper() == name and len(name) > 12:  # bỏ dòng tiêu đề in hoa dài
            continue
        found.append(name)
    if not found:
        return None
    return max(set(found), key=lambda n: (found.count(n), -len(n)))


def _district(text):
    low = strip_accents(text).lower()
    m = re.search(r"\b(?:quan|q\.?)\s*(\d{1,2})\b", low)
    hits = []
    for d in DISTRICTS:
        k = strip_accents(d).lower()
        for mm in re.finditer(r"\b" + re.escape(k) + r"\b", low):
            hits.append((mm.start(), d))
    if hits:
        cnt = {}
        for _, d in hits:
            cnt[d] = cnt.get(d, 0) + 1
        return max(cnt, key=lambda d: (cnt[d], -min(p for p, x in hits if x == d)))
    if m and 1 <= int(m.group(1)) <= 12:
        return m.group(1)
    return None


def _ward(text, district):
    m = re.search(r"(?:\b[Pp]hường|\bP\.)[ \t]*((?:[A-ZĐÀ-Ỹ][\wÀ-ỹ]*[ \t]?){1,3}|\d{1,2})", text)
    if m:
        w = m.group(1).strip()
        if not district or strip_accents(w).lower() != strip_accents(district).lower():
            return w
    # dạng mã tin: "... <Phường> <Quận>" ngay trước tên quận
    if district:
        street = (_street(text) or "").lower()
        for m in re.finditer(r"((?:[A-ZĐ][a-zà-ỹđ]+[ \t]){0,2}[A-ZĐ][a-zà-ỹđ]+),?[ \t]+" + re.escape(district), text):
            w = m.group(1).strip()
            if strip_accents(w).lower() in ("quan", "q", "huyen") or w.lower() == street:
                continue
            return w
    # dòng mã tin: "... 4 22 6.8 tỷ Phú Thọ Hòa TP HCM ..." (tên phường đứng giữa giá và TP)
    for m in re.finditer(r"\b(?:tỷ|tỉ|ty)[ \t,-]+((?:[A-ZĐÀ-Ỹ][\wÀ-ỹ]*[ \t\n]+){2,4})(?:TP|HCM)\b", text):
        toks = [t for t in m.group(1).split() if t not in ("TP", "HCM")]
        name, n = canon_ward(toks)
        if name and n == len(toks):
            return name
    return None


def _floors(low):
    m = re.search(r"(\d)\s*trệt(?:[^\n]{0,8}?(\d)\s*lửng)?(?:[^\n]{0,8}?(\d)\s*(?:tầng\s*)?lầu)?", low)
    if m and (m.group(2) or m.group(3)):
        n = int(m.group(1)) + int(m.group(2) or 0) + int(m.group(3) or 0)
        parts = ["1 Trệt"] + ([f"{m.group(2)} Lửng"] if m.group(2) else []) + ([f"{m.group(3)} Lầu"] if m.group(3) else [])
        return n, " • ".join(parts)
    m = re.search(r"\b(\d{1,2})\s*tầng", low)
    if m and 1 <= int(m.group(1)) <= 15:
        return int(m.group(1)), None
    return None, None


LANDMARK_PRE = r"(kế bên|sát bên|ngay cạnh|cạnh bên|gần|đối diện|sát|kế)"


def _landmark(text):
    """Tiện ích nổi tiếng kế bên: "Kế bên AEON Tân Phú" -> "KẾ BÊN AEON TÂN PHÚ" (dòng tiêu đề giữa)."""
    for m in re.finditer(LANDMARK_PRE + r"[ \t]+((?:[\wÀ-ỹ&'.-]+[ \t]?){1,5})", text, re.IGNORECASE):
        pre = m.group(1)
        words = []
        for w in m.group(2).split():
            lw = w.lower().strip(".,")
            if lw in ("chợ", "bệnh", "viện", "trường", "công", "viên", "siêu", "thị", "ga", "sân", "bay") or \
                    w[0].isupper() or w[0].isdigit():
                words.append(w.strip(".,;"))
                if w[-1] in ".,;":
                    break
            else:
                break
        # tên phường / khu đi sau ("công viên Tây Thanh"): OCR hay đọc thiếu dấu hoặc chữ sau viết thường
        # làm cụm bị cắt cụt ("CÔNG VIÊN TAY") -> ghép đủ và sửa dấu theo danh sách phường
        toks = m.group(2).split()
        for k in range(len(words) - 1, max(-1, len(words) - 3), -1):
            name, n = canon_ward(words[k:] + toks[len(words):len(words) + 2])
            if name and n >= max(2, len(words) - k):
                words = words[:k] + name.split()
                break
        # cần ít nhất 1 tên riêng viết hoa (AEON, Vincom...) chứ không phải "gần chợ" chung chung
        if not words or not any(x[:1].isupper() for x in words) or len(" ".join(words)) < 3:
            continue
        if words[0].lower() in ("quận", "phường", "đường", "giá", "dt", "diện", "trung", "mt", "mtkd", "mặt", "hxh", "hxt"):
            continue
        return (pre + " " + " ".join(words)).upper()
    return ""


APPROX = r"(?:gần|khoảng|hơn|tầm|chừng|xấp xỉ|~|:)?"


def _dims(low):
    """Ngang x dài từ tin đăng. Nhận: "5x20m", "DT 5,3 x 20", "ngang 5.3m, dài gần 20m", "dài 20m ngang 5.3m".
    Trả (ngang, dài, gần_đúng) hoặc None."""
    def ok(a, b):
        return 2 <= a <= 40 and 4 <= b <= 120
    # "3.5m (nở hậu 4m) x 21m"
    m = re.search(NUM + r"\s*m?\s*\(\s*nở hậu\s*" + NUM + r"\s*m?\s*\)\s*[x×*]\s*" + NUM, low)
    if m and ok(_f(m.group(1)), _f(m.group(3))):
        return _f(m.group(1)), _f(m.group(3)), False
    m = re.search(r"(?:diện tích|dt|ngang)[^\n\d]{0,12}" + NUM + r"\s*m?\s*[x×*]\s*" + NUM, low) or \
        re.search(NUM + r"\s*m?\s*[x×*]\s*" + NUM + r"\s*m\b", low) or re.search(NUM + r"\s*[x×*]\s*" + NUM, low)
    if m and ok(_f(m.group(1)), _f(m.group(2))):
        return _f(m.group(1)), _f(m.group(2)), False
    # "ngang 5.3m, dài gần 20m" (lấy cặp cuối cùng: dòng chi tiết thường chính xác hơn dòng tiêu đề)
    pairs = []
    for m in re.finditer(r"\bngang\s*" + APPROX + r"\s*" + NUM + r"\s*m?[^\n\d]{0,20}?\bdài\s*(" + APPROX + r")\s*" + NUM,
                         low):
        pairs.append((_f(m.group(1)), _f(m.group(3)), bool(m.group(2).strip(": "))))
    for m in re.finditer(r"\bdài\s*(" + APPROX + r")\s*" + NUM + r"\s*m?[^\n\d]{0,20}?\bngang\s*" + APPROX + r"\s*" + NUM,
                         low):
        pairs.append((_f(m.group(3)), _f(m.group(2)), bool(m.group(1).strip(": "))))
    pairs = [p for p in pairs if ok(p[0], p[1])]
    if pairs:
        return pairs[-1]
    return None


CODE_RE = (r"(?:\)|(?m:^)[ \t]*\d+(?:\.\d+)*[A-Z]?\d*)[ \t]*([^\d\n()]{3,40}?)\s+(?:\([^()\n]{1,60}\)\s*)?" + NUM + r"\s+(\d{1,2}|[Cc]4|(?i:c[ấâa]p ?4))\s+" + NUM + r"(?:\s*/\s*" + NUM + r")?\s+" + NUM
           + r"\s+" + NUM + r"\s*(?i:tỷ|tỉ|ty)\b[\s,]*((?:[^\W\d_]+\s+){1,6})")


# cùng dòng đó khi các con số bị máy đọc dính nhau ("50 4 5 10 6.5 tỷ" thành "50 45 10 6.5 tỷ"): vẫn lấy được đường, phường
HEAD_RE = (r"(?m)^[ \t]*\d+(?:[./]\d+)*[A-Z]?\d*[ \t]+([^\d\n()]{3,40}?)\s+(?:\([^()\n]{1,60}\)\s*)?(\d[\d.,/ ]{4,40}?)\s*(?i:tỷ|tỉ|ty)\b"
           r"[\s,]*((?:[^\W\d_]+\s+){1,6})")


def _heads(text, dims=None):
    """Dòng mã tin có số bị dính: [{street, tail, floors?}]. Số tầng tách từ "45" = 4 tầng, ngang 5 khi khớp ngang x dài."""
    out = []
    for m in re.finditer(HEAD_RE, text):
        h = {"street": m.group(1).strip(" -–,"), "tail": m.group(3).strip()}
        t = m.group(2).split()
        if dims and len(t) >= 3 and re.fullmatch(r"\d{2,3}(?:\.\d+)?", t[1]):
            for k in (1, 2):
                if t[1][k:] and t[1][k] != "." and abs(_f(t[1][k:]) - dims[0]) < 0.05 and 1 <= int(t[1][:k]) <= 15:
                    h["floors"] = int(t[1][:k])
                    break
        out.append(h)
    return out


def _code_lines(text):
    """Dòng mã tin của app nhà: "103.5 (Thửa 51 tờ 35) Luỹ Bán Bích 76 2 3.5/4 21 5.5 tỷ Tân Thới Hoà Tân Phú"
    = <đường> <diện tích> <số tầng> <ngang>/<nở hậu> <dài> <giá> tỷ <phường> <quận>."""
    out = []
    for m in re.finditer(CODE_RE, text):
        out.append({"street": m.group(1).strip(" -–,"), "area": _f(m.group(2)), "floors": int(m.group(3)) if m.group(3).isdigit() else 0,   # "C4" = nhà cấp 4
                    "cap4": not m.group(3).isdigit(),
                    "w": _f(m.group(4)), "back": _f(m.group(5)) if m.group(5) else None, "l": _f(m.group(6)),
                    "price": _f(m.group(7)), "tail": m.group(8).strip()})
    return out


def _accents(s):
    return sum(1 for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) == "Mn") + s.count("đ") + s.count("Đ")


def _best_spelling(cands):
    """Cùng 1 tên mà OCR đọc nhiều kiểu dấu ("Luy Ban Bich", "Luỹ Bán Bích"): lấy tên hay gặp nhất (bỏ dấu),
    viết theo bản đủ dấu nhất."""
    cands = [c for c in cands if c]
    if not cands:
        return None
    keys = [strip_accents(c).lower() for c in cands]
    best = max(set(keys), key=lambda k: (keys.count(k), len(k)))
    return max((c for c, k in zip(cands, keys) if k == best), key=_accents)


def _respell(name, text):
    """OCR đọc tên lúc đủ dấu lúc thiếu ("Dương Van Dương" ở dòng chữ xanh, "DƯƠNG VĂN DƯƠNG" ở dòng tiêu đề):
    tìm mọi chỗ có tên đó trong tin (bỏ dấu, không kể hoa thường) và lấy bản đủ dấu nhất."""
    if not name or re.search(r"\d", name):
        return name
    plain = strip_accents(text).lower()
    if len(plain) == len(text):
        pat = r"\b" + r"[ \t]+".join(re.escape(w) for w in strip_accents(name).lower().split()) + r"\b"
        for m in re.finditer(pat, plain):
            got = " ".join(w[:1].upper() + w[1:].lower() for w in text[m.start():m.end()].split())
            # ghép từng chữ: "Trương Hoang Thanh" + "Truong Hoàng Thanh" -> "Trương Hoàng Thanh"
            ws, gs = name.split(), got.split()
            if len(ws) == len(gs):
                name = " ".join(b if _accents(b) > _accents(a) else a for a, b in zip(ws, gs))
    # chữ đệm "Văn" (Dương Văn Dương, Lê Văn Sỹ...) hay bị rơi dấu ă
    return re.sub(r"(?<=\w )Van(?= \w)", "Văn", name)


# dòng nội bộ của môi giới trong tin đăng: liên hệ, hoa hồng, dẫn khách, giá và lịch sử giảm giá, link
PRIVATE_RE = (r"^\d{1,2}:\d\d\b|(?:\d[\s.\-]?){9,}|https?:|www\.|\.com|facebook|zalo|messenger|\bsdt\b|lien he|hdmg|\bh\s?\d(?:[.,]?\d+)?\s?%"
              r"|hoa hong|chuyen gia|uvdc|uvcg|dau chu|tro thu|\bteam\b|dan khach|yccc|cap nhat|chi tiet|trang chu|bi kip"
              r"|tuan 123|\d\s*(?:ty|ti|trieu|tr)\b|x{2,}\s*ty|\bty\.|chao moi|gia chao|giam|send_source|\bgui\b.{0,40}\btruoc\b")


def public_text(text, limit=3000):
    """Phần mô tả căn nhà trong tin đăng, bỏ dòng mã tin (có số nhà), giá và liên hệ: gửi AI viết tiêu đề."""
    out = []
    for ln in (text or "").splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if len(ln) < 6 or re.search(PRIVATE_RE, strip_accents(ln).lower()) or \
                re.match(r"\W*\d+(?:[./]\d+)*[A-Z]?\d*\s+.{3,60}?\s\d+(?:[.,]\d+)?\s+\S+\s+\d", ln):
            continue
        out.append(ln)
    return "\n".join(out)[:limit]


def parse_facts(text, log=None):
    """Thông tin căn nhà từ tin đăng: đường, phường, quận, kích thước, diện tích, tầng, phòng ngủ, giá,
    điểm mạnh (dòng tiêu đề giữa), loại nhà (chữ đỏ ở form), điểm cộng."""
    if not text or not text.strip():
        return {}
    low = text.lower()
    F = {}
    p = _price(low, log)
    if p:
        F["price"] = p
    d = _dims(low)
    if d:
        F["dims"] = d[:2]
        if d[2]:
            F["dims_approx"] = True
    m = re.search(r"(?:công nhận|cn|diện tích|dt)[^\n\d]{0,10}" + NUM + r"\s*(?:m2|m²|mét vuông)", low) or \
        re.search(NUM + r"\s*(?:m2|m²|mét vuông)", low)
    if m:
        v = _f(m.group(1))
        if 10 <= v <= 5000:
            F["area"] = v
    if not re.search(r"công nhận|\bcn\b", low):
        # máy đọc ảnh có thể nhầm 1 chỗ ("83M2" thành "85M2"): gom mọi chỗ ghi diện tích, lấy số lặp nhiều nhất,
        # bằng nhau thì lấy số gần ngang x dài nhất
        cands = [_f(x) for x in re.findall(NUM + r"\s*(?:m2|m²|mét vuông)", low)] \
            + [_f(x) for x in re.findall(r"(?:diện tích|dt)\W{0,4}" + NUM + r"\s*m\W", low) if not re.search(r"ngang", x)] \
            + [c["area"] for c in _code_lines(text)]
        cands = [v for v in cands if 10 <= v <= 5000]
        wl = d[0] * d[1] if d else None
        if len(set(cands)) > 1:
            best = max(cands, key=lambda v: (cands.count(v), -abs(v - wl) if wl else 0))
            if log and best != F.get("area"):
                log(f"Diện tích trong ảnh tin không khớp nhau ({', '.join(_fmt(v) for v in sorted(set(cands)))}): lấy {_fmt(best)}m²")
            F["area"] = best
    n, struct = _floors(low)
    if n:
        F["floors"] = n
    if struct:
        F["structure"] = struct
    m = re.search(r"(\d{1,2})\s*(?:pn\b|phòng\s+ngủ)", low)
    if m:
        F["rooms"] = int(m.group(1))
    codes = _code_lines(text)
    heads = codes or _heads(text, F.get("dims"))
    st = _street(text)
    if heads:
        # dòng mã tin luôn ghi đúng đường của căn nhà; "đường / phố X" trong mô tả có thể là đường gần đó.
        # Hai tên na ná nhau là máy đọc lệch vài chữ: giữ tên trong mô tả như trước
        import difflib
        ck, sk = strip_accents(heads[0]["street"]).lower().strip(), strip_accents(st or "").lower()
        if st and re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}", ck) and ck not in sk and sk not in ck and \
                difflib.SequenceMatcher(None, ck, sk).ratio() < 0.7:
            st = None
    if not st and heads:
        # tên đường trong dòng mã tin, thêm cả "Ra Mặt Tiền Luỹ Bán Bích -" ở dòng tiêu đề (thường đủ dấu hơn)
        key = strip_accents(heads[0]["street"]).lower()
        alts = [c["street"] for c in heads]
        for m in re.finditer(r"(?i)mặt tiền[ \t]+((?:[^\W\d_]+[ \t]?){1,4})", text):
            cand = " ".join(m.group(1).split()[:len(key.split())])
            if strip_accents(cand).lower() == key:
                alts.append(cand)
        st = _best_spelling([a for a in alts if strip_accents(a).lower() == key]) or heads[0]["street"]
        st = " ".join(w[:1].upper() + w[1:] for w in st.split())
    if st:
        F["street"] = _respell(st, text)
    di = _district(text)
    if di:
        F["district"] = di
    if F.get("street"):
        import duong
        F["street"] = duong.spell(F["street"], di)   # đủ dấu theo tên đường thật: "Tan Hoa Dong" -> "Tân Hòa Đông"
    wd = None
    if heads and di:
        # phường = chữ giữa "tỷ" và tên quận trong dòng mã tin
        kd = strip_accents(di).lower()
        cands = []
        for c in heads:
            ws = c["tail"].split()[:6]
            for n in range(len(ws), 0, -1):
                if strip_accents(" ".join(ws[n - len(di.split()):n])).lower() == kd and n > len(di.split()):
                    cands.append(" ".join(ws[:n - len(di.split())]))
                    break
        wd = _best_spelling(cands)
    wd = re.sub(r"(?i)^(?:phường|phuong|p\.)\s+(?=\D)", "", wd) if wd else wd     # mã tin ghi cả chữ "Phường Tân Quý"
    wd = fix_ward(wd or _ward(text, di), di)
    if wd:
        F["ward"] = wd
    if codes:
        c = codes[-1]
        F.setdefault("area", c["area"]) if 10 <= c["area"] <= 5000 else None
        if F.get("dims") and abs(c["w"] - F["dims"][0]) < 0.06 and 0.05 < abs(c["l"] - F["dims"][1]) <= 1.5:
            F["dims_ma_tin"] = (c["w"], c["l"])     # mã tin ghi 12.2, mô tả ghi 12.5: chờ nghe người nói rồi chọn
        if "dims" not in F and 2 <= c["w"] <= 40 and 4 <= c["l"] <= 120:
            F["dims"] = (c["w"], c["l"])
        if 1 <= c["floors"] <= 15:
            # số tầng trong mã tin là số chủ nhà đăng (tính cả sân thượng): tin hơn đếm "1 trệt 2 lầu"
            # máy đọc ảnh hay nhầm "3 lầu" thành "5 lầu": tin có ghi "N tầng" đúng bằng mã tin, hoặc đếm dư
            # hơn 1 tầng thì theo mã tin, và sửa lại số lầu cho khớp
            said = {int(x) for x in re.findall(r"\b(\d{1,2})\s*tầng\b(?!\s*(?:lầu|lửng|hầm))", low)}
            have = F.get("floors") or 0
            if have > c["floors"] and (said == {c["floors"]} or have > c["floors"] + 1):
                if log:
                    log(f"Số tầng trong ảnh tin không khớp nhau: mã tin {c['floors']}, mô tả {have}. Lấy {c['floors']}")
                F["floors"] = c["floors"]
                ms = re.search(r"(\d) Lầu", F.get("structure") or "")
                lau = int(ms.group(1)) - (have - c["floors"]) if ms else 0
                if lau > 0:
                    F["structure"] = F["structure"].replace(ms.group(0), f"{lau} Lầu")
                else:
                    F.pop("structure", None)
            else:
                F["floors"] = max(have, c["floors"])
        F.setdefault("price", c["price"])
    elif F.get("floors"):
        # tin ghi "4 TẦNG" (OCR mất dấu: "4 TANG"), đếm "1 trệt 2 lầu" mới 3 vì chưa tính sân thượng: theo số chủ nhà ghi
        up = F["floors"] + 1
        said = any(h.get("floors") == up for h in heads) or \
            re.search(rf"\b{up}\s*tang\b(?!\s*(?:lau|lung|ham))", strip_accents(low))
        if said and F.get("structure") and re.search(r"san thuong|\btum\b", strip_accents(low)):
            F["floors"] = up
    if F.get("floors", 0) <= 1 and re.search(r"(?:nhà )c[aấ]p 4\b", low) and not re.search(r"\d\s*(?:lầu|trệt|lửng)", low):
        F["cap4"] = True
    if not F.get("floors") and ((codes and codes[-1]["cap4"]) or re.search(r"(?:kết cấu|hiện trạng)\W{0,3}(?:nhà )?cấp 4\b", low)):
        F["cap4"] = True
    m = re.search(r"nở hậu\s*" + NUM, low)
    back = _f(m.group(1)) if m else (codes[-1]["back"] if codes and codes[-1]["back"] else None)
    if F.get("dims") and back and back > F["dims"][0] and back <= 2 * F["dims"][0]:
        F["dims_back"] = back
    ht = house_type(re.sub(r"\s+", " ", low))   # "ô tô ngủ / trong nhà" bị xuống dòng giữa chừng
    if ht:
        F["strong"], F["loai"] = ht
    ex = []
    for pat, lab in EXTRAS:
        m = re.search(pat, low)
        if m and not (lab.startswith("Hẻm") and any(e.startswith("Hẻm") for e in ex)):
            ex.append(lab.format(*m.groups()))
    F["extras"] = ex[:2]
    lm = _landmark(text)
    if lm:
        # "GẦN CHỢ TÂN KY TÂN QUY" -> "... TÂN KỲ TÂN QUÝ": đủ dấu theo tên đường thật
        import duong
        ws = lm.split()
        for n in (4, 3):
            if len(ws) > n:
                got = duong.spell(" ".join(w.capitalize() for w in ws[-n:]), F.get("district"))
                if strip_accents(got).upper() == strip_accents(" ".join(ws[-n:])) and _accents(got) >= _accents(" ".join(ws[-n:])):
                    ws[-n:] = got.upper().split()
                    break
        lm = " ".join(ws)
        F["landmark"] = lm
        # phường đọc nhầm từ cụm tiện ích ("Kế bên AEON Tân Phú") thì bỏ; tên phường có thật
        # ("đối diện công viên Tây Thạnh, P.Tây Thạnh") thì giữ
        if F.get("ward") and F["ward"].upper() in lm and \
                (canon_ward(F["ward"].split())[1] != len(F["ward"].split()) or
                 strip_accents(F["ward"]).lower() == strip_accents(F.get("district") or "").lower()):
            del F["ward"]
    return F


def describe(F):
    """1 dòng cho nhật ký (không có số nhà, số điện thoại)."""
    bits = []
    if F.get("street"):
        bits.append("Đường " + F["street"])
    if F.get("ward"):
        bits.append("P." + F["ward"])
    if F.get("district"):
        bits.append(("Quận " if F["district"].isdigit() else "") + F["district"])
    if F.get("dims"):
        bits.append(f"{_fmt(F['dims'][0])}x{_fmt(F['dims'][1])}m")
    if F.get("area"):
        bits.append(f"{_fmt(F['area'])}m²")
    if F.get("floors"):
        bits.append(f"{F['floors']} tầng")
    if F.get("rooms"):
        bits.append(f"{F['rooms']}PN")
    if F.get("price"):
        bits.append(f"giá {_fmt(F['price'])} tỷ")
    if F.get("strong"):
        bits.append(F["strong"])
    if F.get("landmark"):
        bits.append(F["landmark"])
    return ", ".join(bits)


def to_highlights(F):
    """Đổi thông tin tin đăng sang dạng 'chữ nhấn' của pipeline (chưa có mốc giờ: t = None)."""
    H = []
    def add(kind, text, **kw):
        H.append(dict(kind=kind, t=None, text=text, src="info", **kw))
    if F.get("street"):
        add("street", "Đường " + F["street"])
    if F.get("district"):
        add("district", "Quận " + F["district"])
    if F.get("ward"):
        add("ward", "Phường " + F["ward"])
    if F.get("dims"):
        w = _fmt(F['dims'][0]) + (f"/{_fmt(F['dims_back'])}" if F.get("dims_back") else "")
        add("dims", f"{w}x{_fmt(F['dims'][1])}m")
    if F.get("area"):
        add("area", f"{_fmt(F['area'])} m²")
    if F.get("floors"):
        add("floors", f"{F['floors']} Tầng", value=F["floors"], structure=F.get("structure"))
    if F.get("rooms"):
        add("rooms", f"{F['rooms']} Phòng ngủ")
    if F.get("price"):
        add("price", f"{_fmt(F['price'])} Ty", value=F["price"])
    if F.get("strong"):
        add("strong", F["strong"], loai=F.get("loai", ""))
    if F.get("extras"):
        add("extras", " • ".join(F["extras"]))
    if F.get("landmark"):
        add("landmark", F["landmark"])
    return H


def chon_kich_thuoc(F, words, log=None):
    """Dòng mã tin và phần mô tả ghi chiều dài khác nhau (12.2 / 12.5): lấy số mà người trong video nói."""
    alt = (F or {}).get("dims_ma_tin")
    if not alt:
        return F
    said = {t.strip(".,!?…").replace(",", ".") for w in words for t in w["w"].split()}
    if _fmt(alt[1]) in said and _fmt(F["dims"][1]) not in said:
        if log:
            log(f"Chiều dài trong tin ghi 2 số ({_fmt(alt[1])} và {_fmt(F['dims'][1])}): lấy {_fmt(alt[1])} theo lời nói")
        F["dims"] = tuple(alt)
    return F


def merge(speech, F):
    """Thông tin tin đăng THẮNG lời nói (giá mới nhất, tên đường đúng chính tả), nhưng giữ mốc giờ
    người review nói tới ý đó để khung giá / thẻ / bản đồ hiện đúng lúc."""
    if not F:
        return speech
    info = to_highlights(F)
    for h in info:   # tin đăng chỉ ghi "3 tầng", người nói rõ "1 trệt 2 lầu" (cùng số tầng): giữ cách nói rõ hơn
        if h["kind"] == "floors" and not h.get("structure"):
            h["structure"] = next((s.get("structure") for s in speech if s["kind"] == "floors" and s.get("structure")
                                   and s.get("value") == h["value"]), None)
    kinds = {h["kind"] for h in info}
    out = [h for h in speech if h["kind"] not in kinds and not (h["kind"] == "district" and
                                                               h["text"].lower().startswith("phường"))]
    for h in info:
        times = [s["t"] for s in speech if s["kind"] == h["kind"]]
        if h["kind"] == "ward":
            times = [s["t"] for s in speech if s["kind"] == "district" and s["text"].lower().startswith("phường")]
        h["t"] = times[0] if times else 0.0
        out.append(h)
    out.sort(key=lambda x: x["t"])
    return out
