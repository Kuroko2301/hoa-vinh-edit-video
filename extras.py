"""Phần thêm của Hoa Vinh Edit Video, bật/tắt bằng skill.json:

- mask:      che số nhà, biển số, số điện thoại (dò chữ số bằng OCR rồi làm mờ) + vùng che tay
- price_box: khung giá hiện vài giây lúc người review đọc giá
- spec_card: thẻ thông số (ngang x dài, tầng, phòng ngủ, diện tích...)
- map:       bản đồ OpenStreetMap có ghim, lấy theo tên đường + quận người review nói
- sfx:       âm thanh hiệu ứng lấy từ skill ZIP, tự đặt ở tiêu đề / chữ nhấn / B-roll / giá / form
"""
import io
import json
import math
import os
import re
import unicodedata
import subprocess
import time
import urllib.parse
import urllib.request

UA = "HoaVinhEditVideo/1.0 (+https://github.com/Kuroko2301/hoa-vinh-edit-video)"


# ================================================================ chung ====
def hexc(h, a=255):
    h = (h or "#FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def find_font(dirs, prefer=("BeVietnamPro-Black.ttf", "BeVietnamPro_900Black.ttf")):
    """Tìm font theo tên tệp, hoặc theo đoạn tên (vd 'InterDisplay-Black')."""
    prefer = [p for p in ([prefer] if isinstance(prefer, str) else prefer) if p]
    files = []
    for d in dirs or []:
        if os.path.isdir(d):
            for r, _, fs in os.walk(d):
                files += [os.path.join(r, f) for f in fs if f.lower().endswith((".ttf", ".otf"))]
    for p in prefer:
        for f in files:
            if os.path.basename(f).lower() == p.lower():
                return f
        key = re.sub(r"[\s_\-]", "", p.lower()).replace(".ttf", "").replace(".otf", "")
        for f in files:
            if key and key in re.sub(r"[\s_\-]", "", os.path.basename(f).lower()):
                return f
    for f in files:
        if "black" in f.lower():
            return f
    return files[0] if files else None


def pil_font(path, size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def fit_font(path, text, size, max_w):
    f = pil_font(path, size)
    while size > 20 and f.getlength(text) > max_w:
        size -= 4
        f = pil_font(path, size)
    return f


def strip_kind(text):
    return re.sub(r"^(Đường|Phố|Quận|Huyện|Phường|Hướng)\s+", "", text or "").strip()


def last_of(highlights, kind, before=None):
    xs = [h for h in highlights if h["kind"] == kind and (before is None or h["t"] < before)]
    return xs[-1] if xs else None


def fit_gap(t0, L, busy, min_len=1.4):
    """Dời / rút ngắn khoảng [t0, t0+L] để không chồng lên khung khác đang hiện."""
    for b0, b1 in sorted(busy):
        if b0 <= t0 < b1:
            t0 = b1 + 0.1
        elif t0 < b0 < t0 + L:
            if b0 - 0.1 - t0 >= min_len:
                L = b0 - 0.1 - t0
            else:
                t0 = b1 + 0.1
    return t0, L


def first_of(highlights, kinds, after=0.0, before=None):
    for h in highlights:
        if h["kind"] in kinds and h["t"] >= after and (before is None or h["t"] < before):
            return h
    return None


def resolve(cfg_section, key, dirs):
    """Đổi tên tệp trong skill.json (vd 'sfx/pop.mp3') thành đường dẫn thật."""
    v = (cfg_section or {}).get(key) if isinstance(cfg_section, dict) else cfg_section
    return resolve_path(v, dirs)


def resolve_path(v, dirs):
    if not v:
        return ""
    if os.path.isabs(v) and os.path.exists(v):
        return v
    for d in dirs or []:
        p = os.path.join(d, v)
        if os.path.exists(p):
            return p
    base = os.path.basename(v).lower()
    for d in dirs or []:
        for r, _, fs in os.walk(d):
            for f in fs:
                if f.lower() == base:
                    return os.path.join(r, f)
    return ""


# ============================================================ che số ======
_OCR = None


def _ocr():
    global _OCR
    if _OCR is None:
        try:  # rapidocr 3.x (bản mới)
            from rapidocr import RapidOCR
            eng = RapidOCR(params={"Global.log_level": "error"}) if _accepts_params(RapidOCR) else RapidOCR()

            def run(img):
                r = eng(img)
                if r is None or getattr(r, "boxes", None) is None:
                    return []
                return [(b.tolist(), t, float(c)) for b, t, c in zip(r.boxes, r.txts, r.scores)]
        except ImportError:  # bản cũ rapidocr_onnxruntime
            from rapidocr_onnxruntime import RapidOCR
            eng = RapidOCR()

            def run(img):
                res, _ = eng(img)
                return res or []
        _OCR = run
    return _OCR


def _accepts_params(cls):
    import inspect
    try:
        return "params" in inspect.signature(cls.__init__).parameters
    except (TypeError, ValueError):
        return False


# Biển số xe VN: 51G-123.45, 59A1-234.56, 30E 12345, 2 dòng "59-A1" / "234.56"
_PLATE = re.compile(r"\d{2}[-\s.]?[A-Z]{1,2}\d?[-\s.]?(\d{3}\.?\d{1,2})?$")
_PLATE_LOW = re.compile(r"^\d{3}\.\d{2}$|^\d{4,5}$")
# Số nhà: 123, 12A, 123/45, 45/2/1B, "Số 45", "SN 12"
_HOUSE = re.compile(r"^(SO|SN|NO\.?|NHA)?\s*\d{1,4}[A-Z]?(\s*/\s*\d{1,4}[A-Z]?){0,3}$")
# Chữ thông số / giá trên bảng, tiêu đề: không phải thông tin riêng tư
_SPEC = re.compile(r"\d\s*[x×*]\s*\d|\bm2\b|m²|tang|\bty\b|\bty\.|trieu|ty\s*$|%|phong|\bpn\b|\bwc\b|"
                   r"km|\bnam\b|gio|phut|\d{1,2}:\d{2}")


def _ascii(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D")


def classify_text(txt, min_digits=2):
    """Loại chữ cần che: "phone", "plate", "house" hoặc "" (không che)."""
    raw = (txt or "").strip()
    t = re.sub(r"\s+", "", raw)
    d = sum(c.isdigit() for c in t)
    if d == 0:
        return ""
    up = _ascii(raw).upper()
    low = _ascii(raw).lower()
    # SĐT: 9–11 số, có thể có chấm/gạch/cách, đầu 0 hoặc 84 (kể cả "Hotline: 0909...")
    for m in re.finditer(r"(\+?84|0)[\d\s.\-]{8,15}", raw):
        if 9 <= sum(c.isdigit() for c in m.group(0)) <= 12:
            return "phone"
    compact = re.sub(r"\s+", "", up)
    if _PLATE.fullmatch(compact) and d >= 2 or _PLATE_LOW.fullmatch(compact):
        return "plate"
    if _SPEC.search(low):
        return ""
    if _HOUSE.fullmatch(up.strip()) and (d >= min_digits or "/" in up or re.match(r"^(SO|SN|NHA)", up)):
        return "house"
    if d < min_digits:
        return ""
    ok = sum(c.isdigit() or c in "-./,:" or (c.isalpha() and c.isupper()) for c in t)
    return "other" if ok / max(1, len(t)) >= 0.7 else ""


def sensitive(txt, min_digits=2):
    """Chữ có phải số nhà / biển số / số điện thoại không."""
    return bool(classify_text(txt, min_digits))


def _tiles(H, W, ov=70):
    """Chia khung thành ô nhỏ có chồng mép (dọc 1080x1920: 2 cột x 4 hàng) để OCR thấy được
    chữ nhỏ như bảng số nhà ở xa; khung ngang chia 3 cột x 2 hàng."""
    cols, rows = (2, 4) if H > W * 1.2 else (3, 2)
    if max(H, W) <= 900:
        cols, rows = 1, 1
    tw, th = W // cols, H // rows
    for r in range(rows):
        for c in range(cols):
            yield max(0, c * tw - ov), max(0, r * th - ov), min(W, (c + 1) * tw + ov), min(H, (r + 1) * th + ov)


def _tiles_fine(H, W, ov=40):
    """Ô nhỏ 4 x 6 ở phần giữa khung: thấy được bảng số nhà bé xíu ("29" trên trụ cổng, cao ~35 px)."""
    if max(H, W) <= 900:
        return
    y0, y1 = int(H * 0.2), int(H * 0.85)
    tw, th = W // 4, (y1 - y0) // 6
    for r in range(6):
        for c in range(4):
            yield (max(0, c * tw - ov), y0 + r * th - ov, min(W, (c + 1) * tw + ov),
                   min(H, y0 + (r + 1) * th + ov))


def _pattern_like(txt, bh, y1, H, kind="house"):
    """Hoa văn gạch lát vỉa hè / sàn hay bị OCR đọc thành "888", "1838", "08886" (căn Lũy Bán Bích 17/12:
    cả nửa dưới khung bị làm mờ suốt video). Biển số xe thật chữ nhỏ (< 3% chiều cao khung) nên chỉ coi là
    hoa văn khi chữ to; số nhà thật không phải 1 chữ số lặp lại, không cao tới 1/10 khung, không nằm sát đáy."""
    d = re.sub(r"\D", "", txt or "")
    letters = re.search(r"[A-Za-z]", txt or "") is not None
    big = bh > (0.03 if kind == "plate" else 0.018) * H
    if len(d) >= 3 and len(set(d)) == 1 and big:
        return True
    # gần hết là 8/0 (hình hoa văn tròn), không chữ cái, không "/" như số hẻm
    if len(d) >= 3 and not letters and "/" not in txt and sum(c in "80" for c in d) >= 0.6 * len(d) and big:
        return True
    if bh > 0.1 * H:
        return True
    return bh > 0.055 * H and y1 > 0.78 * H


_GIA_K = re.compile(r"^\d{1,3}\s*[Kk]$")
_NAM = re.compile(r"^[A-Z]{0,5}(1[89]\d\d|20[0-3]\d)$")   # kể cả "E1906" đọc dính chữ SINCE


def _not_private(txt, box, items, heads):
    """Chữ có số nhưng không phải thông tin riêng tư (căn Trương Hoàng Thanh 30/12): giá "25K" trên bảng quán,
    năm "SINCE 1906" thêu trên nón người nói, mã trạm điện "CHOF162902 / 000034" trên cột."""
    t = re.sub(r"\s+", "", txt or "")
    x0, y0, x1, y1 = box
    h = y1 - y0
    if _GIA_K.match(t):
        # biển số 2 dòng "51K" / "123.45" luôn có dòng số ngay dưới
        return not any(sum(c.isdigit() for c in o[1]) >= 3 and -0.4 * h <= o[0][1] - y1 <= 1.2 * h
                       and min(x1, o[0][2]) > max(x0, o[0][0]) for o in items)
    if re.match(r"^000\d{2,4}$|^\d0{4,}\d?$", t) or re.match(r"^[A-Z]{3,}\d{4,}$", t):
        return True
    # cả mẩu đọc thiếu ("190") nằm đè lên chỗ đã đọc đủ "1906"
    if _NAM.match(t) or any(_NAM.match(o[1].strip()) and o[2] >= 0.8 and _inside(box, o[0], 12) for o in items):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return any(a <= cx <= c and b <= cy <= d for a, b, c, d in heads())
    return False


def _reread(img, box, txt, heads):
    """OCR chưa chắc (hoa văn cổng, lá cây hay bị đọc thành "59", "2AC5AR"): phóng to đúng chỗ đó đọc lại.
    Số thật đọc lại vẫn ra số tương tự, hoa văn thì không."""
    import cv2
    H, W = img.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    m = max(24, int(1.2 * (y1 - y0)))
    crop = img[max(0, y0 - m):min(H, y1 + m), max(0, x0 - m):min(W, x1 + m)]
    if min(crop.shape[:2]) < 8:
        return False
    k = min(4.0, max(1.5, 480 / max(crop.shape[:2])))
    want = re.sub(r"\D", "", txt)
    try:
        res = _ocr()(cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC))
    except Exception:  # noqa: BLE001
        return True
    for _, t, c in res or []:
        if _NAM.match(t.strip()) and _not_private(t, box, [], heads):
            return False
        d = re.sub(r"\D", "", t)
        if len(want) < 2 and d and float(c) >= 0.6:      # bảng dò theo màu, chưa đọc được đủ số
            return True
        if float(c) >= 0.8 and len(d) >= 2 and any(want[i:i + 2] in d for i in range(len(want) - 1)):
            return True
    return False


def _blue_plates(img_bgr):
    """Bảng số nhà men xanh chữ trắng, dò theo màu: bảng bị hoa / dây điện che một phần thì OCR không đọc
    ra số nhưng người xem vẫn đọc được. Xanh men (H 110–120) khác xanh trời, bạt, xe (H 104–107)."""
    import cv2
    import numpy as np
    H, W = img_bgr.shape[:2]
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    ker = np.ones((9, 9), np.uint8)
    m = cv2.inRange(hsv, (104, 120, 45), (126, 255, 215))
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, ker), cv2.MORPH_OPEN, ker)
    out = []
    for x, y, w, h, a in cv2.connectedComponentsWithStats(m)[2][1:]:
        cham = x <= 1 or x + w >= W - 1     # bảng đang ló nửa chừng ở mép khung
        if not (20 <= w <= 0.3 * W and 14 <= h <= 0.12 * H and (0.4 if cham else 1.0) <= w / h <= 2.4 and a >= 0.68 * w * h):
            continue
        r = hsv[y:y + h, x:x + w]
        white = (r[..., 1] < 90) & (r[..., 2] > 130)
        inner = white[h // 5:h - h // 5, w // 6:w - w // 6].mean()
        hue = float(np.median(r[..., 0][m[y:y + h, x:x + w] > 0]))
        if hue >= 110 and 0.15 <= white.mean() <= 0.55 and inner >= 0.18:
            box = (int(x), int(y), int(x + w), int(y + h))
            # bảng ở xa quá nhỏ: màu xanh chưa đủ chắc, phóng to đọc thấy số mới che
            if h >= 24 and w >= (20 if cham else 34) or _has_digit(img_bgr, box):
                out.append(box)
    return out


def _has_digit(img, box):
    import cv2
    x0, y0, x1, y1 = box
    m = 14
    crop = img[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m]
    try:
        res = _ocr()(cv2.resize(crop, None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC))
    except Exception:  # noqa: BLE001
        return False
    return any(float(c) >= 0.6 and re.search(r"\d", t) for _, t, c in res or [])


def _ocr_items(img_bgr, fine=False):
    """OCR cả khung theo ô: [((x0, y0, x1, y1), chữ, độ chắc)]."""
    H, W = img_bgr.shape[:2]
    out = []
    for ox, oy, ex, ey in list(_tiles(H, W)) + (list(_tiles_fine(H, W)) if fine else []):
        try:
            res = _ocr()(img_bgr[oy:ey, ox:ex])
        except Exception:  # noqa: BLE001
            res = None
        for item in res or []:
            xs = [p[0] + ox for p in item[0]]
            ys = [p[1] + oy for p in item[0]]
            out.append(((min(xs), min(ys), max(xs), max(ys)), item[1], float(item[2])))
    return out


_HEADS = {}


def _heads(img):
    """Vùng đầu người (mặt + nón / tóc) đủ lớn, để không coi chữ thêu trên nón là số cần che."""
    H, W = img.shape[:2]
    if (W, H) not in _HEADS:
        _HEADS[(W, H)] = _face_finder(W, H)
    f = _HEADS[(W, H)]
    return [(x - 0.4 * w, y - 0.8 * h, x + 1.4 * w, y + h) for x, y, w, h in (f(img) if f else []) if w >= 0.08 * W]


def _noi_o(x0, y0, x1, y1, W, H, pad, kind):
    """Nới ô sát chữ ra một chút để che mất luôn viền bảng. Nới theo chiều cao chữ (không theo chiều ngang:
    chữ dài như biển số xe mà nới theo bề ngang thì ô mờ tràn sang người đứng cạnh)."""
    bw, bh = x1 - x0, y1 - y0
    k = pad * (1.6 if kind in ("plate", "phone") else 1.0)
    px = bh * (0.5 + k) + min(bw, 4 * bh) * pad * 0.5 + 8
    py = bh * k + 8
    return [max(0, int(x0 - px)), max(0, int(y0 - py)), min(W, int(x1 + px)), min(H, int(y1 + py))]


def _so_cut(items, W, H, min_conf=0.45):
    """Chữ số bị mép trái / phải khung cắt ngang ("94" chỉ còn "9"): quá ít số nên classify_text bỏ qua.
    Trả [(ô sát chữ, số, "phai" | "trai")]; có che hay không thì _che_mep quyết."""
    out = []
    for (x0, y0, x1, y1), txt, conf in items:
        d = re.sub(r"[\s/.\-]", "", txt or "")
        if conf < min_conf or not re.fullmatch(r"\d", d) or not 14 <= y1 - y0 <= 0.1 * H:
            continue
        if x1 >= W - 4:
            out.append(((x0, y0, W, y1), d, "phai"))
        elif x0 <= 4:
            out.append(((0, y0, x1, y1), d, "trai"))
    return out


def _che_mep(nhip, step, n, cuts, pad, W, H):
    """Che phần số nhà còn sót ở mép khung (căn Lê Cao Lãng 02/01/2027: "94" trôi ra mép phải còn "9").
    Chỉ che khi chính video đó đã đọc được số nhà đủ (ít nhất 2 nhịp) bắt đầu / kết thúc bằng chữ số này và
    cao gần bằng. nhip = [(khung, các ô dò được, các số bị cắt)]. Trả {khung: [ô]}."""
    du = {}
    for _, bs, _ in nhip:
        for so, h in {(re.sub(r"\D", "", b[4]), round(b[6][3] - b[6][1])) for b in bs if b[5] == "house"}:
            if len(so) >= 2:
                du.setdefault(so, []).append(h)
    du = {so: hs for so, hs in du.items() if len(hs) >= 2}
    ra = {}
    for k, (i, _, cut) in enumerate(nhip):
        for (x0, y0, x1, y1), d, ben in cut:
            h = y1 - y0
            if not any((so.startswith(d) if ben == "phai" else so.endswith(d)) and 0.5 * min(hs) <= h <= 2 * max(hs)
                       for so, hs in du.items()):
                continue
            o = _noi_o(x0, y0, x1, y1, W, H, pad, "house")
            ra.setdefault(i, []).append(o)
            # tới nhịp dò kề bên: số trôi dần nên lấy ô trùm cả 2 chỗ; nhịp kề không thấy thì giữ nguyên ô
            for kk, buoc in ((k - 1, -1), (k + 1, 1)):
                toi = nhip[kk][0] if 0 <= kk < len(nhip) else (n if buoc > 0 else -1)
                o2 = list(o)
                if 0 <= kk < len(nhip):
                    for b in [_noi_o(*c[0], W, H, pad, "house") for c in nhip[kk][2] if c[2] == ben] + \
                            [b for b in nhip[kk][1] if b[5] == "house"]:
                        if abs(b[1] - o[1]) < 1.5 * h and (b[2] >= W - 3 * h if ben == "phai" else b[0] <= 3 * h):
                            o2 = [min(o2[0], b[0]), min(o2[1], b[1]), max(o2[2], b[2]), max(o2[3], b[3])]
                j = i
                for _ in range(step):
                    if (j + 1 if buoc > 0 else j) in cuts:      # qua cảnh khác thì thôi
                        break
                    j += buoc
                    if j == toi or not 0 <= j < n:
                        break
                    ra.setdefault(j, []).append(o2)
    return ra


def detect_boxes(img_bgr, min_digits=2, pad=0.35, min_conf=0.45, fine=False, blue=False, cut=None):
    """Dò vùng chữ số trên 1 khung hình (chia ô nhỏ cho OCR nhìn rõ chữ nhỏ).
    Trả về [x0, y0, x1, y1, chữ, loại]. `cut`: list nhận thêm các chữ số bị mép khung cắt ngang (_so_cut)."""
    H, W = img_bgr.shape[:2]
    out = []
    items = _ocr_items(img_bgr, fine)
    if cut is not None:
        cut += _so_cut(items, W, H, min_conf)
    memo = []

    def heads():
        if not memo:
            memo.append(_heads(img_bgr))
        return memo[0]

    for (x0, y0, x1, y1), txt, conf in items:
        kind = classify_text(txt, min_digits) if conf >= min_conf else ""
        if not kind:
            continue
        bh = y1 - y0
        if kind != "phone" and _pattern_like(txt, bh, y1, H, kind):
            continue
        if kind != "phone" and _not_private(txt, (x0, y0, x1, y1), items, heads):
            continue
        # chữ đọc lơ mơ ngay trên đầu / nón người nói: hình thêu, không phải số nhà
        if conf < 0.8 and kind in ("other", "house") and any(
                p <= (x0 + x1) / 2 <= r and q <= (y0 + y1) / 2 <= t for p, q, r, t in heads()):
            continue
        if conf < 0.8 and not _reread(img_bgr, (x0, y0, x1, y1), txt, heads):
            continue
        box = _noi_o(x0, y0, x1, y1, W, H, pad, kind) + [txt, kind, (float(x0), float(y0), float(x1), float(y1))]
        # bỏ chỗ trùng giữa các ô chồng mép (giữ khung lớn hơn)
        dup = next((o for o in out if _iou(box, o) > 0.3 or _inside(box, o) or _inside(o, box)), None)
        if dup is None:
            out.append(box)
        else:
            dup[:4] = [min(dup[0], box[0]), min(dup[1], box[1]), max(dup[2], box[2]), max(dup[3], box[3])]
            a, b = dup[6], box[6]
            dup[6] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
    for x0, y0, x1, y1 in _blue_plates(img_bgr) if blue else []:
        k = 0.2 * (y1 - y0) + 8
        box = [max(0, int(x0 - k)), max(0, int(y0 - k)), min(W, int(x1 + k)), min(H, int(y1 + k)), "bảng xanh", "house",
               (float(x0), float(y0), float(x1), float(y1))]
        if not any(_inside(box, o) for o in out):
            out.append(box)
    return out


def _inside(a, b, tol=6):
    return a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[2] <= b[2] + tol and a[3] <= b[3] + tol


def _iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def _match(g, tmpl, box, s, grow=0.8, min_score=0.5):
    """Tìm lại vùng `box` (toạ độ khung gốc) trên ảnh xám thu nhỏ g bằng so khớp mẫu.
    Trả box mới hoặc None khi không chắc (vật bị che / ra khỏi khung)."""
    import cv2
    th, tw = tmpl.shape[:2]
    if th < 6 or tw < 6:
        return None
    H, W = g.shape[:2]
    x0, y0, x1, y1 = [v * s for v in box[:4]]
    mx, my = max(14, int(tw * grow)), max(14, int(th * grow))
    sx0, sy0 = max(0, int(x0) - mx), max(0, int(y0) - my)
    sx1, sy1 = min(W, int(x1) + mx), min(H, int(y1) + my)
    win = g[sy0:sy1, sx0:sx1]
    if win.shape[0] <= th or win.shape[1] <= tw:
        return None
    r = cv2.matchTemplate(win, tmpl, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(r)
    if score < min_score:
        return None
    dx, dy = (sx0 + loc[0]) / s - box[0], (sy0 + loc[1]) / s - box[1]
    return [box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy]


def _match_edge(g, tm, box, s, near=-0.1):
    """Bảng số đang ló dần vào / ra mép trái, phải: chỉ khớp nửa còn nằm trong khung."""
    W = g.shape[1] / s
    w = box[2] - box[0]
    h2 = tm.shape[1] // 2
    if h2 < 8:
        return None
    if box[2] > W - near * w:
        half, off = tm[:, :h2], 0.0
    elif box[0] < near * w:
        half, off = tm[:, h2:], h2 / s
    else:
        return None
    if float(half.std()) < 2 * MIN_TEXTURE:     # nửa này toàn tường trơn, khớp đâu cũng "giống"
        return None
    hb = [box[0] + off, box[1], box[0] + off + h2 / s, box[3]]
    nb = _match(g, half, hb, s, grow=1.2, min_score=0.82)
    if nb is None:
        return None
    dx, dy = nb[0] - hb[0], nb[1] - hb[1]
    return [box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy]


MIN_TMPL = 60        # px khung gốc: số nhỏ (cao ~20 px) thì lấy thêm nền quanh số cho đủ nét để bám


def _grow(b):
    """Nới ô sát chữ tới cỡ tối thiểu để làm mẫu bám."""
    ex, ey = max(0.0, (MIN_TMPL - (b[2] - b[0])) / 2), max(0.0, (MIN_TMPL - (b[3] - b[1])) / 2)
    return [b[0] - ex, b[1] - ey, b[2] + ex, b[3] + ey]


def _ref(g, tight, s):
    """Mẫu bám của 1 số: (ảnh mẫu, ô mẫu, ô sát chữ), ô tính theo khung gốc."""
    H, W = g.shape[:2]
    a = _grow(tight)
    x0, y0 = max(0, int(a[0] * s)), max(0, int(a[1] * s))
    x1, y1 = min(W, max(x0 + 2, int(a[2] * s))), min(H, max(y0 + 2, int(a[3] * s)))
    return g[y0:y1, x0:x1].copy(), [x0 / s, y0 / s, x1 / s, y1 / s], [float(v) for v in tight[:4]]


MIN_TEXTURE = 7.0     # mẫu phẳng hơn mức này (mặt đường, tường, trời) thì khớp chỗ nào cũng "giống"
SCORE_SURE = 0.88     # giống tới mức này thì chắc chắn vẫn là bảng số đó, khỏi cần đọc lại
SCORE_CARRY = 0.6     # bám tiếp khi OCR không đọc lại được số: phải còn giống hẳn lúc đọc được


def _rescale(tm, k):
    import cv2
    return tm if abs(k - 1) < 0.01 else cv2.resize(tm, (max(2, int(round(tm.shape[1] * k))), max(2, int(round(tm.shape[0] * k)))),
                                                   interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)


def _track_span(frames, start_box, start_g, s, max_miss=8, ref=None, min_score=0.5, cuts=None):
    """Bám 1 vùng qua dãy ảnh xám `frames` (đi xuôi hoặc ngược thời gian).
    Trả list box (None khi đã mất dấu). Khi lỡ khớp (mờ do chuyển động, chạm mép khung) thì cho ô
    trôi tiếp theo vận tốc vừa đo, quá max_miss khung liền hoặc ra khỏi khung thì dừng hẳn — không giữ
    ô mờ đứng yên, để ô mờ không trượt sang người / xe khác khi máy lia.
    `ref`: mẫu ảnh gốc lúc OCR đọc được số. Không cắt mẫu mới từ khung sau, vì ô đã trôi thì mẫu mới là
    mặt đường / bàn tay và ô mờ sẽ bám luôn vào đó.
    `cuts[j]`: giữa khung trước và frames[j] có chỗ cắt cảnh: chỉ bám tiếp khi thấy lại rõ số đó."""
    # bám theo đúng dòng chữ (khung OCR sát chữ), không bám cả vùng nới rộng: vùng rộng lẫn người / xe
    # khác đang chuyển động nên so khớp dễ dính sang người đứng trước
    tight = start_box[6] if len(start_box) > 6 and start_box[6] else start_box[:4]
    pad = [start_box[i] - tight[i] for i in range(4)]
    tm, box, t0 = ref[:3] if ref is not None else _ref(start_g, tight, s)
    off = [t0[i] - box[i] for i in range(4)]     # ô sát chữ so với ô mẫu
    box = list(box)

    def full():
        t = [box[i] + off[i] for i in range(4)]
        return [t[i] + pad[i] for i in range(4)] + ["", "", tuple(t)]

    if tm.size == 0 or float(tm.std()) < MIN_TEXTURE:
        return [None] * len(frames)
    out = []
    H, W = (start_g.shape[0] / s, start_g.shape[1] / s)
    vx = vy = 0.0
    miss = 0
    for j, g in enumerate(frames):
        cat = bool(cuts) and cuts[j]
        nb = _match_edge(g, tm, box, s) if not cat else None
        if nb is None:
            # sát mép khung mà khớp lỏng thì ô mờ kẹt lại ở mép sau khi bảng số đã ra khỏi hình
            mep = box[0] < 4 or box[2] > W - 4
            nb = _match(g, tm, box, s, grow=2.0 if cat else 0.8, min_score=max(min_score, 0.7 if cat or mep else 0))
        if nb is None and not cat:      # máy lia nhanh: số nhảy xa hơn vùng tìm thường
            nb = _match(g, tm, box, s, grow=2.0, min_score=0.7) or _match_edge(g, tm, box, s, near=1.0)
        if cat:
            vx = vy = 0.0
            if nb is None:
                out += [None] * (len(frames) - len(out))
                break
            box = nb
        if nb is None:
            miss += 1
            box = [box[0] + vx, box[1] + vy, box[2] + vx, box[3] + vy]
            if miss > max_miss or box[2] <= 0 or box[0] >= W or box[3] <= 0 or box[1] >= H:
                # các ô trôi theo đà cuối cùng chỉ là đoán: giữ vài khung sát chỗ mất dấu
                out += [None] * (len(frames) - len(out))
                break
            out.append(full())
            continue
        miss = 0
        vx, vy = 0.6 * (nb[0] - box[0]) + 0.4 * vx, 0.6 * (nb[1] - box[1]) + 0.4 * vy
        box = nb
        out.append(full())
    return out


def _refind(g, ref, tight, s):
    """Tìm lại mẫu gốc quanh ô `tight` ở vài cỡ (người đi tới / lui làm số to nhỏ dần).
    Trả mẫu mới (cùng ảnh gốc, đúng cỡ, đúng chỗ, độ giống) hoặc None khi chỗ đó không còn giống số đã đọc được."""
    tm, a0, t0 = ref[:3]
    best = None
    ax, ay = tight[0] - (t0[0] - a0[0]), tight[1] - (t0[1] - a0[1])     # góc ô mẫu theo ô vừa bám tới
    w0, h0 = a0[2] - a0[0], a0[3] - a0[1]
    for k in (1.0, 0.92, 1.09, 0.84, 1.19):
        t = _rescale(tm, k)
        w, h = t.shape[1] / s, t.shape[0] / s
        x, y = ax + (w0 - w) / 2, ay + (h0 - h) / 2
        for sc in (0.95, 0.92, SCORE_SURE, 0.8, 0.7, SCORE_CARRY):
            if best and sc <= best[0]:
                break
            nb = _match(g, t, [x, y, x + w, y + h], s, grow=0.35, min_score=sc)
            if nb is not None:
                kx, ky = w / w0, h / h0
                n = [nb[0] + (t0[0] - a0[0]) * kx, nb[1] + (t0[1] - a0[1]) * ky]
                n += [n[0] + (t0[2] - t0[0]) * kx, n[1] + (t0[3] - t0[1]) * ky]
                best = (sc, (t, nb, n, sc))
                break
    return best and best[1]


def blur_boxes(img, boxes):
    import cv2
    H, W = img.shape[:2]
    for b in boxes:
        x0, y0, x1, y1 = [int(v) for v in b[:4]]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        roi = img[y0:y1, x0:x1]
        k = max(21, (min(x1 - x0, y1 - y0) * 2 // 3) | 1)
        small = cv2.resize(roi, (max(1, (x1 - x0) // 16), max(1, (y1 - y0) // 16)), interpolation=cv2.INTER_AREA)
        roi = cv2.resize(small, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)
        img[y0:y1, x0:x1] = cv2.GaussianBlur(roi, (k, k), 0)
    return img


def _probe_wh(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "json", path], capture_output=True, text=True)
    s = json.loads(r.stdout or "{}").get("streams", [{}])[0]
    return int(s.get("width", 0)), int(s.get("height", 0))


def _duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def manual_boxes(mcfg, t, W, H):
    """Vùng che tay trong skill.json: [x0,y0,x1,y1] (px trên khung 1080x1920, hoặc 0–1),
    thêm t0,t1 nếu chỉ che trong khoảng giây đó."""
    out = []
    for b in mcfg.get("boxes") or []:
        if len(b) < 4:
            continue
        if len(b) >= 6 and not (float(b[4]) <= t <= float(b[5])):
            continue
        x0, y0, x1, y1 = [float(v) for v in b[:4]]
        if max(x0, y0, x1, y1) <= 1.0:
            x0, x1, y0, y1 = x0 * W, x1 * W, y0 * H, y1 * H
        else:
            x0, x1, y0, y1 = x0 * W / 1080, x1 * W / 1080, y0 * H / 1920, y1 * H / 1920
        out.append([x0, y0, x1, y1])
    return out


def mask_video(src, dst, mcfg, fps, log):
    """Che số trên 1 video đã ở khung 1080x1920 (SDR, fps cố định). Trả về số vùng đã dò được.
    Lượt 1: OCR đúng khung thứ k*bước (thời gian chính xác), giữa 2 lần dò thì bám vật bằng so khớp
    mẫu theo cả 2 chiều: xuôi từ lần dò trước và ngược từ lần dò sau (chữ vừa lọt vào khung cũng được che
    đúng chỗ). Lượt 2: làm mờ."""
    import numpy as np
    import cv2
    W, H = _probe_wh(src)
    if not W or not H:
        return -1
    every = max(0.1, float(mcfg.get("every", 0.5)))
    step = max(1, int(round(every * float(fps))))
    min_digits = int(mcfg.get("min_digits", 2))
    pad = float(mcfg.get("pad", 0.35))
    s = 0.5
    fsz = W * H * 3
    per = {}            # khung -> [box]
    found = 0
    texts = set()
    prev = None         # (chỉ số khung mẫu, ảnh xám, boxes)
    buf = []            # ảnh xám các khung giữa 2 mẫu
    fine_every = int(mcfg.get("fine_every", 0) or 0)   # cứ N nhịp soi kỹ 1 lần tìm số nhỏ (0 = tắt)
    back_n = 3          # số nhịp tối đa bám ngược khi OCR lỡ không thấy
    carry_n = int(mcfg.get("carry", back_n))   # số nhịp tối đa bám xuôi (vẫn khớp hình thì vẫn che)
    from collections import deque
    hist = deque(maxlen=back_n * step)   # (chỉ số khung, ảnh xám) gần nhất, để bám ngược

    cuts = set()         # khung đầu tiên sau mỗi chỗ cắt cảnh
    thumb, diffs = None, deque(maxlen=12)
    extra = -1
    fresh = True         # vừa sang cảnh mới: nhịp dò tới soi kỹ luôn, không đợi tới lượt

    nhip = []            # (khung, các ô dò được, số bị mép cắt) ở từng nhịp, cho _che_mep

    def put(i, b):
        per.setdefault(i, []).append(b)

    def span(a, b_, frames):
        """Bám giữa mẫu a và mẫu b_ (b_ = None ở cuối video). Trả các vùng của a không được dò lại
        ở b_ nhưng vẫn bám được tới b_ (OCR lỡ 1 nhịp vì mờ chuyển động): mang sang nhịp sau, tối đa 2 nhịp."""
        carry = []
        if a is not None:
            seq = frames + ([b_[1]] if b_ is not None else [])
            cat = [a[0] + 1 + j in cuts for j in range(len(seq))]
            for bx in a[2]:
                age = bx[7] if len(bx) > 7 else 0
                ref = bx[8] if len(bx) > 8 else _ref(a[1], bx[6], s)
                tr = _track_span(seq, bx, a[1], s, ref=ref, min_score=SCORE_CARRY if age else 0.5, cuts=cat)
                for j, nb in enumerate(tr[:len(frames)]):
                    if nb is not None:
                        put(a[0] + 1 + j, nb)
                if b_ is not None and tr and tr[-1] is not None:
                    end = tr[-1]
                    if age < carry_n and not any(_iou(end, o) > 0.2 or _inside(end, o, 20) for o in b_[2]):
                        pd = [bx[i] - bx[6][i] for i in range(4)]
                        ref = _refind(b_[1], ref, end[6], s)
                        # bám quá back_n nhịp mà OCR cả khung vẫn không thấy: phóng to đọc lại đúng chỗ đó, không
                        # còn ra số thì thôi (ô mờ nhỏ từng nằm lì trên nón người nói)
                        if ref and age >= back_n and ref[3] < 0.8 and not _reread(b_[3], ref[2], bx[4], lambda: []):
                            ref = None
                        if ref:
                            t6 = ref[2]
                            if ref[3] >= (0.8 if age < back_n else SCORE_SURE):   # còn y hệt: lấy mẫu mới theo góc nhìn này
                                ref = _ref(b_[1], t6, s)
                            carry.append([t6[i] + pd[i] for i in range(4)] + [bx[4], bx[5], tuple(t6), age + 1, ref])
        if b_ is not None:
            # đi ngược: không chỉ tới mẫu trước mà lùi tới `back_n` nhịp, vì OCR hay lỡ vài nhịp liền
            # (xe chạy ngang che, máy lia nhanh) rồi mới đọc được số
            older = [g_ for i_, g_ in reversed(hist) if i_ < b_[0]]
            cat = [b_[0] - j in cuts for j in range(len(older))]
            for bx in b_[2]:
                if len(bx) > 7:
                    continue  # vùng mang sang (không phải dò thấy ở mẫu này)
                back = _track_span(older, bx, b_[1], s, cuts=cat)
                for j, nb in enumerate(back):
                    if nb is not None:
                        put(b_[0] - 1 - j, nb)
        return carry

    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    n = 0
    while True:
        raw = dec.stdout.read(fsz)
        if len(raw) < fsz:
            break
        img = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        g = cv2.cvtColor(cv2.resize(img, (int(W * s), int(H * s)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        th = cv2.resize(g, (W // 20, H // 20), interpolation=cv2.INTER_AREA).astype(np.int16)
        if thumb is not None:
            d = float(np.abs(th - thumb).mean())
            # quay 30 hình/giây xuất 60 thì cứ 2 khung có 1 khung lặp (d = 0): bỏ khung lặp ra khỏi mức thường,
            # không thì lia máy nhanh cũng bị tưởng là cắt cảnh
            if d > 16 and d > 2.5 * float(np.median(diffs or [0])):
                cuts.add(n)
                if n - max(extra, 0) > step // 2:
                    fresh, extra = True, n + max(1, int(fps) // 20)
            if d > 0.5:
                diffs.append(d)
        thumb = th
        # dò thêm ngay sau chỗ cắt cảnh: lúc đó hình thường nét, tới nhịp chẵn thì máy có khi đã lia mờ
        if n % step == 0 or n == extra:
            cut = []
            bs = detect_boxes(img, min_digits, pad, cut=cut, fine=fine_every > 0 and (fresh or (n // step) % fine_every == 0),
                              blue=bool(mcfg.get("blue_plate", mcfg.get("fine_every"))))
            nhip.append((n, list(bs), cut))
            found += len(bs)
            texts.update(b[4] for b in bs)
            fresh = False
            cur = (n, g, bs, img)
            carry = span(prev, cur, buf)
            cur = (n, g, bs + carry, None)
            for b in cur[2]:
                put(n, b)
            prev, buf = cur, []
        else:
            buf.append(g)
        hist.append((n, g))
        n += 1
    dec.wait()
    span(prev, None, buf)
    mep = _che_mep(nhip, step, n, cuts, pad, W, H)
    for i, them in mep.items():
        per.setdefault(i, []).extend(them)
    if mep:
        log(f"Che số: số nhà bị cắt ở mép khung, che thêm {len(mep) / float(fps):.1f}s")
    has_manual = bool(mcfg.get("boxes"))
    if not found and not has_manual:
        return 0
    if texts:
        tl = sorted(texts)
        log("Che số: thấy " + ", ".join(tl[:12]) + (" …" if len(tl) > 12 else ""))

    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset",
                            "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
    faces = _face_finder(W, H) if mcfg.get("protect_faces", True) else None
    n = 0
    while True:
        raw = dec.stdout.read(fsz)
        if len(raw) < fsz:
            break
        bs = per.get(n, []) + manual_boxes(mcfg, n / float(fps), W, H)
        if bs:
            src_img = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            img = blur_boxes(src_img.copy(), bs)
            if faces is not None and any(b[2] - b[0] > 0 for b in bs):
                _restore_people(img, src_img, bs, faces(src_img))
            raw = img.tobytes()
        enc.stdin.write(raw)
        n += 1
    dec.wait()
    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0 or not os.path.exists(dst):
        raise RuntimeError("Che số: xuất video lỗi")
    return found


def _restore_people(img, src, bs, faces):
    """Trả người về như gốc ở chỗ ô mờ lấn sang. Mặt không bao giờ mờ (biển số / số nhà không nằm trên mặt).
    Tóc, nón, cằm và tay (cùng màu da với mặt) cũng trả lại, trừ đúng chỗ dòng số: số nhà nằm sát nón người
    nói vẫn phải che (căn Trương Hoàng Thanh 30/12)."""
    import cv2
    import numpy as np
    H, W = img.shape[:2]
    if not faces:
        return
    keep = np.zeros((H, W), bool)
    for x, y, w, h in faces:
        keep[max(0, int(y - 0.45 * h)):max(0, int(y + 1.15 * h)), max(0, int(x - 0.2 * w)):max(0, int(x + 1.2 * w))] = True
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    skin = None
    if w >= 0.08 * W:
        c = src[max(0, int(y + 0.4 * h)):int(y + 0.75 * h), max(0, int(x + 0.25 * w)):int(x + 0.75 * w)]
        if c.size:
            skin = np.median(cv2.cvtColor(c, cv2.COLOR_BGR2YCrCb).reshape(-1, 3), axis=0)
    for b in bs:
        x0, y0, x1, y1 = max(0, int(b[0])), max(0, int(b[1])), min(W, int(b[2])), min(H, int(b[3]))
        if x1 - x0 < 4 or y1 - y0 < 4 or skin is None:
            continue
        yc = cv2.cvtColor(src[y0:y1, x0:x1], cv2.COLOR_BGR2YCrCb).astype(np.int16)
        m = ((abs(yc[..., 1] - skin[1]) < 11) & (abs(yc[..., 2] - skin[2]) < 11) & (yc[..., 1] > 136)).astype(np.uint8)
        keep[y0:y1, x0:x1] |= cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((13, 13), np.uint8)) > 0
    for b in bs:
        if len(b) > 6 and b[6]:
            m = 0.25 * (b[6][3] - b[6][1]) + 4
            keep[max(0, int(b[6][1] - m)):max(0, int(b[6][3] + m)), max(0, int(b[6][0] - m)):max(0, int(b[6][2] + m))] = False
    for x, y, w, h in faces:
        keep[max(0, int(y)):max(0, int(y + h)), max(0, int(x)):max(0, int(x + w))] = True
    for b in bs:
        x0, y0, x1, y1 = max(0, int(b[0])), max(0, int(b[1])), min(W, int(b[2])), min(H, int(b[3]))
        if x1 > x0 and y1 > y0:
            k = keep[y0:y1, x0:x1]
            img[y0:y1, x0:x1][k] = src[y0:y1, x0:x1][k]


def _face_finder(W, H):
    """Trả hàm tìm mặt người (YuNet) -> [(x, y, rộng, cao)] khung gốc. None nếu không có."""
    try:
        import cv2
        if not (os.path.exists(YUNET) and hasattr(cv2, "FaceDetectorYN")):
            return None
        w2, h2 = W // 2, H // 2
        det = cv2.FaceDetectorYN.create(YUNET, "", (w2, h2), 0.6, 0.3, 20)
    except Exception:  # noqa: BLE001
        return None

    def find(img):
        try:
            _, fs = det.detect(cv2.resize(img, (w2, h2), interpolation=cv2.INTER_AREA))
        except Exception:  # noqa: BLE001
            return []
        return [tuple(float(v) * 2 for v in f[:4]) for f in ([] if fs is None else fs)]
    return find


def mask_image(src, dst, mcfg):
    import cv2
    img = cv2.imread(src)
    if img is None:
        return -1
    H, W = img.shape[:2]
    bs = detect_boxes(img, int(mcfg.get("min_digits", 2)), float(mcfg.get("pad", 0.35)),
                      blue=bool(mcfg.get("blue_plate", mcfg.get("fine_every"))))
    bs += manual_boxes(mcfg, 0.0, W, H) if mcfg.get("boxes_images") else []
    if not bs:
        return 0
    cv2.imwrite(dst, blur_boxes(img, bs))
    return len(bs)


# ======================================================= khung giá =======
def price_window(highlights, title_end, form_t, duration, pcfg):
    end_lim = (form_t if form_t else duration) - 0.3
    h = first_of(highlights, ["price"], after=title_end, before=end_lim) or first_of(highlights, ["price"])
    if not h:
        return None
    t0 = max(h["t"], title_end + 0.05)
    t1 = min(end_lim, t0 + float(pcfg.get("duration", 5.0)))
    return (t0, t1, h) if t1 - t0 >= 1.0 else None


def make_price_png(h, highlights, cfg, path, font_dirs):
    """Khung giá: khối màu (mặc định xanh đậm) có địa chỉ + thông số, số giá to màu vàng."""
    from PIL import Image, ImageDraw, ImageFilter
    pc = cfg.get("price_box") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    fp = find_font(font_dirs, pc.get("font") or ("InterDisplay-Black.otf", "BeVietnamPro-Black.ttf"))
    unit = pc.get("unit", "Ty")
    val = h.get("value")
    num = (f"{val:.1f}".rstrip("0").rstrip(".")) if isinstance(val, (int, float)) else h["text"].split()[0]
    st = last_of(highlights, "street")
    di = last_of(highlights, "district")
    addr = " · ".join(strip_kind(x["text"]).upper() for x in (st, di) if x) or pc.get("label", "GIÁ BÁN")
    specs = " · ".join(x["text"] for x in (last_of(highlights, "dims"), last_of(highlights, "floors")) if x)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bw = int(pc.get("width", 940))
    x0 = (W - bw) // 2
    yc = int(pc.get("y", 1000))
    f_addr = fit_font(fp, addr, int(pc.get("label_size", 46)), bw * 0.5)
    f_spec = fit_font(fp, specs, int(pc.get("spec_size", 38)), bw * 0.5) if specs else None
    f_num = fit_font(fp, num, int(pc.get("price_size", 150)), bw * 0.42)
    f_unit = pil_font(fp, int(pc.get("price_size", 150) * 0.45))
    bh = max(200, int(f_num.size * 1.35))
    y0 = yc - bh // 2
    bg = hexc(pc.get("bg", "#1B2F6E"), int(255 * float(pc.get("bg_opacity", 0.92))))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 8, y0 + 14, x0 + bw + 8, y0 + bh + 14], 34, fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], 34, fill=bg)
    acc = hexc(pc.get("accent", pc.get("price_color", "#F2B33A")))
    d.rounded_rectangle([x0, y0, x0 + 16, y0 + bh], 8, fill=acc)
    lx = x0 + 44
    ly = y0 + bh // 2 - (f_addr.size + (f_spec.size + 12 if f_spec else 0)) // 2
    d.text((lx, ly), addr, font=f_addr, fill=hexc(pc.get("label_color", "#FFFFFF")))
    if f_spec:
        d.text((lx, ly + f_addr.size + 12), specs, font=f_spec, fill=hexc(pc.get("spec_color", "#C9D3F5")))
    rx = x0 + bw - 40
    uw = f_unit.getlength(" " + unit)
    d.text((rx - uw, yc + f_num.size * 0.18), " " + unit, font=f_unit,
           fill=hexc(pc.get("price_color", "#F2B33A")), anchor="ls")
    d.text((rx - uw, yc + f_num.size * 0.18), num, font=f_num, fill=hexc(pc.get("price_color", "#F2B33A")),
           anchor="rs", stroke_width=2, stroke_fill=(0, 0, 0, 90))
    img.save(path)
    return True


# ===================================================== thẻ thông số ======
SPEC_LABELS = {"dims": "NGANG x DÀI", "area": "DIỆN TÍCH", "floors": "KẾT CẤU", "rooms": "PHÒNG NGỦ",
               "direction": "HƯỚNG", "street": "ĐƯỜNG", "district": "KHU VỰC"}


def spec_items(highlights, kinds, before=None):
    out = []
    for k in kinds:
        h = last_of(highlights, k, before)
        if h:
            v = h["text"]
            if k == "rooms":
                v = v.replace(" Phòng ngủ", "")
            if k in ("street", "district", "direction"):
                v = strip_kind(v)
            out.append((SPEC_LABELS.get(k, k.upper()), v))
    return out


def spec_window(highlights, title_end, form_t, duration, scfg, busy):
    end_lim = (form_t if form_t else duration) - 0.3
    kinds = scfg.get("items") or ["dims", "area", "floors", "rooms"]
    items = spec_items(highlights, kinds, end_lim)
    if len(items) < int(scfg.get("min_items", 2)):
        return None
    h = first_of(highlights, ["dims", "floors", "area", "rooms"], after=title_end + 0.3, before=end_lim)
    if not h:
        return None
    L = float(scfg.get("duration", 3.0))
    t0 = h["t"]
    t0, L = fit_gap(t0, L, busy)
    t1 = min(end_lim, t0 + L)
    return (t0, t1, items) if t1 - t0 >= 1.4 else None


def make_spec_png(items, cfg, path, font_dirs, dirs):
    """Thẻ thông số. Có 'bg' (vd nen_luoi.png) thì phủ kín khung, không thì thẻ nổi giữa khung."""
    from PIL import Image, ImageDraw, ImageFilter
    sc = cfg.get("spec_card") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    fp = find_font(font_dirs, sc.get("font") or ("InterDisplay-Black.otf", "BeVietnamPro-Black.ttf"))
    bgp = resolve_path(sc.get("bg"), dirs)
    full = bool(bgp)
    if full:
        img = Image.open(bgp).convert("RGBA").resize((W, H))
    else:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    acc = hexc(sc.get("accent", "#FF7D12"))
    txt = hexc(sc.get("text_color", "#FFFFFF"))
    lab = hexc(sc.get("label_color", "#FFFFFF"), 210)
    title = sc.get("title", "THÔNG SỐ")
    row_h = int(sc.get("row_height", 170))
    tot_h = 140 + row_h * len(items)
    yc = int(sc.get("y", 960))
    y = yc - tot_h // 2
    if not full:
        bw = int(sc.get("width", 860))
        x0 = (W - bw) // 2
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([x0 + 8, y - 30, x0 + bw + 8, y + tot_h + 40], 40, fill=(0, 0, 0, 140))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
        d.rounded_rectangle([x0, y - 40, x0 + bw, y + tot_h + 20], 40,
                            fill=hexc(sc.get("card_bg", "#101820"), int(255 * float(sc.get("card_opacity", 0.88)))))
    f_t = fit_font(fp, title, int(sc.get("title_size", 64)), 760)
    d.text((W // 2, y + 40), title, font=f_t, fill=acc, anchor="mm")
    y += 130
    for label, value in items:
        f_l = pil_font(fp, int(sc.get("label_size", 38)))
        f_v = fit_font(fp, value, int(sc.get("value_size", 92)), 760)
        d.text((W // 2, y + 10), label, font=f_l, fill=lab, anchor="mm")
        d.text((W // 2, y + 10 + f_l.size // 2 + f_v.size // 2 + 10), value, font=f_v, fill=txt, anchor="mm",
               stroke_width=int(sc.get("stroke", 0 if full else 3)), stroke_fill=(0, 0, 0, 255))
        y += row_h
    img.save(path)
    return full


# =========================================================== bản đồ ======
def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def geocode(query, log):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "limit": 1, "countrycodes": "vn"})
    try:
        js = json.loads(_get(url).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"Bản đồ: không tra được địa chỉ ({e})")
        return None
    if not js:
        return None
    return float(js[0]["lat"]), float(js[0]["lon"])


def _tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def map_window(highlights, title_end, form_t, duration, mcfg, busy):
    end_lim = (form_t if form_t else duration) - 0.3
    h = first_of(highlights, ["street"], after=0.0, before=end_lim) or \
        first_of(highlights, ["district"], after=0.0, before=end_lim)
    if not h:
        return None
    L = float(mcfg.get("duration", 3.5))
    t0 = max(h["t"], title_end + 0.05)
    t0, L = fit_gap(t0, L, busy)
    t1 = min(end_lim, t0 + L)
    return (t0, t1, h) if t1 - t0 >= 1.4 else None


def make_map_png(highlights, cfg, path, font_dirs, log):
    """Bản đồ OSM: khung bo góc giữa màn hình, ghim đỏ ở vị trí, nhãn tên đường • quận."""
    from PIL import Image, ImageDraw, ImageFilter
    mc = cfg.get("map") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    st = last_of(highlights, "street")
    di = last_of(highlights, "district")
    city = mc.get("city", "Thành phố Hồ Chí Minh")
    names = [strip_kind(x["text"]) for x in (st, di) if x]
    queries = []
    if st and di:
        queries.append(f"{st['text']}, {di['text']}, {city}")
    if st:
        queries.append(f"{st['text']}, {city}")
    if di:
        queries.append(f"{di['text']}, {city}")
    ll = None
    for q in queries:
        ll = geocode(q, log)
        time.sleep(1.1)  # quy định của Nominatim: tối đa 1 lần/giây
        if ll:
            log(f"Bản đồ: tìm thấy “{q}”")
            break
    if not ll:
        log("Bản đồ: không tìm thấy vị trí, bỏ qua bản đồ")
        return False
    z = int(mc.get("zoom") or (16 if st else 14))
    size = int(mc.get("size", 920))
    big = size + 260  # chừa chỗ để phóng to dần
    fx, fy = _tile_xy(ll[0], ll[1], z)
    px, py = fx * 256, fy * 256
    left, top = px - big / 2, py - big / 2
    canvas = Image.new("RGB", (big, big), (230, 230, 230))
    tile_url = mc.get("tiles", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
    for tx in range(int(left // 256), int((left + big) // 256) + 1):
        for ty in range(int(top // 256), int((top + big) // 256) + 1):
            try:
                t = Image.open(io.BytesIO(_get(tile_url.format(z=z, x=tx, y=ty)))).convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            canvas.paste(t, (int(tx * 256 - left), int(ty * 256 - top)))
    canvas = canvas.convert("RGBA")
    tint = mc.get("tint")
    if tint:
        canvas.alpha_composite(Image.new("RGBA", canvas.size, hexc(tint, int(255 * float(mc.get("tint_opacity", 0.18))))))
    d = ImageDraw.Draw(canvas)
    cx = cy = big // 2
    pin = hexc(mc.get("pin_color", "#FF3B3B"))
    for r, a in ((90, 40), (60, 70)):
        d.ellipse([cx - r, cy - r * 0.45, cx + r, cy + r * 0.45], fill=pin[:3] + (a,))
    d.polygon([(cx - 34, cy - 70), (cx + 34, cy - 70), (cx, cy)], fill=pin)
    d.ellipse([cx - 44, cy - 140, cx + 44, cy - 52], fill=pin, outline=(255, 255, 255, 255), width=6)
    d.ellipse([cx - 16, cy - 112, cx + 16, cy - 80], fill=(255, 255, 255, 255))
    canvas.save(path.replace(".png", "_big.png"))
    # khung bo góc + nhãn (vẽ riêng, nằm trên bản đồ)
    frame = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    x0, y0 = (W - size) // 2, int(mc.get("y", 900)) - size // 2
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 6, y0 + 14, x0 + size + 6, y0 + size + 14], 44, fill=(0, 0, 0, 150))
    frame.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    # khoét bóng đổ phía trong khung để không đè tối bản đồ
    hole = Image.new("L", (W, H), 255)
    ImageDraw.Draw(hole).rounded_rectangle([x0, y0, x0 + size, y0 + size], 44, fill=0)
    from PIL import ImageChops
    frame.putalpha(ImageChops.multiply(frame.getchannel("A"), hole))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle([x0 - 6, y0 - 6, x0 + size + 6, y0 + size + 6], 48, outline=(255, 255, 255, 255), width=8)
    label = " • ".join(n.upper() for n in names)
    fp = find_font(font_dirs, mc.get("font") or ("InterDisplay-Black.otf", "BeVietnamPro-Black.ttf"))
    f = fit_font(fp, label, int(mc.get("label_size", 54)), size - 80)
    lw = f.getlength(label)
    ly = y0 + size - 40
    fd.rounded_rectangle([W // 2 - lw / 2 - 34, ly - f.size // 2 - 22, W // 2 + lw / 2 + 34, ly + f.size // 2 + 22],
                         30, fill=hexc(mc.get("label_bg", "#FF7D12")))
    fd.text((W // 2, ly), label, font=f, fill=hexc(mc.get("label_color", "#FFFFFF")), anchor="mm")
    frame.save(path)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], 44, fill=255)
    mask.save(path.replace(".png", "_mask.png"))
    return {"x": x0, "y": y0, "size": size, "big": big}


# ============================================================== SFX ======
SFX_ORDER = ["boom", "form", "gia", "so", "ten", "price", "map", "spec", "mg", "title", "ding", "pin", "recap", "card", "pop", "cg", "emphasis", "broll"]


def sfx_events(scfg, times, dirs):
    """times: {'title': [t], 'emphasis': [...], 'broll': [...], 'price': [t], ...}
    Trả về [(t, file, db, trim)] đã lọc: tối đa max_per_10s tiếng mỗi 10 giây, cách nhau >= min_gap."""
    base_db = float(scfg.get("volume_db", -10))
    gains = scfg.get("gain") or {}
    min_gap = float(scfg.get("min_gap", 0.6))
    per10 = int(scfg.get("max_per_10s", 3))
    cand = []
    for pri, ev in enumerate(SFX_ORDER):
        spec = scfg.get(ev)
        if not spec:
            continue
        items = spec if isinstance(spec, list) else [spec]
        for t in times.get(ev, []):
            for it in items:
                it = {"file": it} if isinstance(it, str) else dict(it)
                p = resolve_path(it.get("file"), dirs)
                if not p:
                    continue
                name = os.path.splitext(os.path.basename(p))[0]
                # độ to: "db" riêng của tiếng > bảng "gain" theo tên tệp > "volume_db" chung
                db = float(it["db"]) if "db" in it else float(gains.get(name, base_db))
                cand.append((pri, max(0.0, t + float(it.get("delay", 0))), p, db, float(it.get("trim", 0) or 0),
                             bool(it.get("delay"))))
    cand.sort(key=lambda x: (x[0], x[1]))
    picked = []
    for pri, t, p, db, trim, chained in cand:
        if not chained and any(abs(t - q[0]) < min_gap for q in picked):
            continue
        if sum(1 for q in picked if abs(q[0] - t) < 5.0) >= per10:
            continue
        picked.append((t, p, db, trim))
    picked.sort()
    return picked


# ================================================= form cuối kiểu EVA =====
YUNET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "yunet.onnx")


def face_top(video, times, W=1080, H=1920):
    """Đỉnh đầu người nói (px, khung 1080x1920) ở các giây đã cho; None nếu không thấy mặt / lỗi."""
    try:
        import cv2
        import numpy as np
    except Exception:  # noqa: BLE001
        return None
    w2, h2 = W // 2, H // 2
    det = casc = None
    try:
        if os.path.exists(YUNET) and hasattr(cv2, "FaceDetectorYN"):
            det = cv2.FaceDetectorYN.create(YUNET, "", (w2, h2), 0.7, 0.3, 50)
        elif hasattr(cv2, "CascadeClassifier"):
            casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        else:
            return None
    except Exception:  # noqa: BLE001
        return None
    tops = []
    for t in times:
        try:
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", video, "-frames:v", "1",
                                "-vf", f"scale={w2}:{h2}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                               capture_output=True)
            if len(r.stdout) < w2 * h2 * 3:
                continue
            img = np.frombuffer(r.stdout[:w2 * h2 * 3], np.uint8).reshape(h2, w2, 3).copy()
            if det is not None:
                _, faces = det.detect(img)
                boxes = [] if faces is None else [f[:4] for f in faces]
            else:
                g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                boxes = casc.detectMultiScale(g, 1.1, 5, minSize=(40, 40))
            for (x, y, bw, bh) in boxes:
                tops.append(int((y - bh * 0.45) * 2))  # cộng phần tóc trên trán
        except Exception:  # noqa: BLE001
            continue
    return min(tops) if tops else None


def _vfont(path, size, weight="Black"):
    # font biến thiên (Phudu) + bộ dàn chữ raqm của Pillow làm lệch dấu sắc khi đổi độ đậm ("PHÚ" ra "PHU"
    # trong form): dùng bộ dàn chữ cơ bản, chữ Việt dựng sẵn vẫn đủ dấu
    from PIL import ImageFont
    try:
        f = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC) if path else pil_font(path, size)
    except Exception:  # noqa: BLE001
        f = pil_font(path, size)
    try:
        if f.get_variation_names():
            f.set_variation_by_name(weight)
    except Exception:  # noqa: BLE001
        pass
    return f


def _fitv(path, text, size, max_w, weight="Black"):
    f = _vfont(path, size, weight)
    while size > 18 and f.getlength(text) > max_w:
        size -= 3
        f = _vfont(path, size, weight)
    return f


def _ink(font, text, style=""):
    """Khung nét mực (trái, trên, phải, dưới) của chữ vẽ bằng _styled quanh tâm (anchor mm):
    gồm cả dấu, viền và khối nổi 3D, để xếp các dòng không đè nhau."""
    text = unicodedata.normalize("NFC", text)
    sw = {"r5": max(3, font.size // 16), "y7": max(3, font.size // 10), "y2": max(4, font.size // 16),
          "n8": max(4, font.size // 12)}.get(style, 4)
    l, t, r, b = font.getbbox(text, anchor="mm", stroke_width=sw)
    if style == "y2":  # khối nổi đen lệch xuống phải 16/128 cỡ chữ
        r += font.size * 16 / 128
        b += font.size * 16 / 128
    return l, t, r, b


def _styled(img, xy, text, font, style):
    """Chữ kiểu sprite của Di: r5 (đỏ viền trắng, quầng hồng), y7 (vàng viền đen, quầng vàng),
    y2 (vàng nổi khối đen 3D), n8 (neon đỏ, lõi trắng)."""
    from PIL import Image, ImageDraw, ImageFilter
    text = unicodedata.normalize("NFC", text)
    W, H = img.size
    x, y = xy
    def layer():
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if style == "r5":
        g = layer()
        ImageDraw.Draw(g).text((x, y), text, font=font, fill=(255, 77, 141, 255), anchor="mm",
                               stroke_width=max(3, font.size // 14), stroke_fill=(255, 77, 141, 255))
        img.alpha_composite(g.filter(ImageFilter.GaussianBlur(10)))
        ImageDraw.Draw(img).text((x, y), text, font=font, fill=(225, 29, 42, 255), anchor="mm",
                                 stroke_width=max(3, font.size // 16), stroke_fill=(255, 255, 255, 255))
    elif style == "y7":
        g = layer()
        ImageDraw.Draw(g).text((x, y), text, font=font, fill=(255, 214, 0, 200), anchor="mm",
                               stroke_width=max(4, font.size // 8), stroke_fill=(255, 200, 0, 170))
        img.alpha_composite(g.filter(ImageFilter.GaussianBlur(12)))
        ImageDraw.Draw(img).text((x, y), text, font=font, fill=(255, 224, 0, 255), anchor="mm",
                                 stroke_width=max(3, font.size // 10), stroke_fill=(0, 0, 0, 255))
    elif style == "y2":
        d = ImageDraw.Draw(img)
        sw = max(4, font.size // 16)
        for k in range(2, 17, 2):
            d.text((x + k * font.size / 128, y + k * font.size / 128), text, font=font, fill=(0, 0, 0, 255),
                   anchor="mm", stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        d.text((x, y), text, font=font, fill=(0, 0, 0, 255), anchor="mm", stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        d.text((x, y), text, font=font, fill=(255, 214, 0, 255), anchor="mm", stroke_width=1,
               stroke_fill=(255, 243, 160, 255))
    elif style == "n8":
        for blur, a in ((40, 200), (22, 230), (8, 255)):
            g = layer()
            ImageDraw.Draw(g).text((x, y), text, font=font, fill=(0, 0, 0, 0), anchor="mm",
                                   stroke_width=max(4, font.size // 12), stroke_fill=(255, 26, 46, a))
            img.alpha_composite(g.filter(ImageFilter.GaussianBlur(blur // 2)))
        ImageDraw.Draw(img).text((x, y), text, font=font, fill=(255, 255, 255, 255), anchor="mm",
                                 stroke_width=max(4, font.size // 14), stroke_fill=(255, 26, 46, 255))
        ImageDraw.Draw(img).text((x, y), text, font=font, fill=(255, 255, 255, 255), anchor="mm",
                                 stroke_width=1, stroke_fill=(255, 214, 218, 255))
    else:
        ImageDraw.Draw(img).text((x, y), text, font=font, fill=(255, 255, 255, 255), anchor="mm",
                                 stroke_width=4, stroke_fill=(0, 0, 0, 255))


def make_form_eva(highlights, cfg, path, font_dirs, frame_path, face_y=None, log=print):
    """Form cuối đúng bố cục mẫu Di duyệt (vv/overlay.py): khung 900px ở x=90, y=420;
    ô trái QUẬN, trên phải đường • phường, giữa 3 dòng vàng, dưới khung giá thật, dưới nữa loại nhà đỏ."""
    from PIL import Image
    f = cfg.get("form") or {}
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    di = last_of(highlights, "district")
    if di and di["text"].lower().startswith("phường"):
        di = None
    wd = last_of(highlights, "ward")
    st = last_of(highlights, "street")
    pr = last_of(highlights, "price")
    dims = last_of(highlights, "dims")
    area = last_of(highlights, "area")
    fl = last_of(highlights, "floors")
    rooms = last_of(highlights, "rooms")
    dirn = last_of(highlights, "direction")
    strong = last_of(highlights, "strong")
    extras_h = last_of(highlights, "extras")
    if not (di or st or pr or dims or fl):
        return False
    fr = Image.open(frame_path).convert("RGBA")
    FW = int(f.get("width", 900))
    fr = fr.resize((FW, int(fr.height * FW / fr.width)), Image.LANCZOS)
    FX = (W - FW) // 2
    FY = int(f.get("y", 420))
    if FY > 700:  # skill cũ ghi y=900 cho kiểu thẻ cũ; mẫu EVA đặt khung ở y=420
        FY = 420
    sc = FW / 900.0
    def geo(fy):
        vx = FX + int((898 - 83) / 2394 * FW)
        ht = fy + int((372 - 59) / 1224 * fr.height)
        hb = fy + int((1240 - 59) / 1224 * fr.height)
        return vx, ht, hb
    VX, HT, HB = geo(FY)
    loai = f.get("loai") or (strong.get("loai") if strong and f.get("loai_auto", True) else "")
    loai_cy = int(f.get("loai_cy", HB + int(258 * sc)))
    DG = find_font(font_dirs, ("DelaGothicOne-Regular.ttf", "DelaGothic"))
    BU = find_font(font_dirs, ("Bungee-Regular.ttf", "Bungee"))
    price_dy = int(92 * sc)  # tâm dòng giá tính từ vạch ngang dưới khung
    pr_txt = pr_f = None
    if pr:
        pr_txt = pr["text"]
        for a, b in (cfg.get("replace") or {}).items():
            pr_txt = re.sub(r"(?<![\wÀ-ỹ])" + re.escape(a) + r"(?![\wÀ-ỹ])", b, pr_txt)
        pr_f = _fitv(DG, pr_txt, int(128 * sc), FW)
    lo_f = _fitv(BU, loai.upper(), int(100 * sc), FW) if loai else None
    if pr_f is not None and lo_f is not None:
        # chân chữ "y" của giá + khối nổi 3D chạm dấu "Ề" của MẶT TIỀN: đẩy dòng loại nhà xuống cho đủ khe hở
        need = HB + price_dy + _ink(pr_f, pr_txt, "y2")[3] + int(14 * sc) - _ink(lo_f, loai.upper(), "n8")[1]
        loai_cy = max(loai_cy, int(need))
    # tránh đè mặt: chữ loại nhà / giá nằm dưới khung -> nếu chạm đỉnh đầu thì dời cả form lên, không được thì bỏ chữ loại
    if face_y is not None:
        bottom = (loai_cy + int(60 * sc)) if loai else (HB + int(92 * sc) + int(70 * sc))
        if bottom > face_y - 20:
            shift = bottom - (face_y - 20)
            newFY = max(230, FY - shift)
            FY_shift = FY - newFY
            FY = newFY
            VX, HT, HB = geo(FY)
            loai_cy -= FY_shift
            bottom -= FY_shift
            if loai and bottom > face_y - 20:
                log("Form cuối: chữ loại nhà sẽ đè mặt nên bỏ")
                loai = ""
            log(f"Form cuối: dời lên {FY_shift}px để không đè mặt")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    img.alpha_composite(fr, (FX, FY))
    # lớp khung riêng để video hiện khung trước rồi chữ sau (giống mẫu)
    img.save(path.replace(".png", "_frame.png"))
    # Phudu đặt dấu sắc chữ hoa sát đầu chữ, viền trắng nuốt mất dấu ("TÂN PHU" trong video):
    # dùng Be Vietnam Pro Black (dấu tách rõ), không có mới quay về Phudu
    PH = find_font(font_dirs, ("BeVietnamPro-Black.ttf",)) or find_font(font_dirs, ("Phudu-Variable.ttf", "Phudu"))
    MO = find_font(font_dirs, ("Montserrat-Black.ttf", "Montserrat_900Black.ttf", "Montserrat"))
    # ô trái: tên quận, mỗi chữ 1 dòng
    if di:
        name = strip_kind(di["text"]).upper()
        words = name.split() if not name.isdigit() else ["QUẬN", name]
        cell_w = VX - FX - int(56 * sc)  # chừa quầng hồng quanh chữ, không chạm vạch dọc
        cell_h = HB - FY - int(30 * sc)
        # đo theo nét chữ thật (cả dấu Â/Ú và viền trắng): trước đây chỉ đo bề ngang chữ trơn,
        # dòng cách 1.02 cỡ chữ nên dấu sắc "PHÚ" chạm chân "TÂN" và chữ dài đè vạch dọc của khung
        gap = int(10 * sc)
        fnt = _vfont(PH, int(112 * sc))
        while fnt.size > 30:
            boxes = [_ink(fnt, w_, "r5") for w_ in words]
            wide = max(bx[2] - bx[0] for bx in boxes)
            tall = sum(bx[3] - bx[1] for bx in boxes) + gap * (len(words) - 1)
            if wide <= cell_w and tall <= cell_h:
                break
            fnt = _vfont(PH, fnt.size - 3)
        boxes = [_ink(fnt, w_, "r5") for w_ in words]
        tall = sum(bx[3] - bx[1] for bx in boxes) + gap * (len(words) - 1)
        cx, cy = (FX + VX) // 2, (FY + HB) // 2 - int(10 * sc)
        y = cy - tall / 2
        for wd_, bx in zip(words, boxes):
            _styled(img, (int(cx - (bx[0] + bx[2]) / 2), int(y - bx[1])), wd_, fnt, "r5")
            y += (bx[3] - bx[1]) + gap
    # trên phải: Đường • P.Phường
    st_txt = st["text"] if st else ""
    if st_txt and f.get("street_prefix", False) is False:
        bare = re.sub(r"^(Đường|Phố)\s+", "", st_txt)
        st_txt = st_txt if (re.search(r"\d", bare) or len(bare) <= 3) else bare
    top = " • ".join(x for x in [st_txt,
                                 ("P." + strip_kind(wd["text"])) if wd else ""] if x)
    rw = FX + FW - VX - int(30 * sc)
    if top:
        _styled(img, ((VX + FX + FW) // 2 + int(8 * sc), HT - int(62 * sc)), top,
                _fitv(PH, top, int(42 * sc), rw), "r5")
    # giữa: 3 dòng vàng
    l1 = dims["text"].replace("x", "m x ") if dims else ""
    l2 = " • ".join(x for x in [area["text"].replace(" m²", "m²") if area else "",
                                (extras_h["text"].split(" • ")[0] if extras_h else "") or (dirn["text"] if dirn else "")] if x)
    struct = fl.get("structure") if fl else None
    l3 = " • ".join(x for x in [struct or (fl["text"] if fl else ""),
                                ((rooms["text"].replace(" Phòng ngủ", "PN") if f.get("rooms_short") else rooms["text"])
                                 if rooms else "")] if x)
    lines = [(t, s) for t, s in ((l1, 62), (l2, 48), (l3, 48)) if t]
    if lines:
        mw = rw - int(36 * sc)  # chừa vạch dọc bên phải khung + viền chữ ("Phòng ngủ" chạm vạch)
        fonts = [_fitv(MO, t, int(s * sc), mw) for t, s in lines]
        gap = int(6 * sc)
        tot = sum(int(fn.size * 1.15) for fn in fonts) + gap * (len(fonts) - 1)
        y = (HT + HB) // 2 + int(6 * sc) - tot // 2
        for (t, _), fn in zip(lines, fonts):
            hgt = int(fn.size * 1.15)
            _styled(img, ((VX + FX + FW) // 2, y + hgt // 2), t, fn, "y7")
            y += hgt + gap
    # giá thật
    if pr_f is not None:
        _styled(img, (W // 2, HB + price_dy), pr_txt, pr_f, "y2")
    if loai:
        _styled(img, (W // 2, loai_cy), loai.upper(), lo_f, "n8")
    img.save(path)
    return True


def form_text_layer(full_png, frame_png, out_png):
    """Lớp chữ của form = form đầy đủ trừ lớp khung (để chữ hiện sau khung)."""
    from PIL import Image, ImageChops
    a = Image.open(full_png).convert("RGBA")
    b = Image.open(frame_png).convert("RGBA")
    # giữ điểm ảnh khác lớp khung (chữ, viền chữ); chỗ chỉ có khung thì trong suốt
    d = ImageChops.difference(a, b)
    m = d.getchannel(0)
    for ch in (1, 2, 3):   # tính cả kênh trong suốt: viền chữ đen trên nền trong suốt vẫn giữ
        m = ImageChops.lighter(m, d.getchannel(ch))
    diff = m.point(lambda v: 255 if v > 6 else 0)
    out = a.copy()
    out.putalpha(ImageChops.multiply(a.getchannel("A"), diff))
    out.save(out_png)
    return out_png
