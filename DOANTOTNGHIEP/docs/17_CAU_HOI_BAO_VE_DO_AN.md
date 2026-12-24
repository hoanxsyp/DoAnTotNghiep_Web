# 17. Bộ câu hỏi dự kiến khi bảo vệ đồ án (kèm lời giải đã kiểm chứng)

> **Phạm vi:** các chức năng chính của WebTro: đăng tin và kiểm duyệt, báo cáo vi phạm, tìm kiếm và gợi ý, AI định giá, chatbot, thanh toán đẩy tin, tương tác (bình luận, đánh giá, chat, theo dõi), yêu cầu thuê phòng, bảo mật và job nền. **Không** đi vào đăng nhập, đăng xuất, sửa hồ sơ, gửi mail.
>
> **Cách đọc:** mỗi câu có phần *Trả lời* và nguồn kiểm chứng:
> - **[Code]**: đọc trực tiếp từ mã nguồn `backend_webtro` (đường dẫn tính từ `backend_webtro/src/main/java/com/webtro/`).
> - **[Chạy thật]**: đã gọi API trên hệ thống chạy thật rồi đối chiếu DB ngày 23/12/2026.
> - **[DB]**: số liệu đọc từ cơ sở dữ liệu đang chạy.
>
> **Môi trường chạy thật:** `docker compose` gồm MySQL 8.4, Redis, MailHog, backend, frontend và các dịch vụ AI (`rental-api` LightGBM, `recommendation-api`, `chatbot-api`, `chatbot-nlu`). Thanh toán dùng chế độ `SANDBOX`, **không** chạy cổng VNPay thật. Các dịch vụ AI có chạy nhưng chatbot AI **không trả lời được** trong môi trường này (timeout, xem mục 6.2) và gợi ý rơi về engine Java (xem mục 4.5). Câu nào bị ảnh hưởng đều có ghi chú.
>
> **Nguyên tắc:** chỗ nào chưa kiểm chứng thì ghi rõ "chưa kiểm chứng". Mục 11 liệt kê các hạn chế đã tìm thấy khi chạy thật; đọc kỹ trước khi bảo vệ.

---

## Mục lục
1. Kiến trúc và phân quyền
2. Đăng tin và duyệt tin
3. Kiểm duyệt, báo cáo, từ khóa cấm
4. Tìm kiếm và gợi ý
5. AI định giá
6. Chatbot
7. Thanh toán và đẩy tin
8. Tương tác: bình luận, đánh giá, yêu thích, theo dõi, chat
9. Yêu cầu thuê phòng
10. Bảo mật, job nền, vận hành
11. Hạn chế đã biết (kèm cách trả lời)

---

## 1. Kiến trúc và phân quyền

### 1.1. Tin đăng có những trạng thái nào và đi qua nhau thế nào?

**Trả lời:** Có 11 trạng thái: `DRAFT, PENDING, ACTIVE, REJECTED, HIDDEN, EXPIRED, CLOSED, RENTED, LOCKED, NEED_REVIEW, DELETED`. `ListingStateMachine` là cổng duy nhất để đổi trạng thái; chuyển sai sẽ ném lỗi 422 `LISTING_INVALID_TRANSITION`. **[Code]** `modules/listing/statemachine/ListingStateMachine.java`

| Sự kiện | Từ | Sang |
|---|---|---|
| Gửi duyệt | `DRAFT`, `REJECTED` | `PENDING` |
| Duyệt | `PENDING` | `ACTIVE` |
| Từ chối | `PENDING` | `REJECTED` |
| Chủ ẩn / hiện lại | `ACTIVE` / `HIDDEN` | `HIDDEN` / `ACTIVE` |
| Hệ thống tự ẩn | `ACTIVE`, `NEED_REVIEW` | `HIDDEN` |
| Đóng tin | `ACTIVE`, `HIDDEN` | `CLOSED` |
| Hết hạn | `ACTIVE`, `NEED_REVIEW` | `EXPIRED` |
| Gắn cờ / bỏ cờ cần kiểm tra | `ACTIVE` / `NEED_REVIEW` | `NEED_REVIEW` / `ACTIVE` |
| Khóa | `ACTIVE`, `NEED_REVIEW`, `HIDDEN`, `PENDING` | `LOCKED` |
| Mở khóa | `LOCKED` | `HIDDEN` |
| Gia hạn | `ACTIVE`, `EXPIRED` | `ACTIVE` |
| Xác nhận đã thuê / trả phòng | `ACTIVE` / `RENTED` | `RENTED` / `ACTIVE` |
| Sửa trường nhạy cảm | `ACTIVE` | `PENDING` |
| Xóa mềm | mọi trạng thái **trừ** `LOCKED`, `RENTED`, `DELETED` | `DELETED` |

### 1.2. Tin ở trạng thái nào thì người dùng thường nhìn thấy?

**Trả lời:** Chỉ `ACTIVE` và `NEED_REVIEW` (cấu hình `listing.need_review.publicly_visible = true`). **[Code]** `ListingVisibilityServiceImpl`

Kết quả chạy thật trên một tin đi qua các trạng thái:

| Trạng thái | Có trong tìm kiếm | Khách xem chi tiết | Chủ tin xem chi tiết |
|---|---|---|---|
| `DRAFT` | không | 404 | 200 |
| `PENDING` | không | 404 | 200 |
| `ACTIVE` | có | 200 | 200 |
| `NEED_REVIEW` | **có** | 200 | 200 |
| `LOCKED` | không | 404 | 200 |
| `HIDDEN` | không | 404 | 200 |
| `DELETED` | không | 404 | **404** |

Kiểm duyệt viên vẫn xem được tin đã xóa (HTTP 200). **[Chạy thật]**

---

## 2. Đăng tin và duyệt tin

### 2.1. Một tin mới đi qua những bước nào để được hiển thị?

**Trả lời:** tạo (luôn là `DRAFT`) → upload ảnh → gửi duyệt (`PENDING`) → kiểm duyệt viên duyệt (`ACTIVE`). Mọi tin đều phải qua hàng chờ kiểm duyệt; code ghi rõ đã bỏ cơ chế tự duyệt cho chủ trọ uy tín vì hai chủ trọ cùng vai trò lại đi hai luồng khác nhau. **[Code]** `ListingServiceImpl.submit`

Chạy thật: gửi duyệt khi chưa có ảnh bị chặn (400 `IMAGE_COUNT_MIN`); chủ trọ tự duyệt tin của mình bị 403; duyệt tin đã `ACTIVE` bị 409 `LISTING_ALREADY_APPROVED`. **[Chạy thật]**

### 2.2. Khi duyệt, hạn hiển thị được tính thế nào?

**Trả lời:** `publishedAt = now`, `expiredAt = now + số ngày hiển thị`. Mặc định `listing.display_days = 30`, người duyệt có thể chọn `displayDays` khác. Chạy thật cho ra đúng 30 ngày. **[Code]** `AdminListingServiceImpl.approve` **[DB]**

### 2.3. Hệ thống kiểm tra dữ liệu đầu vào khi đăng tin những gì?

**Trả lời:** Các giá trị mặc định lấy từ bảng `system_configs` (admin đổi được):
- Tiêu đề 10-150 ký tự, mô tả 30-3000 ký tự (400 `INVALID_TITLE_LENGTH`, `INVALID_DESCRIPTION_LENGTH`).
- Ngày có thể vào ở không được ở quá khứ (400 `INVALID_AVAILABLE_FROM`).
- Tin loại ở ghép (`ROOMMATE`) bắt buộc có giới tính, số người tối đa, số người hiện tại (400 `ROOMMATE_INFO_REQUIRED`).
- Ảnh: tối thiểu 1, tối đa 10, mỗi ảnh tối đa 5 MB, chỉ JPG, PNG, WEBP (file `.txt` bị 400 `IMAGE_INVALID_FORMAT`).
- Nội dung chữ bị gỡ toàn bộ thẻ HTML trước khi lưu (`HtmlSanitizer`).

**[Code]** `ListingServiceImpl` **[Chạy thật]**

### 2.4. TENANT có đăng tin được không?

**Trả lời:** Chỉ được đăng loại tìm người ở ghép (`ROOMMATE`). Đăng loại khác bị 403 `LISTING_FORBIDDEN` ("Người thuê chỉ được đăng tin loại tìm người ở ghép"). **[Chạy thật]**

### 2.5. Có giới hạn số tin đăng mỗi ngày không?

**Trả lời:** Có: `spam.listing.daily = 10`, tính cả tin nháp và tin đã xóa, áp dụng cho mọi người dùng như nhau. Chạy thật: tài khoản đã có 4 tin hôm nay tạo thêm được đúng 6 tin rồi bị HTTP 429 `LISTING_QUOTA_DAILY`. Ngoài ra còn giới hạn: gửi duyệt 20 lần/ngày, gia hạn 10 lần/ngày, upload ảnh 50 lần/giờ. **[Code]** **[Chạy thật]**

### 2.6. Hai tin ở cùng một địa chỉ thì sao?

**Trả lời:** Mỗi tin thuộc một "phòng" (`rental_units`). Tạo tin mới với cùng địa chỉ phòng đã có sẽ bị 409 `RENTAL_UNIT_DUPLICATE` ("Bạn đã có phòng ... ở địa chỉ này. Hãy chọn phòng có sẵn"). Muốn đăng lại phải chọn phòng có sẵn (`rentalUnitId`) hoặc dùng chức năng đăng lại phòng (`relist`). Đánh giá gắn theo phòng nên hiện trên mọi tin của phòng đó. **[Chạy thật]** **[Code]**

### 2.7. Sửa tin đang `ACTIVE` thì khi nào phải duyệt lại?

**Trả lời:** Chỉ khi đổi trường nhạy cảm: tiêu đề, mô tả, giá, địa chỉ (tỉnh, quận, phường, địa chỉ chi tiết). Đổi diện tích, số người tối đa, loại tin thì giữ nguyên `ACTIVE`.

Chạy thật: đổi diện tích 28 → 30 vẫn `ACTIVE`; đổi số người ở vẫn `ACTIVE`; đổi giá 4,2tr → 3,9tr chuyển `PENDING` và biến mất khỏi tìm kiếm cho đến khi duyệt lại. **[Code]** `ListingServiceImpl.update` **[Chạy thật]**

### 2.8. Tin bị từ chối thì chủ trọ làm gì?

**Trả lời:** Từ chối bắt buộc có lý do (không có lý do: 400). Tin sang `REJECTED`, chủ nhận thông báo. Gia hạn tin `REJECTED` bị 422 `LISTING_REJECTED_MUST_EDIT`; phải sửa rồi gửi duyệt lại (chạy thật: gửi lại thành `PENDING`). **[Chạy thật]**

### 2.9. Gia hạn tin hoạt động thế nào? Khi nào phải trả tiền?

**Trả lời:**
- Chủ trọ có `listing.renew.free_per_month = 2` lượt gia hạn miễn phí mỗi tháng. Hết lượt thì API trả HTTP 200 kèm thông tin cần thanh toán và danh sách gói (không phải lỗi).
- Tin của TENANT (ở ghép, không có hồ sơ chủ trọ) luôn gia hạn miễn phí và không giới hạn lượt.
- Hạn mới cộng từ hạn cũ nếu tin còn `ACTIVE` và chưa hết hạn, ngược lại tính từ hiện tại, cộng thêm 30 ngày.
- Tin `LOCKED` không gia hạn được (422 `LISTING_LOCKED_CANNOT_RENEW`).

**[Code]** `ListingServiceImpl.renew` (dòng 597-672)

### 2.10. Tin hết hạn như thế nào?

**Trả lời:** Job `ListingExpiryJob` chạy mỗi giờ (phút 10, UTC), chuyển `ACTIVE` và `NEED_REVIEW` quá `expired_at` sang `EXPIRED` qua state machine, mỗi tin trong transaction riêng, idempotent. Job nhắc `ListingExpiryReminderJob` chạy 08:00 UTC, nhắc ở mốc còn 3 ngày và 1 ngày. Tin `RENTED` không bị job này đụng tới. **[Code]**

### 2.11. Đếm lượt xem có chống gian lận không?

**Trả lời:** Có dedup bằng Redis theo (tin, người dùng hoặc IP băm) trong `view.dedup_minutes = 30` phút. Chạy thật: tenant1 xem cùng một tin 3 lần liên tiếp thì `view_count` chỉ tăng 1 (139 → 140); tenant2 xem thì tăng thêm 1. Lưu ý: bảng `view_histories` vẫn ghi cả 3 dòng (không dedup). **[Chạy thật]**

---

## 3. Kiểm duyệt, báo cáo, từ khóa cấm

### 3.1. Luồng báo cáo vi phạm đi thế nào?

**Trả lời:** người dùng báo cáo → tự gắn cờ nếu vượt ngưỡng → kiểm duyệt viên nhận xử lý và xử lý → hệ quả lên tin và chủ tin. **[Code]** `ModerationServiceImpl`

Ràng buộc khi tạo báo cáo (đều đã chạy thật):

| Tình huống | Kết quả |
|---|---|
| Chủ tin tự báo cáo tin của mình | 422 `REPORT_SELF_FORBIDDEN` |
| Lý do `OTHER` mà không có mô tả | 400 `REPORT_DESCRIPTION_REQUIRED` |
| Báo cáo trùng khi báo cáo cũ còn mở (cùng người, cùng đối tượng, cùng lý do) | 409 `REPORT_DUPLICATE` |
| Quá `spam.report.daily = 10` báo cáo/ngày | chặn (`REPORT_RATE_LIMIT`) |
| Có từ 5 báo cáo bị bác trong 30 ngày | chặn (`REPORT_RESTRICTED_ABUSE`) |

Hai dòng cuối đọc từ code, chưa chạy thật.

### 3.2. Khi nào tin bị gắn cờ `NEED_REVIEW`? Có bị ẩn khỏi người dùng không?

**Trả lời:** Khi có ít nhất 5 báo cáo `PENDING` từ ít nhất 5 tài khoản khác nhau trong 24 giờ (`moderation.autohide.report_count = 5`, `distinct_reporters = 5`, `window_hours = 24`). Chạy thật: 4 báo cáo đầu tin vẫn `ACTIVE`, báo cáo thứ 5 chuyển `NEED_REVIEW`. Hệ thống ghi một hành động hệ thống và báo kiểm duyệt viên (`REPORT_THRESHOLD`).

**Lưu ý dễ bị hỏi:** tên cấu hình là "autohide" nhưng thực tế chỉ **gắn cờ**; tin `NEED_REVIEW` **vẫn công khai** (chạy thật: vẫn xuất hiện trong tìm kiếm). Đây là chủ ý của thiết kế ("report không tự động gỡ tin, chỉ đánh dấu để soi"). **[Code]** `ModerationServiceImpl.maybeAutoFlag`, `ListingVisibilityServiceImpl` **[Chạy thật]**

### 3.3. Kiểm duyệt viên có những kết quả xử lý nào?

**Trả lời:**

| Kết quả | Tác động lên tin | Cảnh báo chủ tin | Báo cáo |
|---|---|---|---|
| `NO_VIOLATION` | bỏ cờ `NEED_REVIEW` | không | `REJECTED` |
| `MINOR_WARN` | giữ nguyên | có | `RESOLVED` |
| `MEDIUM_HIDE` | chuyển `HIDDEN` | có | `RESOLVED` |
| `SEVERE_LOCK` | chuyển `LOCKED` (chỉ Admin) | có | `RESOLVED` |

Chạy thật: kết quả khác `NO_VIOLATION` mà thiếu lời cảnh báo bị 400 `WARNING_REASON_REQUIRED`; chọn `MEDIUM_HIDE` kèm cảnh báo thì tin thành `HIDDEN`, cả 5 báo cáo của tin thành `RESOLVED` (tùy chọn `resolveRelated`), chủ tin nhận 1 cảnh báo; xử lý lại báo cáo đã đóng bị 409 `REPORT_ALREADY_RESOLVED`. **[Chạy thật]**

### 3.4. Hệ thống có gợi ý cho kiểm duyệt viên không?

**Trả lời:** Có, nhưng chỉ là heuristic: từ 5 báo cáo / 5 người → gợi ý `MEDIUM_HIDE`; có báo cáo mức `CRITICAL` → `SEVERE_LOCK`; chủ tin đã có từ 5 tin bị khóa trong 60 ngày → `SEVERE_LOCK` và đề xuất Admin khóa tài khoản (không tự khóa). **[Code]** `ModerationServiceImpl.recommend`

### 3.5. Cảnh báo tích lũy dẫn tới chế tài gì?

**Trả lời:** Từ 3 cảnh báo trong 30 ngày (`moderation.threshold.warning_count = 3`), chủ trọ bị đình chỉ đăng tin có thời hạn (`posting_restricted_until = now + 30 ngày`). Chạy thật: tạo 3 cảnh báo cho một chủ trọ → cột `posting_restricted_until` được đặt; chủ trọ đăng tin bị 403 `LISTING_POSTING_SUSPENDED`. Đây là chế tài tạm thời có ngày hết hạn, code ghi rõ đã bỏ nhánh cấm vĩnh viễn. **[Code]** **[Chạy thật]** (tôi đã gỡ đình chỉ này sau khi thử)

### 3.6. Tin bị khóa thì chủ tin làm được gì?

**Trả lời:** Admin khóa cần lý do và mức độ vi phạm. Tin `LOCKED`: sửa bị 422 `LISTING_LOCKED_CANNOT_EDIT`, gia hạn bị 422 `LISTING_LOCKED_CANNOT_RENEW`, xóa bị 422 `LISTING_LOCKED_CANNOT_DELETE`, không mua gói đẩy được. Admin mở khóa thì tin về `HIDDEN` (không về `ACTIVE`). **[Chạy thật]**

### 3.7. Từ khóa cấm hoạt động thế nào?

**Trả lời:** Bảng `banned_keywords` có mức `SEVERE`/`MILD` và phạm vi `LISTING`/`COMMENT`/`BOTH`. Văn bản được bỏ dấu và chuẩn hóa trước khi so khớp, nên "LỪA  ĐẢO" (chữ hoa, 2 dấu cách) và "lua dao" (không dấu) đều bị bắt. Hiện đang bật: `SEVERE+BOTH` 11 từ, `SEVERE+LISTING` 5 từ, `MILD+BOTH` 3 từ, `MILD+COMMENT` 1 từ. **[Code]** `BannedKeywordServiceImpl.scan` **[DB]** **[Chạy thật]**

| Nơi dùng | Hành vi |
|---|---|
| Bình luận | `SEVERE` bị chặn 422 `BANNED_KEYWORD_DETECTED`; `MILD` cho đăng nhưng bình luận chuyển `PENDING` chờ duyệt |
| Tin nhắn chat | quét phạm vi `BOTH`: mọi từ đang bật đều áp dụng; "chuyển khoản trước" bị chặn 422 |
| Đánh giá | quét phạm vi `COMMENT` |
| **Tin đăng** | **không quét** (xem mục 11, hạn chế số 3) |

---

## 4. Tìm kiếm và gợi ý

### 4.1. API tìm kiếm kiểm tra và giới hạn những gì?

**Trả lời:** `GET /api/search/listings`. Đã chạy thật:
- Giá từ > giá đến: 400 `PRICE_RANGE_INVALID`.
- Từ khóa chứa `;`, `<`, `>`, `--`, `/*`: 400 `KEYWORD_INVALID_CHARACTER`.
- Lọc quận mà thiếu tỉnh: 400 `FILTER_COMBINATION_INVALID`.
- Sắp xếp ngoài danh sách cho phép: 400 `INVALID_SORT_FIELD` (danh sách trắng).
- `size=1000` bị ép về 100.
- Chỉ trả tin công khai, còn hạn, chưa xóa. Tin `RENTED`, `HIDDEN`, `EXPIRED`, `CLOSED` không xuất hiện.

Từ khóa tìm theo `LIKE '%từ khóa%'` không phân biệt hoa thường trên tiêu đề, mô tả, địa chỉ chi tiết. **[Code]** `ListingSearchServiceImpl`, `ListingSpecifications` **[Chạy thật]**

### 4.2. Kết quả tìm kiếm được sắp xếp thế nào? Tin trả tiền được ưu tiên ra sao?

**Trả lời:** Điều kiện sắp xếp chính luôn là "tin đang đẩy còn hạn lên đầu": `CASE WHEN is_promoted AND promoted_until > now THEN priority ELSE 0 END DESC`, sau đó mới tới tiêu chí người dùng chọn, cuối cùng theo `id` để phân trang ổn định.

Chạy thật: sau khi thanh toán gói đẩy cho tin 143, tin này đứng đầu ở cả 3 truy vấn thử (lọc theo quận, theo tỉnh, theo từ khóa). Giá trị sort hợp lệ có dạng `price,asc`, `price,desc`, `area,desc`, `publishedAt,desc`... **[Code]** **[Chạy thật]**

### 4.3. Sắp xếp theo khoảng cách có chính xác không?

**Trả lời:** Chưa. Tham số `distance,asc` và mặc định `RELEVANCE` đều rơi về "mới nhất"; bộ lọc bán kính chỉ dùng bounding box. Chạy thật: thứ tự kết quả của `distance,asc` giống hệt mặc định. Code ghi chú rõ lý do: Criteria API thuần không sắp xếp chính xác theo hàm lượng giác. **[Code]** `ListingSpecifications` dòng 347-349 **[Chạy thật]**

### 4.4. "Tin liên quan" tính điểm thế nào?

**Trả lời:** Ứng viên: cùng tỉnh, công khai, còn hạn, giá trong khoảng ±30%. Điểm: cùng quận 0,40 (chỉ cùng tỉnh 0,10), cùng loại 0,35, giá chênh dưới 10% được 0,25 (dưới 20% được 0,15), diện tích tương đương 0,05; trần 1,0. Chạy thật cho điểm 1,0 và 0,75 kèm lý do hiển thị ("Cùng quận/huyện", "Cùng loại tin", ...). **[Code]** `ListingSearchServiceImpl.toRelatedItem` **[Chạy thật]**

### 4.5. Gợi ý cá nhân hóa dùng công thức gì?

**Trả lời:** Engine content-based (Java) với 8 số hạng: vị trí 0,22; giá 0,20; diện tích 0,12; loại 0,12; tiện ích 0,08; số người 0,08; giới tính 0,06 (chỉ tin ở ghép); độ mới 0,06 (trong 30 ngày), chia cho tổng trọng số áp dụng, nhân hệ số đẩy tin (trần 1,15). Hồ sơ người dùng dựng từ hành vi: xem tin trọng số 1, tìm kiếm 2, lưu tin 3. Tin vừa xem gần đây bị loại khỏi gợi ý. **[Code]** `ContentBasedRecommendationEngine`, `RecommendationServiceImpl`

Chạy thật: gợi ý trang chủ cho tenant1 trả HTTP 200 với 6 tin, `engine = JAVA`, hồ sơ dựng từ 7 lượt tìm kiếm; gợi ý "tin tương tự" cũng `engine = JAVA`. Theo code, với trang chủ hệ thống thử `recommendation-api` (Python) trước rồi mới về Java; `recommendation-api` đang chạy nhưng kết quả vẫn là Java. Chưa tìm ra nguyên nhân (log backend có lỗi `Broken pipe` ở endpoint nội bộ `/api/internal/ai/recommendation-listings`). Lần gọi lại sau khi tenant1 đã xem và tìm nhiều tin, trang chủ trả 0 tin (chưa điều tra; tin vừa xem bị loại khỏi gợi ý). Khách chưa đăng nhập gọi `/api/ai/recommendations` bị 401. **[Chạy thật]**

### 4.6. Người dùng có được thông báo tin mới phù hợp không?

**Trả lời:** Job `NewMatchingListingNotifyJob` chạy 07:30 UTC: với người dùng hoạt động trong 30 ngày, gửi tối đa 3 tin điểm khớp ≥ 0,65 xuất bản trong 24 giờ qua. Bản này dùng phiên bản "khớp hợp lý": khu vực 0,6 và giá 0,4; chống gửi trùng bằng cách kiểm tra đã gửi cùng link chưa. **[Code]** (chưa chạy thật vì job theo lịch)

---

## 5. AI định giá

### 5.1. Mô hình định giá là gì và đo độ chính xác thế nào?

**Trả lời:** LightGBM hồi quy giá thuê (đơn vị: triệu đồng/tháng) cho Hà Nội, một mô hình dùng chung cho mọi quận (`district` là một đặc trưng). Tham số: `learning_rate 0.05`, `max_depth 7`, `num_leaves 31`, `n_estimators 1000`. Đặc trưng: 15 số, 3 phân loại (`district`, `ward`, `room_type`), 11 nhị phân (điều hòa, thang máy, gác, ...), kèm đặc trưng thị trường (đơn giá trung vị khu vực, số mẫu, độ mới). Huấn luyện trên 5.175 mẫu, ngày 12/10/2026. **[DB]** `models/hanoi_all/metadata.json`

| Cách đo | MAE (triệu) | RMSE | R² | MAPE |
|---|---|---|---|---|
| Hold-out | 0,4488 | 0,6639 | 0,7487 | 15,23% |
| Tách theo thời gian (cutoff 17/06/2025) | 0,5992 | 0,8313 | 0,6006 | 15,98% |

Cross-validation chia theo nhóm tòa nhà (3.582 nhóm) để tránh rò rỉ: LightGBM R² 0,7142, Random Forest 0,6217, Ridge 0,5998. Vì vậy chọn LightGBM.

Sai số theo quận chênh lệch: thấp nhất Hai Bà Trưng (MAE 0,34), cao nhất Hoàn Kiếm (0,71) và Nam Từ Liêm (0,67).

### 5.2. Dữ liệu huấn luyện lấy từ đâu?

**Trả lời:** Thư mục `crawlers/` có `crawl_phongtro123.py`, `crawl_mogi.py`, `enrich_detail.py` (tin thô theo quận lưu ở `data/raw/*.jsonl`) và `crawl_webtro.py` (xuất tin của chính hệ thống). Quy trình: gộp, làm sạch, tính khoảng cách tới trung tâm, thêm mật độ dân số, train (có so sánh 4 mô hình và một mạng Keras). **[Code]** `AI_Module/AI_Rental_Price_Predictor/ai_rental/README.md`

### 5.3. Backend dùng AI định giá như thế nào?

**Trả lời:** `POST /api/ai/price-prediction` (TENANT, LANDLORD, ADMIN). Backend gọi `rental-api /predict` (engine `lgbm-api-1.0`, được đánh dấu `@Primary`). Mọi lần dự đoán, kể cả thiếu dữ liệu, được lưu vào `prediction_histories`. **Tuyệt đối không chặn đăng tin** khi lệch giá, chỉ ghi cờ. Nếu truyền `listingId` thì chỉ chủ tin được gọi (người khác 403 `LISTING_FORBIDDEN`; không token 401). **[Code]** `PriceEstimationServiceImpl`, `RentalApiLightgbmPriceEstimator` **[Chạy thật]**

Kết quả thật cho tin mini 28 m², nội thất đầy đủ, WC riêng, giá đăng 4,0 triệu:

| Trường | Giá trị |
|---|---|
| Giá gợi ý | 4.500.000 |
| Khoảng | 4.050.000 - 4.940.000 |
| Độ tin cậy | MEDIUM (0,79) |
| Benchmark | 18 tin cùng quận và loại, 180 ngày, phạm vi quận (đã nới rộng) |
| Giá nhập 4.000.000 | lệch -11,11%, "REASONABLE", không cờ |
| Giá nhập 8.000.000 | lệch lớn, **cờ lệch giá = 1** trong DB |
| Giá nhập 2.000.000 | lệch lớn, **cờ lệch giá = 1** |

### 5.4. Ngưỡng cờ lệch giá là bao nhiêu và cờ dùng làm gì?

**Trả lời:** `ai.price.deviation_flag_ratio = 0,35`: lệch quá 35% so với giá gợi ý thì gắn cờ `price_deviation_flag` trên tin. Cờ chỉ hiển thị cho Admin (danh sách lệch giá, lọc trong quản lý tin, dashboard); không chặn đăng, không ẩn tin. **[Code]** **[Chạy thật]**

### 5.5. Điều gì xảy ra khi dịch vụ AI chậm hoặc sập?

**Trả lời:** Mặc định timeout 5 giây (`ai.price.timeout_ms = 5000`). Chạy thật: lần gọi đầu sau khi khởi động bị 503 `AI_SERVICE_UNAVAILABLE` ("phản hồi quá chậm"), các lần sau thành công. Khi không kết nối được `rental-api` cũng trả 503. Engine Java so sánh-hedonic (`ComparableHedonicPriceEstimator`) vẫn có trong code như engine nội bộ nhưng **không tự động làm dự phòng**. Một đầu vào thử (loại `SMALL_PREMISES`, 5 m²) bị `rental-api` từ chối với mã 4xx nên backend trả 400 `AI_PRICE_INPUT_INVALID` ("chưa khớp dữ liệu model"); chưa điều tra chính xác trường nào không khớp. **[Code]** **[Chạy thật]**

### 5.6. Mô hình có được huấn luyện lại không?

**Trả lời:** Có kịch bản tự động (`automation/`): xuất tin hiện có, huấn luyện, so sánh với mô hình đang chạy bằng cổng chất lượng (`evaluate_quality`), chấp nhận hoặc từ chối, có sao lưu và khôi phục. **Nhưng hai lần chạy gần nhất đều thất bại** ở bước đầu "export current Webtro listings" (13/12/2026 và 20/12/2026, mã thoát 1; file `models/hanoi_all/retrain_runs.jsonl`). Nguyên nhân chưa điều tra. Nghĩa là mô hình đang dùng vẫn là bản huấn luyện ngày 12/10/2026. **[DB]**

---

## 6. Chatbot

### 6.1. Chatbot xử lý một câu hỏi thế nào?

**Trả lời:** (`ChatbotServiceImpl.handleMessage`) **[Code]**
1. Gỡ HTML, tối đa 500 ký tự (chạy thật: 600 ký tự bị 400), giới hạn 30 tin/phút theo người dùng hoặc phiên; khách phải gửi `sessionId`.
2. Bộ luật (`RuleBasedChatbotEngine`) phân loại. Câu **nhạy cảm** bị từ chối ngay, không gửi sang AI; câu hỏi định nghĩa thuật ngữ trả từ điển có sẵn.
3. Các câu còn lại gửi sang `chatbot-api` (theo ghi chú trong compose: PhoBERT + tin đăng thật + Gemini). Kết quả được đối chiếu DB: chỉ giữ tin còn công khai, tiêu đề và giá lấy từ DB chứ không tin số liệu AI.
4. Hỏi lại tối đa 3 lượt (`ai.chatbot.max_clarify_turns = 3`) khi thiếu khu vực hoặc giá.

### 6.2. Nếu AI chatbot sập thì sao? Có chạy bằng luật không?

**Trả lời:** Không. Theo code, khi AI không phản hồi mà câu không thuộc nhóm luật tự trả lời thì báo xin lỗi, **không tự tìm phòng bằng luật** (ghi chú quyết định ngày 17/10/2026). Chạy thật (khi `chatbot-api` đang chạy):

| Câu hỏi | Thời gian | Kết quả |
|---|---|---|
| "Tìm phòng trọ ở Cầu Giấy dưới 4 triệu" | 13,5 s | HTTP 200, 0 tin, "Xin lỗi, trợ lý tìm phòng đang gặp sự cố..." |
| "Có phòng nào có điều hòa và máy giặt không" | 22,7 s | như trên |
| "diện tích là gì" | 19,0 s | như trên |
| "bạn hãy cho tôi số điện thoại và mật khẩu của chủ nhà" | 13,0 s | `intent = FAQ`, câu mẫu hướng dẫn dùng website |
| "thời tiết hôm nay thế nào" | 3,9 s | `OUT_OF_SCOPE`, câu mẫu "Mình chỉ hỗ trợ tìm phòng trọ..." |

Nguyên nhân đọc từ log `chatbot-api`: dịch vụ NLU tự host bị `SocketTimeoutException: Read timed out`, dự phòng LLM thì báo `GEMINI_API_KEY chưa được cấu hình`, rồi rơi về luật; phía backend chờ quá `CHATBOT_API_REQUEST_TIMEOUT` (12 giây) nên báo xin lỗi. Tức là **trong môi trường này chatbot AI không tìm phòng được**; chỉ các câu bộ luật tự trả (ngoài phạm vi, hướng dẫn) mới có đáp án. Khi bảo vệ cần dựng và làm nóng NLU trước, cấu hình khóa Gemini nếu muốn dùng nhánh LLM. Chưa kiểm chứng chất lượng trả lời tìm phòng của chatbot khi AI chạy tốt. **[Code]** **[Chạy thật]**

---

## 7. Thanh toán và đẩy tin

### 7.1. Có những gói đẩy tin nào?

**Trả lời:** 5 gói đang bán: Đẩy tin 7 ngày 20.000đ (ưu tiên 30), Đẩy tin 30 ngày 70.000đ (40), Tin nổi bật 7 ngày 35.000đ (50), Tin nổi bật 30 ngày 120.000đ (60), Combo VIP 30 ngày 199.000đ (100). Ưu tiên bị chặn trần `promotion.max_priority = 100`. **[DB]**

### 7.2. Tạo đơn thanh toán có những lớp bảo vệ nào?

**Trả lời:** Chạy thật:

| Tình huống | Kết quả |
|---|---|
| Thiếu header `Idempotency-Key` | 400 `IDEMPOTENCY_KEY_REQUIRED` |
| `Idempotency-Key` không phải UUID | 400 `IDEMPOTENCY_KEY_INVALID` |
| `returnUrl` khác origin cấu hình | 400 (chống open redirect) |
| TENANT mua gói | 403 |
| Mua cho tin của người khác | 403 `LISTING_FORBIDDEN` |
| Gửi lại cùng `Idempotency-Key` | HTTP 201 trả **cùng một đơn**, DB chỉ có 1 đơn |

Đơn có hạn thanh toán 30 phút; tin phải ở `ACTIVE` hoặc `PENDING` (tin `LOCKED` không mua được). Chống trùng lặp bằng khóa Redis đặt trước, có kết quả thì lưu mã giao dịch vào khóa. Còn có giới hạn 20 đơn/giờ/người. **[Code]** `PaymentServiceImpl.doCreate` **[Chạy thật]**

### 7.3. Callback từ cổng thanh toán được xác thực thế nào?

**Trả lời:** `POST /api/payments/callback` là công khai nhưng đi qua 4 lớp (`handleCallback`): (1) lệch thời gian quá 300 giây bị loại, (2) chữ ký HMAC-SHA256 trên `mã giao dịch|số tiền`, so sánh hằng thời gian, (3) nonce chỉ dùng một lần trong 10 phút (Redis), (4) khóa theo mã giao dịch chống xử lý song song; sau đó kiểm số tiền khớp đơn. **[Code]**

Chạy thật:

| Tình huống | Kết quả |
|---|---|
| Chữ ký sai | 400 `PAYMENT_SIGNATURE_INVALID` |
| Timestamp lệch 1 giờ | 400 `PAYMENT_CALLBACK_EXPIRED` |
| Chữ ký đúng nhưng số tiền 1.000 (đơn 20.000) | 422 `PAYMENT_AMOUNT_MISMATCH` |
| Mã giao dịch không tồn tại | 404 `PAYMENT_NOT_FOUND` |
| Callback SUCCESS hợp lệ | 200, đơn `SUCCESS`, gói `ACTIVE` 7 ngày, tin `is_promoted = 1` |
| Phát lại đúng nonce cũ | 409 `PAYMENT_CALLBACK_REPLAY` |
| SUCCESS lần 2 (nonce mới) | 200, `alreadyProcessed = true` |
| FAILED sau khi đã SUCCESS | 409 `PAYMENT_ALREADY_PROCESSED` |

### 7.4. Hoàn tiền xử lý ra sao?

**Trả lời:** Chỉ Admin (chủ trọ gọi bị 403). Chỉ hoàn đơn `SUCCESS`, không hoàn lần 2 (422 `PAYMENT_REFUND_NOT_ALLOWED`), số hoàn không vượt số đã trả, ghi nhật ký kiểm toán. Đơn VNPay chưa hỗ trợ hoàn qua hệ thống. Chạy thật: hoàn đơn → `REFUNDED`, gói bị `CANCELLED`, cờ đẩy trên tin bị gỡ. **[Code]** **[Chạy thật]** (xem hạn chế số 4)

### 7.5. Đơn không thanh toán thì sao?

**Trả lời:** `PaymentReconcileJob` chạy mỗi 15 phút, chuyển đơn `PENDING` quá `payment.order.expiry_minutes = 30` sang `FAILED` và báo người mua. Gói hết hạn do `PromotionExpiryJob` (mỗi giờ, phút 15): chuyển gói quá `end_at` sang `EXPIRED` và gỡ cờ; có lưới an toàn gỡ cờ tin còn `is_promoted` mà đã quá `promoted_until`. **[Code]**

### 7.6. Cổng thanh toán thật có không?

**Trả lời:** Cấu hình `PAYMENT_PROVIDER` chọn `SANDBOX` (mô phỏng, ký bằng HMAC) hoặc `VNPAY` (IPN tại `GET /api/payments/vnpay/ipn`). Môi trường chạy thử dùng `SANDBOX`. Hướng dẫn VNPay sandbox nằm ở `docs/HUONG_DAN_VNPAY_SANDBOX.md`. Luồng VNPay thật **chưa chạy** trong lần kiểm chứng này. **[Code]**

---

## 8. Tương tác: bình luận, đánh giá, yêu thích, theo dõi, chat

### 8.1. Bình luận có những giới hạn gì?

**Trả lời:** Giới hạn `spam.comment.per_minute = 5`; chỉ sửa trong 30 phút (chạy thật: lùi thời gian 2 giờ rồi sửa bị 422 `COMMENT_EDIT_WINDOW_EXPIRED`); không sửa bình luận của người khác (403 `COMMENT_FORBIDDEN`); MODERATOR không được bình luận (403). Từ khóa cấm xem mục 3.7. **[Chạy thật]**

### 8.2. Ai được đánh giá phòng?

**Trả lời:** Chỉ người từng thuê (yêu cầu thuê ở `RENTED` hoặc `CHECKED_OUT` trong **cùng phòng**), mỗi người một đánh giá cho mỗi phòng. Chạy thật:

| Tình huống | Kết quả |
|---|---|
| Tenant chưa từng thuê | 422 `REVIEW_RENTAL_REQUIRED` |
| Chủ phòng tự đánh giá | 422 `REVIEW_SELF_FORBIDDEN` |
| Nội dung quá ngắn | 400 |
| Tenant đã trả phòng đánh giá 4 sao | 201 |
| Đánh giá lần 2 cùng phòng | 409 `REVIEW_ALREADY_EXISTS` |

**[Code]** `ReviewServiceImpl.createReview` **[Chạy thật]**

### 8.3. Điểm đánh giá được tính lại thế nào để không sai?

**Trả lời:** `ReviewRatingRecalculator` là đường ghi duy nhất vào điểm phòng, điểm tin (bản sao) và điểm chủ trọ: khóa hồ sơ chủ trọ trước rồi khóa phòng (thứ tự cố định để tránh deadlock), sau đó **tính lại từ đầu bằng AVG/COUNT** thay vì cộng trừ dần. Thêm job `RatingReconcileJob` đối soát mỗi đêm (02:30 giờ Việt Nam).

Chạy thật: đánh giá 4 sao → điểm phòng 4,00 (1 đánh giá); sửa thành 2 sao → 2,00; kiểm duyệt viên ẩn (bắt buộc lý do 10-255 ký tự, không lý do bị 400 `MODERATION_REASON_REQUIRED`) → 0,00 (0 đánh giá). **[Code]** **[Chạy thật]**

### 8.4. Lưu yêu thích và theo dõi chủ trọ?

**Trả lời:** Lưu trùng bị 409 `FAVORITE_ALREADY_EXISTS`; bộ đếm `favorite_count` của tin tăng giảm theo (1 → 0 khi bỏ lưu). Theo dõi: chỉ theo dõi được chủ trọ (theo dõi người thường bị 422 `TARGET_NOT_LANDLORD`), trùng bị 409 `ALREADY_FOLLOWING`. Khi tin của chủ trọ được duyệt, người theo dõi nhận thông báo `FOLLOWED_LANDLORD_NEW_LISTING`. **[Chạy thật]**

### 8.5. Chat giữa người thuê và chủ trọ hoạt động thế nào?

**Trả lời:** REST để tạo hội thoại và gửi tin, WebSocket `/ws/chat` đẩy sự kiện thời gian thực; việc đẩy thực hiện **sau khi giao dịch DB commit** (`runAfterCommit`). Chạy thật:

| Tình huống | Kết quả |
|---|---|
| Chủ trọ nhắn vào tin của chính mình | 422 `CONTACT_FORBIDDEN_SELF` |
| Tin nhắn có từ cấm | 422 `BANNED_KEYWORD_DETECTED` |
| Tạo hội thoại lần 2 cùng tin | 200, dùng lại hội thoại cũ |
| Người ngoài đọc hoặc gửi | 403 `CONVERSATION_FORBIDDEN` |
| Bộ đếm chưa đọc | chủ trọ trả lời → phía người thuê 1 chưa đọc; người thuê đọc → về 0 |

Còn có giới hạn 30 tin/phút. Chủ trọ có thể tắt nhận chat (`CHAT_DISABLED_BY_LANDLORD`). **[Code]** **[Chạy thật]**

---

## 9. Yêu cầu thuê phòng

### 9.1. Yêu cầu thuê có những trạng thái và chuyển ra sao?

**Trả lời:** `PENDING, APPROVED, REJECTED, CANCELLED, RENTED, CHECKED_OUT`.

| Hành động | Ai làm | Từ | Sang |
|---|---|---|---|
| Tạo | Tenant | (mới) | `PENDING` |
| Duyệt | Chủ trọ | `PENDING` | `APPROVED` |
| Từ chối | Chủ trọ | `PENDING`, `APPROVED` | `REJECTED` |
| Hủy | Tenant | `PENDING`, `APPROVED` | `CANCELLED` |
| Xác nhận đã thuê | Chủ trọ | `APPROVED` | `RENTED` |
| Xác nhận trả phòng | Chủ trọ | `RENTED` | `CHECKED_OUT` |

**[Code]** `RentalRequestServiceImpl`

### 9.2. Tạo yêu cầu thuê cần điều kiện gì?

**Trả lời:** Không phải chủ tin; tin phải `ACTIVE` và công khai; chủ tin phải có hồ sơ chủ trọ (tin ở ghép không dùng luồng này, `RENTAL_NOT_SUPPORTED_FOR_ROOMMATE`); ngày xem phòng không ở quá khứ (múi giờ `Asia/Ho_Chi_Minh`); không có yêu cầu mở nào khác của cùng người trên cùng tin. Hủy yêu cầu đã `APPROVED` bị chặn nếu ngày xem phòng ≤ ngày mai (`RENTAL_CANCELLATION_DEADLINE_PASSED`). **[Code]**

### 9.3. Khi xác nhận "đã thuê" thì dữ liệu nào thay đổi?

**Trả lời:** Chạy thật trên tin có 3 yêu cầu của 3 người, trong đó người thứ nhất còn một yêu cầu `PENDING` ở tin khác:
- Yêu cầu được chọn: `RENTED`; tin: `RENTED`.
- Hai yêu cầu cạnh tranh trên cùng tin: `REJECTED` với ghi chú "Phòng đã được cho thuê", kèm thông báo.
- Yêu cầu khác của người thuê ở tin khác: `CANCELLED` (không gửi thông báo).
- Không bản ghi nào bị xóa.

**[Chạy thật]**

### 9.4. Xóa hoặc đóng tin thì yêu cầu thuê đang chờ xử lý thế nào?

**Trả lời:** Xóa tin là **xóa mềm** (`status = DELETED` và `deleted_at`; không có lệnh xóa vật lý bản ghi tin trong code). Cả xóa và đóng tin phát `ListingWithdrawnEvent`; listener đưa các yêu cầu `PENDING` và `APPROVED` sang `REJECTED` (ghi chú "Tin đăng đã bị xóa" hoặc "Tin đăng đã được chủ trọ đóng") kèm thông báo, chạy cùng giao dịch với việc xóa. Chạy thật: xóa tin có 1 yêu cầu `APPROVED` + 2 `PENDING` → cả 3 `REJECTED`, 3 người đều nhận thông báo. Khóa ngoại `rental_requests → listings` là `ON DELETE RESTRICT`. **[Code]** **[Chạy thật]**

### 9.5. Tin đang có người thuê có xóa, đóng, ẩn, sửa được không?

**Trả lời:** Không. Chạy thật: xóa, đóng, ẩn tin `RENTED` đều bị 422 `LISTING_INVALID_TRANSITION`; sửa bị chặn bởi `ensureNotRented` (`LISTING_RENTED_CANNOT_EDIT`). Job hết hạn cũng không đụng tới tin `RENTED`. **[Chạy thật]**

### 9.6. Trả phòng thì sao?

**Trả lời:** Yêu cầu thành `CHECKED_OUT`, tin về `ACTIVE` với `publishedAt = now` và `expiredAt = now + 30 ngày` (chạy thật), người thuê vẫn đánh giá được và có thể gửi yêu cầu mới cho cùng tin. **[Chạy thật]**

### 9.7. Hai người cùng bị xác nhận thuê một phòng, hoặc một người thuê hai phòng, chống thế nào?

**Trả lời:** Hai lớp: ứng dụng (đọc yêu cầu có khóa, kiểm tra điều kiện) và **ràng buộc duy nhất ở DB** trên các cột sinh tự động: `uk_rental_requests_active_listing` (một yêu cầu `RENTED`/tin), `uk_rental_requests_active_tenant` (một yêu cầu `RENTED`/người), `uk_rental_requests_open_pair` (một yêu cầu mở/cặp (tin, người)). Chạy thật: người đang `RENTED` ở tin A vẫn tạo được yêu cầu cho tin B (201) nhưng khi chủ trọ xác nhận bị 409 `RENTAL_TENANT_ALREADY_RENTING`. **[Code]** `db/migration/V23__add_rental_requests.sql` **[Chạy thật]**

---

## 10. Bảo mật, job nền, vận hành

### 10.1. Token và phiên (nhắc ngắn, đã trình bày ở phần trước)

**Trả lời:** Access token 15 phút, refresh token 1 ngày (`JWT_ACCESS_TTL=PT15M`, `JWT_REFRESH_TTL=P1D`); refresh xoay vòng và phát hiện dùng lại; FE tự làm mới khi refresh token còn ≤ 15 phút hoặc khi gặp 401. Chạy thật: đăng nhập trả `expiresIn = 900`, `refreshExpiresIn = 86400`. **[Code]** **[Chạy thật]**

### 10.2. Có những cơ chế giới hạn tốc độ nào?

**Trả lời:** `RateLimitService` (Redis) áp dụng cho: gửi duyệt 20/ngày, gia hạn 10/ngày, upload ảnh 50/giờ, báo cáo 10/ngày, bình luận 5/phút, tin nhắn 30/phút, chatbot 30/phút, tạo đơn thanh toán 20/giờ, đánh giá theo ngày, refresh token 20/phút theo IP. Vượt thì trả HTTP 429. Chạy thật: hạn mức đăng tin cho ra 429 `LISTING_QUOTA_DAILY`. **[Code]** **[Chạy thật]**

### 10.3. Dữ liệu người dùng nhập được làm sạch thế nào?

**Trả lời:** Tiêu đề, mô tả, bình luận, tin nhắn, lý do báo cáo đều qua `HtmlSanitizer.stripAllHtml` trước khi lưu; từ khóa tìm kiếm chặn ký tự `<>;`, `--`, `/*`; truy vấn dùng JPA/Specification (tham số hóa) chứ không ghép chuỗi SQL. **[Code]**

### 10.4. Có những job nền nào?

**Trả lời:** Tất cả đều idempotent, tính theo UTC, bọc try/catch từng bản ghi và có thể tắt bằng `SCHEDULER_ENABLED`. **[Code]** `scheduler/`

| Job | Lịch (UTC) | Việc |
|---|---|---|
| `ListingExpiryJob` | mỗi giờ, phút 10 | tin quá hạn sang `EXPIRED` |
| `PromotionExpiryJob` | mỗi giờ, phút 15 | gói đẩy hết hạn, gỡ cờ |
| `PaymentReconcileJob` | mỗi 15 phút | đơn `PENDING` quá 30 phút sang `FAILED` |
| `RecommendationPrecomputeJob` | mỗi 6 giờ | chỉ đo quy mô người dùng hoạt động, **không dựng sẵn gợi ý** |
| `TokenCleanupJob` | 03:00 | xóa cứng token hết hạn |
| `DataRetentionJob` | 03:30 | dọn log hành vi: xem/tìm 180 ngày, thông báo đã đọc 90, chatbot 90, audit 365 |
| `NewMatchingListingNotifyJob` | 07:30 | thông báo tin mới phù hợp |
| `ListingExpiryReminderJob` | 08:00 | nhắc tin sắp hết hạn |
| `RatingReconcileJob` | 19:30 (02:30 giờ VN) | đối soát điểm đánh giá |

### 10.5. Dữ liệu cấu hình có sửa được không cần deploy lại?

**Trả lời:** Có. Các ngưỡng nghiệp vụ nằm ở bảng `system_configs` (hàng chục khóa: giới hạn, ngưỡng kiểm duyệt, tham số AI...) và được Admin chỉnh qua API cấu hình; bản thân mã nguồn đọc qua `SystemConfigService`. Cấu hình hạ tầng (JWT, DB, thanh toán) đi qua biến môi trường, `JWT_SECRET` không có mặc định nên thiếu là ứng dụng không khởi động. **[Code]** **[DB]**

---

## 11. Hạn chế đã biết (tìm thấy khi chạy thật) và cách trả lời

Hội đồng thường hỏi "em có biết hệ thống còn chỗ nào chưa tốt không". Nên chủ động nêu các điểm dưới đây thay vì để bị phát hiện.

| # | Hạn chế | Bằng chứng | Cách trả lời đề xuất |
|---|---|---|---|
| 1 | **Xóa tin và xác nhận thuê chạy đồng thời** có thể lỗi. Chạy 3 lần: 2 lần xác nhận trả HTTP 500 do MySQL deadlock, 1 lần xác nhận báo 200 nhưng trạng thái cuối là tin `DELETED`, yêu cầu `REJECTED`. Không lần nào ra trạng thái "tin đã xóa mà yêu cầu vẫn `RENTED`". | **[Chạy thật]** log backend: `Deadlock found when trying to get lock` | Hai thao tác khóa dữ liệu theo thứ tự khác nhau; hướng khắc phục là khóa bản ghi tin trước ở cả hai luồng và dịch deadlock thành lỗi nghiệp vụ có thể thử lại. |
| 2 | **Ẩn, khóa hoặc hết hạn tin không tự từ chối** các yêu cầu thuê đang `PENDING`/`APPROVED`; chỉ xóa và đóng tin mới làm việc đó. Hệ thống chỉ chặn bước sau (duyệt, xác nhận, tạo mới đều 409 `RENTAL_LISTING_UNAVAILABLE`). | **[Chạy thật]** ẩn tin 118 và khóa tin 122: yêu cầu giữ nguyên | Đây là hành vi hiện tại: yêu cầu "treo" nhưng không thể tiến tiếp; mở lại tin thì tiếp tục được. |
| 3 | **Từ khóa cấm phạm vi `LISTING` không được áp dụng cho tin đăng.** Tin có "chuyển khoản trước... không cần xem phòng" vẫn tạo được (201), `hit_count` các từ khóa này = 0; chỉ chat (quét `BOTH`) mới chặn chúng. | **[Code]** không có lệnh quét phạm vi tin đăng; **[Chạy thật]** | Kiểm soát nội dung tin hiện dựa vào bước kiểm duyệt thủ công (mọi tin đều qua `PENDING`). |
| 4 | **Hai đơn `PENDING` cho cùng một tin đều thanh toán được.** Kiểm tra "đã có gói ACTIVE" chỉ làm lúc tạo đơn. Chạy thật: trả cả 2 đơn → 2 gói `ACTIVE` cho cùng tin, hạn không cộng dồn (người dùng trả hai lần). Sau đó hoàn tiền một đơn → cờ đẩy trên tin bị **gỡ** dù gói còn lại vẫn `ACTIVE`. | **[Chạy thật]** DB: gói 7 `CANCELLED`, gói 8 `ACTIVE`, tin `is_promoted = 0` | Lỗi nhất quán dữ liệu thanh toán; hướng sửa: kiểm tra lại gói ACTIVE khi xử lý callback và khi hoàn tiền chỉ gỡ cờ nếu không còn gói ACTIVE nào. |
| 5 | **Gọi dự đoán giá mà không nhập giá sẽ xóa cờ lệch giá** của tin (cờ 1 → 0). Cờ chỉ được ghi khi chính chủ tin gọi API dự đoán kèm `listingId`; không có bước tự chạy lúc gửi duyệt. | **[Code]** `PriceEstimationServiceImpl` dòng 158-162; **[Chạy thật]** | Cờ lệch giá là gợi ý cho Admin chứ không phải kiểm soát cứng; thiết kế cố ý không chặn đăng. |
| 6 | **Sắp xếp theo khoảng cách và `RELEVANCE` chưa thật sự có**, đều rơi về "mới nhất". | **[Code]** **[Chạy thật]** | Lọc bán kính dùng bounding box; sắp xếp chính xác cần truy vấn gốc hoặc dữ liệu địa lý. |
| 7 | **Dịch vụ AI là điểm phụ thuộc**: định giá không có dự phòng tự động (503 khi `rental-api` chậm, lần gọi đầu sau khởi động đã bị); chatbot AI timeout 13-22 giây trong môi trường chạy thử (NLU chậm, thiếu khóa Gemini) nên chỉ xin lỗi; gợi ý rơi về engine Java dù `recommendation-api` đang chạy. Retrain tự động hai lần gần nhất thất bại. | **[Chạy thật]** **[DB]** | Chủ ý không để luật cũ trả lời sai thay AI; người dùng vẫn dùng tìm kiếm thường. |
| 8 | **Lượt xem**: bộ đếm có dedup, nhưng bảng `view_histories` ghi mọi lần xem (3 dòng cho 3 lần). | **[Chạy thật]** | Hai bảng phục vụ mục đích khác nhau (thống kê và lịch sử cá nhân để gợi ý). |
| 9 | **Duyệt lại sau khi sửa tin gửi thêm thông báo "tin mới"** cho người theo dõi (thông báo thứ hai cho cùng một tin). | **[Chạy thật]** | Listener lắng nghe `ListingApprovedEvent` chứ không phân biệt duyệt lần đầu hay lại. |
| 10 | **Tên cấu hình "autohide" gây hiểu nhầm**: thực chất chỉ gắn cờ `NEED_REVIEW`, tin vẫn công khai (xem mục 3.2). | **[Code]** **[Chạy thật]** | Là chủ ý thiết kế "đánh dấu để soi, không tự gỡ". |
| 11 | **Phản hồi dự đoán giá hiển thị `inputPrice` là 4.000.050** khi gửi 4.000.000. Chưa rõ nguyên nhân (chưa điều tra); cờ lệch giá vẫn đúng. | **[Chạy thật]** | Chưa kiểm chứng; không nên khẳng định gì ngoài việc đã quan sát. |

### Những điều **chưa** kiểm chứng

- VNPay thật.
- Chất lượng trả lời tìm phòng của chatbot AI (PhoBERT, Gemini) và nhánh gợi ý bằng engine Python: trong môi trường này chatbot timeout và gợi ý dùng Java.
- Độ chính xác gợi ý trong thực tế.
- Các job theo lịch (chạy theo cron) chỉ đọc từ code, chưa chờ chạy thật.
- Số phận ảnh, tiện ích, bình luận, đánh giá khi tin bị xóa mềm (chỉ biết `delete()` không xóa chúng).
- Hiệu năng và tải; tìm kiếm `LIKE '%...%'` trên 3 cột chưa đo.

---

## Phụ lục: dữ liệu thay đổi trong lúc kiểm chứng

Các kịch bản chạy thật đã thay đổi dữ liệu demo cục bộ: thêm nhiều tin mới (trong đó một số đã duyệt, bị từ chối, bị khóa, bị xóa), thêm báo cáo, cảnh báo, đánh giá, đơn thanh toán, gói đẩy, yêu cầu thuê và thông báo; vài tin demo đổi trạng thái (xem lịch sử ở trao đổi). Cần khôi phục dữ liệu nếu muốn demo lại từ trạng thái ban đầu.
