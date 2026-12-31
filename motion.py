"""Chuyển cảnh và thẻ chữ động, dựng bằng Chrome không màn hình (thư mục motion/).

- chuyen_canh: gl-transitions (MIT) cho lúc vào / ra cảnh trám.
- the_dong: HyperFrames (Apache-2.0) cho các thẻ motion của mograph.py.

Lỗi gì cũng chỉ ghi nhật ký rồi trả về như chưa có phần này: video vẫn ra với cách cắt cảnh / thẻ tĩnh cũ.
"""
import json
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
MOTION = os.path.join(HERE, "motion")
MAU = "%04d.jpg"
# video (bt709, dải hẹp) <-> JPEG cho Chrome (bt601, dải đủ): đi qua RGB để màu về lại y như cũ
RA_JPG = "scale=in_color_matrix=bt709:in_range=tv,format=gbrp,scale=out_color_matrix=bt601:out_range=full,format=yuvj444p"
TU_JPG = "scale=in_color_matrix=bt601:in_range=full,format=gbrp,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


def chrome():
    for p in (os.environ.get("CHROME_PATH"), shutil.which("google-chrome"), shutil.which("google-chrome-stable"),
              shutil.which("chromium")):
        if p and os.path.exists(p):
            return p
    return None


def san_sang(goi):
    """Trả về lý do chưa chạy được, hoặc "" nếu đủ đồ."""
    if not shutil.which("node"):
        return "máy chưa có Node"
    if not os.path.isdir(os.path.join(MOTION, "node_modules", goi)):
        return f"chưa cài {goi}"
    return "" if chrome() else "máy chưa có Chrome"


def _chay(cmd, timeout, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:])
    return r


# ------------------------------------------------------- chuyển cảnh ----
def _canh(t0, L, dai, che):
    """(vào, ra): có làm chuyển cảnh ở 2 đầu không. Chỗ B-roll đang che miệng (sửa giọng) thì cắt thẳng."""
    vao = not any(a < t0 + dai and b > t0 for a, b in che)
    ra = not any(a < t0 + L and b > t0 + L - dai for a, b in che)
    return vao, ra


def chuyen_canh(base, overlays, cfg, nguon, nen, tmp, log, che=()):
    """Nướng chuyển cảnh vào 2 đầu từng cảnh trám. Độ dài và vị trí cảnh giữ nguyên nên lời nói không lệch.

    nguon(j, nhãn vào, nhãn ra) -> (input ffmpeg, bộ lọc) dựng cảnh trám j đúng khung;
    nen(nhãn vào, nhãn ra) -> bộ lọc lấy phần video chính nằm dưới cảnh trám.
    Trả về overlays mới (tệp đã nướng), hoặc overlays cũ nếu không làm được.
    """
    tc = cfg["broll"].get("transition") or {}
    kieu = [k for k in tc.get("names") or [] if k]
    # exit_names: kiểu lúc RA khỏi cảnh trám (không ghi thì giống lúc vào); "Cut" = cắt thẳng
    kieu_ra = [k for k in tc.get("exit_names") or [] if k] or kieu
    if not overlays or not tc.get("enabled") or not kieu:
        return overlays
    thieu = san_sang("gl-transitions")
    if thieu:
        log(f"Chuyển cảnh: {thieu}, giữ kiểu cắt thẳng")
        return overlays
    try:
        return _chuyen_canh(base, overlays, cfg, nguon, nen, tmp, log, che, kieu, kieu_ra, float(tc.get("duration", 0.3)))
    except Exception as e:  # noqa: BLE001
        log(f"Chuyển cảnh bị lỗi, giữ kiểu cắt thẳng ({e})")
        return overlays


def _chuyen_canh(base, overlays, cfg, nguon, nen, tmp, log, che, kieu, kieu_ra, dai):
    import pipeline
    fps = int(cfg["output"]["fps"])
    d = os.path.join(tmp, "chuyen")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    viec, canh = [], []
    for j, (_, _, t0, L, _) in enumerate(overlays):
        tong = max(1, round(L * fps))
        n = min(round(dai * fps), tong // 4)
        vao, ra = _canh(t0, L, n / fps, che) if n >= 3 else (False, False)
        vao, ra = vao and kieu[j % len(kieu)] != "Cut", ra and kieu_ra[j % len(kieu_ra)] != "Cut"
        clip = os.path.join(d, f"goc{j}.mp4")
        ins, loc = nguon(j, "0:v", "v")
        _chay(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", loc, "-map", "[v]", "-an",
              "-frames:v", str(tong), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", clip], 600)
        tong = min(tong, round(pipeline.probe(clip)["duration"] * fps))
        if tong < 4 * n:
            vao = ra = False
        canh.append((clip, tong, n, vao, ra))
        for dau, bat, i0 in (("vao", vao, 0), ("ra", ra, tong - n)):
            if not bat:
                continue
            p = {k: os.path.join(d, f"{dau}{j}_{k}_{MAU}") for k in ("nen", "tram", "ra")}
            _chay(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, t0 + (i0 - 0.5) / fps):.4f}", "-i", base,
                   "-filter_complex", nen("0:v", "x") + f";[x]{RA_JPG}[v]", "-map", "[v]", "-frames:v", str(n), "-q:v", "2", p["nen"]], 300)
            _chay(["ffmpeg", "-y", "-v", "error", "-i", clip, "-vf",
                   f"trim=start_frame={i0}:end_frame={i0 + n},setpts=PTS-STARTPTS,{RA_JPG}", "-q:v", "2", p["tram"]], 300)
            a, b = (p["nen"], p["tram"]) if dau == "vao" else (p["tram"], p["nen"])
            viec.append({"ten": (kieu if dau == "vao" else kieu_ra)[j % (len(kieu) if dau == "vao" else len(kieu_ra))], "n": n, "a": a, "b": b, "ra": p["ra"]})
    if not viec:
        return overlays
    v = pipeline.probe(canh[0][0])["video"]
    f = os.path.join(d, "viec.json")
    with open(f, "w") as fh:
        json.dump({"chrome": chrome(), "width": v["w"], "height": v["h"], "viec": viec}, fh)
    _chay(["node", os.path.join(MOTION, "chuyencanh.js"), f], 900)
    moi = []
    for j, (o, (clip, tong, n, vao, ra)) in enumerate(zip(overlays, canh)):
        if not (vao or ra):
            moi.append(o)
            continue
        ins, fc, doan = ["-i", clip], [], []
        dem = 1
        for dau, bat in (("vao", vao), ("giua", True), ("ra", ra)):
            if not bat:
                continue
            if dau == "giua":
                fc.append(f"[0:v]trim=start_frame={n if vao else 0}:end_frame={tong - n if ra else tong},"
                          f"setpts=PTS-STARTPTS,setsar=1[giua]")
            else:
                ins += ["-framerate", str(fps), "-i", os.path.join(d, f"{dau}{j}_ra_{MAU}")]
                fc.append(f"[{dem}:v]{TU_JPG},setsar=1[{dau}]")
                dem += 1
            doan.append(f"[{dau}]")
        fc.append("".join(doan) + f"concat=n={len(doan)}:v=1:a=0[v]")
        ra_tep = os.path.join(d, f"xong{j}.mp4")
        _chay(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-r", str(fps),
              "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", ra_tep], 600)
        moi.append((ra_tep, dict(pipeline.probe(ra_tep), kind="video"), o[2], o[3], 0.0))
    log("Chuyển cảnh (gl-transitions): " + ", ".join(
        f"{kieu[j % len(kieu)]} {o[2]:.1f}s" for j, o in enumerate(overlays) if canh[j][3] or canh[j][4]))
    return moi


# ----------------------------------------------------- thẻ chữ động ----
def the_dong(items, highlights, facts, cfg, tmp, dirs, log):
    """Dựng các thẻ motion (mograph.schedule) thành khung hình PNG trong suốt có chuyển động.

    Trả về {vị trí trong items: {"mau", "start", "fps", "y"}}; rỗng nếu không làm được (dùng thẻ tĩnh).
    """
    mc = cfg.get("mograph") or {}
    if not mc.get("animate", True) or not any(it["kind"].startswith("mg_") for it in items):
        return {}
    thieu = san_sang("hyperframes")
    if thieu:
        log(f"Thẻ chữ động: {thieu}, dùng thẻ tĩnh")
        return {}
    try:
        return _the_dong(items, highlights, facts, cfg, mc, tmp, dirs, log)
    except Exception as e:  # noqa: BLE001
        log(f"Thẻ chữ động bị lỗi, dùng thẻ tĩnh ({e})")
        return {}


def _the_dong(items, highlights, facts, cfg, mc, tmp, dirs, log):
    import math

    import mograph
    from extras import find_font, hexc
    W, fps, le = int(cfg["output"]["width"]), int(cfg["output"]["fps"]), 60
    bw, bh = int(mc.get("width", 940)), int(mc.get("height", 380))
    H = (bh + 2 * le + 1) // 2 * 2
    the, vi_tri, khung = [], {}, 0
    for i, it in enumerate(items):
        c = mograph.card_data(it, highlights, facts, cfg) if it["kind"].startswith("mg_") else None
        if not c:
            continue
        n = max(1, math.floor((it["t1"] - it["t0"]) * fps))
        the.append({"kind": it["kind"], "s": khung / fps, "L": n / fps, "c": c})
        vi_tri[i] = (khung, n)
        khung += n
    if not the:
        return {}
    d = os.path.join(tmp, "the_dong")
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(os.path.join(MOTION, "the"), d)
    shutil.copy(find_font(dirs, ("Anton-Regular.ttf", "Anton")), os.path.join(d, "anton.ttf"))
    shutil.copy(find_font(dirs, ("BeVietnamPro-Black.ttf", "BeVietnamPro-ExtraBold.ttf")),
                os.path.join(d, "bevietnam.ttf"))
    r, g, b, _ = hexc(mc.get("bg", "#2B2716"))
    du_lieu = {"W": W, "H": H, "le": le, "bw": bw, "bh": bh, "accent": mc.get("accent", "#FFD400"),
               "bg": f"rgba({r},{g},{b},{int(mc.get('bg_alpha', 232)) / 255:.3f})", "the": the}
    with open(os.path.join(d, "du-lieu.js"), "w", encoding="utf-8") as fh:
        fh.write("window.DU_LIEU = " + json.dumps(du_lieu, ensure_ascii=False).replace("</", "<\\/") + ";\n")
    # HyperFrames đọc cỡ khung và độ dài ngay trong HTML
    p = os.path.join(d, "index.html")
    with open(p, encoding="utf-8") as fh:
        html = fh.read()
    html = html.replace('data-width="1080" data-height="500" data-duration="1"',
                        f'data-width="{W}" data-height="{H}" data-duration="{khung / fps:.6f}"')
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(html)
    ra = os.path.join(tmp, "the_dong_ra")
    shutil.rmtree(ra, ignore_errors=True)
    env = dict(os.environ, HYPERFRAMES_BROWSER_PATH=chrome(), HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1",
               HYPERFRAMES_NO_UPDATE_CHECK="1", HYPERFRAMES_SKIP_SKILLS="1")
    _chay([os.path.join(MOTION, "node_modules", ".bin", "hyperframes"), "render", d, "-o", ra,
           "--format", "png-sequence", "--fps", str(fps), "--no-browser-gpu", "--quiet"], 900, env=env)
    anh = sorted(f for f in os.listdir(ra) if f.endswith(".png"))
    if len(anh) < khung:
        raise RuntimeError(f"thiếu khung hình ({len(anh)}/{khung})")
    for k, f in enumerate(anh):   # đánh số lại cho ffmpeg đọc
        os.rename(os.path.join(ra, f), os.path.join(ra, f"the_{k:05d}.png"))
    log(f"Thẻ chữ động (HyperFrames): {len(the)} thẻ, {khung} khung hình")
    return {i: {"mau": os.path.join(ra, "the_%05d.png"), "start": s, "n": n, "fps": fps, "y": int(items[i].get("y", mc.get("y", 190))) - le}
            for i, (s, n) in vi_tri.items()}
