package com.roomfinder.chat.normalizer;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Kiểm thử Normalizer — phục vụ chỉ số Exact-match accuracy (§14.1). */
class PriceNormalizerTest {

    @Test
    void normalizesCommonVietnameseForms() {
        assertEquals(3_000_000L, PriceNormalizer.normalize("3 triệu"));
        assertEquals(3_000_000L, PriceNormalizer.normalize("3 củ"));
        assertEquals(3_500_000L, PriceNormalizer.normalize("3tr5"));
        assertEquals(3_500_000L, PriceNormalizer.normalize("3 triệu 5"));
        assertEquals(500_000L, PriceNormalizer.normalize("500k"));
        assertEquals(2_000_000L, PriceNormalizer.normalize("2 tr"));
        assertEquals(3_000_000L, PriceNormalizer.normalize("3000000"));
    }

    @Test
    void returnsNullWhenNoPrice() {
        assertNull(PriceNormalizer.normalize("phòng đẹp gần trường"));
        assertNull(PriceNormalizer.normalizeRange("phòng đẹp gần trường"));
        assertNull(PriceNormalizer.normalizeRange(""));
        assertNull(PriceNormalizer.normalizeRange(null));
    }

    /** Một mức giá: mọi cách viết phổ biến trong tin nhắn tìm trọ. */
    @ParameterizedTest(name = "\"{0}\" → {1}")
    @CsvSource(delimiter = '|', value = {
        // đơn vị triệu, hoa/thường, không dấu
        "3tr                | 3000000",
        "3 tr               | 3000000",
        "3 triệu            | 3000000",
        "3 trieu            | 3000000",
        "3 TRIỆU            | 3000000",
        "3 củ               | 3000000",
        "3 cu               | 3000000",
        "3 chai             | 3000000",
        // phần lẻ sau đơn vị = số thập phân
        "3tr5               | 3500000",
        "3 triệu 5          | 3500000",
        "3 củ 5             | 3500000",
        "1tr2               | 1200000",
        "2tr25              | 2250000",
        "2tr500             | 2500000",
        // phần lẻ có ghi nghìn
        "3tr500k            | 3500000",
        "3 triệu 500 nghìn  | 3500000",
        "3 triệu 50 nghìn   | 3050000",
        // số thập phân trước đơn vị (lỗi cũ: thành 35 triệu)
        "3,5tr              | 3500000",
        "3.5 triệu          | 3500000",
        "3,5 củ             | 3500000",
        // rưỡi
        "3 triệu rưỡi       | 3500000",
        "3 củ rưỡi          | 3500000",
        "1tr rưỡi           | 1500000",
        // nghìn
        "500k               | 500000",
        "500 nghìn          | 500000",
        "500 ngàn           | 500000",
        // số đầy đủ, có dấu nhóm nghìn / đơn vị tiền tệ
        "3000000            | 3000000",
        "3.000.000          | 3000000",
        "3,000,000đ         | 3000000",
        "3.000.000 vnđ      | 3000000",
        "2.500k             | 2500000",
        // đuôi thừa và số trần
        "3tr/tháng          | 3000000",
        "tầm 3              | 3000000",
        "800                | 800000",
    })
    void normalizesSinglePrice(String span, long expected) {
        PriceNormalizer.PriceRange r = PriceNormalizer.normalizeRange(span);
        assertFalse(r.isRange(), "không phải khoảng giá");
        assertEquals(expected, r.value());
        assertEquals(expected, PriceNormalizer.normalize(span));
    }

    /** Khoảng giá: NER gán cả khoảng thành một span — phải ra đủ giá sàn và giá trần. */
    @ParameterizedTest(name = "\"{0}\" → {1} – {2}")
    @CsvSource(delimiter = '|', value = {
        "3tr đến 5củ              | 3000000 | 5000000",
        "từ 3tr đến 5tr           | 3000000 | 5000000",
        "3tr den 5tr              | 3000000 | 5000000",
        "3tr-5tr                  | 3000000 | 5000000",
        "3tr - 5tr                | 3000000 | 5000000",
        "3tr–5tr                  | 3000000 | 5000000",
        "3tr~5tr                  | 3000000 | 5000000",
        "3 tới 5 triệu            | 3000000 | 5000000",
        "3-5tr                    | 3000000 | 5000000",
        "2tr5-3tr                 | 2500000 | 3000000",
        "2tr5-3                   | 2500000 | 3000000",
        "4tr-4tr5/tháng           | 4000000 | 4500000",
        "2tr5-3tr/1thang          | 2500000 | 3000000",
        "2tr7 -3tr                | 2700000 | 3000000",
        "1tr5-2tr                 | 1500000 | 2000000",
        "500-700k                 | 500000  | 700000",
        "3,5-4tr                  | 3500000 | 4000000",
        "3.000.000 - 5.000.000    | 3000000 | 5000000",
        // gõ ngược vẫn hiểu là khoảng 3–5 triệu
        "5tr-3tr                  | 3000000 | 5000000",
    })
    void normalizesPriceRange(String span, long min, long max) {
        PriceNormalizer.PriceRange r = PriceNormalizer.normalizeRange(span);
        assertTrue(r.isRange(), "phải là khoảng giá");
        assertEquals(min, r.min());
        assertEquals(max, r.max());
    }

    /** "~3tr" (khoảng chừng 3tr) có dấu nối nhưng chỉ một vế có số → một mức giá. */
    @Test
    void separatorWithoutTwoNumbersIsNotARange() {
        PriceNormalizer.PriceRange r = PriceNormalizer.normalizeRange("~3tr");
        assertFalse(r.isRange());
        assertEquals(3_000_000L, r.value());
    }
}
