# Báo Cáo Thực Nghiệm Đối Chứng Trên `GiữLời-Bench 200` (v2 — Minh Bạch & Không Trùng Lặp)

- **Phạm vi & Tính đa dạng bộ dữ liệu (Tự kiểm định mỗi lần chạy):** `200` cặp chiến dịch tiếng Việt tổng hợp có kiểm soát (**`200/200` câu tiếng Việt duy nhất · `200/200` cặp ngữ nghĩa `(promise_spec, config_spec)` duy nhất**, `0` bản sao trùng lặp): `60` Tương đương (6 họ) · `60` Lỗi thất hứa (6 họ) · `50` Lỗ hổng rò rỉ (5 họ) · `30` Mơ hồ ngữ nghĩa (6 mẫu).
- **Khai báo giới hạn trung thực:** Đây là **bộ kiểm thử hồi quy tổng hợp có kiểm soát (controlled synthetic regression suite)** chạy cục bộ ở chế độ **Ngữ pháp tất định + Z3 Optimize + Python Oracle (`0%` lời gọi Neural LLM trong bảng dưới)** nhằm kiểm định tầng suy luận hình thức `Z3` và bộ biên dịch tất định ở phạm vi `K ≤ 3`. Tập này **không thay thế** khảo sát hiện trường có gán nhãn độc lập bởi nhân sự QA/Pháp chế doanh nghiệp.
- **Độ trễ thực tế:** Con số **`66.88 ms`** đo riêng đường ống cục bộ `Grammar + Z3 + Oracle`. Khi bật nhánh LLM trực tiếp (`gemini-2.5-flash`) cho câu tiếng Việt tự do ngoài mẫu, độ trễ mạng thực tế là `~2 – 14 giây`. Xem thêm bộ 12 khuyến mãi công khai & câu đối kháng ngoài phân phối tại `benchmarks/real_world_stress_test.py`.
- **Đối chứng Direct-LLM không có Z3 (`--live-llm`):** Trạng thái `COMPLETED` trên `18` ca phân tầng: Precision `50.0%`, Recall `33.33%`, F1 `40.0%`, FPR `66.67%`, độ trễ TB `3410.06 ms`.

## 1. Bảng Kết Quả So Sánh Định Lượng (170 Ca Kiểm Chứng Tương Đương & Săn Lỗi Ở `K ≤ 3`)

| Phương pháp kiểm chứng | Precision (%) | Recall — Tỷ lệ bắt lỗi (%) | F1 Score (%) | Báo lỗi giả — FPR (%) | Khớp Python Oracle (%) |
|---|---:|---:|---:|---:|---:|
| **1. Baseline Happy-Path QA (3 giỏ hàng đơn lẻ)** | 100.00% | 1.82% | 3.57% | 0.00% | N/A |
| **2. Baseline Scripted QA thực tế (12 kịch bản biên/hoàn đơn tĩnh)** | 100.00% | 75.45% | 86.01% | 0.00% | N/A |
| **3. Baseline So khớp bề mặt công bằng (Không có Z3)** | 100.00% | 27.27% | 42.86% | 0.00% | N/A |
| **4. Giữ Lời 2.0 (Deterministic Grammar + Z3 Optimize + Python Oracle)** | **100.00%** | **100.00%** | **100.00%** | **0.00%** | **100.00%** |

> **Nhận xét khách quan về Baseline 2 (Scripted QA 12 ca tĩnh):** Ngay cả khi QA viết sẵn 12 kịch bản kiểm thử biên, hoàn tiền 1 phần/toàn phần và hủy đơn đầu, các tổ hợp lỗi sâu (như chọn đúng phân khúc/khung giờ/loại đơn 1 dưới ngưỡng → đơn 2 vượt ngưỡng trong `FIRST_SUCCESSFUL_TX` vs `FIRST_QUALIFYING`, hoặc sai lệch làm tròn `ROUND_HALF_UP` vs `FLOOR_THOUSAND` trên số tiền lẻ không chia hết cho 1.000đ, hoặc biên phút cuối cùng `end_minute_inclusive=False`) vẫn lọt lưới QA tĩnh — trong khi Z3 tìm ra phản ví dụ chính xác theo từng cặp thể lệ–cấu hình.

## 2. Đánh Giá Hai Chiều Bộ Dò Mơ Hồ (`30` Ca Dương / 6 Mẫu + `60` Ca Âm Đã Ghi Đủ Điều Kiện)
- **Recall trên 30 ca mơ hồ (`AMBIGUOUS`):** **`100.00%`** (`30/30` ca).
- **Precision trên tổng `90` ca âm + dương:** **`100.00%`**.
- **Tỷ lệ báo động giả trên 60 ca đã ghi đủ điều kiện (`FPR`):** **`0.00%`** (`0/60` ca).
- **Thời gian xử lý trung bình (Grammar + Z3 + Oracle):** **`66.88 ms / chiến dịch`**.
