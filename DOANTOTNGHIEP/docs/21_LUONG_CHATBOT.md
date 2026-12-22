# Luồng chatbot tìm phòng: một câu hỏi đi qua những đâu

Tài liệu đi theo đúng thứ tự code chạy: khung chat → backend → module AI → quay lại backend → khung chat.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: `tenant1` (id **9**) hỏi *"tìm phòng ở Cầu Giấy dưới 3 triệu"*.
- File này tập trung vào **chuỗi gọi hàm**. Phần giải thích ý tưởng và câu hỏi bảo vệ xem [15_GIAI_THICH_CHI_TIET_API_USER.md, mục 2](15_GIAI_THICH_CHI_TIET_API_USER.md).

**Mục lục**

1. [Nhìn nhanh toàn luồng](#1-nhìn-nhanh-toàn-luồng)
2. [Các thành phần](#2-các-thành-phần)
3. [Chặng 1: Khung chat gửi câu hỏi](#3-chặng-1-khung-chat-gửi-câu-hỏi)
4. [Chặng 2: Backend chuẩn bị](#4-chặng-2-backend-chuẩn-bị)
5. [Chặng 3: Chọn ai trả lời](#5-chặng-3-chọn-ai-trả-lời)
6. [Chặng 4: Module AI xử lý](#6-chặng-4-module-ai-xử-lý)
7. [Chặng 5: Backend kiểm tra lại và lưu](#7-chặng-5-backend-kiểm-tra-lại-và-lưu)
8. [Khi có thành phần bị hỏng](#8-khi-có-thành-phần-bị-hỏng)
9. [Bảng mã lỗi](#9-bảng-mã-lỗi)
10. [Điểm cần biết](#10-điểm-cần-biết)
11. [Tự debug](#11-tự-debug)

---

## 1. Nhìn nhanh toàn luồng

API chính: **`POST /api/ai/chatbot/message`**. Khách chưa đăng nhập cũng dùng được.

```text
ChatbotWidget.send()
 └ POST /api/ai/chatbot/message
    └ ChatbotController.sendMessage(request, principal)
       └ ChatbotServiceImpl.handleMessage(request, principal)
          ├ resolveConversation(...)                    → ChatbotConversationRepository
          ├ RuleBasedChatbotEngine.interpret(...)       → luật từ khóa đoán ý định
          ├ AiChatbotClient.chat(sessionId, message, 9)
          │   └ POST http://chatbot-api:8080/api/v1/chat          ← sang module AI
          │      └ ChatOrchestrator.handle(request)
          │         ├ ContextService.load(sessionId)              → Redis
          │         ├ LocalNluServiceImpl.parse(message)          → POST chatbot-nlu/nlu (PhoBERT)
          │         ├ EntityNormalizer.normalize(...)
          │         ├ ContextService.apply(...)                   → gộp với lượt trước
          │         ├ RetrievalService.search(...)
          │         │   └ BackendRoomSource.search(...)           → GET /api/search/listings  ← gọi ngược backend
          │         ├ NlgService.generate(...)                    → Gemini (không phải lúc nào cũng gọi)
          │         └ ContextService.save(ctx)                    → Redis
          ├ visibleItems(rooms)                         → đọc lại phòng từ MySQL
          └ lưu hội thoại và 2 tin nhắn                 → ChatbotConversationRepository, ChatbotMessageRepository
```

Điểm dễ nhầm: backend gọi module AI, rồi module AI **gọi ngược lại** API tìm kiếm của chính backend. Module AI không đọc thẳng database của web.

---

## 2. Các thành phần

Các container tham gia:

| Container | Là gì |
|---|---|
| `webtro-backend` | Backend chính (Spring Boot) |
| `webtro-chatbot-api` | Module AI (Spring Boot riêng), điều phối cuộc chat |
| `webtro-chatbot-nlu` | PhoBERT (Python), hiểu câu tiếng Việt |
| `webtro-chatbot-redis` | Nhớ ngữ cảnh chat trong 30 phút |
| `webtro-chatbot-mysql` | Bảng phụ của module AI: điểm mốc, nhật ký chat |
| Gemini | API của Google, viết câu trả lời tự nhiên |

Các lớp chính:

| Lớp | Vai trò |
|---|---|
| [ChatbotWidget.jsx](../frontend_webtro/src/components/chatbot/ChatbotWidget.jsx) | Khung chat góc phải |
| [ChatbotController](../backend_webtro/src/main/java/com/webtro/modules/ai/controller/ChatbotController.java) | API |
| [ChatbotServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java) | Điều phối phía backend |
| [RuleBasedChatbotEngine](../backend_webtro/src/main/java/com/webtro/modules/ai/engine/RuleBasedChatbotEngine.java) | Chatbot theo luật: từ nhạy cảm, thuật ngữ, câu mẫu |
| [AiChatbotClient](../backend_webtro/src/main/java/com/webtro/modules/ai/engine/AiChatbotClient.java) | Gọi HTTP sang module AI |
| [ChatOrchestrator](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/ChatOrchestrator.java) | Điều phối phía module AI |

---

## 3. Chặng 1: Khung chat gửi câu hỏi

[send()](../frontend_webtro/src/components/chatbot/ChatbotWidget.jsx#L77):

```json
{
  "conversationId": null,
  "sessionId": "3c7d9e0b-2f45-4a18-9e61-5d02b8a7c134",
  "message": "tìm phòng ở Cầu Giấy dưới 3 triệu",
  "resetContext": true
}
```

| Trường | Ý nghĩa |
|---|---|
| `conversationId` | Backend trả về ở lượt trước, gửi lại để nối tiếp |
| `sessionId` | Mã riêng của tab trình duyệt, để nhận ra khách chưa có tài khoản |
| `resetContext` | Gửi ở tin đầu tiên hoặc sau khi bấm "Bắt đầu lại", để bot quên điều kiện cũ |

---

## 4. Chặng 2: Backend chuẩn bị

[handleMessage, dòng 98](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L98)

| Dòng | Lời gọi | Khi không đạt |
|---|---|---|
| 99 | `support.ensureEnabled(AI_CHATBOT_ENABLED)`: admin có bật chatbot không | 503 `AI_MODULE_DISABLED` |
| 104 | Khách thì phải có `sessionId` | 400 |
| 110 | `HtmlSanitizer.stripAllHtml(message)` | 400 `CHATBOT_MESSAGE_EMPTY` nếu rỗng |
| 114 | Tối đa 500 ký tự | 400 `CHATBOT_MESSAGE_TOO_LONG` |
| 122 | `checkLimit("chatbot", "u:9", 30, 1 phút)` | 429 `CHATBOT_RATE_LIMIT` |
| 131 | `resolveConversation(request, 9, sessionId, reset)` | 403 nếu hội thoại của người khác |
| 134 | `engine.interpret(message, prior, reset)`, tối đa 3 giây | 503 `AI_SERVICE_UNAVAILABLE` |

`resolveConversation` ([dòng 408](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L408)) tìm hội thoại theo `conversationId`, rồi theo `sessionId`, không có thì tạo mới. Khách đang chat mà đăng nhập thì hội thoại được gắn vào tài khoản.

---

## 5. Chặng 3: Chọn ai trả lời

Dòng 147–163. Luật chạy trước để **phân loại**, nhưng đa số câu do AI trả lời.

| Tình huống | Ai trả lời |
|---|---|
| Có từ nhạy cảm (`SENSITIVE`) | Luật từ chối ngay, **không** gửi sang AI |
| Hỏi nghĩa thuật ngữ ("cọc là gì") | Luật, định nghĩa có sẵn |
| Chào hỏi, cách đăng tin, câu hỏi chung, và AI không có gì cụ thể | Luật, câu mẫu (`preferRuleReply`) |
| **Mọi câu còn lại** | **Module AI** |
| Module AI không phản hồi | Báo lỗi, không tìm phòng bằng luật |

Backend gọi [AiChatbotClient.chat(sessionId, message, userId)](../backend_webtro/src/main/java/com/webtro/modules/ai/engine/AiChatbotClient.java#L69), chờ tối đa 12 giây:

```json
{ "session_id": "3c7d9e0b-...", "message": "tìm phòng ở Cầu Giấy dưới 3 triệu", "user_id": 9 }
```

---

## 6. Chặng 4: Module AI xử lý

[ChatOrchestrator.handle, dòng 107](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/ChatOrchestrator.java#L107)

### 6.1. Đọc ngữ cảnh

`contextService.load(sessionId)` đọc Redis khóa `chat:session:<sessionId>`: bộ lọc đang dùng (`activeFilters`) và id các phòng vừa gợi ý (`lastResultIds`).

### 6.2. Hiểu câu (NLU)

`nluService.parse(message)` gửi câu tới PhoBERT. Kết quả minh họa:

```json
{
  "intent": "search_room", "confidence": 0.97,
  "entities": [
    { "label": "LOCATION", "text": "Cầu Giấy" },
    { "label": "PRICE_MAX", "text": "3 triệu" }
  ]
}
```

- **Intent** là ý định: người dùng muốn làm gì.
- **Entity** là chi tiết: ở đâu, giá bao nhiêu.

Sau đó `normalizer.normalize(...)` đổi chữ thành dữ liệu, ví dụ "3 triệu" → `3000000`.

### 6.3. Sửa ý định bị nhận nhầm

Dòng 122–166 có vài luật sửa lỗi của mô hình. Ví dụ "phòng ở Cầu Giấy có máy giặt" có thể bị hiểu là hỏi chi tiết một phòng. Câu không nhắc phòng nào mà có khu vực hoặc giá thì đổi thành tìm phòng.

### 6.4. Gộp với lượt trước

`contextService.apply(ctx, nlu, message)`:

| Lượt | Người dùng nói | Bộ lọc sau khi gộp |
|---|---|---|
| 1 | "tìm phòng Cầu Giấy dưới 3 triệu" | Cầu Giấy, ≤ 3.000.000 |
| 2 | "có máy giặt" | Cầu Giấy, ≤ 3.000.000, máy giặt |
| 3 | "rẻ hơn nữa" | Cầu Giấy, ≤ 2.400.000, máy giặt (giảm 20%) |

Chỉ câu tìm hoặc lọc mới đổi bộ lọc. Bảng giả định mô hình nhận đúng ý định từng câu.

### 6.5. Rẽ nhánh theo ý định

| Intent | Hàm | Làm gì |
|---|---|---|
| `search_room`, `refine_search` | `handleSearch` | Tìm phòng (mục 6.6) |
| `room_detail` | `handleRoomDetail` | Trả lời về một phòng cụ thể |
| `compare_rooms` | `handleCompare` | So sánh từ 2 phòng |
| `calculate_cost` | `handleCalculateCost` | Tiền phòng + điện, nước, dịch vụ ước tính cố định |
| `book_appointment` | `handleBooking` | Hướng dẫn bấm nút "Thuê phòng", không tự đặt lịch |
| `policy_inquiry`, `out_of_scope` | `simpleReply` | Câu cố định |

### 6.6. Tìm phòng

[handleSearch, dòng 218](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/service/ChatOrchestrator.java#L218):

1. Chưa có khu vực, giá hay điểm mốc → hỏi lại (`CLARIFY`), dừng ở đây.
2. `retrievalService.search(filters, limit, utilities)` → [BackendRoomSource.search](../AI_Module/Module-AI-CHATBOT/chatbot/src/main/java/com/roomfinder/chat/listing/BackendRoomSource.java#L114):

```text
GET /api/search/listings?page=0&size=100&sort=price,asc
    &priceTo=3000000&provinceId=...&districtId=...&categoryCode=...
```

3. Tự sắp lại theo giá, vì API tìm kiếm luôn đẩy tin trả phí lên đầu. Rồi lấy chi tiết từng tin song song.
4. Không có kết quả thì **nới dần**: tăng giá 15% → gấp đôi bán kính → bỏ tiện ích của các lượt trước, giữ tiện ích vừa nói → bỏ hết tiện ích → chỉ giữ khu vực, tối đa 3 phòng.
5. Câu có từ mô tả ("yên tĩnh", "thoáng") thì xếp lại theo độ giống về nghĩa. Người đã đăng nhập thì có thể xếp theo sở thích.
6. Giữ 5 phòng đầu, đồng thời giữ **tổng số phòng thật sự khớp**. Tổng này lấy từ `totalElements` của chính lần gọi API tìm kiếm, không tốn thêm lần gọi nào.

### 6.7. Viết câu trả lời

| `path` | Khi nào | Ai viết |
|---|---|---|
| `FAST` | Độ tin cậy ≥ 0,90, có phòng, không phải nới, không cần tư vấn. Không có phòng nào cũng vào đây | Câu mẫu |
| `LLM` | Các trường hợp tìm phòng còn lại | Gemini |
| `TEMPLATE` | Gemini lỗi, hoặc bịa hai lần liên tiếp | Câu mẫu |
| `CLARIFY` | Thiếu thông tin | Câu hỏi lại |

Câu mẫu nói **tổng số phòng khớp**, không phải số phòng đem ra gợi ý (`listReply`):

| Trường hợp | Câu trả lời |
|---|---|
| Khớp 13 phòng, gợi ý 5 | "Mình tìm được 13 phòng phù hợp với yêu cầu của bạn (…). Đây là 5 phòng rẻ nhất:" |
| Khớp 3 phòng | "Mình tìm được 3 phòng phù hợp với yêu cầu của bạn (…). Bạn xem thử nhé:" |
| Tìm quanh điểm mốc, quá 100 tin trong khung | "Mình tìm được ít nhất N phòng… Đây là 5 phòng gần nhất:" |

Trước 22/12/2026, hễ khớp từ 5 phòng trở lên bot luôn nói "tìm được 5 phòng". Khi dùng Gemini, tổng số cũng được ghi vào dữ liệu gửi đi (`[SỐ PHÒNG KHỚP]`).

`HallucinationValidator.validate(output, rooms)` kiểm tra câu của Gemini: mọi mã `[#id]` và mọi số tiền phải khớp danh sách phòng. Sai thì viết lại một lần, sai nữa thì dùng câu mẫu.

---

## 7. Chặng 5: Backend kiểm tra lại và lưu

**Kiểm tra lại phòng**, [visibleItems(rooms), dòng 354](../backend_webtro/src/main/java/com/webtro/modules/ai/service/impl/ChatbotServiceImpl.java#L354):

1. Lấy id các phòng AI trả về.
2. `listingData.getAttributes(ids)`: đọc lại từ MySQL trong một lần.
3. Bỏ tin không còn công khai.
4. Dựng thẻ phòng bằng tiêu đề và giá **trong database**, không dùng số của AI.

Bước này cần thiết vì module AI nhớ phòng của lượt trước và giữ bản đệm chi tiết 5 phút. Trong lúc đó tin có thể đã bị ẩn hoặc đổi giá.

**Lưu** (dòng 244–275): cập nhật `chatbot_conversations`, thêm **hai** dòng `chatbot_messages`: một của `USER`, một của `BOT`. Trang quản trị xem nhật ký AI từ đây.

**Đường dẫn "Xem tất cả"** dựng bằng `aiSearchUrl(ai.searchParams())`. Module AI gửi kèm `search_params`, là đúng bộ lọc nó đã dùng để tìm (`BackendRoomSource.webSearchParams`): khu vực đã đổi ra mã tỉnh, quận, phường; có tiện ích, loại phòng, giá sau khi nới, và `sort=price,asc`. Tìm theo bán kính quanh điểm mốc thì không có nút, vì trang tìm kiếm chưa lọc được theo bán kính.

**Trả về** `reply`, `listings`, `searchUrl`, `disclaimer`, `conversationId`. Khung chat hiện đủ các thẻ phòng được trả về (tối đa 5), kèm nút "Xem tất cả kết quả trên trang Tìm kiếm". `totalResults` là tổng số phòng khớp, không phải số thẻ.

---

## 8. Khi có thành phần bị hỏng

| Hỏng cái gì | Chuyện gì xảy ra |
|---|---|
| PhoBERT lỗi hoặc quá 800 ms | Dùng Gemini để hiểu câu; Gemini cũng lỗi thì dùng luật từ khóa |
| Gemini lỗi, hết lượt, hoặc chưa có khóa API | Dùng câu mẫu (`TEMPLATE`), vẫn có danh sách phòng |
| Redis của module AI | Vẫn trả lời, nhưng không nhớ lượt trước |
| Cả module AI | Báo "trợ lý tìm phòng đang gặp sự cố"; câu chào và câu hỏi chung vẫn trả lời được |

Máy của bạn hiện **chưa có `GEMINI_API_KEY`** trong `.env`, nên câu trả lời đều là câu mẫu. Đây là bình thường, không phải lỗi.

---

## 9. Bảng mã lỗi

| Mã lỗi | HTTP | Khi nào |
|---|---|---|
| `CHATBOT_MESSAGE_EMPTY` | 400 | Câu rỗng sau khi bỏ HTML |
| `CHATBOT_MESSAGE_TOO_LONG` | 400 | Quá 500 ký tự |
| `CHATBOT_RATE_LIMIT` | 429 | Quá 30 câu/phút |
| `CHATBOT_CONVERSATION_NOT_FOUND` | 404 | `conversationId` không tồn tại |
| `FORBIDDEN` | 403 | Hội thoại của người khác |
| `AI_MODULE_DISABLED` | 503 | Admin tắt chatbot |
| `AI_SERVICE_UNAVAILABLE` | 503 | Bộ luật chạy quá 3 giây |

Module AI sập **không** trả mã lỗi: API vẫn trả 200 với câu xin lỗi trong `reply`.

---

## 10. Điểm cần biết

**Đã sửa ngày 22/12/2026:**

- **Chatbot nói đã đặt lịch nhưng thật ra không đặt.** Giờ bot nói rõ không đặt thay được và hướng dẫn bấm thẻ phòng → nút **"Thuê phòng"** → chọn ngày xem.
- **Nút "Xem tất cả kết quả" ra danh sách khác bot.** Trước đây khu vực bị đổi thành từ khóa, tiện ích và loại phòng bị bỏ. Giờ đường dẫn mang đúng bộ lọc mà module AI đã dùng (xem mục 7). Thứ tự vẫn có thể khác vì trang tìm kiếm luôn đưa tin trả phí lên đầu.

**Còn lại, thấy khi đọc code, chưa chạy thử riêng:**

1. **Transaction mở suốt lúc chờ AI.** `handleMessage` có `@Transactional` và gọi AI bên trong, nên có thể giữ một kết nối database tới 12 giây. Nhiều người chat cùng lúc có thể làm cạn kết nối.
2. **Chưa kiểm tra diện tích và tiện ích** trong câu Gemini viết, mới kiểm tra mã phòng và số tiền.

---

## 11. Tự debug

VS Code của bạn đang gắn vào `webtro-backend`, nên chỉ dừng được ở code backend. Module AI chạy trong container khác, xem bằng log.

| Làm gì | Breakpoint (`ChatbotServiceImpl`) | Xem biến |
|---|---|---|
| Hỏi "tìm phòng ở Cầu Giấy dưới 3 triệu" | Dòng 131 | `userId`, `sessionId`, `reset` |
| (chạy tiếp) | Dòng 147 | `result.intent`, `result.slots` |
| (chạy tiếp) | Dòng 160 | `ai.intent`, `ai.path`, `ai.activeFilters`, `ai.rooms` |
| (chạy tiếp) | Dòng 188 | `listings`, `reply` |
| Hỏi "cọc là gì" | Dòng 150 | `handledByRule = true` |

**Lưu ý khi dừng:** module AI gọi ngược lại backend trong lúc backend đang chờ nó, và chỉ chờ 3 giây. Vì vậy đừng đặt breakpoint ở `ListingSearchServiceImpl` khi đang thử chatbot, nếu không AI sẽ báo lỗi.

Xem log của module AI:

```bash
docker logs -f webtro-chatbot-api
docker logs -f webtro-chatbot-nlu
```
