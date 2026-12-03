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
    CompiledCampaignOutputs,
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
    QuotaConsumptionMode,
    RewardType,
    TxCategory,
    TxStatus,
    UserSegment,
)


def _positive_reward_floor(spec: CampaignSpec) -> int:
    """Conservative lower bound for a positive payout before a cumulative cap is applied.

    A variable percentage or net-paid cap can pay as little as one VND. Fixed
    tiers can have different payouts in arbitrary order, so the smallest (also
    after any tier/per-transaction ceiling) controls the safe bound.
    """
    reward = spec.reward
    if reward.cap_at_net_paid:
        return 1
    if reward.reward_type == RewardType.TIERED:
        amounts = [
            min(t.fixed_amount, t.tier_cap) if t.tier_cap is not None else t.fixed_amount
            for t in reward.tiers
            if t.tier_reward_type == "FIXED"
        ]
        if any(
            t.tier_reward_type == "PERCENTAGE" and t.rate_bps > 0 and t.tier_cap != 0
            for t in reward.tiers
        ):
            amounts.append(1)
        floor = min((amount for amount in amounts if amount > 0), default=1)
    elif reward.reward_type == RewardType.FIXED:
        floor = reward.fixed_amount
    else:
        floor = 1
    if reward.per_tx_cap is not None:
        floor = min(floor, reward.per_tx_cap)
    return max(1, floor)


def compute_required_min_horizon(promise_spec: CampaignSpec, config_spec: CampaignSpec) -> int:
    """Bound the history needed to check differences in sequence, usage and monetary caps."""
    p_el, c_el = promise_spec.eligibility, config_spec.eligibility
    p_cp, c_cp = promise_spec.caps_and_lifecycle, config_spec.caps_and_lifecycle
    req_k = max(
        (
            el.exact_nth_order
            for el in (p_el, c_el)
            if el.order_sequence_mode == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX
        ),
        default=1,
    )
    for p_limit, c_limit in (
        (p_cp.max_uses_campaign, c_cp.max_uses_campaign),
        (p_cp.max_uses_per_day, c_cp.max_uses_per_day),
    ):
        if p_limit != c_limit:
            req_k = max(req_k, min(n for n in (p_limit, c_limit) if n is not None) + 1)

    different_restore = p_cp.quota_consumption_mode != c_cp.quota_consumption_mode
    if different_restore:
        use_limits = [
            v
            for v in (
                p_cp.max_uses_campaign,
                c_cp.max_uses_campaign,
                p_cp.max_uses_per_day,
                c_cp.max_uses_per_day,
            )
            if v is not None
        ]
        req_k = max(req_k, min(use_limits, default=1) + 1)

    money_limits = [
        v for v in (p_cp.max_total_reward_per_user, c_cp.max_total_reward_per_user) if v is not None
    ]
    different_budget = p_cp.max_total_reward_per_user != c_cp.max_total_reward_per_user
    if money_limits and (
        different_budget
        or different_restore
        or p_cp.monetary_cap_behavior != c_cp.monetary_cap_behavior
    ):
        floor = min(_positive_reward_floor(promise_spec), _positive_reward_floor(config_spec))
        # A large (even unreachable) tier cannot shorten histories of smaller grants.
        # Integer ceiling, plus one more grant to exercise a crossed boundary.
        money_k = (min(money_limits) + floor - 1) // floor + 1 + int(different_restore)
        # A finite campaign usage bound is an alternative proof when no previous
        # use can be returned. Restoring prior usage may permit additional grants.
        if (
            p_cp.max_uses_campaign is not None
            and c_cp.max_uses_campaign is not None
            and p_cp.quota_consumption_mode
            == c_cp.quota_consumption_mode
            == QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE
        ):
            money_k = min(money_k, max(p_cp.max_uses_campaign, c_cp.max_uses_campaign))
        req_k = max(req_k, money_k)
    return req_k


def _has_grounded_payout_for_verify(spec: CampaignSpec) -> bool:
    """Delegate to compiler grounding check while avoiding import cycles at module load."""
    source = (spec.source_text or "").strip()
    if not source:
        return True
    from app.llm.compiler import has_grounded_payout_commitment

    return has_grounded_payout_commitment(spec)


def _add_human_readability_soft_constraints(opt: z3.Optimize, world: SymbolicWorld) -> None:
    """Guide `z3.Optimize` toward clean, round-VND, minimal-noise witnesses (used by stacking verifier)."""
    zero = world.ival(0)
    success_code = enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)
    ecom_code = enum_to_code(TxCategory.ECOMMERCE, CATEGORY_ORDER)
    wallet_code = enum_to_code(PaymentSource.MOMO_WALLET, SOURCE_ORDER)
    opt.add_soft(world.is_new_user == world.bval(True), weight=14)
    opt.add_soft(world.kyc_verified == world.bval(True), weight=14)
    opt.add_soft(
        world.linked_bank_code
        == world.ival(enum_to_code(LinkedBankStatus.LINKED_EXISTING, LINKED_BANK_ORDER)),
        weight=6,
    )
    opt.add_soft(
        world.segment_code == world.ival(enum_to_code(UserSegment.STANDARD, SEGMENT_ORDER)),
        weight=6,
    )
    for idx, tx in enumerate(world.txs):
        opt.add_soft(tx.status_code == world.ival(success_code), weight=30)
        opt.add_soft(tx.other_discount == zero, weight=22)
        opt.add_soft(tx.shipping_fee == zero, weight=22)
        opt.add_soft(tx.payment_lag_minutes == zero, weight=20)
        opt.add_soft(tx.refund_lag_minutes == zero, weight=20)
        opt.add_soft(tx.has_other_promo == world.bval(False), weight=18)
        opt.add_soft(tx.merchant_whitelisted == world.bval(True), weight=18)
        opt.add_soft(tx.created_day == zero, weight=8)
        opt.add_soft(tx.created_minute == world.ival(720 + idx * 10), weight=5)
        opt.add_soft(tx.category_code == world.ival(ecom_code), weight=5)
        opt.add_soft(tx.source_code == world.ival(wallet_code), weight=5)
        opt.add_soft(tx.gross_d1 == zero, weight=18)
        opt.add_soft(z3.And(tx.gross_d1 == zero, tx.gross_d1k == zero), weight=10)
        opt.add_soft(
            z3.And(tx.gross_d1 == zero, tx.gross_d1k == zero, tx.gross_d10k == zero), weight=5
        )
        opt.add_soft(tx.gross_amount >= world.ival(50_000), weight=6)
        opt.add_soft(tx.gross_amount <= world.ival(1_000_000), weight=6)
        opt.add_soft(tx.disc_rem_1k == zero, weight=10)
        opt.add_soft(tx.refund_rem_1k == zero, weight=10)


def _beautify_and_verify_witness(
    world: SymbolicWorld,
    fallback_model: z3.ModelRef,
    diff_assertion: z3.BoolRef,
    direction: Literal["BROKEN_PROMISE", "PROMO_EXPLOIT"],
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
    optimize_timeout_ms: int,
) -> CounterexampleWitness:
    """Beautify a SAT counterexample at minimal horizon K and cross-check with Python Oracle.

    Uses priority-tiered incremental `z3.Solver` push/pop narrowing (far faster and more
    predictable than weighted MaxSMT on multi-transaction horizons while guaranteeing every
    accepted preference preserves satisfiability).
    """
    budget_ns = max(optimize_timeout_ms, 20) * 1_000_000
    t0_ns = time.perf_counter_ns()

    solver = z3.Solver(ctx=world.ctx)
    solver.add(*world.constraints)
    solver.add(diff_assertion)
    chosen_model: z3.ModelRef = fallback_model

    def _try_add(exprs: list[z3.BoolRef]) -> bool:
        nonlocal chosen_model
        if not exprs:
            return True
        elapsed_ns = time.perf_counter_ns() - t0_ns
        if elapsed_ns >= budget_ns:
            return False
        rem_ms = max(10, int((budget_ns - elapsed_ns) // 1_000_000))
        solver.set("timeout", rem_ms)
        solver.push()
        solver.add(*exprs)
        if solver.check() == z3.sat:
            chosen_model = solver.model()
            return True
        solver.pop()
        return False

    def _try_all_or_each(exprs: list[z3.BoolRef]) -> None:
        if not exprs:
            return
        if _try_add(exprs) or len(exprs) == 1:
            return
        for expr in exprs:
            _try_add([expr])

    p_el, c_el = promise_spec.eligibility, config_spec.eligibility
    common_cats = (
        [c for c in p_el.allowed_categories if c in c_el.allowed_categories]
        if set(p_el.allowed_categories) != set(c_el.allowed_categories)
        else []
    )
    common_sources = (
        [s for s in p_el.allowed_payment_sources if s in c_el.allowed_payment_sources]
        if set(p_el.allowed_payment_sources) != set(c_el.allowed_payment_sources)
        else []
    )
    common_segments = (
        [s for s in p_el.allowed_segments if s in c_el.allowed_segments]
        if set(p_el.allowed_segments) != set(c_el.allowed_segments)
        else []
    )
    common_banks = (
        [b for b in p_el.allowed_linked_bank_statuses if b in c_el.allowed_linked_bank_statuses]
        if set(p_el.allowed_linked_bank_statuses) != set(c_el.allowed_linked_bank_statuses)
        else []
    )
    common_day_range: tuple[int, int] | None = None
    if (
        p_el.start_day != c_el.start_day
        or p_el.end_day != c_el.end_day
        or p_el.end_day_inclusive != c_el.end_day_inclusive
    ):
        s_day = max(p_el.start_day, c_el.start_day)
        e_day = min(
            p_el.end_day if p_el.end_day_inclusive else p_el.end_day - 1,
            c_el.end_day if c_el.end_day_inclusive else c_el.end_day - 1,
        )
        if s_day <= e_day:
            common_day_range = (s_day, e_day)
    common_min_range: tuple[int, int] | None = None
    if (
        p_el.daily_window_start_minute != c_el.daily_window_start_minute
        or p_el.daily_window_end_minute != c_el.daily_window_end_minute
        or p_el.end_minute_inclusive != c_el.end_minute_inclusive
    ):
        s_min = max(p_el.daily_window_start_minute, c_el.daily_window_start_minute)
        e_min = min(
            p_el.daily_window_end_minute
            if p_el.end_minute_inclusive
            else p_el.daily_window_end_minute - 1,
            c_el.daily_window_end_minute
            if c_el.end_minute_inclusive
            else c_el.daily_window_end_minute - 1,
        )
        if s_min <= e_min:
            common_min_range = (s_min, e_min)

    zero = world.ival(0)
    success_code = enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)

    # Tier 1: Shared-scope isolation (keeps cap/rate/threshold bugs inside common eligible scope)
    scope_exprs: list[z3.BoolRef] = []
    if common_cats and len(common_cats) < len(CATEGORY_ORDER):
        scope_exprs.extend(
            z3.Or(
                *[
                    tx.category_code == world.ival(enum_to_code(c, CATEGORY_ORDER))
                    for c in common_cats
                ]
            )
            for tx in world.txs
        )
    if common_sources and len(common_sources) < len(SOURCE_ORDER):
        scope_exprs.extend(
            z3.Or(
                *[
                    tx.source_code == world.ival(enum_to_code(s, SOURCE_ORDER))
                    for s in common_sources
                ]
            )
            for tx in world.txs
        )
    if common_segments and len(common_segments) < len(SEGMENT_ORDER):
        scope_exprs.append(
            z3.Or(
                *[
                    world.segment_code == world.ival(enum_to_code(s, SEGMENT_ORDER))
                    for s in common_segments
                ]
            )
        )
    if common_banks and len(common_banks) < len(LINKED_BANK_ORDER):
        scope_exprs.append(
            z3.Or(
                *[
                    world.linked_bank_code == world.ival(enum_to_code(b, LINKED_BANK_ORDER))
                    for b in common_banks
                ]
            )
        )
    _try_all_or_each(scope_exprs)

    # Tier 2: Minimal event noise (try clean all-SUCCESS + zero-lag + zero-extras fast path first)
    status_exprs = [tx.status_code == world.ival(success_code) for tx in world.txs]
    lag_exprs = [tx.payment_lag_minutes == zero for tx in world.txs] + [
        tx.refund_lag_minutes == zero for tx in world.txs
    ]
    extra_exprs = (
        [tx.other_discount == zero for tx in world.txs]
        + [tx.shipping_fee == zero for tx in world.txs]
        + [tx.has_other_promo == world.bval(False) for tx in world.txs]
        + [tx.merchant_whitelisted == world.bval(True) for tx in world.txs]
    )
    if not _try_add(status_exprs + lag_exprs + extra_exprs):
        _try_all_or_each(status_exprs)
        if not _try_add(lag_exprs):
            if len(world.txs) >= 2:
                _try_add(
                    [
                        world.txs[i].paid_abs_minute <= world.txs[i + 1].paid_abs_minute
                        for i in range(len(world.txs) - 1)
                    ]
                )
            _try_all_or_each([tx.refund_lag_minutes == zero for tx in world.txs])
            _try_all_or_each([tx.payment_lag_minutes == zero for tx in world.txs])
            _try_all_or_each([tx.payment_lag_minutes <= world.ival(30) for tx in world.txs])
        if not _try_add(extra_exprs):
            _try_all_or_each([tx.other_discount == zero for tx in world.txs])
            _try_all_or_each([tx.shipping_fee == zero for tx in world.txs])
            _try_all_or_each([tx.has_other_promo == world.bval(False) for tx in world.txs])
            _try_all_or_each([tx.merchant_whitelisted == world.bval(True) for tx in world.txs])

    # Tier 2b: Shared time-window isolation (applied after zero-lag so end-day bugs stay on-day)
    time_scope_exprs: list[z3.BoolRef] = []
    if common_day_range is not None and (common_day_range[0] > 0 or common_day_range[1] < 30):
        time_scope_exprs.extend(
            z3.And(
                tx.created_day >= world.ival(common_day_range[0]),
                tx.created_day <= world.ival(common_day_range[1]),
            )
            for tx in world.txs
        )
    if common_min_range is not None and (common_min_range[0] > 0 or common_min_range[1] < 1439):
        time_scope_exprs.extend(
            z3.And(
                tx.created_minute >= world.ival(common_min_range[0]),
                tx.created_minute <= world.ival(common_min_range[1]),
            )
            for tx in world.txs
        )
    _try_all_or_each(time_scope_exprs)

    # Tier 3: Clean customer defaults & preferred category/source
    pref_bank = (
        LinkedBankStatus.LINKED_EXISTING
        if (not common_banks or LinkedBankStatus.LINKED_EXISTING in common_banks)
        else common_banks[0]
    )
    pref_seg = (
        UserSegment.STANDARD
        if (not common_segments or UserSegment.STANDARD in common_segments)
        else common_segments[0]
    )
    pref_cat = (
        TxCategory.ECOMMERCE
        if (not common_cats or TxCategory.ECOMMERCE in common_cats)
        else common_cats[0]
    )
    pref_src = (
        PaymentSource.MOMO_WALLET
        if (not common_sources or PaymentSource.MOMO_WALLET in common_sources)
        else common_sources[0]
    )
    pref_cat_code = enum_to_code(pref_cat, CATEGORY_ORDER)
    pref_src_code = enum_to_code(pref_src, SOURCE_ORDER)
    customer_exprs = [
        world.is_new_user == world.bval(True),
        world.kyc_verified == world.bval(True),
        world.linked_bank_code == world.ival(enum_to_code(pref_bank, LINKED_BANK_ORDER)),
        world.segment_code == world.ival(enum_to_code(pref_seg, SEGMENT_ORDER)),
    ]
    _try_all_or_each(customer_exprs)

    # Tier 4: Human-readable round VND, realistic ranges & clean timestamps
    round_1k = [tx.gross_d1 == zero for tx in world.txs]
    round_10k = [tx.gross_d1k == zero for tx in world.txs]
    round_100k = [tx.gross_d10k == zero for tx in world.txs]
    clean_rem = (
        [tx.disc_rem_1k == zero for tx in world.txs]
        + [tx.refund_rem_1k == zero for tx in world.txs]
        + [
            z3.Or(
                tx.other_discount == zero,
                tx.other_discount == world.ival(10_000),
                tx.other_discount == world.ival(20_000),
                tx.other_discount == world.ival(50_000),
            )
            for tx in world.txs
        ]
    )
    pref_day = common_day_range[0] if common_day_range is not None else 0
    time_and_meta = (
        [tx.created_day == world.ival(pref_day) for tx in world.txs]
        + [
            tx.created_minute
            == world.ival(
                min(common_min_range[1], max(common_min_range[0], 720) + idx * 10)
                if common_min_range is not None
                else 720 + idx * 10
            )
            for idx, tx in enumerate(world.txs)
        ]
        + [tx.category_code == world.ival(pref_cat_code) for tx in world.txs]
        + [tx.source_code == world.ival(pref_src_code) for tx in world.txs]
    )
    range_1m = [
        z3.And(tx.gross_amount >= world.ival(50_000), tx.gross_amount <= world.ival(1_000_000))
        for tx in world.txs
    ]
    range_300k = [tx.gross_amount <= world.ival(300_000) for tx in world.txs]

    if not _try_add(round_1k + round_10k + round_100k + range_1m + clean_rem + time_and_meta):
        _try_all_or_each(round_1k)
        _try_all_or_each(round_10k)
        _try_all_or_each(round_100k)
        _try_all_or_each(range_1m)
        _try_all_or_each(clean_rem)
        _try_all_or_each(time_and_meta)
    _try_all_or_each(range_300k)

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

    return CounterexampleWitness(
        direction=direction,
        customer=customer,
        transactions=transactions,
        promise_trace=promise_trace,
        config_trace=config_trace,
        delta_vnd=delta,
        verified_by_python_oracle=True,
    )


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
    return (
        _beautify_and_verify_witness(
            world=world,
            fallback_model=fallback_model,
            diff_assertion=diff_assertion,
            direction=direction,
            promise_spec=promise_spec,
            config_spec=config_spec,
            optimize_timeout_ms=optimize_timeout_ms,
        ),
        False,
    )


def verify_equivalence(
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
    max_horizon: int = 4,
    optimize_timeout_ms: int = 350,
    solver_timeout_ms: int = 2_000,
    allow_interleaved_refunds: bool = False,
) -> EquivalenceVerificationResult:
    """Verify formal equivalence between `promise_spec` and `config_spec` up to `max_horizon`."""
    if not (1 <= max_horizon <= 6):
        raise ValueError("max_horizon must be between 1 and 6.")

    start_ns = time.perf_counter_ns()
    if not _has_grounded_payout_for_verify(promise_spec):
        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
        return EquivalenceVerificationResult(
            is_equivalent=False,
            verdict_status="INSUFFICIENT_POLICY_COMMITMENT",
            horizon_sufficient_for_caps=True,
            required_min_horizon=1,
            soundness_notice_vi=(
                "Chưa có cam kết chi trả / ưu đãi cụ thể trong văn bản để đối chiếu với cấu hình. "
                "Vui lòng nhập bổ sung điều khoản mức hoàn/giảm hoặc duyệt thủ công."
            ),
            risk_type=DiscrepancyRiskType.EQUIVALENT,
            max_tx_horizon_checked=max_horizon,
            solve_time_ms=round(elapsed_ms, 2),
            broken_promise_witness=None,
            promo_exploit_witness=None,
        )

    broken_witness: CounterexampleWitness | None = None
    exploit_witness: CounterexampleWitness | None = None
    saw_solver_unknown = False
    required_k = compute_required_min_horizon(promise_spec, config_spec)
    scope_max_excl = promise_spec.promise_scope_max_amount_exclusive

    need_broken = True
    need_exploit = True
    cached_max_world: SymbolicWorld | None = None
    cached_max_p_out = None
    cached_max_c_out = None
    cached_max_broken_model: z3.ModelRef | None = None
    cached_max_exploit_model: z3.ModelRef | None = None

    def _build_world_and_outputs(
        horizon: int,
    ) -> tuple[SymbolicWorld, CompiledCampaignOutputs, CompiledCampaignOutputs]:
        w = SymbolicWorld(
            horizon=horizon,
            prefix=f"eq_k{horizon}",
            allow_interleaved_refunds=allow_interleaved_refunds,
        )
        if scope_max_excl is not None:
            basis = promise_spec.eligibility.threshold_basis
            for tx in w.txs:
                w.constraints.append(tx.amount_for_basis(basis) < w.ival(scope_max_excl))
                w.constraints.append(tx.gross_amount < w.ival(scope_max_excl))
        return w, compile_campaign_spec(w, promise_spec), compile_campaign_spec(w, config_spec)

    # Step 1: Always check k=1 first (tiny world, solves single-tx bugs & bidirectional k=1 bugs fast)
    w1, p1_out, c1_out = _build_world_and_outputs(1)
    s1 = z3.Solver(ctx=w1.ctx)
    s1.set("timeout", solver_timeout_ms)
    s1.add(*w1.constraints)
    s1.push()
    s1.add(p1_out.total_final_reward != c1_out.total_final_reward)
    r1 = s1.check()
    if r1 == z3.sat:
        m1 = s1.model()
        s1.pop()
        pv1 = m1.eval(p1_out.total_final_reward, model_completion=True).as_long()
        cv1 = m1.eval(c1_out.total_final_reward, model_completion=True).as_long()
        if pv1 > cv1:
            broken_witness = _beautify_and_verify_witness(
                world=w1,
                fallback_model=m1,
                diff_assertion=p1_out.total_final_reward > c1_out.total_final_reward,
                direction="BROKEN_PROMISE",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            exploit_witness, unk_e1 = _solve_witness_for_direction(
                world=w1,
                base_solver=s1,
                diff_assertion=c1_out.total_final_reward > p1_out.total_final_reward,
                direction="PROMO_EXPLOIT",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            saw_solver_unknown = saw_solver_unknown or unk_e1
        else:
            exploit_witness = _beautify_and_verify_witness(
                world=w1,
                fallback_model=m1,
                diff_assertion=c1_out.total_final_reward > p1_out.total_final_reward,
                direction="PROMO_EXPLOIT",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            broken_witness, unk_b1 = _solve_witness_for_direction(
                world=w1,
                base_solver=s1,
                diff_assertion=p1_out.total_final_reward > c1_out.total_final_reward,
                direction="BROKEN_PROMISE",
                promise_spec=promise_spec,
                config_spec=config_spec,
                optimize_timeout_ms=optimize_timeout_ms,
            )
            saw_solver_unknown = saw_solver_unknown or unk_b1
    elif r1 == z3.unsat:
        s1.pop()
    else:
        s1.pop()
        saw_solver_unknown = True

    # Step 2: Exact Horizon-Padding Reachability Check at k = max_horizon for any open direction(s).
    # Any length-m history (m <= max_horizon) embeds identically at max_horizon by padding trailing
    # CANCELLED events, so UNSAT at max_horizon proves UNSAT for ALL k in 2..max_horizon in 1 check!
    if (
        max_horizon >= 2
        and (broken_witness is None or exploit_witness is None)
        and (scope_max_excl is None or scope_max_excl > 1_000)
    ):
        max_world, max_p_out, max_c_out = _build_world_and_outputs(max_horizon)
        max_solver = z3.Solver(ctx=max_world.ctx)
        max_solver.set("timeout", solver_timeout_ms)
        max_solver.add(*max_world.constraints)
        cached_max_world = max_world
        cached_max_p_out = max_p_out
        cached_max_c_out = max_c_out

        if broken_witness is None and exploit_witness is None:
            max_solver.push()
            max_solver.add(max_p_out.total_final_reward != max_c_out.total_final_reward)
            any_res = max_solver.check()
            if any_res == z3.unsat:
                max_solver.pop()
                need_broken = False
                need_exploit = False
            elif any_res == z3.sat:
                m0 = max_solver.model()
                max_solver.pop()
                p0 = m0.eval(max_p_out.total_final_reward, model_completion=True).as_long()
                c0 = m0.eval(max_c_out.total_final_reward, model_completion=True).as_long()
                if p0 > c0:
                    cached_max_broken_model = m0
                    max_solver.push()
                    max_solver.add(max_c_out.total_final_reward > max_p_out.total_final_reward)
                    opp = max_solver.check()
                    if opp == z3.unsat:
                        need_exploit = False
                    elif opp == z3.sat:
                        cached_max_exploit_model = max_solver.model()
                    else:
                        saw_solver_unknown = True
                    max_solver.pop()
                else:
                    cached_max_exploit_model = m0
                    max_solver.push()
                    max_solver.add(max_p_out.total_final_reward > max_c_out.total_final_reward)
                    opp = max_solver.check()
                    if opp == z3.unsat:
                        need_broken = False
                    elif opp == z3.sat:
                        cached_max_broken_model = max_solver.model()
                    else:
                        saw_solver_unknown = True
                    max_solver.pop()
            else:
                max_solver.pop()
                saw_solver_unknown = True
        elif broken_witness is None:
            max_solver.push()
            max_solver.add(max_p_out.total_final_reward > max_c_out.total_final_reward)
            rb = max_solver.check()
            if rb == z3.unsat:
                need_broken = False
            elif rb == z3.sat:
                cached_max_broken_model = max_solver.model()
            else:
                saw_solver_unknown = True
            max_solver.pop()
        elif exploit_witness is None:
            max_solver.push()
            max_solver.add(max_c_out.total_final_reward > max_p_out.total_final_reward)
            re_res = max_solver.check()
            if re_res == z3.unsat:
                need_exploit = False
            elif re_res == z3.sat:
                cached_max_exploit_model = max_solver.model()
            else:
                saw_solver_unknown = True
            max_solver.pop()

    # Step 3: Minimal-K search for remaining SAT direction(s) across k = 2 .. max_horizon
    for k in range(2, max_horizon + 1):
        if (not need_broken or broken_witness is not None) and (
            not need_exploit or exploit_witness is not None
        ):
            break

        if (
            k == max_horizon
            and cached_max_world is not None
            and cached_max_p_out is not None
            and cached_max_c_out is not None
        ):
            if need_broken and broken_witness is None and cached_max_broken_model is not None:
                broken_witness = _beautify_and_verify_witness(
                    world=cached_max_world,
                    fallback_model=cached_max_broken_model,
                    diff_assertion=cached_max_p_out.total_final_reward
                    > cached_max_c_out.total_final_reward,
                    direction="BROKEN_PROMISE",
                    promise_spec=promise_spec,
                    config_spec=config_spec,
                    optimize_timeout_ms=optimize_timeout_ms,
                )
            if need_exploit and exploit_witness is None and cached_max_exploit_model is not None:
                exploit_witness = _beautify_and_verify_witness(
                    world=cached_max_world,
                    fallback_model=cached_max_exploit_model,
                    diff_assertion=cached_max_c_out.total_final_reward
                    > cached_max_p_out.total_final_reward,
                    direction="PROMO_EXPLOIT",
                    promise_spec=promise_spec,
                    config_spec=config_spec,
                    optimize_timeout_ms=optimize_timeout_ms,
                )
            if (not need_broken or broken_witness is not None) and (
                not need_exploit or exploit_witness is not None
            ):
                break

        world, promise_out, config_out = _build_world_and_outputs(k)

        base_solver = z3.Solver(ctx=world.ctx)
        base_solver.set("timeout", solver_timeout_ms)
        base_solver.add(*world.constraints)

        if need_broken and broken_witness is None and need_exploit and exploit_witness is None:
            # Single combined check proves equivalence at horizon k in 1 solve instead of 2!
            base_solver.push()
            base_solver.add(promise_out.total_final_reward != config_out.total_final_reward)
            any_diff = base_solver.check()
            if any_diff == z3.unsat:
                base_solver.pop()
                continue
            if any_diff == z3.sat:
                first_model = base_solver.model()
                base_solver.pop()
                p_val = first_model.eval(
                    promise_out.total_final_reward, model_completion=True
                ).as_long()
                c_val = first_model.eval(
                    config_out.total_final_reward, model_completion=True
                ).as_long()
                if p_val > c_val:
                    broken_witness = _beautify_and_verify_witness(
                        world=world,
                        fallback_model=first_model,
                        diff_assertion=promise_out.total_final_reward
                        > config_out.total_final_reward,
                        direction="BROKEN_PROMISE",
                        promise_spec=promise_spec,
                        config_spec=config_spec,
                        optimize_timeout_ms=optimize_timeout_ms,
                    )
                else:
                    exploit_witness = _beautify_and_verify_witness(
                        world=world,
                        fallback_model=first_model,
                        diff_assertion=config_out.total_final_reward
                        > promise_out.total_final_reward,
                        direction="PROMO_EXPLOIT",
                        promise_spec=promise_spec,
                        config_spec=config_spec,
                        optimize_timeout_ms=optimize_timeout_ms,
                    )
            else:
                base_solver.pop()

        if need_broken and broken_witness is None:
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

        if need_exploit and exploit_witness is None:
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

        if (not need_broken or broken_witness is not None) and (
            not need_exploit or exploit_witness is not None
        ):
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
            "INSUFFICIENT_POLICY_COMMITMENT",
        ] = "COUNTEREXAMPLE_FOUND"
        is_eq = False
        scope_tag = (
            f" trong phạm vi đơn dưới {scope_max_excl:,}đ".replace(",", ".")
            if scope_max_excl is not None
            else ""
        )
        notice = (
            f"Đã tìm thấy phản ví dụ ngắn nhất{scope_tag} trong phạm vi K ≤ {max_horizon} "
            "và đối chứng khớp 100% trên Python Oracle."
        )
        if saw_solver_unknown:
            notice += (
                " (Lưu ý: chiều đối chiếu ngược lại chạm ngưỡng thời gian chờ Z3 — "
                "cần kiểm tra thêm nếu muốn khẳng định chỉ lệch 1 chiều)."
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
        refund_mode_vi = (
            "bao gồm hoàn tiền xen kẽ theo dòng thời gian thực"
            if allow_interleaved_refunds
            else "chế độ hoàn đơn tuần tự; bật tùy chọn Hoàn tiền xen kẽ để quét tương tranh hoàn–mua"
        )
        if scope_max_excl is not None:
            notice = (
                f"Khớp trong phạm vi đơn dưới {scope_max_excl:,}đ và K ≤ {max_horizon} giao dịch đã kiểm tra "
                f"(phạm vi từ {scope_max_excl:,}đ trở lên chưa được thể lệ quy định).".replace(",", ".")
            )
        else:
            notice = (
                f"Khớp trong {max_horizon} giao dịch đã kiểm tra (K ≤ {max_horizon}) "
                f"trên 12 chiều PromoIR đã mô hình hóa ({refund_mode_vi})."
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


def _witness_cleanliness_score(witness: CounterexampleWitness) -> tuple[int, int, int, int, int]:
    """Lower score = shorter, calmer, rounder witness for business stakeholders."""
    non_success = sum(1 for tx in witness.transactions if tx.status != TxStatus.SUCCESS)
    lagged = sum(1 for tx in witness.transactions if tx.payment_lag_minutes > 0)
    non_round = sum(
        int(tx.gross_amount % 10_000 != 0) + int(tx.other_discount % 10_000 != 0)
        for tx in witness.transactions
    )
    total_gross = sum(tx.gross_amount for tx in witness.transactions)
    return (len(witness.transactions), non_success, lagged, non_round, total_gross)


def are_specs_distinguishable(
    spec_a: CampaignSpec,
    spec_b: CampaignSpec,
    max_horizon: int = 3,
    optimize_timeout_ms: int = 350,
    solver_timeout_ms: int = 1_500,
) -> CounterexampleWitness | None:
    """Return the shortest, cleanest concrete witness distinguishing `spec_a` from `spec_b`.

    Stops immediately at the smallest horizon `k` where EITHER `spec_a > spec_b` OR
    `spec_b > spec_a` holds so 1-order ambiguities never surface noisy 2-order refund examples.
    """
    if not (1 <= max_horizon <= 6):
        raise ValueError("max_horizon must be between 1 and 6.")

    for k in range(1, max_horizon + 1):
        world = SymbolicWorld(
            horizon=k,
            prefix=f"amb_k{k}",
            allow_interleaved_refunds=False,
        )
        out_a = compile_campaign_spec(world, spec_a)
        out_b = compile_campaign_spec(world, spec_b)

        base_solver = z3.Solver(ctx=world.ctx)
        base_solver.set("timeout", solver_timeout_ms)
        base_solver.add(*world.constraints)

        candidates: list[CounterexampleWitness] = []
        w_ab, _ = _solve_witness_for_direction(
            world=world,
            base_solver=base_solver,
            diff_assertion=out_a.total_final_reward > out_b.total_final_reward,
            direction="BROKEN_PROMISE",
            promise_spec=spec_a,
            config_spec=spec_b,
            optimize_timeout_ms=optimize_timeout_ms,
        )
        if w_ab is not None:
            candidates.append(w_ab)

        w_ba, _ = _solve_witness_for_direction(
            world=world,
            base_solver=base_solver,
            diff_assertion=out_b.total_final_reward > out_a.total_final_reward,
            direction="PROMO_EXPLOIT",
            promise_spec=spec_a,
            config_spec=spec_b,
            optimize_timeout_ms=optimize_timeout_ms,
        )
        if w_ba is not None:
            candidates.append(w_ba)

        if candidates:
            return min(candidates, key=_witness_cleanliness_score)

    return None
