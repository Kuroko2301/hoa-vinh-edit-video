"""Hai kiểu "Môi Giới Duy" (làm theo 15 video mẫu Di gửi 31/12/2026).

Selfie (title.style "mgd_selfie"):
- Tiêu đề: TÊN ĐƯỜNG trắng nền khói đen / chữ viết tay cam phóng từ rất to về nhỏ / diện tích đỏ viền kem.
- Con số khổng lồ (diện tích hoặc giá) nằm SAU lưng người nói (tách người bằng MODNet, chạy CPU).
- Nhãn vàng + 3 mũi tên nháy, thông số bậc thang, nhãn kính, giá vàng nổi, dấu tích xanh, nút Follow.
- Form cuối: băng nâu đỏ - vàng ngang khung, có ảnh nhà.
Toàn thân (title.style "mgd_toan_than"):
- Tiêu đề cam: nhãn đường · quận / NHÀ N TẦNG / thẻ giá nghiêng 5.x Đ / nhãn thông số.
- Cặp chữ trắng + cam, thẻ lô đất "THÔNG SỐ", bản đồ thật "VỊ TRÍ" màu nâu cam, thẻ giá xanh trượt từ trái.
Cả hai: khung bìa nằm ngay 0.1 giây đầu video ("cover") để TikTok / Facebook lấy làm ảnh bìa.
Thiếu thông tin nào thì bỏ dòng đó, không tự bịa.
"""
import math
import os
import re
import subprocess
import unicodedata

import chu3tang
import phatnhangon as pnn

F_COND = ("Anton", "Anton-Regular.ttf")
F_WIDE = ("Archivo Black Italic", "Archivo-BlackItalic.ttf")
F_ITAL = ("Be Vietnam Pro Black Italic", "BeVietnamPro-BlackItalic.ttf")
F_PILL = ("Montserrat ExtraBold", "Montserrat-ExtraBold.ttf")
F_SCRIPT = ("Playball Regular", "Playball-Regular.ttf")
# libass lấy cỡ chữ theo winAscent + winDescent, PIL theo hhea
pnn.W_FIX.update({"Archivo-BlackItalic.ttf": 0.721, "BeVietnamPro-BlackItalic.ttf": 0.829,
                  "Montserrat-ExtraBold.ttf": 0.78, "Playball-Regular.ttf": 0.862})
ORANGE, YELLOW, BROWN, NAVY = "#FF8A1E", "#FFD21A", "#3A1A05", "#1038A0"
STYLES = ("mgd_selfie", "mgd_toan_than")


def kind_of(cfg):
    st = (cfg.get("title") or {}).get("style")
    return st if st in STYLES else ""


def gia(v, don="đ"):
    """7.5 -> 7đ5, 4.95 -> 4đ95, 8 -> 8 ĐỒNG (Di chọn: hai skill này không dùng chữ Tỷ)."""
    v = float(v)
    whole = int(v + 1e-6)
    frac = f"{v - whole:.3f}"[2:].rstrip("0")
    return f"{whole}{don}{frac}" if frac else f"{whole} ĐỒNG"


def _specs(highlights, words):
    """Như phatnhangon.specs, thêm nhà cấp 4 (tin ghi "C4", không có số tầng)."""
    s = pnn.specs(highlights, words)
    if (not s["floors"] or s.get("floors_short") == "1 TẦNG") and any(h["kind"] == "cap4" for h in highlights):
        s["floors"] = s["floors_short"] = "CẤP 4"
    return s


def _phuong(s):
    return f"P. {s['ward']}" if s.get("ward") else ""


def _dot(x):
    return (x or "").replace(",", ".")


def _brand(cfg, s=None):
    b = cfg.get("brand") or {}
    tag = (b.get("tag") or "").replace("{quận}", (s or {}).get("district") or "").strip()
    return (b.get("name") or "").strip(), tag


# ================================================= con số nằm sau người ====
_SESS = {}


def _modnet(log):
    if "s" not in _SESS:
        _SESS["s"] = None
        try:
            import onnxruntime as ort
            from huggingface_hub import hf_hub_download
            p = hf_hub_download("Xenova/modnet", "onnx/model.onnx")
            _SESS["s"] = ort.InferenceSession(p, providers=["CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001
            log(f"Số sau người: chưa tải được mô hình tách người ({e}), dùng nhãn thường")
    return _SESS["s"]


def _matte(sess, img):
    """Mặt nạ người (0–1) cho ảnh RGB; chỉ giữ người lớn nhất, bỏ mảnh vụn trên nền."""
    import cv2
    import numpy as np
    x = cv2.resize(img, (288, 512), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1
    m = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    n, lab, st, _ = cv2.connectedComponentsWithStats((m > 0.4).astype(np.uint8), connectivity=8)
    if n < 2:
        return None
    a = st[1:, cv2.CC_STAT_AREA]
    keep = np.isin(lab, 1 + np.flatnonzero(a >= 0.12 * a.max())).astype(np.uint8)
    m = m * cv2.dilate(keep, np.ones((7, 7), np.uint8))
    return m if a.max() > 0.02 * m.size else None


def highlights_of(S):
    import pipeline
    hl = pipeline.find_highlights(S["new_words"])
    if S.get("facts"):
        import houseinfo
        hl = houseinfo.merge(hl, S["facts"])
    return hl


def _said(words, kinds, area=""):
    """Các lần nói tới 1 loại thông số. area: diện tích đúng của căn, để bỏ qua câu như "100 triệu 1 mét vuông"."""
    import pipeline
    # find_highlights chỉ giữ 1 lần cho mỗi loại, nên diện tích được dò riêng để có đủ các lần nói
    out = [h for h in pipeline.find_highlights(words) if h["kind"] in kinds and not (area and h["kind"] == "area")]
    if area and "area" in kinds:
        want = float(_dot(area))
        for a, b, c in zip(words, words[1:], words[2:] + [{"w": ""}]):
            m = re.fullmatch(r"(\d+(?:[.,]\d+)?)(m2|m²)?", a["w"].strip().lower().rstrip(".,"))
            if not m or abs(float(_dot(m.group(1))) - want) > 0.12 * want:
                continue
            if m.group(2) or (b["w"].strip().lower() in ("mét", "m") and c["w"].strip().lower().startswith("vuông")) \
                    or b["w"].strip().lower().rstrip(".,") in ("m2", "m²"):
                out.append({"kind": "area", "t": a["s"], "text": m.group(1)})
    return sorted(out, key=lambda h: h["t"])


def _so_layers(kind, s, fdirs, W, H, top, size_h):
    """Lớp số khổng lồ (RGBA) + tâm phóng to. Diện tích: 67 + m2 đỏ; giá: số nghiêng bóng đen + Chỉ / Đồng."""
    from PIL import Image, ImageDraw, ImageFilter
    import extras
    big = _dot(s["area"]) if kind == "area" else gia(s["price"]).replace(" ĐỒNG", "")
    fp = extras.find_font(fdirs, (F_COND[1],))
    fs = 1000
    f = extras.pil_font(fp, fs)
    b = f.getbbox(big)
    k = min(size_h / (b[3] - b[1]), (W - 70) / (b[2] - b[0]))
    f = extras.pil_font(fp, max(10, int(fs * k)))
    b = f.getbbox(big)
    w, h = b[2] - b[0], b[3] - b[1]
    x, y = (W - w) // 2 - b[0], int(top) - b[1]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i in range(34, 0, -2):
        d.text((x + i, y + i * 0.55), big, font=f, fill=(12, 12, 14, 235))
    d.text((x, y), big, font=f, fill=(255, 253, 243, 255))
    if kind == "price":
        sh = 0.12
        cy = top + h / 2
        img = img.transform((W, H), Image.AFFINE, (1, sh, -sh * cy, 0, 1, 0), Image.BICUBIC)
    glow = img.getchannel("A").filter(ImageFilter.GaussianBlur(22)).point(lambda p: int(p * 0.45))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    out.putalpha(glow)
    out.alpha_composite(img)
    return out, (W / 2, top + h / 2), h


def behind(S, cfg, base, overlays, W, H, FPS, tmp, log):
    """Dựng đoạn ~3 giây có con số nằm sau lưng người nói, thêm vào overlays như một cảnh trám toàn khung.
    Bỏ cảnh trám nào nằm đè lên đoạn đó. Lỗi hoặc không thấy người: giữ nguyên, chữ nhấn thường sẽ thay."""
    import numpy as np
    import cv2
    import extras
    import pipeline
    bn = cfg.get("big_number") or {}
    S.pop("mgd_num", None)
    if not bn.get("enabled") or not S.get("is_video"):
        return overlays
    words, dur = S["new_words"], S["new_dur"]
    hl = highlights_of(S)
    s = _specs(hl, words)
    form_t = pipeline.form_time(words, dur, cfg)
    lim = (form_t if form_t is not None else dur) - 0.4
    L = float(bn.get("duration", 3.0))
    title_end = float(cfg["title"].get("duration", 5.0))
    cands = []
    for k in bn.get("kinds", ["area", "price"]):
        if not s.get(k):
            continue
        for h in _said(words, [k], s["area"]):
            t0 = max(0.0, h["t"] - 0.1)
            if t0 < title_end + 0.1 or t0 + 2.0 > lim:
                continue
            # ưu tiên chỗ ít đè cảnh trám nhất, bằng nhau thì lấy lần nói đầu; số to che luôn chỗ giọng vừa sửa
            hit = sum(1 for o in overlays if t0 < o[2] + o[3] and min(lim, t0 + L) > o[2])
            cands.append((hit, len(cands), k, t0, min(L, lim - t0)))
    sess = _modnet(log) if cands else None
    if not sess:
        return overlays
    for _, _, k, t0, L in sorted(cands)[:4]:
        ft = extras.face_top(base, [t0 + 0.2, t0 + L / 2, t0 + L - 0.2], W, H)
        if ft is None:
            continue
        # số cao gần nửa khung, đầu người che phần dưới của số
        size_h = float(bn.get("height", 820))
        top = max(300.0, min(ft - size_h * 0.5, 620.0))
        lop = chu3tang.bat(cfg)
        if lop:
            layer, top, size_h = chu3tang.lop_so(s, cfg["_fonts_dirs"], W, H, ft)
            c = (W / 2, top + size_h / 2)
        else:
            layer, c, _ = _so_layers(k, s, cfg["_fonts_dirs"], W, H, top, size_h)
        rgba = np.asarray(layer).astype(np.float32)
        rgb, al = rgba[..., :3].copy(), rgba[..., 3] / 255.0
        fps = 30 if FPS >= 50 else FPS
        rd = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{L:.3f}", "-i", base,
                               "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                              stdout=subprocess.PIPE)
        dst = os.path.join(tmp, "so_sau_nguoi.mp4")
        wr = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                               "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p",
                               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", dst],
                              stdin=subprocess.PIPE)
        # máy hay nhận nhầm mảng tường ngay trên đầu là người: trên đỉnh đầu ~90 px thì số luôn nằm trước
        tran = np.clip((np.arange(H, dtype=np.float32) - (ft - (45 if lop else 100))) / 40, 0, 1)[:, None]
        n, miss, m, ok = 0, 0, None, True
        step = max(1, round(FPS / fps))
        try:
            while True:
                buf = rd.stdout.read(W * H * 3)
                if len(buf) < W * H * 3:
                    break
                img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
                if n % step == 0:
                    m2 = _matte(sess, img)
                    if m2 is None:
                        miss += 1
                    else:
                        m = m2
                if m is None or miss > 8:
                    ok = False
                    break
                t = n / FPS
                # phóng từ rất to về đúng cỡ trong 0.3 giây, nhích nhẹ khi "đáp" xuống
                z = 1 + 2.4 * (1 - min(1, t / 0.3)) ** 2 + (0.03 * math.sin((t - 0.3) / 0.16 * math.pi)
                                                            if 0.3 < t < 0.46 else 0)
                fade = min(1.0, t / 0.1, max(0.0, (L - t) / 0.15))
                if lop:   # chữ 3 tầng: mờ nhoè rồi rõ dần, trôi nhẹ xuống
                    q = min(1.0, max(0.0, (t - 0.22) / 0.3))
                    fade = min(q, max(0.0, (L - t) / 0.22))
                    a_, c_ = al, rgb
                    if q < 1:
                        r_ = 1 + 2 * int(round(14 * (1 - q)))
                        M = np.float32([[1, 0, 0], [0, 1, -16 * (1 - q)]])
                        a_ = cv2.warpAffine(cv2.GaussianBlur(al, (r_, r_), 0), M, (W, H))
                elif z > 1.001:
                    M = np.float32([[z, 0, c[0] * (1 - z)], [0, z, c[1] * (1 - z)]])
                    a_ = cv2.warpAffine(al, M, (W, H))
                    c_ = cv2.warpAffine(rgb, M, (W, H), borderMode=cv2.BORDER_REPLICATE)
                else:
                    a_, c_ = al, rgb
                mm = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR) * tran
                a_ = (a_ * fade * (1 - np.clip(mm, 0, 1)))[..., None]
                wr.stdin.write((img * (1 - a_) + c_ * a_ + 0.5).astype(np.uint8).tobytes())
                n += 1
        finally:
            rd.stdout.close()
            rd.wait()
            wr.stdin.close()
            wr.wait()
        if not ok or n < FPS or wr.returncode:
            log(f"Số sau người lúc {t0:.1f}s: không tách được người, thử chỗ khác")
            continue
        L = n / FPS
        keep = [o for o in overlays if not (t0 < o[2] + o[3] and t0 + L > o[2])]
        if len(keep) < len(overlays):
            log(f"Bỏ {len(overlays) - len(keep)} cảnh trám nằm đè lên đoạn số sau người")
        keep.append((dst, dict(pipeline.probe(dst), kind="video"), t0, L, 0.0))
        S["mgd_num"] = {"t0": t0, "t1": t0 + L, "kind": k, "top": top, "ft": ft, "cao": size_h}
        log(f"Số {'diện tích' if k == 'area' else 'giá'} nằm sau người lúc {t0:.1f}–{t0 + L:.1f}s")
        return sorted(keep, key=lambda o: o[2])
    return overlays


# ================================================= xếp lịch chữ và thẻ ====
def _place(items, t, L, lim, late, kind, **kw):
    """Chen 1 mục vào chỗ trống gần giờ nói nhất (trễ tối đa `late` giây)."""
    t0 = t
    for a, b in sorted((i["t0"], i["t1"]) for i in items):
        if t0 < b + 0.12 and t0 + 1.3 > a - 0.12:
            t0 = b + 0.12
    nxt = min([i["t0"] for i in items if i["t0"] > t0] + [lim])
    t1 = min(t0 + L, nxt - 0.12, lim)
    if t0 - t > late or t1 - t0 < 1.3:
        return False
    items.append(dict(kw, t0=t0, t1=t1, kind=kind))
    return True


def plan(S, cfg, highlights, base, form_t, tmp, log):
    """Quyết định mọi chữ nhấn / thẻ trước khi vẽ; dò mặt để chữ không đè mặt. Lưu vào cfg["_mgd"], trả về cards."""
    import extras
    words, dur = S["new_words"], S["new_dur"]
    s = _specs(highlights, words)
    s["price_said"] = [h["t"] for h in _said(words, ["price"])]
    lim = (form_t if form_t is not None else dur) - 0.25
    selfie = kind_of(cfg) == "mgd_selfie"
    tend = min(float(cfg["title"].get("duration", 5.0)), lim - 0.5)
    items, num = [], S.get("mgd_num")
    if num:
        items.append({"kind": "num", "t0": num["t0"], "t1": num["t1"], "what": num["kind"], "top": num["top"],
                      "cao": num.get("cao", 0)})
    first = {}
    for h in _said(words, ["area", "dims", "floors", "rooms", "alley", "price"], s["area"]):
        if h["t"] > tend:
            first.setdefault(h["kind"], h["t"])
    # "ngang 4 mét 1, nở hậu..., sâu 21": thẻ ngang x dài hiện ngay lúc bắt đầu nói "ngang"
    low = [re.sub(r"[.,!?]", "", w["w"].strip().lower()) for w in words]
    t_ngang = [w["s"] for w, a, b in zip(words, low, low[1:]) if a == "ngang" and re.match(r"\d", b) and w["s"] > tend]
    if t_ngang:
        first["dims"] = min(t_ngang[0], first.get("dims", 1e9))
    pins = pnn.pins(words, tend + 0.1, lim - 1.3)
    nego = "CÒN THƯƠNG LƯỢNG" if s["nego"] else ""
    if selfie and chu3tang.bat(cfg):
        chu3tang.xep(words, s, first, pins, pnn.points(words), low, tend, lim, items, num, dur, _place)
    elif selfie:
        if s["price"] and s["price_said"] and s["price_said"][-1] > tend and not (num and num["kind"] == "price"):
            _place(items, s["price_said"][-1], 3.0, lim, 4.0, "gia", text=f"CHỈ {gia(s['price'])}" + (" TL" if nego else ""))
        if "dims" in first and s["dims"]:
            rows = [f"NGANG {_dot(s['w'])}M", f"DÀI {_dot(s['l'])}M"] + ([f"NỞ HẬU {_dot(s['back'])}M"] if s["back"] else [])
            _place(items, first["dims"], 3.4, lim, 3.5, "bac", rows=rows)
        if "alley" in first and s["alley"]:
            _place(items, first["alley"], 2.8, lim, 2.5, "nhan", text=s["alley"])
        spec = " : ".join(x for x in (s.get("floors_short", ""), re.sub(r"\s*PHÒNG NGỦ", "PN", s["rooms"].upper())) if x)
        t = min([first[k] for k in ("floors", "rooms") if k in first] or [-1])
        if spec and t > 0:
            _place(items, t, 2.8, lim, 2.5, "kinh", text=spec)
        if "area" in first and s["area"] and not (num and num["kind"] == "area"):
            _place(items, first["area"], 2.8, lim, 2.5, "kinh", text=f"{_dot(s['area'])}M2" + (f" : {_dot(s['dims'])}" if s["dims"] else ""))
        for t, names, _ in pins:
            _place(items, t, 2.4, lim, 1.0, "nhan", text=names[0].upper())
        for t, big, _ in pnn.points(words):
            if t > tend and not any(i.get("text") == big for i in items):
                _place(items, t, 2.4, lim, 0.8, "tich", text=big)
        for i in range(len(low) - 1):
            if (low[i], low[i + 1]) in (("theo", "dõi"), ("theo", "dỗi")) or low[i] == "follow":
                t = words[i]["s"]
                L = min(3.0, dur - t - 0.2)
                if L >= 1.5:   # nút Follow nằm thấp, hiện được cả khi form đang mở
                    items.append({"kind": "follow", "t0": t, "t1": t + L})
                break
    else:
        # giá thật: lần nói cuối; không nói thì hiện lúc kết video
        if s["price"]:
            said = [t for t in s["price_said"] if tend < t < lim - 1.5]
            if form_t is not None:       # cuối video đã có form ghi giá: thẻ giá chỉ hiện ở lần nói giá còn đủ chỗ
                said = [t for t in said if t < lim - 3.0]
                t = said[-1] if said else None
            else:
                t = said[-1] if said else max(tend + 0.2, dur - 5.0)
            if t is not None:
                _place(items, t, 4.5 if form_t is None else 3.5, lim, 3.0, "the_gia", nego=nego)
        if s["dims"]:
            t = first.get("dims") or first.get("area")
            if t:
                _place(items, t, 3.4, lim, 4.0, "lo_dat")
        if (cfg.get("map") or {}).get("style") == "mgd" and s["street"]:
            ts = [h["t"] for h in _said(words, ["street"]) if h["t"] > tend] + [p[0] for p in pins]
            tail = max([i["t1"] for i in items if i["kind"] == "the_gia"] or [0]) + 0.15
            if not ts and tail > 1 and lim - tail >= 3.4:
                ts = [tail]      # cả video không nhắc vị trí: cho bản đồ hiện sau thẻ giá, lúc mời liên hệ
            if ts:
                png = os.path.join(tmp, "mgd_map.png")
                try:
                    lop = ban_do(highlights, s, cfg, png, log)
                    if lop:
                        _place(items, min(ts), 3.4, lim, 4.0, "ban_do", png=png, lop=lop)
                except Exception as e:  # noqa: BLE001
                    log(f"Bản đồ: lỗi ({e}), bỏ qua")
        if "floors" in first and s["floors"]:
            _place(items, first["floors"], 2.8, lim, 2.5, "cap", a="KẾT CẤU", b=s["floors"])
        if "rooms" in first and s["rooms"]:
            _place(items, first["rooms"], 2.6, lim, 2.0, "cap", a="CÓ", b=s["rooms"].upper())
        if "alley" in first and s["alley"]:
            m = re.match(r"(HẺM.*?) ([\d.,]+M)$", s["alley"])
            _place(items, first["alley"], 2.6, lim, 2.5, "cap", a=m.group(1) if m else "ĐƯỜNG VÀO", b=f"RỘNG {_dot(m.group(2))}" if m else s["alley"])
        if "area" in first and s["area"]:
            _place(items, first["area"], 2.4, lim, 1.5, "cap", a="DIỆN TÍCH", b=f"{_dot(s['area'])}M²")
        for t, big, small in pnn.points(words):
            if t > tend:
                _place(items, t, 2.4, lim, 0.8, "cap", a=(small or "ĐIỂM CỘNG").upper(), b=big)
        for t, names, _ in pins:
            _place(items, t, 2.4, lim, 0.8, "cap", a="GẦN", b=re.sub(r"^GẦN ", "", names[0].upper()))
    items.sort(key=lambda i: i["t0"])
    for it in items:
        it["ft"] = extras.face_top(base, [it["t0"] + 0.2, (it["t0"] + it["t1"]) / 2, it["t1"] - 0.2])
    ft = extras.face_top(base, [0.3, tend * 0.35, tend * 0.65, tend - 0.2])
    cfg["_mgd"] = {"s": s, "items": items, "tend": tend, "ft": ft}
    if selfie and chu3tang.bat(cfg) and form_t is not None:
        cfg["_mgd"]["ft_form"] = extras.face_top(base, [form_t + x for x in (0.5, 2.0, 4.0, 6.0, 8.0) if form_t + x < dur - 0.1])
    log("Chữ nhấn / thẻ: " + (", ".join(f"{i['txt'][1] if i.get('txt') else i['kind']} {i['t0']:.1f}s" for i in items) or "không có"))
    cards = []
    for i, it in enumerate(items):
        if it["kind"] == "lo_dat":
            png = os.path.join(tmp, "mgd_lo.png")
            _nen_luoi(cfg, png)
            cards.append((it["t0"], it["t1"], png, "mgd", None))
        elif it["kind"] == "ban_do":
            cards.append((it["t0"], it["t1"], it["png"], "bando", it["lop"]))
        elif it["kind"] == "the_gia":
            png = os.path.join(tmp, "mgd_gia.png")
            _the_gia(cfg, s, it, png)
            cards.append((it["t0"], it["t1"], png, "price", None))
    return cards


def bo_canh_bi_the_che(overlays, cards, S, log):
    """Cảnh trám bị thẻ toàn khung che gần hết thì bỏ, để khỏi nháy một chút cảnh trám trước / sau thẻ."""
    full = [(c[0], c[1]) for c in cards if c[3] == "mgd"]
    fixes = [(a, b) for a, b, _, _ in S.get("voice_fixes") or []]
    out = []
    for o in overlays:
        a, b = o[2], o[2] + o[3]
        hid = sum(max(0.0, min(b, y) - max(a, x)) for x, y in full)
        if hid > 0 and (b - a) - hid < 1.2 and not any(a < y and b > x for x, y in fixes):
            log(f"Bỏ cảnh trám lúc {a:.1f}s vì trùng thẻ thông số / bản đồ")
            continue
        out.append(o)
    return out


# ================================================= thẻ vẽ bằng PIL ====
def _font(cfg, f, size):
    import extras
    return extras.pil_font(extras.find_font(cfg["_fonts_dirs"], (f[1],)), max(8, int(size)))


def _fit(cfg, f, size, text, max_w):
    ft = _font(cfg, f, size)
    w = ft.getlength(text)
    return ft if w <= max_w else _font(cfg, f, size * max_w / w)


def _nen_luoi(cfg, path):
    from PIL import Image, ImageDraw
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    im = Image.new("RGBA", (W, H), "#0E1518")
    d = ImageDraw.Draw(im)
    for x in range(0, W, 108):
        d.line([(x, 0), (x, H)], fill="#5C6A70", width=2)
    for y in range(12, H, 108):
        d.line([(0, y), (W, y)], fill="#5C6A70", width=2)
    im.save(path)


def _the_gia(cfg, s, it, path):
    """Thẻ giá xanh trượt từ trái: đường · quận, thông số / GIÁ Đ / CÒN THƯƠNG LƯỢNG."""
    from PIL import Image, ImageDraw
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ft = it.get("ft")
    h = 470 if it.get("nego") else 370
    y = int(min(700, (ft - 40 - h) if ft else 700))
    y, x = max(240, y), 110
    rows = [" · ".join(z for z in (s["street"], s["district"]) if z),
            " · ".join(z for z in (_dot(s["dims"]).replace("M x ", " × "), s.get("floors_short", ""),
                                   re.sub(r"\s*PHÒNG NGỦ", "PN", s["rooms"].upper())) if z)]
    for r in [r for r in rows if r]:
        f = _fit(cfg, F_ITAL, 46, r, 640)
        w = f.getlength(r)
        d.rectangle([x, y, x + w + 52, y + 74], fill=NAVY)
        d.text((x + 24, y + 37), r, font=f, fill="white", anchor="lm")
        y += 72
    v = s["price"]
    num = f"{float(v):.3f}".rstrip("0").rstrip(".")
    f, g = _font(cfg, F_ITAL, 190), _font(cfg, F_ITAL, 96)
    w = f.getlength(num)
    y += 14
    unit = "ĐỒNG" if num.isdigit() else "Đ"
    d.rectangle([x, y, x + 44 + w + g.getlength(unit) + 36, y + 206], fill=NAVY)
    d.text((x + 24, y + 166), num, font=f, fill=YELLOW, anchor="ls")
    d.text((x + 44 + w, y + 166), unit, font=g, fill=YELLOW, anchor="ls")
    y += 226
    if it.get("nego"):
        f = _font(cfg, F_ITAL, 52)
        d.rectangle([x, y, x + f.getlength(it["nego"]) + 52, y + 86], fill=ORANGE)
        d.text((x + 26, y + 43), it["nego"], font=f, fill="white", anchor="lm")
    im.save(path)


def _tim_duong(ten, quan, city, log):
    """(tâm lat, lon, [đoạn đường [(lat, lon)...]]) của đường `ten` ĐÚNG trong quận; None nếu không có.
    Chỉ hỏi "Đường Gò Dầu, Quận Tân Phú" thì máy chủ bản đồ trả về Gò Dầu ở Tây Ninh (02/01/2027), nên kết quả phải
    trùng tên đường và nằm trong khung của quận."""
    import json
    import time
    import urllib.parse
    import duong
    import extras

    def hoi(q, n):
        u = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": q, "format": "json", "limit": n, "countrycodes": "vn", "polygon_geojson": 1, "dedupe": 0})
        for lan in range(4):      # máy chủ thỉnh thoảng báo lỗi 629
            time.sleep(1.1 + lan)   # quy định của Nominatim: tối đa 1 lần / giây
            try:
                return json.loads(extras._get(u).decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                loi = e
        log(f"Bản đồ: không tra được địa chỉ ({loi})")
        return []

    plain = lambda x: re.sub(r"^(duong|pho)\s+", "", duong._plain(x).lower().strip())  # noqa: E731
    khung = (10.35, 11.17, 106.35, 107.03)       # cả TP.HCM (trước sáp nhập)
    if quan:
        q = hoi(f"Quận {quan}, {city}", 1) or hoi(f"{quan}, {city}", 1)
        if q:
            a, b, c, d = (float(x) for x in q[0]["boundingbox"])
            if khung[0] <= a and b <= khung[1] and khung[2] <= c and d <= khung[3]:
                khung = (a - 0.003, b + 0.003, c - 0.003, d + 0.003)
    trong, ngoai = [], []
    for q in dict.fromkeys((f"Đường {ten}, {city}", f"{ten}, {city}", f"{ten}, {quan}, {city}" if quan else f"{ten}, {city}")):
        for r in hoi(q, 40):       # 1 con đường chia nhiều đoạn, mỗi câu hỏi trả về vài đoạn khác nhau
            la, lo = float(r["lat"]), float(r["lon"])
            g = r.get("geojson") or {}
            if r.get("class") != "highway" or g.get("type") != "LineString" or plain(r["display_name"].split(",")[0]) != plain(ten):
                continue
            pts = [(y, x) for x, y in g["coordinates"]]
            kho = trong if khung[0] <= la <= khung[1] and khung[2] <= lo <= khung[3] else ngoai
            if pts not in kho:
                kho.append(pts)
    if not trong:
        return None
    # tâm: điểm nằm trên đường (phần trong quận), gần giữa nhất
    het = [p for d in trong for p in d]
    my, mx = sum(p[0] for p in het) / len(het), sum(p[1] for p in het) / len(het)
    tam = min(het, key=lambda p: (p[0] - my) ** 2 + (p[1] - mx) ** 2)
    # đoạn cùng tên chạy tiếp sang quận bên cạnh cũng tô; cùng tên ở nơi khác hẳn thì không
    doan = trong + [d for d in ngoai if min(abs(p[0] - tam[0]) + abs(p[1] - tam[1]) for p in d) < 0.03]
    # khe hở ngắn giữa 2 đoạn (giao lộ, đoạn bản đồ không trả về): nối thẳng
    for a in range(len(doan)):
        for b in range(a + 1, len(doan)):
            p, q = min(((p, q) for p in (doan[a][0], doan[a][-1]) for q in (doan[b][0], doan[b][-1])),
                       key=lambda x: abs(x[0][0] - x[1][0]) + abs(x[0][1] - x[1][1]))
            if 0 < abs(p[0] - q[0]) + abs(p[1] - q[1]) < 0.0012:
                doan.append([p, q])
    return tam, doan


PIN_Y = 900        # tâm bản đồ trong khung 1080 x 1920: dưới tên đường, trên phụ đề


def ban_do(highlights, s, cfg, path, log):
    """Thẻ VỊ TRÍ: bản đồ OpenStreetMap thật, sáng, kín khung; đường của căn nhà tô cam đậm; ghim rơi xuống.
    Lưu 3 lớp: path (bản đồ, phóng chậm), *_ghim.png (ghim), *_chu.png (tên đường, quận). Trả về extra cho lớp vẽ."""
    import io
    import numpy as np
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    import extras
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    di = extras.last_of(highlights, "district")
    city = (cfg.get("map") or {}).get("city", "Thành phố Hồ Chí Minh")
    ten = re.sub(r"^(Đường|Phố)\s+", "", extras.last_of(highlights, "street")["text"])
    quan = re.sub(r"^Quận\s+(?=\D)", "", di["text"]) if di and not di["text"].lower().startswith("phường") else ""
    got = _tim_duong(ten, quan, city, log)
    if not got:
        log(f"Bản đồ: không thấy đường {ten} trong {quan or 'TP.HCM'}, bỏ thẻ bản đồ (không đặt bừa chỗ khác)")
        return None
    (la, lo), doan = got
    Z, K = 17, 2.4                       # ảnh bản đồ vẽ to gấp rưỡi khung hình để phóng chậm không rung
    bw, bh, f = int(W * 1.5), int(H * 1.5), 1.5
    cx, cy = bw / 2, PIN_Y * f
    fx, fy = (v * 256 for v in extras._tile_xy(la, lo, Z))
    x0, y0 = fx - cx / K, fy - cy / K    # góc trái trên, tính bằng điểm ảnh của ô bản đồ
    nw, nh = int(bw / K) + 2, int(bh / K) + 2
    m, thieu, tong = Image.new("RGB", (nw, nh), (242, 239, 233)), 0, 0
    for tx in range(int(x0 // 256), int((x0 + nw) // 256) + 1):
        for ty in range(int(y0 // 256), int((y0 + nh) // 256) + 1):
            tong += 1
            try:
                t = Image.open(io.BytesIO(extras._get(f"https://tile.openstreetmap.org/{Z}/{tx}/{ty}.png"))).convert("RGB")
                m.paste(t, (round(tx * 256 - x0), round(ty * 256 - y0)))
            except Exception:  # noqa: BLE001
                thieu += 1
    if thieu > tong / 4:
        log("Bản đồ: không tải được ảnh bản đồ, bỏ qua")
        return None
    m = m.resize((int(nw * K), int(nh * K)), Image.LANCZOS).crop((0, 0, bw, bh))
    m = ImageEnhance.Color(ImageEnhance.Contrast(m).enhance(1.12)).enhance(1.35).filter(ImageFilter.UnsharpMask(3, 90, 2))
    # đường của căn nhà: viền trắng + cam
    lop = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(lop)
    net = []
    for pts in doan:
        q = []
        for a, b in pts:
            px, py = (v * 256 for v in extras._tile_xy(a, b, Z))
            q.append(((px - x0) * K, (py - y0) * K))
        net.append(q)
    for day, mau in ((46, (255, 255, 255, 255)), (32, (255, 106, 0, 255))):
        for q in net:
            d.line(q, fill=mau, width=day, joint="curve")
            for px, py in (q[0], q[-1]):
                d.ellipse([px - day / 2, py - day / 2, px + day / 2, py + day / 2], fill=mau)
    bong = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    bong.paste((20, 20, 50, 110), (0, 6), lop.getchannel("A"))
    m = m.convert("RGBA")
    m.alpha_composite(bong.filter(ImageFilter.GaussianBlur(9)))
    m.alpha_composite(lop)
    m.convert("RGB").save(path)
    # lớp chữ: nền xanh đậm mờ dần ở trên (tên đường) và ở dưới (phụ đề, tên thương hiệu)
    yy = np.arange(H)
    tren = np.clip(1 - (yy - 480) / 230, 0, 1) ** 1.3
    duoi = np.clip((yy - 1180) / 260, 0, 1) ** 1.3
    al = (np.maximum(tren * 0.97, duoi * 0.90) * 255).astype(np.uint8)
    nen = np.zeros((H, W, 4), np.uint8)
    nen[..., :3] = (10, 26, 92)
    nen[..., 3] = al[:, None]
    im = Image.fromarray(nen, "RGBA")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([W // 2 - 105, 178, W // 2 + 105, 240], 31, fill="#FFC61A")
    d.text((W // 2, 209), "VỊ TRÍ", font=_font(cfg, F_ITAL, 40), fill="#0A1A5C", anchor="mm")
    d.text((W // 2, 335), s["street"], font=_fit(cfg, F_ITAL, 128, s["street"], 940), fill="white", anchor="mm",
           stroke_width=3, stroke_fill="#0A1A5C")
    sub = ", ".join(x for x in (_phuong(s), s["district"]) if x) or city.upper()
    d.text((W // 2, 452), sub, font=_fit(cfg, F_ITAL, 62, sub, 860), fill="#FFD21A", anchor="mm")
    d.text((W - 24, 1150), "© OpenStreetMap", font=_font(cfg, F_PILL, 24), fill="#33405F", anchor="rs", stroke_width=3,
           stroke_fill="white")
    im.save(path.replace(".png", "_chu.png"))
    # ghim đỏ cam có hình ngôi nhà, mũi nhọn chạm đúng tâm bản đồ
    S4 = 3
    g = Image.new("RGBA", (W, 420 * 1), (0, 0, 0, 0))
    b = Image.new("RGBA", (300 * S4, 400 * S4), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    c, r, tip = 150 * S4, 112 * S4, 372 * S4
    for them, mau in ((10 * S4, "white"), (0, "#E3121C")):
        d.ellipse([c - r - them, 130 * S4 - r - them, c + r + them, 130 * S4 + r + them], fill=mau)
        d.polygon([(c - r * 0.86 - them, 190 * S4), (c + r * 0.86 + them, 190 * S4), (c, tip + them * 0.8)], fill=mau)
    d.ellipse([c - 78 * S4, 52 * S4, c + 78 * S4, 208 * S4], fill="white")
    d.polygon([(c, 74 * S4), (c - 62 * S4, 130 * S4), (c + 62 * S4, 130 * S4)], fill="#E3121C")
    d.rectangle([c - 43 * S4, 126 * S4, c + 43 * S4, 182 * S4], fill="#E3121C")
    d.rectangle([c - 13 * S4, 146 * S4, c + 13 * S4, 182 * S4], fill="white")
    b = b.resize((300, 400), Image.LANCZOS)
    den = Image.new("RGBA", g.size, (0, 0, 0, 0))
    ImageDraw.Draw(den).ellipse([W // 2 - 52, 360, W // 2 + 52, 392], fill=(10, 15, 40, 130))
    g.alpha_composite(den.filter(ImageFilter.GaussianBlur(8)))
    g.alpha_composite(b, (W // 2 - 150, 4))
    g.save(path.replace(".png", "_ghim.png"))
    return {"chu": path.replace(".png", "_chu.png"), "ghim": path.replace(".png", "_ghim.png"), "ghim_y": PIN_Y - 376,
            "tam": PIN_Y / H}


# ================================================= băng form / ảnh bìa ====
def _anh_nha(S, cfg, tmp, log):
    """Ảnh căn nhà cho băng form: cảnh trám giống mặt tiền nhất; không có thì lấy khung cuối của video chính."""
    from PIL import Image
    import pipeline
    best, nha = None, 0.0     # nha: độ giống mặt tiền của ảnh đang chọn
    try:
        import brollmatch
        for f, fi in S.get("fillers") or []:
            sc = brollmatch.scene_scores(f, fi["kind"], fi.get("duration") or 0.0, log) or {}
            v = sc.get("facade", 0) + 0.25 * sc.get("living", 0) + 0.15 * sc.get("street", 0)
            if best is None or v > best[0]:
                best, nha = (v, f, fi), sc.get("facade", 0)
    except Exception as e:  # noqa: BLE001
        log(f"Ảnh nhà cho form: {e}")
    if nha < 0.4 and S.get("is_video"):
        # cảnh trám không có mặt tiền: tìm trong video chính lúc quay thấy rõ căn nhà nhất
        try:
            for i in range(10):
                t = S["new_dur"] * (0.04 + 0.1 * i)
                p = os.path.join(tmp, f"nha_{i}.jpg")
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", S.get("base") or S["aroll"], "-frames:v", "1",
                                "-q:v", "2", p], check=True)
                v = (brollmatch.scene_scores(p, "image", 0.0, log) or {}).get("facade", 0)
                if v > 0.15 and v > nha:
                    nha, best = v, (v, p, {"kind": "image"})
        except Exception as e:  # noqa: BLE001
            log(f"Ảnh nhà cho form: {e}")
    if best is None and S.get("fillers"):
        best = (0,) + tuple(S["fillers"][0])
    try:
        if best and best[2]["kind"] == "image":
            from PIL import ImageOps
            return ImageOps.exif_transpose(Image.open(best[1])).convert("RGB")
        src, t = (best[1], (best[2].get("duration") or 1) / 2) if best else (S["base"], S["new_dur"] * 0.6)
        out = os.path.join(tmp, "anh_nha.jpg")
        vi = (best[2] if best else {}).get("video")
        vf = ["-vf", pipeline.sdr_filter(vi)] if vi and pipeline.sdr_filter(vi) else []
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-q:v", "2"] + vf + [out],
                       check=True)
        return Image.open(out).convert("RGB")
    except Exception as e:  # noqa: BLE001
        log(f"Ảnh nhà cho form: không lấy được ({e})")
        return None


def _cover(img, w, h, cy=0.4):
    from PIL import Image
    k = max(w / img.width, h / img.height)
    im = img.resize((math.ceil(img.width * k), math.ceil(img.height * k)), Image.LANCZOS)
    x, y = (im.width - w) // 2, int((im.height - h) * cy)
    return im.crop((x, y, x + w, y + h))


def _bang(photo, w, h, c1, c2, line, lines=1):
    """Nền băng: nửa trái chuyển màu, nửa phải ảnh nhà, ranh giới cong có viền vàng."""
    from PIL import Image, ImageDraw
    import numpy as np
    A = 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    k = np.clip(xx / (w * 0.62) * 0.75 + (1 - yy / h) * 0.25, 0, 1)[..., None]
    left = np.array(c1, np.float32) * (1 - k) + np.array(c2, np.float32) * k
    im = Image.fromarray(left.astype(np.uint8))
    ex = [w * (0.60 + 0.075 * math.sin(math.pi * (y / h) * 1.05 + 0.1)) for y in range(h + 1)]
    if photo is not None:
        px0 = int(w * 0.58)
        ph = _cover(photo, w - px0, h)
        mk = Image.new("L", (w * A, h * A), 0)
        ImageDraw.Draw(mk).polygon([(ex[y] * A, y * A) for y in range(h + 1)] + [(w * A, h * A), (w * A, 0)], fill=255)
        mk = mk.resize((w, h), Image.LANCZOS)
        full = Image.new("RGB", (w, h))
        full.paste(ph, (px0, 0))
        im.paste(full, (0, 0), mk)
    ov = Image.new("RGBA", (w * A, h * A), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for j in range(lines):
        d.line([((ex[y] - j * 22) * A, y * A) for y in list(range(0, h, 12)) + [h]], fill=line, width=(9 if j == 0 else 3) * A,
               joint="curve")
    im = im.convert("RGBA")
    im.alpha_composite(ov.resize((w, h), Image.LANCZOS))
    return im


def _pill(d, x, cy, text, font, fill, ink, pad=20, h=None, outline=None):
    w = font.getlength(text)
    h = h or font.size * 1.12
    d.rounded_rectangle([x, cy - h / 2, x + w + 2 * pad, cy + h / 2], 14, fill=fill, outline=outline, width=3)
    d.text((x + pad, cy), text, font=font, fill=ink, anchor="lm")
    return x + w + 2 * pad


def _hot(s, highlights):
    """Dòng vàng nổi bật của băng: loại nhà / hẻm, không có thì tiện ích kế bên."""
    land = next((h["text"] for h in highlights if h["kind"] == "landmark"), "")
    return (s["alley"] or land or ("NỞ HẬU" if s["no_hau"] else "")).upper()


def bang_nau(S, cfg, s, highlights, photo):
    """Băng nâu đỏ - vàng (selfie): 1080 x 430."""
    from PIL import ImageDraw
    w, h = 1080, 430
    im = _bang(photo, w, h, (70, 14, 4), (168, 62, 10), (255, 205, 70, 255))
    d = ImageDraw.Draw(im)
    x, mw = 34, 585
    name, tag = _brand(cfg, s)
    y = 38
    if name:
        f = _font(cfg, F_ITAL, 36)
        d.text((x, y), name + (" /" if tag else ""), font=f, fill="white", anchor="lm")
        if tag:
            x2 = x + f.getlength(name + " /") + 14
            _pill(d, x2, y, tag, _fit(cfg, F_ITAL, 28, tag, w * 0.6 - x2 - 40), "#3B0D03", "#FFE27A", 14, 42, "#FFD24A")
        y += 58
    spec = " • ".join(z for z in (_dot(s["dims"]), f"{_dot(s['area'])}M²" if s["area"] else "") if z)
    fl = " • ".join(z for z in (s.get("floors_short", ""), re.sub(r"\s*PHÒNG NGỦ", "PN", s["rooms"].upper())) if z)
    rows = [("white", " – ".join(z for z in (s["street"], s["ward"] or s["district"]) if z), 50, 60),
            ("hot", _hot(s, highlights), 46, 68), ("white", spec, 42, 54), ("line", fl, 32, 50)]
    for k, t, size, dy in rows:
        if not t:
            continue
        if k == "white":
            f = _fit(cfg, F_ITAL, size, t, mw)
            d.text((x + 2, y + 3), t, font=f, fill="#2A0702", anchor="lm")
            d.text((x, y), t, font=f, fill="white", anchor="lm")
        elif k == "hot":
            _pill(d, x, y, t, _fit(cfg, F_ITAL, size, t, mw - 40), "#FFD21A", "#3B0D03", 20, 60)
        else:
            _pill(d, x, y, t, _fit(cfg, F_ITAL, size, t, mw - 40), None, "#FFE9B8", 16, 42, "#FFD24A")
        y += dy
    if s["price"]:
        t = f"CHỈ {gia(s['price'])}" + (" TL" if s["nego"] else "")
        room = h - y + 24
        f = _fit(cfg, F_ITAL, min(112, room * 1.0), t, mw - 20)
        cy = (y - 26 + h) / 2
        d.text((x + 5, cy + 6), t, font=f, fill="#2A0702", anchor="lm", stroke_width=6, stroke_fill="#2A0702")
        d.text((x, cy), t, font=f, fill="#FFE11A", anchor="lm", stroke_width=5, stroke_fill="#7A1503")
    return im


def _nghieng(cfg, text, size, max_w, fill, stroke, sw):
    """Chữ Anton nghiêng (giống bìa mẫu)."""
    from PIL import Image, ImageDraw
    f = _fit(cfg, F_COND, size, text, max_w - 50)
    b = f.getbbox(text, stroke_width=sw)
    w, h = b[2] - b[0], b[3] - b[1]
    im = Image.new("RGBA", (int(w + h * 0.3 + 8), h + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), text, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
    return im.transform(im.size, Image.AFFINE, (1, 0.16, -0.16 * h, 0, 1, 0), Image.BICUBIC)


def bang_xanh(S, cfg, s, highlights, photo):
    """Bìa xanh đậm (toàn thân): 1080 x 600."""
    from PIL import ImageDraw
    w, h = 1080, 600
    im = _bang(photo, w, h, (8, 24, 84), (14, 52, 132), (255, 214, 60, 255), 2)
    d = ImageDraw.Draw(im)
    cx, mw = 312, 545
    d.rounded_rectangle([18, 18, 600, h - 18], 60, outline=(255, 214, 60, 150), width=3)
    spec = " | ".join(z for z in (_dot(s["dims"]).replace("M x ", " x ").rstrip("M") if s["dims"] else "",
                                  s.get("floors_short", "")) if z) or _hot(s, highlights)
    price = f"{float(s['price']):.3f}".rstrip("0").rstrip(".") + " Đồng" if s["price"] else ""
    rows = [r for r in ((s["street"] or _phuong(s) or s["district"], 128), (spec, 98)) if r[0]]
    y = 58
    for t, size in rows:
        g = _nghieng(cfg, t, size, mw, "#E3121C", "white", 7)
        im.alpha_composite(g, (int(cx - g.width / 2), int(y)))
        y += g.height + 14
    name, _ = _brand(cfg, s)
    yb = h - 78
    if price:
        d.text((cx, (y + yb - 34) / 2), price, font=_fit(cfg, F_SCRIPT, 138, price, mw), fill="#FFE11A", anchor="mm",
               stroke_width=5, stroke_fill="#0A1440")
    if name:
        f = _fit(cfg, F_ITAL, 50, name, mw - 90)
        tw = f.getlength(name)
        d.polygon([(cx - tw / 2 - 34, yb - 36), (cx + tw / 2 + 48, yb - 36), (cx + tw / 2 + 28, yb + 36), (cx - tw / 2 - 54, yb + 36)],
                  fill="#FFD21A", outline="white", width=4)
        d.text((cx, yb), name, font=f, fill="#0A1E6E", anchor="mm")
    return im


def make_form(S, cfg, highlights, path, face_y, tmp, log, cuoi=False):
    """Vẽ băng form (cuoi=True) / ảnh bìa vào khung trong suốt đủ cỡ. Trả về False khi chẳng có thông tin gì."""
    from PIL import Image
    s = _specs(highlights, S["new_words"])
    if not (s["street"] or s["district"] or s["price"] or s["area"]):
        return False
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    if "_mgd_photo" not in cfg:
        cfg["_mgd_photo"] = _anh_nha(S, cfg, tmp, log)
    selfie = kind_of(cfg) == "mgd_selfie"
    if cuoi and (cfg["form"] or {}).get("look") == "diem_manh":
        import formduy
        nego = s["nego"] or re.search(r"thương lượng|\btl\b", unicodedata.normalize("NFC", S.get("listing") or "").lower())
        ten, tag = (cfg["form"].get("name") or _brand(cfg, s)[0]), (cfg["form"].get("tag") or "NHÀ ĐẤT {quận}").replace("{quận}", s["district"]).strip()
        im = formduy.bang(S, cfg, s, ten, tag, f"CHỈ {gia(s['price'])}" + (" TL" if nego else "") if s["price"] else "",
                          lambda: cfg["_mgd_photo"], tmp, log)
    else:
        im = (bang_nau if selfie else bang_xanh)(S, cfg, s, highlights, cfg["_mgd_photo"])
    y = int(cfg["form"].get("y", 180)) if selfie else 340
    if face_y is not None and y + im.height > face_y - 10:
        y = max(110, int(face_y - 10 - im.height))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(im, (0, y))
    out.save(path)
    return True


# ================================================= chữ (ASS) ====
class _V(pnn._Ve):
    def path(self, t0, t1, x, y, p, color, alpha=0, layer=4, extra="", bord=0, bcol="#000000"):
        self.ev(f"Dialogue: {layer},{self.tm(t0)},{self.tm(t1)},Title,,0,0,0,,{{\\an7\\pos({x:.0f},{y:.0f})\\c{self.col(color)}"
                f"\\1a&H{alpha:02X}&\\3c{self.col(bcol)}\\bord{bord}\\shad0{extra}\\p1}}{p}{{\\p0}}")

    def out(self, t0, t1, x, y, text, font, size, fill, stroke, bord=9, shad=0, layer=6, max_w=880, an=5, extra="",
            shcol="#000000", pop=True):
        lk = [f"\\c{self.col(fill)}\\3c{self.col(stroke)}\\4c{self.col(shcol)}\\4a&H00&\\bord{bord}\\shad{shad}{extra}"]
        return self.line(t0, t1, int(x), int(y), text, font, size, lk, layer, max_w, an, 0, pop)

    def width(self, font, size, text):
        return self.text_w(self.cfg, (font[1],), size, text)


POP = "\\fscx60\\fscy60\\t(0,140,\\fscx107\\fscy107)\\t(140,230,\\fscx100\\fscy100)"


def _nhan(v, t0, t1, y, text):
    """Nhãn vàng bo góc chữ đen + 3 mũi tên nháy lần lượt ở dưới."""
    import pipeline
    size = v.fit(v.cfg, (F_PILL[1],), 118, text, 700)
    bw, bh = int(v.width(F_PILL, size, text) + 90), 132
    x0 = (v.W - bw) // 2
    v.path(t0, t1, x0, y - bh // 2, pipeline._rrect(bw, bh, 26), "#FFF000", 0, 5, "\\fad(100,140)")
    v.line(t0, t1, v.W // 2, y, text, F_PILL, size, ["\\c&H101010&\\bord0\\shad0"], 6, 900)
    che = "m 0 0 l 54 26 108 0 108 22 54 50 0 22"
    n = 0
    t = t0 + 0.15
    while t < t1 - 0.1:
        for i in range(3):
            a, b = t + 0.18 * i, min(t1, t + 0.9)
            if a < b - 0.05:
                v.path(a, b, v.W // 2 - 54, y + bh // 2 + 18 + i * 36, che, "#FFF000", 0, 5, "", 2, "#3A3A00")
        t += 0.95
        n += 1


def _bac(v, t0, t1, y, rows):
    """NGANG / DÀI / NỞ HẬU xếp bậc thang."""
    off = [-150, 0, 120]
    y0 = y - 112 * (len(rows) - 1) / 2
    for i, r in enumerate(rows):
        v.out(t0 + 0.32 * i, t1, 500 + off[i], y0 + 112 * i, r, F_WIDE, 142, "#FFF21A", "#E8261C", 8, 3, max_w=620)


def _kinh(v, t0, t1, y, text):
    """Nhãn kính mờ, chữ trắng."""
    import pipeline
    size = v.fit(v.cfg, (F_PILL[1],), 104, text, 760)
    bw, bh = int(v.width(F_PILL, size, text) + 96), 126
    x0 = (v.W - bw) // 2
    v.path(t0, t1, x0, y - bh // 2, pipeline._rrect(bw, bh, 60), "#2F5F9E", 0x48, 4, "\\fad(120,140)", 4, "#FFFFFF")
    v.line(t0, t1, v.W // 2, y, text, F_PILL, size, ["\\c&HFFFFFF&\\4c&H000000&\\4a&H60&\\bord0\\shad3"], 6, 900)


def _gia3d(v, t0, t1, y, text):
    """Giá vàng nổi khối."""
    size = v.fit(v.cfg, (F_WIDE[1],), 210, text, 860)
    for i in range(12, 0, -2):
        v.line(t0, t1, v.W // 2 + i, int(y + i), text, F_WIDE, size, ["\\c&H000000&\\3c&H000000&\\bord7\\shad0"], 4, 900, pop=True)
    v.line(t0, t1, v.W // 2, y, text, F_WIDE, size, [f"\\c{v.col('#FFE11A')}\\3c{v.col('#8A3A00')}\\bord4\\shad0"], 6, 900, pop=True)


def _tich(v, t0, t1, y, text):
    size = v.fit(v.cfg, (F_WIDE[1],), 118, text, 700)
    w = v.width(F_WIDE, size, text)
    x = v.W / 2 - (w + 100) / 2
    v.path(t0, t1, x, y - 34, "m 0 34 l 16 18 32 36 70 -8 88 8 34 72", "#22C55E", 0, 6, "\\fad(80,140)", 5, "#FFFFFF")
    v.out(t0 + 0.08, t1, x + 100, y, text, F_WIDE, size, "#FFFFFF", "#101010", 7, 3, an=4, pop=False)


def _follow(v, t0, t1, y):
    """Nút Follow xanh, bàn tay bấm vào thì đổi thành xám có dấu tích."""
    import pipeline
    x0, w, h = v.W // 2 - 190, 380, 116
    tm = min(t0 + 1.1, t1 - 0.5)
    r = pipeline._rrect(w, h, 26)
    v.path(t0, tm, x0, y - h // 2, r, "#1877F2", 0, 7, "\\fad(120,0)", 4, "#FFFFFF")
    v.line(t0, tm, v.W // 2, y, "Follow", F_PILL, 100, ["\\c&HFFFFFF&\\bord0\\shad0"], 8, 340)
    v.path(tm, t1, x0, y - h // 2, r, "#6B7280", 0, 7, "\\fad(0,150)", 4, "#FFFFFF")
    v.path(tm, t1, x0 + 32, y - 22, "m 0 22 l 10 12 20 23 46 -6 56 4 21 46", "#FFFFFF", 0, 8)
    v.line(tm, t1, v.W // 2 + 34, y, "Đã follow", F_PILL, 82, ["\\c&HFFFFFF&\\bord0\\shad0"], 8, 270)
    hand = ("m 0 0 b 8 -8 20 -4 22 8 l 26 40 34 38 b 40 34 48 36 50 42 b 56 38 64 42 66 48 b 74 46 80 52 80 60 "
            "l 78 92 b 76 110 64 120 48 120 b 30 120 22 112 14 98 l -8 66 b -12 56 0 50 8 58 l 14 64")
    hx, hy = v.W // 2 + 120, y + 14
    ms = int((tm - t0) * 1000)
    v.ev(f"Dialogue: 9,{v.tm(t0 + 0.2)},{v.tm(t1)},Title,,0,0,0,,{{\\an7\\move({hx + 130},{hy + 150},{hx},{hy},0,{max(200, ms - 350)})"
         f"\\c&HFFFFFF&\\3c&H202020&\\bord4\\shad3\\t({max(200, ms - 330)},{max(260, ms - 230)},\\fscx82\\fscy82)"
         f"\\t({max(260, ms - 200)},{max(320, ms - 90)},\\fscx100\\fscy100)\\fad(100,150)\\p1}}{hand}{{\\p0}}")


def _o(v, t0, t1, x, y, text, size, bg, ink, max_w=760, rot=0.0, layer=5, slide=False):
    """Nhãn chữ nhật màu + chữ nghiêng, canh giữa tại (x, y)."""
    size = v.fit(v.cfg, (F_ITAL[1],), size, text, max_w)
    w, h = int(v.width(F_ITAL, size, text) + size * 0.62), int(size * 0.92)
    r = f"\\frz{rot:.1f}" if rot else ""
    org = f"\\org({x},{y})" if rot else ""
    v.path(t0, t1, x - w // 2, y - h // 2, f"m 0 0 l {w} 0 {w} {h} 0 {h}", bg, 0, layer, f"{r}{org}\\fad(100,160)")
    v.line(t0, t1, x, y, text, F_ITAL, size, [f"\\c{v.col(ink)}\\bord0\\shad0{r}{org}"], layer + 1, 1200)
    return w, h


def _thuong_hieu(v, cfg, duration, t_lo=0.0):
    """Tên thương hiệu mờ, dưới phụ đề, trên vùng chú thích của TikTok."""
    b = cfg.get("brand") or {}
    name = (b.get("name") or "").strip()
    if not name or not b.get("watermark", True):
        return
    a = max(0, min(255, int(round((1 - float(b.get("opacity", 0.55))) * 255))))
    v.ev(f"Dialogue: 0,{v.tm(t_lo)},{v.tm(duration)},Title,,0,0,0,,{{\\an5\\pos({v.W // 2},{int(b.get('y', 1500))})\\fn{F_ITAL[0]}"
         f"\\fs{int(b.get('size', 72))}\\c{v.col(b.get('color', '#FFFFFF'))}\\3c{v.col(b.get('outline', '#3A3A3A'))}\\alpha&H{a:02X}&"
         f"\\bord2.5\\shad0}}{v.esc(name)}")


def events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time, ass_escape, text_w):
    v = _V(ev, cfg, W, ass_time, ass_color, ass_escape, text_w)
    P = cfg.get("_mgd") or {"s": _specs(highlights, words), "items": [], "tend": 5.0, "ft": None}
    s, items, tend, ft = P["s"], P["items"], P["tend"], P["ft"]
    sfx = info.setdefault("sfx", {})
    ding = sfx.setdefault("ding", [])
    cv = cfg.get("cover") or {}
    t0 = (float(cv.get("duration", 0.1)) if cv.get("enabled") else 0.0) + 0.1
    if kind_of(cfg) == "mgd_selfie" and chu3tang.bat(cfg):
        chu3tang.ve(v, cfg, s, items, t0, tend, ft, info, ding, sfx, words, form_t, duration)
        return tend
    _thuong_hieu(v, cfg, duration)
    if kind_of(cfg) == "mgd_selfie":
        _selfie(v, cfg, s, items, t0, tend, ft, info, ding, sfx, W)
    else:
        _toan_than(v, cfg, s, items, t0, tend, ft, info, ding, sfx, W)
    return tend


def _selfie(v, cfg, s, items, t0, tend, ft, info, ding, sfx, W):
    dy = min(0, int((ft or 2000) - 20 - 610))
    dy = max(-90, dy)
    top = s["street"] or s["district"] or s["ward"]
    hook = (cfg["title"].get("script") or s["alley"] or "").lower()
    hook = re.sub(r"(\d)m\b", r"\1m", hook[:1].upper() + hook[1:])
    area = (f"{_dot(s['area'])}M2" if s["area"] else "") + (": " if s["area"] and s["dims"] else "") + _dot(s["dims"])
    if top:
        size = v.fit(v.cfg, (F_COND[1],), 215, top, 860)
        # khói đen phía sau cho chữ trắng nổi trên nền trời
        v.line(t0, tend, W // 2, 300 + dy, top, F_COND, size, ["\\c&H000000&\\3c&H000000&\\bord26\\blur24\\shad0"], 4, 900)
        v.line(t0, tend, W // 2, 300 + dy, top, F_COND, size, ["\\c&HFFFFFF&\\bord0\\shad0"], 5, 900, pop=True)
        info["title"].append(t0)
    if hook:
        size = v.fit(v.cfg, (F_SCRIPT[1],), 185, hook, 760)
        a = t0 + 0.7
        v.ev(f"Dialogue: 7,{v.tm(a)},{v.tm(tend)},Title,,0,0,0,,{{\\an5\\pos({W // 2},{428 + dy})\\fn{F_SCRIPT[0]}\\fs{size}"
             f"\\c{v.col('#FF7A12')}\\3c{v.col('#2A0F02')}\\bord5\\shad3\\4a&H40&\\fscx520\\fscy520\\t(0,330,0.6,\\fscx100\\fscy100)"
             f"\\fad(60,180)}}{v.esc(hook)}")
        sfx.setdefault("card", []).append(a)
    if area:
        a = t0 + 1.35
        v.out(a, tend, W // 2, (545 if hook else 430) + dy, area, F_COND, 150, "#B3111B", "#FFF0D0", 9, 4, max_w=800)
        ding.append(a)
    for it in items:
        a, b, k = it["t0"], it["t1"], it["kind"]
        hi = (it.get("ft") or 900) - 30      # đỉnh đầu
        if k == "num":
            sfx.setdefault("boom", []).append(a + 0.22)
            # chữ đi kèm số: m2 đỏ, hoặc Chỉ / Đồng viết tay
            y = max(420, hi - 60)
            if it["what"] == "area":
                v.out(a + 0.35, b, W // 2, int(max(250, it["top"] - 85)), (_dot(s["dims"]) + " = " if s["dims"] else "") + f"{_dot(s['area'])}m2",
                      F_WIDE, 118, "#E3121C", "#FFFFFF", 7, 3, max_w=860)
            else:
                v.out(a + 0.3, b, 210, y, "Chỉ", F_SCRIPT, 200, "#E8FF2A", "#101010", 7, 4, max_w=300)
                if gia(s["price"]).endswith(" ĐỒNG"):
                    v.out(a + 0.45, b, 860, y, "Đồng", F_SCRIPT, 180, "#FFFFFF", "#101010", 7, 4, max_w=330)
            info["emphasis"].append(a)
            continue
        if k == "follow":
            top_ = (it.get("ft") or 0) - 130     # trên đầu nếu còn chỗ dưới form, không thì ngang ngực
            _follow(v, a, b, int(top_) if top_ >= 700 else 1235)
            sfx.setdefault("pop", []).append(min(a + 1.1, b - 0.5))
            continue
        half = {"nhan": 125, "bac": 170, "kinh": 70, "gia": 100, "tich": 70}[k]
        y = int(max(200 + half, min(470, hi - half - 20)))
        if k == "nhan":
            _nhan(v, a, b, y - 45, it["text"])
        elif k == "bac":
            _bac(v, a, b, y, it["rows"])
        elif k == "kinh":
            _kinh(v, a, b, y, it["text"])
        elif k == "gia":
            _gia3d(v, a, b, y, it["text"])
        elif k == "tich":
            _tich(v, a, b, y, it["text"])
        info["emphasis"].append(a)
        ding.append(a)


def _toan_than(v, cfg, s, items, t0, tend, ft, info, ding, sfx, W):
    cx = W // 2
    dy = max(-150, min(0, int((ft or 2000) - 20 - 830)))
    place = " · ".join(x for x in (s["street"] or _phuong(s), s["district"]) if x)
    head = f"NHÀ {s['floors_short']}" if s.get("floors_short") else (f"{_dot(s['area'])}M²" if s["area"] else "")
    spec = " · ".join(x for x in (_dot(s["dims"]).replace("M x ", " × "), f"{_dot(s['area'])}M²" if s["area"] and s.get("floors_short") else "") if x)
    y = 370 + dy
    if place:
        _o(v, t0, tend, cx, y, place, 74, ORANGE, "#FFFFFF")
        y += 122
    if head:
        v.out(t0 + 0.15, tend, cx, y, head, F_ITAL, 158, "#FFFFFF", BROWN, 9, 6, max_w=820, shcol=BROWN)
        info["title"].append(t0 + 0.15)
        y += 164
    if s["price"]:
        a = t0 + 1.0
        txt = f"{int(float(s['price']) + 1e-6)}.x Đ" if not cfg["title"].get("exact_price") else gia(s["price"], ".").replace(".", ".") + " Đ"
        w = 440
        v.path(a, tend, cx - w // 2, y - 78, f"m 0 0 l {w} 0 {w} 156 0 156", "#FFC61A", 0, 5,
               f"\\frz-4\\org({cx},{y})\\fad(80,160)", 5, "#FFE680")
        v.line(a, tend, cx, y, txt, F_ITAL, 168, [f"\\c{v.col(BROWN)}\\bord0\\shad0\\frz-4\\org({cx},{y})"], 6, 420, pop=True)
        ding.append(a)
        y += 148
    if spec:
        _o(v, t0 + 1.7, tend, cx, y, spec, 66, ORANGE, "#FFFFFF")
    for it in items:
        a, b, k = it["t0"], it["t1"], it["kind"]
        if k == "cap":
            hi = (it.get("ft") or 1400) - 40
            y = int(max(300, min(760, hi - 200)))
            v.out(a, b, cx, y, it["a"], F_ITAL, 124, "#FFFFFF", BROWN, 8, 6, max_w=800, shcol=BROWN)
            v.out(a + 0.2, b, cx, y + 124, it["b"], F_ITAL, 140, ORANGE, BROWN, 8, 6, max_w=840, shcol=BROWN)
            info["emphasis"].append(a)
        elif k == "lo_dat":
            _lo_dat(v, s, a, b, cx)
            sfx.setdefault("card", []).append(a)
            ding.append(a + 0.9)
        elif k == "ban_do":
            sfx.setdefault("card", []).append(a)
        elif k == "the_gia":
            ding.append(a + 0.25)


def _lo_dat(v, s, a, b, cx):
    """Lô đất vẽ đúng tỷ lệ ngang : dài (dài quá thì thu ngắn cho vừa khung)."""
    w_, l_ = float(_dot(s["w"])), float(_dot(s["l"]))
    h = 540
    w = int(max(170, min(520, h * w_ / l_)))
    x0, y0 = cx - w // 2, 600
    v.out(a + 0.05, b, cx, 400, "THÔNG SỐ", F_ITAL, 130, "#FFFFFF", BROWN, 7, 5, shcol=BROWN)
    v.path(a + 0.2, b, x0, y0, f"m 0 0 l {w} 0 {w} {h} 0 {h}", ORANGE, 0, 5,
           f"\\clip(0,{y0 + h},1080,{y0 + h + 6})\\t(0,420,\\clip(0,{y0 - 8},1080,{y0 + h + 8}))", 5, "#FFE11A")
    if s["area"]:
        v.out(a + 0.7, b, cx, y0 + h // 2, f"{_dot(s['area'])}M²", F_ITAL, 116, "#FFFFFF", BROWN, 6, 0, max_w=max(150, w - 10))
    v.out(a + 0.45, b, cx, y0 - 62, f"NGANG {_dot(s['w'])}M", F_ITAL, 86, "#FFE11A", BROWN, 5, 0)
    v.out(a + 0.6, b, x0 + w + 62, y0 + h // 2, f"DÀI {_dot(s['l'])}M", F_ITAL, 86, "#FFE11A", BROWN, 5, 0, extra="\\frz-90")
    if s["back"]:
        v.out(a + 0.8, b, cx, y0 + h + 66, f"NỞ HẬU {_dot(s['back'])}M", F_ITAL, 86, "#FFE11A", BROWN, 5, 0)
