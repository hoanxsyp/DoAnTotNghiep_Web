package com.roomfinder.chat.model;

import com.roomfinder.chat.domain.Room;
import com.roomfinder.chat.listing.RoomPage;
import lombok.AllArgsConstructor;
import lombok.Getter;

import java.util.List;

/**
 * Kết quả tầng retrieval kèm cờ nới lỏng (§5.3).
 *
 * <p>{@code usedFilters} là bộ lọc của ĐÚNG lượt truy vấn ra {@code rooms} (sau khi nới, nếu có) —
 * dùng dựng link "xem tất cả" trên trang Tìm kiếm của web cho khớp với phòng bot vừa gợi ý.
 * {@code geoSearch} = tìm theo bán kính quanh điểm mốc (trang Tìm kiếm chưa lọc được kiểu này).
 * {@code totalMatches} = số phòng thật sự khớp bộ lọc đó ({@code rooms} chỉ là tối đa top-K phòng đầu);
 * {@code totalExact = false} nghĩa là {@code totalMatches} chỉ là số tối thiểu.
 */
@Getter
@AllArgsConstructor
public class RetrievalResult {
    private final List<Room> rooms;
    private final boolean relaxed;
    private final String relaxationNote;   // mô tả đã nới gì, null nếu không nới
    private final Filters usedFilters;
    private final boolean geoSearch;
    private final long totalMatches;
    private final boolean totalExact;

    public static RetrievalResult of(List<Room> rooms) {
        return new RetrievalResult(rooms, false, null, null, false, rooms.size(), true);
    }
    public static RetrievalResult relaxed(List<Room> rooms, String note) {
        return new RetrievalResult(rooms, true, note, null, false, rooms.size(), true);
    }
    public static RetrievalResult of(RoomPage page, Filters used, boolean geo) {
        return new RetrievalResult(page.rooms(), false, null, used, geo, page.total(), page.totalExact());
    }
    public static RetrievalResult relaxed(RoomPage page, String note, Filters used, boolean geo) {
        return new RetrievalResult(page.rooms(), true, note, used, geo, page.total(), page.totalExact());
    }
    public boolean isEmpty() { return rooms == null || rooms.isEmpty(); }
}
