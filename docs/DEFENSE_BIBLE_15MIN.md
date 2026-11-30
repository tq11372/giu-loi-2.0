# BÍ KÍP HIỂU TRỌN "RUỘT KỸ THUẬT" TRONG 15 PHÚT & ĐỐI ĐÁP 7 GIÁM KHẢO MOMO
*Tài liệu trang bị riêng cho Trưởng nhóm Trần Văn Quân & đồng đội khi lên sân khấu Chung kết 11/12/2026.*

---

## PHẦN 1: Hiểu Trọn Toàn Bộ Hệ Thống Trong 5 Ý Cốt Lõi (Không Cần Nhớ Từng Dòng Code!)

Nếu giám khảo bảo *"Em giải thích kiến trúc bên trong sản phẩm chạy như thế nào?"*, bạn chỉ cần trả lời mạch lạc theo đúng 5 mắt xích này:

1. **Mắt xích 1 — Ngôn ngữ Trung gian `PromoIR` (`promo_ir.py`):**
   - Tụi em không để LLM so sánh trực tiếp văn bản tiếng Việt với JSON vì ngôn ngữ tự nhiên lộn xộn còn tiền bạc đòi hỏi chính xác tuyệt đối.
   - Tụi em thiết kế một cấu trúc trung gian chuẩn hóa gồm **12 chiều dữ liệu giao dịch ví điện tử** (`PromoIR`): từ trạng thái khách hàng mới/eKYC, 5 chế độ thứ tự đơn (`FIRST_SUCCESSFUL_TX` vs `FIRST_QUALIFYING` vs `FIRST_ATTEMPTED_TX`), cơ sở tiền (`GROSS` tạm tính vs `NET` thực trả), khung giờ & độ trễ thanh toán, cho tới 4 chính sách thu hồi tiền hoàn khi khách trả hàng một phần.
   - **Quyết định kỹ thuật then chốt:** Toàn bộ tiền VNĐ và tỷ lệ phần trăm trong `PromoIR` đều dùng **số nguyên tuyệt đối (`int` VNĐ và `rate_bps` với `10.000 bps = 100%`)**, tuyệt đối không dùng số thực dấu phẩy động (`float`) để không bao giờ bị sai số làm tròn `0,0000001`.

2. **Mắt xích 2 — Dò Mơ Hồ Có Toán Học Hậu Thuẫn (`ambiguity.py`):**
   - Khi gặp một câu dễ hiểu theo 2 nghĩa (ví dụ *"đơn đầu tiên từ 200k"*), hệ thống tạo ra **2 bản `PromoIR` ứng viên** tương ứng với 2 cách hiểu đó, rồi đẩy xuống **Z3 Solver** hỏi: *"Có tồn tại lịch sử mua hàng nào làm 2 cách hiểu này trả số tiền khác nhau không?"*
   - **Chỉ khi Z3 chứng minh thực sự có chênh lệch tiền**, giao diện mới tô vàng mệnh đề và đem chính ví dụ của Z3 lên hỏi người phụ trách. Nhờ vậy AI không bao giờ hỏi những câu ngớ ngẩn vô nghĩa.

3. **Mắt xích 3 — Bộ Giải `Z3 SMT Optimize` Thuần Tuyến Tính `QF_LIA` (`z3_compiler.py` & `synthesizer.py`):**
   - Cả `PromoIR` của Thể lệ và `PromoIR` của Cấu hình được biên dịch sang hệ phương trình logic của **Z3 (Microsoft Research)**.
   - **Bí quyết tốc độ `< 85ms`:** Nếu viết phép chia `/` hoặc chia lấy dư `%` trực tiếp trong Z3 hay chia biến cho biến khi hoàn một phần đơn, bộ giải sẽ rơi vào miền phi tuyến rất chậm. Tụi em khử hoàn toàn phép chia bằng **Định lý chia Euclid** (`a == d * q + r` với `0 <= r < d`, trong đó `d` là hằng số `10.000` bps hoặc `1.440` phút/ngày) và tách chữ số tiền theo hệ cơ số hỗn hợp (`50k, 10k, 1k, 1đ`). Nhờ vậy toàn bộ bài toán nằm 100% trong **Số học nguyên tuyến tính (`QF_LIA`)**, giải cực nhanh và luôn ưu tiên trả ra con số tròn nghìn dễ nhẩm (`150.000đ`, `200.000đ`) thay vì số lẻ xấu xí (`198.413đ`)!

4. **Mắt xích 4 — Kiểm Chứng Chéo Độc Lập Bằng Python Oracle (`interpreter.py`):**
   - Tụi em không tin mù quáng vào một bộ giải duy nhất. Mọi chuỗi giao dịch phản ví dụ do Z3 tìm ra đều bắt buộc chạy lại qua một **bộ tính toán Python thuần viết độc lập hoàn toàn (`ReferenceInterpreter`)** để xác nhận 2 con số tiền thực sự lệch nhau $\rightarrow$ **Đảm bảo 0,00% báo lỗi giả ở tầng tính toán**. (Đã kiểm chứng bằng `1.050` phép thử ngẫu nhiên `Hypothesis` khớp nhau từng đồng).

5. **Mắt xích 5 — Cô Lập Đa Luồng `z3.Context()` (`z3_compiler.py`):**
   - Thư viện C++ của Z3 mặc định dùng chung một bộ nhớ toàn cục (`main_ctx`), nếu nhiều người bấm cùng lúc sẽ đụng độ bộ nhớ. Tụi em cấp phát một `z3.Context()` riêng biệt cho mỗi yêu cầu kiểm chứng, đã vượt qua bài test chịu tải 20 luồng song song không một lỗi nhỏ.

---

## PHẦN 2: 5 Câu Hỏi Xoáy Sâu Nhất Của 7 Giám Khảo MoMo & Câu Trả Lời Điểm 10

### Câu 1 (Head of AI / Research Scientist hỏi): *"Tại sao không quăng cả Thể lệ lẫn JSON vào GPT/Claude/Gemini reasoning model bảo nó tìm giao dịch lỗi luôn mà phải qua Z3 phức tạp vậy?"*
> **Trả lời (có số liệu thực nghiệm sống 100% trên `gemini-3.5-flash`):** Dạ tụi em đã chạy đối chứng trực tiếp **Direct-LLM không dùng Z3** trên chính `gemini-3.5-flash` (`18` ca phân tầng: `6` Tương đương · `6` Thất hứa · `6` Rò rỉ, `0` lỗi API tại `benchmarks/BENCHMARK_REPORT.md`):
> - Direct-LLM chỉ đạt **Recall `33,33%`** (bỏ lọt 2/3 lỗi), **Precision `50,00%`**, **F1 `40,00%`**, và đặc biệt **báo lỗi giả (FPR) lên tới `66,67%`** với độ trễ **`3.410 ms`**.
> - Trên bộ nhãn tổng hợp, Z3 đối chiếu hai cấu hình và Python chạy lại chứng cứ. Phép đo cục bộ ghi nhận F1 100%, FPR 0% và độ trễ 66,88 ms. Thời gian gọi mô hình qua mạng được báo cáo riêng.

### Câu 2 (Sr. Engineering Manager hỏi): *"Thể lệ thật của MoMo ngoài đời có những câu như 'Không áp dụng cho tài khoản có dấu hiệu gian lận' hay 'Số lượng quà có hạn', Z3 làm sao biểu diễn được?"*
> **Trả lời:** Dạ tụi em thiết kế **Bản đồ Phủ Ngữ nghĩa 3 Màu** chính để xử lý trung thực bài toán này ạ! Hệ thống không cố dịch bừa mọi câu sang công thức toán, mà phân tách rạch ròi: mệnh đề nào thuộc 12 chiều giao dịch thì tô **Xanh lá** (Z3 chứng minh 100%), mệnh đề mơ hồ tô **Vàng** (hỏi lại người phụ trách), còn các điều khoản phụ thuộc hệ thống ngoài như chấm điểm gian lận hay tổng ngân sách toàn cục thì tô **Cam (`UNMODELED`)** và xuất thành danh sách nhắc đội vận hành kiểm tra dịch vụ tích hợp tương ứng. Biết rõ ranh giới của mình chính là cách AI hỗ trợ kỹ sư an toàn nhất.

### Câu 3 (CTO hỏi): *"Khi chạy thực tế trên Z3, có phát hiện nào mà chính tụi em lúc viết đề bài cũng không ngờ tới không?"*
> **Trả lời (Câu ăn điểm tuyệt đối!):** Dạ có đúng 2 phát hiện làm chính tụi em bất ngờ khi chạy Z3 ạ!
> 1. Ở bài toán **Trợ lý Người Mua**: Khi giỏ hàng `205k` áp mã giảm shop `10k` bị tụt xuống `195k` (hụt ngưỡng `200k` nhận hoàn `30k`), con người thường khuyên khách *gỡ mã shop 10k ra* để lời `20k`. Nhưng `z3.Optimize` tìm ra phương án tốt hơn hẳn: **Giữ nguyên mã shop 10k và mua thêm món hàng 5k** $\rightarrow$ vừa lấy được thêm hàng, vừa tiết kiệm thẳng **`25.000đ`** tiền túi!
> 2. Ở bài toán **Vận hành**: Khi quên chặn danh mục Nạp điện thoại trên ưu đãi hoàn `10% tối đa 50k (1 lần/chiến dịch)`, tụi em tưởng đó chỉ là lỗ hổng chi lố tiền; nhưng Z3 chỉ ra nó còn gây **thiệt hại ngược cho khách hàng thật**: khách nạp thẻ điện thoại `100k` buổi sáng bị hệ thống tự động trừ mất lượt ưu đãi chỉ được `10k`, đến chiều mua đơn siêu thị `500k` thì mất trắng khoản hoàn `50k`!

### Câu 4: *"Tích hợp vào MoMo có cần xin quyền đọc dữ liệu giao dịch thật của khách hàng không?"*
> **Trả lời:** Dạ **tuyệt đối không cần 1 byte dữ liệu cá nhân nào (100% Zero-PII)**! Giữ Lời 2.0 kiểm tra ngay tại bước **trước khi phát hành chiến dịch** (chỉ đọc dự thảo Thể lệ và JSON Cấu hình qua API `/ci-gate`), nên không vướng rào cản pháp lý dữ liệu cá nhân và không gây thêm dù chỉ 1 mili-giây độ trễ lên hệ thống thanh toán thời gian thực của MoMo.

### Câu 5 (Phân vai thuyết trình 2 người trên sân khấu Chung kết):
- **Bạn đồng đội (Phụ trách Mở đầu + Trình bày bài toán vận hành & Demo kiểm thử mệnh đề thực tế):** Nêu nỗi đau lệch thể lệ – cấu hình và thao tác phần kiểm tra mệnh đề màu vàng/cam.
- **Bạn — Trưởng nhóm Trần Văn Quân (Phụ trách Lõi Ops Studio, Kiến trúc Neuro-Symbolic & Trả lời chính Q&A kỹ thuật):** Demo trực tiếp phản ví dụ hai hóa đơn, khóa hồi quy, kiểm chứng mã băm phiên bản trên cổng CI và đối đáp cùng 7 Giám khảo.

---

## PHẦN 3: 5 Câu Hỏi "Kiểm Tra Đến Cùng" Về Giới Hạn Hệ Thống & Câu Trả Lời Trung Thực Bản Lĩnh

1. **"Nếu tôi sửa thể lệ trên màn hình từ 20.000đ lên 80.000đ rồi bấm Cổng CI ngay, chuyện gì xảy ra?"**
   > **Trả lời:** Ngay khi sửa bất kỳ ký tự nào trên văn bản hoặc cấu hình, giao diện lập tức thu hồi trạng thái CI cũ, chuyển sang chế độ biên dịch trực tiếp (`LIVE_TEXT_COMPILER`) và đính kèm mã băm SHA-256 của văn bản mới vào request `/ci-gate`. Hệ thống biên dịch ra `80.000đ`, phát hiện lệch `60.000đ` so với cấu hình `20.000đ` và trả về `BLOCK_RELEASE`.

2. **"Nếu Thể lệ giới hạn 4 lượt còn Cấu hình cài 5 lượt, hoặc khác nhau `CLIP` vs `REJECT` ở ngưỡng 90k/20k, hoặc khác nhau `RESTORE` vs `NO_RESTORE` ở 4 lượt, nhưng phạm vi mặc định là K=4 thì sao?"**
   > **Trả lời:** Hàm `compute_required_min_horizon` tính trước độ dài lịch sử tối thiểu cần thiết từ cả hạn mức lượt, hạn mức tiền tích lũy (`ceil(cap / max_tx_reward)` cho cả `FIXED`, `PERCENTAGE`, `TIERED`), lẫn tương tác khôi phục lượt khi hoàn toàn bộ (`max_uses + 1`). Do đó ở `K=4`, hệ thống **không bao giờ báo tương đương nhầm**, mà trả về `INCONCLUSIVE_HORIZON_EXCEEDED` và cổng CI trả `REVIEW_REQUIRED` (hoặc người duyệt tăng lên `K=5`/`K=6` để Z3 xuất ngay phản ví dụ).

3. **"Với các điều khoản thực tế ngoài đời như 'Top 50 khách sớm nhất', 'chỉ áp dụng tại cửa hàng ở TP.HCM', 'tối thiểu 3 sản phẩm', 'sinh nhật trong tháng', 'đầu BIN 512824', hay 'voucher cho đơn sau hạn 7 ngày', Z3 có tô xanh nhầm không?"**
   > **Trả lời:** Dạ không. Bất kỳ mệnh đề nào chứa khái niệm ngoài 12 chiều một khách hàng hoặc không ánh xạ được sang trường `PromoIR` đều tự động hạ xuống **Màu Cam (`UNMODELED`)** (đã kiểm thử `10/10` ca OOS trên `real_world_stress_test.py` với `0` ca tô xanh giả), đồng thời cổng CI chuyển sang `REVIEW_REQUIRED` cho đến khi nhân sự vận hành xác nhận đã kiểm tra dịch vụ tích hợp ngoài.

4. **"Làm sao biết câu Thể lệ tiếng Việt do hệ thống gợi ý viết lại thực sự khớp Cấu hình chứ không chỉ chép JSON?"**
   > **Trả lời:** Ở bước tạo bản vá kép (`patcher.py`), câu tiếng Việt sinh ra bắt buộc đi ngược lại qua bộ biên dịch từ đầu (`compile_deterministic_vi`) rồi mới đối chiếu bằng Z3 với `config_spec`. Chỉ khi bản dịch ngược độc lập đó chứng minh tương đương thì cờ `promise_patch_verified_equivalent` mới bật `True`.

5. **"Bằng chứng nào để một Trưởng bộ phận Vận hành quyết định dùng công cụ này lâu dài?"**
   > **Trả lời:** Tụi em không dùng con số ROI giả định để thuyết phục, mà thiết kế lộ trình **Shadow Pilot 4 tuần trên Staging** qua API `/ci-gate` (0 dữ liệu cá nhân, 0 ảnh hưởng luồng thanh toán) đo 3 chỉ số thực tế: số lỗi biên/đa bước bắt được trước khi lên Staging, thời gian duyệt trung bình mỗi chiến dịch, và tỷ lệ cảnh báo mơ hồ hợp lệ.
