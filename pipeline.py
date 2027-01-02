"""Bộ máy edit video tự động của Hoa Vinh Edit Video (Khối Hoa Vinh).

Quy trình: tải thư mục Drive -> nhận diện voice gốc / cảnh trám -> Whisper nghe lời
-> cắt khoảng lặng + từ đệm -> ghép cảnh trám -> chỉnh màu, phụ đề, chữ nhấn,
tiêu đề, logo -> xuất video dọc 1080x1920.
"""
import copy
import json
import math
import os
import re
import shutil
import subprocess
import unicodedata
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS_DIR = os.environ.get("FONTS_DIR", os.path.join(HERE, "fonts"))

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp", ".mts"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".amr"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
ASSET_EXT = {".png", ".jpg", ".jpeg", ".webp", ".ttf", ".otf", ".mp3", ".wav", ".m4a", ".json", ".md", ".txt"}

VOICE_WORDS = ["voice", "giong", "goc", "review", "aroll", "a-roll", "main", "chinh", "thu am", "loi"]
FILLER_WORDS = ["tram", "broll", "b-roll", "canh", "source", "phu", "chen"]

# ------------------------------------------------- chuẩn xuất "bản A" ----
# Di chốt 02/01/2027: mọi skill xuất bản hoàn chỉnh theo đúng chuẩn này. Ghi đè mục "output" trong skill ZIP,
# vì các ZIP đã phát cho anh em đều ghi sẵn thông số cũ (crf 19, veryfast, không chặn bitrate).
BAN_A = {"width": 1080, "height": 1920, "fps": 60}
BAN_A_NEN = ["-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "12M", "-bufsize", "24M",
             "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]

# ---------------------------------------------------------------- skill ----
DEFAULTS = {
    "name": "Mặc định",
    # smart: tự xem hết tệp trong Drive để nhận ra video review (dài nhất, có người nói), cảnh trám, hình app (macdinh.py)
    "input": {"smart": False},
    # làm sáng nhẹ gương mặt người nói (macdinh.py); amount 0–1, target = độ sáng mặt mong muốn
    "face_light": {"enabled": False, "amount": 0.5, "target": 150},
    "output": dict(BAN_A),
    "whisper": {"model": "medium", "language": "vi", "prompt": ""},
    "cut": {
        "enabled": True, "max_gap": 0.5, "pad_before": 0.12, "pad_after": 0.18, "tail": 0.7,
        "fillers": ["à", "ừ", "ờ", "ừm", "ờm", "ơ", "ưm", "ừa", "hmm", "hừm", "ầy", "uh", "um"],
    },
    "grade": {"preset": "natural", "filter": ""},
    "replace": {"tỷ": "ty", "Tỷ": "Ty", "TỶ": "TY", "tỉ": "ty", "Tỉ": "Ty"},
    "subtitles": {
        "enabled": True, "font": "Be Vietnam Pro Black", "size": 76, "color": "#FFFFFF",
        "highlight": "#FFE000", "outline": "#000000", "outline_width": 6, "y": 1440,
        "words_per_line": 4, "uppercase": False,
    },
    "emphasis": {
        "enabled": False, "font": "Be Vietnam Pro Black", "size": 120, "color": "#FFE000",
        "outline": "#000000", "y": 560, "duration": 2.0,
        "kinds": ["price", "area", "dims", "floors", "rooms", "district"],
    },
    # "ai": AI nhìn hình viết tiêu đề (aititle.py), thay cho hook; false = tắt. AI bận thì dùng hook như dưới.
    # hook_mode "auto": dòng giữa là câu hỏi tò mò tự ghép theo mẫu (hooks.py); "strong": điểm mạnh tin đăng
    "title": {
        "enabled": False, "auto": False, "lines": [], "hook": "", "hook_mode": "strong", "ai": True, "duration": 5.0,
        "until_form": False, "exact_price": False,
        "font": "Be Vietnam Pro Black", "size": 92, "color": "#FFFFFF", "accent": "#FFE000",
        "y": [460, 590, 715],
    },
    # mode "full": B-roll phủ kín khung · "card": thẻ ngang 1080x810 nằm dưới tiêu đề, nền là video chính làm mờ
    # placement "smart": rải đều trong khoảng trước form, mỗi cảnh bắt đầu đúng đầu 1 từ đang nói
    "broll": {"enabled": True, "start": 3.0, "every": 6.0, "length": 2.5, "fill_length": 3.5,
              "mode": "full", "placement": "smart", "min_gap": 0.6, "form_gap": 0.35, "max": 12,
              "skip_start": 0.3, "card": {"y": 790, "height": 810, "bg_blur": 10, "bg_dim": 0.04},
              # chuyển cảnh vào / ra cảnh trám (motion.py, gl-transitions); tên kiểu xem gl-transitions.com
              "transition": {"enabled": True, "duration": 0.3, "names": ["WhipPan", "CrossZoom", "LensPush"]}},
    "logo": {"file": "", "width": 360, "y": 1600, "opacity": 0.4},
    # Chữ tên thương hiệu mờ ngang ngực (kiểu "Từ khoá đỏ")
    "watermark": {"enabled": False, "text": "", "y": 1460, "size": 46, "opacity": 0.75, "color": "#E8232B"},
    # Kiểu "Môi Giới Duy" (moigioiduy.py). cover: khung bìa nằm ở mấy phần mười giây đầu video để app lấy làm ảnh bìa;
    # big_number: con số khổng lồ nằm sau lưng người nói; brand: tên thương hiệu trên form, bìa và chữ mờ
    "cover": {"enabled": False, "duration": 0.1},
    "big_number": {"enabled": False, "kinds": ["area", "price"], "duration": 3.0, "height": 820},
    "brand": {"name": "", "tag": "", "watermark": True, "y": 1500, "size": 72, "opacity": 0.55, "color": "#FFFFFF",
              "outline": "#3A3A3A"},
    "audio": {"denoise": True, "loudnorm": True, "music": "", "music_db": -22},
    "ending": {"fade": 0.3},
    # Phần thêm (extras.py), bật trong skill.json
    "mask": {"enabled": False, "aroll": True, "broll": True, "every": 0.5, "min_digits": 2, "pad": 0.35,
             "boxes": []},
    "price_box": {"enabled": False, "duration": 5.0, "y": 1000, "bg": "#1B2F6E", "price_color": "#F2B33A",
                  "label_color": "#FFFFFF", "unit": "Ty", "font": ""},
    "spec_card": {"enabled": False, "duration": 3.0, "y": 960, "bg": "", "title": "THÔNG SỐ",
                  "accent": "#FF7D12", "items": ["dims", "area", "floors", "rooms"], "min_items": 2, "font": ""},
    "map": {"enabled": False, "duration": 3.5, "y": 900, "size": 920, "zoom": 0,
            "city": "Thành phố Hồ Chí Minh", "pin_color": "#FF3B3B", "label_bg": "#FF7D12", "font": ""},
    # Thẻ motion kiểu bản Claude edit (mograph.py): cách mặt tiền N mét, kết cấu nhà, lô đất, giá chủ chào
    "mograph": {"enabled": False, "y": 190, "width": 940, "height": 380, "duration": 2.8, "accent": "#FFD400",
                "bg": "#2B2716", "bg_alpha": 232, "price_label": "CHỦ CHÀO",
                "kinds": ["mg_route", "mg_floors", "mg_dims", "mg_price"],
                "animate": True},   # thẻ chuyển động (motion.py, HyperFrames); False = thẻ tĩnh
    # Sửa giọng khi nói sai thông số so với tin đăng (voice.py, VieNeu-TTS nhái giọng từ chính video)
    "voice_fix": {"enabled": False, "kinds": ["price", "floors", "rooms", "width", "length", "area"],
                  "price_style": "short", "max_fixes": 5, "ref_sec": 7.8, "cover": True, "tries": 5},
    "sfx": {"enabled": False, "volume_db": -10, "max_per_10s": 3, "min_gap": 0.6, "gain": {}},
    "form": {
        "enabled": False, "trigger": ["mọi thông tin", "thông tin chi tiết", "liên hệ vinh"],
        "fallback_last": 4.0, "frame": "", "y": 900, "loai": "",
        "accent": "#FFE000", "price_color": "#FFFFFF", "loai_color": "#FF3B3B",
    },
}

GRADES = {
    "natural": "eq=contrast=1.04:saturation=1.08",
    "sang_trong": "eq=contrast=1.08:brightness=0.01:saturation=0.92:gamma=0.98,"
                  "colorbalance=rs=0.03:gs=0.0:bs=-0.03:rh=0.03:bh=-0.04,vignette=angle=PI/5",
    "mat_sang": "eq=contrast=1.05:brightness=0.035:saturation=1.12:gamma=1.05,"
                "colortemperature=temperature=8000:mix=0.8",
    "trong_treo": "eq=contrast=1.02:brightness=0.04:saturation=1.05:gamma=1.08,"
                  "colortemperature=temperature=7200:mix=0.5",
    # trong, tươi, trắng sạch, không ám xám tím (anh Duy góp ý 02/01/2027)
    "trong_sang": "curves=all='0/0 0.06/0.03 0.25/0.27 0.5/0.59 0.75/0.84 1/1',vibrance=intensity=0.32,eq=saturation=1.10,"
                  "colortemperature=temperature=6300:mix=0.35,unsharp=5:5:0.45",
    "dien_anh": "eq=contrast=1.12:saturation=0.85,colorbalance=rs=-0.04:bs=0.05:rh=0.05:bh=-0.05,"
                "vignette=angle=PI/4",
}

BUILTIN_SKILLS = {
    "sang-trong": {
        "name": "Skill mẫu – Sang trọng",
        "grade": {"preset": "sang_trong"},
        "subtitles": {"font": "Be Vietnam Pro Black", "size": 64, "highlight": "#F5C451", "words_per_line": 4},
        "emphasis": {"enabled": True, "color": "#F5C451", "size": 112},
        "broll": {"every": 6.0, "length": 2.5},
        "audio": {"denoise": True},
        "form": {"enabled": True, "accent": "#F5C451"},
        "logo": {"file": "assets/logo.png", "width": 380, "y": 1600, "opacity": 0.35},
    },
    "eva-review-nha": {
        "name": "EVA – Review nhà",
        "grade": {"preset": "mat_sang"},
        "subtitles": {"font": "Be Vietnam Pro Black", "size": 66, "highlight": "#FFE000", "y": 1440},
        "emphasis": {"enabled": True, "color": "#FFE000", "size": 124, "y": 536, "duration": 2.0},
        "title": {"enabled": True, "auto": True, "hook": "Căn này có đáng tiền?", "duration": 6.0},
        "broll": {"start": 4.0, "every": 6.0, "length": 2.4},
        "ending": {"fade": 0.3},
        "form": {"enabled": True, "frame": "assets/form-frame.png"},
        "logo": {"file": "assets/logo.png", "width": 420, "y": 1600, "opacity": 0.33},
    },
}


def deep_merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def safe_extract_zip(zip_path, dest, max_total=400 * 1024 * 1024):
    """Giải nén TOÀN BỘ skill ZIP, giữ nguyên cây thư mục (chỉ chặn đường dẫn nguy hiểm)."""
    dest = os.path.abspath(dest)
    os.makedirs(dest, exist_ok=True)
    total = 0
    found = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/").lstrip("/")
            if "__MACOSX" in name or os.path.basename(name).startswith("."):
                continue
            if os.path.isabs(name) or ".." in name.split("/"):
                continue
            total += info.file_size
            if total > max_total:
                raise ValueError("Skill ZIP quá lớn (tối đa 400MB)")
            target = os.path.normpath(os.path.join(dest, name))
            if not (target + os.sep).startswith(dest + os.sep):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            found.append(target)
    # ZIP thường bọc thêm 1 thư mục gốc -> bỏ lớp bọc cho dễ tìm tệp
    tops = [x for x in os.listdir(dest) if not x.startswith(".")]
    if len(tops) == 1 and os.path.isdir(os.path.join(dest, tops[0])):
        inner = os.path.join(dest, tops[0])
        for x in os.listdir(inner):
            shutil.move(os.path.join(inner, x), os.path.join(dest, x))
        os.rmdir(inner)
        found = [os.path.join(dest, os.path.relpath(f, inner)) if f.startswith(inner + os.sep) else f
                 for f in found]
    return found


def find_in_skill(root, *names):
    """Tìm tệp theo tên (hoặc đuôi tên) ở bất kỳ đâu trong skill đã giải nén."""
    hits = []
    for r, ds, fs in os.walk(root):
        ds[:] = [d for d in ds if not d.startswith(".")]
        for fn in fs:
            for n in names:
                if fn == n or fn.lower() == n.lower() or r.replace("\\", "/").endswith("/" + n.rstrip("/")):
                    hits.append(os.path.join(r, fn))
    hits.sort(key=lambda x: (x.count(os.sep), len(x)))
    return hits


def skill_font_dirs(root):
    """Mọi thư mục trong skill có chứa font .ttf/.otf."""
    out = []
    for r, ds, fs in os.walk(root):
        ds[:] = [d for d in ds if not d.startswith(".")]
        if any(f.lower().endswith((".ttf", ".otf")) for f in fs):
            out.append(r)
    return out


STRONG_POINTS = [
    ("mặt tiền kinh doanh", "MẶT TIỀN KINH DOANH"), ("mặt tiền", "NHÀ MẶT TIỀN"),
    ("lô đất", "LÔ ĐẤT ĐẸP"), ("đất nền", "ĐẤT NỀN"),
    ("hẻm xe hơi", "HẺM XE HƠI"), ("ô tô tránh", "HẺM Ô TÔ TRÁNH"),
    ("xe hơi ngủ trong nhà", "XE HƠI NGỦ TRONG NHÀ"),
    ("nở hậu", "NHÀ NỞ HẬU"), ("hướng", ""), ("dòng tiền", "NHÀ DÒNG TIỀN"),
    ("cho thuê", "NHÀ CHO THUÊ"), ("khu dân cư", "KHU DÂN CƯ HIỆN HỮU"),
]


def strong_point(words):
    """Điểm mạnh nhất của căn, lấy từ lời người review (dòng tiêu đề giữa)."""
    import houseinfo
    # "cách mặt tiền 30 mét" không phải nhà mặt tiền
    low = houseinfo.strip_distance(" ".join(w["w"] for w in words).lower())
    for key, label in STRONG_POINTS:
        if label and key in low:
            return label
    return ""


def prefer_sample(root, houses):
    """SKILL.md hay ghi thư mục nào là "MẪU CHUẨN" -> ưu tiên house.json của thư mục đó."""
    mds = [m for m in find_in_skill(root, "SKILL.md") if os.path.basename(m).lower() == "skill.md"]
    for md in mds:
        try:
            with open(md, encoding="utf-8") as f:
                txt = f.read()
        except Exception:  # noqa: BLE001
            continue
        for m in re.finditer(r"`?([\w.\-]+)/`?[^\n]{0,40}M\u1eaaU CHU\u1ea8N", txt, re.IGNORECASE):
            folder = m.group(1)
            hit = [h for h in houses if os.path.basename(os.path.dirname(h)) == folder]
            if hit:
                return hit + [h for h in houses if h not in hit]
    return houses


def cfg_from_house(root, house_path, display_name, log=None):
    """Skill đóng gói kiểu bộ công cụ EVA (vv/vv.py + house.json mẫu):
    đọc house.json mẫu để biết PHONG CÁCH edit, rồi dịch sang cài đặt của máy edit web."""
    with open(house_path, encoding="utf-8") as f:
        h = json.load(f)
    cfg = {"name": display_name}
    if isinstance(h.get("grade"), str) and h["grade"].strip():
        cfg["grade"] = {"preset": "", "filter": h["grade"].strip()}
    else:
        cfg["grade"] = {"preset": "mat_sang"}
    off = h.get("caps_off") or []
    no_caps = any(float(a) <= 0.01 and float(b) >= 90 for a, b in off)
    cfg["subtitles"] = {"enabled": not no_caps}
    cfg["emphasis"] = {"enabled": bool(h.get("emph"))}
    cfg["broll"] = {"enabled": bool(h.get("broll"))}
    titles = h.get("titles") or []
    if titles or h.get("spec"):
        ys = [int(t[3]) for t in titles if len(t) > 3] or [460, 590, 715]
        cfg["title"] = {"enabled": True, "auto": True, "y": ys,
                        "until_form": bool(h.get("title_end")), "exact_price": True, "hook": ""}
    cfg["form"] = {"enabled": True}
    frame = find_in_skill(root, "khung-form-tach-nen.png")
    if frame:
        cfg["form"]["frame"] = frame[0]
    wm = h.get("watermark") or {}
    if wm.get("file"):
        lg = find_in_skill(root, os.path.basename(wm["file"]))
        if lg:
            cfg["logo"] = {"file": lg[0], "width": int(wm.get("w", 420)),
                           "opacity": float(wm.get("opacity", 0.4)), "y": 1600}
    if h.get("tail"):
        cfg["cut"] = {"tail": float(h["tail"])}
    cfg["audio"] = {"music": ""}
    if "blur" in h:
        cfg["mask"] = {"enabled": True}
    # SFX của mẫu: tiếng lúc mở đầu -> "title", tiếng ở / ngay sau form -> "form" (giữ độ trễ)
    ft = float((h.get("form") or {}).get("t") or 0)
    sc = {}
    for item in h.get("sfx") or []:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        t, name = float(item[0]), str(item[1])
        trim = float(item[2]) if len(item) > 2 and item[2] else 0
        hit = find_in_skill(root, name + ".mp3") or find_in_skill(root, name + ".wav")
        if not hit:
            continue
        ent = {"file": hit[0]}
        if trim:
            ent["trim"] = trim
        if t <= 1.0:
            sc.setdefault("title", []).append(ent)
        elif ft and -0.05 <= t - ft < 3.0:
            if t - ft > 0.05:
                ent["delay"] = round(t - ft, 2)
            sc.setdefault("form", []).append(ent)
    if sc:
        gains = {}
        gj = find_in_skill(root, "sfxgain.json")
        if gj:
            try:
                with open(gj[0], encoding="utf-8") as f:
                    gains = (json.load(f) or {}).get("gain") or {}
            except Exception:  # noqa: BLE001
                gains = {}
        cfg["sfx"] = dict(sc, enabled=True, gain=gains, volume_db=-10)
    if log:
        log(f"Skill kiểu EVA: học phong cách từ {os.path.relpath(house_path, root)} "
            f"({'không phụ đề' if no_caps else 'có phụ đề'}, "
            f"{'không chữ nhấn' if not cfg['emphasis']['enabled'] else 'có chữ nhấn'}, "
            f"{'tiêu đề xuyên suốt' if cfg.get('title', {}).get('until_form') else 'tiêu đề mở đầu'})")
    return cfg


def load_skill_zip(zip_path, dest, display_name, log=None):
    """Đọc skill trong ZIP: ưu tiên skill.json; không có thì học phong cách từ house.json
    của bộ công cụ EVA. Mọi tệp trong ZIP đều được giữ (font, logo, khung form, nhạc...)."""
    dest = os.path.abspath(dest)
    safe_extract_zip(zip_path, dest)
    cfg, note = {}, ""
    sjs = find_in_skill(dest, "skill.json")
    if sjs:
        with open(sjs[0], encoding="utf-8") as f:
            cfg = json.load(f)
    else:
        houses = [h for h in find_in_skill(dest, "house.json") if os.path.basename(h) == "house.json"]
        houses = prefer_sample(dest, houses)
        if houses:
            try:
                cfg = cfg_from_house(dest, houses[0], display_name, log)
            except Exception as e:  # noqa: BLE001
                note = f"không đọc được house.json ({e}), dùng cài đặt mặc định"
        else:
            note = "không có skill.json, dùng cài đặt mặc định"
    cfg.setdefault("name", display_name)
    for sect, key in (("logo", "file"), ("audio", "music"), ("form", "frame")):
        val = (cfg.get(sect) or {}).get(key)
        if val and not os.path.exists(val):
            hits = find_in_skill(dest, os.path.basename(val))
            cfg[sect][key] = hits[0] if hits else ""
    cfg["_fonts_dir"] = dest
    cfg["_skill_dir"] = dest
    cfg["_fonts_dirs_extra"] = skill_font_dirs(dest)
    return cfg, note


def combine_skills(skill_cfgs):
    cfg = copy.deepcopy(DEFAULTS)
    fonts = [FONTS_DIR]
    skill_dirs = []
    names = []
    for s in skill_cfgs:
        if s.get("_fonts_dir"):
            fonts.append(s["_fonts_dir"])
        fonts.extend(s.get("_fonts_dirs_extra") or [])
        if s.get("_skill_dir"):
            skill_dirs.append(s["_skill_dir"])
        names.append(s.get("name", "?"))
        cfg = deep_merge(cfg, {k: v for k, v in s.items() if not k.startswith("_")})
    cfg["name"] = " + ".join(names) if names else DEFAULTS["name"]
    cfg["_fonts_dirs"] = fonts
    cfg["_skill_dirs"] = skill_dirs + [HERE]
    return cfg


# --------------------------------------------------------------- helpers ----
def run(cmd, log=None, timeout=None):
    if log:
        log("$ " + " ".join(cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        tail = (p.stderr or "")[-1500:]
        raise RuntimeError(f"Lệnh {cmd[0]} lỗi:\n{tail}")
    return p.stdout


def run_ffmpeg_progress(cmd, total_sec, on_pct, log=None):
    cmd = cmd[:1] + ["-progress", "pipe:1", "-nostats"] + cmd[1:]
    if log:
        log("$ ffmpeg ... (xuất video)")
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    import threading
    err_lines = []

    def read_err():
        for line in p.stderr:
            err_lines.append(line)
            if len(err_lines) > 200:
                err_lines.pop(0)
    t = threading.Thread(target=read_err, daemon=True)
    t.start()
    for line in p.stdout:
        if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
            try:
                us = int(line.split("=")[1])
                on_pct(min(99.0, us / 1e6 / max(total_sec, 0.1) * 100))
            except ValueError:
                pass
    p.wait()
    t.join(timeout=2)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg lỗi khi xuất:\n" + "".join(err_lines[-25:]))


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    d = json.loads(out)
    info = {"duration": float(d.get("format", {}).get("duration") or 0), "video": None, "audio": False}
    for s in d.get("streams", []):
        if s.get("codec_type") == "video" and not info["video"]:
            if (s.get("disposition") or {}).get("attached_pic"):
                continue
            w, h = int(s.get("width") or 0), int(s.get("height") or 0)
            rot = 0
            for sd in s.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(float(sd["rotation"]))
            if "rotate" in (s.get("tags") or {}):
                rot = int(s["tags"]["rotate"])
            if abs(rot) % 180 == 90:
                w, h = h, w
            info["video"] = {"w": w, "h": h, "transfer": s.get("color_transfer", ""),
                             "dur": float(s.get("duration") or 0)}
        elif s.get("codec_type") == "audio":
            info["audio"] = True
    return info


_ZSCALE = None


def has_zscale():
    global _ZSCALE
    if _ZSCALE is None:
        try:
            _ZSCALE = "zscale" in run(["ffmpeg", "-hide_banner", "-filters"])
        except Exception:
            _ZSCALE = False
    return _ZSCALE


def sdr_filter(vinfo):
    """Video iPhone HDR (HLG/PQ) -> SDR bt709 để màu không bị bệt."""
    if vinfo and vinfo.get("transfer") in ("arib-std-b67", "smpte2084") and has_zscale():
        return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
    return ""


def fit_filter(inp, out, vinfo, W, H, fps, is_image=False):
    """Đưa 1 nguồn về khung dọc W x H: dọc thì cắt đầy khung, ngang thì nền mờ."""
    w, h = (vinfo or {}).get("w", W), (vinfo or {}).get("h", H)
    pre = sdr_filter(vinfo)
    if h and w / h <= 0.75:
        return (f"[{inp}]{pre}scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,fps={fps},format=yuv420p[{out}]")
    return (f"[{inp}]{pre}split[{out}s1][{out}s2];"
            f"[{out}s1]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},"
            f"boxblur=10:2,eq=brightness=-0.08,scale={W}:{H}[{out}bg];"
            f"[{out}s2]scale={W}:-2[{out}fg];"
            f"[{out}bg][{out}fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps},format=yuv420p[{out}]")


def image_filter(inp, out, path, W, H, fps, L):
    """Ảnh: đặt vừa khung (ảnh ngang có nền mờ) rồi zoom nhẹ 1.00 -> 1.08."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            w, h = im.size
    except Exception:
        w, h = W, H
    frames = max(1, int(L * fps))
    return (fit_filter(inp, out + "f", {"w": w, "h": h}, W, H, fps) + ";"
            f"[{out}f]scale={W * 2}:{H * 2},zoompan=z='1+0.08*on/{frames}':d=1:s={W}x{H}:fps={fps},"
            f"trim=duration={L:.2f},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[{out}]")


def card_geom(cfg):
    """(x, y, w, h) của thẻ B-roll khi broll.mode = "card", không thì None."""
    bl = cfg.get("broll") or {}
    if bl.get("mode") != "card":
        return None
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    c = bl.get("card") or {}
    ch = int(c.get("height", round(W * 3 / 4))) // 2 * 2
    cy = int(c.get("y", 790))
    return 0, max(0, min(H - ch, cy)), W, ch


def cover_filter(inp, out, vinfo, CW, CH, fps):
    """Đưa nguồn về đúng khung CW x CH (cắt đầy khung, không viền)."""
    pre = sdr_filter(vinfo)
    return (f"[{inp}]{pre}scale={CW}:{CH}:force_original_aspect_ratio=increase,"
            f"crop={CW}:{CH},setsar=1,fps={fps},format=yuv420p[{out}]")


def card_image_filter(inp, out, CW, CH, fps, L):
    frames = max(1, int(L * fps))
    return (cover_filter(inp, out + "f", None, CW, CH, fps) + ";"
            f"[{out}f]scale={CW * 2}:{CH * 2},zoompan=z='1+0.06*on/{frames}':d=1:s={CW}x{CH}:fps={fps},"
            f"trim=duration={L:.2f},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[{out}]")


def broll_source(j, o, inp, out, cfg, W, H, FPS):
    """(input ffmpeg, bộ lọc) đưa cảnh trám o về đúng khung (toàn khung hoặc thẻ), chưa đặt giờ."""
    f, fi, _, L, off = o
    cg = card_geom(cfg)
    if fi["kind"] == "image":
        return (["-loop", "1", "-t", f"{L:.2f}", "-i", f],
                card_image_filter(inp, out, cg[2], cg[3], FPS, L) if cg else image_filter(inp, out, f, W, H, FPS, L))
    off = off % max(0.01, fi["duration"] - L) if fi["duration"] > L else 0
    return (["-ss", f"{off:.2f}", "-t", f"{L:.2f}", "-i", f],
            cover_filter(inp, f"p{j}", fi["video"], cg[2], cg[3], FPS) + f";[p{j}]trim=duration={L:.2f}[{out}]" if cg
            else fit_filter(inp, f"p{j}", fi["video"], W, H, FPS) + f";[p{j}]trim=duration={L:.2f}[{out}]")


def card_bg_filter(inp, out, cfg, W, H):
    """Nền khi hiện thẻ B-roll: chính video người nói, làm mờ + tối nhẹ."""
    cd = cfg["broll"].get("card") or {}
    bb = max(1, int(cd.get("bg_blur", 10)))
    dim = float(cd.get("bg_dim", 0.04))
    return (f"[{inp}]scale={W // 4}:{H // 4},boxblur={bb}:2,"
            f"eq=brightness={-dim:.3f},scale={W}:{H},setsar=1[{out}]")


def plan_broll(words, new_dur, form_t, fillers, bl, log=print, force=None):
    """Chọn chỗ chèn B-roll cho hợp lý:
    - chỉ trong khoảng [start, lúc form hiện - form_gap] (không đè form / câu kết)
    - rải đều, giữa 2 cảnh luôn thấy lại người nói ít nhất min_gap giây
    - mỗi cảnh bắt đầu đúng đầu 1 từ (cắt theo nhịp nói, không cắt giữa chữ)
    - lần lượt từng tệp trong Source, dùng lại tệp thì lấy đoạn khác của tệp đó.
    Trả về [(file, info, t0, L, offset)]."""
    if not fillers:
        return []
    L0 = float(bl.get("length", 2.0))
    start = float(bl.get("start", 1.5))
    end = (form_t if form_t is not None else new_dur - 1.0) - float(bl.get("form_gap", 0.35))
    end = min(end, new_dur - 0.6)
    gap = float(bl.get("min_gap", 0.6))
    spacing = max(L0 + gap, float(bl.get("every", 0) or 0))
    if end - start < L0 * 0.75:
        n = 0
    else:
        n = 1 + int(max(0.0, end - start - L0) // spacing + 1e-6)
        n = max(1, min(n, int(bl.get("max", 12))))
    step = (end - start - L0) / (n - 1) if n > 1 else 0.0
    # chỗ ngừng nói (giữa 2 từ cách nhau >= 0.12s): cắt vào / ra B-roll ở đây cho êm như video mẫu
    ws = sorted(words, key=lambda w: w["s"])
    pauses = [(a["e"] + b["s"]) / 2 for a, b in zip(ws, ws[1:]) if b["s"] - a["e"] >= 0.12]
    onsets = [w["s"] for w in ws]
    Lmin, Lmax = max(1.2, L0 * 0.75), L0 * 1.3

    def near(pts, t, lo, hi, win):
        c = [p for p in pts if lo <= p <= hi and abs(p - t) <= win]
        return min(c, key=lambda p: abs(p - t)) if c else None

    out, prev_end, used = [], -1e9, {}
    # chỗ bắt buộc phủ B-roll (vd che miệng chỗ đã sửa giọng): đặt trước, cảnh khác né ra
    forced = []
    for k, (a, b) in enumerate(force or []):
        a, b = max(0.0, a - 0.25), min(new_dur, b + 0.25)
        if b - a < 0.8:
            b = min(new_dur, a + 0.8)
        forced.append((a, b))
    for k, (a, b) in enumerate(forced):
        f, fi = fillers[(n + k) % len(fillers)]
        rnd = used.get(f, 0)
        used[f] = rnd + 1
        L = b - a
        off = 0.0
        if fi["kind"] == "video":
            dur = fi.get("duration") or 0.0
            room = dur - L - float(bl.get("skip_start", 0.3))
            off = float(bl.get("skip_start", 0.3)) + (rnd * L) % room if room > 0 else max(0.0, dur - L)
        out.append((f, fi, round(a, 3), round(L, 3), round(off, 3)))
    for k in range(n):
        t = start + k * step
        lo = max(prev_end + gap, start - 0.3)
        if any(t < b + gap and t + L0 > a - gap for a, b in forced):
            continue
        t = (near(pauses, t, lo, end - Lmin, 0.5) or near(onsets, t, lo, end - Lmin, 0.4) or max(t, lo))
        te = near(pauses, t + L0, t + Lmin, min(end, t + Lmax), 0.6) or min(end, t + L0)
        L = te - t
        f, fi = fillers[k % len(fillers)]
        if fi["kind"] == "image":
            L = min(L, float(bl.get("image_length", L0)))
        elif fi.get("duration", 0) and fi["duration"] < L:
            L = max(1.0, fi["duration"])
        if L < 0.8:
            break
        if any(t < b + gap and t + L > a - gap for a, b in forced):
            continue
        rnd = used.get(f, 0)
        used[f] = rnd + 1
        off = 0.0
        if fi["kind"] == "video":
            dur = fi.get("duration") or 0.0
            skip = float(bl.get("skip_start", 0.3))
            room = dur - L - skip
            off = skip + (rnd * L) % room if room > 0 else max(0.0, dur - L)
        out.append((f, fi, round(t, 3), round(L, 3), round(off, 3)))
        prev_end = t + L
    out.sort(key=lambda o: o[2])
    return out


def strip_accents(s):
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# ------------------------------------------------------------ download ----
def _natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", strip_accents(s))]


def _folders(rel):
    return [strip_accents(x) for x in rel.replace("\\", "/").split("/")[:-1]]


def plan_eva_folder(rels, log):
    """Cấu trúc thư mục căn kiểu EVA:
    <căn>/Video review/*.mov  -> lấy 1 video (tên nhỏ nhất = quay sớm nhất)
    <căn>/Source/*            -> cảnh trám (video + ảnh)
    <căn>/Video gốc/          -> không đụng tới
    <căn>/IMG_xxxx.PNG        -> ảnh tin đăng, không dùng làm cảnh trám
    Trả về (voice_rel, filler_rels) hoặc None nếu không phải cấu trúc này."""
    media = [r for r in rels if os.path.splitext(r)[1].lower() in VIDEO_EXT | AUDIO_EXT | IMAGE_EXT]
    skip = _skip_rel
    media = [r for r in media if not skip(r)]
    review = [r for r in media if any("review" in f for f in _folders(r))
              and os.path.splitext(r)[1].lower() in VIDEO_EXT | AUDIO_EXT]
    if not review:
        return None
    review.sort(key=_natkey)
    voice = review[0]
    fill = [r for r in media if r not in review
            and any(any(w in f for w in FILLER_WORDS) for f in _folders(r))]
    fill.sort(key=_natkey)
    # Thông tin căn: ảnh tin đăng (IMG_xxxx.PNG ở gốc thư mục căn) + tệp chữ .txt/.md
    info = [r for r in rels if r not in review and r not in fill and not skip(r)
            and (os.path.splitext(r)[1].lower() in (".txt", ".md")
                 or (os.path.splitext(r)[1].lower() in IMAGE_EXT and not _folders(r)))]
    info.sort(key=_natkey)
    log(f"Cấu trúc EVA: {len(review)} video review, lấy video đầu tiên '{os.path.basename(voice)}'"
        + (f" (còn {len(review) - 1} video chờ lần sau)" if len(review) > 1 else "")
        + f" · {len(fill)} cảnh trám trong Source"
        + (f" · {len(info)} tệp thông tin căn" if info else ""))
    return voice, fill, info


def _skip_rel(rel):
    """Thư mục không đụng tới: video gốc chưa cắt, bản đã edit."""
    return any("video goc" in f or f in ("goc", "da edit", "thanh pham") for f in _folders(rel))


LISTING_WORDS = ["gia", "ty", "trieu", "m2", "phuong", "quan", "duong", "hem", "ngang", "dai", "dien tich",
                 "phong ngu", "wc", "tang", "lau", "so hong", "shr", "lien he", "chi tiet", "mo ta", "ban nha"]


def looks_like_listing(path, log=None):
    """Ảnh này là ảnh chụp màn hình tin đăng (đầy chữ, có SĐT) chứ không phải ảnh nhà?
    Ảnh tin đăng thì đọc lấy thông tin căn và KHÔNG được chèn vào video làm cảnh trám."""
    name = strip_accents(os.path.basename(path))
    if any(w in name for w in ("screenshot", "screen shot", "chup man hinh", "tin dang", "thong tin")):
        return True
    try:
        from PIL import Image
        if path.lower().endswith((".heic", ".heif")):
            import pillow_heif
            pillow_heif.register_heif_opener()
        im = Image.open(path)
        exif = im.getexif()
        if exif.get(271) and exif.get(272):   # ảnh camera gốc (có hãng + đời máy) -> ảnh nhà thật
            return False
        im = im.convert("L")
        if im.width > 1000:
            im = im.resize((1000, round(im.height * 1000 / im.width)))
        tmp = path + ".probe.png"
        im.save(tmp)
        r = subprocess.run(["tesseract", tmp, "-", "-l", "eng"], capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, OMP_THREAD_LIMIT="1"))
        os.remove(tmp)
    except Exception as e:  # noqa: BLE001
        if log:
            log(f"Không kiểm tra được ảnh {os.path.basename(path)} ({e})")
        return False
    text = strip_accents(r.stdout)
    words = re.findall(r"[a-z0-9]{3,}", text)
    keys = sum(1 for w in LISTING_WORDS if re.search(r"\b" + w + r"\b", text))
    return len(words) >= 40 or (len(words) >= 15 and keys >= 3)


def split_info_files(paths, log):
    """Thư mục để chung (không theo cấu trúc EVA): tách ảnh tin đăng + tệp chữ ra khỏi cảnh trám."""
    info = []
    for p in paths:
        ext = os.path.splitext(p)[1].lower()
        if ext in (".txt", ".md") or (ext in IMAGE_EXT and looks_like_listing(p, log)):
            info.append(p)
    return info


def gdown_call(fn, **kw):
    """Gọi hàm gdown, bỏ các tham số mà bản gdown đang cài không còn nhận
    (vd. gdown 6.x bỏ `remaining_ok`, `fuzzy`: không giới hạn 50 tệp và tự hiểu link)."""
    import inspect
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return fn(**kw)
    if not any(p.kind == p.VAR_KEYWORD for p in params.values()):
        kw = {k: v for k, v in kw.items() if k in params}
    return fn(**kw)


DRIVE_WAITS = (5, 15, 40)   # giây chờ trước mỗi lần tải lại khi Google Drive từ chối tạm thời


def _drive_direct(file_id, path):
    """Đường tải thứ hai: máy chủ tải thẳng của Google (gdown đi qua trang drive.google.com)."""
    import urllib.request
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    part = path + ".part"
    try:
        with urllib.request.urlopen(url, timeout=120) as r:
            if r.headers.get("Content-Type", "").startswith("text/html"):
                raise RuntimeError("Google trả về trang báo lỗi thay vì tệp")
            size = r.headers.get("Content-Length")
            with open(part, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        if size and os.path.getsize(part) != int(size):
            raise RuntimeError("tệp tải về bị thiếu")
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return path


def fetch_drive_file(file_id, path, log, waits=DRIVE_WAITS):
    """Tải 1 tệp Drive. Google hay từ chối tạm thời dù quyền đúng, nên lỗi thì chờ rồi thử lại,
    xen kẽ 2 đường tải. Trả về True nếu tải được."""
    import time
    import gdown
    name = os.path.basename(path)
    for n in range(len(waits) + 1):
        if n:
            time.sleep(waits[n - 1])
        try:
            if n % 2:
                _drive_direct(file_id, path)
            else:
                gdown_call(gdown.download, id=file_id, output=path, quiet=True, use_cookies=False)
            if os.path.exists(path) and os.path.getsize(path) > 0:
                if n:
                    log(f"Tải lại được '{name}' ở lần {n + 1}")
                return True
            why = "không có tệp"
        except Exception as e:  # noqa: BLE001
            why = " ".join(str(e).split())[:160]
        log(f"Chưa tải được '{name}' (lần {n + 1}/{len(waits) + 1}): {why}")
    return False


def drive_title(url):
    """Tên thư mục Drive; "" nếu không lấy được (không có cũng không sao)."""
    m = re.search(r"/folders/([\w-]{10,})", url or "")
    if not m:
        return ""
    try:
        import html
        import urllib.request
        with urllib.request.urlopen(f"https://drive.google.com/embeddedfolderview?id={m.group(1)}", timeout=20) as r:
            t = re.search(r"<title>([^<]*)</title>", r.read(400000).decode("utf-8", "ignore"))
        return html.unescape(t.group(1)) if t else ""
    except Exception:  # noqa: BLE001
        return ""


def download_drive(url, dest, log, smart=False):
    """Tải từ Drive. Trả về (danh sách tệp, voice hoặc None, danh sách cảnh trám hoặc None)."""
    import gdown
    os.makedirs(dest, exist_ok=True)
    if "/folders/" not in url:
        out = gdown_call(gdown.download, url=url, output=dest + "/", quiet=True, fuzzy=True, use_cookies=False)
        if not out:
            raise RuntimeError("Không tải được tệp. Kiểm tra quyền 'Bất kỳ ai có đường liên kết'.")
        return [out], None, None
    if smart:
        import macdinh
    listing = gdown_call(gdown.download_folder, url=url, output=dest, quiet=True, remaining_ok=True,
                                    use_cookies=False, skip_download=True)
    if not listing:
        raise RuntimeError("Không đọc được thư mục. Kiểm tra quyền 'Bất kỳ ai có đường liên kết'.")
    items = {os.path.relpath(it.local_path, dest): it for it in listing}
    plan = None if smart else plan_eva_folder(list(items), log)
    if smart:
        want = macdinh.wanted(items, log)
        if not want:
            raise RuntimeError("Thư mục Drive không có video / ảnh nào.")
    elif plan:
        want = [plan[0]] + plan[1] + plan[2]
    else:
        # thư mục để chung: tải video/ảnh/tệp chữ, bỏ thư mục "Video gốc"/"Đã edit"
        want = [r for r in items if not _skip_rel(r)
                and os.path.splitext(r)[1].lower() in VIDEO_EXT | AUDIO_EXT | IMAGE_EXT | {".txt", ".md"}]
        want.sort(key=_natkey)
        if not want:
            raise RuntimeError("Thư mục Drive không có video / ảnh nào.")
        log(f"Thư mục để chung (không có thư mục 'Video review'): tải {len(want)} tệp, tự chọn video review")
    got, missed = [], []
    # Chỉ cảnh trám trong Source được phép thiếu. Video review và tin đăng (giá, diện tích) thì bắt buộc.
    optional = set(plan[1]) if plan else set()
    for rel in want:
        it = items[rel]
        os.makedirs(os.path.dirname(it.local_path), exist_ok=True)
        # đã có tệp hỏng hẳn thì các tệp sau chờ ngắn hơn, khỏi kéo dài cả lượt
        if fetch_drive_file(it.id, it.local_path, log, DRIVE_WAITS[:1] if missed else DRIVE_WAITS):
            got.append(it.local_path)
            continue
        missed.append(rel)
        if rel not in optional or len(missed) == len(optional):
            raise RuntimeError(f"Google Drive chưa cho tải tệp '{os.path.basename(rel)}' (máy đã thử nhiều lần). "
                               "Bạn đợi vài phút rồi bấm edit lại nha. Nếu vẫn lỗi, kiểm tra thư mục Drive đã mở "
                               "quyền 'Bất kỳ ai có đường liên kết' chưa.")
    if missed:
        plan = (plan[0], [r for r in plan[1] if r not in missed], plan[2])
        log(f"Bỏ qua {len(missed)} cảnh trám không tải được: " + ", ".join(os.path.basename(r) for r in missed))
    log(f"Đã tải {len(got)} tệp từ Drive")
    if smart:
        return (got,) + macdinh.sort_files(dest, got, log)
    if plan:
        return (got, os.path.join(dest, plan[0]), [os.path.join(dest, r) for r in plan[1]],
                [os.path.join(dest, r) for r in plan[2]])
    info = split_info_files(got, log)
    if info:
        log(f"Ảnh tin đăng / tệp thông tin căn (không chèn vào video): "
            + ", ".join(os.path.basename(p) for p in info))
    return got, None, None, info


def heic_to_jpg(path, log):
    """Ảnh iPhone .HEIC -> .jpg để ffmpeg đọc được."""
    try:
        import pillow_heif
        from PIL import Image
        pillow_heif.register_heif_opener()
        out = os.path.splitext(path)[0] + ".jpg"
        with Image.open(path) as im:
            im.convert("RGB").save(out, quality=95)
        return out
    except Exception as e:  # noqa
        log(f"Bỏ qua ảnh HEIC không đọc được: {os.path.basename(path)} ({e})")
        return None


def mean_volume(path, secs=60):
    """Độ to trung bình (dB) của tiếng trong clip. Người cầm máy nói gần mic: ~-12..-22 dB;
    cảnh quay im lặng / tiếng xe xa: dưới -30 dB."""
    try:
        r = subprocess.run(["ffmpeg", "-nostats", "-t", str(secs), "-i", path, "-vn", "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=120)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        return float(m.group(1)) if m else -99.0
    except Exception:  # noqa: BLE001
        return -99.0


def review_takes(cands, infos, min_sec=25.0, min_db=-30.0):
    """Clip nào là video review (dài, có người nói to rõ) trong thư mục để chung."""
    return [f for f in cands if infos[f]["kind"] == "video" and infos[f]["duration"] >= min_sec
            and mean_volume(f) >= min_db]


def classify(files, log, voice_hint=None, filler_hint=None):
    media = []
    for f in sorted(files):
        ext = os.path.splitext(f)[1].lower()
        if ext in VIDEO_EXT or ext in AUDIO_EXT or ext in IMAGE_EXT:
            media.append(f)
    if not media:
        raise RuntimeError("Thư mục không có video / âm thanh / ảnh nào.")
    infos = {}
    for f in media:
        ext = os.path.splitext(f)[1].lower()
        if ext in IMAGE_EXT:
            if ext in (".heic", ".heif"):
                f = heic_to_jpg(f, log)
                if not f:
                    continue
            infos[f] = {"kind": "image"}
            continue
        try:
            pi = probe(f)
        except Exception:
            log(f"Bỏ qua tệp không đọc được: {os.path.basename(f)}")
            continue
        pi["kind"] = "video" if pi["video"] else ("audio" if pi["audio"] else "bad")
        infos[f] = pi

    def score(f):
        key = strip_accents(os.path.relpath(f))
        return any(w in key for w in VOICE_WORDS), any(w in key for w in FILLER_WORDS)

    cands = [f for f, i in infos.items() if i["kind"] in ("audio", "video") and i.get("audio")]
    if not cands:
        raise RuntimeError("Không tìm thấy voice gốc (tệp có tiếng nói).")
    if voice_hint and voice_hint in infos:
        hint = [os.path.splitext(f)[0] + ".jpg" if f.lower().endswith((".heic", ".heif")) else f
                for f in (filler_hint or [])]
        fl = [(f, dict(infos[f], name=os.path.basename(f))) for f in hint if f in infos and infos[f]["kind"] in ("video", "image")]
        log(f"Voice gốc: {os.path.basename(voice_hint)} ({infos[voice_hint]['duration']:.0f}s) · Cảnh trám: {len(fl)} tệp")
        return voice_hint, infos[voice_hint], fl
    named = [f for f in cands if score(f)[0] and not score(f)[1]]
    audios = [f for f in cands if infos[f]["kind"] == "audio"]
    takes = [] if (named or audios) else review_takes(cands, infos)
    if takes:
        # thư mục để chung: nhiều clip dài có người nói = các video review -> lấy video đầu tiên
        # (giống cấu trúc EVA), các video review còn lại KHÔNG làm cảnh trám (lộ người nói, lệch khẩu hình)
        takes.sort(key=lambda f: _natkey(os.path.basename(f)))
        voice = takes[0]
        fillers = [f for f, i in infos.items() if f not in takes and i["kind"] in ("video", "image")]
        log(f"Voice gốc: {os.path.basename(voice)} ({infos[voice]['duration']:.0f}s), video review đầu tiên"
            + (f" (còn {len(takes) - 1} video review khác chờ lần sau, không dùng làm cảnh trám: "
               + ", ".join(os.path.basename(f) for f in takes[1:]) + ")" if len(takes) > 1 else "")
            + f" · Cảnh trám: {len(fillers)} tệp")
        return voice, infos[voice], [(f, infos[f]) for f in fillers]
    pool = named or audios or cands
    voice = max(pool, key=lambda f: infos[f]["duration"])
    fillers = [f for f, i in infos.items() if f != voice and i["kind"] in ("video", "image")]
    log(f"Voice gốc: {os.path.basename(voice)} ({infos[voice]['duration']:.0f}s) · "
        f"Cảnh trám: {len(fillers)} tệp")
    return voice, infos[voice], [(f, infos[f]) for f in fillers]


# ------------------------------------------------------------ whisper ----
_MODELS = {}


def transcribe(wav, cfg, log):
    from faster_whisper import WhisperModel
    name = cfg["whisper"].get("model", "medium")
    if name not in _MODELS:
        log(f"Nạp mô hình Whisper '{name}'...")
        _MODELS.clear()
        _MODELS[name] = WhisperModel(name, device="cpu", compute_type="int8",
                                     cpu_threads=max(1, os.cpu_count() or 2))
    model = _MODELS[name]
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(
        audio, language=cfg["whisper"].get("language", "vi"), word_timestamps=True,
        initial_prompt=cfg["whisper"].get("prompt") or None, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300}, beam_size=5)
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append({"w": t, "s": float(w.start), "e": float(w.end), "p": round(float(w.probability), 2)})
    log(f"Whisper nghe được {len(words)} từ")
    return words


def norm_word(w):
    return re.sub(r"[^\wÀ-ỹ]", "", w.lower())


def plan_cuts(words, total, cfg, log, snap=None):
    c = cfg["cut"]
    fillers = {norm_word(x) for x in c.get("fillers", [])}
    kept = [w for w in words if norm_word(w["w"]) not in fillers]
    dropped = len(words) - len(kept)
    # nói vấp rồi nói lại, chữ bị kéo dài vì dính "ờ..." (speechfix.py): bỏ đi khi cắt
    remove = []
    if c.get("enabled", True):
        import speechfix
        if c.get("retakes", True):
            rt = speechfix.find_retakes(kept, stutter=bool(c.get("stutter")))
            if c.get("stutter"):
                in_rt = {k for _, _, i0, i1 in rt for k in range(i0, i1)}
                rt = sorted(rt + [x for x in speechfix.say_again(kept) if not in_rt & set(range(x[2], x[3]))])
            if rt:
                drop_idx = set()
                for t0, t1, i0, i1 in rt:
                    drop_idx.update(range(i0, i1))
                    remove.append((t0 - 0.02, t1 - 0.06))
                log("Cắt chỗ nói lại: " + ", ".join(
                    " ".join(w["w"] for w in kept[i0:i1]) for _, _, i0, i1 in rt))
                kept = [w for k, w in enumerate(kept) if k not in drop_idx]
        for key, fn, name in (("restarts", speechfix.again, "đoạn nói hỏng, nói lại từ đầu"), ("repeats", speechfix.repeats, "câu nói lặp"), ("restarts", speechfix.restarts, "câu nói hỏng / trùng ý"), ("tails", speechfix.tails, "câu đệm lặp")):
            hit = (fn(kept, log=log) if fn is speechfix.again else fn(kept)) if c.get(key, key == "repeats" and c.get("restarts")) else []
            if hit:
                log(f"Cắt {name}: " + " | ".join(" ".join(w["w"] for w in kept[i0:i1]) for _, _, i0, i1 in hit))
                near = snap or (lambda t: t)
                remove += [(near(t0), near(t1) if key == "tails" else near(t1 - 0.03)) for t0, t1, _, _ in hit]
                gone = {k for _, _, i0, i1 in hit for k in range(i0, i1)}
                for _, _, i0, _ in hit if key != "restarts" else []:      # câu mất phần đuôi vẫn có dấu chấm để ngắt phụ đề
                    if i0 and not re.search(r"[.,!?…]$", kept[i0 - 1]["w"]):
                        kept[i0 - 1] = dict(kept[i0 - 1], w=kept[i0 - 1]["w"] + ".")
                kept = [w for k, w in enumerate(kept) if k not in gone]
                if key == "restarts":                                  # bỏ câu giữa xong có thể lòi ra 2 cụm y hệt đứng cạnh nhau
                    rt = speechfix.find_retakes(kept)
                    remove += [(near(t0), near(t1 - 0.03)) for t0, t1, _, _ in rt]
                    gone = {k for _, _, i0, i1 in rt for k in range(i0, i1)}
                    kept = [w for k, w in enumerate(kept) if k not in gone]
        if c.get("stretch", True):
            st = speechfix.stretched(kept, float(c.get("max_syllable", 0.62)))
            remove += st
            if st:
                log(f"Cắt {len(st)} chỗ ngân / ngập ngừng dính vào chữ")
        remove += [tuple(x) for x in c.get("_quiet") or []]
    if not kept:
        log("Không nghe được lời nói, giữ nguyên âm thanh")
        return [(0.0, total)], [], total
    if not c.get("enabled", True):
        segs = [(0.0, total)]
    else:
        groups = [[kept[0]]]
        for w in kept[1:]:
            if w["s"] - groups[-1][-1]["e"] > c["max_gap"]:
                groups.append([w])
            else:
                groups[-1].append(w)
        segs = []
        for i, g in enumerate(groups):
            s = max(0.0, g[0]["s"] - c["pad_before"])
            e = g[-1]["e"] + (c["tail"] if i == len(groups) - 1 else c["pad_after"])
            e = min(total, e)
            if segs and s <= segs[-1][1]:
                segs[-1] = (segs[-1][0], e)
            else:
                segs.append((s, e))
        for r0, r1 in sorted(remove):
            if r1 - r0 < 0.08:
                continue
            nxt = []
            for s0, e0 in segs:
                if r1 <= s0 or r0 >= e0:
                    nxt.append((s0, e0))
                    continue
                if r0 > s0:
                    nxt.append((s0, r0))
                if r1 < e0:
                    nxt.append((r1, e0))
            segs = nxt
        segs = [(s, e) for s, e in segs if e - s >= 0.12]
        if c.get("restarts"):   # mẩu vụn còn sót giữa hai chỗ cắt, không có chữ nào: nghe như tiếng giật
            segs = [(s, e) for s, e in segs if e - s >= 0.25 or e - s >= 0.16 and any(s - 0.03 <= w["s"] < e for w in kept)]
        span = sum(e - s for s, e in segs)
        # Whisper "nghe nhầm" (tiếng ồn/nhạc) cho mốc thời gian dồn cục → đừng cắt mất cả video
        if total > 4 and (span < 0.3 * total or len(kept) / max(span, 0.1) > 8):
            log("Mốc thời gian lời nói không tin cậy, giữ nguyên độ dài video")
            segs = [(0.0, total)]
    # đổi thời gian từ sang dòng thời gian mới
    out, offset = [], 0.0
    bounds = []
    for s, e in segs:
        bounds.append((s, e, offset))
        offset += e - s
    for w in kept:
        for s, e, off in bounds:
            if s - 0.01 <= w["s"] <= e:
                out.append({"w": w["w"], "s": off + w["s"] - s, "e": off + min(w["e"], e) - s})
                break
        else:   # đầu chữ rơi vào chỗ vừa cắt (đuôi ngân của chữ trước): neo vào đoạn kế tiếp
            for s, e, off in bounds:
                if s >= w["s"] and s < w["e"]:
                    out.append({"w": w["w"], "s": off, "e": off + min(w["e"], e) - s})
                    break
    removed = total - offset
    log(f"Cắt {len(segs) - 1} chỗ lặng, bỏ {dropped} từ đệm, rút ngắn {removed:.1f}s "
        f"({total:.1f}s → {offset:.1f}s)")
    return segs, out, offset


# ------------------------------------------------------- nhận diện số ----
NUM = r"(\d+(?:[.,]\d+)?)"


def _f(x):
    return float(x.replace(",", "."))


def _fmt(v):
    # Di viết số kiểu "12.5 Ty", "4.2x21m" (dấu chấm) trong các video đã duyệt
    # giữ 2 số lẻ khi có (5.85 Ty không được thành 5.8 Ty)
    return f"{v:.2f}".rstrip("0").rstrip(".")


def is_discount(low, pos):
    """Số tiền ngay sau vị trí pos là mức GIẢM ("chủ giảm sâu tới 4 đồng", "bớt 500 triệu"), không phải giá bán."""
    return re.search(r"(?:giảm|bớt|hạ|chênh|lỗ)(?:(?!\b(?:còn|xuống|giá chào|giá bán)\b)[^\d.?!]){0,24}$", low[max(0, pos - 40):pos]) is not None


def find_highlights(words):
    """Tìm giá, diện tích, kích thước, số tầng, phòng ngủ, quận/phường trong lời nói."""
    text, starts = "", []
    for i, w in enumerate(words):
        starts.append(len(text))
        text += w["w"] + " "
    low = text.lower()

    def time_at(pos):
        idx = 0
        for i, st in enumerate(starts):
            if st <= pos:
                idx = i
        return words[idx]["s"] if words else 0

    found = []
    # "7 tỷ 6", "7 tỉ rưỡi"; cách nói tắt "7 đồng 6" (= 7.6 tỷ, chỉ nhận số 1–99 để không lẫn tiền lẻ)
    lead_re = r"(?:(hơn|nhỉnh|nhĩnh|nhính|gần|tầm|khoảng|chỉ|chưa tới)\s+)?"
    for m in re.finditer(lead_re + NUM + r"\s*(tỷ|tỉ|đồng(?!\s*hồ))(?:\s*(rưỡi|\d{1,3})(?![\d.,]*\s*(?:mét|m\b|tầng|lầu|phòng))|,\s*(\d)(?=\s*(?:thôi|nha|nhé|ạ|à|[.,!?]|$)))?(?:\s*triệu)?", low):
        v = _f(m.group(2))
        if m.group(3).startswith("đồng") and not (1 <= v < 100):
            continue
        if is_discount(low, m.start()):
            continue
        extra = m.group(4) or m.group(5)   # "7 đồng, 6 thôi" (Whisper chèn dấu phẩy)
        if extra == "rưỡi":
            v += 0.5
        elif extra:
            v += int(extra) / (10 ** len(extra))
        h = {"kind": "price", "t": time_at(m.start(2)), "text": f"{_fmt(v)} Ty", "value": v}
        if m.group(1):
            h["lead"] = "nhỉnh" if m.group(1).startswith("nh") else m.group(1)
        found.append(h)
    for m in re.finditer(NUM + r"\s*(?:x|nhân|\*|×)\s*" + NUM, low):
        found.append({"kind": "dims", "t": time_at(m.start()),
                      "text": f"{_fmt(_f(m.group(1)))}x{_fmt(_f(m.group(2)))}m"})
    # "ngang 4 mét, sâu vào 18 mét" / "ngang 4m dài 18m"
    for m in re.finditer(r"ngang\s+" + NUM + r"\s*(?:mét|m)\b[^\d]{0,22}?(?:dài|sâu)(?:\s*vào)?\s+"
                         + NUM + r"\s*(?:mét|m)\b", low):
        found.append({"kind": "dims", "t": time_at(m.start()),
                      "text": f"{_fmt(_f(m.group(1)))}x{_fmt(_f(m.group(2)))}m"})
    for m in re.finditer(NUM + r"\s*(?:m2|m²|mét [vd]u[oôơ]ng|mét 2)", low):
        if _f(m.group(1)) < 8:   # "chưa tới 100 triệu 1 mét vuông" là đơn giá, không phải diện tích
            continue
        found.append({"kind": "area", "t": time_at(m.start()), "text": f"{_fmt(_f(m.group(1)))} m²"})
    # "1 trệt 1 lầu", "1 trệt 1 lửng 2 lầu" -> kết cấu (form + chữ nhấn ghi "1 Trệt • 1 Lầu")
    def _could_build(pos):   # "có thể xây lên 1 trệt 3 lầu" là tiềm năng, không phải nhà hiện tại
        return re.search(r"(xây|lên được|nâng|cấp phép|giấy phép)[^.]{0,20}$", low[max(0, pos - 28):pos]) is not None

    tret = []
    for m in re.finditer(r"(\d)\s*trệt(?:[\s,]{0,3}(\d)\s*lửng)?(?:[\s,]{0,3}(\d)\s*(?:tầng\s*)?lầu)?", low):
        if not (m.group(2) or m.group(3)):
            continue
        if _could_build(m.start()):
            tret.append((m.start(), m.end()))
            continue
        n = 1 + int(m.group(2) or 0) + int(m.group(3) or 0)
        parts = ["1 Trệt"] + ([f"{m.group(2)} Lửng" if m.group(2) != "1" else "1 Lửng"] if m.group(2) else []) \
            + ([f"{m.group(3)} Lầu"] if m.group(3) else [])
        tret.append((m.start(), m.end()))
        found.append({"kind": "floors", "t": time_at(m.start()), "text": f"{n} Tầng", "value": n,
                      "structure": " • ".join(parts)})
    for m in re.finditer(r"(\d+)\s*(?:tầng|lầu)", low):
        if any(a <= m.start() < b for a, b in tret) or _could_build(m.start()):
            continue
        found.append({"kind": "floors", "t": time_at(m.start()), "text": f"{m.group(1)} Tầng",
                      "value": int(m.group(1))})
    for m in re.finditer(r"(\d+)\s*phòng ngủ", low):
        found.append({"kind": "rooms", "t": time_at(m.start()), "text": f"{m.group(1)} Phòng ngủ"})
    for m in re.finditer(r"((?i:quận|phường|huyện))\s+(\d+|(?:[A-ZÀ-Ỹ][\wÀ-ỹ]*\s?){1,3})", text):
        stop = {"mọi", "và", "có", "nhà", "giá", "căn", "này", "thì", "là", "ở", "cách", "gần", "các", "anh", "chị", "em", "vinh", "hôm", "đây", "với"}
        parts = m.group(2).strip().rstrip(",.").split()
        while len(parts) > 1 and parts[-1].lower() in stop:
            parts.pop()
        name = " ".join(parts)
        if not name:
            continue
        found.append({"kind": "district", "t": time_at(m.start()),
                      "text": f"{m.group(1).capitalize()} {name}"})
    for m in re.finditer(r"(đường|(?<!thành )(?<!Thành )phố)\s+((?:[A-ZÀ-Ỹ0-9][\wÀ-ỹ/]*\s?){1,4})", text):
        parts = m.group(2).strip().rstrip(",.").split()
        while len(parts) > 1 and parts[-1].lower() in {"mọi", "và", "có", "nhà", "giá", "quận", "phường"}:
            parts.pop()
        found.append({"kind": "street", "t": time_at(m.start()), "text": f"{m.group(1).capitalize()} {' '.join(parts)}"})
    # hẻm: "hẻm trước nhà 4 mét trải nhựa", "hẻm xe hơi 6m" (dòng 3 của tiêu đề kiểu "hook_stack")
    for m in re.finditer(r"hẻm\b([^.?!]{0,24}?)" + NUM + r"\s*(?:mét|m)\b([^.?!]{0,40})", low):
        ctx = m.group(1) + " " + m.group(3)
        car = "xe tải" if "xe tải" in ctx else ("ô tô" if re.search(r"ô tô|xe hơi|oto|xe ô", ctx) else "")
        found.append({"kind": "alley", "t": time_at(m.start()), "text": f"Hẻm {_fmt(_f(m.group(2)))} mét",
                      "value": _f(m.group(2)), "car": car, "paved": "nhựa" in ctx or "bê tông" in ctx})
    for m in re.finditer(r"hướng\s+(đông nam|đông bắc|tây nam|tây bắc|đông|tây|nam|bắc)", low):
        found.append({"kind": "direction", "t": time_at(m.start()), "text": f"Hướng {m.group(1).title()}"})
    found.sort(key=lambda x: x["t"])
    return found


def form_time(words, duration, cfg):
    """Thời điểm hiện form: câu 'Mọi thông tin Vinh để...' hoặc vài giây cuối."""
    f = cfg.get("form", {})
    if not f.get("enabled"):
        return None
    toks = [strip_accents(norm_word(w["w"])) for w in words]
    for trig in f.get("trigger", []):
        tt = [strip_accents(x) for x in trig.split()]
        for i in range(len(toks) - len(tt) + 1):
            if toks[i:i + len(tt)] == tt and words[i]["s"] > duration * 0.4:
                return max(0.0, words[i]["s"] - 0.1)
    fb = float(f.get("fallback_last", 0) or 0)
    return max(0.0, duration - fb) if fb > 0 else None


def make_form_png(highlights, cfg, path, fonts_dir):
    """Vẽ form cuối (PNG trong suốt 1080x1920) từ thông tin AI nghe được."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    W, H = cfg["output"]["width"], cfg["output"]["height"]
    f = cfg["form"]

    def last(kind):
        xs = [h for h in highlights if h["kind"] == kind]
        return xs[-1] if xs else None

    def font(size, w="Black"):
        for name in (f"BeVietnamPro-{w}.ttf", "BeVietnamPro-Black.ttf"):
            fp = os.path.join(fonts_dir, name)
            if os.path.exists(fp):
                return ImageFont.truetype(fp, size)
        return ImageFont.load_default()

    def hexc(h, a=255):
        h = h.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

    dists = [h for h in highlights if h["kind"] == "district"]
    quan = [h for h in dists if not h["text"].lower().startswith("phường")]
    phuong = [h for h in dists if h["text"].lower().startswith("phường")]
    district = (quan or phuong or [None])[-1]
    ward = phuong[-1]["text"] if phuong and district is not phuong[-1] else ""
    street = last("street")
    price = last("price")
    lines = [x["text"] for x in (last("dims"), last("floors"), last("direction") or last("rooms")) if x]
    if not (district or street or price or lines or ward):
        return False
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    y0 = int(f.get("y", 900))
    box = (60, y0, W - 60, y0 + 650)
    frame = f.get("frame")
    if frame and not os.path.isabs(frame):
        frame = os.path.join(HERE, frame)
    if frame and os.path.exists(frame):
        fr = Image.open(frame).convert("RGBA")
        if fr.size == (W, H):
            img = fr
        else:
            fr = fr.resize((box[2] - box[0], box[3] - box[1]))
            img.alpha_composite(fr, (box[0], box[1]))
    else:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(box, 40, fill=(0, 0, 0, 150))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(box, 36, fill=(20, 12, 14, 205), outline=hexc(f["accent"], 230), width=5)
    d = ImageDraw.Draw(img)
    acc = hexc(f["accent"])
    white = (255, 255, 255, 255)

    def text(xy, s, fnt, fill, anchor="la", stroke=5):
        d.text(xy, s, font=fnt, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))

    def fit(s, size, maxw, w="Black"):
        fnt = font(size, w)
        while size > 30 and d.textlength(s, font=fnt) > maxw:
            size -= 4
            fnt = font(size, w)
        return fnt

    x0, x1 = box[0] + 50, box[2] - 50
    if district:
        kind, _, name = district["text"].partition(" ")
        text((x0, y0 + 40), kind.upper(), font(46, "Bold"), acc)
        text((x0, y0 + 92), name.upper(), fit(name.upper(), 84, 470), white)
    if street:
        s = street["text"]
        text((x1, y0 + 48), s, fit(s, 50, 430, "Bold"), white, anchor="ra")
    if ward:
        text((x1, y0 + 112), ward, fit(ward, 42, 430, "Bold"), (230, 230, 230, 255), anchor="ra")
    y = y0 + 205
    for s in lines[:3]:
        text((W // 2, y), s, fit(s, 62, x1 - x0), acc, anchor="ma")
        y += 82
    if price:
        s = apply_replace("Giá " + price["text"], cfg.get("replace", {}))
        text((W // 2, box[3] - 40), s, fit(s, 92, x1 - x0), hexc(f.get("price_color", "#FFFFFF")), anchor="md", stroke=7)
    if f.get("loai"):
        s = f["loai"].upper()
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).text((W // 2, box[1] - 20), s, font=font(64), fill=hexc(f["loai_color"]), anchor="md")
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)))
        text((W // 2, box[1] - 20), s, font(64), hexc(f["loai_color"]), anchor="md", stroke=3)
    img.save(path)
    return True


# ------------------------------------------------------------- ASS ----
def ass_color(hexc, alpha=0):
    h = hexc.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_time(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def ass_escape(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def apply_replace(s, rep):
    for a, b in (rep or {}).items():
        s = re.sub(r"(?<![\wÀ-ỹ])" + re.escape(a) + r"(?![\wÀ-ỹ])", b, s)
    return s


def fit_size(text, size, max_w=980):
    est = len(text) * size * 0.5
    return int(size * min(1.0, max_w / est)) if est > 0 else size


def _text_w(cfg, font_names, size, text):
    """Bề rộng chữ (px) như libass vẽ với \\fs{size} (libass lấy cỡ = ascent + descent của font)."""
    try:
        import extras
        fp = extras.find_font(cfg.get("_fonts_dirs") or [FONTS_DIR], font_names)
        if fp:
            from PIL import ImageFont
            f = ImageFont.truetype(fp, size)
            a, d = f.getmetrics()
            return f.getlength(text) * size / max(1, a + d)
    except Exception:  # noqa: BLE001
        pass
    return len(text) * size * 0.45


def _fit_fs(cfg, font_names, size, text, max_w):
    w = _text_w(cfg, font_names, size, text)
    return int(size * min(1.0, max_w / w)) if w > 0 else size


def _title_sieu_ngan(ev, tl, ys, title_end, W, tit, rep, price, cfg, info):
    """3 dòng tiêu đề kiểu 'Video siêu ngắn' Di duyệt:
    📍 TÊN ĐƯỜNG • QUẬN (trắng, ghim đỏ) / ĐIỂM MẠNH (to, vàng phát sáng, font đứng Anton) /
    ngang x dài • tầng • GIÁ (trắng, giá vàng phát sáng). Vào: hiện dần → bật to → quét trái sang phải;
    ra: thu nhỏ biến mất ngay trước form."""
    fonts = tit.get("fonts") or {}
    f1 = fonts.get("line1", "Be Vietnam Pro Black")
    f2 = fonts.get("hook", "Anton")
    f3 = fonts.get("line3", "Be Vietnam Pro Black")
    k1 = (fonts.get("line1_file") or "BeVietnamPro-Black.ttf",)
    k2 = (fonts.get("hook_file") or "Anton-Regular.ttf", "Anton")
    k3 = (fonts.get("line3_file") or "BeVietnamPro-Black.ttf",)
    s1, s2, s3 = (int(x) for x in (tit.get("sizes") or [74, 172, 82]))
    yel = ass_color(tit.get("accent", "#FFE000"))
    wh = ass_color(tit.get("color", "#FFFFFF"))
    glow = ass_color(tit.get("glow", "#FFD000"))
    dur = int(max(0.5, title_end) * 1000)
    out_ms = 220

    def outro(t0):
        a = max(0, dur - int(t0 * 1000) - out_ms)
        return f"\\t({a},{a + out_ms},\\fscx10\\fscy10\\alpha&HFF&)"

    dark = "\\bord4\\shad3\\3c&H00101010&\\4c&H70000000&"
    halo = f"\\bord16\\blur14\\shad0\\3c{glow}\\3a&H70&"
    for i, raw in enumerate(tl[:3]):
        txt = apply_replace(ass_escape(raw), rep)
        y = ys[i] if i < len(ys) else ys[-1] + 125 * (i - len(ys) + 1)
        if i == 0:
            t0 = 0.05
            r = max(8, int(s1 * 0.22))
            size = _fit_fs(cfg, k1, s1, txt, 1000 - 3 * r)
            tw = _text_w(cfg, k1, size, txt)
            info["title"].append(t0)
            # ghim đỏ vẽ bằng ASS, nằm liền trước chữ (không cần emoji)
            pin = (f"m {r * 1.4:.0f} 0 b {r * 2.8:.0f} 0 {r * 2.8:.0f} {r * 1.9:.0f} {r * 1.4:.0f} {r * 3.2:.0f} "
                   f"b 0 {r * 1.9:.0f} 0 0 {r * 1.4:.0f} 0")
            ev(f"Dialogue: 3,{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
               f"{{\\an5\\pos({W // 2},{y})\\fn{f1}\\fs{size}\\c{wh}{dark}"
               f"\\fad(250,0){outro(t0)}}}{{\\c&H3030F0&\\bord2\\p1\\pbo{-int(r * 0.4)}}}{pin}"
               f"{{\\p0\\c{wh}\\bord4}}  {txt}")
        elif i == 1:
            t0 = 0.3
            size = _fit_fs(cfg, k2, s2, txt, 1000)
            info["title"].append(t0)
            pop = "\\fscx20\\fscy20\\t(0,180,\\fscx110\\fscy110)\\t(180,300,\\fscx100\\fscy100)"
            for layer, look in ((2, halo + "\\1a&HFF&"), (3, dark)):
                ev(f"Dialogue: {layer},{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
                   f"{{\\an5\\pos({W // 2},{y})\\fn{f2}\\fs{size}\\c{yel}{look}{pop}{outro(t0)}}}{txt}")
        else:
            t0 = 0.5
            pr = apply_replace(ass_escape(price), rep) if price and raw.endswith(price) else ""
            head = txt[: len(txt) - len(pr)].rstrip() if pr else txt
            size = _fit_fs(cfg, k3, s3, txt + "  ", 980)
            psize = int(size * 1.12)
            tw = _text_w(cfg, k3, size, head + "  ") + (_text_w(cfg, k3, psize, pr) if pr else 0)
            x0 = int(W / 2 - tw / 2) - 14
            x1 = int(W / 2 + tw / 2) + 24
            wipe = (f"\\clip({x0},{y - 130},{x0 + 1},{y + 130})"
                    f"\\t(0,550,\\clip({x0},{y - 130},{x1},{y + 130}))")
            body = f"{{\\c{wh}}}{head}  " + (f"{{\\c{yel}\\fs{psize}}}{pr}" if pr else "")
            if pr:   # quầng sáng vàng chỉ sau phần giá
                gbody = f"{{\\alpha&HFF&}}{head}  {{\\alpha&H00&\\1a&HFF&\\fs{psize}}}{pr}"
                ev(f"Dialogue: 2,{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
                   f"{{\\an5\\pos({W // 2},{y})\\fn{f3}\\fs{size}{halo}{wipe}{outro(t0)}}}{gbody}")
            ev(f"Dialogue: 3,{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
               f"{{\\an5\\pos({W // 2},{y})\\fn{f3}\\fs{size}{dark}{wipe}{outro(t0)}}}{body}")


def _rrect(w, h, r):
    """Hình chữ nhật bo góc (lệnh vẽ ASS), góc trên-trái ở (0, 0)."""
    w, h, r = int(w), int(h), int(min(r, w / 2, h / 2))
    return (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
            f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def _first_after(highlights, kind, t_min=-1.0):
    return next((h for h in highlights if h["kind"] == kind and h.get("t") is not None and h["t"] >= t_min), None)


def _hook_stack_lines(words, highlights, tit):
    """3 dòng mở đầu kiểu video mẫu Vườn Lài: [giá gần đúng, phòng ngủ, hẻm]. Trả về [(chữ, giờ nói)]."""
    spoken = find_highlights(words)
    best = {}
    for h in highlights:          # đã gộp tin đăng: giá trị đúng
        best[h["kind"]] = h
    out = []
    # dòng 1: "Hơn 7 Ty" (giá làm tròn xuống, nói gần đúng để giữ chân người xem; giá thật hiện sau)
    pr = best.get("price")
    if pr and pr.get("value"):
        v = float(pr["value"])
        lead = (tit.get("price_lead") or "Hơn").strip()
        txt = f"{_fmt(v)} Ty" if (not lead or abs(v - round(v)) < 1e-6) else f"{lead} {int(math.floor(v))} Ty"
        sp = _first_after(spoken, "price")
        out.append((txt, sp["t"] if sp else None))
    # dòng 2: phòng ngủ (không có thì kết cấu / diện tích)
    for kind in ("rooms", "floors", "area"):
        h = best.get(kind)
        if h:
            txt = (h.get("structure") or h["text"]).replace(" • ", " ") if kind == "floors" else h["text"]
            if kind == "area":
                txt = "DT " + txt.replace(" m²", "m²")
            sp = _first_after(spoken, kind)
            out.append((txt, sp["t"] if sp else None))
            break
    # dòng 3: hẻm ("Hẻm 4 mét, ô tô thông") -> không có thì điểm mạnh / điểm cộng trong tin đăng
    al = _first_after(spoken, "alley")
    strong = (best.get("strong") or {}).get("text", "")
    ex = (best.get("extras") or {}).get("text", "")
    third = None
    if al:
        car = al.get("car") or ("xe tải" if "XE TẢI" in strong.upper() else
                                ("ô tô" if re.search(r"Ô TÔ|XE HƠI", strong.upper()) else ""))
        tail = f", {car} thông" if car else (", trải nhựa" if al.get("paved") else "")
        third = (al["text"] + tail, al["t"])
    elif ex:
        third = (ex.split(" • ")[0], None)
    elif strong:
        third = (strong.capitalize(), None)
    elif best.get("dims"):
        d = best["dims"]["text"]
        third = ("Ngang " + d.replace("x", "m x "), None)
    if third:
        out.append(third)
    return out


def _title_hook_stack(ev, words, highlights, title_end, W, tit, rep, cfg, info):
    """Tiêu đề mở đầu giống video mẫu Vườn Lài (VinViLLa):
    dòng 1 to, chữ vàng viền đen + bóng đổ, nằm trong khung bo góc viền xanh;
    dòng 2, 3 chữ trắng nghiêng (Mali) trên thanh vàng. Mỗi dòng hiện đúng lúc người nói nhắc tới."""
    tl = list(tit.get("lines") or [])
    items = [(x, None) for x in tl] if tl else _hook_stack_lines(words, highlights, tit)
    if not items:
        return
    x = int(tit.get("x", 175))
    ys = tit.get("y") or [405, 592, 730]
    sizes = tit.get("sizes") or [150, 88, 74]
    fonts = tit.get("fonts") or {}
    f1 = fonts.get("line1", "Be Vietnam Pro Black")
    f2 = fonts.get("bar", "Mali Bold Italic")
    k1 = (fonts.get("line1_file") or "BeVietnamPro-Black.ttf",)
    k2 = (fonts.get("bar_file") or "Mali-BoldItalic.ttf", "Mali")
    yel = ass_color(tit.get("accent", "#FFE600"))
    wh = ass_color(tit.get("color", "#FFFFFF"))
    ai = "" if tl else cfg.get("_ai_title") or ""
    if ai:
        # câu tiêu đề AI: 1 dòng Anton trắng viền đen ngay trên khung giá
        txt = apply_replace(ass_escape(ai), rep)
        size = _fit_fs(cfg, ("Anton-Regular.ttf", "Anton"), int(tit.get("ai_size", 120)), txt, W - 100)
        y = int(tit.get("ai_y", ys[0] - sizes[0] * 0.54 - 30 - size * 0.5))
        ev(f"Dialogue: 5,{ass_time(0.05)},{ass_time(title_end)},Title,,0,0,0,,{{\\an5\\pos({W // 2},{y})\\fnAnton"
           f"\\fs{size}\\c{wh}\\bord6\\3c&H00000000&\\shad4\\4c&H00000000&\\4a&H40&\\fad(120,200)}}{txt}")
    box_c = ass_color(tit.get("box_color", "#3CC8F5"))
    bar_c = ass_color(tit.get("bar_color", "#F9B800"))
    blk = "&H00000000&"
    maxw = W - x - 30
    t_prev = -1.0
    t_last = max(0.3, title_end - 1.2)
    for i, (raw, ts) in enumerate(items[:3]):
        txt = apply_replace(ass_escape(raw), rep)
        y = int(ys[i] if i < len(ys) else ys[-1] + 130 * (i - len(ys) + 1))
        t0 = ts if (ts is not None and 0 <= ts <= t_last) else 0.05 + 0.6 * i
        t0 = min(t_last, max(t0, t_prev + 0.35, 0.05))
        t_prev = t0
        info["title"].append(t0)
        fade = f"\\fad(120,0)\\t({int((title_end - t0) * 1000) - 200},{int((title_end - t0) * 1000)},\\alpha&HFF&)"
        T = f"Dialogue: {{L}},{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
        if i == 0:
            pad = int(tit.get("box_pad", 30))
            kf = float(tit.get("box_w_fix", 0.82))   # chữ libass vẽ hẹp hơn ước lượng PIL
            size = int(_fit_fs(cfg, k1, int(sizes[0]), txt, (maxw - 2 * pad) / kf))
            tw = _text_w(cfg, k1, size, txt) * kf
            bw, bh = int(tw + 2 * pad), int(size * 1.08)
            cx = x + bw // 2
            pop = "\\fscx40\\fscy40\\t(0,150,\\fscx112\\fscy112)\\t(150,260,\\fscx100\\fscy100)"
            shape = _rrect(bw, bh, int(bh * 0.22))
            ev(T.replace("{L}", "3") + f"{{\\an5\\pos({cx},{y})\\p1\\1a&HFF&\\bord15\\3c{blk}\\shad0{pop}{fade}}}{shape}")
            ev(T.replace("{L}", "4") + f"{{\\an5\\pos({cx},{y})\\p1\\1a&HFF&\\bord9\\3c{box_c}\\shad0{pop}{fade}}}{shape}")
            ev(T.replace("{L}", "5") + f"{{\\an5\\pos({cx},{y + int(size * 0.02)})\\fn{f1}\\fs{size}\\c{yel}"
               f"\\bord7\\3c{blk}\\shad6\\4c{blk}\\4a&H00&{pop}{fade}}}{txt}")
        else:
            pad = int(tit.get("bar_pad", 24))
            s = int(sizes[min(i, len(sizes) - 1)])
            # Mali có khoảng trên/dưới rất cao nên libass vẽ nhỏ hơn cỡ chữ: hệ số chỉnh đo bằng mắt (0.62)
            kf = float(tit.get("bar_w_fix", 0.62))
            size = int(_fit_fs(cfg, k2, s, txt, (maxw - 2 * pad) / kf))
            tw = _text_w(cfg, k2, size, txt) * kf
            bw, bh = int(tw + 2 * pad), int(size * 0.68)
            cx = x + bw // 2
            x0, x1 = x - 20, x + bw + 30
            wipe = (f"\\clip({x0},{y - 120},{x0 + 1},{y + 120})"
                    f"\\t(0,260,\\clip({x0},{y - 120},{x1},{y + 120}))")
            ev(T.replace("{L}", "3") + f"{{\\an5\\pos({cx},{y})\\p1\\c{bar_c}\\bord0\\shad0\\frz0.8{wipe}{fade}}}"
               f"{_rrect(bw, bh, 10)}")
            ev(T.replace("{L}", "5") + f"{{\\an5\\pos({cx},{y})\\fn{f2}\\fs{size}\\c{wh}\\bord5\\3c{blk}"
               f"\\shad3\\4c{blk}\\4a&H00&{wipe}{fade}}}{txt}")


def _emphasis_sticker(ev, words, highlights, cfg, title_end, form_t, duration, busy, info):
    """Chữ số to kiểu video mẫu Vườn Lài: vàng, viền đen dày + bóng đổ đen, viền trắng ngoài cùng,
    bật lên đúng lúc người nói nhắc tới (mỗi lần nhắc lại đều hiện). Kèm chữ phụ:
    'DTCN' trên diện tích công nhận, '1 Trệt 1 Lầu' trên số phòng ngủ, 'Còn thương lượng' dưới giá."""
    emp = cfg["emphasis"]
    rep = cfg.get("replace", {})
    W = cfg["output"]["width"]
    kinds = emp.get("kinds") or ["price", "area", "dims", "floors", "rooms"]
    spoken = [h for h in find_highlights(words) if h["kind"] in kinds and h.get("t") is not None]
    best = {}
    for h in highlights:
        best[h["kind"]] = h
    low_words = [(w["s"], norm_word(w["w"])) for w in words]

    def said(pattern, a, b):
        txt = " ".join(t for s, t in low_words if a <= s <= b)
        return re.search(pattern, txt) is not None

    def value_text(h):
        k = h["kind"]
        b = best.get(k) or h
        if k == "price":
            v = float(b.get("value") or h.get("value") or 0)
            if h.get("lead") in ("hơn", "nhỉnh"):
                return f"{h['lead'].capitalize()} {int(math.floor(v))} Ty"
            return f"{_fmt(v)} Ty"
        if k == "area":
            return b["text"].replace(" m²", "m2").replace("m²", "m2")
        if k == "dims":
            return b["text"].replace("x", "m x ")
        if k == "floors":
            return (b.get("structure") or h.get("structure") or b["text"]).replace(" • ", " ")
        return b["text"]

    # gộp: phòng ngủ + kết cấu nói sát nhau -> 1 thẻ (kết cấu nhỏ ở trên, phòng ngủ ở dưới)
    cards = []
    used = set()
    last_kind_t = {}
    for i, h in enumerate(spoken):
        if i in used:
            continue
        if h["t"] - last_kind_t.get(h["kind"], -99) < float(emp.get("repeat_gap", 6.0)):
            continue
        last_kind_t[h["kind"]] = h["t"]
        c = {"t": h["t"], "kind": h["kind"], "main": value_text(h), "top": "", "label": "", "sub": ""}
        if h["kind"] in ("rooms", "floors"):
            j = next((j for j, g in enumerate(spoken) if j not in used and j != i
                      and g["kind"] in ("rooms", "floors") and g["kind"] != h["kind"]
                      and abs(g["t"] - h["t"]) <= 3.0), None)
            if j is not None:
                used.add(j)
                g = spoken[j]
                rooms, fl = (h, g) if h["kind"] == "rooms" else (g, h)
                last_kind_t[g["kind"]] = g["t"]
                c.update(kind="rooms", t=min(h["t"], g["t"]), main=value_text(rooms), top=value_text(fl))
        if h["kind"] == "area" and said(r"công nhận|sổ", h["t"] - 1.5, h["t"] + 4.0):
            c["label"] = emp.get("area_label", "DTCN")
        if h["kind"] == "price" and said(r"thương lượng|có bớt|còn bớt", h["t"], h["t"] + 8.0):
            c["sub"] = emp.get("nego_text", "Còn thương lượng")
        cards.append(c)
    cards.sort(key=lambda c: c["t"])
    y = int(emp.get("y", 770))
    base = int(emp.get("size", 170))
    small = int(emp.get("size_text", 112))
    dur = float(emp.get("duration", 2.6))
    hold = float(emp.get("price_hold", 12.0))
    yel = ass_color(emp.get("color", "#FFE600"))
    wh = "&H00FFFFFF&"
    blk = "&H00000000&"
    fn = emp.get("font", "Be Vietnam Pro Black")
    k = (emp.get("font_file") or "BeVietnamPro-Black.ttf",)
    end_lim = (form_t - 0.05) if form_t is not None else duration - 0.2
    for n, c in enumerate(cards):
        t0 = max(c["t"] - 0.05, title_end + 0.1)
        if t0 - c["t"] > 1.0 or t0 > end_lim - 0.8:
            continue
        nxt = cards[n + 1]["t"] - 0.05 if n + 1 < len(cards) else None   # thẻ sau tới thì thẻ trước tắt
        t1 = t0 + dur
        if c["kind"] == "price" and nxt is None and end_lim - t0 <= hold:
            t1 = end_lim          # giá cuối cùng giữ tới lúc form hiện (giống mẫu)
        if nxt is not None:
            t1 = min(t1, nxt - 0.1)
        t1 = min(t1, end_lim)
        if t1 - t0 < 0.7 or busy(t0, t1):
            continue
        info["emphasis"].append(t0)
        main = apply_replace(ass_escape(c["main"]), rep)
        size = _fit_fs(cfg, k, base if c["kind"] in ("price", "area", "dims") else small, main, 940)
        pop = "\\fscx40\\fscy40\\t(0,140,\\fscx115\\fscy115)\\t(140,260,\\fscx100\\fscy100)\\fad(40,160)"
        T = f"Dialogue: {{L}},{ass_time(t0)},{ass_time(t1)},Emp,,0,0,0,,"
        ow, sh = max(6, int(size * 0.055)), max(4, int(size * 0.04))
        ev(T.replace("{L}", "2") + f"{{\\an5\\pos({W // 2},{y})\\fn{fn}\\fs{size}\\c{wh}\\bord{ow * 2 + 2}"
           f"\\3c{wh}\\shad{sh}\\4c{wh}\\4a&H00&{pop}}}{main}")
        ev(T.replace("{L}", "2") + f"{{\\an5\\pos({W // 2},{y})\\fn{fn}\\fs{size}\\c{yel}\\bord{ow}"
           f"\\3c{blk}\\shad{sh}\\4c{blk}\\4a&H00&{pop}}}{main}")
        half = int(size * 0.62)
        if c["top"] or c["label"]:
            s2 = int(size * (0.62 if c["top"] else 0.5))
            txt = apply_replace(ass_escape(c["top"] or c["label"]), rep)
            s2 = _fit_fs(cfg, k, s2, txt, 900)
            if c["label"]:     # nhãn nhỏ canh trái theo chữ số
                mw = _text_w(cfg, k, size, main)
                pos, an = f"{int(W / 2 - mw / 2) + 6},{y - half - 4}", 1
            else:
                pos, an = f"{W // 2},{y - half - int(s2 * 0.45)}", 5
            ev(T.replace("{L}", "2") + f"{{\\an{an}\\pos({pos})\\fn{fn}\\fs{s2}\\c{wh}\\bord{max(4, ow - 2)}"
               f"\\3c{blk}\\shad{sh}\\4c{blk}\\4a&H00&\\fad(80,160)}}{txt}")
        if c["sub"]:
            s3 = int(size * 0.45)
            txt = apply_replace(ass_escape(c["sub"]), rep)
            s3 = _fit_fs(cfg, k, s3, txt, 900)
            ev(T.replace("{L}", "2").replace(ass_time(t0), ass_time(t0 + 0.3), 1)
               + f"{{\\an5\\pos({W // 2},{y + half + int(s3 * 0.55)})\\fn{fn}\\fs{s3}\\c{wh}"
               f"\\bord{max(4, ow - 3)}\\3c{blk}\\shad{max(3, sh - 1)}\\4c{blk}\\4a&H00&\\fad(120,160)}}{txt}")


def build_ass(words, duration, cfg, highlights, path, form_t=None, quiet=None, boards=None):
    """quiet: các khoảng (t0, t1) đang hiện khung giá / thẻ / bản đồ -> không phụ đề, không chữ nhấn.
    Trả về mốc giờ để đặt SFX: {"title": [...], "emphasis": [...]}."""
    quiet = list(quiet or [])
    info = {"title": [], "emphasis": [], "title_end": 0.0}

    def busy(a, b):
        return any(a < q1 and b > q0 for q0, q1 in quiet)

    W, H = cfg["output"]["width"], cfg["output"]["height"]
    sub, emp, tit = cfg["subtitles"], cfg["emphasis"], cfg["title"]
    rep = cfg.get("replace", {})
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Sub,{sub['font']},{sub['size']},{ass_color(sub['color'])},&H000000FF,"
        f"{ass_color(sub['outline'])},&H80000000,0,0,0,0,100,100,0,0,1,{sub['outline_width']},2,5,40,40,0,1",
        f"Style: Emp,{emp['font']},{emp['size']},{ass_color(emp['color'])},&H000000FF,"
        f"{ass_color(emp['outline'])},&H64000000,0,0,0,0,100,100,0,0,1,9,4,5,40,40,0,1",
        f"Style: Title,{tit['font']},{tit['size']},{ass_color(tit['color'])},&H000000FF,"
        f"&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,4,5,40,40,0,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    ev = lines.append
    title_end = 0.0

    # Tiêu đề mở đầu
    tl = list(tit.get("lines") or [])
    title_price = ""
    hook_stack = tit.get("style") == "hook_stack"
    if tit.get("enabled") and tit.get("auto") and not tl and not hook_stack and tit.get("style") not in ("tu_khoa", "phat_nha_ngon", "hieu_thich_nha", "mgd_selfie", "mgd_toan_than", "chi_hang", "cuong", "tram", "the_do"):
        loc = next((h["text"] for h in highlights if h["kind"] == "district"
                    and not h["text"].lower().startswith("phường")), "")
        st = next((h["text"] for h in highlights if h["kind"] == "street"), "")
        # Kiểu Di duyệt: "TÊN ĐƯỜNG • QUẬN" (bỏ chữ Đường/Quận, viết hoa)
        # Giữ chữ "Đường/Quận" khi tên là số/mã ngắn (ĐƯỜNG S1, QUẬN 7)
        def _bare(x):
            y = re.sub(r"^(Đường|Phố|Quận|Huyện|Phường)\s+", "", x)
            return (x if (re.search(r"\d", y) or len(y) <= 3) else y).upper()
        bare = [_bare(x) for x in (st, loc) if x]
        if bare:
            loc = " • ".join(bare)
        dims = next((h["text"] for h in highlights if h["kind"] == "dims"), "")
        fl = next((h["text"] for h in highlights if h["kind"] == "floors"), "")
        pr = next((h for h in highlights if h["kind"] == "price"), None)
        price = ""
        if pr:
            price = f"{_fmt(pr['value'])} Ty" if tit.get("exact_price") else f"Nhỉnh {int(math.floor(pr['value']))} Ty"
        t3 = " • ".join(x for x in [dims, fl, price] if x)
        strong = next((h["text"] for h in highlights if h["kind"] == "strong"), "")
        land = next((h["text"] for h in highlights if h["kind"] == "landmark"), "")
        top_strong = strong if re.search(r"MẶT TIỀN|CĂN GÓC|MẶT PHỐ", strong) else ""
        # dòng giữa = điểm mạnh nhất của căn: ưu tiên tin đăng trong Drive (mặt tiền > tiện ích kế bên
        # như "KẾ BÊN AEON TÂN PHÚ" > hẻm...), rồi lời nói, rồi câu mặc định
        auto_hook = ""
        ai_hook = cfg.get("_ai_title") or ""
        if tit.get("hook_mode") == "auto" and not tit.get("hook") and not ai_hook:
            import hooks
            auto_hook = hooks.pick(words, highlights, cfg.get("_facts") or {}, cfg.get("_hook_seed", ""),
                                   tit.get("hook_templates"), no_price=bool(price))
            info["hook"] = auto_hook
        hook = (ai_hook or tit.get("hook", "") or auto_hook or top_strong or land or strong or strong_point(words)
                or tit.get("hook_fallback", ""))
        tl = [x for x in [loc, hook, t3] if x]
        title_price = price
    pnn = tit.get("enabled") and tit.get("style") == "phat_nha_ngon"
    mgd = tit.get("enabled") and tit.get("style") in ("mgd_selfie", "mgd_toan_than")
    hang = tit.get("enabled") and tit.get("style") == "chi_hang"
    htn = sub.get("enabled") and sub.get("style") == "hieu_thich_nha"
    the_cuong = tit.get("enabled") and tit.get("style") == "cuong"
    the_tram = tit.get("enabled") and tit.get("style") == "tram"
    if tit.get("enabled") and tit.get("style") == "the_do":
        # Kiểu anh Hoàng: bảng đỏ + thanh trắng là hình đã vẽ sẵn (hoang.py)
        title_end = (cfg.get("_hoang") or {}).get("title_end", 0.0)
        info["title"] += (cfg.get("_hoang") or {}).get("title", [])
    elif the_tram:
        # Kiểu "Trâm Nhà Đẹp – Thẻ cam": tiêu đề, chữ nhấn, sơ đồ là chuỗi khung đã vẽ sẵn (tram.py)
        title_end = (cfg.get("_tram") or {}).get("title_end", 0.0)
        info["sfx"] = (cfg.get("_tram") or {}).get("sfx", {})
    elif the_cuong:
        # Kiểu "Anh Cường": tiêu đề và chữ nhấn là thẻ hình đã vẽ sẵn (cuong.py)
        title_end = (cfg.get("_cg") or {}).get("title_end", 0.0)
        info["sfx"] = {"ding": (cfg.get("_cg") or {}).get("ding", [])}
    elif htn:
        # Kiểu "Hiếu Thích Nhà": tiêu đề + chữ nhấn 1–3 dòng theo lời nói (hieuthichnha.py)
        import hieuthichnha
        title_end = hieuthichnha.events(ev, words, highlights, cfg, duration, form_t, info,
                                        fact_names(cfg.get("_facts") or {}), ass_color, ass_time, ass_escape, _text_w)
    elif mgd:
        # Kiểu "Môi Giới Duy" selfie / toàn thân (moigioiduy.py)
        import moigioiduy
        title_end = moigioiduy.events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time,
                                      ass_escape, _text_w)
    elif hang:
        # Kiểu "Chị Hằng – Nhà Chính Chủ" (chihang.py)
        import chihang
        title_end = chihang.events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time,
                                   ass_escape, _text_w)
    elif pnn:
        # Kiểu "Phát Nhà Ngon": tiêu đề, chữ nhấn cặp, ghim địa điểm, bảng tóm tắt, chữ form (phatnhangon.py)
        import phatnhangon
        title_end = phatnhangon.events(ev, words, highlights, cfg, W, duration, form_t, info, ass_color, ass_time,
                                       ass_escape, _text_w)
    elif tit.get("enabled") and tit.get("style") == "tu_khoa":
        # Kiểu "Từ khoá đỏ": TÊN ĐƯỜNG - QUẬN / thông số / 7.X TỶ (tukhoa.py)
        import tukhoa
        title_end = tukhoa.title_events(ev, highlights, cfg, W, duration, form_t, info, ass_color, ass_time,
                                        ass_escape, _text_w)
    elif tit.get("enabled") and hook_stack:
        # Kiểu video mẫu Vườn Lài: 3 dòng hiện lần lượt theo lời nói trong vài giây đầu
        title_end = min(float(tit.get("duration", 5.5)), duration - 0.5)
        if form_t is not None:
            title_end = min(title_end, form_t - 0.3)
        _title_hook_stack(ev, words, highlights, title_end, W, tit, rep, cfg, info)
    elif tit.get("enabled") and tl:
        title_end = min(float(tit.get("duration", 5)), duration - 0.5)
        if tit.get("until_form"):
            # Kiểu "Video siêu ngắn": 3 dòng tiêu đề hiện xuyên suốt tới lúc form hiện ra
            title_end = (form_t if form_t else duration) - 0.05
        ys = tit.get("y") or [460, 590, 715]
        if tit.get("style") == "sieu_ngan":
            _title_sieu_ngan(ev, tl, ys, title_end, W, tit, rep, title_price, cfg, info)
        else:
            for i, txt in enumerate(tl[:3]):
                txt = apply_replace(ass_escape(txt), rep)
                y = ys[i] if i < len(ys) else ys[-1] + 125 * (i - len(ys) + 1)
                size = fit_size(txt, tit["size"])
                col = ass_color(tit["accent"]) if i == 1 else ass_color(tit["color"])
                t0 = 0.05 + i * 0.35
                if i == 0:
                    info["title"].append(t0)
                ev(f"Dialogue: 3,{ass_time(t0)},{ass_time(title_end)},Title,,0,0,0,,"
                   f"{{\\an5\\pos({W // 2},{y})\\fs{size}\\c{col}\\fad(200,250)"
                   f"\\fscx70\\fscy70\\t(0,220,\\fscx108\\fscy108)\\t(220,340,\\fscx100\\fscy100)}}{txt}")

    # Chữ nhấn (giá, diện tích...)
    if pnn or htn or mgd or hang or the_cuong or the_tram:
        pass   # đã vẽ chung trong events của từng kiểu
    elif emp.get("enabled") and emp.get("style") == "board":
        import mograph
        mograph.ass_events(ev, boards or [], cfg, W, rep, info, ass_color, ass_time, ass_escape, apply_replace,
                           _fit_fs)
    elif emp.get("enabled") and emp.get("style") == "sticker":
        _emphasis_sticker(ev, words, highlights, cfg, title_end, form_t, duration, busy, info)
    elif emp.get("enabled"):
        last_end = title_end
        for h in highlights:
            if h["kind"] not in emp.get("kinds", []):
                continue
            t0 = max(h["t"], last_end + 0.1)
            if t0 - h["t"] > 1.0 and h["kind"] != "price":
                continue  # nói qua lâu rồi, bỏ để chữ khớp lời
            if t0 > duration - 1.0 or (form_t is not None and t0 > form_t - 1.0):
                break
            t1 = min(duration - 0.2, t0 + float(emp["duration"]))
            if busy(t0, t1):
                continue
            info["emphasis"].append(t0)
            txt = apply_replace(ass_escape(h["text"]), rep)
            size = fit_size(txt, emp["size"], 900)
            ev(f"Dialogue: 2,{ass_time(t0)},{ass_time(t1)},Emp,,0,0,0,,"
               f"{{\\an5\\pos({W // 2},{emp['y']})\\fs{size}\\fad(60,180)\\fscx40\\fscy40"
               f"\\t(0,160,\\fscx118\\fscy118)\\t(160,280,\\fscx100\\fscy100)}}{txt}")
            last_end = t1

    # Phụ đề từng cụm, từ đang nói đổi màu (tắt từ lúc form cuối hiện)
    if form_t is not None and not sub.get("through_form"):
        words = [w for w in words if w["s"] < form_t - 0.05]
    if cfg.get("watermark", {}).get("enabled") and cfg["watermark"].get("style") == "chi_hang":
        import chihang
        chihang.watermark(ev, cfg, W, duration, ass_color, ass_time, ass_escape)
    elif cfg.get("watermark", {}).get("enabled"):
        import tukhoa
        tukhoa.watermark_events(ev, cfg, W, duration, ass_color, ass_time, ass_escape)
    if htn:
        pass
    elif sub.get("enabled") and words and sub.get("style") == "tu_khoa":
        # Chữ 2 tầng: chữ nhỏ có chân dẫn ý + TỪ KHOÁ to nghiêng gạch chân (tukhoa.py)
        import tukhoa
        tukhoa.sub_events(ev, words, cfg, W, title_end, form_t, busy, fact_names(cfg.get("_facts") or {}),
                          ass_color, ass_time, ass_escape, apply_replace, _text_w)
    elif sub.get("enabled") and words and sub.get("style") == "o_do":
        # Phụ đề 1–2 dòng, ô đỏ chạy theo từ đang nói (chihang.py)
        import chihang
        chihang.sub_events(ev, words, cfg, W, busy, ass_color, ass_time, ass_escape, apply_replace, _text_w)
    elif sub.get("enabled") and words:
        n = max(1, int(sub.get("words_per_line", 4)))
        groups, cur = [], []
        if sub.get("words_min"):
            import macdinh
            groups = macdinh.groups(words, int(sub["words_min"]), n)
        for w in words if not groups else []:
            brk = cur and (len(cur) >= n or w["s"] - cur[-1]["e"] > 0.6 or re.search(r"[.,!?…]$", cur[-1]["w"]))
            if brk:
                groups.append(cur)
                cur = []
            cur.append(w)
        if cur:
            groups.append(cur)
        hl = ass_color(sub["highlight"])
        base = ass_color(sub["color"])
        y = sub["y"]
        for gi, g in enumerate(groups):
            toks = []
            for wi, w in enumerate(g):
                nx = g[wi + 1]["w"] if wi + 1 < len(g) else (groups[gi + 1][0]["w"] if gi + 1 < len(groups) else "")
                keep = re.match(r"\s*(lệ|mỉ|phú|số)\b", nx.lower())   # "tỷ lệ", "tỉ mỉ": không phải giá tiền
                t = re.sub(r"[.,!?…]+$", "", apply_replace(ass_escape(w["w"]), {} if keep and w["w"].strip().lower() in ("tỷ", "tỉ") else rep))
                toks.append(t.upper() if sub.get("uppercase") else t)
            g_end = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else g[-1]["e"] + 0.5
            g_end = min(g_end, g[-1]["e"] + 0.8)
            line_txt = " ".join(toks)
            size = fit_size(line_txt, sub["size"])
            if sub.get("max_w"):   # đo đúng bề rộng font, chừa cột nút TikTok bên phải
                size = _fit_fs(cfg, (sub.get("font_file") or "BeVietnamPro-Black.ttf",), sub["size"], line_txt,
                               float(sub["max_w"]))
            if sub.get("soft"):   # cả cụm một màu, hiện và tan nhẹ (mẫu 3 tầng)
                s0 = g[0]["s"]
                if g_end > s0 and not busy(s0, g_end) and not (sub.get("skip_title") and s0 < title_end):
                    ev(f"Dialogue: 1,{ass_time(s0)},{ass_time(g_end)},Sub,,0,0,0,,"
                       f"{{\\an5\\pos({W // 2},{y})\\fs{size}\\fad(70,60)}}{line_txt}")
                continue
            for wi, w in enumerate(g):
                s = w["s"] if wi else g[0]["s"]
                e = g[wi + 1]["s"] if wi + 1 < len(g) else g_end
                if e <= s or busy(s, e) or (sub.get("skip_title") and s < title_end):
                    continue
                parts = []
                for j, t in enumerate(toks):
                    parts.append(f"{{\\c{hl}}}{t}{{\\c{base}}}" if j == wi else t)
                pop = "\\fscx85\\fscy85\\t(0,90,\\fscx100\\fscy100)" if wi == 0 else ""
                ev(f"Dialogue: 1,{ass_time(s)},{ass_time(e)},Sub,,0,0,0,,"
                   f"{{\\an5\\pos({W // 2},{y})\\fs{size}{pop}}}" + " ".join(parts))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    info["title_end"] = title_end
    return info


# ------------------------------------------------------------- render ----
def ffpath(p):
    """Đường dẫn an toàn cho filtergraph."""
    return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


# ------------------------------------------------- các bước (stage) ----
def _ctx(workdir):
    with open(os.path.join(workdir, "state.json"), encoding="utf-8") as f:
        S = json.load(f)
    cfg = S["cfg"]
    o = cfg["output"]
    return S, cfg, o, int(o["width"]), int(o["height"]), int(o["fps"]), os.path.join(workdir, "tmp")


def _save(workdir, S):
    with open(os.path.join(workdir, "state.json"), "w", encoding="utf-8") as f:
        json.dump(S, f, ensure_ascii=False)


def stage_download(drive_url, skill_cfgs, workdir, log):
    cfg = combine_skills(skill_cfgs)
    cfg["output"] = dict(BAN_A)
    log("Skill đang dùng: " + cfg["name"])
    src = os.path.join(workdir, "src")
    os.makedirs(os.path.join(workdir, "tmp"), exist_ok=True)
    res = download_drive(drive_url, src, log, bool((cfg.get("input") or {}).get("smart")))
    if not isinstance(res, tuple):
        res = (res, None, None)
    files, vh, fh = res[:3]
    info_files = res[3] if len(res) > 3 else []
    if info_files:
        files = [f for f in files if f not in info_files]
    voice, vinfo, fillers = classify(files, log, vh, fh)
    facts, listing = {}, ""
    if info_files:
        import houseinfo
        listing = houseinfo.read_texts(info_files, log)
        facts = houseinfo.parse_facts(listing, log)
        if facts:
            log("Thông tin căn (từ tin đăng trong Drive): " + houseinfo.describe(facts))
        else:
            log("Thông tin căn: không đọc được thông tin từ ảnh tin đăng")
    import duong
    ten = drive_title(drive_url)
    gia = duong.new_price(ten)
    cu = float(facts.get("price") or 0)
    if gia and abs(gia - cu) > 0.02 and (not cu or 0.6 * cu <= gia <= 1.2 * cu):     # anh em ghi "Giá mới 5.9" ở tên thư mục, ảnh app còn giá cũ
        log(f"Giá mới theo tên thư mục Drive: {_fmt(gia)} tỷ" + (f" (ảnh tin đăng ghi {_fmt(facts['price'])})" if facts.get("price") else ""))
        facts["price"] = gia
    if not facts.get("street"):      # ảnh tin đăng không đọc ra tên đường: lấy theo tên thư mục ("18.45 Nguyễn Nhữ Lãm")
        st = duong.from_title(ten)
        if st:
            facts["street"] = st
            log("Tên đường lấy theo tên thư mục Drive: " + st)
    max_min = float(os.environ.get("MAX_VOICE_MINUTES", "15"))
    if vinfo["duration"] > max_min * 60:
        raise RuntimeError(f"Voice gốc dài {vinfo['duration'] / 60:.1f} phút, vượt giới hạn {max_min:.0f} phút.")
    _save(workdir, {"cfg": cfg, "voice": voice, "vinfo": vinfo, "fillers": fillers, "facts": facts,
                    "listing": listing})


def missed_speech(words, audio, win=8.0):
    """Whisper có bỏ sót lời không: tìm khoảng `win` giây nói liên tục (VAD) mà gần như không ra chữ nào.
    Trả về tổng số giây bị sót."""
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        ts = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=500))
    except Exception:  # noqa: BLE001
        return 0.0
    lost, t, end = 0.0, 0.0, len(audio) / 16000
    while t < end:
        sp = sum(max(0.0, min(x["end"] / 16000, t + win) - max(x["start"] / 16000, t)) for x in ts)
        n = sum(1 for w in words if t <= w["s"] < t + win)
        if sp >= 0.6 * win and n < 1.2 * sp:
            lost += sp
        t += win
    return lost


def fact_names(facts):
    """Tên riêng của căn (đường, phường, quận) lấy từ tin đăng."""
    out = []
    for k in ("street", "ward", "district"):
        v = (facts or {}).get(k)
        if v and not str(v).isdigit():
            out.append(str(v))
    return out


def whisper_prompt(cfg, facts):
    """Gợi ý cho Whisper: thêm tên đường / phường / quận của căn để Whisper khỏi nghe "Lũy Bán Bích" thành
    "lưỡi bắn bích", "Tân Phú" thành "Cân Phú" (bản Claude edit luôn đưa tên riêng vào gợi ý)."""
    base = (cfg["whisper"].get("prompt") or "").strip()
    names = [n for n in fact_names(facts) if n.lower() not in base.lower()]
    if facts and facts.get("price"):
        names.append(f"giá {_fmt(facts['price'])} tỷ")
    if not names:
        return base
    return (", ".join(names) + ". " + base).strip()


def _name_key(s):
    return strip_accents(s).lower()


# chữ thường gặp, không phải tên riêng nghe nhầm: "Bình Tân chứ không phải" từng thành "Bình Tân Phú", "ha quý anh chị" thành "Tân Quý anh chị"
THUONG = {"chứ", "ha", "nha", "và", "thưa", "là", "thì", "mà", "cho", "của", "cả", "đó", "đây", "ra", "có", "với", "tận", "cần"}


def fix_names(words, facts, log=None):
    """Sửa chữ Whisper nghe gần đúng tên riêng của căn: "lưỡi bắn bích" -> "Luỹ Bán Bích", "Cân Phú" -> "Tân Phú".
    So khớp từng cụm cùng số chữ, bỏ dấu, giống >= 75%, chỉ sai tối đa 1 chữ, không có chữ số. Chữ sai phải đọc lên gần
    giống ("rất là phù hợp" không được thành "rất Tân Phú hợp")."""
    import difflib
    from duong import syl_sim
    names = fact_names(facts)
    if not names or not words:
        return words
    toks = [norm_word(w["w"]) for w in words]
    done = 0
    for name in names:
        parts = name.split()
        n = len(parts)
        if n < 2:
            continue
        key = _name_key(name)
        i = 0
        while i + n <= len(words):
            seg = toks[i:i + n]
            if not all(seg):
                i += 1
                continue
            cand = " ".join(_name_key(x) for x in seg)
            same = sum(a == b for a, b in zip(cand.split(), key.split()))
            r = difflib.SequenceMatcher(None, cand, key).ratio()
            if r >= 0.75 and same >= n - 1 and not any(c.isdigit() for c in cand) \
                    and " ".join(seg) != name.lower() \
                    and all(syl_sim(x, y) >= (0.5 if n == 2 else 0.4) for x, y in zip(seg, parts) if _name_key(x) != _name_key(y)) \
                    and not (n == 2 and any(x in THUONG for x, y in zip(seg, parts) if _name_key(x) != _name_key(y))) \
                    and not (i and toks[i - 1] == "bình" and seg[0] == "tân") \
                    and not (seg[-1] == "quý" and i + n + 1 < len(words) and toks[i + n] in ("anh", "vị", "khách", "cô", "bà")) \
                    and not (seg[-1] == "phù" and i + n < len(words) and toks[i + n] == "hợp"):
                for j, p in enumerate(parts):
                    w = words[i + j]["w"]
                    tail = re.sub(r"^[\wÀ-ỹ]+", "", w)          # giữ dấu câu dính sau chữ
                    words[i + j]["w"] = p + tail
                done += 1
                i += n
                continue
            i += 1
    if done and log:
        log(f"Sửa {done} chỗ Whisper nghe sai tên đường / phường / quận theo tin đăng")
    return words


def stage_transcribe(workdir, log):
    S, cfg, o, W, H, FPS, tmp = _ctx(workdir)
    wav = os.path.join(tmp, "voice16k.wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", S["voice"], "-vn", "-ac", "1", "-ar", "16000", wav], log)
    facts = S.get("facts") or {}
    import speechfix
    import macdinh
    natural = macdinh.natural_prompt(facts, S.get("listing"))
    first = natural if cfg["whisper"].get("prompt_style") == "natural" else whisper_prompt(cfg, facts)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-"], capture_output=True).stdout
    import numpy as np
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    words, lost = [], 1e9
    for k, pr in enumerate((first, "" if first == natural else natural, "")):
        if k == 2 and first == natural:
            break
        got = speechfix.drop_hallucinations(transcribe(wav, dict(cfg, whisper=dict(cfg["whisper"], prompt=pr)), log), log)
        miss = missed_speech(got, audio)
        if miss < lost:
            words, lost = got, miss
        if miss < 4:
            break
        log(f"AI nghe sót khoảng {miss:.0f} giây lời nói" + (", nghe lại với gợi ý khác" if k < 2 else ""))
    words = speechfix.fix_words(words, cfg["whisper"].get("fix_words"), log)
    import duong
    words = duong.fix_speech(fix_names(words, facts, log), facts, log, S.get("listing"))
    words = speechfix.fix_price(words, facts, log)
    if facts:
        import houseinfo
        S["facts"] = facts = houseinfo.chon_kich_thuoc(facts, words, log)
    if (cfg.get("replace") or {}).get("tỷ") == "đồng":   # skill ghi "Đồng": "6.5 tỷ" đọc là "6 đồng 5"
        for a, b in zip(words, words[1:]):
            m = re.fullmatch(r"(\s*\d+)[.,](\d{1,2})", a["w"])
            k = re.fullmatch(r"(\s*)(?:tỷ|tỉ)([.,!?…]*)", b["w"])
            if m and k:
                a["w"], b["w"] = m.group(1), f"{k.group(1)}đồng {m.group(2)}{k.group(2)}"
    S["words"] = words
    _save(workdir, S)


def gian_hinh(aroll, gian, tmp, FPS, log):
    """Kéo giãn nhẹ hình quanh các chỗ giọng được nới thêm thời gian, để hình và tiếng vẫn khớp."""
    dst = os.path.join(tmp, "aroll_gian.mp4")
    them = "+".join(f"{n:.3f}*clip((T-{max(0.0, t - 0.9):.3f})/{t + 0.1 - max(0.0, t - 0.9):.3f},0,1)" for t, n in gian)
    run(["ffmpeg", "-y", "-v", "error", "-i", aroll, "-vf", f"setpts='PTS+({them})/TB',fps={FPS}", "-an",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", dst], log)
    return dst


def stage_cut(workdir, log):
    S, cfg, o, W, H, FPS, tmp = _ctx(workdir)
    voice, vinfo, words = S["voice"], S["vinfo"], S["words"]
    total = vinfo["duration"]
    snap = None
    if cfg["cut"].get("by_audio") and cfg["cut"].get("enabled", True):
        import macdinh
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(tmp, "voice16k.wav"), "-f", "s16le", "-"],
                             capture_output=True).stdout
        sound = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
        cfg["cut"]["_quiet"] = macdinh.quiet_gaps(sound, words, float(cfg["cut"]["max_gap"]), float(cfg["cut"].get("keep", 0.1)))
        snap = lambda t: macdinh.snap(sound, t)  # noqa: E731
        log(f"Đo âm thanh: thấy {len(cfg['cut']['_quiet'])} chỗ ngập ngừng / im lặng để cắt gọn")
    segs, new_words, new_dur = plan_cuts(words, total, cfg, log, snap)
    is_video = bool(vinfo.get("video"))
    voice_wav = os.path.join(tmp, "voice_cut.wav")
    aroll = os.path.join(tmp, "aroll.mp4")
    fc = []
    for i, (s, e) in enumerate(segs):
        d = e - s
        fa = min(0.012, d / 4)
        fc.append(f"[0:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS,"
                  f"afade=t=in:d={fa:.3f},afade=t=out:st={d - fa:.3f}:d={fa:.3f}[a{i}]")
    n = len(segs)
    if is_video:
        # One pass with select (not trim+concat): trim branches made ffmpeg keep
        # every decoded 1080p frame waiting for its segment (14 GB, OOM on 24 cuts).
        # fps first so frame counts match the audio exactly (iPhone video is VFR).
        sel = "+".join(f"between(t,{s:.3f},{e - 0.5 / FPS:.3f})" for s, e in segs)
        fc.append(f"[0:v]fps={FPS},select='{sel}',setpts=N/{FPS}/TB[vc]")
        fc.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]")
        fc.append(fit_filter("vc", "vout", vinfo["video"], W, H, FPS))
        fgf = os.path.join(tmp, "cut.txt")
        with open(fgf, "w") as f:
            f.write(";\n".join(fc))
        run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-filter_complex_script", fgf,
             "-map", "[vout]", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
             aroll, "-map", "[ac]", "-ar", "48000", "-ac", "2", voice_wav], log)
    else:
        fc.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ac]")
        fgf = os.path.join(tmp, "cut.txt")
        with open(fgf, "w") as f:
            f.write(";\n".join(fc))
        run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-filter_complex_script", fgf,
             "-map", "[ac]", "-ar", "48000", "-ac", "2", voice_wav], log)
    new_dur = probe(voice_wav)["duration"]
    fixes = []
    vf = cfg.get("voice_fix") or {}
    if vf.get("enabled") and S.get("facts") and new_words:
        try:
            import voice
            def check(a16):
                from faster_whisper import WhisperModel
                name = cfg["whisper"].get("model", "medium")
                if name not in _MODELS:
                    _MODELS.clear()
                    _MODELS[name] = WhisperModel(name, device="cpu", compute_type="int8",
                                                 cpu_threads=max(1, os.cpu_count() or 2))
                segs, _ = _MODELS[name].transcribe(a16, language=cfg["whisper"].get("language", "vi"), beam_size=5)
                return " ".join(x.text for x in segs)
            gian = []
            fixes = voice.apply_fixes(new_words, S["facts"], voice_wav, vf, tmp, log, check, gian)
            if gian:
                new_dur = probe(voice_wav)["duration"]
                moi, acc = [], 0.0       # độ dài từng đoạn cắt tính cả phần nới (face_light cộng dồn để biết chỗ nối)
                for s, e in segs:
                    moi.append((s, e + sum(n for t, n in gian if acc <= t < acc + e - s)))
                    acc += e - s
                segs = moi
                if is_video:
                    aroll = gian_hinh(aroll, gian, tmp, FPS, log)
                log(f"Sửa giọng: nới thêm {sum(n for _, n in gian):.2f}s ở {len(gian)} chỗ cho giá mới đọc trọn chữ")
        except Exception as e:  # noqa: BLE001
            log(f"CẢNH BÁO: sửa giọng bị lỗi, giữ nguyên giọng gốc ({e})")
    S.update(segs=segs, new_words=new_words, new_dur=new_dur, is_video=is_video,
             voice_wav=voice_wav, aroll=aroll, voice_fixes=fixes)
    _save(workdir, S)


def stage_mask(S, cfg, W, H, FPS, tmp, log):
    """Che số nhà / biển số / SĐT trên A-roll và cảnh trám (skill.json "mask")."""
    import extras
    mk = cfg.get("mask") or {}
    if mk.get("enabled") and S["is_video"] and mk.get("aroll", True):
        dst = os.path.join(tmp, "aroll_mask.mp4")
        try:
            n = extras.mask_video(S["aroll"], dst, mk, FPS, log)
            if n > 0 or (n == 0 and mk.get("boxes") and os.path.exists(dst)):
                S["aroll"] = dst
            log(f"Che số video chính: {max(n, 0)} chỗ" if n else "Che số video chính: không thấy số nhà / biển số")
        except Exception as e:  # noqa: BLE001
            log(f"CẢNH BÁO: che số video chính bị lỗi, video có thể còn lộ số ({e})")
    if not (mk.get("enabled") and mk.get("broll", True)):
        return
    out = []
    for i, (f, fi) in enumerate(S["fillers"]):
        fi = dict(fi, name=fi.get("name") or os.path.basename(f))   # tên gốc, để tìm cảnh theo địa danh sau khi che
        try:
            if fi["kind"] == "video":
                L = min(fi["duration"] or 12.0, float(mk.get("broll_max_sec", 20)))
                norm = os.path.join(tmp, f"fill{i}.mp4")
                cg = card_geom(cfg)
                vf = (cover_filter("0:v", "fv", fi["video"], cg[2], cg[3], FPS) if cg
                      else fit_filter("0:v", "fv", fi["video"], W, H, FPS))
                run(["ffmpeg", "-y", "-v", "error", "-t", f"{L:.2f}", "-i", f, "-filter_complex",
                     vf, "-map", "[fv]", "-an",
                     "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", norm], log)
                dst = os.path.join(tmp, f"fill{i}_mask.mp4")
                n = extras.mask_video(norm, dst, dict(mk, boxes=[], every=max(0.5, float(mk.get("every", 0.25)))),
                                      FPS, log)
                use = dst if n > 0 else norm
                pi = probe(use)
                fi = dict(fi, duration=pi["duration"], video=pi["video"])
                f = use
                if n > 0:
                    log(f"Che số cảnh trám {os.path.basename(S['fillers'][i][0])}: {n} chỗ")
            elif fi["kind"] == "image":
                dst = os.path.join(tmp, f"fill{i}_mask.jpg")
                n = extras.mask_image(f, dst, mk)
                if n > 0:
                    f = dst
                    log(f"Che số ảnh {os.path.basename(S['fillers'][i][0])}: {n} chỗ")
        except Exception as e:  # noqa: BLE001
            log(f"CẢNH BÁO: che số cảnh trám {os.path.basename(f)} bị lỗi ({e})")
        out.append([f, fi])
    S["fillers"] = out


def stage_broll(workdir, log):
    S, cfg, o, W, H, FPS, tmp = _ctx(workdir)
    if (cfg.get("mask") or {}).get("enabled"):
        stage_mask(S, cfg, W, H, FPS, tmp, log)
        _save(workdir, S)
    if (cfg.get("face_light") or {}).get("enabled"):
        import macdinh
        try:
            macdinh.face_light(S, cfg, W, H, FPS, tmp, log)
            _save(workdir, S)
        except Exception as e:  # noqa: BLE001
            log(f"Sáng mặt: bị lỗi, giữ nguyên ({e})")
    fillers, new_dur, is_video, aroll = S["fillers"], S["new_dur"], S["is_video"], S["aroll"]
    bl = cfg["broll"]
    overlays = []
    if not is_video:
        if not fillers:
            raise RuntimeError("Voice gốc chỉ có âm thanh nhưng thư mục không có cảnh trám (video/ảnh).")
        # Dựng nền hình bằng cảnh trám nối tiếp nhau
        montage = os.path.join(tmp, "montage.mp4")
        seq, t, k = [], 0.0, 0
        Lfill = float(bl.get("fill_length", 3.5))
        while t < new_dur + 0.5 and k < 400:
            f, fi = fillers[k % len(fillers)]
            rnd = k // len(fillers)
            if fi["kind"] == "video":
                L = min(max(Lfill, 2.0), fi["duration"]) if fi["duration"] > 0.5 else Lfill
                off = (rnd * L) % max(0.01, fi["duration"] - L) if fi["duration"] > L else 0
            else:
                L, off = Lfill, 0
            seq.append((f, fi, off, L))
            t += L
            k += 1
        minp, mfc = [], []
        for i, (f, fi, off, L) in enumerate(seq):
            if fi["kind"] == "image":
                minp += ["-loop", "1", "-t", f"{L:.2f}", "-i", f]
                mfc.append(image_filter(f"{i}:v", f"m{i}", f, W, H, FPS, L))
            else:
                minp += ["-ss", f"{off:.2f}", "-t", f"{L:.2f}", "-i", f]
                mfc.append(fit_filter(f"{i}:v", f"f{i}", fi["video"], W, H, FPS))
                mfc.append(f"[f{i}]trim=duration={L:.2f},setpts=PTS-STARTPTS[m{i}]")
        mfc.append("".join(f"[m{i}]" for i in range(len(seq))) + f"concat=n={len(seq)}:v=1:a=0[mv]")
        mf = os.path.join(tmp, "montage.txt")
        with open(mf, "w") as fh:
            fh.write(";\n".join(mfc))
        run(["ffmpeg", "-y", "-v", "error"] + minp + ["-filter_complex_script", mf, "-map", "[mv]",
             "-t", f"{new_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", montage], log)
        base = montage
        log(f"Dựng nền từ {len(seq)} đoạn cảnh trám")
    else:
        base = aroll
        if bl.get("enabled", True) and fillers:
            if bl.get("placement", "smart") == "every":
                t = float(bl.get("start", 3.0))
                k = 0
                while t + float(bl["length"]) < new_dur - 1.5 and k < 60:
                    f, fi = fillers[k % len(fillers)]
                    L = float(bl["length"]) if fi["kind"] == "video" else float(bl.get("image_length", 2.1))
                    if fi["kind"] == "video" and fi["duration"] < L:
                        L = max(1.0, fi["duration"])
                    overlays.append((f, fi, t, L, (k // len(fillers)) * L))
                    t += float(bl["every"])
                    k += 1
            else:
                form_t = form_time(S["new_words"], new_dur, cfg)
                force = [(a, b) for a, b, _, _ in S.get("voice_fixes") or []] \
                    if (cfg.get("voice_fix") or {}).get("cover", True) else []
                overlays = None
                if bl.get("match", True):
                    try:
                        import brollmatch
                        scenes = [brollmatch.scene_scores(f, fi["kind"], fi.get("duration") or 0.0, log,
                                                          bool(bl.get("amenity")), bool(bl.get("exact")))
                                  for f, fi in fillers]
                        if bl.get("name_match") == "auto":
                            scenes = [brollmatch.name_scene(fi.get("name") or f, sc) for (f, fi), sc in zip(fillers, scenes)]
                        if any(scenes):
                            for (f, _), sc in zip(fillers, scenes):
                                if sc:
                                    top = sorted(sc.items(), key=lambda x: -x[1])[:2]
                                    log(f"Cảnh trám {os.path.basename(f)}: " +
                                        ", ".join(f"{k} {v:.0%}" for k, v in top))
                            ws = sorted(S["new_words"], key=lambda w: w["s"])
                            pauses = [(a["e"] + b["s"]) / 2 for a, b in zip(ws, ws[1:]) if b["s"] - a["e"] >= 0.12]

                            def snap(t, lo, hi):
                                c = [p_ for p_ in pauses if lo <= p_ <= hi]
                                return min(c, key=lambda p_: abs(p_ - t)) if c else t
                            overlays = brollmatch.plan(S["new_words"], new_dur, form_t, fillers, scenes, bl, snap,
                                                       log, force)
                    except Exception as e:  # noqa: BLE001
                        log(f"B-roll khớp lời bị lỗi ({e}), dùng cách rải đều")
                        overlays = None
                if overlays is None:
                    overlays = plan_broll(S["new_words"], new_dur, form_t, fillers, bl, log, force)
            log(f"Chèn {len(overlays)} cảnh trám vào video: " +
                ", ".join(f"{os.path.basename(o[0])} {o[2]:.1f}–{o[2] + o[3]:.1f}s" for o in overlays))
    if overlays:
        import motion
        cg = card_geom(cfg)

        def nen(inp, out):
            if not cg:
                return f"[{inp}]null[{out}]"
            return card_bg_filter(inp, out + "b", cfg, W, H) + \
                f";[{out}b]crop={cg[2]}:{cg[3]}:{cg[0]}:{cg[1]}[{out}]"
        if (bl.get("split") or {}).get("enabled") and is_video and not cg:
            import phatnhangon
            overlays = phatnhangon.split_top(overlays, S["new_words"], base, cfg,
                                             lambda j, i, o_: broll_source(j, overlays[j], i, o_, cfg, W, H, FPS), tmp, log)
        cover = [(a, b) for a, b, _, _ in S.get("voice_fixes") or []] \
            if (cfg.get("voice_fix") or {}).get("cover", True) else []
        overlays = motion.chuyen_canh(base, overlays, cfg,
                                      lambda j, i, o_: broll_source(j, overlays[j], i, o_, cfg, W, H, FPS),
                                      nen, tmp, log, cover)
    if (cfg.get("big_number") or {}).get("enabled") and is_video and not card_geom(cfg):
        import moigioiduy
        try:
            overlays = moigioiduy.behind(S, cfg, base, overlays, W, H, FPS, tmp, log)
        except Exception as e:  # noqa: BLE001
            log(f"Số sau người: bị lỗi, dùng nhãn thường ({e})")
    S.update(base=base, overlays=overlays)
    _save(workdir, S)


def stage_render(workdir, log, on_pct=lambda p: None):
    S, cfg, o, W, H, FPS, tmp = _ctx(workdir)
    new_words, new_dur, base, voice_wav, overlays = (S["new_words"], S["new_dur"], S["base"],
                                                     S["voice_wav"], S["overlays"])
    cleaned = False
    if cfg["audio"].get("target_lufs") is not None and cfg["audio"].get("level", True):
        try:   # câu nói nhỏ kéo lên, câu to kéo xuống, rồi mới chỉnh cả video về đúng độ to TikTok
            import macdinh
            if cfg["audio"].get("denoise") == "ai":
                got = macdinh.clean_voice(voice_wav, os.path.join(tmp, "voice_clean.wav"), log,
                                          float(cfg["audio"].get("denoise_db", 14)))
                cleaned, voice_wav = got != voice_wav, got
            voice_wav = macdinh.level_voice(voice_wav, os.path.join(tmp, "voice_level.wav"), log)
        except Exception as e:  # noqa: BLE001
            log(f"Âm lượng giọng: không chỉnh đều được, giữ giọng gốc ({e})")
    highlights = find_highlights(new_words)
    if S.get("facts"):
        import houseinfo
        highlights = houseinfo.merge(highlights, S["facts"])
    if str(cfg.get("title", {}).get("style", "")).startswith("mgd_"):
        import duong
        highlights = duong.pick_spoken(highlights, log)
        if (S.get("facts") or {}).get("cap4"):
            highlights.append({"kind": "cap4", "t": 0.0, "text": "Cấp 4", "src": "info"})
    strong = next((h for h in highlights if h["kind"] == "strong"), None)
    if new_words and (not strong or strong.get("loai") == "SÁT MẶT TIỀN"):
        # tin đăng không nói loại nhà / loại hẻm: lấy theo lời người review ("hẻm ô tô luôn") cho chữ đỏ ở form
        import houseinfo
        said = houseinfo.house_type(houseinfo.strip_distance(" ".join(w["w"] for w in new_words).lower()))
        if said and not strong:
            highlights.append({"kind": "strong", "t": 0.0, "text": said[0], "loai": said[1], "src": "speech"})
        elif said and said[1].startswith("HẺM"):
            strong["loai"] = said[1]
    if highlights:
        log("Chữ nhấn: " + ", ".join(h["text"] for h in highlights[:8]))
    ass = os.path.join(tmp, "subs.ass")
    form_t = form_time(new_words, new_dur, cfg)
    form_png = os.path.join(tmp, "form.png")
    import extras
    frame = cfg["form"].get("frame")
    if frame and not os.path.isabs(frame):
        frame = os.path.join(HERE, frame)
    face_y = None
    mgd = False
    if cfg["title"].get("enabled") and cfg["title"].get("style") in ("mgd_selfie", "mgd_toan_than"):
        import moigioiduy
        mgd = True
    if mgd:
        if form_t is not None:
            face_y = extras.face_top(base, [form_t + x for x in (0.4, 1.5, 3.0, 4.5) if form_t + x < new_dur])
            ok = moigioiduy.make_form(S, cfg, highlights, form_png, face_y, tmp, log, cuoi=True)
    elif form_t is not None and cfg["form"].get("style") == "chi_hang":
        import chihang
        face_y = extras.face_top(base, [form_t + x for x in (0.4, 1.5, 3.0, 4.5) if form_t + x < new_dur])
        ok = chihang.make_form(S, cfg, highlights, form_png, face_y, log)
    elif form_t is not None and cfg["form"].get("style") == "hieu_thich_nha":
        import hieuthichnha
        ok = hieuthichnha.make_form(cfg, highlights, form_png, base,
                                    [form_t + x for x in (0.2, 0.8, 1.4, 2.0) if form_t + x < new_dur - 0.05], log,
                                    S.get("facts"), new_words)
    elif form_t is not None and cfg["form"].get("style") == "phat_nha_ngon" and frame and os.path.exists(frame):
        import phatnhangon
        face_y = extras.face_top(base, [form_t + x for x in (0.4, 1.5, 3.0, 4.5) if form_t + x < new_dur])
        ok = phatnhangon.make_form(cfg, form_png, frame, face_y, log)
    elif form_t is not None and frame and os.path.exists(frame):
        face_y = extras.face_top(base, [form_t + 0.4, form_t + 1.2, form_t + 2.0, form_t + 3.0])
        ok = extras.make_form_eva(highlights, cfg, form_png, cfg["_fonts_dirs"], frame, face_y, log)
    else:
        ok = form_t is not None and make_form_png(highlights, cfg, form_png, FONTS_DIR)
    if form_t is not None and not ok:
        log("Form cuối: không nghe được thông tin nhà nên bỏ qua form")
        form_t = None
    elif form_t is not None:
        log(f"Form cuối hiện từ giây {form_t:.1f}")
    import extras
    fdirs = cfg["_fonts_dirs"]
    sdirs = cfg.get("_skill_dirs") or [HERE]
    tit = cfg["title"]
    title_end = 0.0
    if tit.get("enabled") and (tit.get("lines") or tit.get("auto")):
        title_end = ((form_t if form_t else new_dur) - 0.05) if tit.get("until_form") \
            else min(float(tit.get("duration", 5)), new_dur - 0.5)
    cards = []   # (t0, t1, png, kind, extra)
    busy = []
    pc = cfg.get("price_box") or {}
    if pc.get("enabled"):
        w = extras.price_window(highlights, title_end, form_t, new_dur, pc)
        if w:
            png = os.path.join(tmp, "price.png")
            extras.make_price_png(w[2], highlights, cfg, png, fdirs)
            cards.append((w[0], w[1], png, "price", None))
            busy.append((w[0], w[1]))
            log(f"Khung giá: {w[2]['text']} lúc {w[0]:.1f}s")
        else:
            log("Khung giá: không nghe được giá nên bỏ qua")
    mc = cfg.get("map") or {}
    if mc.get("enabled"):
        w = extras.map_window(highlights, title_end, form_t, new_dur, mc, busy)
        if w:
            png = os.path.join(tmp, "map.png")
            try:
                geo = extras.make_map_png(highlights, cfg, png, fdirs, log)
            except Exception as e:  # noqa: BLE001
                geo = False
                log(f"Bản đồ: lỗi ({e}), bỏ qua")
            if geo:
                cards.append((w[0], w[1], png, "map", geo))
                busy.append((w[0], w[1]))
                log(f"Bản đồ lúc {w[0]:.1f}s")
        else:
            log("Bản đồ: không nghe được tên đường / quận nên bỏ qua")
    scd = cfg.get("spec_card") or {}
    if scd.get("enabled"):
        w = extras.spec_window(highlights, title_end, form_t, new_dur, scd, busy)
        if w:
            png = os.path.join(tmp, "spec.png")
            full = extras.make_spec_png(w[2], cfg, png, fdirs, sdirs)
            cards.append((w[0], w[1], png, "spec", full))
            busy.append((w[0], w[1]))
            log("Thẻ thông số: " + ", ".join(f"{a} {b}" for a, b in w[2]) + f" lúc {w[0]:.1f}s")
        else:
            log("Thẻ thông số: chưa đủ thông số nên bỏ qua")
    if mgd:
        cards += moigioiduy.plan(S, cfg, highlights, base, form_t, tmp, log)
        overlays = moigioiduy.bo_canh_bi_the_che(overlays, cards, S, log)
    if tit.get("enabled") and tit.get("style") == "chi_hang":
        import chihang
        chihang.plan(S, cfg, highlights, base, form_t, log)
    if tit.get("enabled") and tit.get("style") == "cuong":
        import cuong
        cards += cuong.plan(S, cfg, highlights, base, form_t, tmp, log)
    if tit.get("enabled") and tit.get("style") == "the_do":
        import hoang
        cards += hoang.plan(S, cfg, highlights, base, tmp, log)
    if tit.get("enabled") and tit.get("style") == "tram":
        import moigioiduy
        import tram
        cards += tram.plan(S, cfg, highlights, base, form_t, tmp, log)
        kin = [(t0, t1, "", "mgd", None) for t0, t1, _, k, ex in cards if k == "tram" and ex.get("kin")]
        overlays = moigioiduy.bo_canh_bi_the_che(tram.doi_canh_tram(overlays, kin, S, log), kin, S, log)
    boards = []
    mgc = cfg.get("mograph") or {}
    faces, covered = [], [(ov[2], ov[2] + ov[3]) for ov in overlays] if not card_geom(cfg) else []
    if tit.get("dodge_face") or mgc.get("dodge_face"):
        import macdinh
        faces = macdinh.main_faces(base, log)
        if tit.get("dodge_face") and tit.get("enabled"):
            macdinh.dodge_title(cfg, faces, covered, log)
    if mgc.get("enabled") or (cfg["emphasis"].get("enabled") and cfg["emphasis"].get("style") == "board"):
        import mograph
        pts = mograph.find_points(new_words, highlights, S.get("facts") or {}, bool(mgc.get("must")))
        blocked = list(busy)
        if card_geom(cfg):   # B-roll dạng thẻ nằm cùng chỗ với thẻ motion: không chồng lên nhau
            blocked += [(t0, t0 + L) for _, _, t0, L, _ in overlays]
        emp_on = cfg["emphasis"].get("enabled") and cfg["emphasis"].get("style") == "board"
        pts = [p for p in pts if p["kind"].startswith("mg_") or emp_on]
        boards = mograph.schedule(pts, title_end, form_t, new_dur, mgc, cfg["emphasis"], blocked)
        if mgc.get("dodge_face"):
            macdinh.dodge_cards(boards, cfg, faces, covered, log)
        import motion
        dong = motion.the_dong(boards, highlights, S.get("facts") or {}, cfg, tmp, fdirs, log)
        for j, it in enumerate(boards):
            if not it["kind"].startswith("mg_"):
                continue
            if j in dong:
                cards.append((it["t0"], it["t1"], "", "mg", dong[j]))
                continue
            png = os.path.join(tmp, f"mg{j}.png")
            if mograph.draw_card(it, highlights, S.get("facts") or {},
                                 dict(cfg, mograph=dict(mgc, y=it.get("y", mgc.get("y", 190)))), png, fdirs):
                cards.append((it["t0"], it["t1"], png, "mg", None))
        log("Thẻ motion / chữ nhấn: " + (", ".join(
            f"{it['kind'][3:] if it['kind'].startswith('mg_') else it['main']} {it['t0']:.1f}s" for it in boards)
            or "không có"))
    cfg["_facts"] = S.get("facts") or {}
    cfg["_hook_seed"] = os.path.basename(S.get("voice") or "") + "|" + str((S.get("facts") or {}).get("street", ""))
    import aititle
    cfg["_ai_title"] = aititle.make(S, cfg, highlights, log)
    if tit.get("enabled") and tit.get("style") == "phat_nha_ngon":
        import phatnhangon
        phatnhangon.face_shift(base, new_dur, float(tit.get("duration", 8)), cfg, highlights, log)
    if cfg["subtitles"].get("enabled") and cfg["subtitles"].get("style") == "hieu_thich_nha":
        import hieuthichnha
        try:
            hieuthichnha.faces(base, new_words, cfg, fact_names(cfg["_facts"]), overlays, form_t, new_dur, log, highlights)
        except Exception as e:  # noqa: BLE001
            log(f"Né mặt: bỏ qua ({e})")
    info = build_ass(new_words, new_dur, cfg, highlights, ass, form_t, busy, boards)
    if info.get("hook"):
        log(f"Câu hook tự ghép: {info['hook']}")
    out = os.path.join(workdir, "video_edit.mp4")
    ins = ["-i", base, "-i", voice_wav]
    fg = ["[0:v]setpts=PTS-STARTPTS[b0]"]
    cur = "b0"
    idx = 2
    cg = card_geom(cfg)
    if cg and overlays:
        # nền khi hiện thẻ B-roll: chính video người nói, làm mờ + tối nhẹ
        en = "+".join(f"between(t,{t0:.3f},{t0 + L:.3f})" for _, _, t0, L, _ in overlays)
        fg.append("[b0]split[b0m][b0c];" + card_bg_filter("b0c", "b0bl", cfg, W, H))
        fg.append(f"[b0m][b0bl]overlay=0:0:enable='{en}'[b0x]")
        cur = "b0x"
    for j, ov in enumerate(overlays):
        t0, L = ov[2], ov[3]
        src, flt = broll_source(j, ov, f"{idx}:v", f"q{j}", cfg, W, H, FPS)
        ins += src
        fg.append(flt)
        fg.append(f"[q{j}]setpts=PTS-STARTPTS+{t0:.3f}/TB[o{j}]")
        pos = f"{cg[0]}:{cg[1]}" if cg else "0:0"
        fg.append(f"[{cur}][o{j}]overlay={pos}:enable='between(t,{t0:.3f},{t0 + L:.3f})':eof_action=pass[c{j}]")
        cur = f"c{j}"
        idx += 1
    g = cfg["grade"]
    grade = g.get("filter") or GRADES.get(g.get("preset", "natural"), GRADES["natural"])
    fg.append(f"[{cur}]{grade},format=yuv420p[gr]")
    cur = "gr"
    # khung giá, bản đồ, thẻ thông số (nằm trên video, dưới logo/phụ đề)
    for j, (t0, t1, png, kind, extra) in enumerate(cards):
        L = t1 - t0
        if kind == "map":
            big, size = extra["big"], extra["size"]
            N = max(2, int(L * FPS))
            ins += ["-loop", "1", "-t", f"{L:.3f}", "-i", png.replace(".png", "_big.png")]
            fg.append(f"[{idx}:v]scale={big}:{big},zoompan=z='1.28-0.28*min(1,on/{int(0.9 * FPS)})':"
                      f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={size}x{size}:fps={FPS},"
                      f"format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[mz{j}]")
            idx += 1
            ins += ["-loop", "1", "-t", f"{L:.3f}", "-i", png.replace(".png", "_mask.png")]
            fg.append(f"[{idx}:v]format=gray,setpts=PTS-STARTPTS+{t0:.3f}/TB[mm{j}]")
            fg.append(f"[mz{j}][mm{j}]alphamerge,fade=t=in:st={t0:.3f}:d=0.25:alpha=1,"
                      f"fade=t=out:st={t1 - 0.25:.3f}:d=0.25:alpha=1[mp{j}]")
            fg.append(f"[{cur}][mp{j}]overlay={extra['x']}:{extra['y']}:enable='between(t,{t0:.3f},{t1:.3f})'"
                      f":eof_action=pass[cm{j}]")
            cur = f"cm{j}"
            idx += 1
        if kind in ("mg", "tram") and extra:   # thẻ chữ động: chuyển động đã có sẵn trong khung hình
            ins += ["-framerate", str(extra["fps"]), "-start_number", str(extra["start"]),
                    "-t", f"{extra['n'] / extra['fps']:.4f}", "-i", extra["mau"]]
            fg.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[cd{j}]")
            fg.append(f"[{cur}][cd{j}]overlay=0:{extra['y']}:enable='between(t,{t0:.3f},{t1:.3f})'"
                      f":eof_action=pass[cc{j}]")
            cur = f"cc{j}"
            idx += 1
            continue
        if kind == "bando":   # bản đồ kín khung (Môi Giới Duy): nền phóng chậm quanh ghim, ghim rơi xuống, tên đường trượt vào
            n, ty = max(2, int(L * FPS)), extra["tam"]
            ra = f"fade=t=out:st={t1 - 0.25:.3f}:d=0.25:alpha=1"
            bat = f"enable='between(t,{t0:.3f},{t1:.3f})':eof_action=pass"
            for k, (tep, vao, y) in enumerate((
                    (png, f"zoompan=z='1+0.10*on/{n}':x='iw/2-iw/zoom/2':y='ih*{ty:.4f}*(1-1/zoom)':d=1:s={W}x{H}:fps={FPS},format=rgba,"
                          f"setpts=PTS-STARTPTS+{t0:.3f}/TB,fade=t=in:st={t0:.3f}:d=0.25:alpha=1", "0"),
                    (extra["chu"], f"format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB,fade=t=in:st={t0:.3f}:d=0.25:alpha=1", "0"),
                    (extra["ghim"], f"format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB,fade=t=in:st={t0 + 0.3:.3f}:d=0.12:alpha=1",
                     f"'{extra['ghim_y']}-320*pow(max(0,1-(t-{t0 + 0.3:.3f})/0.28),2)"
                     f"-26*between(t,{t0 + 0.58:.3f},{t0 + 0.80:.3f})*sin(PI*(t-{t0 + 0.58:.3f})/0.22)'"))):
                ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{L:.3f}", "-i", tep]
                fg.append(f"[{idx}:v]{vao},{ra}[bd{j}_{k}]")
                fg.append(f"[{cur}][bd{j}_{k}]overlay=0:{y}:{bat}[bo{j}_{k}]")
                cur = f"bo{j}_{k}"
                idx += 1
            continue
        if kind == "cg":   # thẻ anh Cường: từng lớp cắt sát hình, hiện dần + trượt nhẹ vào chỗ
            ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{L:.3f}", "-i", png]
            fin = extra["fin"]
            vao = f"fade=t=in:st={t0:.3f}:d={fin}:alpha=1," if fin else ""
            fg.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB,{vao}"
                      f"fade=t=out:st={t1 - 0.15:.3f}:d=0.15:alpha=1[cd{j}]")
            con = f"pow(max(0,1-(t-{t0:.3f})/0.22),2)"
            fg.append(f"[{cur}][cd{j}]overlay=x='{extra['x']}+({extra['dx']})*{con}':y='{extra['y']}+({extra['dy']})*{con}'"
                      f":enable='between(t,{t0:.3f},{t1:.3f})':eof_action=pass[cc{j}]")
            cur = f"cc{j}"
            idx += 1
            continue
        ins += ["-loop", "1", "-t", f"{L:.3f}", "-i", png]
        fade_in = 0.2 if kind == "spec" and extra else 0.3
        fg.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB,"
                  f"fade=t=in:st={t0:.3f}:d={fade_in}:alpha=1,fade=t=out:st={t1 - 0.25:.3f}:d=0.25:alpha=1[cd{j}]")
        xexp, yexp = "0", "0"
        if kind == "price":   # trượt từ trái vào
            xexp = f"'if(lt(t-{t0:.3f},0.3),-W+W*(t-{t0:.3f})/0.3,0)'"
        if kind == "mg":      # thẻ motion: rơi nhẹ từ trên xuống rồi nảy
            yexp = (f"'if(lt(t-{t0:.3f},0.22),-70*(1-(t-{t0:.3f})/0.22),"
                    f"if(lt(t-{t0:.3f},0.36),10*sin(PI*(t-{t0:.3f}-0.22)/0.14),0))'")
        fg.append(f"[{cur}][cd{j}]overlay=x={xexp}:y={yexp}:enable='between(t,{t0:.3f},{t1:.3f})':eof_action=pass[cc{j}]")
        cur = f"cc{j}"
        idx += 1
    if form_t is not None:
        frame_png = form_png.replace(".png", "_frame.png")
        if cfg["form"].get("animate", True) and os.path.exists(frame_png):
            # giống mẫu: khung hiện trước (quét từ giữa ra), chữ hiện sau 0.3s, rồi chữ hơi bật lên
            txt_png = extras.form_text_layer(form_png, frame_png, form_png.replace(".png", "_text.png"))
            ins += ["-loop", "1", "-i", frame_png]
            fg.append(f"[{idx}:v]format=rgba,fade=t=in:st={form_t:.3f}:d=0.3:alpha=1[fmf]")
            fg.append(f"[{cur}][fmf]overlay=0:0:enable='gte(t,{form_t:.3f})':shortest=1[fmo1]")
            idx += 1
            t2 = form_t + 0.3
            ins += ["-loop", "1", "-i", txt_png]
            fg.append(f"[{idx}:v]format=rgba,fade=t=in:st={t2:.3f}:d=0.3:alpha=1[fmt]")
            fg.append(f"[fmo1][fmt]overlay=0:'if(lt(t-{t2:.3f},0.3),18*(1-(t-{t2:.3f})/0.3),0)':"
                      f"enable='gte(t,{t2:.3f})':shortest=1[fmo]")
            idx += 1
        else:
            ins += ["-loop", "1", "-i", form_png]
            fin = max(0.01, float(cfg["form"].get("fade", 0.35)))
            fg.append(f"[{idx}:v]format=rgba,fade=t=in:st={form_t:.3f}:d={fin:.2f}:alpha=1[fm]")
            truot = float(cfg["form"].get("slide", 0) or 0)    # bảng lướt từ mép trái vào, chậm dần
            fx = f"'-W*pow(max(0,1-(t-{form_t:.3f})/{truot:.2f}),3)'" if truot > 0 else "0"
            fg.append(f"[{cur}][fm]overlay={fx}:0:enable='gte(t,{form_t:.3f})':shortest=1[fmo]")
            idx += 1
        cur = "fmo"
    cv = cfg.get("cover") or {}
    if cv.get("enabled"):
        # khung bìa ngay đầu video (mẫu Môi Giới Duy): TikTok / Facebook mặc định lấy khung đầu làm ảnh bìa
        try:
            import moigioiduy
            cpng = os.path.join(tmp, "bia.png")
            ftop = extras.face_top(base, [0.0, 0.1])
            if cv.get("style") == "tram":
                import tram
                co_bia = tram.lam_bia(S, cfg, highlights, cpng, ftop, log)
            else:
                co_bia = moigioiduy.make_form(S, cfg, highlights, cpng, ftop, tmp, log)
            if co_bia:
                cd = float(cv.get("duration", 0.1))
                ins += ["-loop", "1", "-t", f"{cd + 0.1:.3f}", "-i", cpng]
                fg.append(f"[{idx}:v]format=rgba[bia]")
                fg.append(f"[{cur}][bia]overlay=0:0:enable='lt(t,{cd - 0.004:.3f})':eof_action=pass[biao]")
                cur = "biao"
                idx += 1
                with open(os.path.join(workdir, "bia_giay"), "w") as fh:
                    fh.write("0")
                log(f"Ảnh bìa nằm trong {cd:.1f} giây đầu video")
        except Exception as e:  # noqa: BLE001
            log(f"Ảnh bìa đầu video: bị lỗi, bỏ qua ({e})")
    lg = cfg["logo"]
    if lg.get("file") and not os.path.isabs(lg["file"]) and os.path.exists(os.path.join(HERE, lg["file"])):
        lg["file"] = os.path.join(HERE, lg["file"])
    if lg.get("file") and os.path.exists(lg["file"]):
        ins += ["-loop", "1", "-i", lg["file"]]
        op = float(lg.get("opacity", 0.4))
        fg.append(f"[{idx}:v]scale={int(lg['width'])}:-1,format=rgba,colorchannelmixer=aa={op:.2f}[lg]")
        fg.append(f"[{cur}][lg]overlay=(W-w)/2:{int(lg['y'])}-h/2:shortest=1[lgo]")
        cur = "lgo"
        idx += 1
    allf = os.path.join(tmp, "fonts")
    fonts_opt = f"fontsdir={ffpath(allf)}"
    fade = float(cfg["ending"].get("fade", 0.3))
    fg.append(f"[{cur}]subtitles=filename={ffpath(ass)}:{fonts_opt},"
              f"fade=t=out:st={max(0, new_dur - fade):.3f}:d={fade:.3f}[vout]")
    a = cfg["audio"]
    af = []
    if a.get("denoise", True):
        af.append("highpass=f=70" if cleaned else "highpass=f=70,afftdn=nr=10:nf=-45")   # lọc 2 lần là méo giọng
    if a.get("clear"):
        import macdinh
        af.append(macdinh.CLEAR)
    af.append("acompressor=threshold=-20dB:ratio=3:attack=5:release=120")
    if a.get("target_lufs") is not None:   # đo trước rồi chỉnh đúng 1 mức: giọng đều, không phập phồng
        import macdinh
        lim = "alimiter=limit=0.8:attack=3:release=60:level=false"
        gain = macdinh.loudness_gain(voice_wav, af, float(a["target_lufs"]), log, lim)
        af.append(f"volume={gain:.2f}dB,{lim}")
    elif a.get("loudnorm", True):
        af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    af.append(f"afade=t=out:st={max(0, new_dur - fade):.3f}:d={fade:.3f}")
    fg.append("[1:a]" + ",".join(af) + ",aresample=48000[voice]")
    if a.get("music") and os.path.exists(a["music"]):
        ins += ["-stream_loop", "-1", "-i", a["music"]]
        fg.append(f"[{idx}:a]volume={float(a.get('music_db', -22))}dB,atrim=0:{new_dur:.3f},"
                  f"afade=t=out:st={max(0, new_dur - 1.5):.3f}:d=1.5,aresample=48000[mus]")
        fg.append("[voice][mus]amix=inputs=2:duration=first:normalize=0[aout]")
        idx += 1
    else:
        fg.append("[voice]anull[aout]")
    sc = cfg.get("sfx") or {}
    if sc.get("enabled"):
        times = {"title": info["title"], "emphasis": info["emphasis"],
                 "broll": [ov[2] for ov in overlays],
                 "form": [form_t] if form_t is not None else []}
        times.update(info.get("sfx") or {})
        for t0, t1, png, kind, extra in cards:
            if kind == "cg" and not extra["main"]:
                continue   # lớp chữ của cùng một thẻ: không kêu thêm tiếng
            if kind == "tram":
                continue   # tiếng của từng mảnh đã có trong info["sfx"]
            times.setdefault(kind, []).append(t0)
        evs = extras.sfx_events(sc, times, sdirs)
        if evs:
            fg[-1] = fg[-1].replace("[aout]", "[amain]")
            labels = []
            for k, (t, f, db, trim) in enumerate(evs):
                ins += ["-i", f]
                tr = f"atrim=0:{trim:.3f}," if trim > 0 else ""
                ms = int(t * 1000)
                fg.append(f"[{idx}:a]{tr}aresample=48000,aformat=channel_layouts=stereo,volume={db:.1f}dB,"
                          f"adelay={ms}|{ms}[sx{k}]")
                labels.append(f"[sx{k}]")
                idx += 1
            fg.append("[amain]" + "".join(labels) +
                      f"amix=inputs={len(labels) + 1}:duration=first:normalize=0,alimiter=limit=" +
                      ("0.83:level=false" if a.get("target_lufs") is not None else "0.95") + "[aout]")
            log("SFX: " + ", ".join(f"{os.path.splitext(os.path.basename(f))[0]}@{t:.1f}s" for t, f, _, _ in evs))
    # các font trong skill ZIP: copy chung vào 1 thư mục để libass thấy
    os.makedirs(allf, exist_ok=True)
    for d in cfg["_fonts_dirs"]:
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.lower().endswith((".ttf", ".otf")):
                    shutil.copy(os.path.join(d, fn), os.path.join(allf, fn))
    # ghi nhãn màu SDR bt709 vào khung hình; chỉ đặt -color_trc ở lệnh xuất thì ffmpeg vẫn ghi "unknown"
    fg.append("[vout]setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709[vxuat]")
    fgs = ";\n".join(fg)
    fgfile = os.path.join(tmp, "render.txt")
    with open(fgfile, "w") as fh:
        fh.write(fgs)
    cmd = ["ffmpeg", "-y", "-v", "error"] + ins + [
        "-filter_complex_script", fgfile, "-map", "[vxuat]", "-map", "[aout]",
        "-t", f"{new_dur:.3f}", "-r", str(FPS)] + BAN_A_NEN + [out]
    run_ffmpeg_progress(cmd, new_dur, on_pct, log)
    pi = probe(out)
    v = pi["video"] or {}
    log(f"Thành phẩm: {v.get('w')}x{v.get('h')}, {pi['duration']:.1f}s, "
        f"{os.path.getsize(out) / 1e6:.1f} MB")
    log("Chuẩn xuất: " + " | ".join(run(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,pix_fmt,color_space,color_transfer,color_primaries,avg_frame_rate,bit_rate",
        "-of", "csv=p=0", out]).split()))
    if a.get("target_lufs") is not None:
        macdinh.report(out, log)
    with open(os.path.join(workdir, "transcript.txt"), "w", encoding="utf-8") as f:
        f.write(" ".join(w["w"] for w in new_words))
    return out


def edit_video(drive_url, skill_cfgs, workdir, step, log):
    """Chạy trọn các bước trong 1 tiến trình. step(index, state, pct=None)."""
    stages = [
        lambda: stage_download(drive_url, skill_cfgs, workdir, log),
        lambda: stage_transcribe(workdir, log),
        lambda: stage_cut(workdir, log),
        lambda: stage_broll(workdir, log),
        lambda: stage_render(workdir, log, lambda p: step(4, "run", p)),
    ]
    for i, fn in enumerate(stages):
        step(i, "run")
        fn()
        step(i, "done")
    step(5, "run")
    out = os.path.join(workdir, "video_edit.mp4")
    shutil.rmtree(os.path.join(workdir, "tmp"), ignore_errors=True)
    shutil.rmtree(os.path.join(workdir, "src"), ignore_errors=True)
    step(5, "done")
    return out
