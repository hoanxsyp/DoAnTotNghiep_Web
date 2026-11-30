"""Gán nhãn NER NHÁP cho tin CHO THUÊ thật cào từ Facebook (chỉ dùng train NER, không dùng intent).

Nguồn: output/raw của fb_scraper -- comment chủ trọ trả lời dưới bài tìm phòng + bài cho thuê,
tức phần chưa được dùng trong fb_prelabel.jsonl. Script:
  1. bỏ comment rác ("ib b", tiền tố "Người tham gia ẩn danh N"), che thêm PII (dùng scrub của
     build_fb_prelabel), bỏ text đã có trong fb_real_reviewed,
  2. BỎ mọi bài + comment thuộc post_id của FB-TEST (không rò test),
  3. cắt tin dài thành đoạn <= MAX_CHARS theo dòng (PhoBERT max_length 128), tối đa
     MAX_CHUNKS đoạn/tin, khử trùng lặp theo đoạn (chủ trọ đăng lại 1 tin ở nhiều bài),
  4. chạy NER (mặc định fb_v1) gán nháp, bỏ đoạn không có entity nào,
  5. ghi listing_prelabel.jsonl để DUYỆT TAY (data/review_listing.py).

    python data/build_listing_prelabel.py D:/Code/tool/fb_scraper/output
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ML = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ML.parent / "nlu-service"))
from build_fb_prelabel import AD, scrub  # noqa: E402

MAX_CHARS, MAX_CHUNKS = 170, 4
ANON = re.compile(r"^\s*Người tham gia ẩn danh(\s*\d+)?\s*", re.I)
CONTACT_ONLY = re.compile(r"(?i)^[\s\-•*.:,]*(lh|liên hệ|lhe|zalo|zl|sđt|sdt|fb|ib|inbox|call|gọi|"
                          r"\(?zal\.?o\)?|facebook|\[SĐT\]|\[URL\]|\[EMAIL\]|[:/,.\-()\s])+$")
# tên người liên hệ trong tin cho thuê: "[SĐT] (Vi Huệ)", "liên hệ Phương anh [SĐT]"
NAME_PAREN = re.compile(r"(\[SĐT\][\s.,:;@]*)\(\s*[^()\d\[\]]{1,25}?\s*\)")
NAME_BEFORE_PHONE = re.compile(r"((?i:liên hệ|lh|lhe|zalo|zl|gọi|sđt)\s*[:\-]?\s*)"
                               r"([A-ZĐÀ-Ỹ][^\s\[\]]*(?:\s+[^\s\[\]]+){0,2}?)(?=\s*[:\-]?\s*\[SĐT\])")
HONORIFIC_NAME = re.compile(r"\b((?:[AaCc]|[Aa]nh|[Cc]hị|[Cc]ô|[Cc]hú)\.?\s+)([A-ZĐÀ-Ỹ][a-zà-ỹ]+)(?=\s*(?::|\(|\[SĐT\]|$))")
HAS_INFO = re.compile(r"(?i)\d|vskk|khép kín|studio|ccmn|chung cư|phòng|ngõ|đường|phố|"
                      r"điều h|nóng lạnh|thang máy|máy giặt|ban công|ở luôn|xe điện")


def key(text):
    s = unicodedata.normalize("NFD", text.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    return re.sub(r"[^a-z0-9]", "", s)


def chunks(text):
    lines = [l.strip(" -•*") for l in text.splitlines()]
    lines = [l for l in lines if l and not CONTACT_ONLY.match(l)]
    out, cur = [], ""
    for line in lines:
        while len(line) > MAX_CHARS:  # dòng quá dài: cắt ở dấu câu / khoảng trắng gần nhất
            cut = max(line.rfind(sep, 0, MAX_CHARS) for sep in (". ", ", ", "; ", " - ", " "))
            cut = cut if cut > 40 else MAX_CHARS
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:cut].strip(" ,.;-"))
            line = line[cut:].strip(" ,.;-")
        if cur and len(cur) + 1 + len(line) > MAX_CHARS:
            out.append(cur)
            cur = line
        else:
            cur = f"{cur} {line}".strip() if cur else line
    if cur:
        out.append(cur)
    return [c for c in out if len(c) >= 8 and HAS_INFO.search(c)][:MAX_CHUNKS]


def read(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("fb_output", type=Path, help="thư mục output của fb_scraper")
    ap.add_argument("--ner-model", default=str(ML / "cmp-runs" / "ner-focused-fb-v1" / "model"))
    ap.add_argument("--out", type=Path, default=HERE / "listing_prelabel.jsonl")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    pre = {r["id"]: r for r in read(HERE / "fb_prelabel.jsonl")}
    test_posts = {pre[r["id"]]["post_id"] for r in read(HERE / "nlu_test_fb_real.jsonl")}
    test_posts.discard(None)
    seen = {key(r["text"]) for r in read(HERE / "fb_real_reviewed.jsonl")}
    seen |= {key(r["text"]) for r in pre.values()}

    posts = read(args.fb_output / "export" / "posts_classified.jsonl")
    comments = read(args.fb_output / "raw" / "comments.jsonl")
    src = [(p["post_id"], p["text"], "fb_listing_post") for p in posts if p["post_type"] == "cho_thue"]
    src += [(c["post_id"], c["text"], "fb_listing_comment") for c in comments]

    drop, items = Counter(), []
    for pid, text, source in src:
        if pid in test_posts:
            drop["thuoc_FB_TEST"] += 1
            continue
        text = scrub(ANON.sub("", text or ""))
        text = NAME_BEFORE_PHONE.sub(lambda m: m.group(1) + "[TÊN] ", NAME_PAREN.sub(r"\1([TÊN])", text))
        text = HONORIFIC_NAME.sub(lambda m: m.group(1) + "[TÊN]", text).strip()
        if AD.search(text):
            drop["quang_cao_list"] += 1
            continue
        if key(text) in seen:
            drop["da_dung"] += 1
            continue
        got = chunks(text)
        if not got:
            drop["rac_ngan"] += 1
            continue
        for c in got:
            k = key(c)
            if k in seen:
                drop["doan_trung"] += 1
                continue
            seen.add(k)
            items.append({"text": c, "source": source, "post_id": pid})

    import app as nlu
    from transformers import AutoModelForTokenClassification
    model = AutoModelForTokenClassification.from_pretrained(args.ner_model, local_files_only=True).eval()
    nlu._M["ner_model"], nlu._M["ner_len"] = model, nlu.resolve_max_length(model.config)
    nlu._M["ner_enc"] = nlu.PhoBertEncoder.from_pretrained(args.ner_model, cache=False)
    out = []
    for it in items:
        ents = [e.model_dump() for e in nlu.extract_entities(it["text"])]
        if not ents:
            drop["khong_entity"] += 1
            continue
        out.append({"id": f"ls-{len(out):04d}", "text": it["text"],
                    "entities": [{k: e[k] for k in ("start", "end", "label")} for e in ents],
                    "spans": [f"{e['label']}:{it['text'][e['start']:e['end']]}" for e in ents],
                    "source": it["source"], "post_id": it["post_id"]})
    with args.out.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"nguồn {len(src)} tin | đoạn giữ {len(out)} | bỏ {dict(drop)}")
    print("NER:", dict(Counter(e["label"] for r in out for e in r["entities"]).most_common()))
    print("->", args.out)


if __name__ == "__main__":
    main()
