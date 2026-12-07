# Hoa Vinh Edit Video · Team Hoa Vinh

Web edit video dọc tự động, chạy miễn phí:

- **Trang web**: `docs/index.html`, đăng bằng GitHub Pages.
- **Máy edit**: `.github/workflows/edit-video.yml` chạy trên GitHub Actions
  (tải thư mục Google Drive → Whisper nghe lời → cắt lặng/từ đệm → ghép cảnh trám →
  chỉnh màu, phụ đề, chữ nhấn, logo → xuất 1080x1920).
- **Bộ máy edit**: `pipeline.py` (+ `run_job.py` chạy từng bước).
- **Skill ZIP** người dùng tải lên được lưu ở `skills/`.
- Video thành phẩm nằm ở Release `videos`, tự xoá sau 3 ngày.
