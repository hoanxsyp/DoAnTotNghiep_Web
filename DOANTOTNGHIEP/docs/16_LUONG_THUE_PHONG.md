# Luồng thuê phòng: đi từ nút bấm tới database

Tài liệu đi theo đúng thứ tự code chạy: giao diện → API → controller → service → repository → database.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: người thuê `tenant1` (id **9**), chủ trọ `landlord1` (id **3**), tin **462**, yêu cầu thuê **22**. Id yêu cầu trên máy bạn sẽ khác.

**Mục lục**

1. [Nhìn nhanh toàn luồng](#1-nhìn-nhanh-toàn-luồng)
2. [Các lớp tham gia](#2-các-lớp-tham-gia)
3. [Bước 1: Người thuê gửi yêu cầu](#3-bước-1-người-thuê-gửi-yêu-cầu)
4. [Bước 2: Chủ trọ duyệt](#4-bước-2-chủ-trọ-duyệt)
5. [Bước 3: Xác nhận đã thuê](#5-bước-3-xác-nhận-đã-thuê)
6. [Bước 4: Trả phòng](#6-bước-4-trả-phòng)
7. [Các nhánh phụ](#7-các-nhánh-phụ)
8. [Phần dùng chung: thông báo và lỗi](#8-phần-dùng-chung-thông-báo-và-lỗi)
9. [Bảng mã lỗi](#9-bảng-mã-lỗi)
10. [Tự debug](#10-tự-debug)

---

## 1. Nhìn nhanh toàn luồng

API đầu tiên của luồng là **`POST /api/rental-requests`**. Cả luồng có 4 bước chính, mỗi bước là một API.

| Bước | Ai bấm | API | Hàm service | Yêu cầu thuê | Tin đăng |
|---|---|---|---|---|---|
| 1. Gửi yêu cầu | Người thuê | `POST /api/rental-requests` | `create` | `PENDING` | `ACTIVE` |
| 2. Duyệt lịch xem | Chủ trọ | `PUT /api/landlord/rental-requests/{id}/approve` | `approve` | `APPROVED` | `ACTIVE` |
| 3. Xác nhận đã thuê | Chủ trọ | `PUT /api/landlord/rental-requests/{id}/confirm-rented` | `confirmRented` | `RENTED` | `RENTED` |
| 4. Trả phòng | Chủ trọ | `PUT /api/landlord/rental-requests/{id}/confirm-checked-out` | `confirmCheckedOut` | `CHECKED_OUT` | `ACTIVE` |

Sơ đồ trạng thái của một yêu cầu:

```text
              duyệt               xác nhận thuê           trả phòng
  PENDING ───────────► APPROVED ───────────────► RENTED ───────────► CHECKED_OUT
     │                    │
     ├── từ chối ─────────┴──► REJECTED
     └── người thuê hủy ──┴──► CANCELLED
```

---

## 2. Các lớp tham gia

**Frontend**

| File | Vai trò |
|---|---|
| [ListingDetailPage.jsx](../frontend_webtro/src/pages/public/ListingDetailPage.jsx) | Trang chi tiết tin, có nút "Thuê phòng" |
| [RentalRequestDialog.jsx](../frontend_webtro/src/components/rental/RentalRequestDialog.jsx) | Hộp thoại chọn ngày xem và gửi yêu cầu |
| [tenant/RentalRequestsPage.jsx](../frontend_webtro/src/pages/tenant/RentalRequestsPage.jsx) | Danh sách yêu cầu của người thuê |
| [landlord/RentalRequestsPage.jsx](../frontend_webtro/src/pages/landlord/RentalRequestsPage.jsx) | Danh sách yêu cầu gửi tới chủ trọ |
| [rentalApi.js](../frontend_webtro/src/api/rentalApi.js) | Khai báo mọi API thuê phòng |
| [axiosClient.js](../frontend_webtro/src/api/axiosClient.js) | Gắn token, tự làm mới token khi gặp 401 |

**Backend**

| Lớp | Vai trò |
|---|---|
| [RentalRequestController](../backend_webtro/src/main/java/com/webtro/modules/rental/controller/RentalRequestController.java) | API cho người thuê (`ROLE_TENANT`) |
| [LandlordRentalRequestController](../backend_webtro/src/main/java/com/webtro/modules/rental/controller/LandlordRentalRequestController.java) | API cho chủ trọ (`ROLE_LANDLORD`, `ROLE_ADMIN`) |
| [RentalRequestServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java) | Toàn bộ nghiệp vụ; cả hai controller gọi chung |
| [RentalRequest](../backend_webtro/src/main/java/com/webtro/modules/rental/entity/RentalRequest.java) | Entity của bảng `rental_requests` |

Service gọi tới 4 thành phần:

| Gọi tới | Để làm gì | Repository phía sau |
|---|---|---|
| [RentalRequestRepository](../backend_webtro/src/main/java/com/webtro/modules/rental/repository/RentalRequestRepository.java) | Đọc, ghi bảng `rental_requests` | Chính nó |
| `ListingGateway` → [ListingGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/listing/adapter/ListingGatewayAdapter.java) | Lấy tin, đổi trạng thái tin | `ListingRepository`, `ListingImageRepository`, `WardRepository`, `RentalUnitRepository` |
| `UserGateway` → [UserGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/user/adapter/UserGatewayAdapter.java) | Lấy người dùng, kiểm tra hồ sơ chủ trọ | `UserRepository`, `LandlordProfileRepository` |
| `NotificationService` → [NotificationServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/notification/service/impl/NotificationServiceImpl.java) | Tạo thông báo | `NotificationPreferenceRepository`, `NotificationRepository` |

**Gateway là gì?** Là interface đứng giữa hai module. Module thuê phòng chỉ gọi `ListingGateway`, không gọi thẳng `ListingRepository` của module tin đăng. Class `...Adapter` là phần cài đặt thật của interface đó.

---

## 3. Bước 1: Người thuê gửi yêu cầu

### 3.1. Chuỗi gọi

```text
RentalRequestDialog.submit()
 └ rentalApi.create(462, "2026-12-23")
    └ POST /api/rental-requests
       └ JwtAuthenticationFilter                             → user id = 9
          └ RentalRequestController.create(request, user)
             └ RentalRequestServiceImpl.create(request, 9)
                ├ ListingGatewayAdapter.getBrief(462)        → ListingRepository
                ├ UserGatewayAdapter.getBrief(9)             → UserRepository
                ├ UserGatewayAdapter.hasLandlordProfile(3)   → LandlordProfileRepository
                ├ RentalRequestRepository.existsBy...(462, 9, OPEN_STATUSES)
                ├ RentalRequestRepository.saveAndFlush(rental)
                ├ UserGatewayAdapter.getBrief(9)             → lấy tên người thuê
                ├ NotificationServiceImpl.notifyUser(3, ...) → NotificationRepository
                └ toResponse(...)                            → 201 Created
```

### 3.2. Frontend

1. Bấm **"Thuê phòng"** ([ListingDetailPage.jsx:833](../frontend_webtro/src/pages/public/ListingDetailPage.jsx#L833)). Lúc này chỉ mở hộp thoại, chưa gọi API gửi yêu cầu. Nút chỉ hiện khi tin `ACTIVE`, người xem là người thuê hoặc khách, và tin hỗ trợ yêu cầu thuê. Khách bấm vào sẽ được mời đăng nhập.
2. Chọn ngày (mặc định là ngày mai), bấm **"Có"** → chạy `submit()` ([RentalRequestDialog.jsx:17](../frontend_webtro/src/components/rental/RentalRequestDialog.jsx#L17)).
3. `submit()` gọi `rentalApi.create(listingId, viewingDate)`.
4. `axiosClient` gắn token vào header rồi gửi:

```http
POST /api/rental-requests
Authorization: Bearer <accessToken>
Content-Type: application/json

{ "listingId": 462, "desiredViewingDate": "2026-12-23" }
```

Body **không có `tenantId`**. Backend lấy id người thuê từ token, nên không thể gửi yêu cầu thay người khác.

### 3.3. Bộ lọc JWT

[JwtAuthenticationFilter.doFilterInternal](../backend_webtro/src/main/java/com/webtro/security/JwtAuthenticationFilter.java#L38) chạy trước controller:

| Lời gọi | Tác dụng |
|---|---|
| `extractToken(request)` | Lấy token từ header `Authorization` |
| `jwtService.parseQuietly(token)` | Kiểm tra và giải mã token |
| `blacklistService.isBlacklisted(jti)` | Token đã bị thu hồi (ví dụ do đăng xuất) chưa |
| `authenticate(claims, request)` | Tạo `CustomUserDetails(id=9, role=ROLE_TENANT)` và đặt vào `SecurityContext` |

### 3.4. Controller

[RentalRequestController.create](../backend_webtro/src/main/java/com/webtro/modules/rental/controller/RentalRequestController.java#L38):

```java
@PostMapping
public ResponseEntity<...> create(
        @Valid @RequestBody CreateRentalRequest request,       // JSON → object
        @AuthenticationPrincipal CustomUserDetails user) {     // lấy từ token
    RentalRequestResponse data = rentalRequestService.create(request, user.getId());
    ...
}
```

- `@PreAuthorize("hasRole('TENANT')")` ở đầu class: không phải người thuê thì trả 403.
- `@Valid`: thiếu `listingId`, hoặc ngày ở quá khứ thì trả 400.
- Truyền xuống service: `request = {462, 2026-12-23}`, `tenantId = 9`.

### 3.5. Service `create(request, tenantId)`

[RentalRequestServiceImpl.java:55](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L55)

| Dòng | Lời gọi | Mục đích | Khi không đạt |
|---|---|---|---|
| 56 | `listingGateway.getBrief(462)` → `listingRepository.findAliveById(462)` | Lấy `ListingBrief`: `ownerId`, `status`, `title`, `rentalUnitId`... | 404 `LISTING_NOT_FOUND` |
| 57 | `userGateway.getBrief(9)` → `userRepository.findByIdAndDeletedAtIsNull(9)` | Tài khoản còn tồn tại | 404 `USER_NOT_FOUND` |
| 58 | So `listing.ownerId()` với `tenantId` | Không tự thuê tin của mình | 422 `CONTACT_FORBIDDEN_SELF` |
| 62 | `status == ACTIVE` và `publiclyVisible` | Tin đang cho thuê | 409 `RENTAL_LISTING_UNAVAILABLE` |
| 66 | `userGateway.hasLandlordProfile(3)` | Người đăng phải là chủ trọ; tin ở ghép của người thuê không có luồng duyệt | 422 `RENTAL_NOT_SUPPORTED_FOR_ROOMMATE` |
| 69 | So ngày xem với `businessToday()` (giờ Việt Nam) | Ngày xem không ở quá khứ | 400 `RENTAL_VIEWING_DATE_INVALID` |
| 72 | `existsByListingIdAndTenantIdAndStatusInAndDeletedAtIsNull(462, 9, OPEN_STATUSES)` | Chưa có yêu cầu đang mở cho tin này | 409 `RENTAL_REQUEST_ALREADY_OPEN` |
| 76 | `RentalRequest.builder()...build()` | Tạo đối tượng, `status = PENDING` | |
| 84 | `rentalRequestRepository.saveAndFlush(rental)` | Chạy `INSERT` ngay | 409 nếu vi phạm ràng buộc |
| 89 | `userGateway.getBrief(9)` | Lấy tên người thuê để ghi thông báo | |
| 90 | `notificationService.notifyUser(3, RENTAL_REQUEST_CREATED, tiêu đề, nội dung, "/quan-ly/yeu-cau-thue", null)` | Báo cho chủ trọ | |
| 95 | `toResponse(rental, listing, tenant)` | Đổi entity thành DTO trả về | |

`OPEN_STATUSES` = `PENDING`, `APPROVED`, `RENTED`.

**Vì sao chống trùng 2 lần (dòng 72 và 84)?** Nếu hai request tới cùng lúc, cả hai có thể cùng qua dòng 72 vì chưa cái nào kịp lưu. Khi đó khóa `UNIQUE uk_rental_requests_open_pair` trong database ([V23](../backend_webtro/src/main/resources/db/migration/V23__add_rental_requests.sql)) chặn cái thứ hai, và `catch` ở dòng 85 đổi lỗi đó thành 409.

### 3.6. Trả về

Controller trả **201 Created**. Frontend hiện "Đã gửi yêu cầu thuê phòng tới chủ trọ." rồi đóng hộp thoại.

---

## 4. Bước 2: Chủ trọ duyệt

### 4.1. Mở danh sách yêu cầu

```text
load()
 └ rentalApi.getForLandlord({ page, size, sort, status? })
    └ GET /api/landlord/rental-requests
       └ LandlordRentalRequestController.list(status, pageable, user)
          └ RentalRequestServiceImpl.listForLandlord(3, status, pageable)
             ├ findForLandlord(3, pageable)                   khi không lọc trạng thái
             ├ findForLandlordByStatus(3, status, pageable)   khi có lọc
             └ mapPage(page): lấy tin, người thuê, phòng theo lô (tránh N+1 truy vấn)
```

### 4.2. Bấm Duyệt

```text
execute()
 └ rentalApi.approve(22)
    └ PUT /api/landlord/rental-requests/22/approve
       └ LandlordRentalRequestController.approve(22, request, user)
          └ RentalRequestServiceImpl.approve(22, 3, request)
```

[approve](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L162) làm lần lượt:

1. `lockedForOwner(22, 3)`
   - `findAliveByIdForUpdate(22)`: chạy `SELECT ... FOR UPDATE`, khóa dòng này để giao dịch khác không sửa cùng lúc. Không có thì 404.
   - `listingGateway.getBrief(462)`: tin phải thuộc chủ trọ 3, sai thì 403.
2. `requireStatus(rental, PENDING)`: khác `PENDING` thì 422.
3. `listingGateway.getBrief(462)`: tin phải còn `ACTIVE`, không thì 409.
4. Gán `status = APPROVED`, `landlordNote = cleanNote(request)`, `approvedAt`, rồi `save(rental)`.
5. `notifyUser(9, RENTAL_REQUEST_APPROVED, ...)`: báo cho người thuê.

> Duyệt ở đây chỉ là **đồng ý lịch xem phòng**, chưa phải cho thuê. Tin vẫn `ACTIVE`, người khác vẫn gửi yêu cầu được.

---

## 5. Bước 3: Xác nhận đã thuê

Đây là bước quan trọng nhất vì một lần bấm thay đổi nhiều thứ cùng lúc. Hai bên gặp mặt, ký hợp đồng bên ngoài website, rồi chủ trọ mới bấm nút này.

```text
rentalApi.confirmRented(22)
 └ PUT /api/landlord/rental-requests/22/confirm-rented
    └ LandlordRentalRequestController.confirmRented(22, user)
       └ RentalRequestServiceImpl.confirmRented(22, 3)
          ├ lockedForOwner(22, 3)
          ├ requireStatus(rental, APPROVED)
          ├ ListingGatewayAdapter.getBrief(462)
          ├ existsByListingIdAndStatus...(462, RENTED)
          ├ existsByTenantIdAndStatus...(9, RENTED)
          ├ saveAndFlush(rental)
          ├ ListingGatewayAdapter.markRented(462, 3)
          ├ closeCompetingRequests(rental, listing)
          └ NotificationServiceImpl.notifyUser(9, RENTAL_CONFIRMED, ...)
```

[confirmRented](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L199) chia làm 4 phần:

**Phần 1: kiểm tra**

- Yêu cầu phải `APPROVED`, nếu không thì 422.
- Tin phải `ACTIVE`, nếu không thì 409.
- Tin chưa có ai đang thuê, nếu có thì 409 `RENTAL_LISTING_OCCUPIED`.
- Người thuê chưa thuê phòng khác, nếu có thì 409 `RENTAL_TENANT_ALREADY_RENTING`.

**Phần 2: lưu yêu cầu**

Gán `status = RENTED`, `rentedAt`, rồi `saveAndFlush`. Hai khóa `UNIQUE` trong database (mỗi tin một người thuê, mỗi người thuê một phòng) chặn nốt trường hợp xác nhận cùng lúc, trả 409 `RENTAL_CONCURRENCY_CONFLICT`.

**Phần 3: đổi trạng thái tin**

`markRented(462, 3)` gọi [`transitionRentalStatus(462, 3, MARK_RENTED)`](../backend_webtro/src/main/java/com/webtro/modules/listing/adapter/ListingGatewayAdapter.java#L210):

- `stateMachine.transition(ACTIVE, MARK_RENTED)` trả về `RENTED`. [ListingStateMachine](../backend_webtro/src/main/java/com/webtro/modules/listing/statemachine/ListingStateMachine.java) là nơi quy định trạng thái nào được chuyển sang trạng thái nào.
- `listingRepository.save(listing)`.
- Phát 2 sự kiện. **Sau khi commit**, các listener cập nhật số lượng tin theo danh mục, khu vực và chủ trọ.

**Phần 4: đóng các yêu cầu còn lại**

[`closeCompetingRequests`](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L250) xử lý các yêu cầu đang `PENDING` hoặc `APPROVED`:

| Yêu cầu nào | Tìm bằng | Chuyển thành | Thông báo |
|---|---|---|---|
| Người khác, cùng phòng này | `findByListingIdAndStatusIn...(462, WAITING_STATUSES)` | `REJECTED`, ghi chú "Phòng đã được cho thuê" | Có, cho người thuê đó |
| Cùng người thuê, ở phòng khác | `findByTenantIdAndStatusIn...(9, WAITING_STATUSES)` | `CANCELLED` | **Không báo cho ai** |

Toàn bộ nằm trong một `@Transactional`. Lỗi ở bất kỳ phần nào trước khi commit thì mọi thay đổi đều được hoàn tác.

---

## 6. Bước 4: Trả phòng

```text
rentalApi.confirmCheckedOut(22)
 └ PUT /api/landlord/rental-requests/22/confirm-checked-out
    └ LandlordRentalRequestController.confirmCheckedOut(22, user)
       └ RentalRequestServiceImpl.confirmCheckedOut(22, 3)
```

[confirmCheckedOut](../backend_webtro/src/main/java/com/webtro/modules/rental/service/impl/RentalRequestServiceImpl.java#L234):

1. `lockedForOwner(22, 3)`, rồi `requireStatus(rental, RENTED)`.
2. Gán `status = CHECKED_OUT`, `checkedOutAt`, rồi `saveAndFlush`.
3. `listingGateway.markAvailableAfterCheckout(462, 3)`: tin `RENTED → ACTIVE`, đặt lại ngày đăng và ngày hết hạn.
4. `notifyUser(9, RENTAL_CHECKED_OUT, ...)`.

**Đánh giá phòng:** người có yêu cầu `RENTED` hoặc `CHECKED_OUT` mới được đánh giá. Module đánh giá hỏi điều này qua [RentalEligibilityGatewayAdapter](../backend_webtro/src/main/java/com/webtro/modules/rental/adapter/RentalEligibilityGatewayAdapter.java).

---

## 7. Các nhánh phụ

| Thao tác | API | Hàm service | Điều kiện |
|---|---|---|---|
| Xem yêu cầu của tôi | `GET /api/rental-requests/my` | `listMine(tenantId, status, pageable)` | Chỉ thấy của mình |
| Đổi ngày xem | `PUT /api/rental-requests/{id}/viewing-date` | `updateViewingDate(id, tenantId, request)` | Chỉ khi `PENDING`; chủ trọ không được thông báo |
| Người thuê hủy | `PUT /api/rental-requests/{id}/cancel` | `cancel(id, tenantId)` | Xem bên dưới |
| Chủ trọ từ chối | `PUT /api/landlord/rental-requests/{id}/reject` | `reject(id, ownerId, request)` | `PENDING` hoặc `APPROVED` |
| Tin bị đóng hoặc xóa | Không có API riêng | [`ListingWithdrawnListener.onListingWithdrawn(event)`](../backend_webtro/src/main/java/com/webtro/modules/rental/listener/ListingWithdrawnListener.java) | Tự chuyển yêu cầu đang chờ thành `REJECTED` và báo người thuê |

**Quy tắc hủy:**

- `PENDING`: hủy lúc nào cũng được.
- `APPROVED`: chỉ hủy được khi còn ít nhất 2 ngày tới ngày xem. Ví dụ hôm nay 22/12 thì lịch 24/12 hủy được, lịch 23/12 thì không.
- Các trạng thái khác: không hủy được.

---

## 8. Phần dùng chung: thông báo và lỗi

**Thông báo**, hàm [`notifyUser(userId, type, title, content, actionUrl, metadata)`](../backend_webtro/src/main/java/com/webtro/modules/notification/service/impl/NotificationServiceImpl.java#L45):

1. `resolvePreference(userId, type)`: xem người nhận có tắt loại thông báo này không.
2. `notificationRepository.save(notification)`: lưu vào bảng `notifications`.

Thông báo thuê phòng mặc định chỉ hiện trên web, không gửi email.

**Lỗi:**

```text
service throw BusinessRuleException / ConflictException / ForbiddenException / ResourceNotFoundException
 └ GlobalExceptionHandler.handleBusiness(ex, req)   → JSON có errorCode và message
    └ apiHelper.normalizeError(error)               → frontend chuẩn hóa
       └ notify.apiError(error, ...)                → hiện thông báo lỗi trên màn hình
```

---

## 9. Bảng mã lỗi

| Mã lỗi | HTTP | Khi nào |
|---|---|---|
| `RENTAL_REQUEST_NOT_FOUND` | 404 | Không có yêu cầu này |
| `RENTAL_REQUEST_FORBIDDEN` | 403 | Yêu cầu không phải của bạn, hoặc tin không phải của bạn |
| `RENTAL_REQUEST_ALREADY_OPEN` | 409 | Đã có yêu cầu đang mở cho tin này |
| `RENTAL_REQUEST_INVALID_STATUS` | 422 | Thao tác không hợp với trạng thái hiện tại |
| `RENTAL_VIEWING_DATE_INVALID` | 400 | Ngày xem ở quá khứ |
| `RENTAL_CANCELLATION_DEADLINE_PASSED` | 422 | Hủy yêu cầu đã duyệt quá sát ngày xem |
| `RENTAL_LISTING_UNAVAILABLE` | 409 | Tin không còn `ACTIVE` |
| `RENTAL_LISTING_OCCUPIED` | 409 | Phòng đã có người thuê |
| `RENTAL_TENANT_ALREADY_RENTING` | 409 | Người thuê đang thuê phòng khác |
| `RENTAL_CONCURRENCY_CONFLICT` | 409 | Hai lần xác nhận xảy ra cùng lúc |
| `RENTAL_NOT_SUPPORTED_FOR_ROOMMATE` | 422 | Tin ở ghép không có luồng yêu cầu thuê |

---

## 10. Tự debug

Mở hai cửa sổ trình duyệt: cửa sổ thường đăng nhập `tenant1`, cửa sổ ẩn danh đăng nhập `landlord1`. Đặt breakpoint theo bảng:

| Làm gì trên web | Breakpoint | Xem biến |
|---|---|---|
| Người thuê bấm "Có" | `RentalRequestController` dòng 42 | `request`, `user` |
| (chạy tiếp) | `RentalRequestServiceImpl` dòng 58 | `listing`, `tenantId` |
| (chạy tiếp) | `RentalRequestServiceImpl` dòng 89 | `rental.id`, `rental.status` |
| Chủ trọ bấm "Duyệt" | `RentalRequestServiceImpl` dòng 166 | `rental.status`, `listing.status` |
| Chủ trọ bấm "Xác nhận đã thuê" | `RentalRequestServiceImpl` dòng 222 | Bấm `F11` để vào `markRented` |
| (chạy tiếp) | `RentalRequestServiceImpl` dòng 254 | `sameListing` |
| (chạy tiếp) | `RentalRequestServiceImpl` dòng 267 | `sameTenant` |
| Chủ trọ bấm "Đã trả phòng" | `RentalRequestServiceImpl` dòng 242 | `rental.status` |

- `F10`: chạy qua dòng hiện tại. `F11`: đi vào trong hàm. `Shift+F11`: thoát khỏi hàm. `F5`: chạy tới breakpoint kế tiếp.
- Frontend chỉ chờ 30 giây. Dừng lâu hơn thì web báo lỗi mạng, nhưng backend vẫn chạy tiếp khi bạn bấm `F5`; hãy tải lại trang để xem kết quả.
