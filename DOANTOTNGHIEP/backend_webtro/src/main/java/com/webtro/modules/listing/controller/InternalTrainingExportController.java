package com.webtro.modules.listing.controller;

import com.webtro.common.ApiResponse;
import com.webtro.common.PageResponse;
import com.webtro.constant.ErrorCode;
import com.webtro.exception.BusinessException;
import com.webtro.modules.listing.dto.response.RecommendationListingResponse;
import com.webtro.modules.listing.dto.response.TrainingListingResponse;
import com.webtro.modules.listing.service.TrainingListingExportService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.PageRequest;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** API máy-máy để pipeline AI lấy snapshot tin thật, không dành cho frontend. */
@RestController
public class InternalTrainingExportController {

    public static final String TOKEN_HEADER = "X-AI-Export-Token";

    private final TrainingListingExportService exportService;
    private final String configuredToken;

    public InternalTrainingExportController(
            TrainingListingExportService exportService,
            @Value("${app.ai.training-export.token:}") String configuredToken) {
        this.exportService = exportService;
        this.configuredToken = configuredToken == null ? "" : configuredToken.trim();
    }

    @GetMapping("/api/internal/ai/training-listings")
    public ResponseEntity<ApiResponse<PageResponse<TrainingListingResponse>>> export(
            @RequestHeader(name = TOKEN_HEADER, required = false) String suppliedToken,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "500") int size) {
        verifyToken(suppliedToken);
        PageResponse<TrainingListingResponse> data = exportService.exportActiveListings(pageRequest(page, size));
        return ResponseEntity.ok(ApiResponse.success(data, "Training listing snapshot"));
    }

    @GetMapping("/api/internal/ai/recommendation-listings")
    public ResponseEntity<ApiResponse<PageResponse<RecommendationListingResponse>>> recommendationListings(
            @RequestHeader(name = TOKEN_HEADER, required = false) String suppliedToken,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "100") int size) {
        verifyToken(suppliedToken);
        PageResponse<RecommendationListingResponse> data =
                exportService.exportRecommendationListings(pageRequest(page, size));
        return ResponseEntity.ok(ApiResponse.success(data, "Recommendation listing snapshot"));
    }

    private PageRequest pageRequest(int page, int size) {
        if (page < 0 || size < 1 || size > 1000) {
            throw new BusinessException(ErrorCode.VALIDATION_FAILED,
                    "page must be >= 0 and size must be between 1 and 1000");
        }
        return PageRequest.of(page, size);
    }

    private void verifyToken(String suppliedToken) {
        byte[] expected = configuredToken.getBytes(StandardCharsets.UTF_8);
        byte[] supplied = (suppliedToken == null ? "" : suppliedToken.trim())
                .getBytes(StandardCharsets.UTF_8);
        if (expected.length == 0 || !MessageDigest.isEqual(expected, supplied)) {
            throw new BusinessException(ErrorCode.UNAUTHORIZED, "Invalid AI export token");
        }
    }
}
