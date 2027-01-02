"""Làm sạch lời Whisper nghe được trước khi cắt / làm phụ đề:

1. bỏ câu Whisper tự bịa khi hết tiếng ("Hãy subscribe cho kênh...", "Cảm ơn các bạn đã xem video")
2. sửa chữ hay nghe nhầm trong video nhà đất ("bàn dao" -> "bàn giao", "nồi thấp" -> "nội thất",
   "một rạch hai lầu" -> "một trệt hai lầu", "nhìn 6 đồng" -> "nhỉnh 6 đồng"...)
   skill.json có thể thêm cặp riêng: "whisper": {"fix_words": {"chữ sai": "chữ đúng"}}
3. tìm chỗ nói vấp / nói lại (cùng 1 cụm 3+ chữ lặp lại liền nhau) và chữ bị kéo dài vì dính "ờ..."
   để bước cắt bỏ đi (bộ EVA: cắt âm thừa, giữ nhịp thở)
"""
import re
import unicodedata

# Câu Whisper hay tự bịa ở đoạn im lặng / tiếng ồn cuối video (tiếng Việt)
HALLUCINATIONS = [
    r"subscribe", r"đăng ký kênh", r"đăng kí kênh", r"like và share", r"bấm chuông", r"la la school",
    r"ghiền mì gõ", r"cảm ơn các bạn đã (theo dõi|xem)", r"hẹn gặp lại các bạn", r"không bỏ lỡ những video",
    r"video hấp dẫn", r"thank you for watching", r"vietsub", r"phụ đề (bởi|được)", r"amara\.org",
]

# (mẫu, thay bằng). Mẫu khớp trên chuỗi chữ thường đã nối bằng dấu cách, theo ranh giới chữ.
COMMON_FIXES = [
    (r"chợ thân hương", "chợ Tân Hương"), (r"bàn dao", "bàn giao"), (r"giao nhà|dao nhà", "giao nhà"), (r"nồi thấp|nội thấp|nồi thất", "nội thất"),
    (r"cút thép|cuốc thép|cóc thép", "cốt thép"), (r"bê tông cút", "bê tông cốt"),
    (r"(một|1) (rạch|trạch|chệt|tệt|trật)", r"\1 trệt"),
    (r"(nhìn|nhĩnh|nhính|nhịnh|nhịn|nhỉn) (\d+(?:[.,]\d+)? (?:đồng|tỷ|tỉ))", r"nhỉnh \2"),
    (r"chủ trào|chủ tràu", "chủ chào"), (r"mọi đồng tin|mọi thông tinh", "mọi thông tin"),
    (r"sát bách|sát vạch", "sát vách"), (r"ầm sen|hầm sen|đầm xen", "Đầm Sen"),
    (r"(bất|phát|bắt|bến|bác|bức) đồng sản|bất đông sản", "bất động sản"), (r"indochina", "Indochine"),
    (r"công nhận đũ", "công nhận đủ"), (r"sổ hòng", "sổ hồng"), (r"hoàn côn\b", "hoàn công"),
    (r"thương lựng", "thương lượng"), (r"hẻm xe hới", "hẻm xe hơi"), (r"lửn\b", "lửng"),
    (r"(chủ|đang|vẫn) (trào|tràu)", r"\1 chào"), (r"(một|1) (xịt|xẹc|sẹt|xiệt|xuyệt|sẹc)", r"\1 xẹt"),
    (r"hàm sang|hàm sen|đàm sen", "Đầm Sen"), (r"vật đồng sản|vật động sản", "bất động sản"),
    (r"(một|1) (trà|chệt|trệt) (thai|hai|2) (lào|làu|lầu)", "1 trệt 2 lầu"),
    (r"(một|1) (trà|chệt|trệt) (một|1) (lào|làu|lầu)", "1 trệt 1 lầu"),
    (r"(\d{1,2}) (tồng|tổng|tộng) (\d{1,3})", r"\1 đồng \3"),
    (r"mắc tiền (đưa|đường)|mặt tiền đưa", "mặt tiền đường"), (r"mắc tiền", "mặt tiền"), (r"bình thự|bệnh thự|biệt thử", "biệt thự"),
    (r"(tiếng|tiến) metro", "tuyến metro"), (r"tục đường", "trục đường"), (r"trường trinh", "Trường Chinh"),
    (r"(một|1) dệt", "1 trệt"), (r"(\d+) chiếc cánh", r"\1 chiếc tránh"), (r"bá (tầng|lầu)", r"3 \1"),
    (r"chìm nghiệm", "chiêm nghiệm"), (r"(không|có) chủ điện", r"\1 trụ điện"), (r"(không|công) nhận đủ", "công nhận đủ"),
    (r"nhanh lật", "nhanh lận"), (r"(\d+) đồng lật", r"\1 đồng lận"),
    # giọng anh Duy (3 clip căn Tân Hòa Đông, Nguyễn Nhữ Lãm 01/01/2027)
    (r"sân (?:trượng|trường|trưởng|thượn)(?! học)", "sân thượng"), (r"(\d+) (?:hồ|phồng|phòng|hòng) ngủ", r"\1 phòng ngủ"),
    (r"(?:ngăn|ngan|ngàn) (\d+(?:[.,]\d+)?|ba|bốn|năm|sáu|bảy)", r"ngang \1"), (r"(?:gà|giài|dại) (\d+(?:[.,]\d+)?)", r"dài \1"),
    (r"(xe hơi|ô tô|xe tải) (?:ngủi|ngũ|ngụ) nhà", r"\1 ngủ nhà"), (r"chục đường", "trục đường"),
    (r"rất nói nhanh", "kết nối nhanh"), (r"kinh doanh (?:tự|từ|được) tóc", "kinh doanh làm tóc"), (r"tân bình", "Tân Bình"),
    (r"bình tân", "Bình Tân"), (r"tân phú", "Tân Phú"), (r"gò vấp", "Gò Vấp"),
    (r"ngủi nhà", "ngủ nhà"), (r"(một|1) đề chủ", "1 đời chủ"), (r"ngang ba (ha|mét|nha|nè)", r"ngang 3 \1"),
    (r"ngang bốn (ha|mét|nha|nè)", r"ngang 4 \1"), (r"ngang năm (ha|mét|nha|nè)", r"ngang 5 \1"), (r"ngang sáu (ha|mét|nha|nè)", r"ngang 6 \1"),
    (r"chủ trà chỉ", "chủ chào chỉ"), (r"đường (?:chiếc|chước|trướt) nhà", "đường trước nhà"),
    (r"(hướng|theo|đường|ra|qua) văn anh", r"\1 Phan Anh"), (r"(đó|đây) nó nhanh vào", r"\1 kết nối nhanh vào"),
    (r"(?:nằm|nầm|đầu) đường cũng được", "đậu đường cũng được"), (r"rộng rãi hơn là quý", "rộng rãi lắm quý"),
    (r"(?:thay|thuê|theo) (?:ý )?thích", "theo ý thích"), (r"dài vào lạm", "dài vào là"),
    # căn Dương Thiệu Tước 01/01/2027
    (r"dài (?:chủng|chuẫn|chủn|chuẩng)", "dài chuẩn"),
    (r"(chẳng|chằng) (?:nhận|những|nhẫn) thế", r"\1 những thế"), (r"(?:có )?đu nở (?:hội|hậu|hộ)", "có nở hậu"), (r"nở (?:hội|hộ)", "nở hậu"),
    (r"(?:con|còn|công) nhận (luôn|đủ|đầy đủ)", r"công nhận \1"), (r"mét vuông (?:con|còn) nhận", "mét vuông công nhận"),
    (r"(?:gòi|gò|gồi|ngòi) (?:dầu|đầu)", "Gò Dầu"), (r"(?:ime|imea|emea|im e|im e a|i mê a|ê mê a|e me a|eon|êon|ion|ê ông|i ông|i on|ai on|aeon|a e on)(?: (?:mo|mon|môn|mô|mâu|mao|mol|mall))? tân phú", "Aeon Mall Tân Phú"),
    (r"(?:eon|êon|ion|aeon|ê ông|i on) (?:mo|mon|môn|mô|mâu|mao|mol)", "Aeon Mall"),
    (r"(1|một) chục (thẳng|tới)", r"\1 trục \2"), (r"(thẳng) (1|một) chục", r"\1 \2 trục"), (r"đổ cổng", "đỗ cổng"),
    (r"(?:xác|xát|sắt) nút giao", "sát nút giao"), (r"(?:trí|chí|kí|ký) gửi", "ký gửi"), (r"cho (?:phê|thê|thuế)", "cho thuê"),
    (r"(?:với|dưới) phần (?:bình )?luận", "dưới phần bình luận"),
    (r"(anh chị|tiện|nhà) (?:xe|xê|xay) mới", r"\1 xây mới"), (r"điều điểm cộng", "điểm cộng"),
    (r"mặt tiền đương", "mặt tiền đường"), (r"chủ (?:trang|tràng) (\d+(?:[.,]\d+)?)", r"chủ chào \1"),
    # căn Dương Văn Dương 02/01/2027
    (r"(?:bàn|bằng|bang) công", "ban công"), (r"(?:kích|kết|kít) (?:cấu|cứu) tốt", "kết cấu tốt"), (r"(?:kích|tích|kít) cấu", "kết cấu"), (r"sát (?:còi|gòi|cò|coi) (?:dầu|đầu)", "sát Gò Dầu"),
    (r"(\d+(?:[.,]\d+)?) ?m như công nhận", r"\1 mét vuông công nhận"), (r"dài bao là", "dài vào là"),
    (r"bất đồng (?:xã|sả|sảng)", "bất động sản"), (r"có (?:những|nhẫn|nhẩn) ký gửi", "có nhận ký gửi"),
    # căn Lê Cao Lãng, anh Hoàng góp ý 02/01/2027 (khu họ Lê: các đường Lê ... ở Tân Phú)
    (r"khu (?:hồ|hộ|hò|hỗ|họ|ho) (?:lê|lệ|le)", "khu họ Lê"), (r"(?:thiền|thiên|thiển|thiện) (?:trí|chí|chi|trì|trị)", "thiện chí"),
    # căn Lê Thúc Hoạch, chị Trâm góp ý 02/01/2027
    (r"(?:với|bất|bắt|vất) (?:đồng|đông|động) (?:sản|sảng)", "bất động sản"), (r"ý (?:sách|thách|xích|sích) (gia đình|của)", r"ý thích \1"),
    (r"(?:chị|chú) đang gửi chỉ", "chủ đang gửi chỉ"), (r"nhu cầu (?:tiền|tiềm) nhà", "nhu cầu tìm nhà"),
    (r"tìm nhà khó,? khó vinh lo", "tìm nhà khó, có Vinh lo"), (r"có mình lo", "có Vinh lo"),
]


def _strip(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D").lower()


def _core(w):
    return re.sub(r"[^\wÀ-ỹ]", "", (w or "").lower())


def drop_hallucinations(words, log=None):
    """Bỏ các câu Whisper bịa (thường ở cuối video). Xét theo câu (ngắt ở . ! ?)."""
    if not words:
        return words
    sents, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?…]$", w["w"]):
            sents.append(cur)
            cur = []
    if cur:
        sents.append(cur)
    out, dropped = [], []
    for s in sents:
        txt = " ".join(w["w"] for w in s).lower()
        if any(re.search(p, txt) for p in HALLUCINATIONS):
            dropped.append(txt)
            continue
        out += s
    if dropped and log:
        log("Bỏ câu Whisper tự bịa: " + " | ".join(d[:60] for d in dropped))
    return out


def fix_words(words, extra=None, log=None):
    """Sửa chữ nghe nhầm. Giữ mốc giờ: cụm thay thế có cùng số chữ thì thay từng chữ,
    khác số chữ thì dồn vào các chữ đầu của cụm (chữ thừa bị bỏ, chữ thiếu nối vào chữ cuối)."""
    if not words:
        return words
    rules = list(COMMON_FIXES) + [(re.escape(k.lower()), v) for k, v in (extra or {}).items()]
    n_fix = 0
    for pat, rep in rules:
        i = 0
        while i < len(words):
            # thử cụm 1..4 chữ bắt đầu tại i
            hit = None
            for n in range(1, 5):
                if i + n > len(words):
                    break
                seg = " ".join(_core(w["w"]) for w in words[i:i + n])
                m = re.fullmatch(pat, seg)
                if m:
                    hit = (n, m.expand(rep) if "\\" in rep else rep)
                    break
            if not hit:
                i += 1
                continue
            n, new = hit
            toks = new.split()
            tail = re.sub(r"^.*?([,.!?…]*)$", r"\1", words[i + n - 1]["w"])
            # chỉ viết hoa khi ở đầu câu: "anh chị Thiền Trí" -> "anh chị thiện chí"
            first_upper = words[i]["w"][:1].isupper() and (i == 0 or bool(re.search(r"[.!?…]$", words[i - 1]["w"].strip())))
            if len(toks) >= n:
                parts = toks[:n - 1] + [" ".join(toks[n - 1:])]
            else:
                parts = toks + [""] * (n - len(toks))
            for j in range(n):
                words[i + j]["w"] = parts[j]
            if first_upper and words[i]["w"]:
                words[i]["w"] = words[i]["w"][:1].upper() + words[i]["w"][1:]
            last = max(j for j in range(n) if parts[j]) if any(parts) else 0
            words[i + last]["w"] += tail
            # chữ rỗng: gộp thời gian vào chữ trước
            for j in range(n - 1, -1, -1):
                if not words[i + j]["w"] and j > 0:
                    words[i + j - 1]["e"] = words[i + j]["e"]
                    del words[i + j]
            n_fix += 1
            i += max(1, len(toks))
    for a, b in zip(words, words[1:]):   # "ngay cua K300" -> "ngay khu K300"
        if _core(a["w"]) in ("cua", "cu", "ku") and re.match(r"[A-Z]\d{2,4}\b", b["w"]):
            a["w"] = "khu"
            n_fix += 1
    if n_fix and log:
        log(f"Sửa {n_fix} chỗ Whisper nghe nhầm chữ (bàn giao, nội thất, trệt...)")
    return words


# chữ đơn lặp liền nhau là nói lắp ("là là", "có có"). KHÔNG kể từ láy thật ("xa xa", "từ từ", "luôn luôn", "ngày ngày")
STUTTER = set("la co thi cua va o cai can minh em anh no voi cho nay de ma duoc trong ben tren duoi mot nha gia vi toi "
              "hem duong dien ket so chu".split())


# số đếm đứng trước "đồng / tỷ", kèm các chữ Whisper hay nghe lẫn
SO_DOC = {2: {"hai"}, 3: {"ba"}, 4: {"bốn"}, 5: {"năm"}, 6: {"sáu", "xáu", "xá", "sá", "sấu", "xấu"}, 7: {"bảy", "bẩy"},
          8: {"tám"}, 9: {"chín", "chính"}, 10: {"mười"}}


def fix_price(words, facts=None, log=None):
    """Nối số bị tách ("4" + ".1" -> "4.1") và sửa giá nghe nhầm: "8 đồng chính" -> "8 đồng 9";
    "8 tầng chính" / "8 tầng 9" -> "8 đồng 9" khi con số đó sát giá trong tin đăng (nhà 5 tầng, giá 8.7 tỷ)."""
    out = []
    for w in words:
        t = w["w"].strip()
        dt = float((facts or {}).get("area") or 0)
        if out and dt and re.fullmatch(r",\d+", t) and float(t[1:]) == dt:      # "dài 15 ,78 mét vuông" là 2 số, không phải 15,78
            out[-1] = dict(out[-1], w=out[-1]["w"] + ",")
            out.append(dict(w, w=re.match(r"\s*", w["w"]).group() + t[1:]))
            continue
        if out and re.match(r"[.,]\d", t) and re.search(r"\d$", out[-1]["w"]) and w["s"] - out[-1]["e"] < 0.4:
            out[-1] = dict(out[-1], w=out[-1]["w"] + t, e=w["e"])
            continue
        out.append(dict(w))
    for a, b in zip(out, out[1:]):      # "ngang tới 5.35 lượng" -> "5.35 lận"
        if re.search(r"\d$", a["w"]) and _core(b["w"]) == "lượng":
            b["w"] = b["w"].replace("lượng", "lận")
    so = {"mốt": "1", "tư": "4"}
    for a, b, c in zip(out, out[1:], out[2:]):      # "6 đồng mốt" = 6.1 (để so được với giá mới trong tin)
        if re.search(r"\d$", a["w"]) and _core(b["w"]) in ("đồng", "tỷ", "tỉ") and _core(c["w"]) in so and not re.search(r"[.,!?…]$", b["w"]):
            c["w"] = re.sub(r"(?i)mốt|tư", so[_core(c["w"])], c["w"])
    price = float((facts or {}).get("price") or 0)
    # giá nói bằng chữ: "sáu đồng 2", hay nghe thành "xá đồng 2" (căn Nguyễn Nhữ Lãm 01/01: giá nói 6 đồng 2, tin 5.999,
    # không ra số nên không so được với tin). Chỉ đổi khi con số sát giá trong tin đăng
    for i in range(len(out) - 1):
        n = next((v for v, ws in SO_DOC.items() if _core(out[i]["w"]) in ws), None)
        if n and price and _core(out[i + 1]["w"]) in ("đồng", "tỷ", "tỉ") and abs(n - price) <= 1 \
                and not re.search(r"[.,!?…]$", out[i]["w"].strip()):
            if log:
                log(f"Sửa giá nghe nhầm: “{out[i]['w'].strip()} {out[i + 1]['w'].strip()}” → “{n} đồng”")
            out[i]["w"] = re.match(r"\s*", out[i]["w"]).group() + str(n)
    for i in range(1, len(out) - 1):
        m = re.fullmatch(r"\d{1,2}", out[i - 1]["w"].strip())
        don = out[i]["w"].strip().lower()
        x = re.fullmatch(r"(chính|chín|\d{1,2})([.,!?…]*)", out[i + 1]["w"].strip().lower())
        if not m or not x or don not in ("đồng", "tầng", "tồng", "tổng"):
            continue
        n = "9" if x.group(1).startswith("chín") else x.group(1)
        nxt = out[i + 2]["w"].strip().lower() if i + 2 < len(out) and not x.group(2) else ""
        if x.group(1) == "chính" and re.match(r"(chủ|xác|diện|thức|giữa|là)\b", nxt):   # "6 đồng chính chủ gửi" là nói thật
            continue
        if don != "đồng":
            if not price or abs(float(f"{m.group()}.{n}") - price) > 0.6 or re.match(r"(tầng|lầu|phòng|mét|m$|trệt|lửng|x$|pn|wc)", nxt):
                continue
        elif x.group(1).isdigit():
            continue
        old = " ".join(out[k]["w"].strip() for k in (i - 1, i, i + 1))
        lead = re.match(r"\s*", out[i]["w"]).group()
        out[i]["w"], out[i + 1]["w"] = lead + "đồng", re.match(r"\s*", out[i + 1]["w"]).group() + n + x.group(2)
        if log:
            log(f"Sửa giá nghe nhầm: “{old}” → “{m.group()} đồng {n}”")
    return out


def find_retakes(words, min_len=3, max_span=6.0, stutter=False):
    """Chỗ nói vấp rồi nói lại: cụm >= min_len chữ, ngay sau đó (cách <= 1 chữ) lặp lại y hệt.
    Trả về [(t0, t1)] là đoạn nói lần ĐẦU (bỏ đi, giữ lần nói lại cho trọn)."""
    toks = [_strip(_core(w["w"])) for w in words]
    cuts, i = [], 0
    while i < len(words):
        found = None
        for L in range(6, (1 if stutter else min_len) - 1, -1):
            if i + 2 * L > len(words):
                continue
            a = toks[i:i + L]
            if not all(a):
                continue
            if L < min_len and (any(c.isdigit() for x in a for c in x) or (L == 1 and a[0] not in STUTTER)
                                or (L == 2 and a[0] == a[1])):
                continue
            for gap in (0, 1) if L >= min_len else (0,):
                b = toks[i + L + gap:i + 2 * L + gap]
                if L < min_len and [_core(w["w"]) for w in words[i:i + L]] != \
                        [_core(w["w"]) for w in words[i + L:i + 2 * L]]:
                    continue   # "cửa của", "có cổ": khác dấu là 2 chữ khác nhau
                if gap and re.search(r"[.!?…]$", words[i + L - 1]["w"]):
                    continue   # "...nha quý anh chị. Nếu quý anh chị nào...": 2 câu khác nhau, không phải nói lại
                if a == b and words[i + L + gap]["s"] - words[i]["s"] <= max_span:
                    found = (L, gap)
                    break
            if found:
                break
        if found:
            L, gap = found
            cuts.append((words[i]["s"], words[i + L + gap]["s"], i, i + L + gap))
            i += L + gap
        else:
            i += 1
    return cuts


# chữ đệm, không tính khi so hai câu có cùng ý không
DEM = set("và thì là mà đó nè ha nha nhé á à ờ luôn nữa này kia đây rồi cũng có một 1 cái chỗ ở như thế vậy quý anh chị em của chúng ta mình "
          "đang được cho với nhà căn".split())
# câu dừng ngay sau các chữ này là bỏ dở
DO_DANG = {"ngang", "ngăn", "dài", "giá", "là", "một", "1", "của", "và", "đặc", "với", "những", "các", "tới", "gần"}


def phrases(words, gap=0.9, comma=True):
    """[(i0, i1, hết_câu)]: cụm nói, ngắt ở dấu câu hoặc chỗ nghỉ rất dài (nghỉ ngắn giữa câu không tính)."""
    out, a = [], 0
    for i, w in enumerate(words):
        t = w["w"].strip()
        rest = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        end = bool(re.search(r"[.!?…]$", t))
        if end or rest > gap or (comma and t.endswith(",")):
            out.append((a, i + 1, end or rest > gap))
            a = i + 1
    if a < len(words):
        out.append((a, len(words), True))
    return out


def restarts(words, max_words=18):
    """Câu nói hỏng rồi nói lại theo cách khác (không y hệt nên find_retakes không thấy). Trả về như find_retakes.
    - câu bỏ dở: "Và nhà của chúng ta ngang... Và căn này..."
    - câu sau mở đầu giống câu trước: "ở đây kinh doanh X, ở đây kinh doanh Y" -> giữ câu sau
    - ý câu trước nằm gọn trong câu ngay sau. Câu có con số mà câu sau không nhắc lại thì luôn giữ."""
    P, out, drop = phrases(words), [], set()
    tok = [_core(w["w"]) for w in words]
    for k, (a, b, _) in enumerate(P):
        if k + 1 >= len(P) or k in drop:
            continue
        n = [t for t in tok[a:b] if t]
        a2, b2 = P[k + 1][:2]
        b3 = P[min(k + 3, len(P) - 1)][1]
        if words[a2]["s"] - words[a]["s"] > 14 or len(n) > max_words or len(n) < 2:
            continue
        sau, xa = tok[a2:b2], tok[a2:b3]
        so = [t for t in n if re.search(r"\d", t)]
        if any(t not in xa for t in so):
            continue
        why = None
        truoc = tok[P[k - 2][0] if k > 1 else P[0][0]:a]
        if n[-1] in DO_DANG and P[k][2] and words[a2]["s"] - words[b - 1]["e"] > 0.35 and len(n) <= 9:
            why = "bỏ dở"
        def dau(x):
            while x and x[0] in ("và", "đó", "thì", "rồi", "nhưng", "nên"):
                x = x[1:]
            return x
        p, q = dau(n), dau([t for t in sau if t])
        same = 0
        while same < min(len(p), len(q)) and p[same] == q[same]:
            same += 1
        if not why and same >= 4 and len(p) <= 9 and len(q) > same:
            why = "nói lại"
        y = [t for t in n if t not in DEM]
        # câu mở đầu video giới thiệu vị trí: câu sau có nhắc lại tên đường cũng không phải nói lại
        if a == 0 or words[a]["s"] < 4 or not re.search(r"[.,!?…]$", words[a - 1]["w"].strip()):
            y = []
        if not why and len(set(y)) >= (2 if so else 3) and sum(t in xa for t in y) >= (1 if len(y) < 3 else 0.85) * len(y):
            why = "trùng ý"
        # "khỏi phải lo, căn này chỉ cần xách vali vào thôi và khỏi phải lo luôn, chỉ cần xách vali vào là ở": giữa 2 câu cùng ý
        if not why and len(set(y)) >= 5 and sum(t in xa for t in y) >= 0.6 * len(y) and all(t in xa or t in truoc for t in y):
            why = "trùng ý"
        # lần đầu nói tên đường ("ở đây là đường Gò Dầu") luôn giữ: cần cho vị trí và thẻ bản đồ
        if why and why != "bỏ dở" and any(tok[i] in ("đường", "phố") and i + 1 < b and words[i + 1]["w"].strip()[:1].isupper()
                                          and " ".join(tok[i:i + 3]) not in " ".join(tok[:a]) for i in range(a, b)):
            why = None
        if why:
            drop.add(k)
            out.append((words[a]["s"], words[a2]["s"], a, a2))
    return out


def again(words, min_same=5, span=15.0, log=None):
    """Nói hỏng cả đoạn rồi nói lại từ đầu, chữ có khác đi: "Một số còn lại thì anh chị sẽ thích nhà, mua nhà cũ... tự tay.
    Một số còn lại thì anh chị sẽ thích nhà cấp 4..." -> bỏ cả đoạn đầu. Trả về như find_retakes.
    Con số ở đoạn đầu mà đoạn sau không nhắc lại thì giữ."""
    tok = [_core(w["w"]) for w in words]
    out, i = [], 0
    while i < len(words):
        hit = None
        for j in range(i + min_same, min(len(words), i + 45)):
            if words[j]["s"] - words[i]["s"] > span:
                break
            if not (re.search(r"[.,!?…]$", words[j - 1]["w"].strip()) or words[j]["s"] - words[j - 1]["e"] > 0.25):
                continue
            n = 0
            while i + n < j and j + n < len(words) and tok[i + n] and tok[i + n] == tok[j + n]:
                n += 1
            if n < min_same or len({t for t in tok[i:i + n] if t not in DEM}) < 2:
                continue
            sau = tok[j:j + (j - i) + 12]
            y = [t for t in tok[i + n:j] if t and t not in DEM]
            if any(re.search(r"\d", t) and t not in sau for t in tok[i:j]) or sum(t in sau for t in y) < 0.5 * len(y):
                continue
            hit = j
        if hit:
            out.append((words[i]["s"], words[hit]["s"], i, hit))
            i = hit
        else:
            i += 1
    # "Khu vực này cũng không rất là ít ở tới nhà, khu vực này thì cũng rất là hiếm nhà cũ": máy nghe cũng thấy lủng củng
    nhe = {"thì", "là", "mà", "cũng", "và"}
    P, mat = phrases(words), {k for _, _, a, b in out for k in range(a, b)}
    for (a, b, het), (a2, b2, _) in zip(P, P[1:]):
        x, z = ([t for t in tok[c:d] if t and t not in nhe] for c, d in ((a, b), (a2, b2)))
        n = 0
        while n < min(len(x), len(z)) and x[n] == z[n]:
            n += 1
        if n < 3 or n == len(x) or len(x) > 12 or len(z) <= n or a in mat or any(re.search(r"\d", t) for t in x):
            continue
        mo = [w for w in words[a:b] if w.get("p", 1) < 0.3 and _core(w["w"]) not in DEM | {"ở", "sẽ", "trong"}]
        # "cũng không rất là...": không ai nói vậy, chỉ có khi đang nói hỏng
        sai = re.search(r"không rất|rất (là )?(không|cũng|thì)\b", " ".join(tok[a:b]))
        if sai or (mo and not het):
            out.append((words[a]["s"], words[a2]["s"], a, a2))
        elif log:
            log("Nghi nói hỏng nhưng giữ lại: " + " ".join("%s/%.2f" % (w["w"], w.get("p", 1)) for w in words[a:b]))
    return sorted(out)


def repeats(words):
    """Nguyên câu / cụm nói lại (không cần nằm sát nhau). Trả về như find_retakes.
    - 2 câu liền nhau cùng số liệu, cùng ý: "Nhà mình ngang tới 5.35, dài 12.2. Nhà mình ngang 5.35, dài 12.2": bỏ câu trước
    - câu bỏ lửng "Nếu quý anh chị đang tìm," mà cụm sau nhắc lại đủ: bỏ
    - cụm từ 4 chữ trở lên đã nói y hệt ở trước ("77 mét vuông công nhận"): bỏ cụm sau. Câu có giá, lời chào, tên đường thì giữ."""
    tok = [_core(w["w"]) for w in words]
    so = lambda ts: {t for t in ts if re.search(r"\d", t)}  # noqa: E731
    out, gone = [], set()

    def bo(a, b):
        t1 = words[b]["s"] if b < len(words) else words[b - 1]["e"]
        out.append((words[a]["s"], t1, a, b))
        gone.update(range(a, b))

    S = phrases(words, comma=False)
    for (a, b, _), (a2, b2, _) in zip(S, S[1:]):
        n, m = [t for t in tok[a:b] if t not in DEM], [t for t in tok[a2:b2] if t not in DEM]
        if words[a]["s"] >= 4 and so(n) and so(n) <= so(m) and len(n) >= 5 and sum(t in m for t in n) >= 0.7 * len(n):
            bo(a, b)
    P = phrases(words)
    for k, (a, b, _) in enumerate(P):
        if a in gone or words[a]["s"] < 4:
            continue
        n = [t for t in tok[a:b] if t]
        if k + 1 < len(P) and n[:1] == ["nếu"] and 3 <= len(n) <= 9:
            m = " ".join(tok[P[k + 1][0]:P[k + 1][1]])
            if " ".join(n[1:]) in m:
                bo(a, b)
                continue
        while n and n[-1] in ("luôn", "ha", "nha", "nè", "đó", "thôi", "á", "ạ"):
            n.pop()
        txt = " ".join(n)
        if len(n) < 4 or re.search(r"đồng|tỷ|tỉ|giá|chào|cảm ơn|xin|đường|\bem\b", txt):
            continue
        if n[0] in ("dài", "sâu") and "ngang" in tok[max(0, a - 5):a]:
            continue                                  # "ngang 4, | dài 22 mét": bỏ vế sau thì câu bị cụt
        truoc = " " + " ".join(t for i, t in enumerate(tok[:a]) if t and i not in gone) + " "
        if f" {txt} " in truoc:
            bo(a, b)
    return sorted(out)


def tails(words, keep_every=3):
    """Câu đệm cuối câu lặp hoài "(đó / nè / ha) quý anh chị (ha / nha)": giữ lần đầu, lần cuối và cứ 3 lần giữ 1."""
    tok = [_core(w["w"]) for w in words]
    hit = []
    for a, b, end in phrases(words, comma=False):
        j = b
        while j > a and tok[j - 1] in ("ha", "nha", "nhé", "nhá", "nè", "á"):
            j -= 1
        if j - 3 <= a + 1 or tok[j - 3:j] != ["quý", "anh", "chị"]:
            continue
        j -= 3
        while j > a + 2 and tok[j - 1] in ("đó", "nè", "ha", "nha"):
            j -= 1
        if tok[j - 1] in ("cho", "của", "với", "mời", "thì", "là", "chào", "và"):
            continue
        hit.append((words[j]["s"], words[b - 1]["e"], j, b))
    return [h for k, h in enumerate(hit) if 0 < k < len(hit) - 1 and k % keep_every]


def say_again(words):
    """Câu chữa lời "(để) mình nói lại": thừa trong video, bỏ. Trả về như find_retakes."""
    toks = [_core(w["w"]) for w in words]
    out = []
    for i in range(1, len(toks) - 1):
        if toks[i:i + 2] != ["nói", "lại"] or toks[i - 1] not in ("mình", "em", "vinh", "tôi", "anh"):
            continue
        if i + 2 < len(toks) and toks[i + 2] in ("với", "cho", "chuyện"):   # "em nói lại với chủ nhà"
            continue
        a = i - 1
        while a > 0 and toks[a - 1] in ("để", "cho"):
            a -= 1
        out.append((words[a]["s"], words[i + 1]["e"] + 0.04, a, i + 2))
    return out


def stretched(words, max_syl=0.62):
    """Chữ bị kéo dài bất thường (thường là dính "ờ..."/"à..." hoặc ngập ngừng): trả về
    [(t_cắt_từ, t_cắt_tới)] = phần đuôi thừa của chữ đó."""
    out = []
    for w in words:
        core = _core(w["w"])
        if not core or any(c.isdigit() for c in core):
            continue
        d = w["e"] - w["s"]
        keep = 0.28 + 0.035 * len(core)          # 1 âm tiết tiếng Việt nói thường ~0.2–0.4s
        if d > max(max_syl, keep + 0.3):
            out.append((w["s"] + keep, w["e"] - 0.04))
    return out
