"""Controlled Generator for `GiữLời-Bench 200` (`P5.1`).

Generates 200 100% IP-clean, synthetic Vietnamese promotion verification test cases:
- 60 `EQUIVALENT` cases (varied amounts, percentages, categories, equivalent formulations)
- 60 `BROKEN_PROMISE` cases (customer receives less than promised)
- 50 `PROMO_EXPLOIT` cases (system leaks budget beyond T&C rules)
- 30 `AMBIGUOUS` cases (underspecified Vietnamese T&Cs proven ambiguous by Z3)

Every single case is mathematically verified by Z3 & `ReferenceInterpreter` at generation
time so ground-truth labels have 0.0% labeling noise.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import compile_deterministic_vi
from app.schema.promo_ir import (
    ALL_CATEGORIES,
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    DiscrepancyRiskType,
    EligibilityRule,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
)


def _fmt_k(vnd: int) -> str:
    if vnd % 1_000_000 == 0 and vnd >= 1_000_000:
        return f"{vnd // 1_000_000} triệu"
    if vnd % 1_000 == 0 and (vnd // 1_000) % 2 == 1:
        return f"{vnd // 1_000}k"
    return f"{vnd:,}đ".replace(",", ".")


def generate_benchmark_200(output_path: Path | None = None) -> Path:
    """Deterministically generate and Z3-verify all 200 `GiữLời-Bench 200` records."""
    repo_root = Path(__file__).resolve().parents[2]
    target = output_path or (repo_root / "benchmarks" / "data" / "giu_loi_bench_200.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, object]] = []
    thresholds = [100_000, 150_000, 200_000, 250_000, 300_000, 500_000]
    rewards_fixed = [15_000, 20_000, 25_000, 30_000, 40_000, 50_000]
    rates_bps = [500, 1_000, 1_500, 2_000]

    # -------------------------------------------------------------------------
    # 1. 60 EQUIVALENT CASES (B001 .. B060)
    # -------------------------------------------------------------------------
    for i in range(60):
        cid = f"B{i + 1:03d}_EQ"
        min_amt = thresholds[i % len(thresholds)]
        rew_amt = rewards_fixed[i % len(rewards_fixed)]
        variant = i % 3

        if variant == 0:
            # Explicit FIRST_SUCCESSFUL_TX match
            text = (
                f"Hoàn {_fmt_k(rew_amt)} cho giao dịch thanh toán thành công đầu tiên đạt từ "
                f"{_fmt_k(min_amt)} (tiền thực trả). Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)
        elif variant == 1:
            # Equivalent dual formulation: FIRST_QUALIFYING vs ALL_QUALIFYING + max_uses=1
            rate = rates_bps[i % len(rates_bps)]
            cap = rew_amt + 10_000
            text = (
                f"Hoàn {rate // 100}% tối đa {_fmt_k(cap)} cho đơn đầu tiên thỏa mãn đạt từ {_fmt_k(min_amt)} "
                "(tiền thực trả, các đơn trước đó không tính) tại Siêu thị hoặc Ẩm thực (làm tròn xuống). "
                "Tối đa 1 lần toàn chương trình. Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_QUALIFYING,
                    min_amount=min_amt,
                    allowed_categories=[TxCategory.SUPERMARKET, TxCategory.FNB],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE, rate_bps=rate, per_tx_cap=cap
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
            )
            spec_c = CampaignSpec(
                campaign_id=f"{cid}_c",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.ALL_QUALIFYING,
                    min_amount=min_amt,
                    allowed_categories=[TxCategory.SUPERMARKET, TxCategory.FNB],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE, rate_bps=rate, per_tx_cap=cap
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1, max_total_reward_per_user=cap
                ),
            )
        else:
            # Postpaid wallet + Flash sale window exact match
            text = (
                f"Khung giờ 12:00 - 13:00 theo thời điểm thanh toán: hoàn {_fmt_k(rew_amt)} "
                f"cho đơn đạt thực trả từ {_fmt_k(min_amt)} thanh toán bằng Ví Trả Sau. Tối đa 1 lượt/ngày, "
                "2 lượt/toàn chương trình. Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
                    time_reference_mode=TimeReferenceMode.PAID_TIME,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_per_day=1, max_uses_campaign=2
                ),
            )
            spec_c = spec_p.model_copy(deep=True)

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.EQUIVALENT
        records.append(
            {
                "case_id": cid,
                "split": "EQUIVALENT",
                "promise_text_vi": text,
                "ground_truth_promise_spec": spec_p.model_dump(mode="json"),
                "config_spec": spec_c.model_dump(mode="json"),
                "expected_is_equivalent": True,
                "expected_risk_type": "EQUIVALENT",
                "expected_ambiguous": False,
            }
        )

    # -------------------------------------------------------------------------
    # 2. 60 BROKEN PROMISE CASES (B061 .. B120)
    # -------------------------------------------------------------------------
    for i in range(60):
        cid = f"B{61 + i:03d}_BP"
        min_amt = thresholds[i % len(thresholds)]
        rew_amt = rewards_fixed[i % len(rewards_fixed)]
        bug_kind = i % 5

        if bug_kind == 0:
            # GT instead of GTE
            text = (
                f"Hoàn ngay {_fmt_k(rew_amt)} cho đơn hàng thực trả đạt từ {_fmt_k(min_amt)} trở lên. "
                "Nếu hoàn đơn toàn bộ sẽ khôi phục lượt ưu đãi."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt, threshold_op=ComparisonOp.GTE),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.threshold_op = ComparisonOp.GT
        elif bug_kind == 1:
            # GROSS promised, NET configured
            text = (
                f"Hoàn {_fmt_k(rew_amt)} cho đơn hàng có tổng giá trị sản phẩm trước khi trừ mã giảm "
                f"đạt từ {_fmt_k(min_amt)}. Khôi phục lượt nếu hoàn đơn toàn bộ."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt, threshold_basis=AmountBasis.GROSS
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.threshold_basis = AmountBasis.NET_EXCL_SHIPPING
        elif bug_kind == 2:
            # Cancelled order #1 burns newbie promo (FIRST_ATTEMPTED_TX)
            text = (
                f"Dành cho khách hàng mới: tặng {_fmt_k(rew_amt)} cho giao dịch thanh toán thành công "
                f"đầu tiên đạt từ {_fmt_k(min_amt)}."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    require_new_user=True,
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_ATTEMPTED_TX
        elif bug_kind == 3:
            # Off-by-one end_day_inclusive = False
            end_d = 3 + (i % 6)
            text = (
                f"Áp dụng từ ngày 0 đến hết 23:59 ngày thứ {end_d}: hoàn {_fmt_k(rew_amt)} "
                f"cho đơn từ {_fmt_k(min_amt)}. Khôi phục lượt khi hoàn đơn."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt, start_day=0, end_day=end_d, end_day_inclusive=True
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.end_day_inclusive = False
        else:
            # REJECT_IF_EXCEEDS instead of CLIP on cumulative cap
            tot_cap = int(rew_amt * 1.5)
            text = (
                f"Hoàn {_fmt_k(rew_amt)} cho đơn từ {_fmt_k(min_amt)}, tối đa 3 lần, "
                f"tổng tiền hoàn tích lũy tối đa {_fmt_k(tot_cap)} (hoàn phần hạn mức còn dư)."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=3,
                    max_total_reward_per_user=tot_cap,
                    monetary_cap_behavior=MonetaryCapBehavior.CLIP,
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.caps_and_lifecycle.monetary_cap_behavior = (
                MonetaryCapBehavior.REJECT_IF_EXCEEDS
            )

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.BROKEN_PROMISE
        records.append(
            {
                "case_id": cid,
                "split": "BROKEN_PROMISE",
                "promise_text_vi": text,
                "ground_truth_promise_spec": spec_p.model_dump(mode="json"),
                "config_spec": spec_c.model_dump(mode="json"),
                "expected_is_equivalent": False,
                "expected_risk_type": "BROKEN_PROMISE",
                "expected_delta_vnd": ver.broken_promise_witness.delta_vnd
                if ver.broken_promise_witness
                else 0,
                "expected_ambiguous": False,
            }
        )

    # -------------------------------------------------------------------------
    # 3. 50 PROMO EXPLOIT CASES (B121 .. B170)
    # -------------------------------------------------------------------------
    for i in range(50):
        cid = f"B{121 + i:03d}_EX"
        min_amt = thresholds[i % len(thresholds)]
        rew_amt = rewards_fixed[i % len(rewards_fixed)]
        ex_kind = i % 5

        if ex_kind == 0:
            # Signature MoMo case: FIRST_SUCCESSFUL_TX promised, FIRST_QUALIFYING configured
            text = (
                f"Hoàn {_fmt_k(rew_amt)} nếu giao dịch thanh toán thành công đầu tiên đạt từ "
                f"{_fmt_k(min_amt)}. Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_QUALIFYING
        elif ex_kind == 1:
            # Partial refund clawback loophole
            text = (
                f"Hoàn {_fmt_k(rew_amt)} cho đơn từ {_fmt_k(min_amt)}. Hoàn/trả hàng một phần hoặc "
                "toàn bộ làm giá trị còn lại dưới ngưỡng sẽ thu hồi thưởng."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.caps_and_lifecycle.clawback_policy = ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
        elif ex_kind == 2:
            # Forgot to exclude TELECOM_TOPUP and P2P_TRANSFER
            allowed = [
                c
                for c in ALL_CATEGORIES
                if c not in (TxCategory.TELECOM_TOPUP, TxCategory.P2P_TRANSFER)
            ]
            text = (
                f"Hoàn {_fmt_k(rew_amt)} cho đơn từ {_fmt_k(min_amt)}. Không áp dụng Nạp viễn thông "
                "và Chuyển tiền. Khôi phục lượt khi hoàn đơn toàn bộ."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt, allowed_categories=allowed),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.allowed_categories = list(ALL_CATEGORIES)
        elif ex_kind == 3:
            # Missing per_tx_cap on percentage cashback
            rate = rates_bps[i % len(rates_bps)]
            cap = rew_amt
            text = (
                f"Hoàn {rate // 100}% tối đa {_fmt_k(cap)} cho đơn từ {_fmt_k(min_amt)} "
                "thanh toán bằng Ví Trả Sau."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE, rate_bps=rate, per_tx_cap=cap
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.reward.per_tx_cap = None
        else:
            # Missing campaign cap across multiple days
            text = (
                f"Mỗi khách hàng được hoàn {_fmt_k(rew_amt)} duy nhất 01 lần trong suốt chương trình "
                f"cho đơn từ {_fmt_k(min_amt)} (tối đa 1 lượt/ngày)."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_per_day=1, max_uses_campaign=1
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.caps_and_lifecycle.max_uses_campaign = 4

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.PROMO_EXPLOIT
        records.append(
            {
                "case_id": cid,
                "split": "PROMO_EXPLOIT",
                "promise_text_vi": text,
                "ground_truth_promise_spec": spec_p.model_dump(mode="json"),
                "config_spec": spec_c.model_dump(mode="json"),
                "expected_is_equivalent": False,
                "expected_risk_type": "PROMO_EXPLOIT",
                "expected_delta_vnd": ver.promo_exploit_witness.delta_vnd
                if ver.promo_exploit_witness
                else 0,
                "expected_ambiguous": False,
            }
        )

    # -------------------------------------------------------------------------
    # 4. 30 GENUINELY AMBIGUOUS CASES (B171 .. B200)
    # -------------------------------------------------------------------------
    for i in range(30):
        cid = f"B{171 + i:03d}_AMB"
        min_amt = thresholds[i % len(thresholds)]
        rew_amt = rewards_fixed[i % len(rewards_fixed)]
        amb_kind = i % 3

        if amb_kind == 0:
            text = f"Hoàn {_fmt_k(rew_amt)} cho đơn đầu tiên từ {_fmt_k(min_amt)}."
            expected_code = "AMB_FIRST_ORDER_SCOPE"
        elif amb_kind == 1:
            text = (
                f"Flash Sale khung giờ 12:00 - 13:00: hoàn {_fmt_k(rew_amt)} cho giao dịch thanh toán "
                f"thành công đầu tiên đạt thực trả từ {_fmt_k(min_amt)}. Nếu đơn đầu dưới ngưỡng ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên phần còn lại."
            )
            expected_code = "AMB_TIME_REFERENCE_FLASH_SALE"
        else:
            end_d = 4 + (i % 5)
            text = (
                f"Áp dụng từ ngày 0 đến ngày thứ {end_d}: hoàn {_fmt_k(rew_amt)} cho giao dịch thanh toán "
                f"thành công đầu tiên đạt thực trả từ {_fmt_k(min_amt)}. Nếu đơn đầu dưới ngưỡng ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên phần còn lại."
            )
            expected_code = "AMB_END_DATE_INCLUSIVITY"

        compiled = compile_deterministic_vi(text, campaign_id=cid)
        qs = detect_ambiguities(compiled)
        found_codes = [q.pattern_code for q in qs]
        assert expected_code in found_codes, f"{cid} missing {expected_code}, got {found_codes}"

        records.append(
            {
                "case_id": cid,
                "split": "AMBIGUOUS",
                "promise_text_vi": text,
                "ground_truth_promise_spec": compiled.model_dump(mode="json"),
                "config_spec": compiled.model_dump(mode="json"),
                "expected_is_equivalent": True,
                "expected_risk_type": "AMBIGUOUS_REQUIRES_ELICITATION",
                "expected_ambiguity_code": expected_code,
                "expected_ambiguous": True,
            }
        )

    assert len(records) == 200
    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    out = generate_benchmark_200()
    print(f"Generated 200 Z3-verified benchmark cases -> {out}")
