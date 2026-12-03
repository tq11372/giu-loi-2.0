# Giữ Lời 2.0 · Lời dẫn cho 10 slide (cập nhật 03/12/2026)

Đội `vip5trebro` · `TD26-532S6S` · MoMo Tech Contest 2026  
Chủ đề: **Trợ lý AI cho đội Vận hành và QA fintech**.

## 01 · Một thể lệ, hai số tiền hoàn
**Giữ Lời giúp nhân sự Ops/QA tự trả lời ba câu trước giờ phát hành: Thể lệ hứa điều gì? Hóa đơn nào chứng minh cấu hình chạy khác lời hứa? Ai cần quyết định bước tiếp theo?**  
Mở bằng ca S09 chụp trực tiếp trên `https://giu-loi-2-0.vercel.app/` (`03/12/2026`): đơn #1 (`50.000đ`, Tạo #1 → Thanh toán #1) dưới ngưỡng, đơn #2 (`200.000đ`, Tạo #2 → Thanh toán #2) đạt ngưỡng. Theo thể lệ nhận **0đ**, cấu hình trả **20.000đ** (lệch `+20.000đ`), kèm dải **Truy vết khoản lệch** 3 bước nối thẳng tới đoạn thể lệ và trường cấu hình.

## 02 · Khác biệt bắt đầu ở chữ “đầu tiên”
Nếu chỉ thử một đơn 250.000đ, thể lệ và cấu hình đều trả 20.000đ. Chỉ khi có đơn thanh toán thành công đầu tiên dưới ngưỡng 200.000đ, thể lệ khóa quyền thưởng còn cấu hình vẫn chi 20.000đ ở đơn thứ hai.

## 03 · Thêm một phép kiểm tra trước staging
Marketing/Legal soạn thể lệ tiếng Việt. Vận hành nhập cấu hình. QA dùng chuỗi hóa đơn tái hiện được từ Giữ Lời để đối chiếu trên staging. Khuyến nghị thí điểm chạy song song ở chế độ tư vấn (shadow/advisory mode) trước khi bật tự động chặn phát hành.

## 04 · Tách kết quả đối chiếu khỏi quyết định phát hành
- **BLOCK_RELEASE:** Chứng minh được hóa đơn lệch tiền độc lập hoặc trượt bài hồi quy đã xác nhận.
- **REVIEW_REQUIRED:** Thiếu cam kết chi trả (như lời chúc, thủ tục — không chặn nhầm từ giá trị mặc định), còn câu hỏi mơ hồ, có điều khoản màu cam ngoài mô hình, AI rơi về dự phòng quy tắc hoặc phạm vi K chưa đủ.
- **PASS:** Khớp trong phạm vi đã kiểm tra (các điều khoản đã mô hình hóa, `K ≤ 4` giao dịch) và đạt toàn bộ bài hồi quy đã lưu.

## 05 · AI đọc có căn cứ, Z3 chứng minh, Python đối chứng
AI đề xuất cấu trúc `PromoIR` kèm trích dẫn nguồn từng trường (`field_grounding`) và so sánh trực tiếp với bộ quy tắc tiếng Việt. Z3 ưu tiên giao phạm vi chung để cô lập đúng trường cấu hình lệch (đã tổng quát hóa sau khi khắc phục VN23). Bộ tính Python độc lập xác minh chéo 100% phản ví dụ (`1.050/1.050` ca fuzz `Hypothesis` sai lệch `0đ`).

## 06 · Giá trị tăng thêm thực sự của AI trên câu đồ ăn 187.000đ
Câu thực nghiệm: *"Mỗi khách chỉ được hoàn một lần. Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."*  
Trên `https://giu-loi-2-0.vercel.app/` (`03/12/2026`): `AI đã lưu · gemini:gemini-3.5-flash-lite · 904 ms` (trúng DB cache từ lượt đọc gốc `2,63 giây`) trích chính xác **8/8 trường**, thu hẹp đúng danh mục **Ẩm thực & Cà phê (`FNB`)** thay vì cả 8 danh mục như bộ quy tắc, gắn trích đoạn nguồn cho từng con số, **0 câu hỏi mơ hồ dư**, và tách `"Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."` sang màu cam ngoài mô hình.

## 07 · Số liệu đo thực tế ngày 02/12/2026 (tách rõ nguồn & giới hạn)
- **GiữLời-Bench 200 (K ≤ 3, Grammar + Z3, đếm theo `verdict_status`):** `110/110` phát hiện lệch & tái hiện đúng lỗi Oracle, `60/60` tương đương trong K (`0` báo lệch giả), `0/170` ca bỏ ngỏ, TB `46,08 ms`.
- **25 thể lệ công khai (K = 4, giữ nguyên nhãn, khắc phục VN23):** Grammar tái hiện **`25/25`** (gồm VN23); Live Gemini (`10` 3.5 Flash-Lite + `15` 3.1 Flash-Lite, `0` fallback) tái hiện **`23/25`** (gồm VN23) + `2/25` bảo thủ `REVIEW_REQUIRED`; P50/P95 provider `2,83 / 5,90 giây`, Z3 `36,8 / 104,6 ms`.
- **Holdout nội bộ 20 ca chốt nhãn trước (K = 4, chưa có QA ngoài đội gán nhãn):** AI tăng gấp đôi độ đúng danh mục tự nhiên (**`88,9%` vs `44,4%`**), **`0/4`** chặn nhầm trên lời chúc/phi nghiệp vụ, **`6/6`** bắt lỗi thật, nhưng còn **`2/5`** chặn nhầm trên cấu hình sạch và `1/20` fallback.

## 08 · Khóa hồi quy, vá cấu hình và gắn mã băm phiên bản
Trên `https://giu-loi-2-0.vercel.app/` (`03/12/2026`), S09 sau khi áp dụng **Áp dụng bản vá cấu hình** → **Khớp trong 4 giao dịch đã kiểm tra**, rồi bấm **Chạy cổng CI** → **Đạt cổng phát hành (`PASS · K ≤ 4`, hồi quy `6 đạt · 0 trượt`)** gắn cặp mã băm `#14cf8dde6245 ↔ #14cf8dde6245` và Audit ID `ci-bef5d5f5435f`. Mọi chỉnh sửa tiền/thể lệ/K đều tự động gỡ kết luận cũ.

## 09 · Thí điểm 4 tuần, sẵn sàng doanh nghiệp & tuân thủ giấy phép
Chế độ doanh nghiệp bật HS256 JWT RBAC, cô lập `tenant_id` và lưu vết SQL (`test_p1_enterprise_and_ops.py`). Chi phí API ước tính tham khảo `~6.228 tokens/lần đọc mới` (`0` gọi thêm khi trúng DB cache); các chỉ số tiền/thời gian tiết kiệm ghi rõ **chưa đo** chờ pilot 4 tuần cùng QA staging. Đã kiểm kê đầy đủ thư viện + ảnh Docker: **`0` mục AGPL/SSPL/RSALv2**; đã thay `redis:7-alpine` sang **`valkey/valkey:8-alpine` (`BSD-3-Clause`)** và kiểm chứng E2E 4 container qua `docker compose up --build` (03/12/2026).

## 10 · Bước tiếp theo của người duyệt
Chọn một thể lệ sắp phát hành, đối chiếu trên Studio, lưu hóa đơn lệch làm ca hồi quy và mang sang phiếu ghi nhận staging (`deliverables/STAGING_QA_HANDOFF_TEMPLATE.md`) để QA xác nhận trước giờ lên sóng.
