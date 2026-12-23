# Giải thích chi tiết các API quan trọng của role User

Tài liệu này đi theo **dữ liệu**: người dùng bấm nút, dữ liệu thành JSON, qua từng lớp code, xuống database, rồi quay lại màn hình. Dùng để học code và chuẩn bị bảo vệ.

- "User" là người thuê, trong code là `ROLE_TENANT`.
- Nội dung đọc từ code ngày 19/12/2026, chưa chạy hệ thống để kiểm chứng. JSON có tên trường đúng theo code, còn giá trị là ví dụ. Trường có giá trị `null` bị bỏ khỏi JSON trả về.
- Số dòng có thể lệch khi code đổi. Khi đó hãy tìm theo tên hàm.
- Bức tranh chung và yêu cầu: xem [14_GIANG_ROLE_USER_VA_CHATBOT.md](14_GIANG_ROLE_USER_VA_CHATBOT.md).

**Mục lục**

1. [Phần chung: dữ liệu đi như thế nào](#1-phần-chung-dữ-liệu-đi-như-thế-nào)
2. [Chatbot](#2-chatbot-post-apiaichatbotmessage)
3. [Tìm kiếm](#3-tìm-kiếm-get-apisearchlistings)
4. [Đăng nhập, làm mới token, đăng xuất](#4-đăng-nhập-làm-mới-token-đăng-xuất)
5. [Yêu cầu thuê phòng](#5-yêu-cầu-thuê-phòng-post-apirental-requests)
6. [Đánh giá](#6-đánh-giá-post-apilistingsidreviews)
7. [Nhắn tin](#7-nhắn-tin-post-apiconversationsidmessages)
8. [Các điểm yếu cần biết trước](#8-các-điểm-yếu-cần-biết-trước)
9. [Khái niệm cần thuộc](#9-khái-niệm-cần-thuộc)
10. [Các API còn lại của User](#10-các-api-còn-lại-của-user)

---

## 1. Phần chung: dữ liệu đi như thế nào

Mọi API đều đi qua khung này. Hiểu một lần thì các mục sau chỉ còn phần nghiệp vụ.

```mermaid
flowchart TD
    A["Component React"] --> B["src/api/*.js"]
    B --> C["axiosClient: gắn Bearer token"]
    C -->|"HTTP + JSON"| D["JwtAuthenticationFilter: token thành principal"]
    D --> E["Controller: JSON thành DTO, kiểm tra @Valid"]
    E --> F["Service: nghiệp vụ, @Transactional"]
    F --> G["Repository: Entity và SQL"]
    G --> H[("MySQL")]
    F --> I["Mapper: Entity thành DTO trả về"]
    I -->|"ApiResponse JSON"| A
```

### 1.1. Dữ liệu đổi dạng qua từng lớp

| Nơi | Dạng dữ liệu | Ví dụ |
|---|---|---|
| React | Object JavaScript | `{ listingId: 12, desiredViewingDate: "2026-12-25" }` |
| Trên mạng | Chuỗi JSON | `{"listingId":12,"desiredViewingDate":"2026-12-25"}` |
| Controller | Request DTO | `CreateRentalRequest` |
| Service, Repository | Entity | `RentalRequest` |
| Database | Một dòng trong bảng | `rental_requests` |
| Trả về | Response DTO | `RentalRequestResponse` |

**Vì sao không trả thẳng Entity?** Entity chứa cả trường không nên lộ, ví dụ `passwordHash`. DTO giúp chọn đúng những gì được trả ra, và đổi bảng không làm hỏng frontend.

### 1.2. Ba chỗ client đặt dữ liệu

| Chỗ | Ví dụ | Code nhận |
|---|---|---|
| Đường dẫn | `/api/listings/12/reviews` | `@PathVariable` |
| Sau dấu `?` | `?priceTo=3000000&page=0` | DTO tìm kiếm và `Pageable` |
| Body JSON | `{"rating": 5}` | `@RequestBody` |

Id của người dùng **không** lấy từ ba chỗ này. Nó lấy từ token. Nếu client được tự gửi `userId`, ai cũng giả làm người khác được.

### 1.3. Từ token ra người dùng

[JwtAuthenticationFilter.java](../backend_webtro/src/main/java/com/webtro/security/JwtAuthenticationFilter.java#L38) chạy trước mọi controller:

1. Đọc header `Authorization: Bearer <token>`.
2. Kiểm tra chữ ký và hạn của token.
3. Kiểm tra `jti` của token có trong danh sách đen Redis (`bl:<jti>`) không.
4. Tạo `CustomUserDetails` gồm id, email, vai trò và đặt vào `SecurityContext`.

Token sai hoặc hết hạn thì filter **không báo lỗi**, chỉ coi như khách. Sau đó:

- API công khai (tìm kiếm, chatbot) vẫn chạy, `principal` là `null`.
- API cần đăng nhập trả 401.
- Đăng nhập rồi nhưng sai vai trò thì `@PreAuthorize` trả 403.

Danh sách API công khai nằm ở [SecurityConfig.java](../backend_webtro/src/main/java/com/webtro/config/SecurityConfig.java).

### 1.4. Vỏ bọc chung của câu trả lời

Thành công:

```json
{
  "success": true,
  "message": "Đã gửi yêu cầu thuê phòng",
  "data": { "id": 88, "status": "PENDING" },
  "timestamp": "2026-12-19T08:30:00Z"
}
```

Thất bại:

```json
{
  "success": false,
  "message": "Bạn đã có yêu cầu đang xử lý cho phòng này",
  "errorCode": "RENTAL_REQUEST_ALREADY_OPEN",
  "path": "/api/rental-requests",
  "traceId": "b7f2c1a4e9d3"
}
```

- Service chỉ cần `throw new ConflictException(...)`. [GlobalExceptionHandler.java](../backend_webtro/src/main/java/com/webtro/exception/GlobalExceptionHandler.java) đổi exception thành JSON và mã HTTP.
- Lỗi `@Valid` có thêm mảng `errors`, mỗi phần tử gồm `field` và `message`.
- Frontend dùng `unwrap()` trong [apiHelper.js](../frontend_webtro/src/api/apiHelper.js) để lấy thẳng `data`. Khi lỗi, nó ném object gồm `status`, `errorCode`, `message`, `fieldErrors`.

### 1.5. Ba thứ hay gặp trong service

**`@Transactional`**: gom các lệnh ghi thành một khối. Service ném lỗi thì mọi thay đổi trong MySQL bị hoàn tác. Redis không nằm trong khối này, nên bộ đếm Redis vẫn giữ.

**`checkLimit(...)`** ([RateLimitService.java](../backend_webtro/src/main/java/com/webtro/security/RateLimitService.java#L41)): chống spam.

1. Tăng khóa `rl:<hành động>:<ai>` trong Redis lên 1.
2. Lần đầu thì đặt thời gian hết hạn.
3. Vượt giới hạn thì trả 429.
4. Redis hỏng thì **cho qua**, để web không ngừng hoạt động.

**`...Gateway`**: cửa giao tiếp giữa các module. Ví dụ module rental cần thông tin tin đăng thì gọi `ListingGateway`, không chạm vào repository của module listing.

---

## 2. Chatbot: `POST /api/ai/chatbot/message`

| | |
|---|---|
| Ai gọi được | Cả khách lẫn người đã đăng nhập |
| Màn hình | [ChatbotWidget.jsx](../frontend_webtro/src/components/chatbot/ChatbotWidget.jsx#L77) (nút nổi góc phải) |
| Controller | [ChatbotController.java](../backend_webtro/src/main/java/com/webtro/modules/ai/controller/ChatbotController.java) |
| Service | [ChatbotServiceImpl.handleMessage](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L98) |
| Module AI | [ChatOrchestrator.handle](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/ChatOrchestrator.java#L107) |
| Bảng ghi | `chatbot_conversations`, `chatbot_messages` |

### 2.1. Có bao nhiêu hệ thống tham gia

```mermaid
sequenceDiagram
    participant U as ChatbotWidget
    participant B as backend_webtro
    participant C as chatbot-api
    participant N as chatbot-nlu (PhoBERT)
    participant R as Redis
    participant G as Gemini
    U->>B: POST /api/ai/chatbot/message
    B->>C: POST /api/v1/chat
    C->>R: đọc ngữ cảnh chat:session:{id}
    C->>N: POST /nlu
    N-->>C: ý định + thực thể
    C->>B: GET /api/search/listings
    B-->>C: danh sách tin công khai
    opt Câu cần tư vấn
        C->>G: danh sách phòng + câu hỏi
        G-->>C: câu trả lời
    end
    C->>R: lưu ngữ cảnh (30 phút)
    C-->>B: câu trả lời + phòng
    B->>B: đọc lại từng phòng trong MySQL
    B-->>U: ChatbotMessageResponse
```

Có hai chiều gọi: backend gọi chatbot-api, rồi chatbot-api gọi ngược lại API tìm kiếm của backend. Nhờ vậy chatbot dùng đúng bộ lọc "tin công khai" của web và không đọc thẳng database web.

### 2.2. Chặng 1: frontend gửi gì

```json
{
  "conversationId": null,
  "sessionId": "3c7d9e0b-2f45-4a18-9e61-5d02b8a7c134",
  "message": "tìm phòng ở Cầu Giấy dưới 3 triệu",
  "resetContext": true
}
```

| Trường | Từ đâu ra | Để làm gì |
|---|---|---|
| `message` | Ô nhập | Câu hỏi |
| `sessionId` | `getChatSessionId()`, UUID lưu ở `sessionStorage` | Nhận ra khách chưa có tài khoản |
| `conversationId` | Backend trả ở lượt trước | Nối tiếp hội thoại |
| `resetContext` | Chỉ gửi ở tin đầu hoặc sau "Bắt đầu lại" | Bot quên bộ lọc cũ |

`sessionStorage` mất khi đóng tab, nên mở lại là phiên chat mới.

### 2.3. Chặng 2: backend chuẩn bị

| Dòng | Code làm gì | Sai thì |
|---|---|---|
| 99 | `ensureEnabled`: admin có bật chatbot không | Dừng, trả lỗi |
| 102–107 | Có `principal` thì lấy id; không có thì bắt buộc có `sessionId` | 400 |
| 110 | `stripAllHtml`: bỏ thẻ HTML | Rỗng sau khi bỏ: 400 |
| 114 | Tối đa 500 ký tự | 400 |
| 120–126 | Tối đa 30 tin/phút theo `u:<id>` hoặc `s:<session>` | 429 |
| 131 | `resolveConversation`: tìm hội thoại cũ hoặc tạo mới | 403 nếu là của người khác |
| 134 | `engine.interpret`: bộ luật từ khóa đoán ý định | 503 nếu quá thời gian |

**`resolveConversation` xử lý ba tình huống** (dòng 408):

- Có `conversationId`: tìm theo id và kiểm tra chủ sở hữu. Không có bước này thì đổi số id là đọc được chat người khác.
- Khách chat rồi đăng nhập: gắn phiên đó vào tài khoản (`claimGuestConversation`).
- Trình duyệt dùng chung, `sessionId` đang thuộc tài khoản khác: đổi `sessionId` của phiên cũ, xóa ngữ cảnh AI, tạo phiên mới (`releaseSessionId`).

### 2.4. Chặng 3: ai trả lời (dòng 147–163)

```mermaid
flowchart TD
    A["Câu hỏi"] --> B{"Nhạy cảm?"}
    B -->|Có| R["Luật từ chối ngay"]
    B -->|Không| C{"Hỏi nghĩa thuật ngữ?"}
    C -->|"Có (cọc là gì)"| T["Định nghĩa có sẵn"]
    C -->|Không| D["Gửi chatbot AI"]
    D --> E{"AI phản hồi?"}
    E -->|Không| X["Báo sự cố"]
    E -->|Có| F{"Câu chào/FAQ mà AI không có gì cụ thể?"}
    F -->|Có| L["Câu mẫu của luật"]
    F -->|Không| K["Dùng câu của AI"]
```

- Thuật ngữ chỉ dùng định nghĩa khi câu có "là gì", "nghĩa là"... Nhờ vậy "phòng này cọc bao nhiêu" không bị trả nhầm định nghĩa của "cọc".
- AI không phản hồi nhưng câu là chào hỏi, đăng tin hoặc FAQ thì vẫn dùng câu mẫu của luật.
- AI sập thì báo lỗi, **không** tìm phòng bằng luật. Đây là quyết định thiết kế ghi trong code.

[AiChatbotClient.chat](../backend_webtro/src/main/java/com/webtro/modules/ai/engine/AiChatbotClient.java#L69) gửi sang chatbot-api, chờ tối đa 12 giây:

```json
{ "session_id": "3c7d9e0b-...", "message": "tìm phòng ở Cầu Giấy dưới 3 triệu", "user_id": 42 }
```

### 2.5. Chặng 4: module AI xử lý

**Bước 1. Đọc ngữ cảnh.** `contextService.load` đọc Redis khóa `chat:session:<sessionId>`. Trong đó có bộ lọc đang dùng (`activeFilters`) và id các phòng vừa gợi ý (`lastResultIds`).

**Bước 2. Hiểu câu (NLU).** Gửi `{"text": "..."}` tới PhoBERT và nhận:

```json
{
  "intent": "search_room",
  "confidence": 0.97,
  "entities": [
    { "label": "LOCATION", "text": "Cầu Giấy", "start": 12, "end": 20, "score": 0.99 },
    { "label": "PRICE_MAX", "text": "3 triệu", "start": 26, "end": 33, "score": 0.98 }
  ]
}
```

- *Intent* là ý định: người dùng muốn làm gì.
- *Entity* là chi tiết trong câu: ở đâu, giá bao nhiêu.
- PhoBERT lỗi hoặc quá 800 ms thì chuyển sang Gemini. Gemini cũng lỗi thì dùng regex.

**Bước 3. Đổi chữ thành dữ liệu.** `"3 triệu"` thành `3000000`. Code xét từ đứng quanh giá: "từ 4 triệu" là giá tối thiểu, "dưới 4 triệu" là tối đa.

**Bước 4. Sửa ý định bị nhận nhầm** (dòng 122–166). Ví dụ câu "phòng ở Cầu Giấy có máy giặt" có thể bị xếp vào "xem chi tiết phòng". Câu không nhắc phòng nào mà có khu vực hoặc giá thì code đổi thành "tìm phòng".

**Bước 5. Gộp với lượt trước** (`contextService.apply`):

| Lượt | Người dùng nói | Bộ lọc sau khi gộp |
|---|---|---|
| 1 | "tìm phòng Cầu Giấy dưới 3 triệu" | Cầu Giấy, ≤ 3.000.000 |
| 2 | "có máy giặt" | Cầu Giấy, ≤ 3.000.000, máy giặt |
| 3 | "rẻ hơn nữa" | Cầu Giấy, ≤ **2.400.000**, máy giặt |

Giá mới ghi đè giá cũ, tiện ích thì cộng thêm, "rẻ hơn" giảm 20%. Chỉ câu tìm hoặc lọc mới đổi bộ lọc. Bảng này giả định NLU nhận đúng ý định của từng câu.

**Bước 6. Thiếu thông tin thì hỏi lại.** Không có cả khu vực, giá lẫn điểm mốc thì trả `path = CLARIFY`, không gọi Gemini.

**Bước 7. Tìm phòng.** `BackendRoomSource` đổi bộ lọc thành lời gọi API tìm kiếm:

```text
GET /api/search/listings?page=0&size=100&sort=price,asc
    &priceTo=3000000&provinceId=...&districtId=...
    &categoryCode=BOARDING_HOUSE&categoryCode=MINI_APARTMENT...
```

Sau đó nó tự sắp lại theo giá, chọn các tin đầu, rồi lấy chi tiết từng tin song song. Phải tự sắp vì API tìm kiếm luôn đẩy tin trả phí lên đầu.

Không có kết quả thì nới dần ([RetrievalService](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/RetrievalService.java)):

1. Tăng giá tối đa 15%.
2. Gấp đôi bán kính, nếu tìm quanh điểm mốc.
3. Bỏ bớt tiện ích.
4. Chỉ giữ khu vực, gợi ý tối đa 3 phòng.

**Bước 8. Viết câu trả lời:**

| `path` | Khi nào | Ai viết |
|---|---|---|
| `FAST` | Độ tin cậy ≥ 0,90, có phòng, không phải nới, không cần tư vấn. Không có phòng nào cũng vào đây | Câu mẫu |
| `LLM` | Các trường hợp tìm phòng còn lại | Gemini |
| `TEMPLATE` | Gemini lỗi hoặc bịa hai lần liên tiếp | Câu mẫu |
| `CLARIFY` | Thiếu thông tin | Câu hỏi lại |

`HallucinationValidator` kiểm tra câu của Gemini: mọi mã `[#id]` và mọi số tiền có đơn vị "đ/vnd/đồng" phải khớp danh sách phòng. Sai thì cho viết lại một lần, sai nữa thì dùng câu mẫu.

**Kết quả trả về backend:**

```json
{
  "session_id": "3c7d9e0b-...",
  "reply": "Mình tìm được 1 phòng phù hợp với yêu cầu của bạn (...). Bạn xem thử nhé:",
  "intent": "search_room",
  "rooms": [{ "id": 101, "title": "...", "price": 2500000 }],
  "active_filters": { "location": "Cầu Giấy", "price_max": 3000000 },
  "meta": { "path": "FAST", "relaxed": false, "nlu_confidence": 0.97, "hallucination_detected": false }
}
```

### 2.6. Chặng 5: backend kiểm tra lại

`visibleItems()` (dòng 354) là chốt an toàn quan trọng nhất:

1. Lấy danh sách id phòng AI trả về.
2. Đọc các tin đó từ MySQL trong một lần.
3. Bỏ tin không còn công khai.
4. Dựng thẻ phòng bằng tiêu đề và giá **trong database**, không dùng số của AI.

**Vì sao phải kiểm tra lại?** AI nhớ phòng của lượt trước và giữ bản cache chi tiết 5 phút. Trong lúc đó tin có thể đã bị khóa hoặc đổi giá.

### 2.7. Chặng 6: lưu và trả về

Mỗi lượt lưu một dòng `chatbot_conversations` (tạo hoặc cập nhật) và **hai** dòng `chatbot_messages`: một của `USER` mang ý định, một của `BOT` mang danh sách id phòng và thời gian xử lý. Trang admin xem log AI dựa vào dữ liệu này.

```json
{
  "conversationId": 1201,
  "messageId": 5532,
  "intent": "FIND_ROOM",
  "intentConfidence": 0.970,
  "reply": "Mình tìm được 1 phòng phù hợp...",
  "missingSlots": [],
  "listings": [
    { "id": 101, "slug": "phong-tro-cau-giay", "title": "Phòng trọ Cầu Giấy", "price": 2500000, "area": 22 }
  ],
  "totalResults": 1,
  "searchUrl": "...",
  "disclaimer": "Thông tin lấy trực tiếp từ tin đăng. Bạn vui lòng liên hệ chủ trọ để xác nhận phòng còn trống."
}
```

Frontend lưu `conversationId` cho lượt sau, vẽ `reply` thành bong bóng và hiện đủ các thẻ phòng (tối đa 5; trước 22/12/2026 chỉ hiện 3).

### 2.8. Hội đồng có thể hỏi

- **Chatbot có bịa phòng không?** Thẻ phòng thì không, vì lấy từ database. Phần chữ do Gemini viết thì có kiểm tra mã phòng và giá, nhưng chưa kiểm tra diện tích hay tiện ích.
- **Sao không để Gemini làm hết?** Gemini không biết database có phòng nào. Phần lớn câu đơn giản dùng câu mẫu nên nhanh hơn và không tốn lượt gọi.
- **Khách chưa đăng nhập sao bot vẫn nhớ?** Nhờ `sessionId` trong trình duyệt và ngữ cảnh 30 phút trong Redis.
- **Lưu hội thoại ở cả Redis lẫn MySQL để làm gì?** Redis giữ bộ lọc ngắn hạn cho AI. MySQL giữ lịch sử lâu dài cho người dùng và admin.

---

## 3. Tìm kiếm: `GET /api/search/listings`

| | |
|---|---|
| Ai gọi được | Tất cả |
| Màn hình | [SearchPage.jsx](../frontend_webtro/src/pages/public/SearchPage.jsx#L283) |
| Controller | [ListingSearchController.java](../backend_webtro/src/main/java/com/webtro/modules/search/controller/ListingSearchController.java#L63) |
| Service | [ListingSearchServiceImpl.search](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java#L86) |
| Điều kiện lọc | [ListingSpecifications.java](../backend_webtro/src/main/java/com/webtro/modules/search/specification/ListingSpecifications.java) |
| Bảng | Đọc `listings`; ghi `search_histories` nếu đã đăng nhập |

### 3.1. Dữ liệu vào

Bộ lọc nằm **trên URL của trang**, không nằm trong state. Đổi bộ lọc là đổi URL, URL đổi thì `useEffect` gọi lại API. Nhờ vậy F5 hay gửi link cho bạn bè vẫn giữ nguyên bộ lọc.

```text
GET /api/search/listings?keyword=gác&provinceId=1&districtId=5
    &priceTo=3000000&amenityIds=2,7&page=0&size=12&sort=price,asc
```

Spring tự ghép từng tham số vào trường cùng tên của `ListingSearchRequest`. `page` và `size` vào `Pageable`.

### 3.2. Các bước trong service

**Bước 1. `validate`** (dòng 126):

| Kiểm tra | Lỗi (đều 400) |
|---|---|
| Giá từ ≤ giá đến | `PRICE_RANGE_INVALID` |
| Diện tích từ ≤ diện tích đến | `AREA_RANGE_INVALID` |
| Từ khóa ≤ 100 ký tự | `KEYWORD_TOO_LONG` |
| Từ khóa không chứa `< > ; -- /*` | `KEYWORD_INVALID_CHARACTER` |
| Có quận phải có tỉnh, có phường phải có quận | `FILTER_COMBINATION_INVALID` |
| Tối đa 20 tiện ích | `TOO_MANY_AMENITY_FILTERS` |
| Kiểu sắp xếp nằm trong danh sách cho phép | `INVALID_SORT_FIELD` |

**Bước 2. Ghép điều kiện** (`buildSpecification`, dòng 170). Một `Specification` là một mảnh của mệnh đề `WHERE`:

```java
public static Specification<Listing> priceTo(BigDecimal priceTo) {
    return priceTo == null ? null
            : (root, query, cb) -> cb.lessThanOrEqualTo(root.get("price"), priceTo);
}
```

Người dùng không chọn giá thì hàm trả `null` và điều kiện bị bỏ qua. Cuối cùng `Specification.allOf(specs)` nối tất cả bằng `AND`.

Ba điều kiện luôn có, người dùng không tắt được: `alive()` (chưa xóa), `statusIn(publicStatuses)` (trạng thái công khai), `notExpired(now)` (chưa hết hạn).

**Bước 3. Chạy truy vấn.** Với ví dụ trên, SQL có ý nghĩa gần như sau (đã rút gọn):

```sql
SELECT * FROM listings l
WHERE l.deleted_at IS NULL
  AND l.status IN ('ACTIVE', 'NEED_REVIEW')
  AND (l.expired_at IS NULL OR l.expired_at > NOW())
  AND (LOWER(l.title) LIKE '%gác%' OR LOWER(l.description) LIKE '%gác%' OR LOWER(l.address_detail) LIKE '%gác%')
  AND l.price <= 3000000
  AND EXISTS (SELECT 1 FROM listing_amenities a WHERE a.listing_id = l.id AND a.amenity_id = 2)
  AND EXISTS (SELECT 1 FROM listing_amenities a WHERE a.listing_id = l.id AND a.amenity_id = 7)
ORDER BY (CASE WHEN l.is_promoted AND l.promoted_until > NOW() THEN l.promotion_priority ELSE 0 END) DESC,
         l.price ASC, l.id DESC
LIMIT 12 OFFSET 0;
```

Tập trạng thái công khai do `ListingVisibilityService` cấp: luôn có `ACTIVE`, còn `NEED_REVIEW` (cần duyệt lại) bật hay tắt theo cấu hình, mặc định là bật.

- Mỗi tiện ích là một `EXISTS`, nên tin phải có **đủ** mọi tiện ích đã chọn.
- Tin trả phí còn hạn đứng đầu, nhưng vẫn phải khớp bộ lọc.
- Xếp thêm theo `id` để hai tin cùng giá không đổi chỗ giữa các trang.
- Spring chạy thêm một câu `COUNT` để biết tổng số trang khi cần.

**Chống SQL injection:** giá trị người dùng nhập được truyền làm tham số, không nối vào chuỗi SQL.

**Bước 4. Đổi Entity thành DTO** bằng `listingMapper.toSummary(listing, false)`. `false` nghĩa là góc nhìn khách, không kèm lý do từ chối hay số ngày còn lại.

**Bước 5. Nếu đã đăng nhập:**

- `markFavorited`: gom id cả trang vào **một** truy vấn `IN (...)` để biết tin nào đã lưu.
- Phát `SearchPerformedEvent`. `SearchHistoryListener` nhận sau khi transaction xong và ghi `search_histories` trong transaction riêng, nên lỗi ghi lịch sử không làm hỏng kết quả tìm.

### 3.3. Dữ liệu ra

```json
{
  "success": true,
  "message": "Tìm thấy 37 tin đăng phù hợp",
  "data": {
    "items": [
      {
        "id": 101, "slug": "phong-tro-cau-giay", "title": "Phòng trọ Cầu Giấy",
        "categoryCode": "BOARDING_HOUSE", "price": 2500000, "area": 22,
        "shortAddress": "Dịch Vọng, Cầu Giấy, Hà Nội",
        "averageRating": 4.5, "promoted": true, "favoritedByMe": false
      }
    ],
    "page": 0, "size": 12, "totalElements": 37, "totalPages": 4, "first": true, "last": false
  }
}
```

Khách không có trường `favoritedByMe`. Không có kết quả thì trang gọi thêm `/api/listings/suggested` để gợi ý.

### 3.4. Hội đồng có thể hỏi

- **Vì sao dùng Specification?** Có hơn 20 bộ lọc tùy chọn. Viết sẵn truy vấn cho mọi tổ hợp là không thể.
- **Có bị N+1 không?** Phần "đã lưu" thì không, vì gom một truy vấn. Phần **ảnh bìa thì có**: `primaryThumbnail` truy vấn riêng cho từng tin. Trang 12 tin nên ảnh hưởng nhỏ. Cách sửa là lấy ảnh của cả trang bằng một truy vấn `IN`.
- **Dữ liệu lớn có chậm không?** Từ khóa dùng `LIKE '%...%'` nên không tận dụng được index thường. Hướng cải tiến là full-text search.

---

## 4. Đăng nhập, làm mới token, đăng xuất

File chính: [AuthServiceImpl.java](../backend_webtro/src/main/java/com/webtro/modules/auth/service/impl/AuthServiceImpl.java#L232). Frontend: [authSlice.js](../frontend_webtro/src/redux/authSlice.js), [axiosClient.js](../frontend_webtro/src/api/axiosClient.js), [tokenService.js](../frontend_webtro/src/services/tokenService.js).

### 4.1. Hai loại token

| | Access token | Refresh token |
|---|---|---|
| Là gì | JWT: chứa id, email, vai trò và chữ ký | Chuỗi UUID ngẫu nhiên, không chứa thông tin |
| Dùng để | Gọi mọi API | Chỉ để xin cặp token mới |
| Thời hạn mặc định | 15 phút | 1 ngày |
| Database | Không lưu | Lưu bản băm SHA-256 trong `refresh_tokens` |

**Vì sao cần hai token?** Access token đi kèm mọi request nên dễ lộ hơn, vì vậy cho sống ngắn. Refresh token giúp người dùng không phải đăng nhập lại mỗi 15 phút.

**JWT có bị sửa được không?** Ai cũng đọc được nội dung, nhưng sửa một ký tự là chữ ký sai và server từ chối. Vì vậy không để mật khẩu trong JWT.

### 4.2. `POST /api/auth/login`

Vào:

```json
{ "emailOrPhone": "an@example.com", "password": "MatKhau123" }
```

| Bước | Code làm gì | Sai thì |
|---|---|---|
| 1 | Đếm số lần sai trong Redis theo IP + định danh đã băm | Đã sai ≥ 5 lần: 429 |
| 2 | Đã sai ≥ 3 lần thì phải có `captchaToken` | 400 `CAPTCHA_REQUIRED` |
| 3 | Tìm người dùng theo email hoặc số điện thoại | Sang bước 4 |
| 4 | So mật khẩu bằng BCrypt | 401 `INVALID_CREDENTIALS` |
| 5 | Kiểm tra trạng thái: khóa, đã xóa, chưa xác thực | 403 |
| 6 | Xóa bộ đếm sai, ghi `last_login_at` | |
| 7 | Tạo `familyId` mới, tạo hai token | |

- **Sai email và sai mật khẩu báo cùng một lỗi**, để kẻ xấu không dò được email nào có tài khoản.
- **Kiểm tra khóa tài khoản sau khi mật khẩu đúng**, cũng vì lý do đó.
- **BCrypt** là băm một chiều có muối: hai người cùng mật khẩu vẫn ra hai chuỗi khác nhau.

Ra:

```json
{
  "accessToken": "eyJhbGciOi...",
  "refreshToken": "9f1c2d3e-...",
  "tokenType": "Bearer",
  "expiresIn": 900,
  "refreshExpiresIn": 86400,
  "user": { "id": 42, "fullName": "Nguyễn Văn An", "role": "ROLE_TENANT", "status": "ACTIVE" }
}
```

Frontend lưu hai token vào `localStorage`, còn `user` vào Redux để hiển thị menu theo vai trò.

### 4.3. `POST /api/auth/refresh`

Người dùng không bấm gì. Axios tự gọi API này:

```mermaid
sequenceDiagram
    participant P as Trang web
    participant X as axiosClient
    participant B as Backend
    P->>X: gọi API bất kỳ
    X->>B: access token đã hết hạn
    B-->>X: 401
    X->>B: POST /auth/refresh {refreshToken}
    B-->>X: cặp token mới
    X->>B: gửi lại request ban đầu
    B-->>P: dữ liệu
```

**Nhiều request cùng bị 401 thì sao?** Biến `isRefreshing` chỉ cho một request đi làm mới. Các request khác xếp hàng trong `pendingQueue` và chạy tiếp khi có token mới. Nếu không có hàng đợi, request thứ hai gửi lại token vừa bị hủy.

**Backend xử lý** (dòng 305):

1. Giới hạn 20 lần/phút theo IP.
2. Băm token gửi lên rồi tìm trong `refresh_tokens`.
3. Kiểm tra hết hạn.
4. Kiểm tra token **đã bị hủy chưa**.
5. Chưa hủy: đánh dấu token cũ là `ROTATED`, tạo token mới cùng `familyId`.

Ví dụ xoay vòng trong bảng:

| id | family_id | parent_id | revoked_reason |
|---|---|---|---|
| 1 | F1 | | `ROTATED` |
| 2 | F1 | 1 | `ROTATED` |
| 3 | F1 | 2 | (đang dùng) |

**Phát hiện đánh cắp:** token số 1 đã dùng rồi mà xuất hiện lại, nghĩa là có hai bên cùng giữ nó. Server không biết ai là kẻ trộm nên **chủ đích** là hủy cả họ F1. Dùng lại trong vòng 10 giây thì chỉ báo lỗi, vì có thể do mạng gửi trùng.

> **Lỗi hiện tại:** dòng 331 hủy cả họ rồi dòng 332 ném lỗi. `@Transactional` gặp lỗi thì hoàn tác, nên việc hủy cũng mất. Cách sửa: thêm `noRollbackFor = BusinessException.class`, giống `verifyEmail` ở dòng 507.

### 4.4. `POST /api/auth/logout`

Gửi `refreshToken` trong body và access token trong header:

1. Hủy cả họ refresh token trong MySQL.
2. Ghi `bl:<jti>` vào Redis, sống đúng bằng thời gian còn lại của access token.
3. Trả 204. Frontend xóa token và phiên chatbot.

**Vì sao cần danh sách đen?** Server không lưu access token nên không có gì để xóa. Danh sách đen là cách từ chối một JWT chưa hết hạn. Redis hỏng thì hệ thống coi mọi token là đã bị thu hồi: an toàn nhưng người dùng tạm bị xem như khách.

---

## 5. Yêu cầu thuê phòng: `POST /api/rental-requests`

| | |
|---|---|
| Ai gọi được | Chỉ `TENANT` |
| Màn hình | [RentalRequestDialog.jsx](../frontend_webtro/src/components/rental/RentalRequestDialog.jsx) |
| Controller | [RentalRequestController.java](../backend_webtro/src/main/java/com/webtro/modules/rental/controller/RentalRequestController.java) |
| Service | [RentalRequestServiceImpl.create](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L55) |
| Bảng ghi | `rental_requests`, `notifications` |

### 5.1. Vòng đời

```mermaid
stateDiagram-v2
    [*] --> PENDING: người thuê gửi
    PENDING --> APPROVED: chủ trọ duyệt
    PENDING --> REJECTED: chủ trọ từ chối
    PENDING --> CANCELLED: người thuê hủy
    APPROVED --> REJECTED: chủ trọ từ chối
    APPROVED --> CANCELLED: người thuê hủy
    APPROVED --> RENTED: chủ trọ xác nhận đã thuê
    RENTED --> CHECKED_OUT: trả phòng
```

### 5.2. Dữ liệu vào

```json
{ "listingId": 12, "desiredViewingDate": "2026-12-25" }
```

Chỉ có hai trường. `tenantId` lấy từ token. Phòng thật (`rentalUnitId`) và chủ trọ do server tra từ tin.

### 5.3. Các bước

| Dòng | Kiểm tra | Lỗi |
|---|---|---|
| 56 | Tin tồn tại | Không tìm thấy |
| 58 | Không phải tin của mình | 422 `CONTACT_FORBIDDEN_SELF` |
| 62 | Tin `ACTIVE` và đang công khai | 409 `RENTAL_LISTING_UNAVAILABLE` |
| 66 | Người đăng có hồ sơ chủ trọ | 422 `RENTAL_NOT_SUPPORTED_FOR_ROOMMATE` |
| 69 | Ngày xem không ở quá khứ, tính theo giờ Việt Nam | 400 |
| 72 | Chưa có yêu cầu `PENDING`, `APPROVED`, `RENTED` cho tin này | 409 `RENTAL_REQUEST_ALREADY_OPEN` |
| 84 | `saveAndFlush`: ghi ngay xuống MySQL | Trùng khóa: 409 như trên |
| 90 | Tạo thông báo cho chủ trọ | |

Ra: mã **201** và `RentalRequestResponse`:

```json
{
  "id": 88, "listingId": 12, "rentalUnitId": 7, "rentalUnitName": "Phòng 201",
  "listingTitle": "Phòng trọ Cầu Giấy", "listingPrice": 2500000,
  "tenantId": 42, "tenantName": "Nguyễn Văn An",
  "desiredViewingDate": "2026-12-25", "status": "PENDING"
}
```

### 5.4. Chống gửi trùng hai lớp

Người dùng bấm hai lần thật nhanh:

| Thời điểm | Request A | Request B |
|---|---|---|
| 1 | Hỏi: có yêu cầu mở chưa? Chưa | |
| 2 | | Hỏi: có yêu cầu mở chưa? Chưa |
| 3 | Lưu thành công | |
| 4 | | Lưu: MySQL báo trùng, trả 409 |

Lớp 1 (dòng 72) cho thông báo rõ ràng trong trường hợp thường. Lớp 2 là khóa `UNIQUE` trong database, chặn trường hợp chạy song song.

Nhưng người dùng vẫn phải được gửi lại sau khi hủy, nên không thể `UNIQUE(listing_id, tenant_id)` đơn giản. Migration [V23](../backend_webtro/src/main/resources/db/migration/V23__add_rental_requests.sql) dùng **cột tự tính**:

```sql
open_listing_id = CASE WHEN status IN ('PENDING','APPROVED','RENTED') THEN listing_id ELSE NULL END
UNIQUE (open_listing_id, open_tenant_id)
```

(đã rút gọn điều kiện `deleted_at IS NULL`.) MySQL cho phép nhiều `NULL` trong `UNIQUE`. Yêu cầu đã hủy có giá trị `NULL` nên không chặn yêu cầu mới.

Cùng kỹ thuật này bảo đảm mỗi tin chỉ có một người đang thuê, và mỗi người chỉ đang thuê một phòng.

**Vì sao phải `saveAndFlush`?** `save` thường để dành lệnh SQL tới cuối transaction, khi đó lỗi trùng khóa xảy ra ngoài khối `try/catch`.

### 5.5. Các API đi kèm

| API | Dữ liệu | Điểm chính |
|---|---|---|
| `GET /api/rental-requests/my` | `?status=PENDING&page=0` | Chỉ trả yêu cầu của người trong token |
| `PUT /api/rental-requests/{id}/viewing-date` | `{"desiredViewingDate": "..."}` | Chỉ khi `PENDING` |
| `PUT /api/rental-requests/{id}/cancel` | Không có body | Đã duyệt thì phải hủy trước ngày xem **ít nhất 2 ngày** |

Hai API sửa đều khóa dòng bằng `findAliveByIdForUpdate`. Nếu người thuê hủy đúng lúc chủ trọ duyệt, một bên phải chờ, sau đó thấy trạng thái mới và bị từ chối nếu không hợp lệ.

Khi chủ trọ xác nhận đã thuê (`confirmRented`), hệ thống từ chối các yêu cầu đang chờ khác của tin đó và hủy các yêu cầu đang chờ khác của người thuê đó.

---

## 6. Đánh giá: `POST /api/listings/{id}/reviews`

| | |
|---|---|
| Ai gọi được | `TENANT`, `LANDLORD`, `ADMIN`; phải từng thuê phòng |
| Màn hình | [ListingDetailPage.jsx](../frontend_webtro/src/pages/public/ListingDetailPage.jsx) |
| Service | [ReviewServiceImpl.createReview](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ReviewServiceImpl.java#L166) |
| Tính điểm | [ReviewRatingRecalculator.java](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/ReviewRatingRecalculator.java) |
| Bảng ghi | `reviews`, `rental_units`, `listings`, `landlord_profiles`, `notifications` |

### 6.1. Tin khác phòng

Một **phòng** (`rental_units`) có thể được đăng nhiều lần, mỗi lần là một **tin** (`listings`). Đánh giá gắn với phòng, nên chủ trọ đăng tin mới không xóa được điểm xấu cũ.

### 6.2. Dữ liệu vào

```json
{ "rating": 5, "content": "Phòng sạch, chủ trọ thân thiện, đúng mô tả." }
```

`@Valid` kiểm tra: sao từ 1 đến 5; nội dung nếu có phải dài 10–2000 ký tự và không chứa HTML.

### 6.3. Các bước

| Dòng | Việc | Lỗi |
|---|---|---|
| 167 | Tối đa 10 lần gọi/ngày | 429 |
| 169 | Từ tin tìm ra phòng | 404 |
| 171 | Không đánh giá phòng của mình | 422 |
| 174 | Từ 2 sao trở xuống phải có nội dung; quét từ cấm; bỏ HTML | 400 hoặc 422 |
| 176 | **Khóa** hồ sơ chủ trọ rồi khóa phòng | |
| 177 | Chưa từng đánh giá phòng này | 409 |
| 181 | Có yêu cầu thuê `RENTED` hoặc `CHECKED_OUT` ở phòng này | 422 `REVIEW_RENTAL_REQUIRED` |
| 195 | Lưu đánh giá | Trùng khóa: 409 |
| 200 | Tính lại điểm | |
| 202 | Báo cho chủ trọ | |

Ra: mã **201**, gồm đánh giá vừa tạo và điểm mới (`listingAverageRating`, `listingReviewCount`, `landlordAverageRating`).

### 6.4. Điểm được tính và lan đi đâu

`recalc()` tính lại từ đầu:

1. Đếm và cộng sao của mọi đánh giá `VISIBLE` của **phòng**, ra điểm phòng.
2. Ghi điểm vào `rental_units`, rồi **chép sang mọi tin** của phòng.
3. Đếm và cộng sao của mọi phòng thuộc **chủ trọ**, ghi vào `landlord_profiles`.

**Vì sao chép điểm sang tin?** Trang tìm kiếm đọc điểm có sẵn, không phải tính trung bình cho từng tin.

**Vì sao tính lại từ đầu thay vì cộng dồn?** Cộng dồn sai một lần là sai mãi. Tính lại thì tự đúng.

### 6.5. Vì sao phải khóa

Phòng đang có 1 đánh giá 5 sao. A chấm 1 sao, B chấm 3 sao cùng lúc:

- **Không khóa:** A tính (5+1)/2 = 3,0. B chưa thấy A nên tính (5+3)/2 = 4,0 và ghi đè. Kết quả 4,0 là **sai**.
- **Có khóa:** B chờ A xong rồi mới tính (5+1+3)/3 = 3,0. **Đúng.**

**Vì sao khóa chủ trọ trước, phòng sau?** Hai người đánh giá hai phòng khác nhau của cùng chủ trọ. Nếu mỗi người khóa phòng của mình trước rồi cùng cần tính điểm chủ trọ, họ chờ nhau mãi (deadlock). Khóa chủ trọ trước thì họ xếp hàng ngay từ đầu.

Câu đếm và cộng dùng `LOCK IN SHARE MODE` để thấy dữ liệu mới nhất đã commit, không phải ảnh chụp từ đầu transaction.

### 6.6. API đi kèm

| API | Vai trò |
|---|---|
| `GET /api/listings/{id}/reviews/eligibility` | Cho frontend biết có nên hiện nút đánh giá. Khi gửi thật, backend vẫn kiểm tra lại |
| `PUT /api/reviews/{id}` | Tác giả sửa, rồi tính lại điểm |
| `DELETE /api/reviews/{id}` | Tác giả xóa mềm, có thể đánh giá lại. Kiểm duyệt viên thì chỉ ẩn và phải có lý do |

Đánh giá lại được sau khi xóa nhờ cột `active_marker`: đang dùng là `1`, đã xóa là `NULL`, với khóa `UNIQUE(user_id, rental_unit_id, active_marker)`. Ý tưởng giống mục 5.4.

---

## 7. Nhắn tin: `POST /api/conversations/{id}/messages`

| | |
|---|---|
| Ai gọi được | `TENANT`, `LANDLORD`, `ADMIN`; phải thuộc hội thoại |
| Màn hình | [MessagesPage.jsx](../frontend_webtro/src/pages/tenant/MessagesPage.jsx#L162) |
| Service | [ConversationServiceImpl.sendMessage](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ConversationServiceImpl.java#L168) |
| Thời gian thực | [ChatWebSocketRegistry.java](../backend_webtro/src/main/java/com/webtro/modules/interaction/websocket/ChatWebSocketRegistry.java), [chatSocketService.js](../frontend_webtro/src/services/chatSocketService.js) |
| Bảng ghi | `messages`, `conversations` |

### 7.1. Hai kênh song song

- **REST** để *gửi*: có kiểm tra, lưu database, trả lỗi rõ ràng.
- **WebSocket** để *nhận*: server chủ động đẩy xuống, người nhận không phải tải lại trang.

Client không gửi nội dung tin qua WebSocket. Nó chỉ gửi yêu cầu theo dõi hội thoại.

### 7.2. Tạo hội thoại trước: `POST /api/conversations`

```json
{ "listingId": 12, "initialMessage": "Phòng còn không ạ?" }
```

Server kiểm tra: tin công khai, không phải tin của mình, người gửi không bị hạn chế, chủ trọ không tắt chat. Mỗi cặp (tin, người thuê) chỉ có một hội thoại, đã có thì dùng lại.

### 7.3. Mở WebSocket

```mermaid
sequenceDiagram
    participant A as Trình duyệt người thuê
    participant S as Backend
    participant B as Trình duyệt chủ trọ
    A->>S: mở /ws/chat?token=...
    B->>S: mở /ws/chat?token=...
    Note over S: Kiểm tra token, ghi kết nối vào sổ theo userId
    B->>S: {"type":"SUBSCRIBE","conversationId":9}
    S-->>B: {"type":"SUBSCRIBED","conversationId":9}
    A->>S: REST POST /api/conversations/9/messages
    S->>S: lưu MySQL và commit
    S-->>A: 201 + tin nhắn
    S-->>B: WebSocket MESSAGE_CREATED
```

- Token nằm trên URL vì trình duyệt không cho đặt header khi mở WebSocket.
- `SUBSCRIBE` được kiểm tra quyền, nên không nghe lén được hội thoại người khác.

### 7.4. Gửi tin: các bước

Vào: `{ "content": "Sáng thứ 7 em qua xem ạ" }`

| Dòng | Việc | Lỗi |
|---|---|---|
| 169 | `requireMember`: là người thuê hoặc chủ của tin | 404 hoặc 403 |
| 170 | Không bị hạn chế liên hệ | 403 |
| 174 | Tối đa 30 tin/phút | 429 |
| 176 | Quét từ cấm, bỏ HTML | 422 |
| 248 | Lưu `messages` với `is_read = false` | |
| 256–267 | Cập nhật `conversations`: tin cuối, tổng số tin, số chưa đọc của bên kia | |
| 275 | Đăng ký việc đẩy WebSocket **sau khi commit** | |

Lần đầu chủ trọ trả lời, code ghi thêm `first_response_at`.

Ra: mã **201**:

```json
{
  "id": 701, "conversationId": 9, "senderId": 42, "senderName": "Nguyễn Văn An",
  "sentByMe": true, "content": "Sáng thứ 7 em qua xem ạ", "sentAt": "2026-12-19T08:30:00Z"
}
```

### 7.5. Hai sự kiện WebSocket

| Sự kiện | Gửi cho | Frontend làm gì |
|---|---|---|
| `MESSAGE_CREATED` | Kết nối đang mở hội thoại đó | Thêm tin vào khung chat, gọi API đánh dấu đã đọc |
| `CONVERSATION_UPDATED` | Mọi kết nối của cả hai người, ở bất kỳ trang nào | Cập nhật số chưa đọc, hiện thông báo nổi |

Người gửi nhận cùng một tin hai lần: từ REST và từ WebSocket. `upsertMessage` so theo `id` nên không hiện trùng.

Gói `MESSAGE_CREATED` dựng theo góc nhìn người gửi nên `sentByMe` luôn là `true`. Frontend tính lại bằng cách so `senderId` với id của mình.

### 7.6. Vì sao đẩy sau khi commit

Đẩy trước mà commit lỗi thì người nhận thấy một tin không tồn tại. Vì vậy `runAfterCommit` chỉ đẩy khi database đã lưu chắc chắn.

**Người nhận offline thì sao?** Tin vẫn ở MySQL. Khi mở lại trang, frontend tải bằng REST. Khi rớt mạng, client nối lại sau 2 giây và tải bù.

---

## 8. Các điểm yếu cần biết trước

Đây là kết quả đọc code. Lỗi 5 đã sửa ngày 22/12/2026, lỗi 1 đã sửa ngày 24/12/2026, các mục còn lại chưa sửa.

| # | Vấn đề | Vị trí | Hướng sửa |
|---|---|---|---|
| 1 | ~~"3,5 triệu" bị hiểu thành 35 triệu vì dấu phẩy bị xóa~~ **Đã sửa 24/12/2026**: đọc đúng số thập phân, "rưỡi", "2tr500"; khoảng giá "từ 3tr đến 5củ" ra đủ giá sàn 3 triệu và giá trần 5 triệu | [PriceNormalizer.java](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/normalizer/PriceNormalizer.java), hàm `normalizeRange` | Đã làm |
| 2 | Phát hiện token dùng lại nhưng việc thu hồi bị hoàn tác | `AuthServiceImpl` dòng 304, 331 | `noRollbackFor` |
| 3 | Captcha chỉ kiểm tra "có gửi chuỗi", không xác minh với nhà cung cấp. Gửi chuỗi bất kỳ là qua | `AuthServiceImpl` dòng 248 | Gọi API xác minh captcha |
| 4 | `failed_login_count` tăng rồi ném lỗi nên không được lưu. Khóa 15 phút vẫn chạy vì dùng Redis | `AuthServiceImpl` dòng 231, 782 | `noRollbackFor` |
| 5 | ~~Chatbot nói "đã ghi nhận đặt lịch" nhưng không tạo yêu cầu nào~~ **Đã sửa 22/12/2026**: bot hướng dẫn bấm nút "Thuê phòng" | `ChatOrchestrator.handleBooking` | Đã làm |
| 6 | Ảnh bìa bị N+1 khi tìm kiếm | `ListingMapper.primaryThumbnail` | Lấy ảnh cả trang một lần |
| 7 | Số tin chưa đọc đọc rồi cộng, không khóa. Hai tin gửi cùng lúc có thể đếm thiếu | `ConversationServiceImpl` dòng 258–263 | `UPDATE ... SET x = x + 1` |
| 8 | Gọi AI tới 12 giây khi đang mở transaction, có thể giữ kết nối database | `ChatbotServiceImpl` dòng 97, 155 | Gọi AI ngoài transaction |
| 9 | Danh sách WebSocket nằm trong RAM của một server | `ChatWebSocketRegistry` | Redis Pub/Sub khi chạy nhiều server |
| 10 | Token ở `localStorage` nên lỗi XSS có thể đọc được | `tokenService.js` | Cookie `HttpOnly` cho refresh token |

**Cách trả lời khi bị hỏi:** nêu vấn đề, nói hệ quả, nói cách sửa. Ví dụ: "Phần này nhóm em chưa xử lý trường hợp nhiều server. Hiện chạy một server nên chưa ảnh hưởng. Khi mở rộng, nhóm em sẽ dùng Redis Pub/Sub."

---

## 9. Khái niệm cần thuộc

| Khái niệm | Nghĩa ngắn gọn | Gặp ở |
|---|---|---|
| DTO | Object chỉ để chở dữ liệu vào và ra | Mọi API |
| Transaction | Nhóm lệnh thành công hết hoặc hoàn tác hết | Mọi API ghi |
| Race condition | Hai request chạy cùng lúc làm sai dữ liệu | Mục 5.4, 6.5 |
| Khóa dòng | Người sau phải chờ người trước xong | Mục 5.5, 6.5 |
| Deadlock | Hai bên chờ nhau mãi | Mục 6.5 |
| N+1 | Lặp truy vấn cho từng dòng thay vì gom một lần | Mục 3.4 |
| Rate limit | Giới hạn số lần gọi theo thời gian | Mục 1.5 |
| Xóa mềm | Ghi `deleted_at`, không xóa dòng thật | Mục 3.2, 6.6 |
| JWT | Token có chữ ký, server không cần lưu | Mục 4.1 |
| WebSocket | Kết nối mở liên tục, server tự đẩy dữ liệu | Mục 7 |
| Intent, entity | Ý định và chi tiết trong câu | Mục 2.5 |

### Mã HTTP trong dự án

| Mã | Nghĩa | Ví dụ |
|---|---|---|
| 200, 201, 204 | Thành công, đã tạo mới, không có nội dung | Tìm kiếm, gửi đánh giá, đăng xuất |
| 400 | Dữ liệu gửi sai | Giá từ lớn hơn giá đến |
| 401 | Chưa đăng nhập hoặc token hỏng | Access token hết hạn |
| 403 | Biết bạn là ai nhưng không cho phép | Đọc hội thoại người khác |
| 404 | Không tìm thấy | Tin đã xóa |
| 409 | Xung đột với dữ liệu đang có | Gửi trùng yêu cầu thuê |
| 422 | Đúng định dạng nhưng sai quy tắc nghiệp vụ | Chưa thuê mà đánh giá |
| 429 | Gọi quá nhiều | Spam chatbot |

---

## 10. Các API còn lại của User

Các API này đơn giản hơn, đi đúng khung ở mục 1.

| API | Việc | Điểm đáng nhớ |
|---|---|---|
| `POST /api/auth/register` | Đăng ký | Tài khoản ở trạng thái `PENDING_VERIFY`, gửi email xác thực |
| `POST /api/auth/verify-email` | Xác thực email | Dùng `noRollbackFor` để lưu số lần nhập sai mã |
| `POST /api/auth/forgot-password` | Quên mật khẩu | Luôn báo thành công dù email không tồn tại |
| `POST /api/auth/reset-password`, `/change-password` | Đặt lại, đổi mật khẩu | Giới hạn 5 lần/giờ |
| `GET`, `PUT /api/users/me` | Xem, sửa hồ sơ | Id lấy từ token |
| `PATCH /api/users/me/contact` | Sửa liên hệ | Số điện thoại không được trùng |
| `POST`, `DELETE /api/users/me/avatar` | Ảnh đại diện | Gửi dạng `multipart/form-data`, không phải JSON |
| `GET /api/listings/{id}` | Chi tiết tin | Tin ẩn trả 404 với người ngoài, không tiết lộ là tin có tồn tại |
| `GET /api/listings/{id}/related` | Tin liên quan | Cùng tỉnh, giá lệch tối đa 30%, chấm điểm giống nhau |
| `GET /api/listings/suggested` | Gợi ý tin | Module gợi ý |
| `POST`, `GET`, `DELETE /api/favorites` | Lưu tin | Trùng trả 409; phát event cho module gợi ý |
| `GET`, `DELETE /api/history/views` | Lịch sử xem | Ghi bằng event khi xem tin |
| `GET`, `DELETE /api/search/histories` | Lịch sử tìm kiếm | Ghi bằng event khi tìm |
| `POST /api/listings/{id}/comments`, `/api/comments/{id}/reply` | Bình luận, trả lời | 5 bình luận/phút, quét từ cấm |
| `POST`, `DELETE /api/users/{id}/follow` | Theo dõi chủ trọ | Không tự theo dõi mình |
| `GET`, `PUT /api/notifications...` | Thông báo | Có tùy chọn bật/tắt theo loại |
| `POST /api/reports` | Báo cáo vi phạm | Nhận ảnh bằng chứng |
| `POST /api/listings` | Đăng tin ở ghép | Người thuê chỉ đăng được loại `ROOMMATE` |

### Cách học đề xuất

1. Mở trình duyệt, bật tab **Network** của DevTools.
2. Thao tác thật, ví dụ gửi một câu cho chatbot.
3. Xem **Payload** và **Response**, so với JSON trong tài liệu này.
4. Đặt breakpoint ở service tương ứng rồi chạy lại để thấy dữ liệu đổi dạng.
5. Kể lại luồng mà không nhìn tài liệu.
