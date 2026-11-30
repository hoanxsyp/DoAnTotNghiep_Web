"""Gán nhãn NHÁP cho câu thật cào từ group Facebook (output của tool fb_scraper).

Đầu vào: intent_candidates.jsonl do fb_scraper/prepare_data.py xuất ra (đã ẩn danh tác giả,
che SĐT/email/URL). Script này:
  1. che thêm PII còn sót (tên sau "liên hệ/ib/zalo", năm sinh "sn 9x"),
  2. bỏ bài môi giới / quảng cáo list phòng,
  3. chạy model production (intent + NER của nlu-service) để gán nhãn nháp,
  4. ghi fb_prelabel.jsonl để DUYỆT TAY trước khi dùng train/test.

    python data/build_fb_prelabel.py D:/Code/tool/fb_scraper/output/export/intent_candidates.jsonl
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ML = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML.parent / "nlu-service"))

# Tiền tố không phân biệt hoa thường, còn TÊN phải viết hoa chữ đầu (không dùng cờ (?i) toàn cục,
# nếu không [A-ZĐ] khớp cả chữ thường -> "mới chuyển" bị che thành "mới c[TÊN]").
_UP, _LO = "A-ZĐÀ-ỸÁÂĂÉÊÍÓÔƠÚƯÝ", "a-zđà-ỹ"
NAME_AFTER = re.compile(
    r"\b((?i:liên hệ|lh|ib|inbox|zalo|gọi|call|anh|chị|mr|ms|cô|chú)\s*[:\-]?\s*)"
    rf"([{_UP}][{_LO}]+(?:\s+[{_UP}][{_LO}]+){{0,2}})(?=\s*(?:\[SĐT\]|$|[,.;:)\n]))")
BIRTH = re.compile(r"(?i)\b(sn|sinh năm|năm sinh)\s*\d{2,4}\b")
AD = re.compile(r"(?i)(list phòng|pass nhanh list|chính chủ, ảnh thật|ảnh thật 100%|"
                r"hỗ trợ tìm phòng (miễn phí|free)|inbox (em|mình) (gửi|tư vấn)|"
                r"(bên|team) (em|mình) (có|chuyên)|nhận (ký gửi|tìm phòng)|zalo để (xem|nhận))")


def scrub(text):
    text = BIRTH.sub("[NĂM_SINH]", text)
    return NAME_AFTER.sub(lambda m: m.group(1) + "[TÊN]", text)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "fb_prelabel.jsonl")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    rows = [json.loads(l) for l in args.src.read_text(encoding="utf-8").splitlines() if l.strip()]
    kept, dropped = [], Counter()
    for r in rows:
        t = scrub(r["text"]).strip()
        if AD.search(t):
            dropped["quang_cao"] += 1
            continue
        if len(t) < 4:
            dropped["qua_ngan"] += 1
            continue
        kept.append({**r, "text": t})

    import app as nlu  # load nặng (PhoBERT + VnCoreNLP) nên import sau khi lọc
    from transformers import AutoModelForSequenceClassification, AutoModelForTokenClassification
    for task, loader, path in (("intent", AutoModelForSequenceClassification, nlu.INTENT_DIR),
                               ("ner", AutoModelForTokenClassification, nlu.NER_DIR)):
        nlu._M[f"{task}_model"] = loader.from_pretrained(path, local_files_only=True).eval()
        nlu._M[f"{task}_len"] = nlu.resolve_max_length(nlu._M[f"{task}_model"].config)
        nlu._M[f"{task}_enc"] = nlu.PhoBertEncoder.from_pretrained(path, cache=False)
    print("models:", nlu.INTENT_DIR, "|", nlu.NER_DIR)
    out = []
    for i, r in enumerate(kept):
        intent, conf = nlu.classify_intent(r["text"])
        ents = [e.model_dump() for e in nlu.extract_entities(r["text"])]
        out.append({
            "id": f"fb-{i:04d}", "text": r["text"],
            "intent": intent, "intent_conf": round(conf, 4),
            "rule_intent": r.get("intent"), "rule": r.get("rule"),
            "entities": [{k: e[k] for k in ("start", "end", "label")} for e in ents],
            "spans": [f"{e['label']}:{r['text'][e['start']:e['end']]}" for e in ents],
            "source": r.get("source"), "post_id": r.get("post_id"),
            "needs_review": True,
        })
    with args.out.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    agree = sum(1 for r in out if r["rule_intent"] and r["rule_intent"] == r["intent"])
    print(f"vào {len(rows)} | giữ {len(kept)} | bỏ {dict(dropped)}")
    print("intent model:", dict(Counter(r["intent"] for r in out).most_common()))
    print(f"model khớp luật: {agree}/{sum(1 for r in out if r['rule_intent'])}"
          f" | conf<0.8: {sum(r['intent_conf'] < 0.8 for r in out)}")
    print("NER:", dict(Counter(e["label"] for r in out for e in r["entities"]).most_common()))
    print("->", args.out)


if __name__ == "__main__":
    main()
