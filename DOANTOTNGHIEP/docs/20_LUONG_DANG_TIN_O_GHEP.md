# Luồng đăng tin ở ghép của người thuê: từ form tới lúc lên web

Tài liệu đi theo đúng thứ tự code chạy: giao diện → API → controller → service → repository → kiểm duyệt.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: `tenant1` (id **9**) đăng tin tìm người ở ghép, tin **709**; `moderator` (id **2**) duyệt. Id tin trên máy bạn sẽ khác.
- Phần token và bộ lọc JWT xem [16_LUONG_THUE_PHONG.md, mục 3.3](16_LUONG_THUE_PHONG.md#33-bộ-lọc-jwt).

**Mục lục**

1. [Nhìn nhanh toàn luồng](#1-nhìn-nhanh-toàn-luồng)
2. [Các lớp tham gia](#2-các-lớp-tham-gia)
3. [Frontend: form 6 bước](#3-frontend-form-6-bước)
4. [Bước 1: Tạo tin nháp](#4-bước-1-tạo-tin-nháp)
5. [Bước 2: Tải ảnh](#5-bước-2-tải-ảnh)
6. [Bước 3: Gửi duyệt](#6-bước-3-gửi-duyệt)
7. [Bước 4: Kiểm duyệt viên duyệt](#7-bước-4-kiểm-duyệt-viên-duyệt)
8. [Máy trạng thái](#8-máy-trạng-thái)
9. [Sau khi tin lên web](#9-sau-khi-tin-lên-web)
10. [Bảng mã lỗi](#10-bảng-mã-lỗi)
11. [Lỗi đã phát hiện](#11-lỗi-đã-phát-hiện)
12. [Tự debug](#12-tự-debug)

---

## 1. Nhìn nhanh toàn luồng

Người thuê chỉ được đăng loại **ở ghép** (`ROOMMATE`). Bấm "Gửi duyệt" một lần, nhưng frontend gọi nhiều API nối tiếp:

| Bước | Ai | API | Hàm service | Trạng thái tin |
|---|---|---|---|---|
| 1. Tạo tin nháp | Người thuê | `POST /api/listings` | `create(req)` | `DRAFT` |
| 2. Tải ảnh | Người thuê | `POST /api/listings/{id}/images` | `uploadImages(id, files, setPrimaryIndex)` | `DRAFT` |
| 3. Gửi duyệt | Người thuê | `POST /api/listings/{id}/submit` | `submit(id)` | `PENDING` |
| 4. Duyệt | Kiểm duyệt viên | `PUT /api/admin/listings/{id}/approve` | `approve(id, request, actorId)` | `ACTIVE` |

Mọi tin đều phải qua kiểm duyệt, không có ngoại lệ.

---

## 2. Các lớp tham gia

| Lớp | Vai trò |
|---|---|
| [ListingWizard.jsx](../frontend_webtro/src/components/listing/ListingWizard.jsx) | Form 6 bước, dùng chung cho đăng mới và sửa |
| [MyListingsPage.jsx](../frontend_webtro/src/pages/landlord/MyListingsPage.jsx) | Quản lý tin: ẩn, hiện, đóng, gia hạn, xóa |
| [ListingController](../backend_webtro/src/main/java/com/webtro/modules/listing/controller/ListingController.java) | API tin đăng |
| [ListingServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java) | Nghiệp vụ tin đăng |
| [RentalUnitSupport](../backend_webtro/src/main/java/com/webtro/modules/listing/service/RentalUnitSupport.java) | Tạo hoặc tìm lại **phòng** của tin |
| [ListingStateMachine](../backend_webtro/src/main/java/com/webtro/modules/listing/statemachine/ListingStateMachine.java) | Quy định được chuyển từ trạng thái nào sang trạng thái nào |
| [AdminListingServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/admin/service/impl/AdminListingServiceImpl.java) | Duyệt, từ chối, ẩn, khóa tin |

| Repository chính | Bảng |
|---|---|
| `ListingRepository` | `listings` |
| `ListingImageRepository` | Ảnh của tin |
| `ListingAmenityRepository` | Tiện ích của tin |
| `RentalUnitRepository` | `rental_units` |
| `CategoryRepository`, `WardRepository`, `AmenityRepository` | Danh mục, khu vực, tiện ích |

---

## 3. Frontend: form 6 bước

Trang `/quan-ly/tin-dang/tao`. Người thuê vào bằng nút "Đăng tin mới" ở trang quản lý tin, hoặc liên kết "Đăng tin" ở chân trang. Nút "Đăng tin" trên thanh đầu trang chỉ hiện với chủ trọ và admin.

1. **Phòng & địa chỉ:** người thuê nhập thẳng địa chỉ, không có bước chọn phòng có sẵn như chủ trọ.
2. **Loại tin:** người thuê chỉ thấy `ROOMMATE` (`visibleCategories`, [dòng 79](../frontend_webtro/src/components/listing/ListingWizard.jsx#L79)).
3. **Thông tin cơ bản:** thêm giới tính chấp nhận, số người hiện tại.
4. **Giá & tiện ích:** rời bước này thì gọi AI dự đoán giá để tham khảo.
5. **Hình ảnh.**
6. **Xem lại**, rồi chọn "Lưu nháp" hoặc "Gửi duyệt".

Bấm gửi thì [doSubmit(submitImmediately)](../frontend_webtro/src/components/listing/ListingWizard.jsx#L339) chạy:

```text
doSubmit(true)
 ├ listingApi.create(buildPayload(false))     → POST /api/listings            → id = 709
 ├ syncImages(709)
 │   ├ listingApi.uploadImages(709, formData) → POST /api/listings/709/images
 │   ├ listingApi.setPrimaryImage(...)        → PUT  .../images/{imageId}/primary
 │   └ listingApi.reorderImages(...)          → PUT  .../images/order
 ├ aiApi.predictPrice(...)                    → lỗi thì bỏ qua, không chặn việc đăng tin
 └ listingApi.submit(709)                     → POST /api/listings/709/submit
```

**Vì sao luôn tạo nháp trước?** Ảnh cần id của tin để gắn vào. Và nếu tải ảnh lỗi giữa chừng, tin nháp vẫn còn để sửa tiếp.

---

## 4. Bước 1: Tạo tin nháp

### 4.1. Chuỗi gọi

```text
ListingController.create(request)
 └ ListingServiceImpl.create(req)
    ├ requireCurrentUserId()                          → 9 (lấy từ SecurityContext)
    ├ requireActiveCategory(categoryId)               → CategoryRepository
    ├ validateCategoryAllowedForCurrentRole(ROOMMATE)
    ├ validateAmenities / validateTextLengths / validateAvailableFrom / validateRoommate
    ├ enforcePostingQuota(9)                          → ListingRepository.count(...)
    ├ enforcePostingNotSuspended(9)                   → LandlordProfileRepository
    ├ resolveUnitForNewListing(req, 9, title)         → RentalUnitSupport
    ├ Listing.builder()...status(DRAFT).build()
    ├ rentalUnitSupport.attach(listing, unit)         → chép địa chỉ phòng sang tin
    ├ listingRepository.save(listing)
    ├ listingRepository.copyRatingFromUnit(unitId)    → phòng có điểm sẵn thì tin mang điểm đó
    └ replaceAmenities(listing, amenityIds)
```

### 4.2. Các điều kiện

[ListingServiceImpl.create, dòng 151](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L151). Hàm này không nhận `userId` làm tham số như luồng thuê phòng, mà tự lấy bằng `SecurityUtils`.

| Dòng | Kiểm tra | Khi không đạt |
|---|---|---|
| 154 | Loại tin tồn tại và đang bật | 404 `CATEGORY_NOT_FOUND` |
| 155 | Người thuê chỉ được chọn `ROOMMATE` | 403 `LISTING_FORBIDDEN` |
| 156 | Tiện ích tồn tại | 404 `AMENITY_NOT_FOUND` |
| 157 | Tiêu đề 10–150, mô tả 30–3000 ký tự | 400 |
| 158 | Ngày vào ở không ở quá khứ | 400 `INVALID_AVAILABLE_FROM` |
| 159 | Tin ở ghép phải có giới tính, số người tối đa, số người hiện tại | 400 `ROOMMATE_INFO_REQUIRED` |
| 162 | Tối đa 10 tin/ngày, tính cả tin nháp và tin đã xóa | 429 `LISTING_QUOTA_DAILY` |
| 163 | Không đang bị cấm đăng | 403 `LISTING_POSTING_SUSPENDED` |

Giao diện chỉ hiện loại ở ghép, nhưng backend vẫn kiểm tra ở dòng 155 vì người dùng có thể gọi thẳng API. Chạy thử với loại phòng trọ thì bị 403.

### 4.3. Tạo hoặc dùng lại phòng

Mỗi tin phải thuộc một **phòng** (`rental_units`). [resolveUnitForNewListing](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L220) xử lý:

1. `validateLocation(...)`: phường phải thuộc quận, quận phải thuộc tỉnh.
2. Người thuê đã có phòng trùng địa chỉ → **dùng lại** phòng đó qua `lockForNewListing`.
3. Chưa có → `createUnit(...)` tạo phòng mới.

`lockForNewListing` khóa dòng phòng và kiểm tra phòng chưa có tin nào còn "sống". Còn thì trả 409 `RENTAL_UNIT_HAS_LIVE_LISTING`. "Sống" là mọi trạng thái trừ `CLOSED` và `DELETED`, nên **tin nháp cũ cùng địa chỉ cũng chặn**: phải xóa hoặc sửa tiếp tin đó.

---

## 5. Bước 2: Tải ảnh

[uploadImages(id, files, setPrimaryIndex)](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L853), gửi dạng `multipart/form-data`:

1. `loadAlive(id)`, `requireOwnerOrUpdateAny(listing)`: tin tồn tại và là của mình.
2. Tối đa 50 lần gọi/giờ, 10 ảnh/tin, 5 MB/ảnh.
3. `isAllowedImage(file)`: đọc **12 byte đầu** của file để nhận JPG, PNG, WEBP.
4. `fileStorage.storeImage(file, "listings/709")`: lưu file, tạo ảnh thu nhỏ.
5. `imageRepository.save(...)`: ghi đường dẫn vào database.

**Vì sao đọc byte đầu?** Đuôi file và `Content-Type` do người gửi tự khai, đổi `virus.exe` thành `anh.jpg` là qua. Byte đầu của file thì cho biết định dạng thật.

---

## 6. Bước 3: Gửi duyệt

[submit(id), dòng 480](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L480):

| Dòng | Làm gì | Khi không đạt |
|---|---|---|
| 482 | `requireOwner(listing)` | 403 `LISTING_FORBIDDEN` |
| 483 | Tin không bị khóa | 422 `LISTING_LOCKED_CANNOT_SUBMIT` |
| 486 | Tối đa 20 lần/ngày | 429 |
| 489 | Có ít nhất 1 ảnh | 400 `IMAGE_COUNT_MIN` |
| 492 | Không đang bị cấm đăng | 403 |
| 497 | `stateMachine.transition(DRAFT, SUBMIT)` → `PENDING` | 422 `LISTING_INVALID_TRANSITION` |
| 499 | `listingRepository.save(listing)` | |

Bước này **không báo** cho kiểm duyệt viên. Họ thấy tin trong hàng chờ khi mở trang.

---

## 7. Bước 4: Kiểm duyệt viên duyệt

**Xem hàng chờ:** `GET /api/admin/moderation-queue` → `moderationQueue(PENDING, pageable)`.

**Duyệt:**

```text
AdminListingController.approve(709, request, principal)
 └ AdminListingServiceImpl.approve(709, request, 2)
    ├ getAnyListing(709)
    ├ listingStateMachine.transition(PENDING, APPROVE)       → ACTIVE
    ├ publishedAt = bây giờ, expiredAt = bây giờ + 30 ngày
    ├ listingRepository.save(listing)
    ├ recordModeration(...), auditLogService.recordChange(...)   → ai duyệt, lúc nào
    ├ notificationService.notifyUser(9, LISTING_APPROVED, ...)   → web + email
    └ eventPublisher.publishEvent(new ListingApprovedEvent(709, 9))
         └ (sau commit) FollowListener.onListingApproved(event)  → báo người theo dõi
```

**Từ chối:** [reject](../backend_webtro/src/main/java/com/webtro/modules/admin/service/impl/AdminListingServiceImpl.java#L229) bắt buộc có lý do. Tin thành `REJECTED`, người đăng nhận thông báo kèm link sửa, sửa xong gửi duyệt lại được.

---

## 8. Máy trạng thái

```text
             gửi duyệt             duyệt              ẩn
   DRAFT ──────────────► PENDING ─────────► ACTIVE ◄────────► HIDDEN
                          ▲   │               │  │     hiện      │
            gửi lại       │   │ từ chối       │  └──── đóng ─────┴──► CLOSED
   REJECTED ──────────────┘   │               │
       ▲──────────────────────┘               ├── hết hạn ──► EXPIRED ── gia hạn ──► ACTIVE
                                              └── sửa tiêu đề, giá, địa chỉ... ──► PENDING
```

Mọi thay đổi trạng thái gọi `stateMachine.transition(trạngTháiHiệnTại, sựKiện)`. Không có luật phù hợp thì trả 422. Nhờ gom vào một chỗ nên không nơi nào chuyển sai trạng thái.

---

## 9. Sau khi tin lên web

| Thao tác | API | Hàm | Ghi chú |
|---|---|---|---|
| Ẩn | `POST /{id}/hide` | `hide(id)` | `ACTIVE → HIDDEN` |
| Hiện lại | `POST /{id}/unhide` | `unhide(id)` | `HIDDEN → ACTIVE`, không cần duyệt lại |
| Đóng | `POST /{id}/close` | `close(id, req)` | Khi đã tìm được người; bắt buộc chọn lý do |
| Gia hạn | `POST /{id}/renew` | `renew(id, req)` | Người thuê gia hạn miễn phí, không giới hạn số lần |
| Sửa | `PUT /{id}` | `update(id, req)` | Xem bên dưới |
| Xóa | `DELETE /{id}` | `delete(id)` | Xóa mềm |

Tất cả bắt đầu bằng `/api/listings`.

**Sửa tin** ([update, dòng 339](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L339)) chia trường thành hai nhóm:

- **Nhạy cảm:** tiêu đề, mô tả, giá, địa chỉ. Sửa trên tin `ACTIVE` thì tin quay về `PENDING`.
- **Thường:** diện tích, số người, tiện ích... Giữ nguyên trạng thái.

Đổi ảnh đại diện của tin `ACTIVE` cũng phải duyệt lại.

**Hết hạn:** [ListingExpiryJob](../backend_webtro/src/main/java/com/webtro/scheduler/ListingExpiryJob.java) chạy mỗi giờ, chuyển tin quá hạn sang `EXPIRED` và báo người đăng. Bản debug đang tắt các job này (`SCHEDULER_ENABLED: "false"`).

**Người muốn ở ghép liên hệ thế nào?** Qua tin nhắn hoặc điện thoại. Tin của người thuê không có luồng yêu cầu thuê, gửi vào sẽ bị `RENTAL_NOT_SUPPORTED_FOR_ROOMMATE`.

---

## 10. Bảng mã lỗi

| Mã lỗi | HTTP | Khi nào |
|---|---|---|
| `LISTING_FORBIDDEN` | 403 | Người thuê chọn loại khác ở ghép, hoặc thao tác trên tin người khác |
| `ROOMMATE_INFO_REQUIRED` | 400 | Thiếu giới tính hoặc số người |
| `INVALID_TITLE_LENGTH`, `INVALID_DESCRIPTION_LENGTH` | 400 | Tiêu đề, mô tả sai độ dài |
| `ADDRESS_HIERARCHY_MISMATCH` | 400 | Phường không thuộc quận, quận không thuộc tỉnh |
| `RENTAL_UNIT_HAS_LIVE_LISTING` | 409 | Địa chỉ này đang có tin khác của bạn |
| `LISTING_QUOTA_DAILY` | 429 | Quá 10 tin trong ngày |
| `IMAGE_COUNT_MIN`, `IMAGE_COUNT_MAX` | 400 | Chưa có ảnh, hoặc quá 10 ảnh |
| `IMAGE_TOO_LARGE` | 413 | Ảnh quá 5 MB |
| `IMAGE_INVALID_FORMAT` | 400 | Không phải JPG, PNG, WEBP |
| `LISTING_INVALID_TRANSITION` | 422 | Chuyển trạng thái không hợp lệ |
| `LISTING_LOCKED_CANNOT_EDIT` | 422 | Tin đang bị khóa |

---

## 11. Lỗi đã phát hiện

**Đã chạy thử và xác nhận:**

1. **Lách kiểm duyệt bằng cách ẩn tin.** Ẩn tin → sửa tiêu đề và giá → hiện lại. Tin lên `ACTIVE` với nội dung chưa ai duyệt. Nguyên nhân: [dòng 428](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L428) chỉ bắt duyệt lại khi trạng thái trước đó là `ACTIVE`, còn lúc này là `HIDDEN`.
2. **Kiểm duyệt viên ẩn tin, người đăng tự bật lại được.** Khi kiểm duyệt viên ẩn, hệ thống có ghi `autoHiddenAt`, nhưng [unhide](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L540) không kiểm tra giá trị này.

**Đọc code thấy, chưa chạy thử:**

3. **Tin hết hạn có thể bị lách tương tự lỗi 1:** sửa lúc `EXPIRED` không bị duyệt lại, rồi gia hạn là lên `ACTIVE`.
4. **Cấm đăng tin không có tác dụng với người thuê.** Ngày hết cấm lưu trong hồ sơ chủ trọ, mà người thuê không có hồ sơ này, nên [enforcePostingNotSuspended](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingServiceImpl.java#L1224) luôn cho qua.

---

## 12. Tự debug

Cửa sổ thường đăng nhập `tenant1`, cửa sổ ẩn danh đăng nhập `moderator`.

| Làm gì | Breakpoint | Xem biến |
|---|---|---|
| Bấm "Gửi duyệt" | `ListingServiceImpl` dòng 155 | `userId`, `category.code` |
| (chạy tiếp) | `ListingServiceImpl` dòng 199 | `unit`, `listing.status` |
| (chạy tiếp) | `ListingServiceImpl` dòng 880 | `files`, `existing` |
| (chạy tiếp) | `ListingServiceImpl` dòng 497 | `before`, `imageCount` |
| Kiểm duyệt viên bấm "Duyệt" | `AdminListingServiceImpl` dòng 200 | `previous`, `newStatus`, `displayDays` |
| Ẩn tin, sửa giá, lưu | `ListingServiceImpl` dòng 430 | `statusBefore`, `sensitiveChanged`, `requiresReapproval` (thấy lỗi 1) |

Frontend gọi nhiều API nối tiếp và mỗi API chỉ chờ 30 giây. Dừng quá lâu ở một bước thì các bước sau không chạy, tin sẽ nằm lại ở `DRAFT`.
