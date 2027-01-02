"""Form cuối video của 2 skill Môi Giới Duy (Di gửi 4 hình mẫu 02/01/2027): băng ngang, bên trái ghi các điểm
mạnh nhất của căn nhà, bên phải là ảnh, ranh giới cong phát sáng. Selfie tông đỏ, Toàn thân tông xanh dương.
skill.json: "form": {"look": "diem_manh", "theme": "do" | "xanh", "photo": "nguoi" | "nha"}."""
import math
import os
import re
import subprocess
import unicodedata

F = ("Fira Sans Condensed Black Italic", "FiraSansCondensed-BlackItalic.ttf")
W0, H0 = 2076, 836          # bề ngang như hình mẫu, cao hơn một chút cho dấu tiếng Việt khỏi chạm nhau
THEMES = {
    "do": {"toi": (58, 12, 4), "sang": (186, 52, 8), "goc": (236, 110, 20), "muc": "#5E0A06", "gia": "#8E0505", "bong": (30, 4, 0)},
    "xanh": {"toi": (4, 18, 70), "sang": (10, 74, 190), "goc": (40, 140, 245), "muc": "#0A1E6E", "gia": "#0A2590", "bong": (0, 6, 34)},
}


def _bo_dau(s):
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def _so(x):
    return f"{float(x):.2f}".rstrip("0").rstrip(".")


def _co(t, pat):
    """Tìm pat trong chữ không dấu, bỏ chỗ bị phủ định ("không nở hậu", "chưa có thang máy")."""
    for m in re.finditer(pat, t):
        if not re.search(r"\b(khong|ko|chua|chang)\b[^.,;]{0,10}$", t[max(0, m.start() - 20):m.start()]):
            return m
    return None


def diem_manh(facts, listing, noi, s):
    """Các điểm mạnh của căn nhà, mạnh nhất trước: [(điểm, nhóm, chữ, thông số đã dùng)]. Chỉ lấy điều tin đăng
    hoặc người quay có nói, không tự thêm."""
    L, N = _bo_dau(listing), _bo_dau(noi)
    t = L + " . " + N
    loai = (facts.get("loai") or s.get("alley") or "").upper()
    manh = (facts.get("strong") or "").upper()
    ds = []

    def them(d, nhom, chu, dung=()):
        ds.append((d, nhom, chu, set(dung)))
    m2 = f"{_so(s['area'].replace(',', '.'))}M²" if s.get("area") else ""
    if _co(t, r"\b(?:o to|oto|xe hoi) (?:ngu|vao|dau|do)(?: trong| tan)? nha\b") or "NGỦ TRONG NHÀ" in manh:
        them(100, "xe", "Ô TÔ NGỦ TRONG NHÀ")
    if loai.startswith("MẶT TIỀN") or "MẶT TIỀN" in manh and "GÓC" not in manh and not manh.startswith("SÁT"):
        them(98, "vitri", manh or "NHÀ MẶT TIỀN")
    elif "GÓC" in manh or _co(t, r"\b(?:can|lo) goc\b"):
        them(92, "vitri", "CĂN GÓC" + (" 2 MẶT HẺM" if _co(t, r"\b2 mat hem\b") else " 2 MẶT TIỀN" if _co(t, r"\b(?:2|hai) mat tien\b") else ""))
    elif manh.startswith("SÁT MẶT TIỀN"):
        them(78, "vitri", "SÁT MẶT TIỀN")
    m = _co(t, r"(?<!\d )\btang (?:lai |luon )?(full |toan bo |bo )?noi that( cao cap| xin)?")
    if m:
        them(90, "tang", "TẶNG " + ("FULL " if m.group(1) and not m.group(2) else "") + "NỘI THẤT" + (" CAO CẤP" if m.group(2) else ""))
    if _co(t, r"(?<!lap )(?<!dat )(?<!cho )(?<!lam )\bthang may\b"):
        them(88, "tienich", "CÓ THANG MÁY")
    w = float((s.get("w") or "0").replace(",", ".") or 0)
    if w >= 5:
        them(86, "ngang", f"NGANG {_so(w)}M" + (f" • {m2}" if m2 else ""), ["area"])
    elif w >= 4.5:
        them(66, "ngang", f"NGANG {_so(w)}M" + (f" • {m2}" if m2 else ""), ["area"])
    # hẻm / đường trước nhà cho ô tô
    rong = _co(L, r"(?:hem|duong)(?: (?:truoc nha|xe hoi|xe tai|o to|nhua|rong|be tong))* ?(\d{1,2}(?:[.,]\d)?) ?m(?:et)?\b(?! ?ra)") \
        or _co(N, r"(?:hem|duong)(?: (?:truoc nha|xe hoi|xe tai|o to|nhua|rong|luon|la|be tong|minh))* (\d{1,2}(?:[.,]\d)?) ?m(?:et)?\b(?! ?ra)")
    r = float(rong.group(1).replace(",", ".")) if rong else 0
    oto = "Ô TÔ" in loai or "XE HƠI" in loai or _co(t, r"\bhem (?:o to|xe hoi|xe tai)|\bhxh\b|\bhxt\b")
    if oto and "MẶT TIỀN" not in manh.replace("SÁT MẶT TIỀN", ""):
        thong = _co(t, r"\bhem (?:o to |xe hoi )?thong\b|\bhxt\b|thong tu (?:tung|huong)")
        them(82, "xe", "HẺM Ô TÔ" + (f" {_so(r)}M" if 3 <= r <= 20 else "") + (" THÔNG" if thong else ""))
    if 5 <= r <= 20:
        them(64, "xe" if not ds or ds[0][1] != "xe" else "hem", f"{'HẺM' if 'hem' in rong.group() else 'ĐƯỜNG'} RỘNG {_so(r)}M")
    if s.get("back"):
        them(80, "nohau", f"NỞ HẬU {_so(s['back'].replace(',', '.'))}M")
    elif _co(t, r"\bno hau\b"):
        them(74, "nohau", "NỞ HẬU")
    m = _co(t, r"(?:cho thue|dong thu(?: la)?|dong tien)[^.;\d]{0,14}(\d{1,3}) ?(tr|trieu)(?: ?/ ?| 1 | moi | )(thang|nam)\b")
    if m:
        them(76, "dongtien", f"CHO THUÊ {m.group(1)}TR/{'NĂM' if m.group(3) == 'nam' else 'THÁNG'}")
    elif "DÒNG TIỀN" in manh:
        them(60, "dongtien", "ĐANG CÓ DÒNG TIỀN")
    fl = (s.get("floors_short") or "").upper()
    n = int(re.match(r"\d+", fl).group()) if re.match(r"\d+", fl) else 0
    if n >= 3:
        them(62, "tang_nha", fl + (f" • {m2}" if m2 else ""), ["floors", "area"])
    if _co(t, r"(?:so |vuong )(?:hong )?(?:vuong )?a4\b"):
        them(58, "so", "SỔ VUÔNG A4")
    if fl == "CẤP 4" and _co(t, r"xay (?:dung )?moi|xay lai"):
        them(56, "xay", "TIỆN XÂY MỚI")
    if _co(t, r"\bsan thuong\b"):
        them(50, "tienich", "CÓ SÂN THƯỢNG")
    tienich = ten_tien_ich(facts, t, s)
    if tienich:
        them(48, "gan", tienich, ["gan"])
    if s.get("dims"):
        them(40, "ngang", f"{s['w']}M x {s['l']}M".replace(",", "."))
    if m2:
        them(30, "dt", f"DIỆN TÍCH {m2}", ["area"])
    if s.get("rooms"):
        them(28, "pn", s["rooms"].upper(), ["rooms"])
    return sorted(ds, key=lambda x: -x[0])


def ten_tien_ich(facts, t, s):
    lm = (facts.get("landmark") or "").upper()
    if lm:
        return re.sub(r"^(KẾ BÊN|SÁT BÊN|NGAY CẠNH|CẠNH BÊN|KẾ) ", "SÁT ", lm)
    if s.get("district") == "TÂN PHÚ" and _co(t, r"\baeon\b"):
        return "GẦN AEON TÂN PHÚ"
    m = re.search(r"\bcho (tan huong|phu lam|tan ky tan quy|ba queo|hiep tan)\b", t)
    return {"tan huong": "GẦN CHỢ TÂN HƯƠNG", "phu lam": "GẦN CHỢ PHÚ LÂM", "tan ky tan quy": "GẦN CHỢ TÂN KỲ TÂN QUÝ",
            "ba queo": "GẦN CHỢ BÀ QUẸO", "hiep tan": "GẦN CHỢ HIỆP TÂN"}[m.group(1)] if m else ""


def noi_dung(facts, listing, noi, s):
    """(2 dòng lớn, dòng thông số nhỏ)."""
    ds = diem_manh(facts, listing, noi, s)
    lon, nhom, dung = [], set(), set()
    for _, g, chu, d in ds:
        if g in nhom:
            continue
        if d & dung and "•" in chu:      # diện tích đã ghi ở dòng trên: dòng này bỏ phần đó
            chu = chu.split(" • ")[0]
        elif d & dung:
            continue
        lon.append(chu)
        nhom.add(g)
        dung |= d
        if len(lon) == 2:
            break
    wc = re.search(r"(\d)\s*(?:wc|toilet|ve sinh|nha ve sinh|we)\b", _bo_dau(listing))
    pn = re.match(r"\d+", s.get("rooms") or "")
    nho = [(k, v) for k, v in (
        ("area", f"{_so(s['area'].replace(',', '.'))}M²" if s.get("area") else ""),
        ("floors", (s.get("floors_short") or "").upper()),
        ("rooms", f"{pn.group()}PN" if pn else ""),
        ("wc", f"{wc.group(1)}WC" if wc and wc.group(1) != "0" else "")) if v and k not in dung]
    gan = ten_tien_ich(facts, _bo_dau(listing) + " . " + _bo_dau(noi), s)
    if gan and "gan" not in dung and len(nho) < 3:
        nho.append(("gan", gan))
    if len(nho) < 2 and s.get("dims") and "ngang" not in nhom:
        nho.append(("dims", f"{s['w']}x{s['l']}M".replace(",", ".")))
    return lon, " • ".join(v for _, v in nho)


# ------------------------------------------------------------------ ảnh ----
def anh_nguoi(S, tmp, log, mau_phim=""):
    """Khung hình có người nói rõ mặt, nét nhất trong video chính, cắt ngang cho khớp ô ảnh. None nếu không thấy mặt."""
    try:
        import cv2
        import extras
        from PIL import Image
        det = cv2.FaceDetectorYN.create(extras.YUNET, "", (540, 960), 0.75, 0.3, 50)
        src, dur, best = S.get("base") or S["aroll"], S["new_dur"], None
        for i in range(24):
            p = os.path.join(tmp, "mat_thu.png")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{dur * (0.03 + 0.04 * i):.2f}", "-i", src, "-frames:v", "1",
                            "-vf", "scale=1080:1920", p], check=True)
            im = cv2.imread(p)
            _, mat = det.detect(cv2.resize(im, (540, 960)))
            if mat is None:
                continue
            f = max(mat, key=lambda a: a[2] * a[3])
            x, y, w, h = (float(v) * 2 for v in f[:4])
            if h < 60 or x < 0 or y < 0 or x + w > 1080:
                continue
            mau = cv2.cvtColor(im[int(y):int(y + h), int(x):int(x + w)], cv2.COLOR_BGR2GRAY)
            net = cv2.Laplacian(cv2.resize(mau, (160, 200)), cv2.CV_64F).var()
            # nhìn thẳng: mũi nằm giữa 2 mắt; miệng khép hơn thì đỡ dở dang
            lech = abs((f[8] - (f[4] + f[6]) / 2) / max(4.0, abs(f[6] - f[4])))
            mx, my = (f[10] + f[12]), (f[11] + f[13])          # giữa 2 khoé miệng
            mieng = cv2.cvtColor(im[int(my - h * .03):int(my + h * .07), int(mx - w * .1):int(mx + w * .1)], cv2.COLOR_BGR2GRAY)
            ho = min(1.0, float(mieng.mean()) / max(1.0, float(mau.mean()))) if mieng.size else 0.6   # miệng há thì tối
            mat2 = []       # mắt mở có nhiều nét hơn mắt nhắm
            for ex, ey in ((f[4] * 2, f[5] * 2), (f[6] * 2, f[7] * 2)):
                o = im[max(0, int(ey - h * .07)):int(ey + h * .07), max(0, int(ex - w * .13)):int(ex + w * .13)]
                mat2.append(cv2.Laplacian(cv2.resize(cv2.cvtColor(o, cv2.COLOR_BGR2GRAY), (64, 32)), cv2.CV_64F).var() if o.size else 1.0)
            diem = ho ** 1.5 * min(mat2) ** 0.5 * min(h, 380) ** 0.5 * (net + 40) ** 0.25 * max(0.2, 1 - 1.6 * lech) * float(f[14])
            if best is None or diem > best[0]:
                best = (diem, im, x + w / 2, y + h / 2, h)
        if best is None:
            return None
        _, im, cx, cy, h = best
        cw = int(min(1080, max(600, h * 5.2)))
        ch = int(cw * H0 / 946)
        x0 = int(min(max(0, cx - cw * 0.56), 1080 - cw))
        y0 = int(min(max(0, cy - ch * 0.46), 1920 - ch))
        cat = im[y0:y0 + ch, x0:x0 + cw]
        if mau_phim:        # cùng tông màu với video
            a, b = os.path.join(tmp, "mat_cat.png"), os.path.join(tmp, "mat_mau.png")
            cv2.imwrite(a, cat)
            r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a, "-vf", mau_phim, "-frames:v", "1", "-pix_fmt", "rgb24", b])
            if r.returncode == 0:
                return Image.open(b).convert("RGB")
        return Image.fromarray(cv2.cvtColor(cat, cv2.COLOR_BGR2RGB))
    except Exception as e:  # noqa: BLE001
        log(f"Ảnh người cho form: {e}")
        return None


def mo_nen_duoi(anh, log):
    """Làm mờ nhẹ phần nền nửa dưới (xe cộ, lề đường) sau lưng người: biển số nằm nghiêng OCR không đọc ra vẫn hết
    đọc được. Người và phần nhà phía trên giữ nét."""
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageFilter
        import moigioiduy
        a = np.asarray(anh.convert("RGB"))
        ss = moigioiduy._modnet(log)
        x = cv2.resize(a, (576, 512), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1
        m = ss.run(None, {ss.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
        # chỉ giữ người lớn nhất: người đi đường và xe phía sau vẫn mờ
        n, nhan, st, _ = cv2.connectedComponentsWithStats((m > 0.5).astype(np.uint8), connectivity=8)
        if n < 2:
            return None
        giu = (nhan == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
        nguoi = cv2.resize(m * cv2.dilate(giu, np.ones((7, 7), np.uint8)), (a.shape[1], a.shape[0]))
        mo = np.asarray(anh.filter(ImageFilter.GaussianBlur(anh.width / 130)), np.float32)
        doc = np.clip((np.linspace(0, 1, anh.height) - 0.42) / 0.12, 0, 1)[:, None]
        k = (doc * (1 - nguoi))[..., None]
        return Image.fromarray((a * (1 - k) + mo * k).astype(np.uint8))
    except Exception as e:  # noqa: BLE001
        log(f"Ảnh trên form: không tách được người ({e})")
        return None


def che_so(anh, tmp, log):
    """Ảnh trên form được phóng to và đứng yên nên biển số nhỏ dễ đọc: dò lại trên ảnh phóng lớn rồi làm mờ."""
    try:
        import cv2
        import extras
        from PIL import Image
        k = 2270 / anh.width
        to = anh.resize((int(anh.width * k), int(anh.height * k)), Image.LANCZOS)
        a, b = os.path.join(tmp, "form_so.png"), os.path.join(tmp, "form_so_che.png")
        to.save(a)
        im, hop = cv2.imread(a), []
        buoc = 1000        # dò từng mảnh: cả ảnh thì chữ số nhỏ bị bỏ sót
        for y in range(0, max(1, im.shape[0] - 300), buoc - 250):
            for x in range(0, max(1, im.shape[1] - 300), buoc - 250):
                for bx in extras.detect_boxes(im[y:y + buoc, x:x + buoc].copy(), 2, 0.35):
                    hop.append((bx[0] + x, bx[1] + y, bx[2] + x, bx[3] + y) + tuple(bx[4:]))
        if not hop:
            return anh
        cv2.imwrite(b, extras.blur_boxes(im, hop))
        log(f"Ảnh trên form: che {len(hop)} chỗ có số")
        return Image.open(b).convert("RGB").resize(anh.size, Image.LANCZOS)
    except Exception as e:  # noqa: BLE001
        log(f"Ảnh trên form: không dò được số ({e})")
        return anh


# ------------------------------------------------------------------ vẽ ----
def _ex(y):
    k = (y - H0 * 0.5) / (H0 * 0.5)
    return 1142 + 122 * k * k


def _nen(anh, th):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    yy, xx = np.mgrid[0:H0, 0:W0].astype(np.float32)
    bien = _ex(yy)
    # giữa tối, sáng dần về mép cong và 2 góc dưới trái / trên trái, như mẫu
    s = np.exp(-((bien - xx) / 190) ** 2) * 0.9 + np.exp(-((xx / 260) ** 2 + ((H0 - yy) / 300) ** 2)) * 0.55 \
        + np.exp(-((xx / 200) ** 2 + (yy / 230) ** 2)) * 0.5
    s = np.clip(s, 0, 1)[..., None]
    toi, sang, goc = (np.array(th[k], np.float32) for k in ("toi", "sang", "goc"))
    mau = toi * (1 - s) + sang * s + (goc - sang) * np.clip(s - 0.72, 0, 1) * 1.3
    im = Image.fromarray(np.clip(mau, 0, 255).astype(np.uint8))
    bd = [(_ex(y), y) for y in range(-20, H0 + 21, 4)]
    if anh is not None:
        x0 = 1130
        k = max((W0 - x0) / anh.width, H0 / anh.height)
        a = anh.resize((math.ceil(anh.width * k), math.ceil(anh.height * k)), Image.LANCZOS)
        cx, cy = (a.width - (W0 - x0)) // 2, int((a.height - H0) * 0.4)
        full = Image.new("RGB", (W0, H0))
        full.paste(a.crop((cx, cy, cx + W0 - x0, cy + H0)), (x0, 0))
        mk = Image.new("L", (W0, H0), 0)
        ImageDraw.Draw(mk).polygon(bd + [(W0, H0 + 20), (W0, -20)], fill=255)
        im.paste(full, (0, 0), mk)
    im = im.convert("RGBA")
    for day, mo, c in ((46, 26, (255, 130, 10, 190)), (20, 7, (255, 196, 30, 255)), (9, 1.5, (255, 238, 130, 255))):
        g = Image.new("RGBA", (W0, H0), c[:3] + (0,))
        ImageDraw.Draw(g).line(bd, fill=c, width=day, joint="curve")
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(mo)))
    return im


def _khung(im, x0, y0, x1, y1, nghieng, r, mau, vien=None, vw=0, sang=None):
    """Ô bình hành bo góc; sang: (màu trên, màu dưới) để tô chuyển màu."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    w, h = int(x1 - x0), int(y1 - y0)
    le = nghieng + 30
    k = nghieng / h

    def ve(r_, du, m):
        o = Image.new("L", (w + 2 * le, h + 60), 0)
        ImageDraw.Draw(o).rounded_rectangle([le - du, 30 - du, le + w + du, 30 + h + du], r_ + du, fill=255)
        return o.transform(o.size, Image.AFFINE, (1, k, -k * (30 + h / 2), 0, 1, 0), Image.BICUBIC)
    trong = ve(r, 0, 1)
    vt = (int(x0 - le), int(y0 - 30))
    bong = Image.new("RGBA", im.size, (0, 0, 0, 0))
    bong.paste((0, 0, 0, 120), (vt[0] + 5, vt[1] + 9), trong)
    im.alpha_composite(bong.filter(ImageFilter.GaussianBlur(7)))
    if vien:
        ngoai = ve(r, vw, 1)
        lop = Image.new("RGBA", im.size, (0, 0, 0, 0))
        lop.paste(Image.new("RGBA", ngoai.size, vien), vt, ngoai)
        im.alpha_composite(lop)
    if sang:
        a, b = (np.array(c, np.float32) for c in sang)
        g = np.linspace(0, 1, trong.height)[:, None, None]
        to = Image.fromarray(np.repeat((a * (1 - g) + b * g).astype(np.uint8), trong.width, 1)).convert("RGBA")
    else:
        to = Image.new("RGBA", trong.size, mau)
    lop = Image.new("RGBA", im.size, (0, 0, 0, 0))
    lop.paste(to, vt, trong)
    im.alpha_composite(lop)


def _chu(im, font_of, text, x, cy, cao, max_w, mau, giua=False, bong=None, day=0):
    """Chữ cao `cao` px (chữ hoa không dấu), co lại cho vừa max_w. x: mép trái, hoặc tâm khi giua. Trả về (bề rộng, chiều cao)."""
    from PIL import Image, ImageDraw, ImageFilter
    f = font_of(200)
    b = f.getbbox("H")
    f = font_of(200 * cao / (b[3] - b[1]))
    w = f.getlength(text) + 2 * day
    if w > max_w:
        f = font_of(f.size * max_w / w)
        w = f.getlength(text) + 2 * day
    b = f.getbbox("H")
    X, Y = x - w / 2 if giua else x, cy - (b[1] + b[3]) / 2
    if bong:
        o = Image.new("RGBA", im.size, tuple(bong) + (0,))
        ImageDraw.Draw(o).text((X + 5, Y + 7), text, font=f, fill=tuple(bong) + (230,), stroke_width=day + 3, stroke_fill=tuple(bong) + (230,))
        im.alpha_composite(o.filter(ImageFilter.GaussianBlur(5)))
    ImageDraw.Draw(im).text((X, Y), text, font=f, fill=mau, stroke_width=day, stroke_fill=mau)
    return w, b[3] - b[1]


def _lap_lanh(im, x, y, r):
    """Đốm sáng ở góc ô giá."""
    from PIL import Image, ImageDraw, ImageFilter
    for mo, k, c in ((16, 1.0, (255, 190, 60, 230)), (3, 0.55, (255, 255, 230, 255))):
        o = Image.new("RGBA", im.size, c[:3] + (0,))
        d = ImageDraw.Draw(o)
        d.ellipse([x - r * 2.6 * k, y - r * .13, x + r * 2.6 * k, y + r * .13], fill=c)
        d.ellipse([x - r * .42 * k, y - r * .42 * k, x + r * .42 * k, y + r * .42 * k], fill=c)
        im.alpha_composite(o.filter(ImageFilter.GaussianBlur(mo)))


def _ghim(im, x, y, h):
    """Ghim đỏ: mũi nhọn ở (x, y)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    r = h * 0.36
    cy = y - h + r
    a = math.radians(28)
    d.polygon([(x - r * math.cos(a), cy + r * math.sin(a)), (x + r * math.cos(a), cy + r * math.sin(a)), (x, y)], fill="#E5141C")
    d.ellipse([x - r, cy - r, x + r, cy + r], fill="#E5141C")
    d.ellipse([x - r * .42, cy - r * .42, x + r * .42, cy + r * .42], fill="white")


def ve(font_of, th, ten, tag, vitri, lon, nho, gia, anh, rong=1080):
    """Băng form RGBA bề ngang `rong`. Dòng nào thiếu thông tin thì bỏ, các dòng còn lại giãn đều ra."""
    from PIL import Image
    T = THEMES.get(th) or THEMES["do"]
    im = _nen(anh, T)
    dong = [("ten", 80, ten or tag), ("vitri", 80, vitri), ("lon1", 126, lon[0] if lon else ""),
            ("lon2", 122, lon[1] if len(lon) > 1 else ""), ("nho", 88, nho), ("gia", 184, gia)]
    dong = [d for d in dong if d[2]]
    tong = sum(d[1] for d in dong)
    k = min(1.3, (H0 - 34 - 11 * (len(dong) - 1)) / tong)
    ho = (H0 - 34 - tong * k) / max(1, len(dong) - 1)
    L, R, y = 58, 1108, 17
    for loai, cao, t in dong:
        c = cao * k
        cy = y + c / 2
        if loai == "ten":
            x = L + 14
            if ten:
                x += _chu(im, font_of, ten + (" /" if tag else ""), x, cy, 50, 560, "white", bong=T["bong"], day=1)[0] + 40
            if tag:
                f = font_of(200)
                b = f.getbbox("H")
                w = min(R - x - 60, f.getlength(tag) * 46 / (b[3] - b[1]))
                _khung(im, x, cy - 37, x + w + 48, cy + 37, 20, 3, "#FFEE22")
                _chu(im, font_of, tag, x + 24, cy, 46, w, T["muc"])
        elif loai == "vitri":
            f = font_of(200)
            b = f.getbbox("H")
            w = min(850, f.getlength(t) * 48 / (b[3] - b[1]))
            _khung(im, L + 30, cy - 38, L + 30 + w + 150, cy + 38, 14, 16, "#FFF6E6", "#FFD98A", 3)
            _ghim(im, L + 82, cy + 33, 66)
            _chu(im, font_of, t, L + 128, cy, 48, w, T["muc"])
        elif loai in ("lon1", "lon2"):
            _chu(im, font_of, t, (L + R) / 2, cy + 9 * k, (86 if loai == "lon1" else 82) * min(k, 1.15), R - L - 24,
                 "#FFF200" if loai == "lon1" else "white", True, T["bong"], 2)
        elif loai == "nho":
            _khung(im, L + 26, cy - 41, R - 34, cy + 41, 16, 16, tuple(int(v * 0.6) for v in T["toi"]) + (255,), "#FFE93A", 4)
            _chu(im, font_of, t, (L + R) / 2 - 4, cy, 47, R - L - 130, "white", True)
        else:
            _khung(im, L + 22, cy - c / 2 + 2, R - 22, cy + c / 2 - 6, 44, 26, "#FFEE22", "#FFF9B0", 4, ((255, 248, 60), (255, 218, 20)))
            _chu(im, font_of, t, (L + R) / 2, cy + 14, 104 * min(k, 1.1), R - L - 150, T["gia"], True, None, 3)
            _lap_lanh(im, L + 60, cy - c / 2 + 6, 34)
            _lap_lanh(im, R - 50, cy + c / 2 - 12, 34)
        y += c + ho
    return im.resize((rong, round(rong * H0 / W0)), Image.LANCZOS)


def bang(S, cfg, s, name, tag, gia, photo_nha, tmp, log):
    import extras
    fc = cfg["form"]
    noi = " ".join(w["w"].strip() for w in S["new_words"])
    lon, nho = noi_dung(S.get("facts") or {}, S.get("listing") or "", noi, s)
    vitri = " • ".join(z for z in (s["street"], s["ward"] or s["district"]) if z)
    log(f"Form cuối ghi: {vitri} | {' | '.join(lon)} | {nho} | {gia}")
    import pipeline
    g = cfg.get("grade") or {}
    anh = anh_nguoi(S, tmp, log, g.get("filter") or pipeline.GRADES.get(g.get("preset", "natural"), "")) if fc.get("photo", "nguoi") == "nguoi" else None
    if anh is not None:
        anh = mo_nen_duoi(anh, log)     # không tách được người thì dùng ảnh nhà
    if anh is None:
        anh = photo_nha()
    if anh is not None:
        anh = che_so(anh, tmp, log)
    duong = extras.find_font(cfg["_fonts_dirs"], (F[1],))
    return ve(lambda c: extras.pil_font(duong, max(8, int(c))), fc.get("theme", "do"), name, tag, vitri, lon, nho, gia, anh,
              cfg["output"]["width"])
