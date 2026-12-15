# Giải thích cấu trúc source code

Tài liệu giải thích ý nghĩa từng thư mục/package của ba phần:

| Phần | Vai trò | Công nghệ chính |
|---|---|---|
| [backend_webtro](../backend_webtro) | API, xử lý nghiệp vụ, đọc/ghi database | Java 21, Spring Boot 3.3.5 |
| [frontend_webtro](../frontend_webtro) | Giao diện web người dùng nhìn thấy | React 18, Vite, MUI 5 |
| [AI_Rental_Price_Predictor](../AI_Module/AI_Rental_Price_Predictor) | Thu thập dữ liệu, train model, API dự đoán giá thuê | Python, FastAPI, LightGBM |

> **Nguồn thông tin:** nội dung lấy từ code, chú thích trong code và file cấu hình của repo. Với các lớp backend, mô tả dựa trên khai báo lớp và Javadoc; những luồng chính ở mục 1 được đối chiếu thêm với phần thân hàm. Chỗ nào tài liệu/chú thích cũ không khớp code thì được ghi ở [mục 5](#5-những-chỗ-dễ-gây-nhầm).

**Mục lục**

1. [Ba phần nối với nhau thế nào](#1-ba-phần-nối-với-nhau-thế-nào)
2. [backend_webtro](#2-backend_webtro)
3. [frontend_webtro](#3-frontend_webtro)
4. [AI_Rental_Price_Predictor](#4-ai_rental_price_predictor)
5. [Những chỗ dễ gây nhầm](#5-những-chỗ-dễ-gây-nhầm)
6. [Muốn sửa gì thì mở đâu](#6-muốn-sửa-gì-thì-mở-đâu)

---

## 1. Ba phần nối với nhau thế nào

```
Trình duyệt
   │
   ▼
frontend (Nginx, cổng 80) ── /api/, /ws/ ──► backend (Spring Boot, cổng 8080)
                                                │
                                                ├─► MySQL        dữ liệu nghiệp vụ
                                                ├─► Redis        cache, giới hạn tần suất, token đã đăng xuất
                                                ├─► MailHog      hộp thư giả lập khi phát triển
                                                ├─► rental-api   dự đoán giá (AI_Rental_Price_Predictor)
                                                ├─► recommendation-api   gợi ý tin
                                                └─► chatbot-api  chatbot
```

Các service trên được khai báo trong [docker-compose.yml](../docker-compose.yml). `recommendation-api` và `chatbot-api` nằm ở thư mục khác trong `AI_Module`, ngoài phạm vi tài liệu này.

**Ví dụ: chủ trọ bấm xem giá gợi ý khi đăng tin**

1. `ListingWizard.jsx` gọi `aiApi.predictPrice`, tức `POST /api/ai/price-prediction`.
2. Backend: `AiPriceController` → `PriceEstimationServiceImpl` → `RentalApiLightgbmPriceEstimator`.
3. `RentalApiLightgbmPriceEstimator` gửi `POST /predict` sang `rental-api`.
4. `serve_api.py` kiểm tra đầu vào, `predict_core.py` chạy model và trả giá (đơn vị triệu đồng).
5. Backend đổi sang VND, lưu vào `prediction_histories` rồi trả về frontend. Nếu giá lệch nhiều so với dự đoán thì tin chỉ bị **gắn cờ**, không bị chặn đăng.

**Chiều ngược lại:** khi train lại, module AI gọi `GET /api/internal/ai/training-listings` của backend để lấy tin thật trên web làm dữ liệu.

---

## 2. backend_webtro

### 2.1. Thư mục gốc

| File / thư mục | Ý nghĩa |
|---|---|
| `pom.xml` | Khai báo thư viện và cách build (Maven) |
| `Dockerfile` | Build file jar rồi chạy bằng Java 21 |
| `compile-check.sh` | Biên dịch (hoặc chạy test) trong Docker, không cần cài Java |
| `flyway-check.sh` | Chạy thử toàn bộ migration trên một database tạm |
| `run-tenant-it.sh` | Chạy integration test luồng người thuê |
| `src/main/java` | Code chính |
| `src/main/resources` | Cấu hình, script database, mẫu email |
| `src/test/java` | Code kiểm thử |

### 2.2. Tổng quan package `com.webtro`

Backend là **một ứng dụng duy nhất, chia thành nhiều module nghiệp vụ** (modular monolith). Có thể hình dung thành hai nhóm: *đồ dùng chung* và *các phòng ban nghiệp vụ* (`modules`).

```
com.webtro
├── WebtroApplication.java   điểm khởi động ứng dụng
├── modules/       12 module nghiệp vụ        ← phần lớn code nằm ở đây
├── common/        lớp dùng chung, enum, event, gửi mail
├── config/        cấu hình Spring và dữ liệu khởi tạo
├── constant/      hằng số, mã lỗi, mã vai trò
├── exception/     các loại lỗi và nơi xử lý lỗi tập trung
├── interceptor/   chặn request để gắn mã truy vết
├── scheduler/     công việc chạy định kỳ
├── security/      đăng nhập, JWT, giới hạn tần suất
├── storage/       lưu và trả ảnh
├── util/          hàm tiện ích
└── validator/     annotation kiểm tra dữ liệu đầu vào
```

### 2.3. Một request đi qua các lớp nào

```
HTTP request
  → controller    nhận request, kiểm tra quyền (@PreAuthorize), gọi service
  → service       xử lý nghiệp vụ
  → repository    đọc/ghi database
  → entity        đối tượng ứng với một bảng
  ← mapper        chuyển entity thành DTO
  ← dto/response  dữ liệu trả về, bọc trong ApiResponse
```

### 2.4. Các thư mục con trong một module

Mỗi module chỉ có những thư mục nó cần, không phải module nào cũng đủ.

| Thư mục | Ý nghĩa |
|---|---|
| `controller` | Khai báo đường dẫn API |
| `dto/request` | Dữ liệu client gửi lên |
| `dto/response` | Dữ liệu trả về client |
| `service` | Interface: module làm được những việc gì |
| `service/impl` | Phần cài đặt thật của interface trên |
| `repository` | Truy vấn database (Spring Data JPA) |
| `entity` | Lớp Java ứng với bảng trong database |
| `mapper` | Chuyển entity ↔ DTO, viết tay |
| `specification` | Ghép điều kiện lọc động (ví dụ lọc theo giá, quận) |
| `listener` | Chạy khi có sự kiện do nơi khác phát ra |
| `spi` | "Ổ cắm": interface module này **cần** module khác cung cấp |
| `adapter` | "Phích cắm": lớp cung cấp `spi` cho module khác |

**Ví dụ về `spi` và `adapter`:** module `payment` cần bật trạng thái đẩy tin, nhưng tin thuộc module `listing`. `payment/spi/ListingPromotionGateway` khai báo việc cần làm; `listing/adapter/ListingPromotionGatewayAdapter` thực hiện việc đó.

**Ví dụ về `event` và `listener`:** khi tin được duyệt, module `admin` phát `ListingApprovedEvent`; `user/listener/FollowListener` nghe thấy và báo cho người đang theo dõi chủ trọ.

Thư mục chỉ có ở một module: `ai/engine`, `interaction/websocket`, `listing/statemachine`, `payment/gateway` (giải thích bên dưới).

### 2.5. 12 module nghiệp vụ

| Module | Phụ trách | Đường dẫn API chính |
|---|---|---|
| `auth` | Đăng ký, đăng nhập, làm mới token, đăng xuất, quên/đổi mật khẩu, xác thực email và số điện thoại | `/api/auth` |
| `user` | Hồ sơ cá nhân, hồ sơ chủ trọ, theo dõi chủ trọ, trang tổng quan chủ trọ | `/api/users`, `/api/landlord/dashboard` |
| `catalog` | Danh mục loại tin, tỉnh/quận/phường, tiện ích | `/api/categories`, `/api/provinces`, `/api/amenities`, `/api/admin/...` |
| `listing` | Tin đăng, ảnh của tin, phòng của chủ trọ, xuất dữ liệu cho AI | `/api/listings`, `/api/landlord/rental-units`, `/api/internal/ai` |
| `search` | Tìm kiếm, lọc, sắp xếp tin; tin liên quan | `/api/search/listings`, `/api/listings/{id}/related` |
| `interaction` | Lưu tin, bình luận, đánh giá, chat, lịch sử xem và tìm kiếm | `/api/favorites`, `/api/conversations`, `/api/reviews`, `/api/history` |
| `rental` | Yêu cầu thuê: gửi, duyệt/từ chối, xác nhận thuê, trả phòng | `/api/rental-requests`, `/api/landlord/rental-requests` |
| `payment` | Gói đẩy tin, mã giảm giá, giao dịch | `/api/payments`, `/api/promotion-packages`, `/api/coupons` |
| `notification` | Thông báo trong web và email, cài đặt nhận thông báo | `/api/notifications` |
| `moderation` | Báo cáo vi phạm, cảnh báo, từ khóa cấm | `/api/reports`, `/api/admin/reports`, `/api/admin/banned-keywords` |
| `ai` | Dự đoán giá, gợi ý tin, chatbot | `/api/ai`, `/api/listings/suggested` |
| `admin` | Quản trị người dùng, duyệt tin, thống kê, cấu hình hệ thống, nhật ký kiểm toán | `/api/admin` |

Ba điểm đáng chú ý:

- `auth` và `search` **không có entity riêng**: `auth` dùng bảng của `user`, `search` dùng bảng của `listing`.
- **Phòng khác tin đăng.** Phòng (`RentalUnit`) là căn phòng thật; tin đăng (`Listing`) là bài quảng cáo phòng đó. Đánh giá gắn vào phòng, nên đóng tin rồi đăng lại không mất đánh giá.
- API quản trị không nằm hết trong `admin`. Ví dụ duyệt bình luận ở `interaction`, quản lý gói ở `payment`, quản lý danh mục ở `catalog`.

#### Các thư mục đặc thù

**`listing/statemachine`**: quy định tin được chuyển từ trạng thái nào sang trạng thái nào. Ví dụ `APPROVE` chỉ áp dụng cho tin `PENDING` và đưa tin sang `ACTIVE`. Chuyển sai thì báo lỗi.

```
DRAFT ──gửi duyệt──► PENDING ──duyệt──► ACTIVE ──► HIDDEN / EXPIRED / CLOSED / RENTED / NEED_REVIEW / LOCKED
                        └──từ chối──► REJECTED ──gửi lại──► PENDING
```

(Sơ đồ chỉ vẽ các bước chính; danh sách đầy đủ ở [ListingStateMachine.java](../backend_webtro/src/main/java/com/webtro/modules/listing/statemachine/ListingStateMachine.java).)

**`payment/gateway`**: nơi làm việc với cổng thanh toán. `SandboxPaymentGateway` là cổng mô phỏng, `VnpayPaymentGateway` tạo link thanh toán VNPAY Sandbox. Cổng nào được dùng do biến `PAYMENT_PROVIDER` quyết định, mặc định `SANDBOX`.

**`interaction/websocket`**: chat thời gian thực tại `/ws/chat`. Gồm lớp kiểm tra token khi kết nối, lớp xử lý kết nối, và sổ ghi ai đang kết nối (lưu trong bộ nhớ).

**`ai/engine`**: phần tính toán hoặc gọi sang dịch vụ AI.

| Chức năng | Cách chạy trong code hiện tại |
|---|---|
| Dự đoán giá | `RentalApiLightgbmPriceEstimator` (được đánh dấu `@Primary`) gọi `rental-api` |
| Gợi ý tin | Trang chủ của người đã đăng nhập: thử `recommendation-api` trước. Nếu không nhận đủ kết quả thì dùng `ContentBasedRecommendationEngine` viết bằng Java |
| Chatbot | `AiChatbotClient` gọi `chatbot-api` cho câu hỏi tìm phòng; `RuleBasedChatbotEngine` xử lý câu chào, câu hỏi mẫu, nội dung nhạy cảm và toàn bộ hội thoại khi tắt chatbot AI |

### 2.6. Các package dùng chung

**`common`**

| Thành phần | Ý nghĩa |
|---|---|
| `ApiResponse`, `PageResponse` | Khuôn chung cho mọi phản hồi và cho danh sách phân trang |
| `BulkActionResponse` | Kết quả thao tác hàng loạt: mục nào được, mục nào lỗi |
| `BaseEntity` | Lớp cha của bảng tra cứu: id, ngày tạo, ngày sửa |
| `AuditableEntity` | Như trên, thêm người tạo, người sửa và cột xóa mềm `deleted_at` |
| `enums/` | 48 tập giá trị cố định, như trạng thái tin, trạng thái thanh toán |
| `event/` | 9 sự kiện các module phát cho nhau |
| `mail/` | Gửi email bất đồng bộ |

**`config`**

| Nhóm | Lớp |
|---|---|
| Bảo mật | `SecurityConfig` (API nào công khai), `CorsConfig`, `PasswordConfig` (BCrypt) |
| Redis, chạy nền | `RedisConfig`, `EvictingCacheErrorHandler`, `AsyncConfig` |
| Web, JSON, tài liệu API | `WebMvcConfig`, `JacksonConfig`, `OpenApiConfig` (Swagger), `ChatWebSocketConfig` |
| Database | `JpaAuditingConfig`: tự điền người tạo/người sửa |
| Dữ liệu ban đầu | `AdminAccountInitializer` (tài khoản admin), `DemoDataInitializer` và `DemoAreaCatalog` (dữ liệu mẫu) |
| `properties/` | Đọc nhóm `app.*` trong `application.yml` thành đối tượng Java |

**Các package còn lại**

| Package | Ý nghĩa |
|---|---|
| `constant` | `ErrorCode` (mã lỗi + HTTP status), `RoleCode` (4 vai trò), `ConfigKey` (tên cấu hình trong bảng `system_configs`), `CacheName`, `AppConstant` |
| `exception` | Các lỗi 403, 404, 409, 422, 429...; `GlobalExceptionHandler` bắt lỗi và trả về cùng một khuôn |
| `interceptor` | `RequestIdInterceptor` gắn mã `X-Trace-Id` cho mỗi request để tra log |
| `security` | Tạo và kiểm tra JWT, chặn token đã đăng xuất, giới hạn số lần gọi API |
| `storage` | `FileStorage` là interface, `LocalFileStorage` lưu ảnh trên ổ đĩa, `FileController` trả ảnh qua `/api/files` |
| `util` | Bỏ dấu tiếng Việt, tạo slug, che số điện thoại, chuẩn hóa địa chỉ, lọc HTML, xử lý tọa độ |
| `validator` | `@ValidPhone`, `@ValidPassword`, `@NoHtml` |

**`scheduler`**: bật/tắt chung bằng biến `SCHEDULER_ENABLED`. Giờ trong bảng là UTC; giờ Việt Nam = UTC + 7.

| Job | Lịch (UTC) | Việc làm |
|---|---|---|
| `PaymentReconcileJob` | Mỗi 15 phút | Chuyển giao dịch chờ quá hạn sang thất bại |
| `ListingExpiryJob` | Mỗi giờ, phút 10 | Chuyển tin quá hạn sang hết hạn |
| `PromotionExpiryJob` | Mỗi giờ, phút 15 | Kết thúc gói đẩy tin hết hạn |
| `RecommendationPrecomputeJob` | Mỗi 6 giờ | Chỉ đếm người dùng hoạt động rồi ghi log |
| `TokenCleanupJob` | 03:00 | Xóa token hết hạn |
| `DataRetentionJob` | 03:30 | Dọn log hành vi cũ |
| `NewMatchingListingNotifyJob` | 07:30 | Báo tin mới phù hợp |
| `ListingExpiryReminderJob` | 08:00 | Nhắc chủ trọ tin sắp hết hạn |
| `RatingReconcileJob` | 19:30 | Tính lại điểm đánh giá |

### 2.7. `src/main/resources`

| Đường dẫn | Ý nghĩa |
|---|---|
| `application.yml` | File cấu hình duy nhất; host, mật khẩu, khóa bí mật đọc từ biến môi trường |
| `db/migration` | 32 file SQL (`V1` → `V32`), Flyway chạy theo thứ tự số để tạo và nâng cấp database |
| `templates/mail` | 3 mẫu email: xác thực email, đặt lại mật khẩu, thông báo chung |

Nhóm migration chính: `V1` tạo bảng; `V2`–`V9` chủ yếu nạp dữ liệu ban đầu; `V10` thêm chỉ mục tìm kiếm văn bản; `V13` và `V15` đổi sang mỗi người một vai trò và bỏ bảng permission; `V21` bỏ phân tích cảm xúc; `V22` bỏ điểm uy tín; `V23` thêm yêu cầu thuê; `V29`–`V30` thêm phòng và gắn đánh giá vào phòng.

Hibernate đặt `ddl-auto: validate`: nó chỉ kiểm tra entity có khớp bảng không, không tự sửa bảng. Muốn đổi cấu trúc database thì **thêm file migration mới**.

### 2.8. `src/test/java`

| Thư mục | Ý nghĩa |
|---|---|
| `modules/`, `config/`, `util/` | Test cho từng lớp, đặt theo đúng package của code chính |
| `it/tenant/` | Integration test luồng người thuê, cần MySQL và Redis đang chạy |
| `e2e/` | Test chatbot trên hệ thống Docker đang chạy |

---

## 3. frontend_webtro

### 3.1. Thư mục gốc

| File / thư mục | Ý nghĩa |
|---|---|
| `package.json` | Thư viện và các lệnh `dev`, `build`, `preview`, `lint`, `test:unit` |
| `vite.config.js` | Cấu hình chạy/build; `@` là tên tắt của `src`; khi chạy dev thì chuyển `/api` và `/ws` sang backend |
| `index.html` | Trang HTML duy nhất, React gắn vào thẻ `root` |
| `nginx.conf` | Phục vụ web đã build và chuyển `/api/`, `/ws/` sang backend |
| `Dockerfile` | Build bằng Node 20 rồi chạy bằng Nginx |
| `.eslintrc.cjs` | Quy tắc kiểm tra code, có cấm `dangerouslySetInnerHTML` |
| `public/` | File tĩnh, hiện chỉ có `favicon.svg` |
| `src/` | Code chính |
| `test/` | Unit test cho `src/utils/adminContracts.js` |

### 3.2. Tổng quan `src`

```
src
├── main.jsx        điểm khởi động: gắn Redux, router, thông báo toast
├── ThemedApp.jsx   áp giao diện sáng/tối, khôi phục đăng nhập, mở kết nối chat
├── routes/         đường dẫn nào mở trang nào, ai được vào
├── layouts/        khung trang (header, menu, footer)
├── pages/          từng trang hoàn chỉnh
├── components/     mảnh giao diện dùng để ghép thành trang
├── api/            các hàm gọi backend
├── services/       quản lý token và kết nối chat
├── redux/          dữ liệu dùng chung nhiều trang
├── hooks/          logic React dùng lại
├── config/         biến môi trường, menu, nhãn khu quản trị
├── constants/      hằng số dùng chung
├── theme/          màu sắc, font chữ
└── utils/          hàm tiện ích
```

Luồng thường gặp:

```
routes → layouts → pages → components
                     └──→ api → axiosClient → backend
```

### 3.3. Ý nghĩa từng thư mục

#### `routes/`: điều hướng

| File | Ý nghĩa |
|---|---|
| `router.jsx` | Danh sách toàn bộ đường dẫn; mỗi trang chỉ được tải khi cần |
| `ProtectedRoute.jsx` | Chưa đăng nhập thì chuyển tới `/dang-nhap` |
| `RoleRoute.jsx` | Sai vai trò thì chuyển tới `/403` |
| `RoleHomeRoute.jsx`, `roleNavigation.js` | Chọn trang chủ theo vai trò |

Việc chặn ở frontend chỉ phục vụ điều hướng. Backend vẫn kiểm tra quyền lại.

#### `layouts/`: khung trang

- `PublicLayout`: header, footer và chatbot cho trang công khai.
- `AuthLayout`: khung cho đăng nhập, đăng ký.
- `DashboardLayout`: khung có menu bên trái cho người thuê, chủ trọ và quản trị.

#### `pages/`: các trang, chia theo khu vực

| Thư mục | Đường dẫn | Các trang |
|---|---|---|
| `public/` | `/`, `/tim-kiem`, `/tin/...`, `/chu-tro/...` | Trang chủ, tìm kiếm, chi tiết tin, hồ sơ chủ trọ, giới thiệu, điều khoản, 403, 404 |
| `auth/` | `/dang-nhap`, `/dang-ky`... | Đăng nhập, đăng ký, quên/đặt lại mật khẩu, xác thực email |
| `tenant/` | `/tai-khoan/...` | Hồ sơ, tin đã lưu, yêu cầu thuê, lịch sử xem, tin nhắn, thông báo, báo cáo, đánh giá, đang theo dõi, đổi mật khẩu |
| `landlord/` | `/quan-ly/...` | Tổng quan, tin đăng, tạo/sửa tin, thống kê tin, phòng, yêu cầu thuê, gói dịch vụ, thanh toán, hồ sơ chủ trọ |
| `admin/` | `/admin/...` | Dashboard, người dùng, chủ trọ, duyệt tin, báo cáo, bình luận, đánh giá, danh mục, khu vực, tiện ích, từ khóa cấm, gói, thanh toán, AI, thống kê, cấu hình, audit log |

Tên thư mục không hoàn toàn trùng với vai trò được vào:

- Các trang `tenant/` chỉ cần đăng nhập, riêng trang yêu cầu thuê dành cho `ROLE_TENANT`.
- Người thuê cũng vào được trang danh sách, tạo, sửa và thống kê tin trong `landlord/`.
- Kiểm duyệt viên dùng chung khu `admin/` nhưng chỉ vào được một số trang.

#### `components/`: mảnh giao diện

| Thư mục | Nội dung |
|---|---|
| `common/` | Dùng ở nhiều nơi: hộp xác nhận, chuông thông báo, nút tin nhắn, trạng thái rỗng/đang tải, nút sáng/tối |
| `layout/` | Header và footer trang công khai |
| `listing/` | Thẻ tin, lưới tin, xem ảnh, tải ảnh, form đăng tin nhiều bước (`ListingWizard`), form phòng |
| `search/` | Thanh chọn khoảng giá/diện tích, bộ lọc |
| `filter/` | Chọn tỉnh/quận/phường, chọn tiện ích |
| `interaction/` | Bình luận, sao đánh giá |
| `rental/` | Hộp thoại gửi yêu cầu thuê, đổi ngày xem phòng |
| `user/` | Hộp thoại đổi số điện thoại |
| `chatbot/` | Khung chat với chatbot |
| `dashboard/` | Tiêu đề, thẻ số liệu, biểu đồ cho khu người thuê/chủ trọ |
| `admin/` | Bảng dữ liệu, tiêu đề, biểu đồ, trình sửa cấu hình cho khu quản trị |

#### `api/`: gọi backend

Mỗi file ứng với một nhóm chức năng, ví dụ `listingApi`, `paymentApi`, `rentalApi`. Hai file nền:

- `axiosClient.js`: tự gắn access token vào request; gặp lỗi 401 thì tự làm mới token và gửi lại.
- `apiHelper.js`: lấy phần `data` trong phản hồi và đưa lỗi về một dạng thống nhất.

#### `services/`

- `tokenService.js`: lưu access token và refresh token trong `localStorage`.
- `chatSocketService.js`: giữ một kết nối WebSocket chat cho toàn ứng dụng, tự kết nối lại khi mất mạng.

#### `redux/`: dữ liệu dùng chung

| File | Lưu gì |
|---|---|
| `authSlice` | Người dùng hiện tại, trạng thái đăng nhập |
| `notificationSlice` | Số thông báo chưa đọc, thông báo gần đây |
| `chatSlice` | Số tin nhắn chưa đọc |
| `uiSlice` | Chế độ sáng/tối, menu trên mobile |
| `store` | Gộp bốn phần trên |

#### `hooks/`, `config/`, `constants/`, `theme/`, `utils/`

| File | Ý nghĩa |
|---|---|
| `hooks/useAuth` | Lấy người dùng và kiểm tra vai trò |
| `hooks/usePagedResource` | Tải danh sách có phân trang, lọc, sắp xếp |
| `hooks/useChatRealtime` | Mở/đóng kết nối chat theo phiên đăng nhập, cập nhật số chưa đọc |
| `hooks/useResponsive` | Nhận biết mobile, tablet, desktop |
| `config/env.js` | Đọc biến môi trường `VITE_*` |
| `config/menus.js` | Menu từng khu vực và lọc menu theo vai trò |
| `config/adminMeta.js` | Nhãn tiếng Việt và màu cho khu quản trị |
| `constants/index.js` | Vai trò, trạng thái tin, loại phòng, cách sắp xếp |
| `theme/theme.js` | Giao diện sáng và tối |
| `utils/format.js` | Định dạng giá, ngày, diện tích |
| `utils/toast.js` | Hiện thông báo nhanh |
| `utils/reviewValidation.js` | Kiểm tra nội dung đánh giá |
| `utils/chatSession.js` | Mã phiên chatbot của trình duyệt |
| `utils/adminContracts.js` | Dựng dữ liệu gửi đi cho một số màn hình và đường dẫn chi tiết tin |

---

## 4. AI_Rental_Price_Predictor

### 4.1. Tổng quan

```
AI_Rental_Price_Predictor
├── ai_rental/   phần chính: dữ liệu, train, API
├── ui/          trang demo bằng Streamlit, chỉ gọi API
└── docs/        lộ trình xây dựng và hướng dẫn train lại hằng tuần
```

Dữ liệu đi theo một chiều qua các thư mục của `ai_rental`:

```
crawlers ──► data/raw ──► preprocessing ──► data/processed ──► training ──► models ──► serving
thu thập     tin thô      làm sạch          dữ liệu sạch       huấn luyện   model      API dự đoán

automation: tự chạy toàn bộ chuỗi trên theo lịch
```

### 4.2. Các thư mục trong `ai_rental`

#### `crawlers/`: thu thập dữ liệu

| File | Ý nghĩa |
|---|---|
| `crawl_phongtro123.py` | Lấy tin từ phongtro123.com theo từng quận |
| `crawl_mogi.py` | Lấy tin từ mogi.vn, có tọa độ GPS |
| `crawl_webtro.py` | Lấy tin từ chính website này qua API nội bộ |
| `enrich_detail.py` | Vào trang chi tiết phongtro123 lấy thêm mô tả đầy đủ, ngày đăng, tầng |

#### `data/`: dữ liệu

| Đường dẫn | Ý nghĩa |
|---|---|
| `raw/` | Tin thô, mỗi dòng là một tin (`.jsonl`) |
| `processed/hanoi_all_clean.csv` | Dữ liệu sạch dùng để train, hiện có 5.175 tin |
| `processed/<quận>.csv` | Dữ liệu tách theo quận, chỉ tạo cho quận có từ 100 tin |
| `processed/market_stats.json` | Giá thị trường theo quận, phường, loại phòng |
| `processed/ward_centroids.json` | Tọa độ trung tâm của phường |
| `reference/hanoi_population_density_2024.csv` | Mật độ dân số theo quận |

#### `preprocessing/`: làm sạch

- `normalizers.py`: các hàm chuẩn hóa giá, diện tích, quận, phường, loại phòng, tiện ích và tính khoảng cách. API cũng dùng lại file này.
- `preprocess_all.py`: gộp mọi file thô, bỏ tin trùng, tin ngoài Hà Nội và giá bất thường, rồi tính thêm khoảng cách tới Hồ Gươm, mật độ dân số và giá khu vực.

#### `training/`: huấn luyện

| File | Ý nghĩa |
|---|---|
| `train_compare.py` | So sánh Ridge, RandomForest, LightGBM; tinh chỉnh model tốt nhất và lưu lại |
| `train_keras.py` | Train mạng nơ-ron Keras (tùy chọn) |
| `compare_phobert.py` | Thử nghiệm PhoBERT, không ghi đè model đang dùng |

Model nhận **29 đặc trưng**: 15 dạng số, 3 dạng phân loại (quận, phường, loại phòng) và 11 dạng có/không. Kết quả dự đoán là `price_million`: giá thuê theo triệu đồng/tháng.

#### `models/`: model đã train

| Đường dẫn | Ý nghĩa |
|---|---|
| `hanoi_all/model.joblib` | **Model LightGBM mặc định dùng cho API** |
| `hanoi_all/metadata.json` | Tham số, đặc trưng và sai số của model trên |
| `hanoi_all/model.keras`, `keras_bundle.joblib`, `keras_metadata.json` | Model Keras và file đi kèm |
| `hanoi_all/retrain_runs.jsonl` | Lịch sử các lần train lại tự động |
| `quan-thanh-xuan/` | Model CatBoost riêng cho quận Thanh Xuân |

Theo `metadata.json` (train ngày 12/10/2026), trên tập kiểm tra 20%, model LightGBM có sai số trung bình (MAE) 0,449 triệu đồng, MAPE 15,2% và R² 0,749.

#### `serving/`: API dự đoán

- `predict_core.py`: nạp model, chuẩn bị đặc trưng và tính giá. Khoảng giá trả về bằng giá dự đoán ± MAE của quận.
- `serve_api.py`: khai báo API bằng FastAPI.

| API | Ý nghĩa |
|---|---|
| `POST /predict` | Dự đoán giá |
| `GET /meta` | Danh sách quận, phường, tiện ích và thống kê giá |
| `GET /health` | Kiểm tra API còn hoạt động |
| `POST /reload` | Nạp model mới mà không cần build lại, yêu cầu token |

#### `automation/`: train lại tự động

- `retrain_weekly.py`: thu thập dữ liệu → sao lưu model cũ → làm sạch → train → kiểm tra chất lượng. Model mới đạt yêu cầu thì gọi `/reload`; không đạt thì khôi phục model cũ.
- `install_weekly_retrain_task.ps1`: đăng ký lịch trên Windows, mặc định 02:00 Chủ nhật.

#### Phần còn lại

| Đường dẫn | Ý nghĩa |
|---|---|
| `experiments/` | Kết quả so sánh PhoBERT với LightGBM |
| `tests/` | Test việc chuyển đổi tin Webtro và bước kiểm tra chất lượng model |
| `logs/` | Log train lại, không đưa lên Git |
| `requirements.txt` | Thư viện cho thu thập, train và chạy API |
| `requirements-docker.txt` | Chỉ thư viện cần để chạy API |
| `Dockerfile` | Đóng gói API |

### 4.3. Thư mục `ui`

| File | Ý nghĩa |
|---|---|
| `home.py` | Điểm vào, gồm trang chủ và trang dự đoán |
| `ui_rental.py` | Trang nhập thông tin phòng và xem giá |
| `app_demo.py` | Chạy riêng trang dự đoán |

Đây là giao diện demo của module AI (service `ai-portal`, cổng 8501), tách biệt với `frontend_webtro`.

---

## 5. Những chỗ dễ gây nhầm

Các điểm dưới đây là chỗ chú thích hoặc tài liệu không khớp code, hoặc file có tồn tại nhưng không thấy được sử dụng.

### Backend

| Điểm | Thực tế trong code |
|---|---|
| Javadoc nhắc các quyền như `USER_MANAGE`, `LISTING_LOCK` | Migration `V15` đã bỏ bảng permission. Controller kiểm tra theo vai trò bằng `hasRole` / `hasAnyRole` |
| Javadoc `AuthController` có đoạn nói "đặt/xóa cookie refresh token" | Ngay bên dưới ghi rõ không dùng cookie; frontend lưu cả hai token trong `localStorage` |
| Quy ước module chỉ gọi nhau qua interface | Không áp dụng tuyệt đối: `admin`, `ai`, `auth`, `listing`, `notification`, `search`, `user` có import trực tiếp repository của module khác |
| `ComparableHedonicPriceEstimator` được chú thích là "fallback kỹ thuật" | Không có đoạn code nào tự chuyển sang lớp này khi `rental-api` lỗi; khi đó API báo lỗi |
| `RecommendationPrecomputeJob` | Không tính sẵn gợi ý, chỉ đếm và ghi log |
| `AiConfig` và `AiConfigRepository` | Không thấy service nào dùng; cấu hình AI được đọc từ `system_configs` |
| `PaymentSucceededEvent` | Có phát ra nhưng không thấy listener nào; `PaymentServiceImpl` tự kích hoạt gói và gửi thông báo |

### Frontend

| Điểm | Thực tế trong code |
|---|---|
| `components/admin/DataTable.jsx` | Không file nào import; các trang quản trị dùng `AdminDataTable.jsx` |
| `components/search/SearchFilterPanel.jsx` | Không file nào import |
| `ConfirmDialog`, `ChartCard`, `StatCard` | Mỗi tên có hai bản ở hai thư mục; cần xem đường dẫn import để biết đang dùng bản nào |
| Trang Giới thiệu và Điều khoản | Nội dung viết sẵn trong frontend, chưa gọi `/api/content/about` và `/api/content/terms` |

### AI_Rental_Price_Predictor

| Điểm | Thực tế trong code |
|---|---|
| `ai_rental/README.md` ghi so sánh 4 model, có CatBoost | `train_compare.py` hiện so sánh 3 model, không có CatBoost |
| README nhắc `sentiment-api` và mô tả `rental-api` dùng Keras | `docker-compose.yml` hiện tại không có `sentiment-api`; `rental-api` mặc định dùng LightGBM |
| README liệt kê 10 đặc trưng nhị phân | Code dùng 11, có thêm `has_coordinates` |
| `models/quan-thanh-xuan` và `quan-thanh-xuan_clean.csv` | Không script nào hiện có đọc hoặc tạo ra chúng |
| `model.keras` | Metadata ghi model này train với 17 đặc trưng, ít hơn bộ 29 đặc trưng hiện tại. Docker cũng không cài TensorFlow |
| `data/raw/quan-nam-tu-liem.jsonl` | File đang rỗng |

---

## 6. Muốn sửa gì thì mở đâu

| Việc cần làm | Nơi cần mở |
|---|---|
| Thêm hoặc sửa một API | `modules/<module>/controller`, rồi `service/impl` |
| Đổi cấu trúc bảng | Thêm file mới trong `db/migration` và sửa `entity` tương ứng |
| Đổi API nào được gọi khi chưa đăng nhập | `config/SecurityConfig.java` |
| Đổi luật chuyển trạng thái tin | `listing/statemachine/ListingStateMachine.java` |
| Đổi lịch chạy nền | `scheduler/` |
| Thêm mã lỗi | `constant/ErrorCode.java` |
| Thêm trang web mới | `src/pages/`, rồi khai báo trong `src/routes/router.jsx` |
| Thêm mục menu | `src/config/menus.js` |
| Thêm hàm gọi backend | `src/api/` |
| Đổi màu, font | `src/theme/theme.js` |
| Đổi form đăng tin | `src/components/listing/ListingWizard.jsx` |
| Thêm đặc trưng cho model giá | `preprocess_all.py`, `train_compare.py` **và** `predict_core.py`, sau đó train lại |
| Đổi điều kiện chấp nhận model mới | Hàm `evaluate_quality` trong `automation/retrain_weekly.py` |
