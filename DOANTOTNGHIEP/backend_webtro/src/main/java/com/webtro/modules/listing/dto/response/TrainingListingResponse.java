package com.webtro.modules.listing.dto.response;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;

/** Dữ liệu tối thiểu, không chứa PII, dùng riêng cho pipeline huấn luyện giá thuê. */
@Getter
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class TrainingListingResponse {

    private Long id;
    private String slug;
    private String title;
    private String description;
    private BigDecimal price;
    private BigDecimal area;
    private String addressDetail;
    private String districtName;
    private String wardName;
    private BigDecimal latitude;
    private BigDecimal longitude;
    private String categoryCode;
    private String categoryName;
    private List<String> amenityNames;
    private Boolean parkingAvailable;
    private String furnitureStatus;
    private String toiletType;
    private Instant publishedAt;
    private Instant updatedAt;
}
