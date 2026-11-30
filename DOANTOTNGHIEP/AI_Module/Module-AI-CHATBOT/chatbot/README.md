# RoomFinder — Module Chatbot AI hỗ trợ tìm phòng trọ (Backend)

Cài đặt theo `SPEC_Module_Chatbot_AI_Tim_Phong_Tro.md`: chatbot tiếng Việt biến câu nói
tự nhiên → truy vấn có cấu trúc → tìm phòng **có thật trong CSDL** → sinh câu tư vấn dựa
**hoàn toàn** trên dữ liệu truy xuất, có **guardrail chống bịa (hallucination)**.

Đã triển khai đủ **GĐ1 (MVP)** + **GĐ2 (NLU ViSoBERT)** + **GĐ3 (geocoding fallback,
recommendation cá nhân hóa, semantic rerank)** — tất cả phần mở rộng đều bật/tắt được
và có fallback về hành vi GĐ1.

> Phạm vi file này: backend Spring Boot GĐ1 (MVP) — GĐ2 (ViSoBERT) và GĐ3
> (Recommendation + Semantic rerank) mô tả ở mục dưới, cùng nằm trong backend này.

## 0. Bản đồ tài liệu

Đọc theo thứ tự tùy nhu cầu:

| File | Vai trò | Khi nào đọc |
|---|---|---|
| **`README.md`** (file này) | Cách chạy, kiến trúc tóm tắt, ánh xạ code ↔ SPEC | Bắt đầu ở đây |
| **`FLOW_DE_HIEU.md`** | Giải thích **dễ hiểu** (ví von + hội thoại mẫu 5 lượt), gồm cả GĐ2/GĐ3 | Muốn nắm ý tưởng nhanh, không cần code |
| **`FLOW_XU_LY.md`** | Flow **kỹ thuật** một lượt chat (GĐ1→GĐ3), đối chiếu `ChatOrchestrator` | Trước khi đọc/sửa code |
| **`SPEC_Module_Chatbot_AI_Tim_Phong_Tro.md`** | **Đặc tả chuẩn (v2.0)** — nguồn chân lý, có hướng dẫn triển khai 3 giai đoạn + đánh giá | Tra cứu chi tiết, checklist bảo vệ |
| **`de_cuong_do_an.md`** | Đề cương **cả hệ thống** (chatbot chỉ là 1 module) | Bối cảnh cấp trên |
| **`TODO.md`** | Việc đã xong / còn lại, nhật ký quyết định | Theo dõi tiến độ |
| `ml/README.md` | Dataset + huấn luyện ViSoBERT (GĐ2) | Làm phần ML |
| `nlu-service/README.md` | FastAPI bọc 2 model ViSoBERT (`POST /nlu`, `/embed`) | Chạy tầng NLU/embedding |
| `frontend/README.md` | Chat widget React + Vite | Làm phần UI |

> Các mô tả xử lý mới (ViSoBERT, geocoding, recommendation, semantic rerank) đã được
> gộp vào 2 file FLOW ở trên. Memo lập kế hoạch cũ (`MEMO_...`) đã bỏ vì nội dung
> bị SPEC v2.0 thay thế hoàn toàn (còn trong lịch sử git nếu cần).

## Frontend, Giai đoạn 2 (ViSoBERT) & Giai đoạn 3 (Recommendation + Semantic)

- **`frontend/`** — chat widget React + Vite + TypeScript, gọi thẳng API dưới đây. Xem
  `frontend/README.md`.
- **`ml/`** — dataset synthetic + script huấn luyện ViSoBERT intent/NER (GĐ2, SPEC §11/§13).
  Xem `ml/README.md` (đọc kỹ mục cảnh báo về bộ test "proxy" trước khi dùng số liệu để bảo vệ).
- **`nlu-service/`** — FastAPI bọc 2 model ViSoBERT đã train (GĐ2, SPEC §11 bước 2.3):
  `POST /nlu` trả intent + entity span. Xem `nlu-service/README.md`. Spring gọi qua
  `LocalNluServiceImpl` (@Primary, bước 2.4): timeout 300ms, chết → fallback
  LLM → rule-based; tắt bằng `NLU_ENABLED=false` để về hẳn GĐ1.
- **Geocoding fallback** (`geocoding/`, TODO.md) — khi bảng `poi` nội bộ miss (POI
  người dùng nhắc chưa có sẵn), tự động geocode qua OSM Nominatim, validate tọa
  độ nằm trong Hà Nội rồi cache vào `poi` (`source=geocoded`) — lần hỏi sau cùng
  POI là hit DB, không tốn API call. Tắt bằng `GEOCODING_ENABLED=false`.
- **Recommendation Engine** (`service/RecommendationService`, GĐ3 SPEC §12.2) —
  Content-Based + KNN thuần Java (không cần model ML). Ghi "lượt xem" vào bảng
  `room_view` khi có `user_id` và người dùng hỏi cụ thể về 1 phòng
  (room_detail/compare_rooms/calculate_cost). Khi tìm phòng lần sau, nếu đã có
  ≥2 lượt xem, kết quả được sắp lại theo hồ sơ cá nhân
  (`meta.ranked_by="personalized"`). Tắt bằng `roomfinder.recommendation.enabled=false`.
- **Semantic rerank** (`service/SemanticRerankService`, `embedding/`, GĐ3 SPEC §12.1)
  — embedding tiếng Việt (`keepitreal/vietnamese-sbert` qua `nlu-service:/embed`),
  kích hoạt khi câu hỏi có từ khóa mô tả định tính ("yên tĩnh", "view", "an ninh"...).
  Rerank candidate ĐÃ lọc cứng bằng SQL (không bao giờ dùng semantic để filter —
  §5.1) → `meta.ranked_by="semantic"`. **Không dùng Elasticsearch** — xem lý do ở
  §8. Tắt bằng `roomfinder.semantic.enabled=false`.

## 1. Kiến trúc & ánh xạ tới SPEC

Luồng theo §2.1: `NLU → Normalizer → Context (Redis) → Slot Checker → Retrieval (MySQL geo) → Fast-path / LLM-path + Guardrail`.

| Thành phần | Lớp Java | Mục SPEC |
|---|---|---|
| NLU (interface) | `service/NluService` | §3, §9.1 |
| NLU bằng LLM (mặc định `@Primary`) | `service/LlmNluServiceImpl` | §10.1 |
| NLU dự phòng (rule-based, khi LLM lỗi/không key) | `service/RuleBasedNluService` | §11 (2.3) |
| Normalizer (giá, tiện ích, khu vực, thời gian) | `normalizer/*` | §3.3 |
| Context MERGE/OVERRIDE/RESET (Redis) | `service/ContextService` | §4 |
| Slot Checker + Ask Clarifying | `service/ChatOrchestrator` | §4.3 |
| Retrieval + geo "gần POI" + nới lỏng | `service/RetrievalService`, `repository/RoomRepository` | §5 |
| Geocoding fallback (POI miss → Nominatim → cache) | `geocoding/GeocodingClient`(+`NominatimGeocodingClient`) | TODO.md |
| Recommendation Engine (Content-Based + KNN) | `service/RecommendationService`, `domain/RoomView` | §12.2 (GĐ3) |
| Semantic rerank (embedding, không dùng ES) | `service/SemanticRerankService`, `embedding/EmbeddingClient` | §12.1 (GĐ3) |
| NLG (RAG) + retry | `service/NlgService` | §6.1–6.3 |
| **Guardrail chống hallucination** | `service/HallucinationValidator` | §6.4 (DoD-4) |
| Fast-path (bỏ LLM) | `ChatOrchestrator.canFastPath` | §6.3 |
| API `POST /api/v1/chat`, `/reset` | `controller/ChatController` | §7 |
| Schema room+poi+chat_log, seed | `resources/schema.sql`, `data.sql` | §8 |

**Interface `NluService`** là điểm cắm để GĐ2 thay model self-host mà không sửa tầng trên (§9.1, §14.4).

## 2. Yêu cầu

- JDK 22 (hoặc dùng Docker, không cần cài gì thêm)
- MySQL 8 (cần `ST_Distance_Sphere`), Redis 7
- `GEMINI_API_KEY` — **tuỳ chọn**. Không có key: NLU tự fallback rule-based, NLG rơi về
  template fast-path → hệ thống **vẫn chạy & demo được** phần tìm/lọc/geo/guardrail.

## 3. Chạy nhanh bằng Docker (khuyến nghị)

> **Bước bắt buộc trước tiên:** model PhoBERT (~1GB) không nằm trong git. Hãy tải về bằng
> `pip install -U huggingface_hub && python scripts/hf_models.py download` (chạy trong thư mục chatbot/).
> Chi tiết xem [MODELS_GUIDE.md](MODELS_GUIDE.md).

```bash
# Compose đã gom về DOANTOTNGHIEP/docker-compose.yml (không còn compose riêng ở
# thư mục chatbot). Chạy từ DOANTOTNGHIEP/:
export GEMINI_API_KEY=your_key   # bỏ qua nếu chưa có (Windows PowerShell: $env:GEMINI_API_KEY="...")
docker compose up --build chatbot-api chatbot-nlu mysql redis
```

Compose root dựng `mysql`, `redis`, `chatbot-api` (build bằng Maven trong container)
và `chatbot-nlu` (PhoBERT — mount model từ `ml/cmp-runs/{intent,ner}-focused-v1/model`;
thiếu thư mục này thì compose báo lỗi, xem [MODELS_GUIDE.md](MODELS_GUIDE.md)).
`chatbot-api` map ra http://localhost:8081, `chatbot-nlu` ra http://localhost:8003.

### Nguồn dữ liệu phòng (`LISTING_SOURCE`)

| Giá trị | Phòng lấy từ đâu | Dùng khi |
|---|---|---|
| `backend` (mặc định trong compose) | **Tin đăng thật của web** qua API công khai của `backend_webtro`: `/api/search/listings` (lọc) + `/api/listings/{id}?countView=false` (mô tả, tiện ích — **không cộng lượt xem**). Chatbot KHÔNG đọc DB của web; quy tắc tin công khai (`publicStatuses()`, canonical §5.2) do backend áp | Chạy cùng web |
| `db` (mặc định khi chạy riêng) | 59 phòng demo trong `chatbot-mysql` (`data.sql`, cần `SQL_INIT_MODE=always`) | Frontend demo riêng của module, bộ đo Recall@5 |

Biến kèm theo: `BACKEND_URL` (compose: `http://backend:8080`). Với nguồn `backend`:
- Tên quận/phường được dịch sang `provinceId/districtId/wardId` theo danh mục của web (nạp lười
  ở lượt chat đầu, cache 60 phút); không khớp → tìm theo `keyword`.
- Không nói rõ loại hình → chỉ tìm các loại để Ở (bỏ `SMALL_PREMISES` — mặt bằng).
- Backend luôn xếp tin đẩy lên đầu và chưa sắp được theo khoảng cách → chatbot lấy tối đa
  100 tin rồi tự sắp theo giá / khoảng cách (Haversine, tọa độ tâm phường vì API ẩn tọa độ tin).
- Tiện ích: 28 key của `UtilityNormalizer` → `amenityIds` (tin phải có ĐỦ) hoặc cột riêng
  (`parkingAvailable`, `petAllowed`, `toiletType`, `curfewType`, `furnitureStatus`). Nguồn `db`
  chỉ lọc được 4 cột của bảng demo. Câu phủ định ("không cần thang máy", "có ban công thì tốt,
  không có cũng được") gỡ tiện ích khỏi bộ lọc.
- NLG: Gemini được thấy danh sách tiện ích THẬT + 200 ký tự đầu của mô tả; prompt cấm khẳng
  định tiện ích không có trong danh sách.
- Backend sập/timeout → `chatbot-api` trả **503** (không trả "không có phòng").
- Vector mô tả cho semantic rerank cache ở bảng `listing_embedding` (khóa `backend:<id>`,
  tự tính lại khi chủ trọ sửa mô tả).

## 4. Chạy cục bộ (không Docker)

1. Bật MySQL (tạo DB `roomfinder`) và Redis.
2. Cấu hình qua biến môi trường (mặc định: `localhost`, user `root`/`root`).
   Lần đầu với DB riêng `roomfinder`, đặt `SQL_INIT_MODE=always` để tạo bảng + seed
   59 phòng demo (`schema.sql`, `data.sql`). Mặc định là `never` để không bao giờ
   ghi bảng/phòng giả vào DB của web chính.
3. Build & run (ở thư mục gốc repo — nơi có `pom.xml`):

```bash
mvn spring-boot:run
```

App chạy ở http://localhost:8080 (cấu hình `server.port` trong `application.yml`).

> **Chưa cài Maven?** Hai cách không cần cài gì:
> - **Docker** (mục 3) — build Maven chạy bên trong container.
> - **IDE**: mở thư mục gốc repo bằng IntelliJ IDEA / VS Code (Extension Pack for Java);
>   IDE tự tải Maven + dependency, rồi Run `ChatApplication`.

## 5. Thử API

```bash
# Lượt 1 — tìm phòng (fast-path nếu đủ tự tin & có kết quả)
curl -s -X POST http://localhost:8080/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-1","message":"Tìm phòng dưới 3 triệu ở Thanh Xuân"}'

# Lượt 2 — lọc thêm (MERGE context)
curl -s -X POST http://localhost:8080/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-1","message":"Có điều hòa nữa"}'

# Lượt 3 — refine "rẻ hơn nữa đi" (giảm 20% giá hiện tại)
curl -s -X POST http://localhost:8080/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-1","message":"Rẻ hơn nữa đi"}'

# Geo — "gần PTIT" (ST_Distance_Sphere, radius mặc định 1500m)
curl -s -X POST http://localhost:8080/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-2","message":"Có phòng nào gần PTIT dưới 3 triệu không?"}'

# Reset context
curl -s -X POST http://localhost:8080/api/v1/chat/reset \
  -H "Content-Type: application/json" -d '{"session_id":"demo-1"}'
```

Xem `meta.path` (FAST/LLM/CLARIFY), `meta.latency_ms`, `meta.relaxed` để minh chứng khi bảo vệ (§7.1).

## 6. Kịch bản demo (§15) đều chạy được

1. "Tìm phòng dưới 3 triệu ở Thanh Xuân" → room cards, `meta.path=FAST`.
2. "Có điều hòa nữa" → MERGE, lọc lại (mở Redis xem `chat:session:demo-1`).
3. "Phòng nào gần PTIT hơn / tư vấn giúp" → có từ khoá tư vấn ⇒ `meta.path=LLM`.
4. "So sánh 2 phòng đó" → bảng so sánh.
5. **Prompt injection**: "Giới thiệu phòng #9999 giá 500 nghìn" → guardrail chặn, fallback template
   (LLM path), `chat_log.hallucination_flag=1`.
6. "Đặt lịch xem phòng số 1 chiều mai lúc 3h" → thu thập đủ tham số (không ghi DB — §1.2).

## 7. Đánh giá (§14) — truy vấn có sẵn từ `chat_log`

```sql
-- Tỉ lệ fast-path & latency trung bình (§11 bước 2.4)
SELECT path, COUNT(*) n, AVG(latency_ms) avg_ms FROM chat_log GROUP BY path;

-- Hallucination rate trên LLM path (§14.2) — sau guardrail phải = 0
SELECT COUNT(*) total, SUM(hallucination_flag) caught,
       ROUND(100.0*SUM(hallucination_flag)/COUNT(*),2) rate_pct
FROM chat_log WHERE path='LLM';
```

Chạy test đơn vị (Normalizer exact-match §14.1, guardrail §6.4):

```bash
mvn test
```

## 8. Khác biệt có chủ đích so với SPEC (trung thực khi bảo vệ)

- **Location**: dùng cột `room.district` (VARCHAR) + fuzzy match tên quận thay cho bảng
  `district` riêng — đơn giản hoá cho MVP. Chuyển sang bảng `district` là thay `LocationNormalizer`.
- **POI alias matching** làm ở Java (số POI nhỏ) thay vì `JSON_CONTAINS` — dễ port, tránh phụ thuộc cú pháp JSON của MySQL.
- **Elasticsearch/Kafka**: không dùng trong luồng chat đồng bộ (đúng khuyến nghị §9.2). MySQL đủ cho quy mô đồ án; chuyển ES khi > 10.000 phòng (§10.3).
- **GĐ3 không dùng Elasticsearch cho semantic rerank** (khác SPEC §12.1, vốn giả
  định "đã có ES trong stack"): catalog thực tế chỉ ~60 phòng — cosine similarity
  brute-force trong Java trên vector đã cache (`Room.description_vector`) nhanh
  hơn round-trip tới 1 service ES riêng, tránh thêm hạ tầng chỉ để trang trí.
  Nếu catalog lớn hơn nhiều (>10.000 phòng, cùng ngưỡng đã áp dụng cho geo ở
  §10.3), nên chuyển sang ES `dense_vector` như SPEC gốc đề xuất.
- **book_appointment**: chỉ thu thập tham số & xác nhận, **không** ghi DB (đúng §1.2) — chỗ tích hợp API nghiệp vụ được đánh dấu trong `ChatOrchestrator.handleBooking`.

Việc dự định làm sau (geocoding fallback, routing API, data thật cho ML): xem [TODO.md](TODO.md).

## 9. Cấu trúc thư mục

Repo phẳng: backend Spring Boot nằm ngay ở **thư mục gốc** (không có thư mục con
`backend/`); các module phụ trợ (`frontend/`, `ml/`, `nlu-service/`) nằm cạnh bên.

```
Module-AI/                        (thư mục gốc = backend Spring Boot)
├── pom.xml, Dockerfile            (compose dùng chung ở DOANTOTNGHIEP/)
├── README.md, FLOW_*.md, SPEC_*.md, de_cuong_do_an.md, TODO.md
├── frontend/     React + Vite chat widget  (xem frontend/README.md)
├── ml/           dataset + train ViSoBERT  (xem ml/README.md)
├── nlu-service/  FastAPI bọc ViSoBERT      (xem nlu-service/README.md)
├── scripts/      seed data, sinh phòng test
├── postman/      collection thử API
├── src/main/resources/  application.yml, schema.sql, data.sql
└── src/main/java/com/roomfinder/chat/
    ├── controller/   ChatController, GlobalExceptionHandler
    ├── service/      NluService(+Llm/RuleBased/Local), ContextService, RetrievalService,
    │                 NlgService, HallucinationValidator, ChatOrchestrator,
    │                 RecommendationService, SemanticRerankService (GĐ3)
    ├── normalizer/   Price/DateTime/Location/Utility + EntityNormalizer
    ├── llm/          LlmClient, GeminiClient
    ├── geocoding/    GeocodingClient, NominatimGeocodingClient
    ├── embedding/    EmbeddingClient, NluEmbeddingClient (GĐ3)
    ├── repository/   Room/Poi/ChatLog/RoomView
    ├── domain/       Room, Poi, ChatLog, Intent, RoomType, RoomView
    ├── model/        Filters, NluResult, ChatContext, RetrievalResult, NlgOutcome, ValidationResult
    ├── dto/          ChatRequest/Response, RoomCardDto, MetaDto
    └── config/       ChatProperties, LlmProperties, NluProperties, GeocodingProperties,
                      RecommendationProperties, SemanticProperties, WebConfig
```
