"""Chèn B-roll KHỚP lời nói: máy nhìn từng cảnh trám (CLIP, chạy CPU) để biết đó là hẻm, mặt tiền,
nhà đang xây, phòng khách, phòng ngủ, bếp, WC, cầu thang, sân thượng... rồi chỉ chèn cảnh đó đúng lúc
người review nhắc tới (nói "hẻm ô tô" thì hiện cảnh hẻm, nói "4 phòng ngủ" thì hiện phòng ngủ).

skill.json "broll": {"match": true (mặc định), "min": 2 (ít nhất mấy cảnh dù không khớp), "match_spacing": 3.0}
Không tải được mô hình thì quay về cách cũ (rải đều).
"""
import json
import os
import re
import subprocess
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

# lời nói -> cảnh. Mỗi cảnh có thể khớp "họ hàng" (vd phòng ngủ thiếu cảnh thì dùng phòng khách) điểm thấp hơn.
KEYWORDS = {
    "alley": [r"hẻm", r"đường vào", r"ô tô (vào|đỗ|tránh)", r"xe hơi", r"xe tải", r"đường nhựa", r"lối vào"],
    "street": [r"mặt tiền", r"trục đường", r"đường lớn", r"\bgiáp\b", r"kế bên", r"gần (chợ|trường|công viên)",
               r"đầm sen", r"aeon", r"chợ", r"trung tâm", r"tiện ích", r"đi về", r"sát vách"],
    "facade": [r"căn nhà (này|đẹp)", r"căn góc", r"thiết kế", r"ban công", r"cổng", r"phong cách", r"bàn giao",
               r"xây xong", r"mặt trước", r"nhà đẹp", r"tân cổ điển", r"indochine", r"hiện đại"],
    "construction": [r"đang xây", r"bê tông", r"cốt thép", r"tiến độ", r"hoàn thiện", r"hoàn công", r"xây dựng"],
    "living": [r"phòng khách", r"không gian", r"nội thất", r"sàn", r"gạch", r"trần", r"rộng rãi", r"thoáng", r"công năng"],
    "bedroom": [r"phòng ngủ", r"\bpn\b"],
    "kitchen": [r"bếp"],
    "bathroom": [r"\bwc\b", r"toilet", r"vệ sinh", r"nhà tắm"],
    "stairs": [r"cầu thang", r"\blầu\b", r"lửng", r"tầng", r"trệt"],
    "rooftop": [r"sân thượng", r"ban công"],
    "yard": [r"khoảng sân", r"\bsân\b(?! thượng)", r"sân trước", r"cây xanh", r"để xe"],
}
# "amenity": true: tách riêng tiện ích xung quanh (chợ, trường, công viên, trung tâm thương mại...) khỏi cảnh đường phố
AMENITY = [r"tiện ích", r"\bchợ\b", r"trường (?:học|mầm|tiểu|trung|đại|cấp)", r"\btrường\b(?! chinh| sa| sơn)", r"công viên", r"siêu thị",
           r"bệnh viện", r"aeon", r"vincom", r"trung tâm thương mại", r"đầm sen", r"sân bay", r"metro", r"nhà ga", r"vòng xoay",
           r"\bngã (?:tư|năm|sáu|ba)\b", r"\bcafe\b|cà phê", r"ngân hàng"]
# "exact": true: không chịu cảnh "na ná". Ảnh chụp bản đồ chỉ hiện lúc nói vị trí; nói phòng ngủ / bếp / WC mà không có
# đúng cảnh đó thì để người nói, không lấy phòng khác thế vào.
MAP = [r"vị trí", r"tọa lạc|toạ lạc", r"nằm (?:ngay|ở|trên|trong)", r"\bkhu (?:họ|vực|phân lô|dân cư)", r"(?:mặt tiền|trục|con) đường", r"ngay đường"]
ROOMS = ("bedroom", "kitchen", "bathroom")
MAP_MIN = 0.5
DIMS = r"\b(?:ngang|dài|sâu|mét vuông|diện tích)\b"
FAMILY = {
    "amenity": ["street"],
    "bedroom": ["living"], "kitchen": ["living"], "bathroom": ["living"], "stairs": ["living"],
    "living": ["bedroom", "stairs"], "rooftop": ["facade"], "yard": ["facade", "alley"],
    "street": ["alley"], "alley": ["street"], "facade": ["construction"], "construction": ["facade"],
}

_SESS = {}


def _labels():
    with open(os.path.join(HERE, "assets", "clip_labels.json"), encoding="utf-8") as f:
        return json.load(f)


def _session(log=print):
    if "s" in _SESS:
        return _SESS["s"]
    _SESS["s"] = None
    try:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        L = _labels()
        p = hf_hub_download(L["model"], L["file"])
        _SESS["s"] = ort.InferenceSession(p, providers=["CPUExecutionProvider"])
    except Exception as e:  # noqa: BLE001
        log(f"B-roll khớp lời: chưa tải được mô hình nhìn hình ({e}), dùng cách rải đều")
    return _SESS["s"]


def _frames(path, kind, duration, n=3):
    """Ảnh 224x224 (giữa khung) ở vài thời điểm của cảnh trám."""
    import numpy as np
    times = [0.0] if kind == "image" else [duration * (k + 1) / (n + 1) for k in range(n)]
    out = []
    for t in times:
        cmd = ["ffmpeg", "-v", "error"] + ([] if kind == "image" else ["-ss", f"{t:.2f}"]) + [
            "-i", path, "-frames:v", "1", "-vf", "scale=224:224:force_original_aspect_ratio=increase,crop=224:224",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        raw = subprocess.run(cmd, capture_output=True).stdout
        if len(raw) == 224 * 224 * 3:
            out.append(np.frombuffer(raw, np.uint8).reshape(224, 224, 3))
    return out


def scene_scores(path, kind, duration, log=print, amenity=False, maps=False):
    """{cảnh: xác suất} cho 1 cảnh trám, hoặc None nếu không chạy được."""
    import numpy as np
    s = _session(log)
    if s is None:
        return None
    imgs = _frames(path, kind, duration)
    if not imgs:
        return None
    mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
    std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
    x = np.stack([(im.astype(np.float32) / 255.0 - mean) / std for im in imgs]).transpose(0, 3, 1, 2)
    emb = s.run(None, {"pixel_values": x.astype(np.float32)})[0]
    emb = emb / np.linalg.norm(emb, axis=1, keepdims=True)
    lab = _labels()["labels"]
    if amenity:
        lab = dict(lab, **(_labels().get("extra") or {}))
    if maps:
        lab = dict(lab, **(_labels().get("map") or {}))
    names = list(lab)
    T = np.array([lab[k] for k in names], np.float32)
    logits = 100.0 * emb @ T.T
    p = np.exp(logits - logits.max(1, keepdims=True))
    p = p / p.sum(1, keepdims=True)
    pm = p.mean(0)
    return {k: float(v) for k, v in zip(names, pm)}


# tên tệp nói rõ cảnh gì thì tin tên tệp hơn máy nhìn ("trước nhà.mp4", "hẻm.mov", "phòng ngủ 2.jpg")
NAME_SCENE = [("facade", r"truoc nha|mat tien|can nha|mat truoc|ngoai that"), ("alley", r"\bhem\b|duong vao|loi vao"),
              ("bedroom", r"phong ngu"), ("living", r"phong khach|noi that"), ("kitchen", r"\bbep\b"), ("bathroom", r"\bwc\b|toilet|ve sinh"),
              ("stairs", r"cau thang"), ("rooftop", r"san thuong"),
              ("amenity", r"\bcho\b|truong hoc|cong vien|sieu thi|benh vien|tien ich|aeon|metro|san bay|vong xoay|nga tu")]


def name_scene(name, scores):
    nm = _bare(os.path.splitext(os.path.basename(name or ""))[0])
    for lab, pat in NAME_SCENE:
        if re.search(pat, nm):
            return dict(scores or {}, **{lab: max(0.85, (scores or {}).get(lab, 0.0))})
    return scores


def _strip(s):
    return unicodedata.normalize("NFC", s or "").lower()


def mentions(words, t_lo, t_hi, amenity=False, maps=False, them=None):
    """[(giây, cảnh)] lúc người nói nhắc tới từng loại cảnh."""
    text, starts = "", []
    for w in words:
        starts.append(len(text))
        text += w["w"] + " "
    low = _strip(text)
    out = []
    kw = KEYWORDS
    if amenity:
        kw = dict(KEYWORDS, amenity=AMENITY,
                  street=[p for p in KEYWORDS["street"] if p not in (r"đầm sen", r"aeon", r"chợ", r"tiện ích")
                          and not p.startswith(r"gần (")] + [r"xung quanh", r"biệt thự", r"ngoài nhà"],
                  facade=KEYWORDS["facade"] + [r"căn nhà", r"nhà có", r"kết cấu", r"\d\s*(?:tầng|trệt|lầu)"],
                  living=KEYWORDS["living"] + [r"căn hộ", r"cho thuê", r"cải tạo", r"ở ngay"],
                  stairs=[r"cầu thang", r"lên lầu", r"lửng"])
    if maps:
        kw = dict(kw, map=MAP)
    for lab, pats in (them or {}).items():      # skill khai thêm: "broll": {"keywords": {"alley": ["khu vực này"]}}
        kw = dict(kw, **{lab: list(kw.get(lab, [])) + list(pats)})
    for lab, pats in kw.items():
        for p in pats:
            for m in re.finditer(p, low):
                idx = max(i for i, st in enumerate(starts) if st <= m.start())
                t = words[idx]["s"]
                if t_lo <= t <= t_hi:
                    out.append((t, lab))
    out.sort()
    return out


# Địa danh nhận qua TÊN TỆP cảnh trám ("aeon.mp4", "nha ga t3.mp4", "cho tan huong.mp4"), bật bằng "name_match"
PLACES = ["aeon", "ga t3", "san bay", "cho", "truong", "cong vien", "sieu thi", "benh vien", "dam sen", "etown",
          "luy ban bich", "au co", "truong chinh", "cong hoa", "cach mang thang tam", "nguyen son", "vuon lai",
          "van cao", "hoa binh", "tan ky tan quy", "le trong tan", "go dau", "tan huong", "doc lap"]


def _bare(s):
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    return " " + re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip() + " "


def place_mentions(words, names, t_lo, t_hi):
    """[(giây, chỉ số tệp)]: người nói nhắc đúng địa danh có trong tên tệp cảnh trám."""
    out, text, starts = [], " ", []
    for w in words:
        starts.append(len(text) - 1)
        text += _bare(w["w"]).strip() + " "
    for i, n in enumerate(names):
        nm = _bare(os.path.splitext(os.path.basename(n))[0])
        for p in PLACES:
            if f" {p} " not in nm:
                continue
            for m in re.finditer(f" {p} ", text):
                k = max(q for q, st in enumerate(starts) if st <= m.start())
                if p == "cho" and _strip(words[k]["w"]).strip(".,!? ") != "chợ":
                    continue
                if t_lo <= words[k]["s"] <= t_hi:
                    out.append((words[k]["s"], i))
    return sorted(set(out))


GENERIC = {"img", "mov", "video", "clip", "source", "canh", "nha", "quay", "copy", "ban", "dji", "vid", "screenshot"}


def name_mentions(words, names, t_lo, t_hi):
    """Như place_mentions nhưng không cần danh sách địa danh: cụm 2+ chữ liền nhau trong TÊN TỆP trùng lời nói
    ("vòng xoay lăng cha cả.MOV", "trước nhà.mp4"), hoặc mã khu ("khu k300")."""
    toks, idx = [], []
    for k, w in enumerate(words):
        for t in _bare(w["w"]).split():
            toks.append(t)
            idx.append(k)
    out = []
    for i, n in enumerate(names):
        nm = _bare(os.path.splitext(os.path.basename(n))[0]).split()
        hit = None
        for L in range(min(5, len(nm)), 0, -1):
            for a in range(len(nm) - L + 1):
                g = nm[a:a + L]
                if all(x in GENERIC or x.isdigit() for x in g):
                    continue
                if L == 1 and not (re.search(r"[a-z]", g[0]) and re.search(r"\d", g[0])):
                    continue
                for q in range(len(toks) - L + 1):
                    if toks[q:q + L] == g and t_lo <= words[idx[q]]["s"] <= t_hi:
                        hit = hit or []
                        hit.append((words[idx[q]]["s"], i))
            if hit:
                break
        out += hit or []
    return sorted(set(out))


def is_map(scores):
    return bool(scores) and scores.get("map", 0.0) >= MAP_MIN


def match_exact(scores, lab):
    """Như match, nhưng ảnh bản đồ chỉ khớp "vị trí", và phòng ngủ / bếp / WC phải đúng phòng đó."""
    if not scores or is_map(scores) != (lab == "map"):
        return 0.0
    return scores.get(lab, 0.0) if lab in ROOMS or lab == "map" else match(scores, lab)


def match(scores, lab):
    """Độ khớp của 1 cảnh trám với 1 loại cảnh người nói nhắc (0..1)."""
    if not scores:
        return 0.0
    v = scores.get(lab, 0.0)
    for f in FAMILY.get(lab, []):
        v = max(v, 0.5 * scores.get(f, 0.0))
    return v


def plan(words, new_dur, form_t, fillers, scenes, bl, snap, log=print, force=None):
    """Đặt B-roll theo lời nói. scenes[i] = scene_scores của fillers[i]. snap(t, lo, hi) -> mốc đẹp (chỗ ngừng nói).
    Trả về [(file, info, t0, L, offset)] như plan_broll."""
    L0 = float(bl.get("length", 2.2))
    start = float(bl.get("start", 1.5))
    end = min((form_t if form_t is not None else new_dur - 1.0) - float(bl.get("form_gap", 0.35)), new_dur - 0.6)
    gap = float(bl.get("min_gap", 0.6))
    spacing = float(bl.get("match_spacing", 3.0))
    thr = float(bl.get("match_threshold", 0.22))
    maxn = int(bl.get("max", 12))
    amen = bool(bl.get("amenity"))
    exact = bool(bl.get("exact"))
    khop = match_exact if exact else match
    said = lambda a, b: mentions(words, a, b, amen, exact and any(is_map(s) for s in scenes), bl.get("keywords"))  # noqa: E731
    used = {}
    out = []

    def clip_for(lab_list, need=thr, lap=None):
        # "strict": ưu tiên hẳn cảnh chưa dùng (đỡ lặp), nhưng vẫn cho dùng lại nếu chỉ cảnh đó khớp lời
        raw = bl.get("strict") and lap is None
        lap = lap if lap is not None else 0.35 if raw else 0.15
        best, bs = None, -1.0
        for i, (f, fi) in enumerate(fillers):
            sc = max((khop(scenes[i], lab) for lab in lab_list), default=0.0) - lap * used.get(f, 0)
            if bl.get("strict") and used.get(f, 0) >= int(bl.get("repeat", 2)):   # 1 cảnh hiện tối đa 2 lần
                sc = -99.0
            if sc > bs:
                best, bs = i, sc
        if raw and best is not None:
            bs += lap * used.get(fillers[best][0], 0)
        return (best, bs) if best is not None and bs >= need else (None, bs)

    def add(i, t, L):
        f, fi = fillers[i]
        if fi["kind"] == "image":
            L = min(L, float(bl.get("image_length", L)))
        elif fi.get("duration", 0) and fi["duration"] < L:
            L = max(1.0, fi["duration"])
        rnd = used.get(f, 0)
        used[f] = rnd + 1
        off = 0.0
        if fi["kind"] == "video":
            dur = fi.get("duration") or 0.0
            skip = float(bl.get("skip_start", 0.3))
            room = dur - L - skip
            off = skip + (rnd * L) % room if room > 0 else max(0.0, dur - L)
        out.append((f, fi, round(t, 3), round(L, 3), round(off, 3)))
        return t + L

    def free(t, L):
        return all(t >= b + gap or t + L <= a - gap for _, _, a, L2, _ in out for b in [a + L2]) \
            and t >= start - 0.3 and t + L <= end + 0.01

    def cut_at_room(i, t, L):
        """Cảnh đang hiện mà người nói sang phòng ngủ / bếp / WC (cảnh không phải phòng đó): dừng trước chữ đó."""
        if exact:
            for tm, lab in said(t - 0.2, t + L - 0.15):
                if lab in ROOMS and khop(scenes[i], lab) < thr:
                    return tm - 0.05 - t
        return L

    # 1) chỗ bắt buộc (che miệng chỗ sửa giọng): cảnh khớp lời nói ở đó nhất
    for a, b in force or []:
        a, b = max(0.0, a - 0.25), min(new_dur, b + 0.25)
        if b - a < 0.8:
            b = min(new_dur, a + 0.8)
        labs = [lab for t, lab in said(a - 2.0, b + 1.0)] or ["facade", "living"]
        if exact:       # đọc lại ngang / dài / diện tích: cảnh căn nhà; không có cảnh hợp thì để người nói
            labs = [lab for t, lab in said(a - 0.3, b) if lab != "map"]
            if not labs or re.search(DIMS, _strip(" ".join(w["w"] for w in words if a - 0.3 <= w["s"] <= b))):
                labs += ["facade", "living"]
        i, _ = clip_for(labs, need=thr if exact else -9)
        if i is not None and cut_at_room(i, a, b - a) < b - a:
            i = None
        if i is not None:
            add(i, a, b - a)
        elif exact:
            log(f"B-roll: không có cảnh hợp lời ở {a:.1f}s, giữ hình người nói")
    # 1b) tên tệp có địa danh mà người nói nhắc tới (AEON, nhà ga T3...): hiện đúng lúc nhắc, mỗi tệp 1 lần
    if bl.get("name_match"):
        done = set()
        for t, i in (name_mentions if bl["name_match"] == "auto" else place_mentions)(words, [fi.get("name") or f for f, fi in fillers], start, end - 1.0):
            t0 = snap(t - 0.1, max(start, t - 0.6), t + 0.3)
            L = min(L0, end - t0)
            if i in done or not free(t0, L):
                continue
            done.add(i)
            add(i, t0, L)
            log(f"B-roll đúng địa danh: {fillers[i][1].get('name') or os.path.basename(fillers[i][0])} lúc {t0:.1f}s")
    # 2) đúng lúc nhắc tới cảnh có trong Source
    last = -1e9
    nhac = said(start, end - 1.0)
    if exact:       # lời nói rõ cảnh ("hẻm 8 mét", "phòng ngủ") được chọn chỗ trước, câu chung ("căn nhà này") chọn sau
        nhac.sort(key=lambda x: (x[1] == "facade", x[0]))
    for t, lab in nhac:
        if len(out) >= maxn:
            break
        if exact:
            if any(o[2] - 1.4 - gap < t < o[2] + o[3] + 1.2 for o in out):
                continue
        elif t - last < spacing:
            continue
        i, sc = clip_for([lab])
        if i is None:
            continue
        t0 = snap(t - 0.1, max(start, t - 0.6), t + 0.3)
        L1 = min(L0, end - t0)
        if exact:       # cảnh kế đã có chỗ: thu ngắn cho vừa
            L1 = min([cut_at_room(i, t0, L0), L1] + [o[2] - gap - t0 for o in out if o[2] > t0])
        if not free(t0, L1 if exact else L0) or (exact and L1 < 1.1):
            continue
        last = add(i, t0, L1)
        log(f"B-roll khớp lời: “{lab}” lúc {t0:.1f}s → {os.path.basename(fillers[i][0])} ({sc:.2f})")
    # 3) ít quá thì thêm vài cảnh ở chỗ trống dài, chọn cảnh hợp lời nói gần đó nhất
    need = int(bl.get("min", 2)) - len(out)
    if need > 0 and end - start > L0 + 1:
        n_try = 12
        for k in range(n_try):
            if need <= 0:
                break
            t = start + (k + 0.5) * (end - start - L0) / n_try
            t = snap(t, t - 0.5, t + 0.5)
            if not free(t, L0) or any(abs(t - o[2]) < spacing * 1.5 for o in out):
                continue
            labs = [lab for _, lab in said(t - 2.0, t + L0 + 1.0)] or \
                (["facade", "living"] if bl.get("strict") else ["facade"])
            if exact:
                labs = [x for x in labs if x not in ROOMS and x != "map"] or ["facade"]
            i, sc = clip_for(labs, need=thr if exact else 0.12 if bl.get("strict") else -9, lap=0.3 if bl.get("strict") else 1.5 if bl.get("fresh") else 0.15)   # "fresh": cảnh chưa dùng trước
            if i is not None and cut_at_room(i, t, L0) >= L0:
                add(i, t, L0)
                need -= 1
    out.sort(key=lambda o: o[2])
    return out
