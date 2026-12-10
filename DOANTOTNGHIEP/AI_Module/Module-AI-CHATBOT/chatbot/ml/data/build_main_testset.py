"""Gộp FB-TEST (câu thật) + LLM-TEST (câu do LLM sinh, đã duyệt) thành bộ test chính.

Vì sao có LLM-TEST: dữ liệu Facebook thật chỉ chứa 3/6 intent (search_room,
room_detail, out_of_scope). Ba intent hội thoại (refine_search, compare_rooms,
book_appointment) chỉ xuất hiện khi chat với bot nên không thu được từ group FB.
Chúng được bổ sung bằng câu do LLM sinh theo kịch bản rồi duyệt tay. Mỗi câu giữ
cột `source` ("fb_real" | "llm") để báo cáo điểm tách theo nguồn: LLM-TEST KHÔNG
phải dữ liệu người dùng thật.

Đầu vào LLM (`nlu_test_llm_raw.jsonl`): {"text", "intent", "entities": [{"text", "label"}]}
— entity cho bằng đoạn chữ nguyên văn; offset ký tự do script này tính (LLM đếm
offset hay sai). Nếu một đoạn chữ xuất hiện nhiều lần, lấy lần xuất hiện đầu tiên
SAU entity trước đó (entity được liệt kê theo thứ tự trong câu).

Đầu ra:
  - `nlu_test_llm.jsonl`      : LLM-TEST đã chuẩn hoá (dạng joint như nlu_test_fb_real)
  - `nlu_test_main.jsonl`     : FB-TEST + LLM-TEST (250 câu) — giữ để đối chiếu số cũ
  - `nlu_test_combined.jsonl` : FB-TEST + GOLD + LLM-TEST — bộ test DUY NHẤT của
    compare_backbones.py (`--data combined`). GOLD = 28 câu thật để riêng từ 143 mẫu
    ban đầu (`intent_test_gold` + `ner_test_gold`, cùng câu), gồm cả 12 câu thật của
    3 intent hội thoại — nguồn câu thật duy nhất cho các intent này. source = "gold".
    SYN500 KHÔNG gộp: đã dùng để phân tích lỗi trước vòng tinh chỉnh.
  - in ra các câu bị loại và các nhãn đáng nghi để duyệt lại tay.

Chạy:  python data/build_main_testset.py
"""

import json
import sys
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA.parent))
from train_intent import LABELS as INTENT_LABELS  # noqa: E402
from train_ner import BIO_LABELS  # noqa: E402

ENTITY_TYPES = {l[2:] for l in BIO_LABELS if l != "O"}
TRAIN_FILES = [
    "intent_train_focused_fb_v1.jsonl", "intent_train_real.jsonl",
    "ner_train_focused_fb_v2.jsonl", "ner_train_real.jsonl",
]


# Chuẩn hoá nhãn LLM theo hướng dẫn gán nhãn của tập train, chốt TRƯỚC khi chấm
# bất kỳ model nào (2026-12-01). Train chỉ dùng ROOM_REF cho cách gọi THEO VỊ TRÍ
# ("phòng số 2", "căn đầu", "căn giữa danh sách", ≤4 từ); cách gọi MÔ TẢ được
# tách thành ROOM_TYPE / LOCATION / POI / UTILITY / PRICE_MAX. LLM đã gán cả cụm
# mô tả là ROOM_REF -> thay toàn bộ entity của các dòng dưới đây (key = số dòng
# trong nlu_test_llm_raw.jsonl; file nháp giữ nguyên để đối chiếu).
CORRECTIONS = {
    87: [("chung cu mini", "ROOM_TYPE"), ("Nguyen Trai", "LOCATION"),
         ("phong khep kin", "ROOM_TYPE"), ("Khuong Dinh", "LOCATION")],
    94: [("nhà nguyên căn", "ROOM_TYPE"), ("Long Biên", "LOCATION"),
         ("phòng ghép", "ROOM_TYPE"), ("Gia Lâm", "LOCATION"), ("4 người", "ROOM_TYPE")],
    111: [("3h chiều nay", "DATETIME"), ("ccmn", "ROOM_TYPE"), ("Trung Kính", "LOCATION")],
    123: [("nhà nguyên căn", "ROOM_TYPE"), ("Ngọc Thụy", "LOCATION"), ("chiều chủ nhật", "DATETIME")],
    128: [("9h toi nay", "DATETIME"), ("Hoc vien Tai chinh", "POI")],
    # "căn số 4" không liền nhau nên không tách được ROOM_REF; giữ "ở ghép" là ROOM_TYPE
    137: [("ở ghép", "ROOM_TYPE"), ("chiều nay", "DATETIME")],
    139: [("ban công", "UTILITY"), ("30 phút nữa", "DATETIME")],
    141: [("Đầu tuần sau", "DATETIME"), ("chung cư mini", "ROOM_TYPE"), ("Nguyễn Khánh Toàn", "LOCATION")],
    142: [("6h chieu nay", "DATETIME"), ("3tr5", "PRICE_MAX"), ("Me Tri", "LOCATION")],
    148: [("Cầu Giấy", "LOCATION"), ("sáng thứ 7", "DATETIME")],
}


def load(name):
    with (DATA / name).open(encoding="utf-8-sig") as f:
        return [json.loads(line) for line in f if line.strip()]


def norm(text):
    return " ".join(text.lower().split())


def locate(text, entities):
    """[{text,label}] -> [{start,end,label}]; raise nếu không tìm thấy đoạn chữ."""
    out, cursor = [], 0
    for ent in entities:
        needle = ent["text"].strip()
        pos = text.find(needle, cursor)
        if pos < 0:
            pos = text.find(needle)  # entity liệt kê lệch thứ tự
        if pos < 0:
            low = text.lower()
            pos = low.find(needle.lower(), cursor)
            if pos < 0:
                pos = low.find(needle.lower())
        if pos < 0:
            raise ValueError(f"không thấy entity {needle!r}")
        out.append({"start": pos, "end": pos + len(needle), "label": ent["label"]})
        cursor = pos + len(needle)
    out.sort(key=lambda e: e["start"])
    for a, b in zip(out, out[1:]):
        if b["start"] < a["end"]:
            raise ValueError(f"entity chồng lấn: {text[a['start']:a['end']]!r} / {text[b['start']:b['end']]!r}")
    return out


def suspicious(text, intent, ents):
    """Heuristic nhắc duyệt lại — KHÔNG tự sửa."""
    notes = []
    refs = [e for e in ents if e["label"] == "ROOM_REF"]
    if intent == "compare_rooms" and len(refs) < 2:
        notes.append(f"compare_rooms nhưng chỉ có {len(refs)} ROOM_REF (SPEC: cần ≥2, trừ khi gộp như 'cả 2 phòng')")
    if intent == "book_appointment" and not any(e["label"] == "DATETIME" for e in ents):
        notes.append("book_appointment không có DATETIME")
    for e in refs:
        span = text[e["start"]:e["end"]]
        if len(span.split()) > 4:
            notes.append(f"ROOM_REF dài bất thường: {span!r}")
    return notes


def load_gold(train):
    """GOLD intent + GOLD NER (cùng 28 câu, hai file) -> dạng joint, source="gold"."""
    intents = load("intent_test_gold.jsonl")
    ents = {r["text"]: r["entities"] for r in load("ner_test_gold.jsonl")}
    if len(ents) != len(intents) or set(ents) != {r["text"] for r in intents}:
        raise ValueError("intent_test_gold và ner_test_gold phải gồm đúng cùng các câu")
    rows = []
    for i, r in enumerate(intents, 1):
        text = r["text"]
        if r["intent"] not in INTENT_LABELS:
            raise ValueError(f"GOLD intent lạ {r['intent']!r}: {text}")
        if any(e["label"] not in ENTITY_TYPES or not 0 <= e["start"] < e["end"] <= len(text)
               for e in ents[text]):
            raise ValueError(f"GOLD entity sai nhãn/offset: {text}")
        if norm(text) in train:
            raise ValueError(f"GOLD trùng tập train: {text}")
        rows.append({"id": f"gold-{i:03d}", "source": "gold", "text": text,
                     "intents": [r["intent"]],
                     "entities": sorted(ents[text], key=lambda e: e["start"])})
    return rows


def summary(name, rows):
    print(f"{name}: {len(rows)} câu, {sum(len(r['entities']) for r in rows)} entity")
    print("  intent:", dict(Counter(r["intents"][0] for r in rows).most_common()))
    print("  nguồn :", dict(Counter(r["source"] for r in rows)))


def main():
    train = {norm(r["text"]) for f in TRAIN_FILES for r in load(f)}
    fb = load("nlu_test_fb_real.jsonl")
    gold = load_gold(train)
    seen = {norm(r["text"]) for r in fb}
    if dup := seen & {norm(r["text"]) for r in gold}:
        raise ValueError(f"GOLD trùng FB-TEST: {sorted(dup)}")
    seen |= {norm(r["text"]) for r in gold}

    llm, dropped, flags = [], [], []
    for i, r in enumerate(load("nlu_test_llm_raw.jsonl"), 1):
        text = " ".join(r["text"].split())
        if i in CORRECTIONS:
            r = {**r, "entities": [{"text": t, "label": l} for t, l in CORRECTIONS[i]]}
        key = norm(text)
        reason = None
        if r["intent"] not in INTENT_LABELS:
            reason = f"intent lạ {r['intent']!r}"
        elif bad := [e["label"] for e in r["entities"] if e["label"] not in ENTITY_TYPES]:
            reason = f"nhãn entity lạ {bad}"
        elif key in train:
            reason = "trùng tập train"
        elif key in seen:
            reason = "trùng câu đã có trong bộ test"
        if reason is None:
            try:
                ents = locate(text, r["entities"])
            except ValueError as exc:
                reason = str(exc)
        if reason:
            dropped.append((i, text, reason))
            continue
        seen.add(key)
        row = {"id": f"llm-{i:03d}", "source": "llm", "text": text,
               "intents": [r["intent"]], "entities": ents}
        llm.append(row)
        for note in suspicious(text, r["intent"], ents):
            flags.append((row["id"], text, note))

    fb_rows = [{**r, "source": "fb_real"} for r in fb]
    outputs = (("nlu_test_llm.jsonl", llm), ("nlu_test_main.jsonl", fb_rows + llm),
               ("nlu_test_combined.jsonl", fb_rows + gold + llm))
    for name, rows in outputs:
        with (DATA / name).open("w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"LLM-TEST: giữ {len(llm)} / loại {len(dropped)}")
    for i, text, reason in dropped:
        print(f"  - loại dòng {i}: {reason} | {text}")
    summary("MAIN", fb_rows + llm)
    summary("COMBINED", fb_rows + gold + llm)
    if flags:
        print(f"\nCần duyệt lại tay ({len(flags)}):")
        for rid, text, note in flags:
            print(f"  [{rid}] {note} | {text}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
