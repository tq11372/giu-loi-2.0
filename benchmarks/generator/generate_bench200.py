"""Controlled Generator for `GiữLời-Bench 200` (v2 — 200/200 Semantically Unique Cases).

Generates 200 100% IP-clean, synthetic Vietnamese promotion verification test cases with
strict uniqueness guarantees (`200/200` distinct Vietnamese texts AND `200/200` distinct
semantic `(promise_spec, config_spec)` pairs, verified by assertion at build time):
- 60 `EQUIVALENT` cases across 6 semantic families (incl. non-trivial dual reformulations,
  negated exclusions, flash-sale windows, calendar spans, exact-Nth orders, gross-basis).
- 60 `BROKEN_PROMISE` cases across 6 bug families (boundary `GT/GTE`, amount basis,
  cancelled-first-order burn, off-by-one end-date/minute, `CLIP` vs `REJECT`, quota-restore
  & percentage rounding loss).
- 50 `PROMO_EXPLOIT` cases across 5 exploit families (`FIRST_QUALIFYING` loophole, partial
  refund clawback bypass, missing category/source exclusion, uncapped percentage, missing
  campaign/stacking/KYC guard).
- 30 `AMBIGUOUS` cases across 6 distinct ambiguity patterns proven ambiguous by Z3.

Every case is mathematically verified by Z3 + `ReferenceInterpreter` at generation time.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import compile_deterministic_vi
from app.schema.promo_ir import (
    ALL_CATEGORIES,
    ALL_PAYMENT_SOURCES,
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    DiscrepancyRiskType,
    EligibilityRule,
    LinkedBankStatus,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
    UserSegment,
)


def _fmt_amt(vnd: int, style: int) -> str:
    if vnd % 1_000_000 == 0 and vnd >= 1_000_000:
        return f"{vnd // 1_000_000} triệu" if style % 2 == 0 else f"{vnd:,}đ".replace(",", ".")
    if vnd % 1_000 == 0 and style % 3 == 1:
        return f"{vnd // 1_000}k"
    if vnd % 1_000 == 0 and style % 3 == 2:
        return f"{vnd // 1_000}K"
    return f"{vnd:,}đ".replace(",", ".")


_CAT_VI: dict[TxCategory, str] = {
    TxCategory.ECOMMERCE: "Mua sắm TMĐT",
    TxCategory.FNB: "Ẩm thực",
    TxCategory.SUPERMARKET: "Siêu thị",
    TxCategory.MOVIE: "Vé xem phim",
    TxCategory.BILL_ELECTRIC: "Hóa đơn điện",
    TxCategory.BILL_WATER: "Hóa đơn nước",
    TxCategory.TELECOM_TOPUP: "Nạp điện thoại",
    TxCategory.P2P_TRANSFER: "Chuyển tiền",
}

_SRC_VI: dict[PaymentSource, str] = {
    PaymentSource.MOMO_WALLET: "Ví MoMo",
    PaymentSource.POSTPAID_WALLET: "Ví Trả Sau",
    PaymentSource.LINKED_BANK: "Ngân hàng liên kết",
    PaymentSource.CREDIT_CARD: "Thẻ tín dụng",
}

_ROUND_VI: dict[RoundingMode, str] = {
    RoundingMode.FLOOR: "làm tròn xuống",
    RoundingMode.ROUND_HALF_UP: "làm tròn gần nhất",
    RoundingMode.FLOOR_THOUSAND: "làm tròn xuống hàng nghìn",
}


def _semantic_fingerprint(spec: CampaignSpec) -> str:
    data = spec.model_dump(mode="json")
    data.pop("campaign_id", None)
    data.pop("campaign_name", None)
    data.pop("source_text", None)
    data.pop("clause_coverage", None)
    data.pop("unmodeled_clauses", None)
    return json.dumps(data, sort_keys=True, ensure_ascii=False)


def generate_benchmark_200(output_path: Path | None = None) -> Path:
    """Deterministically generate and Z3-verify 200 unique `GiữLời-Bench 200` records."""
    repo_root = Path(__file__).resolve().parents[2]
    target = output_path or (repo_root / "benchmarks" / "data" / "giu_loi_bench_200.jsonl")
    target.parent.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, object]] = []

    min_pool = [
        80_000,
        100_000,
        120_000,
        150_000,
        180_000,
        200_000,
        250_000,
        300_000,
        400_000,
        500_000,
    ]
    rew_pool = [
        10_000,
        15_000,
        20_000,
        25_000,
        30_000,
        35_000,
        40_000,
        45_000,
        50_000,
        60_000,
    ]
    rate_pool = [500, 800, 1_000, 1_200, 1_500, 1_800, 2_000, 2_500, 600, 1_400]
    cat_pairs = [
        [TxCategory.SUPERMARKET, TxCategory.FNB],
        [TxCategory.ECOMMERCE],
        [TxCategory.MOVIE, TxCategory.FNB],
        [TxCategory.SUPERMARKET],
        [TxCategory.ECOMMERCE, TxCategory.SUPERMARKET],
        [TxCategory.FNB],
        [TxCategory.MOVIE],
        [TxCategory.BILL_ELECTRIC, TxCategory.BILL_WATER],
        [TxCategory.ECOMMERCE, TxCategory.FNB],
        [TxCategory.SUPERMARKET, TxCategory.MOVIE],
    ]
    src_single = [
        PaymentSource.MOMO_WALLET,
        PaymentSource.POSTPAID_WALLET,
        PaymentSource.LINKED_BANK,
        PaymentSource.CREDIT_CARD,
    ]
    windows = [
        (540, 660, "09:00 - 11:00"),
        (660, 780, "11:00 - 13:00"),
        (720, 840, "12:00 - 14:00"),
        (840, 960, "14:00 - 16:00"),
        (1080, 1200, "18:00 - 20:00"),
        (1140, 1260, "19:00 - 21:00"),
        (1200, 1320, "20:00 - 22:00"),
        (600, 720, "10:00 - 12:00"),
        (780, 900, "13:00 - 15:00"),
        (960, 1080, "16:00 - 18:00"),
    ]
    round_modes = [RoundingMode.FLOOR, RoundingMode.ROUND_HALF_UP, RoundingMode.FLOOR_THOUSAND]

    # -------------------------------------------------------------------------
    # 1. 60 EQUIVALENT CASES (B001_EQ .. B060_EQ) — 6 families x 10 unique cases
    # -------------------------------------------------------------------------
    for i in range(60):
        cid = f"B{i + 1:03d}_EQ"
        fam = i // 10
        j = i % 10
        min_amt = min_pool[j]
        rew_amt = rew_pool[(j + fam) % len(rew_pool)]
        cats = cat_pairs[(j + fam) % len(cat_pairs)]
        cat_txt = " hoặc ".join(_CAT_VI[c] for c in cats)
        src = src_single[(j + fam) % len(src_single)]

        if fam == 0:
            # Explicit FIRST_SUCCESSFUL_TX fixed cashback across categories & sources
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} cho giao dịch thanh toán thành công đầu tiên đạt "
                f"tiền thực trả từ {_fmt_amt(min_amt, j + 1)} tại {cat_txt} thanh toán bằng "
                f"{_SRC_VI[src]}. Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)

        elif fam == 1:
            # Non-trivial semantic equivalence: FIRST_QUALIFYING vs ALL_QUALIFYING + max_uses=1
            rate = rate_pool[j]
            cap = rew_amt + 15_000
            rmode = round_modes[j % len(round_modes)]
            text = (
                f"Hoàn {rate // 100}% tối đa {_fmt_amt(cap, j)} cho đơn đầu tiên thỏa mãn đạt "
                f"tiền thực trả từ {_fmt_amt(min_amt, j + 2)} (các đơn trước đó không tính) "
                f"tại {cat_txt} ({_ROUND_VI[rmode]}). Tối đa 1 lượt toàn chương trình. "
                "Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_QUALIFYING,
                    min_amount=min_amt,
                    allowed_categories=cats,
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=rate,
                    per_tx_cap=cap,
                    rounding_mode=rmode,
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
            )
            spec_c = CampaignSpec(
                campaign_id=f"{cid}_c",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.ALL_QUALIFYING,
                    min_amount=min_amt,
                    allowed_categories=cats,
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=rate,
                    per_tx_cap=cap,
                    rounding_mode=rmode,
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1, max_total_reward_per_user=cap
                ),
            )

        elif fam == 2:
            # Flash-sale window with explicit time reference (PAID_TIME vs CREATED_TIME)
            w_start, w_end, w_str = windows[j]
            is_paid_ref = j % 2 == 0
            ref_txt = (
                "theo thời điểm thanh toán" if is_paid_ref else "theo thời điểm đặt đơn"
            )
            max_camp = 1 if j % 3 == 0 else 2
            text = (
                f"Khung giờ {w_str} {ref_txt}: hoàn {_fmt_amt(rew_amt, j)} cho đơn hàng "
                f"tiền thực trả từ {_fmt_amt(min_amt, j)} thanh toán bằng {_SRC_VI[src]}. "
                f"Tối đa 1 lượt/ngày, tối đa {max_camp} lượt toàn chương trình. "
                "Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    allowed_payment_sources=[src],
                    time_reference_mode=(
                        TimeReferenceMode.PAID_TIME
                        if is_paid_ref
                        else TimeReferenceMode.CREATED_TIME
                    ),
                    daily_window_start_minute=w_start,
                    daily_window_end_minute=w_end,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_per_day=1, max_uses_campaign=max_camp
                ),
            )
            spec_c = spec_p.model_copy(deep=True)

        elif fam == 3:
            # Negated exclusions + segments + KYC / quota-restore explicit
            segs = [UserSegment.VIP, UserSegment.STUDENT, UserSegment.MERCHANT_PARTNER]
            seg = segs[j % len(segs)]
            seg_vi = {
                UserSegment.VIP: "Khách hàng VIP",
                UserSegment.STUDENT: "Học sinh/Sinh viên",
                UserSegment.MERCHANT_PARTNER: "Đối tác kinh doanh",
            }[seg]
            excl_src = src_single[j % len(src_single)]
            allowed_srcs = [s for s in ALL_PAYMENT_SOURCES if s != excl_src]
            restore = j % 2 == 0
            quota_txt = (
                "Khôi phục lượt ưu đãi nếu hoàn đơn toàn bộ."
                if restore
                else "Lượt ưu đãi đã dùng không khôi phục khi hoàn đơn."
            )
            text = (
                f"Dành riêng cho {seg_vi} đã xác thực eKYC: hoàn {_fmt_amt(rew_amt, j)} cho đơn "
                f"tiền thực trả từ {_fmt_amt(min_amt, j + 1)}. Không áp dụng thanh toán qua "
                f"{_SRC_VI[excl_src]}. Tối đa 1 lượt toàn chương trình. "
                f"Hoàn/trả hàng tính lại trên giá trị còn lại. {quota_txt}"
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    require_kyc=True,
                    allowed_segments=[seg],
                    min_amount=min_amt,
                    allowed_payment_sources=allowed_srcs,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    quota_consumption_mode=(
                        QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                        if restore
                        else QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE
                    ),
                ),
            )
            spec_c = spec_p.model_copy(deep=True)

        elif fam == 4:
            # Exact-Nth order OR Gross-basis percentage OR non-stacking clean equivalence
            if j < 5:
                nth = 2 if j % 2 == 0 else 3
                text = (
                    f"Tặng {_fmt_amt(rew_amt, j)} cho đơn thanh toán thành công thứ {nth} "
                    f"đạt tiền thực trả từ {_fmt_amt(min_amt, j)} tại {cat_txt}. "
                    "Không áp dụng đồng thời với ưu đãi khác. "
                    "Hoàn/trả hàng tính lại trên giá trị còn lại."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        order_sequence_mode=OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX,
                        exact_nth_order=nth,
                        min_amount=min_amt,
                        allowed_categories=cats,
                        allow_stacking_other_promos=False,
                    ),
                    reward=RewardFormula(fixed_amount=rew_amt),
                )
            else:
                rate = rate_pool[j]
                cap = rew_amt + 20_000
                rmode = round_modes[j % len(round_modes)]
                text = (
                    f"Hoàn {rate // 100}% tối đa {_fmt_amt(cap, j)} tính trên giá trị sản phẩm gốc "
                    f"(trước khi trừ mã giảm) cho đơn từ {_fmt_amt(min_amt, j)} "
                    f"({ _ROUND_VI[rmode] }). Không áp dụng đồng thời với ưu đãi khác. "
                    "Hoàn/trả hàng tính lại trên giá trị còn lại."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        threshold_basis=AmountBasis.GROSS,
                        allow_stacking_other_promos=False,
                    ),
                    reward=RewardFormula(
                        reward_type=RewardType.PERCENTAGE,
                        rate_bps=rate,
                        reward_basis=AmountBasis.GROSS,
                        per_tx_cap=cap,
                        rounding_mode=rmode,
                    ),
                )
            spec_c = spec_p.model_copy(deep=True)

        else:
            # Calendar date span + linked-bank / net-incl-shipping / full-clawback clean rules
            end_d = 5 + j * 2
            incl_ship = j % 2 == 0
            basis = AmountBasis.NET_INCL_SHIPPING if incl_ship else AmountBasis.NET_EXCL_SHIPPING
            basis_txt = "bao gồm phí giao hàng" if incl_ship else "tiền thực trả"
            first_bank = j % 3 == 0
            bank_txt = "liên kết ngân hàng lần đầu" if first_bank else "đã xác thực eKYC"
            text = (
                f"Áp dụng từ ngày 0 đến hết 23:59 ngày thứ {end_d} cho khách {bank_txt}: "
                f"hoàn {_fmt_amt(rew_amt, j)} cho đơn từ {_fmt_amt(min_amt, j + 1)} ({basis_txt}). "
                "Nếu hoàn trả bất kỳ phần nào sẽ thu hồi toàn bộ tiền thưởng."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    require_kyc=not first_bank,
                    allowed_linked_bank_statuses=(
                        [LinkedBankStatus.LINKED_FIRST_TIME]
                        if first_bank
                        else list(LinkedBankStatus)
                    ),
                    min_amount=min_amt,
                    threshold_basis=basis,
                    start_day=0,
                    end_day=end_d,
                    end_day_inclusive=True,
                ),
                reward=RewardFormula(fixed_amount=rew_amt, reward_basis=basis),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    clawback_policy=ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
                ),
            )
            spec_c = spec_p.model_copy(deep=True)

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.EQUIVALENT, f"{cid} expected EQUIVALENT"
        compiled_check = compile_deterministic_vi(text, campaign_id=cid)
        ver_comp = verify_equivalence(compiled_check, spec_c, max_horizon=3)
        assert ver_comp.is_equivalent, f"{cid} compiled mismatch: {ver_comp.risk_type}"
        amb_check = detect_ambiguities(compiled_check)
        assert len(amb_check) == 0, f"{cid} unexpected ambiguity: {[q.pattern_code for q in amb_check]}"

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
    # 2. 60 BROKEN PROMISE CASES (B061_BP .. B120_BP) — 6 bug families x 10 unique
    # -------------------------------------------------------------------------
    for i in range(60):
        cid = f"B{61 + i:03d}_BP"
        fam = i // 10
        j = i % 10
        min_amt = min_pool[j]
        rew_amt = rew_pool[(j + fam + 2) % len(rew_pool)]
        cats = cat_pairs[(j + fam) % len(cat_pairs)]
        cat_txt = " hoặc ".join(_CAT_VI[c] for c in cats)
        src = src_single[(j + fam) % len(src_single)]

        if fam == 0:
            # GT instead of GTE (mixing standard phrasing & double-negation phrasing!)
            if j % 2 == 0:
                text = (
                    f"Hoàn ngay {_fmt_amt(rew_amt, j)} cho đơn hàng {cat_txt} có tiền thực trả "
                    f"đạt từ {_fmt_amt(min_amt, j)} trở lên. Khôi phục lượt khi hoàn đơn toàn bộ."
                )
            else:
                text = (
                    f"Ưu đãi {cat_txt}: hoàn {_fmt_amt(rew_amt, j)}. Không áp dụng cho giao dịch "
                    f"dưới {_fmt_amt(min_amt, j + 1)} (tính trên tiền thực trả). "
                    "Khôi phục lượt khi hoàn đơn toàn bộ."
                )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    threshold_op=ComparisonOp.GTE,
                    allowed_categories=cats,
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.threshold_op = ComparisonOp.GT

        elif fam == 1:
            # GROSS or NET_INCL_SHIPPING promised, NET_EXCL_SHIPPING configured
            use_ship = j % 2 == 1
            basis_p = AmountBasis.NET_INCL_SHIPPING if use_ship else AmountBasis.GROSS
            if use_ship:
                text = (
                    f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} thanh toán bằng {_SRC_VI[src]} "
                    f"đạt từ {_fmt_amt(min_amt, j)} (bao gồm phí giao hàng). "
                    "Khôi phục lượt nếu hoàn đơn toàn bộ."
                )
            else:
                text = (
                    f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} có tổng giá trị sản phẩm "
                    f"trước khi trừ mã giảm đạt từ {_fmt_amt(min_amt, j)} thanh toán qua {_SRC_VI[src]}. "
                    "Khôi phục lượt nếu hoàn đơn toàn bộ."
                )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    threshold_basis=basis_p,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(fixed_amount=rew_amt, reward_basis=basis_p),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.threshold_basis = AmountBasis.NET_EXCL_SHIPPING
            spec_c.reward.reward_basis = AmountBasis.NET_EXCL_SHIPPING

        elif fam == 2:
            # Cancelled order #1 burns newbie promo (`FIRST_SUCCESSFUL_TX` vs `FIRST_ATTEMPTED_TX`)
            req_kyc = j % 2 == 0
            kyc_txt = " đã xác thực eKYC" if req_kyc else ""
            text = (
                f"Dành cho khách hàng mới{kyc_txt}: tặng {_fmt_amt(rew_amt, j)} cho giao dịch "
                f"thanh toán thành công đầu tiên đạt từ {_fmt_amt(min_amt, j)} tại {cat_txt} "
                f"qua {_SRC_VI[src]}."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    require_new_user=True,
                    require_kyc=req_kyc,
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_ATTEMPTED_TX

        elif fam == 3:
            # Off-by-one end_day_inclusive OR end_minute_inclusive
            if j < 5:
                end_d = 4 + j * 3
                text = (
                    f"Áp dụng từ ngày 0 đến hết 23:59 ngày thứ {end_d}: hoàn {_fmt_amt(rew_amt, j)} "
                    f"cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)}. Khôi phục lượt khi hoàn đơn."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        allowed_categories=cats,
                        start_day=0,
                        end_day=end_d,
                        end_day_inclusive=True,
                    ),
                    reward=RewardFormula(fixed_amount=rew_amt),
                    caps_and_lifecycle=CapAndLifecyclePolicy(
                        quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.eligibility.end_day_inclusive = False
            else:
                w_start, w_end, w_str = windows[j]
                text = (
                    f"Khung giờ vàng {w_str} theo thời điểm thanh toán: hoàn {_fmt_amt(rew_amt, j)} "
                    f"cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)} bằng {_SRC_VI[src]}. "
                    "Khôi phục lượt khi hoàn đơn toàn bộ."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        allowed_categories=cats,
                        allowed_payment_sources=[src],
                        time_reference_mode=TimeReferenceMode.PAID_TIME,
                        daily_window_start_minute=w_start,
                        daily_window_end_minute=w_end,
                        end_minute_inclusive=True,
                    ),
                    reward=RewardFormula(fixed_amount=rew_amt),
                    caps_and_lifecycle=CapAndLifecyclePolicy(
                        quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.eligibility.end_minute_inclusive = False

        elif fam == 4:
            # CLIP vs REJECT_IF_EXCEEDS on cumulative monetary cap (reachable at K=2!)
            tot_cap = rew_amt + (rew_amt // 2)
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)}, "
                f"tối đa 3 lượt toàn chương trình, tổng tiền hoàn tích lũy tối đa "
                f"{_fmt_amt(tot_cap, j + 1)} (hoàn phần hạn mức còn dư)."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(min_amount=min_amt, allowed_categories=cats),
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

        else:
            # Quota-restore broken (5 cases) + Percentage rounding loss (5 cases)
            if j < 5:
                text = (
                    f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)} "
                    f"bằng {_SRC_VI[src]}. Tối đa 1 lượt toàn chương trình. "
                    "Khôi phục lượt ưu đãi nếu khách hoàn đơn toàn bộ."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        allowed_categories=cats,
                        allowed_payment_sources=[src],
                    ),
                    reward=RewardFormula(fixed_amount=rew_amt),
                    caps_and_lifecycle=CapAndLifecyclePolicy(
                        max_uses_campaign=1,
                        quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.caps_and_lifecycle.quota_consumption_mode = (
                    QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE
                )
            else:
                rate = rate_pool[j]
                cap = max(rew_amt + 30_000, ((min_amt * rate) // 10_000) + 50_000)
                text = (
                    f"Hoàn {rate // 100}% tối đa {_fmt_amt(cap, j)} cho đơn {cat_txt} từ "
                    f"{_fmt_amt(min_amt, j)} thanh toán bằng {_SRC_VI[src]} (làm tròn gần nhất)."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        allowed_categories=cats,
                        allowed_payment_sources=[src],
                    ),
                    reward=RewardFormula(
                        reward_type=RewardType.PERCENTAGE,
                        rate_bps=rate,
                        per_tx_cap=cap,
                        rounding_mode=RoundingMode.ROUND_HALF_UP,
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.reward.rounding_mode = RoundingMode.FLOOR_THOUSAND

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.BROKEN_PROMISE, f"{cid} got {ver.risk_type}"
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
    # 3. 50 PROMO EXPLOIT CASES (B121_EX .. B170_EX) — 5 exploit families x 10 unique
    # -------------------------------------------------------------------------
    for i in range(50):
        cid = f"B{121 + i:03d}_EX"
        fam = i // 10
        j = i % 10
        min_amt = min_pool[j]
        rew_amt = rew_pool[(j + fam + 4) % len(rew_pool)]
        cats = cat_pairs[(j + fam) % len(cat_pairs)]
        cat_txt = " hoặc ".join(_CAT_VI[c] for c in cats)
        src = src_single[(j + fam) % len(src_single)]

        if fam == 0:
            # Signature MoMo exploit: FIRST_SUCCESSFUL_TX promised, FIRST_QUALIFYING configured
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} nếu giao dịch thanh toán thành công đầu tiên tại "
                f"{cat_txt} đạt từ {_fmt_amt(min_amt, j)} qua {_SRC_VI[src]}. "
                "Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=min_amt,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_QUALIFYING

        elif fam == 1:
            # Partial refund clawback loophole (RECOMPUTE or FULL_ANY vs FULL_ONLY or NONE)
            strict_any = j % 2 == 1
            cb_p = (
                ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
                if strict_any
                else ClawbackPolicy.RECOMPUTE_ON_REMAINING
            )
            cb_c = (
                ClawbackPolicy.NONE_KEEP_ALL
                if j % 3 == 0
                else ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
            )
            cb_txt = (
                "Hoàn/trả hàng bất kỳ phần nào sẽ thu hồi toàn bộ tiền thưởng."
                if strict_any
                else "Hoàn/trả hàng một phần hoặc toàn bộ làm giá trị còn lại dưới ngưỡng sẽ thu hồi thưởng."
            )
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)} "
                f"qua {_SRC_VI[src]}. {cb_txt}"
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(fixed_amount=rew_amt),
                caps_and_lifecycle=CapAndLifecyclePolicy(clawback_policy=cb_p),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.caps_and_lifecycle.clawback_policy = cb_c

        elif fam == 2:
            # Forgot category exclusion (5 cases) OR forgot payment-source exclusion (5 cases)
            if j < 5:
                excl_sets = [
                    (TxCategory.TELECOM_TOPUP, TxCategory.P2P_TRANSFER),
                    (TxCategory.BILL_ELECTRIC, TxCategory.BILL_WATER),
                    (TxCategory.P2P_TRANSFER,),
                    (TxCategory.TELECOM_TOPUP,),
                    (TxCategory.BILL_ELECTRIC, TxCategory.P2P_TRANSFER),
                ]
                excls = excl_sets[j]
                allowed = [c for c in ALL_CATEGORIES if c not in excls]
                excl_txt = " và ".join(_CAT_VI[c] for c in excls)
                text = (
                    f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn từ {_fmt_amt(min_amt, j)}. "
                    f"Không áp dụng cho {excl_txt}. Khôi phục lượt khi hoàn đơn toàn bộ."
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
            else:
                excl_src = src_single[j % len(src_single)]
                allowed_srcs = [s for s in ALL_PAYMENT_SOURCES if s != excl_src]
                text = (
                    f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)}. "
                    f"Không áp dụng thanh toán qua {_SRC_VI[excl_src]}. "
                    "Khôi phục lượt khi hoàn đơn toàn bộ."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(
                        min_amount=min_amt,
                        allowed_categories=cats,
                        allowed_payment_sources=allowed_srcs,
                    ),
                    reward=RewardFormula(fixed_amount=rew_amt),
                    caps_and_lifecycle=CapAndLifecyclePolicy(
                        quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.eligibility.allowed_payment_sources = list(ALL_PAYMENT_SOURCES)

        elif fam == 3:
            # Missing per_tx_cap on percentage cashback
            rate = rate_pool[j]
            cap = rew_amt
            rmode = round_modes[j % len(round_modes)]
            text = (
                f"Hoàn {rate // 100}% tối đa {_fmt_amt(cap, j)} cho đơn {cat_txt} từ "
                f"{_fmt_amt(min_amt, j)} thanh toán bằng {_SRC_VI[src]} ({_ROUND_VI[rmode]})."
            )
            spec_p = CampaignSpec(
                campaign_id=f"{cid}_p",
                eligibility=EligibilityRule(
                    min_amount=min_amt,
                    allowed_categories=cats,
                    allowed_payment_sources=[src],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=rate,
                    per_tx_cap=cap,
                    rounding_mode=rmode,
                ),
            )
            spec_c = spec_p.model_copy(deep=True)
            spec_c.reward.per_tx_cap = None

        else:
            # Missing campaign cap (5 cases) OR missing non-stacking / eKYC guard (5 cases)
            if j < 5:
                text = (
                    f"Mỗi khách hàng được hoàn {_fmt_amt(rew_amt, j)} duy nhất 01 lần trong suốt "
                    f"chương trình cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)} (tối đa 1 lượt/ngày)."
                )
                spec_p = CampaignSpec(
                    campaign_id=f"{cid}_p",
                    eligibility=EligibilityRule(min_amount=min_amt, allowed_categories=cats),
                    reward=RewardFormula(fixed_amount=rew_amt),
                    caps_and_lifecycle=CapAndLifecyclePolicy(
                        max_uses_per_day=1, max_uses_campaign=1
                    ),
                )
                spec_c = spec_p.model_copy(deep=True)
                spec_c.caps_and_lifecycle.max_uses_campaign = 3
            else:
                is_kyc_bug = j % 2 == 0
                if is_kyc_bug:
                    text = (
                        f"Dành cho tài khoản đã xác thực eKYC: hoàn {_fmt_amt(rew_amt, j)} cho "
                        f"đơn {cat_txt} từ {_fmt_amt(min_amt, j)} qua {_SRC_VI[src]}. "
                        "Khôi phục lượt khi hoàn đơn toàn bộ."
                    )
                    spec_p = CampaignSpec(
                        campaign_id=f"{cid}_p",
                        eligibility=EligibilityRule(
                            require_kyc=True,
                            min_amount=min_amt,
                            allowed_categories=cats,
                            allowed_payment_sources=[src],
                        ),
                        reward=RewardFormula(fixed_amount=rew_amt),
                        caps_and_lifecycle=CapAndLifecyclePolicy(
                            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                        ),
                    )
                    spec_c = spec_p.model_copy(deep=True)
                    spec_c.eligibility.require_kyc = False
                else:
                    text = (
                        f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} từ {_fmt_amt(min_amt, j)} "
                        f"qua {_SRC_VI[src]}. Không áp dụng đồng thời với ưu đãi khác. "
                        "Khôi phục lượt khi hoàn đơn toàn bộ."
                    )
                    spec_p = CampaignSpec(
                        campaign_id=f"{cid}_p",
                        eligibility=EligibilityRule(
                            min_amount=min_amt,
                            allowed_categories=cats,
                            allowed_payment_sources=[src],
                            allow_stacking_other_promos=False,
                        ),
                        reward=RewardFormula(fixed_amount=rew_amt),
                        caps_and_lifecycle=CapAndLifecyclePolicy(
                            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                        ),
                    )
                    spec_c = spec_p.model_copy(deep=True)
                    spec_c.eligibility.allow_stacking_other_promos = True

        ver = verify_equivalence(spec_p, spec_c, max_horizon=3)
        assert ver.risk_type == DiscrepancyRiskType.PROMO_EXPLOIT, f"{cid} got {ver.risk_type}"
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
    # 4. 30 GENUINELY AMBIGUOUS CASES (B171_AMB .. B200_AMB) — 6 patterns x 5 unique
    # -------------------------------------------------------------------------
    for i in range(30):
        cid = f"B{171 + i:03d}_AMB"
        pat = i // 5
        j = i % 5
        min_amt = min_pool[j + pat % 5]
        rew_amt = rew_pool[j + (pat % 4)]
        cats = cat_pairs[(j + pat * 2) % len(cat_pairs)]
        cat_txt = " hoặc ".join(_CAT_VI[c] for c in cats)
        src = src_single[(j + pat) % len(src_single)]

        if pat == 0:
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn đầu tiên từ {_fmt_amt(min_amt, j)} "
                f"tại {cat_txt} thanh toán bằng {_SRC_VI[src]}."
            )
            expected_code = "AMB_FIRST_ORDER_SCOPE"
        elif pat == 1:
            _, _, w_str = windows[j + 1]
            text = (
                f"Flash Sale khung giờ {w_str}: hoàn {_fmt_amt(rew_amt, j)} cho giao dịch "
                f"thanh toán thành công đầu tiên tại {cat_txt} đạt thực trả từ "
                f"{_fmt_amt(min_amt, j)}. Nếu đơn đầu dưới ngưỡng ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên phần còn lại."
            )
            expected_code = "AMB_TIME_REFERENCE_FLASH_SALE"
        elif pat == 2:
            end_d = 4 + j * 2
            text = (
                f"Áp dụng từ ngày 0 đến ngày thứ {end_d}: hoàn {_fmt_amt(rew_amt, j)} cho "
                f"giao dịch thanh toán thành công đầu tiên tại {cat_txt} đạt thực trả từ "
                f"{_fmt_amt(min_amt, j)}. Nếu đơn đầu dưới ngưỡng ưu đãi kết thúc. "
                "Hoàn/trả hàng tính lại trên phần còn lại."
            )
            expected_code = "AMB_END_DATE_INCLUSIVITY"
        elif pat == 3:
            text = (
                f"Hoàn {_fmt_amt(rew_amt, j)} cho đơn {cat_txt} đạt thực trả từ "
                f"{_fmt_amt(min_amt, j)} bằng {_SRC_VI[src]}. Tối đa 2 lượt toàn chương trình. "
                "Nếu phát sinh trả hàng sẽ xử lý ưu đãi theo quy định."
            )
            expected_code = "AMB_REFUND_CLAWBACK"
        elif pat == 4:
            text = (
                f"Tặng {_fmt_amt(rew_amt, j)} cho đơn hàng {cat_txt} từ {_fmt_amt(min_amt, j)} "
                f"thanh toán qua {_SRC_VI[src]}. Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            expected_code = "AMB_THRESHOLD_BASIS_DISCOUNT"
        else:
            rate = rate_pool[j]
            cap = rew_amt + 20_000
            text = (
                f"Hoàn {rate // 100}% tối đa {_fmt_amt(cap, j)} cho đơn {cat_txt} đạt thực trả "
                f"từ {_fmt_amt(min_amt, j)} thanh toán qua {_SRC_VI[src]}. "
                "Hoàn/trả hàng tính lại trên giá trị còn lại."
            )
            expected_code = "AMB_PERCENTAGE_ROUNDING"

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
    unique_texts = {str(r["promise_text_vi"]) for r in records}
    unique_pairs = {
        (
            str(r["split"]),
            _semantic_fingerprint(CampaignSpec.model_validate(r["ground_truth_promise_spec"])),
            _semantic_fingerprint(CampaignSpec.model_validate(r["config_spec"])),
        )
        for r in records
    }
    assert len(unique_texts) == 200, f"Expected 200 unique texts, got {len(unique_texts)}"
    assert len(unique_pairs) == 200, f"Expected 200 unique semantic pairs, got {len(unique_pairs)}"

    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    out = generate_benchmark_200()
    print(f"Generated 200/200 UNIQUE Z3-verified benchmark cases -> {out}")
