# Kịch bản thu hình Giữ Lời 2.0

**Độ dài mục tiêu 2 phút 46 giây.** Người xem theo chân một nhân sự QA duyệt chiến dịch. Dùng URL công khai đã kiểm tra khi quay bản nộp. Trong cảnh AI trực tiếp, chọn một biến thể viết tắt chưa gọi trước đó và chỉ gọi tên nhà cung cấp sau khi giao diện xác nhận đã nhận phản hồi mới. Đọc số tiền, thời gian và nguồn từ lần quay.

| Thời gian | Thao tác trên màn hình | Lời thoại |
|---|---|---|
| 0:00–0:18 | Mở S09. Chỉ vào chênh lệch và khoản hoàn trên thẻ đầu trang. | “Một khách mua hai đơn. Thể lệ hứa hoàn 0 đồng, cấu hình lại chi 20.000 đồng. Giữ Lời tìm ra giao dịch mà QA chưa nghĩ đến, để người duyệt quyết định trước khi khách bị trả sai tiền.” |
| 0:18–0:44 | Bấm **Xem 2 hóa đơn & vá lỗi**. Đọc giá trị hai đơn theo thứ tự thanh toán thành công. Chỉ vào quy tắc chọn đơn được xét thưởng. | “Lượt thanh toán đầu tiên dưới ngưỡng. Theo thể lệ, cơ hội nhận thưởng kết thúc ở đây. Đến lượt thứ hai, đơn đạt ngưỡng và cấu hình chi 20.000 đồng. Một bài thử chỉ có một đơn đủ tiền sẽ bỏ sót lỗi này.” |
| 0:44–1:08 | Bấm **Lưu thành Bài Test Hồi Quy**. Chọn **Áp dụng Bản vá Cấu hình & Chạy lại**, sau đó **Kiểm tra trước khi phát hành**. Chiếu số ca hồi quy và quyết định. | “Tôi giữ hóa đơn này làm bài kiểm tra cho lần sau. Bản vá giới hạn xét thưởng ở lượt thanh toán thành công đầu tiên. Hai bên trả cùng số tiền trong phạm vi kiểm tra. Cổng phát hành duyệt đúng phiên bản vừa chạy.” |
| 1:08–1:31 | Sửa 20.000đ trong thể lệ thành 80.000đ. Bấm **Tìm giao dịch lệch tiền**. Chốt cơ sở ngưỡng khi có câu hỏi, chạy lại, rồi kiểm tra trước khi phát hành. | “Tôi nâng mức hoàn lên 80.000 đồng. Quyết định cũ biến mất. Lần kiểm tra này thấy cấu hình vẫn dùng mức 20.000 đồng.” Đọc `BLOCK_RELEASE` khi cổng chặn do lệch tiền. Nếu cổng trả `REVIEW_REQUIRED`, đọc lý do hiện trên màn hình. |
| 1:31–1:51 | Trong **Nhập câu mới**, tự gõ `don tu 145k giam 12%, max 22k, moi kh 1 lan thoi nha` hoặc biến thể chưa gọi. Bấm **Đọc thể lệ và tìm chỗ cần làm rõ**. Chiếu tên nguồn, thời gian và bảng so sánh. | “Tôi nhập thể lệ không dấu. Đây là nguồn thực sự trả lời và thời gian của lượt này. Tôi kiểm tra bốn trường: ngưỡng 145.000, giảm 12%, tối đa 22.000 và mỗi khách một lượt.” Nếu hai cách đọc giống nhau, nói rõ kết quả trùng khớp. |
| 1:51–2:28 | Dán **“Thứ Năm, 50 khách sớm nhất mua cả vé phim lẫn bắp nước, đơn từ 80K giảm 99% tối đa 95K.”** Để sẵn cấu hình **khớp phần đã mô hình hóa** theo hướng dẫn bên dưới. Chốt cơ sở ngưỡng nếu được hỏi, chạy đối chiếu; giữ nguyên điều khoản cam, không xác nhận đã duyệt ngoài hệ thống. Bấm **Kiểm tra trước khi phát hành**. | “Hệ thống có thể tính ngưỡng và mức giảm. Muốn biết ai nằm trong 50 khách đầu tiên hoặc mua đủ combo phải đối chiếu với dữ liệu của chương trình. Với phần tiền đã khớp nhưng điều kiện ấy còn mở, quyết định là cần người duyệt.” |
| 2:28–2:46 | Quay về hóa đơn S09 đã lưu. Chỉ vào mã phiên bản và bài kiểm thử có thể xuất. | “Đội vận hành có một hóa đơn tái hiện được, một bản sửa và một quyết định gắn với đúng phiên bản. Bước tiếp theo là mang chính ca này sang staging để kiểm tra với hệ thống trả thưởng.” |

## Chuẩn bị cảnh vé phim

Dùng văn bản trên để gọi `POST /api/v1/parse-and-check-ambiguity`, lấy **toàn bộ** `compiled_promise_spec` của lần chạy và dán vào **Mã cấu hình** tại cùng chiến dịch. Trong giao diện, đối chiếu lại sau khi dán, xử lý cùng lựa chọn về cơ sở ngưỡng nếu được hỏi. Kiểm tra phần chi trả khớp và chưa xác nhận điều khoản cam. Chạy trước cảnh này một lần trên cùng bản triển khai; cấu hình khởi đầu của chiến dịch mới có ngưỡng 200.000đ và hoàn cố định 20.000đ sẽ dẫn sang quyết định chặn.

## Khi quay cảnh AI

Chuẩn bị trước kết nối miễn phí còn hạn mức. Nếu màn hình cho biết đã dùng bộ nhớ đệm hoặc bộ quy tắc dự phòng, quay rõ trạng thái thực và ghi âm đúng trạng thái đó. Nếu cần minh họa cuộc gọi trực tiếp, quay lại cảnh khi nhà cung cấp khả dụng.

Quay trên bản HTTPS dự thi với dữ liệu giả lập. Giữ nguyên nguồn và thời gian trên màn hình của lần quay. Xuất MP4 dài dưới 2 phút 50 giây và mở lại để kiểm tra tiếng, phụ đề, số tiền và chữ Việt ở khung hình nhỏ.
