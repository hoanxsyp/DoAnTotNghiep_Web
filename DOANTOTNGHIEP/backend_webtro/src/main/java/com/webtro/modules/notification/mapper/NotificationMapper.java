package com.webtro.modules.notification.mapper;

import com.webtro.common.enums.NotificationType;
import com.webtro.modules.notification.dto.response.NotificationPreferenceResponse;
import com.webtro.modules.notification.dto.response.NotificationResponse;
import com.webtro.modules.notification.entity.Notification;
import com.webtro.modules.notification.entity.NotificationPreference;
import com.webtro.modules.notification.service.NotificationDefaults;
import org.springframework.stereotype.Component;

import java.util.EnumMap;
import java.util.EnumSet;
import java.util.Map;
import java.util.Set;

/**
 * Chuyển đổi entity &lt;-&gt; DTO cho module notification (canonical luật 3 — nơi DUY NHẤT map).
 * Viết thủ công bằng Builder, không MapStruct.
 */
@Component
public class NotificationMapper {

    /** Loại có icon SUCCESS (kết quả tích cực). */
    private static final Set<NotificationType> ICON_SUCCESS = EnumSet.of(
            NotificationType.ACCOUNT_REGISTERED,
            NotificationType.LISTING_APPROVED,
            NotificationType.PAYMENT_SUCCESS);

    /** Loại có icon WARNING (cần chú ý). */
    private static final Set<NotificationType> ICON_WARNING = EnumSet.of(
            NotificationType.LISTING_EXPIRING,
            NotificationType.LISTING_EXPIRED,
            NotificationType.REPORT_THRESHOLD,
            NotificationType.VIOLATION_WARNING);

    /** Loại có icon ERROR (tiêu cực/chặn). */
    private static final Set<NotificationType> ICON_ERROR = EnumSet.of(
            NotificationType.LISTING_REJECTED,
            NotificationType.LISTING_LOCKED,
            NotificationType.PAYMENT_FAILED,
            NotificationType.ACCOUNT_LOCKED);

    /** Trang mở khi bấm vào thông báo không kèm đường dẫn riêng (gồm cả các thông báo đã lưu trước đây). */
    private static final Map<NotificationType, String> DEFAULT_URL = new EnumMap<>(Map.ofEntries(
            Map.entry(NotificationType.ACCOUNT_REGISTERED, "/tai-khoan/ho-so"),
            Map.entry(NotificationType.ACCOUNT_LOCKED, "/tai-khoan/ho-so"),
            Map.entry(NotificationType.ACCOUNT_VERIFICATION, "/quan-ly/ho-so-chu-tro"),
            Map.entry(NotificationType.LISTING_APPROVED, "/quan-ly/tin-dang"),
            Map.entry(NotificationType.LISTING_REJECTED, "/quan-ly/tin-dang?status=REJECTED"),
            Map.entry(NotificationType.LISTING_LOCKED, "/quan-ly/tin-dang"),
            Map.entry(NotificationType.LISTING_HIDDEN, "/quan-ly/tin-dang?status=HIDDEN"),
            Map.entry(NotificationType.VIOLATION_WARNING, "/quan-ly/tin-dang"),
            Map.entry(NotificationType.NEW_COMMENT, "/quan-ly/tin-dang"),
            Map.entry(NotificationType.NEW_REVIEW, "/quan-ly/phong"),
            Map.entry(NotificationType.PAYMENT_SUCCESS, "/quan-ly/thanh-toan"),
            Map.entry(NotificationType.PAYMENT_FAILED, "/quan-ly/thanh-toan"),
            Map.entry(NotificationType.REPORT_THRESHOLD, "/admin/bao-cao")));

    /**
     * Map một thông báo sang DTO. {@code targetType/targetId} lấy từ
     * {@code refType/refId}; {@code targetUrl} xem {@link #targetUrl}; {@code read/readAt} từ {@code isRead/readAt}.
     */
    public NotificationResponse toResponse(Notification n) {
        return NotificationResponse.builder()
                .id(n.getId())
                .type(n.getType())
                .typeLabel(n.getType() != null ? n.getType().getLabel() : null)
                .title(n.getTitle())
                .content(n.getContent())
                .iconType(iconType(n.getType()))
                .targetType(n.getRefType())
                .targetId(n.getRefId())
                .targetUrl(targetUrl(n))
                .read(Boolean.TRUE.equals(n.getIsRead()))
                .readAt(n.getReadAt())
                .createdAt(n.getCreatedAt())
                .build();
    }

    /**
     * Dựng dòng cài đặt cho một loại. {@code saved} = bản ghi tùy chọn đã lưu (có thể null →
     * dùng mặc định: in-app bật, email theo {@link NotificationDefaults#emailDefaultOn}).
     * Loại bắt buộc luôn hiển thị bật cả hai kênh và {@code optional = false}.
     */
    public NotificationPreferenceResponse toPreferenceResponse(NotificationType type,
                                                               NotificationPreference saved) {
        boolean mandatory = NotificationDefaults.isMandatory(type);
        boolean inApp;
        boolean email;
        if (mandatory) {
            inApp = true;
            email = true;
        } else if (saved != null) {
            inApp = Boolean.TRUE.equals(saved.getInApp());
            email = Boolean.TRUE.equals(saved.getEmail());
        } else {
            inApp = true;
            email = NotificationDefaults.emailDefaultOn(type);
        }
        return NotificationPreferenceResponse.builder()
                .type(type)
                .typeLabel(type.getLabel())
                .inApp(inApp)
                .email(email)
                .optional(!mandatory)
                .build();
    }

    private String targetUrl(Notification n) {
        // Trang /tin/:slugId đọc id ở cuối đường dẫn, nên dựng từ ref_id thay vì slug đã lưu.
        if ("LISTING".equals(n.getRefType()) && n.getRefId() != null) {
            return "/tin/" + n.getRefId();
        }
        String link = n.getLink();
        // Bản cũ lưu "/admin/reports/target/..." — frontend không có trang này.
        if (link == null || link.isBlank() || link.startsWith("/admin/reports/")) {
            return n.getType() == null ? null : DEFAULT_URL.get(n.getType());
        }
        return link;
    }

    private String iconType(NotificationType type) {
        if (type == null) {
            return "INFO";
        }
        if (ICON_SUCCESS.contains(type)) {
            return "SUCCESS";
        }
        if (ICON_ERROR.contains(type)) {
            return "ERROR";
        }
        if (ICON_WARNING.contains(type)) {
            return "WARNING";
        }
        return "INFO";
    }
}
