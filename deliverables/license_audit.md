# Báo Cáo Kiểm Toán Toàn Bộ Cây Phụ Thuộc & Giấy Phép Mã Nguồn Mở (Điều 28.3)

- **Phạm vi kiểm kê thực tế:** Đã quét tự động toàn bộ **`38` gói Python** trong môi trường thực thi và toàn bộ **`137` mục trong `frontend/package-lock.json`** (bao gồm cả phụ thuộc bắc cầu và gói tùy chọn theo hệ điều hành).
- **Kết quả kiểm tra giấy phép hạn chế thương mại / copyleft mạnh:** **`0` gói `AGPL` / `SSPL` / `Commons Clause` / `GPL` đơn phương**.
- **Khai báo minh bạch giấy phép Copyleft yếu (`LGPL` / `MPL-2.0`) theo Điều 28.3:** Ghi nhận `14` mục phụ thuộc bắc cầu mang giấy phép `LGPL-3.0-or-later` / `MPL-2.0` (chủ yếu là các biến thể hệ điều hành `@img/sharp-libvips-*` tùy chọn đi kèm Next.js, `caniuse-lite` và thư viện test `hypothesis`). Dự án **không chỉnh sửa mã nguồn** của bất kỳ thư viện nào trong nhóm này và giữ nguyên toàn bộ thông báo bản quyền gốc.
- **Nguồn dữ liệu (`15 Golden Seed` & `GiữLời-Bench 200`):** 100% dữ liệu tổng hợp do đội tự biên soạn; 5 câu kiểm thử thực tế trích dẫn công khai nguồn phát hành, không chứa dữ liệu cá nhân (Zero-PII).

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

## 2. Danh Mục Khai Báo Chi Tiết Các Gói `LGPL` / `MPL-2.0` Bắc Cầu (Tuân Thủ Điều 28.3)

| Gói phụ thuộc | Phiên bản | Giấy phép | Phạm vi sử dụng & Nghĩa vụ tuân thủ |
|---|---|---|---|
| `certifi` (Python dev) | `2026.11.20` | `MPL-2.0` | Chỉ dùng chạy kiểm thử `pytest`/`Hypothesis` lúc phát triển, không sửa đổi mã gốc. |
| `hypothesis` (Python dev) | `6.170.17` | `MPL-2.0` | Chỉ dùng chạy kiểm thử `pytest`/`Hypothesis` lúc phát triển, không sửa đổi mã gốc. |
| `pathspec` (Python dev) | `1.1.1` | `Mozilla Public License 2.0 (MPL 2.0)` | Chỉ dùng chạy kiểm thử `pytest`/`Hypothesis` lúc phát triển, không sửa đổi mã gốc. |
| `@img/sharp-libvips-darwin-arm64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-darwin-x64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-arm` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-arm64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-ppc64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-riscv64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-s390x` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linux-x64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linuxmusl-arm64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-libvips-linuxmusl-x64` (Node lockfile) | `1.3.4` | `LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-wasm32` (Node lockfile) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later AND MIT` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-win32-arm64` (Node lockfile) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-win32-ia32` (Node lockfile) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |
| `@img/sharp-win32-x64` (Node lockfile) | `0.35.5` | `Apache-2.0 AND LGPL-3.0-or-later` | Gói nhị phân nền tảng tùy chọn (`optional: true`) của Next.js; ứng dụng bật `images.unoptimized: true` nên không sửa đổi và chỉ liên kết động (nếu nạp). |

## 3. Toàn Bộ Gói Python Đã Cài Đặt (`importlib.metadata`)

| Thư viện | Phiên bản | Giấy phép |
|---|---|---|
| `annotated-doc` | `0.0.7` | MIT |
| `annotated-types` | `0.8.0` | MIT |
| `anyio` | `4.16.0` | MIT |
| `asn1crypto` | `1.5.1` | MIT |
| `ast_serialize` | `0.13.1` | MIT |
| `certifi` | `2026.11.20` | MPL-2.0 |
| `click` | `8.5.1` | BSD-3-Clause |
| `colorama` | `0.4.6` | BSD License |
| `fastapi` | `0.165.0` | MIT |
| `h11` | `0.16.0` | MIT |
| `httpcore` | `1.0.9` | BSD-3-Clause |
| `httpx` | `0.29.0` | BSD-3-Clause |
| `hypothesis` | `6.170.17` | MPL-2.0 |
| `idna` | `3.20` | BSD-3-Clause |
| `iniconfig` | `2.3.1` | MIT |
| `librt` | `0.17.0` | MIT |
| `mypy` | `2.4.1` | MIT |
| `mypy_extensions` | `1.2.0` | MIT |
| `opentelemetry-api` | `1.45.2` | Apache-2.0 |
| `packaging` | `26.4` | Apache-2.0 OR BSD-2-Clause |
| `pathspec` | `1.1.1` | Mozilla Public License 2.0 (MPL 2.0) |
| `pg8000` | `1.31.6` | BSD 3-Clause License |
| `pluggy` | `1.7.0` | MIT |
| `pydantic` | `2.14.4` | MIT |
| `pydantic_core` | `2.50.5` | MIT |
| `Pygments` | `2.21.0` | BSD-2-Clause |
| `pytest` | `9.2.0` | MIT |
| `python-dateutil` | `4.0.0` | BSD-3-Clause |
| `ruff` | `0.17.6` | MIT |
| `scramp` | `1.5.0` | MIT-0 |
| `sortedcontainers` | `2.4.0` | Apache 2.0 |
| `SQLAlchemy` | `2.1.9` | MIT |
| `starlette` | `1.10.0` | BSD-3-Clause |
| `typing-inspection` | `0.4.5` | MIT |
| `typing_extensions` | `4.16.0` | PSF-2.0 |
| `tzdata` | `2026.6` | Apache-2.0 |
| `uvicorn` | `0.54.0` | BSD-3-Clause |
| `z3-solver` | `5.4.1.0` | MIT License |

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
