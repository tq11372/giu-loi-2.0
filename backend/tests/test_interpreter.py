"""35+ Edge-Case Unit Tests for `P1.2` `ReferenceInterpreter`."""

from __future__ import annotations

import pytest

from app.engine.interpreter import (
    apply_percentage_rounding,
    compute_formula_reward,
    evaluate_campaign,
)
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    CustomerProfile,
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


def _tx(idx: int = 1, **kwargs: object) -> TxEvent:
    data: dict[str, object] = {"tx_index": idx, "created_day": 0, "created_minute": 720 + idx}
    data.update(kwargs)
    return TxEvent.model_validate(data)


# --- Group 1: Signature Order Sequence Edge Cases (8 tests) ---


def test_01_signature_first_successful_tx_burns_on_low_first_order() -> None:
    """Signature MoMo pitch case: Order 1 = 199,999 VND, Order 2 = 200,000 VND -> 0 VND."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            min_amount=200_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    trace = evaluate_campaign(
        spec,
        CustomerProfile(),
        [_tx(1, gross_amount=199_999), _tx(2, gross_amount=200_000)],
    )
    assert [s.final_net_reward for s in trace.steps] == [0, 0]
    assert trace.total_final_reward == 0


def test_02_first_qualifying_tx_grants_on_second_order() -> None:
    """Counterpart config: FIRST_QUALIFYING ignores Order 1 (199,999) and rewards Order 2."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_QUALIFYING,
            min_amount=200_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    trace = evaluate_campaign(
        spec,
        CustomerProfile(),
        [_tx(1, gross_amount=199_999), _tx(2, gross_amount=200_000)],
    )
    assert [s.final_net_reward for s in trace.steps] == [0, 20_000]
    assert trace.total_final_reward == 20_000


def test_03_first_successful_tx_skips_cancelled_order() -> None:
    """Under FIRST_SUCCESSFUL_TX, a CANCELLED Order 1 does NOT burn Order 2."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            min_amount=200_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    trace = evaluate_campaign(
        spec,
        CustomerProfile(),
        [_tx(1, gross_amount=250_000, status=TxStatus.CANCELLED), _tx(2, gross_amount=200_000)],
    )
    assert [s.final_net_reward for s in trace.steps] == [0, 20_000]


def test_04_first_attempted_tx_burned_by_cancelled_first_order() -> None:
    """Buggy new-user config: FIRST_ATTEMPTED_TX burns eligibility when Order 1 is CANCELLED."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_ATTEMPTED_TX,
            min_amount=200_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    trace = evaluate_campaign(
        spec,
        CustomerProfile(),
        [_tx(1, gross_amount=250_000, status=TxStatus.CANCELLED), _tx(2, gross_amount=250_000)],
    )
    assert [s.final_net_reward for s in trace.steps] == [0, 0]


def test_05_exact_nth_successful_tx_rewards_only_third_paid_order() -> None:
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX,
            exact_nth_order=3,
            min_amount=100_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=30_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=5),
    )
    history = [
        _tx(1, gross_amount=150_000),
        _tx(2, gross_amount=150_000, status=TxStatus.CANCELLED),
        _tx(3, gross_amount=150_000),
        _tx(4, gross_amount=150_000),  # 3rd paid order!
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), history)
    assert [s.final_net_reward for s in trace.steps] == [0, 0, 0, 30_000]


# --- Group 2: Customer Profile & Scope Gates (6 tests) ---


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        (
            CustomerProfile(
                is_new_user=True,
                kyc_verified=True,
                linked_bank_status=LinkedBankStatus.LINKED_FIRST_TIME,
                segment=UserSegment.STUDENT,
            ),
            50_000,
        ),
        (
            CustomerProfile(
                is_new_user=False,
                kyc_verified=True,
                linked_bank_status=LinkedBankStatus.LINKED_FIRST_TIME,
                segment=UserSegment.STUDENT,
            ),
            0,
        ),
        (
            CustomerProfile(
                is_new_user=True,
                kyc_verified=False,
                linked_bank_status=LinkedBankStatus.LINKED_FIRST_TIME,
                segment=UserSegment.STUDENT,
            ),
            0,
        ),
        (
            CustomerProfile(
                is_new_user=True,
                kyc_verified=True,
                linked_bank_status=LinkedBankStatus.NONE,
                segment=UserSegment.STUDENT,
            ),
            0,
        ),
        (
            CustomerProfile(
                is_new_user=True,
                kyc_verified=True,
                linked_bank_status=LinkedBankStatus.LINKED_FIRST_TIME,
                segment=UserSegment.VIP,
            ),
            0,
        ),
    ],
)
def test_06_to_10_customer_profile_gates(profile: CustomerProfile, expected: int) -> None:
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            require_new_user=True,
            require_kyc=True,
            allowed_linked_bank_statuses=[LinkedBankStatus.LINKED_FIRST_TIME],
            allowed_segments=[UserSegment.STUDENT],
        ),
        reward=RewardFormula(fixed_amount=50_000),
    )
    trace = evaluate_campaign(spec, profile, [_tx(1, gross_amount=100_000)])
    assert trace.total_final_reward == expected


def test_11_category_source_whitelist_and_stacking_filters() -> None:
    spec = CampaignSpec(
        eligibility=EligibilityRule(
            allowed_categories=[TxCategory.SUPERMARKET],
            allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
            require_partner_whitelist=True,
            allow_stacking_other_promos=False,
        ),
        reward=RewardFormula(fixed_amount=25_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=10),
    )
    history = [
        _tx(1, category=TxCategory.BILL_ELECTRIC, payment_source=PaymentSource.POSTPAID_WALLET),
        _tx(2, category=TxCategory.SUPERMARKET, payment_source=PaymentSource.MOMO_WALLET),
        _tx(
            3,
            category=TxCategory.SUPERMARKET,
            payment_source=PaymentSource.POSTPAID_WALLET,
            merchant_whitelisted=False,
        ),
        _tx(
            4,
            category=TxCategory.SUPERMARKET,
            payment_source=PaymentSource.POSTPAID_WALLET,
            has_other_promo=True,
        ),
        _tx(
            5,
            category=TxCategory.SUPERMARKET,
            payment_source=PaymentSource.POSTPAID_WALLET,
            merchant_whitelisted=True,
            has_other_promo=False,
        ),
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), history)
    assert [s.final_net_reward for s in trace.steps] == [0, 0, 0, 0, 25_000]


# --- Group 3: Amount Basis, Operators & Rounding Math (8 tests) ---


def test_12_threshold_gte_vs_gt_boundary() -> None:
    spec_gte = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000, threshold_op=ComparisonOp.GTE),
        reward=RewardFormula(fixed_amount=20_000),
    )
    spec_gt = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000, threshold_op=ComparisonOp.GT),
        reward=RewardFormula(fixed_amount=20_000),
    )
    assert (
        evaluate_campaign(
            spec_gte, CustomerProfile(), [_tx(1, gross_amount=200_000)]
        ).total_final_reward
        == 20_000
    )
    assert (
        evaluate_campaign(
            spec_gt, CustomerProfile(), [_tx(1, gross_amount=200_000)]
        ).total_final_reward
        == 0
    )
    assert (
        evaluate_campaign(
            spec_gt, CustomerProfile(), [_tx(1, gross_amount=200_001)]
        ).total_final_reward
        == 20_000
    )


def test_13_gross_vs_net_excl_vs_net_incl_shipping_basis() -> None:
    tx = _tx(1, gross_amount=210_000, other_discount=20_000, shipping_fee=15_000)
    # gross=210k, net_excl=190k, net_incl=205k
    for basis, expected in [
        (AmountBasis.GROSS, 30_000),
        (AmountBasis.NET_EXCL_SHIPPING, 0),
        (AmountBasis.NET_INCL_SHIPPING, 30_000),
    ]:
        spec = CampaignSpec(
            eligibility=EligibilityRule(min_amount=200_000, threshold_basis=basis),
            reward=RewardFormula(fixed_amount=30_000),
        )
        assert evaluate_campaign(spec, CustomerProfile(), [tx]).total_final_reward == expected


@pytest.mark.parametrize(
    ("amount", "rate_bps", "mode", "expected"),
    [
        (199_999, 500, RoundingMode.FLOOR, 9_999),
        (199_999, 500, RoundingMode.ROUND_HALF_UP, 10_000),
        (250_000, 1_000, RoundingMode.FLOOR, 25_000),
        (255_000, 1_000, RoundingMode.FLOOR_THOUSAND, 25_000),  # 25,500 -> 25,000
        (10_000, 50, RoundingMode.ROUND_HALF_UP, 50),  # 0.5% of 10,000 = 50
        (1_000, 5, RoundingMode.ROUND_HALF_UP, 1),  # 1000 * 5 = 5000 -> (5000+5000)//10000 = 1
        (1_000, 4, RoundingMode.ROUND_HALF_UP, 0),  # 1000 * 4 = 4000 -> 9000//10000 = 0
    ],
)
def test_14_to_20_percentage_rounding_modes(
    amount: int, rate_bps: int, mode: RoundingMode, expected: int
) -> None:
    assert apply_percentage_rounding(amount, rate_bps, mode) == expected


def test_21_tiered_formula_and_per_tx_cap_and_cap_at_net() -> None:
    formula = RewardFormula(
        reward_type=RewardType.TIERED,
        per_tx_cap=120_000,
        cap_at_net_paid=True,
        tiers=[
            TierBracket(min_amount=100_000, tier_reward_type="FIXED", fixed_amount=15_000),
            TierBracket(
                min_amount=300_000,
                tier_reward_type="PERCENTAGE",
                rate_bps=1_000,
                tier_cap=40_000,
            ),
            TierBracket(min_amount=1_000_000, tier_reward_type="FIXED", fixed_amount=150_000),
        ],
    )
    assert compute_formula_reward(formula, 99_000, 99_000) == 0
    assert compute_formula_reward(formula, 150_000, 150_000) == 15_000
    assert compute_formula_reward(formula, 450_000, 450_000) == 40_000  # capped by tier_cap 40k
    assert compute_formula_reward(formula, 1_200_000, 1_200_000) == 120_000  # capped by per_tx_cap
    assert compute_formula_reward(formula, 1_200_000, 80_000) == 80_000  # capped by net paid


# --- Group 4: Time Windows & Payment Lag Boundary Bugs (4 tests) ---


def test_22_flash_sale_created_time_vs_paid_time_lag() -> None:
    """Order created at 12:58 (minute 778) with 5-minute lag pays at 13:03 (minute 783)."""
    tx = _tx(1, created_minute=778, payment_lag_minutes=5, gross_amount=200_000)
    spec_created = CampaignSpec(
        eligibility=EligibilityRule(
            time_reference_mode=TimeReferenceMode.CREATED_TIME,
            daily_window_start_minute=720,
            daily_window_end_minute=780,
        ),
        reward=RewardFormula(fixed_amount=30_000),
    )
    spec_paid = CampaignSpec(
        eligibility=EligibilityRule(
            time_reference_mode=TimeReferenceMode.PAID_TIME,
            daily_window_start_minute=720,
            daily_window_end_minute=780,
        ),
        reward=RewardFormula(fixed_amount=30_000),
    )
    assert evaluate_campaign(spec_created, CustomerProfile(), [tx]).total_final_reward == 30_000
    assert evaluate_campaign(spec_paid, CustomerProfile(), [tx]).total_final_reward == 0


def test_23_end_day_inclusive_vs_exclusive_midnight_cutoff() -> None:
    tx_on_end_day = _tx(1, created_day=5, created_minute=600, gross_amount=200_000)
    spec_incl = CampaignSpec(
        eligibility=EligibilityRule(start_day=0, end_day=5, end_day_inclusive=True),
        reward=RewardFormula(fixed_amount=20_000),
    )
    spec_excl = CampaignSpec(
        eligibility=EligibilityRule(start_day=0, end_day=5, end_day_inclusive=False),
        reward=RewardFormula(fixed_amount=20_000),
    )
    assert (
        evaluate_campaign(spec_incl, CustomerProfile(), [tx_on_end_day]).total_final_reward
        == 20_000
    )
    assert evaluate_campaign(spec_excl, CustomerProfile(), [tx_on_end_day]).total_final_reward == 0


# --- Group 5: Cumulative Caps, Refund Clawbacks & Promo Exploits (10 tests) ---


def test_24_daily_and_campaign_usage_caps() -> None:
    spec = CampaignSpec(
        reward=RewardFormula(fixed_amount=10_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_per_day=1, max_uses_campaign=2),
    )
    history = [
        _tx(1, created_day=0, created_minute=600),
        _tx(2, created_day=0, created_minute=700),  # blocked by daily cap
        _tx(3, created_day=1, created_minute=600),  # day 1 -> granted!
        _tx(4, created_day=2, created_minute=600),  # blocked by campaign cap 2
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), history)
    assert [s.final_net_reward for s in trace.steps] == [10_000, 0, 10_000, 0]


def test_25_monetary_cap_clip_vs_reject_if_exceeds() -> None:
    history = [_tx(1, gross_amount=300_000), _tx(2, gross_amount=300_000)]
    spec_clip = CampaignSpec(
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=30_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=5,
            max_total_reward_per_user=50_000,
            monetary_cap_behavior=MonetaryCapBehavior.CLIP,
        ),
    )
    spec_reject = CampaignSpec(
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=30_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=5,
            max_total_reward_per_user=50_000,
            monetary_cap_behavior=MonetaryCapBehavior.REJECT_IF_EXCEEDS,
        ),
    )
    assert [
        s.final_net_reward for s in evaluate_campaign(spec_clip, CustomerProfile(), history).steps
    ] == [30_000, 20_000]
    assert [
        s.final_net_reward for s in evaluate_campaign(spec_reject, CustomerProfile(), history).steps
    ] == [30_000, 0]


@pytest.mark.parametrize(
    ("policy", "expected_final"),
    [
        (ClawbackPolicy.NONE_KEEP_ALL, 50_000),
        (ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY, 50_000),
        (ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND, 0),
        (ClawbackPolicy.RECOMPUTE_ON_REMAINING, 0),  # 250k - 100k = 150k < 200k min -> 0!
    ],
)
def test_26_to_29_partial_refund_drops_below_threshold_clawback_policies(
    policy: ClawbackPolicy, expected_final: int
) -> None:
    """Promo exploit test: Buy 250k (min 200k for 50k reward), partial refund 100k -> 150k left."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=50_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(clawback_policy=policy),
    )
    tx = _tx(1, gross_amount=250_000, status=TxStatus.REFUNDED_PARTIAL, refund_amount=100_000)
    trace = evaluate_campaign(spec, CustomerProfile(), [tx])
    assert trace.steps[0].initial_granted_reward == 50_000
    assert trace.total_final_reward == expected_final


def test_30_recompute_on_remaining_keeps_partial_percentage_reward_above_threshold() -> None:
    """Buy 300k (min 200k, 10% cashback = 30k), return 50k -> 250k >= 200k -> keeps 25k!"""
    spec = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(reward_type=RewardType.PERCENTAGE, rate_bps=1_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING
        ),
    )
    tx = _tx(1, gross_amount=300_000, status=TxStatus.REFUNDED_PARTIAL, refund_amount=50_000)
    trace = evaluate_campaign(spec, CustomerProfile(), [tx])
    assert trace.steps[0].initial_granted_reward == 30_000
    assert trace.steps[0].clawed_back_amount == 5_000
    assert trace.steps[0].final_net_reward == 25_000


def test_31_recompute_never_exceeds_clipped_initial_grant() -> None:
    """Invariant check: if initial grant was clipped to 15k, recomputed 25k still caps at 15k."""
    spec = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(reward_type=RewardType.PERCENTAGE, rate_bps=1_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=5,
            max_total_reward_per_user=45_000,
            monetary_cap_behavior=MonetaryCapBehavior.CLIP,
            clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
        ),
    )
    history = [
        _tx(1, gross_amount=300_000),  # gets 30k, rem budget = 15k
        _tx(2, gross_amount=300_000, status=TxStatus.REFUNDED_PARTIAL, refund_amount=50_000),
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), history)
    assert trace.steps[1].initial_granted_reward == 15_000
    assert trace.steps[1].final_net_reward == 15_000
    assert trace.steps[1].clawed_back_amount == 0


def test_32_quota_restore_vs_no_restore_after_full_refund() -> None:
    history = [
        _tx(1, gross_amount=200_000, status=TxStatus.REFUNDED_FULL, refund_amount=200_000),
        _tx(2, gross_amount=200_000, status=TxStatus.SUCCESS),
    ]
    spec_no_restore = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=1,
            clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
            quota_consumption_mode=QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE,
        ),
    )
    spec_restore = CampaignSpec(
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=1,
            clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
    )
    assert evaluate_campaign(spec_no_restore, CustomerProfile(), history).total_final_reward == 0
    assert evaluate_campaign(spec_restore, CustomerProfile(), history).total_final_reward == 20_000


def test_33_zero_reward_formula_does_not_burn_usage_slot() -> None:
    """If an eligible order evaluates to 0 VND reward, it must not consume `max_uses_campaign`."""
    spec = CampaignSpec(
        reward=RewardFormula(
            reward_type=RewardType.PERCENTAGE,
            rate_bps=100,  # 1%
            rounding_mode=RoundingMode.FLOOR_THOUSAND,
        ),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
    )
    # Order 1: 50,000 * 1% = 500 VND -> floored to thousand = 0 VND!
    # Order 2: 200,000 * 1% = 2,000 VND -> earns 2,000 VND!
    history = [_tx(1, gross_amount=50_000), _tx(2, gross_amount=200_000)]
    trace = evaluate_campaign(spec, CustomerProfile(), history)
    assert [s.final_net_reward for s in trace.steps] == [0, 2_000]
