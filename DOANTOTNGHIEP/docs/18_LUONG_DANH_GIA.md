# Luồng đánh giá phòng: đi từ nút bấm tới database

Tài liệu đi theo đúng thứ tự code chạy: giao diện → API → controller → service → repository → database.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: `tenant1` (id **9**) đã thuê phòng qua tin **462** của `landlord1` (id **3**).
- Luồng này nối tiếp [16_LUONG_THUE_PHONG.md](16_LUONG_THUE_PHONG.md): phải thuê xong mới đánh giá được.
- Phần token và bộ lọc JWT xem [file 16, mục 3.3](16_LUONG_THUE_PHONG.md#33-bộ-lọc-jwt).

**Mục lục**

1. [Ý tưởng chính: đánh giá gắn với phòng](#1-ý-tưởng-chính-đánh-giá-gắn-với-phòng)
2. [Các lớp tham gia](#2-các-lớp-tham-gia)
3. [Bước 1: Kiểm tra có được đánh giá không](#3-bước-1-kiểm-tra-có-được-đánh-giá-không)
4. [Bước 2: Gửi đánh giá](#4-bước-2-gửi-đánh-giá)
5. [Tính lại điểm](#5-tính-lại-điểm)
6. [Sửa và xóa](#6-sửa-và-xóa)
7. [Các API đọc](#7-các-api-đọc)
8. [Bảng mã lỗi](#8-bảng-mã-lỗi)
9. [Điểm cần biết](#9-điểm-cần-biết)
10. [Tự debug](#10-tự-debug)

---

## 1. Ý tưởng chính: đánh giá gắn với phòng

**Tin đăng** (`listings`) và **phòng** (`rental_units`) là hai thứ khác nhau. Một phòng có thể được đăng nhiều lần, mỗi lần là một tin mới.

```text
Phòng 101 (rental_units)
 ├ Tin tháng 3  (đã đóng)
 ├ Tin tháng 9  (đã đóng)
 └ Tin tháng 12 (đang hiện)  ← vẫn thấy đánh giá từ tháng 3 và tháng 9
```

Đánh giá gắn vào **phòng**, nên chủ trọ không thể xóa đánh giá xấu bằng cách đóng tin rồi đăng tin mới.

Ba quy tắc:

- Chỉ người có yêu cầu thuê `RENTED` hoặc `CHECKED_OUT` ở phòng đó mới được đánh giá.
- Mỗi người chỉ có một đánh giá cho mỗi phòng.
- Chấm 1 hoặc 2 sao thì phải viết nội dung.

---

## 2. Các lớp tham gia

| Lớp | Vai trò |
|---|---|
| [ListingDetailPage.jsx](../frontend_webtro/src/pages/public/ListingDetailPage.jsx) | Danh sách đánh giá, form viết, sửa, xóa |
| [MyReviewsPage.jsx](../frontend_webtro/src/pages/tenant/MyReviewsPage.jsx) | Trang "Đánh giá của tôi" |
| [reviewApi.js](../frontend_webtro/src/api/reviewApi.js) | Gọi API |
| [ReviewController](../backend_webtro/src/main/java/com/webtro/modules/interaction/controller/ReviewController.java) | API đánh giá |
| [ReviewServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ReviewServiceImpl.java) | Nghiệp vụ |
| [ReviewRatingRecalculator](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/ReviewRatingRecalculator.java) | Nơi **duy nhất** được tính và ghi điểm |

Service gọi tới:

| Gọi tới | Để làm gì | Repository phía sau |
|---|---|---|
| [ReviewRepository](../backend_webtro/src/main/java/com/webtro/modules/interaction/repository/ReviewRepository.java) | Đọc, ghi bảng `reviews` | Chính nó |
| `ListingGateway` → [ListingGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/listing/adapter/ListingGatewayAdapter.java) | Tìm phòng của tin, ghi điểm phòng và tin | `ListingRepository`, `RentalUnitRepository` |
| `RentalEligibilityGateway` → [RentalEligibilityGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/rental/adapter/RentalEligibilityGatewayAdapter.java) | Hỏi "người này từng thuê phòng này chưa?" | `RentalRequestRepository` |
| `UserGateway` → [UserGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/user/adapter/UserGatewayAdapter.java) | Lấy tên người viết, ghi điểm chủ trọ | `UserRepository`, `LandlordProfileRepository` |
| `BannedKeywordGateway` | Quét từ cấm | |
| `RateLimitService` | Tối đa 10 lần gửi mỗi ngày | Redis |
| `NotificationService` | Báo cho chủ trọ | `NotificationRepository` |

---

## 3. Bước 1: Kiểm tra có được đánh giá không

Khi người thuê mở trang chi tiết tin, frontend hỏi trước để quyết định có hiện nút **"Viết đánh giá"** không.

```text
ListingDetailPage (useEffect)
 └ reviewApi.getEligibility(462)
    └ GET /api/listings/462/reviews/eligibility
       └ ReviewController.eligibility(462, user)
          └ ReviewServiceImpl.checkEligibility(462, 9)
             ├ listingGateway.rentalUnitIdOf(462)                          → id phòng
             ├ listingGateway.getUnitBrief(unitId)                         → chủ phòng, tên phòng
             ├ reviewRepository.findByUserIdAndRentalUnitId...(9, unitId)  → đã đánh giá chưa
             └ rentalEligibilityGateway.findRentedListingInUnit(unitId, 9) → từng thuê chưa
```

[checkEligibility](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ReviewServiceImpl.java#L125) trả về `eligible` và lý do:

| `reason` | Nghĩa |
|---|---|
| `OWN_LISTING` | Phòng của chính mình |
| `ALREADY_REVIEWED` | Đã đánh giá phòng này |
| `NOT_RENTER` | Chưa từng thuê |
| `null` | Được đánh giá |

API này chỉ để hiện hoặc ẩn nút. Khi gửi thật, backend **kiểm tra lại từ đầu**, vì người dùng có thể gọi thẳng API mà không qua giao diện.

---

## 4. Bước 2: Gửi đánh giá

### 4.1. Chuỗi gọi

```text
submitReview()
 └ reviewApi.create(462, { rating: 5, content: "Phòng sạch, chủ dễ tính" })
    └ POST /api/listings/462/reviews
       └ ReviewController.create(462, request, user)
          └ ReviewServiceImpl.createReview(462, request, 9)
             ├ rateLimitService.checkLimit("review", "9", 10, 1 ngày)
             ├ listingGateway.rentalUnitIdOf(462)
             ├ listingGateway.getUnitBrief(unitId)
             ├ validateContent(5, content)
             ├ ratingRecalculator.lock(unitId)                              ← khóa
             ├ reviewRepository.existsByUserIdAndRentalUnitId...(9, unitId)
             ├ rentalEligibilityGateway.findRentedListingInUnit(unitId, 9)
             ├ reviewRepository.saveAndFlush(review)                        ← INSERT
             ├ ratingRecalculator.recalc(scope)                             ← tính lại điểm
             └ notificationService.notifyUser(3, NEW_REVIEW, ...)
```

### 4.2. Frontend

[submitReview](../frontend_webtro/src/pages/public/ListingDetailPage.jsx#L355) kiểm tra nội dung bằng `getReviewContentError(rating, content)` rồi mới gọi API. Cùng một form dùng cho cả viết mới và sửa: có `editingReview` thì gọi `update`, không thì gọi `create`.

```http
POST /api/listings/462/reviews
{ "rating": 5, "content": "Phòng sạch, chủ dễ tính" }
```

### 4.3. Controller

- `@PreAuthorize("hasAnyRole('TENANT','LANDLORD','ADMIN')")`.
- `@Valid`: `rating` từ 1 đến 5; `content` nếu có thì từ 10 đến 2000 ký tự và không chứa HTML.

### 4.4. Service `createReview(listingId, request, userId)`

[ReviewServiceImpl.java:166](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/impl/ReviewServiceImpl.java#L166)

| Dòng | Lời gọi | Mục đích | Khi không đạt |
|---|---|---|---|
| 167 | `checkLimit("review", "9", 10, 1 ngày)` | Chống spam | 429 `RATE_LIMIT_EXCEEDED` |
| 169 | `rentalUnitIdOf(462)` | Từ tin ra phòng | 404 `LISTING_NOT_FOUND` |
| 171 | So chủ phòng với `userId` | Không tự đánh giá | 422 `REVIEW_SELF_FORBIDDEN` |
| 174 | `validateContent(rating, content)` | 1–2 sao phải có nội dung; quét từ cấm; bỏ HTML | 400 / 422 |
| 176 | `ratingRecalculator.lock(unitId)` | Khóa chủ trọ và phòng | |
| 177 | `existsByUserIdAndRentalUnitId...` | Chưa đánh giá phòng này | 409 `REVIEW_ALREADY_EXISTS` |
| 181 | `findRentedListingInUnit(unitId, 9)` | Từng thuê; trả về tin đã thuê qua | 422 `REVIEW_RENTAL_REQUIRED` |
| 184 | `Review.builder()...` | `status = VISIBLE`, `activeMarker = 1` | |
| 195 | `saveAndFlush(review)` | `INSERT` ngay | 409 nếu trùng |
| 200 | `ratingRecalculator.recalc(scope)` | Tính lại điểm | |
| 202 | `notifyUser(3, NEW_REVIEW, ...)` | Báo chủ trọ | |

**`listing_id` lưu trong đánh giá là tin nào?** Là tin **đã thuê qua** (`rentedViaListingId`), không phải tin đang xem. Nhờ vậy trang chi tiết ghi được "thuê qua tin tháng MM/YYYY".

**Chống trùng 2 lớp:** dòng 177 kiểm tra trước, khóa `UNIQUE (user_id, rental_unit_id, active_marker)` chặn nốt trường hợp gửi cùng lúc.

---

## 5. Tính lại điểm

Một đánh giá làm đổi điểm ở **ba nơi**: phòng, mọi tin của phòng, và chủ trọ.

### 5.1. `lock(unitId)`: khóa trước khi ghi

[Dòng 54](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/ReviewRatingRecalculator.java#L54):

1. `userGateway.lockLandlordProfile(ownerId)`: `SELECT ... FOR UPDATE` hồ sơ chủ trọ.
2. `listingGateway.lockRentalUnitForRating(unitId)`: `SELECT ... FOR UPDATE` phòng.

**Vì sao phải khóa?** Hai người đánh giá cùng lúc, cả hai cùng đếm thấy "đang có 4 đánh giá" thì kết quả cuối bị thiếu một. Khóa buộc họ chạy lần lượt.

**Vì sao khóa chủ trọ trước?** Hai người đánh giá hai phòng khác nhau của cùng chủ trọ. Nếu mỗi bên giữ một phòng rồi cùng chờ tài nguyên của bên kia thì bị treo (deadlock). Mọi luồng khóa theo cùng một thứ tự thì không xảy ra.

### 5.2. `recalc(scope)`: tính lại từ đầu

[Dòng 63](../backend_webtro/src/main/java/com/webtro/modules/interaction/service/ReviewRatingRecalculator.java#L63):

```text
recalc(scope)
 ├ countVisibleByUnitLocking(unitId), sumVisibleRatingByUnitLocking(unitId)
 ├ average = tổng / số lượng, làm tròn 2 chữ số
 ├ listingGateway.applyUnitRating(unitId, average, count)
 │   ├ rentalUnitRepository.applyRating(...)          → ghi điểm phòng, khóa địa chỉ phòng
 │   └ listingRepository.copyRatingFromUnit(unitId)   → chép sang mọi tin của phòng
 ├ countVisibleByOwnerLocking(3), sumVisibleRatingByOwnerLocking(3)
 └ userGateway.updateLandlordReviewAggregate(3, average, count)
```

- Đếm và cộng lại từ đầu, không lấy điểm cũ cộng thêm, nên không bị sai lệch tích lũy.
- Chỉ tính đánh giá `VISIBLE` và chưa xóa.
- Phòng đã có đánh giá thì bị **khóa địa chỉ**: chủ trọ không đổi địa chỉ được nữa, để không "mượn" điểm cho phòng khác.

Chủ phòng không có hồ sơ chủ trọ (người thuê đăng tin ở ghép) thì bỏ qua phần điểm chủ trọ.

---

## 6. Sửa và xóa

| Thao tác | API | Hàm | Điều kiện |
|---|---|---|---|
| Sửa | `PUT /api/reviews/{id}` | `updateReview(reviewId, request, userId)` | Là tác giả, đánh giá đang `VISIBLE` |
| Tác giả xóa | `DELETE /api/reviews/{id}` | `deleteReview(reviewId, userId, null)` | Là tác giả |
| Kiểm duyệt viên ẩn | `DELETE /api/reviews/{id}?reason=...` | `deleteReview(reviewId, userId, reason)` | Lý do từ 10 đến 255 ký tự |

- **Tác giả xóa** là xóa mềm: `status = DELETED`, `activeMarker = null`. Vì `activeMarker` thành `null` nên khóa `UNIQUE` không còn chặn, người đó viết lại được.
- **Bị ẩn** thì khác: đánh giá vẫn còn (`HIDDEN`), nên người viết **không** gửi được đánh giá mới.
- Quản trị viên không được sửa nội dung đánh giá của người khác.

Cả ba thao tác đều đi qua `lock` → thay đổi → `recalc` như khi tạo mới.

---

## 7. Các API đọc

| API | Hàm | Ghi chú |
|---|---|---|
| `GET /api/listings/{id}/reviews` | `listListingReviews(listingId, rating, pageable)` | Công khai. Lấy đánh giá của cả **phòng**, kèm điểm trung bình và phân bố sao |
| `GET /api/users/{id}/reviews` | `listLandlordReviews(landlordId, rating, pageable)` | Công khai. Gộp mọi phòng của chủ trọ |
| `GET /api/reviews/my` | `listMyReviews(userId, pageable)` | Của tôi, kèm lý do nếu bị ẩn |

Các hàm này lấy tên người viết, tên phòng, tiêu đề tin theo lô (`getBriefs`, `getUnitBriefs`) để tránh N+1 truy vấn.

---

## 8. Bảng mã lỗi

| Mã lỗi | HTTP | Khi nào |
|---|---|---|
| `REVIEW_RENTAL_REQUIRED` | 422 | Chưa từng thuê phòng này |
| `REVIEW_ALREADY_EXISTS` | 409 | Đã đánh giá phòng này |
| `REVIEW_SELF_FORBIDDEN` | 422 | Đánh giá phòng của mình |
| `REVIEW_CONTENT_REQUIRED` | 400 | 1–2 sao mà không viết nội dung |
| `BANNED_KEYWORD_DETECTED` | 422 | Có từ cấm |
| `REVIEW_FORBIDDEN` | 403 | Sửa hoặc xóa đánh giá của người khác |
| `REVIEW_INVALID_TRANSITION` | 422 | Sửa đánh giá đang bị ẩn |
| `MODERATION_REASON_REQUIRED` | 400 | Kiểm duyệt viên ẩn mà thiếu lý do |
| `RATE_LIMIT_EXCEEDED` | 429 | Quá 10 lần gửi trong ngày |

---

## 9. Điểm cần biết

- **Lần gửi bị lỗi cũng tính vào 10 lần/ngày**, vì `checkLimit` chạy đầu tiên, trước các bước kiểm tra khác.
- **Đang thuê (`RENTED`) đã được đánh giá**, không cần đợi trả phòng.
- **Không giới hạn thời gian sửa.** Có sẵn mã lỗi `REVIEW_EDIT_WINDOW_EXPIRED` và cấu hình 24 giờ, nhưng `updateReview` không dùng.
- Thông báo cho chủ trọ mặc định chỉ hiện trên web, không gửi email.

---

## 10. Tự debug

Cần một yêu cầu thuê đã ở trạng thái `RENTED` hoặc `CHECKED_OUT` (làm theo file 16 trước). Đăng nhập `tenant1`, mở tin đó, bấm **"Viết đánh giá"**.

| Breakpoint | Xem biến |
|---|---|
| `ReviewServiceImpl` dòng 132 | `existing`, `rentalVerified` (chạy ngay khi mở trang) |
| `ReviewServiceImpl` dòng 174 | `unitId`, `unit.ownerId` |
| `ReviewServiceImpl` dòng 184 | `rentedViaListingId` |
| `ReviewRatingRecalculator` dòng 67 | `unitCount`, `unitSum`, `unitAverage` |
| `ReviewServiceImpl` dòng 202 | `review.id`, `rating` |

Khi tôi chạy thử với một phòng chưa có đánh giá và chấm 5 sao: gửi trước khi thuê bị 422, gửi sau khi thuê thì thành công, số đánh giá = 1 và điểm = 5.00.

Đừng dừng lâu ở `ReviewRatingRecalculator`: lúc đó chủ trọ và phòng đang bị khóa trong database, các đánh giá khác của chủ trọ này phải chờ.
