# Luồng nhắn tin với chủ trọ: HTTP để gửi, WebSocket để nhận

Tài liệu đi theo đúng thứ tự code chạy: giao diện → API → controller → service → repository → đẩy tin realtime.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: `tenant1` (id **9**) nhắn cho `landlord1` (id **3**) về tin **462**, hội thoại **50**. Id hội thoại trên máy bạn sẽ khác.
- Phần token và bộ lọc JWT xem [16_LUONG_THUE_PHONG.md, mục 3.3](16_LUONG_THUE_PHONG.md#33-bộ-lọc-jwt).

**Mục lục**

1. [Nhìn nhanh toàn luồng](#1-nhìn-nhanh-toàn-luồng)
2. [Các lớp tham gia](#2-các-lớp-tham-gia)
3. [Bước 0: Mở kết nối WebSocket](#3-bước-0-mở-kết-nối-websocket)
4. [Bước 1: Tạo hội thoại](#4-bước-1-tạo-hội-thoại)
5. [Bước 2: Mở trang tin nhắn](#5-bước-2-mở-trang-tin-nhắn)
6. [Bước 3: Gửi tin](#6-bước-3-gửi-tin)
7. [Bước 4: Bên kia nhận tin](#7-bước-4-bên-kia-nhận-tin)
8. [Bước 5: Đánh dấu đã đọc](#8-bước-5-đánh-dấu-đã-đọc)
9. [Mất mạng và khóa tài khoản](#9-mất-mạng-và-khóa-tài-khoản)
10. [Bảng mã lỗi](#10-bảng-mã-lỗi)
11. [Điểm cần biết](#11-điểm-cần-biết)
12. [Tự debug](#12-tự-debug)

---

## 1. Nhìn nhanh toàn luồng

Có hai kênh chạy song song:

| Kênh | Dùng để | Vì sao |
|---|---|---|
| **HTTP** (`POST /api/conversations...`) | **Gửi** tin, tải tin cũ | Kiểm tra quyền, lỗi, transaction như mọi API khác |
| **WebSocket** (`/ws/chat`) | **Nhận** tin mới ngay | HTTP chỉ trả lời khi được hỏi; WebSocket cho server chủ động đẩy |

```text
tenant1 gõ tin ──POST──► backend ──lưu DB──► commit ──WebSocket──► landlord1 thấy ngay
```

Mỗi cặp **(tin đăng, người thuê)** có đúng một hội thoại. Hỏi hai phòng của cùng chủ trọ là hai hội thoại.

---

## 2. Các lớp tham gia

**Frontend**

| File | Vai trò |
|---|---|
| [ListingDetailPage.jsx](../frontend_webtro/src/pages/public/ListingDetailPage.jsx) | Nút "Nhắn tin cho chủ trọ", gửi tin đầu tiên |
| [MessagesPage.jsx](../frontend_webtro/src/pages/tenant/MessagesPage.jsx) | Trang tin nhắn, dùng chung cho người thuê và chủ trọ |
| [conversationApi.js](../frontend_webtro/src/api/conversationApi.js) | Các API HTTP |
| [chatSocketService.js](../frontend_webtro/src/services/chatSocketService.js) | Một kết nối WebSocket dùng chung cho cả ứng dụng |
| [useChatRealtime.js](../frontend_webtro/src/hooks/useChatRealtime.js) | Mở kết nối khi đăng nhập, cập nhật số chưa đọc |

**Backend**

| Lớp | Vai trò |
|---|---|
| [ConversationController](../backend_webtro/src/main/java/com/webtro/modules/interaction/controller/ConversationController.java) | API HTTP |
| [ConversationServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ConversationServiceImpl.java) | Nghiệp vụ |
| [ConversationRepository](../backend_webtro/src/main/java/com/webtro/modules/interaction/repository/ConversationRepository.java), [MessageRepository](../backend_webtro/src/main/java/com/webtro/modules/interaction/repository/MessageRepository.java) | Bảng `conversations`, `messages` |
| [ChatWebSocketAuthInterceptor](../backend_webtro/src/main/java/com/webtro/modules/interaction/websocket/ChatWebSocketAuthInterceptor.java) | Kiểm tra token khi mở kết nối |
| [ChatWebSocketHandler](../backend_webtro/src/main/java/com/webtro/modules/interaction/websocket/ChatWebSocketHandler.java) | Xử lý gói tin client gửi lên |
| [ChatWebSocketRegistry](../backend_webtro/src/main/java/com/webtro/modules/interaction/websocket/ChatWebSocketRegistry.java) | Sổ ghi ai đang kết nối, và gửi tin tới họ |

Bảng `conversations` không có cột chủ trọ. Hàm `landlordIdOf` lấy chủ trọ từ chủ của tin đăng.

---

## 3. Bước 0: Mở kết nối WebSocket

Chạy ngay khi đăng nhập, chưa cần vào trang tin nhắn.

```text
useChatRealtime (khi isAuthenticated = true)
 ├ dispatch(fetchUnreadMessages())                 → số chưa đọc ban đầu, qua HTTP
 └ chatSocket.connect(9)
    └ open(): token hết hạn thì làm mới trước
       └ new WebSocket("ws://.../ws/chat?token=<accessToken>")
          └ ChatWebSocketAuthInterceptor.beforeHandshake(...)     → đọc token, lưu userId = 9
             └ ChatWebSocketHandler.afterConnectionEstablished(session)
                └ registry.registerUser(session, 9)
```

**Vì sao token nằm trên URL?** WebSocket của trình duyệt không cho gắn header `Authorization`.

`ChatWebSocketRegistry` giữ hai cuốn sổ trong bộ nhớ:

| Sổ | Khóa | Dùng khi |
|---|---|---|
| `sessionsByUser` | id người dùng | Báo có tin mới, dù họ đang ở trang nào |
| `sessionsByConversation` | id hội thoại | Đẩy nội dung tin cho người **đang mở** hội thoại đó |

---

## 4. Bước 1: Tạo hội thoại

Bấm **"Nhắn tin cho chủ trọ"** → hộp thoại có sẵn câu mẫu → [submitFirstMessage](../frontend_webtro/src/pages/public/ListingDetailPage.jsx#L235):

```text
conversationApi.createConversation({ listingId: 462, initialMessage: "..." })
 └ POST /api/conversations
    └ ConversationController.create(request, user)
       └ ConversationServiceImpl.createConversation(request, 9)
          ├ rateLimitService.checkLimit("conversation", "9", 20, 1 giờ)
          ├ listingGateway.getBrief(462)
          ├ userGateway.isContactRestricted(9)
          ├ userGateway.isLandlordChatEnabled(3)
          ├ scanAndSanitize(initialMessage)
          └ persistConversationMessage(462, 9, 3, message)
             ├ findByListingIdAndTenantIdAndDeletedAtIsNull(462, 9)   → có thì dùng lại
             ├ conversationRepository.save(...)                       → chưa có thì tạo
             └ appendMessage(conversation, 9, message)
```

[createConversation](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ConversationServiceImpl.java#L107) kiểm tra:

| Dòng | Điều kiện | Khi không đạt |
|---|---|---|
| 108 | Tối đa 20 lần/giờ | 429 `RATE_LIMIT_EXCEEDED` |
| 112 | Tin đang hiện công khai | 422 `LISTING_NOT_ACTIVE` |
| 115 | Không phải tin của mình | 422 `CONTACT_FORBIDDEN_SELF` |
| 118 | Không bị hạn chế liên hệ | 403 `CONTACT_RESTRICTED_SPAM` |
| 121 | Chủ trọ có bật chat | 422 `CHAT_DISABLED_BY_LANDLORD` |
| 124 | Không có từ cấm | 422 `BANNED_KEYWORD_DETECTED` |

`@Valid` ở controller còn yêu cầu tin đầu tiên dài 10–2000 ký tự.

Kết quả là **201** nếu tạo mới, **200** nếu hội thoại đã có (tin được gắn thêm vào hội thoại cũ). Sau đó frontend chuyển tới `/tai-khoan/tin-nhan?conversationId=50`.

---

## 5. Bước 2: Mở trang tin nhắn

| Thứ tự | Lời gọi | Kết quả |
|---|---|---|
| 1 | `GET /api/conversations` → `listConversations(9, "ALL", false, null, pageable)` → `findAccessible(...)` | Danh sách bên trái |
| 2 | `GET /api/conversations/50/messages?sort=createdAt,desc` → `listMessages(50, 9, pageable)` | 50 tin gần nhất |
| 3 | `POST /api/conversations/50/read` → `markRead(50, 9)` | Xóa số chưa đọc |
| 4 | WebSocket: `{"type":"SUBSCRIBE","conversationId":50}` | Đăng ký nhận tin của hội thoại này |

Ở bước 4, [ChatWebSocketHandler.handleTextMessage](../backend_webtro/src/main/java/com/webtro/modules/interaction/websocket/ChatWebSocketHandler.java#L48) gọi `conversationService.assertConversationMember(50, 9)` trước khi đăng ký. Không phải thành viên thì trả `CONVERSATION_FORBIDDEN`, nên không thể nghe lén hội thoại của người khác.

Chuyển sang hội thoại khác thì frontend gửi `UNSUBSCRIBE` cái cũ.

---

## 6. Bước 3: Gửi tin

```text
handleSend()
 └ conversationApi.sendMessage(50, { content: "Phòng còn không ạ?" })
    └ POST /api/conversations/50/messages
       └ ConversationController.sendMessage(50, request, user)
          └ ConversationServiceImpl.sendMessage(50, request, 9)
             ├ requireMember(50, 9)                                → 403 nếu không phải thành viên
             ├ userGateway.isContactRestricted(9)
             ├ rateLimitService.checkLimit("message", "9", 30, 1 phút)
             ├ scanAndSanitize(content)                            → từ cấm, bỏ HTML
             └ appendMessage(conversation, 9, content)
```

[appendMessage](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ConversationServiceImpl.java#L241) là hàm trung tâm, dùng chung cho cả tin đầu tiên và các tin sau:

| Dòng | Làm gì |
|---|---|
| 242 | Giới hạn độ dài tin, tối đa 2000 ký tự |
| 248 | `messageRepository.save(...)`: `INSERT` vào `messages` |
| 256–258 | Cập nhật giờ tin cuối, 200 ký tự xem trước, tổng số tin |
| 261 | Người thuê gửi → `landlordUnreadCount + 1` |
| 263 | Chủ trọ gửi → `tenantUnreadCount + 1` |
| 265 | Chủ trọ trả lời **lần đầu** → ghi `firstResponseAt` |
| 275 | Hẹn đẩy `MESSAGE_CREATED` sau khi commit |
| 276 | Hẹn đẩy `CONVERSATION_UPDATED` sau khi commit |

**Vì sao phải đợi commit?** Nếu đẩy ngay mà transaction bị hoàn tác, bên kia sẽ thấy một tin không có thật. `runAfterCommit` (dòng 303) đăng ký việc gửi vào `TransactionSynchronization.afterCommit()`.

Khi chạy thử: tenant1 gửi thì `landlordUnread = 1, messageCount = 1`; landlord1 trả lời thì `tenantUnread = 1, messageCount = 2`.

---

## 7. Bước 4: Bên kia nhận tin

Sau commit, server đẩy hai loại sự kiện:

| Sự kiện | Gửi tới | Hàm | Frontend làm gì |
|---|---|---|---|
| `MESSAGE_CREATED` | Kết nối đang mở hội thoại 50 | `publishMessage(50, message)` | Thêm bong bóng chat |
| `CONVERSATION_UPDATED` | **Mọi** kết nối của cả hai người | `publishConversationUpdate(userId, view, totalUnread)` | Đưa hội thoại lên đầu, cập nhật số trên menu, hiện thông báo nổi |

```json
{ "type": "MESSAGE_CREATED", "conversationId": 50,
  "message": { "id": 812, "senderId": 9, "content": "Phòng còn không ạ?" } }
```

Vài chi tiết:

- **Người gửi cũng nhận lại tin của mình** qua WebSocket. `upsertMessage` so theo `id` nên không bị hiện hai lần.
- **`sentByMe` do frontend tính lại** từ `senderId`, vì server gửi cùng một gói cho cả hai người.
- **Thông báo nổi chỉ hiện khi không mở đúng hội thoại đó**, xem `isViewingConversation` trong `useChatRealtime`.
- Gửi vào một kết nối phải `synchronized (session)`, vì `sendMessage` không an toàn khi nhiều luồng cùng gọi.

---

## 8. Bước 5: Đánh dấu đã đọc

[markRead(50, userId)](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ConversationServiceImpl.java#L185) được gọi khi mở hội thoại, và mỗi khi có tin tới lúc đang mở:

1. Lấy tin của hội thoại, đặt `isRead = true` cho tin của **người kia**.
2. Đặt bộ đếm chưa đọc của mình về 0.
3. Đẩy `CONVERSATION_UPDATED` để các tab và thiết bị khác của mình cũng hết báo đỏ.

---

## 9. Mất mạng và khóa tài khoản

- **Mất mạng:** sau 2 giây `scheduleReconnect` kết nối lại, gửi lại `SUBSCRIBE`, rồi gọi `onReconnect` để tải lại qua HTTP những tin đã lỡ. Tin không mất vì đã nằm trong database.
- **Tài khoản bị khóa:** [ChatSessionRevokeListener](../backend_webtro/src/main/java/com/webtro/modules/interaction/listener/ChatSessionRevokeListener.java) gọi `registry.closeUserSessions(userId, ...)` để đóng mọi kết nối.

---

## 10. Bảng mã lỗi

| Mã lỗi | HTTP | Khi nào |
|---|---|---|
| `CONVERSATION_NOT_FOUND` | 404 | Không có hội thoại |
| `CONVERSATION_FORBIDDEN` | 403 | Không phải thành viên |
| `LISTING_NOT_ACTIVE` | 422 | Tin không còn công khai (chỉ khi tạo hội thoại) |
| `CONTACT_FORBIDDEN_SELF` | 422 | Nhắn cho tin của mình |
| `CHAT_DISABLED_BY_LANDLORD` | 422 | Chủ trọ tắt chat |
| `CONTACT_RESTRICTED_SPAM` | 403 | Bị hạn chế liên hệ |
| `BANNED_KEYWORD_DETECTED` | 422 | Có từ cấm |
| `RATE_LIMIT_EXCEEDED` | 429 | Quá 30 tin/phút hoặc 20 lần tạo/giờ |

---

## 11. Điểm cần biết

- **Tin đóng rồi vẫn nhắn tiếp được** trong hội thoại cũ. Chỉ bước tạo hội thoại mới kiểm tra trạng thái tin. Tin bị xóa thì không còn tìm ra chủ trọ, nên chủ trọ không nhắn được nữa.
- **Sổ kết nối nằm trong bộ nhớ**, nên chỉ đúng khi chạy một backend. Chạy nhiều backend thì cần Redis Pub/Sub hoặc tương tự.
- **Người nhận không online thì không có email hay thông báo riêng.** Họ thấy số chưa đọc ở lần đăng nhập sau.
- **Chưa có chỗ nào đặt `contact_restricted_until`**, nên nhánh `CONTACT_RESTRICTED_SPAM` hiện không xảy ra.
- **Bộ đếm chưa đọc không khóa dòng.** Hai tin tới đúng cùng lúc có thể chỉ cộng một. Tôi suy ra từ code, chưa chạy thử.

---

## 12. Tự debug

Mở hai cửa sổ: thường đăng nhập `tenant1`, ẩn danh đăng nhập `landlord1`. Cả hai vào trang tin nhắn.

| Làm gì | Breakpoint | Xem biến |
|---|---|---|
| Đăng nhập | `ChatWebSocketAuthInterceptor` dòng 38 | `claims` |
| Mở một hội thoại | `ChatWebSocketHandler` dòng 82 | `conversationId`, `userId` |
| Bấm "Nhắn tin cho chủ trọ" | `ConversationServiceImpl` dòng 126 | `listing`, `message` |
| Gửi tin | `ConversationServiceImpl` dòng 271 | `c.landlordUnreadCount`, `c.messageCount` |
| (chạy tiếp) | `ChatWebSocketRegistry` dòng 102 | `conversationId`, `message` |

Trong trình duyệt, mở DevTools → **Network** → **WS** → `chat` → **Messages** để thấy từng gói tin đi và về.
