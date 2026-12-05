# Train lại định kỳ module dự đoán giá thuê

Task Windows chạy mỗi 7 ngày và tự thực hiện toàn bộ pipeline, không cần thao tác thủ công:

1. Gọi API nội bộ của `backend_webtro` để lấy snapshot các tin đang hoạt động trên website.
2. Crawl dữ liệu mới từ `phongtro123.com` và `mogi.vn`, sau đó enrich chi tiết.
3. Gộp, làm sạch và tạo lại các feature frecency/market cùng mật độ dân số.
4. Train so sánh Ridge, Random Forest, LightGBM; model phục vụ website phải là LightGBM thắng cuộc.
5. Chỉ promote model khi vượt quality gate; nếu lỗi hoặc chất lượng giảm thì rollback model và processed data cũ.
6. Gọi `rental-api /reload` để FastAPI dùng model mới ngay, không cần build lại image.

## Thành phần

- `backend_webtro GET /api/internal/ai/training-listings`: xuất dữ liệu không chứa PII, phân trang và được bảo vệ bằng token.
- `ai_rental/crawlers/crawl_webtro.py`: lấy toàn bộ các trang và ghi atomically vào `data/raw/webtro_internal.jsonl`.
- `ai_rental/automation/retrain_weekly.py`: điều phối crawl, train, kiểm định, rollback và reload.
- `ai_rental/automation/install_weekly_retrain_task.ps1`: đăng ký Windows Task Scheduler.
- `ai_rental/logs/retrain_*.log`: log chi tiết.
- `ai_rental/models/hanoi_all/retrain_runs.jsonl`: lịch sử kết quả từng lần chạy.

Chỉ các tin `ACTIVE`, đã publish, chưa hết hạn, có giá/diện tích hợp lệ và không thuộc tài khoản demo `@webtro.local` mới được xuất. Các loại phòng chưa có taxonomy tương ứng trong model sẽ bị crawler bỏ qua thay vì ánh xạ sai.

## Cấu hình

Các biến sau nằm trong `.env` ở root dự án và được cả Docker Compose lẫn task retrain dùng:

```dotenv
AI_TRAINING_EXPORT_TOKEN=<secret dùng chung, không commit>
WEBTRO_BACKEND_URL=http://localhost:8080
RENTAL_API_RELOAD_URL=http://localhost:8002/reload
RETRAIN_MIN_TEMPORAL_R2=0.45
RETRAIN_MAX_R2_DROP=0.03
RETRAIN_MAX_ERROR_INCREASE_RATIO=1.05
RETRAIN_MIN_SAMPLES=500
RETRAIN_MIN_SAMPLE_RATIO=0.90
```

`AI_TRAINING_EXPORT_TOKEN` được backend kiểm tra ở header `X-AI-Export-Token`; FastAPI kiểm tra cùng secret ở header `X-AI-Reload-Token`. Endpoint export không được dựa vào việc public route để cấp quyền.

## Chạy thủ công

Từ thư mục `ai_rental`:

```powershell
python automation/retrain_weekly.py --max-pages 20 --mogi-max-details 450 --workers 6
```

Train lại bằng raw data hiện có, không gọi bất kỳ crawler nào:

```powershell
python automation/retrain_weekly.py --skip-crawl --skip-enrich
```

Các tùy chọn hữu ích:

- `--skip-webtro`: vẫn crawl nguồn ngoài nhưng không export website hiện tại.
- `--skip-reload`: kiểm thử pipeline mà không hot-reload API.
- `--webtro-page-size 500`: thay kích thước trang export, tối đa backend cho phép là 1000.

## Cài lịch mỗi 7 ngày

```powershell
powershell -ExecutionPolicy Bypass -File automation/install_weekly_retrain_task.ps1
```

Nếu dùng virtual environment:

```powershell
powershell -ExecutionPolicy Bypass -File automation/install_weekly_retrain_task.ps1 -PythonExe ".\.venv\Scripts\python.exe"
```

Mặc định task chạy 02:00 Chủ nhật hằng tuần và có `StartWhenAvailable`, nên nếu máy tắt đúng giờ thì task chạy bù khi máy hoạt động trở lại. Có thể đổi lịch:

```powershell
powershell -ExecutionPolicy Bypass -File automation/install_weekly_retrain_task.ps1 -DayOfWeek Monday -AtHour 1
```

## Cơ chế chống degrade

Trước preprocess, pipeline sao lưu model đang phục vụ và toàn bộ processed artifacts. Candidate bị từ chối nếu không phải LightGBM, thiếu metrics, thiếu mẫu, temporal R² thấp hoặc R²/MAE/RMSE giảm quá ngưỡng so với incumbent. Artifact `model.joblib` cũng phải load được và có hàm `predict()`.

Nếu bị từ chối, snapshot cũ được phục hồi và API không reload. Nếu crawl website lỗi giữa chừng, file `webtro_internal.jsonl` cũ được giữ nguyên. Điều này tránh một lần mất mạng, backend tạm dừng hoặc dữ liệu bất thường làm degrade website.
