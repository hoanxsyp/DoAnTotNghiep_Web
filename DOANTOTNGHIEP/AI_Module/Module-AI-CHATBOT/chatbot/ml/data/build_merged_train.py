"""Gộp dữ liệu huấn luyện hai giai đoạn của model PhoBERT đang triển khai thành một tập.

Giai đoạn 1: *_train_v2. Giai đoạn 2: *_train_focused_v1. Dữ liệu thật: *_train_real.
Câu trùng (bỏ qua hoa/thường, khoảng trắng, dấu câu cuối) chỉ giữ một bản.
Trường "source" cho biết câu đến từ đâu: stage1 | stage2 | stage1+stage2 | real.
Câu thật chỉ xuất hiện MỘT lần; số lần lặp do script huấn luyện quyết định.

Chạy: python build_merged_train.py
"""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = (("stage1", "{}_train_v2.jsonl"), ("stage2", "{}_train_focused_v1.jsonl"), ("real", "{}_train_real.jsonl"))


def key(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).lower()).strip(" .?!")


def label(task, row):
    if task == "intent":
        return row["intent"]
    # So theo nội dung đoạn chữ, không theo offset (hai bản có thể lệch khoảng trắng).
    return sorted((e["label"], key(row["text"][e["start"]:e["end"]])) for e in row["entities"])


def merge(task):
    merged = {}
    for source, pattern in PARTS:
        with (HERE / pattern.format(task)).open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                for e in row.get("entities", []):
                    assert 0 <= e["start"] < e["end"] <= len(row["text"]), row
                old = merged.get(key(row["text"]))
                if old is None:
                    field = "intent" if task == "intent" else "entities"
                    merged[key(row["text"])] = {"text": row["text"], field: row[field], "source": source}
                    continue
                if label(task, old) != label(task, row):
                    raise ValueError(f"Mâu thuẫn nhãn: {old} <> {row}")
                if source not in old["source"].split("+"):
                    old["source"] += "+" + source
    return list(merged.values())


if __name__ == "__main__":
    for task in ("intent", "ner"):
        rows = merge(task)
        out = HERE / f"{task}_train_merged_v1.jsonl"
        with out.open("w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        print(out.name, len(rows), dict(Counter(r["source"] for r in rows)))
        print("  ", dict(Counter(r["intent"] for r in rows) if task == "intent"
                         else Counter(e["label"] for r in rows for e in r["entities"])))
