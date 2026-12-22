package com.roomfinder.chat.dto;

import com.roomfinder.chat.model.Filters;
import lombok.Builder;
import lombok.Getter;

import java.util.List;
import java.util.Map;

/** Response của POST /api/v1/chat — §7.1. */
@Getter
@Builder(toBuilder = true)
public class ChatResponse {
    private String sessionId;
    private String reply;
    private String intent;
    private List<RoomCardDto> rooms;
    private Filters activeFilters;
    private MetaDto meta;
    /**
     * Tham số trang Tìm kiếm của web cho ra đúng tập phòng vừa gợi ý ({@code search_params}); vắng khi
     * không phải lượt tìm phòng, không có phòng, hoặc tìm theo bán kính quanh điểm mốc.
     */
    private Map<String, String> searchParams;
    /**
     * Số phòng THẬT SỰ khớp bộ lọc ({@code total_results}); {@code rooms} chỉ là tối đa top-K phòng đầu.
     * {@code total_exact = false}: chỉ là số tối thiểu (tìm theo bán kính trên phần tin đã lấy về).
     */
    private Long totalResults;
    private Boolean totalExact;
}
