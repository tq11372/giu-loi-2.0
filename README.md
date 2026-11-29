# GIỮ LỜI 2.0 — Nền Tảng AI Kiểm Chứng Tương Đương Ngữ Nghĩa – Toán Học Cho Chiến Dịch Fintech & Người Mua Sắm

**Bài dự thi chính thức: MoMo Tech Contest 2026 (`Imagine the Future Workspace — Human Centered. AI Powered`)**  
**Đội dự thi:** `vip5trebro` (Mã đội: `TD26-532S6S`)  
**Chủ đề đăng ký:** **Trợ lý AI** *(Trợ lý Mua sắm, Thanh toán & Vận hành Fintech)* + **An ninh mạng & Chống gian lận** *(Phát hiện lỗ hổng logic kinh doanh / chống trục lợi rút ruột ngân sách khuyến mãi)*.

---

## 1. Tóm Tắt Giá Trị Cốt Lõi
Mỗi năm, các siêu ứng dụng thanh toán và sàn thương mại điện tử vận hành hàng ngàn chương trình hoàn tiền, voucher. Khoảng vênh giữa **Thể lệ tiếng Việt khách hàng đọc** và **Cấu hình hệ thống nhân viên nhập** gây ra hai hậu quả đắt giá:
1. **Thất hứa với khách hàng (`Broken Promise`):** Khách mua đúng điều kiện trên banner nhưng nhận `0đ` $\rightarrow$ khủng hoảng truyền thông và quá tải CSKH.
2. **Lỗ hổng rút ruột ngân sách (`Promo Exploit`):** Kẻ săn lỗi lợi dụng kẽ hở hoàn trả một phần đơn, lệch mốc thời gian hoặc quên chặn danh mục chuyển tiền để trục lợi hàng trăm triệu đồng trong một đêm.

**Giữ Lời 2.0** giải quyết triệt để bài toán trên bằng kiến trúc **Neuro-Symbolic (`Structured LLM + Z3 SMT Solver + Independent Python Oracle`)**:
- **Bàn làm việc Đội ngũ Fintech (`Ops Studio` & `CI/CD Gate`):** Đối chiếu độc lập văn bản Thể lệ và Cấu hình Rule/JSON; tự động dừng lại hỏi đúng câu làm rõ khi câu chữ mơ hồ; dùng `z3.Optimize` tìm chuỗi giao dịch ngắn nhất gây lệch tiền trong `< 100ms` với **0% ảo giác số học**; đề xuất bản vá kép đã qua kiểm chứng khép kín.
- **Trợ lý Người Mua Sắm (`/shopper`):** Người tiêu dùng dán bất kỳ thể lệ khuyến mãi nào để kiểm tra số tiền hoàn thực nhận trên giỏ hàng dự kiến và nhận phương án tối ưu hóa giỏ hàng từ Z3 (ví dụ mua thêm món nhỏ hoặc gỡ mã phụ xung đột để tiết kiệm ròng tiền thực chi).

---

## 2. Kiến Trúc Kỹ Thuật
- **Ngôn ngữ trung gian `PromoIR` 12 chiều (`backend/app/schema/promo_ir.py`):** Nguồn sự thật duy nhất (Single Source of Truth) biểu diễn trọn vẹn hồ sơ khách, 5 chế độ thứ tự đơn, cơ sở tiền (`GROSS` / `NET`), khung giờ & độ trễ thanh toán, bậc thang/phần trăm/làm tròn VNĐ, trần tích lũy và 4 chính sách thu hồi khi hoàn đơn.
- **Trình biên dịch Z3 thuần `QF_LIA` (`backend/app/engine/z3_compiler.py`):** Khử hoàn toàn phép chia phi tuyến và toán tử `div`/`mod` bằng biến thương–dư Euclid có bộ nhớ đệm AST; cô lập `z3.Context()` riêng cho từng yêu cầu để chịu tải đa luồng an toàn tuyệt đối.
- **Bộ tính chuẩn Độc lập (`backend/app/engine/interpreter.py`):** Kiểm chứng chéo mọi phản ví dụ do Z3 sinh ra (`1.050/1.050` phép thử ngẫu nhiên `Hypothesis` khớp `0 VNĐ` sai lệch).
- **Đường ống AI Ngôn ngữ Có Kiểm soát (`backend/app/llm/`):** Chuẩn hóa Unicode NFC kèm tọa độ UTF-16 an toàn với emoji, dò 8 mẫu câu mơ hồ có Z3 hậu thuẫn, hỗ trợ đa nhà cung cấp (`Gemini` + `OpenAI` Failover) với vòng tự sửa lỗi 2 lượt (Self-Repair).

---

## 3. Hướng Dẫn Chạy Nhanh (1 Lệnh Duy Nhất)

### Cách 1: Chạy bằng Docker Compose (Khuyên dùng)
```bash
cp .env.example .env
# (Tùy chọn) Điền GEMINI_API_KEY hoặc OPENAI_API_KEY vào file .env
docker compose up --build
```
- **Giao diện Web Studio & Trợ lý Người Mua:** `http://localhost:3000`
- **Tài liệu Tương tác OpenAPI 3.1 (Scalar):** `http://localhost:8000/scalar`

### Cách 2: Chạy trực tiếp trên máy cục bộ (Windows / macOS / Linux)
```powershell
# Terminal 1 — Backend (Python 3.12+ & uv)
cd backend
uv sync
uv run uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Frontend (Node.js 20+)
cd frontend
npm install
npm run dev
```
*(Trên Windows có thể chạy nhanh bằng lệnh `.\START_LOCAL.ps1`).*

### Chạy Bộ Kiểm Thử & Tái Lập Số Liệu `GiữLời-Bench 200`
```bash
cd backend
uv run pytest -v
PYTHONPATH=.:.. uv run python ../benchmarks/run_eval.py
uv run python -m scripts.audit_licenses
```

---

## 4. Khai Báo Tuân Thủ Thể Lệ Cuộc Thi (Điều 12 & Điều 28)

### 4.1. Khai báo Nguồn dữ liệu & Bảo vệ Dữ liệu Cá nhân (Điều 12.4)
- **Nguồn dữ liệu:** Toàn bộ **15 kịch bản hạt giống** (`seed_scenarios.py`) và **200 ca kiểm thử `GiữLời-Bench 200`** (`benchmarks/data/giu_loi_bench_200.jsonl`) là **100% dữ liệu tổng hợp (synthetic data)** do đội dự thi tự biên soạn từ đầu trong thời gian diễn ra cuộc thi.
- **Căn cứ pháp lý & Quyền riêng tư:** Hệ thống không thu thập, không lưu trữ và không sử dụng bất kỳ dữ liệu cá nhân (PII) hay dữ liệu nội bộ của MoMo hoặc bên thứ ba nào; không thực hiện cào dữ liệu (scraping) từ bất kỳ website nào.

### 4.2. Khai báo Tài sản có sẵn (Điều 12.5 & Điều 28.1)
- Dự án được khởi tạo mới hoàn toàn trong thời gian cuộc thi (sau ngày công bố đề 20/11/2026). Không sử dụng sản phẩm đã phát triển từ trước; chỉ sử dụng cấu trúc khung khởi tạo tiêu chuẩn của `FastAPI` và `Next.js App Router`.

### 4.3. Danh sách Thư viện Mã nguồn mở & Giấy phép (Điều 28.3 — Đã kiểm kê toàn bộ Lockfile)
Xem báo cáo kiểm kê tự động toàn bộ `38` gói Python và `137` mục `frontend/package-lock.json` tại `deliverables/license_audit.md` (`0` gói `AGPL` / `SSPL` / `Commons Clause` / `GPL` đơn phương):
- **Backend:** `fastapi` (MIT), `pydantic` (MIT), `z3-solver` (MIT — Microsoft Research), `sqlalchemy` (MIT), `pg8000` (BSD-3-Clause), `httpx` (BSD-3-Clause), `uvicorn` (BSD-3-Clause).
- **Frontend:** `next` (MIT), `react` / `react-dom` (MIT), `lucide-react` (ISC), `tailwindcss` (MIT).
- **Khai báo minh bạch gói Copyleft yếu bắc cầu (Tuân thủ Điều 28.3):** `hypothesis` & `certifi` (`MPL-2.0` trong môi trường kiểm thử Python); các gói nhị phân nền tảng tùy chọn `@img/sharp-libvips-*` (`LGPL-3.0-or-later`, đi kèm Next.js, không chỉnh sửa mã nguồn gốc và dự án cấu hình `images.unoptimized: true`).

### 4.4. Khai báo Công cụ AI sử dụng (Điều 28.4)
- **Trong quá trình phát triển:** Sử dụng trợ lý lập trình AI **Google Antigravity** (hỗ trợ viết mã, sinh bộ kiểm thử tự động và rà soát kiến trúc dưới sự chỉ đạo, kiểm duyệt của đội thi).
- **Trong khi vận hành sản phẩm:** Hỗ trợ kết nối chính thức qua REST API tới **Google Gemini API (`gemini-2.5-flash`)** và **OpenAI API (`gpt-4.1-mini`)** ở tầng biên dịch ngôn ngữ có kiểm soát (kèm bộ phân tích ngữ pháp tiếng Việt tất định dự phòng).
