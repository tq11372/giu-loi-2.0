# Đối chứng 25 thể lệ khuyến mãi công khai tại Việt Nam

Ngày chạy **30/11/2026**, theo giờ Việt Nam. Grammar cảnh báo được **6/20** đoạn có điều kiện ngoài mô hình. Luồng ưu tiên Gemini 2.5 Flash rồi Gemini 2.5 Flash-Lite cảnh báo được **7/20**. Ở lượt chính chỉ 1/25 văn bản nhận được phản hồi AI và 24/25 chuyển sang grammar. Cả hai nhánh tìm được chênh lệch trên 25/25 và 25/25 cặp. Khi kiểm tra đúng trường số tiền đã cài sai, chỉ **24/25** và **24/25** ca có phản ví dụ tái hiện được lỗi đó.

## Mẫu, nhãn và phạm vi

25 URL khác nhau của đơn vị công bố hoặc đối tác đồng tổ chức, gồm MoMo, Zalopay, Grab, VNPAY, ShopeeFood/ShopeePay, Agribank và Techcombank. Mỗi dòng là một đoạn thể lệ được diễn đạt lại, có thể chỉ trích một quyền lợi trong chương trình; nguồn ở bảng từng ca. Đây là các ví dụ lịch sử phục vụ thẩm định, có cả chương trình hết hạn. Không có số tài khoản, thông tin liên hệ hay lịch sử giao dịch của cá nhân. Bên công bố chương trình không cung cấp cấu hình nội bộ.

Một tác nhân thẩm định đọc nguồn, gán nhãn và tạo riêng một lỗi cấu hình số học cho mỗi đoạn trước khi so với đầu ra. Tác nhân đã biết kiến trúc sản phẩm từ đợt audit trước. Chưa có người của Ops/Legal gán nhãn song song để đo độ đồng thuận. Không dùng bộ sinh Bench 200, không sàng lọc ca bằng detector và không loại ca do trả lời sai hoặc dùng fallback. SHA-256 của tệp đầu vào nguyên bản là `f2e0f5d97489635e5e3efac7e30af685e19e20c6fbf09c8e343a3a7bad4d0c90`. [Dữ liệu và ghi chú của từng nhãn](blind_eval_25.jsonl)

- **Ngoài mô hình** khi cần ít nhất một dữ kiện PromoIR không có, thí dụ hạn mức theo cửa hàng/tháng, tin nhắn chọn người nhận, thời hạn của phiếu tiếp theo. 20 dương, 5 âm. Với phiếu đã cấp và tập giao dịch đã khoanh rõ (VN02, VN04, VN08, VN11), chỉ đánh giá phần quyền lợi trong đoạn.
- **Mơ hồ** khi có ít nhất hai cách hiểu khiến tiền thưởng thay đổi, thường là ngưỡng trước/sau một khoản giảm hoặc quy tắc làm tròn. 23 dương, 2 âm. Runner đo có ít nhất một câu hỏi; một câu hỏi về vấn đề khác vẫn có thể được tính dương. Từng mã câu hỏi có trong log.
- **Lỗi cấu hình** là một phép đổi giá trị cụ thể do người thẩm định cài trên bản chiếu kiểm thử. Các điều kiện ngoài IR không thể lưu vào cấu hình. Trường không nêu dùng mặc định Pydantic, các mã đã nhập và phân khúc chuyên biệt được xét theo phạm vi ghi trong từng dòng. Các khác biệt ngoài trường cài sai cũng có thể làm Z3 tìm ra phản ví dụ.
- **Phản ví dụ khớp lỗi** nếu ít nhất một chứng cứ do verifier trả về, khi chạy lại trong Python giữa cấu hình bị đổi và bản phục hồi riêng trường đó, cho hai tổng tiền khác nhau. Tiêu chí này không xác nhận độ lớn chênh lệch bằng đúng lời diễn giải NL hay giao dịch có thật tại đơn vị công bố. Phép thử riêng với đơn thành công, đối tác hợp lệ, mốc tiền của hai cấu hình và các bậc đã xác nhận 25/25 mutation có thể làm đổi tiền trong miền đã chiếu.

## Các lần chạy

Hai lượt chính (Grammar và chuỗi 2.5) dùng cùng SHA-256 của toàn bộ các module Python engine, llm và schema, được ghi trong hai tệp log. Dữ liệu đầu vào có cùng dấu vân tay trong tất cả các lượt. Các lượt thăm dò 3.x dùng phiên bản trước khi thay đổi compiler; chỉ đọc những kết quả này như phép thử vận hành riêng. Mỗi lần mở một tiến trình compiler mới. Đo thời gian biên dịch và kiểm tra hai IR bằng Z3 ở K=4 riêng rẽ. Câu hỏi mơ hồ được tính ở giữa hai mốc này. Chủ dự án xác nhận dự án Gemini ở Free Tier, đã tắt billing. Script giới hạn danh sách provider theo đối số; đầu vào gửi đi là đoạn diễn đạt lại, để riêng nhãn và cấu hình đột biến trong runner. [Bảng giá Gemini API](https://ai.google.dev/gemini-api/docs/pricing)

1. **Grammar** dùng `prefer_llm=False`. 25 × `deterministic-vi-grammar`. [Log từng ca](grammar_release_results.json)
2. **Chuỗi triển khai được yêu cầu** dùng Gemini 2.5 Flash trước, sau đó 2.5 Flash-Lite, theo cơ chế cooldown của client. Tên engine thật từng ca: 24 × `deterministic-fallback-degraded`, 1 × `gemini:gemini-2.5-flash`. Tổng lỗi provider đã ghi: gemini:gemini-2.5-flash 429 × 24, gemini:gemini-2.5-flash-lite 404 × 24. Log chỉ lưu tên provider và mã HTTP nếu có. Tên model là endpoint đã trả JSON hợp lệ; không xác nhận phiên bản máy chủ nội bộ của Google. [Log chuỗi 2.5](live_release_results.json)
3. **Đối chứng thăm dò trước khi compiler được cập nhật** chạy riêng 3.5 Flash-Lite cho cả 25 ca, thu 16 × `gemini:gemini-3.5-flash-lite`, 9 × `deterministic-vi-fallback`. Chạy lại đúng chín ca fallback trên 3.1 Flash-Lite, thu 9 × `gemini:gemini-3.1-flash-lite`. Cột “Gemini thực sau thử lại” chỉ thay đầu ra fallback bằng lần có model trả lời. Giữ cả hai log với thời điểm, thời gian và kết quả riêng; đây là kết quả hai lượt, không dùng để suy ra tỷ lệ thành công ngay lần đầu. [Log 3.5](live_results.json) · [Log chín lần thử lại 3.1](live_retry_results.json)

4. **Hai lượt thăm dò ban đầu:** Grammar cảnh báo 5/20 đoạn ngoài mô hình. Chuỗi 2.5 ban đầu có 6/25 câu do Flash trả lời và 19/25 dùng grammar, phát hiện 10/20 ngoài mô hình. Số liệu chính trong bảng dùng lượt sau có cùng fingerprint; cả hai log cũ vẫn được giữ lại. [Grammar cũ](grammar_results.json) · [Chuỗi 2.5 cũ](live_2_5_results.json)

## Kết quả theo nhãn

| Luồng | Trục | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Grammar | Ngoài mô hình | 6 | 1 | 14 | 4 | 85,7% | 30% | 44,4% |
| Grammar | Mơ hồ | 18 | 0 | 5 | 2 | 100% | 78,3% | 87,8% |
| Grammar | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |
| Yêu cầu Gemini 2.5 | Ngoài mô hình | 7 | 1 | 13 | 4 | 87,5% | 35% | 50% |
| Yêu cầu Gemini 2.5 | Mơ hồ | 18 | 0 | 5 | 2 | 100% | 78,3% | 87,8% |
| Yêu cầu Gemini 2.5 | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |
| Yêu cầu Gemini 3.5 | Ngoài mô hình | 12 | 0 | 8 | 5 | 100% | 60% | 75% |
| Yêu cầu Gemini 3.5 | Mơ hồ | 19 | 0 | 4 | 2 | 100% | 82,6% | 90,5% |
| Yêu cầu Gemini 3.5 | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |
| Gemini thực sau thử lại 3.x | Ngoài mô hình | 18 | 0 | 2 | 5 | 100% | 90% | 94,7% |
| Gemini thực sau thử lại 3.x | Mơ hồ | 21 | 0 | 2 | 2 | 100% | 91,3% | 95,5% |
| Gemini thực sau thử lại 3.x | Báo lệch IR | 25 | 0 | 0 | 0 | 100% | 100% | 100% |

Toàn bộ 25 cặp đều có lỗi cài. Do đó precision 100% của trục “báo lệch IR” phản ánh thành phần mẫu; tập không có ca cấu hình sạch để ước lượng tỷ lệ báo lỗi giả của Z3. Hai trục ngôn ngữ có đối chứng âm nhưng chỉ với 5 và 2 ca.

| Luồng | Biên dịch P50 (ms) | P95 (ms) | Kiểm tra IR P50 (ms) | P95 (ms) | Phản ví dụ khớp lỗi |
|---|---:|---:|---:|---:|---:|
| Grammar | 0,4 | 0,9 | 69,3 | 134,6 | 24/25 |
| Yêu cầu Gemini 2.5 | 1110,9 | 5511 | 74,4 | 115,1 | 24/25 |
| Yêu cầu Gemini 3.5 | 2060,6 | 2419,9 | 62,8 | 130,9 | 23/25 |
| Gemini thực sau thử lại 3.x | 2316 | 3213,1 | 66,6 | 157,7 | 24/25 |

P95 lấy phần tử hạng 24 trên 25. Với hàng hai lượt Gemini 3.x, thời gian chỉ tính lượt thực sự có câu trả lời. Người dùng chờ tuần tự sẽ chịu thêm thời gian lượt fallback.

## Nơi hệ thống cần người duyệt

- Ở lượt chính, cả hai nhánh yêu cầu xem lại ngoài mô hình cho VN11. Nhãn trước khi chạy xét một phiếu data đã cấp và ghi ca âm. Đây là ca báo giả theo quy ước gán nhãn.

- Trong luồng 2.5 các ca dự kiến ngoài mô hình bị bỏ sót: VN01, VN03, VN05, VN06, VN12, VN14, VN15, VN16, VN18, VN19, VN20, VN23, VN25. Với luồng 3.x đã có phản hồi thực cho đủ 25, còn VN03, VN19; gồm việc nhận biết lần đầu sử dụng một sản phẩm trả góp và giới hạn số suất trong ngày.
- Các ca nhãn mơ hồ nhưng chuỗi 2.5 không đặt câu hỏi: VN04, VN07, VN19, VN24, VN25. Grammar bỏ sót VN04, VN07, VN19, VN24, VN25.
- VN22 là phiếu nhà hàng theo ba bậc. Với grammar, Z3 phát hiện lệch nhưng phản ví dụ trả về không kích hoạt khác biệt tại bậc thứ ba (50.000đ bị đổi thành 5.000đ). Đây là lý do cần đối chiếu ngược với trường đột biến.

## Kết quả từng nguồn

“Ngoài / Mơ” là có cảnh báo ngoài mô hình / có câu hỏi mơ hồ. “Khớp” là phản ví dụ kích hoạt lỗi đã cài. Dấu “—” là không có cờ. Đơn vị tiền là VNĐ; `rate_bps` dùng điểm cơ bản (100 = 1%). `2.5 Flash`, `2.5 Lite`, `3.5 Lite`, `3.1 Lite` lần lượt là các endpoint Gemini Flash/Flash-Lite nói trên. Fallback là grammar.

| Ca | Nguồn công bố | Trường hứa → cấu hình thử | Nhãn ngoài / mơ | Grammar | Luồng 2.5 | Engine 2.5 thực | Gemini 3.x sau thử lại |
|---|---|---|---|---|---|---|---|
| VN01 | [Zalopay · KiotViet](https://zalopay.vn/zalopay-kiot-viet-cung-doanh-nghiep-viet-toi-uu-thanh-toan-but-pha-doanh-thu-6788) | `eligibility.min_amount` 150.000 → 155.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN02 | [Zalopay · Medpro](https://zalopay.vn/dat-lich-kham-medpro-qua-zalopay-khong-lo-cho-doi-6626) | `reward.fixed_amount` 10.000 → 5.000 | — / Có | — / Có / khớp | — / Có / khớp | Fallback | — / Có / khớp · 3.5 Lite |
| VN03 | [Zalopay · Trả góp](https://zalopay.vn/giam-ngay-45000d-khi-mua-sam-thanh-toan-bang-tra-gop-tren-zalopay-6830) | `eligibility.min_amount` 90.000 → 900.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | — / Có / khớp · 3.1 Lite |
| VN04 | [Zalopay · Vé máy bay](https://zalopay.vn/dat-ve-may-bay) | `reward.fixed_amount` 100.000 → 10.000 | — / Có | — / — / khớp | — / — / khớp | Fallback | — / Có / khớp · 3.5 Lite |
| VN05 | [Zalopay · Ticketbox ra mắt](https://zalopay.vn/zalopay-chinh-thuc-tro-thanh-doi-tac-thanh-toan-tren-ticketbox-6620) | `reward.fixed_amount` 40.000 → 4.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.1 Lite |
| VN06 | [Zalopay · Tài khoản chứng khoán](https://zalopay.vn/gap-doi-loi-ich-cho-khach-hang-cua-tai-khoan-chung-khoan-tren-zalopay-6137) | `reward.per_tx_cap` 5.000 → 15.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN07 | [Zalopay · Ticketbox hè](https://zalopay.vn/chao-he-cung-ticketbox-va-zalopay-voi-uu-dai-hap-dan-7205) | `eligibility.min_amount` 500.000 → 50.000 | Có / Có | Có / — / khớp | Có / — / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN08 | [MoMo · CHAOMUNG](https://www.momo.vn/tin-tuc/khuyen-mai/giam-30000d-ve-xem-phim-cho-khach-hang-moi-momo-9121) | `reward.fixed_amount` 30.000 → 3.000 | — / — | — / — / khớp | — / — / khớp | Fallback | — / — / khớp · 3.5 Lite |
| VN09 | [MoMo · HAPPYDAY](https://www.momo.vn/tin-tuc/khuyen-mai/nhap-ma-happyday-moi-thu-3-4-5-sieu-hoi-hoan-tien-8615) | `reward.fixed_amount` 5.000 → 10.000 | Có / — | Có / — / khớp | Có / — / khớp | Fallback | Có / — / khớp · 3.5 Lite |
| VN10 | [MoMo · Cưỡi Ngựa Xem Deal](https://www.momo.vn/tin-tuc/khuyen-mai/cuoi-ngua-xem-deal-sam-tet-du-day-voi-voucher-doc-8339) | `reward.rate_bps` 1.000 → 100 | Có / Có | — / Có / khớp | Có / Có / khớp | 2.5 Flash | Có / Có / khớp · 3.5 Lite |
| VN11 | [MoMo · UYTIN](https://www.momo.vn/tin-tuc/khuyen-mai/tai-momo-nhap-ma-uytin-co-lien-bo-qua-15-trieu-8562) | `reward.per_tx_cap` 30.000 → 3.000 | — / Có | Có / Có / khớp | Có / Có / khớp | Fallback | — / Có / khớp · 3.5 Lite |
| VN12 | [ShopeeFood · ShopeePay bác tài](https://driver.shopeefood.vn/tin-tuc/tiep-suc-bac-tai-giai-nhiet-mua-he/) | `reward.per_tx_cap` 25.000 → 250.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.1 Lite |
| VN13 | [Agribank · ShopeePay](https://www.agribank.com.vn/wcm/connect/04862dd7-1af0-4e54-821f-266226d663d7/the%CC%82%CC%89%2Ble%CC%A3%CC%82%2Bch%2Btri%CC%80nh%2Bkmai%2Bshopeepay.pdf?CVID=o52gLT8&MOD=AJPERES) | `reward.rate_bps` 5.000 → 500 | Có / Có | Có / Có / khớp | Có / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN14 | [Grab · VietinBank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-vietinbank/) | `eligibility.min_amount` 100.000 → 100.001 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN15 | [Grab · SeABank](https://www.grab.com/vn/blog/uu-dai-the-seabank/) | `reward.fixed_amount` 30.000 → 20.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN16 | [Grab · TPBank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-tpbank/) | `eligibility.min_amount` 100.000 → 150.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.1 Lite |
| VN17 | [Grab · Sacombank](https://www.grab.com/vn/blog/uu-dai-ngan-hang-sacombank-2/) | `reward.fixed_amount` 30.000 → 3.000 | Có / Có | Có / Có / khớp | Có / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN18 | [Grab · MB](https://www.grab.com/vn/blog/uu-dai-the-mb-bank/) | `eligibility.min_amount` 30.000 → 300.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN19 | [Grab · Techcombank Mastercard](https://www.grab.com/vn/blog/uu-dai-chu-the-techcombank-mastercard/) | `reward.fixed_amount` 30.000 → 12.000 | Có / Có | — / — / khớp | — / — / khớp | Fallback | — / Có / khớp · 3.1 Lite |
| VN20 | [Grab · Visa](https://www.grab.com/vn/blog/uu-dai-the-visa/) | `eligibility.min_amount` 40.000 → 400.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.5 Lite |
| VN21 | [VNPAY · AEON](https://vnpay.vn/mua-aeon-mall-nhan-uu-dai-100k-vnpay-qr-0tj8ekaw5gd) | `reward.tiers.1.fixed_amount` 30.000 → 3.000 | Có / Có | Có / Có / khớp | Có / Có / khớp | Fallback | Có / — / chưa · 3.5 Lite |
| VN22 | [VNPAY · Nhà hàng](https://vnpay.vn/uu-dai-8-nha-hang-khi-quet-vnpay-qr-08zkvim4hmi) | `reward.tiers.2.fixed_amount` 50.000 → 5.000 | — / Có | — / Có / chưa | — / Có / chưa | Fallback | — / — / khớp · 3.1 Lite |
| VN23 | [VNPAY · Săn Deal như ý](https://vnpay.vn/san-deal-nhu-y-cung-di-sieu-thi-cp0rl00uktb) | `reward.per_tx_cap` 50.000 → 500.000 | Có / Có | — / Có / khớp | — / Có / khớp | Fallback | Có / Có / khớp · 3.1 Lite |
| VN24 | [VNPAY · QR10](https://vnpay.vn/giam-ngay-10-tren-moi-hoa-don-khi-thanh-toan-bang-qr-pay-b6d5pwqp7xn) | `reward.rate_bps` 1.000 → 10.000 | Có / Có | Có / — / khớp | Có / — / khớp | Fallback | Có / Có / khớp · 3.1 Lite |
| VN25 | [Techcombank · Lotte Cinema](https://techcombank.com/thong-tin/thong-bao/uu-dai-khi-mo-moi-tai-khoan-thanh-toan-techcombank-tai-rap-chieu-phim-lotte-va-thanh-toan-qua-vnpay-qr) | `eligibility.min_amount` 300.000 → 3.000.000 | Có / Có | — / — / khớp | — / — / khớp | Fallback | Có / Có / khớp · 3.1 Lite |

## Chạy lại từ thư mục gốc trên PowerShell

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:GEMINI_MODELS = 'gemini-2.5-flash,gemini-2.5-flash-lite'
& .\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --output grammar-local.json
& .\backend\.venv\Scripts\python.exe .\benchmarks\external_eval\run_blind_eval.py --prefer-llm --gemini-model 'gemini-2.5-flash,gemini-2.5-flash-lite' --output live-local.json
```

Mỗi lần chạy mới có thể đổi model thực, trạng thái dịch vụ, phản ví dụ và độ trễ. Đối chiếu từng ca với cùng SHA-256 trước khi so sánh. [Mã runner](run_blind_eval.py)
