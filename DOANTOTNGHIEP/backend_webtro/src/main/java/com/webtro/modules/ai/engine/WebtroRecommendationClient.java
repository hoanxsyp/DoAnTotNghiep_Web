package com.webtro.modules.ai.engine;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.webtro.common.event.ListingInteractionRecordedEvent;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionalEventListener;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;
import java.math.BigDecimal;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Objects;

@Slf4j
@Component
public class WebtroRecommendationClient {
    private final ObjectMapper mapper;
    private final URI baseUri;
    private final String token;
    private final HttpClient client = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(1))
            .build();

    public WebtroRecommendationClient(
            ObjectMapper mapper,
            @Value("${app.ai.recommendation-api.base-url:}") String baseUrl,
            @Value("${app.ai.training-export.token:}") String token) {
        this.mapper = mapper;
        this.baseUri = baseUrl.isBlank() ? null : URI.create(baseUrl.strip());
        this.token = token.strip();
    }

    @Async("aiTaskExecutor")
    @TransactionalEventListener
    public void forward(ListingInteractionRecordedEvent event) {
        if (!configured()) {
            return;
        }
        try {
            String body = mapper.writeValueAsString(Map.of(
                    "event_id", event.id().toString(),
                    "user_id", Long.toString(event.userId()),
                    "room_id", Long.toString(event.listingId()),
                    "event_type", event.type(),
                    "occurred_at", event.occurredAt().toString()));
            HttpRequest request = request("interactions")
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(body))
                    .build();
            int status = client.send(request, HttpResponse.BodyHandlers.discarding()).statusCode();
            if (status != 204) {
                log.warn("Recommendation interaction {} rejected with HTTP {}", event.id(), status);
            }
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            log.warn("Recommendation interaction {} interrupted", event.id());
        } catch (IOException ex) {
            log.warn("Recommendation interaction {} delivery failed: {}", event.id(), ex.getClass().getSimpleName());
        }
    }

    public record RankedListing(Long listingId, BigDecimal score) {
    }

    public List<RankedListing> recommend(Long userId, Instant since, int limit) {
        if (!configured()) {
            return List.of();
        }
        try {
            HttpRequest request = request("recommendations/" + userId + "?k=" + limit + "&since=" + since)
                    .GET().build();
            HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() == 200) {
                RankedListing[] items = mapper.readValue(response.body(), RankedListing[].class);
                if (items != null) {
                    return Arrays.stream(items).filter(Objects::nonNull).toList();
                }
            }
            log.warn("WebTro recommendation service returned HTTP {}", response.statusCode());
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        } catch (IOException | IllegalArgumentException ex) {
            log.warn("WebTro recommendation request failed: {}", ex.getClass().getSimpleName());
        }
        return List.of();
    }

    private boolean configured() {
        return baseUri != null && !token.isEmpty();
    }

    private HttpRequest.Builder request(String path) {
        return HttpRequest.newBuilder(baseUri.resolve("/api/v1/internal/webtro/" + path))
                .timeout(Duration.ofSeconds(2))
                .header("X-AI-Export-Token", token);
    }
}
