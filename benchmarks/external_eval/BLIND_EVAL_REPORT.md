# Đánh giá 25 đoạn thể lệ khuyến mãi công khai

## Lượt kiểm tra lại ngày 02/12/2026 (sau sửa tách phạm vi VN23 & lọc đầu vào thiếu cam kết)

Lượt chạy ngày **02/12/2026** (UTC `2026-12-02T12:54` – `13:11`) giữ nguyên **100% nhãn và dữ liệu gốc** (`input_sha256: f2e0f5d97489635e5e3efac7e30af685e19e20c6fbf09c8e343a3a7bad4d0c90`, `K = 4`) và lưu log mới riêng, giữ nguyên toàn bộ các log lịch sử ngày 30/11 và 01/12/2026.

- **Khắc phục VN23 (`per_tx_cap: 50.000đ → 500.000đ`):** Ở phiên bản trước, bộ lọc ưu tiên mềm ép `category == ECOMMERCE` và `gross_amount <= 300.000đ` khiến Z3 chọn hóa đơn TMĐT 300k thay vì hóa đơn siêu thị >500k. Sau khi bổ sung ưu tiên giao phạm vi chung (tổng quát cho mọi danh mục/nguồn tiền/phân khúc, không hardcode VN23), **cả hai luồng Grammar và Live Gemini đều tái hiện đúng lỗi trần VN23 (`witness_replays_mutation: true`)**; kiểm thử đối chứng `400.000đ → 40.000đ/40.000đ` và `600.000đ → 50.000đ/60.000đ` đạt trong `backend/tests/test_p0_acceptance_and_grounding.py`.

| Luồng (02/12/2026, K = 4) | Nguồn thực tế | Phát hiện lệch (`COUNTEREXAMPLE`) | Hóa đơn khớp đúng lỗi gài | Ca bỏ ngỏ (`INSUFFICIENT`) | Bắt ngoài mô hình | Cờ ngoài mô hình ca đối chứng | Câu hỏi ca mơ hồ |
|---|---|---:|---:|---:|---:|---:|---:|
| **Grammar (mới 02/12)** | 25/25 `deterministic-vi-grammar` | **25/25** | **25/25** (gồm VN23) | **0/25** | 20/20 | 0/5 | 20/23 |
| **Live AI (mới 02/12)** | 10 `gemini-3.5-flash-lite` + 15 `gemini-3.1-flash-lite` (`0` fallback) | **23/25** | **23/25** (gồm VN23) | **2/25** (VN04, VN19) | 20/20 | 3/5 | 19/23 |

- **Đo độ trễ & token lượt Live AI 02/12/2026 (`25/25` gọi provider thật, `0` fallback):**
  - Tổng lời gọi provider: **`27` lượt** (trung bình `1,08` lượt/ca) · Tổng token: **`158.714` tokens** (`147.232` prompt + `11.482` completion; trung bình `~6.349` tokens/ca).
  - Độ trễ provider P50 / P95 (`n = 25`): **`2.830,83 / 5.902,45 ms`** · Toàn biên dịch P50 / P95: **`3.104,7 / 5.907,4 ms`** · Bộ giải Z3 P50 / P95: **`36,8 / 104,6 ms`**.
  - Riêng **VN23** trên Live AI: chạy `gemini:gemini-3.5-flash-lite` (`1.999,21 ms`, `6.495` tokens, `0` retry, `verify_ms = 78,7 ms`), `witness_replays_mutation = true`.
  - Hai ca **VN04** và **VN19** ở lượt Live AI 02/12 chuyển sang trạng thái bảo thủ `INSUFFICIENT_POLICY_COMMITMENT` (`REVIEW_REQUIRED`) do model gắn toàn bộ mệnh đề vào `UNMODELED` kèm `has_explicit_payout_commitment=false`; không có báo lệch sai hay bỏ lọt `PASS` sai.
- **Lưu ý mẫu số tỷ lệ chặn nhầm:** Tập 25 này có `5` ca đối chứng cho nhãn **ngoài mô hình**, nhưng cả `25/25` cấu hình đều có lỗi gài sẵn nên **không dùng để đo tỷ lệ chặn nhầm trên cấu hình sạch**. Tỷ lệ chặn nhầm trên cấu hình sạch và đầu vào phi nghiệp vụ được đo riêng trên tập holdout mới [HOLDOUT_AI_VALUE_REPORT.md](HOLDOUT_AI_VALUE_REPORT.md).
- **Log mới ngày 02/12/2026 (lưu tách biệt với log lịch sử):** [Log Grammar 02/12](grammar_20261202.json) · [Log Live AI 02/12](live_20261202.json)

## Kiểm tra lại ngày 01/12/2026 (lịch sử)

Lượt cuối ngày **01/12/2026** dùng cùng 25 đoạn và K=4, sau khi bổ sung số tiền viết liền, điều kiện ngoài phạm vi viết không dấu và cửa sổ trượt đảo thứ tự. Hai log có cùng dấu vân tay nguồn. Cả hai luồng tái hiện đúng **25/25** sai lệch cài sẵn.

| Luồng | Bắt đúng ngoài mô hình | Cờ ngoài mô hình ở ca đối chứng | Có câu hỏi ở ca mơ hồ | Phản ví dụ khớp lỗi |
|---|---:|---:|---:|---:|
| Grammar | 20/20 | 0/5 | 19/23 | 25/25 |
| Yêu cầu AI, gồm fallback | 20/20 | 4/5 | 20/23 | 25/25 |

Có **14** phản hồi Gemini 3.5 Flash-Lite, **10** phản hồi Gemini 3.1 Flash-Lite và **1** lượt dự phòng quy tắc (VN19). Trên **24** phản hồi AI, thời gian provider P50/P95 là **2.693,14 / 6.156,94 ms**. Toàn phần biên dịch nhánh yêu cầu AI gồm 25 ca đo **2.888,60 / 6.174,60 ms**. Thời gian bộ giải riêng sau nhánh này là **70,70 / 179,00 ms**. Thời gian bộ giải ở nhánh Grammar là **106,50 / 224,10 ms**. Các log ghi tên model và lý do dự phòng từng ca. [Log Grammar cuối](grammar_pre_push_20261201.json) · [Log Live cuối](live_pre_push_20261201.json)

## Lượt đo đầu ngày 01/12/2026

Ngày chạy **01/12/2026**, theo giờ Việt Nam. Trên cùng 25 đoạn thể lệ, cả hai luồng đều tìm được **25/25** chênh lệch và trả phản ví dụ làm đổi đúng trường cấu hình được cài sai. Grammar gắn cờ đúng **20/20** đoạn ngoài phạm vi và **0/5** đoạn đối chứng. Luồng AI cũng gắn **20/20**, nhưng gắn thêm **4/5** đoạn đối chứng. Ở trục mơ hồ, Grammar đặt câu hỏi trong **19/23** ca và AI trong **21/23** ca. Cả **25/25** lượt AI nhận phản hồi thực từ Gemini 3.5 Flash-Lite.

## Mẫu, nhãn và giới hạn

- Các đoạn diễn đạt lại từ **25 URL khác nhau** của bên công bố hoặc đồng tổ chức, gồm MoMo, Zalopay, Grab, VNPAY, ShopeeFood/ShopeePay, Agribank và Techcombank. Kiểm tra lại cả 25 liên kết nguồn ngày 01/12/2026. Một số chương trình đã kết thúc. Tập kiểm tra một quyền lợi hoặc một đoạn của chương trình và dùng dữ liệu đã bỏ thông tin nhận diện cá nhân.
- Một tác nhân thẩm định đọc nguồn, gán nhãn và tạo một lỗi cấu hình số học mỗi ca trước khi xem kết quả lần đầu. Bộ dữ liệu được lập độc lập với `generate_bench200.py`, không sàng lọc bằng `detect_ambiguities`. Bên công bố chương trình không cung cấp cấu hình nội bộ. Chưa có gán nhãn song song từ QA/Legal để đo độ đồng thuận. Bộ này đã được chạy trước và dùng để kiểm tra lại sau thay đổi compiler. Các kết quả dưới đây đo hồi quy trên tập đã biết.
- **Ngoài mô hình** khi quyền lợi cần dữ kiện ngoài PromoIR như hạn mức theo cửa hàng/tháng, tin nhắn chọn người nhận hoặc thời hạn phiếu tiếp theo. Nhãn gồm 20 dương và 5 âm. Các phiếu đã cấp ở VN02, VN04, VN08 và VN11 chỉ xét quyền lợi trong đoạn.
- **Mơ hồ** khi hai cách đọc có thể đổi số tiền. Nhãn gồm 23 dương và 2 âm. Chỉ số đo hệ thống đặt ít nhất một câu hỏi. Độ đúng của câu hỏi so với nhãn chưa được chấm riêng. Tên mẫu câu hỏi có trong log từng ca.
- **Lỗi cấu hình** là phép đổi một trường cụ thể trên cấu hình kiểm thử. **Phản ví dụ khớp lỗi** khi chạy Python trên chính lịch sử do bộ giải trả về và hai cấu hình chỉ khác trường được cài sai, rồi nhận hai tổng tiền khác nhau. Toàn bộ **25/25** cấu hình có lỗi gài sẵn. Không có đối chứng cấu hình sạch để ước lượng tỷ lệ báo lệch giả của bộ giải.

SHA-256 đầu vào là `f2e0f5d97489635e5e3efac7e30af685e19e20c6fbf09c8e343a3a7bad4d0c90`. [Dữ liệu, đoạn diễn đạt lại và ghi chú nhãn](blind_eval_25.jsonl)

### Kết quả lượt đầu

| Luồng | Chỉ số | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Grammar | Ngoài mô hình | 20 | 0 | 0 | 5 | 100% | 100% | 100% |
| Grammar | Mơ hồ | 19 | 0 | 4 | 2 | 100% | 82,61% | 90,48% |
| Grammar | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |
| AI yêu cầu | Ngoài mô hình | 20 | 4 | 0 | 1 | 83,33% | 100% | 90,91% |
| AI yêu cầu | Mơ hồ | 21 | 0 | 2 | 2 | 100% | 91,30% | 95,45% |
| AI yêu cầu | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |

| Luồng | Nguồn thực tế | Provider P50 / P95 (ms) | Toàn biên dịch P50 / P95 (ms) | Kiểm tra IR P50 / P95 (ms) | Witness khớp lỗi |
|---|---|---:|---:|---:|---:|---:|
| Grammar | Quy tắc tiếng Việt, 25/25 | — | 0,60 / 1,90 | 103,70 / 206,70 | 25/25 |
| AI yêu cầu | Gemini 3.5 Flash-Lite, 25/25 | 2363,27 / 3123,38 | 2367,10 / 3127,50 | 78,10 / 186,30 | 25/25 |

Hai lượt dùng cùng dữ liệu, cùng fingerprint nguồn ghi trong log và `K=4`. Nhánh Live ưu tiên Gemini 3.5 Flash-Lite, dự phòng Gemini 3.1 Flash-Lite. Lượt này không gặp mã lỗi provider và chưa dùng model dự phòng hay Groq. Thời gian provider đo lời gọi phản hồi, còn thời gian biên dịch gồm cả chuẩn hóa và xác thực. Thời gian kiểm tra IR đo riêng bộ giải. P95 là phần tử hạng 24 trong 25. Hai lượt dùng danh sách model chỉ định. Thay đổi mặc định provider và Shopper sau thời điểm đo nằm ngoài hai lượt này. [Log Grammar](grammar_20261201.json) · [Log Live](live_20261201.json)

### Các trường hợp cần đọc lại

- **VN02, VN04, VN11, VN22** có cờ ngoài mô hình từ AI khi nhãn đối chứng là âm. Bộ đo coi cả bốn là báo dư. Cần xem lại cách chia phạm vi đoạn và nhãn ngoài mô hình cho người duyệt.
- **VN07, VN19, VN22, VN24** có nhãn mơ hồ nhưng Grammar không hỏi. AI không hỏi ở **VN21** và **VN22**. Với VN22, cả hai vẫn tìm được phản ví dụ đúng trường tiền bậc thứ ba.
- Cờ ngoài mô hình và câu hỏi là tín hiệu của tầng đọc thể lệ. Mẫu này chưa ước tính được tỷ lệ `PASS` sai của cổng với cấu hình production.

## Kết quả từng ca của lượt đầu

Hai cột kết quả lần lượt ghi **cờ ngoài mô hình / có câu hỏi / witness khớp lỗi**. Ký hiệu `—` biểu thị không có. Cột nhãn theo thứ tự **ngoài mô hình / mơ hồ**.

| Ca và nguồn | Trường cài sai | Nhãn | Grammar | AI | Model thực |
|---|---|---|---|---|---|
| VN01 [Zalopay · KiotViet](https://zalopay.vn/zalopay-kiot-viet-cung-doanh-nghiep-viet-toi-uu-thanh-toan-but-pha-doanh-thu-6788) | `eligibility.min_amount` 150.000 → 155.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN02 [Zalopay · Medpro](https://zalopay.vn/dat-lich-kham-medpro-qua-zalopay-khong-lo-cho-doi-6626) | `reward.fixed_amount` 10.000 → 5.000 | — / Có | — / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN03 [Zalopay · Trả góp](https://zalopay.vn/giam-ngay-45000d-khi-mua-sam-thanh-toan-bang-tra-gop-tren-zalopay-6830) | `eligibility.min_amount` 90.000 → 900.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN04 [Zalopay · Vé máy bay](https://zalopay.vn/dat-ve-may-bay) | `reward.fixed_amount` 100.000 → 10.000 | — / Có | — / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN05 [Zalopay · Ticketbox ra mắt](https://zalopay.vn/zalopay-chinh-thuc-tro-thanh-doi-tac-thanh-toan-tren-ticketbox-6620) | `reward.fixed_amount` 40.000 → 4.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN06 [Zalopay · Tài khoản chứng khoán](https://zalopay.vn/gap-doi-loi-ich-cho-khach-hang-cua-tai-khoan-chung-khoan-tren-zalopay-6137) | `reward.per_tx_cap` 5.000 → 15.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN07 [Zalopay · Ticketbox hè](https://zalopay.vn/chao-he-cung-ticketbox-va-zalopay-voi-uu-dai-hap-dan-7205) | `eligibility.min_amount` 500.000 → 50.000 | Có / Có | Có / — / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN08 [MoMo · CHAOMUNG](https://www.momo.vn/tin-tuc/khuyen-mai/giam-30000d-ve-xem-phim-cho-khach-hang-moi-momo-9121) | `reward.fixed_amount` 30.000 → 3.000 | — / — | — / — / Có | — / — / Có | `gemini-3.5-flash-lite` |
| VN09 [MoMo · HAPPYDAY](https://www.momo.vn/tin-tuc/khuyen-mai/nhap-ma-happyday-moi-thu-3-4-5-sieu-hoi-hoan-tien-8615) | `reward.fixed_amount` 5.000 → 10.000 | Có / — | Có / — / Có | Có / — / Có | `gemini-3.5-flash-lite` |
| VN10 [MoMo · Cưỡi Ngựa Xem Deal](https://www.momo.vn/tin-tuc/khuyen-mai/cuoi-ngua-xem-deal-sam-tet-du-day-voi-voucher-doc-8339) | `reward.rate_bps` 1.000 → 100 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN11 [MoMo · UYTIN](https://www.momo.vn/tin-tuc/khuyen-mai/tai-momo-nhap-ma-uytin-co-lien-bo-qua-15-trieu-8562) | `reward.per_tx_cap` 30.000 → 3.000 | — / Có | — / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN12 [ShopeeFood · ShopeePay bác tài](https://driver.shopeefood.vn/tin-tuc/tiep-suc-bac-tai-giai-nhiet-mua-he/) | `reward.per_tx_cap` 25.000 → 250.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN13 [Agribank · ShopeePay](https://www.agribank.com.vn/wcm/connect/04862dd7-1af0-4e54-821f-266226d663d7/the%CC%82%CC%89%2Ble%CC%A3%CC%82%2Bch%2Btri%CC%80nh%2Bkmai%2Bshopeepay.pdf?CVID=o52gLT8&MOD=AJPERES) | `reward.rate_bps` 5.000 → 500 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN14 [Grab · VietinBank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-vietinbank/) | `eligibility.min_amount` 100.000 → 100.001 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN15 [Grab · SeABank](https://www.grab.com/vn/blog/uu-dai-the-seabank/) | `reward.fixed_amount` 30.000 → 20.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN16 [Grab · TPBank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-tpbank/) | `eligibility.min_amount` 100.000 → 150.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN17 [Grab · Sacombank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-sacombank-2/) | `reward.fixed_amount` 30.000 → 3.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN18 [Grab · MB](https://www.grab.com/vn/blog/uu-dai-the-mb-bank/) | `eligibility.min_amount` 30.000 → 300.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN19 [Grab · Techcombank Mastercard](https://www.grab.com/vn/blog/uu-dai-chu-the-techcombank-mastercard/) | `reward.fixed_amount` 30.000 → 12.000 | Có / Có | Có / — / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN20 [Grab · Visa](https://www.grab.com/vn/blog/uu-dai-the-visa/) | `eligibility.min_amount` 40.000 → 400.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN21 [VNPAY · AEON](https://vnpay.vn/mua-aeon-mall-nhan-uu-dai-100k-vnpay-qr-0tj8ekaw5gd) | `reward.tiers.1.fixed_amount` 30.000 → 3.000 | Có / Có | Có / Có / Có | Có / — / Có | `gemini-3.5-flash-lite` |
| VN22 [VNPAY · Nhà hàng](https://vnpay.vn/uu-dai-8-nha-hang-khi-quet-vnpay-qr-08zkvim4hmi) | `reward.tiers.2.fixed_amount` 50.000 → 5.000 | — / Có | — / — / Có | Có / — / Có | `gemini-3.5-flash-lite` |
| VN23 [VNPAY · Săn Deal như ý](https://vnpay.vn/san-deal-nhu-y-cung-di-sieu-thi-cp0rl00uktb) | `reward.per_tx_cap` 50.000 → 500.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN24 [VNPAY · QR10](https://vnpay.vn/giam-ngay-10-tren-moi-hoa-don-khi-thanh-toan-bang-qr-pay-b6d5pwqp7xn) | `reward.rate_bps` 1.000 → 10.000 | Có / Có | Có / — / Có | Có / Có / Có | `gemini-3.5-flash-lite` |
| VN25 [Techcombank · Lotte Cinema](https://techcombank.com/thong-tin/thong-bao/uu-dai-khi-mo-moi-tai-khoan-thanh-toan-techcombank-tai-rap-chieu-phim-lotte-va-thanh-toan-qua-vnpay-qr) | `eligibility.min_amount` 300.000 → 3.000.000 | Có / Có | Có / Có / Có | Có / Có / Có | `gemini-3.5-flash-lite` |

## Tái lập

Chạy từ thư mục gốc. Khóa AI lấy từ biến môi trường hoặc `.env` cục bộ. Log chỉ lưu dữ liệu phép đo, loại lỗi và tên provider.

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:GEMINI_MODELS = 'gemini-3.5-flash-lite,gemini-3.1-flash-lite'
& .\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --output grammar-run.json
& .\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --prefer-llm --gemini-model $env:GEMINI_MODELS --output live-run.json
```

Các lần chạy lịch sử ngày 30/11/2026 vẫn có log. Ở lượt ưu tiên Gemini 2.5, **1/25** ca nhận phản hồi AI và **24/25** chạy fallback. Lượt riêng dùng 3.5 Flash-Lite trước đây nhận **16/25**, sau đó thử lại chín ca trên 3.1 Flash-Lite. Dùng từng log theo đúng fingerprint và tỷ lệ fallback của lượt đó. [Grammar lịch sử](grammar_release_results.json) · [Chuỗi 2.5 lịch sử](live_release_results.json) · [3.5 Flash-Lite lịch sử](live_results.json) · [3.1 Flash-Lite chạy lại](live_retry_results.json) · [Runner](run_blind_eval.py)
