from pathlib import Path

import pytest
import z3
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import compute_required_min_horizon, verify_equivalence
from app.engine.z3_compiler import SymbolicWorld, compile_campaign_spec
from app.schema.promo_ir import (
    CampaignSpec,
    CapAndLifecyclePolicy,
    ComparisonOp,
    CustomerProfile,
    DiscrepancyRiskType,
    EligibilityRule,
    OrderSequenceMode,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    TierBracket,
    TxEvent,
    TxStatus,
)


def asserted_payouts(spec: CampaignSpec, history: list[TxEvent], expected: list[int]) -> None:
    customer = CustomerProfile()
    trace = evaluate_campaign(spec, customer, history)
    assert [s.final_net_reward for s in trace.steps] == expected
    world = SymbolicWorld(horizon=len(history))
    compiled = compile_campaign_spec(world, spec)
    solver = z3.Solver(ctx=world.ctx)
    solver.add(*world.constraints, *world.pin_concrete_input(customer, history))
    assert solver.check() == z3.sat
    # Every model of the pinned history must agree, including awards later clawed back.
    solver.add(
        z3.Or(
            *(
                expr != amount
                for expressions, amounts in (
                    (compiled.step_final_rewards, expected),
                    (
                        compiled.step_initial_rewards,
                        [s.initial_granted_reward for s in trace.steps],
                    ),
                )
                for expr, amount in zip(expressions, amounts, strict=True)
            )
        )
    )
    assert solver.check() == z3.unsat


def test_payment_overtakes_at_two_orders() -> None:
    first_paid = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX, min_amount=100_000
        )
    )
    first_created = CampaignSpec(
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_ATTEMPTED_TX, min_amount=100_000
        )
    )
    a = TxEvent(tx_index=1, created_minute=600, payment_lag_minutes=90, gross_amount=200_000)
    b = TxEvent(tx_index=2, created_minute=620, gross_amount=50_000)
    asserted_payouts(first_paid, [a, b], [0, 0])
    asserted_payouts(first_created, [a, b], [20_000, 0])
    asserted_payouts(first_paid, [a, b.model_copy(update={"gross_amount": 200_000})], [0, 20_000])
    verification = verify_equivalence(first_paid, first_created, max_horizon=2)
    assert verification.risk_type == DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH
    assert verification.broken_promise_witness and verification.promo_exploit_witness


@pytest.mark.parametrize(
    "refund_lag,expected", [(69, [20_000, 0]), (70, [20_000, 0]), (71, [0, 0])]
)
def test_quota_and_budget_follow_actual_refund_settlement(
    refund_lag: int, expected: list[int]
) -> None:
    # B pays before A. Its refunded reward stops counting at or before A's settlement minute.
    a = TxEvent(tx_index=1, created_minute=600, payment_lag_minutes=90)
    b = TxEvent(
        tx_index=2,
        created_minute=620,
        status=TxStatus.REFUNDED_FULL,
        refund_amount=200_000,
        refund_lag_minutes=refund_lag,
    )
    for caps in (
        CapAndLifecyclePolicy(
            max_uses_campaign=None,
            max_uses_per_day=1,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
        CapAndLifecyclePolicy(
            max_uses_campaign=None,
            max_total_reward_per_user=20_000,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
    ):
        asserted_payouts(CampaignSpec(caps_and_lifecycle=caps), [a, b], expected)
    tied = TxEvent(tx_index=2, created_minute=620, payment_lag_minutes=70)
    asserted_payouts(CampaignSpec(), [a, tied], [20_000, 0])


def test_small_tier_budget_requires_manual_review(tmp_path: Path) -> None:
    spec = CampaignSpec(
        reward=RewardFormula(
            reward_type=RewardType.TIERED,
            tiers=[
                TierBracket(min_amount=0, fixed_amount=10_000),
                TierBracket(
                    min_amount=100_000_000, threshold_op=ComparisonOp.GT, fixed_amount=1_000_000
                ),
            ],
        ),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=None, max_total_reward_per_user=60_000
        ),
    )
    config = spec.model_copy(deep=True)
    config.caps_and_lifecycle.max_total_reward_per_user = 70_000
    assert compute_required_min_horizon(spec, config) == 7
    history = [TxEvent(tx_index=i + 1) for i in range(7)]
    assert [
        evaluate_campaign(s, CustomerProfile(), history).total_final_reward for s in (spec, config)
    ] == [60_000, 70_000]
    with TestClient(create_app(database_url=f"sqlite:///{tmp_path}/caps.db")) as client:
        response = client.post(
            "/api/v1/campaigns/caps/ci-gate",
            json={
                "promise_spec": spec.model_dump(mode="json"),
                "candidate_config_spec": config.model_dump(mode="json"),
                "max_horizon": 4,
            },
        )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["gate_decision"] == "REVIEW_REQUIRED"
    assert result["verification"]["horizon_sufficient_for_caps"] is False
    assert result["verification"]["verdict_status"] == "INCONCLUSIVE_HORIZON_EXCEEDED"

    # With a hard (non-restored) three-use limit the budget cannot be approached.
    for candidate in (spec, config):
        candidate.caps_and_lifecycle.max_uses_campaign = 3
    assert verify_equivalence(spec, config, max_horizon=4).verdict_status == "EQUIVALENT_WITHIN_K"
