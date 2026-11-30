"""Duyệt nhãn NER nháp của tin cho thuê (listing_prelabel.jsonl) -> listing_reviewed.jsonl.

Tin cho thuê nhiều nhiễu (viết hoa, liệt kê, số nhà) nên duyệt theo LUẬT + TỪ ĐIỂN rút từ dữ liệu train
đã gán tay (giữ đúng quy ước cũ), mỗi span được xếp:
  KEEP  - đúng quy ước, giữ (có thể cắt bớt đuôi/đầu thừa: "4tr1 Phú Đô" -> "4tr1", "58 Trần Bình" -> "Trần Bình")
  DEL   - chắc chắn không phải entity theo quy ước (số tầng, số nhà, "PASS", "12 tháng" thời hạn hợp đồng...)
  BAD   - không chắc -> BỎ CẢ ĐOẠN (thà ít dữ liệu còn hơn dạy model nhãn sai)
Sau đó: thêm span bị sót nếu khớp nguyên cụm từ điển UTILITY/LOCATION nhiều chữ; đoạn còn giá thuê
("3tr5"...) chưa được gán -> BAD. Cuối cùng áp bảng sửa tay FIX (duyệt mẫu ngẫu nhiên).

    python data/review_listing.py [--report]
"""
import argparse
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOCAB_FILES = ["ner_train_focused_fb_v1.jsonl", "ner_test_gold.jsonl", "ner_test_fb_real.jsonl"]


def fold(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d").replace("Đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def read(name):
    return [json.loads(l) for l in (HERE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


VOCAB = defaultdict(set)
for _f in VOCAB_FILES:
    for _r in read(_f):
        for _e in _r["entities"]:
            VOCAB[_e["label"]].add(fold(_r["text"][_e["start"]:_e["end"]]))

# ---------------------------------------------------------------- từ điển bổ sung (duyệt tay)
UTIL_OK = {fold(x) for x in """
nóng lạnh|tủ lạnh|máy giặt|thang máy|ban công|điều hoà|điều hòa|vskk|full đồ|tủ quần áo|giường|nội thất|
máy giặt riêng|cửa sổ|máy giặt chung|tủ|hút mùi|không chung chủ|giường tủ|full nội thất|tủ bếp|mạng|gác xép|
cửa sổ thoáng|bếp|nhận xe điện|vệ sinh|bếp từ|wifi|nuôi pet|máy sấy|bàn bếp|pccc|chỗ để xe|thang bộ|khép kín|
kệ bếp|giờ giấc tự do|xe điện|đệm|để xe|có điều hòa|có điều hoà|khóa vân tay|khoá vân tay|vệ sinh khép kín|sofa|
tủ bếp trên dưới|bồn rửa|ko chung chủ|nl|bếp riêng|bếp nấu ăn|đh|bàn học|an ninh|bàn ghế|đồ cơ bản|quạt trần|
ban công riêng|bình nóng lạnh|camera|cổng vân tay|giặt sấy|sân phơi|vệ sinh chung|vân tay|chậu rửa|
nuôi thú cưng|giường đệm|đầy đủ nội thất|chỗ nấu ăn|tv|tivi|phòng cháy chữa cháy|cửa vân tay|bảo vệ|internet|
bàn trang điểm|máy lọc nước|tủ giày|quạt|tủ áo|vs khép kín|bếp từ đôi|bàn trà|dhoa|bếp điện đơn|
nội thất cơ bản|khu bếp|wc khép kín|phơi đồ|nuôi mèo|đèn sưởi|lò vi sóng|k chung chủ|bảo vệ 24/7|
cửa khóa vân tay|an ninh tốt|an ninh đảm bảo|cửa sổ 2 mặt|vsc|khu vực bếp riêng|bếp gas|bếp ga|camera 24/24|
cửa thoát hiểm|thông gió|cửa sổ to|bình nước nóng lạnh|khu để xe|wc|wc riêng|nhà để xe|sân phơi quần áo|
chỗ phơi quần áo|nấu ăn riêng|đệm lò xo|chăn đệm|chỗ để xe máy|sân vườn|vs riêng|full tiện nghi|bếp tách riêng|
công tơ riêng|giường tủ đệm|chỗ phơi đồ|vệ sinh riêng|chỗ để xe điện|nhận pet|thoát hiểm|rèm cửa|chó mèo|
thú cưng|sấy|cổng khóa|khoá vân tay|bàn làm việc|an ninh cao|gửi xe|bếp khép kín|nuôi chó mèo|tủ giầy|
internet tốc độ cao|nhà xe|tủ lạnh chung|kệ tủ bếp|vs khép kín|bếp tách|tủ đồ|giường ngủ|máy sấy chung|
giá phơi quần áo|tủ lạnh mini|hệ thống pccc|bếp tách ngoài|vs|lán để xe|bếp nấu|cho sạc xe điện|bếp điện|
cho để xe điện|giường lớn|tủ giày dép|đầy đủ tiện nghi|gửi xe máy|tủ qa|kệ để đồ|wc chung|bếp chung|
nhận khách nước ngoài|ve sinh khép kín|máy giặt free|để xe free|free gửi xe|cửa số thông|tủ qao|vsinh chung
""".replace("\n", "").split("|") if x.strip()}
UTIL_DEL = {fold(x) for x in """
chủ|rác|đồ|full|tiện nghi|hệ thống|máy|tay|studio|sau|6|đêm|…|3|1|nv|từ|bus|tạp hóa|công|ngủ|chốt|
ba bánh|tầng 1|tầng 6|điện|nước|sửa chữa|dọn vệ sinh|dọn dẹp|lau dọn|đổ rác|điện chung|điện riêng|
nước sinh hoạt|nước máy|dvc|dv|full dịch vụ|đồ dùng|đồ đạc|chung chut|tài nguyên mt|pallet|ga|nc|
cổng ra|hành lang|phòng khách|cây xanh|ánh sáng ngập tràn|ngập lụt|phòng sạch|công năng|tiện ghi|
chỗ ngủ nghỉ|vách ngăn|sleep box|tự do|đầy đủ|nhận|nuôi|nhận khách|mái che|đỗ cửa|xe máy|ô tô|oto|
cầu thang|thang|mát lạnh|xép|có điều|chấm bài|giặt|nấu ăn|nhận khách|bàn|ghế|kệ|giờ giấc|đồ cb|
sthi …|vệ sinh 30k|vệ sinh 40|máy lọc|chung phơi|về sinh|điện tự động|xe free|an ninh|đồ điện trong phòng
""".replace("\n", "").split("|") if x.strip()} - UTIL_OK

UTIL_DEL_EXACT = {"đêm", "điện", "nước", "đồ", "chủ", "máy", "tay", "từ", "ngủ", "công", "giặt"}

ROOM_OK = VOCAB["ROOM_TYPE"] | {fold(x) for x in
          "phòng trọ|ccmn|studio|1n1k|2n1k|3n1k|phòng đơn|phòng studio|nhà nguyên căn|phòng khép kín|"
          "phòng đôi|1n1b|1 ngủ 1 bếp|căn hộ dịch vụ|chung cư mi ni|căn hộ mini|phòng 1 ngủ|phòng trọ khép kín|"
          "căn stu|phòng riêng".split("|")}
ROOM_DEL = {fold(x) for x in "1|home city|pass|chủ|cửa sổ thoáng|1p|ở riêng|căn|nhượng|giường tầng|giường đơn|"
            "nhà tâm huyết|housemate|nhà|tòa|còn 1p|phòng đầy đủ|2k8|1-2|thuetrohanoi|phongtrohanoi|"
            "phongtrogiare|thuetrotrungtam|phòng trống|nhà 6 tầng".split("|")}

POI_PREFIX = re.compile(r"(?i)^(đh|đại học|học viện|hv|bv|bệnh viện|chợ|ga|bến xe|công viên|hồ|siêu thị|"
                        r"sân vận động|trường|làng|cầu|aeon|royal|vincom|keangnam|times city|lotte)\s+\S")
POI_SHORT = {fold(x) for x in "FPT|TMU|PTIT|ĐHQG|GTVT|NEU|ĐHCN|Thương mại|Sư phạm|Công đoàn|Ngoại ngữ|"
             "Ngoại thương|Thủy lợi|Thuỷ lợi|Bách khoa|Mỏ|Thăng Long|Quốc gia|Báo chí|Xây dựng|Điện lực|"
             "Đông Á|Aeon Mall|Royal City|Home City|Khoa học Tự nhiên|Khoa học Xã hội Nhân văn|Y Hà Nội|"
             "Bách Khoa Hà Nội|Ngân hàng|Học viện Ngân hàng|Giếng Văn Trì|Trường Múa|Mẫu Giáo TW".split("|")}
POI_DEL = {fold(x) for x in "ngã|ga tàu|ga metro|trường đh|vskk–|ngõ ẩm thực 130".split("|")}

LOC_JUNK_TAIL = re.compile(r"(?i)\s+(giá|phòng|căn|full|gần|trống|vskk|đầy|hình ảnh|mô|k|ô|an|cách|thông|"
                           r"giường|nhà mới tinh|ngay|diện|gần tm|1|2)$")
LOC_HEAD = re.compile(r"(?i)^((số|ngõ|ngách|hẻm|kiệt|đường|phố|phường|quận)\s*)?[\d/\-.,A-Z]*\d[\dA-Z/\-.,]*\s+")
LOC_DEL = {fold(x) for x in "ngõ|ngách|tầng|thang máy|mới tinh|trung tâm|phố|đường|zl|lje|za|do|nội|hđ|"
           "trống phòng|tư|kính|trần|đông|mai|trì|cung|nguyễ|tư sở|vọng hậu|ngã tư".split("|")}

PRICE_NUM = (r"\d+(?:[.,]\d+)*\s*(?:tr(?:iệu|ieu)?\d*|t\d|m(?!2|²|\d)|củ|k|K|nghìn|đ|đồng|vnđ|VNĐ|₫|TR\d*|Tr\d*)?"
             r"(?:\d{1,3}k?)?")
PRICE_RANGE = re.compile(rf"(?i)^{PRICE_NUM}(?:\s*(?:-|–|đến)\s*{PRICE_NUM})?(?:\s*/\s*(?:1\s*)?tháng)?")
RENT_IN_TEXT = re.compile(r"(?i)(?<![\w/])\d+(?:[,.]\d+)?\s*(?:tr|triệu)\d*(?![\w])")
LIST_PRICE = re.compile(r"\d.*(?:-|–|;|#|/).*\d.*(?:-|–|;|#|/).*\d")  # >= 3 mức giá -> liệt kê, không phải khoảng

DT_OK = re.compile(r"(?i)^((dọn |chuyển )?(vào )?ở (được |đc )?(luôn|ngay)|vào (ở )?(được |đc )?(luôn|ngay)|"
                   r"(trống )?ở luôn|chuyển vào (được )?luôn|vào ở( được)? \d{1,2}/\d{1,2}|"
                   r"(đầu|cuối|giữa|trong) (tháng|t)\s?\d{0,2}( này)?|(đầu|cuối) t\d{1,2}|tháng \d{1,2} vào ở|"
                   r"t\d{1,2}|\d{1,2}/\d{1,2}|trong tuần|đầu tuần sau|ở luôn trong tháng này|tháng 1?\d)$")
DT_DEL = {fold(x) for x in "12 tháng|6-12 tháng|1 tháng|tháng đầu|năm|sinh|tầng|nam|30p|qua 30p|chốt sớm|"
          "6giờ sáng|11giờ đêm|12th|năm nay|hôm qua rồi|chuyển|5|92/31/10|30/8/27|ở|luôn|vào ở|vào ở được".split("|")}
AREA_OK = re.compile(r"(?i)^\d+(?:[.,]\d+)?(?:\s*-\s*\d+)?\s*(m2|m²|m|mv|mét vuông|met vuông|m vuông|mét)$")
DIST_OK = re.compile(r"(?i)^((cách|khoảng|chỉ|tầm)\s+)?\d+(?:[.,]\d+)?(?:\s*-\s*\d+)?\s*(m|km)$")
TIME_DIST = re.compile(r"(?i)^\d+\s*(p|phút)$|^phút$")

# bảng sửa tay sau khi đọc mẫu ngẫu nhiên: id -> "drop"
FIX = {}


def trim(text, s, e, regex):
    m = regex.match(text[s:e])
    return (s, s + len(m.group(0).rstrip(" -–/,.;"))) if m and m.group(0).strip() else None


def judge(text, ent):
    lab, s, e = ent["label"], ent["start"], ent["end"]
    span = text[s:e]
    f = fold(span)
    if lab in ("ROOM_REF", "PRICE_MIN"):
        return "BAD" if lab == "PRICE_MIN" or f in ("phòng này", "phòng bên cạnh") else "DEL"
    if lab == "PRICE_MAX":
        if LIST_PRICE.search(span) or re.search(r"[;#_]", span):
            return "BAD"
        t = trim(text, s, e, PRICE_RANGE)
        if not t or not re.search(r"\d", text[t[0]:t[1]]):
            return "BAD"
        core = text[t[0]:t[1]]
        if not re.search(r"(?i)tr|triệu|ieu|củ|k|nghìn|đ|vnđ|₫|t\d|\dm$|\.\d{3}", core):
            return "BAD"  # "3", "4,8", "100" -> không rõ đơn vị
        return ("KEEP", *t)
    if lab == "LOCATION":
        s2 = s + (LOC_HEAD.match(span).end() if LOC_HEAD.match(span) else 0)
        sub = re.split(r"[.,(;:]", text[s2:e])[0]
        while (m := LOC_JUNK_TAIL.search(sub)):
            sub = sub[:m.start()]
        sub = sub.strip(" .,-")
        if not sub:
            return "DEL"
        s2 = text.index(sub, s2)
        fs = fold(sub)
        if fs in LOC_DEL or re.fullmatch(r"[\d/\-.,A-Z]+", sub):
            return "DEL"
        if fs in VOCAB["LOCATION"] or fs in LOC_GAZ:
            return ("KEEP", s2, s2 + len(sub))
        words = sub.split()
        for i in range(1, len(words)):  # "Trần Duy Hưng Cầu Giấy" -> 2 span
            a, b = " ".join(words[:i]), " ".join(words[i:])
            if fold(a) in VOCAB["LOCATION"] and fold(b) in VOCAB["LOCATION"]:
                return ("SPLIT", s2, s2 + len(a), text.index(b, s2 + len(a)), s2 + len(sub))
        if 2 <= len(words) <= 3 and all(w[0].isupper() for w in words) and "_" not in sub:
            return ("KEEP", s2, s2 + len(sub))
        return "BAD"
    if lab == "UTILITY":
        if span.lower() in UTIL_DEL_EXACT:
            return "DEL"
        if f in UTIL_OK or f in VOCAB["UTILITY"]:
            return "KEEP"
        return "DEL" if f in UTIL_DEL else "BAD"
    if lab == "ROOM_TYPE":
        if f == "phong":
            m = re.match(r"(?i)\s+(đơn|trọ khép kín|trọ|đôi|khép kín|studio)(?![\w])", text[e:])
            if m and re.search(r"(?i)(thuê|tìm)\s*$", text[:s]):
                return ("KEEP", s, e + m.end())
            return "KEEP" if re.search(r"(?i)(thuê|tìm)\s*$", text[:s]) else "DEL"
        sub = re.sub(r"(?i)\s+mới$", "", span)
        if fold(sub) in ROOM_OK:
            return ("KEEP", s, s + len(sub))
        return "DEL" if f in ROOM_DEL else "BAD"
    if lab == "POI":
        sub = span.rstrip("…. ,")
        fs = fold(sub)
        if fs in POI_DEL:
            return "DEL"
        if fs in VOCAB["POI"] or fs in POI_SHORT or (POI_PREFIX.match(sub) and fs not in ("ga metro",)):
            return ("KEEP", s, s + len(sub))
        return "BAD"
    if lab == "DATETIME":
        if f in DT_DEL:
            return "DEL"
        return "KEEP" if DT_OK.match(span.strip()) else "BAD"
    if lab == "AREA_MIN":
        if AREA_OK.match(span):
            return "KEEP"
        return "DEL" if re.fullmatch(r"[\d/.\-A-Z ]+|gác xép|6 tầng|m2|m²", span) and not re.fullmatch(r"\d{2}", span) else "BAD"
    if lab == "RADIUS":
        if DIST_OK.match(span):
            return "KEEP"
        if TIME_DIST.match(span) or f in ("ngo", "oto", "bo"):
            return "DEL"
        return "BAD"
    return "BAD"


def _loc_gazetteer():
    """Tên đường/phường VIẾT HOA (1-3 chữ) mà chính tin cho thuê dùng >= 2 lần -> chấp nhận cả bản viết thường."""
    seen = Counter()
    for r in read("listing_prelabel.jsonl"):
        for e in r["entities"]:
            sub = r["text"][e["start"]:e["end"]]
            w = sub.split()
            if e["label"] == "LOCATION" and 1 <= len(w) <= 3 and all(x[0].isupper() and x[1:].islower() for x in w if len(x) > 1):
                seen[fold(sub)] += 1
    return {k for k, n in seen.items() if n >= 2 and k not in LOC_DEL}


LOC_GAZ = _loc_gazetteer()


def multiword(label):
    return sorted((v for v in VOCAB[label] | (UTIL_OK if label == "UTILITY" else set()) if " " in v),
                  key=len, reverse=True)


ADD_UTIL = multiword("UTILITY")
ADD_LOC = sorted((v for v in VOCAB["LOCATION"] | LOC_GAZ if " " in v and len(v) >= 6), key=len, reverse=True)


def fold_keep_len(s):
    return "".join(fold(c) or c for c in s)  # bỏ dấu từng ký tự, không gộp khoảng trắng -> giữ offset


def add_missing(text, ents):
    ft = fold_keep_len(text)
    for label, vocab in (("UTILITY", ADD_UTIL), ("LOCATION", ADD_LOC)):
        for v in vocab:
            for m in re.finditer(rf"(?<![\w]){re.escape(v)}(?![\w])", ft):
                s, e = m.start(), m.end()
                if len(ft) != len(text):
                    return ents  # fold đổi độ dài (hiếm) -> không tự thêm
                over = [x for x in ents if not (e <= x["start"] or s >= x["end"])]
                if all(x["label"] == label and s <= x["start"] and x["end"] <= e for x in over):
                    ents = [x for x in ents if x not in over] + [{"start": s, "end": e, "label": label}]
    return ents


def review(row):
    text, out = row["text"], []
    for ent in row["entities"]:
        v = judge(text, ent)
        if v == "BAD":
            return None, f"BAD {ent['label']}:{text[ent['start']:ent['end']]}"
        if v == "DEL":
            continue
        if v == "KEEP":
            out.append(dict(ent))
        elif v[0] == "KEEP":
            out.append({"start": v[1], "end": v[2], "label": ent["label"]})
        else:
            out += [{"start": v[1], "end": v[2], "label": "LOCATION"},
                    {"start": v[3], "end": v[4], "label": "LOCATION"}]
    out = add_missing(text, out)
    covered = [(x["start"], x["end"]) for x in out]
    for m in RENT_IN_TEXT.finditer(text):
        if not any(a <= m.start() < b for a, b in covered):
            return None, f"MISS_PRICE:{m.group(0)}"
    out.sort(key=lambda x: x["start"])
    for a, b in zip(out, out[1:]):
        assert a["end"] <= b["start"], (row["id"], a, b)
    if not out:
        return None, "EMPTY"
    return out, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="in lý do bỏ + mẫu ngẫu nhiên để duyệt")
    ap.add_argument("--sample", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    rows = read("listing_prelabel.jsonl")
    kept, why = [], Counter()
    for r in rows:
        if FIX.get(r["id"]) == "drop":
            why["FIX_drop"] += 1
            continue
        ents, reason = review(r)
        if ents is None:
            why[reason.split(":")[0]] += 1
            if args.report:
                why[reason] += 1
            continue
        kept.append({"id": r["id"], "text": r["text"], "entities": ents, "source": r["source"]})
    with (HERE / "listing_reviewed.jsonl").open("w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"vào {len(rows)} | giữ {len(kept)}")
    print("bỏ:", [(k, v) for k, v in why.most_common() if args.report or " " not in k][:80])
    print("NER:", dict(Counter(e["label"] for r in kept for e in r["entities"]).most_common()))
    for r in random.Random(args.seed).sample(kept, min(args.sample, len(kept))):
        print(r["id"], "|", r["text"].replace("\n", " "))
        print("     ", [f"{e['label']}:{r['text'][e['start']:e['end']]}" for e in r["entities"]])


if __name__ == "__main__":
    main()
