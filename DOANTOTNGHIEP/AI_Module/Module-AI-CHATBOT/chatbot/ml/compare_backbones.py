"""So sánh PhoBERT, ViSoBERT và baseline cổ điển trên CÙNG dữ liệu, CÙNG cách chấm.

Khác `train_intent.py` / `train_ner.py` ở 3 điểm để phép so sánh công bằng:

1. KHÔNG chọn checkpoint trên bộ test. Train đủ số epoch cố định rồi lấy model
   cuối — không model nào được "nhìn đề" (train_*.py cũng lưu model ở epoch cuối,
   save_strategy="no"; GOLD chỉ được chấm mỗi epoch để theo dõi). Mọi model train
   TỪ ĐẦU từ checkpoint pretrain (model production thì train nối tiếp nhiều vòng).
2. Chạy nhiều seed (mặc định 3) rồi lấy trung bình ± độ lệch chuẩn — bộ test nhỏ
   (GOLD 28 câu: 1 câu = 3,6 điểm), một lần chạy đơn lẻ dễ thắng/thua do may rủi.
3. NER chấm bằng Span-F1 strict trên offset KÝ TỰ của văn bản gốc (khớp đúng
   label+start+end) — độc lập với cách tokenize nên so được mọi model.

Các model (`--models`):
  - `phobert`: VnCoreNLP word-segment (`vncorenlp_util.py`) -> mỗi từ tách BPE,
    nhãn BIO ở subword ĐẦU mỗi từ, subword sau = -100 (chuẩn PhoBERT NER).
  - `visobert`: văn bản THÔ -> fast tokenizer + offset_mapping (`nlu_encoding.py`),
    nhãn BIO cho MỌI subword.
  - `visobert_word`: ViSoBERT nhưng gán nhãn theo từ y hệt PhoBERT (đối chứng).
  - `classic`: baseline KHÔNG deep learning —
      intent = TF-IDF (n-gram từ 1-2 + n-gram ký tự 2-5) + Logistic Regression,
      NER    = CRF (sklearn-crfsuite) trên âm tiết/dấu câu với đặc trưng thủ công.
    Siêu tham số (C; c1/c2) chọn bằng GroupKFold trên TẬP TRAIN (nhóm theo câu để
    các câu lặp không rò qua fold) — không đụng bộ test. Cả hai đều tất định nên
    chỉ chạy 1 lần, không chạy theo seed.

Dữ liệu (`--data`):
  - `combined` (mặc định): train như `fb`; test = `nlu_test_combined.jsonl` — bộ test
    DUY NHẤT của báo cáo: FB-TEST 100 câu thật + GOLD 28 câu thật + LLM-TEST 150 câu
    (xem `data/build_main_testset.py`). Báo cáo điểm trên toàn bộ và tách theo nguồn:
    câu thật (FB-TEST + GOLD) / câu LLM sinh. SYN500 không dùng (đã dùng để phân tích lỗi).
  - `merged`: train = `*_train_merged_v1.jsonl` — gộp, bỏ trùng toàn bộ dữ liệu hai
    giai đoạn của model đang triển khai (xem `data/build_merged_train.py`), KHÔNG có
    dữ liệu Facebook; câu thật intent ×2, NER ×1. Test như `combined`.
  - `main`: train như `fb`; test = `nlu_test_main.jsonl` (FB-TEST 100 câu
    thật + LLM-TEST 150 câu do LLM sinh cho 3 intent hội thoại, đã duyệt; xem
    `data/build_main_testset.py`). Báo cáo điểm trên MAIN và tách theo nguồn.
  - `fb`: train = `intent_train_focused_fb_v1` + `intent_train_real` ×2,
    `ner_train_focused_fb_v2` + `ner_train_real` ×1 (cùng tập train của model
    production). Test: FB-TEST (`nlu_test_fb_real`, 100 câu Facebook thật), GOLD
    (28 câu thật), SYN500 (`nlu_test_synthetic_500`). Đã kiểm tra: 0 câu test trùng train.
  - `v2`: cấu hình cũ (ra `backbone_compare_full.md`), test GOLD + PROXY.

Mặc định model KHÔNG được lưu (chỉ lưu số đo). `--save-models DIR` lưu model
Transformer của `--save-seed` (mặc định 42, chốt trước khi xem điểm) vào
DIR/<model>/<intent|ner>.

Chạy:
    python compare_backbones.py                                   # combined, 3 model, ~2-3 giờ trên RTX 3050
    python compare_backbones.py --models classic --out classic    # chỉ baseline, vài phút
    python compare_backbones.py --max-train 60 --seeds 42 --epochs-intent 1 --epochs-ner 1 --out smoke
"""

import argparse
import json
import os
import re
import statistics
import time
import unicodedata
from pathlib import Path

import numpy as np
import torch
from datasets import Dataset
from sklearn.metrics import f1_score
from transformers import (
    AutoModelForSequenceClassification,
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
    logging as hf_logging,
)

from nlu_encoding import CONFIG_MAX_LEN, bio_labels_from_offsets, decode_bio_offsets, encode_with_offsets, span_prf
from phobert_encoding import CONFIG_ENCODING, ENCODING_NAME, PhoBertEncoder
from train_intent import LABELS as INTENT_LABELS
from train_ner import BIO_LABELS, ID2LABEL as NER_ID2LABEL, LABEL2ID as NER_LABEL2ID

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "eval-results"
INTENT2ID = {l: i for i, l in enumerate(INTENT_LABELS)}
ENTITY_TYPES = sorted({l[2:] for l in BIO_LABELS if l != "O"})

BACKBONES = {"visobert": "uitnlp/visobert", "phobert": "vinai/phobert-base-v2",
             "visobert_word": "uitnlp/visobert"}
MODELS = ["phobert", "visobert", "visobert_word", "classic"]
CLASSIC_ID = "TF-IDF + LogisticRegression / CRF"


def load_jsonl(name):
    with (DATA_DIR / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


# ---------------------------------------------------------------- dữ liệu

def _single_intent(rows):
    """Bộ test joint (`intents` là list) -> dạng intent đơn; bỏ câu đa intent."""
    return [{"text": r["text"], "intent": r["intents"][0]} for r in rows if len(r["intents"]) == 1]


def load_preset(name, a):
    """Trả (intent_train, ner_train, intent_tests, ner_tests, mô tả train)."""
    if name in ("combined", "merged"):
        if name == "combined":
            intent_train, ner_train, _, _, desc = load_preset("fb", a)
        else:
            ir, nr = a.intent_real_repeat or 2, a.ner_real_repeat or 1
            # File gộp chứa mỗi câu thật một lần -> thêm (n - 1) bản để lặp n lần.
            intent_train, ner_train = load_jsonl("intent_train_merged_v1.jsonl"), load_jsonl("ner_train_merged_v1.jsonl")
            intent_train += [r for r in intent_train if r["source"] == "real"] * (ir - 1)
            ner_train += [r for r in ner_train if r["source"] == "real"] * (nr - 1)
            desc = [f"Train intent: `intent_train_merged_v1` (câu thật ×{ir})",
                    f"Train NER: `ner_train_merged_v1` (câu thật ×{nr})"]
            if a.max_train:
                intent_train, ner_train = intent_train[: a.max_train], ner_train[: a.max_train]
        rows = load_jsonl("nlu_test_combined.jsonl")
        by_src = {"combined": rows,
                  "real": [r for r in rows if r["source"] in ("fb_real", "gold")],
                  "c_llm": [r for r in rows if r["source"] == "llm"]}
        return (intent_train, ner_train, {k: _single_intent(v) for k, v in by_src.items()},
                by_src, desc)
    if name == "main":
        # Bộ chấm CHÍNH: FB-TEST (thật) + LLM-TEST (LLM sinh, đã duyệt) — xem
        # data/build_main_testset.py. Bộ đầu tiên ("main") là bảng kết quả chính,
        # 2 bộ sau là cùng dữ liệu đó tách theo nguồn.
        intent_train, ner_train, _, _, desc = load_preset("fb", a)
        rows = load_jsonl("nlu_test_main.jsonl")
        by_src = {"main": rows, "fb_real": [r for r in rows if r["source"] == "fb_real"],
                  "llm": [r for r in rows if r["source"] == "llm"]}
        return (intent_train, ner_train, {k: _single_intent(v) for k, v in by_src.items()},
                by_src, desc)
    if name == "fb":
        ir, nr = a.intent_real_repeat or 2, a.ner_real_repeat or 1
        intent_train = load_jsonl("intent_train_focused_fb_v1.jsonl") + load_jsonl("intent_train_real.jsonl") * ir
        ner_train = load_jsonl("ner_train_focused_fb_v2.jsonl") + load_jsonl("ner_train_real.jsonl") * nr
        fb, syn = load_jsonl("nlu_test_fb_real.jsonl"), load_jsonl("nlu_test_synthetic_500.jsonl")
        intent_tests = {"fb": _single_intent(fb), "gold": load_jsonl("intent_test_gold.jsonl"),
                        "syn500": _single_intent(syn)}
        ner_tests = {"fb": fb, "gold": load_jsonl("ner_test_gold.jsonl"), "syn500": syn}
        desc = [f"Train intent: `intent_train_focused_fb_v1` + `intent_train_real` ×{ir}",
                f"Train NER: `ner_train_focused_fb_v2` + `ner_train_real` ×{nr}"]
    elif name == "v2":
        ir, nr = a.intent_real_repeat or 10, a.ner_real_repeat or 1
        intent_train = load_jsonl("intent_train_v2.jsonl") + load_jsonl("intent_train_real.jsonl") * ir
        ner_train = load_jsonl("ner_train_v2.jsonl") + load_jsonl("ner_data_md_labeled.jsonl") * nr
        intent_tests = {"gold": load_jsonl("intent_test_gold.jsonl"), "proxy": load_jsonl("intent_test_real.jsonl")}
        ner_tests = {"proxy": load_jsonl("ner_test_real.jsonl")}
        desc = [f"Train intent: `intent_train_v2` + câu thật ×{ir}",
                f"Train NER: `ner_train_v2` + `ner_data_md_labeled` ×{nr}"]
    else:
        raise ValueError(name)
    if a.max_train:
        intent_train, ner_train = intent_train[: a.max_train], ner_train[: a.max_train]
    return intent_train, ner_train, intent_tests, ner_tests, desc


TEST_NAMES = {"fb": "FB-TEST", "gold": "GOLD", "syn500": "SYN500", "proxy": "PROXY",
              "main": "MAIN", "fb_real": "MAIN/fb_real", "llm": "MAIN/llm",
              "combined": "TEST", "real": "TEST/thật", "c_llm": "TEST/llm"}


# ---------------------------------------------------------------- encoders (transformer)

class VisoEncoder:
    def __init__(self, model_id):
        self.tok = AutoTokenizer.from_pretrained(model_id)
        assert self.tok.is_fast, "ViSoBERT can fast tokenizer (sentencepiece + protobuf)"

    def n_tokens(self, text):
        return len(self.tok(text)["input_ids"])

    def intent(self, text, max_len):
        enc = self.tok(text, truncation=True, max_length=max_len)
        return enc["input_ids"], enc["attention_mask"]

    def ner(self, text, max_len):
        enc, spans = encode_with_offsets(self.tok, text, max_len)
        return enc["input_ids"], enc["attention_mask"], spans


class PhoEncoder(PhoBertEncoder):
    """Đúng encoder mà train_*.py / nlu-service dùng (`phobert_encoding.py`)."""

    def __init__(self, model_id):
        enc = PhoBertEncoder.from_pretrained(model_id)
        super().__init__(enc.tok, enc.seg)


class VisoWordEncoder(PhoEncoder):
    """ViSoBERT nhưng gán nhãn NER theo TỪ y hệt PhoBERT: cùng ranh giới từ của
    VnCoreNLP, chỉ subword đầu mỗi từ mang nhãn. Khác PhoBERT duy nhất ở model
    (và mỗi từ đưa vào ở dạng THÔ `text[start:end]`, không có "_" — ViSoBERT
    không được pretrain trên văn bản đã segment). Intent giữ nguyên văn bản thô.

    Dùng để tách bạch: chênh lệch NER đến từ MODEL hay từ CÁCH GÁN NHÃN.
    """

    def _word_pieces(self, text, start, end):
        ids = self.tok(text[start:end], add_special_tokens=False)["input_ids"]
        return ids or [self.tok.unk_token_id]

    def n_tokens(self, text):
        return 2 + sum(len(self._word_pieces(text, s, e)) for _, s, e in self.words(text))

    def intent(self, text, max_len):
        enc = self.tok(text, truncation=True, max_length=max_len)
        return enc["input_ids"], enc["attention_mask"]

    def ner(self, text, max_len):
        ids, spans = [self.tok.cls_token_id], [None]
        for _, start, end in self.words(text):
            for j, pid in enumerate(self._word_pieces(text, start, end)):
                ids.append(pid)
                spans.append((start, end) if j == 0 else None)
        ids, spans = ids[: max_len - 1] + [self.tok.sep_token_id], spans[: max_len - 1] + [None]
        return ids, [1] * len(ids), spans


ENCODERS = {"visobert": VisoEncoder, "phobert": PhoEncoder, "visobert_word": VisoWordEncoder}


# ---------------------------------------------------------------- baseline cổ điển

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")


def strip_diacritics(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _shape(tok):
    """'2tr5' -> '0a0', 'Cầu' -> 'Aa', '1,2' -> '0,0' (gộp ký tự cùng loại liên tiếp)."""
    out = []
    for c in tok:
        k = "0" if c.isdigit() else ("A" if c.isupper() else "a") if c.isalpha() else c
        if not out or out[-1] != k:
            out.append(k)
    return "".join(out)


class SyllableEncoder:
    """Token của CRF: mỗi âm tiết / chuỗi chữ-số liền nhau / dấu câu là 1 token.
    Không phụ thuộc model, không cắt câu (không có max_length)."""

    tok = None

    def spans(self, text):
        return [(m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]

    def n_tokens(self, text):
        return len(self.spans(text))

    def ner(self, text, max_len=None):
        return None, None, self.spans(text)


def crf_features(text, spans):
    toks = [text[s:e] for s, e in spans]
    low = [t.lower() for t in toks]
    nd = [strip_diacritics(t) for t in low]
    shp = [_shape(t) for t in toks]
    n = len(toks)
    feats = []
    for i, (s, e) in enumerate(spans):
        w = toks[i]
        f = {
            "bias": 1.0, "w": low[i], "nd": nd[i], "shape": shp[i],
            "pre2": low[i][:2], "pre3": low[i][:3], "suf2": low[i][-2:], "suf3": low[i][-3:],
            "title": w[:1].isupper(), "upper": w.isupper() and len(w) > 1,
            "digit": w.isdigit(), "hasdigit": any(c.isdigit() for c in w),
            "punct": not w[0].isalnum(),
            "space_before": i == 0 or s > spans[i - 1][1],
            "space_after": i == n - 1 or spans[i + 1][0] > e,
        }
        for off in (-2, -1, 1, 2):
            j = i + off
            if not 0 <= j < n:
                f[f"{off}:pad"] = True
                continue
            f[f"{off}:w"] = low[j]
            if abs(off) == 1:
                f[f"{off}:nd"] = nd[j]
                f[f"{off}:shape"] = shp[j]
        if i > 0:
            f["-1|0"] = f"{nd[i - 1]}|{nd[i]}"
        if i < n - 1:
            f["0|+1"] = f"{nd[i]}|{nd[i + 1]}"
        feats.append(f)
    return feats


class CrfNer:
    def __init__(self, c1, c2, max_iter=200):
        import sklearn_crfsuite  # chỉ cần khi chạy baseline
        self.enc = SyllableEncoder()
        self.crf = sklearn_crfsuite.CRF(algorithm="lbfgs", c1=c1, c2=c2, max_iterations=max_iter,
                                        all_possible_transitions=True)

    def _xy(self, rows):
        X, y = [], []
        for r in rows:
            spans = self.enc.spans(r["text"])
            X.append(crf_features(r["text"], spans))
            y.append([NER_ID2LABEL[l] for l in bio_labels_from_offsets(spans, r["entities"], NER_LABEL2ID)])
        return X, y

    def fit(self, rows):
        self.crf.fit(*self._xy(rows))
        return self

    def predict_one(self, text):
        spans = self.enc.spans(text)
        if not spans:
            return []
        labels = self.crf.predict_single(crf_features(text, spans))
        return decode_bio_offsets(text, spans, labels)

    def predict(self, rows):
        return [self.predict_one(r["text"]) for r in rows]


def make_intent_pipeline(C):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline

    return Pipeline([
        ("feats", FeatureUnion([
            ("word", TfidfVectorizer(lowercase=True, ngram_range=(1, 2), sublinear_tf=True,
                                     token_pattern=r"(?u)\b\w+\b")),
            # char_wb: bắt teencode / không dấu / sai chính tả ("kv", "tc", "2tr5")
            ("char", TfidfVectorizer(lowercase=True, analyzer="char_wb", ngram_range=(2, 5),
                                     sublinear_tf=True, min_df=2)),
        ])),
        ("clf", LogisticRegression(C=C, class_weight="balanced", max_iter=5000)),
    ])


def _groups(rows):
    """Nhóm theo câu chuẩn hoá: câu lặp (data thật ×N) luôn nằm cùng fold."""
    ids = {}
    return [ids.setdefault(" ".join(r["text"].lower().split()), len(ids)) for r in rows]


def select_intent_C(rows, grid, folds):
    from sklearn.model_selection import GridSearchCV, GroupKFold

    search = GridSearchCV(make_intent_pipeline(1.0), {"clf__C": grid}, scoring="f1_macro",
                          # n_jobs=1: worker loky trên Windows import lại torch -> MemoryError
                          cv=GroupKFold(n_splits=folds), n_jobs=1)
    search.fit([r["text"] for r in rows], [r["intent"] for r in rows], groups=_groups(rows))
    cv = {str(c): float(s) for c, s in zip(grid, search.cv_results_["mean_test_score"])}
    return search.best_params_["clf__C"], cv


def select_crf_params(rows, grid, folds):
    from sklearn.model_selection import GroupKFold

    groups = np.array(_groups(rows))
    splits = list(GroupKFold(n_splits=folds).split(np.zeros(len(rows)), groups=groups))
    cv = {}
    for c1, c2 in grid:
        f1s = []
        for tr, va in splits:
            m = CrfNer(c1, c2).fit([rows[i] for i in tr])
            va_rows = [rows[i] for i in va]
            f1s.append(span_prf(va_rows, m.predict(va_rows))["f1"])
        cv[f"c1={c1},c2={c2}"] = float(np.mean(f1s))
        print(f"   CRF CV c1={c1} c2={c2}: span-F1 {cv[f'c1={c1},c2={c2}']:.3f}")
    best = max(grid, key=lambda p: cv[f"c1={p[0]},c2={p[1]}"])
    return best, cv


def run_classic(a, intent_train, ner_train, intent_tests, ner_tests):
    run = {"seed": None}
    hp = {}
    t0 = time.time()
    if not a.ner_only:
        if a.no_cv:
            C, hp["intent_cv"] = a.lr_C[0], None
        else:
            C, hp["intent_cv"] = select_intent_C(intent_train, a.lr_C, a.cv_folds)
        hp["intent_C"] = C
        print(f"   TF-IDF+LR: C={C} (CV {hp['intent_cv']})")
        t1 = time.time()
        pipe = make_intent_pipeline(C).fit([r["text"] for r in intent_train], [r["intent"] for r in intent_train])
        run["intent_train_seconds"] = time.time() - t1
        for key, rows in intent_tests.items():
            pred = [INTENT2ID[p] for p in pipe.predict([r["text"] for r in rows])]
            run.setdefault("intent", {})[key] = intent_scores(rows, pred)
            if key == "gold":
                run["gold_errors"] = _gold_errors(rows, pred)
            if key == next(iter(intent_tests)):
                run["intent_pred"] = [INTENT_LABELS[p] for p in pred]
        print("   intent " + _fmt_intent(run["intent"]) + f" | {run['intent_train_seconds']:.0f}s")

    grid = [tuple(p) for p in a.crf_grid]
    if a.no_cv:
        (c1, c2), hp["ner_cv"] = grid[0], None
    else:
        (c1, c2), hp["ner_cv"] = select_crf_params(ner_train, grid, a.cv_folds)
    hp["crf_c1"], hp["crf_c2"] = c1, c2
    t1 = time.time()
    crf = CrfNer(c1, c2).fit(ner_train)
    run["ner_train_seconds"] = time.time() - t1
    ner_preds = {key: crf.predict(rows) for key, rows in ner_tests.items()}
    run["ner"] = {key: span_prf_by_label(ner_tests[key], p) for key, p in ner_preds.items()}
    run["ner_pred"] = _compact_spans(next(iter(ner_preds.values())))
    print(f"   CRF c1={c1} c2={c2}: " + _fmt_ner(run["ner"]) + f" | {run['ner_train_seconds']:.0f}s")

    if not a.ner_only:
        texts = [r["text"] for r in next(iter(ner_tests.values()))]
        times = []
        for i, text in enumerate(texts):
            t1 = time.perf_counter()
            pipe.predict([text])
            crf.predict_one(text)
            if i >= 5:
                times.append((time.perf_counter() - t1) * 1000)
        run["latency_cpu"] = _latency_summary(times)
        print(f"   latency CPU {run['latency_cpu']['mean_ms']:.1f} ms/cau")
    hp["total_seconds"] = time.time() - t0
    return [run], hp


# ---------------------------------------------------------------- data (transformer)

def build_intent(enc, rows, max_len):
    cols = {"input_ids": [], "attention_mask": [], "labels": []}
    for r in rows:
        ids, mask = enc.intent(r["text"], max_len)
        cols["input_ids"].append(ids)
        cols["attention_mask"].append(mask)
        cols["labels"].append(INTENT2ID[r["intent"]])
    return Dataset.from_dict(cols)


def build_ner(enc, rows, max_len):
    cols = {"input_ids": [], "attention_mask": [], "labels": []}
    all_spans = []
    for r in rows:
        ids, mask, spans = enc.ner(r["text"], max_len)
        cols["input_ids"].append(ids)
        cols["attention_mask"].append(mask)
        cols["labels"].append(bio_labels_from_offsets(spans, r["entities"], NER_LABEL2ID))
        all_spans.append(spans)
    return Dataset.from_dict(cols), all_spans


def round_trip(enc, rows, max_len):
    """Encode nhãn gold rồi decode ngược: trần Span-F1 mà cách encode cho phép."""
    preds = []
    for r in rows:
        _, _, spans = enc.ner(r["text"], max_len)
        labels = bio_labels_from_offsets(spans, r["entities"], NER_LABEL2ID)
        preds.append(decode_bio_offsets(
            r["text"], spans, ["O" if l == -100 else NER_ID2LABEL[l] for l in labels]))
    return span_prf(rows, preds)


# ---------------------------------------------------------------- train / predict / chấm

def make_args(run_dir, epochs, lr, batch_size, seed):
    common = dict(
        output_dir=str(run_dir), num_train_epochs=epochs, learning_rate=lr,
        per_device_train_batch_size=batch_size, per_device_eval_batch_size=batch_size * 2,
        save_strategy="no", logging_steps=50, report_to=[], seed=seed,
        disable_tqdm=True,
    )
    try:
        return TrainingArguments(eval_strategy="no", **common)
    except TypeError:
        return TrainingArguments(evaluation_strategy="no", **common)


def train_model(cls, model_id, num_labels, id2label, train_ds, collator, args):
    model = cls.from_pretrained(model_id, num_labels=num_labels, id2label=id2label,
                                label2id={v: k for k, v in id2label.items()})
    trainer = Trainer(model=model, args=args, train_dataset=train_ds, data_collator=collator)
    t0 = time.time()
    out = trainer.train()
    return trainer, time.time() - t0, out.training_loss


def predict_intent(trainer, ds):
    return np.argmax(trainer.predict(ds).predictions, axis=-1).tolist()


def predict_ner(trainer, ds, rows, all_spans):
    logits = trainer.predict(ds).predictions
    preds = []
    for r, spans, lg in zip(rows, all_spans, logits):
        labels = [NER_ID2LABEL[int(i)] for i in np.argmax(lg[: len(spans)], axis=-1)]
        preds.append(decode_bio_offsets(r["text"], spans, labels))
    return preds


def intent_scores(rows, pred_ids):
    gold = [INTENT2ID[r["intent"]] for r in rows]
    # Macro-F1 chỉ trên các nhãn CÓ trong bộ test: nhãn support 0 mà đưa vào
    # trung bình sẽ bị tính F1=0 và kéo điểm xuống vô lý (FB-TEST chỉ có 3/6 intent).
    present = sorted(set(gold))
    return {"accuracy": float(np.mean([g == p for g, p in zip(gold, pred_ids)])),
            "macro_f1": float(f1_score(gold, pred_ids, labels=present, average="macro", zero_division=0)),
            "n_correct": int(sum(g == p for g, p in zip(gold, pred_ids))), "n": len(rows)}


def span_prf_by_label(rows, preds):
    out = span_prf(rows, preds)
    out["labels"] = {}
    for t in ENTITY_TYPES:
        g_rows = [{"entities": [e for e in r["entities"] if e["label"] == t]} for r in rows]
        p = [[e for e in pr if e["label"] == t] for pr in preds]
        sc = span_prf(g_rows, p)
        if sc["tp"] + sc["fn"]:
            out["labels"][t] = sc
    return out


def _compact_spans(preds):
    """Dự đoán NER từng câu, gọn để lưu JSON (dùng cho bootstrap)."""
    return [[[e["label"], e["start"], e["end"]] for e in p] for p in preds]


def paired_bootstrap(rows_intent, rows_ner, model_a, model_b, n_boot=10000, seed=0):
    """Paired bootstrap trên bộ test chính: lấy mẫu CÓ HOÀN LẠI các câu test, cùng
    một mẫu chấm cho cả 2 model; điểm mỗi model = trung bình qua các seed của nó.
    Trả chênh lệch (A - B), khoảng tin cậy 95% và p = tỉ lệ mẫu mà A KHÔNG hơn B."""
    rng = np.random.default_rng(seed)
    out = {}

    gold_i = np.array([r["intent"] for r in rows_intent])
    corr = {m: np.array([[p == g for p, g in zip(r["intent_pred"], gold_i)]
                         for r in runs if "intent_pred" in r], dtype=float)
            for m, runs in (("a", model_a), ("b", model_b))}
    if len(corr["a"]) and len(corr["b"]):
        idx = rng.integers(0, len(gold_i), size=(n_boot, len(gold_i)))
        diff = corr["a"][:, idx].mean(axis=(0, 2)) - corr["b"][:, idx].mean(axis=(0, 2))
        out["intent_accuracy"] = _boot_summary(corr["a"].mean() - corr["b"].mean(), diff)

    def counts(runs):  # [run, câu, (tp, fp, fn)]
        res = []
        for r in runs:
            per = []
            for row, pred in zip(rows_ner, r["ner_pred"]):
                g = {(e["label"], e["start"], e["end"]) for e in row["entities"]}
                p = {tuple(e) for e in pred}
                per.append((len(g & p), len(p - g), len(g - p)))
            res.append(per)
        return np.array(res, dtype=float)

    def f1(c):  # c: [run, ..., 3] đã cộng theo câu
        tp, fp, fn = c[..., 0], c[..., 1], c[..., 2]
        return np.where(2 * tp + fp + fn > 0, 2 * tp / np.maximum(2 * tp + fp + fn, 1), 0.0)

    ca, cb = counts(model_a), counts(model_b)
    idx = rng.integers(0, len(rows_ner), size=(n_boot, len(rows_ner)))
    fa = f1(ca[:, idx].sum(axis=2)).mean(axis=0)  # [n_boot]
    fb = f1(cb[:, idx].sum(axis=2)).mean(axis=0)
    point = f1(ca.sum(axis=1)).mean() - f1(cb.sum(axis=1)).mean()
    out["ner_span_f1"] = _boot_summary(point, fa - fb)
    return out


def _boot_summary(point, diffs):
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {"diff": float(point), "ci95": [float(lo), float(hi)], "p_a_not_better": float((diffs <= 0).mean())}


def _gold_errors(rows, pred):
    return [{"text": r["text"], "gold": r["intent"], "pred": INTENT_LABELS[p]}
            for r, p in zip(rows, pred) if INTENT_LABELS[p] != r["intent"]]


def _fmt_intent(d):
    return " | ".join(f"{TEST_NAMES[k]} acc {v['accuracy']:.3f}" for k, v in d.items())


def _fmt_ner(d):
    return " | ".join(f"{TEST_NAMES[k]} F1 {v['f1']:.3f}" for k, v in d.items())


def _latency_summary(times):
    times.sort()
    return {"mean_ms": statistics.mean(times), "p95_ms": times[int(0.95 * (len(times) - 1))]}


def measure_latency(enc, intent_model, ner_model, texts, max_len):
    """ms/câu trên CPU, batch 1, gồm cả word-segment với PhoBERT — giống nlu-service."""
    torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    intent_model, ner_model = intent_model.to("cpu").eval(), ner_model.to("cpu").eval()
    if hasattr(enc, "_cache"):
        enc._cache.clear()  # tính cả thời gian VnCoreNLP
    times = []
    with torch.no_grad():
        for i, text in enumerate(texts):
            t0 = time.perf_counter()
            ids, mask = enc.intent(text, max_len)
            intent_model(input_ids=torch.tensor([ids]), attention_mask=torch.tensor([mask]))
            ids, mask, _ = enc.ner(text, max_len)
            ner_model(input_ids=torch.tensor([ids]), attention_mask=torch.tensor([mask]))
            if i >= 5:  # bỏ 5 câu khởi động
                times.append((time.perf_counter() - t0) * 1000)
    return _latency_summary(times)


def run_transformer(a, name, intent_train, ner_train, intent_tests, ner_tests, run_root):
    model_id = BACKBONES[name]
    enc = ENCODERS[name](model_id)
    i_train = build_intent(enc, intent_train, a.max_length)
    i_tests = {k: build_intent(enc, rows, a.max_length) for k, rows in intent_tests.items()}
    n_train, _ = build_ner(enc, ner_train, a.max_length)
    n_tests = {k: build_ner(enc, rows, a.max_length) for k, rows in ner_tests.items()}

    runs = []
    for k, seed in enumerate(a.seeds):
        print(f"-- seed {seed}")
        run = {"seed": seed}
        it = None
        if not a.ner_only:
            it, secs, loss = train_model(
                AutoModelForSequenceClassification, model_id, len(INTENT_LABELS), dict(enumerate(INTENT_LABELS)),
                i_train, DataCollatorWithPadding(enc.tok),
                make_args(run_root / name / "intent", a.epochs_intent, a.lr_intent, a.batch_size, seed))
            run["intent_train_seconds"], run["intent_train_loss"] = secs, loss
            run["intent"] = {}
            for key, rows in intent_tests.items():
                pred = predict_intent(it, i_tests[key])
                run["intent"][key] = intent_scores(rows, pred)
                if key == "gold":
                    run["gold_errors"] = _gold_errors(rows, pred)
                if key == next(iter(intent_tests)):
                    run["intent_pred"] = [INTENT_LABELS[p] for p in pred]
            print("   intent " + _fmt_intent(run["intent"]) + f" | {secs:.0f}s")

        nt, secs, loss = train_model(
            AutoModelForTokenClassification, model_id, len(BIO_LABELS), dict(NER_ID2LABEL),
            n_train, DataCollatorForTokenClassification(enc.tok),
            make_args(run_root / name / "ner", a.epochs_ner, a.lr_ner, a.batch_size, seed))
        run["ner_train_seconds"], run["ner_train_loss"] = secs, loss
        ner_preds = {key: predict_ner(nt, ds, rows, spans)
                     for (key, rows), (ds, spans) in zip(ner_tests.items(), n_tests.values())}
        run["ner"] = {key: span_prf_by_label(ner_tests[key], p) for key, p in ner_preds.items()}
        run["ner_pred"] = _compact_spans(next(iter(ner_preds.values())))
        print("   NER " + _fmt_ner(run["ner"]) + f" | {secs:.0f}s")

        if a.save_models and seed == a.save_seed:
            for task, trainer in (("intent", it), ("ner", nt)):
                if trainer is not None:
                    dest = Path(a.save_models) / name / task
                    if name == "phobert":  # nhãn mà nlu-service / eval_joint_nlu.py kiểm tra khi nạp
                        setattr(trainer.model.config, CONFIG_MAX_LEN, a.max_length)
                        setattr(trainer.model.config, CONFIG_ENCODING, ENCODING_NAME)
                    trainer.save_model(str(dest))
                    enc.tok.save_pretrained(str(dest))
                    print(f"   da luu {dest}")

        if k == 0 and it is not None:
            texts = [r["text"] for r in next(iter(ner_tests.values()))]
            run["latency_cpu"] = measure_latency(enc, it.model, nt.model, texts, a.max_length)
            print(f"   latency CPU {run['latency_cpu']['mean_ms']:.0f} ms/cau")
        runs.append(run)
        it = nt = None
        torch.cuda.empty_cache()
    return enc, runs


# ---------------------------------------------------------------- main

def main(a):
    hf_logging.set_verbosity_error()
    intent_train, ner_train, intent_tests, ner_tests, desc = load_preset(a.data, a)
    print(f"Train intent {len(intent_train)} cau | NER {len(ner_train)} cau | seeds {a.seeds}")
    print("Test intent: " + ", ".join(f"{TEST_NAMES[k]} {len(v)}" for k, v in intent_tests.items())
          + " | NER: " + ", ".join(f"{TEST_NAMES[k]} {len(v)}" for k, v in ner_tests.items()))

    run_root = ROOT / "cmp-runs" / a.out
    OUT_DIR.mkdir(exist_ok=True)
    json_path = OUT_DIR / f"backbone_compare_{a.out}.json"
    results = {"config": vars(a), "train_desc": desc, "models": {}}
    if a.resume and json_path.exists():
        prev = json.loads(json_path.read_text(encoding="utf-8"))
        results["models"] = {m: v for m, v in prev["models"].items() if m in a.models}
        print("resume: da co", list(results["models"]))

    def save():  # ghi sau MỖI model: lỗi ở model sau không làm mất model trước
        json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    all_text = [r["text"] for r in intent_train + ner_train]
    all_text += [r["text"] for rows in list(intent_tests.values()) + list(ner_tests.values()) for r in rows]
    for name in a.models:
        if name in results["models"]:
            continue
        print(f"\n===== {name} ({BACKBONES.get(name, CLASSIC_ID)}) =====")
        t0 = time.time()
        enc = SyllableEncoder() if name == "classic" else ENCODERS[name](BACKBONES[name])
        lens = [enc.n_tokens(t) for t in dict.fromkeys(all_text)]
        prep = {
            "encode_seconds": time.time() - t0,
            "truncated_sentences": 0 if name == "classic" else sum(n > a.max_length for n in lens),
            "unique_sentences": len(lens),
            "ner_round_trip": {k: round_trip(enc, rows, a.max_length) for k, rows in ner_tests.items()},
        }
        print("chuan bi: round-trip", {k: round(v["f1"], 4) for k, v in prep["ner_round_trip"].items()},
              f"| cat {prep['truncated_sentences']}/{prep['unique_sentences']}")

        if name == "classic":
            runs, hp = run_classic(a, intent_train, ner_train, intent_tests, ner_tests)
            results["models"][name] = {"model_id": CLASSIC_ID, "prep": prep, "runs": runs, "hparams": hp}
        else:
            _, runs = run_transformer(a, name, intent_train, ner_train, intent_tests, ner_tests, run_root)
            results["models"][name] = {"model_id": BACKBONES[name], "prep": prep, "runs": runs}
        save()

    results["models"] = {m: results["models"][m] for m in a.models if m in results["models"]}
    ref = "phobert" if "phobert" in results["models"] else None
    k_i, k_n = next(iter(intent_tests)), next(iter(ner_tests))
    results["bootstrap"] = {
        f"{ref}_vs_{m}": paired_bootstrap(intent_tests[k_i], ner_tests[k_n],
                                          results["models"][ref]["runs"], v["runs"], n_boot=a.n_boot)
        for m, v in results["models"].items() if ref and m != ref
        and all("ner_pred" in r for r in v["runs"] + results["models"][ref]["runs"])
    }
    save()
    md = render_markdown(results, intent_tests, ner_tests)
    (OUT_DIR / f"backbone_compare_{a.out}.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"-> {json_path}")


# ---------------------------------------------------------------- báo cáo

def _ms(values, digits=3):
    if not values:
        return "—"
    if len(values) == 1:
        return f"{values[0]:.{digits}f}"
    return f"{statistics.mean(values):.{digits}f} ± {statistics.stdev(values):.{digits}f}"


def _get(runs, *path):
    out = []
    for r in runs:
        v = r
        for p in path:
            if not isinstance(v, dict) or p not in v:
                v = None
                break
            v = v[p]
        if v is not None:
            out.append(v)
    return out


def render_markdown(res, intent_tests, ner_tests):
    c = res["config"]
    i_keys, n_keys = list(intent_tests), list(ner_tests)
    T = TEST_NAMES
    lines = [
        "# So sánh PhoBERT / ViSoBERT / baseline cổ điển — cùng dữ liệu, cùng cách chấm",
        "",
        *[f"- {d}" for d in res["train_desc"]],
        f"- Transformer: intent {c['epochs_intent']} epoch lr {c['lr_intent']}, NER {c['epochs_ner']} epoch "
        f"lr {c['lr_ner']}, batch {c['batch_size']}, max_length {c['max_length']}, seeds {c['seeds']}"
        + (f", **max_train {c['max_train']} (smoke)**" if c["max_train"] else ""),
        "- Lấy model ở epoch CUỐI, không chọn checkpoint trên bộ test.",
        f"- `classic` = {CLASSIC_ID}; siêu tham số chọn bằng GroupKFold trên tập train; tất định nên chạy 1 lần (không ±).",
        "- Test: " + ", ".join(f"intent {T[k]} {len(v)} câu" for k, v in intent_tests.items())
        + "; " + ", ".join(f"NER {T[k]} {len(v)} câu / {sum(len(r['entities']) for r in v)} entity"
                           for k, v in ner_tests.items()),
        "- Macro-F1 intent tính trên các nhãn có mặt trong từng bộ test.",
        "",
        "## Kết quả chính (trung bình ± độ lệch chuẩn qua các seed)",
        "",
    ]
    head = ["Model"] + [f"Intent {T[k]} acc" for k in i_keys] + [f"Intent {T[i_keys[0]]} macro-F1"] \
        + [f"NER {T[k]} Span-F1" for k in n_keys] + ["Latency CPU"]
    lines += ["| " + " | ".join(head) + " |", "|---|" + "---:|" * (len(head) - 1)]
    for name, m in res["models"].items():
        r = m["runs"]
        lat = r[0].get("latency_cpu")
        cells = [name] + [_ms(_get(r, "intent", k, "accuracy")) for k in i_keys] \
            + [_ms(_get(r, "intent", i_keys[0], "macro_f1"))] \
            + [_ms(_get(r, "ner", k, "f1")) for k in n_keys] \
            + [f"{lat['mean_ms']:.1f} ms (p95 {lat['p95_ms']:.1f})" if lat else "—"]
        lines.append("| " + " | ".join(cells) + " |")

    lines += ["", "## NER — Precision / Recall", "",
              "| Model | " + " | ".join(f"{T[k]} P | {T[k]} R" for k in n_keys) + " |",
              "|---|" + "---:|" * (2 * len(n_keys))]
    for name, m in res["models"].items():
        cells = [name]
        for k in n_keys:
            cells += [_ms(_get(m["runs"], "ner", k, "precision")), _ms(_get(m["runs"], "ner", k, "recall"))]
        lines.append("| " + " | ".join(cells) + " |")

    k0 = n_keys[0]
    lines += ["", f"## NER Span-F1 theo nhãn — {T[k0]}", "",
              "| Nhãn | support | " + " | ".join(res["models"]) + " |",
              "|---|---:|" + "---:|" * len(res["models"])]
    for t in ENTITY_TYPES:
        sup = sum(1 for r in ner_tests[k0] for e in r["entities"] if e["label"] == t)
        if not sup:
            continue
        cells = [t, str(sup)] + [_ms(_get(m["runs"], "ner", k0, "labels", t, "f1"))
                                 for m in res["models"].values()]
        lines.append("| " + " | ".join(cells) + " |")

    lines += ["", "## Từng seed", "",
              "| Model | Seed | " + " | ".join(f"Intent {T[k]}" for k in i_keys) + " | "
              + " | ".join(f"NER {T[k]}" for k in n_keys) + " | Train intent | Train NER |",
              "|---|---:|" + "---:|" * (len(i_keys) + len(n_keys) + 2)]
    for name, m in res["models"].items():
        for x in m["runs"]:
            cells = [name, str(x["seed"]) if x["seed"] is not None else "—"]
            cells += [f"{x['intent'][k]['n_correct']}/{x['intent'][k]['n']}" if "intent" in x else "—" for k in i_keys]
            cells += [f"{x['ner'][k]['f1']:.3f}" for k in n_keys]
            cells += [f"{x['intent_train_seconds']:.0f}s" if "intent_train_seconds" in x else "—",
                      f"{x['ner_train_seconds']:.0f}s"]
            lines.append("| " + " | ".join(cells) + " |")

    if res.get("bootstrap"):
        lines += ["", f"## Kiểm định paired bootstrap trên {T[i_keys[0]]} ({c['n_boot']} mẫu)", "",
                  "Lấy mẫu có hoàn lại các câu test, chấm cả 2 model trên cùng mẫu (điểm = trung bình qua seed). "
                  "Khoảng tin cậy 95% KHÔNG chứa 0 -> chênh lệch có ý nghĩa thống kê.", "",
                  "| So sánh | Chỉ số | Chênh lệch | KTC 95% | p (A không hơn B) |",
                  "|---|---|---:|---:|---:|"]
        for pair, d in res["bootstrap"].items():
            for metric, s in d.items():
                lines.append(f"| {pair.replace('_vs_', ' − ')} | {metric} | {s['diff']:+.3f} "
                             f"| [{s['ci95'][0]:+.3f}, {s['ci95'][1]:+.3f}] | {s['p_a_not_better']:.4f} |")

    if "classic" in res["models"]:
        hp = res["models"]["classic"]["hparams"]
        lines += ["", "## Siêu tham số baseline (chọn bằng CV trên tập train)", "",
                  f"- TF-IDF + LR: C = {hp.get('intent_C', '—')}; CV macro-F1 {hp.get('intent_cv')}",
                  f"- CRF: c1 = {hp['crf_c1']}, c2 = {hp['crf_c2']}; CV span-F1 {hp['ner_cv']}"]

    lines += ["", "## Chuẩn bị dữ liệu", "",
              "| Model | Câu bị cắt (>max_length) | " + " | ".join(f"Trần round-trip {T[k]}" for k in n_keys) + " |",
              "|---|---:|" + "---:|" * len(n_keys)]
    for name, m in res["models"].items():
        p = m["prep"]
        lines.append(f"| {name} | {p['truncated_sentences']}/{p['unique_sentences']} | "
                     + " | ".join(f"{p['ner_round_trip'][k]['f1']:.3f}" for k in n_keys) + " |")
    lines += ["", "Trần round-trip = encode nhãn gold rồi decode ngược. < 1.000 nghĩa là cách tách "
              "token không biểu diễn được một số ranh giới entity, model có giỏi mấy cũng không đạt."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import io
    import sys

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", "--backbones", nargs="+", default=["phobert", "visobert", "classic"],
                    choices=MODELS)
    ap.add_argument("--data", default="combined", choices=["combined", "merged", "main", "fb", "v2"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44])
    ap.add_argument("--epochs-intent", type=int, default=5)
    ap.add_argument("--epochs-ner", type=int, default=8)
    ap.add_argument("--lr-intent", type=float, default=2e-5)
    ap.add_argument("--lr-ner", type=float, default=3e-5)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--max-length", type=int, default=128)
    ap.add_argument("--intent-real-repeat", type=int, default=None, help="mac dinh: fb 2, v2 10")
    ap.add_argument("--ner-real-repeat", type=int, default=None, help="mac dinh 1")
    ap.add_argument("--lr-C", type=float, nargs="+", default=[1.0, 3.0, 10.0, 30.0, 100.0, 300.0],
                    help="luoi C cho TF-IDF+LR (--no-cv: lay gia tri dau)")
    ap.add_argument("--crf-grid", type=float, nargs=2, action="append", metavar=("C1", "C2"),
                    help="cap c1 c2 cho CRF, lap lai de them (--no-cv: lay cap dau)")
    ap.add_argument("--cv-folds", type=int, default=3)
    ap.add_argument("--no-cv", action="store_true", help="baseline: bo chon sieu tham so")
    ap.add_argument("--max-train", type=int, default=None, help="smoke test")
    ap.add_argument("--ner-only", action="store_true", help="bo qua intent (va latency)")
    ap.add_argument("--out", default="combined", help="hau to ten file ket qua")
    ap.add_argument("--resume", action="store_true", help="bo qua model da co trong file JSON ket qua")
    ap.add_argument("--save-models", default=None, metavar="DIR", help="luu model cua --save-seed vao DIR")
    ap.add_argument("--save-seed", type=int, default=42)
    ap.add_argument("--n-boot", type=int, default=10000)
    args = ap.parse_args()
    args.crf_grid = args.crf_grid or [[0.1, 0.05], [0.05, 0.01], [0.02, 0.005], [0.3, 0.1], [0.1, 0.3]]
    main(args)
