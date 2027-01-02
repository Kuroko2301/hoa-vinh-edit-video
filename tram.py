"""Kiểu "Trâm Nhà Đẹp" (làm theo 8 video mẫu khác nhau của chị Trâm, Di gửi 01/01/2027).

Thẻ cam (title.style "tram", theo 4 video Lê Thúc Hoạch / Diệp Minh Châu):
- Tiêu đề: nhãn đường · quận / "4 × 22M · 6.x Đ" / một cảnh hoạt hình nhỏ (tin nhắn của chủ, biển hiệu, đường đua, chọn nhà).
- Theo lời nói: cặp chữ trắng + cam, lô đất trên nền lưới, sơ đồ vị trí, toà nhà xếp từng tầng, bảng giá trượt từ trái.
- Hai bộ màu: cam và vàng (title.theme: "cam" | "vang" | "auto" = mỗi căn một màu).
Chữ vàng (subtitles.style "hieu_thich_nha" với unit "đồng") dùng chung ảnh bìa và chữ thương hiệu ở đây.
Cả hai: bìa vàng nằm ở 0.1 giây đầu (cover.style "tram"). Không phụ đề, không form cuối (mẫu không có).
Thiếu thông tin nào thì bỏ phần đó, không tự bịa. Giá viết "Đ" / "Đồng", không dùng "Tỷ".
"""
import math
import os
import re
import zlib

import moigioiduy as mgd
import phatnhangon as pnn

INTER, FIRA_I, FIRA, ANTON, MONT = ("InterTram-BlackItalic.ttf", "FiraSansExtraCondensed-BlackItalic.ttf",
                                    "FiraSansExtraCondensed-Black.ttf", "Anton-Regular.ttf", "MontserratHTN-Black.ttf")
PILL = "BeVietnamPro-ExtraBold.ttf"
MAU = {"cam": {"main": "#FB9616", "hot": "#FF7A14", "dark": "#3A1608", "tag": "#CC4A12", "card": "#2B1409", "grid": "#170F07"},
       "vang": {"main": "#FBC711", "hot": "#FDB913", "dark": "#4A2A08", "tag": "#CF7108", "card": "#33200C", "grid": "#1D180B"}}
WHITE, RED, INK = "#FFFFFF", "#F21D1D", "#0C1519"
CX, FPS, TOP = 540, 30, 215


def on(cfg):
    t = cfg.get("title") or {}
    return bool(t.get("enabled")) and t.get("style") == "tram"


def so(v):
    return f"{float(v):.3f}".rstrip("0").rstrip(".")


def gia_x(v):
    v = float(v)
    return f"{int(v)}.x Đ" if v - int(v) >= 0.05 else f"{int(v)} ĐỒNG"


def _kich(s):
    return f"{mgd._dot(s['w'])} × {mgd._dot(s['l'])}M" if s["w"] and s["l"] else ""


# ================================================= vẽ ====
class Ve:
    """Vẽ từng mảnh hình (RGBA, đã khử răng cưa) cho một video."""
    SS = 2

    def __init__(self, cfg, mau):
        self.cfg, self.m = cfg, MAU[mau]

    def font(self, name, size):
        return mgd._font(self.cfg, ("", name), size)

    def new(self, w, h):
        from PIL import Image, ImageDraw
        im = Image.new("RGBA", (int(w * self.SS), int(h * self.SS)), (0, 0, 0, 0))
        return im, ImageDraw.Draw(im)

    def done(self, im):
        from PIL import Image
        return im.resize((im.width // self.SS, im.height // self.SS), Image.LANCZOS)

    def put(self, d, x, y, s, size, fill, font=INTER, max_w=0, an="mm"):
        """y = tâm chữ HOA (không tính dấu)."""
        S = self.SS
        f = self.font(font, size * S)
        if max_w and f.getlength(s) > max_w * S:
            f = self.font(font, size * S * max_w * S / f.getlength(s))
        hc = -f.getbbox("H", anchor="ls")[1]
        w = f.getlength(s)
        px = x * S - (w / 2 if an[0] == "m" else w if an[0] == "r" else 0)
        d.text((px, y * S + hc / 2), s, font=f, fill=fill, anchor="ls")
        return w / S

    def chu(self, s, size, fill, max_w=880, vien="", vw=5, khoi=0, font=INTER):
        """Chữ có viền, khoi > 0: thêm khối đổ nghiêng kiểu 3D."""
        S = self.SS
        f = self.font(font, size * S)
        if f.getlength(s) > max_w * S:
            f = self.font(font, size * S * max_w * S / f.getlength(s))
        w, h = f.getlength(s) / S + 50, f.size / S * 1.7
        im, d = self.new(w, h)
        hc = -f.getbbox("H", anchor="ls")[1]
        x, y = 25 * S, h * S / 2 + hc / 2
        if vien:
            for i in range(int(khoi * S), -1, -2):
                d.text((x + i, y + i), s, font=f, fill=vien, anchor="ls", stroke_width=int(vw * S), stroke_fill=vien)
        d.text((x, y), s, font=f, fill=fill, anchor="ls")
        return self.done(im)

    def hop(self, w, h, fill, vien="", vw=3, r=12):
        im, d = self.new(w + 4, h + 4)
        S = self.SS
        d.rounded_rectangle([2 * S, 2 * S, (w + 2) * S, (h + 2) * S], r * S, fill=fill, outline=vien or None, width=int(vw * S))
        return im, d

    def o_chu(self, s, w, h, fill, mau_chu, size, vien="", vw=3, r=12, xoay=0):
        im, d = self.hop(w, h, fill, vien, vw, r)
        self.put(d, (w + 4) / 2, (h + 4) / 2, s, size, mau_chu, max_w=w - 36)
        im = self.done(im)
        if xoay:
            from PIL import Image
            im = im.rotate(xoay, Image.BICUBIC, expand=True)
        return im

    def nhan(self, s, size=45, max_w=700):
        """Nhãn nền cam đậm vuông góc: LÊ THÚC HOẠCH · TÂN PHÚ."""
        f = self.font(INTER, size)
        w = min(max_w, f.getlength(s)) + 46
        return self.o_chu(s, w, 86, self.m["tag"], WHITE, size, r=0)

    def vien_thuoc(self, s, fill=None, mau_chu=None, size=38):
        f = self.font(PILL, size)
        w = min(430, f.getlength(s)) + 44
        im, d = self.hop(w, 58, fill or self.m["main"], "", 0, 29)
        self.put(d, (w + 4) / 2, 31, s, size, mau_chu or self.m["dark"], PILL, w - 36)
        return self.done(im)


class Manh:
    """Một mảnh hình có chuyển động. anim: pop | mo (mờ dần) | trai (trượt từ trái) | len (trồi lên) | quet (lộ dần sang phải) | nhip."""

    def __init__(self, img, x, y, t0, t1, anim="pop", fout=0.15, di=None):
        self.img, self.x, self.y, self.t0, self.t1, self.anim, self.fout, self.di = img, x, y, t0, t1, anim, fout, di

    def at(self, t):
        """(tỉ lệ, độ rõ, dx, dy, lộ) lúc t, None nếu chưa / hết hiện."""
        if t < self.t0 - 1e-6 or t >= self.t1:
            return None
        u, k, a, dx, dy, lo = t - self.t0, 1.0, 1.0, 0, 0, 1.0
        if self.anim == "pop":
            k = 0.72 + 0.36 * min(1, u / 0.13) if u < 0.13 else 1 + 0.08 * max(0, 1 - (u - 0.13) / 0.1)
            a = min(1, 0.35 + u / 0.1)
        elif self.anim == "mo":
            a = min(1, u / 0.18)
        elif self.anim == "trai":
            dx = -700 * (1 - min(1, u / 0.25)) ** 2
        elif self.anim == "len":
            a, dy = min(1, u / 0.15), 46 * (1 - min(1, u / 0.2)) ** 2
        elif self.anim == "quet":
            lo = 1 - (1 - min(1, u / 0.7)) ** 2
        elif self.anim == "nhip":
            a, k = min(1, u / 0.2), 1 + 0.09 * math.sin(u * 2 * math.pi / 1.1)
        if self.t1 - t < self.fout:
            a *= max(0.0, (self.t1 - t) / self.fout)
        if self.di:
            ex, ey = self.di(t)
            dx, dy = dx + ex, dy + ey
        return round(k, 3), round(a, 2), round(dx), round(dy), round(lo, 3)


def quay(manh, L, k, y_goc, y_moi, vung, tmp, ten, luoi=None):
    """Xuất chuỗi khung PNG. (k, y_goc -> y_moi): thu nhỏ quanh x = 540 và dời dọc để né mặt. Trả về extra cho ffmpeg."""
    from PIL import Image, ImageChops
    y0 = 0 if luoi is not None else max(0, int(y_moi + (vung[0] - y_goc) * k) // 2 * 2)
    y1 = 1920 if luoi is not None else min(1920, int(y_moi + (vung[1] - y_goc) * k))
    thu = os.path.join(tmp, ten)
    os.makedirs(thu, exist_ok=True)
    n, truoc, kho = max(2, int(round(L * FPS))), None, {}
    for i in range(n):
        t = i / FPS
        st = [(j, m.at(t)) for j, m in enumerate(manh)]
        st = [(j, s) for j, s in st if s and s[1] > 0.01]
        ga = round(min(1, t / 0.2, max(0.0, (L - t) / 0.15)), 2)
        khoa = (tuple(st), (int(t * 16), ga) if luoi is not None else 0)
        p = os.path.join(thu, f"{i:04d}.png")
        if os.path.lexists(p):
            os.remove(p)
        if truoc and khoa == truoc[0]:
            os.link(truoc[1], p)
            continue
        if luoi is not None:
            g = int(t * 16) % 148
            im = luoi.crop((148 - g, g, 148 - g + 1080, g + 1920))
        else:
            im = Image.new("RGBA", (1080, y1 - y0), (0, 0, 0, 0))
        for j, (kk, a, dx, dy, lo) in st:
            m = manh[j]
            z = kk * k
            img = kho.get((j, z))
            if img is None:
                img = m.img if abs(z - 1) < 1e-3 else m.img.resize(
                    (max(1, round(m.img.width * z)), max(1, round(m.img.height * z))), Image.LANCZOS)
                if m.anim != "nhip":
                    kho[(j, z)] = img
            if lo < 1:
                img = img.crop((0, 0, max(1, int(img.width * lo)), img.height))
            if a < 1:
                img = img.copy()
                img.putalpha(img.getchannel("A").point(lambda v, a=a: int(v * a)))
            w = m.img.width * z
            x = CX + (m.x + dx - CX) * k - w / 2
            y = y_moi + (m.y + dy - y_goc) * k - img.height / 2 - y0
            _dan(im, img, round(x), round(y))
        if luoi is not None and ga < 1:
            im = im.copy()
            im.putalpha(ImageChops.multiply(im.getchannel("A"), Image.new("L", im.size, int(255 * ga))))
        im.save(p, compress_level=1)
        truoc = (khoa, p)
    return {"fps": FPS, "start": 0, "n": n, "mau": os.path.join(thu, "%04d.png"), "y": y0}


def _dan(im, img, x, y):
    """Dán có độ trong, cho phép nằm lệch ra ngoài khung."""
    a, b = max(0, -x), max(0, -y)
    c, d = min(img.width, im.width - x), min(img.height, im.height - y)
    if c > a and d > b:
        im.alpha_composite(img if (a, b, c, d) == (0, 0, img.width, img.height) else img.crop((a, b, c, d)), (x + a, y + b))


# ================================================= cảnh hoạt hình ở tiêu đề ====
def _toa_nha(v, tang, w=300, cao=108, mai=True):
    """Nhà trắng viền cam, cửa sổ xanh, mỗi tầng một khối. Trả về [ảnh từng tầng] từ trệt lên."""
    out, S, m = [], v.SS, v.m
    for i in range(tang):
        im, d = v.new(w + 40, cao + 18)
        d.rectangle([20 * S, 14 * S, (w + 20) * S, (cao + 14) * S], fill=WHITE, outline=m["dark"], width=3 * S)
        d.rectangle([8 * S, 2 * S, (w + 32) * S, 16 * S], fill=m["main"], outline=m["dark"], width=2 * S)
        ww, wh = int(w * 0.24), int(cao * 0.54)
        y = 14 + (cao - wh) // 2
        for k, x in enumerate((20 + w * 0.1, 20 + w * 0.9 - ww)):
            if i == 0 and k == 1:
                d.rectangle([(x - w * 0.1) * S, (y - 2) * S, (x + ww) * S, (cao + 14) * S], fill=m["main"], outline=m["dark"], width=3 * S)
            else:
                d.rectangle([x * S, y * S, (x + ww) * S, (y + wh) * S], fill="#86ECF7", outline=m["dark"], width=3 * S)
        out.append(v.done(im))
    return out


def _nha_cap4(v, mau):
    S = v.SS
    im, d = v.new(520, 310)
    w, r, c, k = (("#B3201A", v.m["main"], "#86ECF7", WHITE) if mau else ("#4B4E54", "#8F939C", "#C9CBD2", "#4B4E54"))
    vi = v.m["dark"]
    d.rectangle([52 * S, 130 * S, 468 * S, 300 * S], fill=r, outline=vi, width=4 * S)
    d.polygon([(8 * S, 134 * S), (76 * S, 8 * S), (444 * S, 8 * S), (512 * S, 134 * S)], fill=w, outline=vi, width=4 * S)
    d.rectangle([96 * S, 168 * S, 200 * S, 250 * S], fill=c, outline=vi, width=3 * S)
    d.rectangle([280 * S, 154 * S, 414 * S, 300 * S], fill=k, outline=vi, width=3 * S)
    return v.done(im)


def canh_chon_nha(v, s, c, T):
    """Thích nhà mới? / toà nhà mọc từng tầng; căn là đất / nhà cũ thì có thêm nhà cấp 4 được sơn mới."""
    from PIL import ImageDraw
    M, hoi = [], lambda t, a, b: Manh(v.chu(t, 62, WHITE, 480, v.m["dark"], 5, 7), CX, 611, a, b)  # noqa: E731
    dat = c["dat"] or c["cu"]
    n = 3 if dat else max(2, min(5, c["tang"] or 3))
    t2 = T * 0.3 if dat else T * 0.52
    M.append(hoi("THÍCH NHÀ MỚI?" if dat else "ĐANG TÌM NHÀ?", 0.35, t2))
    cao = min(108, 340 // n)
    day = 1052 - cao / 2
    for i, im in enumerate(_toa_nha(v, n, cao=cao)):
        M.append(Manh(im, CX, day - i * cao, 0.5 + 0.18 * i, t2 if dat else T, "len"))
    if c["o_ngay"]:
        M.append(Manh(v.o_chu("Ở LIỀN", 170, 78, v.m["main"], v.m["dark"], 40, v.m["dark"], 4, 10, -7), CX + 190, 760,
                      1.3, t2 if dat else T))
    if not dat:
        t = f"NHÀ {c['tang']} TẦNG" if c["tang"] else (s["alley"] or "XEM CĂN NÀY")
        M.append(Manh(v.chu(t, 62, WHITE, 480, v.m["dark"], 5, 7), CX, 611, t2 + 0.05, T))
        if c["phu"] and c["phu"] != t:
            M.append(Manh(v.o_chu(c["phu"], 560, 78, v.m["main"], v.m["dark"], 38, v.m["dark"], 4, 10), CX, 1000, t2 + 0.5, T))
        return M, 1060
    t3 = T * 0.58
    M.append(hoi("HAY ĐẤT TRỐNG?" if c["dat"] else "THÍCH NHÀ CẤP 4?", t2 + 0.05, t3))
    M.append(Manh(_nha_cap4(v, False), CX, 905, t2 + 0.15, T))
    M.append(hoi("TỰ TAY THIẾT KẾ", t3 + 0.05, T))
    moi = Manh(_nha_cap4(v, True), CX, 905, t3 + 0.3, T, "quet")
    im, _ = v.new(70, 300)
    d, S = ImageDraw.Draw(im), v.SS
    d.line([(35 * S, 30 * S), (35 * S, 12 * S), (64 * S, 12 * S)], fill=v.m["dark"], width=7 * S)
    d.rounded_rectangle([6 * S, 30 * S, 62 * S, 290 * S], 12 * S, fill=WHITE, outline=v.m["dark"], width=4 * S)
    d.rectangle([9 * S, 95 * S, 59 * S, 225 * S], fill=v.m["main"])
    lan = Manh(v.done(im), 280, 895, t3 + 0.3, t3 + 1.0, "mo", di=lambda t: (520 * moi.at(t)[4] if moi.at(t) else 0, 0))
    M += [moi, lan, Manh(v.o_chu("THEO Ý THÍCH GIA ĐÌNH", 560, 76, v.m["main"], v.m["dark"], 37, v.m["dark"], 4, 10), CX, 700, t3 + 1.1, T)]
    return M, 1060


def canh_tin_nhan(v, s, c, T):
    """Chủ nhà nhắn tin: từng dòng thông số, cuối cùng là giá."""
    m = v.m
    M = [Manh(v.chu("CHỦ VỪA GỬI" if c["vua_gui"] else "CHỦ ĐANG GỬI", 64, m["main"], 480, m["dark"], 5, 8), CX, 516, 0.3, 1.75),
         Manh(v.o_chu("1 TIN NHẮN MỚI", 604, 144, WHITE, m["dark"], 46, m["main"], 5, 16), CX, 660, 0.75, 1.75)]
    dong = [(t, False) for t in c["y_chinh"][:2]]
    if _kich(s):
        dong.append((f"NGANG {mgd._dot(s['w'])}M x DÀI {mgd._dot(s['l'])}M", True))
    if s["area"]:
        dong.append((f"{mgd._dot(s['area'])}M²" + (" CÔNG NHẬN" if c["cong_nhan"] else " ĐẤT"), True))
    t_gia = T - 2.3 if s["price"] else T
    im, d = v.hop(604, 124, m["main"], m["dark"], 4, 14)
    v.put(d, 36, 64, "CHỦ NHÀ", 46, m["dark"], an="lm")
    v.put(d, 572, 64, "vừa xong", 28, m["dark"], an="rm")
    M.append(Manh(v.done(im), CX, 560, 1.85, t_gia))
    buoc = (t_gia - 2.9) / max(1, len(dong))
    for i, (t, cam) in enumerate(dong):
        M.append(Manh(v.o_chu(t, 564, 112, m["main"] if cam else WHITE, m["dark"], 46, m["dark"] if cam else m["main"], 4, 14),
                      CX, 688 + 124 * i, 2.25 + buoc * i, t_gia, "len"))
    if s["price"]:
        t = " · ".join(x for x in (_kich(s), f"{mgd._dot(s['area'])}M²" if s["area"] else "") if x)
        if t:
            M.append(Manh(v.chu(t, 64, WHITE, 500, m["dark"], 5, 8), CX, 516, t_gia + 0.05, T))
        im, d = v.hop(564, 204, WHITE, m["main"], 5, 16)
        v.put(d, 284, 52, "CHỦ NHẮN GIÁ", 38, "#4B4B4B")
        v.put(d, 284, 138, gia_x(s["price"]), 92, RED, max_w=500)
        M.append(Manh(v.done(im), CX, 690, t_gia + 0.3, T))
    return M, 688 + 124 * max(1, len(dong)) - 60


def canh_duong_dua(v, s, c, T):
    """Đường đua tới lô đất, rồi mảnh đất có cờ cắm."""
    S, m = v.SS, v.m
    t2 = T * 0.5
    im, d = v.hop(600, 450, INK, WHITE, 5, 14)
    for y in (196, 300):
        for x in range(20, 360, 40):
            d.line([(x * S, y * S), ((x + 24) * S, y * S)], fill="#C9CBD2", width=4 * S)
    for i in range(14):
        for j in range(2):
            d.rectangle([(368 + 20 * j) * S, (100 + 21 * i) * S, (388 + 20 * j) * S, (121 + 21 * i) * S],
                        fill=WHITE if (i + j) % 2 else m["dark"])
    d.rounded_rectangle([412 * S, 98 * S, 586 * S, 396 * S], 6 * S, fill=m["main"])
    a, b = ("LÔ", "ĐẤT") if c["dat"] else ("CĂN", "NHÀ")
    v.put(d, 499, 222, a, 46, m["dark"])
    v.put(d, 499, 278, b, 46, m["dark"])
    bang = v.done(im)
    M = [Manh(bang, CX, 786, 0.3, t2),
         Manh(v.chu("NHANH TAY MỚI KỊP!", 54, m["main"], 560), CX, 612, 0.45, t2 * 0.58),
         Manh(v.chu("KHÔNG DỄ SỞ HỮU", 54, WHITE, 560), CX, 612, t2 * 0.58 + 0.05, t2)]
    for i, (mau, toc) in enumerate((("#B9BBC2", 200), (m["main"], 236), ("#B9BBC2", 215))):
        for tu_the in (0, 1):
            im, d = v.new(60, 96)
            d.ellipse([18 * S, 4 * S, 44 * S, 30 * S], fill=mau)
            net = lambda p, r=10: d.line([(x * S, y * S) for x, y in p], fill=mau, width=r * S, joint="curve")  # noqa: E731
            net([(31, 30), (26, 58)], 14)
            net([(30, 36), (14, 46), (20, 56)] if tu_the else [(30, 36), (42, 48), (52, 40)], 7)
            net([(26, 56), (40, 68), (36, 86)] if tu_the else [(26, 56), (30, 74), (24, 90)])
            net([(26, 56), (16, 72), (4, 78)] if tu_the else [(26, 56), (18, 70), (20, 88)])
            r = Manh(v.done(im), 290, 714 + 104 * i, 0.5, t2, "mo")
            r.di = lambda t, toc=toc: (toc * min(1, max(0, (t - 0.6) / (t2 - 1.0))) + 20, 3 * math.sin(t * 20))  # noqa: E731
            goc = r.at
            r.at = lambda t, goc=goc, tu=tu_the: goc(t) if int(t * 7) % 2 == tu else None
            M.append(r)
    im, d = v.hop(600, 450, INK, WHITE, 5, 14)
    d.line([(92 * S, 30 * S), (92 * S, 236 * S)], fill="#7A4A1C", width=7 * S)
    d.polygon([(96 * S, 50 * S), (220 * S, 82 * S), (96 * S, 112 * S)], fill="#F03A2E", outline=WHITE, width=3 * S)
    d.polygon([(122 * S, 164 * S), (520 * S, 164 * S), (584 * S, 416 * S), (58 * S, 416 * S)], fill=m["main"], outline=WHITE, width=5 * S)
    to = f"{mgd._dot(s['area'])}M²" if s["area"] else _kich(s)
    v.put(d, 320, 280, to, 92, m["dark"], max_w=420)
    v.put(d, 320, 370, "ĐẤT TRỐNG" if c["dat"] else (f"NHÀ {c['tang']} TẦNG" if c["tang"] else "DIỆN TÍCH"), 40, m["dark"])
    M.append(Manh(v.done(im), CX, 786, t2 + 0.03, T))
    if s["ward"]:
        im, d = v.new(340, 110)
        v.put(d, 170, 28, "PHƯỜNG", 32, WHITE)
        v.put(d, 170, 78, s["ward"], 44, m["main"], max_w=330)
        M.append(Manh(v.done(im), CX + 105, 640, t2 + 0.6, T * 0.8 if c["trieu"] else T))
    if c["trieu"]:
        M.append(Manh(v.o_chu(f"{c['trieu']} TRIỆU/M²?", 340, 92, "#F03A2E", WHITE, 42, WHITE, 4, 12), CX + 105, 640, T * 0.8 + 0.05, T))
    return M, 1016


def canh_bien_hieu(v, s, c, T):
    """Biển hiệu có mái che, rồi dãy phố với lô đất / căn nhà ở giữa."""
    S, m = v.SS, v.m
    t2, t3 = T * 0.3, T * 0.52

    def khung(ve):
        im, d = v.new(660, 262)
        d.rectangle([30 * S, 22 * S, 630 * S, 256 * S], fill=m["main"], outline=m["dark"], width=4 * S)
        for x in range(34, 626, 46):
            d.rectangle([x * S, 24 * S, min(626, x + 20) * S, 252 * S], fill="#F59B0E" if m is MAU["vang"] else "#FFB84A")
        ve(d)
        d.rounded_rectangle([6 * S, 4 * S, 654 * S, 26 * S], 5 * S, fill=m["dark"], outline=m["main"], width=3 * S)
        return v.done(im)

    def bien(nho, to):
        def f(d):
            d.rounded_rectangle([70 * S, 56 * S, 590 * S, 224 * S], 12 * S, fill=INK, outline=WHITE, width=5 * S)
            v.put(d, 330, 104, nho, 38, WHITE, max_w=480)
            v.put(d, 330, 170, to, 58, m["main"], max_w=480)
        return khung(f)

    def pho(d):
        d.rectangle([84 * S, 28 * S, 576 * S, 252 * S], fill="#BFE6F7")
        d.rectangle([84 * S, 200 * S, 576 * S, 252 * S], fill="#8C8E98")
        for x in (96, 452):
            d.rectangle([x * S, 74 * S, (x + 112) * S, 204 * S], fill="#9EA1AD", outline="#4B4E54", width=3 * S)
            for a in (x + 18, x + 66):
                for b in (94, 144):
                    d.rectangle([a * S, b * S, (a + 28) * S, (b + 30) * S], fill="#EAF6FB")
        d.polygon([(232 * S, 202 * S), (428 * S, 202 * S), (450 * S, 252 * S), (210 * S, 252 * S)], fill=m["main"], outline=m["dark"], width=3 * S)
        v.put(d, 330, 229, _kich(s) or (f"{mgd._dot(s['area'])}M²" if s["area"] else ""), 30, m["dark"], max_w=180)
    khu = f"KHU {s['ward']}" if s["ward"] else (f"KHU {s['district']}" if s["district"] else "KHU NÀY")
    M = [Manh(bien(khu, "HIẾM NHÀ BÁN!" if c["hiem"] else "CÓ NHÀ ĐẸP BÁN!" if not c["dat"] else "CÓ ĐẤT ĐẸP BÁN!"), CX, 572, 0.2, t2, "mo"),
         Manh(bien("NHƯNG HÔM NAY" if c["hiem"] else "HÔM NAY" if c["vua_gui"] else "CĂN NÀY", "CHỦ VỪA GỬI…" if c["vua_gui"] else "CHỦ ĐANG GỬI"),
              CX, 572, t2 - 0.12, t3, "mo"),
         Manh(khung(pho), CX, 572, t3 - 0.12, T, "mo")]
    im, d = v.new(214, 190)
    if c["dat"]:
        d.line([(107 * S, 100 * S), (107 * S, 180 * S)], fill=m["dark"], width=7 * S)
        d.rounded_rectangle([4 * S, 30 * S, 210 * S, 134 * S], 10 * S, fill=m["main"], outline=m["dark"], width=4 * S)
        v.put(d, 107, 62, "LÔ ĐẤT", 38, m["dark"])
        v.put(d, 107, 106, "TRỐNG", 38, m["dark"])
        M.append(Manh(v.done(im), CX, 556, t3 + 0.25, T * 0.78))
        im, d = v.new(214, 190)
    d.polygon([(16 * S, 186 * S), (16 * S, 44 * S), (107 * S, 6 * S), (198 * S, 44 * S), (198 * S, 186 * S)], fill=m["main"], outline=m["dark"], width=4 * S)
    for a in (38, 124):
        for b in ((50, 96) if c["dat"] or c["tang"] else (76,)):
            d.rectangle([a * S, b * S, (a + 50) * S, (b + 36) * S], fill=WHITE, outline=m["dark"], width=3 * S)
    v.put(d, 107, 158, "NHÀ MỚI" if c["dat"] else (f"{c['tang']} TẦNG" if c["tang"] else "CĂN NÀY"), 34, m["dark"], max_w=168)
    M.append(Manh(v.done(im), CX, 548, T * 0.78 if c["dat"] else t3 + 0.25, T, "len"))
    return M, 830


CANH = {"chon_nha": canh_chon_nha, "tin_nhan": canh_tin_nhan, "duong_dua": canh_duong_dua, "bien_hieu": canh_bien_hieu}


def chon_canh(cfg, s, c, text, hat):
    """Cảnh mở đầu theo lời nói (như mẫu); không có câu nào khớp thì mỗi căn một cảnh, chạy lại vẫn ra cảnh đó."""
    muon = cfg["title"].get("scene", "auto")
    if muon in CANH:
        return muon
    dau = " ".join(text.split()[:60])
    for ten, mau in (("tin_nhan", r"(?:vừa|mới)(?: mới)? (?:gửi|gọi|nhắn)"), ("duong_dua", r"nhanh tay|không dễ gì"),
                     ("chon_nha", r"nhà cấp (?:4|bốn)|tìm (?:\w+ )?nhà|thích nhà"), ("bien_hieu", r"hiếm")):
        if re.search(mau, dau) and (ten != "duong_dua" or s["area"] or s["dims"]):
            return ten
    ds = [k for k in CANH if k != "duong_dua" or s["area"] or s["dims"]]
    return ds[hat % len(ds)]


# ================================================= thẻ theo lời nói ====
def _trong(words, i0, t1, *chu):
    """Giây nói tới chữ nào trong `chu` từ giây i0 tới t1, None nếu không có."""
    for w, k in zip(words, _low(words)):
        if i0 <= w["s"] <= t1 and k in chu:
            return w["s"]
    return None


def _low(words):
    return [re.sub(r"[.,!?…:;]+$", "", w["w"].strip().lower()) for w in words]


def the_cap(v, it, L):
    a = v.chu(it["a"], 70, WHITE, 478, v.m["dark"], 5, 5)
    b = v.chu(it["b"], 100, v.m["hot"], 478, v.m["dark"], 5, 6)
    return [Manh(a, CX, 660, 0, L, "mo"), Manh(b, CX, 768, 0.22, L)], (600, 850)


def the_lo_dat(v, it, L, s, c):
    S, m = v.SS, v.m
    w, l, sau = (float(mgd._dot(s[k])) if s[k] else 0 for k in ("w", "l", "back"))
    cao = 648
    rong = max(200, min(430, cao * w / l * 1.55))
    tren = max(200, min(470, rong * sau / w)) if sau else rong
    W = int(max(rong, tren)) + 24
    im, d = v.new(W, cao + 20)
    q = [((W - tren) / 2, 10), ((W + tren) / 2, 10), ((W + rong) / 2, cao + 10), ((W - rong) / 2, cao + 10)]
    d.polygon([(x * S, y * S) for x, y in q], fill=m["main"], outline=WHITE, width=6 * S)
    yc = 1010
    M = [Manh(v.chu("LÔ ĐẤT TRỐNG" if c["dat"] else "KHUÔN ĐẤT", 72, WHITE, 480, m["dark"], 5, 8), CX, 400, 0.05, L),
         Manh(v.done(im), CX, yc, 0.05, L, "mo")]
    chu = lambda t: v.chu(t, 58, m["main"], 560, "#1A1207", 3)  # noqa: E731
    M.append(Manh(chu(f"NGANG {mgd._dot(s['w'])}M"), CX, yc + cao / 2 + 58, it["t_ngang"], L))
    M.append(Manh(chu(f"DÀI {mgd._dot(s['l'])}M").rotate(-90, expand=True), CX + max(rong, tren) / 2 + 58, yc, it["t_dai"], L))
    if sau:
        M.append(Manh(chu(f"NỞ HẬU {mgd._dot(s['back'])}M"), CX, yc - cao / 2 - 52, it["t_dai"] + 0.35, L))
    if s["area"]:
        M.append(Manh(v.chu(f"{mgd._dot(s['area'])}M²", 80, m["dark"], min(rong, tren) - 20), CX, yc, it["t_dt"], L))
    return M, (0, 1920)


def luoi(v):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (1080 + 148, 1920 + 148), v.m["grid"])
    d = ImageDraw.Draw(im)
    for x in range(0, im.width, 148):
        d.line([(x, 0), (x, im.height)], fill="#BFC3CC", width=2)
    for y in range(0, im.height, 148):
        d.line([(0, y), (im.width, y)], fill="#BFC3CC", width=2)
    return im


def the_ban_do(v, it, L, s, c):
    """Sơ đồ vị trí (không theo tỉ lệ): trục đường sáng chạy ngang, nhà ở nhánh dưới, phường, quận, địa điểm gần."""
    from PIL import Image, ImageFilter
    S, m = v.SS, v.m
    im, d = v.hop(888, 615, m["card"], "#120A04", 8, 30)
    for k in range(-2, 13):
        d.line([((90 * k + 30) * S, 20 * S), ((90 * k - 20) * S, 598 * S)], fill="#5A3A18", width=S)
    for k in range(1, 8):
        d.line([(20 * S, (85 * k) * S), (868 * S, (85 * k - 34) * S)], fill="#5A3A18", width=S)
    nen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    mask, dm = v.hop(888, 615, WHITE, "", 0, 30)
    nen.paste(im, (0, 0), mask.getchannel("A"))
    from PIL import ImageDraw
    ImageDraw.Draw(nen).rounded_rectangle([14 * S, 14 * S, 878 * S, 605 * S], 22 * S, outline=m["main"], width=3 * S)
    X, Y = CX - 446, 190           # góc trái trên của thẻ
    yd = Y + 165                   # trục đường
    M = [Manh(v.done(nen), CX, Y + 309, 0, L, "mo")]

    def vach(w, h, ngang=True):
        im, d = v.new(w + 30, h + 30)
        d.rectangle([15 * S, 15 * S, (w + 15) * S, (h + 15) * S], fill=m["main"])
        sang = im.filter(ImageFilter.GaussianBlur(8 * S))
        q = ((15 * S, (15 + h * 0.34) * S, (w + 15) * S, (15 + h * 0.66) * S) if ngang
             else ((15 + w * 0.34) * S, 15 * S, (15 + w * 0.66) * S, (h + 15) * S))
        d.rectangle(q, fill="#FFF7C9")
        sang.alpha_composite(im)
        return v.done(sang)
    xn = X + 185
    M.append(Manh(vach(8 + 830, 40), CX, yd, 0.15, L, "quet"))
    M.append(Manh(vach(20, 120, False), xn, yd + 75, 0.5, L, "mo"))
    im, d = v.new(210, 210)
    for r, w in ((96, 5), (62, 5)):
        d.ellipse([(105 - r) * S, (105 - r) * S, (105 + r) * S, (105 + r) * S], outline=m["main"], width=w * S)
    M.append(Manh(v.done(im), xn, yd + 190, 0.7, L, "nhip"))
    im, d = v.new(64, 64)
    d.rectangle([3 * S, 3 * S, 61 * S, 61 * S], fill=m["main"])
    d.ellipse([20 * S, 20 * S, 44 * S, 44 * S], fill=m["card"])
    M.append(Manh(v.done(im), xn, yd + 190, 0.65, L))
    M.append(Manh(v.vien_thuoc("LÔ ĐẤT" if c["dat"] else "NHÀ", m["card"], m["main"], 40), xn, yd + 88, 0.8, L, "mo"))
    M.append(Manh(v.vien_thuoc(s["street"]), X + (330 if it["gan"] else 560), yd - 42, 0.45, L))
    if s["ward"]:
        M.append(Manh(v.vien_thuoc(s["ward"]), X + 225, Y + 552, 1.0, L))
    if s["district"]:
        M.append(Manh(v.vien_thuoc(f"QUẬN {s['district']}"), X + 650, Y + (530 if it["gan"] else 440), 1.3, L))
    if it["gan"]:
        im, d = v.new(140, 140)
        for r, w in ((64, 5), (42, 5)):
            d.ellipse([(70 - r) * S, (70 - r) * S, (70 + r) * S, (70 + r) * S], outline=m["main"], width=w * S)
        d.ellipse([52 * S, 52 * S, 88 * S, 88 * S], fill=WHITE)
        M.append(Manh(v.done(im), X + 630, Y + 385, 1.5, L, "nhip"))
        M.append(Manh(v.vien_thuoc(it["gan"].upper(), WHITE, INK, 34), X + 630, Y + 300, 1.6, L))
    return M, (Y - 20, Y + 650)


def the_tang(v, it, L, s, c):
    m, n = v.m, len(it["tang"])
    M = []
    pit = 94
    for i, (ten, t) in enumerate(it["tang"]):
        trang = ten == "SÂN THƯỢNG"
        M.append(Manh(v.o_chu(ten, 350 if trang else 404, 78 if trang else 88, WHITE if trang else m["main"], m["dark"], 44, m["dark"], 4, 6),
                      CX, 820 - pit * i, t, L, "len"))
    yt = 820 - pit * n - 14
    M.append(Manh(v.nhan("XÂY LÊN ĐƯỢC" if it["xay"] else "KẾT CẤU", 42), CX, yt, 0, it["t_tong"] if it["tong"] else L))
    if it["tong"]:
        M.append(Manh(v.chu(it["tong"], 70, m["main"], 490, m["dark"], 5, 8), CX, yt, it["t_tong"] + 0.05, L))
    return M, (yt - 60, 880)


def the_gia(v, it, L, s, c):
    """Bảng giá trượt từ trái: đường · quận / thông số, rồi con số to."""
    S, m = v.SS, v.m
    r1 = " · ".join(x for x in (s["street"], s["district"]) if x)
    r2 = " · ".join(x for x in (_kich(s), f"{mgd._dot(s['area'])}M²" + (" CÔNG NHẬN" if c["cong_nhan"] else "") if s["area"] else "",
                                "ĐẤT TRỐNG" if c["dat"] else (f"{c['tang']} TẦNG" if c["tang"] else "")) if x)
    f = v.font(INTER, 34)
    w1, w2 = (min(620, f.getlength(r)) + 52 if r else 0 for r in (r1, r2))
    W = int(max(w1, w2))
    M, y = [], 480
    if W:
        im, d = v.new(W, 130)
        d.rectangle([0, 0, w1 * S, 66 * S], fill=m["dark"])
        d.rectangle([0, 40 * S if r2 else 0, (w2 or w1) * S, (130 if r2 else 76) * S], fill=m["dark"])
        v.put(d, 26, 46 if r2 else 38, r1 or r2, 34, WHITE, max_w=620, an="lm")
        if r1 and r2:
            v.put(d, 26, 90, r2, 34, WHITE, max_w=620, an="lm")
        M.append(Manh(v.done(im), 94 + W / 2, y, 0, L, "trai"))
    num = so(s["price"])
    f, g = v.font(INTER, 128), v.font(INTER, 58)
    dv = "ĐỒNG" if num.isdigit() else "Đ"
    a, b = f.getlength(num), g.getlength(dv)
    w = int(a + b + 62)
    im, d = v.new(w, 168)
    d.rectangle([0, 0, (a + 30) * S, 168 * S], fill=m["dark"])
    d.rectangle([0, 56 * S, w * S, 150 * S], fill=m["dark"])
    v.put(d, 22, 84, num, 128, m["main"], an="lm")
    v.put(d, 34 + a, 108, dv, 58, m["main"], an="lm")
    M.append(Manh(v.done(im), 94 + w / 2, y + 172, 0.9, L, "trai"))
    return M, (400, 750)


def y_noi(words, s, c):
    """[(giây, dòng trắng, dòng cam)]: điều người nói có nhắc tới."""
    bang = [
        (r"(\d{2,3}) triệu (?:trên |một |1 |/ ?)*(?:mét vuông|m2|m²|mét)", r"\1 TRIỆU/M²", "GIÁ ĐẤT CHỈ"),
        (r"xe tải(?: \w+){0,4} (?:vào|thông|đậu|tránh|ra vô)", "XE TẢI VÀO THOẢI MÁI", "ĐƯỜNG TRƯỚC NHÀ"),
        (r"(?:ô tô|xe hơi)(?: \w+){0,3} (?:đỗ|đậu|đổ) (?:tận )?cửa", "Ô TÔ ĐỖ CỬA", "HẺM TRƯỚC NHÀ"),
        (r"yên tĩnh", "RẤT YÊN TĨNH", "KHU VỰC"),
        (r"(?:đường|hẻm)(?: (?:trước|nhà|mình|này|là|rộng|tới|đường|hẻm|khoảng)){0,6} (\d{1,2}(?:[.,]\d+)?) (?:mét|m)(?! vuông)", r"RỘNG \1M", "ĐƯỜNG TRƯỚC NHÀ")
        if not re.search(r"\d", s["alley"] or "") else (r"$^", "", ""),
        (r"đồng bộ[^.]{0,30}(?:văn minh|đẹp)", "VĂN MINH · ĐẸP", "ĐỒNG BỘ HẾT"),
        (r"hiếm (?:có )?nhà cũ(?: \w+){0,2} nhà cấp (?:4|bốn)", "NHÀ CŨ · NHÀ CẤP 4", "KHU NÀY RẤT HIẾM"),
        (r"hiện tại[^.]{0,20}đất trống", "LÔ ĐẤT TRỐNG", "HIỆN TẠI LÀ"),
        (r"tìm (?:lô |khu |mua )?đất[^.]{0,20}xây", "XÂY NHÀ MỚI", "ĐANG TÌM ĐẤT"),
        (r"(?:xây|thiết kế)[^.]{0,20}theo ý (?:thích|mình|muốn)", "Ý THÍCH CỦA MÌNH", "XÂY THEO"),
        (r"văn phòng công ty", "VĂN PHÒNG CÔNG TY", "XUNG QUANH NHIỀU"),
        (r"(?:rất là |rất |cực )?hiếm (?:có )?(?:nhà|đất) bán", "RẤT HIẾM NHÀ BÁN", "KHU VỰC NÀY"),
        (r"(?:toàn|toàn là) nhà cao tầng", "NHÀ CAO TẦNG", "KHU VỰC NÀY TOÀN"),
        (r"(?:khu đất|lô đất|khung đất|khuôn đất)(?: \w+){0,2} đẹp", "RẤT ĐẸP", "MỘT KHU ĐẤT"),
        (r"vuông vức", "VUÔNG VỨC", "KHUÔN ĐẤT"),
        (r"(?:tìm|thích|muốn)[^.]{0,30}nhà cấp (?:4|bốn)", "NHÀ CẤP 4", "ĐANG TÌM NHÀ CŨ"),
        (r"(?:xây|cất) (?:nhà )?mới", "XÂY NHÀ MỚI", "TIỆN ĐỂ") if c["dat"] or c["cu"] else (r"mới xây|nhà mới", "CÒN MỚI", "NHÀ"),
        (r"(?:vào |dọn vào )?ở (?:ngay|liền)", "VÀO Ở NGAY", "NHÀ ĐẸP"),
        (r"trung tâm (?:của )?(?:quận )?(?:tân phú|tân bình|bình tân|gò vấp|phú nhuận)", "NGAY TRUNG TÂM", "VỊ TRÍ"),
    ]
    out = [(t, small or "ĐIỂM CỘNG", big) for t, big, small in pnn.points(words, bang + pnn.POINTS)]
    out = [(t, a.upper(), b) for t, a, b in out]
    low = _low(words)
    for i in range(len(low) - 1):
        if low[i:i + 2] == ["tiện", "ích"]:
            sau = " ".join(low[i:i + 40])
            ds = [n for k, n in (("trường", "TRƯỜNG HỌC"), ("chợ", "CHỢ"), ("siêu thị", "SIÊU THỊ"), ("bệnh viện", "BỆNH VIỆN")) if k in sau]
            out.append((words[i]["s"], "ĐẦY ĐỦ TIỆN ÍCH" if "đủ" in low[max(0, i - 3):i] or "đầy" in low[max(0, i - 4):i] else "TIỆN ÍCH GẦN NHÀ",
                        " · ".join(ds[:2]) or "QUANH NHÀ"))
            break
    return sorted(out)


def _tang_noi(words, t0, t1, s):
    """[(tên tầng, giây nói)] từ trệt lên, theo chữ kết cấu đã đối chiếu tin đăng."""
    out = []
    for so_, ten in re.findall(r"(?:(\d+)\s*)?(TRỆT|LỬNG|LẦU|SÂN THƯỢNG)", s["floors"]):
        k = {"TRỆT": ("trệt", "chệt", "kệt"), "LỬNG": ("lửng",), "LẦU": ("lầu",), "SÂN THƯỢNG": ("thượng",)}[ten]
        out.append((ten if ten == "SÂN THƯỢNG" else f"{so_ or 1} {ten}", _trong(words, t0 - 0.2, t1, *k)))
    thu = {"TRỆT": 0, "LỬNG": 1, "LẦU": 2, "SÂN THƯỢNG": 3}
    out.sort(key=lambda x: thu[re.sub(r"^\d+ ", "", x[0])])
    if not out:
        m = re.match(r"(\d)\s*TẦNG", s.get("floors_short") or "")
        out = [(f"TẦNG {i + 1}", None) for i in range(min(6, int(m.group(1))))] if m else []
    return out


def boi_canh(words, s, facts=None):
    """Những điều chỉ ghi khi người nói có nói."""
    text = " ".join(_low(words))
    c = {"dat": bool(re.search(r"đất trống|lô đất trống|bán đất|bán lô đất", text)),
         "cu": bool(re.search(r"nhà cấp (?:4|bốn)|nhà cũ|nhà nát", text)),
         "hiem": "hiếm" in text, "vua_gui": bool(re.search(r"(?:vừa|mới)(?: mới)? (?:gửi|gọi|nhắn)", text)),
         "cong_nhan": "công nhận" in text, "o_ngay": bool(re.search(r"ở (?:ngay|liền)", text)), "text": text}
    if (facts or {}).get("cap4"):       # tin đăng ghi nhà cấp 4: câu "ai thích đất trống" không phải nói về căn này
        c["dat"], c["cu"] = False, True
    m = re.search(r"(\d{2,3}) triệu (?:trên |một |1 |/ ?)*(?:mét vuông|m2|m²|mét)", text)
    c["trieu"] = m.group(1) if m else ""
    m = re.match(r"(\d+)\s*TẦNG", s.get("floors_short") or "")
    c["tang"] = 0 if c["dat"] or not m else int(m.group(1))
    duong = re.sub(r"\s*[\d.,]+M$", "", s["alley"] or "")
    phong = s["rooms"].upper()
    c["y_chinh"] = [x for x in ("KHU ĐẤT TRỐNG" if c["dat"] else f"NHÀ {c['tang']} TẦNG" if c["tang"] else "", duong, phong,
                                "VÀO Ở NGAY" if c["o_ngay"] else "") if x]
    c["phu"] = duong or phong
    return c


def _gia_noi(words, s, price):
    """Các giây nói tới giá, kể cả kiểu nói tắt "chỉ 7.8 thôi", "8 đồng 8" mà máy nghe thành "808"."""
    ts = [h["t"] for h in mgd._said(words, ["price"])]
    a, _, b = so(price).partition(".")
    if b:
        ts += [w["s"] for w, k in zip(words, _low(words)) if k.replace(",", ".") in (f"{a}.{b}", f"{a}0{b}")]
    return sorted(set(ts))


def lich(words, s, c, tend, lim, log):
    items, put = [], mgd._place
    yn = [y for y in y_noi(words, s, c) if y[0] > tend]
    low = _low(words)
    first = {}
    for h in mgd._said(words, ["area", "dims", "floors", "rooms", "alley", "street"], s["area"]):
        if h["t"] > tend:
            first.setdefault(h["kind"], h["t"])
    ng = [w["s"] for w, a, b in zip(words, low, low[1:]) if a == "ngang" and re.match(r"\d", b) and w["s"] > tend]
    if ng:
        first["dims"] = min(ng[0], first.get("dims", 1e9))
    gia = [t for t in (_gia_noi(words, s, s["price"]) if s["price"] else []) if t > tend]
    if s["price"]:
        t = gia[0] if gia else max(tend + 0.3, 0.72 * lim)
        put(items, max(tend + 0.1, t - 0.5), 5.0, lim, 3.0, "gia")
    if s["w"] and s["l"] and ("dims" in first or "area" in first):
        t0 = first.get("dims", first.get("area"))
        if 0 < t0 - first.get("area", t0) < 3:          # "88 mét vuông, ngang 4, dài 22": hiện từ lúc nói diện tích
            t0 = first["area"]
        xong = _trong(words, t0, t0 + 5, "dài", "sâu") or t0
        sau = min([y[0] for y in yn if y[0] > xong] + [1e9])      # nói qua ý khác thì nhường chỗ
        if any(1 < t0 - y[0] < 1.8 for y in yn):        # vừa nói "khuôn đất rất là đẹp": chờ chữ đó hiện xong
            t0 += 0.35
        if put(items, t0 - 0.35, max(3.2, min(4.4, sau - t0 + 0.75)), lim, 2.5, "lo_dat"):
            it = items[-1]
            a = _trong(words, it["t0"], it["t1"] - 1.2, "ngang")
            b = _trong(words, it["t0"], it["t1"] - 0.9, "dài", "sâu")
            it["t_ngang"] = max(0.4, (a or it["t0"] + 0.5) - it["t0"])
            it["t_dai"] = max(it["t_ngang"] + 0.4, (b or 0) - it["t0"])
            it["t_dt"] = it["t_dai"] + 0.45
    if s["floors"] and "floors" in first:
        t = first["floors"]
        if put(items, t - 0.25, 4.2, lim, 2.5, "tang"):
            it = items[-1]
            L, truoc, ds = it["t1"] - it["t0"], 0.05, []
            for i, (ten, noi) in enumerate(_tang_noi(words, it["t0"], it["t1"] - 1.2, s)):
                truoc = min(max(truoc + 0.28, (noi or 0) - it["t0"]), L - 1.0)
                ds.append((ten, truoc))
            if ds:
                i = max(0, next((k for k, w in enumerate(words) if w["s"] >= t - 0.05), 0))
                it["xay"] = "xây" in low[max(0, i - 14):i + 2] and (c["dat"] or c["cu"] or "được" in low[max(0, i - 8):i])
                m = re.match(r"(\d+)\s*TẦNG", s.get("floors_short") or "")
                it["tong"] = (f"XÂY TỚI {m.group(1)} TẦNG" if it["xay"] else f"NHÀ {m.group(1)} TẦNG") if m else ""
                it["tang"], it["t_tong"] = ds, min(ds[-1][1] + 0.45, L - 0.8)
            else:
                items.pop()
    pins = pnn.pins(words, tend + 0.1, lim - 1.3)
    if s["street"]:
        ten = s["street"].lower().split()   # "đường 8 mét" không phải nói tên đường: chờ tới lúc nói đúng tên đường / phường / quận
        ts = [w["s"] for i, w in enumerate(words) if tend + 0.1 < w["s"] < lim and low[i:i + len(ten)] == ten]
        ts = [t for t in ts[:1] + [_trong(words, tend + 0.1, lim, "phường", "quận")] if t]
        gan = ""
        if not ts and pins:
            ts = [pins[0][0]]
        t = min(ts) if ts else None
        if t is None:
            # cả video không nhắc vị trí: đặt vào khoảng trống dài nhất
            moc = [tend] + sorted(x for i in items for x in (i["t0"], i["t1"])) + [lim]
            trong = max(((b - a, a) for a, b in zip(moc[::2], moc[1::2])), default=(0, 0))
            t = trong[1] + 0.3 if trong[0] > 4.5 else None
        if t is not None and put(items, t, 4.4, lim, 3.5, "ban_do"):
            it = items[-1]
            gan = next((p[1][0] for p in pins if it["t0"] - 1 <= p[0] <= it["t1"] - 2), "")
            it["gan"] = gan if gan != "ĐẦY ĐỦ TIỆN ÍCH" else ""
    if s["alley"] and "alley" in first:
        m = re.match(r"(.*?) ([\d.,]+)M$", s["alley"])
        put(items, first["alley"], 2.8, lim, 2.0, "cap", a="HẺM TRƯỚC NHÀ" if m else "VỊ TRÍ" if "MẶT TIỀN" in s["alley"] else "ĐƯỜNG VÀO",
            b=f"RỘNG {mgd._dot(m.group(2))}M" if m else s["alley"])
    if s["rooms"] and "rooms" in first:
        put(items, first["rooms"], 2.8, lim, 2.0, "cap", a="CÔNG NĂNG", b=s["rooms"].upper())
    if s["nego"]:
        ts = [w["s"] for a, b, w in zip(low, low[1:], words) if (a, b) == ("thương", "lượng") and w["s"] > tend]
        if ts and s["price"]:
            put(items, ts[-1] - 0.3, 2.6, lim, 1.5, "cap", a=f"GIÁ {so(s['price'])} Đ", b="CÒN THƯƠNG LƯỢNG")
    if len(gia) > 1:
        put(items, gia[-1] - 0.2, 2.6, lim, 1.0, "cap", a="CHỦ GỬI CHỈ", b=f"{so(s['price'])} Đ")
    if s["area"] and "area" in first and not any(i["kind"] == "lo_dat" for i in items):   # thẻ lô đất đã ghi diện tích
        put(items, first["area"], 2.4, lim, 0.8, "cap", a="DIỆN TÍCH", b=f"{mgd._dot(s['area'])}M²")
    dung = set()
    for k, (t, a, b) in enumerate(yn):      # ý sau tới ngay thì ý trước nhường chỗ, để chữ quan trọng nào cũng kịp hiện
        sau = min([u for u, _, x in yn[k + 1:] if x != b] + [t + 9])
        if b not in dung and put(items, t, min(2.6, max(1.4, sau - t - 0.12)), lim, 1.9, "cap", a=a, b=b):
            dung.add(b)
    for t, ten, _ in pins:
        n = re.sub(r"^GẦN ", "", ten[0].upper())
        if not any(i.get("gan", "").upper() == n for i in items) and n != "ĐẦY ĐỦ TIỆN ÍCH":
            put(items, t, 2.4, lim, 0.9, "cap", a="GẦN NHÀ CÓ", b=n)
    if s["w"] and s["l"] and not any(i["kind"] == "lo_dat" for i in items):
        # biết ngang dài mà cả video không nhắc (hoặc hết chỗ): vẫn phải có hình khuôn đất, đặt vào khoảng trống dài nhất
        ds = sorted(items, key=lambda i: i["t0"])
        trong = max(((b - a, a) for a, b in zip([tend] + [i["t1"] for i in ds], [i["t0"] for i in ds] + [lim])), default=(0, 0))
        if trong[0] >= 3.0:
            t0 = trong[1] + min(0.5, (trong[0] - 2.7) / 2)
            items.append(dict(kind="lo_dat", t0=t0, t1=t0 + min(4.4, trong[0] - 0.25), t_ngang=0.5, t_dai=1.0, t_dt=1.5))
    return sorted(items, key=lambda i: i["t0"])


def doi_canh_tram(overlays, kin, S, log):
    """Cảnh trám trùng lúc thẻ khuôn đất kín màn hình: dời ra ngay sau thẻ (như mẫu) thay vì mất luôn."""
    out, het = [], 0.0
    for o in sorted(overlays, key=lambda o: o[2]):
        t = max(o[2], het)
        for x, y, *_ in sorted(kin):
            if t < y and t + o[3] > x:
                t = y + 0.02
        if t - o[2] > 5 or t + o[3] > S["new_dur"] - 1:
            out.append(o)
            continue
        if t - o[2] > 0.05:
            log(f"Dời cảnh trám {o[2]:.1f}s → {t:.1f}s cho khỏi trùng thẻ khuôn đất")
            o = list(o[:2]) + [round(t, 3)] + list(o[3:])
        out.append(o)
        het = t + o[3] + 0.02
    return out


def cho_dat(top, bottom, ft, kmin=0.55):
    """(k, mép trên mới): dời lên rồi thu nhỏ cho khỏi che mặt. None: không đủ chỗ."""
    if ft is None or bottom <= ft - 24:
        return 1.0, top
    h, room = bottom - top, ft - 24 - TOP
    if h <= room:
        return 1.0, ft - 24 - h
    return (room / h, TOP) if room / h >= kmin else None


def plan(S, cfg, highlights, base, form_t, tmp, log):
    """Xếp lịch + vẽ chuỗi khung. Trả về các lớp cho ffmpeg (loại "tram", dạng chuỗi khung như thẻ motion)."""
    import macdinh
    words, dur = S["new_words"], S["new_dur"]
    if not words and not highlights:
        return []
    s = pnn.specs(highlights, words)
    c = boi_canh(words, s, S.get("facts"))
    lim = (form_t if form_t is not None else dur) - 0.3
    hat = zlib.crc32((s["street"] + "|" + os.path.basename(S.get("voice") or "") + "|" + str(s["price"])).encode())
    mau = cfg["title"].get("theme", "auto")
    mau = mau if mau in MAU else ("cam", "vang")[hat % 2]
    v = Ve(cfg, mau)
    phu = [(o[2], o[2] + o[3]) for o in S.get("overlays") or []]
    faces = [(t, f) for t, f in macdinh.main_faces(base, log) if f]

    def dinh(t0, t1):
        fs = sorted(f[1] - 0.32 * f[3] for t, f in faces if t0 - 0.1 <= t <= t1 + 0.1 and not any(a <= t <= b for a, b in phu))
        return fs[len(fs) // 10] if fs else None

    cards, pops, dings = [], [], []
    tend = min(float(cfg["title"].get("duration", 7.5)), max(2.0, lim * 0.3))
    # lời dẫn dài, chưa nói tới thông số: giữ cảnh mở đầu cho tới lúc đó (mẫu giữ tới 10-11 giây), khỏi trống màn hình
    dau_ = [h["t"] for h in mgd._said(words, ["area", "dims", "floors", "price", "rooms"], s["area"]) if h["t"] > 1]
    dau_ += [t for t, _, b in y_noi(words, s, c) if t > tend - 1.5 and b not in ("Ý THÍCH CỦA MÌNH", "VÀO Ở NGAY")]
    if dau_ and min(dau_) > tend:
        tend = min(min(dau_) - 0.1, 11.0, lim * 0.35)
    canh = chon_canh(cfg, s, c, c["text"], hat // 2)
    M, day = CANH[canh](v, s, c, tend)
    nhan = " · ".join(x for x in (s["street"], s["district"] or s["ward"]) if x)
    dau = [Manh(v.nhan(nhan), CX, 393, 0.0, tend, "mo")] if nhan else []
    hai = " · ".join(x for x in (_kich(s) or (f"{mgd._dot(s['area'])}M²" if s["area"] else ""), gia_x(s["price"]) if s["price"] else "") if x)
    if hai and canh != "tin_nhan":      # cảnh tin nhắn tự kể thông số và giá
        dau.append(Manh(v.chu(hai, 74, v.m["main"], 520, v.m["dark"], 5, 9), CX, 766 if canh == "bien_hieu" else 498, 0.15, tend))
    ft = dinh(0, tend)
    dat = cho_dat(340, day, ft, 0.5)
    if not dat:                         # mặt quá gần máy: chỉ giữ nhãn và dòng thông số
        M, dau = [], dau[:1] if nhan else []
        if hai:
            dau.append(Manh(v.chu(hai, 74, v.m["main"], 520, v.m["dark"], 5, 9), CX, 498, 0.15, tend))
        dat = cho_dat(340, 560, ft, 0.5) or (0.7, 150)
    cards.append((0.0, tend, "", "tram", quay(dau + M, tend, dat[0], 340, dat[1], (300, day + 60), tmp, "tr_tieu_de")))
    pops += [m.t0 for m in M if m.anim == "pop"]
    dings.append(0.1)
    items = lich(words, s, c, tend, lim, log) if (cfg.get("emphasis") or {}).get("enabled") else []
    nen = luoi(v) if any(i["kind"] == "lo_dat" for i in items) else None
    ve = {"lo_dat": the_lo_dat, "ban_do": the_ban_do, "tang": the_tang, "gia": the_gia}
    for i, it in enumerate(items):
        L = it["t1"] - it["t0"]
        M, vung = the_cap(v, it, L) if it["kind"] == "cap" else ve[it["kind"]](v, it, L, s, c)
        full = it["kind"] == "lo_dat"
        dat = (1.0, 0) if full else cho_dat(vung[0], vung[1], dinh(it["t0"], it["t1"]), 0.45) or (0.5, TOP)
        ex = quay(M, L, dat[0], vung[0], dat[1], (vung[0] - 30, vung[1] + 30), tmp, f"tr_{i}", nen if full else None)
        cards.append((it["t0"], it["t1"], "", "tram", dict(ex, kin=full)))
        pops += [it["t0"] + m.t0 for m in M if m.anim in ("pop", "trai")][:5]
        if it["kind"] in ("gia", "lo_dat"):
            dings.append(it["t0"] + (0.9 if it["kind"] == "gia" else 0.05))
    cfg["_tram"] = {"title_end": tend, "sfx": {"ding": dings, "pop": [p for p in pops if all(abs(p - d) > 0.3 for d in dings)]}}
    log(f"Trâm Nhà Đẹp: màu {mau}, cảnh mở đầu {canh}; thẻ: " +
        (", ".join(f"{it.get('b') or it['kind']} {it['t0']:.1f}–{it['t1']:.1f}s" for it in items) or "không có"))
    return cards


# ================================================= ảnh bìa + chữ thương hiệu ====
def _doc(im, box, tren, duoi):
    """Dải màu dọc trong mặt nạ chữ."""
    from PIL import Image, ImageColor
    import numpy as np
    w, h = im.size
    t = np.clip((np.arange(h) - box[0]) / max(1, box[1] - box[0]), 0, 1)[:, None, None]
    a, b = (np.array(ImageColor.getrgb(x) + (255,), float) for x in (tren, duoi))
    g = Image.fromarray(np.broadcast_to(a + (b - a) * t, (h, w, 4)).round().astype("uint8").copy(), "RGBA")
    g.putalpha(im)
    return g


def lam_bia(S, cfg, highlights, path, ft, log):
    """Bìa vàng như 8 mẫu: QUẬN dọc bên trái | TÊN ĐƯỜNG đỏ / thông số đỏ | băng trắng giá "7Đ5 - TL"."""
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    s = pnn.specs(highlights, S["new_words"])
    c = boi_canh(S["new_words"], s, S.get("facts"))
    if not (s["street"] or s["price"]):
        log("Ảnh bìa: chưa biết tên đường và giá nên bỏ qua")
        return False
    v, K = Ve(cfg, "vang"), 2
    W, H = 1080, 440
    im = Image.new("RGBA", (W * K, H * K), (0, 0, 0, 0))
    P = lambda *q: [(x * K, y * K) for x, y in q]  # noqa: E731
    d = ImageDraw.Draw(im)
    d.line(P((915, 20), (942, 20), (878, 356), (740, 356)), fill="#FFE14A", width=3 * K)
    d.line(P((915, 27), (934, 27), (872, 349), (740, 349)), fill=WHITE, width=2 * K)
    nen = Image.new("L", im.size, 0)
    ImageDraw.Draw(nen).polygon(P((111, 4), (922, 4), (855, 326), (778, 326), (736, 395), (111, 395)), fill=255)
    xx, yy = np.meshgrid(np.linspace(0, 1, im.width), np.linspace(0, 1, im.height))
    sang = np.exp(-(((xx - 0.52) / 0.2) ** 2 + ((yy - 0.45) / 0.55) ** 2))
    a, b, w = np.array([232, 138, 22]), np.array([250, 205, 30]), np.array([255, 246, 190])
    t = np.clip((xx - 0.1) / 0.45, 0, 1)[..., None]
    rgb = (a + (b - a) * t) * (1 - 0.85 * sang[..., None]) + w * 0.85 * sang[..., None]
    g = Image.fromarray(np.dstack([rgb.clip(0, 255), np.asarray(nen)]).astype("uint8"), "RGBA")
    im.alpha_composite(g)
    d = ImageDraw.Draw(im)
    d.polygon(P((111, 266), (808, 266), (736, 386), (111, 386)), fill=WHITE)
    d.line(P((291, 58), (291, 205)), fill=WHITE, width=3 * K)

    def chu(x, y, t, font, size, fill, max_w, vien=None, vw=0, bong=None, duoi=None, bx=4):
        f = v.font(font, size * K)
        if f.getlength(t) > max_w * K:
            f = v.font(font, size * K * max_w * K / f.getlength(t))
        hc = -f.getbbox("H", anchor="ls")[1]
        p = (x * K - f.getlength(t) / 2, y * K + hc / 2)
        if bong:
            l_ = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(l_).text((p[0] + bx * K, p[1] + bx * K), t, font=f, fill=bong, anchor="ls", stroke_width=vw * K, stroke_fill=bong)
            im.alpha_composite(l_.filter(ImageFilter.GaussianBlur(1.2 * K)))
        if vien:
            ImageDraw.Draw(im).text(p, t, font=f, fill=vien, anchor="ls", stroke_width=vw * K, stroke_fill=vien)
        q = Image.new("L", im.size, 0)
        ImageDraw.Draw(q).text(p, t, font=f, fill=255, anchor="ls")
        im.alpha_composite(_doc(q, (p[1] - hc, p[1]), fill, duoi or fill))

    khu = s["district"] or s["ward"]
    if khu:
        tu = khu.split()
        dong = (["QUẬN"] if s["district"] else ["PHƯỜNG"]) + (tu if len(tu) <= 2 else [" ".join(tu[:-1]), tu[-1]])
        for i, x in enumerate(dong):
            chu(203, 136 + (i - (len(dong) - 1) / 2) * 78, x, FIRA, 68, WHITE, 150, bong="#5A3A10", bx=3)
    if s["street"]:
        chu(570, 99, s["street"], FIRA_I, 100, RED, 530, WHITE, 8)
    kich = f"{mgd._dot(s['w'])} x {mgd._dot(s['l'])}" if s["w"] and s["l"] else ""
    duong = re.sub(r"\s*[\d.,]+M$", "", s["alley"] or "")
    y_ = [kich, "THANG MÁY" if "thang máy" in c["text"] and not re.search(r"(?:không|chưa)(?: \w+){0,2} thang máy", c["text"]) else "",
          duong, f"{mgd._dot(s['area'])}M2" if s["area"] else "", f"{c['tang']} TẦNG" if c["tang"] else ""]
    if c["dat"]:
        y_ = [kich, y_[3], duong]
    y_ = [x for x in y_ if x][:2]
    if y_:
        chu(545, 207, " | ".join(y_), ANTON, 62, RED, 480, WHITE, 7)
    if s["price"]:
        t = mgd.gia(s["price"], "Đ") + (" - TL" if s["nego"] else "")
        chu(438, 331, t, MONT, 104, "#FFD92E", 560, "#4A4A55", 3, "#8A8A94", "#E39A00", 3)
    ten = (cfg.get("brand") or {}).get("name") or ""
    if ten:
        ImageDraw.Draw(im).polygon(P((820, 178), (1024, 180), (1008, 230), (802, 230)), fill="#F0B01E")
        chu(912, 203, ten.upper(), FIRA_I, 34, WHITE, 170, "#8A5A10", 2)
    im = im.resize((W, H), Image.LANCZOS)
    y = 480
    if ft is not None and y + 400 > ft - 10:
        y = int(max(150, ft - 410))
    out = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    out.alpha_composite(im, (0, y))
    out.save(path)
    return True


def chu_thuong_hieu(ten, fonts, path):
    """Vẽ chữ thương hiệu xanh viền trắng (tệp logo của hai skill). Dùng lúc đóng gói ZIP."""
    v = Ve({"_fonts_dirs": fonts}, "cam")
    im = v.chu(ten.upper(), 200, "#1B78BE", 3000, WHITE, 7, 0, FIRA_I)
    im.crop(im.getchannel("A").getbbox()).save(path)
