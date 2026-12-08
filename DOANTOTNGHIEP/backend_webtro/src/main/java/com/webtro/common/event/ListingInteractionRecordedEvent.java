package com.webtro.common.event;

import java.time.Instant;
import java.util.UUID;

/** Committed WebTro interaction for recommendation personalization. */
public record ListingInteractionRecordedEvent(
        UUID id, Long userId, Long listingId, String type, Instant occurredAt) {

    public ListingInteractionRecordedEvent(Long userId, Long listingId, String type) {
        this(UUID.randomUUID(), userId, listingId, type, Instant.now());
    }
}
