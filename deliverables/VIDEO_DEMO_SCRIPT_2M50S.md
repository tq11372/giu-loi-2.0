# KỊCH BẢN QUAY VIDEO DEMO SẢN PHẨM CHẠY THẬT (2 PHÚT 50 GIÂY — 1 LUỒNG OPS SẮC NÉT)
*Quy định Thể lệ: Tối đa 3 phút (180s) — kịch bản thiết kế đúng **170 giây (`2:50`)**, tập trung **duy nhất vào 1 người dùng mục tiêu (Nhân sự Vận hành / QA duyệt chiến dịch)** để giám khảo nắm trọn câu chuyện ngay lần xem đầu tiên.*

---

## `[0:00 – 0:25]` (25s) Bài Toán Quyết Định Của Đội Vận Hành Trước Giờ Bấm Publish
- **Thao tác màn hình:** Mở sẵn **Fintech Ops Studio** tại kịch bản `S09`. Rê chuột chỉ vào câu Thể lệ bên trái (*"Hoàn 20.000đ nếu đơn thanh toán thành công đầu tiên đạt từ 200.000đ. Dưới ngưỡng, ưu đãi kết thúc"*) và ô Cấu hình bên phải (`FIRST_QUALIFYING`).
- **Lời thoại tự nhiên:**
  > *"Chào Ban Giám khảo! Trước khi một chiến dịch hoàn tiền được phát hành, câu hỏi khó nhất của đội Vận hành và QA là: Cấu hình kỹ thuật vừa nhập có thực sự trả tiền đúng như câu chữ Thể lệ khách hàng đọc hay không? Với các đơn thử thông thường 250.000đ, cả hai bên trên màn hình đều trả 20.000đ như nhau — nhưng bên trong lại ẩn chứa một sai lệch ngữ nghĩa."*

---

## `[0:25 – 1:20]` (55s) Đọc Bảng Hóa Đơn Phản Ví Dụ Song Song & Cơ Chế Kiểm Chứng Z3 + Oracle
- **Thao tác màn hình:**
  1. Bấm **"Chuyển sang biên dịch trực tiếp từ văn bản này"** trên thanh nguồn đầu vào, rồi bấm **"Tìm Giao dịch Gây Lệch Tiền Ngay"**.
  2. Cuộn xuống **Bảng Hóa Đơn Phản Ví Dụ Song Song** (chỉ rõ Đơn #1 dưới ngưỡng `200.000đ`, tiếp theo là Đơn #2 đạt `200.000đ`, cột Thể lệ trả `0đ`, cột Cấu hình chi `20.000đ`, nhãn xanh *Đã đối chứng Python Oracle*).
  3. Mở nhanh bảng **Kiểm chứng Dịch Ngược Tiếng Việt Bình Dân** chỉ dòng khác biệt ở mục *Cách đếm thứ tự đơn*.
- **Lời thoại:**
  > *"Thay vì nhờ LLM tính nhẩm, Giữ Lời 2.0 biên dịch điều khoản sang mô hình số nguyên `PromoIR` 12 chiều và dùng bộ giải **Z3 SMT Solver** tìm chuỗi phản ví dụ ngắn nhất trong phạm vi K giao dịch, sau đó chạy lại trên **Python Oracle** độc lập. Kết quả hiện rõ trên hai hóa đơn song song: khi khách phát sinh đơn thành công đầu tiên dưới ngưỡng rồi mới đặt đơn thứ hai 200.000đ, Thể lệ quy định 0 đồng nhưng Cấu hình lại chi nhầm 20.000đ."*

---

## `[1:20 – 2:00]` (40s) Khóa Bài Test Hồi Quy, Vá Cấu Hình & Kiểm Chứng Chống Duyệt Nhầm Bản Cũ
- **Thao tác màn hình:**
  1. Bấm **"Lưu thành Bài Test Hồi Quy"** ngay trên bảng hóa đơn.
  2. Cuộn xuống khung **Đề xuất Bản Vá Kép**, bấm **"Áp dụng Bản vá Cấu hình & Chạy lại"** $\rightarrow$ Kết quả chuyển sang xanh: *Tương đương toán học trong phạm vi K ≤ 4 giao dịch*.
  3. Bấm **"Chạy CI/CD Pre-Publish Gate"** $\rightarrow$ Hiện `PASS` kèm mã băm phiên bản.
  4. **Thao tác ăn điểm trung thực:** Sửa nhanh con số trên ô Thể lệ từ `20.000đ` thành `80.000đ` $\rightarrow$ Màn hình lập tức bật cảnh báo vàng hủy trạng thái CI cũ!
- **Lời thoại:**
  > *"Chỉ với một cú nhấp, QA khóa ngay tình huống này thành bài kiểm thử hồi quy chạy độc lập và áp dụng bản vá cấu hình để vượt qua cổng CI/CD. Đặc biệt, mọi phán quyết đều gắn chặt với mã băm phiên bản: ngay khi nhân viên sửa thể lệ từ 20.000đ lên 80.000đ, trạng thái PASS lập tức bị thu hồi để không bao giờ xảy ra lỗi duyệt nhầm phiên bản cũ."*

---

## `[2:00 – 2:30]` (30s) Trung Thực Với Câu Mơ Hồ & Điều Khoản Ngoài Mô Hình (Màu Vàng & Cam)
- **Thao tác màn hình:**
  1. Bấm nút **"Nhập câu mới (Live Pipeline)"**, dán câu thực tế: *"Thứ Năm, 50 khách sớm nhất mua cả vé phim lẫn bắp nước, đơn từ 80K giảm 99% tối đa 95K."* rồi bấm **"Phân tích & Kiểm tra Mơ hồ"**.
  2. Chỉ vào vùng tô **Màu Cam (`UNMODELED`)** cảnh báo điều kiện *Thứ Năm / 50 khách sớm nhất / bắp nước* nằm ngoài 12 chiều và chạy thử **CI Gate** thấy trả về **`REVIEW_REQUIRED`** (yêu cầu người duyệt xác nhận thay vì tự cấp `PASS`).
- **Lời thoại:**
  > *"Điểm cốt lõi của một trợ lý đáng tin cậy là biết rõ giới hạn của mình: khi gặp câu mơ hồ, hệ thống dừng lại hỏi; khi gặp điều kiện ngoài mô hình như giới hạn 50 khách sớm nhất hay mua kèm combo, hệ thống tô màu cam và chuyển cổng CI sang trạng thái `REVIEW_REQUIRED` để con người kiểm tra tích hợp ngoài, tuyệt đối không tô xanh giả."*

---

## `[2:30 – 2:50]` (20s) Chốt Giá Trị Cốt Lõi & Khả Năng Tích Hợp Thực Tế
- **Thao tác màn hình:** Bấm **"Xuất Test"** chiếu nhanh mã `pytest` / `Java JUnit 5` sinh tự động trên màn hình chính.
- **Lời thoại:**
  > *"Không cần dữ liệu cá nhân, kiểm toán đầy đủ giấy phép mã nguồn mở và tích hợp gọn qua API `/ci-gate` cùng bộ test xuất tự động — Giữ Lời 2.0 giúp đội ngũ vận hành phát hiện sớm sai lệch thể lệ một cách minh bạch và có cơ sở toán học. Cảm ơn Ban Giám khảo!"*
