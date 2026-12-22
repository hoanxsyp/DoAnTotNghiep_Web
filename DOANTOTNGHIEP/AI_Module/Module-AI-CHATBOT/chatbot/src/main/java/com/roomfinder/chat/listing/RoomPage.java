package com.roomfinder.chat.listing;

import com.roomfinder.chat.domain.Room;

import java.util.List;

/**
 * Một lượt lọc phòng: {@code rooms} là tối đa {@code limit} phòng đem ra gợi ý, {@code total} là số phòng
 * THẬT SỰ khớp bộ lọc. Bot dùng {@code total} để nói "tìm được 13 phòng, đây là 5 phòng rẻ nhất" thay vì
 * nói số phòng đã bị cắt ("tìm được 5 phòng").
 *
 * @param totalExact {@code false} khi chỉ đếm được trên phần dữ liệu đã lấy về (vd tìm theo bán kính chỉ
 *                   lọc vòng tròn trên tối đa {@code pool-size} tin) — khi đó {@code total} là số tối thiểu
 */
public record RoomPage(List<Room> rooms, long total, boolean totalExact) {

    /** Nguồn không biết tổng số: đủ {@code limit} phòng thì có thể còn nữa. */
    public static RoomPage ofList(List<Room> rooms, int limit) {
        return new RoomPage(rooms, rooms.size(), rooms.size() < limit);
    }
}
