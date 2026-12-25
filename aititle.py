"""AI tự viết tiêu đề thu hút (22/12/2026): gửi 3 khung hình nhỏ + thông số + mô tả trong tin đăng cho trạm "ev-tieu-de" (Supabase),
trạm nhờ Gemini / Groq viết tiêu đề và soát lại (không giá, không số nhà, tên đường, số điện thoại).

Mỗi video gọi 1 lần. Lỗi, hết lượt AI hay chạy ngoài GitHub Actions thì trả về None: video vẫn edit bình thường
với tiêu đề cũ. Tắt trong skill.json: "title": {"ai": false}.
"""
import base64
import json
import math
import os
import re
import subprocess
import unicodedata
import urllib.error
import urllib.request

URL = os.environ.get("TIEU_DE_URL", "https://tvyitklexxtcbjyzjifp.supabase.co/functions/v1/ev-tieu-de")
AUDIENCE = "hoa-vinh-edit-video"
# giá, địa chỉ không gửi kèm "thông số" cho AI: dòng giá và tên đường trong video do máy tự ghép
KINDS = ["district", "strong", "landmark", "dims", "area", "floors", "rooms", "extras", "alley", "direction"]


def _frame(path, t):
    """1 khung hình thu nhỏ (JPEG, cạnh dài 768)."""
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", f"{t:.2f}"] if t else []) + [
        "-i", path, "-frames:v", "1", "-vf", "scale=768:768:force_original_aspect_ratio=decrease",
        "-q:v", "5", "-f", "image2pipe", "-c:v", "mjpeg", "-"]
    out = subprocess.run(cmd, capture_output=True, timeout=60).stdout
    return base64.b64encode(out).decode() if len(out) > 1000 else None


def pick_frames(base, fillers, duration, n=3):
    """[(tệp, giây)]: đầu video chính (thường thấy mặt nhà) + cảnh trám rải đều; không có cảnh trám thì lấy giữa video."""
    shots = [(base, min(1.2, duration / 3))]
    if fillers:
        k = min(n - 1, len(fillers))
        for i in range(k):
            f, fi = fillers[int((i + 0.5) * len(fillers) / k)]
            shots.append((f, 0 if fi["kind"] == "image" else float(fi.get("duration") or 0) / 2))
    rest = [0.4, 0.7]
    while len(shots) < n and rest:
        shots.append((base, duration * rest.pop(0)))
    return shots


def _last(highlights, kind):
    return next((h for h in reversed(highlights) if h["kind"] == kind), None)


def _specs(highlights):
    """(thông số cho AI, dòng thông số cho bài đăng)."""
    names = {"district": "Khu vực", "strong": "Loại nhà", "landmark": "Tiện ích", "dims": "Ngang x dài",
             "area": "Diện tích", "floors": "Số tầng", "rooms": "Phòng", "extras": "Điểm cộng", "alley": "Hẻm",
             "direction": "Hướng"}
    got = {k: _last([h for h in highlights if not h["text"].lower().startswith("phường")], k) for k in KINDS}
    return "; ".join(f"{names[k]}: {h['text']}" for k, h in got.items() if h)


def post_specs(highlights, exact_price):
    """"Quận Tân Phú, 4x18m, 5 Tầng, nhỉnh 8 tỷ": thông số ghép bằng máy nên luôn đúng tin đăng."""
    bits = []
    for k in ("district", "dims", "floors"):
        h = _last([x for x in highlights if not x["text"].lower().startswith("phường")], k)
        if h:
            bits.append(h["text"].replace("Tầng", "tầng"))
    p = _last(highlights, "price")
    if p and p.get("value"):
        v = float(p["value"])
        bits.append((f"{v:.2f}".rstrip("0").rstrip(".") if exact_price else f"nhỉnh {math.floor(v)}") + " tỷ")
    return ", ".join(bits)


def fix_name(title, name):
    """AI đôi khi viết sai dấu tên quận ("TÂN PHỦ"): sửa theo đúng tên trong tin đăng."""
    from houseinfo import strip_accents
    title, name = unicodedata.normalize("NFC", title), unicodedata.normalize("NFC", name or "").upper()
    if len(name) < 4:
        return title
    i = strip_accents(title).upper().find(strip_accents(name))
    return title[:i] + name + title[i + len(name):] if i >= 0 else title


def _oidc():
    """Chữ ký GitHub Actions: chứng minh yêu cầu đến từ máy edit của repo này."""
    url, tok = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not tok:
        return None
    req = urllib.request.Request(f"{url}&audience={AUDIENCE}", headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["value"]


def make(S, cfg, highlights, log):
    """Trả về câu tiêu đề (chữ in hoa, tối đa 30 ký tự) hoặc None."""
    tit = cfg.get("title") or {}
    if tit.get("ai") is False:
        return None
    try:
        from houseinfo import public_text
        token = _oidc()
        if not token:
            log("Tiêu đề AI: không chạy trên máy edit nên bỏ qua")
            return None
        facts = S.get("facts") or {}
        shots = pick_frames(S["base"], S.get("fillers") or [], float(S["new_dur"]))
        street = _last(highlights, "street")
        ward = next((h for h in highlights if h["text"].lower().startswith("phường")), None)
        ban = [re.sub(r"^(Đường|Phố|Phường)\s+", "", h["text"]) for h in (street, ward) if h]
        ban += [str(facts[k]) for k in ("street", "ward") if facts.get(k)]
        district = _last([h for h in highlights if not h["text"].lower().startswith("phường")], "district")
        body = {
            "job_id": os.environ.get("JOB_ID", ""),
            "hinh": [x for x in (_frame(p, t) for p, t in shots) if x],
            "thong_so": _specs(highlights),
            "thong_so_bai": post_specs(highlights, bool(tit.get("exact_price"))),
            "tin_dang": public_text(S.get("listing")),
            "loi_noi": " ".join(w["w"].strip() for w in S["new_words"])[:1500],
            "loai": (_last(highlights, "strong") or {}).get("text", ""),
            "quan": re.sub(r"^(Quận|Huyện)\s+", "", district["text"]) if district else "",
            "cam": ban,
        }
        req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=125) as r:
                res = json.load(r)
        except urllib.error.HTTPError as e:
            log(f"Tiêu đề AI: {json.loads(e.read() or b'{}').get('loi') or e.code}, dùng tiêu đề cũ")
            return None
        title = fix_name(str(res.get("tieu_de") or "").strip(), body["quan"])
        if title:
            log(f"Tiêu đề AI ({res.get('ai')}, {len(body['hinh'])} hình): {title}")
        return title or None
    except Exception as e:  # noqa: BLE001
        log(f"Tiêu đề AI: lỗi ({type(e).__name__}), dùng tiêu đề cũ")
        return None
