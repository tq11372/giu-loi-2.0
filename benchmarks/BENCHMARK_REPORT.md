# Báo Cáo Thực Nghiệm Đối Chứng Trên `GiữLời-Bench 200` (v3 — Đếm Theo `verdict_status`)

- **Dấu vân tay lượt chạy:** UTC `2026-12-02T12:53:19.846645+00:00` · `K ≤ 3` · Nguồn biên dịch `deterministic-vi-grammar` (không gọi AI ngoài) · `dataset_sha256`: `71e96f9badfdf954…` · Log mới: `benchmarks/data/eval_metrics_20261202.json`.
- **Phạm vi & Tính đa dạng bộ dữ liệu (Tự kiểm định mỗi lần chạy):** `200` cặp chiến dịch tiếng Việt tổng hợp có kiểm soát (**`200/200` câu tiếng Việt duy nhất · `200/200` cặp ngữ nghĩa `(promise_spec, config_spec)` duy nhất**, `0` bản sao trùng lặp): `60` Tương đương (6 họ) · `60` Lỗi thất hứa (6 họ) · `50` Lỗ hổng rò rỉ (5 họ) · `30` Mơ hồ ngữ nghĩa (6 mẫu).
- **Khai báo giới hạn trung thực:** Đây là **bộ kiểm thử hồi quy tổng hợp có kiểm soát (controlled synthetic regression suite)** chạy cục bộ ở chế độ **Ngữ pháp tất định + Z3 + Python Oracle (`0%` lời gọi Neural LLM trong bảng dưới)** nhằm kiểm định tầng suy luận hình thức `Z3` và bộ biên dịch tất định ở phạm vi `K ≤ 3`. Tập này **không thay thế** khảo sát hiện trường có gán nhãn độc lập bởi nhân sự QA/Pháp chế doanh nghiệp.
- **Độ trễ thực tế:** Con số **`46.08 ms`** đo riêng đường ống cục bộ `Grammar + Z3 + Oracle`. Khi bật nhánh LLM trực tiếp cho câu tiếng Việt tự do ngoài mẫu, độ trễ mạng thực tế là `~1,5 – 10 giây`.
- **Đối chứng Direct-LLM không có Z3 (`--live-llm`):** Trạng thái `NOT_RUN_OFFLINE_MODE` (Chế độ hồi quy cục bộ không gọi API LLM ngoài; chạy `PYTHONPATH=.:.. uv run python ../benchmarks/run_eval.py --live-llm --llm-sample 18` khi có khóa Gemini/OpenAI còn hạn mức để đo đối chứng trực tiếp LLM-only).

## 1. Bảng Phân Tách Theo `verdict_status` Trên 170 Ca (Đếm Minh Bạch Với Mẫu Số)

| Chỉ tiêu (theo `verdict_status`) | Số lượng / Mẫu số | Ghi chú |
|---|---:|---|
| Có phản ví dụ (`COUNTEREXAMPLE_FOUND`) | **110 / 170** | Phát hiện lệch thật: **110 / 110** · Báo lệch giả trên ca sạch: **0 / 60** |
| Hóa đơn phản ví dụ tái hiện đúng lỗi trên ground-truth Oracle | **110 / 110** | Trên các ca bắt được lệch: **110 / 110** (`100.00%`) |
| Tương đương trong K (`EQUIVALENT_WITHIN_K`) | **60 / 170** | Ca sạch khớp trong K: **60 / 60** · Lọt lỗi: **0 / 110** |
| Chưa kết luận do K chưa đủ (`INCONCLUSIVE_HORIZON_EXCEEDED`) | **0 / 170** | Không cộng vào bắt lỗi hay tương đương |
| Chưa kết luận do hết giờ Z3 (`SOLVER_TIMEOUT_UNKNOWN`) | **0 / 170** | Không cộng vào bắt lỗi hay tương đương |
| Thiếu cam kết chi trả (`INSUFFICIENT_POLICY_COMMITMENT`) | **0 / 170** | Chuyển duyệt thủ công |
| **Tổng số ca bỏ ngỏ / chưa kết luận** | **0 / 170** | Gồm 0 ca có lỗi và 0 ca sạch |

## 2. Bảng Kết Quả So Sánh Định Lượng (170 Ca Kiểm Chứng Tương Đương & Săn Lỗi Ở `K ≤ 3`)

| Phương pháp kiểm chứng | Precision (%) | Recall — Tỷ lệ bắt lỗi (%) | F1 Score (%) | Báo lỗi giả — FPR (%) | Tái hiện đúng lỗi Oracle (%) |
|---|---:|---:|---:|---:|---:|
| **1. Baseline Happy-Path QA (3 giỏ hàng đơn lẻ)** | 100.00% | 1.82% | 3.57% | 0.00% | N/A |
| **2. Baseline Scripted QA thực tế (12 kịch bản biên/hoàn đơn tĩnh)** | 100.00% | 75.45% | 86.01% | 0.00% | N/A |
| **3. Baseline So khớp bề mặt công bằng (Không có Z3)** | 100.00% | 27.27% | 42.86% | 0.00% | N/A |
| **4. Giữ Lời 2.0 (Deterministic Grammar + Z3 + Python Oracle)** | **100.00%** | **100.00%** | **100.00%** | **0.00%** | **100.00%** |

> **Nhận xét khách quan về Baseline 2 (Scripted QA 12 ca tĩnh):** Ngay cả khi QA viết sẵn 12 kịch bản kiểm thử biên, hoàn tiền 1 phần/toàn phần và hủy đơn đầu, các tổ hợp lỗi sâu (như chọn đúng phân khúc/khung giờ/loại đơn 1 dưới ngưỡng → đơn 2 vượt ngưỡng trong `FIRST_SUCCESSFUL_TX` vs `FIRST_QUALIFYING`, hoặc sai lệch làm tròn `ROUND_HALF_UP` vs `FLOOR_THOUSAND` trên số tiền lẻ không chia hết cho 1.000đ, hoặc biên phút cuối cùng `end_minute_inclusive=False`) vẫn lọt lưới QA tĩnh — trong khi Z3 tìm ra phản ví dụ chính xác theo từng cặp thể lệ–cấu hình.

## 3. Đánh Giá Hai Chiều Bộ Dò Mơ Hồ (`30` Ca Dương / 6 Mẫu + `60` Ca Âm Đã Ghi Đủ Điều Kiện)
- **Recall trên 30 ca mơ hồ (`AMBIGUOUS`):** **`100.00%`** (`30/30` ca).
- **Precision trên tổng `90` ca âm + dương:** **`100.00%`**.
- **Tỷ lệ báo động giả trên 60 ca đã ghi đủ điều kiện (`FPR`):** **`0.00%`** (`0/60` ca).
- **Thời gian xử lý trung bình (Grammar + Z3 + Oracle):** **`46.08 ms / chiến dịch`**.
