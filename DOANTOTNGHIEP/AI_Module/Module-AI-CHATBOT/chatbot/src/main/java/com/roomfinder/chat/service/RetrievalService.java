package com.roomfinder.chat.service;

import com.roomfinder.chat.config.ChatProperties;
import com.roomfinder.chat.domain.Poi;
import com.roomfinder.chat.domain.Room;
import com.roomfinder.chat.geocoding.GeocodeResult;
import com.roomfinder.chat.geocoding.GeocodingClient;
import com.roomfinder.chat.listing.RoomPage;
import com.roomfinder.chat.listing.RoomSource;
import com.roomfinder.chat.model.Filters;
import com.roomfinder.chat.model.RetrievalResult;
import com.roomfinder.chat.normalizer.UtilityNormalizer;
import com.roomfinder.chat.repository.PoiRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.text.Normalizer;
import java.util.List;

/**
 * Tầng Retrieval — §5. Filter cứng (giá/diện tích/tiện ích/bán kính) qua {@link RoomSource}
 * (DB demo của chatbot hoặc tin đăng thật của web), hỗ trợ truy vấn "gần POI", và chiến lược
 * nới lỏng khi 0 kết quả (§5.3) — không bao giờ trả "không tìm thấy" rồi dừng.
 */
@Service
public class RetrievalService {

    private static final Logger log = LoggerFactory.getLogger(RetrievalService.class);

    private final RoomSource roomSource;
    private final PoiRepository poiRepo;
    private final GeocodingClient geocodingClient;
    private final int topK;
    private final int defaultRadius;

    public RetrievalService(RoomSource roomSource, PoiRepository poiRepo,
                             GeocodingClient geocodingClient, ChatProperties props) {
        this.roomSource = roomSource;
        this.poiRepo = poiRepo;
        this.geocodingClient = geocodingClient;
        this.topK = props.getTopK();
        this.defaultRadius = props.getDefaultRadiusM();
    }

    public RetrievalResult search(Filters f) {
        return search(f, topK);
    }

    /**
     * @param limit số phòng tối đa lấy về — GĐ3: khi có thể cá nhân hóa
     *              (RecommendationService), ChatOrchestrator truyền limit rộng
     *              hơn topK để có nhiều ứng viên hơn cho bước rerank, rồi tự
     *              cắt lại còn topK sau khi rank.
     */
    public RetrievalResult search(Filters f, int limit) {
        return search(f, limit, List.of());
    }

    RetrievalResult search(Filters f, int limit, List<String> currentUtilities) {
        Poi poi = f.getPoi() != null ? resolvePoi(f.getPoi()) : null;
        double radius = f.getRadiusM() != null ? f.getRadiusM() : defaultRadius;

        boolean geo = poi != null;

        // Lượt truy vấn gốc (filter cứng)
        RoomPage base = runQuery(f, poi, radius, limit);
        if (!base.rooms().isEmpty()) {
            attachDistance(base.rooms(), poi);
            return RetrievalResult.of(base, f.copy(), geo);
        }

        // --- Nới lỏng (§5.3) ---
        // 1) Nới price_max thêm 15%
        if (f.getPriceMax() != null) {
            Filters r = f.copy();
            long newMax = Math.round(f.getPriceMax() * 1.15);
            r.setPriceMax(newMax);
            RoomPage l = runQuery(r, poi, radius, limit);
            if (!l.rooms().isEmpty()) {
                attachDistance(l.rooms(), poi);
                return RetrievalResult.relaxed(l, "nới giá tối đa lên " + formatVnd(newMax), r, geo);
            }
        }
        // 2) Nới bán kính gấp đôi (chỉ khi tìm theo POI)
        if (poi != null) {
            RoomPage l = runQuery(f, poi, radius * 2, limit);
            if (!l.rooms().isEmpty()) {
                attachDistance(l.rooms(), poi);
                return RetrievalResult.relaxed(l, "mở rộng bán kính lên " + (int) (radius * 2) + "m", f.copy(), true);
            }
        }
        // 3) Thử giữ tiện ích người dùng vừa yêu cầu trước khi bỏ toàn bộ tiện ích.
        if (f.getUtilities() != null && !f.getUtilities().isEmpty()) {
            Filters r = f.copy();
            double relaxedRadius = poi != null ? radius * 2 : radius;
            if (!currentUtilities.isEmpty() && r.getUtilities().retainAll(currentUtilities)) {
                RoomPage matching = runQuery(r, poi, relaxedRadius, limit);
                if (!matching.rooms().isEmpty()) {
                    attachDistance(matching.rooms(), poi);
                    String kept = String.join(", ", r.getUtilities().stream().map(UtilityNormalizer::label).toList());
                    return RetrievalResult.relaxed(matching, "bỏ bớt tiện ích từ các lượt trước, vẫn giữ " + kept, r, geo);
                }
            }
            r.getUtilities().clear();
            RoomPage l = runQuery(r, poi, relaxedRadius, limit);
            if (!l.rooms().isEmpty()) {
                attachDistance(l.rooms(), poi);
                return RetrievalResult.relaxed(l, "bỏ bớt yêu cầu tiện ích", r, geo);
            }
        }
        // 4) Fallback: vài phòng gần nhất/cùng khu vực với điều kiện tối thiểu
        RoomPage fallback;
        String note;
        Filters used;
        if (poi != null) {
            used = new Filters();
            fallback = runQuery(new Filters(), poi, 50_000, 3);
            attachDistance(fallback.rooms(), poi);
            note = "gợi ý phòng gần " + f.getPoi() + " nhất (đã bỏ các ràng buộc khác)";
        } else {
            Filters onlyLocation = new Filters();
            onlyLocation.setLocation(f.getLocation());
            used = onlyLocation;
            fallback = runQuery(onlyLocation, null, 0, 3);
            note = "gợi ý vài phòng cùng khu vực (đã bỏ các ràng buộc khác)";
        }
        return RetrievalResult.relaxed(fallback, note, used, geo);
    }

    // --- Helpers ---------------------------------------------------------

    private RoomPage runQuery(Filters f, Poi poi, double radius, int limit) {
        if (poi != null) {
            return roomSource.searchPage(f, poi.getLatitude().doubleValue(), poi.getLongitude().doubleValue(),
                    radius, limit);
        }
        return roomSource.searchPage(f, null, null, 0, limit);
    }

    /**
     * Span có phải điểm mốc ĐÃ BIẾT trong bảng poi không (chỉ tra bảng, KHÔNG geocode). NER hay gán
     * "Bách Khoa", "PTIT" là LOCATION khi thiếu chữ "gần" rõ ràng — orchestrator dùng hàm này để
     * chuyển sang tìm theo bán kính thay vì tìm theo từ khóa khu vực.
     */
    public boolean isKnownPoi(String span) {
        if (span == null || span.isBlank()) return false;
        String needle = strip(span);
        return poiRepo.findAll().stream().anyMatch(p -> matchesPoi(p, needle));
    }

    /**
     * Khớp span POI với name/aliases của bảng poi (không dấu, contains).
     * Miss trong bảng nội bộ → geocode + cache (TODO.md "Tầng 2") thay vì
     * bó tay ngay — bảng poi tự lớn dần theo nhu cầu thật của người dùng.
     */
    private Poi resolvePoi(String span) {
        String needle = strip(span);
        Poi found = poiRepo.findAll().stream()
                .filter(p -> matchesPoi(p, needle))
                .findFirst()
                .orElse(null);
        return found != null ? found : geocodeAndCache(span);
    }

    private Poi geocodeAndCache(String span) {
        GeocodeResult r = geocodingClient.geocode(span + ", Hà Nội, Việt Nam");
        if (r == null) return null;

        Poi poi = new Poi();
        poi.setName(span.trim());
        poi.setType("geocoded");
        poi.setLatitude(BigDecimal.valueOf(r.latitude()));
        poi.setLongitude(BigDecimal.valueOf(r.longitude()));
        poi.setSource("geocoded");
        Poi saved = poiRepo.save(poi);
        log.info("Geocode + cache POI mới: '{}' -> ({}, {})", span, r.latitude(), r.longitude());
        return saved;
    }

    private boolean matchesPoi(Poi p, String needle) {
        if (strip(p.getName()).contains(needle) || needle.contains(strip(p.getName()))) return true;
        if (p.getAliases() == null) return false;
        for (String a : p.getAliases()) {
            String sa = strip(a);
            if (sa.contains(needle) || needle.contains(sa)) return true;
        }
        return false;
    }

    /** Gán distance_m (Haversine) khi tìm theo POI để hiển thị RoomCard. */
    private void attachDistance(List<Room> rooms, Poi poi) {
        if (poi == null) return;
        double lat0 = poi.getLatitude().doubleValue();
        double lon0 = poi.getLongitude().doubleValue();
        for (Room r : rooms) {
            if (r.getLatitude() != null && r.getLongitude() != null) {
                r.setDistanceM(haversine(lat0, lon0,
                        r.getLatitude().doubleValue(), r.getLongitude().doubleValue()));
            }
        }
    }

    private static double haversine(double lat1, double lon1, double lat2, double lon2) {
        double R = 6_371_000;
        double dLat = Math.toRadians(lat2 - lat1);
        double dLon = Math.toRadians(lon2 - lon1);
        double a = Math.sin(dLat / 2) * Math.sin(dLat / 2)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2))
                * Math.sin(dLon / 2) * Math.sin(dLon / 2);
        return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    }

    private static String strip(String s) {
        if (s == null) return "";
        String n = Normalizer.normalize(s.toLowerCase().trim(), Normalizer.Form.NFD);
        return n.replaceAll("\\p{M}", "").replace("đ", "d");
    }

    private static String formatVnd(long v) {
        if (v % 1_000_000 == 0) return (v / 1_000_000) + " triệu";
        return String.format("%,d", v).replace(',', '.') + "đ";
    }
}
