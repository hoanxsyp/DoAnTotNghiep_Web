package com.roomfinder.chat.service;

import com.roomfinder.chat.domain.Room;
import com.roomfinder.chat.listing.RoomPage;
import com.roomfinder.chat.model.Filters;
import com.roomfinder.chat.model.RetrievalResult;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.stream.LongStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Câu trả lời mẫu phải nói số phòng THẬT SỰ khớp, không phải số phòng bị cắt còn top-K. */
class ListReplyTest {

    private static List<Room> rooms(int n) {
        return LongStream.rangeClosed(1, n).mapToObj(id -> {
            Room r = new Room();
            r.setId(id);
            return r;
        }).toList();
    }

    private static Filters filters() {
        Filters f = new Filters();
        f.setPriceMax(5_000_000L);
        f.setLocation("Cầu Giấy");
        return f;
    }

    @Test
    void saysRealTotalAndHowManyAreShown() {
        List<Room> shown = rooms(5);
        RetrievalResult rr = RetrievalResult.of(new RoomPage(shown, 13, true), filters(), false);

        String reply = ChatOrchestrator.listReply(shown, filters(), rr, "price");

        assertTrue(reply.startsWith("Mình tìm được 13 phòng phù hợp với yêu cầu của bạn ("), reply);
        assertTrue(reply.endsWith("Đây là 5 phòng rẻ nhất:"), reply);
    }

    @Test
    void keepsOldSentenceWhenEveryMatchIsShown() {
        List<Room> shown = rooms(3);
        RetrievalResult rr = RetrievalResult.of(new RoomPage(shown, 3, true), filters(), false);

        String reply = ChatOrchestrator.listReply(shown, filters(), rr, "price");

        assertTrue(reply.startsWith("Mình tìm được 3 phòng phù hợp"), reply);
        assertTrue(reply.endsWith("Bạn xem thử nhé:"), reply);
    }

    @Test
    void geoTotalThatIsOnlyAMinimumSaysAtLeast() {
        List<Room> shown = rooms(5);
        RetrievalResult rr = RetrievalResult.of(new RoomPage(shown, 40, false), new Filters(), true);

        String reply = ChatOrchestrator.listReply(shown, new Filters(), rr, "distance");

        assertTrue(reply.startsWith("Mình tìm được ít nhất 40 phòng"), reply);
        assertTrue(reply.endsWith("Đây là 5 phòng gần nhất:"), reply);
    }

    @Test
    void relaxedReplyAlsoUsesRealTotal() {
        List<Room> shown = rooms(3);
        RetrievalResult rr = RetrievalResult.relaxed(new RoomPage(shown, 40, true),
                "gợi ý vài phòng cùng khu vực (đã bỏ các ràng buộc khác)", filters(), false);

        String reply = ChatOrchestrator.listReply(shown, filters(), rr, "price");

        assertEquals("Mình không thấy phòng khớp đúng yêu cầu nên đã gợi ý vài phòng cùng khu vực "
                + "(đã bỏ các ràng buộc khác), tìm được 40 phòng. Đây là 3 phòng rẻ nhất:", reply);
    }
}
