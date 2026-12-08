package com.webtro.modules.listing.service.impl;

import com.webtro.common.PageResponse;
import com.webtro.modules.catalog.entity.Amenity;
import com.webtro.modules.catalog.entity.Category;
import com.webtro.modules.catalog.entity.District;
import com.webtro.modules.catalog.entity.Ward;
import com.webtro.modules.catalog.repository.AmenityRepository;
import com.webtro.modules.catalog.repository.CategoryRepository;
import com.webtro.modules.catalog.repository.WardRepository;
import com.webtro.modules.listing.dto.response.TrainingListingResponse;
import com.webtro.modules.listing.dto.response.RecommendationListingResponse;
import com.webtro.modules.listing.entity.Listing;
import com.webtro.modules.listing.repository.ListingAmenityRepository;
import com.webtro.modules.listing.repository.ListingRepository;
import com.webtro.modules.listing.repository.TrainingAmenityLink;
import com.webtro.modules.listing.service.TrainingListingExportService;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.function.BiFunction;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class TrainingListingExportServiceImpl implements TrainingListingExportService {

    private final ListingRepository listingRepository;
    private final ListingAmenityRepository listingAmenityRepository;
    private final WardRepository wardRepository;
    private final CategoryRepository categoryRepository;
    private final AmenityRepository amenityRepository;

    @Override
    @Transactional(readOnly = true)
    public PageResponse<TrainingListingResponse> exportActiveListings(Pageable pageable) {
        return mapListings(listingRepository.findTrainingExportCandidates(pageable), this::toResponse);
    }

    @Override
    @Transactional(readOnly = true)
    public PageResponse<RecommendationListingResponse> exportRecommendationListings(Pageable pageable) {
        return mapListings(listingRepository.findRecommendationExportCandidates(pageable), (listing, metadata) -> {
            Ward ward = metadata.wards().get(listing.getWardId());
            District district = ward == null ? null : ward.getDistrict();
            Category category = metadata.categories().get(listing.getCategoryId());
            return new RecommendationListingResponse(
                    listing.getId(), listing.getTitle(), listing.getPrice(), listing.getArea(),
                    district == null || district.getProvince() == null ? null : district.getProvince().getShortName(),
                    district == null ? null : district.getName(), categoryCode(category),
                    metadata.amenityNames().getOrDefault(listing.getId(), List.of()),
                    listing.getParkingAvailable(), listing.getLatitude(), listing.getLongitude());
        });
    }

    private record ListingMetadata(Map<Long, Ward> wards, Map<Long, Category> categories,
                                   Map<Long, List<String>> amenityNames) {
    }

    private <T> PageResponse<T> mapListings(Page<Listing> listings, BiFunction<Listing, ListingMetadata, T> mapper) {
        if (listings.isEmpty()) {
            return PageResponse.from(listings, ignored -> null);
        }

        Map<Long, Ward> wards = byId(wardRepository.findAllById(
                listings.stream().map(Listing::getWardId).collect(Collectors.toSet())));
        Map<Long, Category> categories = byId(categoryRepository.findAllById(
                listings.stream().map(Listing::getCategoryId).collect(Collectors.toSet())));

        List<Long> listingIds = listings.stream().map(Listing::getId).toList();
        List<TrainingAmenityLink> links = listingAmenityRepository.findTrainingLinks(listingIds);
        Map<Long, Amenity> amenities = byId(amenityRepository.findAllById(
                links.stream().map(TrainingAmenityLink::getAmenityId).collect(Collectors.toSet())));
        ListingMetadata metadata = new ListingMetadata(wards, categories, amenityNamesByListing(links, amenities));
        return PageResponse.from(listings, listing -> mapper.apply(listing, metadata));
    }

    private TrainingListingResponse toResponse(Listing listing, ListingMetadata metadata) {
        Ward ward = metadata.wards().get(listing.getWardId());
        Category category = metadata.categories().get(listing.getCategoryId());
        return TrainingListingResponse.builder()
                .id(listing.getId())
                .slug(listing.getSlug())
                .title(listing.getTitle())
                .description(listing.getDescription())
                .price(listing.getPrice())
                .area(listing.getArea())
                .addressDetail(listing.getAddressDetail())
                .districtName(ward == null || ward.getDistrict() == null
                        ? null : ward.getDistrict().getName())
                .wardName(ward == null ? null : ward.getName())
                .latitude(listing.getLatitude())
                .longitude(listing.getLongitude())
                .categoryCode(categoryCode(category))
                .categoryName(category == null ? null : category.getName())
                .amenityNames(metadata.amenityNames().getOrDefault(listing.getId(), List.of()))
                .parkingAvailable(listing.getParkingAvailable())
                .furnitureStatus(listing.getFurnitureStatus() == null
                        ? null : listing.getFurnitureStatus().name())
                .toiletType(listing.getToiletType() == null ? null : listing.getToiletType().name())
                .publishedAt(listing.getPublishedAt())
                .updatedAt(listing.getUpdatedAt())
                .build();
    }

    private static String categoryCode(Category category) {
        return category == null || category.getCode() == null ? null : category.getCode().name();
    }

    private static Map<Long, List<String>> amenityNamesByListing(
            List<TrainingAmenityLink> links, Map<Long, Amenity> amenities) {
        Map<Long, LinkedHashSet<String>> grouped = new HashMap<>();
        for (TrainingAmenityLink link : links) {
            Amenity amenity = amenities.get(link.getAmenityId());
            if (amenity != null && amenity.getName() != null) {
                grouped.computeIfAbsent(link.getListingId(), ignored -> new LinkedHashSet<>())
                        .add(amenity.getName());
            }
        }
        Map<Long, List<String>> result = new HashMap<>();
        grouped.forEach((listingId, names) -> result.put(listingId, new ArrayList<>(names)));
        return result;
    }

    private static <T extends com.webtro.common.BaseEntity> Map<Long, T> byId(Collection<T> entities) {
        return entities.stream().collect(Collectors.toMap(
                com.webtro.common.BaseEntity::getId, Function.identity()));
    }
}
