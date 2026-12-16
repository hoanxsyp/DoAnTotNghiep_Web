# So sánh PhoBERT / ViSoBERT / baseline cổ điển — cùng dữ liệu, cùng cách chấm

- Train intent: `intent_train_merged_v1` (câu thật ×2)
- Train NER: `ner_train_merged_v1` (câu thật ×1)
- Transformer: intent 5 epoch lr 2e-05, NER 8 epoch lr 3e-05, batch 16, max_length 128, seeds [42, 43, 44]
- Lấy model ở epoch CUỐI, không chọn checkpoint trên bộ test.
- `classic` = TF-IDF + LogisticRegression / CRF; siêu tham số chọn bằng GroupKFold trên tập train; tất định nên chạy 1 lần (không ±).
- Test: intent TEST 278 câu, intent TEST/thật 128 câu, intent TEST/llm 150 câu; NER TEST 278 câu / 641 entity, NER TEST/thật 128 câu / 374 entity, NER TEST/llm 150 câu / 267 entity
- Macro-F1 intent tính trên các nhãn có mặt trong từng bộ test.

## Kết quả chính (trung bình ± độ lệch chuẩn qua các seed)

| Model | Intent TEST acc | Intent TEST/thật acc | Intent TEST/llm acc | Intent TEST macro-F1 | NER TEST Span-F1 | NER TEST/thật Span-F1 | NER TEST/llm Span-F1 | Latency CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 0.867 ± 0.000 | 0.940 ± 0.016 | 0.804 ± 0.014 | 0.846 ± 0.011 | 0.848 ± 0.006 | 0.894 ± 0.011 | 0.782 ± 0.003 | 73.8 ms (p95 106.7) |
| visobert | 0.841 ± 0.011 | 0.906 ± 0.014 | 0.784 ± 0.021 | 0.767 ± 0.016 | 0.723 ± 0.003 | 0.790 ± 0.013 | 0.631 ± 0.010 | 77.1 ms (p95 101.6) |
| classic | 0.795 | 0.891 | 0.713 | 0.722 | 0.790 | 0.836 | 0.725 | 1.4 ms (p95 1.8) |

## NER — Precision / Recall

| Model | TEST P | TEST R | TEST/thật P | TEST/thật R | TEST/llm P | TEST/llm R |
|---|---:|---:|---:|---:|---:|---:|
| phobert | 0.832 ± 0.008 | 0.864 ± 0.005 | 0.867 ± 0.010 | 0.922 ± 0.011 | 0.779 ± 0.010 | 0.784 ± 0.006 |
| visobert | 0.673 ± 0.006 | 0.782 ± 0.002 | 0.734 ± 0.018 | 0.854 ± 0.009 | 0.588 ± 0.011 | 0.680 ± 0.009 |
| classic | 0.819 | 0.763 | 0.863 | 0.810 | 0.756 | 0.697 |

## NER Span-F1 theo nhãn — TEST

| Nhãn | support | phobert | visobert | classic |
|---|---:|---:|---:|---:|
| AREA_MIN | 2 | 0.756 ± 0.077 | 0.579 ± 0.084 | 0.800 |
| DATETIME | 80 | 0.746 ± 0.010 | 0.576 ± 0.012 | 0.671 |
| LOCATION | 120 | 0.902 ± 0.008 | 0.782 ± 0.016 | 0.814 |
| POI | 35 | 0.870 ± 0.013 | 0.583 ± 0.081 | 0.750 |
| PRICE_MAX | 76 | 0.926 ± 0.012 | 0.825 ± 0.004 | 0.848 |
| PRICE_MIN | 1 | 0.222 ± 0.385 | 0.190 ± 0.165 | 0.000 |
| RADIUS | 6 | 0.828 ± 0.051 | 0.798 ± 0.061 | 0.667 |
| ROOM_REF | 128 | 0.825 ± 0.018 | 0.727 ± 0.017 | 0.777 |
| ROOM_TYPE | 96 | 0.876 ± 0.038 | 0.779 ± 0.025 | 0.853 |
| UTILITY | 97 | 0.803 ± 0.030 | 0.721 ± 0.009 | 0.800 |

## Từng seed

| Model | Seed | Intent TEST | Intent TEST/thật | Intent TEST/llm | NER TEST | NER TEST/thật | NER TEST/llm | Train intent | Train NER |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 42 | 241/278 | 121/128 | 120/150 | 0.852 | 0.903 | 0.778 | 214s | 1453s |
| phobert | 43 | 241/278 | 118/128 | 123/150 | 0.841 | 0.882 | 0.781 | 375s | 1123s |
| phobert | 44 | 241/278 | 122/128 | 119/150 | 0.851 | 0.896 | 0.785 | 388s | 1088s |
| visobert | 42 | 231/278 | 117/128 | 114/150 | 0.725 | 0.800 | 0.620 | 274s | 563s |
| visobert | 43 | 233/278 | 114/128 | 119/150 | 0.720 | 0.775 | 0.641 | 397s | 1460s |
| visobert | 44 | 237/278 | 117/128 | 120/150 | 0.725 | 0.793 | 0.631 | 272s | 1315s |
| classic | — | 221/278 | 114/128 | 107/150 | 0.790 | 0.836 | 0.725 | 1s | 29s |

## Kiểm định paired bootstrap trên TEST (10000 mẫu)

Lấy mẫu có hoàn lại các câu test, chấm cả 2 model trên cùng mẫu (điểm = trung bình qua seed). Khoảng tin cậy 95% KHÔNG chứa 0 -> chênh lệch có ý nghĩa thống kê.

| So sánh | Chỉ số | Chênh lệch | KTC 95% | p (A không hơn B) |
|---|---|---:|---:|---:|
| phobert − visobert | intent_accuracy | +0.026 | [-0.007, +0.061] | 0.0649 |
| phobert − visobert | ner_span_f1 | +0.124 | [+0.097, +0.153] | 0.0000 |
| phobert − classic | intent_accuracy | +0.072 | [+0.030, +0.116] | 0.0005 |
| phobert − classic | ner_span_f1 | +0.058 | [+0.031, +0.085] | 0.0000 |

## Siêu tham số baseline (chọn bằng CV trên tập train)

- TF-IDF + LR: C = 10.0; CV macro-F1 {'1.0': 0.9820744303419974, '3.0': 0.9839301280426973, '10.0': 0.9864239361021264, '30.0': 0.9862860034934781, '100.0': 0.9860549779543731, '300.0': 0.9861252449667565}
- CRF: c1 = 0.05, c2 = 0.01; CV span-F1 {'c1=0.1,c2=0.05': 0.9866433600978713, 'c1=0.05,c2=0.01': 0.9876888421454243, 'c1=0.02,c2=0.005': 0.9874606208681781, 'c1=0.3,c2=0.1': 0.9834779532788506, 'c1=0.1,c2=0.3': 0.9842532109824287}

## Chuẩn bị dữ liệu

| Model | Câu bị cắt (>max_length) | Trần round-trip TEST | Trần round-trip TEST/thật | Trần round-trip TEST/llm |
|---|---:|---:|---:|---:|
| phobert | 1/5857 | 0.991 | 0.992 | 0.989 |
| visobert | 3/5857 | 0.996 | 0.993 | 1.000 |
| classic | 0/5857 | 1.000 | 1.000 | 1.000 |

Trần round-trip = encode nhãn gold rồi decode ngược. < 1.000 nghĩa là cách tách token không biểu diễn được một số ranh giới entity, model có giỏi mấy cũng không đạt.
