package com.roomfinder.chat.service;

import com.roomfinder.chat.model.Filters;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** NER gán mọi mức giá là PRICE_MAX — xét từ đứng quanh để nhận ra giá TỐI THIỂU. */
class LocalNluPriceCueTest {

    private static boolean min(String msg, String span) {
        int start = msg.indexOf(span);
        return LocalNluServiceImpl.isMinPrice(msg, start, start + span.length(), span);
    }

    @Test
    void cueBeforeMeansMinimum() {
        assertTrue(min("tìm phòng khác ở Hoàn Kiếm từ 4 triệu", "4 triệu"));
        assertTrue(min("phòng trên 3tr ở Cầu Giấy", "3tr"));
        assertTrue(min("tối thiểu 2tr5 nhé", "2tr5"));
    }

    @Test
    void cueAfterMeansMinimum() {
        assertTrue(min("ngân sách 4tr trở lên", "4tr"));
    }

    @Test
    void ordinaryBudgetStaysMaximum() {
        assertFalse(min("tìm phòng dưới 3 triệu ở Cầu Giấy", "3 triệu"));
        assertFalse(min("tc 3tr", "3tr"));
        // "từ ... đổ lại" = tối đa: "đổ lại" thắng
        assertFalse(min("tài chính từ 3tr đổ lại", "3tr"));
        // "rẻ hơn X" = tối đa, dù có chữ "hơn"
        assertFalse(min("có phòng nào rẻ hơn 3 củ nữa k", "3 củ"));
        assertFalse(min("phòng thấp hơn 2tr5", "2tr5"));
        assertTrue(min("phòng đắt hơn 3tr cũng được", "3tr"));
        // khoảng giá giữ PRICE_MAX (normalizer xử lý riêng)
        assertFalse(min("tầm từ 2tr5-3tr", "2tr5-3tr"));
    }

    // --- applyPrice: span giá của NER → priceMin / priceMax --------------------------------

    /** Gọi như toNluResult: span đúng vị trí trong câu, nhãn NER kèm theo. */
    private static Filters apply(String label, String msg, String... spans) {
        Filters f = new Filters();
        for (String span : spans) {
            int start = msg.indexOf(span);
            LocalNluServiceImpl.applyPrice(f, label, span, start, start + span.length(), msg);
        }
        return f;
    }

    /** Ca lỗi gốc: NER trả CẢ khoảng thành một span PRICE_MAX → trước đây chỉ ra priceMax = 3tr. */
    @Test
    void rangeSpanSetsBothBounds() {
        Filters f = apply("PRICE_MAX", "tìm phòng giá từ 3tr đến 5củ", "3tr đến 5củ");
        assertEquals(3_000_000L, f.getPriceMin());
        assertEquals(5_000_000L, f.getPriceMax());

        f = apply("PRICE_MAX", "tìm phòng 3tr-5tr ở cầu giấy", "3tr-5tr");
        assertEquals(3_000_000L, f.getPriceMin());
        assertEquals(5_000_000L, f.getPriceMax());

        f = apply("PRICE_MAX", "tc 3-5 triệu", "3-5 triệu");
        assertEquals(3_000_000L, f.getPriceMin());
        assertEquals(5_000_000L, f.getPriceMax());
    }

    @Test
    void singlePriceFollowsDirectionCue() {
        Filters f = apply("PRICE_MAX", "tìm phòng dưới 5tr", "5tr");
        assertNull(f.getPriceMin());
        assertEquals(5_000_000L, f.getPriceMax());

        f = apply("PRICE_MAX", "tìm phòng từ 3tr", "3tr");
        assertEquals(3_000_000L, f.getPriceMin());
        assertNull(f.getPriceMax());

        f = apply("PRICE_MAX", "tìm phòng 3tr trở lên", "3tr");
        assertEquals(3_000_000L, f.getPriceMin());

        // nhãn PRICE_MIN của NER được tin luôn
        f = apply("PRICE_MIN", "phòng tầm 3tr", "3tr");
        assertEquals(3_000_000L, f.getPriceMin());
        assertNull(f.getPriceMax());
    }

    /** PhoBERT thật gán "rẻ hơn 3 củ" là PRICE_MIN — từ chỉ giá trần phải thắng nhãn của mô hình. */
    @Test
    void maxCueOverridesPriceMinLabel() {
        Filters f = apply("PRICE_MIN", "có phòng nào rẻ hơn 3 củ nữa k", "3 củ");
        assertNull(f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());

        f = apply("PRICE_MIN", "phòng dưới 4tr", "4tr");
        assertNull(f.getPriceMin());
        assertEquals(4_000_000L, f.getPriceMax());

        f = apply("PRICE_MIN", "tc 3tr đổ lại", "3tr");
        assertNull(f.getPriceMin());
        assertEquals(3_000_000L, f.getPriceMax());
    }

    /** NER tách hai span riêng: span đầu có "trên" → sàn, span sau → trần. */
    @Test
    void twoSeparateSpansMakeARange() {
        Filters f = apply("PRICE_MAX", "phòng trên 3tr dưới 5tr", "3tr", "5tr");
        assertEquals(3_000_000L, f.getPriceMin());
        assertEquals(5_000_000L, f.getPriceMax());
    }

    @Test
    void decimalPriceIsNotTenTimesTooHigh() {
        Filters f = apply("PRICE_MAX", "tc 3,5tr", "3,5tr");
        assertEquals(3_500_000L, f.getPriceMax());
    }

    @Test
    void spanWithoutNumberIsIgnored() {
        Filters f = apply("PRICE_MAX", "phòng giá rẻ", "giá rẻ");
        assertNull(f.getPriceMin());
        assertNull(f.getPriceMax());
    }
}
