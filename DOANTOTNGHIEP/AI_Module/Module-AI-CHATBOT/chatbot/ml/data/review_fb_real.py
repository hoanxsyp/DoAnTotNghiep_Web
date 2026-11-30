"""Duyệt tay nhãn nháp của câu thật Facebook (fb_prelabel.jsonl) -> fb_real_reviewed.jsonl.

Nhãn nháp do model production sinh (build_fb_prelabel.py). File này chỉ ghi các CHỖ SỬA:
  DROP      : bỏ câu (bài chủ trọ/quảng cáo, câu mơ hồ, bài trùng gần nguyên văn).
  INTENT    : sửa intent.
  NER_DEL   : bỏ span nháp, theo (nhãn, cụm) — bỏ mọi lần xuất hiện khớp.
  NER_ADD   : thêm span (cụm, nhãn[, occ]); occ = lần xuất hiện thứ mấy (mặc định 0).
Câu không nhắc tới thì giữ nguyên nhãn nháp (đã đọc và chấp nhận).

Quy ước nhãn bám theo dữ liệu train (xem label_data_md.py, label_data2_ner.py):
  - giá: chỉ phần số, khoảng giá là 1 span PRICE_MAX, "/tháng" dính liền nằm trong span;
    ">X", "từ X trở lên" -> PRICE_MIN.
  - "phòng" là ROOM_TYPE khi đi sau tìm/thuê; "còn phòng không", "ai có phòng" thì KHÔNG.
  - địa danh chung ("ga tàu", "bến bus", "trường") không gán POI; số nhà không gán LOCATION.
  - tiện ích bị phủ định vẫn gán UTILITY ("không chung chủ", "ko yc nội thất").

    python data/review_fb_real.py
"""
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
SRC, OUT = HERE / "fb_prelabel.jsonl", HERE / "fb_real_reviewed.jsonl"

R, B, D, A, S, O = ("room_detail", "book_appointment", "search_room", "refine_search",
                    "compare_rooms", "out_of_scope")

DROP = {
    # bài chủ trọ / môi giới / quảng cáo lọt vào nhóm "tìm phòng"
    "0073", "0078", "0081", "0106", "0121", "0148", "0149", "0154", "0157", "0298",
    # review, than phiền dài (có tên người), câu không rõ nghĩa khi tách khỏi bài
    "0278", "0292", "0162", "0164", "0172", "0182", "0190", "0272", "0289",
    # gần trùng nguyên văn 0063 (bản ngắn hơn)
    "0026",
}

INTENT = {
    "0158": R, "0176": R, "0179": R, "0181": R, "0188": O, "0195": O, "0198": R,
    "0209": O, "0211": R, "0212": O, "0213": O, "0214": O, "0215": R, "0218": R,
    "0228": R, "0230": R, "0236": R, "0240": R, "0241": R, "0247": R, "0253": O,
    "0260": R, "0266": R, "0269": R, "0270": R, "0271": R, "0282": R, "0286": R,
    "0287": R, "0297": R, "0300": R, "0305": R, "0308": O, "0309": O, "0175": R,
}

NER_DEL = {
    "0005": [("RADIUS", "<"), ("PRICE_MIN", "2m"), ("POI", "ga tàu")],
    "0011": [("PRICE_MAX", "1m")],
    "0014": [("LOCATION", "Thanh Xuân", 1)],
    "0015": [("UTILITY", "có điều hoà"), ("UTILITY", "điện")],
    "0024": [], "0027": [("ROOM_TYPE", "trọ ngắn hạn")],
    "0029": [("DATETIME", "ở 30/9")],
    "0032": [("POI", "ga metro")],
    "0033": [("LOCATION", "Nhổn-Hồ Tùng Mậu")],
    "0038": [("ROOM_TYPE", "căn")],
    "0039": [("LOCATION", "xuân thủy doãn kế thiện")],
    "0041": [("POI", "htm")],
    "0045": [("UTILITY", "ga"), ("UTILITY", "bến bus")],
    "0046": [("UTILITY", "chung chủ")],
    "0047": [("LOCATION", "Phạm Văn Đồng Yc"), ("UTILITY", "phòng không chung chủ")],
    "0048": [("LOCATION", "Mỹ Đình Tài")],
    "0050": [("PRICE_MAX", "3tr8~4tr triệu/tháng")],
    "0061": [("UTILITY", "điện nước")],
    "0069": [("POI", "ga tàu điện")],
    "0077": [("UTILITY", "giường tầng"), ("UTILITY", "giặt máy"), ("UTILITY", "giấy chung")],
    "0079": [("POI", "ga Cầu Diễn Tài")],
    "0090": [("POI", "hà kế tấn"), ("PRICE_MAX", "3m")],
    "0095": [("UTILITY", "xe điện")],
    "0101": [("PRICE_MAX", "2p"), ("PRICE_MAX", "3tr5/1p"), ("UTILITY", "bếp")],
    "0104": [("PRICE_MAX", "3tr")],
    "0109": [("POI", "Hn")],
    "0111": [("POI", "p. Hòe Nhai")],
    "0116": [("UTILITY", "xe ôm công nghệ")],
    "0117": [("ROOM_TYPE", "phòng", 2)],
    "0118": [("PRICE_MAX", "2 triệu / người")],
    "0119": [("PRICE_MAX", "cọc 1")],
    "0123": [("LOCATION", "43"), ("DATETIME", "2-3 tháng"), ("RADIUS", "Bán kính"), ("RADIUS", "300m")],
    "0124": [("POI", "viện")],
    "0130": [("LOCATION", "Lĩnh Nam T"), ("DATETIME", "ở cuối T10")],
    "0136": [("ROOM_TYPE", "phòng 1"), ("PRICE_MIN", "mk")],
    "0139": [("ROOM_TYPE", "2 NGỦ 2 WC"), ("UTILITY", "GIẢI PHÓNG"), ("LOCATION", "TRINH"),
             ("UTILITY", "FULL"), ("UTILITY", "NỘI THẤT")],
    "0144": [("LOCATION", "bách khoa")],
    "0147": [("LOCATION", "422")],
    "0152": [("UTILITY", "có điều hoà")],
    "0153": [("POI", "128")],
    "0158": [("ROOM_TYPE", "phòng"), ("LOCATION", "147")],
    "0161": [("ROOM_TYPE", "phòng")],
    "0166": [("ROOM_TYPE", "phòng")], "0194": [("ROOM_TYPE", "phòng")], "0197": [("ROOM_TYPE", "phòng")],
    "0168": [("UTILITY", "cho nuôi mèo")],
    "0200": [("UTILITY", "tiện nghi"), ("UTILITY", "vkck")],
    "0223": [("UTILITY", "tường xây"), ("UTILITY", "gạch")],
    "0288": [("PRICE_MAX", "4tr")],
}

NER_ADD = {
    "0005": [("2m", "PRICE_MAX")],
    "0014": [("Hầm Thanh Xuân", "POI"), ("Không chung chủ", "UTILITY")],
    "0015": [("điều hoà", "UTILITY")],
    "0025": [("nhổn", "LOCATION")],
    "0027": [("trọ", "ROOM_TYPE")],
    "0029": [("30/9", "DATETIME"), ("đi xe điện", "UTILITY"), ("nuôi cún", "UTILITY"),
             ("ban công", "UTILITY")],
    "0030": [("chung chủ", "UTILITY")],
    "0032": [("ga metro nhổn", "POI"), ("k chung chủ", "UTILITY")],
    "0033": [("Nhổn", "LOCATION"), ("Hồ Tùng Mậu", "LOCATION")],
    "0039": [("xuân thủy", "LOCATION"), ("doãn kế thiện", "LOCATION")],
    "0041": [("htm", "LOCATION")],
    "0044": [("thương mại", "POI")],
    "0046": [("không chung chủ", "UTILITY")],
    "0047": [("Phạm Văn Đồng", "LOCATION"), ("không chung chủ", "UTILITY")],
    "0048": [("Mỹ Đình", "LOCATION"), ("ko chung chủ", "UTILITY")],
    "0050": [("3tr8~4tr", "PRICE_MAX")],
    "0066": [("Ngõ to ô tô", "UTILITY")],
    "0077": [("giường tầng", "ROOM_TYPE"), ("mấy giặt máy giấy chung", "UTILITY")],
    "0079": [("ga Cầu Diễn", "POI")],
    "0086": [("giờ giấc tự do", "UTILITY")],
    "0090": [("hà kế tấn", "LOCATION"), ("3m", "PRICE_MIN")],
    "0095": [("gửi xe điện", "UTILITY")],
    "0101": [("3tr5", "PRICE_MAX"), ("bếp tách biệt với phòng ngủ", "UTILITY")],
    "0104": [("3tr", "PRICE_MIN")],
    "0108": [("HUBT", "POI")],
    "0109": [("Hn", "LOCATION")],
    "0111": [("p. Hòe Nhai", "LOCATION")],
    "0112": [("k chung chủ", "UTILITY"), ("giờ giấc tự do", "UTILITY")],
    "0113": [("k chung chủ", "UTILITY"), ("giờ giấc tự do", "UTILITY")],
    "0118": [("2 triệu", "PRICE_MAX")],
    "0119": [("không chung chủ", "UTILITY"), ("nuôi mèo", "UTILITY")],
    "0123": [("Bán kính tầm 300m", "RADIUS")],
    "0129": [("không chung chủ", "UTILITY")],
    "0130": [("Lĩnh Nam", "LOCATION"), ("cuối T10", "DATETIME"), ("Khép kín", "UTILITY")],
    "0132": [("k chung chủ", "UTILITY")],
    "0136": [("phòng", "ROOM_TYPE")],
    "0139": [("CHUNG CƯ 2 NGỦ 2 WC", "ROOM_TYPE"), ("GIẢI PHÓNG", "LOCATION"),
             ("TAM TRINH", "LOCATION"), ("FULL NỘI THẤT", "UTILITY")],
    "0143": [("ngõ ô tô đi vào", "UTILITY")],
    "0144": [("bách khoa", "POI")],
    "0152": [("điều hoà", "UTILITY")],
    "0168": [("nuôi mèo", "UTILITY")],
    "0200": [("đầy đủ tiện nghi", "UTILITY")],
    "0223": [("tường xây/tường gạch", "UTILITY"), ("Phòng khép kín", "UTILITY"),
             ("cửa sổ", "UTILITY")],
}


def find(text, phrase, occ=0):
    starts = [m.start() for m in re.finditer(re.escape(phrase), text)]
    assert len(starts) > occ, f"không thấy {phrase!r} (occ={occ}) trong: {text[:80]}"
    return starts[occ], starts[occ] + len(phrase)


def main():
    rows = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = {r["id"][3:] for r in rows}
    for table in (DROP, INTENT, NER_DEL, NER_ADD):
        missing = set(table) - ids
        assert not missing, f"id không tồn tại: {missing}"
    out = []
    for r in rows:
        k, text = r["id"][3:], r["text"]
        if k in DROP:
            continue
        ents = {(e["start"], e["end"], e["label"]) for e in r["entities"]}
        for spec in NER_DEL.get(k, []):
            label, phrase, *occ = spec
            hit = [e for e in sorted(ents) if e[2] == label and text[e[0]:e[1]] == phrase]
            assert hit, f"{k}: không có span nháp {label}:{phrase!r}"
            for e in (hit[occ[0]:occ[0] + 1] if occ else hit):
                ents.discard(e)
        for phrase, label, *occ in NER_ADD.get(k, []):
            s, e = find(text, phrase, occ[0] if occ else 0)
            ents = {x for x in ents if x[1] <= s or x[0] >= e}   # span mới thay span chồng lấn
            ents.add((s, e, label))
        ents = sorted(ents)
        for (s1, e1, _), (s2, _, _) in zip(ents, ents[1:]):
            assert e1 <= s2, f"{k}: span chồng lấn"
        out.append({"id": r["id"], "text": text, "intent": INTENT.get(k, r["intent"]),
                    "entities": [{"start": s, "end": e, "label": l} for s, e, l in ents],
                    "source": "fb_" + ("post" if r["source"] == "post" else "comment")})
    with OUT.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} nháp -> {len(out)} câu (bỏ {len(DROP)})")
    print("intent:", dict(Counter(r["intent"] for r in out).most_common()))
    print("NER:", dict(Counter(e["label"] for r in out for e in r["entities"]).most_common()))
    print("->", OUT)


if __name__ == "__main__":
    main()
