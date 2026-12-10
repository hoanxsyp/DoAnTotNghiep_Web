# Hướng dẫn lấy model PhoBERT cho chatbot

Service `chatbot-nlu` dùng 2 model PhoBERT đã fine-tune và 1 model SBERT:

| Model | Thư mục local (trong `chatbot/`) | Chức năng |
|---|---|---|
| Intent | `ml/cmp-runs/intent-focused-v1/model/` | Nhận biết người dùng muốn hỏi gì |
| NER | `ml/cmp-runs/ner-focused-v1/model/` | Trích xuất khu vực, giá, tiện ích... |
| SBERT | `ml/cmp-runs/embed-vietnamese-sbert/model/` | Tạo embedding để xếp hạng kết quả |

Mỗi model nặng khoảng 515MB, vượt giới hạn 100MB/file của GitHub, nên **model không nằm trong git**
(`ml/.gitignore` bỏ qua `cmp-runs/`). Model được lưu trên **Hugging Face Hub**.
`scripts/models.conf` ghi repo và revision của hai model PhoBERT; revision SBERT được ghim trong lệnh tải bên dưới.

> Thiếu một trong ba thư mục này thì `docker compose up` sẽ báo lỗi ở service `chatbot-nlu`
> (bind mount không tìm thấy thư mục nguồn).

---

## A. Dành cho dev: tải model về

### Lần đầu

```bash
# 1. Cài thư viện (một lần; Python 3.9 trở lên)
pip install -U huggingface_hub

# 2. Tải model. Chạy từ thư mục nào cũng được, script tự đặt model đúng chỗ.
#    Trong thư mục chatbot/:
python scripts/hf_models.py download

# 3. Tải SBERT vào thư mục được Compose gắn vào chatbot-nlu.
python -c "from huggingface_hub import snapshot_download; snapshot_download('keepitreal/vietnamese-sbert', revision='a9467ef2ef47caa6448edeabfd8e5e5ce0fa2a23', local_dir='ml/cmp-runs/embed-vietnamese-sbert/model')"

# 4. Chạy hệ thống (từ DOANTOTNGHIEP/)
docker compose up -d --build chatbot-nlu chatbot-api
```

Script tải hai model PhoBERT khoảng 1GB; lệnh kế tiếp tải thêm SBERT khoảng 540MB. Mất vài phút tuỳ mạng. Không cần tài khoản
Hugging Face (nếu repo để public).

### Khi có model mới

Chủ model sẽ cập nhật `scripts/models.conf` trên GitHub. Sau khi `git pull`:

```bash
python scripts/hf_models.py status     # xem model local còn đúng bản không
python scripts/hf_models.py download   # chỉ tải lại phần thay đổi
docker compose restart chatbot-nlu     # nạp model mới (chạy từ DOANTOTNGHIEP/)
```

Nếu model local đã đúng bản, `download` sẽ bỏ qua, nên chạy lại bao nhiêu lần cũng không sao.

### Câu hỏi thường gặp

| Tình huống | Cách xử lý |
|---|---|
| `Chưa cài huggingface_hub` | `pip install -U huggingface_hub` |
| `HF_..._REPO chưa được cấu hình` | Chủ model chưa điền tên repo vào `models.conf`, hãy báo họ |
| Lỗi `401` / `Repository Not Found` | Repo đang private: cần được cấp quyền, rồi chạy `hf auth login` (bản cũ: `huggingface-cli login`) bằng token của bạn. Hoặc đặt biến môi trường `HF_TOKEN` |
| Muốn tải lại từ đầu | `python scripts/hf_models.py download --force` |
| Muốn để model ở ổ khác | Đặt `CHATBOT_INTENT_CHECKPOINT` / `CHATBOT_NER_CHECKPOINT` (đường dẫn tuyệt đối) trong `.env` của `DOANTOTNGHIEP/`. Compose sẽ mount từ đó |
| Mạng chậm, tải từ Việt Nam bị nghẽn | Thử `HF_HUB_ENABLE_HF_TRANSFER=1` (cần `pip install hf_transfer`), hoặc xin chủ model file zip |

---

## B. Dành cho chủ model: phát hành model mới

### Thiết lập lần đầu

1. Tạo tài khoản tại https://huggingface.co.
2. Vào **Settings → Access Tokens**, tạo token có quyền **Write**.
3. Đăng nhập trên máy:
   ```bash
   pip install -U huggingface_hub
   hf auth login            # bản cũ: huggingface-cli login
   ```
4. Sửa `scripts/models.conf`, thay `CHANGE_ME` bằng username HF (hoặc tên organization):
   ```
   HF_INTENT_REPO=<username>/webtro-phobert-intent
   HF_NER_REPO=<username>/webtro-phobert-ner
   ```

### Mỗi lần upload model (lần đầu hoặc sau khi train lại)

Copy hoặc train model mới vào đúng 2 thư mục ở bảng trên, rồi chạy:

```bash
python scripts/hf_models.py upload               # repo public
python scripts/hf_models.py upload --private     # hoặc: tạo repo private (chỉ có tác dụng ở lần tạo đầu tiên)
python scripts/hf_models.py upload --only ner -m "NER v2: thêm nhãn tiện ích"   # chỉ upload 1 model
```

Script sẽ:
- tự tạo repo nếu chưa có;
- upload các file cần thiết (bỏ `training_args.bin`);
- ghi hash commit mới vào `HF_*_REVISION` trong `scripts/models.conf`.

Sau đó **commit và push `models.conf`** lên GitHub. Đây mới là bước "phát hành" model cho team:

```bash
git add scripts/models.conf
git commit -m "chore(chatbot): cập nhật model PhoBERT"
git push
```

Model upload lên HF mà chưa push `models.conf` thì team vẫn dùng bản cũ. Đây là chủ ý: nhờ vậy
code và model trên mỗi commit luôn khớp nhau, và checkout commit cũ thì tải lại được đúng model cũ.

### Public hay private?

- **Public** (khuyến nghị cho đồ án): ai cũng tải được, dev và giảng viên không cần tài khoản.
  Repo chỉ chứa trọng số model, không chứa dữ liệu train (`ml/data/` vẫn được gitignore và không upload).
- **Private**: mỗi người tải phải có tài khoản HF, được thêm vào repo hoặc organization, và phải đăng nhập.

---

## C. Cách hoạt động (tham khảo)

```
scripts/models.conf  ──(repo + hash)──►  hf_models.py download  ──►  ml/cmp-runs/*/model/
     (trong git)                          (Hugging Face Hub)          (gitignore, ~1GB)
                                                                            │ bind mount (read-only)
                                                                            ▼
                                                              container chatbot-nlu
                                                              /app/ml/cmp-runs/*/model
```

- Đường dẫn được cố định ở 3 nơi và phải khớp nhau: `scripts/models.conf` (`HF_*_DIR`),
  `DOANTOTNGHIEP/docker-compose.yml` (volume của `chatbot-nlu`), `nlu-service/app.py` (`NLU_INTENT_MODEL`/`NLU_NER_MODEL`).
- Mỗi thư mục model có thêm file `.hf_revision` ghi hash đã tải. Lệnh `status` dựa vào file này.
- Hugging Face tự tạo thư mục `.cache/` trong thư mục model. Thư mục này vô hại và cũng nằm trong vùng gitignore.
