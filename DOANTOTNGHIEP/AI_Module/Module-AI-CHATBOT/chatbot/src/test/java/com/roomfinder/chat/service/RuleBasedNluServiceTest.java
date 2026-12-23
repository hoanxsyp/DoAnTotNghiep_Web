package com.roomfinder.chat.service;

import com.roomfinder.chat.domain.Intent;
import com.roomfinder.chat.model.Filters;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Kiểm thử NLU rule-based — nhánh dự phòng khi LLM lỗi/timeout. Vì nhánh này
 * chỉ chạy khi Gemini hỏng, nó không được test e2e che phủ; các ca dưới đây là
 * lưới an toàn duy nhất cho nó.
 */
class RuleBasedNluServiceTest {

    private final RuleBasedNluService nlu = new RuleBasedNluService();

    private Filters parse(String msg) {
        return nlu.parse(msg).getEntities();
    }

    @Test
    void treatsBarePriceAsBudgetCeiling() {
        assertEquals(3_000_000L, parse("Tìm phòng 3 triệu").getPriceMax());
        assertNull(parse("Tìm phòng 3 triệu").getPriceMin());
    }

    @Test
    void parsesUpperBoundCues() {
        assertEquals(3_000_000L, parse("Tìm phòng dưới 3 triệu ở Thanh Xuân").getPriceMax());
        assertEquals(3_000_000L, parse("Phòng tối đa 3 củ").getPriceMax());
        assertEquals(3_000_000L, parse("Phòng không quá 3tr").getPriceMax());
        assertEquals(3_000_000L, parse("Phòng 3 triệu trở xuống").getPriceMax());
    }

    /** Ca lỗi gốc: "trên 3 củ" từng bị gán price_max → trả kết quả y hệt "dưới 3 củ". */
    @Test
    void parsesLowerBoundCues() {
        assertEquals(3_000_000L, parse("Trên 3 củ thì sao").getPriceMin());
        assertNull(parse("Trên 3 củ thì sao").getPriceMax());

        assertEquals(3_000_000L, parse("trên 3 triệu thì sao").getPriceMin());
        assertEquals(3_000_000L, parse("Phòng hơn 3 triệu").getPriceMin());
        assertEquals(3_000_000L, parse("Phòng từ 3 triệu trở lên").getPriceMin());
        assertEquals(3_000_000L, parse("Phòng 3 triệu trở lên").getPriceMin());
        assertEquals(3_000_000L, parse("Ngân sách tối thiểu 3 triệu").getPriceMin());
    }

    /** "Nam/Bắc Từ Liêm" chứa "từ" — quét cả câu sẽ gán nhầm price_min. */
    @Test
    void districtNameContainingTuIsNotAPriceCue() {
        Filters f = parse("Tìm phòng dưới 3 triệu ở Nam Từ Liêm");
        assertEquals(3_000_000L, f.getPriceMax());
        assertNull(f.getPriceMin());
        assertEquals("Nam Từ Liêm", f.getLocation());
    }

    /**
     * price_min một mình phải đủ để coi là ý định tìm phòng. hasAnyLocatorSlot()
     * chỉ xét price_max, nên câu chỉ có cận dưới từng rơi vào out_of_scope.
     */
    @Test
    void lowerBoundOnlyStillCountsAsSearch() {
        assertEquals(Intent.SEARCH_ROOM, nlu.parse("Trên 3 củ thì sao").getIntent());
    }

    /**
     * NLU rule-based trước đây không trích room_refs, nên ở chế độ fallback mọi
     * tham chiếu thứ tự đều hỏng — "tính chi phí phòng 2" âm thầm trả lời về phòng khác.
     */
    @Test
    void extractsRoomRefs() {
        assertEquals(List.of(1), parse("Chi tiết phòng 1").getRoomRefs());
        assertEquals(List.of(2), parse("Tính chi phí phòng 2").getRoomRefs());
        assertEquals(List.of(1), parse("Cho mình xem phòng số 1").getRoomRefs());
        assertEquals(List.of(3), parse("Phòng thứ 3 thế nào").getRoomRefs());
        assertEquals(List.of(1, 2), parse("So sánh phòng 1 và 2").getRoomRefs());
        assertEquals(List.of(1, 2, 3), parse("So sánh phòng 1, 2 và 3").getRoomRefs());
        assertEquals(List.of(1), parse("Đặt lịch xem phòng 1 chiều mai lúc 3h").getRoomRefs());
    }

    /** Số đi kèm đơn vị là giá/diện tích, không phải số thứ tự phòng. */
    @Test
    void priceAndAreaNumbersAreNotRoomRefs() {
        assertEquals(List.of(), parse("Tìm phòng 3 triệu ở Thanh Xuân").getRoomRefs());
        assertEquals(List.of(), parse("Tìm phòng dưới 3 triệu").getRoomRefs());
        assertEquals(List.of(), parse("Có phòng 20m2 không").getRoomRefs());
        assertEquals(List.of(), parse("Phòng 10 triệu ở Cầu Giấy").getRoomRefs());
    }

    /** "trên" của diện tích không được kéo giá thành price_min. */
    @Test
    void areaCueDoesNotFlipPriceDirection() {
        Filters f = parse("Phòng trên 30m2 dưới 3 triệu");
        assertEquals(3_000_000L, f.getPriceMax());
        assertNull(f.getPriceMin());
        assertEquals(30.0, f.getAreaMin());
    }

    /**
     * Câu thật người dùng gửi khi PhoBERT timeout (rơi xuống rule-based): "vskk" phải ra
     * vệ sinh khép kín — trước đây bộ quét cả câu bỏ qua mọi từ viết tắt.
     */
    @Test
    void fallbackUnderstandsVskkAbbreviation() {
        Filters f = parse("t cần tìm phòng vskk tc < 3tr kv hà đông");
        assertTrue(f.getUtilities().contains("private_bathroom"), f.getUtilities().toString());
        assertEquals(3_000_000L, f.getPriceMax());
    }

    /** Khoảng giá trong cả câu → đủ giá sàn và giá trần (trước đây chỉ lấy được một đầu). */
    @Test
    void priceRangeSetsBothBounds() {
        String[] sentences = {
            "tìm phòng giá từ 3tr đến 5củ",
            "Tìm phòng 3tr-5tr ở Cầu Giấy",
            "phòng 3 đến 5 triệu",
            "tc 3-5tr nhé",
            "phong tu 3 cu den 5 cu",
            "tìm phòng 3.000.000 - 5.000.000",
        };
        for (String s : sentences) {
            Filters f = parse(s);
            assertEquals(3_000_000L, f.getPriceMin(), s);
            assertEquals(5_000_000L, f.getPriceMax(), s);
        }
        Filters f = parse("tầm 2tr5-3tr ở Thanh Xuân");
        assertEquals(2_500_000L, f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());
        assertEquals("Thanh Xuân", f.getLocation());
    }

    /** Số có dấu nối nhưng là diện tích / số người, không phải khoảng giá. */
    @Test
    void areaOrOccupantRangeIsNotAPriceRange() {
        Filters f = parse("phòng 20-25m2 dưới 3tr");
        assertNull(f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());

        f = parse("phòng cho 1-2 người tầm 3tr");
        assertNull(f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());

        f = parse("phòng 3tr cho 1-2 người");
        assertNull(f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());
    }

    /** "3,5tr" từng bị xóa dấu phẩy thành 35 triệu. */
    @Test
    void decimalPriceIsNotTenTimesTooHigh() {
        assertEquals(3_500_000L, parse("tc 3,5tr ở Cầu Giấy").getPriceMax());
        assertEquals(3_500_000L, parse("phòng dưới 3.5 triệu").getPriceMax());
    }
}
