"""Các công đoạn thêm cho skill "Mẫu mặc định" (30/12/2026). Mỗi phần chỉ chạy khi skill.json bật, skill khác giữ nguyên:

    "input":     {"smart": true}       tự phân loại tệp Drive: video review (dài nhất, có tiếng người nói), cảnh trám, hình app
    "face_light": {"enabled": true}    làm sáng nhẹ gương mặt người nói (dò mặt từng nhịp, viền mềm)
    "audio":     {"target_lufs": -14}  đo rồi chỉnh đúng độ to TikTok, không vỡ tiếng
    "subtitles": {"words_min": 3}      chia phụ đề 3–4 chữ, không cắt giữa con số / tên riêng
    "title":     {"dodge_face": true}, "mograph": {"dodge_face": true}   chữ và thẻ né gương mặt
"""
import json
import os
import re
import subprocess

import pipeline as P

# ------------------------------------------------------ phân loại tệp ----
DONE_NAMES = re.compile(r"^(web|claude)[ _-]?edit|da edit|thanh pham|video_edit")


def speech_info(path):
    """(số giây có tiếng người nói, độ dài) nhờ Silero VAD có sẵn trong faster-whisper."""
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", "900", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16).astype(np.float32) / 32768.0
    if len(a) < 8000:
        return 0.0, len(a) / 16000
    ts = get_speech_timestamps(a, VadOptions(min_silence_duration_ms=500))
    return sum(t["end"] - t["start"] for t in ts) / 16000, len(a) / 16000


def pick_review(cands, log):
    """cands: [(đường dẫn, "video" | "audio")]. Trả về (video review, [các clip có người review nói])."""
    rows = []
    for f, kind in cands:
        sp, dur = speech_info(f)
        rows.append((f, kind, sp, dur))
        log(f"Xem thử {os.path.basename(f)}: dài {dur:.0f}s, có tiếng nói {sp:.0f}s")
    takes = [r for r in rows if r[2] >= 12 and r[2] >= 0.35 * r[3]]
    vids = [r for r in takes if r[1] == "video"]
    if vids or takes:
        best = max(vids or takes, key=lambda r: r[3])
    elif rows:
        best = max(rows, key=lambda r: r[2])
    else:
        return None, []
    return best[0], [r[0] for r in takes]


def snap(audio, t, lo=0.09, hi=0.09):
    """Chỗ êm nhất quanh giây t (âm thanh 16 kHz) để cắt giữa hai chữ không bị cụt tiếng."""
    import numpy as np
    a, b = int(max(0, t - lo) * 16000), int((t + hi) * 16000)
    x = audio[a:b]
    if len(x) < 800:
        return t
    e = np.convolve(x ** 2, np.ones(400) / 400, "same")[200:-200:80]
    return (a + 200 + int(e.argmin()) * 80) / 16000


def quiet_gaps(audio, words, max_gap, keep=0.1):
    """Khoảng không có tiếng người đo thẳng trên âm thanh. Whisper hay kéo mốc chữ phủ qua chỗ ngập ngừng nên
    chỉ nhìn mốc chữ thì sót. Bỏ qua khoảng nào có chữ bắt đầu bên trong. Trả về [(từ, tới)] cần cắt."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    ts = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=160, speech_pad_ms=40))
    out = []
    for a, b in zip(ts, ts[1:]):
        s, e = a["end"] / 16000 + keep, b["start"] / 16000 - keep
        if e - s < max(0.12, max_gap - 2 * keep) or any(s < w["s"] < e - 0.05 for w in words):
            continue
        out.append((round(s, 3), round(e, 3)))
    return out


def is_media(rel, exts):
    return os.path.splitext(rel)[1].lower() in exts


def usable(rel):
    """Bỏ thư mục "Video gốc" / "Đã edit" và video đã edit xong nằm lẫn trong thư mục."""
    return not P._skip_rel(rel) and not DONE_NAMES.search(P.strip_accents(os.path.basename(rel)))


def review_rels(rels):
    """Video nằm trong thư mục "Video review" (rỗng nếu thư mục Drive để chung)."""
    return sorted((r for r in rels if usable(r) and is_media(r, P.VIDEO_EXT | P.AUDIO_EXT)
                   and any("review" in f for f in P._folders(r))), key=P._natkey)


def sort_files(root, files, log):
    """Tệp đã tải về -> (video review, cảnh trám, hình app / tệp chữ)."""
    rel = {f: os.path.relpath(f, root) for f in files}
    files = sorted((f for f in files if usable(rel[f])), key=lambda f: P._natkey(rel[f]))
    inrev = set(review_rels(list(rel.values())))
    av = [f for f in files if is_media(f, P.VIDEO_EXT | P.AUDIO_EXT)]
    pool = [f for f in av if rel[f] in inrev] or av
    cands = []
    for f in pool:
        try:
            pi = P.probe(f)
        except Exception:  # noqa: BLE001
            continue
        if pi["audio"]:
            cands.append((f, "video" if pi["video"] else "audio"))
    voice, takes = pick_review(cands, log)
    if not voice:
        raise RuntimeError("Không tìm thấy video review (video có tiếng người nói) trong thư mục.")
    info = [f for f in files if is_media(f, {".txt", ".md"})
            or (is_media(f, P.IMAGE_EXT) and P.looks_like_listing(f, log))]
    skip = set(info) | set(takes) | {voice} | {f for f in files if rel[f] in inrev}
    fill = [f for f in files if f not in skip and is_media(f, P.VIDEO_EXT | P.IMAGE_EXT)]
    log(f"Phân loại: video review = {os.path.basename(voice)} · {len(fill)} cảnh trám · hình app: "
        + (", ".join(os.path.basename(f) for f in info) or "không có")
        + (f" · {len(pool) - 1 if inrev else len(takes) - 1} video review khác không dùng"
           if (len(pool) > 1 if inrev else len(takes) > 1) else ""))
    return voice, fill, info


def remote_size(fid):
    """Dung lượng tệp Drive (không tải về); 0 nếu không hỏi được."""
    import urllib.request
    try:
        req = urllib.request.Request(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t",
                                     method="HEAD")
        with urllib.request.urlopen(req, timeout=30) as r:
            return int(r.headers.get("Content-Length") or 0)
    except Exception:  # noqa: BLE001
        return 0


def wanted(items, log):
    """Tệp cần tải: thư mục có nhiều video review thì chỉ tải 2 video nặng nhất (cùng máy quay: nặng nhất = dài nhất)."""
    rels = [r for r in items if usable(r) and is_media(r, P.VIDEO_EXT | P.AUDIO_EXT | P.IMAGE_EXT | {".txt", ".md"})]
    rv = review_rels(rels)
    if len(rv) > 2:
        size = {r: remote_size(items[r].id) for r in rv}
        if all(size.values()):
            keep = sorted(rv, key=lambda r: -size[r])[:2]
            log(f"{len(rv)} video review: chỉ tải 2 video dài nhất để chọn 1")
            rels = [r for r in rels if r not in rv or r in keep]
    return sorted(rels, key=P._natkey)


# ------------------------------------------------------ gợi ý Whisper ----
def listing_names(text, facts=None, limit=6):
    """Tên riêng xung quanh trong tin đăng ("Nguyễn Thái Bình", "Trường Chinh", "Bảy Hiền"...) để Whisper viết đúng."""
    import houseinfo
    U, L = "A-ZÀ-ỴĐƠƯ", "a-zà-ỹđơư"
    key = lambda s: P.strip_accents(s).lower()  # noqa: E731
    known = {key(str(v)) for k, v in (facts or {}).items() if k in ("street", "ward", "district")}
    out = []
    for m in re.finditer(r"(?i)\b(khu|cư xá|chung cư)[ \t]+([A-Z]{1,2}\d{1,4})\b", text or ""):   # "khu K300"
        n = f"{m.group(1).lower()} {m.group(2).upper()}"
        if n not in out:
            out.append(n)
    pat = rf"(?:đường|ngay|gần|giáp|thông ra|ra|sát|ngã tư|chợ|trường|công viên|siêu thị|hẻm \d+)[ \t]+((?:[{U}][{L}]+[ \t]?){{2,4}})"
    for m in re.finditer(pat, re.sub(r"\s+", " ", houseinfo.public_text(text or ""))):
        n = m.group(1).strip()
        n = houseinfo._respell(n, text)
        if key(n) not in known | {key(x) for x in out}:
            out.append(n)
    return out[:limit]


def natural_prompt(facts, listing=""):
    """Gợi ý viết thành câu nói tự nhiên. Gợi ý kiểu liệt kê từ khoá từng làm Whisper bỏ sót nửa video (30/12)."""
    f = facts or {}
    fm = P._fmt
    front = "MẶT TIỀN" in (f.get("strong") or "MẶT TIỀN")
    a = "Đây là căn nhà" + (" mặt tiền đường luôn," if front and f.get("street") else "") + (f" đường {f['street']}" if f.get("street") else " mặt tiền đường")
    if f.get("ward"):
        a += f", phường {f['ward']}"
    if f.get("district"):
        a += f", quận {f['district']}"
    d = f.get("dims")
    b = f"Diện tích ngang {fm(d[0])} mét, dài {fm(d[1])} mét" if d else "Diện tích ngang 4 mét, dài 15 mét"
    if f.get("area"):
        b += f", công nhận {fm(f['area'])} mét vuông"
    c = "Nhà có " + (f.get("structure") or "1 trệt 2 lầu").lower().replace(" •", "") + ", bê tông cốt thép, có phòng ngủ, sân thượng"
    near = listing_names(listing, f)
    e = "Xung quanh có " + ", ".join(near) if near else "Hẻm ô tô, trục đường lớn, sát bên nhà lầu, biệt thự"
    p = f"Giá chủ chào {fm(f['price'])} tỷ" if f.get("price") else "Giá chủ chào"
    return f"{a}. {b}. {c}. {e}. {p}, còn thương lượng nha quý anh chị."


# ------------------------------------------------------ phụ đề 3–4 chữ ----
UNITS = {"tỷ", "tỉ", "ty", "triệu", "đồng", "mét", "m", "m2", "m²", "tầng", "lầu", "trệt", "lửng", "phòng", "wc", "vuông", "ngủ",
         "rưỡi", "gác", "tấm", "km", "phút", "căn"}


def groups(words, nmin=3, nmax=4):
    """Chia phụ đề mỗi dòng nmin–nmax chữ (quy hoạch động): ưu tiên ngắt ở dấu câu, chỗ nghỉ;
    tránh ngắt giữa số và đơn vị ("12 | tỷ"), giữa tên riêng ("Trương Hoàng | Thanh")."""
    n = len(words)
    if not n:
        return []
    core = [re.sub(r"[^\wÀ-ỹ²]", "", w["w"]) for w in words]
    count = [max(1, len(w["w"].split())) for w in words]

    def brk(i):   # phạt khi ngắt trước chữ i; âm = chỗ ngắt đẹp
        a, b = words[i - 1], words[i]
        gap = b["s"] - a["e"]
        if re.search(r"[.!?…]$", a["w"]):
            return -8
        if re.search(r"[,;:]$", a["w"]) or gap > 0.35:
            return -4
        if core[i - 1][-1:].isdigit() and (core[i].lower() in UNITS or core[i][:1].isdigit()):
            return 12
        if core[i - 1][-1:].isdigit():
            return 8
        if core[i - 1].lower() in UNITS and core[i][:1].isdigit():
            return 6
        if core[i - 1].lower() in ("phòng", "mét", "ba", "sân", "mặt", "diện", "kết", "sổ", "quận", "phường", "đường",
                                    "ngang", "dài", "giá", "gần", "hơn", "nhỉnh"):
            return 7
        if core[i - 1][:1].isupper() and core[i][:1].isupper():
            return 9
        return 0

    def inner(i):   # phạt khi KHÔNG ngắt trước chữ i
        a, b = words[i - 1], words[i]
        if b["s"] - a["e"] > 0.6:
            return 40
        return 10 if re.search(r"[.!?…]$", a["w"]) else (5 if re.search(r"[,;:]$", a["w"]) else 0)

    best = [0.0] + [1e9] * n
    prev = [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, max(-1, j - nmax - 1), -1):
            c = sum(count[i:j])
            if c > nmax and j - i > 1:
                break
            cost = best[i] + (14 * (nmin - c) if c < nmin else 0) + sum(inner(k) for k in range(i + 1, j)) \
                + (brk(i) if i else 0)
            if cost < best[j]:
                best[j], prev[j] = cost, i
    out, j = [], n
    while j > 0:
        out.append(words[prev[j]:j])
        j = prev[j]
    return out[::-1]


# ---------------------------------------------------------- âm lượng ----
DF_URL = "https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-unknown-linux-musl"
DF_SHA = "70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da"


def _deep_filter():
    """Đường dẫn DeepFilterNet (giấy phép MIT / Apache 2.0), tải 1 lần vào ~/.cache/huggingface (thư mục được Actions giữ lại)."""
    import hashlib
    import urllib.request
    p = os.environ.get("DEEP_FILTER") or os.path.expanduser("~/.cache/huggingface/deep-filter-0.5.6")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with urllib.request.urlopen(DF_URL, timeout=90) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != DF_SHA:
            raise RuntimeError("tệp lọc ồn tải về không đúng")
        with open(p + ".tmp", "wb") as f:
            f.write(data)
        os.chmod(p + ".tmp", 0o755)
        os.replace(p + ".tmp", p)
    return p


def _tron_nghi(nhe, manh):
    """Lúc đang nói dùng bản lọc nhẹ (còn đủ chữ), chỗ nghỉ dùng bản lọc mạnh (êm). Ghi đè lên tệp `nhe`."""
    import wave

    import numpy as np

    def doc(p):
        with wave.open(p) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32), w.getparams()
    (a, pr), (b, _) = doc(nhe), doc(manh)
    n = min(len(a), len(b))
    hop = pr.framerate // 100
    k = n // hop
    if k < 50:
        return
    db = 10 * np.log10((b[:k * hop].reshape(k, hop) ** 2).mean(1) + 1e-3)
    noi = (db > np.percentile(db, 95) - 30).astype(np.float32)
    noi = np.array([noi[max(0, i - 15):i + 9].max() for i in range(k)])      # mở sớm 80 ms, giữ thêm 150 ms cho đuôi chữ
    w_ = np.interp(np.arange(n) / hop, np.arange(k) + 0.5, np.convolve(noi, np.ones(7) / 7, "same")).astype(np.float32)
    out = a[:n] * w_ + b[:n] * (1 - w_)
    with wave.open(nhe, "wb") as f:
        f.setparams(pr)
        f.writeframes(np.clip(out, -32768, 32767).astype(np.int16).tobytes())


def clean_voice(src, dst, log, limit=14):
    """Lọc ồn môi trường (xe, gió, quạt) bằng AI, giữ giọng. `limit`: giảm ồn tối đa bao nhiêu dB, để lại chút nền cho tự nhiên
    (thử 01/01/2027: 30 dB làm mất chữ ở clip thu nhỏ, 14 dB vẫn nghe ra đủ chữ như bản gốc).
    Lỗi thì trả tệp gốc, bước sau vẫn lọc nhẹ như cũ."""
    import shutil
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "in.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", a], check=True)
            # mic thu nhỏ quá thì AI lọc nhầm cả giọng: kéo đỉnh lên gần -3 dB trước
            r = subprocess.run(["ffmpeg", "-nostats", "-i", a, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
            pk = float(re.findall(r"max_volume: (-?[\d.]+)", r.stderr)[-1])
            b = os.path.join(d, "to.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a, "-af", f"volume={-3 - pk:.1f}dB", "-c:a", "pcm_s16le", b], check=True)
            for k, lim in (("o", limit), ("im", limit + 16)):
                subprocess.run([_deep_filter(), "-D", "-a", str(int(lim)), "-o", os.path.join(d, k), b], check=True,
                               capture_output=True, timeout=300)
            o = os.path.join(d, "o", "to.wav")
            _tron_nghi(o, os.path.join(d, "im", "to.wav"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", o, "-ac", "2", "-c:a", "pcm_s16le", o + ".2.wav"], check=True)
            shutil.move(o + ".2.wav", dst)
        log("Lọc ồn môi trường bằng AI (DeepFilterNet)")
        return dst
    except Exception as e:  # noqa: BLE001
        log(f"Lọc ồn bằng AI: bỏ qua, dùng cách lọc nhẹ ({type(e).__name__}: {e})")
        return src


# giọng rõ: bớt ù ở 250 Hz, sáng phụ âm ở 3-5 kHz, dịu tiếng xì
CLEAR = ("highpass=f=90,equalizer=f=250:t=q:w=1.1:g=-3,equalizer=f=3200:t=q:w=0.9:g=3.5,equalizer=f=5200:t=q:w=1.2:g=2,"
         "deesser=i=0.35:m=0.5:f=0.5")


def level_voice(src, dst, log, up=10.0, down=6.0):
    """Kéo câu nói nhỏ lên, câu nói to xuống cho cả video nghe đều (mic xa gần làm câu lệch nhau 8-10 dB, chỉnh 1 mức
    chung thì câu nhỏ vẫn nhỏ). Đo theo từng chỗ có tiếng nói, chỗ nghỉ giữ mức của câu bên cạnh nên không dội tiếng ồn.
    Trả về tệp đã chỉnh, hoặc tệp gốc nếu không cần / không đo được."""
    import wave

    import numpy as np
    with wave.open(src) as w:
        sr, ch, n, sw = w.getframerate(), w.getnchannels(), w.getnframes(), w.getsampwidth()
        if sw != 2 or n < sr:
            return src
        a = np.frombuffer(w.readframes(n), np.int16).reshape(-1, ch).astype(np.float32) / 32768
    mono = a.mean(1)
    mono = mono - np.convolve(mono, np.ones(sr // 120) / (sr // 120), "same")     # bỏ tiếng ù trầm trước khi đo
    hop = sr // 20
    k = len(mono) // hop
    p = (mono[:k * hop].reshape(k, hop) ** 2).mean(1)
    db = 10 * np.log10(np.convolve(p, np.ones(5) / 5, "same") + 1e-10)
    top = np.percentile(db, 90)
    talk = db > max(top - 22, np.percentile(db, 5) + 6)
    if talk.sum() < 20:
        return src
    t = np.arange(k) * 0.05
    ts, ps = t[talk], 10 ** (db[talk] / 10)
    w_ = np.exp(-0.5 * ((t[:, None] - ts[None]) / 0.7) ** 2) + 1e-12
    lev = 10 * np.log10((w_ * ps).sum(1) / w_.sum(1))         # độ to quanh mỗi thời điểm, chỉ tính lúc có tiếng nói
    g = np.clip(np.percentile(lev[talk], 60) - lev, -down, up)
    spread = float(np.percentile(lev[talk], 95) - np.percentile(lev[talk], 5))
    if spread < 3:
        return src
    env = np.interp(np.arange(len(a)) / sr, t + 0.025, g)
    out = a * (10 ** (env / 20))[:, None].astype(np.float32)
    peak = float(np.abs(out).max())
    if peak > 0.98:
        out *= 0.98 / peak                                     # mức chung được đo và chỉnh lại ở bước sau
    with wave.open(dst, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())
    log(f"Âm lượng giọng: các câu to nhỏ lệch nhau {spread:.0f} dB, chỉnh cho đều ({g.min():+.0f} tới {g.max():+.0f} dB)")
    return dst


def loudness_gain(wav, chain, target, log, limiter=""):
    """Đo độ to (LUFS) sau khi lọc ồn + nén, trả về dB cần cộng để ra đúng target. `limiter`: bộ chặn đỉnh đứng sau,
    đo lại qua nó vì chặn đỉnh làm nhỏ đi 1-2 dB."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", wav, "-af", ",".join(chain + ["ebur128=framelog=quiet"]),
                        "-f", "null", "-"], capture_output=True, text=True, timeout=300)
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
    if not m or float(m[-1]) < -60:
        return 0.0
    g = max(-20.0, min(30.0, target - float(m[-1])))
    for _ in range(3 if limiter else 0):
        r = subprocess.run(["ffmpeg", "-nostats", "-i", wav, "-af",
                            ",".join(chain + [f"volume={g:.2f}dB", limiter, "ebur128=framelog=quiet"]), "-f", "null", "-"],
                           capture_output=True, text=True, timeout=300)
        got = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
        if not got or abs(target - float(got[-1])) < 0.2:
            break
        g = min(30.0, g + min(3.0, target - float(got[-1])))
    log(f"Âm lượng giọng: đo {float(m[-1]):.1f} LUFS, chỉnh {g:+.1f} dB về {target:g} LUFS (chuẩn TikTok)")
    return g


# ------------------------------------------------------------ dò mặt ----
def face_tracks(video, fps_det=5.0, W=1080, H=1920):
    """Dò mặt đều đặn cả video: [(giây, [(x, y, w, h)] theo khung W x H, ảnh xám nửa cỡ)] (sinh lần lượt)."""
    import cv2
    import numpy as np
    from extras import YUNET
    w2, h2 = W // 2, H // 2
    det = cv2.FaceDetectorYN.create(YUNET, "", (w2, h2), 0.7, 0.3, 20)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-vf", f"fps={fps_det},scale={w2}:{h2}", "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    k = 0
    while True:
        raw = p.stdout.read(w2 * h2 * 3)
        if len(raw) < w2 * h2 * 3:
            break
        img = np.frombuffer(raw, np.uint8).reshape(h2, w2, 3)
        _, fs = det.detect(img)
        yield k / fps_det, [tuple(float(v) * 2 for v in f[:4]) for f in ([] if fs is None else fs)], img
        k += 1
    p.wait()


def main_faces(video, log=print):
    """[(giây, (x, y, w, h) hoặc None)] của người nói (mặt to nhất)."""
    out = []
    try:
        for t, fs, _ in face_tracks(video):
            out.append((t, max(fs, key=lambda f: f[2] * f[3]) if fs else None))
    except Exception as e:  # noqa: BLE001
        log(f"Dò mặt: bỏ qua ({e})")
    return out


def face_band(faces, t0, t1, covered=()):
    """(đỉnh đầu, cằm) của người nói trong khoảng t0..t1, bỏ lúc cảnh trám đang che. None nếu không thấy mặt."""
    fs = [f for t, f in faces if f and t0 <= t <= t1 and not any(a <= t <= b for a, b in covered)]
    if not fs:
        return None
    return min(f[1] - 0.45 * f[3] for f in fs), max(f[1] + f[3] for f in fs)


def free_y(band, height, top, low, prefer=None):
    """Mép trên cho 1 khối cao `height` nằm trong top..low mà không đè mặt: ưu tiên chỗ cũ, rồi trên đầu, rồi dưới cằm."""
    prefer = top if prefer is None else prefer
    if not band:
        return prefer
    a, b = band[0] - 16, band[1] + 30
    if prefer + height <= a or prefer >= b:
        return prefer
    if a - height >= top:
        return int(a - height)
    if b + height <= low:
        return int(b)
    up, down = max(0, top + height - a), max(0, b - (low - height))   # chật quá: chọn bên đè ít hơn
    return int(top if up <= down else low - height)


def face_light(S, cfg, W, H, FPS, tmp, log):
    """Làm sáng nhẹ gương mặt người nói trên video chính. Mặt càng tối càng nâng nhiều, viền mềm nên không thấy vệt."""
    import cv2
    import numpy as np
    fl = cfg.get("face_light") or {}
    if not fl.get("enabled") or not S.get("is_video"):
        return
    det = float(fl.get("detect_fps", 10))
    amount, target = float(fl.get("amount", 0.5)), float(fl.get("target", 150))
    rows = []
    for t, fs, img in face_tracks(S["aroll"], det, W, H):
        f = max(fs, key=lambda f: f[2] * f[3]) if fs else None
        lum = None
        if f:
            x, y, w, h = (v / 2 for v in f)
            c = img[int(max(0, y + h * .25)):int(y + h * .85), int(max(0, x + w * .2)):int(x + w * .8)]
            lum = float(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).mean()) if c.size else None
        rows.append((f, lum))
    seen = [r[1] for r in rows if r[1] is not None]
    if not seen:
        log("Sáng mặt: không thấy mặt người nói, bỏ qua")
        return
    n = len(rows)
    # chỗ nối của các đoạn cắt: không làm mượt vị trí mặt qua chỗ nối
    cuts, acc = [], 0.0
    for s, e in S.get("segs") or []:
        acc += e - s
        cuts.append(acc)
    seg = np.searchsorted(np.array(cuts or [1e9]), np.arange(n) / det, side="right")
    val = np.zeros((n, 5))      # x tâm, y tâm, rộng, cao, độ nâng
    ok = np.zeros(n)
    for i, (f, lum) in enumerate(rows):
        if f:
            need = min(1.0, max(0.0, (target - (lum if lum is not None else target)) / 70))
            val[i] = (f[0] + f[2] / 2, f[1] + f[3] / 2, f[2], f[3], amount * (0.6 + 0.8 * need))
            ok[i] = 1
    K = [(j, np.exp(-(j / 2.5) ** 2 / 2)) for j in range(-6, 7)]
    sm, strength = np.zeros_like(val), np.zeros(n)
    for i in range(n):
        ws = [(i + j, k * ok[i + j]) for j, k in K if 0 <= i + j < n and seg[i + j] == seg[i]]
        tot = sum(k for _, k in ws)
        full = sum(k for j, k in K if 0 <= i + j < n and seg[i + j] == seg[i])
        if tot > 1e-3:
            sm[i] = sum(val[q] * k for q, k in ws) / tot
            strength[i] = min(1.0, 1.6 * tot / full)
    mw, mh = W // 4, H // 4
    dst = os.path.join(tmp, "aroll_light.mp4")
    gamma = float(fl.get("gamma", 1.45))
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-i", S["aroll"], "-f", "rawvideo", "-pix_fmt", "yuv420p",
                          "-s", f"{mw}x{mh}", "-r", str(FPS), "-i", "-", "-filter_complex",
                          f"[0:v]split[a][b];[b]eq=gamma={gamma}:saturation=1.0[b2];[1:v]scale={W}:{H}:flags=bilinear[m];"
                          "[a][b2][m]maskedmerge=planes=1[v]", "-map", "[v]", "-an", "-c:v", "libx264", "-preset",
                          "ultrafast", "-crf", "15", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    yy, xx = np.mgrid[0:mh, 0:mw].astype(np.float32)
    uv = np.full(mw * mh // 2, 128, np.uint8).tobytes()
    total = int(round(P.probe(S["aroll"])["video"]["dur"] * FPS)) + 2
    try:
        for k in range(total):
            q = k / FPS * det
            i = min(n - 1, int(q))
            j = min(n - 1, i + 1)
            a = q - i if seg[j] == seg[i] and strength[j] > 0 and strength[i] > 0 else 0.0
            v = sm[i] * (1 - a) + sm[j] * a
            st = (strength[i] * (1 - a) + strength[j] * a) * v[4]
            if st <= 0.01:
                m = np.zeros((mh, mw), np.uint8)
            else:
                cx, cy, rx, ry = v[0] / 4, v[1] / 4, max(3, v[2] / 4 * 0.72), max(3, v[3] / 4 * 0.72)
                d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
                m = (np.exp(-(d ** 1.5) * 0.55) * min(1.0, st) * 255).astype(np.uint8)
            p.stdin.write(m.tobytes() + uv)
        p.stdin.close()
    except BrokenPipeError:   # ffmpeg xong trước (dư vài khung mặt nạ)
        pass
    err = p.stderr.read().decode()[-300:]
    if p.wait() != 0:
        raise RuntimeError(err)
    S["aroll"] = dst
    log(f"Sáng mặt: độ sáng mặt gốc {np.mean(seen):.0f}/255, nâng nhẹ ở {ok.mean():.0%} thời lượng")


def dodge_title(cfg, faces, covered, log):
    """Dời cả khối 3 dòng tiêu đề để không đè mặt trong lúc tiêu đề hiện."""
    tit = cfg["title"]
    ys, sz = list(tit["y"]), list(tit.get("sizes") or [74, 172, 82])
    top, bot = ys[0] - sz[0] * 0.6, ys[2] + sz[2] * 0.7
    band = face_band(faces, 0.0, float(tit.get("duration", 6)), covered)
    y = free_y(band, bot - top, 150, 1230, top)
    if abs(y - top) > 2:
        tit["y"] = [int(v + y - top) for v in ys]
        log(f"Tiêu đề: dời {y - top:+.0f}px để không đè mặt")


def dodge_cards(boards, cfg, faces, covered, log):
    mc = cfg["mograph"]
    h, y0 = int(mc.get("height", 380)), int(mc.get("y", 190))
    for it in boards:
        if it["kind"].startswith("mg_"):
            it["y"] = free_y(face_band(faces, it["t0"], it["t1"], covered), h + 24, 150, int(mc.get("y_low", 1230)), y0)


def report(out, log):
    """Tự kiểm tra thành phẩm: khung hình, fps, độ to."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", out, "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
                       capture_output=True, text=True)
    i, tp = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr), re.findall(r"Peak:\s*(-?[\d.]+) dBFS", r.stderr)
    d = json.loads(P.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate", "-of", "json", out]))["streams"][0]
    log(f"Kiểm tra thành phẩm: {d['width']}x{d['height']}, {d['avg_frame_rate']} hình/giây, "
        f"độ to {i[-1] if i else '?'} LUFS, đỉnh {tp[-1] if tp else '?'} dB")
