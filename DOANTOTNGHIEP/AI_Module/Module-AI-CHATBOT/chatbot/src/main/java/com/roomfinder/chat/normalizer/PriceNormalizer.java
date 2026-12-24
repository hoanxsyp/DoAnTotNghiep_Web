package com.roomfinder.chat.normalizer;

import java.text.Normalizer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Chuẩn hóa span giá → số nguyên VND (§3.3), gồm cả KHOẢNG giá.
 *
 * <ul>
 *   <li>Một mức giá: "3tr" | "3 củ" | "3tr5" = 3,5tr | "2tr25" = 2,25tr | "2tr500" = 2,5tr |
 *       "3 triệu 50 nghìn" | "3,5tr" | "3 triệu rưỡi" | "500k" | "3.000.000đ" | "tầm 3" = 3tr</li>
 *   <li>Khoảng giá: "3tr-5tr" | "3tr đến 5củ" | "3 tới 5 triệu" | "3-5tr" (vế thiếu đơn vị mượn
 *       vế kia) | "5tr-3tr" (tự đảo)</li>
 * </ul>
 *
 * NER self-host chỉ trả span văn bản, và gán cả khoảng giá thành MỘT span — nên việc tách hai đầu
 * khoảng nằm ở đây. Hướng của MỘT mức giá (sàn hay trần) không quyết định ở đây mà ở
 * {@code LocalNluServiceImpl.isMinPrice} (dựa vào từ đứng quanh span).
 */
public final class PriceNormalizer {

    /**
     * Kết quả chuẩn hóa. Khoảng giá: có cả {@code min} và {@code max}. Một mức giá: chỉ {@code min}
     * (hướng sàn/trần do nơi gọi quyết định) — đọc qua {@link #value()}.
     */
    public record PriceRange(Long min, Long max) {
        public boolean isRange() { return min != null && max != null; }

        /** Số duy nhất khi không phải khoảng; với khoảng là đầu dưới. */
        public Long value() { return min != null ? min : max; }
    }

    private static final long TRIEU = 1_000_000L;
    private static final long NGHIN = 1_000L;

    /** Số có nhóm nghìn "3.000.000" / "3,000,000" / "2.500" — sau dấu phải đủ 3 chữ số (khác "3,5"). */
    private static final Pattern GROUPED =
            Pattern.compile("(?<![\\d.,])(\\d{1,3}(?:[.,]\\d{3})+)(?![\\d.,]?\\d)");

    /** Dấu nối khoảng: "-", "–", "—", "~", "đến", "tới" (đã bỏ dấu → den, toi, đứng thành từ riêng). */
    private static final Pattern RANGE_SEP =
            Pattern.compile("\\s*[-–—~]\\s*|\\s*(?<![a-z])(?:den|toi)(?![a-z])\\s*");

    /**
     * Một mức giá (trên chuỗi đã bỏ dấu): số chính [thập phân] · đơn vị · phần lẻ · đơn vị nghìn
     * của phần lẻ · "rưỡi".
     */
    private static final Pattern VALUE = Pattern.compile(
            "(\\d+(?:[.,]\\d+)?)\\s*(trieu|tr|cu|chai|nghin|ngan|k)?\\s*(\\d{1,3})?\\s*(nghin|ngan|k)?\\s*(ruoi)?");

    /** Đơn vị đứng ngay sau một chữ số — để vế thiếu đơn vị của khoảng mượn đơn vị vế kia. */
    private static final Pattern UNIT = Pattern.compile("\\d\\s*(trieu|tr|cu|chai|nghin|ngan|k)");

    private PriceNormalizer() {}

    /** Một số VND (khoảng giá thì trả đầu dưới). Giữ cho nơi gọi chỉ cần một con số. */
    public static Long normalize(String span) {
        PriceRange r = normalizeRange(span);
        return r == null ? null : r.value();
    }

    /** Chuẩn hóa span thành một mức giá hoặc một khoảng giá; {@code null} nếu không có số nào. */
    public static PriceRange normalizeRange(String span) {
        if (span == null || span.isBlank()) return null;
        String s = clean(span);

        String[] parts = splitRange(s);
        if (parts != null) {
            String leftUnit = unitOf(parts[0]);
            String rightUnit = unitOf(parts[1]);
            // "3-5tr": vế trái thiếu đơn vị → mượn vế phải; "2tr5-3": vế phải mượn vế trái.
            Long a = parseValue(parts[0], leftUnit != null ? leftUnit : rightUnit);
            Long b = parseValue(parts[1], rightUnit != null ? rightUnit : leftUnit);
            if (a != null && b != null) {
                return a <= b ? new PriceRange(a, b) : new PriceRange(b, a);
            }
            Long one = a != null ? a : b;
            return one == null ? null : new PriceRange(one, null);
        }
        Long v = parseValue(s, null);
        return v == null ? null : new PriceRange(v, null);
    }

    // ------------------------------------------------------------------

    /** Chữ thường, bỏ dấu (củ→cu, đến→den, rưỡi→ruoi), bỏ "/tháng" và "đ/vnd/đồng", gộp số có nhóm nghìn. */
    private static String clean(String span) {
        String s = Normalizer.normalize(span.toLowerCase().trim(), Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "").replace("đ", "d");
        s = s.replaceAll("/\\s*(?:thang|th|1 thang|mot thang)\\b", " ")
             .replaceAll("(?<=\\d)\\s*(?:vnd|dong|d)\\b", " ");
        Matcher m = GROUPED.matcher(s);
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            m.appendReplacement(out, m.group(1).replaceAll("[.,]", ""));
        }
        m.appendTail(out);
        return out.toString().replaceAll("\\s+", " ").trim();
    }

    /** Tách "X &lt;dấu nối&gt; Y" khi CẢ HAI vế đều có chữ số ("~3tr" không phải khoảng); ngược lại null. */
    private static String[] splitRange(String s) {
        Matcher m = RANGE_SEP.matcher(s);
        while (m.find()) {
            String left = s.substring(0, m.start());
            String right = s.substring(m.end());
            if (left.matches(".*\\d.*") && right.matches(".*\\d.*")) {
                return new String[]{left, right};
            }
        }
        return null;
    }

    private static String unitOf(String part) {
        Matcher m = UNIT.matcher(part);
        return m.find() ? m.group(1) : null;
    }

    /** Đọc một mức giá; {@code defaultUnit} dùng khi vế không có đơn vị (mượn từ vế kia của khoảng). */
    private static Long parseValue(String part, String defaultUnit) {
        Matcher m = VALUE.matcher(part);
        if (!m.find()) return null;
        double number = Double.parseDouble(m.group(1).replace(',', '.'));
        String unit = m.group(2) != null ? m.group(2) : defaultUnit;
        String frac = m.group(3);
        boolean fracInThousands = m.group(4) != null;
        boolean ruoi = m.group(5) != null;

        long multiplier;
        if (unit == null) {
            // Số trần: "3000000" giữ nguyên; "tầm 3" → 3 triệu; "800" / "2500" → nghìn.
            if (number >= 100_000) return Math.round(number);
            multiplier = number < 100 ? TRIEU : NGHIN;
        } else {
            multiplier = switch (unit) {
                case "nghin", "ngan", "k" -> NGHIN;
                default -> TRIEU;
            };
        }

        double value = number * multiplier;
        if (frac != null && multiplier == TRIEU) {
            // Phần lẻ đọc như số thập phân: "3tr5" = 3,5tr; "2tr25" = 2,25tr; "2tr500" = 2,5tr.
            // Có chữ nghìn thì là số nghìn: "3 triệu 50 nghìn" = 3.050.000.
            value += fracInThousands
                    ? Long.parseLong(frac) * NGHIN
                    : Long.parseLong(frac) / Math.pow(10, frac.length()) * TRIEU;
        }
        if (ruoi) value += multiplier / 2.0;                  // "3 triệu rưỡi" = 3,5tr
        return Math.round(value);
    }
}
