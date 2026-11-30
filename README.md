# GIỮ LỜI 2.0 — Trợ lý AI duyệt chiến dịch cho đội Vận hành và QA

**Bài dự thi chính thức: MoMo Tech Contest 2026 (`Imagine the Future Workspace — Human Centered. AI Powered`)**  
**Đội dự thi:** `vip5trebro` (Mã đội: `TD26-532S6S`)  
**Chủ đề đăng ký:** **Trợ lý AI** *(Trợ lý Mua sắm, Thanh toán & Vận hành Fintech)* + **An ninh mạng & Chống gian lận** *(Phát hiện lỗ hổng logic kinh doanh / chống trục lợi rút ruột ngân sách khuyến mãi)*.

---

## 1. Duyệt chiến dịch trước khi phát hành

Giữ Lời tìm ra giao dịch mà QA chưa nghĩ đến, để người duyệt quyết định trước khi khách bị trả sai tiền. Ops so sánh thể lệ với cấu hình, lưu hóa đơn gây lệch làm ca hồi quy và kiểm tra lại phiên bản đã sửa.

Trang chủ mở S09 với điều kiện dựng sẵn. Bấm **Đọc trực tiếp thể lệ này** hoặc **Thử câu gõ nhanh không dấu (AI Live)** để chạy trình biên dịch trên văn bản. Giao diện hiển thị nguồn thực tế, có thể là nhà cung cấp AI, kết quả đã lưu hoặc quy tắc tiếng Việt. Nút **Chi tiết kỹ thuật cho Kỹ sư** mở phạm vi kiểm tra. Trang `/shopper` là phòng thử nghiệm giỏ hàng giả lập cho QA và CSKH.

## 2. Kiến Trúc Kỹ Thuật
- **Ngôn ngữ trung gian `PromoIR` 12 chiều (`backend/app/schema/promo_ir.py`):** Nguồn sự thật duy nhất (Single Source of Truth) biểu diễn trọn vẹn hồ sơ khách, 5 chế độ thứ tự đơn, cơ sở tiền (`GROSS` / `NET`), khung giờ & độ trễ thanh toán, bậc thang/phần trăm/làm tròn VNĐ, trần tích lũy và 4 chính sách thu hồi khi hoàn đơn.
- **Trình biên dịch Z3 thuần `QF_LIA` (`backend/app/engine/z3_compiler.py`):** Khử hoàn toàn phép chia phi tuyến và toán tử `div`/`mod` bằng biến thương–dư Euclid có bộ nhớ đệm AST; cô lập `z3.Context()` riêng cho từng yêu cầu để cô lập trạng thái giữa các lượt giải.
- **Bộ tính chuẩn Độc lập (`backend/app/engine/interpreter.py`):** Kiểm chứng chéo mọi phản ví dụ do Z3 sinh ra (`1.050/1.050` phép thử ngẫu nhiên `Hypothesis` khớp `0 VNĐ` sai lệch).
- **Đường ống AI Ngôn ngữ Có Kiểm soát (`backend/app/llm/`):** Chuẩn hóa Unicode NFC kèm tọa độ UTF-16 an toàn với emoji, dò 8 mẫu câu mơ hồ có Z3 hậu thuẫn, hỗ trợ đa nhà cung cấp (`Gemini` + `OpenAI` Failover) với vòng tự sửa lỗi 2 lượt (Self-Repair).

---

## 3. Hướng Dẫn Chạy Nhanh (1 Lệnh Duy Nhất)

### Cách 1: Chạy bằng Docker Compose (Khuyên dùng)
```bash
cp .env.example .env
# (Tùy chọn) Điền GEMINI_API_KEY / OPENAI_API_KEY, GIU_LOI_API_KEY, POSTGRES_PASSWORD vào file .env
docker compose up --build
```
- **Giao diện Web Studio & Trợ lý Người Mua:** `http://localhost:3000`
- **Tài liệu Tương tác OpenAPI 3.1 (Scalar):** `http://localhost:8000/scalar`
- **Bảo mật API & Doanh nghiệp tùy chọn:** Hỗ trợ xác thực **`Authorization: Bearer <HS256 JWT>` kèm phân quyền RBAC** (`VIEWER` / `MARKETING` / `OPS_QA` / `APPROVER` / `ADMIN`), khóa **`X-API-Key`** (`GIU_LOI_API_KEY`), cô lập dữ liệu đa phòng ban (`tenant_id`), hạn mức gọi AI theo ngày/phòng ban (`GIU_LOI_MAX_LLM_CALLS_PER_TENANT_DAY`), bộ đệm/rate-limit chia sẻ qua **Redis** (`REDIS_URL`), **Alembic** DB migration (`alembic upgrade head`), và OWASP HTTP Security Headers. Khi không đặt biến bí mật, hệ thống chạy mở trực tiếp phục vụ demo cục bộ không cần đăng nhập.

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
# (Tùy chọn đối chứng Direct-LLM khi có API key còn hạn mức):
# PYTHONPATH=.:.. uv run python ../benchmarks/run_eval.py --live-llm --llm-sample 18
PYTHONPATH=.:.. uv run python ../benchmarks/real_world_stress_test.py
uv run python -m scripts.audit_licenses
```

---

## 4. Khai Báo Tuân Thủ Thể Lệ Cuộc Thi (Điều 12 & Điều 28)

### 4.1. Khai báo Nguồn dữ liệu & Bảo vệ Dữ liệu Cá nhân (Điều 12.4)
- **Mẫu do đội biên soạn.** 15 kịch bản mở sẵn trong `backend/app/db/seed_scenarios.py` mang theo cấu hình chuẩn hóa. 200 ca trong `benchmarks/data/giu_loi_bench_200.jsonl` là dữ liệu kiểm thử tổng hợp. Đây không phải giao dịch người dùng thật.
- **Thể lệ công khai.** Các ca ngoài phân phối và tập đánh giá trong `benchmarks/external_eval/` dùng văn bản mô phỏng hoặc diễn đạt lại; xem xuất xứ và trạng thái nhãn trong từng bộ. Kết quả trên mẫu tổng hợp có ý nghĩa trong phạm vi và cấu hình ghi ở báo cáo tương ứng.
- **Nội dung người dùng nhập.** Văn bản, ảnh hoặc cấu hình tự nhập là dữ liệu của phiên sử dụng. Khi bật nhà cung cấp AI, ứng dụng có thể chuyển nội dung tương ứng cho nhà cung cấp được cấu hình. Cơ sở dữ liệu lưu kết quả kiểm chứng, ca hồi quy và nhật ký duyệt; danh tính người duyệt có thể được ghi lại. Khi thử sản phẩm, chỉ dùng nội dung công khai hoặc giả lập và bỏ thông tin nhận diện khách hàng.

### 4.2. Khai báo Tài sản có sẵn (Điều 12.5 & Điều 28.1)
- Dự án được khởi tạo mới hoàn toàn trong thời gian cuộc thi (sau ngày công bố đề 20/11/2026). Không sử dụng sản phẩm đã phát triển từ trước; chỉ sử dụng cấu trúc khung khởi tạo tiêu chuẩn của `FastAPI` và `Next.js App Router`.

### 4.3. Danh sách Thư viện Mã nguồn mở & Giấy phép (Điều 28.3 — Đã kiểm kê toàn bộ Lockfile & `uv.lock`)
Xem báo cáo kiểm kê tự động toàn bộ `42` gói Python và `137` mục `frontend/package-lock.json` tại `deliverables/license_audit.md` (`0` gói `AGPL` / `SSPL` / `Commons Clause` / `GPL` đơn phương):
- **Backend:** `fastapi` (MIT), `pydantic` (MIT), `z3-solver` (MIT — Microsoft Research), `sqlalchemy` (MIT), `alembic` (MIT), `redis` (MIT), `pg8000` (BSD-3-Clause), `httpx` (BSD-3-Clause), `uvicorn` (BSD-3-Clause).
- **Frontend:** `next` (MIT), `react` / `react-dom` (MIT), `lucide-react` (ISC), `tailwindcss` (MIT).
- **Khai báo minh bạch tổng `17` mục Copyleft yếu bắc cầu (Tuân thủ Điều 28.3):** `1` gói Python runtime bắc cầu (`certifi` — `MPL-2.0`, kho chứng chỉ CA gốc đi kèm `httpx`/`httpcore`), `2` gói Python chỉ dùng phát triển/kiểm thử (`hypothesis`, `pathspec` — `MPL-2.0`, không đóng gói vào container production), và `14` mục nhị phân tùy chọn (`optional: true`) `@img/sharp-libvips-*` (`LGPL-3.0-or-later`, đi kèm Next.js; dự án đã cấu hình `images: { unoptimized: true }` trong `frontend/next.config.mjs` và không chỉnh sửa mã nguồn gốc).
- **Khai báo riêng dữ liệu ghi công (`CC-BY-4.0`):** `caniuse-lite` (bảng tra cứu trình duyệt đi kèm `browserslist`/Next.js, không phải Copyleft, giữ nguyên ghi công gốc).

### 4.4. Khai báo Công cụ AI sử dụng (Điều 28.4)
- **Trong quá trình phát triển:** Sử dụng trợ lý lập trình AI **Google Antigravity** (hỗ trợ viết mã, sinh bộ kiểm thử tự động và rà soát kiến trúc dưới sự chỉ đạo, kiểm duyệt của đội thi).
- **Trong quá trình hoàn thiện.** OpenAI Codex hỗ trợ chỉnh mã, chạy kiểm tra và chuẩn bị tài liệu nộp.
- **Trong khi vận hành sản phẩm.** Dịch vụ có thể dùng Gemini hoặc API tương thích OpenAI được cấu hình phía máy chủ. Xem phiên bản mẫu trong `.env.example`. Khóa và địa chỉ cơ sở dữ liệu thực tế chỉ đặt trong môi trường riêng. Theo dõi nguồn trả lời thực tế của từng lần biên dịch.
