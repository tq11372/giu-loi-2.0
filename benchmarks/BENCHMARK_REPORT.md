# Báo Cáo Thực Nghiệm Đối Chứng Trên `GiữLời-Bench 200`

- **Tổng quy mô bộ dữ liệu:** `200` cặp chiến dịch tiếng Việt sạch SHTT 100% (`60` Chuẩn khớp · `60` Lỗi thất hứa · `50` Lỗ hổng trục lợi ngân sách · `30` Câu mơ hồ ngữ nghĩa).
- **Cách đo lường:** Chạy tự động đầu-cuối (End-to-End) trực tiếp từ văn bản tiếng Việt thô `promise_text_vi` đối chiếu với `config_spec`, tái lập 100% bằng lệnh `uv run python ../benchmarks/run_eval.py`.

## Bảng Kết Quả So Sánh Định Lượng (170 Ca Kiểm Chứng Tương Đương & Săn Lỗi)

| Phương pháp kiểm chứng | Precision (%) | Recall — Tỷ lệ bắt trúng lỗi (%) | F1 Score (%) | Báo lỗi giả — FPR (%) | Độ chính xác số học Phản ví dụ (%) |
|---|---:|---:|---:|---:|---:|
| **1. Kiểm thử QA Truyền thống (3 giỏ hàng mẫu Happy-Path)** | 100.00% | 3.64% | 7.02% | 0.00% | N/A (Không sinh được chuỗi nhiều đơn) |
| **2. So khớp Từ khóa / Bề mặt không có Z3 (Surface Baseline)** | 50.00% | 18.18% | 26.67% | 33.33% | N/A (Đoán số, không chứng minh) |
| **3. Giữ Lời 2.0 (Compiler + Z3 Optimize + Python Oracle)** | **100.00%** | **100.00%** | **100.00%** | **0.00%** | **100.00%** |

## Chỉ Số Bổ Sung Của Giữ Lời 2.0
- **Tỷ lệ phát hiện đúng câu chữ mơ hồ (trên 30 ca mơ hồ `AMBIGUOUS`):** **`100.00%`** (100% câu hỏi bật ra đều có bằng chứng lệch tiền từ Z3).
- **Thời gian xử lý trung bình đầu-cuối (Biên dịch ngữ pháp + Giải Z3 Optimize + Đối chứng Oracle):** **`64.58 ms / chiến dịch`**.
