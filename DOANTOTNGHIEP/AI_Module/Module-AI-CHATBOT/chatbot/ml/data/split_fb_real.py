"""Tách câu thật Facebook đã duyệt (fb_real_reviewed.jsonl) thành train / test.

- Tách theo post_id: bài đăng và mọi comment của nó nằm cùng một phía -> không rò ngữ cảnh.
- Test ~40% số nhóm, seed cố định. Test dùng làm bộ chấm THẬT mới (FB-TEST), không train.
- Train được gộp với dữ liệu focused hiện có thành file --synth-file cho train_ner/intent.py
  (nhân --repeat lần vì câu thật ít hơn synthetic nhiều).

    python data/split_fb_real.py --repeat 3
Ra:
  ner_test_fb_real.jsonl, intent_test_fb_real.jsonl, nlu_test_fb_real.jsonl (cho eval_joint_nlu.py)
  ner_train_fb_real.jsonl, intent_train_fb_real.jsonl
  ner_train_focused_fb_v1.jsonl, intent_train_focused_fb_v1.jsonl  (focused_v1 + FB train x repeat)
"""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent


def write(name, rows):
    with (HERE / name).open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  {name}: {len(rows)}")


def read(name):
    return [json.loads(l) for l in (HERE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-ratio", type=float, default=0.4)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rows = read("fb_real_reviewed.jsonl")
    pre = {r["id"]: r for r in read("fb_prelabel.jsonl")}
    groups = defaultdict(list)
    for r in rows:
        groups[pre[r["id"]].get("post_id") or r["id"]].append(r)
    keys = sorted(groups)
    random.Random(args.seed).shuffle(keys)
    n_test = round(len(keys) * args.test_ratio)
    test = [r for k in keys[:n_test] for r in groups[k]]
    train = [r for k in keys[n_test:] for r in groups[k]]

    print(f"{len(rows)} câu / {len(keys)} bài -> test {len(test)} | train {len(train)}")
    for name, part in (("test", test), ("train", train)):
        print(f"  {name} intent:", dict(Counter(r["intent"] for r in part).most_common()))

    ner = lambda r: {"text": r["text"], "entities": r["entities"], "source": r["source"]}
    intent = lambda r: {"text": r["text"], "intent": r["intent"], "source": r["source"]}
    write("ner_test_fb_real.jsonl", [ner(r) for r in test])
    write("intent_test_fb_real.jsonl", [intent(r) for r in test])
    write("nlu_test_fb_real.jsonl", [{"id": r["id"], "text": r["text"], "intents": [r["intent"]],
                                      "entities": r["entities"]} for r in test])
    write("ner_train_fb_real.jsonl", [ner(r) for r in train])
    write("intent_train_fb_real.jsonl", [intent(r) for r in train])
    write("ner_train_focused_fb_v1.jsonl",
          read("ner_train_focused_v1.jsonl") + [ner(r) for r in train] * args.repeat)
    write("intent_train_focused_fb_v1.jsonl",
          read("intent_train_focused_v1.jsonl") + [intent(r) for r in train] * args.repeat)


if __name__ == "__main__":
    main()
