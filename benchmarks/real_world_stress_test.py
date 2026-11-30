"""Out-of-Distribution Real-World & Adversarial Promo Stress Test (`benchmarks/real_world_stress_test.py`).

Tests 12 realistic Vietnamese promotions from outside the synthetic generator (5 original
paraphrased public fintech promos + 6 fresh out-of-scope domain tests + 1 negation/VAT
distractor stress case) to verify that:
1. All 10 out-of-scope domain constructs (sub-service branching, top-N global race,
   day-of-week, multi-item bundle, referral two-party graph, 48h sub-wallet credit,
   gateway/prepaid/bank card BIN, geo-fencing, min item quantity, birthday/age,
   next-order voucher with expiry, overlapping conditional exception) are HONESTLY
   flagged as `CoverageTier.UNMODELED` (Orange) rather than falsely turning Green.
2. `"bắp nước"` does NOT misclassify as `BILL_WATER`.
3. Negation (`"Không áp dụng thanh toán qua Thẻ tín dụng"`, `"Không yêu cầu khách hàng mới"`)
   and `"thuế VAT 8%"` distractors do NOT invert eligibility or corrupt `FIXED` rewards.
"""

from __future__ import annotations

from app.llm.compiler import compile_deterministic_vi
from app.schema.promo_ir import (
    CoverageTier,
    OrderSequenceMode,
    PaymentSource,
    RewardType,
    TxCategory,
)

REAL_WORLD_PROMOS: list[tuple[str, str, bool]] = [
    (
        "RW01_GUARDIAN_NEW_USER",
        "Người vừa đăng ký Guardian, mua đơn online đầu tiên bằng MoMo, giảm 10% tối đa 100.000đ.",
        False,  # Fully representable in 12-dim PromoIR!
    ),
    (
        "RW02_BE_SUBSERVICE_BRANCH",
        "BEZLP giảm 25% đến 50K cho nhóm dịch vụ Be, riêng beClean giảm 50% đến 60K.",
        True,  # Sub-service branching -> MUST flag UNMODELED!
    ),
    (
        "RW03_CINEMA_TOP50_BUNDLE",
        "Thứ Năm, 50 khách sớm nhất mua cả vé phim lẫn bắp nước, đơn từ 80K giảm 99% tối đa 95K.",
        True,  # Day-of-week + Top 50 race + multi-item bundle -> MUST flag UNMODELED!
    ),
    (
        "RW04_APPOTAPAY_PREPAID_BIN",
        "Lần đầu thanh toán qua cổng AppotaPay bằng Zalopay, giảm 50% tối đa 30K, loại thẻ ảo/prepaid.",
        True,  # Gateway + prepaid/virtual card BIN exclusion -> MUST flag UNMODELED!
    ),
    (
        "RW05_MOMO_REFERRAL_48H",
        "Người giới thiệu nhận 30K vào Túi Thần Tài sau 48 giờ khi người được mời nhập mã, mua đơn hợp lệ; trả hàng thì thu hồi.",
        True,  # 2-user referral graph + 48h sub-wallet credit -> MUST flag UNMODELED!
    ),
    (
        "RW06_GEO_HCMC_HANOI",
        "Hoàn 30.000đ cho đơn từ 150.000đ, chỉ áp dụng tại các cửa hàng ở TP.HCM và Hà Nội.",
        True,  # Geographic store restriction -> MUST flag UNMODELED!
    ),
    (
        "RW07_MIN_SKU_QTY",
        "Giảm 20% tối đa 40.000đ cho đơn từ 200.000đ khi mua tối thiểu 3 sản phẩm trở lên.",
        True,  # Item quantity condition -> MUST flag UNMODELED!
    ),
    (
        "RW08_BIRTHDAY_MONTH",
        "Hoàn 50.000đ cho khách hàng có sinh nhật trong tháng, đơn từ 300.000đ bằng Ví MoMo.",
        True,  # Birthday demographic rule -> MUST flag UNMODELED!
    ),
    (
        "RW09_CARD_BIN_512824",
        "Hoàn 15% tối đa 100.000đ cho đơn từ 500.000đ thanh toán bằng thẻ tín dụng Vietcombank đầu BIN 512824.",
        True,  # Specific bank card BIN -> MUST flag UNMODELED!
    ),
    (
        "RW10_NEXT_ORDER_VOUCHER_7D",
        "Đơn từ 200.000đ được tặng mã giảm 30.000đ cho đơn hàng tiếp theo, hạn sử dụng 7 ngày.",
        True,  # Deferred next-order voucher + expiry -> MUST flag UNMODELED!
    ),
    (
        "RW11_OVERLAPPING_VIP_EXCEPTION",
        "Hoàn 25.000đ cho đơn từ 200.000đ. Không áp dụng cho giao dịch hóa đơn điện, ngoại trừ khách hàng VIP thanh toán bằng Ví Trả Sau.",
        True,  # Nested conditional exception -> MUST flag UNMODELED!
    ),
    (
        "RW12_NEGATION_AND_VAT_CLEAN",
        "Hoàn 50.000đ cho đơn mua sắm từ 300.000đ (giá đã bao gồm thuế VAT 8%). Không áp dụng thanh toán qua Thẻ tín dụng. Không yêu cầu khách hàng mới.",
        False,  # Clean negated exclusions + VAT 8% distractor -> fully modeled!
    ),
]


def run_real_world_stress_test() -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for code, text, must_flag_unmodeled in REAL_WORLD_PROMOS:
        spec = compile_deterministic_vi(text, campaign_id=code.lower())
        has_unmodeled = any(c.tier == CoverageTier.UNMODELED for c in spec.clause_coverage)
        if must_flag_unmodeled:
            assert has_unmodeled, f"{code} failed to flag UNMODELED orange warning!"

        if code == "RW01_GUARDIAN_NEW_USER":
            assert spec.eligibility.require_new_user is True
            assert spec.eligibility.order_sequence_mode == OrderSequenceMode.FIRST_QUALIFYING
            assert PaymentSource.MOMO_WALLET in spec.eligibility.allowed_payment_sources
            assert spec.reward.rate_bps == 1_000
            assert spec.reward.per_tx_cap == 100_000
        elif code == "RW02_BE_SUBSERVICE_BRANCH":
            assert spec.reward.per_tx_cap is not None
        elif code == "RW03_CINEMA_TOP50_BUNDLE":
            assert TxCategory.BILL_WATER not in spec.eligibility.allowed_categories
            assert TxCategory.MOVIE in spec.eligibility.allowed_categories
            assert spec.reward.per_tx_cap == 95_000
        elif code == "RW12_NEGATION_AND_VAT_CLEAN":
            assert spec.reward.reward_type == RewardType.FIXED
            assert spec.reward.fixed_amount == 50_000
            assert spec.eligibility.require_new_user is False
            assert PaymentSource.CREDIT_CARD not in spec.eligibility.allowed_payment_sources
            assert PaymentSource.MOMO_WALLET in spec.eligibility.allowed_payment_sources

        results.append(
            {
                "case": code,
                "unmodeled_flagged": has_unmodeled,
                "reward_type": spec.reward.reward_type.value,
                "rate_bps": spec.reward.rate_bps,
                "per_tx_cap": spec.reward.per_tx_cap,
            }
        )
    return results


if __name__ == "__main__":
    rows = run_real_world_stress_test()
    for r in rows:
        print(r)
    oos_total = sum(1 for _, _, req in REAL_WORLD_PROMOS if req)
    oos_caught = sum(
        1
        for (_, _, req), row in zip(REAL_WORLD_PROMOS, rows, strict=True)
        if req and row["unmodeled_flagged"]
    )
    print(
        f"Real-World 12-Promo OOD Stress Test PASSED ({oos_caught}/{oos_total} OOS flagged Orange, 0 false-green)."
    )
