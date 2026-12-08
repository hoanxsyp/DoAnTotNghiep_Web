package com.webtro.modules.listing.dto.response;

import java.math.BigDecimal;
import java.util.List;

/** Public listing features consumed by the recommendation service. */
public record RecommendationListingResponse(
        Long listingId, String title, BigDecimal price, BigDecimal area,
        String provinceName, String districtName, String categoryCode,
        List<String> amenityNames, Boolean parkingAvailable,
        BigDecimal latitude, BigDecimal longitude) {
}
