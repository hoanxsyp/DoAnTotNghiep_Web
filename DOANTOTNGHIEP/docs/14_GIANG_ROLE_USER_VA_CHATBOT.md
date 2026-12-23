# Bài giảng: role User (người thuê) và module AI chatbot

Tài liệu đi từ **yêu cầu** → **code** → **luồng chạy**, dành cho thành viên nhóm cần hiểu và trình bày phần này.

- Nội dung được đọc trực tiếp từ code ngày 19/12/2026. Chưa chạy hệ thống để viết tài liệu này; các ví dụ hội thoại ở mục 4 được suy ra từ code.
- Số dòng có thể lệch khi code thay đổi. Khi đó hãy tìm theo tên hàm.
- Cấu trúc thư mục chung: xem [13_GIAI_THICH_CAU_TRUC_SOURCE_CODE.md](13_GIAI_THICH_CAU_TRUC_SOURCE_CODE.md).

**Mục lục**

1. [Yêu cầu](#1-yêu-cầu)
2. [Nền tảng chung của mọi luồng](#2-nền-tảng-chung-của-mọi-luồng)
3. [Các luồng của User](#3-các-luồng-của-user)
4. [Module AI chatbot](#4-module-ai-chatbot)
5. [Chỗ code chưa khớp yêu cầu](#5-chỗ-code-chưa-khớp-yêu-cầu)
6. [Câu hỏi bảo vệ thường gặp](#6-câu-hỏi-bảo-vệ-thường-gặp)

---

## 1. Yêu cầu

### 1.1. "User" là ai trong code

Không có `ROLE_USER`. Hệ thống có 4 vai trò ([RoleCode.java](../backend_webtro/src/main/java/com/webtro/constant/RoleCode.java)), mỗi tài khoản mang **đúng một** vai trò (cột `users.role_id`).

| Đối tượng | Trong code | Được làm gì |
|---|---|---|
| Khách | Chưa đăng nhập, `principal == null` | Tìm, xem tin, xem hồ sơ chủ trọ, dùng chatbot |
| **Người thuê** | `ROLE_TENANT` | Như khách, thêm toàn bộ mục 1.2 |

Tài liệu này gọi "User" là người thuê. Phần nào khách cũng dùng được thì ghi rõ.

### 1.2. Yêu cầu và nơi cài đặt

Nguồn yêu cầu: [PHAN_TICH_NGHIEP_VU](PHAN_TICH_NGHIEP_VU_WEBSITE_PHONG_TRO.md) và [09_BAO_CAO_USECASE](09_BAO_CAO_USECASE_HE_THONG.md).

| Yêu cầu | Use case | API chính | Lớp xử lý |
|---|---|---|---|
| Đăng ký, đăng nhập, quên mật khẩu | UC-07 | `/api/auth/*` | `AuthServiceImpl` |
| Hồ sơ, ảnh đại diện, số điện thoại | UC-07 | `/api/users/me` | `UserServiceImpl` |
| Tìm kiếm, lọc | UC-01 | `GET /api/search/listings` | `ListingSearchServiceImpl` |
| Xem chi tiết tin | UC-01 | `GET /api/listings/{id}` | `ListingServiceImpl.getDetail` |
| Lưu tin, lịch sử xem | UC-06 | `/api/favorites`, `/api/history/views` | `FavoriteServiceImpl`, `HistoryServiceImpl` |
| Nhắn tin với chủ trọ | UC-05 | `/api/conversations`, `/ws/chat` | `ConversationServiceImpl` |
| Gửi yêu cầu thuê | UC-11 | `/api/rental-requests` | `RentalRequestServiceImpl` |
| Đánh giá, bình luận | UC-06 | `/api/listings/{id}/reviews`, `.../comments` | `ReviewServiceImpl`, `CommentServiceImpl` |
| Báo cáo vi phạm | UC-06 | `/api/reports` | `ModerationServiceImpl` |
| Theo dõi chủ trọ, thông báo | UC-06, 07 | `/api/users/{id}/follow`, `/api/notifications` | `FollowServiceImpl`, `NotificationServiceImpl` |
| Đăng tin tìm người ở ghép | UC-02 | `POST /api/listings` | `ListingServiceImpl.create` |
| Gợi ý tin | UC-04 | `GET /api/listings/suggested` | `RecommendationServiceImpl` |
| **Chatbot** | UC-04 | `POST /api/ai/chatbot/message` | `ChatbotServiceImpl` + module riêng |

### 1.3. Ba ràng buộc nghiệp vụ phải nhớ

1. **Người thuê chỉ đăng được tin ở ghép** (`ROOMMATE`).
2. **Phải từng thuê phòng mới được đánh giá.** Nhắn tin hay lưu tin không đủ điều kiện.
3. **Chỉ tin công khai mới hiện ra** ở tìm kiếm, gợi ý và chatbot: đúng trạng thái công khai, chưa xóa, chưa hết hạn. Ngoại lệ: chủ tin, người từng thuê, kiểm duyệt viên và admin vẫn mở được trang chi tiết của tin không công khai.

---

## 2. Nền tảng chung của mọi luồng

### 2.1. Đường đi của một request

```
Trang React (pages/)
  → api/*.js          gọi hàm, unwrap() lấy phần data
  → axiosClient       tự gắn "Authorization: Bearer <token>"
  → JwtAuthenticationFilter   đọc token, dựng người dùng hiện tại
  → SecurityConfig            đường dẫn này có công khai không?
  → Controller @PreAuthorize  đúng vai trò không?
  → ServiceImpl               có đúng là CHỦ dữ liệu không? + nghiệp vụ
  → Repository → MySQL
```

Quyền được kiểm ở ba chỗ, mỗi chỗ trả lời một câu hỏi khác nhau:

| Tầng | Câu hỏi | Ví dụ |
|---|---|---|
| `SecurityConfig` | Có cần đăng nhập không? | `/api/ai/chatbot/**` là công khai |
| `@PreAuthorize` | Đúng vai trò không? | `hasRole('TENANT')` ở yêu cầu thuê |
| Service | Dữ liệu này có phải của bạn? | `rental.getTenantId().equals(tenantId)` |

`ProtectedRoute` và `RoleRoute` ở frontend chỉ để điều hướng. Người dùng gọi thẳng API vẫn bị backend chặn.

### 2.2. JWT và danh sách đen

[JwtAuthenticationFilter.java:38](../backend_webtro/src/main/java/com/webtro/security/JwtAuthenticationFilter.java#L38):

```java
Claims claims = jwtService.parseQuietly(token);          // sai chữ ký / hết hạn → null
if (claims != null && !blacklistService.isBlacklisted(jwtService.extractJti(claims))) {
    authenticate(claims, request);                       // id, email, role lấy từ token
}
filterChain.doFilter(request, response);                 // không hợp lệ thì đi tiếp như KHÁCH
```

- Filter **không truy vấn database** nên nhanh. Đổi lại, tài khoản vừa bị khóa vẫn dùng được access token cũ tới khi hết hạn (tối đa 15 phút).
- Token sai không gây lỗi ở đây. Request chỉ bị coi là của khách; API cần đăng nhập sẽ trả 401 sau đó.

### 2.3. Khi Redis hỏng

| Lớp | Khi Redis hỏng | Lý do |
|---|---|---|
| `RateLimitService` | **Cho qua** (fail-open) | Không để lớp chống spam làm sập web |
| `TokenBlacklistService` | **Từ chối** (fail-closed) | Không để token đã đăng xuất dùng lại được |

### 2.4. Ba kỹ thuật lặp lại nhiều lần

- **Gateway (`spi`/`adapter`)**: module `interaction` cần dữ liệu tin nhưng không gọi thẳng `ListingRepository`; nó gọi interface `ListingGateway`, còn module `listing` cài đặt.
- **Sự kiện sau commit**: việc phụ (ghi lịch sử, báo người theo dõi) chạy ở `AFTER_COMMIT`, tức chỉ khi việc chính đã lưu thành công.
- **Kiểm tra hai lớp chống trùng**: service kiểm trước để báo lỗi dễ hiểu; khóa `UNIQUE` ở database chặn trường hợp hai request đến cùng lúc.

---

## 3. Các luồng của User

### 3.1. Đăng ký và xác thực email

`RegisterPage` → `POST /api/auth/register` → [AuthServiceImpl.register](../backend_webtro/src/main/java/com/webtro/modules/auth/service/impl/AuthServiceImpl.java#L153)

1. Kiểm giới hạn số lần đăng ký theo IP.
2. Kiểm hai mật khẩu khớp; làm sạch HTML trong tên; chuẩn hóa email và số điện thoại.
3. Kiểm email/số điện thoại chưa ai dùng → trùng thì 409.
4. Chọn vai trò: `asLandlord ? LANDLORD : TENANT`.
5. Lưu user ở trạng thái `PENDING_VERIFY`, mật khẩu băm BCrypt.
6. Sinh **cả token (cho link) lẫn OTP 6 số**, gửi email. Database chỉ lưu bản băm SHA-256.

`verifyEmail` nhận token hoặc cặp email + OTP, rồi chuyển user sang `ACTIVE`. Chú ý dòng khai báo:

```java
@Transactional(noRollbackFor = BusinessException.class)
```

Nhập sai OTP thì code tăng `attemptCount` rồi ném lỗi. Mặc định Spring gặp `RuntimeException` sẽ rollback, làm mất luôn số lần sai. `noRollbackFor` giữ lại con số đó để giới hạn 5 lần có tác dụng.

### 3.2. Đăng nhập, làm mới token, đăng xuất

**Đăng nhập** ([AuthServiceImpl.login](../backend_webtro/src/main/java/com/webtro/modules/auth/service/impl/AuthServiceImpl.java#L232)):

1. Đếm số lần sai trong Redis theo `IP + định danh`. Mặc định: sai 3 lần thì cần captcha, 5 lần thì khóa 15 phút.
2. Tìm user theo email hoặc số điện thoại, so mật khẩu BCrypt.
3. Sai tài khoản hay sai mật khẩu đều trả **cùng một lỗi** `INVALID_CREDENTIALS`, để người lạ không dò được email nào tồn tại.
4. Mật khẩu đúng rồi mới báo trạng thái bị khóa hoặc chưa xác thực.
5. Phát access token (15 phút) và refresh token (1 ngày).

**Làm mới token**: refresh token chỉ dùng **một lần**. Mỗi lần refresh, token cũ bị đánh dấu `ROTATED` và sinh token mới cùng "họ" (`familyId`). Token đã dùng mà xuất hiện lại là dấu hiệu bị đánh cắp, hệ thống trả `REFRESH_TOKEN_REUSED` (xem thêm lỗi số 2 ở [mục 5](#5-chỗ-code-chưa-khớp-yêu-cầu)).

Phía frontend, [axiosClient.js](../frontend_webtro/src/api/axiosClient.js) xử lý trường hợp nhiều request cùng nhận 401:

```js
if (isRefreshing) {
  return new Promise((resolve, reject) => pendingQueue.push({ resolve, reject }));
}
isRefreshing = true;   // chỉ request đầu tiên gọi /auth/refresh, các request khác xếp hàng
```

Nếu không có hàng đợi, request thứ hai sẽ gửi lại refresh token vừa bị dùng và bị coi là tái sử dụng.

**Mở lại trang (F5)**: `ThemedApp` gọi `bootstrapAuth`. Các route chờ cờ `bootstrapped` rồi mới quyết định, nhờ vậy không nháy sang trang đăng nhập.

**Đăng xuất**: thu hồi cả họ refresh token và đưa `jti` của access token vào danh sách đen Redis.

### 3.3. Tìm kiếm (khách dùng được)

`SearchPage` → `GET /api/search/listings` → [ListingSearchServiceImpl.search](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java#L86)

1. `validate()`: giá từ ≤ giá đến; có quận thì phải có tỉnh; số tiện ích không vượt giới hạn; kiểu sắp xếp nằm trong danh sách cho phép.
2. `buildSpecification()`: ghép điều kiện động.

```java
specs.add(ListingSpecifications.alive());                   // luôn có
specs.add(ListingSpecifications.statusIn(publicStatuses));  // luôn có
specs.add(ListingSpecifications.notExpired(now));           // luôn có
addIfPresent(specs, ListingSpecifications.priceTo(r.getPriceTo())); // chỉ khi người dùng chọn
```

   Mỗi hàm trong `ListingSpecifications` trả `null` nếu tham số trống, nên không phải viết một câu SQL cho mỗi tổ hợp bộ lọc.

3. Nhiều tiện ích dùng nghĩa **VÀ**: mỗi tiện ích thêm một điều kiện `EXISTS`.
4. Sắp xếp: tin đang đẩy và còn hạn lên đầu, sau đó mới tới tiêu chí người dùng chọn.
5. Đã đăng nhập thì gắn cờ `favoritedByMe` bằng **một** truy vấn `IN` cho cả trang (tránh N+1), rồi phát `SearchPerformedEvent` để lưu lịch sử tìm kiếm.

### 3.4. Xem chi tiết tin

`ListingDetailPage` lấy id từ đuôi đường dẫn `/tin/phong-dep-123` → `GET /api/listings/123` → [getDetail](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L680)

- Tin không công khai và người xem không thuộc nhóm được phép → trả **404, không phải 403**, để không lộ tin đó tồn tại.
- Lượt xem được khử trùng bằng Redis `setIfAbsent` trong 30 phút: tải lại trang không làm tăng số.
- Phát `ListingViewedEvent` → `ViewHistoryListener` ghi lịch sử ở transaction riêng. Ghi lỗi thì người dùng vẫn xem được tin.
- Frontend tải bình luận và đánh giá sau, không chặn nội dung chính.

### 3.5. Lưu tin

Frontend dùng **cập nhật lạc quan**: đổi màu nút trước, gọi API sau, lỗi thì trả lại trạng thái cũ.

[FavoriteServiceImpl.addFavorite](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/FavoriteServiceImpl.java#L53): tin phải công khai → chưa lưu trước đó → lưu → đếm lại `favorite_count` → phát sự kiện tương tác.

Bỏ lưu là **xóa cứng**. Bảng có khóa duy nhất `(user_id, listing_id)`; nếu xóa mềm thì lần lưu lại sẽ đụng khóa này.

### 3.6. Nhắn tin thời gian thực

Gửi tin qua **REST**, nhận tin qua **WebSocket**.

```
Người thuê  POST /api/conversations (hoặc /{id}/messages)
   → chống spam → quét từ cấm → làm sạch HTML → lưu Message
   → tăng số chưa đọc của bên kia
   → SAU COMMIT: đẩy MESSAGE_CREATED, CONVERSATION_UPDATED qua /ws/chat
Chủ trọ nhận ngay, badge tăng
```

- Mỗi cặp (tin, người thuê) chỉ có một hội thoại; bấm nhắn lần nữa sẽ dùng lại hội thoại cũ.
- `createConversation` chặn: tự nhắn cho mình, tài khoản bị hạn chế, chủ trọ đã tắt chat.
- Chỉ phát WebSocket sau commit (`runAfterCommit`), để không báo một tin nhắn mà database đã rollback.
- `ChatWebSocketAuthInterceptor` kiểm token lúc bắt tay. Khi `SUBSCRIBE`, server kiểm tiếp người đó có thuộc hội thoại không.
- Danh sách kết nối lưu trong bộ nhớ của một server. Chạy nhiều server backend thì cần thêm kênh trung gian như Redis Pub/Sub.

### 3.7. Yêu cầu thuê phòng

[RentalRequestServiceImpl.java](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java)

```
            người thuê gửi
                 │
                 ▼
  ┌────────── PENDING ──────────┐
  │ người thuê hủy              │ chủ trọ từ chối
  ▼              │ chủ trọ duyệt ▼
CANCELLED ◄── APPROVED ──────► REJECTED
                 │ chủ trọ xác nhận đã thuê
                 ▼
              RENTED ── chủ trọ xác nhận trả phòng ──► CHECKED_OUT
```

`create()` kiểm lần lượt: không phải tin của mình → tin đang `ACTIVE` và công khai → người đăng có hồ sơ chủ trọ → ngày xem không ở quá khứ → chưa có yêu cầu đang mở cho tin này.

Quy tắc của người thuê:

- Đổi ngày xem: chỉ khi `PENDING`.
- Hủy: khi `PENDING`, hoặc `APPROVED` nhưng ngày xem phải cách hôm nay **từ 2 ngày trở lên**.

Khi chủ trọ xác nhận đã thuê: tin chuyển `RENTED`, yêu cầu của người khác cho tin đó bị từ chối, các yêu cầu đang chờ khác của người thuê này bị hủy.

Chống tranh chấp: `findAliveByIdForUpdate` khóa dòng đang xử lý; ba khóa `UNIQUE` trên cột sinh tự động (migration `V23`) bảo đảm một tin chỉ có một người đang thuê và một người chỉ đang thuê một phòng.

### 3.8. Đánh giá

[ReviewServiceImpl.createReview](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ReviewServiceImpl.java#L166)

1. Từ tin tìm ra **phòng** (`rentalUnitId`). Đánh giá gắn vào phòng nên đăng lại tin không mất đánh giá.
2. Không phải phòng của mình; mỗi người một đánh giá cho mỗi phòng.
3. Phải có yêu cầu thuê `RENTED` hoặc `CHECKED_OUT` ở phòng đó, nếu không trả `REVIEW_RENTAL_REQUIRED`.
4. Dưới 3 sao thì bắt buộc viết nội dung.
5. `ratingRecalculator.lock()` → lưu → `recalc()`.

Điểm trung bình được **tính lại từ đầu** thay vì cộng trừ dần nên không tích lũy sai số. Thứ tự khóa luôn là chủ trọ trước, phòng sau, để hai đánh giá cùng lúc không chờ nhau mãi (deadlock).

### 3.9. Bình luận và báo cáo

**Bình luận**: quét từ cấm theo hai mức. Nặng → từ chối. Nhẹ → lưu ở `PENDING` chờ duyệt. Sạch → hiện ngay và báo chủ trọ. Chỉ sửa/xóa được trong một khoảng thời gian sau khi đăng.

**Báo cáo**: tối đa 10 lần/ngày; bị bác 5 lần trong 30 ngày thì tạm mất quyền báo cáo; không báo cáo lại cùng đối tượng, cùng lý do khi báo cáo cũ chưa xử lý xong. Sau khi lưu, `maybeAutoFlag` xét việc tự động đưa tin vào diện cần xem xét.

### 3.10. Theo dõi và thông báo

Theo dõi chủ trọ → kiểm duyệt viên duyệt tin mới → phát `ListingApprovedEvent` → [FollowListener](../backend_webtro/src/main/java/com/webtro/modules/user/listener/FollowListener.java#L44) báo cho từng người theo dõi. Lỗi ở một người không chặn những người còn lại.

`NotificationServiceImpl.notifyUser` là cửa chung của mọi thông báo. Nó đọc cài đặt của người nhận rồi quyết định hiện trên web, gửi email hay bỏ qua. Loại bắt buộc thì không tắt được.

### 3.11. Đăng tin ở ghép

Dùng chung `POST /api/listings` với chủ trọ. Phần riêng của người thuê trong `ListingServiceImpl.create`:

```java
if (SecurityUtils.hasRole(RoleCode.TENANT) && categoryCode != CategoryCode.ROOMMATE) {
    throw new ForbiddenException(ErrorCode.LISTING_FORBIDDEN, "Người thuê chỉ được đăng tin loại tìm người ở ghép");
}
```

Tin ở ghép phải có giới tính yêu cầu, số người tối đa và số người hiện tại. Mọi tin đi qua `DRAFT → PENDING → ACTIVE`, không có duyệt tự động.

### 3.12. Gợi ý tin

Trang chủ của người đã đăng nhập: thử dịch vụ Python (`recommendation-api`) trước. Không đủ số tin → engine Java dựng hồ sơ sở thích từ tin đã xem, đã lưu và lịch sử tìm kiếm. Người mới chưa có dữ liệu → `coldStart`.

Kết quả từ Python luôn được backend đối chiếu lại với database: bỏ tin không còn công khai và tin của chính người dùng.

---

## 4. Module AI chatbot

### 4.1. Yêu cầu

| Yêu cầu (mục 3.15 tài liệu nghiệp vụ) | Đáp ứng ở đâu |
|---|---|
| Hiểu nhu cầu nói tự nhiên, chuyển thành bộ lọc | PhoBERT (`chatbot-nlu`) + các lớp `*Normalizer` |
| Chỉ trả tin đang hiển thị | Tìm qua API công khai, backend kiểm lại bằng `visibleItems()` |
| Không bịa thông tin | `HallucinationValidator` |
| Thiếu thông tin thì hỏi lại | Nhánh `CLARIFY` |
| Không có kết quả thì gợi ý nới điều kiện | `RetrievalService` tự nới + `expansionSuggestions` |
| Trả lời cách đăng tin, thuật ngữ | `RuleBasedChatbotEngine` |
| Ghi log câu hỏi | `chatbot_messages` (web) và `chat_log` (module) |
| Khách dùng được | API công khai, nhận diện bằng `sessionId` |

### 4.2. Kiến trúc

```
ChatbotWidget.jsx                        (React, chỉ có ở trang công khai)
      │ POST /api/ai/chatbot/message
      ▼
backend_webtro: ChatbotServiceImpl       kiểm đầu vào, chống spam, định tuyến, lưu lịch sử
      │ POST /api/v1/chat   (AiChatbotClient, chờ tối đa 12 giây)
      ▼
chatbot-api: ChatOrchestrator            (Spring Boot riêng) điều phối hội thoại
      ├─► chatbot-nlu (FastAPI)          PhoBERT: ý định + thực thể; SBERT: vector câu
      ├─► chatbot-redis                  ngữ cảnh hội thoại, sống 30 phút
      ├─► backend_webtro                 GET /api/search/listings: TIN THẬT
      ├─► Gemini                         viết câu tư vấn
      └─► chatbot-mysql                  điểm mốc, log, vector mô tả
```

**Vì sao tách hai tầng?** Backend web giữ bảo mật, quyền và lịch sử. Module AI giữ phần hiểu ngôn ngữ, có thể sập hay thay model mà web vẫn chạy. Module AI không đọc database của web; nó gọi API công khai nên luôn tuân theo quy tắc hiển thị tin.

### 4.3. Frontend: `ChatbotWidget.jsx`

- [chatSession.js](../frontend_webtro/src/utils/chatSession.js) tạo `sessionId` (UUID) trong `sessionStorage`: đóng tab là phiên mới, đăng xuất thì xóa.
- Tin đầu tiên gửi kèm `resetContext: true`. Khung chat trống thì bot cũng phải quên điều kiện cũ.
- Khách đăng nhập giữa chừng thì giữ nguyên hội thoại; đổi tài khoản thì xóa.
- Widget hiện đủ các thẻ phòng được trả về (tối đa 5), kèm link "Xem tất cả kết quả" và dòng nhắc xác nhận với chủ trọ.

### 4.4. Backend: `ChatbotServiceImpl.handleMessage`

[ChatbotServiceImpl.java:98](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L98)

**Bước 1. Kiểm đầu vào.** Module có bật không → khách phải có `sessionId` → xóa HTML → tối đa 500 ký tự → 30 tin/phút.

**Bước 2. Tìm hội thoại** (`resolveConversation`). Khách vừa đăng nhập thì phiên cũ được gắn vào tài khoản. Phiên thuộc tài khoản khác (dùng chung trình duyệt) thì nhả `sessionId` và tạo phiên mới, đồng thời xóa ngữ cảnh AI để không lộ sang người sau.

**Bước 3. Định tuyến.** Bộ luật luôn chạy trước, rồi quyết định:

| Trường hợp | Ai trả lời |
|---|---|
| Nội dung nhạy cảm | Luật từ chối, **không gửi sang AI** |
| Hỏi nghĩa thuật ngữ ("cọc là gì") | Từ điển của luật |
| Mọi câu khác | Chatbot AI |
| AI không có gì cụ thể, mà luật nhận ra chào hỏi / đăng tin / FAQ / ngoài phạm vi | Câu mẫu của luật (`preferRuleReply`) |
| AI sập hoặc quá giờ, câu tìm phòng | Báo lỗi, **không** tìm bằng luật |
| Tắt `CHATBOT_AI_ENABLED` | Toàn bộ do luật |

Vì sao luật không quyết định trước mọi thứ? Từ khóa "phí" hay "cho thuê" có thể nằm trong câu hỏi về phòng, sẽ chặn nhầm. Vì vậy luật chỉ chen vào khi AI không có câu trả lời cụ thể.

**Bước 4. Kiểm lại phòng AI trả về.**

```java
Map<Long, ListingAttr> attrs = listingData.getAttributes(ids);      // đọc lại từ DB web
... .filter(a -> a != null && a.publiclyVisible())                  // bỏ tin đã ẩn/khóa
```

Chatbot nhớ phòng của lượt trước, nên một tin bị khóa giữa chừng vẫn có thể quay lại. Bước này loại tin đó và lấy giá, tiêu đề từ database thay vì tin số liệu của AI.

**Bước 5. Lưu** hai dòng `chatbot_messages` (USER và BOT) rồi trả về.

### 4.5. Module AI: `ChatOrchestrator.handle`

[ChatOrchestrator.java:107](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/ChatOrchestrator.java#L107)

```
nạp ngữ cảnh → NLU → chuẩn hóa → sửa ý định → gộp ngữ cảnh → xử lý theo ý định → lưu
```

#### a) NLU: hiểu câu

[nlu-service/app.py](../AI_Module/Module-AI-CHATBOT/chatbot/nlu-service/app.py) chạy hai model PhoBERT đã tinh chỉnh:

- **Phân loại ý định** → một trong 6 nhãn: `search_room`, `refine_search`, `room_detail`, `compare_rooms`, `book_appointment`, `out_of_scope`.
- **NER** → đoạn chữ và loại của nó: `PRICE_MAX`, `LOCATION`, `POI`, `UTILITY`, `ROOM_REF`...

Cách chạy: VnCoreNLP tách từ → tách subword → model → softmax lấy độ tin cậy → gộp nhãn BIO thành đoạn. Lúc chạy phải mã hóa câu giống hệt lúc train, nên service từ chối model có `nlu_encoding` không khớp.

Chuỗi dự phòng: **PhoBERT (chờ 800 ms) → Gemini → luật regex**. Cả ba cài cùng interface `NluService`.

#### b) Chuẩn hóa

Model chỉ trả chữ thô; tầng Java đổi thành giá trị dùng được.

| Lớp | Ví dụ |
|---|---|
| `PriceNormalizer` | "3tr5" → 3.500.000 |
| `LocationNormalizer` | "cau giay" → "Cầu Giấy" |
| `UtilityNormalizer` | "vskk" → `private_bathroom` |
| `LocalNluServiceImpl.isMinPrice` | "**từ** 4 triệu" → giá tối thiểu; "**rẻ hơn** 3 củ" → giá tối đa |

#### c) Sửa ý định bị nhận nhầm

`handle()` có một số luật sửa lỗi thường gặp của model. Ví dụ model xếp "phòng ở Cầu Giấy có máy giặt" vào `room_detail`, nhưng câu không chỉ phòng nào mà lại có khu vực → đổi thành `search_room`.

Câu hỏi chi phí và quy định được model gộp vào `room_detail` vì thiếu dữ liệu train. Code tách lại bằng từ khóa (`COST_CUES`, `POLICY_CUES`).

#### d) Ngữ cảnh hội thoại

Redis lưu `chat:session:{id}`: bộ lọc hiện tại, danh sách phòng vừa gợi ý, thông tin đang chờ.

| Phép | Khi nào | Kết quả |
|---|---|---|
| Ghi đè | Nói giá/khu vực mới | Giá trị mới thay giá trị cũ |
| Gộp | Thêm tiện ích | Cộng dồn danh sách |
| Xóa | "tìm phòng khác", "bắt đầu lại" | Bỏ hết bộ lọc |

Chỉ câu **tìm/lọc** mới đổi bộ lọc. "Phòng 1 có máy giặt không" là câu hỏi, không phải yêu cầu lọc. Tiện ích bị phủ định ("không cần ban công") được gỡ ra.

#### e) Tìm phòng

[RetrievalService.java:60](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/RetrievalService.java#L60)

Chưa có giá, khu vực hay điểm mốc → hỏi lại (`CLARIFY`), chưa tìm. Ngược lại, `BackendRoomSource` gọi API tìm kiếm của web. Không có kết quả thì nới dần và **nói rõ đã nới gì**:

1. Tăng giá tối đa 15%.
2. Gấp đôi bán kính (khi tìm theo điểm mốc).
3. Bỏ tiện ích của các lượt trước, rồi bỏ hết tiện ích.
4. Lấy tối đa 3 phòng cùng khu vực.

"Gần Bách Khoa": tra bảng `poi`, không có thì hỏi Nominatim và lưu lại, sau đó tính khoảng cách Haversine. Tọa độ tin là tâm phường nên khoảng cách chỉ gần đúng.

#### f) Sắp xếp

| Điều kiện | Cách sắp |
|---|---|
| Câu có từ mô tả ("yên tĩnh", "thoáng") | So nghĩa câu hỏi với mô tả phòng (SBERT + cosine) |
| Đã đăng nhập, đủ lịch sử | Theo hồ sơ sở thích, lượt xem cũ có trọng số giảm dần |
| Còn lại | Giá tăng dần, hoặc gần nhất |

Hai cách đầu **chỉ sắp lại** danh sách đã lọc, không thêm phòng sai điều kiện.

#### g) Viết câu trả lời

**Đường nhanh (`FAST`)**: dùng câu mẫu khi độ tin cậy ≥ 0,90, có kết quả, không phải nới điều kiện và câu không xin tư vấn.

**Đường Gemini (`LLM`)**: gửi danh sách phòng thật kèm quy tắc, rồi kiểm bằng [HallucinationValidator](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/HallucinationValidator.java):

```java
if (!allowedIds.contains(id))       return fail("PHANTOM_ROOM_ID:" + id);  // mã phòng lạ
if (!allowedPrices.contains(price)) return fail("PHANTOM_PRICE:" + price); // giá lạ
```

Sai → gọi lại một lần kèm cảnh báo → vẫn sai → dùng câu mẫu (`TEMPLATE`). Gemini báo hết lượt (429) thì ngừng gọi tối đa 60 giây và dùng câu mẫu ngay.

### 4.6. Đi theo một hội thoại

Giả định model nhận đúng ý định với độ tin cậy ≥ 0,90.

| Người dùng | Hiểu được | Bộ lọc sau lượt này | Cách trả lời |
|---|---|---|---|
| "Tìm phòng trọ" | `search_room`, thiếu giá và khu vực | trống | `CLARIFY`: hỏi khu vực, tài chính |
| "Thanh Xuân dưới 3 triệu" | khu vực, giá tối đa | Thanh Xuân, ≤ 3.000.000 | `FAST`: tối đa 5 phòng |
| "rẻ hơn nữa đi" | `refine_search`, không có số | Thanh Xuân, ≤ 2.400.000 (giảm 20%) | `FAST` |
| "phòng 1 có máy giặt không" | `room_detail`, phòng số 1 | không đổi | Có/không theo tin đăng |
| "nên chọn phòng nào?" | Có từ "nên" | tùy ý định được nhận | Gemini chỉ được gọi nếu ý định là tìm/lọc |

### 4.7. Kết quả đo

Nguồn: [BAO_CAO_TRAIN_MERGED_V1.md](../AI_Module/Module-AI-CHATBOT/chatbot/ml/BAO_CAO_TRAIN_MERGED_V1.md), bộ kiểm thử 278 câu.

| Mô hình (trung bình 3 seed) | Ý định (accuracy) | NER (span-F1) |
|---|---:|---:|
| **PhoBERT** | **86,7%** | **84,8%** |
| ViSoBERT | 84,1% | 72,3% |
| TF-IDF + LR / CRF | 79,5% | 79,0% |

Model **đang chạy** là `focused-v1`: ý định 86,69%, NER 86,98%.

Khi trình bày, lưu ý hai điểm. Chênh lệch ý định giữa PhoBERT và ViSoBERT **chưa có ý nghĩa thống kê**; chênh lệch NER thì có. Recall@5 = 1,000 trong `retrieval_recall.md` chỉ đo tầng lọc trên 30 câu với phòng demo, không phải độ chính xác của cả chatbot.

---

## 5. Chỗ code chưa khớp yêu cầu

Các điểm dưới đây thấy khi đọc code. Mục 3 đã sửa ngày 22/12/2026, mục 1 đã sửa ngày 24/12/2026, các mục khác chưa sửa.

| # | Mức | Vấn đề | Vị trí |
|---|---|---|---|
| 1 | ~~Cao~~ Đã sửa | ~~**Giá có dấu phẩy/chấm bị hiểu sai 10 lần.**~~ Đã sửa 24/12/2026. Trước đây "3,5 triệu" bị xóa dấu thành "35 triệu"; khoảng giá "từ 3tr đến 5củ" chỉ ra giá trần 3 triệu; "2tr500" ra 52 triệu. Nay `PriceNormalizer.normalizeRange` đọc số thập phân, "rưỡi", phần lẻ và khoảng giá; `LocalNluServiceImpl.applyPrice` đặt cả giá sàn lẫn giá trần cho khoảng giá, và từ chỉ giá trần ("rẻ hơn", "dưới") thắng nhãn `PRICE_MIN` của NER. Có 56 ca trong `PriceNormalizerTest` | [PriceNormalizer.java](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/normalizer/PriceNormalizer.java), [LocalNluServiceImpl.java](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/LocalNluServiceImpl.java) |
| 2 | Cao | **Phát hiện refresh token bị dùng lại nhưng không thu hồi được cả họ.** `refresh()` gọi `revokeFamily` rồi ném lỗi trong `@Transactional` không có `noRollbackFor`, nên việc thu hồi bị rollback | [AuthServiceImpl.java:331](../backend_webtro/src/main/java/com/webtro/modules/auth/service/impl/AuthServiceImpl.java#L331) |
| 3 | ~~Cao~~ Đã sửa | **Chatbot báo đã đặt lịch nhưng không tạo gì.** Đã sửa 22/12/2026: bot nói rõ không đặt lịch thay được và hướng dẫn bấm nút "Thuê phòng" trên trang tin | `ChatOrchestrator.handleBooking` |
| 4 | Cao | **Phòng sai giới tính/loại tin** (BUG-15): NLU không có nhãn giới tính, `visibleItems()` chỉ kiểm tin công khai. Hướng sửa ở [tài liệu 12](12_HUONG_SUA_BUG15_CHATBOT.md) | `ChatbotServiceImpl.visibleItems` |
| 5 | Vừa | Guardrail chỉ bắt `[#id]` và số tiền kết thúc bằng "đ/vnd/đồng". "3,5 triệu", diện tích, địa chỉ bịa vẫn lọt | [HallucinationValidator.java:23](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/HallucinationValidator.java#L23) |
| 6 | Vừa | Giới hạn hỏi lại 3 lượt không có tác dụng khi dùng AI: backend chỉ đếm, không dừng | [ChatbotServiceImpl.java:191](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L191) |
| 7 | Vừa | Chi phí điện/nước/dịch vụ (100k/100k/150k) và quy định cọc/hợp đồng là giá trị viết cứng, không lấy từ tin dù tin có giá điện, nước | `ChatOrchestrator.handleCalculateCost` |
| 8 | Vừa | `handleMessage` gọi AI (tối đa 12 giây) bên trong `@Transactional`, giữ kết nối database suốt thời gian chờ | `ChatbotServiceImpl.handleMessage` |
| 9 | Vừa | Gemini chờ tối đa 8 giây mỗi lần và có thể gọi 2 lần, tổng vượt 12 giây của backend → người dùng nhận báo lỗi dù module vẫn đang xử lý | `application.yml` hai bên |
| 10 | Thấp | Cá nhân hóa trong chatbot dùng bảng `room_view` riêng (chỉ ghi khi hỏi chi tiết, so sánh hoặc tính chi phí trong chat), không dùng lịch sử xem trên web | `RecommendationService` (chatbot) |
| 11 | Thấp | Frontend chờ mã `REPORT_CONFLICT`, backend trả `REPORT_DUPLICATE`; người dùng vẫn thấy thông báo lỗi chung | [ListingDetailPage.jsx:275](../frontend_webtro/src/pages/public/ListingDetailPage.jsx#L275) |

**Tài liệu cũ dễ gây nhầm:** `FLOW_DE_HIEU.md` và vài chú thích ghi model là ViSoBERT, code hiện dùng **PhoBERT**. `TODO.md` mục 4 ghi web chưa nối module AI, thực tế đã nối. Phân tích cảm xúc trong UC-04 đã bị gỡ khỏi hệ thống.

---

## 6. Câu hỏi bảo vệ thường gặp

**Vì sao không để Gemini làm hết?**
Gemini có thể bịa, tốn phí và giới hạn lượt gọi. Ở đây PhoBERT hiểu câu, database quyết định phòng nào đúng, Gemini chỉ diễn đạt và bị kiểm lại.

**Chatbot chống bịa thế nào?**
Ba lớp: dữ liệu lấy từ tin thật; guardrail kiểm mã phòng và giá trong câu của Gemini; backend đọc lại database trước khi hiện thẻ phòng. Giới hạn còn lại ở mục 5, số 5.

**AI sập thì sao?**
Mất PhoBERT → Gemini hoặc regex thay. Mất Gemini → câu mẫu. Mất cả `chatbot-api` → báo lỗi và chỉ sang trang Tìm kiếm. Các phần khác của web không bị ảnh hưởng.

**Vì sao cần hai token?**
Access token ngắn hạn hạn chế thiệt hại khi lộ. Refresh token được lưu bản băm trong database nên thu hồi được.

**Hai người cùng được xác nhận thuê một phòng thì sao?**
Service kiểm trước, khóa `UNIQUE` ở database chặn request đến sau, và service đổi lỗi database thành 409.

**Vì sao đánh giá gắn với phòng?**
Tin là bài quảng cáo, có thể đóng và đăng lại. Phòng thì tồn tại lâu dài, nên đánh giá không mất theo tin.

### Thứ tự đọc code đề xuất

1. `ChatbotWidget.jsx` → `ChatbotController` → `ChatbotServiceImpl.handleMessage`
2. `ChatOrchestrator.handle` → `handleSearch`
3. `LocalNluServiceImpl` → `nlu-service/app.py`
4. `RetrievalService` → `BackendRoomSource`
5. `NlgService` → `HallucinationValidator`
6. Luồng User: `AuthServiceImpl` → `ListingSearchServiceImpl` → `RentalRequestServiceImpl` → `ReviewServiceImpl`
