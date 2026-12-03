# GIỮ LỜI 2.0 — Trợ lý AI duyệt chiến dịch khuyến mãi cho đội Vận hành và QA

**Bài dự thi chính thức: MoMo Tech Contest 2026 (`Imagine the Future Workspace — Human Centered. AI Powered`)**  
**Đội dự thi:** `vip5trebro` (Mã đội: `TD26-532S6S`)  
**Chủ đề chính:** Trợ lý AI cho đội Vận hành và QA fintech

---

## 1. Mục tiêu sản phẩm: Ba câu hỏi trước giờ lên sóng

Giữ Lời giúp nhân sự Ops/QA tự trả lời được ba câu hỏi cốt lõi trước khi phát hành một chương trình khuyến mãi:
1. **Thể lệ hứa điều gì?** (Trích xuất có căn cứ từng trường từ văn bản tiếng Việt, phân biệt rõ giá trị trích từ văn bản, giá trị người duyệt xác nhận, mặc định kỹ thuật và điều khoản ngoài mô hình.)
2. **Hóa đơn nào chứng minh cấu hình chạy khác lời hứa?** (Bộ giải Z3 sinh chuỗi hóa đơn phản ví dụ ngắn nhất kèm thứ tự tạo đơn/thanh toán, truy vết thẳng từ đoạn thể lệ → trường cấu hình → phép tính trên hóa đơn, và đối chứng chéo bằng Python Oracle.)
3. **Ai cần quyết định bước tiếp theo?** (Tách riêng kết quả đối chiếu và quyết định phát hành `PASS` / `REVIEW_REQUIRED` / `BLOCK_RELEASE` gắn chặt với cặp mã băm SHA-256 của đúng phiên bản đang xem.)

[Mở Web Studio](https://giu-loi-2-0.vercel.app/) · [Kiểm tra API](https://giu-loi-api.onrender.com/api/v1/health)

### Thao tác nhanh trên Studio (không cần đăng nhập ở chế độ Demo)
- Trang chủ mở sẵn kịch bản **S09** và tự đối chiếu ngay: hiển thị **Lệch 20.000đ trên hóa đơn mô phỏng**, quyết định **BLOCK_RELEASE**, bảng hóa đơn (thứ tự tạo & thanh toán) và khối **Truy vết khoản lệch**.
- Bấm **Lưu kịch bản hồi quy** → **Áp dụng bản vá cấu hình** → **Chạy cổng CI** để xác nhận chuyển sang **Khớp trong 4 giao dịch đã kiểm tra** và **PASS** (trong phạm vi `K ≤ 4` và các điều khoản đã mô hình hóa).
- Bấm **Nhập mới** hoặc các chip thử nhanh (**Câu không dấu (AI)**, **Đồ ăn 187k (AI)**, **Thưởng > trần**, **Câu mơ hồ đơn đầu**) rồi bấm **Đọc bằng AI** và **Kiểm tra ngay**.
- Mở **Lớp kỹ thuật chuyên sâu & xuất kiểm thử** để xem đối chiếu AI vs Grammar, dấu vết kiểm toán (Audit ID), mã băm SHA-256 và xuất mã test hồi quy (`Pytest`, `Java 21`, `Go test`, `Postman`).
- Trang `/shopper` là phòng thử nghiệm giỏ hàng giả lập cho QA và CSKH; trang `/runs/[runId]` là biên bản kiểm duyệt chia sẻ cố định.

---

## 2. Kiến Trúc Kỹ Thuật
- **Ngôn ngữ trung gian `PromoIR` 12 chiều (`backend/app/schema/promo_ir.py`):** Nguồn sự thật duy nhất (Single Source of Truth) cho hồ sơ khách, 5 chế độ thứ tự đơn, cơ sở tính ngưỡng (`GROSS` / `NET`), khung giờ & độ trễ thanh toán, bậc thang/phần trăm/làm tròn VNĐ, trần tích lũy, 4 chính sách thu hồi hoàn đơn, và nguồn trích xuất từng trường (`field_grounding`).
- **Trình biên dịch Z3 thuần `QF_LIA` (`backend/app/engine/z3_compiler.py`, `synthesizer.py`):** Khử phép chia phi tuyến bằng biến thương–dư Euclid; cô lập `z3.Context()` cho từng yêu cầu; ưu tiên giao phạm vi chung khi tìm phản ví dụ để cô lập đúng trường cấu hình lệch (đã khắc phục lỗi chọn lệch danh mục ở VN23 và tổng quát hóa cho mọi danh mục/nguồn tiền/mức trần).
- **Bộ tính chuẩn Độc lập (`backend/app/engine/interpreter.py`):** Kiểm chứng chéo 100% phản ví dụ do Z3 sinh ra (`1.050/1.050` phép thử ngẫu nhiên `Hypothesis` khớp `0 VNĐ` sai lệch).
- **Đường ống AI Ngôn ngữ Có Kiểm soát (`backend/app/llm/`):** Chuẩn hóa Unicode NFC + tọa độ UTF-16, tách 3 màu phủ ngữ nghĩa (Xanh / Vàng / Cam), lọc đầu vào thiếu cam kết chi trả (`INSUFFICIENT_POLICY_COMMITMENT` → `REVIEW_REQUIRED`, không chặn nhầm từ mặc định), phân loại rõ nguyên nhân dự phòng (`INVALID_JSON`, `QUOTA_EXHAUSTED`, `PROVIDER_TIMEOUT`, `PROVIDER_UNAVAILABLE`, `NO_PROVIDER`), hỗ trợ đa nhà cung cấp (`Gemini` + `OpenAI`/`Groq` Failover) với vòng tự sửa lỗi 2 lượt và cache SQL.

---

## 3. Hướng Dẫn Chạy, Kiểm Thử & Tái Lập Số Liệu

### Cách 1: Chạy trực tiếp trên máy cục bộ (Windows / macOS / Linux)
```powershell
# Terminal 1 — Backend (Python 3.13+ & uv)
cd backend
uv sync --locked
uv run alembic upgrade head
uv run uvicorn app.api.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend (Node.js 22)
cd frontend
npm ci
npm run build
npm run start -- -H 127.0.0.1 -p 3000
```
*(Trên Windows có thể dùng `.\START_LOCAL.ps1`. Truy cập Studio tại `http://localhost:3000` và tài liệu OpenAPI 3.1 Scalar tại `http://localhost:8000/scalar`.)*

### Cách 2: Chạy bằng Docker Compose
```bash
cp .env.example .env
# (Tùy chọn) Điền GEMINI_API_KEY / OPENAI_API_KEY, GIU_LOI_API_KEY, GIU_LOI_JWT_SECRET, POSTGRES_PASSWORD
docker compose up --build
```
*(Đã kiểm chứng E2E đủ 4 container ngày `03/12/2026` với `postgres:16-alpine` + `valkey/valkey:8-alpine` `BSD-3-Clause` + backend Python 3.13 + frontend Next.js 15; xem digest thật và kiểm kê giấy phép tại `deliverables/license_audit.md`.)*

### Chạy Kiểm Thử Tự Động & Tái Lập Đánh Giá
```powershell
# 1. Lint, Typecheck & Toàn bộ kiểm thử Backend (192 tests)
cd backend
uv run ruff check .
uv run mypy app scripts tests
uv run pytest -q

# 2. Typecheck & Build Frontend
cd ..\frontend
npx tsc --noEmit
npm run build

# 3. Tái lập GiữLời-Bench 200 (đếm theo verdict_status)
cd ..\backend
$env:PYTHONPATH = ".;.."
uv run python ..\benchmarks\run_eval.py

# 4. Tái lập Blind Eval 25 (Grammar & Live AI — lưu log mới, giữ log lịch sử)
cd ..
$env:PYTHONPATH = (Resolve-Path backend).Path
.\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --output .\benchmarks\external_eval\grammar_20261202.json
.\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --prefer-llm --gemini-model gemini-3.5-flash-lite,gemini-3.1-flash-lite --output .\benchmarks\external_eval\live_20261202.json

# 5. Tái lập Holdout 20 ca giá trị tăng thêm AI (chốt nhãn trước lần chạy đầu)
.\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_holdout_eval.py --output .\benchmarks\external_eval\holdout_grammar_20261202.json
.\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_holdout_eval.py --prefer-llm --gemini-model gemini-3.5-flash-lite,gemini-3.1-flash-lite --output .\benchmarks\external_eval\holdout_live_20261202.json

# 6. Kiểm toán giấy phép & đóng gói ZIP sạch
cd backend
uv run python -m scripts.audit_licenses
uv run python -m scripts.build_clean_submission_zip
```

### Chế độ Demo vs Chế độ Doanh nghiệp
- **Chế độ Demo (mặc định):** Không đặt `GIU_LOI_API_KEY` / `GIU_LOI_JWT_SECRET` → `auth_enforced=false`, dễ mở trực tiếp với dữ liệu giả lập.
- **Chế độ Doanh nghiệp:** Đặt `GIU_LOI_API_KEY` và `GIU_LOI_JWT_SECRET` (bật HS256 JWT RBAC `VIEWER`/`MARKETING`/`OPS_QA`/`APPROVER`/`ADMIN`, cô lập đa phòng ban `tenant_id`, khóa `reviewer_id` theo JWT, hạn mức AI ngày `GIU_LOI_MAX_LLM_CALLS_PER_TENANT_DAY`, PostgreSQL + Redis/Valkey, OWASP headers). Xem chi tiết vận hành, công thức chi phí AI và mẫu bàn giao QA staging tại [deliverables/STAGING_QA_HANDOFF_TEMPLATE.md](deliverables/STAGING_QA_HANDOFF_TEMPLATE.md).

---

## 4. Khai Báo Tuân Thủ Thể Lệ Cuộc Thi (Điều 12 & Điều 28)

### 4.1. Nguồn dữ liệu & Quyền riêng tư (Điều 12.4)
- **Dữ liệu tổng hợp & diễn đạt lại (Zero-PII):** `15 Golden Seed` (`backend/app/db/seed_scenarios.py`), `GiữLời-Bench 200` (`benchmarks/data/giu_loi_bench_200.jsonl`), `Holdout 20` nội bộ (`benchmarks/external_eval/holdout_ai_value_20.jsonl`), `12 ca OOD` (`benchmarks/real_world_stress_test.py`), và `Blind Eval 25` (`benchmarks/external_eval/blind_eval_25.jsonl` diễn đạt lại từ 25 URL công khai). Không sử dụng dữ liệu cá nhân hay cấu hình nội bộ thật.
- **Dữ liệu gửi ra nhà cung cấp AI:** Chỉ gửi văn bản thể lệ hoặc ảnh banner người dùng chủ động đưa lên khi dùng nhánh AI; giao diện có thông báo rõ chỉ nhập thể lệ công khai hoặc dữ liệu giả lập.

### 4.2. Tài sản có sẵn (Điều 12.5 & Điều 28.1)
- Dự án khởi tạo mới trong thời gian cuộc thi (sau ngày công bố đề 20/11/2026), sử dụng bộ khung chuẩn `FastAPI` và `Next.js App Router`.

### 4.3. Thư viện Mã nguồn mở, Ảnh Docker & Giấy phép (Điều 28.3)
Xem báo cáo kiểm kê tự động đầy đủ tại [deliverables/license_audit.md](deliverables/license_audit.md):
- **Thư viện Python (`uv.lock`) & Node (`package-lock.json`):** `0` gói thư viện mang giấy phép `AGPL` / `SSPL` / `Commons Clause` / `GPL` đơn phương.
- **17 mục Copyleft yếu (`MPL-2.0` / `LGPL-3.0-or-later`):** `1` gói Python runtime bắc cầu (`certifi` — `MPL-2.0`), `2` gói Python chỉ dùng phát triển/test (`hypothesis`, `pathspec` — `MPL-2.0`), và `14` mục nhị phân tùy chọn `@img/sharp-libvips-*` (`LGPL-3.0-or-later`; đã đặt `images: { unoptimized: true }` trong `frontend/next.config.mjs`). `caniuse-lite` thuộc nhóm dữ liệu ghi công `CC-BY-4.0`.
- **Ảnh Container Docker (tách biệt với thư viện client):** `postgres:16-alpine` (PostgreSQL License, đo thật `PostgreSQL 16.16`), **`valkey/valkey:8-alpine`** (`BSD-3-Clause`, đo thật `Valkey 8.1.12` — đã thay thế hoàn toàn `redis:7-alpine` `RSALv2/SSPLv1`, tương thích 100% với thư viện Python client `redis` `MIT`), `python:3.13-slim` (PSF-2.0 / Debian, `Python 3.13.18`), và `node:22-alpine` (MIT / Alpine, `Node v22.23.5`). Tổng cộng **`0` thư viện và `0` ảnh Docker** thuộc `AGPL / SSPL / RSALv2`.

### 4.4. Công cụ AI sử dụng (Điều 28.4)
- **Phát triển & hoàn thiện:** Google Antigravity và OpenAI Codex hỗ trợ viết mã, kiểm thử và tài liệu dưới sự rà soát, thực thi và kiểm chứng trực tiếp của nhóm.
- **Runtime:** `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite` / tùy chọn API tương thích OpenAI (`groq:openai/gpt-oss-120b`); mọi phản ví dụ đều được chứng minh bởi Z3 và đối chứng độc lập bằng Python Oracle.
