# Báo Cáo Thực Nghiệm Đối Chứng Trên `GiữLời-Bench 200`

- **Phạm vi & Bản chất bộ dữ liệu (Khai báo minh bạch):** `200` cặp chiến dịch tiếng Việt tổng hợp có kiểm soát (`60` Tương đương · `60` Lỗi thất hứa · `50` Lỗ hổng rò rỉ · `30` Mơ hồ ngữ nghĩa) dùng để kiểm tra hồi quy bộ biên dịch ngữ pháp + bộ giải `Z3` ở phạm vi `K ≤ 3`.
- **Phân tách độ trễ thực tế:** Con số `89.83 ms` đo đường ống **Ngữ pháp tất định + Z3 Optimize + Python Oracle** chạy cục bộ. Khi bật gọi trực tiếp LLM qua mạng (`gemini-2.5-flash`) cho câu tự do ngoài mẫu, độ trễ mạng thực tế từ `~2 – 14 giây` (xem thêm phép thử 5 câu công khai tại `benchmarks/real_world_stress_test.py`).

## 1. Bảng Kết Quả So Sánh Định Lượng (170 Ca Kiểm Chứng Tương Đương & Săn Lỗi Ở `K ≤ 3`)

| Phương pháp kiểm chứng | Precision (%) | Recall — Tỷ lệ bắt lỗi (%) | F1 Score (%) | Báo lỗi giả — FPR (%) | Khớp Python Oracle (%) |
|---|---:|---:|---:|---:|---:|
| **1. Baseline 3 giỏ hàng mẫu đơn lẻ (Happy-Path)** | 100.00% | 3.64% | 7.02% | 0.00% | N/A |
| **2. Heuristic so khớp bề mặt không có Z3** | 50.00% | 18.18% | 26.67% | 33.33% | N/A |
| **3. Giữ Lời 2.0 (Grammar + Z3 Optimize + Python Oracle)** | **100.00%** | **100.00%** | **100.00%** | **0.00%** | **100.00%** |

## 2. Đánh Giá Hai Chiều Bộ Dò Mơ Hồ (`30` Ca Dương + `60` Ca Âm Đã Ghi Đủ Điều Kiện)
- **Recall trên 30 ca mơ hồ (`AMBIGUOUS`):** **`100.00%`** (`30/30` ca).
- **Precision trên tổng `90` ca âm + dương:** **`100.00%`**.
- **Tỷ lệ báo động giả trên 60 ca đã ghi đủ điều kiện (`FPR`):** **`0.00%`** (`0/60` ca).
- **Thời gian xử lý trung bình (Grammar + Z3 + Oracle):** **`89.83 ms / chiến dịch`**.
