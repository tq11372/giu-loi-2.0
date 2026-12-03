# Báo Cáo Kiểm Toán Toàn Bộ Cây Phụ Thuộc, Ảnh Container, Dữ Liệu & Công Cụ AI (Điều 28.3)

- **Phạm vi kiểm kê thực tế:** Đã quét tự động toàn bộ **`42` gói Python** (đối chiếu cây phụ thuộc runtime từ `backend/uv.lock`), toàn bộ **`137` mục trong `frontend/package-lock.json`** (bao gồm cả phụ thuộc bắc cầu và gói tùy chọn theo hệ điều hành), và **`4` ảnh Docker** tham chiếu trong `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`.
- **Kết quả kiểm tra giấy phép hạn chế thương mại (Thư viện Python + Node & Ảnh Docker):** **`0` gói thư viện và `0` ảnh Docker** mang giấy phép `AGPL` / `SSPL` / `RSALv2` / `Commons Clause` / `GPL` đơn phương. Dịch vụ lưu trạng thái trong `docker-compose.yml` đã chuyển sang **`valkey/valkey:8-alpine`** (`BSD-3-Clause` của Linux Foundation, tách biệt rõ với thư viện Python client `redis` là `MIT`, thay thế hoàn toàn `redis:7-alpine` `RSALv2/SSPLv1`).
- **Khai báo minh bạch tổng `17` mục Copyleft yếu (`MPL-2.0` / `LGPL-3.0-or-later`) theo Điều 28.3:** Gồm **`1` gói Python runtime bắc cầu** (`certifi` — phụ thuộc bắc cầu của `httpx`/`httpcore`, giấy phép `MPL-2.0` mức tệp), **`2` gói Python chỉ dùng phát triển/kiểm thử** (`hypothesis, pathspec` — `MPL-2.0`), và **`14` mục nhị phân tùy chọn (`optional: true`) trong `package-lock.json`** (`@img/sharp-libvips-*` — `LGPL-3.0-or-later`; đã bật `images: { unoptimized: true }` trong `frontend/next.config.mjs`). Dự án **không chỉnh sửa mã nguồn gốc** của bất kỳ thư viện nào trong nhóm này và giữ nguyên toàn bộ thông báo bản quyền.
- **Khai báo riêng nhóm dữ liệu ghi công (`CC-BY-4.0`, KHÔNG phải Copyleft):** Ghi nhận `1` gói (`caniuse-lite@1.0.30001828`) là bảng tra cứu trình duyệt đi kèm `browserslist`/Next.js, tuân thủ bằng cách giữ nguyên ghi công tác giả gốc.
- **Nguồn dữ liệu (`15 Golden Seed`, `GiữLời-Bench 200` 200/200 duy nhất & `12` ca OOD):** 100% dữ liệu tổng hợp do đội tự biên soạn và kịch bản viết lại mô phỏng từ khuyến mãi công khai; không chứa dữ liệu cá nhân hay dữ liệu nội bộ (Zero-PII).

## 1. Thống Kê Toàn Bộ `frontend/package-lock.json` Theo Nhóm Giấy Phép

| Biểu thức Giấy phép (SPDX) | Số gói trong Lockfile |
|---|---:|
| `MIT` | 92 |
| `Apache-2.0` | 19 |
| `LGPL-3.0-or-later` | 10 |
| `ISC` | 9 |
| `Apache-2.0 AND LGPL-3.0-or-later` | 3 |
| `Apache-2.0 AND LGPL-3.0-or-later AND MIT` | 1 |
| `CC-BY-4.0` | 1 |
| `BSD-3-Clause` | 1 |
| `0BSD` | 1 |

## 2. Danh Mục Khai Báo Chi Tiết 17 Mục `MPL-2.0` / `LGPL` Bắc Cầu (Tuân Thủ Điều 28.3)

| Gói phụ thuộc | Phiên bản | Giấy phép | Phạm vi sử dụng & Nghĩa vụ tuân thủ |
|---|---|---|---|
| `certifi` (Python runtime) | `2026.11.20` | `MPL-2.0` | Python runtime (bắc cầu của `httpx`/`httpcore` — kho chứng chỉ CA gốc). Không sửa đổi tệp gốc; tuân thủ `MPL-2.0` mức tệp. |
| `hypothesis` (Python dev) | `6.170.17` | `MPL-2.0` | Python dev/test only (`pytest`/`Hypothesis`/`mypy`), không đóng gói vào container production (`uv sync --no-dev`). |
| `pathspec` (Python dev) | `1.1.1` | `Mozilla Public License 2.0 (MPL 2.0)` | Python dev/test only (`pytest`/`Hypothesis`/`mypy`), không đóng gói vào container production (`uv sync --no-dev`). |
| `@img/sharp-libvips-darwin-arm64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-darwin-x64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-arm` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-arm64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-ppc64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-riscv64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-s390x` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linux-x64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linuxmusl-arm64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-libvips-linuxmusl-x64` (Node optional) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-wasm32` (Node optional) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later AND MIT` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-win32-arm64` (Node optional) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-win32-ia32` (Node optional) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |
| `@img/sharp-win32-x64` (Node optional) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; `frontend/next.config.mjs` đã bật `images: { unoptimized: true }` nên không dùng bộ tối ưu ảnh `sharp`, không chỉnh sửa mã gốc. |

## 3. Toàn Bộ Gói Python Đã Cài Đặt (`importlib.metadata` + Phân loại Runtime/Dev từ `uv.lock`)

| Thư viện | Phiên bản | Phạm vi | Giấy phép |
|---|---|---|---|
| `alembic` | `1.20.1` | Runtime | MIT |
| `annotated-doc` | `0.0.7` | Runtime | MIT |
| `annotated-types` | `0.8.0` | Runtime | MIT |
| `anyio` | `4.16.0` | Runtime | MIT |
| `asn1crypto` | `1.5.1` | Runtime | MIT |
| `ast_serialize` | `0.13.1` | Dev/Test | MIT |
| `certifi` | `2026.11.20` | Runtime | MPL-2.0 |
| `click` | `8.5.1` | Runtime | BSD-3-Clause |
| `colorama` | `0.4.6` | Dev/Test | BSD License |
| `fastapi` | `0.165.0` | Runtime | MIT |
| `h11` | `0.16.0` | Runtime | MIT |
| `httpcore` | `1.0.9` | Runtime | BSD-3-Clause |
| `httpx` | `0.29.0` | Runtime | BSD-3-Clause |
| `hypothesis` | `6.170.17` | Dev/Test | MPL-2.0 |
| `idna` | `3.20` | Runtime | BSD-3-Clause |
| `iniconfig` | `2.3.1` | Dev/Test | MIT |
| `librt` | `0.17.0` | Dev/Test | MIT |
| `Mako` | `1.4.3` | Runtime | MIT |
| `MarkupSafe` | `3.0.4` | Runtime | BSD-3-Clause |
| `mypy` | `2.4.1` | Dev/Test | MIT |
| `mypy_extensions` | `1.2.0` | Dev/Test | MIT |
| `opentelemetry-api` | `1.45.2` | Runtime | Apache-2.0 |
| `packaging` | `26.4` | Dev/Test | Apache-2.0 OR BSD-2-Clause |
| `pathspec` | `1.1.1` | Dev/Test | Mozilla Public License 2.0 (MPL 2.0) |
| `pg8000` | `1.31.6` | Runtime | BSD 3-Clause License |
| `pluggy` | `1.7.0` | Dev/Test | MIT |
| `pydantic` | `2.14.4` | Runtime | MIT |
| `pydantic_core` | `2.50.5` | Runtime | MIT |
| `Pygments` | `2.21.0` | Dev/Test | BSD-2-Clause |
| `pytest` | `9.2.0` | Dev/Test | MIT |
| `python-dateutil` | `4.0.0` | Runtime | BSD-3-Clause |
| `redis` | `8.2.0` | Runtime | MIT |
| `ruff` | `0.17.6` | Dev/Test | MIT |
| `scramp` | `1.5.0` | Runtime | MIT-0 |
| `sortedcontainers` | `2.4.0` | Dev/Test | Apache 2.0 |
| `SQLAlchemy` | `2.1.9` | Runtime | MIT |
| `starlette` | `1.10.0` | Runtime | BSD-3-Clause |
| `typing-inspection` | `0.4.5` | Runtime | MIT |
| `typing_extensions` | `4.16.0` | Runtime | PSF-2.0 |
| `tzdata` | `2026.6` | Runtime | Apache-2.0 |
| `uvicorn` | `0.54.0` | Runtime | BSD-3-Clause |
| `z3-solver` | `5.4.1.0` | Runtime | MIT License |

## 4. Các Gói Phụ Thuộc Trực Tiếp Của Frontend (`frontend/package.json`)

| Thư viện | Phiên bản | Giấy phép |
|---|---|---|
| `@types/node` | `22.20.7` | MIT |
| `@types/react` | `19.3.3` | MIT |
| `@types/react-dom` | `19.3.0` | MIT |
| `autoprefixer` | `10.7.0` | MIT |
| `lucide-react` | `0.475.0` | ISC |
| `next` | `15.5.29` | MIT |
| `postcss` | `8.5.33` | MIT |
| `react` | `19.3.1` | MIT |
| `react-dom` | `19.3.1` | MIT |
| `tailwindcss` | `3.4.19` | MIT |
| `typescript` | `5.9.3` | Apache-2.0 |

## 5. Kiểm Kê Ảnh Container Docker (`docker-compose.yml` & `Dockerfile`)

> **Phân biệt bắt buộc:** Thư viện Python client `redis` (`MIT`) trong Mục 3 chỉ là thư viện kết nối giao thức RESP, **không đồng nhất** với ảnh máy chủ lưu trạng thái. Từ ngày 03/12/2026, `docker-compose.yml` đã thay `redis:7-alpine` (`RSALv2/SSPLv1`) sang **`valkey/valkey:8-alpine`** (`BSD-3-Clause`), tương thích giao thức 100% và đã kiểm chứng E2E 4 container cùng PostgreSQL 16.

| Ảnh Container | Tệp tham chiếu | Giấy phép thực tế | Phiên bản runtime, OCI Digest (03/12/2026) & Ghi chú |
|---|---|---|---|
| `postgres:16-alpine` | `docker-compose.yml` | PostgreSQL License (permissive) + Alpine Linux base | Runtime đo thật 03/12/2026: `PostgreSQL 16.16` · OCI digest `sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d`. Đã kiểm chứng bền vững sau restart trong Docker Compose. |
| `valkey/valkey:8-alpine` | `docker-compose.yml` | BSD-3-Clause (OSI permissive, Linux Foundation Valkey) + Alpine Linux base | Runtime đo thật 03/12/2026: `Valkey server v=8.1.12` · OCI digest `sha256:9971099af41c36e887aabdfe22b80c0fe45df949163dfc9cb434febc57cfc3fc`. Đã thay thế hoàn toàn `redis:7-alpine` (`RSALv2/SSPLv1`), tương thích giao thức 100% với thư viện Python client `redis` (`MIT`) và đã kiểm chứng E2E rate-limit + cache (`state_backend=redis`). |
| `python:3.13-slim` | `backend/Dockerfile` | PSF-2.0 + gói hệ điều hành Debian Bookworm | Runtime đo thật 03/12/2026: `Python 3.13.18` · OCI digest `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7` (`backend/Dockerfile`). |
| `node:22-alpine` | `frontend/Dockerfile` | MIT + gói hệ điều hành Alpine Linux | Runtime đo thật 03/12/2026: `Node v22.23.5` · OCI digest `sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a` (`frontend/Dockerfile`). |

## 6. Nguồn Dữ Liệu, Quyền Riêng Tư & Dữ Liệu Gửi Ra Nhà Cung Cấp AI

| Tập dữ liệu / Nguồn | Quy mô | Nguồn gốc & phần diễn đạt lại | Căn cứ sử dụng & Zero-PII |
|---|---|---|---|
| `15 Golden Seed` (`backend/app/db/seed_scenarios.py`) | 15 kịch bản | 100% tổng hợp do đội tự biên soạn | Dữ liệu mô phỏng, Zero-PII |
| `GiữLời-Bench 200` (`benchmarks/data/giu_loi_bench_200.jsonl`) | 200 ca duy nhất | 100% sinh tổng hợp có kiểm soát (60 sạch, 110 lỗi, 30 mơ hồ) | Phục vụ hồi quy cục bộ, Zero-PII |
| `Blind Eval 25` (`benchmarks/external_eval/blind_eval_25.jsonl`) | 25 đoạn thể lệ | Diễn đạt lại từ 25 URL khuyến mãi công khai (MoMo, Zalopay, Grab, VNPAY, ShopeePay/ShopeeFood, Agribank, Techcombank); cấu hình kiểm thử do đội tự tạo 1 lỗi số học | Dùng cho mục đích nghiên cứu/đánh giá cuộc thi, giữ nguyên URL tham chiếu, Zero-PII |
| `Holdout AI Value 20` (`benchmarks/external_eval/holdout_ai_value_20.jsonl`) | 20 ca chốt nhãn trước | 100% kịch bản nội bộ mới tách biệt với tập sửa compiler (5 sạch, 4 phi nghiệp vụ, 5 mơ hồ, 6 lệch tiền) | Nội bộ nhóm (chưa có QA ngoài đội gán nhãn độc lập), Zero-PII |
| `Real-World OOD Stress` (`benchmarks/real_world_stress_test.py`) | 12 ca đối kháng | 100% kịch bản mô phỏng đối kháng | Kiểm thử chịu lỗi, Zero-PII |

- **Dữ liệu gửi ra nhà cung cấp AI ngoài (Gemini / OpenAI / Groq):** Hệ thống chỉ gửi **văn bản thể lệ khuyến mãi** (hoặc **ảnh banner** khi dùng tính năng đọc ảnh) mà người dùng chủ động dán/tải lên lúc bấm `Đọc bằng AI` hoặc bật `prefer_llm=true`. Không gửi dữ liệu giao dịch khách hàng thật, không gửi thông tin cá nhân (PII), không gửi dữ liệu DB nội bộ. Giao diện Studio hiển thị nhắc nhở trực tiếp dưới ô nhập liệu (`Chỉ nhập thể lệ công khai hoặc dữ liệu giả lập`). Ở chế độ `prefer_llm=false` hoặc bộ mẫu chuẩn, `0` byte được gửi ra ngoài.

## 7. Khai Báo Công Cụ AI Hỗ Trợ Phát Triển & Mô Hình Runtime

- **Công cụ AI hỗ trợ kỹ thuật/lập trình trong quá trình phát triển:** Google Antigravity / Codex được dùng hỗ trợ sinh mã thử nghiệm, tái cấu trúc, viết test và kiểm tra hồ sơ; mọi đầu ra được kiểm chứng thực thi bằng `ruff`, `mypy`, `pytest`, `next build`, kiểm thử trình duyệt và đối chứng Z3/Oracle.
- **Mô hình AI chạy thời gian thực (Runtime LLM):** `gemini-3.5-flash-lite` (ưu tiên), `gemini-3.1-flash-lite` (dự phòng), và tùy chọn `groq:openai/gpt-oss-120b` / OpenAI-compatible API. AI **không bao giờ tự kết luận PASS/BLOCK**: mọi phản ví dụ đều được bộ giải Z3 sinh ra và đối chiếu độc lập bởi Python Reference Interpreter (`0%` ảo giác toán học).
