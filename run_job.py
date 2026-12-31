"""Chạy 1 bước edit trên GitHub Actions: python run_job.py <download|transcribe|cut|broll|render>.

Thông tin công việc lấy từ biến môi trường do workflow truyền vào:
JOB_ID, DRIVE_URL, BUILTIN (JSON danh sách id skill có sẵn), SKILLS (JSON [{path|url, name}]).
"""
import json
import os
import shutil
import sys
import time

import pipeline

WORK = os.environ.get("WORK_DIR", os.path.join(os.getcwd(), "work"))
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def gh_error(msg):
    """Hiện lỗi thành annotation để trang web đọc được."""
    msg = str(msg).strip().replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::error title=Lỗi edit video::{msg[:3000]}", flush=True)


SKILL_CACHE = os.path.expanduser("~/.cache/hv-skills")


def download_skill(url, i, name, hash_=None):
    """Tải skill ZIP từ kho Supabase (link tạm có hạn). Có bộ nhớ đệm theo mã skill
    để mỗi phiên bản skill chỉ tải từ Supabase 1 lần (tiết kiệm lưu lượng miễn phí)."""
    import re
    import urllib.parse
    import urllib.request
    host = urllib.parse.urlparse(url).hostname or ""
    if not host.endswith(".supabase.co"):
        log(f"Link skill {name} không hợp lệ, bỏ qua")
        return None
    cached = None
    if hash_ and re.fullmatch(r"[0-9a-f]{16,64}", hash_):
        cached = os.path.join(SKILL_CACHE, f"{hash_}.zip")
        if os.path.exists(cached) and os.path.getsize(cached) > 0:
            log(f"Skill {name}: dùng bản đã lưu sẵn")
            return cached
    dest = cached or os.path.join(WORK, "skills_dl", f"{i}.zip")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=300) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except Exception as e:  # noqa: BLE001
        log(f"Không tải được skill {name}: {e}")
        return None
    log(f"Đã tải skill {name} ({os.path.getsize(dest) / 1e6:.1f} MB)")
    if cached:  # đánh dấu để workflow lưu bộ nhớ đệm mới
        os.makedirs(WORK, exist_ok=True)
        open(os.path.join(WORK, "skills_new"), "w").close()
    return dest


def download_skill_drive(url, i, name):
    """Tải skill ZIP từ link Google Drive (luôn lấy bản mới nhất trên Drive)."""
    import gdown
    dest = os.path.join(WORK, "skills_dl", f"d{i}.zip")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        out = pipeline.gdown_call(gdown.download, url=url, output=dest, quiet=True, fuzzy=True, use_cookies=False)
    except Exception as e:  # noqa: BLE001
        out = None
        log(f"Lỗi tải skill {name} từ Drive: {e}")
    if not out or not os.path.exists(dest):
        gh_error(f"Không tải được skill “{name}” từ Google Drive. Kiểm tra link và mở quyền "
                 "“Bất kỳ ai có đường liên kết” nha.")
        return None
    with open(dest, "rb") as f:
        if f.read(2) != b"PK":
            gh_error(f"Tệp skill “{name}” trên Drive không phải tệp ZIP.")
            return None
    log(f"Đã tải skill {name} từ Drive ({os.path.getsize(dest) / 1e6:.1f} MB)")
    return dest


# Skill có sẵn trên web nhưng là tệp ZIP đủ font + âm thanh (31/12/2026: mẫu cho anh em mới dùng thử)
BUILTIN_ZIP = {"mau-mac-dinh": ("skills/mau-mac-dinh.zip", "Mẫu mặc định")}


def skill_cfgs():
    cfgs = []
    for bid in json.loads(os.environ.get("BUILTIN") or "[]"):
        if bid in pipeline.BUILTIN_SKILLS:
            cfgs.append(dict(pipeline.BUILTIN_SKILLS[bid]))
        elif bid in BUILTIN_ZIP:
            path, name = BUILTIN_ZIP[bid]
            cfg, note = pipeline.load_skill_zip(path, os.path.join(WORK, "skills", bid), name, log)
            if note:
                log(f"Skill '{name}': {note}")
            cfgs.append(cfg)
    for i, s in enumerate(json.loads(os.environ.get("SKILLS") or "[]")):
        if s.get("url") or s.get("drive"):
            path = (download_skill_drive(s["drive"], i, s.get("name")) if s.get("drive")
                    else download_skill(s["url"], i, s.get("name"), s.get("hash")))
            if not path:
                continue
            cfg, note = pipeline.load_skill_zip(path, os.path.join(WORK, "skills", str(i)), s.get("name") or "Skill", log)
            if note:
                log(f"Skill '{s.get('name')}': {note}")
            cfgs.append(cfg)
            continue
        path = os.path.normpath(s.get("path", ""))
        if not path.startswith("skills/") or not path.endswith(".zip") or not os.path.exists(path):
            log(f"Không thấy skill {s.get('name')} ({path}), bỏ qua")
            continue
        cfg, note = pipeline.load_skill_zip(path, os.path.join(WORK, "skills", str(i)), s.get("name") or "Skill", log)
        if note:
            log(f"Skill '{s.get('name')}': {note}")
        cfgs.append(cfg)
    return cfgs


def download_local(url, dest, log, smart=False):
    """Dùng để chạy thử: DRIVE_URL = repo:test/<thư mục> lấy tệp ngay trong repo."""
    rel = os.path.normpath(url[len("repo:"):])
    if not rel.startswith("test/"):
        raise RuntimeError("Chỉ chạy thử được với thư mục test/")
    shutil.copytree(rel, dest, dirs_exist_ok=True)
    files = [os.path.join(r, n) for r, _, ns in os.walk(dest) for n in ns]
    if smart:
        import macdinh
        return (files,) + macdinh.sort_files(dest, files, log)
    plan = pipeline.plan_eva_folder([os.path.relpath(f, dest) for f in files], log)
    if plan:
        return (files, os.path.join(dest, plan[0]), [os.path.join(dest, r) for r in plan[1]],
                [os.path.join(dest, r) for r in plan[2]])
    return files, None, None, pipeline.split_info_files(files, log)


def make_preview(src, dest):
    """Bản xem trước nhẹ (720p, 30 hình/giây, ~10 lần nhẹ hơn) để trang web mở video nhanh trên điện thoại.
    Nút Tải video vẫn tải bản gốc nét. Lỗi ở đây không làm hỏng video thành phẩm."""
    import subprocess
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vf", "scale=720:-2,fps=30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", dest],
                       check=True, timeout=600)
        log(f"Bản xem nhanh: {os.path.getsize(dest) / 1e6:.1f} MB (bản gốc {os.path.getsize(src) / 1e6:.1f} MB)")
    except Exception as e:  # noqa: BLE001
        log(f"Không tạo được bản xem nhanh ({e}), trang web sẽ mở bản gốc")
        if os.path.exists(dest):
            os.remove(dest)


def main():
    stage = sys.argv[1]
    os.makedirs(WORK, exist_ok=True)
    try:
        if stage == "download":
            url = os.environ.get("DRIVE_URL", "").strip()
            if url.startswith("repo:"):
                pipeline.download_drive = download_local
            elif not url.startswith("https://drive.google.com/") and not url.startswith("https://docs.google.com/"):
                raise RuntimeError("Link Google Drive không hợp lệ")
            pipeline.stage_download(url, skill_cfgs(), WORK, log)
        elif stage == "transcribe":
            pipeline.stage_transcribe(WORK, log)
        elif stage == "cut":
            pipeline.stage_cut(WORK, log)
        elif stage == "broll":
            pipeline.stage_broll(WORK, log)
        elif stage == "render":
            last = [0]

            def pct(p):
                if p - last[0] >= 10:
                    last[0] = p
                    log(f"Xuất video {p:.0f}%")
            out = pipeline.stage_render(WORK, log, pct)
            job = os.environ.get("JOB_ID", "video")
            final = os.path.join(WORK, f"{job}.mp4")
            shutil.move(out, final)
            make_preview(final, os.path.join(WORK, f"{job}-xem.mp4"))
        else:
            raise SystemExit("stage không hợp lệ")
    except Exception as e:  # noqa
        import traceback
        traceback.print_exc()
        gh_error(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
