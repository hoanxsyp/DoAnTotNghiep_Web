# Luồng tìm kiếm phòng: đi từ ô tìm kiếm tới database

Tài liệu đi theo đúng thứ tự code chạy: giao diện → API → controller → service → specification → repository → database.

- Đọc từ code ngày 22/12/2026. Nếu số dòng bị lệch, hãy tìm theo tên hàm.
- Ví dụ dùng xuyên suốt: `tenant1` (id **9**) tìm phòng ở Hà Nội (`provinceId = 1`), giá tối đa 5 triệu.
- Phần token và bộ lọc JWT giống mọi luồng khác, xem [16_LUONG_THUE_PHONG.md, mục 3.3](16_LUONG_THUE_PHONG.md#33-bộ-lọc-jwt).

**Mục lục**

1. [Nhìn nhanh toàn luồng](#1-nhìn-nhanh-toàn-luồng)
2. [Các lớp tham gia](#2-các-lớp-tham-gia)
3. [Frontend: bộ lọc nằm trên URL](#3-frontend-bộ-lọc-nằm-trên-url)
4. [Controller](#4-controller)
5. [Service `search`](#5-service-search)
6. [Specification: ghép điều kiện lọc](#6-specification-ghép-điều-kiện-lọc)
7. [Sắp xếp và phân trang](#7-sắp-xếp-và-phân-trang)
8. [Lưu lịch sử tìm kiếm](#8-lưu-lịch-sử-tìm-kiếm)
9. [Các API đi kèm](#9-các-api-đi-kèm)
10. [Bảng mã lỗi](#10-bảng-mã-lỗi)
11. [Điểm cần biết](#11-điểm-cần-biết)
12. [Tự debug](#12-tự-debug)

---

## 1. Nhìn nhanh toàn luồng

API chính: **`GET /api/search/listings`**. Khách chưa đăng nhập cũng gọi được.

```text
SearchPage (URL thay đổi)
 └ searchApi.searchListings({ provinceId: 1, priceTo: 5000000, page: 0, size, sort })
    └ GET /api/search/listings?provinceId=1&priceTo=5000000&...
       └ ListingSearchController.searchListings(request, pageable, principal)
          └ ListingSearchServiceImpl.search(request, pageable, principal)
             ├ validate(request)                              → ListingSortOption
             ├ ListingVisibilityService.publicStatuses()      → [ACTIVE, NEED_REVIEW]
             ├ buildSpecification(request, publicStatuses, now, sort)
             ├ sanitizePageable(pageable)
             ├ ListingRepository.findAll(spec, pageable)      → 1 câu SELECT + 1 câu COUNT
             ├ ListingMapper.toSummary(listing, false)        → DTO từng tin
             ├ markFavorited(response, 9)                     → tin nào đã lưu
             └ publishSearchHistory(9, request, 120)          → phát sự kiện
                └ (sau commit) SearchHistoryListener.onSearchPerformed(event)
                   └ SearchHistoryRepository.save(...)
```

Hai bước cuối chỉ chạy khi người dùng đã đăng nhập.

---

## 2. Các lớp tham gia

| Lớp | Vai trò |
|---|---|
| [SearchPage.jsx](../frontend_webtro/src/pages/public/SearchPage.jsx) | Trang `/tim-kiem`: bộ lọc, danh sách, phân trang |
| [searchApi.js](../frontend_webtro/src/api/searchApi.js) | Gọi API |
| [ListingSearchController](../backend_webtro/src/main/java/com/webtro/modules/search/controller/ListingSearchController.java) | Nhận tham số |
| [ListingSearchRequest](../backend_webtro/src/main/java/com/webtro/modules/search/dto/request/ListingSearchRequest.java) | DTO chứa mọi bộ lọc |
| [ListingSearchServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java) | Kiểm tra, dựng truy vấn, trả kết quả |
| [ListingSpecifications](../backend_webtro/src/main/java/com/webtro/modules/search/specification/ListingSpecifications.java) | Mỗi hàm là một điều kiện `WHERE` |
| [ListingSortOption](../backend_webtro/src/main/java/com/webtro/modules/search/specification/ListingSortOption.java) | Danh sách kiểu sắp xếp được phép |
| [ListingVisibilityServiceImpl](../backend_webtro/src/main/java/com/webtro/modules/listing/service/impl/ListingVisibilityServiceImpl.java) | Quyết định trạng thái nào được hiện công khai |
| [SearchHistoryListener](../backend_webtro/src/main/java/com/webtro/modules/interaction/listener/SearchHistoryListener.java) | Lưu lịch sử tìm kiếm |

Module tìm kiếm **không có repository riêng**. Nó dùng `ListingRepository` của module tin đăng, vì repository này kế thừa `JpaSpecificationExecutor` nên nhận được điều kiện lọc động.

---

## 3. Frontend: bộ lọc nằm trên URL

Trang tìm kiếm không giữ bộ lọc trong `useState`, mà đọc từ URL:

```text
/tim-kiem?provinceId=1&priceTo=5000000&page=0&sort=price,asc
```

Các bước:

1. Người dùng đổi bộ lọc → `updateParam(key, value)` sửa URL và đưa `page` về 0.
2. URL đổi → `useEffect` ở [SearchPage.jsx:335](../frontend_webtro/src/pages/public/SearchPage.jsx#L335) chạy lại.
3. Gom các tham số thuộc `FILTER_KEYS`, thêm `page`, `size`, `sort`.
4. Gọi `searchApi.searchListings(params)`.
5. Không có kết quả thì gọi thêm `listingApi.getSuggested({ source: 'LOW_RESULT_SEARCH', size: 6 })` để gợi ý.

**Lợi ích:** copy đường dẫn gửi cho người khác là ra đúng kết quả, bấm nút Back vẫn đúng, tải lại trang không mất bộ lọc.

Biến `alive` trong `useEffect` để bỏ qua kết quả của lần gọi cũ. Nếu đổi bộ lọc nhanh, kết quả về muộn không ghi đè kết quả mới.

---

## 4. Controller

[ListingSearchController.searchListings](../backend_webtro/src/main/java/com/webtro/modules/search/controller/ListingSearchController.java#L53):

```java
public ResponseEntity<...> searchListings(
        @Valid @ParameterObject ListingSearchRequest request,      // query string → object
        @PageableDefault(size = 20) Pageable pageable,             // page, size
        @AuthenticationPrincipal CustomUserDetails principal)      // null nếu là khách
```

`@Valid` kiểm tra từng trường riêng lẻ, ví dụ giá không âm, `radiusKm` từ 0,5 đến 50. Sai thì trả 400.

---

## 5. Service `search`

[ListingSearchServiceImpl.java:86](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java#L86)

| Dòng | Lời gọi | Kết quả trong ví dụ |
|---|---|---|
| 89 | `validate(request)` | `RELEVANCE` |
| 91 | `listingVisibilityService.publicStatuses()` | `[ACTIVE, NEED_REVIEW]` |
| 93 | `buildSpecification(request, publicStatuses, now, sort)` | Điều kiện `WHERE` + `ORDER BY` |
| 94 | `sanitizePageable(pageable)` | `page=0, size=20`, bỏ sort của client |
| 96 | `listingRepository.findAll(spec, effective)` | `Page<Listing>`, 120 tin lúc chạy thử |
| 101 | `listingMapper.toSummary(listing, false)` | DTO, `false` = góc nhìn của khách |
| 106 | `markFavorited(response, 9)` | Gắn `favoritedByMe` cho từng tin |
| 107 | `publishSearchHistory(9, request, 120)` | Phát `SearchPerformedEvent` |

### 5.1. `validate` kiểm tra gì

[Dòng 126](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java#L126). `@Valid` không so được hai trường với nhau, nên phần này nằm trong service:

- Giá từ > giá đến, diện tích từ > diện tích đến.
- Từ khóa quá 100 ký tự, hoặc chứa `<`, `>`, `;`, `--`, `/*`.
- Có quận mà không có tỉnh, có phường mà không có quận.
- Quá 20 tiện ích.
- Kiểu sắp xếp không nằm trong danh sách cho phép.

Hai con số 100 và 20 đọc từ bảng `system_configs`, admin sửa được.

### 5.2. Tin nào được hiện

Ba điều kiện luôn có, người dùng không bỏ được:

- `alive()`: chưa bị xóa mềm.
- `statusIn(publicStatuses)`: trạng thái công khai. `NEED_REVIEW` có mặt vì cấu hình `listing.need_review.publicly_visible = true`.
- `notExpired(now)`: chưa hết hạn.

### 5.3. `markFavorited`

[Dòng 113](../backend_webtro/src/main/java/com/webtro/modules/search/service/impl/ListingSearchServiceImpl.java#L113) gọi `favoriteStatusGateway.favoritedListingIds(9, danhSachId)`. Chỉ **một** câu truy vấn `IN (...)` cho cả trang, thay vì hỏi từng tin.

---

## 6. Specification: ghép điều kiện lọc

Mỗi hàm trong `ListingSpecifications` trả về một điều kiện, hoặc `null` nếu người dùng không chọn bộ lọc đó:

```java
public static Specification<Listing> priceTo(BigDecimal priceTo) {
    return priceTo == null ? null
            : (root, query, cb) -> cb.lessThanOrEqualTo(root.get("price"), priceTo);
}
```

`buildSpecification` bỏ các `null`, rồi nối phần còn lại bằng `AND`. Ví dụ trên cho ra câu SQL gần như sau:

```sql
SELECT * FROM listings l
WHERE l.deleted_at IS NULL
  AND l.status IN ('ACTIVE', 'NEED_REVIEW')
  AND (l.expired_at IS NULL OR l.expired_at > NOW())
  AND EXISTS (SELECT 1 FROM wards w ... WHERE w.id = l.ward_id AND <tỉnh của phường> = 1)
  AND l.price <= 5000000
ORDER BY <độ ưu tiên tin đẩy> DESC, l.published_at DESC, l.id DESC
LIMIT 20;
```

Một số điều kiện đáng chú ý:

| Bộ lọc | Cách khớp |
|---|---|
| `keyword` | `LIKE '%...%'` trên tiêu đề, mô tả **hoặc** địa chỉ chi tiết |
| `provinceId`, `districtId` | `EXISTS` qua bảng phường, vì tin chỉ lưu `ward_id` |
| `categoryCode` | Nhiều mã, khớp **một** là được (OR) |
| `amenityIds` | Phải có **đủ tất cả** (AND), mỗi tiện ích một `EXISTS` |
| `petAllowed`, `parkingAvailable` | Chỉ lọc khi `true`; không tick nghĩa là lấy cả hai loại |
| `latitude`, `longitude`, `radiusKm` | Lọc theo khung chữ nhật quanh tâm, không phải hình tròn |

**Có bị SQL injection không?** Không. Giá trị được truyền dạng tham số qua JPA Criteria, không nối chuỗi SQL.

---

## 7. Sắp xếp và phân trang

[`orderBy(sort, now)`](../backend_webtro/src/main/java/com/webtro/modules/search/specification/ListingSpecifications.java#L314) xếp theo 3 tầng:

1. **Tin đẩy còn hạn** luôn đứng đầu, theo `promotionPriority`. Tin đẩy hết hạn được tính là 0.
2. Tiêu chí người dùng chọn: mới nhất, giá, diện tích, lượt xem.
3. `id` giảm dần, để hai tin bằng nhau không đổi chỗ giữa các trang.

Vì vậy chọn "Giá thấp → cao" vẫn có thể thấy tin đắt ở đầu: đó là tin trả phí.

`sanitizePageable` giới hạn tối đa 100 tin mỗi trang và bỏ `sort` của Spring. Thứ tự chỉ do `ListingSortOption` quyết định, nên client không thể sắp theo cột tùy ý.

---

## 8. Lưu lịch sử tìm kiếm

```text
publishSearchHistory(9, request, 120)
 ├ objectMapper.writeValueAsString(request)   → {"provinceId":1,"priceTo":5000000}
 └ eventPublisher.publishEvent(new SearchPerformedEvent(9, null, json, 120, null))
      ⋮  transaction tìm kiếm commit xong
SearchHistoryListener.onSearchPerformed(event)
 └ searchHistoryRepository.save(...)          → bảng search_histories
```

- `@TransactionalEventListener(AFTER_COMMIT)`: chạy **sau khi** transaction tìm kiếm commit.
- `REQUIRES_NEW`: mở transaction mới, vì hàm `search` là `readOnly = true`, không ghi được.
- Listener vẫn chạy trên **cùng luồng xử lý** với request, vì không có `@Async`. Comment trong code ghi "phi đồng bộ", nhưng thực tế chỉ là tách transaction.

---

## 9. Các API đi kèm

| API | Hàm | Dùng để |
|---|---|---|
| `GET /api/listings/{id}/related` | `related(listingId, size, principal)` | Tin tương tự: cùng tỉnh, giá lệch tối đa 30%, rồi chấm điểm. Hiện chưa có màn hình nào gọi |
| `GET /api/listings/suggested` | `SuggestedListingController` | Gợi ý khi tìm không ra kết quả và ở trang chủ |
| `GET /api/provinces`, `/provinces/{id}/districts` | `CatalogController` | Danh sách khu vực cho bộ lọc |
| `GET /api/search/histories` | `HistoryServiceImpl.listSearches(userId, pageable)` | Xem lịch sử tìm kiếm |
| `DELETE /api/search/histories` | `HistoryServiceImpl.deleteSearches(userId, id)` | Xóa một hoặc tất cả |

Chatbot cũng gọi chính `GET /api/search/listings`, xem [21_LUONG_CHATBOT.md](21_LUONG_CHATBOT.md).

---

## 10. Bảng mã lỗi

Tất cả là HTTP 400.

| Mã lỗi | Khi nào |
|---|---|
| `PRICE_RANGE_INVALID` | Giá từ lớn hơn giá đến |
| `AREA_RANGE_INVALID` | Diện tích từ lớn hơn diện tích đến |
| `KEYWORD_TOO_LONG` | Từ khóa quá 100 ký tự |
| `KEYWORD_INVALID_CHARACTER` | Từ khóa có ký tự bị cấm |
| `FILTER_COMBINATION_INVALID` | Chọn quận mà thiếu tỉnh, hoặc phường mà thiếu quận |
| `TOO_MANY_AMENITY_FILTERS` | Quá 20 tiện ích |
| `INVALID_SORT_FIELD` | Kiểu sắp xếp không được phép |

---

## 11. Điểm cần biết

- **Đã sửa 22/12/2026: từ khóa có `;` hoặc `--` làm trang báo lỗi.** Giờ `sanitizeKeyword` xóa đúng các ký tự backend cấm. Nếu bộ lọc vẫn sai (400), trang hiện lý do của backend kèm nút "Xóa toàn bộ bộ lọc" thay vì "Thử lại". Bỏ chip tỉnh hoặc quận thì bỏ luôn cấp dưới, để không còn lỗi "quận thiếu tỉnh".
- **Sắp theo khoảng cách chưa có thật.** `distance,asc` được chấp nhận nhưng đang xếp theo tin mới nhất.
- **`LIKE '%...%'` không dùng được index thường**, nên dữ liệu lớn sẽ chậm. Hướng cải tiến là full-text search.
- **Mỗi tin trong trang vẫn tốn thêm vài truy vấn** trong `toSummary` (danh mục, ảnh đại diện, địa chỉ). Trang tối đa 100 tin nên chưa đáng lo.

---

## 12. Tự debug

Đăng nhập `tenant1`, mở trang tìm kiếm rồi đổi bộ lọc giá.

| Breakpoint | Xem biến |
|---|---|
| `ListingSearchServiceImpl` dòng 89 | `request`, `principal` (thử lại khi chưa đăng nhập để thấy `null`) |
| `ListingSearchServiceImpl` dòng 93 | `sort`, `publicStatuses` |
| `ListingSearchServiceImpl` dòng 105 | `page.getTotalElements()`, `response.items` |
| `SearchHistoryListener` dòng 26 | `event.criteriaJson` |

Muốn thấy câu SQL thật, xem log của backend nếu đã bật log SQL, hoặc đặt breakpoint ở dòng 96 rồi bấm `F10`.
