# Giữ Lời 2.0 · Lời dẫn cho 10 slide

Đội vip5trebro · TD26-532S6S · MoMo Tech Contest 2026
Chủ đề **Trợ lý AI cho đội vận hành và QA fintech**.

## 01 · Một thể lệ, hai số tiền hoàn

**Giữ Lời tìm ra giao dịch mà QA chưa nghĩ đến, để người duyệt quyết định trước khi khách bị trả sai tiền.**

Mở bằng ca S09. Lượt thanh toán thành công đầu tiên dưới ngưỡng, lượt thứ hai đạt ngưỡng. Trên cùng lịch sử này, thể lệ trả **0đ**, cấu hình trả **20.000đ**. Đọc số tiền trên ảnh vì giá trị từng hóa đơn có thể thay đổi theo phản ví dụ.

## 02 · Khác biệt bắt đầu ở chữ “đầu tiên”

Nếu chỉ thử một đơn đủ tiền, thể lệ và cấu hình đều trả thưởng. Lượt thanh toán thành công đầu tiên dưới 200.000đ kết thúc quyền nhận thưởng theo thể lệ. Cấu hình vẫn chi khi khách thanh toán thành công một đơn đạt ngưỡng ở lượt thứ hai.

## 03 · Thêm một phép kiểm tra trước staging

Marketing và Legal soạn điều kiện. Ops nhập quy tắc vào hệ thống khuyến mãi. QA dùng hóa đơn từ Giữ Lời để kiểm tra lại staging. Có thể thí điểm bằng cách chạy đồng thời với quy trình hiện hành và giữ quyết định phát hành trong tay người có thẩm quyền.

## 04 · Một hóa đơn dẫn đến ba quyết định

- **Chặn** khi tìm được lệch tiền hoặc một ca hồi quy trượt.
- **Duyệt lại** khi còn điều kiện chưa chốt, ngoài phạm vi hoặc phiên đọc AI cần xác nhận.
- **Đạt** khi hai cấu hình khớp trong phạm vi đã kiểm tra và các ca hồi quy đã lưu đều đạt.

## 05 · AI đọc điều kiện, bộ giải tìm giao dịch

AI đề xuất cách đọc thể lệ tiếng Việt. Giao diện cho biết nguồn của kết quả và đối chiếu với bộ quy tắc. Z3 tìm lịch sử đơn hàng làm hai cấu hình lệch tiền, rồi bộ tính Python độc lập tính lại chứng cứ. Phạm vi được giới hạn theo số giao dịch và các quy tắc biểu diễn được.

## 06 · Từ một câu chat đến điều kiện có thể kiểm tra

Dùng một câu không dấu, mở bảng đối chiếu, chỉ đúng bốn giá trị là ngưỡng đơn, tỷ lệ giảm, trần tiền và giới hạn lượt. Đọc nguồn và thời gian thật của lượt trên màn hình. Ví dụ “50 khách sớm nhất” đòi hỏi dữ liệu toàn chiến dịch và vẫn phải được kiểm tra ở hệ thống ngoài.

## 07 · Đo riêng khả năng tìm lỗi và độ trễ

Bộ tổng hợp GiữLời-Bench 200 đo khả năng tìm phản ví dụ trong tối đa ba giao dịch. Bộ 25 thể lệ công khai dùng đoạn diễn đạt lại và lỗi cấu hình do người thẩm định gài. Đọc số liệu và định nghĩa phép đo trên slide cùng log của lượt tương ứng.

Thời gian phản hồi của provider khi đọc thể lệ, thời gian toàn yêu cầu và thời gian chạy bộ giải là ba số đo khác nhau. Kết quả biến động theo máy, mạng, model và quota. Benchmark chưa đo kết quả vận hành tại doanh nghiệp.

## 08 · Giữ lại giao dịch đã làm lộ sai lệch

Lưu hóa đơn thành bài hồi quy. Áp dụng bản vá cấu hình và kiểm tra lại trước khi phát hành. Sau khi đổi mức hoàn từ 20.000đ lên 80.000đ, trạng thái cũ phải biến mất và cần một quyết định mới trên đúng phiên bản đang xem.

## 09 · Thử song song với QA trên staging

Trong bốn tuần, làm việc với Ops/Legal để gán nhãn độc lập, tái hiện các ca trên staging và ghi số sai lệch mới được xác nhận, thời gian duyệt, cùng tỷ lệ phải chuyển cho người xem. Tài sản, thư viện và công cụ AI đã dùng được khai báo trong README và báo cáo giấy phép.

## 10 · Bước tiếp theo của người duyệt

Chọn một thể lệ sắp phát hành và đưa vào cấu hình đang chạy. Thử kiểm tra xem hai cách đọc có trả cùng số tiền cho cùng một khách hay không. Mang ca lệch tiền sang staging để xác nhận trước giờ phát hành.
