package com.webtro.modules.ai.service.impl;

import com.webtro.modules.ai.engine.AiChatbotClient.AiReply;
import com.webtro.modules.ai.engine.AiChatbotClient.AiRoom;
import org.junit.jupiter.api.Test;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Link "xem tất cả" của chatbot AI phải mang đúng bộ lọc module AI đã dùng để tìm phòng, và tổng số phòng
 * phải là số thật sự khớp chứ không phải số thẻ đang hiện.
 */
class ChatbotSearchUrlTest {

    @Test
    void buildsLinkFromModuleSearchParams() {
        Map<String, String> p = new LinkedHashMap<>();
        p.put("priceTo", "3450000");
        p.put("provinceId", "1");
        p.put("districtId", "105");
        p.put("amenityIds", "7,19");
        p.put("categoryCode", "MINI_APARTMENT,APARTMENT");
        p.put("sort", "price,asc");

        String url = ChatbotServiceImpl.aiSearchUrl(p);

        assertEquals("/tim-kiem?priceTo=3450000&provinceId=1&districtId=105&amenityIds=7%2C19"
                + "&categoryCode=MINI_APARTMENT%2CAPARTMENT&sort=price%2Casc", url);
    }

    @Test
    void encodesKeywordAndDropsUnknownParams() {
        Map<String, String> p = new LinkedHashMap<>();
        p.put("keyword", "Trần Duy Hưng");
        p.put("size", "100");            // không phải tham số của trang Tìm kiếm
        p.put("latitude", "21.0");

        String url = ChatbotServiceImpl.aiSearchUrl(p);

        assertTrue(url.startsWith("/tim-kiem?keyword=Tr%E1%BA%A7n+Duy+H%C6%B0ng"), url);
        assertFalse(url.contains("size=") || url.contains("latitude="), url);
    }

    @Test
    void noLinkWithoutParamsOrWithSortOnly() {
        assertNull(ChatbotServiceImpl.aiSearchUrl(null));
        assertNull(ChatbotServiceImpl.aiSearchUrl(Map.of()));
        assertNull(ChatbotServiceImpl.aiSearchUrl(Map.of("sort", "price,asc")));
    }

    private static AiReply reply(int rooms, Long total) {
        List<AiRoom> list = java.util.stream.LongStream.rangeClosed(1, rooms)
                .mapToObj(id -> new AiRoom(id, null, null, null, null, null, null, null)).toList();
        return new AiReply("r", "search_room", null, "FAST", false, "price", false, Map.of(), list, Map.of(), total);
    }

    @Test
    void totalIsRealMatchCountMinusRoomsNoLongerPublic() {
        assertEquals(13, ChatbotServiceImpl.aiTotal(reply(5, 13L), 5));
        assertEquals(12, ChatbotServiceImpl.aiTotal(reply(5, 13L), 4));   // 1 phòng vừa bị ẩn
        assertEquals(3, ChatbotServiceImpl.aiTotal(reply(3, null), 3));   // module cũ không trả tổng
        assertEquals(0, ChatbotServiceImpl.aiTotal(reply(5, 13L), 0));
    }
}
