# Hồ Sơ Vận Hành, Chi Phí AI & Mẫu Bàn Giao Thử Nghiệm Staging QA (P1-6)

> **Tình trạng kiểm chứng ngoài đội:** Chưa có ủy quyền truy cập môi trường staging doanh nghiệp và chưa làm việc trực tiếp với nhân sự QA ngoài đội. Tài liệu này cung cấp đủ cấu hình phân tách chế độ Demo/Doanh nghiệp, số đo thực tế từ lượt gọi AI ngày `02/12/2026`, công thức ước tính chi phí rõ giả định và mẫu bàn giao sẵn để QA chạy kiểm chứng trên staging khi được cấp quyền.

---

## 1. Phân Tách Chế Độ Demo Công Khai vs Chế Độ Doanh Nghiệp (Enterprise)

| Hạng mục | Chế độ Demo cuộc thi (mặc định dễ vào) | Chế độ Doanh nghiệp (Enterprise Staging / Prod) | Kiểm thử phòng vệ cục bộ |
|---|---|---|---|
| **Xác thực (`auth_enforced`)** | `false` — vào thẳng Studio bằng dữ liệu giả lập (`15` kịch bản mẫu) | `true` khi đặt `GIU_LOI_API_KEY` và/hoặc `GIU_LOI_JWT_SECRET` (HS256 RBAC) | Đã kiểm chứng (`test_p1_enterprise_and_ops.py`: 401/403) |
| **Phân quyền (RBAC)** | Mở cho trải nghiệm demo | `VIEWER` (chỉ đọc), `MARKETING` (đọc & đối chiếu), `OPS_QA` / `APPROVER` / `ADMIN` (chấm cổng CI, khóa hồi quy); `reviewer_id` khóa theo JWT không cho giả mạo | Đã kiểm chứng (`test_p1_enterprise_and_ops.py`, `test_adversarial_v2_hardening.py`) |
| **Cô lập dữ liệu đa phòng ban (`tenant_id`)** | `default` | Tách biệt hoàn toàn `runs`, `regression_tests`, `ci_gate_audits` và khóa cache theo `tenant_id` (truy cập chéo trả `404`) | Đã kiểm chứng (`tenant-alpha` vs `tenant-beta`) |
| **Lưu trữ bền vững & trạng thái chia sẻ** | SQLite / Postgres cho bản ghi + `state_backend=memory` (bản Render free) | PostgreSQL (`DATABASE_URL`) cho biên bản/hồi quy/audit + Valkey/Redis (`REDIS_URL`) cho rate limit, quota ngày, circuit breaker & cache đa worker | Đã kiểm chứng E2E trong Docker Compose (`03/12/2026`): `PostgreSQL 16.16` bền vững qua restart container + `Valkey 8.1.12` (`BSD-3-Clause`, ghi khóa `giuloi:rl:*` & `giuloi:verify:*`, `state_backend=redis`) |
| **Dữ liệu gửi ra AI ngoài** | Chỉ văn bản/banner người dùng chủ động dán lên khi bấm `Đọc bằng AI` | Khuyến nghị gắn gateway LLM nội bộ / VPC thông qua `OPENAI_BASE_URL` hoặc chạy chế độ `prefer_llm=false` cho dữ liệu nhạy cảm | Có cảnh báo trực tiếp dưới ô nhập liệu Studio |

---

## 2. Số Đo Lời Gọi AI Thực Tế & Công Thức Ước Tính Chi Phí Mỗi Chiến Dịch

### 2.1. Số đo thực nghiệm ngày 02/12/2026 (không cache, gọi live provider)

| Lượt đo thực tế | Số ca (`N`) | Lời gọi provider thật | Fallback | Tổng prompt tokens | Tổng completion tokens | TB tokens / ca | Độ trễ provider P50 / P95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Blind Eval 25** (`live_20261202.json`) | 25 | `27` lượt (`1,08` lượt/ca) | `0/25` | `147.232` | `11.482` | `6.349` tokens | `2.830,83 / 5.902,45 ms` |
| **Holdout 20** (`holdout_live_20261202.json`) | 20 | `22` lượt (`1,10` lượt/ca) | `1/20` | `111.929` | `9.622` | `6.078` tokens | `2.097,58 / 9.275,81 ms` |
| **Gộp hai lượt live** | **45** | **`49` lượt (`1,09` lượt/ca)** | **`1/45`** | **`259.161`** (`5.759`/ca) | **`21.104`** (`469`/ca) | **`6.228` tokens/ca** | — |

### 2.2. Công thức chi phí biên mỗi chiến dịch (tách giả định rõ ràng)

$$\text{Chi phí / chiến dịch} = (1 - r_{\text{cache}}) \times n_{\text{edits}} \times \left(\frac{T_{\text{in}}}{10^6} \cdot P_{\text{in}} + \frac{T_{\text{out}}}{10^6} \cdot P_{\text{out}}\right)$$

- **Thông số đo được thực tế:** $T_{\text{in}} \approx 5.759\text{ tokens}$, $T_{\text{out}} \approx 469\text{ tokens}$ cho một lần biên dịch thể lệ chưa có trong cache (bộ giải Z3 chạy cục bộ tốn `0` token AI).
- **Giả định minh họa (cần cập nhật theo bảng giá hợp đồng thực tế tại thời điểm triển khai):**
  - Với mức giá tham khảo phân khúc Flash-Lite (`$0,10 / 1M input tokens`, `$0,40 / 1M output tokens`, tỷ giá quy đổi tham khảo `25.500 VNĐ/USD`):
    - **1 lần đọc AI mới (không cache):** `0,000576 + 0,000188 = $0,000764 USD` (`≈ 19,5 VNĐ / lần đọc`).
    - **1 chiến dịch qua `n_edits = 3` vòng chỉnh sửa thể lệ** (giả định `r_cache = 0%`): `≈ $0,0023 USD` (`≈ 58,5 VNĐ / chiến dịch`).
    - **Các lần kiểm tra lại cấu hình (giữ nguyên thể lệ):** đánh trúng `PersistentPromoCompiler` DB cache → **`0` lượt gọi AI thêm (`0 VNĐ`)**.
- **Lưu ý:** Chi phí trên **chỉ tính chi phí API token LLM**, chưa bao gồm chi phí hạ tầng máy chủ (compute/PostgreSQL/Valkey) và công rà soát thủ công của nhân sự Ops/QA.

---

## 3. Khai Báo Minh Bạch Các Chỉ Số Tác Động Chưa Đo

Theo nguyên tắc không ước tính hay suy diễn chỉ số kinh doanh khi chưa thí điểm thực tế:

| Chỉ số tác động kinh doanh | Trạng thái hiện tại | Điều kiện để đo sau cuộc thi |
|---|---|---|
| Số tiền thất thoát tránh được / năm (VNĐ) | **Chưa đo** | Cần thí điểm đối chiếu lịch sử sự cố hoặc chạy song song trên staging/production doanh nghiệp |
| Thời gian tiết kiệm cho Ops/QA (phút/chiến dịch) | **Chưa đo** | Cần đo thời gian thực hiện của QA thật trên cùng bộ chiến dịch có và không có công cụ |
| Số người dùng nội bộ & quy mô chiến dịch/tháng | **Chưa đo** | Cần triển khai thí điểm nội bộ theo từng đơn vị kinh doanh (BU) |
| **Khuyến nghị lộ trình triển khai hậu cuộc thi** | **Thí điểm chế độ tư vấn (Shadow / Advisory Mode) trước** | Chạy song song ghi nhận biên bản & tỷ lệ cảnh báo giả trong 2–4 tuần trước khi bật tự động chặn phát hành trên CI/CD |

---

## 4. Mẫu Kịch Bản Tái Lập & Phiếu Ghi Nhận Cho Staging QA (Blank Template)

### 4.1. Kịch bản tái lập chuẩn trên Staging (độc lập với dữ liệu thật)

1. **Ca 1 — Lệch thứ tự đơn (S09):** Thể lệ khóa đơn thanh toán thành công đầu tiên ≥ 200.000đ hoàn 20.000đ; cấu hình mở cho đơn đầu tiên đạt ngưỡng. Kỳ vọng: `COUNTEREXAMPLE_FOUND` (`Đơn #1 50.000đ → Đơn #2 200.000đ`, lệch `+20.000đ`), `BLOCK_RELEASE`; sau khi áp dụng bản vá cấu hình → `EQUIVALENT_WITHIN_K` (`K ≤ 4`) và `PASS`.
2. **Ca 2 — Đầu vào thiếu cam kết chi trả:** Dán *"Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình."* kèm cấu hình mẫu hoàn 20.000đ. Kỳ vọng: `INSUFFICIENT_POLICY_COMMITMENT`, `REVIEW_REQUIRED`, không hiển thị số tiền thiệt hại, không đề xuất vá, không `BLOCK_RELEASE`.
3. **Ca 3 — Hỗn hợp có phần tính được + điều kiện ngoài mô hình (Đồ ăn 187k):** Dán *"Mỗi khách chỉ được hoàn một lần. Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."* Kỳ vọng: AI nhận `FNB`, `187.000đ`, `NET_EXCL_SHIPPING`, `13%`, trần `24.000đ`, `1` lượt, gắn màu cam `"37 khách đầu tiên mỗi tối"`, `0` câu hỏi mơ hồ dư; khớp cấu hình → `REVIEW_REQUIRED` (do điều khoản cam); sai trần (ví dụ `40.000đ`) → `BLOCK_RELEASE` kèm lý do rõ ràng.
4. **Ca 4 — Cấu hình sạch thực tế do QA chọn từ staging (ẩn PII):** Kiểm tra xem công cụ có báo chặn nhầm hay hỏi thừa không.

### 4.2. Phiếu ghi nhận kết quả (dành cho QA Staging điền khi được ủy quyền)

| Mã ca | Mô tả ngắn (đã ẩn PII) | Người thực hiện (QA/Ops) | Ngày giờ chạy | Nguồn biên dịch hiển thị | Thời gian tới hóa đơn đầu tiên (ms) | Quyết định backend (`PASS`/`REVIEW`/`BLOCK`) | QA đánh giá đúng hay sai? | Ghi chú sai khác / đề xuất |
|---|---|---|---|---|---:|---|---|---|
| QA-01 | S09 + Vá cấu hình | `[chưa điền]` | `[YYYY-MM-DD HH:MM]` | `[chưa điền]` | `[ms]` | `[chưa điền]` | `[Đúng / Sai]` | `[chưa điền]` |
| QA-02 | Câu lời chúc không có ưu đãi | `[chưa điền]` | `[YYYY-MM-DD HH:MM]` | `[chưa điền]` | `[ms]` | `[chưa điền]` | `[Đúng / Sai]` | `[chưa điền]` |
| QA-03 | Đồ ăn 187k (AI trực tiếp) | `[chưa điền]` | `[YYYY-MM-DD HH:MM]` | `[chưa điền]` | `[ms]` | `[chưa điền]` | `[Đúng / Sai]` | `[chưa điền]` |
| QA-04 | Chiến dịch thật #1 (cấu hình sạch) | `[chưa điền]` | `[YYYY-MM-DD HH:MM]` | `[chưa điền]` | `[ms]` | `[chưa điền]` | `[Đúng / Sai]` | `[chưa điền]` |
| QA-05 | Chiến dịch thật #2 (có điều kiện ngoài mô hình) | `[chưa điền]` | `[YYYY-MM-DD HH:MM]` | `[chưa điền]` | `[ms]` | `[chưa điền]` | `[Đúng / Sai]` | `[chưa điền]` |

- **Xác nhận quyền riêng tư & bảo mật trên staging:** `[ ] Đã bật auth_enforced=true` · `[ ] Đã kiểm tra cô lập tenant_id` · `[ ] Không gửi PII ra nhà cung cấp AI ngoài` · `[x] Đã thay redis:7-alpine bằng valkey/valkey:8-alpine (BSD-3-Clause) trong docker-compose.yml và kiểm chứng E2E (xác nhận lại dịch vụ Managed Valkey/Redis trên staging)`.
