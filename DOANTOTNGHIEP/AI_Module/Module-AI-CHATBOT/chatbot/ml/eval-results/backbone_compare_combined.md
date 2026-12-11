# So sánh PhoBERT / ViSoBERT / baseline cổ điển — cùng dữ liệu, cùng cách chấm

- Train intent: `intent_train_focused_fb_v1` + `intent_train_real` ×2
- Train NER: `ner_train_focused_fb_v2` + `ner_train_real` ×1
- Transformer: intent 5 epoch lr 2e-05, NER 8 epoch lr 3e-05, batch 16, max_length 128, seeds [42, 43, 44]
- Lấy model ở epoch CUỐI, không chọn checkpoint trên bộ test.
- `classic` = TF-IDF + LogisticRegression / CRF; siêu tham số chọn bằng GroupKFold trên tập train; tất định nên chạy 1 lần (không ±).
- Test: intent TEST 278 câu, intent TEST/thật 128 câu, intent TEST/llm 150 câu; NER TEST 278 câu / 641 entity, NER TEST/thật 128 câu / 374 entity, NER TEST/llm 150 câu / 267 entity
- Macro-F1 intent tính trên các nhãn có mặt trong từng bộ test.

## Kết quả chính (trung bình ± độ lệch chuẩn qua các seed)

| Model | Intent TEST acc | Intent TEST/thật acc | Intent TEST/llm acc | Intent TEST macro-F1 | NER TEST Span-F1 | NER TEST/thật Span-F1 | NER TEST/llm Span-F1 | Latency CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 0.876 ± 0.011 | 0.945 ± 0.008 | 0.818 ± 0.017 | 0.832 ± 0.011 | 0.869 ± 0.003 | 0.933 ± 0.010 | 0.778 ± 0.020 | 71.0 ms (p95 92.3) |
| visobert | 0.850 ± 0.009 | 0.953 ± 0.000 | 0.762 ± 0.017 | 0.801 ± 0.013 | 0.764 ± 0.001 | 0.865 ± 0.002 | 0.628 ± 0.003 | 67.1 ms (p95 92.7) |
| classic | 0.802 | 0.953 | 0.673 | 0.735 | 0.818 | 0.878 | 0.729 | 1.6 ms (p95 2.2) |

## NER — Precision / Recall

| Model | TEST P | TEST R | TEST/thật P | TEST/thật R | TEST/llm P | TEST/llm R |
|---|---:|---:|---:|---:|---:|---:|
| phobert | 0.863 ± 0.003 | 0.874 ± 0.004 | 0.925 ± 0.011 | 0.941 ± 0.009 | 0.775 ± 0.021 | 0.780 ± 0.019 |
| visobert | 0.727 ± 0.003 | 0.805 ± 0.003 | 0.834 ± 0.001 | 0.898 ± 0.005 | 0.588 ± 0.004 | 0.674 ± 0.004 |
| classic | 0.851 | 0.786 | 0.899 | 0.858 | 0.779 | 0.685 |

## NER Span-F1 theo nhãn — TEST

| Nhãn | support | phobert | visobert | classic |
|---|---:|---:|---:|---:|
| AREA_MIN | 2 | 0.756 ± 0.077 | 0.711 ± 0.077 | 0.800 |
| DATETIME | 80 | 0.769 ± 0.035 | 0.584 ± 0.004 | 0.649 |
| LOCATION | 120 | 0.909 ± 0.005 | 0.838 ± 0.013 | 0.878 |
| POI | 35 | 0.901 ± 0.005 | 0.573 ± 0.030 | 0.833 |
| PRICE_MAX | 76 | 0.909 ± 0.009 | 0.908 ± 0.006 | 0.875 |
| PRICE_MIN | 1 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 |
| RADIUS | 6 | 0.905 ± 0.082 | 0.803 ± 0.124 | 0.727 |
| ROOM_REF | 128 | 0.829 ± 0.020 | 0.725 ± 0.007 | 0.756 |
| ROOM_TYPE | 96 | 0.928 ± 0.005 | 0.851 ± 0.012 | 0.868 |
| UTILITY | 97 | 0.861 ± 0.011 | 0.770 ± 0.004 | 0.862 |

## Từng seed

| Model | Seed | Intent TEST | Intent TEST/thật | Intent TEST/llm | NER TEST | NER TEST/thật | NER TEST/llm | Train intent | Train NER |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 42 | 241/278 | 121/128 | 120/150 | 0.866 | 0.944 | 0.756 | 160s | 1106s |
| phobert | 43 | 243/278 | 120/128 | 123/150 | 0.867 | 0.927 | 0.783 | 180s | 1920s |
| phobert | 44 | 247/278 | 122/128 | 125/150 | 0.872 | 0.927 | 0.795 | 192s | 1395s |
| visobert | 42 | 236/278 | 122/128 | 114/150 | 0.765 | 0.865 | 0.631 | 215s | 513s |
| visobert | 43 | 234/278 | 122/128 | 112/150 | 0.764 | 0.863 | 0.628 | 208s | 529s |
| visobert | 44 | 239/278 | 122/128 | 117/150 | 0.764 | 0.867 | 0.625 | 211s | 536s |
| classic | — | 223/278 | 122/128 | 101/150 | 0.818 | 0.878 | 0.729 | 1s | 29s |

## Kiểm định paired bootstrap trên TEST (10000 mẫu)

Lấy mẫu có hoàn lại các câu test, chấm cả 2 model trên cùng mẫu (điểm = trung bình qua seed). Khoảng tin cậy 95% KHÔNG chứa 0 -> chênh lệch có ý nghĩa thống kê.

| So sánh | Chỉ số | Chênh lệch | KTC 95% | p (A không hơn B) |
|---|---|---:|---:|---:|
| phobert − visobert | intent_accuracy | +0.026 | [-0.005, +0.059] | 0.0506 |
| phobert − visobert | ner_span_f1 | +0.104 | [+0.078, +0.130] | 0.0000 |
| phobert − classic | intent_accuracy | +0.074 | [+0.032, +0.118] | 0.0004 |
| phobert − classic | ner_span_f1 | +0.051 | [+0.027, +0.075] | 0.0000 |

## Siêu tham số baseline (chọn bằng CV trên tập train)

- TF-IDF + LR: C = 30.0; CV macro-F1 {'1.0': 0.963887603754562, '3.0': 0.9666673254095709, '10.0': 0.9667316057285921, '30.0': 0.967769066949698, '100.0': 0.9653545311461982, '300.0': 0.9665057370991911}
- CRF: c1 = 0.05, c2 = 0.01; CV span-F1 {'c1=0.1,c2=0.05': 0.9428439598992586, 'c1=0.05,c2=0.01': 0.944255508495754, 'c1=0.02,c2=0.005': 0.9439944011664613, 'c1=0.3,c2=0.1': 0.9375047383581324, 'c1=0.1,c2=0.3': 0.9400241196589989}

## Chuẩn bị dữ liệu

| Model | Câu bị cắt (>max_length) | Trần round-trip TEST | Trần round-trip TEST/thật | Trần round-trip TEST/llm |
|---|---:|---:|---:|---:|
| phobert | 2/5227 | 0.991 | 0.992 | 0.989 |
| visobert | 7/5227 | 0.996 | 0.993 | 1.000 |
| classic | 0/5227 | 1.000 | 1.000 | 1.000 |

Trần round-trip = encode nhãn gold rồi decode ngược. < 1.000 nghĩa là cách tách token không biểu diễn được một số ranh giới entity, model có giỏi mấy cũng không đạt.
