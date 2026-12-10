# So sánh PhoBERT / ViSoBERT / baseline cổ điển — cùng dữ liệu, cùng cách chấm

- Train intent: `intent_train_focused_fb_v1` + `intent_train_real` ×2
- Train NER: `ner_train_focused_fb_v2` + `ner_train_real` ×1
- Transformer: intent 5 epoch lr 2e-05, NER 8 epoch lr 3e-05, batch 16, max_length 128, seeds [42, 43, 44]
- Lấy model ở epoch CUỐI, không chọn checkpoint trên bộ test.
- `classic` = TF-IDF + LogisticRegression / CRF; siêu tham số chọn bằng GroupKFold trên tập train; tất định nên chạy 1 lần (không ±).
- Test: intent MAIN 250 câu, intent MAIN/fb_real 100 câu, intent MAIN/llm 150 câu; NER MAIN 250 câu / 572 entity, NER MAIN/fb_real 100 câu / 305 entity, NER MAIN/llm 150 câu / 267 entity
- Macro-F1 intent tính trên các nhãn có mặt trong từng bộ test.

## Kết quả chính (trung bình ± độ lệch chuẩn qua các seed)

| Model | Intent MAIN acc | Intent MAIN/fb_real acc | Intent MAIN/llm acc | Intent MAIN macro-F1 | NER MAIN Span-F1 | NER MAIN/fb_real Span-F1 | NER MAIN/llm Span-F1 | Latency CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 0.875 ± 0.008 | 0.953 ± 0.012 | 0.822 ± 0.010 | 0.832 ± 0.012 | 0.864 ± 0.008 | 0.934 ± 0.007 | 0.783 ± 0.024 | 73.2 ms (p95 94.6) |
| visobert | 0.844 ± 0.012 | 0.967 ± 0.006 | 0.762 ± 0.017 | 0.793 ± 0.016 | 0.749 ± 0.002 | 0.859 ± 0.006 | 0.628 ± 0.003 | 81.9 ms (p95 117.0) |
| classic | 0.788 | 0.960 | 0.673 | 0.719 | 0.810 | 0.878 | 0.729 | 1.5 ms (p95 2.0) |

## NER — Precision / Recall

| Model | MAIN P | MAIN R | MAIN/fb_real P | MAIN/fb_real R | MAIN/llm P | MAIN/llm R |
|---|---:|---:|---:|---:|---:|---:|
| phobert | 0.860 ± 0.011 | 0.868 ± 0.005 | 0.926 ± 0.006 | 0.942 ± 0.008 | 0.784 ± 0.029 | 0.783 ± 0.020 |
| visobert | 0.712 ± 0.004 | 0.791 ± 0.003 | 0.828 ± 0.008 | 0.893 ± 0.005 | 0.588 ± 0.004 | 0.674 ± 0.004 |
| classic | 0.844 | 0.778 | 0.897 | 0.859 | 0.779 | 0.685 |

## NER Span-F1 theo nhãn — MAIN

| Nhãn | support | phobert | visobert | classic |
|---|---:|---:|---:|---:|
| AREA_MIN | 2 | 0.756 ± 0.077 | 0.711 ± 0.077 | 0.800 |
| DATETIME | 67 | 0.768 ± 0.045 | 0.545 ± 0.013 | 0.635 |
| LOCATION | 103 | 0.897 ± 0.001 | 0.821 ± 0.005 | 0.863 |
| POI | 34 | 0.903 ± 0.003 | 0.572 ± 0.029 | 0.829 |
| PRICE_MAX | 66 | 0.912 ± 0.007 | 0.906 ± 0.010 | 0.878 |
| PRICE_MIN | 1 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 |
| RADIUS | 5 | 0.970 ± 0.052 | 0.763 ± 0.148 | 0.667 |
| ROOM_REF | 123 | 0.827 ± 0.025 | 0.721 ± 0.005 | 0.744 |
| ROOM_TYPE | 84 | 0.924 ± 0.014 | 0.832 ± 0.015 | 0.855 |
| UTILITY | 87 | 0.850 ± 0.012 | 0.760 ± 0.004 | 0.871 |

## Từng seed

| Model | Seed | Intent MAIN | Intent MAIN/fb_real | Intent MAIN/llm | NER MAIN | NER MAIN/fb_real | NER MAIN/llm | Train intent | Train NER |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| phobert | 42 | 218/250 | 96/100 | 122/150 | 0.855 | 0.942 | 0.756 | 166s | 1111s |
| phobert | 43 | 217/250 | 94/100 | 123/150 | 0.870 | 0.930 | 0.799 | 175s | 1264s |
| phobert | 44 | 221/250 | 96/100 | 125/150 | 0.867 | 0.930 | 0.795 | 177s | 1397s |
| visobert | 42 | 211/250 | 97/100 | 114/150 | 0.747 | 0.852 | 0.631 | 209s | 520s |
| visobert | 43 | 208/250 | 96/100 | 112/150 | 0.751 | 0.862 | 0.628 | 209s | 531s |
| visobert | 44 | 214/250 | 97/100 | 117/150 | 0.750 | 0.863 | 0.625 | 213s | 541s |
| classic | — | 197/250 | 96/100 | 101/150 | 0.810 | 0.878 | 0.729 | 1s | 29s |

## Kiểm định paired bootstrap trên MAIN (10000 mẫu)

Lấy mẫu có hoàn lại các câu test, chấm cả 2 model trên cùng mẫu (điểm = trung bình qua seed). Khoảng tin cậy 95% KHÔNG chứa 0 -> chênh lệch có ý nghĩa thống kê.

| So sánh | Chỉ số | Chênh lệch | KTC 95% | p (A không hơn B) |
|---|---|---:|---:|---:|
| phobert − visobert | intent_accuracy | +0.031 | [+0.001, +0.063] | 0.0241 |
| phobert − visobert | ner_span_f1 | +0.115 | [+0.087, +0.143] | 0.0000 |
| phobert − classic | intent_accuracy | +0.087 | [+0.041, +0.132] | 0.0001 |
| phobert − classic | ner_span_f1 | +0.054 | [+0.029, +0.080] | 0.0000 |

## Siêu tham số baseline (chọn bằng CV trên tập train)

- TF-IDF + LR: C = 30.0; CV macro-F1 {'1.0': 0.963887603754562, '3.0': 0.9666673254095709, '10.0': 0.9667316057285921, '30.0': 0.967769066949698, '100.0': 0.9653545311461982, '300.0': 0.9665057370991911}
- CRF: c1 = 0.05, c2 = 0.01; CV span-F1 {'c1=0.1,c2=0.05': 0.9428439598992586, 'c1=0.05,c2=0.01': 0.944255508495754, 'c1=0.02,c2=0.005': 0.9439944011664613, 'c1=0.3,c2=0.1': 0.9375047383581324, 'c1=0.1,c2=0.3': 0.9400241196589989}

## Chuẩn bị dữ liệu

| Model | Câu bị cắt (>max_length) | Trần round-trip MAIN | Trần round-trip MAIN/fb_real | Trần round-trip MAIN/llm |
|---|---:|---:|---:|---:|
| phobert | 2/5199 | 0.990 | 0.990 | 0.989 |
| visobert | 7/5199 | 0.996 | 0.992 | 1.000 |
| classic | 0/5199 | 1.000 | 1.000 | 1.000 |

Trần round-trip = encode nhãn gold rồi decode ngược. < 1.000 nghĩa là cách tách token không biểu diễn được một số ranh giới entity, model có giỏi mấy cũng không đạt.
