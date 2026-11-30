# BẢN THIẾT KẾ SLIDE CHÍNH THỨC (TỐI ĐA 10 TRANG PDF CỐ ĐỊNH) — DỰ ÁN **GIỮ LỜI 2.0**
*Đội thi: `vip5trebro` (`TD26-532S6S`) · MoMo Tech Contest 2026*  
*(Lưu ý Thể lệ: Slide nộp ở vòng sơ loại dùng cố định cho vòng Chung kết, không chỉnh sửa sau khi nộp).*

---

## SLIDE 1 — MỞ ĐẦU: MỘT CÂU THỂ LỆ, HAI KẾT QUẢ TIỀN KHÁC NHAU
- **Tiêu đề lớn:** **GIỮ LỜI 2.0** — Trợ lý AI đối chiếu Thể lệ & Cấu hình khuyến mãi trước giờ phát hành.
- **Trực quan trung tâm (2 cột song song):**
  - *Bên trái (Thể lệ khách đọc):* *"Hoàn 20.000đ nếu đơn thanh toán thành công đầu tiên đạt từ 200.000đ. Dưới ngưỡng, ưu đãi kết thúc."*
  - *Bên phải (Cấu hình nhân viên nhập):* *"Hoàn 20.000đ cho đơn đầu tiên đạt 200.000đ của mỗi khách (`FIRST_QUALIFYING`)."*
  - *Dòng nhấn:* Thử đơn lẻ `250.000đ` $\rightarrow$ Cả hai đều hoàn `20.000đ`. Nhưng với khách mua **Đơn #1 dưới ngưỡng (`50.000đ`) $\rightarrow$ Đơn #2 = `200.000đ`**: Thể lệ trả **`0đ`**, Cấu hình chi **`20.000đ`**!
- **Chân trang:** Đội `vip5trebro` · Chủ đề: *Trợ lý AI Vận hành Fintech & Kiểm chứng Logic Khuyến mãi*.

---

## SLIDE 2 — NỖI ĐAU THỰC TẾ TRONG VẬN HÀNH KHUYẾN MÃI FINTECH & TMĐT
- **Thông điệp cốt lõi:** Điều kiện ưu đãi ngày càng chồng lớp (ngưỡng thực trả, nguồn tiền, thứ tự đơn, khung giờ, thu hồi khi hoàn hàng) khiến lệch ngữ nghĩa giữa văn bản truyền thông và cấu hình kỹ thuật rất dễ lọt qua bước duyệt tay.
- **2 Nhóm rủi ro vận hành trực tiếp:**
  1. **🚨 Rủi ro Thất hứa với khách hàng (`Broken Promise`):**
     - Ghi *"từ 200.000đ"* nhưng cấu hình cài `> 200.000đ`; tính ngưỡng sau trừ mã phụ mà không ghi rõ; hủy đơn đầu sửa địa chỉ làm mất quyền Bạn Mới.
     - *Hệ quả:* Phát sinh khiếu nại hoàn tiền lên CSKH (như nhóm câu hỏi thường gặp về điều kiện hoàn tiền trên các ví điện tử), ảnh hưởng niềm tin người dùng.
  2. **💀 Rủi ro Rò rỉ ngân sách chiến dịch (`Promo Exploit`):**
     - Đặt gộp đơn lấy hoàn tiền rồi trả lại một phần hàng khi cấu hình chỉ thu hồi hoàn toàn bộ; sót danh mục loại trừ hoặc thiếu trần mỗi giao dịch.

---

## SLIDE 3 — KHOẢNG TRỐNG GIỮA CÔNG CỤ HIỆN HỮU & KIỂM THỬ TRƯỚC PHÁT HÀNH
- **Bảng đối chứng công bằng với hệ sinh thái hiện tại:**
  - **Các Rule Engine (Talon.One, Voucherify) & Staging/Canary:** Thực thi rất tốt cấu hình đã nhập và giám sát khi rollout, nhưng **không đọc hiểu văn bản Thể lệ tiếng Việt để chứng minh cấu hình vừa nhập có khớp lời hứa công khai hay không**.
  - **Hỏi trực tiếp LLM thuần:** Giỏi đọc câu chữ tự nhiên nhưng dễ tính sai biên số học (`199.999đ` vs `200.000đ`) và không chứng minh được tính tương đương trên chuỗi nhiều giao dịch hoàn/hủy.
  - **AWS Bedrock Automated Reasoning / SMT Verifiers:** Đã chứng minh hướng kết hợp LLM + SMT là khả thi công nghiệp, nhưng hiện tập trung tiếng Anh và chính sách chung — **chưa có mô hình chuyên biệt cho ngữ nghĩa hoàn tiền, thu hồi hoàn hàng và tiếng Việt Fintech**.

---

## SLIDE 4 — GIẢI PHÁP GIỮ LỜI 2.0: TRỢ LÝ DUYỆT CHIẾN DỊCH CHO ĐỘI VẬN HÀNH & QA
- **Người dùng mục tiêu đầu tiên (Beachhead User):** Nhân sự **Fintech Operations, QA & Product** tại bước duyệt chiến dịch trước khi bấm Publish (kèm cổng API `/ci-gate`).
- **Quy trình khép kín trên một màn hình:**
  1. **Biên dịch & Phân hạng 3 màu minh bạch:** Tách rõ phần đã mô hình hóa (`Xanh`), câu mơ hồ cần chốt (`Vàng`) và điều khoản ngoài mô hình cần người duyệt (`Cam`).
  2. **Tìm chuỗi phản ví dụ ngắn nhất (`K ≤ 1..6`):** Xuất bảng đối chiếu hai hóa đơn song song đã kiểm chứng lại bằng Python Oracle.
  3. **Khóa thành Bài kiểm thử Hồi quy (`pytest` / `JUnit 5` / `Go`) & Vá cấu hình có kiểm chứng.**

---

## SLIDE 5 — KIẾN TRÚC NEURO-SYMBOLIC & GIỚI HẠN AN TOÀN TƯỜNG MINH
- **Luồng xử lý 4 tầng:**
  `Văn bản Thể lệ Tiếng Việt` $\rightarrow$ **Tầng Biên dịch (`Gemini Structured JSON` + `Grammar Fallback`)** $\rightarrow$ **Ngôn ngữ Trung gian `PromoIR` 12 Chiều (Số nguyên VNĐ & basis points)** $\rightarrow$ **Bộ giải `Z3 SMT` (`QF_LIA`, xét tăng dần $K=1..K_{\max}$)** $\rightarrow$ **Python Oracle Độc lập (Kiểm chứng chéo từng đồng)**.
- **Nguyên tắc Trung thực Toán học (Soundness Honesty):**
  - Mọi kết luận tương đương đều **ghi rõ phạm vi $K$ đã kiểm tra** (`EQUIVALENT_WITHIN_K`).
  - Nếu giới hạn lượt vượt $K$ (ví dụ `4 lượt` vs `5 lượt` ở $K=4$), Z3 chạm timeout, hoặc còn mệnh đề màu cam `UNMODELED` chưa xác nhận $\rightarrow$ Cổng CI chuyển sang **`REVIEW_REQUIRED`** (không bao giờ cấp `PASS` mù quáng!).

---

## SLIDE 6 — BẢN ĐỒ NGỮ NGHĨA 3 MÀU & CÂU HỎI MƠ HỒ CÓ BẰNG CHỨNG Z3
- **2 Cơ chế bảo vệ người duyệt:**
  1. **Solver-Backed Ambiguity Elicitation (`🟡 Màu Vàng`):** Với câu dễ hiểu hai nghĩa như *"Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ"*, hệ thống dựng 2 nhánh `PromoIR` và chỉ bật câu hỏi khi Z3 tìm được ví dụ giao dịch làm hai nhánh ra tiền khác nhau.
  2. **Cảnh báo Điều khoản Ngoài Mô hình (`🟠 Màu Cam — Không tô Xanh giả`):** Các quy tắc ngoài phạm vi 12 chiều một khách hàng (như *50 khách sớm nhất, thứ trong tuần, giới thiệu 2 tài khoản, combo sản phẩm, loại trừ thẻ trả trước*) được đánh dấu `UNMODELED` để bắt buộc con người kiểm tra tích hợp ngoài.

---

## SLIDE 7 — KẾT QUẢ THỰC NGHIỆM TRÊN `GIỮLỜI-BENCH 200` & PHÉP THỬ NGOÀI PHÂN PHỐI
- **1. Kiểm thử hồi quy có kiểm soát trên `GiữLời-Bench 200` (`200/200` ca duy nhất, `0` trùng lặp, `K ≤ 3`, chế độ cục bộ Deterministic Grammar + Z3 + Oracle):**
  - **Săn sai lệch (`170` ca: `110` lỗi, `60` tương đương):** Bắt trúng **`110/110` (`100%`)** ca lỗi và **`0/60` (`0%` FPR)** báo lỗi giả — so với Baseline 1 (Happy-Path 3 giỏ hàng): Recall `1,82%`; Baseline 2 (**Scripted QA thực tế 12 kịch bản biên/hoàn đơn tĩnh**): Recall **`75,45%`** (`F1 86,01%`); Baseline 3 (So khớp bề mặt công bằng): Recall `27,27%`, FPR `0%`; và **Đối chứng sống Direct-LLM không có Z3 (`gemini-3.5-flash` trên 18 ca phân tầng, 0 lỗi API):** Precision **`50,00%`**, Recall **`33,33%`**, F1 **`40,00%`**, **FPR `66,67%`**, độ trễ **`3.410 ms`**. Giữ Lời 2.0 đạt `100%` khớp Python Oracle, độ trễ cục bộ **`66,88 ms`** (thời gian quy tắc + Z3 + Python cục bộ) và hỗ trợ **hoàn tiền xen kẽ (`refund_lag_minutes`)** đã kiểm chứng `1.050/1.050` ca Hypothesis.
  - **Đo hai chiều bộ dò mơ hồ (`30` ca dương / 6 mẫu + `60` ca sạch đã ghi đủ điều kiện):** Recall **`100%` (`30/30`)**, tỷ lệ báo động giả **`0%` (`0/60`)**.
- **2. Phép thử ngoài phân phối trên 12 khuyến mãi thực tế & đối kháng (`real_world_stress_test.py`):**
  - Gắn cờ **`UNMODELED` màu cam chính xác `10/10` chiến dịch chứa điều kiện ngoài `PromoIR`** (địa lý, số lượng SKU, sinh nhật, đầu BIN thẻ, voucher đơn sau, ngoại lệ lồng nhau, Top 50, giới thiệu 48h — `0` ca tô xanh giả) và vượt qua câu phủ định + bẫy `VAT 8%`. Tầng biên dịch AI hỗ trợ **xoay vòng tự động 14 mô hình Gemini (`gemini-3.5-flash`, `3.5-flash-lite`, `3.6-flash`, `3.1-pro-preview`...) + đa khóa `GEMINI_API_KEYS` + bộ ngắt cooldown khi chạm `429`** cho cả văn bản lẫn Vision.

---

## SLIDE 8 — QUY TRÌNH DUYỆT CHIẾN DỊCH TRỰC QUAN & BẢO VỆ PHIÊN BẢN CHẶT CHẼ
- **4 Điểm nhấn kỹ thuật trên giao diện Fintech Ops Studio:**
  1. **Khóa phiên bản (`SHA-256 Revision Hash`), RBAC/JWT & Cô lập Đa phòng ban (`tenant_id`):** Mọi chỉnh sửa lập tức hủy trạng thái CI cũ; mỗi lượt duyệt `/ci-gate` ghi vào `CiGateAuditRecord` gắn định danh từ Bearer JWT (hoặc `X-API-Key`), kèm bộ đệm chia sẻ Redis, Alembic migration và OWASP Security Headers.
  2. **Bảng Hóa đơn Phản ví dụ Song song (gồm cả hoàn tiền xen kẽ) & Diễn giải ngược Tiếng Việt 7 chiều:** Giúp cả Marketing, Legal và QA đọc hiểu ngay không cần đọc JSON.
  3. **Kiểm chứng Vòng lặp Thật cho Bản vá (`Round-Trip Recompile Check`):** Câu thể lệ gợi ý viết lại được biên dịch ngược từ đầu để xác minh bằng Z3 trước khi gắn nhãn tương đương.
  4. **Xuất bộ test hồi quy chạy độc lập đa ngôn ngữ:** Sinh `pytest`, **`Java 21 JUnit 5`**, **`Go test`** (đều nhúng sẵn bộ tính chuẩn `PromoIR` 12 chiều chạy độc lập không cần thư viện ngoài) và `Postman Collection v2.1`.

---

## SLIDE 9 — LỘ TRÌNH THỬ NGHIỆM THỰC TẾ (PILOT) & TUÂN THỦ BẢN QUYỀN (ĐIỀU 28)
- **Kế hoạch kiểm chứng giá trị thực tế (Shadow Pilot 4 tuần cùng đội QA/Ops):**
  - Cắm song song webhook `POST /api/v1/campaigns/{id}/ci-gate` vào quy trình duyệt chiến dịch trên môi trường Staging (**Zero-PII**, **0 ms** tác động luồng thanh toán thật); sẵn sàng bộ công cụ đánh giá mù ngoài đội (`benchmarks/external_eval/run_blind_eval.py`).
  - **Chỉ số đo lường quyết định triển khai:** (1) Số lỗi logic biên/đa bước phát hiện sớm trước Staging, (2) Thời gian duyệt trung bình mỗi chiến dịch, (3) Tỷ lệ câu hỏi mơ hồ bị Ops bác bỏ để tinh chỉnh tiếp.
- **Minh bạch Sở hữu Trí tuệ (Điều 28.3):** Đã kiểm kê tự động toàn bộ `42` gói Python (đối chiếu cây runtime từ `uv.lock`, gồm `redis` & `alembic` MIT) và `137` mục `package-lock.json` (`0` gói `AGPL`/`SSPL`/`GPL` đơn phương; khai báo đầy đủ `17` mục weak-copyleft gồm `certifi` runtime `MPL-2.0`, `hypothesis`/`pathspec` dev `MPL-2.0`, `14` nhị phân tùy chọn `@img/sharp-libvips-*` `LGPL-3.0-or-later` với `images.unoptimized: true`, và ghi công `caniuse-lite` `CC-BY-4.0` tại `deliverables/license_audit.md`).

---

## SLIDE 10 — TẦM NHÌN HỢP LÝ: CHUẨN HÓA LỚP KIỂM CHỨNG CHÍNH SÁCH TIẾNG VIỆT
- **Bước 1 (Hiện tại — Cốt lõi vững chắc):** Hoàn thiện công cụ kiểm chứng tương đương Thể lệ $\leftrightarrow$ Cấu hình khuyến mãi/hoàn tiền và sinh bộ test hồi quy tự động cho đội ngũ vận hành Ví điện tử.
- **Bước 2 (Sau Pilot nội bộ):** Xây dựng bộ dữ liệu thể lệ tiếng Việt gán nhãn độc lập bởi chuyên gia QA/Legal và mở rộng adapter đối chiếu trực tiếp với kết quả thực thi trên môi trường Staging của doanh nghiệp.
- **Triết lý xuyên suốt:** **AI hỗ trợ đọc ngôn ngữ, Toán học Z3 tìm phản ví dụ trong phạm vi xác định, Con người nắm quyền quyết định cuối cùng.**
