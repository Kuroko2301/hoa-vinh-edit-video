# Hoa Vinh Edit Video · Team Hoa Vinh

Web edit video dọc tự động, chạy miễn phí:

- **Trang web**: `docs/index.html`, đăng bằng GitHub Pages.
- **Máy edit**: `.github/workflows/edit-video.yml` chạy trên GitHub Actions
  (tải thư mục Google Drive → Whisper nghe lời → cắt lặng/từ đệm → ghép cảnh trám →
  chỉnh màu, phụ đề, chữ nhấn, logo → xuất 1080x1920).
- **Bộ máy edit**: `pipeline.py` (+ `run_job.py` chạy từng bước).
- **Skill ZIP** người dùng tải lên được lưu ở `skills/`.
- Video thành phẩm nằm ở Release `videos`, tự xoá sau 3 ngày.

## Cập nhật 26/12/2026

- **Chuyển cảnh** vào / ra cảnh trám bằng [gl-transitions](https://github.com/gl-transitions/gl-transitions) (MIT),
  **thẻ chữ động** (giá, kết cấu, lô đất, cách mặt tiền) bằng [HyperFrames](https://github.com/heygen-com/hyperframes)
  (Apache-2.0). Code ở `motion.py` + thư mục `motion/`, chạy bằng Chrome có sẵn trên máy GitHub.
  Phần này lỗi thì video vẫn ra với kiểu cắt thẳng và thẻ tĩnh. Cách chỉnh, tắt: xem `CONG-CU-SKILL.md`.

## Cập nhật 23/12/2026

- Thư viện máy edit lên bản mới nhất: gdown 7.0.1 (tải Google Drive), VieNeu-TTS 3.9.0 + sea-g2p 0.13.0 (sửa giọng),
  librosa 1.1.0, kaldi-native-fbank 1.24.0, PyYAML 6.0.5. Các thư viện còn lại vốn đã là bản mới nhất.

## Cập nhật 09/12/2026

- Skill **Video Siêu Ngắn** (không B-roll) và **Video Siêu Ngắn – B-roll** làm giống 2 video mẫu Di gửi:
  tiêu đề 3 dòng `title.style = "sieu_ngan"` (📍 đường • quận / điểm mạnh vàng font Anton / ngang x dài • tầng • giá),
  form cuối hiện khung trước rồi chữ, B-roll dạng thẻ ngang 1080x810 dưới tiêu đề với nền là video chính làm mờ
  (`broll.mode = "card"`), chèn đúng chỗ ngừng nói trước form (`broll.placement = "smart"`) + tiếng whoosh.
- Che số nhà / biển số xe / số điện thoại: OCR mới (rapidocr 3), phân loại SĐT / biển số / số nhà,
  bám theo vật khi máy quay lia hoặc xe chạy.
- Whisper `large-v3-turbo` (nghe tiếng Việt chuẩn hơn, nhanh hơn medium), thư viện và GitHub Actions bản mới nhất.
- **Sửa giọng nói sai thông số** (`voice_fix`, `voice.py`): so lời nói với tin đăng (giá, tầng, phòng ngủ,
  ngang, dài, diện tích); chỗ nói sai được đọc lại bằng giọng nhái từ chính video (VieNeu-TTS v3 Turbo, CPU),
  web tự nghe lại bằng Whisper, chưa rõ thì tạo lại tối đa 5 lần, không đạt thì giữ giọng gốc.
  Bản B-roll đặt cảnh trám che miệng đúng chỗ đã sửa (`voice_fix.cover`).
