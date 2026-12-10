# So sánh PhoBERT / ViSoBERT / baseline cổ điển — cùng dữ liệu, cùng cách chấm

- Train intent: `intent_train_focused_fb_v1` + `intent_train_real` ×2
- Train NER: `ner_train_focused_fb_v2` + `ner_train_real` ×1
- Transformer: intent 5 epoch lr 2e-05, NER 8 epoch lr 3e-05, batch 16, max_length 128, seeds [42, 43, 44]
- Lấy model ở epoch CUỐI, không chọn checkpoint trên bộ test.
- `classic` = TF-IDF + LogisticRegression / CRF; siêu tham số chọn bằng GroupKFold trên tập train; tất định nên chạy 1 lần (không ±).
- Test: intent FB-TEST 100 câu, intent GOLD 28 câu, intent SYN500 460 câu; NER FB-TEST 100 câu / 305 entity, NER GOLD 28 câu / 69 entity, NER SYN500 500 câu / 851 entity
- Macro-F1 intent tính trên các nhãn có mặt trong từng bộ test.

## Kết quả chính (trung bình ± độ lệch chuẩn qua các seed)

| Model | Intent FB-TEST acc | Intent GOLD acc | Intent SYN500 acc | Intent FB-TEST macro-F1 | NER FB-TEST Span-F1 | NER GOLD Span-F1 | NER SYN500 Span-F1 | Latency CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| classic | 0.960 | 0.929 | 0.900 | 0.889 | 0.878 | 0.881 | 0.850 | 2.0 ms (p95 2.9) |

## NER — Precision / Recall

| Model | FB-TEST P | FB-TEST R | GOLD P | GOLD R | SYN500 P | SYN500 R |
|---|---:|---:|---:|---:|---:|---:|
| classic | 0.897 | 0.859 | 0.908 | 0.855 | 0.857 | 0.844 |

## NER Span-F1 theo nhãn — FB-TEST

| Nhãn | support | classic |
|---|---:|---:|
| DATETIME | 12 | 0.500 |
| LOCATION | 87 | 0.901 |
| POI | 19 | 0.857 |
| PRICE_MAX | 55 | 0.945 |
| RADIUS | 3 | 0.400 |
| ROOM_REF | 2 | 0.000 |
| ROOM_TYPE | 69 | 0.899 |
| UTILITY | 58 | 0.885 |

## Từng seed

| Model | Seed | Intent FB-TEST | Intent GOLD | Intent SYN500 | NER FB-TEST | NER GOLD | NER SYN500 | Train intent | Train NER |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| classic | — | 96/100 | 26/28 | 414/460 | 0.878 | 0.881 | 0.850 | 1s | 30s |

## Siêu tham số baseline (chọn bằng CV trên tập train)

- TF-IDF + LR: C = 30.0; CV macro-F1 {'1.0': 0.963887603754562, '3.0': 0.9666673254095709, '10.0': 0.9667316057285921, '30.0': 0.967769066949698, '100.0': 0.9653545311461982, '300.0': 0.9665057370991911}
- CRF: c1 = 0.05, c2 = 0.01; CV span-F1 {'c1=0.1,c2=0.05': 0.9428439598992586, 'c1=0.05,c2=0.01': 0.944255508495754, 'c1=0.02,c2=0.005': 0.9439944011664613, 'c1=0.3,c2=0.1': 0.9375047383581324, 'c1=0.1,c2=0.3': 0.9400241196589989}

## Chuẩn bị dữ liệu

| Model | Câu bị cắt (>max_length) | Trần round-trip FB-TEST | Trần round-trip GOLD | Trần round-trip SYN500 |
|---|---:|---:|---:|---:|
| classic | 0/5577 | 1.000 | 1.000 | 1.000 |

Trần round-trip = encode nhãn gold rồi decode ngược. < 1.000 nghĩa là cách tách token không biểu diễn được một số ranh giới entity, model có giỏi mấy cũng không đạt.
