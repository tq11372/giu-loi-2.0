# KỊCH BẢN QUAY VIDEO DEMO SẢN PHẨM CHẠY THẬT (2 PHÚT 50 GIÂY — MP4)
*Quy định nghiêm ngặt: Tối đa 3 phút (phần quá 3:00 không được chấm) — canh chốt ở `2:48 – 2:52`. Quay trực tiếp trên link đã deploy công khai.*

---

## `[0:00 – 0:25]` Móc Câu Mở Đầu & Khoảnh Khắc Phản Ví Dụ Chữ Ký
- **Hình ảnh trên màn hình:** Mở sẵn trang chủ **Giữ Lời 2.0** ở kịch bản `S09`. Rê chuột chỉ nhanh câu Thể lệ bên trái (*"nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc"*) và Cấu hình bên phải (`FIRST_QUALIFYING`), rồi cuộn xuống **Bảng Hóa Đơn Phản Ví Dụ Song Song**.
- **Lời bình đọc tự nhiên:**
  > *"Chào Ban Giám khảo! Trên màn hình là một tai nạn rất quen thuộc trong vận hành fintech: Thể lệ khách đọc và Cấu hình nhân viên nhập đều vượt qua bài kiểm tra đơn 250.000đ. Nhưng chỉ mất 80 mili-giây, **Giữ Lời 2.0** tự tìm ra chuỗi 2 giao dịch mà con người quên thử: khách mua đơn đầu 150.000đ rồi mua đơn hai 200.000đ — Thể lệ trả 0 đồng, nhưng hệ thống lại chi nhầm 20.000đ!"*

## `[0:25 – 0:55]` Vá Lỗi 1 Chạm & Khóa Vào Bộ Kiểm Thử Hồi Quy CI/CD
- **Hình ảnh trên màn hình:**
  1. Bấm nút **"Lưu thành Bài Test Hồi Quy"** trên bảng hóa đơn.
  2. Cuộn xuống khung Bản Vá Kép, bấm **"Áp dụng Bản vá Cấu hình & Chạy lại"** $\rightarrow$ Banner chuyển sang **Màu Xanh Lá: CHỨNG MINH TƯƠNG ĐƯƠNG TOÁN HỌC 100%**.
  3. Bấm **"Chạy CI/CD Pre-Publish Gate"** $\rightarrow$ Hiện `PASS` + bấm **"Xuất mã pytest"** cho thấy code Python sinh sẵn.
- **Lời bình:**
  > *"Không dùng LLM đoán mò, Giữ Lời 2.0 dùng bộ giải toán học **Z3 SMT Solver** kết hợp **Python Oracle** độc lập nên cam kết 0% ảo giác số học. Nhân viên chỉ cần một cú nhấp để lưu ca lỗi này thành bài test hồi quy `pytest`, áp dụng bản vá đã được Z3 kiểm chứng khép kín về 0 phản ví dụ, và thông qua cổng chặn phát hành CI/CD."*

## `[0:55 – 1:40]` Tính Năng Đắt Giá Nhất: AI Biết Hỏi Lại Khi Câu Chữ Mơ Hồ & Bắt Lỗ Hổng Bào Voucher
- **Hình ảnh trên màn hình:**
  1. Bấm nút vàng **"Phép thử Câu Mơ Hồ Chữ Ký"** ở góc trên $\rightarrow$ Cột trái tô màu vàng mệnh đề trên **Bản đồ Phủ Ngữ nghĩa 3 Màu** và bật thẻ hỏi màu vàng.
  2. Bấm chọn **Phương án A** $\rightarrow$ Thẻ chuyển xanh *"Đã chốt A"*, bấm **"Tìm Giao dịch Gây Lệch Tiền Ngay"**.
  3. Bấm sang pill kịch bản **`S10_EX_PARTIAL_REFUND_LOOPHOLE`** (*Mua gộp 250k hoàn 1 món*) để chiếu nhanh nhãn tím **💀 LỖ HỔNG RÒ RỈ NGÂN SÁCH**.
- **Lời bình:**
  > *"Điều gì xảy ra nếu người viết thể lệ chỉ ghi ngắn gọn 'Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ'? Thay vì phán bừa, Giữ Lời 2.0 chứng minh câu này có hai cách hiểu tạo ra số tiền khác nhau, tự động dừng lại hỏi người phụ trách: 'Nếu đơn đầu 150k, đơn hai 200k có được hoàn không?'. Con người xác lập ý định, toán học mới phán quyết! Ngoài lỗi thất hứa, hệ thống còn bắt trọn các lỗ hổng bị kẻ gian đặt gộp đơn nhận hoàn tiền rồi trả lại một món hàng để rút ruột ngân sách."*

## `[1:40 – 2:20]` Mở Rộng Cho 30 Triệu Người Dùng: Trợ Lý Người Mua Sắm (`/shopper`)
- **Hình ảnh trên màn hình:**
  1. Bấm tab **"Trợ lý Người Mua"** trên thanh điều hướng.
  2. Kịch bản đầu tiên hiện giỏ hàng `205.000đ` trừ mã shop `10.000đ` còn `195.000đ` $\rightarrow$ báo đỏ **Hụt ưu đãi (0đ)**.
  3. Chỉ vào thẻ đen **Gợi ý Tối ưu Toán học từ Z3 Optimize** rồi bấm **"Áp dụng phương án tối ưu này vào giỏ hàng"** $\rightarrow$ nhảy sang **Đạt ưu đãi: Hoàn 30.000đ, giảm 25.000đ tiền thực chi!**
- **Lời bình:**
  > *"Cùng lõi toán học đó phục vụ trực tiếp hàng chục triệu người mua sắm: Khách định mua đơn 205.000đ dùng kèm mã shop 10.000đ nên tụt xuống 195.000đ và mất trắng ưu đãi. Z3 Optimize tính ra ngay: không cần bỏ mã giảm shop, chỉ cần mua thêm món 5.000đ là mở khóa hoàn 30.000đ — giúp khách tiết kiệm thẳng 25.000đ tiền túi!"*

## `[2:20 – 2:50]` Khép Lại Bằng Bằng Chứng Benchmark & Cổng OpenAPI 3.1
- **Hình ảnh trên màn hình:** Bấm qua tab **"B2B CI/CD & OpenAPI"**, mở trang `/scalar` lướt 3 giây qua danh sách REST API chuẩn công nghiệp.
- **Lời bình:**
  > *"Được kiểm chứng thực nghiệm trên bộ 200 kịch bản `GiữLời-Bench 200`, sạch bản quyền 100%, không cần dữ liệu cá nhân và đóng gói sẵn chuẩn OpenAPI 3.1 với chi phí chưa tới 50 đồng mỗi chiến dịch — Giữ Lời 2.0 sẵn sàng đồng hành cùng đội ngũ Fintech và người dùng ngay hôm nay. Cảm ơn Ban Giám khảo!"*
