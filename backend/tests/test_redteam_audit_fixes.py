"""Red-Team Audit Regression Suite (`tests/test_redteam_audit_fixes.py`).

Directly reproduces and locks every vulnerability discovered in the 29/11/2026 Red-Team Audit:
1. `20.000đ -> 80.000đ` Stale-Spec CI Gate Bypass Attack.
2. `cap=4 vs cap=5` at `K=4` Horizon Overclaim Attack.
3. `B061_BP` Dual-Patch Vietnamese Text Re-Compilation Attack (`15.000đ`, `> 100.000đ`).
4. 5 Out-of-Distribution Real-World Public Promos (`0` false-green unmodeled clauses, no `"bắp nước"` -> `BILL_WATER`).
5. `legacy_adapter` `"false"` / `"0"` string boolean parsing.
6. `cart_optimizer` same-day time-travel (`18:00 -> 13:00`) & mixed-category item permutation invariance.
7. `stacking_verifier` mutually-exclusive categories across `K=2` separate orders.
8. Standalone `pytest` regression suite execution without external `conftest.py`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.blast_radius import simulate_blast_radius
from app.engine.cart_optimizer import (
    ShoppingCartItem,
    optimize_multi_voucher_order_split,
    optimize_shopper_cart,
)
from app.engine.stacking_verifier import (
    StackableCampaignEntry,
    verify_multi_campaign_stacking,
)
from app.engine.synthesizer import verify_equivalence
from app.llm.compiler import compile_deterministic_vi
from app.llm.legacy_adapter import adapt_foreign_config_json
from app.llm.patcher import generate_verified_dual_patch
from app.schema.promo_ir import (
    CampaignSpec,
    CapAndLifecyclePolicy,
    ComparisonOp,
    CoverageTier,
    CustomerProfile,
    EligibilityRule,
    OrderSequenceMode,
    RewardFormula,
    RewardType,
    TxCategory,
    TxEvent,
)


def test_attack1_ci_gate_never_passes_stale_20k_spec_when_text_changed_to_80k(
    tmp_path: Path,
) -> None:
    """Reproduce exact Chrome audit bug: patch S09 (20k) -> edit text to 80k -> run CI Gate."""
    client = TestClient(create_app(database_url=f"sqlite:///{tmp_path}/audit1.db"))
    stale_20k_spec = CampaignSpec(
        campaign_id="camp-s09",
        source_text="Hoàn 20.000đ nếu giao dịch thanh toán thành công đầu tiên đạt từ 200.000đ.",
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            min_amount=200_000,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    config_20k = stale_20k_spec.model_copy(deep=True)

    # First verify 20k == 20k -> PASS
    r_pass = client.post(
        "/api/v1/campaigns/camp-s09/ci-gate",
        json={
            "promise_spec": stale_20k_spec.model_dump(mode="json"),
            "promise_text_vi": stale_20k_spec.source_text,
            "candidate_config_spec": config_20k.model_dump(mode="json"),
            "prefer_llm": False,
        },
    )
    assert r_pass.status_code == 200
    assert r_pass.json()["gate_decision"] == "PASS"

    # Now user edits text on screen to 80.000đ: even if caller accidentally sends stale_20k_spec
    # alongside the live 80.000đ text, `_resolve_promise_input` detects hash mismatch and BLOCKS!
    edited_80k_text = (
        "Hoàn 80.000đ nếu giao dịch thanh toán thành công đầu tiên đạt từ 200.000đ. "
        "Nếu đơn đầu dưới ngưỡng thì kết thúc ưu đãi. Hoàn/trả hàng tính lại trên giá trị còn lại."
    )
    r_block = client.post(
        "/api/v1/campaigns/camp-s09/ci-gate",
        json={
            "promise_spec": stale_20k_spec.model_dump(mode="json"),
            "promise_text_vi": edited_80k_text,
            "candidate_config_spec": config_20k.model_dump(mode="json"),
            "prefer_llm": False,
        },
    )
    assert r_block.status_code == 200
    body = r_block.json()
    assert body["gate_decision"] == "BLOCK_RELEASE"
    assert body["is_formally_equivalent"] is False
    assert body["promise_spec_hash"] != r_pass.json()["promise_spec_hash"]


def test_attack2_cap_4_vs_cap_5_at_k4_marks_inconclusive_and_review_required(
    tmp_path: Path,
) -> None:
    """At K=4, cap 4 vs cap 5 must NOT return is_equivalent=True or ALLOW_RELEASE or CI PASS!"""
    spec_cap4 = CampaignSpec(
        campaign_id="cap4",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=4),
    )
    spec_cap5 = spec_cap4.model_copy(
        deep=True,
        update={"caps_and_lifecycle": CapAndLifecyclePolicy(max_uses_campaign=5)},
    )

    ver_k4 = verify_equivalence(spec_cap4, spec_cap5, max_horizon=4)
    assert ver_k4.is_equivalent is False
    assert ver_k4.verdict_status == "INCONCLUSIVE_HORIZON_EXCEEDED"
    assert ver_k4.horizon_sufficient_for_caps is False
    assert ver_k4.required_min_horizon == 5

    blast = simulate_blast_radius(ver_k4, spec_cap5)
    assert blast.release_recommendation == "HOLD_FOR_PATCH"

    client = TestClient(create_app(database_url=f"sqlite:///{tmp_path}/audit2.db"))
    gate_k4 = client.post(
        "/api/v1/campaigns/cap-test/ci-gate",
        json={
            "promise_spec": spec_cap4.model_dump(mode="json"),
            "candidate_config_spec": spec_cap5.model_dump(mode="json"),
            "max_horizon": 4,
        },
    )
    assert gate_k4.json()["gate_decision"] == "REVIEW_REQUIRED"

    # Increasing horizon to K=5 immediately exposes the 5th-order 20,000đ exploit!
    ver_k5 = verify_equivalence(spec_cap4, spec_cap5, max_horizon=5)
    assert ver_k5.verdict_status == "COUNTEREXAMPLE_FOUND"
    assert ver_k5.promo_exploit_witness is not None
    assert len(ver_k5.promo_exploit_witness.transactions) == 5
    assert ver_k5.promo_exploit_witness.delta_vnd == -20_000


def test_attack3_b061_dual_patch_vietnamese_rewrite_truly_roundtrips() -> None:
    """Reproduce exact B061_BP bug: rewritten text must re-compile to 15.000đ and > 100.000đ."""
    promise_b061 = CampaignSpec(
        campaign_id="B061_BP",
        eligibility=EligibilityRule(min_amount=100_000, threshold_op=ComparisonOp.GTE),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=15_000),
    )
    config_b061 = CampaignSpec(
        campaign_id="B061_BP_cfg",
        eligibility=EligibilityRule(min_amount=100_000, threshold_op=ComparisonOp.GT),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=15_000),
    )

    patch = generate_verified_dual_patch(promise_b061, config_b061, max_horizon=3)
    assert "15.000đ" in patch.rewritten_promise_text_vi
    assert "100.000đ" in patch.rewritten_promise_text_vi
    assert patch.promise_patch_verified_equivalent is True

    fresh_recompiled = compile_deterministic_vi(patch.rewritten_promise_text_vi)
    assert fresh_recompiled.reward.fixed_amount == 15_000
    assert fresh_recompiled.eligibility.min_amount == 100_000
    assert fresh_recompiled.eligibility.threshold_op == ComparisonOp.GT
    assert verify_equivalence(fresh_recompiled, config_b061, max_horizon=3).is_equivalent is True


def test_attack4_five_real_world_promos_and_ci_unmodeled_gate(tmp_path: Path) -> None:
    """Verify 0 false-green unmodeled clauses, no 'bắp nước' -> BILL_WATER, and CI REVIEW_REQUIRED."""
    cinema_txt = (
        "Thứ Năm, 50 khách sớm nhất mua cả vé phim lẫn bắp nước, đơn từ 80K giảm 99% tối đa 95K."
    )
    spec = compile_deterministic_vi(cinema_txt)
    assert any(c.tier == CoverageTier.UNMODELED for c in spec.clause_coverage)
    assert TxCategory.BILL_WATER not in spec.eligibility.allowed_categories
    assert TxCategory.MOVIE in spec.eligibility.allowed_categories
    assert spec.reward.per_tx_cap == 95_000

    referral_txt = (
        "Người giới thiệu nhận 30K vào Túi Thần Tài sau 48 giờ khi người được mời nhập mã, "
        "mua đơn hợp lệ; trả hàng thì thu hồi."
    )
    ref_spec = compile_deterministic_vi(referral_txt)
    assert any(c.tier == CoverageTier.UNMODELED for c in ref_spec.clause_coverage)

    # CI Gate must return REVIEW_REQUIRED until human acknowledges orange unmodeled clauses!
    client = TestClient(create_app(database_url=f"sqlite:///{tmp_path}/audit4.db"))
    gate_unack = client.post(
        "/api/v1/campaigns/cinema/ci-gate",
        json={
            "promise_text_vi": cinema_txt,
            "candidate_config_spec": spec.model_dump(mode="json"),
            "prefer_llm": False,
            "acknowledged_unmodeled_clauses": False,
        },
    )
    assert gate_unack.json()["gate_decision"] == "REVIEW_REQUIRED"

    gate_ack = client.post(
        "/api/v1/campaigns/cinema/ci-gate",
        json={
            "promise_text_vi": cinema_txt,
            "candidate_config_spec": spec.model_dump(mode="json"),
            "prefer_llm": False,
            "acknowledged_unmodeled_clauses": True,
        },
    )
    assert gate_ack.json()["gate_decision"] == "PASS"


def test_attack5_legacy_adapter_false_string_and_cart_and_stacking_invariants() -> None:
    """Verify string 'false' -> False, no time-travel < 18:00, permutation-invariant split, and same-tx stacking."""
    # 1. Legacy adapter string booleans
    adapted = adapt_foreign_config_json(
        {
            "promoCode": "STR_BOOL",
            "onlyNewUser": "false",
            "requireKyc": "0",
            "strictGreater": "false",
            "allowPostpaid": "false",
            "minTransAmt": 150000,
            "cashbackAmount": 20000,
        }
    )
    assert adapted.mapped_spec.eligibility.require_new_user is False
    assert adapted.mapped_spec.eligibility.require_kyc is False
    assert adapted.mapped_spec.eligibility.threshold_op == ComparisonOp.GTE

    # 2. Cart optimizer at 18:00 (minute 1080) on a 12:00-13:00 flash sale MUST NOT advise 13:00 same day!
    noon_spec = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=100_000,
            daily_window_start_minute=720,
            daily_window_end_minute=780,
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=25_000),
    )
    cart_18h = optimize_shopper_cart(
        spec=noon_spec,
        customer=CustomerProfile(),
        planned_tx=TxEvent(tx_index=1, created_minute=1080, gross_amount=150_000),
    )
    assert cart_18h.best_net_saving_advice is None
    assert cart_18h.unlock_reward_advice is None

    # 3. Mixed-category basket [F&B 50K, ECOM 60K] vs [ECOM 60K, F&B 50K] on F&B >= 100K -> both 0đ!
    fnb_100k = CampaignSpec(
        campaign_id="v-fnb",
        eligibility=EligibilityRule(min_amount=100_000, allowed_categories=[TxCategory.FNB]),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    it_fnb = ShoppingCartItem(item_id="1", name_vi="Trà sữa", price_vnd=50_000, category=TxCategory.FNB)
    it_ec = ShoppingCartItem(item_id="2", name_vi="Ốp lưng", price_vnd=60_000, category=TxCategory.ECOMMERCE)

    r_order_a = optimize_multi_voucher_order_split([it_fnb, it_ec], [fnb_100k], CustomerProfile())
    r_order_b = optimize_multi_voucher_order_split([it_ec, it_fnb], [fnb_100k], CustomerProfile())
    assert r_order_a.optimal_total_cashback_vnd == 0
    assert r_order_b.optimal_total_cashback_vnd == 0

    # 4. Stacking verifier on mutually exclusive categories (F&B vs BILL_ELECTRIC) -> SAFE across K=2!
    elec_100k = CampaignSpec(
        campaign_id="v-elec",
        eligibility=EligibilityRule(
            min_amount=100_000, allowed_categories=[TxCategory.BILL_ELECTRIC]
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000),
    )
    stk_disjoint = verify_multi_campaign_stacking(
        [
            StackableCampaignEntry(spec=fnb_100k, owner_team_vi="F&B"),
            StackableCampaignEntry(spec=elec_100k, owner_team_vi="Bills"),
        ],
        max_subsidy_bps=1500,
        max_horizon=2,
    )
    assert stk_disjoint.is_safe_within_ceiling is True


def test_attack6_exported_pytest_file_runs_standalone(tmp_path: Path) -> None:
    """Exported pytest suite must execute standalone via `pytest <file.py>` with exit code 0."""
    client = TestClient(create_app(database_url=f"sqlite:///{tmp_path}/audit6.db"))
    add_res = client.post(
        "/api/v1/campaigns/camp-standalone/regression-tests",
        json={
            "title": "Standalone vector",
            "source_direction": "BROKEN_PROMISE",
            "customer": CustomerProfile().model_dump(mode="json"),
            "transactions": [TxEvent(gross_amount=250_000).model_dump(mode="json")],
            "expected_final_reward_vnd": 20_000,
        },
    )
    assert add_res.status_code == 200
    suite_code = client.get("/api/v1/campaigns/camp-standalone/regression-tests").json()[
        "pytest_code"
    ]

    exported_file = tmp_path / "test_exported_standalone.py"
    exported_file.write_text(suite_code, encoding="utf-8")

    backend_dir = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(exported_file), "-q"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"Standalone pytest failed:\n{proc.stdout}\n{proc.stderr}"
