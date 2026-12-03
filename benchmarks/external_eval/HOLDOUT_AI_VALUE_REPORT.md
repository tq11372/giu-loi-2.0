# Báo Cáo Đánh Giá Giá Trị Tăng Thêm Của AI (P1-5 — Ca Đồ Ăn & Tập Holdout 20 Ca)

> **Khai báo trung thực về tính độc lập:** Bộ `holdout_ai_value_20.jsonl` (`20` ca) là **tập đánh giá nội bộ tách biệt** được thiết kế và **chốt nhãn trước lần chạy đầu tiên** (không dùng bất kỳ ca nào trong tập này để sửa compiler; giữ nguyên kết quả lượt chạy đầu tiên). Tập này **không gọi là đánh giá độc lập bởi QA doanh nghiệp** vì chưa có nhân sự QA/Pháp chế ngoài đội tham gia gán nhãn song song.

- **Ngày chạy (UTC):** `2026-12-02T13:09–13:11` (GMT+7: `02/12/2026 ~20:10`)
- **Dấu vân tay đầu vào (chốt trước lần chạy đầu):** `input_sha256 = 265572a5082c369b9c2a334a73bf3f223be80305553457c1a4186f7e865db367` (`K = 4`)
- **Phân tầng mẫu (`N = 20`):** `5` ca cấu hình sạch (`CLEAN_EQUIV`: H01–H05) · `4` ca phi nghiệp vụ không cam kết chi trả (`NON_PROMO`: H06–H09) · `5` ca mơ hồ đổi tiền (`AMBIGUOUS`: H10–H14) · `6` ca cấu hình lệch tiền (`BUGGY`: H15–H20, trong đó `H15` là đúng câu đồ ăn 187.000đ).
- **Tệp dữ liệu & log đối chứng:** [holdout_ai_value_20.jsonl](holdout_ai_value_20.jsonl) · [holdout_grammar_20261202.json](holdout_grammar_20261202.json) · [holdout_live_20261202.json](holdout_live_20261202.json) · [run_holdout_eval.py](run_holdout_eval.py)

---

## 1. Tái Hiện Trực Tiếp Câu Đồ Ăn 187.000đ (`H15`) — Grammar vs Live AI

**Câu đầu vào nguyên văn:**
> *"Mỗi khách chỉ được hoàn một lần. Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."*

| Hạng mục đo | Kỳ vọng đúng | Bộ quy tắc (Grammar) | AI trực tiếp (`gemini-3.1-flash-lite`) | Đoạn nguồn trích dẫn (`field_grounding`) |
|---|---|---|---|---|
| **Danh mục (`allowed_categories`)** | `["FNB"]` | Sai — giữ cả 8 danh mục | **Đúng — `["FNB"]`** | `"Hóa đơn đồ ăn từ 187.000 đồng..."` |
| **Ngưỡng & Cơ sở (`min_amount` / `threshold_basis`)** | `187.000đ` / `NET_EXCL_SHIPPING` | Đúng (`187.000đ` / `NET_EXCL_SHIPPING`) | **Đúng (`187.000đ` / `NET_EXCL_SHIPPING`)** | `"từ 187.000 đồng sau khi trừ mã của quán"` |
| **Phần trăm (`rate_bps`)** | `13%` (`1300 bps`) | Đúng (`1300`) | **Đúng (`1300`)** | `"được hoàn 13%"` |
| **Trần/đơn (`per_tx_cap`)** | `24.000đ` | Đúng (`24.000đ`) | **Đúng (`24.000đ`)** | `"tối đa 24.000 đồng"` |
| **Số lượt (`max_uses_campaign`)** | `1` lượt/khách | Đúng (`1`) | **Đúng (`1`)** | `"Mỗi khách chỉ được hoàn một lần"` |
| **Phần ngoài phạm vi (`unmodeled`)** | Có (`37 khách đầu tiên mỗi tối`) | Đúng (gắn màu cam) | **Đúng (gắn màu cam)** | `"Chỉ áp dụng cho 37 khách đầu tiên mỗi tối"` |
| **Câu hỏi mơ hồ dư** | `0` (vì đã ghi rõ "sau khi trừ mã của quán" và `13% × 187k = 24.310 > 24k`) | **0 câu hỏi dư** | **0 câu hỏi dư** | Z3 chứng minh làm tròn không đổi tiền thưởng |
| **Độ trễ / Token** | — | `0,7 ms` (compile) · `27,8 ms` (Z3) | `7.216,5 ms` (provider) · `79,5 ms` (Z3) · `6.359` tokens | `1` lần gọi API, `0` retry |

**Kết luận ca đồ ăn:** AI mang lại giá trị tăng thêm trực tiếp ở việc thu hẹp chính xác danh mục tự nhiên `"đồ ăn"` → `FNB` (đạt **8/8 trường** so với **7/8** của Grammar), trong khi tầng phân tích ngữ nghĩa & Z3 giúp tránh hoàn toàn các câu hỏi dư về cơ sở ngưỡng và quy tắc làm tròn. Với các câu mơ hồ có 2 cách hiểu làm đổi tiền (như `H10` đơn đầu tiên, `H11` cơ sở trừ mã, `H12` làm tròn 11%), giao diện hiển thị cả 2 mức tiền minh họa (Cách A / Cách B) để người duyệt chốt.

---

## 2. So Sánh Grammar vs Live AI Trên Tập Holdout 20 Ca (Lượt Chạy Đầu Không Chỉnh Sửa)

### 2.1. Độ đúng từng trường trích xuất (Per-Field Accuracy)

| Trường PromoIR | Mẫu số | Grammar (tất định) | Live AI (`3.5/3.1-flash-lite` + 1 fallback) | Chênh lệch AI vs Grammar |
|---|---:|---:|---:|---:|
| **`allowed_categories` (Danh mục tự nhiên)** | 9 | `4/9` (`44,44%`) | **`8/9` (`88,89%`)** | **+44,45 điểm %** |
| `has_grounded_payout` (Phân biệt có cam kết chi trả) | 20 | `19/20` (`95,00%`) | `19/20` (`95,00%`) | `0,00` |
| `reward_type` (Loại thưởng) | 16 | `15/16` (`93,75%`) | `15/16` (`93,75%`) | `0,00` |
| `fixed_amount` (Số tiền cố định) | 10 | `10/10` (`100,00%`) | `10/10` (`100,00%`) | `0,00` |
| `rate_bps` (Tỷ lệ %) | 6 | `5/6` (`83,33%`) | `5/6` (`83,33%`) | `0,00` |
| `per_tx_cap` (Trần/giao dịch) | 6 | `4/6` (`66,67%`) | `4/6` (`66,67%`) | `0,00` (AI bị 1 fallback ở H16) |
| `min_amount` (Ngưỡng đơn tối thiểu) | 16 | `16/16` (`100,00%`) | `16/16` (`100,00%`) | `0,00` |
| `threshold_basis` (Cơ sở tính ngưỡng) | 11 | `11/11` (`100,00%`) | `11/11` (`100,00%`) | `0,00` |
| `max_uses_campaign` (Giới hạn số lượt) | 14 | `14/14` (`100,00%`) | `14/14` (`100,00%`) | `0,00` |

### 2.2. Chất lượng câu hỏi, cảnh báo, chặn nhầm & độ trễ

| Chỉ tiêu | Grammar (`N = 20`) | Live AI (`N = 20`) |
|---|---:|---:|
| **Phân tách nguồn xử lý** | `20` grammar trực tiếp (`0` cache, `0` fallback) | **`19` phản hồi provider thật**, `0` cache, **`1` fallback quy tắc** (`H16`) |
| **Tỷ lệ lỗi runtime (`ERROR`)** | `0/20` (`0,0%`) | `0/20` (`0,0%`) |
| **Câu hỏi mơ hồ thực sự cần thiết (Recall)** | `3/5` (`60,0%`) | `3/5` (`60,0%`) |
| **Câu hỏi mơ hồ dư (trên ca rõ nghĩa)** | `3/15` (`20,0%`) | `3/15` (`20,0%`) |
| **Bắt đúng điều khoản ngoài mô hình** | `5/6` (`83,3%`) | **`6/6` (`100,0%`)** |
| **Cảnh báo ngoài mô hình dư** | `2/14` (`14,3%`) | `3/14` (`21,4%`) |
| **Chặn nhầm trên đầu vào phi nghiệp vụ (`NON_PROMO`)** | **`0/4` (`0,0%`)** | **`0/4` (`0,0%`)** |
| **Chặn nhầm trên cấu hình sạch (`CLEAN_EQUIV`)** | `2/5` (`40,0%`) | `2/5` (`40,0%`) |
| **Chặn đúng cấu hình lệch tiền (`BUGGY`)** | **`6/6` (`100,0%`)** | **`6/6` (`100,0%`)** |
| **Tỷ lệ chuyển người duyệt (`REVIEW_REQUIRED`)** | `9/20` (`45,0%`) | `10/20` (`50,0%`) |
| **Độ trễ provider P50 / P95 (`ms`)** | — | **`2.097,58 / 9.275,81 ms`** (`n = 19` gọi thật) |
| **Độ trễ biên dịch toàn phần P50 / P95 (`ms`)** | `0,7 / 1,3 ms` | `2.094,4 / 7.221,8 ms` |
| **Độ trễ bộ giải Z3 P50 / P95 (`ms`)** | `27,8 / 136,3 ms` | `40,7 / 122,3 ms` |
| **Tổng lời gọi API & Token** | `0` gọi · `0` token | **`22` lượt gọi** · **`121.551` tokens** (`111.929` prompt + `9.622` completion; TB `~6.078` tokens/ca) |

---

## 3. Phân Tích Trung Thực Các Điểm Còn Hạn Chế Trên Holdout

1. **Cách diễn đạt `"nhận lại 15%, trần 25.000đ"` (`H01`):** Do cụm động từ `"nhận lại"` chưa nằm trong tập động từ thưởng cơ sở, cả Grammar và kiểm soát grounding đều phân loại bảo thủ thành `INSUFFICIENT_POLICY_COMMITMENT` (`REVIEW_REQUIRED` — không chặn nhầm, nhưng bỏ lỡ tự động `PASS`).
2. **Hai ca chặn nhầm trên cấu hình sạch (`H02`, `H04`):**
   - Ở `H02` (tiếng Việt không dấu `"di sieu thi thanh toan vi momo ..."`), AI đọc đúng 100% các trường được chấm (`SUPERMARKET`, `250.000đ`, `20.000đ`, `1 lượt`), nhưng lệch ở thuộc tính phụ `allowed_payment_sources` / `AMB_THRESHOLD_BASIS_DISCOUNT` do cách viết không dấu `"sau khi tru ma giam gia"`.
   - Ở `H04` (`"Đơn mua sắm dưới 120.000đ được hoàn 0đ."`), từ `"mua sắm"` chen giữa `"Đơn"` và `"dưới"` khiến bộ trích phạm vi `< 120k` không kích hoạt, dẫn tới so sánh trên miền tổng quát thay vì miền `< 120k`.
3. **Fallback 1/20 (`H16`):** Do giới hạn tần suất (RPM) ở gói API miễn phí khi chạy liên tiếp 20 ca sau lượt 25 ca; hệ thống tự động chuyển sang dự phòng và ghi rõ `compilation_degraded=true`, không sập dịch vụ.
4. **Hạn chế cỡ mẫu (`N = 20`):** Phù hợp để định lượng tương phản Grammar vs AI trên câu mới không nằm trong tập sửa lỗi, nhưng chưa đủ thay thế thí điểm thực tế trên dữ liệu staging do QA doanh nghiệp tự gán nhãn.
