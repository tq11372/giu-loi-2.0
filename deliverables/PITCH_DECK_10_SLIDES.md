# BẢN THIẾT KẾ SLIDE CHÍNH THỨC (TỐI ĐA 10 TRANG PDF CỐ ĐỊNH) — DỰ ÁN **GIỮ LỜI 2.0**
*Đội thi: `vip5trebro` (`TD26-532S6S`) · MoMo Tech Contest 2026*  
*(Lưu ý Thể lệ: Slide nộp ở vòng sơ loại sẽ dùng cố định cho vòng Chung kết, không chỉnh sửa sau khi nộp).*

---

## SLIDE 1 — MỞ ĐẦU: MỘT CÂU THỂ LỆ, HAI KẾT QUẢ TIỀN KHÁC NHAU
- **Tiêu đề lớn:** **GIỮ LỜI 2.0** — Trợ lý AI tìm ra giao dịch mà Thể lệ hứa một đằng, Hệ thống tính một nẻo.
- **Trực quan trung tâm (2 cột song song):**
  - *Bên trái (Thể lệ khách đọc):* *"Hoàn 20.000đ nếu đơn thanh toán thành công đầu tiên đạt 200.000đ. Dưới ngưỡng, ưu đãi kết thúc."*
  - *Bên phải (Cấu hình nhân viên nhập):* *"Hoàn 20.000đ cho đơn đầu tiên đạt 200.000đ của mỗi khách."*
  - *Dòng nhấn:* Thử đơn `250.000đ` $\rightarrow$ Cả hai đều hoàn `20.000đ` (Bài test quen thuộc ĐẠT!). Nhưng với khách mua **Đơn #1 = `150.000đ` $\rightarrow$ Đơn #2 = `200.000đ`**: Thể lệ trả **`0đ`**, Cấu hình trả **`20.000đ`**!
- **Chân trang:** Đội `vip5trebro` · Chủ đề: *Trợ lý AI & An ninh logic chống trục lợi khuyến mãi*.

---

## SLIDE 2 — NỖI ĐAU HAI PHÍA TẠI MỌI SIÊU ỨNG DỤNG FINTECH
- **Thông điệp cốt lõi:** Lỗi lệch ngữ nghĩa giữa Marketing/Growth và Cấu hình Vận hành gây thiệt hại kép mỗi ngày.
- **2 Khối đối xứng:**
  1. **🚨 Chiều 1 — Thất hứa với khách hàng (`Broken Promise`):**
     - Ghi *"từ 200.000đ"* nhưng code cài `> 200.000đ`; tính ngưỡng sau trừ mã shop mà không báo trước; khách hủy đơn đầu sửa địa chỉ mất luôn quà Bạn Mới.
     - *Hậu quả:* Khách phẫn nộ, nổ tổng đài CSKH, tổn hại niềm tin thương hiệu.
  2. **💀 Chiều 2 — Lỗ hổng Rút ruột Ngân sách (`Promo Exploit`):**
     - Đặt gộp đơn `250k` lấy hoàn tiền `50k` rồi hoàn trả 1 món `150k` (quên webhook thu hồi hoàn 1 phần); quên chặn danh mục nạp điện thoại/chuyển tiền; quên nhập trần tối đa mỗi đơn.
     - *Hậu quả:* Kẻ săn lỗi (voucher farmer) rút cạn hàng trăm triệu đồng ngân sách chỉ trong vài giờ đêm.

---

## SLIDE 3 — VÌ SAO KIỂM THỬ THỦ CÔNG & LLM THUẦN ĐỀU THẤT BẠI?
- **Bảng so sánh 3 cột ngắn gọn:**
  - **Kiểm thử QA thủ công (3–5 giỏ hàng mẫu):** Chỉ test các đơn thành công đơn lẻ (`Happy-path`), bỏ sót >90% tổ hợp nhiều đơn liên tiếp, đơn hủy, hoàn tiền một phần và lệch phút `12:59 -> 13:01`.
  - **Hỏi trực tiếp Chatbot / LLM thuần:** LLM tính nhẩm sai biên số học (`199.999đ` vs `200.000đ`), tự bịa lỗi giả trên các cấu hình viết khác nhau nhưng tương đương toán học, và đoán mò khi câu văn mơ hồ.
  - **Nền tảng Rule Engine hiện hữu (như Talon.One):** Chỉ chạy thử giỏ hàng do con người tự nghĩ ra — **không có khả năng đối chiếu hai đầu vào độc lập (Lời hứa tiếng Việt vs Cấu hình) để tự săn phản ví dụ**.

---

## SLIDE 4 — GIẢI PHÁP GIỮ LỜI 2.0: THAY ĐỔI BÀN LÀM VIỆC FINTECH & BẢO VỆ NGƯỜI MUA
- **Sơ đồ 2 vai trò kết nối trên cùng một lõi Toán học:**
  1. **Fintech Ops Studio & CI/CD Gate (Cho đội Vận hành, QA, Merchant):** Kiểm chứng tương đương trước phát hành $\rightarrow$ Bắt phản ví dụ ngắn nhất $\rightarrow$ Vá tự động 1 chạm $\rightarrow$ Đóng băng thành Bộ Test Hồi quy (`pytest`).
  2. **Trợ lý Người Mua Sắm (`/shopper` — Cho 30+ triệu người tiêu dùng):** Dán thể lệ ưu đãi rối rắm trước khi trả tiền $\rightarrow$ Biết chính xác tiền hoàn thực nhận, cảnh báo bẫy chữ nhỏ và được `z3.Optimize` gợi ý chỉnh giỏ hàng tiết kiệm tiền túi tối đa.

---

## SLIDE 5 — KIẾN TRÚC NEURO-SYMBOLIC: AI HIỂU NGÔN NGỮ, TOÁN HỌC Z3 PHÁN QUYẾT
- **Sơ đồ luồng 4 bước rõ nét:**
  `Văn bản Thể lệ Tiếng Việt` $\rightarrow$ **Tầng LLM Có Kiểm soát** *(Chuẩn hóa NFC/UTF-16 + Tách mệnh đề + Self-Repair 2 lượt)* $\rightarrow$ **Ngôn ngữ Trung gian `PromoIR` 12 Chiều** *(Số nguyên VNĐ & basis points 100%)* $\rightarrow$ **Bộ giải `Z3 SMT Optimize` (`QF_LIA`)** *(Tìm chuỗi $K=1..5$ ngắn nhất & tròn số VNĐ)* $\rightarrow$ **Python Oracle Độc lập** *(Kiểm chứng chéo: **0,00% ảo giác tính toán**)*.
- **Điểm nhấn kỹ thuật:** Khử hoàn toàn phép chia phi tuyến bằng biến thương–dư Euclid có bộ nhớ đệm AST $\rightarrow$ Giải trung bình chỉ **`~60 – 85 ms` / chiến dịch**.

---

## SLIDE 6 — TÍNH NĂNG CHỮ KÝ: AI BIẾT DỪNG LẠI HỎI KHI CÂU CHỮ MƠ HỒ & BẢN ĐỒ 3 MÀU
- **Trích dẫn tinh thần Human-Centered:** *"Một sản phẩm biết hỏi đúng câu mơ hồ đáng tin gấp mười lần một sản phẩm luôn vỗ ngực tuyên bố tìm thấy lỗi."*
- **Minh họa trực quan 2 thành phần:**
  1. **Solver-Backed Ambiguity Elicitation:** Khi người dùng viết *"Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ"*, hệ thống sinh 2 nhánh `PromoIR`, dùng Z3 chứng minh 2 nhánh thực sự ra tiền khác nhau, rồi mới hỏi người phụ trách kèm ví dụ cụ thể trước khi khóa ý định.
  2. **Bản đồ Phủ Ngữ nghĩa 3 Màu minh bạch:**
     - `🟢 Xanh lá`: Đã chứng minh toán học bằng Z3.
     - `🟡 Vàng`: Mơ hồ ngữ nghĩa — chờ con người chốt.
     - `🟠 Cam`: Điều khoản mở ngoài cấu hình (*"dấu hiệu gian lận"*, *"quyết định cuối cùng"*) + Bắt **điều kiện cấu hình âm thầm chặn mà Thể lệ không ghi**.

---

## SLIDE 7 — KẾT QUẢ THỰC NGHIỆM ĐỐI CHỨNG TRÊN BỘ `GIỮLỜI-BENCH 200`
- **Thiết lập thực nghiệm (100% tái lập được bằng `benchmarks/run_eval.py`):** 200 cặp chiến dịch tiếng Việt (`60` Chuẩn khớp · `60` Thất hứa · `50` Lỗ hổng trục lợi · `30` Mơ hồ ngữ nghĩa).
- **Bảng số liệu đo thực tế đầu-cuối (trên 170 ca kiểm chứng tương đương & săn lỗi):**

| Phương pháp đối chứng | Precision | Recall (Bắt lỗi) | F1 Score | Báo lỗi giả (FPR) | Khớp Oracle số học |
|---|---:|---:|---:|---:|---:|
| **1. QA Truyền thống (3 giỏ hàng mẫu Happy-Path)** | 100,00% | 3,64% | 7,02% | 0,00% | N/A |
| **2. So khớp Từ khóa / Bề mặt không có Z3** | 50,00% | 18,18% | 26,67% | 33,33% | N/A |
| **3. Giữ Lời 2.0 (`Compiler + Z3 Optimize + Oracle`)** | **100,00%** | **100,00%** | **100,00%** | **0,00%** | **100,00%** |

- **Độ nhạy mơ hồ & Tốc độ thực tế:** Phát hiện **`100,00%` (30/30)** câu mơ hồ có bằng chứng Z3; thời gian xử lý trung bình **`64,58 ms / chiến dịch`**; chịu tải **`20` luồng đồng thời (`80/80` jobs pass 100%)**.

---

## SLIDE 8 — TRẢI NGHIỆM SẢN PHẨM THẬT & BỘ CÔNG CỤ THỰC CHIẾN SIÊU ỨNG DỤNG
- **6 Khả năng thực chiến chạy trực tiếp trên sản phẩm live:**
  1. **Đối chiếu Tam Giác 3 Chiều (`Ảnh Banner ↔ Thể lệ ↔ JSON`) bằng Gemini Vision:** Đọc thẳng ảnh chụp Banner quảng cáo để bắt lỗi thiết kế quên ghi *"tối đa 30K"*.
  2. **Kiểm chứng Dịch Ngược Tiếng Việt Bình Dân (`Round-Trip Back-Translation`):** Tóm tắt 7 chiều luật bằng tiếng Việt đời thường, triệt tiêu rủi ro lệch ý ở tầng ngôn ngữ.
  3. **Dự báo Tốc độ Cháy Quỹ (`Blast-Radius & SEV-1 Simulator`):** Quy đổi lỗ hổng thành `VNĐ thất thoát/giờ`, số phút bốc hơi sạch ngân sách và lượng ticket CSKH phát sinh.
  4. **Quét Chồng Chéo Đa Chiến Dịch (`Z3 Multi-Campaign Stacking`):** Phát hiện kịch bản gộp mã từ nhiều team gây mua hàng âm tiền và khóa `mutex_group` 1 chạm.
  5. **Nhập JSON Thực Tế (`MoMo CMS / Talon.One`) & Xuất Test Đa Ngôn Ngữ:** Chuyển đổi thẳng JSON nội bộ và xuất `Python pytest`, `Java 21 JUnit 5`, `Golang Test`, `Postman Collection`.
  6. **Trợ lý Người Mua (`/shopper`):** Đọc ảnh chụp voucher + **Tối ưu Tách đơn vs Gộp đơn nhiều mã theo đúng thứ tự thanh toán** (tính cả phí ship mỗi đơn).

---

## SLIDE 9 — TÍCH HỢP HỆ SINH THÁI VÍ ĐIỆN TỬ & KINH TẾ ĐƠN VỊ (UNIT ECONOMICS)
- **Cách cắm vào MoMo ngay ngày mai (Không cần dữ liệu nội bộ nhạy cảm):**
  - **B2B Internal & Merchant SaaS:** Cắm webhook `POST /api/v1/campaigns/{id}/ci-gate` vào CMS quản trị khuyến mãi của MoMo và hàng trăm ngàn Đối tác Bán hàng (Merchant tự tạo voucher không sợ thủng quỹ). **0 ms độ trễ lên luồng thanh toán QR**, **0 byte dữ liệu cá nhân (Zero-PII)**.
  - **B2C In-App Feature:** Nhúng Trợ lý Soi Ưu Đãi ngay tại màn hình Ví Ưu Đãi của 30+ triệu người dùng.
- **Kinh tế đơn vị (Unit Economics):**
  - Chi phí suy luận trung bình (LLM biên dịch 1 lần + Z3 giải `<85ms`): **`~40 – 60 VNĐ / lần xuất bản chiến dịch`**.
  - Ngăn chặn chỉ **01 sự cố cấu hình sai / bào voucher** đã tiết kiệm từ **50.000.000đ đến hàng tỷ đồng** + hàng ngàn cuộc gọi khiếu nại CSKH (`ROI > 100.000x`).

---

## SLIDE 10 — TẦM NHÌN MỞ RỘNG: LỚP KIỂM CHỨNG Ý ĐỊNH CHO TƯƠNG LAI FINTECH
- **Từ Kiểm chứng Khuyến mãi đến Nền tảng "Hợp Đồng Thực Thi Đáng Tin Cậy":**
  - **Giai đoạn hiện tại (Hôm nay):** Kiểm chứng tương đương Thể lệ Khuyến mãi / Hoàn tiền & Tối ưu giỏ hàng cho người mua.
  - **Giai đoạn kế tiếp (Q2/2027):** Kiểm chứng **Biểu phí dịch vụ tài chính, Điều khoản hợp đồng vay tiêu dùng / Ví Trả Sau** (đảm bảo công thức tính lãi/phí phạt trong code khớp 100% hợp đồng khách ký).
  - **Tầm nhìn Agentic Commerce (2027+):** Làm **Cầu chì Toán học (`Intent Mandate Verifier`)** kiểm soát các Trợ lý AI đi mua sắm và thanh toán thay con người — giữ đúng triết lý: **Con người xác lập ý định, AI phục vụ, Toán học bảo chứng.**
