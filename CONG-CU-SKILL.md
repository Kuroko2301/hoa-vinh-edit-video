# Bộ công cụ edit: skill chọn công cụ nào, kiểu nào

Mỗi skill là 1 tệp ZIP có `skill.json` (+ font, logo, khung form, âm thanh). Web đọc `skill.json` rồi **chỉ mở
những công cụ skill bật**, đúng kiểu skill ghi. Phần nào skill không ghi thì dùng mặc định (tắt hoặc kiểu cơ bản).

| Công cụ | Mục trong skill.json | Các kiểu có sẵn |
| --- | --- | --- |
| Xuất video | (không chỉnh trong skill) | Mọi skill xuất theo chuẩn "bản A": 1080x1920, 60fps, SDR bt709, H.264 slow CRF 20, tối đa 12M, AAC 160k. Mục `output` trong skill.json bị bỏ qua |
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
| Cảnh trám nửa trên | `broll.split` | `enabled`, `height`, `max`: lúc nhắc tới địa điểm, cảnh trám chỉ nằm nửa trên, người nói vẫn thấy ở dưới. `all`: mọi cảnh trám đều nằm nửa trên; `fit_face` + `min_height`: tự thu thấp để không che mặt; `feather`: bề dày mép dưới mờ dần (px) |
| Ảnh bìa đầu video | `cover` | `enabled`, `duration` (0.1 giây): đặt khung bìa ở ngay khung hình đầu để TikTok / Facebook lấy làm ảnh bìa (dùng với `title.style` `mgd_selfie` / `mgd_toan_than`). Ảnh bìa tự động khi đăng bài cũng lấy khung này |
| Số khổng lồ sau lưng người | `big_number` | `enabled`, `kinds` (`area`, `price`), `duration`, `height`: tách người bằng MODNet, con số phóng ra sau lưng người đúng lúc nói; không thấy người thì tự về nhãn thường |
| Thương hiệu | `brand` | `name`, `tag` (`{quận}` tự thay bằng quận của căn), `watermark`, `y`, `size`, `opacity`, `color`, `outline`: tên trên form, ảnh bìa và chữ mờ suốt video |
| Che số | `mask` | `aroll`, `broll`, `every`, `boxes` (vùng che tay), `fine_every` (cứ N nhịp soi kỹ tìm bảng số nhà nhỏ, lâu hơn khoảng 1,5 lần; 0 = tắt), `blue_plate` (dò thêm bảng số nhà men xanh theo màu, che được cả bảng bị hoa / dây điện che một phần; tự bật khi có `fine_every`), `carry` (số nhịp bám tiếp khi máy lỡ không đọc được) |
| Khung giá / thẻ thông số / bản đồ | `price_box`, `spec_card`, `map` | bật `enabled` |
| Logo | `logo` | `file`, `width`, `y`, `opacity` |
| Chữ thương hiệu mờ | `watermark` | `text`, `y`, `size`, `opacity`, `color` |
| Form cuối | `form` | `frame` (ảnh khung), `trigger` (câu bắt đầu form), `loai`, `rooms_short`, `animate` |
| Âm thanh hiệu ứng | `sfx` | gắn tệp cho từng lúc: `title`, `emphasis`, `mg`, `broll`, `price`, `spec`, `map`, `form`, `ding` (diện tích và giá), `pin`, `recap` |
| Nhạc nền | `audio` | `music`, `music_db`, `denoise`, `loudnorm` |

Kiểu **`hieu_thich_nha`** (đặt ở `subtitles.style` và `title.style`, file `hieuthichnha.py`): tiêu đề ĐƯỜNG – QUẬN / kích thước / `4.x Ty`,
chữ nhấn 1–3 dòng hiện từng từ theo lời nói (vàng: số, giá, điểm mạnh; trắng: địa danh, công năng), tự né mặt, canh giữa ở `x` 475 rộng `max_w` 690
để chừa cột nút TikTok. `brand`: tên thương hiệu người nói xưng ở cuối. Skill Hiếu Thích Nhà luôn tắt `voice_fix`: Di muốn giữ nguyên giọng anh Hiếu nói "đồng" (02/01/2027). `sfx`: `gia` (nói giá), `so` (sổ hồng / xem nhà), `ten` (xưng tên).
`broll.name_match`: tệp cảnh trám đặt tên theo địa danh (`aeon.mp4`, `nha ga t3.mp4`, `cho tan huong.mp4`) thì hiện đúng lúc nói tới nơi đó.
Form cuối `form.style: "hieu_thich_nha"`: bảng xanh viền vàng, trái là số giá (`3.8`, `4.X` khi chỉ nói "4 tỷ mấy", LIÊN HỆ khi không biết giá), phải là TÊN ĐƯỜNG và QUẬN,
tự điền từ tin đăng / lời nói; hiện từ câu trong `form.trigger`, `y` mặc định 924 và tự né mặt, `slide` là số giây lướt từ trái vào.

Kiểu **`mgd_selfie`** và **`mgd_toan_than`** (đặt ở `title.style`, file `moigioiduy.py`):
- `mgd_selfie`: tên đường nền khói đen + chữ viết tay cam phóng nhỏ dần (`title.script` để ghi sẵn) + diện tích đỏ viền kem; nhãn vàng có 3 mũi tên nháy,
  thông số bậc thang, nhãn kính, giá vàng nổi, dấu tích xanh, nút Follow khi nói "theo dõi"; form băng nâu đỏ ngang khung có ảnh nhà (`form.y`, `form.fade`).
- `mgd_toan_than`: nhãn cam + NHÀ N TẦNG + thẻ giá nghiêng `8.x Đ` (giá thật hiện sau), cặp chữ trắng - cam, thẻ lô đất THÔNG SỐ,
  bản đồ OpenStreetMap thật màu nâu cam (`map.style`: `mgd`), thẻ giá xanh trượt từ trái. Không có form cuối.
- Ảnh nhà trên form / bìa: cảnh trám giống mặt tiền nhất, không có thì lấy khung thấy rõ căn nhà trong video chính. `sfx` thêm: `boom` (số khổng lồ), `card`, `pop`.

Kiểu **`chi_hang`** (đặt ở `title.style`, `emphasis.style`, `form.style`, `watermark.style`, file `chihang.py`):
- Tiêu đề: TÊN ĐƯỜNG vàng kem viền xanh đậm / quận · loại nhà chữ viết tay / câu hook trên thanh vàng chanh (`hook` để ghi sẵn; skill Chị Hằng dùng câu ghép theo mẫu, `ai`: true thì AI viết) /
  diện tích, ngang x dài + giá đỏ `8.xT` (`exact_price`: true thì hiện đúng giá). Chữ nhấn 2 dòng xếp lệch bậc, địa điểm có ghim đỏ, bảng kem cuối video.
- `subtitles.style`: `o_do`: phụ đề 1–2 dòng in hoa nghiêng, ô đỏ (`highlight`) chạy theo từ đang nói; tự đổi độ cao nếu đè mặt; "8 tỷ 9" viết gọn "8T9".
- `watermark`: `text`, `x`, `y`, `size`, `opacity`: tên thương hiệu mờ suốt video.

Kiểu **`tram`** (đặt ở `title.style`, `emphasis.style`, `cover.style`, file `tram.py`): thẻ động màu cam hoặc vàng theo 8 video mẫu chị Trâm.
- Mở đầu: nhãn đường · quận, dòng "4 × 22M · 6.x Đ" và một cảnh hoạt hình. `title.scene`: `auto` | `chon_nha` | `tin_nhan` | `duong_dua` | `bien_hieu`; `title.theme`: `auto` | `cam` | `vang`. `auto` đổi theo căn, cùng một căn luôn ra cùng kiểu.
- Thẻ hiện lúc nói: khuôn đất kín màn hình (có nở hậu), xếp tầng, sơ đồ vị trí, bảng giá trượt từ trái, cặp chữ trắng + cam. Chữ kiểu "vừa gửi", "hiếm", "công nhận" chỉ hiện khi người nói có nói.
- `cover.style`: `tram`: bìa vàng QUẬN | tên đường đỏ | băng trắng "7Đ5 - TL".
- `subtitles.unit`, `title.unit` (kiểu `hieu_thich_nha`): đổi chữ đơn vị giá trên màn hình, ví dụ `"Đồng"`.

Kiểu **`cuong`** (đặt ở `title.style`, `emphasis.style`, file `cuong.py`): tiêu đề và chữ nhấn là thẻ hình xanh – vàng.
- Tiêu đề có ngay từ khung hình đầu: `lead` ("Nhà phố") / tên đường – quận / viên xanh kích thước + thẻ vàng giá `6.x TỶ` (`exact_price`: true thì hiện đúng giá), giữ `duration` giây.
- Thẻ hiện đúng lúc nói: Kết cấu, Phòng ngủ | Vệ sinh, Ngang | Dài, giá, hẻm / mặt tiền, pháp lý, điểm mạnh, "Liên hệ XEM NHÀ"; danh sách "Vị trí" đánh số
  thêm dòng khi nói tới chỗ mới, tự ghép khoảng cách ("Chợ Tân Hương 200m"). Thẻ tự dời hoặc thu nhỏ để không che mặt.
- `sfx.cg`: tiếng lúc thẻ hiện, `sfx.ding`: tiếng lúc thẻ giá hiện. Không có form cuối.

Kiểu **`the_do`** (đặt ở `title.style`, file `hoang.py`, skill `skills/anh-hoang-mau-mac-dinh.zip` = Mẫu mặc định + khung này): bảng đỏ vát cạnh + 3–5 thanh trắng chữ đen.
- Dòng chữ tự ghép từ tin đăng và lời nói: giảm giá (chỉ khi có ghi / có nói số tiền), hẻm / mặt tiền, đường - quận, DT, số tầng, giá `NHỈNH 7` (`exact_price`: true thì ghi đúng giá).
- `discount`: false = không ghi số tiền giảm; `unit`: `toi` (củ tỏi thay chữ tỷ) hoặc `TỶ`; `max_lines`, `top`; `lines`: ghi sẵn từng dòng (`{T}` = tỷ). Khung nằm giữa thanh tìm kiếm và cột nút TikTok, tự né mặt.

Công đoạn thêm của skill **Mẫu mặc định** (file `macdinh.py`), skill khác muốn dùng thì ghi thêm:

| Mục trong skill.json | Tác dụng |
| --- | --- |
| `input.smart` | Máy xem hết tệp trong Drive (có hay không có thư mục đều được): video review = dài nhất trong các clip có tiếng người nói; hình app = ảnh chụp đầy chữ; còn lại là cảnh trám. Video "Đã edit" / "Video gốc" bị bỏ qua |
| `whisper.prompt_style`: `natural` | Gợi ý cho Whisper viết thành câu từ hình app (đường, phường, khu, giá). Mọi skill: nếu AI nghe sót từ 4 giây lời nói trở lên thì tự nghe lại với gợi ý khác |
| `cut.stutter`, `cut.by_audio` | Cắt nói lắp 1–2 chữ ("là là"), cắt chỗ ngập ngừng đo thẳng trên âm thanh |
| `face_light` | Làm sáng nhẹ mặt người nói: `amount` 0–1, `target` độ sáng mong muốn |
| `audio.target_lufs` | Đo rồi chỉnh giọng về đúng mức (TikTok: -14), nhật ký ghi lại độ to của thành phẩm |
| `subtitles.words_min`, `max_w` | Mỗi dòng 3–4 chữ (đi với `words_per_line`: 4), không ngắt giữa số và đơn vị, giữa tên riêng |
| `mograph`: thẻ `mg_place`, `must`, `icons`, `dodge_face` | Thẻ vị trí (ghim đỏ), các thẻ bắt buộc có, thẻ giá có hình, thẻ né mặt |
| `title.dodge_face` | Khối tiêu đề né mặt người nói |
| `broll.amenity`, `strict`, `name_match`: `auto` | Tách cảnh tiện ích khỏi cảnh đường phố; không chèn cảnh lệch lời; tên tệp ("vòng xoay lăng cha cả") khớp lời nói thì hiện đúng lúc |
| `broll.exact` | Khớp chặt hơn (skill anh Hoàng): ảnh chụp bản đồ chỉ hiện lúc nói vị trí; nói phòng ngủ / bếp / WC mà không có đúng cảnh đó thì giữ hình người nói; chỗ sửa giọng cũng chỉ che bằng cảnh hợp lời |

Skill đủ công đoạn (mẫu mặc định của Di): `skills/mau-mac-dinh.zip`.
Từ 31/12/2026 đây là skill có sẵn duy nhất trên web (người mới vào chỉ thấy skill này). Muốn đổi mẫu: thay đúng tệp zip này.
Skill mẫu đầy đủ nhất: `skills/eva-chuan-claude-edit.zip` (EVA chuẩn – giống Claude edit).
Skill Môi Giới Di – Selfie dùng kiểu chữ 3 tầng (`title.look: "3_tang"`, mã `chu3tang.py`, theo 6 video mẫu 31/12): dòng dẫn nhỏ, từ khoá to chuyển sắc, dòng viết tay. `subtitles.soft`: phụ đề một màu, hiện và tan nhẹ. `brand.cta`: câu trong nút đỏ lúc mời liên hệ. Bỏ `title.look` thì về kiểu cũ.
Skill chữ từ khoá đỏ (theo 3 video mẫu 18/12): `skills/tu-khoa-do-review-nhanh.zip`.
Skill Phát Nhà Ngon (theo 7 video mẫu 29/12): `skills/phat-nha-ngon-xanh.zip`.
Skill Hiếu Thích Nhà (theo 28 video mẫu CTV Hiếu 29/12): `skills/hieu-thich-nha.zip`.
Hai skill Môi Giới Duy (theo 15 video mẫu 31/12): `skills/moi-gioi-duy-selfie.zip` (cầm máy tự quay), `skills/moi-gioi-duy-toan-than.zip` (quay toàn thân). Chữ thương hiệu: Selfie "MÔI GIỚI DI", Toàn thân "MÔI GIỚI DUY". Hai skill viết giá bằng "Đồng", không dùng "Tỷ".
Skill Chị Hằng – Nhà Chính Chủ (theo 8 video mẫu 31/12): `skills/chi-hang-nha-chinh-chu.zip`. Giá viết "T" thay "Tỷ", không hiện mã số căn, không sửa giọng (`voice_fix` tắt).
Skill Anh Cường – Thẻ xanh vàng (theo 8 video mẫu 31/12, bám kiểu của 5 video tháng 12): `skills/anh-cuong-the-xanh-vang.zip`. Không form cuối, không logo, không sửa giọng (`voice_fix` tắt).

Skill Trâm Nhà Đẹp: `skills/tram-nha-dep-chu-vang.zip` là bản dùng chính (từ 02/01/2027 theo góp ý chị Trâm: thẻ động màu vàng như mẫu Diệp Minh Châu, luôn có hình khuôn đất khi biết ngang × dài, chữ lấy từ tin đăng). `skills/tram-nha-dep-the-cam.zip`: cùng kiểu, màu cam hoặc vàng tự đổi. Không form cuối, không sửa giọng (`voice_fix` tắt).

## Chính tả tên đường (tự chạy cho mọi skill)
`duong.py` đối chiếu tên đường AI nghe được và tên đọc từ ảnh tin đăng với `assets/duong_hcm.json` (đường TP.HCM theo quận),
sửa trước khi làm phụ đề, tiêu đề, ảnh bìa và form. Chỉ sửa khi chắc; tên lạ giữ nguyên và ghi cảnh báo trong nhật ký.

## Âm lượng giọng
Skill có `audio.target_lufs` (-14 = chuẩn TikTok): câu nói nhỏ được kéo lên, câu to kéo xuống cho đều rồi mới chỉnh cả video về đúng mức.
Tắt phần kéo đều: `"audio": {"level": false}`.
- `"denoise": "ai"`: lọc ồn môi trường bằng DeepFilterNet (tải 1 lần, lỗi thì tự về cách lọc nhẹ; `denoise_db` là mức giảm ồn, mặc định 14). `"clear": true`: giọng rõ hơn (bớt ù, sáng phụ âm).

## Cắt sát hơn (chỉ bật khi skill khai báo)
- `cut.repeats`: bỏ câu nói lặp số liệu (2 câu liền nhau cùng ngang x dài), câu "Nếu..." bỏ lửng, cụm 4 chữ trở lên đã nói y hệt ở trước. Không ghi gì thì theo `cut.restarts`. Câu có giá, tên đường, lời chào luôn giữ.
- Tên đường trên ảnh bìa (2 skill Môi Giới Duy): tin đăng → tên thư mục Drive ("18.45 Nguyễn Nhữ Lãm") → lời nói, chỉ khi là đường có thật và chắc chắn; không chắc thì ghi phường, quận.
- Giá mới: tên thư mục Drive ghi "Giá mới 5.9 ..." thì thắng giá trong ảnh app. Sửa giọng (`voice_fix`) đọc lại giá, và cả đơn giá "78 triệu 1 mét vuông" nếu đơn giá đó tính theo giá cũ.
- Giá mới dài hơn giá cũ ("5 đồng 9" thành "5 đồng 85") mà câu sau nói liền: video được nới thêm dưới 1 giây ở chỗ đó cho đọc trọn chữ. Giá đã đọc rõ ở một chỗ thì dùng lại giọng đó cho các chỗ khác. Không sửa số tầng từng phần ("3 tầng trên") và diện tích ban công, phòng, sân.
- `grade.preset: "trong_sang"`: màu trong, tươi, trắng sạch. Thẻ bản đồ Môi Giới Duy chỉ hiện khi tìm đúng đường trong đúng quận.
- Form cuối 2 skill Môi Giới Duy (`formduy.py`): `form.look: "diem_manh"` ghi 2 điểm mạnh nhất của căn nhà (ô tô ngủ trong nhà, mặt tiền, tặng nội thất, ngang lớn, hẻm ô tô, nở hậu...), chỉ lấy điều có trong tin đăng hoặc lời nói. `form.theme`: `"do"` (Selfie) / `"xanh"` (Toàn thân). `form.photo`: `"nguoi"` (khung hình thấy rõ mặt người nói) / `"nha"`. Bỏ `look` thì về form cũ. Hiện từ câu `form.trigger` ("hãy để lại"...) tới hết video.
- `cut.restarts` cũng bỏ cả đoạn nói hỏng rồi nói lại từ đầu dù chữ có khác (`speechfix.again`): hai lần mở đầu giống nhau từ 5 chữ, đoạn sau có đủ ý và con số của đoạn trước.
- `broll.keywords`: thêm cụm từ khớp cảnh trám riêng cho skill, ví dụ `{"alley": ["khu vực này"]}`.
- `cut.restarts`: bỏ câu bỏ dở, câu nói lại theo cách khác. Câu có con số mà câu sau không nhắc lại thì luôn giữ.
- `cut.tails`: bớt câu đệm cuối câu lặp lại "đó quý anh chị ha" (giữ lần đầu, lần cuối, cứ 3 lần giữ 1).
- `cut.keep`: chừa bao nhiêu giây ở mỗi đầu chỗ nghỉ (mặc định 0.1). `broll.repeat`: mỗi cảnh trám hiện tối đa mấy lần (mặc định 2, cần `strict`).

## Phông chữ kiểu 3 tầng
`title.fonts`: `{"key": [tên font, tệp, cỡ], "lead": [tên, tệp], "hand": [tên, tệp]}`; `key` dùng chung cho mọi từ khoá.
