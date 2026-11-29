"""Minimal & Human-Readable Counterexample Synthesizer (`P1.4`).

Uses progressive bounded model checking (`K = 1..max_horizon`) coupled with `z3.Optimize`
lexicographic/weighted soft constraints (minimal causal diff + mixed-radix round VND),
explicit `z3.unknown` timeout separation, horizon-sufficiency checking against usage/monetary
caps, and mandatory cross-verification against `ReferenceInterpreter`.
"""

from __future__ import annotations

import time
from typing import Literal

import z3

from app.engine.interpreter import evaluate_campaign
from app.engine.z3_compiler import (
    CATEGORY_ORDER,
    LINKED_BANK_ORDER,
    SEGMENT_ORDER,
    SOURCE_ORDER,
    STATUS_ORDER,
    SymbolicWorld,
    compile_campaign_spec,
    enum_to_code,
)
from app.schema.promo_ir import (
    CampaignSpec,
    CounterexampleWitness,
    DiscrepancyRiskType,
    EquivalenceVerificationResult,
    LinkedBankStatus,
    OrderSequenceMode,
    PaymentSource,
    RewardType,
    TxCategory,
    TxStatus,
    UserSegment,
)


def compute_required_min_horizon(promise_spec: CampaignSpec, config_spec: CampaignSpec) -> int:
    """Compute the minimum transaction horizon `K` required to expose cap/sequence divergences.

    Example: If Promise allows `max_uses_campaign = 4` and Config allows `max_uses_campaign = 5`,
    diverging histories require at least `min(4, 5) + 1 = 5` transactions. Checking only `K = 4`
    cannot witness the 5th order, so any `K < 5` check WITHOUT counterexample MUST be marked
    `INCONCLUSIVE_HORIZON_EXCEEDED` rather than falsely claiming full equivalence!
    """
    req_k = 1
    p_el, c_el = promise_spec.eligibility, config_spec.eligibility
    p_cp, c_cp = promise_spec.caps_and_lifecycle, config_spec.caps_and_lifecycle

    if p_el.order_sequence_mode == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX:
        req_k = max(req_k, p_el.exact_nth_order)
    if c_el.order_sequence_mode == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX:
        req_k = max(req_k, c_el.exact_nth_order)

    if p_cp.max_uses_campaign != c_cp.max_uses_campaign:
        low_camp = min(
            p_cp.max_uses_campaign if p_cp.max_uses_campaign is not None else 999,
            c_cp.max_uses_campaign if c_cp.max_uses_campaign is not None else 999,
        )
        req_k = max(req_k, low_camp + 1)

    if p_cp.max_uses_per_day != c_cp.max_uses_per_day:
        low_day = min(
            p_cp.max_uses_per_day if p_cp.max_uses_per_day is not None else 999,
            c_cp.max_uses_per_day if c_cp.max_uses_per_day is not None else 999,
        )
        req_k = max(req_k, low_day + 1)

    if p_cp.max_total_reward_per_user != c_cp.max_total_reward_per_user:
        low_tot = min(
            p_cp.max_total_reward_per_user if p_cp.max_total_reward_per_user is not None else 10**9,
            c_cp.max_total_reward_per_user if c_cp.max_total_reward_per_user is not None else 10**9,
        )
        # Estimate single-tx max payout to bound minimum orders needed to hit cumulative cap
        single_cap = 0
        for rw in (promise_spec.reward, config_spec.reward):
            if rw.reward_type == RewardType.FIXED and rw.fixed_amount > 0:
                single_cap = max(single_cap, rw.fixed_amount)
            elif rw.per_tx_cap is not None and rw.per_tx_cap > 0:
                single_cap = max(single_cap, rw.per_tx_cap)
        if single_cap > 0 and low_tot < 10**9:
            req_k = max(req_k, (low_tot // single_cap) + 1)

    return req_k


def _add_human_readability_soft_constraints(opt: z3.Optimize, world: SymbolicWorld) -> None:
    """Guide `z3.Optimize` toward clean, minimal-noise, round-VND witnesses."""
    opt.add_soft(world.is_new_user == world.bval(True), weight=8)
    opt.add_soft(world.kyc_verified == world.bval(True), weight=8)
    opt.add_soft(
        world.linked_bank_code
        == world.ival(enum_to_code(LinkedBankStatus.LINKED_EXISTING, LINKED_BANK_ORDER)),
        weight=6,
    )
    opt.add_soft(
        world.segment_code == world.ival(enum_to_code(UserSegment.STANDARD, SEGMENT_ORDER)),
        weight=6,
    )

    success_code = enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)
    ecom_code = enum_to_code(TxCategory.ECOMMERCE, CATEGORY_ORDER)
    wallet_code = enum_to_code(PaymentSource.MOMO_WALLET, SOURCE_ORDER)
    zero = world.ival(0)

    for idx, tx in enumerate(world.txs):
        opt.add_soft(tx.status_code == world.ival(success_code), weight=30)
        opt.add_soft(tx.other_discount == zero, weight=22)
        opt.add_soft(tx.shipping_fee == zero, weight=22)
        opt.add_soft(tx.payment_lag_minutes == zero, weight=20)
        opt.add_soft(tx.has_other_promo == world.bval(False), weight=18)
        opt.add_soft(tx.merchant_whitelisted == world.bval(True), weight=18)

        opt.add_soft(tx.created_day == zero, weight=8)
        opt.add_soft(tx.created_minute == world.ival(720 + idx * 10), weight=5)
        opt.add_soft(tx.category_code == world.ival(ecom_code), weight=5)
        opt.add_soft(tx.source_code == world.ival(wallet_code), weight=5)

        opt.add_soft(tx.gross_d1 == zero, weight=18)
        opt.add_soft(
            z3.And(tx.gross_d1 == zero, tx.gross_d1k == zero),
            weight=10,
        )
        opt.add_soft(
            z3.And(
                tx.gross_d1 == zero,
                tx.gross_d1k == zero,
                tx.gross_d10k == zero,
            ),
            weight=5,
        )
        opt.add_soft(tx.gross_amount >= world.ival(50_000), weight=6)
        opt.add_soft(tx.gross_amount <= world.ival(1_000_000), weight=6)

        opt.add_soft(tx.disc_rem_1k == zero, weight=10)
        opt.add_soft(tx.refund_rem_1k == zero, weight=10)


def _solve_witness_for_direction(
    world: SymbolicWorld,
    base_solver: z3.Solver,
    diff_assertion: z3.BoolRef,
    direction: Literal["BROKEN_PROMISE", "PROMO_EXPLOIT"],
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
    optimize_timeout_ms: int,
) -> tuple[CounterexampleWitness | None, bool]:
    """Check feasibility with `z3.Solver`, returning `(witness_or_none, hit_unknown)`."""
    base_solver.push()
    base_solver.add(diff_assertion)
    check_res = base_solver.check()
    if check_res == z3.unsat:
        base_solver.pop()
        return None, False
    if check_res != z3.sat:
        base_solver.pop()
        return None, True
    fallback_model = base_solver.model()
    base_solver.pop()

    # Beautify at this minimal horizon K using `z3.Optimize` on `world.ctx`
    opt = z3.Optimize(ctx=world.ctx)
    opt.set("timeout", optimize_timeout_ms)
    opt.add(*world.constraints)
    opt.add(diff_assertion)
    _add_human_readability_soft_constraints(opt, world)

    opt_res = opt.check()
    chosen_model = opt.model() if opt_res == z3.sat else fallback_model

    customer, transactions = world.extract_model(chosen_model)

    # Mandatory Independent Python Oracle Cross-Check (0% mathematical false positive)
    promise_trace = evaluate_campaign(promise_spec, customer, transactions)
    config_trace = evaluate_campaign(config_spec, customer, transactions)
    delta = promise_trace.total_final_reward - config_trace.total_final_reward

    if direction == "BROKEN_PROMISE" and delta <= 0:
        raise RuntimeError(
            f"Oracle invariant violation: expected promise > config, got delta={delta}"
        )
    if direction == "PROMO_EXPLOIT" and delta >= 0:
        raise RuntimeError(
            f"Oracle invariant violation: expected config > promise, got delta={delta}"
        )

    return (
        CounterexampleWitness(
            direction=direction,
            customer=customer,
            transactions=transactions,
            promise_trace=promise_trace,
            config_trace=config_trace,
            delta_vnd=delta,
            verified_by_python_oracle=True,
        ),
        False,
    )


def verify_equivalence(
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
    max_horizon: int = 4,
    optimize_timeout_ms: int = 250,
    solver_timeout_ms: int = 2_000,
) -> EquivalenceVerificationResult:
    """Verify formal equivalence between `promise_spec` and `config_spec` up to `max_horizon`."""
    if not (1 <= max_horizon <= 6):
        raise ValueError("max_horizon must be between 1 and 6.")

    start_ns = time.perf_counter_ns()
    broken_witness: CounterexampleWitness | None = None
    exploit_witness: CounterexampleWitness | None = None
    saw_solver_unknown = False
    required_k = compute_required_min_horizon(promise_spec, config_spec)

    for k in range(1, max_horizon + 1):
        world = SymbolicWorld(horizon=k, prefix=f"eq_k{k}")
        promise_out = compile_campaign_spec(world, promise_spec)
        config_out = compile_campaign_spec(world, config_spec)

        base_solver = z3.Solver(ctx=world.ctx)
        base_solver.set("timeout", solver_timeout_ms)
        base_solver.add(*world.constraints)

        if broken_witness is None:
            broken_witness, unk_b = _solve_witness_for_direction(
                world=world,
                base_solver=base_solver,
                diff_assertion=promise_out.total_final_reward > config_out.total_final_reward,
                direction="BROKEN_PROMISE",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            saw_solver_unknown = saw_solver_unknown or unk_b

        if exploit_witness is None:
            exploit_witness, unk_e = _solve_witness_for_direction(
                world=world,
                base_solver=base_solver,
                diff_assertion=config_out.total_final_reward > promise_out.total_final_reward,
                direction="PROMO_EXPLOIT",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            saw_solver_unknown = saw_solver_unknown or unk_e

        if broken_witness is not None and exploit_witness is not None:
            break

    elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
    horizon_sufficient = required_k <= max_horizon

    if broken_witness is not None or exploit_witness is not None:
        if broken_witness is not None and exploit_witness is not None:
            risk = DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH
        elif broken_witness is not None:
            risk = DiscrepancyRiskType.BROKEN_PROMISE
        else:
            risk = DiscrepancyRiskType.PROMO_EXPLOIT
        verdict: Literal[
            "EQUIVALENT_WITHIN_K",
            "COUNTEREXAMPLE_FOUND",
            "INCONCLUSIVE_HORIZON_EXCEEDED",
            "SOLVER_TIMEOUT_UNKNOWN",
        ] = "COUNTEREXAMPLE_FOUND"
        is_eq = False
        notice = (
            f"Đã tìm thấy phản ví dụ ngắn nhất trong phạm vi K ≤ {max_horizon} "
            "và đối chứng khớp 100% trên Python Oracle."
        )
    elif saw_solver_unknown:
        risk = DiscrepancyRiskType.EQUIVALENT
        verdict = "SOLVER_TIMEOUT_UNKNOWN"
        is_eq = False
        notice = (
            f"CHƯA ĐỦ KẾT LUẬN: Bộ giải Z3 chạm ngưỡng thời gian chờ ({solver_timeout_ms}ms) "
            f"ở một bước trong K ≤ {max_horizon}. Cần duyệt thủ công trước khi phát hành."
        )
    elif not horizon_sufficient:
        risk = DiscrepancyRiskType.EQUIVALENT
        verdict = "INCONCLUSIVE_HORIZON_EXCEEDED"
        is_eq = False
        notice = (
            f"CHƯA ĐỦ PHẠM VI KẾT LUẬN: Không có sai lệch ở K ≤ {max_horizon}, nhưng chênh lệch "
            f"hạn mức lượt/tổng thưởng yêu cầu kiểm tra tối thiểu K = {required_k} giao dịch. "
            "Không tự động cấp phép phát hành."
        )
    else:
        risk = DiscrepancyRiskType.EQUIVALENT
        verdict = "EQUIVALENT_WITHIN_K"
        is_eq = True
        notice = (
            f"Tương đương toán học trong phạm vi K ≤ {max_horizon} giao dịch "
            "trên 12 chiều dữ liệu PromoIR đã mô hình hóa."
        )

    return EquivalenceVerificationResult(
        is_equivalent=is_eq,
        verdict_status=verdict,
        horizon_sufficient_for_caps=horizon_sufficient,
        required_min_horizon=required_k,
        soundness_notice_vi=notice,
        risk_type=risk,
        max_tx_horizon_checked=max_horizon,
        solve_time_ms=round(elapsed_ms, 2),
        broken_promise_witness=broken_witness,
        promo_exploit_witness=exploit_witness,
    )


def are_specs_distinguishable(
    spec_a: CampaignSpec,
    spec_b: CampaignSpec,
    max_horizon: int = 3,
) -> CounterexampleWitness | None:
    """Fast solver check returning one concrete witness if `spec_a` and `spec_b` differ."""
    res = verify_equivalence(
        promise_spec=spec_a,
        config_spec=spec_b,
        max_horizon=max_horizon,
        optimize_timeout_ms=150,
    )
    return res.broken_promise_witness or res.promo_exploit_witness
