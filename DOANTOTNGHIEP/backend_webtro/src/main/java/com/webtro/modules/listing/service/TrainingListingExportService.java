package com.webtro.modules.listing.service;

import com.webtro.common.PageResponse;
import com.webtro.modules.listing.dto.response.RecommendationListingResponse;
import com.webtro.modules.listing.dto.response.TrainingListingResponse;
import org.springframework.data.domain.Pageable;

public interface TrainingListingExportService {

    PageResponse<TrainingListingResponse> exportActiveListings(Pageable pageable);

    PageResponse<RecommendationListingResponse> exportRecommendationListings(Pageable pageable);
}
