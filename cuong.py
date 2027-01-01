"""Kiểu "Anh Cường – thẻ xanh vàng" (làm theo 5 video tháng 12 trong 8 video mẫu của CTV Cường, Di gửi 31/12/2026).

- Tiêu đề có sẵn từ khung hình đầu: Nhà phố / Tên đường – Quận (xanh viền trắng) / viên xanh "4x12" nối thẻ vàng "Giá chỉ 6.x TỶ".
- Chữ nhấn là thẻ đồ hoạ, hiện đúng lúc nói: kính xanh KẾT CẤU, cặp PHÒNG NGỦ | VỆ SINH, cặp NGANG | DÀI, thẻ vàng giá,
  thanh vàng / thanh kính cho điểm mạnh, danh sách "Vị trí" đánh số hiện dần từng dòng.
- Mỗi thẻ hiện nền trước, chữ sau 0.13 giây; mọi thẻ canh giữa ở x = 476 để chừa cột nút TikTok.
- Thẻ tự dời / thu nhỏ để không che mặt. Không có form cuối (mẫu không có), kết bằng thẻ "Liên hệ XEM NHÀ".
Thiếu thông tin nào thì bỏ thẻ đó, không tự bịa.
"""
import os
import re
import unicodedata

import moigioiduy as mgd
import phatnhangon as pnn

CX, LEFT, RIGHT = 476, 122, 829
MED, SEMI, XB, BLK, ITA = ("MontCuong-500.ttf", "MontCuong-600.ttf", "MontCuong-800.ttf", "MontCuong-900.ttf",
                           "MontCuong-900Italic.ttf")
GOLD_TXT, GREEN_TXT = ("#FFDD55", "#F59A17"), ("#0F8030", "#033E18")
GOLD_BOX, GREEN_BOX = ("#F4B646", "#AA5F12"), ("#0C7A2C", "#04401B")
GLASS = ("#17A066", "#0A6B45")
CREAM, WHITE = "#FBEB8A", "#FFFFFF"
MIN_TOP, LOW_BOTTOM = 215, 1290

# (mẫu câu, chữ to, nhãn nhỏ). Chỉ hiện khi người nói có nhắc tới.
POINTS = [
    (r"công nhận đủ", "CÔNG NHẬN ĐỦ", ""),
    (r"không (?:dính |bị |vướng )?quy hoạch", "KHÔNG QUY HOẠCH", ""),
    (r"ban công[^.]{0,18}thoáng", "BAN CÔNG THOÁNG", "Đều có"),
    (r"vừa ở vừa kinh doanh", "VỪA Ở VỪA KINH DOANH", "Thích hợp"),
    (r"kinh doanh[^.]{0,14}(?:sầm uất|sầm út)", "KINH DOANH SẦM UẤT", "Khu vực"),
    (r"(?:mở|làm) văn phòng", "MỞ VĂN PHÒNG", "Thích hợp"),
    (r"(?:kinh doanh|bán hàng|bán) online", "BÁN ONLINE", "Thích hợp"),
    (r"(?:ô tô|xe hơi)[^.]{0,24}ngày đêm", "Ô TÔ ĐẬU NGÀY ĐÊM", "Hẻm rộng"),
    (r"giảm giá[^.]{0,8}nhiều lần|nhiều lần giảm", "GIẢM GIÁ NHIỀU LẦN", "Chủ đã"),
    (r"gấp bán|bán gấp|cần bán gấp", "CHỦ GẤP BÁN", ""),
    (r"(?:đón|ăn) tết", "ĐÓN TẾT", "Vào ở ngay"),
    (r"mới keng|còn mới|mới toanh|nhà mới xây|mới xây", "CÒN MỚI", "Nhà"),
] + pnn.POINTS


def on(cfg):
    t = cfg.get("title") or {}
    return bool(t.get("enabled")) and t.get("style") == "cuong"


def _title_case(x):
    return " ".join(w if re.search(r"\d", w) else w[:1].upper() + w[1:].lower() for w in (x or "").split())


def gia_so(v, exact=True):
    v = float(v)
    return f"{v:.3f}".rstrip("0").rstrip(".") if exact or v == int(v) else f"{int(v)}.x"


def _low(words):
    return [re.sub(r"[.,!?…:;]+$", "", unicodedata.normalize("NFC", w["w"]).strip().lower()) for w in words]


def so_wc(words, facts=None):
    """Số phòng vệ sinh: tin đăng trước, rồi lời nói. Không biết thì rỗng."""
    for x in (facts or {}).get("extras") or []:
        m = re.fullmatch(r"(\d{1,2})\s*WC", str(x).strip(), re.I)
        if m:
            return m.group(1)
    m = re.search(r"(?<![\d.,])(\d{1,2}) (?:phòng |nhà )?(?:vệ sinh|wc|toilet)", " ".join(_low(words)))
    return m.group(1) if m else ""


# ================================================= địa điểm + khoảng cách ====
_NOI = {"chỉ", "khoảng", "có", "tầm", "cách", "đây", "là", "chừng", "đi", "chạy", "mất", "thôi", "ra", "tới", "đến", "qua", "sang",
        "ngay", "về", "mình", "gần", "đi", "bộ", "xe"}


def _so_do(low, i):
    """low[i:] bắt đầu bằng "200 mét" / "200m" / "5 phút" -> (chữ gọn, số từ đã dùng)."""
    if i < 0 or i >= len(low):
        return None
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)(m|km)?", low[i])
    if not m:
        return None
    if m.group(2):
        return low[i], 1
    nx = low[i + 1] if i + 1 < len(low) else ""
    dv = {"mét": "m", "m": "m", "phút": " phút", "km": "km", "cây": "km"}.get(nx)
    if not dv or (i + 2 < len(low) and low[i + 2] == "vuông"):
        return None
    return m.group(1) + dv, 2


def _xa(low, a, b):
    """Khoảng cách nói ngay sau hoặc ngay trước tên địa điểm (từ a tới b), chỉ cách nhau vài từ nối."""
    i = b
    while i < len(low) and i - b < 5 and low[i] in _NOI:
        i += 1
    r = _so_do(low, i)
    if r:
        return r[0]
    i = a - 1
    while i > 0 and a - i < 6 and low[i] in _NOI:
        i -= 1
    for k in (i, i - 1):
        r = _so_do(low, k)
        if r and k + r[1] == i + 1:
            return r[0]
    return ""


def dia_diem(words, s, lo, hi):
    """[(giây, "Chợ Tân Hương 200m")] theo thứ tự người nói nhắc tới."""
    low, out, seen = _low(words), [], set()
    for t, names, last in pnn.pins(words, lo, hi):
        for i, name in enumerate(names):
            tt = t + (last - t) * i / max(1, len(names) - 1)
            key = _low([{"w": w} for w in name.split()])
            hit = [j for j in range(len(low)) if low[j:j + len(key)] == key and words[j]["s"] >= t - 0.1]
            xa = _xa(low, hit[0], hit[0] + len(key)) if hit else ""
            name = _dep(name)
            if hit and low[max(0, hit[0] - 2):hit[0]] == ["đối", "diện"]:
                name = "Đối diện " + name
            out.append((words[hit[0]]["s"] if hit else tt, name, xa))
    # trục đường lớn gần nhà: "10 mét là ngay trục đường Lê Thúc Hoạch"
    skip = {(s[k] or "").lower() for k in ("street", "ward", "district")}
    for i, w in enumerate(words):
        n = 2 if low[i:i + 2] in (["trục", "đường"], ["ra", "đường"], ["ngay", "đường"]) else 0
        if not n:
            continue
        j = i + n
        while j < len(words) and j - i - n < 4 and pnn._cap(words[j]["w"]) and low[j] not in ("quận", "phường"):
            j += 1
            if re.search(r"[.,!?…]$", words[j - 1]["w"].strip()):
                break
        name = " ".join(x["w"].strip(" .,!?…:;") for x in words[i + n:j])
        if j - i - n >= 2 and name.lower() not in skip and lo <= words[i]["s"] <= hi:
            out.append((words[i]["s"], name, _xa(low, i, j)))
    # "trung tâm của quận Tân Phú"
    for i in range(len(low) - 2):
        if low[i:i + 2] == ["trung", "tâm"] and lo <= words[i]["s"] <= hi:
            j = i + 2
            while j < len(low) and low[j] in ("của", "quận"):
                j += 1
            k = j
            while k < len(words) and k - j < 3 and pnn._cap(words[k]["w"]):
                k += 1
                if re.search(r"[.,!?…]$", words[k - 1]["w"].strip()):
                    break
            name = " ".join(x["w"].strip(" .,!?…:;") for x in words[j:k])
            if s["district"] and name.upper() == s["district"]:
                out.append((words[i]["s"], f"Trung tâm {name}", ""))
    res = []
    ten = [n.lower() for _, n, _ in out]
    for t, name, xa in sorted(out):
        if any(n.startswith(name.lower() + " ") for n in ten):
            continue                      # "Chợ" khi đã có "Chợ Tân Phú"
        if name.lower() not in seen:
            seen.add(name.lower())
            res.append((t, f"{name} {xa}".strip()))
    return res


def _dep(name):
    name = re.sub(r"^(Gần|Sát|Cạnh) (.)", lambda m: m.group(2).upper(), name)
    name = re.sub(r"^(Trường )?Đại học", "ĐH", name, flags=re.I)
    return name.capitalize() if name.isupper() and " " in name else name


# ================================================= xếp lịch ====
def lich(words, s, wc, tend, lim):
    """Danh sách thẻ theo lời nói (chưa vẽ, chưa né mặt)."""
    items, first = [], {}
    put = mgd._place
    said = [h for h in mgd._said(words, ["area", "dims", "floors", "rooms", "alley", "price"], s["area"]) if h["t"] > tend]
    for h in said:
        first.setdefault(h["kind"], h["t"])
    low = _low(words)
    ng = [w["s"] for w, a, b in zip(words, low, low[1:]) if a == "ngang" and re.match(r"\d", b) and w["s"] > tend]
    if ng:
        first["dims"] = min(ng[0], first.get("dims", 1e9))
    if s["price"]:
        ts = [h["t"] for h in said if h["kind"] == "price"]
        if ts:
            put(items, ts[-1], 3.4, lim, 3.0, "gia", so=gia_so(s["price"]))
            if ts[-1] - ts[0] > 12:
                put(items, ts[0], 3.0, lim, 2.0, "gia", so=gia_so(s["price"]))
    if s["w"] and s["l"] and "dims" in first:
        put(items, first["dims"], 3.4, lim, 3.0, "doi", a=mgd._dot(s["w"]), la="Ngang", b=mgd._dot(s["l"]), lb="Dài")
    m = re.match(r"(\d+)\s+(.+)", s.get("floors_short") or "")
    if m and "floors" in first:
        put(items, first["floors"], 3.0, lim, 2.5, "ket_cau", so=m.group(1), chu=m.group(2))
    m = re.match(r"(\d+)", s["rooms"])
    if m and "rooms" in first:
        if wc:
            put(items, first["rooms"], 3.0, lim, 2.5, "doi", a=m.group(1), la="Phòng ngủ", b=wc, lb="Vệ sinh")
        else:
            put(items, first["rooms"], 2.8, lim, 2.5, "vang", big=f"{m.group(1)} PHÒNG", small="Phòng ngủ")
    if s["area"] and "area" in first:
        put(items, first["area"], 2.6, lim, 1.5, "vang", big=f"{mgd._dot(s['area'])}M²", small="Diện tích")
    # loại nhà / hẻm: chữ lấy từ tin đăng, hiện lúc người nói nhắc "hẻm" hoặc "mặt tiền"
    if s["alley"]:
        hem = s["alley"].startswith("HẺM")
        ts = [w["s"] for i, w in enumerate(words) if w["s"] > tend and
              (low[i] == "hẻm" if hem else low[i:i + 2] == ["mặt", "tiền"])]
        big = re.sub(r"^HẺM\s*", "", mgd._dot(s["alley"])) if hem else s["alley"]
        if ts and big:
            put(items, ts[0], 2.8, lim, 1.5, "vang", big=big, small="Hẻm" if hem else "Sở hữu")
    text = " ".join(low)
    # kết: Liên hệ xem nhà
    cuoi = [(w["s"], low[i:i + 2]) for i, w in enumerate(words) if w["s"] > 0.6 * words[-1]["e"]]
    ts = [t for t, x in cuoi if x in (["liên", "hệ"], ["xem", "nhà"])] or [t for t, x in cuoi if x == ["thông", "tin"]]
    if ts:
        put(items, ts[0], 4.0, lim, 2.0, "kinh", big="XEM NHÀ • GẶP CHỦ" if "gặp chủ" in text else "XEM NHÀ", small="Liên hệ")
    # pháp lý: chỉ ghi điều người nói đã nói
    ts = [w["s"] for i, w in enumerate(words) if w["s"] > tend and (low[i:i + 2] in (["sổ", "riêng"], ["sổ", "hồng"], ["pháp", "lý"], ["hoàn", "công"]))
          and not {"không", "chưa"} & set(low[max(0, i - 2):i])]
    so = [x for x, r in (("SỔ RIÊNG", r"sổ (?:hồng )?riêng"), ("HOÀN CÔNG ĐỦ", r"(?<!chưa )(?<!không )hoàn công")) if re.search(r, text)]
    if ts and so:
        put(items, ts[0], 2.8, lim, 1.5, "kinh", big=" • ".join(so), small="Pháp lý")
    # danh sách vị trí: mở ở địa điểm đầu tiên, thêm dòng khi nói tới chỗ mới; thẻ khác chen vào thì nhường
    ds = dia_diem(words, s, tend + 0.05, lim - 1.3)[:4]
    i = 0
    while i < len(ds):
        j = i
        while j + 1 < len(ds) and ds[j + 1][0] - ds[j][0] < 9:
            j += 1
        t0, L = ds[i][0], ds[j][0] - ds[i][0] + 3.2
        if put(items, t0, L, lim, 1.5, "vi_tri"):
            it = items[-1]
            it["rows"] = [(n, max(t, it["t0"] + 0.25)) for t, n in ds[:j + 1] if t < it["t1"] - 0.9]
            if len(it["rows"]) > i:
                i = len(it["rows"])
                continue
            items.pop()
        i += 1
    # điểm mạnh: chen vào chỗ trống, xen kẽ thanh vàng và thanh kính
    seen, n = {i.get("big") for i in items}, 0
    for t, big, small in pnn.points(words, POINTS):
        if t > tend and big not in seen and put(items, t, 2.6, lim, 0.9, "vang" if n % 2 == 0 else "kinh", big=big, small=small):
            seen.add(big)
            n += 1
    return sorted(items, key=lambda x: x["t0"])


# ================================================= vẽ thẻ ====
class _To:
    """Tờ giấy vẽ 2 lần cỡ thật. Toạ độ ghi theo khung 1080x1920 của mẫu; k, dy: thu nhỏ quanh x = CX và dời dọc."""
    SS = 2

    def __init__(self, cfg, top, bottom, k=1.0, new_top=None):
        from PIL import Image
        self.cfg, self.top, self.k = cfg, top, k
        self.ny = top if new_top is None else new_top
        self.pad = 24
        self.im = Image.new("RGBA", (1080 * self.SS, int(((bottom - top) * k + 2 * self.pad) * self.SS)), (0, 0, 0, 0))

    def X(self, x):
        return (CX + (x - CX) * self.k) * self.SS

    def Y(self, y):
        return ((y - self.top) * self.k + self.pad) * self.SS

    def font(self, name, size, text="", max_w=0):
        f = mgd._font(self.cfg, ("", name), max(8, round(size * self.k * self.SS)))
        if max_w and text:
            w = f.getlength(text)
            lim = max_w * self.k * self.SS
            if w > lim:
                f = mgd._font(self.cfg, ("", name), max(8, int(size * self.k * self.SS * lim / w)))
        return f

    def width(self, f, text):
        return f.getlength(text) / self.SS / self.k

    def _grad(self, y0, y1, c, a):
        """Dải màu dọc cỡ cả tờ, đổi từ c[0] sang c[1] giữa y0 và y1 (px của tờ)."""
        import numpy as np
        from PIL import Image, ImageColor
        w, h = self.im.size
        t = np.clip((np.arange(h) - y0) / max(1.0, y1 - y0), 0, 1)[:, None]
        p, q = (np.array(ImageColor.getrgb(x), float) for x in c)
        col = np.concatenate([p + (q - p) * t, a[0] + (a[1] - a[0]) * t], 1).round().astype("uint8")
        return Image.fromarray(np.repeat(col[:, None], w, 1), "RGBA")

    def _paste(self, layer, mask):
        from PIL import ImageChops
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        self.im.alpha_composite(layer)

    def box(self, x0, y0, x1, y1, r, c, a=(255, 255), line="", lw=0, inner="", shadow=0, flat_right=False):
        from PIL import Image, ImageDraw, ImageFilter
        b = [self.X(x0), self.Y(y0), self.X(x1), self.Y(y1)]
        S = self.k * self.SS
        r = min(r, (b[3] - b[1]) / 2 / S - 1)      # Pillow lỗi khi bo tròn đúng bằng nửa chiều cao
        cor = (True, not flat_right, not flat_right, True)
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle(b, r * S, fill=255, corners=cor)
        if shadow:
            sh = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
            sm = Image.new("L", self.im.size, 0)
            ImageDraw.Draw(sm).rounded_rectangle([b[0] + 3 * S, b[1] + 6 * S, b[2] + 3 * S, b[3] + 6 * S], r * S, fill=shadow, corners=cor)
            sh.putalpha(sm.filter(ImageFilter.GaussianBlur(5 * S)))
            if a[0] < 255:                    # thẻ kính: bóng chỉ nằm ngoài, không làm tối mặt kính
                sh.paste((0, 0, 0, 0), (0, 0), m)
            self.im.alpha_composite(sh)
        self._paste(self._grad(b[1], b[3], c, a), m)
        d = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        dd = ImageDraw.Draw(d)
        if lw:
            dd.rounded_rectangle(b, r * S, outline=line, width=max(1, round(lw * S)), corners=cor)
        if inner:
            g = 7 * S
            dd.rounded_rectangle([b[0] + g, b[1] + g, b[2] - (0 if flat_right else g), b[3] - g], max(2, r * S - g), outline=inner,
                                 width=max(1, round(1.4 * S)), corners=cor)
        self.im.alpha_composite(d)

    def text(self, x, y, s, f, c, an="mm", stroke="", sw=0, shadow=0):
        """y là tâm chiều cao chữ HOA (không tính dấu), nên chữ có dấu hay không vẫn thẳng hàng."""
        from PIL import Image, ImageDraw, ImageFilter
        cap = f.getbbox("H", anchor="ls")
        hc = -cap[1]
        S = self.k * self.SS
        px, base = self.X(x), self.Y(y) + hc / 2
        if an[0] == "m":
            px -= f.getlength(s) / 2
        elif an[0] == "r":
            px -= f.getlength(s)
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).text((px, base), s, font=f, fill=255, anchor="ls")
        wide = m
        if sw:
            wide = Image.new("L", self.im.size, 0)
            ImageDraw.Draw(wide).text((px, base), s, font=f, fill=255, anchor="ls", stroke_width=max(1, round(sw * S)))
        if shadow:
            sh = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
            q = Image.new("L", self.im.size, 0)
            q.paste(wide, (int(2 * S), int(3 * S)))
            sh.putalpha(q.filter(ImageFilter.GaussianBlur(3 * S)).point(lambda v: v * shadow // 255))
            self.im.alpha_composite(sh)
        if sw:
            self._paste(self._grad(0, 1, (stroke, stroke), (255, 255)), wide)
        c = (c, c) if isinstance(c, str) else c
        self._paste(self._grad(base - hc, base, c, (255, 255)), m)

    def save(self, path):
        """Lưu phần có hình, trả về (x, y) trên khung thật."""
        from PIL import Image
        im = self.im.resize((self.im.width // self.SS, self.im.height // self.SS), Image.LANCZOS)
        bb = im.getchannel("A").getbbox()
        if not bb:
            return None
        im.crop(bb).save(path)
        return bb[0], bb[1] + int(self.ny) - self.pad


def _kinh(p, x0, y0, x1, y1, flat=False):
    p.box(x0, y0, x1, y1, (y1 - y0) / 2, GLASS, (172, 196), "#C9F5DD", 1.6, "#FFFFFF30", 70, flat)


def _vang(p, x0, y0, x1, y1, r=20):
    p.box(x0, y0, x1, y1, r, GOLD_BOX, (255, 255), CREAM, 4, "#6B3A0666", 110)


def _tieu_de(cfg, s):
    t = cfg["title"]
    noi = " – ".join(_title_case(x) for x in (s["street"], s["district"] or s["ward"]) if x)
    trai = f"{mgd._dot(s['w'])}x{mgd._dot(s['l'])}" if s["w"] and s["l"] else (f"{mgd._dot(s['area'])}m²" if s["area"] else "")
    gia = gia_so(s["price"], bool(t.get("exact_price"))) if s["price"] else ""

    def ve(p, lop):
        if noi:
            p.text(CX, 246, t.get("lead", "Nhà phố"), p.font(MED, 66), GREEN_TXT, "mm", WHITE, 2.5, 60)
            p.text(CX, 316, noi, p.font(ITA, 62, noi, 700), GREEN_TXT, "mm", WHITE, 3, 60)
        if trai and gia:
            p.box(126, 436, 460, 583, 73, GREEN_BOX, (255, 255), "#57B36F", 2, "#FFFFFF22", 110, True)
            p.text(284, 509, trai, p.font(BLK, 92, trai, 236), GOLD_TXT)
        if gia:
            x0, x1 = (442, 826) if trai else (270, 682)
            c = (x0 + x1) / 2
            _vang(p, x0, 387, x1, 632)
            p.text(c, 428, "Giá chỉ", p.font(SEMI, 34), WHITE)
            _so_gia(p, c, 516, gia, 156, 64, x1 - x0 - 56)
        elif trai:
            _vang(p, 270, 420, 682, 600)
            p.text(CX, 510, trai, p.font(BLK, 110, trai, 350), GREEN_TXT, "mm", CREAM, 4)
    return (215, 632 if gia else (600 if trai else 350)), ve


def _so_gia(p, c, y, so, size, dv, max_w):
    f, g = p.font(BLK, size), p.font(BLK, dv)
    w = p.width(f, so) + 12 + p.width(g, "TỶ")
    if w > max_w:
        f, g = p.font(BLK, size * max_w / w), p.font(BLK, dv * max_w / w)
        w = max_w
    x = c - w / 2
    p.text(x, y, so, f, GREEN_TXT, "lm", CREAM, 4, 60)
    lech = (f.getbbox("H", anchor="ls")[1] - g.getbbox("H", anchor="ls")[1]) / 2 / p.k / p.SS     # TỶ nằm sát chân số
    p.text(x + p.width(f, so) + 12, y - lech, "TỶ", g, GREEN_TXT, "lm", CREAM, 3)


def _the(p0, it):
    """Trả về ((trên, dưới), vẽ nền, vẽ chữ) của một thẻ."""
    k = it["kind"]
    if k == "ket_cau":
        f1, f2 = p0.font(BLK, 192), p0.font(XB, 70, it["chu"], 400)
        w1, w2 = p0.width(f1, it["so"]), p0.width(f2, it["chu"])
        w = max(470, 70 + w1 + 20 + w2 + 75)
        a = CX - w / 2

        def chu(p):
            p.text(a + 70, 437, "Kết cấu", p.font(SEMI, 48), WHITE, "lm", shadow=70)
            p.text(a + 66, 546, it["so"], p.font(BLK, 192), GOLD_TXT, "lm", shadow=70)
            p.text(a + 66 + w1 + 20, 528, it["chu"], p.font(XB, 70, it["chu"], 400), GOLD_TXT, "lm", shadow=70)
        return (386, 653), lambda p: _kinh(p, a, 386, a + w, 653), chu
    if k == "doi":
        def nen(p):
            _kinh(p, 170, 407, 536, 624, True)
            _vang(p, 520, 361, 778, 670)

        def chu(p):
            p.text(343, 480, it["a"], p.font(BLK, 152, it["a"], 260), GOLD_TXT, shadow=70)
            p.text(343, 580, it["la"], p.font(SEMI, 42), WHITE, shadow=70)
            p.text(649, 468, it["b"], p.font(BLK, 152, it["b"], 200), GREEN_TXT, "mm", CREAM, 4)
            p.text(649, 614, it["lb"], p.font(SEMI, 42), WHITE)
        return (361, 670), nen, chu
    if k == "gia":
        f, g = p0.font(BLK, 214), p0.font(BLK, 66)
        w = max(368, min(600, p0.width(f, it["so"]) + 12 + p0.width(g, "TỶ") + 90))

        def nen(p):
            _vang(p, CX - w / 2, 420, CX + w / 2, 664)
            _kinh(p, CX - w / 2 - 20, 370, CX + w / 2 + 20, 450)

        def chu(p):
            p.text(CX, 409, "Giá chỉ", p.font(XB, 48), WHITE, shadow=90)
            _so_gia(p, CX, 550, it["so"], 208, 66, w - 60)
        return (370, 664), nen, chu
    if k in ("vang", "kinh"):
        big, small = it["big"], it.get("small", "")
        vang = k == "vang"
        f = p0.font(BLK if vang else XB, 122)
        bw = p0.width(f, big)
        cao = bw <= 640
        if cao:                             # chữ ngắn: thẻ cao, chữ to
            c = min(1.0, 575 / bw)
            bw *= c
            size, w, y0, y1, yl, yt, ls = 122 * c, max(390, bw + 130), 395, 637, 446, 553 if small else 520, 46
        else:                               # chữ dài: thanh ngang trải đều 707 px như mẫu
            size = min(84, 122 * 640 / bw)
            h = size * 1.2 + (58 if small else 34)
            w, y0, y1, ls = RIGHT - LEFT, 519 - h / 2, 519 + h / 2, 32
            yl, yt = y0 + 25, y1 - size * 0.6 - 2 if small else 523
        a, b = CX - w / 2, CX + w / 2

        def chu(p):
            fb = p.font(BLK if vang else XB, size)
            if vang:
                if small:
                    p.text(CX, yl, small, p.font(SEMI, ls), WHITE)
                p.text(CX, yt, big, fb, GREEN_TXT, "mm", CREAM, 3.5)
            else:
                x = CX - p.width(fb, big) / 2
                if small:
                    p.text(x + 3, yl, small, p.font(SEMI, ls), WHITE, "lm", shadow=70)
                p.text(x, yt, big, fb, GOLD_TXT, "lm", shadow=90)
        return (y0, y1), (lambda p: _vang(p, a, y0, b, y1, 20 if cao else 14)) if vang else (lambda p: _kinh(p, a, y0, b, y1)), chu
    raise ValueError(k)


def _dong_vi_tri(p, i, name):
    y0 = 523 + 94 * i
    p.box(LEFT, y0, RIGHT, y0 + 72, 36, GLASS, (196, 120), "#C9F5DD", 1.4, "#FFFFFF24", 60)
    c = LEFT + 38
    p.box(c - 31, y0 + 5, c + 31, y0 + 67, 31, GOLD_BOX, (255, 255), CREAM, 3, "", 80)
    p.box(c - 21, y0 + 15, c + 21, y0 + 57, 21, ("#EFA93A", "#C27A1C"), (255, 255), "#7A4408", 1.6)
    p.text(c, y0 + 36, str(i + 1), p.font(BLK, 36), "#3A2203")
    p.text(c + 46, y0 + 37, name, p.font(XB, 46, name, 600), WHITE, "lm", shadow=110)


def cho_dat(top, bottom, ft, cam=None):
    """(k, mép trên mới): dời lên / thu nhỏ cho khỏi che mặt; hết chỗ thì đặt dưới ngực, trên phụ đề."""
    if ft is None or bottom <= ft - 20:
        return 1.0, top
    h, room = bottom - top, ft - 20 - MIN_TOP
    if h <= room:
        return 1.0, ft - 20 - h
    if room / h >= 0.72:
        return room / h, MIN_TOP
    duoi = (LOW_BOTTOM - (cam or 1e9) - 20) / h      # quay cận: chỗ trống từ cằm tới phụ đề
    if room / h < 0.6 and duoi >= 0.72:
        k = min(1.0, duoi)
        return k, LOW_BOTTOM - h * k
    return max(0.6, room / h), MIN_TOP


def plan(S, cfg, highlights, base, form_t, tmp, log):
    """Xếp lịch + vẽ PNG. Trả về các lớp cho ffmpeg: (t0, t1, png, "cg", {x, y, dx, dy, fin, main})."""
    import extras
    import macdinh
    words, dur = S["new_words"], S["new_dur"]
    if not words:
        return []
    s = pnn.specs(highlights, words)
    if not s["w"]:      # "ngang 4 sâu vào 12m" (nói tắt, không có chữ mét) mà tin đăng không ghi kích thước
        m = re.search(r"ngang (\d{1,2}(?:[.,]\d+)?)(?: ?mét| ?m)? (?:sâu|dài)(?: vào)? (\d{1,3}(?:[.,]\d+)?)",
                      re.sub(r"(\d) ([.,]\d)", r"\1\2", " ".join(_low(words))))
        if m and 2 <= float(m.group(1).replace(",", ".")) <= float(m.group(2).replace(",", ".")):
            s["w"], s["l"] = pnn._num(m.group(1).replace(",", ".")), pnn._num(m.group(2).replace(",", "."))
    lim = (form_t if form_t is not None else dur) - 0.25
    tend = max(0.8, min(float(cfg["title"].get("duration", 4.6)), lim - 0.5))
    items = lich(words, s, so_wc(words, S.get("facts")), tend, lim) if (cfg.get("emphasis") or {}).get("enabled") else []
    phu = [(o[2], o[2] + o[3]) for o in S.get("overlays") or []]
    faces = [(t, f) for t, f in macdinh.main_faces(base, log) if f]

    def mat(t0, t1):
        """(đỉnh đầu cao nhất, cằm thấp nhất) khi mặt thật sự đang hiện (không bị cảnh trám che)."""
        fs = [f for t, f in faces if t0 - 0.1 <= t <= t1 + 0.1 and not any(a <= t <= b for a, b in phu)]
        if not fs:
            return None, None
        tops, chins = sorted(f[1] - 0.32 * f[3] for f in fs), sorted(f[1] + f[3] for f in fs)
        n = len(fs) // 10                      # bỏ vài khung người nói nhún lên / dò mặt lệch
        return tops[n], chins[-1 - n]

    cards, n = [], [0]

    def lop(t0, t1, vung, ve, dat, main=False, fin=0.18, dx=0, dy=0):
        p = _To(cfg, vung[0], vung[1], *dat)
        ve(p)
        png = os.path.join(tmp, f"cg{n[0]}.png")
        n[0] += 1
        pos = p.save(png)
        if pos:
            cards.append((t0, t1, png, "cg", {"x": pos[0], "y": pos[1], "dx": dx, "dy": dy, "fin": fin, "main": main}))

    vung, ve = _tieu_de(cfg, s)
    lop(0.0, tend, vung, lambda p: ve(p, None), cho_dat(*vung, *mat(0, tend)), fin=0)     # có ngay ở khung hình đầu
    for it in items:
        t0, t1 = it["t0"], it["t1"]
        if it["kind"] == "vi_tri":
            vung = (405, 523 + 94 * len(it["rows"]))
            dat = cho_dat(*vung, *mat(t0, t1))
            lop(t0, t1, vung, lambda p: p.text(LEFT + 4, 446, "Vị trí", p.font(ITA, 76), GREEN_TXT, "lm", WHITE, 3.5, 60), dat, True)
            for i, (name, t) in enumerate(it["rows"]):
                lop(t, t1, vung, lambda p, i=i, name=name: _dong_vi_tri(p, i, name), dat, i > 0 and t - t0 > 0.6, dx=-24)
            continue
        vung, nen, chu = _the(_To(cfg, 0, 10), it)
        dat = cho_dat(*vung, *mat(t0, t1))
        lop(t0, t1, vung, nen, dat, True, dx=-22)
        lop(t0 + 0.13, t1, vung, chu, dat, fin=0.22, dy=12)
    cfg["_cg"] = {"title_end": tend, "ding": [i["t0"] + 0.13 for i in items if i["kind"] == "gia"]}
    log("Thẻ: " + (", ".join(f"{it.get('big') or it.get('so') or it.get('a') or ' / '.join(r[0] for r in it.get('rows', []))}"
                             f" {it['t0']:.1f}–{it['t1']:.1f}s" for it in items) or "không có"))
    return cards
