# Bộ công cụ edit: skill chọn công cụ nào, kiểu nào

Mỗi skill là 1 tệp ZIP có `skill.json` (+ font, logo, khung form, âm thanh). Web đọc `skill.json` rồi **chỉ mở
những công cụ skill bật**, đúng kiểu skill ghi. Phần nào skill không ghi thì dùng mặc định (tắt hoặc kiểu cơ bản).

| Công cụ | Mục trong skill.json | Các kiểu có sẵn |
| --- | --- | --- |
| Nghe lời nói | `whisper` | `model`: `large-v3` (chuẩn nhất, mặc định skill EVA), `large-v3-turbo` (nhanh gấp đôi); `prompt`: tên riêng hay gặp; `fix_words`: {"chữ sai": "chữ đúng"} |
| Cắt lặng, từ đệm | `cut` | `max_gap` (giây lặng tối đa), `fillers` (à, ừ, ờ…), `retakes` (cắt chỗ nói vấp nói lại), `stretch` + `max_syllable` (cắt chữ ngân dài dính "ờ…") |
| Sửa giọng nói sai thông số | `voice_fix` | `kinds`: price, floors, rooms, width, length, area; `cover`: che miệng bằng B-roll |
| Màu | `grade` | `preset`: `mat_sang` (EVA), `trong_treo`, `natural`, `sang_trong`, `dien_anh`; hoặc `filter` ffmpeg riêng |
| Tiêu đề mở đầu | `title` | `style`: `tu_khoa` (TÊN ĐƯỜNG - QUẬN đỏ gạch chân / thông số chữ tròn trắng / 7.X TỶ đỏ), `sieu_ngan` (📍 đường • quận / câu to vàng / kích thước • tầng • giá), `hook_stack` (Vườn Lài), mặc định 3 dòng; `ai`: AI nhìn hình tự viết tiêu đề (mặc định bật, `false` = tắt; skill có `lines` cố định thì giữ `lines`); `hook_mode` (khi AI bận): `auto` (máy ghép câu hỏi tò mò), `strong` (điểm mạnh tin đăng); `until_form`, `exact_price`, `sizes`, `y`, `fonts` |
| Kiểu Phát Nhà Ngon | `title`, `emphasis`, `form` với `style`: `phat_nha_ngon` | Tiêu đề thanh trắng + DT xanh to + chữ viết tay, chữ nhấn đi cặp, form khung xanh ô lục giác (chữ gõ ra). Kèm `pins` (ghim đỏ khi nhắc chợ, trường, chung cư), `recap` (bảng tóm tắt trước form); `title.script`: ghi sẵn dòng viết tay |
| Chữ nhấn | `emphasis` | `style`: `board` (nhãn nhỏ + chữ to Anton, kiểu Claude edit), `sticker` (Vườn Lài), mặc định (chữ vàng pop) |
| Thẻ motion | `mograph` | `kinds`: `mg_route` (cách mặt tiền / hẻm N m), `mg_dims` (lô đất ngang x dài, nở hậu, m²), `mg_floors` (ngôi nhà từng tầng), `mg_price` (CHỦ CHÀO giá); `y`, `accent`, `bg`; `animate`: thẻ chuyển động bằng HyperFrames (mặc định bật, `false` = thẻ tĩnh) |
| Phụ đề | `subtitles` (`through_form`: giữ phụ đề khi form đã hiện) | `style`: `tu_khoa` (chữ 2 tầng: chữ nhỏ có chân + TỪ KHOÁ to nghiêng gạch chân, đỏ cho số/giá/điểm mạnh, trắng cho phần khác; `keywords` thêm từ khoá riêng, `y`, `y_title`, `size`, `lead_size`); mặc định: `font`, `size`, `y`, `words_per_line`, `highlight` (màu chữ đang nói), `uppercase` |
| Cảnh trám (B-roll) | `broll` | `mode`: `full` (toàn khung) / `card` (thẻ ngang, nền mờ); `placement`: `smart`; `match` (máy nhìn hình, chèn đúng lúc người nói nhắc tới cảnh đó), `min`, `max`, `length`, `start` |
| Chuyển cảnh vào / ra cảnh trám | `broll.transition` | `enabled` (mặc định bật, `false` = cắt thẳng), `duration` (giây, 0.3), `names`: các kiểu dùng lần lượt, mặc định `WhipPan` (lia nhanh), `CrossZoom` (zoom xuyên), `LensPush` (đẩy ống kính). Hơn 400 kiểu khác xem ở gl-transitions.com, ghi đúng tên. Thêm `~` sau tên để chạy ngược (`InvertedPageCurl~` = lật trang phủ vào), `Cut` = cắt thẳng, `exit_names`: kiểu riêng lúc ra |
| Cảnh trám nửa trên | `broll.split` | `enabled`, `height`, `max`: lúc nhắc tới địa điểm, cảnh trám chỉ nằm nửa trên, người nói vẫn thấy ở dưới |
| Che số | `mask` | `aroll`, `broll`, `every`, `boxes` (vùng che tay), `fine_every` (cứ N nhịp soi kỹ tìm bảng số nhà nhỏ, lâu hơn khoảng 1,5 lần; 0 = tắt), `blue_plate` (dò thêm bảng số nhà men xanh theo màu, che được cả bảng bị hoa / dây điện che một phần; tự bật khi có `fine_every`), `carry` (số nhịp bám tiếp khi máy lỡ không đọc được) |
| Khung giá / thẻ thông số / bản đồ | `price_box`, `spec_card`, `map` | bật `enabled` |
| Logo | `logo` | `file`, `width`, `y`, `opacity` |
| Chữ thương hiệu mờ | `watermark` | `text`, `y`, `size`, `opacity`, `color` |
| Form cuối | `form` | `frame` (ảnh khung), `trigger` (câu bắt đầu form), `loai`, `rooms_short`, `animate` |
| Âm thanh hiệu ứng | `sfx` | gắn tệp cho từng lúc: `title`, `emphasis`, `mg`, `broll`, `price`, `spec`, `map`, `form`, `ding` (diện tích và giá), `pin`, `recap` |
| Nhạc nền | `audio` | `music`, `music_db`, `denoise`, `loudnorm` |

Kiểu **`hieu_thich_nha`** (đặt ở `subtitles.style` và `title.style`, file `hieuthichnha.py`): tiêu đề ĐƯỜNG – QUẬN / kích thước / `4.x Ty`,
chữ nhấn 1–3 dòng hiện từng từ theo lời nói (vàng: số, giá, điểm mạnh; trắng: địa danh, công năng), tự né mặt, canh giữa ở `x` 475 rộng `max_w` 690
để chừa cột nút TikTok. `brand`: tên thương hiệu người nói xưng ở cuối. `sfx`: `gia` (nói giá), `so` (sổ hồng / xem nhà), `ten` (xưng tên).
`broll.name_match`: tệp cảnh trám đặt tên theo địa danh (`aeon.mp4`, `nha ga t3.mp4`, `cho tan huong.mp4`) thì hiện đúng lúc nói tới nơi đó.

Skill mẫu đầy đủ nhất: `skills/eva-chuan-claude-edit.zip` (EVA chuẩn – giống Claude edit).
Skill chữ từ khoá đỏ (theo 3 video mẫu 18/12): `skills/tu-khoa-do-review-nhanh.zip`.
Skill Phát Nhà Ngon (theo 7 video mẫu 29/12): `skills/phat-nha-ngon-xanh.zip`.
Skill Hiếu Thích Nhà (theo 28 video mẫu CTV Hiếu 29/12): `skills/hieu-thich-nha.zip`.
