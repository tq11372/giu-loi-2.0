"""Gate 1 Formal Verification Test Suite (`P1.3`, `P1.4`, `P1.5`, `P1.6`).

Includes:
- 1,050 randomized `Hypothesis` property-based fuzzing tests asserting 0-VND divergence
  between `ReferenceInterpreter` and `Z3Compiler` across all 12 `PromoIR` dimensions.
- Full verification of all 15 Golden Seed Scenarios (`S01..S15`) + latency benchmarks.
- `ShopperCartOptimizer` counterfactual optimization tests.
"""

from __future__ import annotations

import z3
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from app.db.seed_scenarios import build_golden_seed_scenarios
from app.engine.cart_optimizer import optimize_shopper_cart
from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import are_specs_distinguishable, verify_equivalence
from app.engine.z3_compiler import SymbolicWorld, compile_campaign_spec
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    CustomerProfile,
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
    TierBracket,
    TimeReferenceMode,
    TxCategory,
    TxEvent,
    TxStatus,
    UserSegment,
)

# =============================================================================
# 1. HYPOTHESIS STRATEGIES COVERING ALL 12 PROMO_IR DIMENSIONS
# =============================================================================

customer_st = st.builds(
    CustomerProfile,
    is_new_user=st.booleans(),
    kyc_verified=st.booleans(),
    linked_bank_status=st.sampled_from(list(LinkedBankStatus)),
    segment=st.sampled_from(list(UserSegment)),
)


@st.composite
def valid_tx_history_st(draw: st.DrawFn) -> list[TxEvent]:
    """Generate chronologically ordered, lifecycle-valid histories including edge boundaries."""
    k = draw(st.integers(min_value=1, max_value=4))
    events: list[TxEvent] = []
    cur_abs_min = draw(st.integers(min_value=0, max_value=3 * 1440))

    for idx in range(1, k + 1):
        if idx > 1:
            cur_abs_min += draw(st.one_of(st.integers(0, 20), st.integers(0, 1500)))
        c_day = min(30, cur_abs_min // 1440)
        c_min = cur_abs_min % 1440

        gross = draw(
            st.one_of(
                st.sampled_from([1_000, 99_999, 100_000, 199_999, 200_000, 200_001, 500_000]),
                st.integers(min_value=2_000, max_value=1_500_000),
            )
        )
        disc = draw(st.integers(min_value=0, max_value=gross - 1_000))
        net_merch = gross - disc
        ship = draw(st.sampled_from([0, 15_000, 30_000]))
        status = draw(st.sampled_from(list(TxStatus)))

        # Adjacent creation times can be identical or close enough for payment overtaking.
        lag = 0 if status == TxStatus.CANCELLED else draw(
            st.one_of(st.sampled_from([0, 2, 15, 90, 180]), st.integers(0, 180))
        )
        if status in (TxStatus.CANCELLED, TxStatus.SUCCESS):
            refund = 0
            ref_lag = 0
        elif status == TxStatus.REFUNDED_FULL:
            refund = net_merch
            ref_lag = draw(st.sampled_from([0, 15, 120, 1440]))
        else:
            # REFUNDED_PARTIAL requires net_merch >= 2 (guaranteed since gross - disc >= 1000)
            refund = draw(st.integers(min_value=1, max_value=net_merch - 1))
            ref_lag = draw(st.sampled_from([0, 30, 360]))

        events.append(
            TxEvent(
                tx_index=idx,
                created_day=c_day,
                created_minute=c_min,
                payment_lag_minutes=lag,
                gross_amount=gross,
                other_discount=disc,
                shipping_fee=ship,
                category=draw(st.sampled_from(list(TxCategory))),
                payment_source=draw(st.sampled_from(list(PaymentSource))),
                merchant_whitelisted=draw(st.booleans()),
                has_other_promo=draw(st.booleans()),
                status=status,
                refund_amount=refund,
                refund_lag_minutes=ref_lag,
            )
        )
    return events


@st.composite
def campaign_spec_st(draw: st.DrawFn) -> CampaignSpec:
    """Generate arbitrary valid `CampaignSpec` spanning every operator, rounding, and clawback."""
    start_day = draw(st.integers(min_value=0, max_value=3))
    end_day = draw(st.integers(min_value=start_day + 1, max_value=10))
    win_start = draw(st.sampled_from([0, 720]))
    win_end = draw(st.sampled_from([780, 1439]))

    elig = EligibilityRule(
        require_new_user=draw(st.booleans()),
        require_kyc=draw(st.booleans()),
        allowed_linked_bank_statuses=draw(
            st.lists(st.sampled_from(list(LinkedBankStatus)), min_size=1, unique=True)
        ),
        allowed_segments=draw(
            st.lists(st.sampled_from(list(UserSegment)), min_size=1, unique=True)
        ),
        order_sequence_mode=draw(st.sampled_from(list(OrderSequenceMode))),
        exact_nth_order=draw(st.integers(min_value=1, max_value=3)),
        min_amount=draw(st.sampled_from([0, 100_000, 200_000, 300_000])),
        threshold_op=draw(st.sampled_from(list(ComparisonOp))),
        threshold_basis=draw(st.sampled_from(list(AmountBasis))),
        allowed_categories=draw(
            st.lists(st.sampled_from(list(TxCategory)), min_size=1, unique=True)
        ),
        allowed_payment_sources=draw(
            st.lists(st.sampled_from(list(PaymentSource)), min_size=1, unique=True)
        ),
        require_partner_whitelist=draw(st.booleans()),
        allow_stacking_other_promos=draw(st.booleans()),
        time_reference_mode=draw(st.sampled_from(list(TimeReferenceMode))),
        start_day=start_day,
        end_day=end_day,
        end_day_inclusive=draw(st.booleans()),
        daily_window_start_minute=win_start,
        daily_window_end_minute=win_end,
        end_minute_inclusive=draw(st.booleans()),
    )

    r_type = draw(st.sampled_from(list(RewardType)))
    tiers: list[TierBracket] = []
    if r_type == RewardType.TIERED:
        tiers = [
            TierBracket(
                min_amount=100_000,
                threshold_op=draw(st.sampled_from(list(ComparisonOp))),
                tier_reward_type="FIXED",
                fixed_amount=draw(st.sampled_from([10_000, 20_000])),
            ),
            TierBracket(
                min_amount=300_000,
                threshold_op=draw(st.sampled_from(list(ComparisonOp))),
                tier_reward_type="PERCENTAGE",
                rate_bps=draw(st.sampled_from([500, 1_000, 1_250])),
                tier_cap=draw(st.sampled_from([None, 50_000])),
            ),
        ]

    reward = RewardFormula(
        reward_type=r_type,
        fixed_amount=draw(st.sampled_from([0, 15_000, 30_000, 50_000])),
        rate_bps=draw(st.sampled_from([0, 333, 500, 1_000, 1_500])),
        reward_basis=draw(st.sampled_from(list(AmountBasis))),
        rounding_mode=draw(st.sampled_from(list(RoundingMode))),
        per_tx_cap=draw(st.sampled_from([None, 25_000, 60_000])),
        cap_at_net_paid=draw(st.booleans()),
        tiers=tiers,
    )

    caps = CapAndLifecyclePolicy(
        max_uses_per_day=draw(st.sampled_from([None, 1, 2])),
        max_uses_campaign=draw(st.sampled_from([None, 1, 2, 3])),
        max_total_reward_per_user=draw(st.sampled_from([None, 40_000, 80_000])),
        monetary_cap_behavior=draw(st.sampled_from(list(MonetaryCapBehavior))),
        clawback_policy=draw(st.sampled_from(list(ClawbackPolicy))),
        quota_consumption_mode=draw(st.sampled_from(list(QuotaConsumptionMode))),
    )

    return CampaignSpec(eligibility=elig, reward=reward, caps_and_lifecycle=caps)


@settings(
    max_examples=1050,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
@given(
    spec=campaign_spec_st(),
    customer=customer_st,
    history=valid_tx_history_st(),
)
@example(
    spec=CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX, min_amount=100_000,
        ),
    ),
    customer=CustomerProfile(),
    history=[
        TxEvent(tx_index=1, created_minute=600, payment_lag_minutes=90, gross_amount=250_000),
        TxEvent(tx_index=2, created_minute=620, gross_amount=120_000),
    ],
)
def test_hypothesis_1050_isomorphism_z3_matches_python_oracle_exact_vnd(
    spec: CampaignSpec,
    customer: CustomerProfile,
    history: list[TxEvent],
) -> None:
    """Gate 1 Core Invariant: Z3 and Python Oracle MUST agree to 0 VND across 1,050+ runs."""
    oracle_trace = evaluate_campaign(spec, customer, history)

    world = SymbolicWorld(horizon=len(history), prefix="fuzz")
    compiled = compile_campaign_spec(world, spec)
    pins = world.pin_concrete_input(customer, history)

    solver = z3.Solver(ctx=world.ctx)
    solver.add(*world.constraints, *pins)
    assert solver.check() == z3.sat, "Pinned valid concrete input must always be SAT in Z3!"
    model = solver.model()

    def _eval_int(expr: z3.ArithRef) -> int:
        val = model.eval(expr, model_completion=True)
        assert isinstance(val, z3.IntNumRef)
        return int(val.as_long())

    z3_initials = [_eval_int(e) for e in compiled.step_initial_rewards]
    z3_finals = [_eval_int(e) for e in compiled.step_final_rewards]
    z3_total = _eval_int(compiled.total_final_reward)

    py_initials = [s.initial_granted_reward for s in oracle_trace.steps]
    py_finals = [s.final_net_reward for s in oracle_trace.steps]

    assert z3_initials == py_initials
    assert z3_finals == py_finals
    assert z3_total == oracle_trace.total_final_reward


# =============================================================================
# 2. ALL 15 GOLDEN SEED SCENARIOS (`P1.6`) + LATENCY & READABILITY GATE
# =============================================================================


def test_all_15_golden_seed_scenarios_accuracy_and_speed() -> None:
    """Every Golden Seed scenario must classify accurately with Oracle check in <150ms avg."""
    scenarios = build_golden_seed_scenarios()
    assert len(scenarios) == 15

    solve_times: list[float] = []

    for sc in scenarios:
        result = verify_equivalence(
            promise_spec=sc.promise_spec,
            config_spec=sc.config_spec,
            max_horizon=4,
            optimize_timeout_ms=120,
        )
        solve_times.append(result.solve_time_ms)
        assert result.risk_type == sc.expected_risk_type, (
            f"Scenario {sc.scenario_id} expected {sc.expected_risk_type}, got {result.risk_type}"
        )

        if sc.expected_risk_type == DiscrepancyRiskType.EQUIVALENT:
            assert result.is_equivalent is True
            assert result.broken_promise_witness is None
            assert result.promo_exploit_witness is None
        else:
            assert result.is_equivalent is False
            witnesses = [
                w
                for w in (result.broken_promise_witness, result.promo_exploit_witness)
                if w is not None
            ]
            assert len(witnesses) >= 1
            for w in witnesses:
                assert w.verified_by_python_oracle is True
            if sc.expected_min_tx_count is not None:
                shortest_k = min(len(w.transactions) for w in witnesses)
                assert shortest_k == sc.expected_min_tx_count, (
                    f"{sc.scenario_id}: expected minimal K={sc.expected_min_tx_count}, "
                    f"got K={shortest_k}"
                )

    avg_ms = sum(solve_times) / len(solve_times)
    assert avg_ms < 150.0, f"Average solve time {avg_ms:.2f}ms exceeded 150ms Gate 1 target!"


def test_signature_scenario_s09_human_readable_round_vnd() -> None:
    """Signature MoMo case S09 must synthesize clean round VND amounts & exact -20,000 delta."""
    s09 = next(s for s in build_golden_seed_scenarios() if s.scenario_id.startswith("S09_"))
    res = verify_equivalence(s09.promise_spec, s09.config_spec, max_horizon=3)
    w = res.promo_exploit_witness
    assert w is not None
    assert len(w.transactions) == 2
    assert w.transactions[0].gross_amount < 200_000
    assert w.transactions[0].gross_amount % 10_000 == 0  # Clean round number e.g. 150,000!
    assert w.transactions[1].gross_amount >= 200_000
    assert w.transactions[1].gross_amount % 10_000 == 0  # Clean round number e.g. 200,000!
    assert w.promise_trace.total_final_reward == 0
    assert w.config_trace.total_final_reward == 20_000
    assert w.delta_vnd == -20_000


def test_ambiguity_distinguishability_helper() -> None:
    s01 = build_golden_seed_scenarios()[0]
    assert are_specs_distinguishable(s01.promise_spec, s01.config_spec) is None

    s05 = next(s for s in build_golden_seed_scenarios() if s.scenario_id.startswith("S05_"))
    witness = are_specs_distinguishable(s05.promise_spec, s05.config_spec)
    assert witness is not None
    assert witness.transactions[0].gross_amount == 200_000


# =============================================================================
# 3. SHOPPER CART OPTIMIZER (`P1.5`) TESTS
# =============================================================================


def test_shopper_optimizer_small_topup_reduces_out_of_pocket_cash() -> None:
    """Cart 192k vs 200k min for 30k cashback -> add 8k goods, save 22k cash out of pocket!"""
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=200_000, threshold_basis=AmountBasis.NET_EXCL_SHIPPING
        ),
        reward=RewardFormula(fixed_amount=30_000),
    )
    res = optimize_shopper_cart(
        spec=spec,
        customer=CustomerProfile(),
        planned_tx=TxEvent(gross_amount=192_000),
    )
    assert res.qualifies_currently is False
    assert res.current_reward_vnd == 0
    assert res.best_net_saving_advice is not None
    adv = res.best_net_saving_advice
    assert adv.added_merchandise_vnd == 8_000
    assert adv.new_reward_vnd == 30_000
    assert adv.net_out_of_pocket_change_vnd == -22_000  # Pays 170k instead of 192k!


def test_shopper_optimizer_drops_conflicting_small_voucher_for_larger_cashback() -> None:
    """Test BOTH:
    1) Non-stackable 10k promo blocking 30k cashback -> drops 10k promo to save 20k net!
    2) Stackable 10k discount pushing net to 195k -> Z3 discovers keeping 10k discount AND
       adding +5k item pays 170k (saving 25k net vs 20k from dropping discount!).
    """
    spec_non_stackable = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=200_000,
            threshold_basis=AmountBasis.NET_EXCL_SHIPPING,
            allow_stacking_other_promos=False,
        ),
        reward=RewardFormula(fixed_amount=30_000),
    )
    res_drop = optimize_shopper_cart(
        spec=spec_non_stackable,
        customer=CustomerProfile(),
        planned_tx=TxEvent(gross_amount=205_000, other_discount=10_000, has_other_promo=True),
    )
    assert res_drop.qualifies_currently is False
    assert res_drop.best_net_saving_advice is not None
    adv_drop = res_drop.best_net_saving_advice
    assert adv_drop.added_merchandise_vnd == 0
    assert adv_drop.dropped_other_discount_vnd == 10_000
    assert adv_drop.new_reward_vnd == 30_000
    assert adv_drop.net_out_of_pocket_change_vnd == -20_000  # Pays 175k instead of 195k!
    assert adv_drop.net_benefit_gain_vnd == 20_000

    # Stackable discount: Z3 outsmarts naive drop by keeping 10k discount + adding 5k goods!
    spec_stackable = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=200_000, threshold_basis=AmountBasis.NET_EXCL_SHIPPING
        ),
        reward=RewardFormula(fixed_amount=30_000),
    )
    res_keep = optimize_shopper_cart(
        spec=spec_stackable,
        customer=CustomerProfile(),
        planned_tx=TxEvent(gross_amount=205_000, other_discount=10_000),
    )
    assert res_keep.best_net_saving_advice is not None
    assert res_keep.best_net_saving_advice.added_merchandise_vnd == 5_000
    assert res_keep.best_net_saving_advice.dropped_other_discount_vnd == 0
    assert res_keep.best_net_saving_advice.net_out_of_pocket_change_vnd == -25_000


def test_shopper_optimizer_switches_payment_source_and_unlock_mode() -> None:
    """Test zero-cost payment-source switch AND unlock-mode when topup > reward."""
    spec_source = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=150_000,
            allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
        ),
        reward=RewardFormula(fixed_amount=25_000),
    )
    res_src = optimize_shopper_cart(
        spec=spec_source,
        customer=CustomerProfile(),
        planned_tx=TxEvent(gross_amount=180_000, payment_source=PaymentSource.MOMO_WALLET),
    )
    assert res_src.best_net_saving_advice is not None
    assert res_src.best_net_saving_advice.switched_payment_source == PaymentSource.POSTPAID_WALLET
    assert res_src.best_net_saving_advice.net_out_of_pocket_change_vnd == -25_000

    # Unlock mode: cart = 160k, min = 200k, reward = 20k -> adding 40k costs +20k net cash
    spec_unlock = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=20_000),
    )
    res_unlock = optimize_shopper_cart(
        spec=spec_unlock,
        customer=CustomerProfile(),
        planned_tx=TxEvent(gross_amount=160_000),
    )
    assert res_unlock.best_net_saving_advice is None
    assert res_unlock.unlock_reward_advice is not None
    assert res_unlock.unlock_reward_advice.added_merchandise_vnd == 40_000
    assert res_unlock.unlock_reward_advice.new_reward_vnd == 20_000
    assert res_unlock.unlock_reward_advice.net_out_of_pocket_change_vnd == 20_000
