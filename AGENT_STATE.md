# AGENT_STATE — Tiến Độ & Trạng Thái Hệ Thống (Giữ Lời 2.0 — HOÀN THÀNH 100%)

## 1. Đã hoàn thành & đã pass test (100% Xanh — Đủ 6/6 Cổng Nghiệm Thu Gate 1 -> Gate 6)

- **Giai đoạn 1 (`P1.1 -> P1.6`) — Lõi Toán Học `PromoIR` + `Z3` + `Python Oracle` (DONE):**
  - [promo_ir.py](backend/app/schema/promo_ir.py) & [promo_ir.schema.json](backend/app/schema/promo_ir.schema.json): 12 chiều dữ liệu giao dịch Fintech, bất biến vòng đời đơn, chuẩn hóa Unicode NFC + tọa độ kép UTF-16 (`utf16_start`, `utf16_end`).
  - [interpreter.py](backend/app/engine/interpreter.py): Bộ tính chuẩn Python thuần độc lập (`33/33` unit tests ca biên pass 100%).
  - [z3_compiler.py](backend/app/engine/z3_compiler.py): Trình biên dịch Z3 thuần `QF_LIA` (khử hoàn toàn toán tử `div`/`mod` bằng biến thương–dư Euclid có bộ nhớ đệm AST + cô lập `z3.Context()` đa luồng). **Đạt `1.050 / 1.050` phép thử ngẫu nhiên `Hypothesis` khớp `0 VNĐ` sai lệch với Python Oracle.**
  - [synthesizer.py](backend/app/engine/synthesizer.py): Duyệt tăng dần $K=1..5$ + `z3.Optimize` tách chữ số hệ cơ số hỗn hợp VNĐ (`50k/10k/1k/1đ`), giải toàn bộ **15 kịch bản hạt giống trong trung bình `83,52 ms` (tối đa `136,98 ms < 150 ms`)**.
  - [cart_optimizer.py](backend/app/engine/cart_optimizer.py) & [seed_scenarios.py](backend/app/db/seed_scenarios.py): Tối ưu giỏ hàng người mua + 15 kịch bản chuẩn.

- **Giai đoạn 2 (`P2.1 -> P2.5`) — Đường Ống AI Ngôn Ngữ Có Kiểm Soát (DONE):**
  - [segmenter.py](backend/app/llm/segmenter.py): Tách mệnh đề tiếng Việt an toàn số tiền có dấu chấm (`20.000đ`), viết tắt (`TP.HCM`) và emoji astral UTF-16 (`🔥`, `🎁`).
  - [ambiguity.py](backend/app/llm/ambiguity.py): 8 mẫu mơ hồ tài chính tiếng Việt, **chỉ hỏi khi Z3 chứng minh 2 nhánh hiểu thực sự lệch tiền** và đính kèm ví dụ số tiền từ Z3.
  - [providers.py](backend/app/llm/providers.py) & [compiler.py](backend/app/llm/compiler.py): Hỗ trợ Gemini + OpenAI Failover, vòng lặp Self-Repair 2 lượt, bộ nhớ đệm SHA-256 + bộ phân tích ngữ pháp tài chính tiếng Việt đạt **`100%` độ chính xác trên 15 kịch bản hạt giống và 200 ca `GiữLời-Bench 200`**.
  - [orphan_checker.py](backend/app/llm/orphan_checker.py) & [patcher.py](backend/app/llm/patcher.py): Bắt điều khoản mồ côi 2 chiều (gồm cả `HIDDEN_GUARD_IN_CONFIG`) và sinh bản vá kép qua kiểm chứng khép kín Z3 về `0` phản ví dụ.

- **Giai đoạn 3 (`P3.1 -> P3.3`) — Backend FastAPI, SQLAlchemy, Regression Suite & Codegen (DONE):**
  - [models.py](backend/app/db/models.py), [rate_limit.py](backend/app/api/rate_limit.py), [regression_export.py](backend/app/api/regression_export.py), [main.py](backend/app/api/main.py).
  - Đã xuất tự động [openapi.json](docs/openapi.json), [api-types.ts](frontend/src/generated/api-types.ts) và [ui-schema.json](frontend/src/generated/ui-schema.json).

- **Giai đoạn 4 (`P4.1 -> P4.5`) — Dual-Mode Web Studio Next.js 15 + TypeScript + Tailwind (DONE):**
  - [page.tsx](frontend/src/app/page.tsx) (Fintech Ops Studio: Bản đồ 3 màu, Form trực quan đồng bộ 2 chiều JSON, Thẻ hỏi mơ hồ, Bảng hóa đơn phản ví dụ song song, Vá 1 chạm, Ngăn kéo Regression `pytest`).
  - [shopper/page.tsx](frontend/src/app/shopper/page.tsx) (Trợ lý Người Mua Sắm & Tối ưu giỏ hàng Z3), [api-hub/page.tsx](frontend/src/app/api-hub/page.tsx) (Webhook CI/CD & OpenAPI Hub), [runs/[runId]/page.tsx](frontend/src/app/runs/%5BrunId%5D/page.tsx) (Permalink chia sẻ bằng chứng).
  - Pass `npx tsc --noEmit` (`0` lỗi) và `npm run build` (`6/6` routes biên dịch thành công).

- **Giai đoạn 5 (`P5.1 -> P5.4`) — Thực Nghiệm `GiữLời-Bench 200`, Chịu Tải Đa Luồng & Docker (DONE):**
  - [giu_loi_bench_200.jsonl](benchmarks/data/giu_loi_bench_200.jsonl), [run_eval.py](benchmarks/run_eval.py) & [BENCHMARK_REPORT.md](benchmarks/BENCHMARK_REPORT.md): Đạt **`100,00%` Precision, `100,00%` Recall, `100,00%` F1, `0,00%` FPR, `100,00%` khớp Oracle, `100,00%` phát hiện mơ hồ, độ trễ trung bình `64,58 ms`**.
  - [test_concurrency_gate5.py](backend/tests/test_concurrency_gate5.py): Pass `20` luồng đồng thời (`80/80` tác vụ API+Z3+DB song song trong `8,29s`).
  - [docker-compose.yml](docker-compose.yml), [backend/Dockerfile](backend/Dockerfile), [frontend/Dockerfile](frontend/Dockerfile), [.env.example](.env.example), [START_LOCAL.ps1](START_LOCAL.ps1).

- **Giai đoạn 6 (`P6.1 -> P6.4`) — Kiểm Toán SHTT & Bộ Hồ Sơ Dự Thi MoMo Tech Contest 2026 (DONE):**
  - [license_audit.md](deliverables/license_audit.md) (`0` gói GPL/AGPL/LGPL/SSPL), [README.md](README.md) (Tuân thủ Điều 12 & 28), [USER_GUIDE_1PAGE.html](deliverables/USER_GUIDE_1PAGE.html), [PITCH_DECK_10_SLIDES.md](deliverables/PITCH_DECK_10_SLIDES.md), [VIDEO_DEMO_SCRIPT_2M50S.md](deliverables/VIDEO_DEMO_SCRIPT_2M50S.md), [DEFENSE_BIBLE_15MIN.md](docs/DEFENSE_BIBLE_15MIN.md).

- **Giai đoạn 7 (`P7.1 -> P7.6`) — Bộ Nâng Cấp Thực Chiến v2.5 & Kết Nối Gemini API Thật (DONE):**
  - Đã cấu hình khóa `GEMINI_API_KEY` (Free tier từ Google AI Studio) vào `.env` (đã chặn `.gitignore`) kèm bộ nạp `.env` tự động trong [providers.py](backend/app/llm/providers.py).
  - [backtranslator.py](backend/app/llm/backtranslator.py), [blast_radius.py](backend/app/engine/blast_radius.py), [legacy_adapter.py](backend/app/llm/legacy_adapter.py), [stacking_verifier.py](backend/app/engine/stacking_verifier.py), [vision_banner.py](backend/app/llm/vision_banner.py).

- **Giai đoạn 8 (`Red-Team Hardening`) — Vá Triệt Để 100% Báo Cáo Thẩm Định Độc Lập (DONE):**
  - **Khóa phiên bản SHA-256 & Xóa lỗi trạng thái cũ (`20k -> 80k`):** [schemas.py](backend/app/api/schemas.py), [main.py](backend/app/api/main.py), [page.tsx](frontend/src/app/page.tsx).
  - **Trung thực phạm vi `K` (`cap 4 vs cap 5` ở `K=4`) & tách `z3.unknown`:** [synthesizer.py](backend/app/engine/synthesizer.py), [VerificationResultsPanel.tsx](frontend/src/components/results/VerificationResultsPanel.tsx) (`EQUIVALENT_WITHIN_K`, `INCONCLUSIVE_HORIZON_EXCEEDED`, `SOLVER_TIMEOUT_UNKNOWN`, `REVIEW_REQUIRED`).
  - **Chống tô Xanh giả & Kiểm chứng vòng lặp thật cho bản vá văn bản (`B061`):** [segmenter.py](backend/app/llm/segmenter.py), [compiler.py](backend/app/llm/compiler.py), [patcher.py](backend/app/llm/patcher.py), [real_world_stress_test.py](benchmarks/real_world_stress_test.py).
  - **Vá 4 lỗi cục bộ & Độc lập file `pytest` xuất ra:** `_to_bool` cho `"false"` trong [legacy_adapter.py](backend/app/llm/legacy_adapter.py), chặn lùi giờ `< checkout` + bất biến thứ tự món trộn ngành trong [cart_optimizer.py](backend/app/engine/cart_optimizer.py), ràng buộc chồng mã cùng hóa đơn trong [stacking_verifier.py](backend/app/engine/stacking_verifier.py), nhúng fixture mặc định trong [regression_export.py](backend/app/api/regression_export.py).
  - **Kiểm kê toàn bộ Lockfile & Đóng gói ZIP sạch `.env`:** [audit_licenses.py](backend/scripts/audit_licenses.py), [license_audit.md](deliverables/license_audit.md), [build_clean_submission_zip.py](backend/scripts/build_clean_submission_zip.py), [test_redteam_audit_fixes.py](backend/tests/test_redteam_audit_fixes.py).

## 2. Đang làm dở
- **Không còn hạng mục nào làm dở.** Toàn bộ `P1.1 -> P6.4` đã hoàn tất 100%, pass toàn bộ kiểm thử (`ruff`, `mypy --strict`, `pytest`, `Hypothesis`, `tsc --noEmit`, `next build`, `audit_licenses`).

## 3. Các điểm yếu đã phát hiện & đã vá tại chỗ (Weaknesses Fixed Inline)
1. **Khử toán tử `div`/`mod` trong `z3.Optimize` & Memoize AST phép chia:** Giữ toàn bộ bài toán trong `QF_LIA`, giải trung bình `64–84 ms`.
2. **Cô lập `z3.Context()` riêng cho mỗi phiên giải:** Xóa bỏ hoàn toàn nguy cơ race-condition C++ khi 20 người dùng bấm kiểm chứng cùng lúc.
3. **Sửa triệt để các bẫy tiếng Việt trong Compiler:** Xử lý số tiền dấu chấm nghìn (`40.000đ`), phủ định `(?<!chưa\s)(?<!không\s)` cho phí ship, phân biệt `Ví MoMo` với `Ví Trả Sau`, định mức `/toàn chương trình` và mốc `ngày thứ 6`.
4. **Đảm bảo 100% IP-Clean:** Dùng `pg8000` (`BSD-3-Clause`) thay `psycopg` (`LGPL-3.0`).

## 4. Điểm yếu còn mở / Cảnh báo cho phiên sau
- Không còn lỗi kỹ thuật mở. Trước khi đẩy code lên GitHub, tuyệt đối không commit file `.env` chứa khóa API thật (`.gitignore` đã chặn sẵn `.env`).

## 5. Lệnh khởi chạy nhanh hệ thống
- Chạy cục bộ trên Windows: `Set-Location 'D:\giu-loi-2.0'; .\START_LOCAL.ps1`
- Hoặc chạy bằng Docker: `docker compose up --build`
