# Kịch bản thuyết trình đồ án

> Câu in nghiêng ở cuối mỗi slide là **câu chuyển** sang slide kế tiếp.

## Slide 1: Mở đầu

Kính chào thầy cô. Nhóm em xin trình bày đồ án "Xây dựng sàn quảng bá và hỗ trợ tìm phòng trọ tích hợp AI", một nền tảng kết nối người thuê và chủ trọ tại Hà Nội.

*Trước khi vào nội dung, em xin giới thiệu các thành viên trong nhóm.*

## Slide 2: Thành viên

Nhóm em gồm ba thành viên: Lê Tuấn Phát, Nguyễn Xuân Hòa và Ngô Đức Tuấn Cường.

*Đề tài bắt nguồn từ chính những khó khăn mà người đi thuê trọ đang gặp phải.*

## Slide 3: Bối cảnh

Việc tìm trọ hiện còn ba hạn chế. Thông tin phân tán nên khó tìm đúng phòng. Tin đăng thiếu chuẩn hóa, khó xác minh. Việc liên hệ và xử lý vi phạm chưa liền mạch.

*Từ ba vấn đề đó, nhóm đặt ra mục tiêu và phạm vi cho hệ thống.*

## Slide 4: Mục tiêu và phạm vi

Nhóm xây dựng website hỗ trợ từ tìm kiếm, thuê phòng đến trả phòng, trong phạm vi 12 quận nội thành Hà Nội.

*Để làm được điều đó, hệ thống cần phục vụ nhiều nhóm người dùng khác nhau.*

## Slide 5: Người dùng

Khách truy cập có thể tìm và xem tin mà không cần đăng nhập. Sau khi đăng nhập có bốn vai trò: người thuê, chủ trọ, kiểm duyệt viên và quản trị viên. Mỗi tài khoản có đúng một vai trò.

*Em xin bắt đầu với người thuê, nhóm người dùng chính của hệ thống.*

## Slide 6: Hành trình người thuê

Người thuê tìm kiếm, lọc, xem chi tiết rồi gửi yêu cầu thuê. Chủ trọ duyệt yêu cầu, hai bên xem phòng và ký trực tiếp, sau đó chủ trọ xác nhận thuê. Người đã thuê được đánh giá phòng, và khi rời đi chủ trọ xác nhận trả phòng. Trong quá trình đó, người dùng còn có thể nhắn tin, bình luận, lưu tin và báo cáo vi phạm.

*Ở phía bên kia của quy trình này là chủ trọ, người xử lý các yêu cầu thuê.*

## Slide 7: Chủ trọ

Chủ trọ quản lý tin đăng và hình ảnh, xử lý yêu cầu thuê, xác nhận thuê và trả phòng. Khi muốn tin nổi bật hơn, chủ trọ có thể mua gói đẩy tin.

*Vậy một tin đăng đi từ lúc tạo đến lúc hết hạn như thế nào?*

## Slide 8: Vòng đời tin đăng

Tin mới phải qua kiểm duyệt rồi mới hiển thị. Hết thời hạn, hệ thống tự chuyển tin sang hết hạn và không còn hiển thị công khai. Người thuê cũng được đăng tin, nhưng chỉ là tin tìm người ở ghép.

*Bước kiểm duyệt này do kiểm duyệt viên và quản trị viên đảm nhiệm.*

## Slide 9: Kiểm duyệt và quản trị

Kiểm duyệt viên duyệt tin, xử lý báo cáo và xác minh chủ trọ. Quản trị viên cấu hình hệ thống, theo dõi thống kê và xem nhật ký thao tác.

*Đó là các chức năng chính. Em xin chuyển sang phần kỹ thuật: hệ thống được xây dựng như thế nào.*

## Slide 10: Kiến trúc

Giao diện dùng React, Vite, MUI và Redux. Backend là Spring Boot cung cấp REST API, dữ liệu lưu trên MySQL, Redis dùng cho cache và giới hạn tần suất. Backend kết nối ba module AI và dịch vụ email. Toàn bộ triển khai bằng Docker Compose.

*Trong kiến trúc này, ba module AI là điểm khác biệt của hệ thống. Module đầu tiên là gợi ý tin đăng.*

## Slide 11: Gợi ý tin đăng

Module gợi ý gồm hai tầng. FAISS tìm các phòng tương đồng với lịch sử xem và yêu thích. Khi người dùng có từ năm tín hiệu trở lên, LightGBM xếp hạng lại danh sách; ít hơn thì giữ thứ tự của FAISS.

*Nếu gợi ý giúp người dùng khám phá tin, thì chatbot giúp họ tìm phòng bằng chính câu nói của mình. Trước hết, em trình bày cách nhóm huấn luyện chatbot.*

## Slide 12: Huấn luyện chatbot

Dữ liệu được thu thập, làm sạch và gán nhãn với 6 ý định, 10 loại thực thể. Nhóm so sánh ba mô hình trên bộ kiểm thử 278 câu, PhoBERT cho kết quả cao nhất: ý định 86,7% và nhận diện thực thể trung bình 84,8%. Bản đang chạy trên web được huấn luyện hai giai đoạn, đạt ý định 86,7% và nhận diện thực thể 87,0%.

*Mô hình này hoạt động trong hệ thống như thế nào? Em xin lấy một ví dụ cụ thể.*

## Slide 13: Luồng chatbot

Ví dụ người dùng nhắn "Tìm phòng gần Bách Khoa dưới 3tr5". Hệ thống hiểu ý định và trích ra khu vực, mức giá. Nếu thiếu thông tin, chatbot hỏi lại; nếu đủ, chatbot tìm trên tin đăng thật và trả về thẻ phòng. Ngữ cảnh được lưu 30 phút nên người dùng có thể nói tiếp "rẻ hơn nữa đi".

*Module AI thứ ba dành cho chủ trọ: giúp họ định giá phòng hợp lý khi đăng tin.*

## Slide 14: Huấn luyện mô hình giá

Nhóm thu thập 5.781 tin từ phongtro123 và mogi, làm sạch còn 5.175 tin. Trong ba mô hình so sánh, LightGBM có sai số thấp nhất. Trên tập kiểm tra, sai số trung bình khoảng 450 nghìn đồng một tháng, R² đạt 0,75. Với các tin mới hơn, sai số tăng lên khoảng 600 nghìn.

*Mô hình này được đưa vào quy trình đăng tin của chủ trọ như sau.*

## Slide 15: Ứng dụng dự đoán giá

Khi chủ trọ đăng tin, hệ thống gợi ý giá và khoảng giá. Nếu giá nhập lệch trên 35%, tin được gắn cờ nhưng không bị chặn. Nhóm cũng xây dựng quy trình huấn luyện lại hằng tuần: mô hình mới không đạt thì khôi phục bản cũ.

*Đến đây, em xin tổng kết những gì nhóm đã đạt được và những giới hạn còn lại.*

## Slide 16: Kết quả và giới hạn

Hệ thống đã vận hành trên Docker Compose, có đủ bốn vai trò, quy trình thuê phòng và ba dịch vụ AI. Hạn chế là mới phục vụ 12 quận, thanh toán còn ở môi trường thử nghiệm, và AI chỉ hỗ trợ chứ không thay con người kiểm duyệt.

*Chính những giới hạn này cũng là hướng phát triển tiếp theo của nhóm.*

## Slide 17: Hướng phát triển

Thời gian tới, nhóm sẽ mở rộng địa bàn, nâng chất lượng và hiệu năng AI, và tích hợp thanh toán thực.

*Phần trình bày của nhóm đến đây là hết.*

## Slide 18: Kết thúc

Nhóm em xin cảm ơn thầy cô đã lắng nghe và mong nhận được góp ý.
