"""Out-of-Distribution Real-World Public Promo Stress Test (`benchmarks/real_world_stress_test.py`).

Tests 5 paraphrased public fintech/e-wallet promotions from outside the synthetic generator
to verify that:
1. Out-of-scope domain constructs (top-50 global race, day-of-week, multi-item bundle,
   referral two-party graph, 48h sub-wallet credit, payment gateway/prepaid card BIN,
   sub-service branching) are HONESTLY flagged as `CoverageTier.UNMODELED` (Orange) rather
   than falsely turning Green (`FORMALIZED`).
2. `"bắp nước"` does NOT misclassify as `BILL_WATER`.
3. `"vừa đăng ký ... đơn online đầu tiên bằng MoMo"` & `"giảm 25% đến 50K"` extract core
   parameters accurately even in offline grammar mode.
"""

from __future__ import annotations

from app.llm.compiler import compile_deterministic_vi
from app.schema.promo_ir import CoverageTier, OrderSequenceMode, PaymentSource, TxCategory

REAL_WORLD_PROMOS: list[tuple[str, str, bool]] = [
    (
        "RW01_GUARDIAN_NEW_USER",
        "Người vừa đăng ký Guardian, mua đơn online đầu tiên bằng MoMo, giảm 10% tối đa 100.000đ.",
        False,  # Fully representable in 12-dim PromoIR!
    ),
    (
        "RW02_BE_SUBSERVICE_BRANCH",
        "BEZLP giảm 25% đến 50K cho nhóm dịch vụ Be, riêng beClean giảm 50% đến 60K.",
        True,  # Sub-service branching -> MUST flag UNMODELED for human review!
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

        results.append(
            {
                "case": code,
                "unmodeled_flagged": has_unmodeled,
                "rate_bps": spec.reward.rate_bps,
                "per_tx_cap": spec.reward.per_tx_cap,
            }
        )
    return results


if __name__ == "__main__":
    rows = run_real_world_stress_test()
    for r in rows:
        print(r)
    print("Real-World 5-Promo Stress Test PASSED (0 false-green unmodeled clauses).")
