"""Independent Pure-Python Reference Interpreter (`ReferenceInterpreter`) for `PromoIR`.

This module serves as the zero-Z3 executable specification (Ground-Truth Oracle).
Every counterexample synthesized by Z3 MUST pass independent re-execution through
`evaluate_campaign` before being reported to the user, guaranteeing a 0.00% mathematical
false-positive rate.

Strict 6-Stage Evaluation Order per Transaction `e_i` (invariant shared with Z3Compiler):
1. Checkout Eligibility Gate (customer profile, order sequence mode, amount threshold,
   category, payment source, partner whitelist, stacking rule, day/minute window).
2. Usage Quota Gate (`FIRST_QUALIFYING`, `max_uses_per_day`, `max_uses_campaign`).
3. Single-Transaction Formula (`FIXED`, `PERCENTAGE`, `TIERED` + integer rounding +
   `per_tx_cap` + `cap_at_net_paid`).
4. Cumulative Per-User Monetary Cap (`CLIP` vs `REJECT_IF_EXCEEDS`).
5. Post-Settlement Refund Clawback (`NONE_KEEP_ALL`, `CLAWBACK_FULL_REFUND_ONLY`,
   `FULL_CLAWBACK_ANY_REFUND`, `RECOMPUTE_ON_REMAINING` bounded by `initial_granted`).
6. Quota Accounting Update (`CONSUME_ON_PAID_NO_RESTORE` vs `RESTORE_ON_FULL_CLAWBACK`).
"""

from __future__ import annotations

from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    ClawbackPolicy,
    ComparisonOp,
    CustomerProfile,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PayoutTrace,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxEvent,
    TxPayoutStep,
    TxStatus,
    validate_chronological_history,
)


def check_comparison(value: int, threshold: int, op: ComparisonOp) -> bool:
    """Evaluate `value >= threshold` (`GTE`) or `value > threshold` (`GT`)."""
    if op == ComparisonOp.GTE:
        return value >= threshold
    return value > threshold


def apply_percentage_rounding(amount: int, rate_bps: int, mode: RoundingMode) -> int:
    """Compute integer VND percentage payout (`amount * rate_bps / 10_000`).

    Precondition: `amount >= 0` and `rate_bps >= 0`.
    """
    if amount <= 0 or rate_bps <= 0:
        return 0
    numerator = amount * rate_bps
    if mode == RoundingMode.FLOOR:
        return numerator // 10_000
    if mode == RoundingMode.ROUND_HALF_UP:
        return (numerator + 5_000) // 10_000
    # FLOOR_THOUSAND: floor to VND, then floor down to nearest 1,000 VND
    vnd_floored = numerator // 10_000
    return (vnd_floored // 1_000) * 1_000


def compute_formula_reward(
    reward: RewardFormula,
    basis_amount: int,
    net_paid_excl_shipping: int,
) -> int:
    """Compute single-transaction payout from `RewardFormula` on non-negative integer inputs."""
    safe_basis = max(0, basis_amount)
    safe_net_paid = max(0, net_paid_excl_shipping)

    if reward.reward_type == RewardType.FIXED:
        raw = reward.fixed_amount
    elif reward.reward_type == RewardType.PERCENTAGE:
        raw = apply_percentage_rounding(safe_basis, reward.rate_bps, reward.rounding_mode)
    else:
        # TIERED: highest matching bracket wins (brackets are strictly increasing in min_amount)
        raw = 0
        for bracket in reversed(reward.tiers):
            if check_comparison(safe_basis, bracket.min_amount, bracket.threshold_op):
                if bracket.tier_reward_type == "FIXED":
                    tier_val = bracket.fixed_amount
                else:
                    tier_val = apply_percentage_rounding(
                        safe_basis, bracket.rate_bps, reward.rounding_mode
                    )
                if bracket.tier_cap is not None:
                    tier_val = min(tier_val, bracket.tier_cap)
                raw = tier_val
                break

    if reward.per_tx_cap is not None:
        raw = min(raw, reward.per_tx_cap)
    if reward.cap_at_net_paid:
        raw = min(raw, safe_net_paid)
    return max(0, raw)


def _event_day_and_minute(tx: TxEvent, mode: TimeReferenceMode) -> tuple[int, int]:
    """Return `(day_index, minute_of_day)` according to `TimeReferenceMode`."""
    if mode == TimeReferenceMode.CREATED_TIME:
        return tx.created_day, tx.created_minute
    return tx.paid_day, tx.paid_minute


def evaluate_campaign(
    spec: CampaignSpec,
    customer: CustomerProfile,
    transactions: list[TxEvent],
) -> PayoutTrace:
    """deterministically evaluate `spec` over `(customer, transactions)`."""
    validate_chronological_history(transactions)

    elig = spec.eligibility
    reward = spec.reward
    caps = spec.caps_and_lifecycle

    # Static customer-profile checks
    customer_reasons: list[str] = []
    if elig.require_new_user and not customer.is_new_user:
        customer_reasons.append("Khách hàng không phải người dùng mới.")
    if elig.require_kyc and not customer.kyc_verified:
        customer_reasons.append("Tài khoản chưa xác thực eKYC.")
    if customer.linked_bank_status not in elig.allowed_linked_bank_statuses:
        customer_reasons.append(
            f"Trạng thái liên kết ngân hàng ({customer.linked_bank_status}) không hợp lệ."
        )
    if customer.segment not in elig.allowed_segments:
        customer_reasons.append(f"Phân khúc khách hàng ({customer.segment}) không thuộc đối tượng.")
    user_ok = len(customer_reasons) == 0

    steps: list[TxPayoutStep] = []
    # Track per-step quota accounting for subsequent transactions
    quota_active_flags: list[bool] = []
    event_days: list[int] = []
    monetary_counted_amounts: list[int] = []

    prior_paid_tx_count = 0

    for idx, tx in enumerate(transactions):
        ev_day, ev_minute = _event_day_and_minute(tx, elig.time_reference_mode)
        event_days.append(ev_day)
        reasons: list[str] = []

        if tx.status == TxStatus.CANCELLED:
            reasons.append("Đơn hàng đã hủy trước thanh toán (CANCELLED).")
            steps.append(
                TxPayoutStep(
                    tx_index=tx.tx_index,
                    status=tx.status,
                    eligible_at_checkout=False,
                    initial_granted_reward=0,
                    clawed_back_amount=0,
                    final_net_reward=0,
                    rejection_or_adjustment_reasons=reasons,
                )
            )
            quota_active_flags.append(False)
            monetary_counted_amounts.append(0)
            continue

        # Order is paid at checkout (`SUCCESS`, `REFUNDED_FULL`, or `REFUNDED_PARTIAL`)
        current_paid_ordinal = prior_paid_tx_count + 1
        prior_paid_tx_count += 1

        if not user_ok:
            reasons.extend(customer_reasons)

        # Sequence checks that depend on raw order positions
        if elig.order_sequence_mode == OrderSequenceMode.FIRST_ATTEMPTED_TX and idx != 0:
            reasons.append("Không phải đơn khởi tạo đầu tiên của tài khoản (FIRST_ATTEMPTED_TX).")
        elif (
            elig.order_sequence_mode == OrderSequenceMode.FIRST_SUCCESSFUL_TX
            and current_paid_ordinal != 1
        ):
            reasons.append("Không phải đơn thanh toán thành công đầu tiên (FIRST_SUCCESSFUL_TX).")
        elif (
            elig.order_sequence_mode == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX
            and current_paid_ordinal != elig.exact_nth_order
        ):
            reasons.append(
                f"Chỉ áp dụng cho đơn thành công thứ {elig.exact_nth_order} "
                f"(đây là đơn thành công thứ {current_paid_ordinal})."
            )

        # Transaction attribute & threshold checks
        thresh_val = tx.amount_for_basis(elig.threshold_basis)
        if not check_comparison(thresh_val, elig.min_amount, elig.threshold_op):
            op_symbol = ">=" if elig.threshold_op == ComparisonOp.GTE else ">"
            reasons.append(
                f"Giá trị xét ngưỡng ({thresh_val:,}đ theo {elig.threshold_basis}) "
                f"không đạt điều kiện {op_symbol} {elig.min_amount:,}đ."
            )

        if tx.category not in elig.allowed_categories:
            reasons.append(f"Danh mục {tx.category} không nằm trong phạm vi ưu đãi.")

        if tx.payment_source not in elig.allowed_payment_sources:
            reasons.append(f"Nguồn tiền {tx.payment_source} không được áp dụng.")

        if elig.require_partner_whitelist and not tx.merchant_whitelisted:
            reasons.append("Đối tác không nằm trong danh sách cửa hàng áp dụng.")

        if not elig.allow_stacking_other_promos and tx.has_other_promo:
            reasons.append("Không được áp dụng đồng thời cùng chương trình khuyến mãi khác.")

        # Day window check
        day_end_ok = ev_day <= elig.end_day if elig.end_day_inclusive else ev_day < elig.end_day
        if not (elig.start_day <= ev_day and day_end_ok):
            reasons.append(f"Ngày ghi nhận ({ev_day}) nằm ngoài thời hạn chiến dịch.")

        # Daily minute window check
        min_end_ok = (
            ev_minute <= elig.daily_window_end_minute
            if elig.end_minute_inclusive
            else ev_minute < elig.daily_window_end_minute
        )
        if not (elig.daily_window_start_minute <= ev_minute and min_end_ok):
            reasons.append(f"Thời điểm ghi nhận (phút {ev_minute}) nằm ngoài khung giờ ưu đãi.")

        # Quota gates over prior transactions
        prior_campaign_uses = sum(1 for active in quota_active_flags if active)
        prior_same_day_uses = sum(
            1 for j, active in enumerate(quota_active_flags) if active and event_days[j] == ev_day
        )

        if (
            elig.order_sequence_mode == OrderSequenceMode.FIRST_QUALIFYING
            and prior_campaign_uses >= 1
        ):
            reasons.append("Đã sử dụng quyền ưu đãi ở đơn đạt chuẩn trước đó (FIRST_QUALIFYING).")

        if caps.max_uses_per_day is not None and prior_same_day_uses >= caps.max_uses_per_day:
            reasons.append(f"Đã chạm giới hạn {caps.max_uses_per_day} lượt ưu đãi trong ngày.")

        if caps.max_uses_campaign is not None and prior_campaign_uses >= caps.max_uses_campaign:
            reasons.append(
                f"Đã chạm giới hạn {caps.max_uses_campaign} lượt ưu đãi toàn chiến dịch."
            )

        eligible_at_checkout = len(reasons) == 0
        initial_granted = 0

        if eligible_at_checkout:
            candidate = compute_formula_reward(
                reward=reward,
                basis_amount=tx.amount_for_basis(reward.reward_basis),
                net_paid_excl_shipping=tx.net_excl_shipping,
            )
            if caps.max_total_reward_per_user is not None:
                prior_monetary = sum(monetary_counted_amounts)
                rem_budget = max(0, caps.max_total_reward_per_user - prior_monetary)
                if caps.monetary_cap_behavior == MonetaryCapBehavior.CLIP:
                    if candidate > rem_budget:
                        reasons.append(
                            f"Cắt phần thưởng từ {candidate:,}đ xuống hạn mức còn lại "
                            f"{rem_budget:,}đ."
                        )
                    initial_granted = min(candidate, rem_budget)
                else:
                    if candidate > rem_budget:
                        reasons.append(
                            f"Từ chối thưởng ({candidate:,}đ) do vượt hạn mức tổng còn lại "
                            f"({rem_budget:,}đ)."
                        )
                        initial_granted = 0
                    else:
                        initial_granted = candidate
            else:
                initial_granted = candidate

        # Stage 5: Post-settlement refund clawback
        final_net = initial_granted
        if initial_granted > 0 and tx.status in (
            TxStatus.REFUNDED_FULL,
            TxStatus.REFUNDED_PARTIAL,
        ):
            policy = caps.clawback_policy
            if policy == ClawbackPolicy.NONE_KEEP_ALL:
                final_net = initial_granted
                reasons.append(
                    "Đơn phát sinh hoàn tiền nhưng cấu hình không thu hồi thưởng (NONE_KEEP_ALL)."
                )
            elif policy == ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND:
                final_net = 0
                reasons.append("Thu hồi 100% tiền thưởng do đơn phát sinh hoàn trả.")
            elif policy == ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY:
                if tx.status == TxStatus.REFUNDED_FULL:
                    final_net = 0
                    reasons.append("Thu hồi 100% tiền thưởng do hoàn đơn toàn bộ.")
                else:
                    final_net = initial_granted
                    reasons.append(
                        "Hoàn tiền một phần nhưng cấu hình chỉ thu hồi khi hoàn toàn bộ."
                    )
            else:
                # RECOMPUTE_ON_REMAINING
                if tx.status == TxStatus.REFUNDED_FULL:
                    final_net = 0
                    reasons.append("Hoàn đơn toàn bộ: giá trị đơn còn lại = 0đ, thu hồi thưởng.")
                else:
                    rem_thresh = tx.remaining_amount_for_basis(elig.threshold_basis)
                    if not check_comparison(rem_thresh, elig.min_amount, elig.threshold_op):
                        final_net = 0
                        reasons.append(
                            f"Sau hoàn một phần, giá trị còn lại ({rem_thresh:,}đ) tụt dưới "
                            f"ngưỡng {elig.min_amount:,}đ -> thu hồi toàn bộ thưởng."
                        )
                    else:
                        rem_reward_basis = tx.remaining_amount_for_basis(reward.reward_basis)
                        rem_net_paid = tx.remaining_amount_for_basis(AmountBasis.NET_EXCL_SHIPPING)
                        recomputed = compute_formula_reward(
                            reward=reward,
                            basis_amount=rem_reward_basis,
                            net_paid_excl_shipping=rem_net_paid,
                        )
                        final_net = min(initial_granted, recomputed)
                        if final_net < initial_granted:
                            reasons.append(
                                f"Tính lại thưởng trên phần đơn còn lại: giữ {final_net:,}đ, "
                                f"thu hồi {initial_granted - final_net:,}đ."
                            )

        clawed_back = initial_granted - final_net

        # Stage 6: Quota accounting for subsequent orders
        if caps.quota_consumption_mode == QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE:
            quota_active_flags.append(initial_granted > 0)
            monetary_counted_amounts.append(initial_granted)
        else:
            quota_active_flags.append(final_net > 0)
            monetary_counted_amounts.append(final_net)

        steps.append(
            TxPayoutStep(
                tx_index=tx.tx_index,
                status=tx.status,
                eligible_at_checkout=eligible_at_checkout,
                initial_granted_reward=initial_granted,
                clawed_back_amount=clawed_back,
                final_net_reward=final_net,
                rejection_or_adjustment_reasons=reasons,
            )
        )

    return PayoutTrace(
        total_initial_granted=sum(s.initial_granted_reward for s in steps),
        total_clawed_back=sum(s.clawed_back_amount for s in steps),
        total_final_reward=sum(s.final_net_reward for s in steps),
        steps=steps,
    )
