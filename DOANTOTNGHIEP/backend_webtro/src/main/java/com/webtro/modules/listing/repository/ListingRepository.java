package com.webtro.modules.listing.repository;

import com.webtro.common.enums.ListingStatus;
import com.webtro.modules.listing.entity.Listing;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.time.Instant;
import java.util.Collection;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Repository cho {@link Listing}.
 *
 * <p>Xóa mềm KHÔNG dùng {@code @SQLRestriction}; điều kiện {@code deleted_at IS NULL} viết
 * tường minh. Trong service nghiệp vụ, KHÔNG gọi {@code findById} kế thừa — chỉ dùng
 * {@link #findAliveById} (luồng công khai/chủ sở hữu) hoặc {@link #findAnyById} (Admin/Moderator).
 */
@Repository
public interface ListingRepository
        extends JpaRepository<Listing, Long>, JpaSpecificationExecutor<Listing> {

    /** Dùng cho MỌI luồng công khai và luồng chủ sở hữu (bỏ qua tin đã xóa mềm). */
    @Query("SELECT l FROM Listing l WHERE l.id = :id AND l.deletedAt IS NULL")
    Optional<Listing> findAliveById(@Param("id") Long id);

    /** CHỈ dùng cho Admin/Moderator có LISTING_VIEW_ANY — thấy cả tin đã xóa mềm [§3.6]. */
    @Query("SELECT l FROM Listing l WHERE l.id = :id")
    Optional<Listing> findAnyById(@Param("id") Long id);

    /** Lấy tin theo slug (trang chi tiết công khai). */
    @Query("SELECT l FROM Listing l WHERE l.slug = :slug AND l.deletedAt IS NULL")
    Optional<Listing> findBySlugAlive(@Param("slug") String slug);

    /** Kiểm tra slug đã tồn tại (chưa xóa mềm) để đảm bảo duy nhất khi tạo/sửa tin. */
    boolean existsBySlugAndDeletedAtIsNull(String slug);

    /**
     * CHỈ dùng cho dữ liệu demo: lùi {@code created_at} của tin demo (chủ là tài khoản {@code @webtro.local})
     * tạo từ {@code since} về ngày đăng giả lập; tin chưa đăng thì lùi 1 ngày. Không đụng {@code updated_at}.
     */
    @Modifying(flushAutomatically = true)
    @Query(value = "UPDATE listings SET created_at = CASE WHEN published_at IS NOT NULL AND published_at < created_at "
            + "THEN published_at ELSE created_at - INTERVAL 1 DAY END, updated_at = updated_at "
            + "WHERE created_at >= :since AND owner_id IN (SELECT u.id FROM users u WHERE u.email LIKE '%@webtro.local')",
            nativeQuery = true)
    int backdateDemoListingsCreatedSince(@Param("since") Instant since);

    /** Slug đã có ở bất kỳ tin nào, kể cả tin đã xoá mềm (khớp phạm vi của uk_listings_slug). */
    boolean existsBySlug(String slug);

    /**
     * Đếm số tin đang bị {@code LOCKED} của một chủ trọ kể từ mốc {@code since} — phục vụ ngưỡng
     * kiểm duyệt §5.4 ({@code moderation.threshold.locked_listing_*}). Không có cột {@code locked_at}
     * riêng nên dùng {@code updated_at} làm mốc thời điểm chuyển sang LOCKED (lần sửa gần nhất).
     */
    @Query("SELECT COUNT(l) FROM Listing l WHERE l.ownerId = :ownerId "
            + "AND l.status = com.webtro.common.enums.ListingStatus.LOCKED "
            + "AND l.updatedAt >= :since AND l.deletedAt IS NULL")
    long countLockedListingsSince(@Param("ownerId") Long ownerId, @Param("since") Instant since);

    // ==================================================================
    //  Tổng hợp theo chủ trọ (canonical 4.4) — thêm cho dashboard chủ trọ
    // ==================================================================

    /** Số tin theo từng trạng thái của một chủ trọ (bỏ tin đã xóa mềm): {@code [status, count]}. */
    @Query("SELECT l.status, COUNT(l) FROM Listing l WHERE l.ownerId = :ownerId "
            + "AND l.deletedAt IS NULL GROUP BY l.status")
    List<Object[]> countByStatusForOwner(@Param("ownerId") Long ownerId);

    /** Shared status aggregation for owner-facing listing views. */
    default Map<ListingStatus, Long> countMapByStatusForOwner(Long ownerId) {
        Map<ListingStatus, Long> counts = new EnumMap<>(ListingStatus.class);
        for (Object[] row : countByStatusForOwner(ownerId)) {
            if (row[0] instanceof ListingStatus status) {
                counts.put(status, ((Number) row[1]).longValue());
            }
        }
        return counts;
    }

    /** Tổng số tin của một chủ trọ (bỏ tin đã xóa mềm). */
    @Query("SELECT COUNT(l) FROM Listing l WHERE l.ownerId = :ownerId AND l.deletedAt IS NULL")
    long countByOwner(@Param("ownerId") Long ownerId);

    /** Tổng lượt xem tất cả tin của một chủ trọ (bỏ tin đã xóa mềm). */
    @Query("SELECT COALESCE(SUM(l.viewCount), 0) FROM Listing l WHERE l.ownerId = :ownerId "
            + "AND l.deletedAt IS NULL")
    long sumViewCountForOwner(@Param("ownerId") Long ownerId);

    /** Tổng lượt lưu tất cả tin của một chủ trọ (bỏ tin đã xóa mềm). */
    @Query("SELECT COALESCE(SUM(l.favoriteCount), 0) FROM Listing l WHERE l.ownerId = :ownerId "
            + "AND l.deletedAt IS NULL")
    long sumFavoriteCountForOwner(@Param("ownerId") Long ownerId);

    /** So tin theo owner/status, bo qua xoa mem. */
    @Query("SELECT COUNT(l) FROM Listing l WHERE l.ownerId = :ownerId AND l.status = :status "
            + "AND l.deletedAt IS NULL")
    long countByOwnerAndStatus(@Param("ownerId") Long ownerId, @Param("status") ListingStatus status);

    /** So tin active sap het han trong cua so chi dinh. */
    @Query("SELECT COUNT(l) FROM Listing l WHERE l.ownerId = :ownerId "
            + "AND l.status = com.webtro.common.enums.ListingStatus.ACTIVE "
            + "AND l.expiredAt IS NOT NULL AND l.expiredAt > :now AND l.expiredAt <= :threshold "
            + "AND l.deletedAt IS NULL")
    long countExpiringSoonForOwner(@Param("ownerId") Long ownerId,
                                   @Param("now") Instant now,
                                   @Param("threshold") Instant threshold);

    /** Top tin cua chu tro theo luot xem. */
    @Query("SELECT l FROM Listing l WHERE l.ownerId = :ownerId AND l.status IN :statuses "
            + "AND l.deletedAt IS NULL ORDER BY l.viewCount DESC, l.updatedAt DESC")
    List<Listing> findTopForLandlordDashboard(@Param("ownerId") Long ownerId,
                                              @Param("statuses") Collection<ListingStatus> statuses,
                                              Pageable pageable);

    // ==================================================================
    //  Truy vấn phục vụ job nền (canonical mục 11) — thêm cho scheduler
    // ==================================================================

    /**
     * Tin thuộc {@code statuses} đã quá {@code expired_at} (ứng viên cho {@code ListingExpiryJob}).
     * Sắp theo {@code expired_at} tăng dần để xử lý tin quá hạn lâu nhất trước; phân trang để không
     * giữ transaction quá lâu.
     */
    @Query("SELECT l FROM Listing l WHERE l.status IN :statuses AND l.expiredAt IS NOT NULL "
            + "AND l.expiredAt < :now AND l.deletedAt IS NULL ORDER BY l.expiredAt ASC")
    List<Listing> findExpiredCandidates(@Param("statuses") Collection<ListingStatus> statuses,
                                        @Param("now") Instant now, Pageable pageable);

    /**
     * Tin sắp hết hạn cần nhắc chủ trọ ({@code ListingExpiryReminderJob}): còn hiệu lực, còn hạn
     * trong khoảng {@code (now, maxThreshold]} và chưa nhắc trong ngày hôm nay
     * ({@code expiry_reminder_sent_at} null hoặc trước {@code dayStart}). Việc xác định đúng mốc
     * "3 ngày"/"1 ngày" do job lọc lại theo số ngày còn lại.
     */
    @Query("SELECT l FROM Listing l WHERE l.status IN :statuses AND l.deletedAt IS NULL "
            + "AND l.expiredAt IS NOT NULL AND l.expiredAt > :now AND l.expiredAt <= :maxThreshold "
            + "AND (l.expiryReminderSentAt IS NULL OR l.expiryReminderSentAt < :dayStart) "
            + "ORDER BY l.expiredAt ASC")
    List<Listing> findExpiryReminderCandidates(@Param("statuses") Collection<ListingStatus> statuses,
                                               @Param("now") Instant now,
                                               @Param("maxThreshold") Instant maxThreshold,
                                               @Param("dayStart") Instant dayStart, Pageable pageable);

    /**
     * Tin còn cờ đẩy ({@code is_promoted = true}) nhưng đã quá {@code promoted_until} — dùng cho
     * {@code PromotionExpiryJob} gỡ cờ (phòng trường hợp lượt đẩy không còn khớp bản ghi subscription).
     */
    @Query("SELECT l FROM Listing l WHERE l.isPromoted = true AND l.promotedUntil IS NOT NULL "
            + "AND l.promotedUntil < :now AND l.deletedAt IS NULL")
    List<Listing> findExpiredPromotedListings(@Param("now") Instant now, Pageable pageable);

    /**
     * Tin mới xuất bản ({@code ACTIVE}) kể từ {@code since} — nguồn ứng viên cho
     * {@code NewMatchingListingNotifyJob}. Chỉ lấy tin còn hiệu lực, chưa xóa mềm.
     */
    @Query("SELECT l FROM Listing l WHERE l.status = com.webtro.common.enums.ListingStatus.ACTIVE "
            + "AND l.deletedAt IS NULL AND l.publishedAt IS NOT NULL AND l.publishedAt >= :since "
            + "ORDER BY l.publishedAt DESC")
    List<Listing> findNewActiveListingsSince(@Param("since") Instant since, Pageable pageable);

    // ==================================================================
    //  Truy vấn phục vụ màn quản trị AI (canonical 4.19) — thêm cho AdminAiController
    // ==================================================================

    /**
     * Tin bị AI đánh cờ lệch giá ({@code price_deviation_flag = true}) — nguồn cho danh sách tin
     * nghi ngờ lệch giá ở màn quản trị AI ({@code AI_LOG_VIEW}). Bỏ qua tin đã xóa mềm.
     */
    @Query("SELECT l FROM Listing l WHERE l.priceDeviationFlag = true AND l.deletedAt IS NULL")
    Page<Listing> findPriceDeviationFlagged(Pageable pageable);

    Page<Listing> findByStatusAndDeletedAtIsNull(ListingStatus status, Pageable pageable);

    /**
     * Snapshot tin thật đang công khai để huấn luyện AI. Dữ liệu demo dùng domain nội bộ bị loại
     * ngay tại DB để tổng số trang và nội dung luôn nhất quán.
     */
    @Query(value = """
            SELECT l.*
            FROM listings l
            JOIN users u ON u.id = l.owner_id
            WHERE l.status = 'ACTIVE'
              AND l.deleted_at IS NULL
              AND l.published_at IS NOT NULL
              AND (l.expired_at IS NULL OR l.expired_at > UTC_TIMESTAMP())
              AND l.price > 0
              AND l.area > 0
              AND u.deleted_at IS NULL
              AND LOWER(u.email) NOT LIKE '%@webtro.local'
            ORDER BY l.id ASC
            """,
            countQuery = """
            SELECT COUNT(*)
            FROM listings l
            JOIN users u ON u.id = l.owner_id
            WHERE l.status = 'ACTIVE'
              AND l.deleted_at IS NULL
              AND l.published_at IS NOT NULL
              AND (l.expired_at IS NULL OR l.expired_at > UTC_TIMESTAMP())
              AND l.price > 0
              AND l.area > 0
              AND u.deleted_at IS NULL
              AND LOWER(u.email) NOT LIKE '%@webtro.local'
            """,
            nativeQuery = true)
    Page<Listing> findTrainingExportCandidates(Pageable pageable);

    // ==================================================================
    //  Phòng (rental_units) — docs/DANH_GIA_THEO_PHONG_DOI_CHIEU.md mục 3, 10
    // ==================================================================

    /** Mọi tin của một phòng, kể cả tin đã đóng/xoá mềm (lịch sử đăng tin của phòng). */
    @Query("SELECT l FROM Listing l WHERE l.rentalUnitId = :unitId ORDER BY l.createdAt DESC")
    List<Listing> findAllByRentalUnit(@Param("unitId") Long unitId);

    /** Tin chưa xoá mềm của nhiều phòng — dùng khi dựng danh sách "Phòng của tôi". */
    @Query("SELECT l FROM Listing l WHERE l.rentalUnitId IN :unitIds AND l.deletedAt IS NULL "
            + "ORDER BY l.createdAt DESC")
    List<Listing> findAliveByRentalUnits(@Param("unitIds") Collection<Long> unitIds);

    /** Tin "sống" của phòng (RU-2: tối đa một). */
    @Query("SELECT l FROM Listing l WHERE l.rentalUnitId = :unitId AND l.status IN :statuses "
            + "AND l.deletedAt IS NULL ORDER BY l.createdAt DESC")
    List<Listing> findByRentalUnitAndStatuses(@Param("unitId") Long unitId,
                                             @Param("statuses") Collection<ListingStatus> statuses);

    /**
     * Chép điểm phòng sang MỌI tin của phòng (kể cả tin đã đóng/xoá mềm) — mục 10.2 bước 4.
     * Đọc thẳng từ {@code rental_units} nên tin và phòng luôn mang cùng một giá trị. Giữ nguyên
     * {@code updated_at} vì đây không phải chủ tin sửa tin.
     */
    @Modifying(flushAutomatically = true)
    @Query(value = "UPDATE listings l JOIN rental_units u ON u.id = l.rental_unit_id "
            + "SET l.average_rating = u.average_rating, l.review_count = u.review_count, "
            + "l.updated_at = l.updated_at WHERE l.rental_unit_id = :unitId", nativeQuery = true)
    int copyRatingFromUnit(@Param("unitId") Long unitId);

    /** Số tin có điểm lệch với phòng của nó — phải luôn bằng 0 (mục 10.4). */
    @Query(value = "SELECT COUNT(*) FROM listings l JOIN rental_units u ON u.id = l.rental_unit_id "
            + "WHERE l.average_rating <> u.average_rating OR l.review_count <> u.review_count",
            nativeQuery = true)
    long countRatingMismatchWithUnit();
}
