package com.webtro.modules.notification.mapper;

import com.webtro.common.enums.NotificationType;
import com.webtro.modules.notification.entity.Notification;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

class NotificationMapperTest {

    private final NotificationMapper mapper = new NotificationMapper();

    private String targetUrl(NotificationType type, String link, String refType, Long refId) {
        return mapper.toResponse(Notification.builder()
                .type(type).link(link).refType(refType).refId(refId).build()).getTargetUrl();
    }

    @Test
    @DisplayName("Có đường dẫn riêng → giữ nguyên")
    void keepsOwnLink() {
        assertEquals("/tin/470", targetUrl(NotificationType.LISTING_APPROVED, "/tin/470", null, null));
    }

    /** Các loại này được gửi không kèm đường dẫn, hoặc đã từng như vậy nên DB còn bản ghi cũ. */
    @ParameterizedTest
    @EnumSource(names = {"ACCOUNT_REGISTERED", "ACCOUNT_LOCKED", "ACCOUNT_VERIFICATION", "LISTING_APPROVED",
            "LISTING_REJECTED", "LISTING_LOCKED", "LISTING_HIDDEN", "VIOLATION_WARNING", "NEW_COMMENT",
            "NEW_REVIEW", "PAYMENT_SUCCESS", "PAYMENT_FAILED"})
    @DisplayName("Không có đường dẫn → trang mặc định theo loại")
    void fallsBackByType(NotificationType type) {
        assertNotNull(targetUrl(type, null, null, null));
    }

    @Test
    @DisplayName("Tham chiếu tới tin → dùng id, không dùng slug đã lưu")
    void listingRefUsesId() {
        assertEquals("/tin/12", targetUrl(NotificationType.NEW_COMMENT, "/tin/phong-tro-abc-5", "LISTING", 12L));
    }

    @Test
    @DisplayName("Đường dẫn báo cáo cũ không có trang → trang Báo cáo")
    void oldReportLink() {
        assertEquals("/admin/bao-cao",
                targetUrl(NotificationType.REPORT_THRESHOLD, "/admin/reports/target/LISTING/7", null, null));
    }
}
