# Báo cáo lần train merged-v1 (17/12/2026)

So sánh PhoBERT, ViSoBERT và baseline TF-IDF + LR / CRF trên **một tập dữ liệu gộp duy nhất**, train một lượt. File này ghi lại kết quả và cách làm tiếp trên máy khác.

Mọi đường dẫn và lệnh bên dưới tính từ thư mục `DOANTOTNGHIEP/AI_Module/Module-AI-CHATBOT/chatbot/ml`, trừ khi ghi khác.

## 1. Tóm tắt

- **PhoBERT có điểm trung bình cao nhất** trong 3 mô hình, ở cả phân loại ý định và NER.
- **PhoBERT mới (`merged-v1`, seed 42) không hơn bản đang chạy (`focused-v1`)**: ý định bằng nhau (241/278), NER thấp hơn 1,96 điểm.
- **Web vẫn chạy `focused-v1`.** Chưa có gì được thay.
- **Trọng số model không nằm trong git** (khoảng 1 GB, bị `.gitignore` chặn). Cách lấy ở mục 6.

### Việc còn lại

- [ ] Chốt dùng `merged-v1` hay giữ `focused-v1` (mục 5).
- [ ] Chuyển trọng số `merged-v1` sang máy mới (mục 6).
- [ ] Nếu dùng `merged-v1`: đổi model trên web, kiểm thử lại chatbot, sửa báo cáo (mục 7).
- [ ] Nếu giữ `focused-v1`: chỉ thay Bảng 4.1-5 và đoạn phân tích ở mục 4.1.7 của báo cáo.

## 2. Vì sao train lại

Bảng so sánh mô hình trước đó dùng tập train có thêm dữ liệu Facebook, khác với dữ liệu của model đang chạy. Lần này cả 3 mô hình học trên đúng dữ liệu của model đang chạy.

Model đang chạy được train hai giai đoạn: `*_train_v2` trước, rồi tinh chỉnh tiếp trên `*_train_focused_v1`. Ở đây hai bộ được gộp, bỏ trùng và train một lượt từ trọng số gốc.

## 3. Dữ liệu

Tạo bằng `data/build_merged_train.py`. Trường `source` trong file cho biết câu thuộc giai đoạn nào.

| Nhóm | Nguồn | Ý định | NER |
|---|---|---:|---:|
| 1. Câu tổng hợp cơ bản | `*_train_v2` | 2.466 | 2.068 |
| 2. Câu bổ sung cho lớp khó | phần mới trong `*_train_focused_v1` | 1.062 | 1.536 |
| 3. Câu chat tổng hợp | 400 câu từ `ner_train_chat_synthetic_2750` | – | 400 |
| 4. Câu thật | `*_train_real` (45 bài đăng, 70 câu chat) | 115 | 115 |
| **Tổng sau khi bỏ trùng** | `*_train_merged_v1.jsonl` | **3.643** | **4.119** |

- Câu thật có mặt một lần trong file. Khi train ý định, script lặp 2 lần nên mỗi epoch có 3.758 mẫu.
- Không có câu nào mâu thuẫn nhãn giữa các bộ, và không có câu nào trùng với TEST (đã so cả khi bỏ dấu).
- Dữ liệu Facebook (195 câu) **không** nằm trong tập này.

**Bộ kiểm thử:** `data/nlu_test_combined.jsonl`, 278 câu, 641 thực thể, gồm 100 câu Facebook (FB-TEST), 28 câu GOLD và 150 câu do LLM sinh (LLM-TEST).

## 4. Cấu hình và kết quả so sánh

| | Ý định | NER |
|---|---|---|
| Epoch | 5 | 8 |
| Tốc độ học | 2e-5 | 3e-5 |
| Batch / độ dài tối đa | 16 / 128 | 16 / 128 |
| Seed | 42, 43, 44 | 42, 43, 44 |

Lấy trọng số ở epoch cuối, không chọn checkpoint theo TEST. Tổng thời gian khoảng 2 giờ 40 phút trên RTX 3050 4 GB.

Trung bình ± độ lệch chuẩn qua 3 seed. Ý định là accuracy (%), NER là strict span-F1 (%):

| Mô hình | Ý định TEST | Ý định, câu thật | Ý định, câu LLM | NER TEST | NER, câu thật | NER, câu LLM |
|---|---:|---:|---:|---:|---:|---:|
| **PhoBERT** | **86,7 ± 0,0** | **94,0 ± 1,6** | **80,4 ± 1,4** | **84,8 ± 0,6** | **89,4 ± 1,1** | **78,2 ± 0,3** |
| ViSoBERT | 84,1 ± 1,1 | 90,6 ± 1,4 | 78,4 ± 2,1 | 72,3 ± 0,3 | 79,0 ± 1,3 | 63,1 ± 1,0 |
| TF-IDF + LR / CRF | 79,5 | 89,1 | 71,3 | 79,0 | 83,6 | 72,5 |

Kiểm định paired bootstrap, 10.000 mẫu, trên TEST:

| So sánh | Chỉ số | Chênh lệch | KTC 95% | Có ý nghĩa? |
|---|---|---:|---|---|
| PhoBERT − ViSoBERT | Ý định | +2,6 | −0,7 đến 6,1 | Chưa |
| PhoBERT − ViSoBERT | NER | +12,4 | 9,7 đến 15,3 | Có |
| PhoBERT − baseline | Ý định | +7,2 | 3,0 đến 11,6 | Có |
| PhoBERT − baseline | NER | +5,8 | 3,1 đến 8,5 | Có |

Câu ở nhóm 2 được soạn từ lỗi của PhoBERT trên SYN500, nên phép so sánh có thể hơi có lợi cho PhoBERT.

## 5. PhoBERT mới so với bản đang chạy

Seed 42 được chốt làm bản ứng viên trước khi có điểm. Cả hai bản được chấm bằng `eval_joint_nlu.py`.

| | `focused-v1` (đang chạy) | `merged-v1` (mới) |
|---|---:|---:|
| Ý định, TEST | 86,69% (241/278) | 86,69% (241/278) |
| Ý định, Macro-F1 | 83,05% | **85,55%** |
| Ý định, FB-TEST | 92/100 | **97/100** |
| Ý định, GOLD | **27/28** | 24/28 |
| Ý định, LLM-TEST | **122/150** | 120/150 |
| NER, TEST | **86,98%** | 85,02% |
| NER, câu thật | **92,47%** | 90,01% |
| NER, LLM-TEST | **79,17%** | 77,84% |

- **Ý định:** hòa; mỗi bản đúng 9 câu mà bản kia sai.
- **NER:** bản mới thấp hơn 1,96 điểm, KTC 95% từ −4,1 đến +0,1, nên chưa đủ để kết luận là kém hơn.
- **Lỗi chính của bản mới:** 23 trong 37 câu sai ý định là `refine_search`, chủ yếu bị nhầm thành `compare_rooms` (10) và `room_detail` (10). Với NER, các loại yếu nhất là `DATETIME` (75,2%), `ROOM_REF` (80,7%) và `UTILITY` (82,1%).

| Chọn | Được | Mất |
|---|---|---|
| Giữ `focused-v1` | NER cao hơn, không phải đổi web | Báo cáo phải giải thích model triển khai train hai giai đoạn, khác thí nghiệm so sánh |
| Dùng `merged-v1` | Model trong bảng so sánh chính là model triển khai | NER thấp hơn, phải đổi web và sửa báo cáo |

## 6. Làm tiếp trên máy khác

### 6.1. Cài môi trường

Cần Python 3.12 và Java (cho VnCoreNLP). Trên Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` cài torch bản CPU. Muốn train bằng GPU NVIDIA thì cài đè bản CUDA (máy cũ dùng torch 2.6.0 + cu124, transformers 5.14.1):

```powershell
.\.venv\Scripts\python.exe -m pip install --force-reinstall torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
```

Lần chạy đầu cần mạng để tải PhoBERT, ViSoBERT và VnCoreNLP.

### 6.2. Lấy trọng số merged-v1

Cần đặt đúng hai thư mục này:

```
cmp-runs/merged-v1/phobert/intent/
cmp-runs/merged-v1/phobert/ner/
```

**Cách 1. Chép tay** qua USB hoặc Google Drive từ máy cũ. Đơn giản nhất.

**Cách 2. Qua Hugging Face** (chưa làm, đoạn mã chưa chạy thử). Dùng nhánh riêng `merged-v1` để không đụng bản cả nhóm đang dùng. **Không dùng `hf_models.py upload`** cho việc này, vì lệnh đó đẩy thư mục đang khai báo trong `models.conf` lên nhánh chính và đổi revision của cả nhóm.

Trên máy cũ, sau khi `hf auth login`:

```python
from huggingface_hub import HfApi
api = HfApi()
for task in ("intent", "ner"):
    repo = f"ngai-va-nhat08/webtro-phobert-{task}"
    api.create_branch(repo, branch="merged-v1", exist_ok=True)
    api.upload_folder(repo_id=repo, revision="merged-v1",
                      folder_path=f"cmp-runs/merged-v1/phobert/{task}",
                      ignore_patterns=["training_args.bin"])
```

Trên máy mới:

```python
from huggingface_hub import snapshot_download
for task in ("intent", "ner"):
    snapshot_download(f"ngai-va-nhat08/webtro-phobert-{task}", revision="merged-v1",
                      local_dir=f"cmp-runs/merged-v1/phobert/{task}")
```

**Cách 3. Train lại** bằng lệnh ở mục 6.4. Điểm có thể lệch nhẹ do khác phần cứng và phiên bản thư viện, khi đó phải cập nhật lại số liệu trong báo cáo.

Kiểm tra SHA-256 của `model.safetensors` nếu dùng cách 1 hoặc 2:

```
intent  58bbcc9c775c60f274cfaa6313c9df9a5ade2e47bf3c17216927924d39d079e3
ner     7558f3b7511320087128c84f77e4994aa6a8366c82c20fea0e289633ba63118e
```

Model `focused-v1` đang chạy thì tải như cũ: `python scripts/hf_models.py download` (chạy ở thư mục `chatbot/`).

### 6.3. Chấm lại để kiểm tra

```powershell
.\.venv\Scripts\python.exe eval_joint_nlu.py data/nlu_test_combined.jsonl eval-results/kiem_tra.json --intent-model cmp-runs/merged-v1/phobert/intent --ner-model cmp-runs/merged-v1/phobert/ner --group real=fb_real,gold --group llm=llm
```

Kết quả đúng là ý định 241/278 và NER F1 khoảng 0,8502.

### 6.4. Chạy lại thí nghiệm

Chạy thử vài phút trước:

```powershell
.\.venv\Scripts\python.exe compare_backbones.py --data merged --max-train 60 --seeds 42 --epochs-intent 1 --epochs-ner 1 --out smoke
```

Chạy đầy đủ, lưu luôn model của seed 42:

```powershell
.\.venv\Scripts\python.exe compare_backbones.py --data merged --out merged --save-models cmp-runs/merged-v1
```

- Chỉ train lại PhoBERT seed 42 (khoảng 30 phút): thêm `--models phobert --seeds 42` và đổi `--out` sang tên khác để không ghi đè kết quả cũ.
- Nếu bị ngắt giữa chừng: thêm `--resume`, mô hình nào đã xong cả 3 seed sẽ được bỏ qua.

## 7. Nếu thay model trên web

Thêm vào `DOANTOTNGHIEP/.env` (file này không có trong git, máy nào cũng phải tự thêm):

```
CHATBOT_INTENT_CHECKPOINT=./AI_Module/Module-AI-CHATBOT/chatbot/ml/cmp-runs/merged-v1/phobert/intent
CHATBOT_NER_CHECKPOINT=./AI_Module/Module-AI-CHATBOT/chatbot/ml/cmp-runs/merged-v1/phobert/ner
```

Rồi chạy trong thư mục `DOANTOTNGHIEP`:

```
docker compose up -d chatbot-nlu
```

- Dùng `up -d`, không dùng `restart`, vì `restart` không nhận biến mới.
- `http://localhost:8003/ready` trả 200 là model đã nạp xong.
- Muốn quay lại bản cũ: xóa hai dòng trên và chạy lại lệnh.
- Bản mới chưa được thử trong chatbot. Cần kiểm thử tìm phòng qua hai lượt, hỏi chi tiết phòng và đặt lịch.

**Báo cáo đồ án:** bản viết lại mục 4.1 theo `merged-v1` là file Word `Muc_4.1_PhoBERT_moi.docx`, không có trong git, cần chép riêng. Ngoài mục 4.1 còn phải sửa điểm số ở Tóm tắt, phần đánh giá chatbot ở chương VI, kết luận, và tên checkpoint ở mục 5.2.

## 8. Các file liên quan

| File | Nội dung |
|---|---|
| `data/build_merged_train.py` | Script gộp và bỏ trùng |
| `data/intent_train_merged_v1.jsonl`, `data/ner_train_merged_v1.jsonl` | Dữ liệu train đã gộp |
| `data/nlu_test_combined.jsonl` | Bộ TEST 278 câu |
| `compare_backbones.py` | Train và so sánh 3 mô hình, cấu hình `--data merged` |
| `eval_joint_nlu.py` | Chấm một cặp model ý định và NER |
| `eval-results/backbone_compare_merged.md`, `.json` | Kết quả đầy đủ: từng seed, từng nhãn, bootstrap |
| `eval-results/nlu_test_combined__merged_v1.json` | Điểm chi tiết của bản mới |
| `eval-results/nlu_test_combined__v1.json` | Điểm chi tiết của bản đang chạy |
