package com.roomfinder.chat.listing;

import com.roomfinder.chat.domain.Room;
import com.roomfinder.chat.model.Filters;

import java.util.List;
import java.util.Map;

/**
 * Nguồn dữ liệu phòng cho tầng Retrieval — tách để đổi giữa DB demo của chatbot
 * ({@link DbRoomSource}) và tin đăng thật của web ({@link BackendRoomSource}) bằng cấu hình
 * {@code roomfinder.listing.source}, không đụng logic nới lỏng / rerank / NLG.
 */
public interface RoomSource {

    /**
     * Lọc cứng theo {@code f}. Có {@code centerLat/centerLng} thì chỉ lấy phòng trong
     * {@code radiusM} và sắp theo khoảng cách tăng dần; không có thì sắp theo giá tăng dần.
     */
    List<Room> search(Filters f, Double centerLat, Double centerLng, double radiusM, int limit);

    /**
     * Như {@link #search} nhưng kèm số phòng THẬT SỰ khớp bộ lọc (không bị cắt bởi {@code limit}).
     * Mặc định chỉ biết số phòng đã lấy về; nguồn đếm được tổng (API tìm kiếm của web) ghi đè.
     */
    default RoomPage searchPage(Filters f, Double centerLat, Double centerLng, double radiusM, int limit) {
        return RoomPage.ofList(search(f, centerLat, centerLng, radiusM, limit), limit);
    }

    /** Phòng theo id (bỏ qua id không còn tồn tại / không còn công khai); thứ tự không đảm bảo. */
    List<Room> findByIds(List<Long> ids);

    /**
     * Tham số trang Tìm kiếm của web ({@code /tim-kiem?...}) cho ra đúng tập phòng mà {@code f} lọc
     * (không theo bán kính). Mỗi khóa một giá trị, nhiều giá trị nối bằng dấu phẩy. Rỗng = nguồn này
     * không phải tin đăng của web (DB demo) → không dựng link.
     */
    default Map<String, String> webSearchParams(Filters f) {
        return Map.of();
    }
}
