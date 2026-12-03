"""Adversarial Red-Team Regression Suite (v2 Hardening).

Locks every vulnerability identified during the independent 8-dimension audit:
- Group A: Vietnamese NLP negation, VAT distractors, reward_basis, cross-month dates,
  local threshold scope, and out-of-scope (`UNMODELED`) detection.
- Group B: Z3 horizon soundness escapes (`CLIP/REJECT`, `RESTORE/NO_RESTORE`, `TIERED`,
  `FIXED+per_tx_cap`), settlement-order semantics, Dual Patcher round-trip fidelity,
  and ambiguity resolution non-overwrite + dynamic horizon + integer `%` rounding.
- Group C: Security & API hardening (RCE-safe codegen, optional `GIU_LOI_API_KEY`,
  `CiGateAuditRecord` persistence, `verify_cache` campaign isolation, base64 size cap,
  bounded rate limiter, Java/Go adapter templates).
- Group D: Auxiliary engines (stacking external discount bound, legacy adapter rate=1 &
  zero placeholder, cart optimizer non-mergeable services & owned payment sources).
"""

from __future__ import annotations

import ast
import tempfile
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.rate_limit import SlidingWindowRateLimiter
from app.api.regression_export import (
    RegressionCaseDTO,
    render_go_test_code,
    render_junit5_java_code,
    render_pytest_suite_code,
)
from app.db.models import CiGateAuditRecord
from app.engine.cart_optimizer import ShoppingCartItem, optimize_multi_voucher_order_split
from app.engine.interpreter import evaluate_campaign
from app.engine.stacking_verifier import (
    build_default_stacking_preset,
    verify_multi_campaign_stacking,
)
from app.engine.synthesizer import compute_required_min_horizon, verify_equivalence
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.compiler import compile_deterministic_vi
from app.llm.legacy_adapter import adapt_foreign_config_json
from app.llm.patcher import generate_verified_dual_patch
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    CoverageTier,
    CustomerProfile,
    DiscrepancyRiskType,
    EligibilityRule,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    TierBracket,
    TxCategory,
    TxEvent,
    TxStatus,
    UserSegment,
)


# ---------------------------------------------------------------------------
# GROUP A: VIETNAMESE NLP & OUT-OF-SCOPE HARDENING
# ---------------------------------------------------------------------------
def test_a1_negated_payment_source_and_new_user() -> None:
    text = (
        "Hoàn 30.000đ cho đơn mua sắm từ 200.000đ. "
        "Không áp dụng thanh toán qua Thẻ tín dụng. Không yêu cầu khách hàng mới."
    )
    spec = compile_deterministic_vi(text, campaign_id="a1")
    assert spec.eligibility.require_new_user is False
    assert PaymentSource.CREDIT_CARD not in spec.eligibility.allowed_payment_sources
    assert PaymentSource.MOMO_WALLET in spec.eligibility.allowed_payment_sources


def test_a2_double_negation_threshold() -> None:
    text = "Hoàn 30.000đ cho đơn mua sắm. Không áp dụng cho giao dịch dưới 300.000đ."
    spec = compile_deterministic_vi(text, campaign_id="a2")
    assert spec.eligibility.min_amount == 300_000
    assert spec.eligibility.threshold_op == ComparisonOp.GTE


def test_a3_vat_8_percent_distractor() -> None:
    text = "Hoàn 50.000đ cho đơn hàng từ 300.000đ (giá đã bao gồm thuế VAT 8%)."
    spec = compile_deterministic_vi(text, campaign_id="a3")
    assert spec.reward.reward_type == RewardType.FIXED
    assert spec.reward.fixed_amount == 50_000
    assert spec.reward.rate_bps == 0


def test_a4_gross_percentage_reward_basis() -> None:
    text = (
        "Hoàn 10% tối đa 50.000đ tính trên tổng giá trị sản phẩm trước khi trừ mã giảm "
        "cho đơn từ 200.000đ (làm tròn xuống)."
    )
    spec = compile_deterministic_vi(text, campaign_id="a4")
    assert spec.eligibility.threshold_basis == AmountBasis.GROSS
    assert spec.reward.reward_basis == AmountBasis.GROSS


def test_a5_cross_month_calendar_range_and_over30_unmodeled() -> None:
    spec_10d = compile_deterministic_vi(
        "Áp dụng từ ngày 25/11 đến hết ngày 05/12: hoàn 20.000đ cho đơn từ 100.000đ.",
        campaign_id="a5_10d",
    )
    assert spec_10d.eligibility.start_day == 0
    assert spec_10d.eligibility.end_day == 10

    spec_long = compile_deterministic_vi(
        "Áp dụng từ ngày 01/01 đến hết ngày 15/03: hoàn 20.000đ cho đơn từ 100.000đ.",
        campaign_id="a5_long",
    )
    assert any(c.tier == CoverageTier.UNMODELED for c in spec_long.clause_coverage)


def test_a6_bare_threshold_and_full_clawback_phrase() -> None:
    spec = compile_deterministic_vi(
        "Hoàn 20.000đ cho đơn hàng 200.000đ. Hoàn trả bất kỳ phần nào sẽ thu hồi toàn bộ.",
        campaign_id="a6",
    )
    assert spec.eligibility.min_amount == 200_000
    assert spec.caps_and_lifecycle.clawback_policy == ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND


def test_a7_local_tro_len_scope() -> None:
    spec = compile_deterministic_vi(
        "Hoàn 20.000đ cho đơn trên 200.000đ. Khách mua từ 2 lần trở lên cũng chỉ nhận 1 lần.",
        campaign_id="a7",
    )
    assert spec.eligibility.threshold_op == ComparisonOp.GT


def test_a8_fresh_oos_promos_flagged_unmodeled() -> None:
    oos_samples = [
        "Hoàn 30.000đ cho đơn từ 150.000đ, chỉ áp dụng tại các cửa hàng ở TP.HCM và Hà Nội.",
        "Giảm 20% tối đa 40.000đ cho đơn từ 200.000đ khi mua tối thiểu 3 sản phẩm trở lên.",
        "Hoàn 50.000đ cho khách hàng có sinh nhật trong tháng, đơn từ 300.000đ.",
        "Hoàn 15% tối đa 100.000đ cho đơn từ 500.000đ bằng thẻ tín dụng Vietcombank đầu BIN 512824.",
        "Đơn từ 200.000đ tặng mã giảm 30.000đ cho đơn hàng tiếp theo, hạn sử dụng 7 ngày.",
        "Hoàn 25.000đ cho đơn từ 200.000đ. Không áp dụng hóa đơn điện, ngoại trừ khách VIP trả Ví Trả Sau.",
    ]
    for idx, txt in enumerate(oos_samples):
        spec = compile_deterministic_vi(txt, campaign_id=f"oos_{idx}")
        assert any(
            c.tier == CoverageTier.UNMODELED for c in spec.clause_coverage
        ), f"Failed to flag UNMODELED for: {txt}"


# ---------------------------------------------------------------------------
# GROUP B: Z3 HORIZON SOUNDNESS, SETTLEMENT ORDER, DUAL PATCHER & AMBIGUITY
# ---------------------------------------------------------------------------
def test_b1a_clip_vs_reject_horizon_soundness() -> None:
    sp = CampaignSpec(
        campaign_id="b1a_p",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=5,
            max_total_reward_per_user=90_000,
            monetary_cap_behavior=MonetaryCapBehavior.CLIP,
        ),
    )
    sc = sp.model_copy(deep=True)
    sc.caps_and_lifecycle.monetary_cap_behavior = MonetaryCapBehavior.REJECT_IF_EXCEEDS

    assert compute_required_min_horizon(sp, sc) >= 5
    v4 = verify_equivalence(sp, sc, max_horizon=4)
    assert v4.verdict_status == "INCONCLUSIVE_HORIZON_EXCEEDED"
    assert v4.is_equivalent is False

    v5 = verify_equivalence(sp, sc, max_horizon=5)
    assert v5.risk_type == DiscrepancyRiskType.BROKEN_PROMISE
    assert v5.broken_promise_witness is not None
    assert v5.broken_promise_witness.delta_vnd == 10_000


def test_b1b_restore_vs_no_restore_horizon_soundness() -> None:
    sp = CampaignSpec(
        campaign_id="b1b_p",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=4,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
    )
    sc = sp.model_copy(deep=True)
    sc.caps_and_lifecycle.quota_consumption_mode = QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE

    assert compute_required_min_horizon(sp, sc) >= 5
    v4 = verify_equivalence(sp, sc, max_horizon=4)
    assert v4.verdict_status == "INCONCLUSIVE_HORIZON_EXCEEDED"
    assert v4.is_equivalent is False

    v5 = verify_equivalence(sp, sc, max_horizon=5)
    assert v5.risk_type == DiscrepancyRiskType.BROKEN_PROMISE


def test_b1c_and_b1d_tiered_and_capped_fixed_horizon() -> None:
    sp_tier = CampaignSpec(
        campaign_id="b1c_p",
        reward=RewardFormula(
            reward_type=RewardType.TIERED,
            tiers=[
                TierBracket(min_amount=100_000, tier_reward_type="FIXED", fixed_amount=10_000),
                TierBracket(min_amount=300_000, tier_reward_type="FIXED", fixed_amount=20_000),
            ],
        ),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=None, max_total_reward_per_user=100_000
        ),
    )
    sc_tier = sp_tier.model_copy(deep=True)
    sc_tier.caps_and_lifecycle.max_total_reward_per_user = 110_000
    assert compute_required_min_horizon(sp_tier, sc_tier) >= 6

    sp_fix = CampaignSpec(
        campaign_id="b1d_p",
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000, per_tx_cap=10_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=None,
            max_total_reward_per_user=45_000,
            monetary_cap_behavior=MonetaryCapBehavior.CLIP,
        ),
    )
    sc_fix = sp_fix.model_copy(deep=True)
    sc_fix.caps_and_lifecycle.monetary_cap_behavior = MonetaryCapBehavior.REJECT_IF_EXCEEDS
    assert compute_required_min_horizon(sp_fix, sc_fix) >= 5


def test_b2a_settlement_order_first_successful_tx() -> None:
    spec = CampaignSpec(
        campaign_id="b2a",
        eligibility=EligibilityRule(
            order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            min_amount=200_000,
        ),
        reward=RewardFormula(fixed_amount=50_000),
    )
    # Tx1 created earlier (10:00) but paid at 10:20 (<200k); Tx2 created at 10:05 and paid at 10:06 (250k)!
    txs = [
        TxEvent(tx_index=1, created_minute=600, payment_lag_minutes=20, gross_amount=100_000),
        TxEvent(tx_index=2, created_minute=605, payment_lag_minutes=1, gross_amount=250_000),
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), txs)
    assert trace.total_final_reward == 50_000
    assert trace.steps[0].tx_index == 1 and trace.steps[0].final_net_reward == 0
    assert trace.steps[1].tx_index == 2 and trace.steps[1].final_net_reward == 50_000


def test_b3_dual_patcher_round_trip_5_edge_specs() -> None:
    base = CampaignSpec(
        campaign_id="base",
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=20_000),
    )
    edge_configs = [
        # 1. Unlimited campaign uses
        CampaignSpec(
            campaign_id="e1",
            eligibility=EligibilityRule(min_amount=200_000),
            reward=RewardFormula(fixed_amount=20_000),
            caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=None),
        ),
        # 2. PERCENTAGE + GROSS reward_basis
        CampaignSpec(
            campaign_id="e2",
            eligibility=EligibilityRule(min_amount=200_000, threshold_basis=AmountBasis.GROSS),
            reward=RewardFormula(
                reward_type=RewardType.PERCENTAGE,
                rate_bps=1_000,
                reward_basis=AmountBasis.GROSS,
                per_tx_cap=50_000,
            ),
        ),
        # 3. end_minute_inclusive=False
        CampaignSpec(
            campaign_id="e3",
            eligibility=EligibilityRule(
                min_amount=200_000,
                daily_window_start_minute=720,
                daily_window_end_minute=780,
                end_minute_inclusive=False,
            ),
            reward=RewardFormula(fixed_amount=20_000),
        ),
        # 4. cap_at_net_paid=True
        CampaignSpec(
            campaign_id="e4",
            eligibility=EligibilityRule(min_amount=10_000),
            reward=RewardFormula(fixed_amount=50_000, cap_at_net_paid=True),
        ),
        # 5. MERCHANT_PARTNER segment
        CampaignSpec(
            campaign_id="e5",
            eligibility=EligibilityRule(
                min_amount=200_000, allowed_segments=[UserSegment.MERCHANT_PARTNER]
            ),
            reward=RewardFormula(fixed_amount=20_000),
        ),
    ]
    for cfg in edge_configs:
        patch = generate_verified_dual_patch(base, cfg, max_horizon=3)
        assert patch.config_patch_verified_equivalent is True
        assert patch.promise_patch_verified_equivalent is True, (
            f"Dual patch round-trip failed for {cfg.campaign_id}: {patch.rewritten_promise_text_vi}"
        )


def test_b4_ambiguity_no_overwrite_dynamic_horizon_and_integer_pct() -> None:
    # B4a: Q1=B (FIRST_QUALIFYING) + Q2=A (paid only) must preserve FIRST_QUALIFYING
    spec_amb = compile_deterministic_vi(
        "Dành cho khách hàng mới: hoàn 30.000đ cho đơn đầu tiên từ 200.000đ.",
        campaign_id="b4a",
    )
    qs = detect_ambiguities(spec_amb)
    q_scope = next(q for q in qs if q.pattern_code == "AMB_FIRST_ORDER_SCOPE")
    q_cancel = next(q for q in qs if q.pattern_code == "AMB_CANCELLED_FIRST_ORDER")
    resolved = apply_ambiguity_resolutions(
        spec_amb, qs, {q_scope.ambiguity_id: "B", q_cancel.ambiguity_id: "A"}
    )
    assert resolved.eligibility.order_sequence_mode == OrderSequenceMode.FIRST_QUALIFYING

    # B4b: Monetary cap ambiguity at K=5 (90k cap with 20k fixed)
    spec_cap = compile_deterministic_vi(
        "Hoàn 20.000đ cho đơn từ 100.000đ, tối đa 5 lượt toàn chương trình, "
        "tổng tiền hoàn tích lũy tối đa 90.000đ.",
        campaign_id="b4b",
    )
    qs_cap = detect_ambiguities(spec_cap)
    assert any(q.pattern_code == "AMB_MONETARY_CAP_BEHAVIOR" for q in qs_cap)

    # B4c: Integer 5% rounding ambiguity
    spec_pct = compile_deterministic_vi(
        "Hoàn 5% tối đa 50.000đ cho đơn từ 100.000đ.",
        campaign_id="b4c",
    )
    qs_pct = detect_ambiguities(spec_pct)
    assert any(q.pattern_code == "AMB_PERCENTAGE_ROUNDING" for q in qs_pct)


# ---------------------------------------------------------------------------
# GROUP C: SECURITY, AUTH, AUDIT LOG, CACHE ISOLATION & ADAPTER EXPORTS
# ---------------------------------------------------------------------------
def test_c1_rce_codegen_injection_blocked() -> None:
    malicious = "camp''' + __import__('os').system('echo PWNED') + '''"
    spec = CampaignSpec(campaign_id=malicious, campaign_name=malicious)
    code = render_pytest_suite_code(malicious, [], default_spec=spec)
    tree = ast.parse(code)
    # Ensure no `__import__` or `system` call nodes exist anywhere in generated AST!
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                assert node.func.id != "__import__"
            elif isinstance(node.func, ast.Attribute):
                assert node.func.attr != "system"


def test_c2_api_key_auth_and_ci_gate_audit_persistence(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("GIU_LOI_API_KEY", "test-secret-key-2026")
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{Path(tmp) / 'sec.db'}"
        app = create_app(database_url=db_url)
        try:
            with TestClient(app) as client:
                spec = CampaignSpec(campaign_id="sec_camp").model_dump(mode="json")
                payload = {
                    "promise_spec": spec,
                    "candidate_config_spec": spec,
                    "reviewer_id": "ops.reviewer@example.org",
                }
                r_unauth = client.post("/api/v1/campaigns/sec_camp/ci-gate", json=payload)
                assert r_unauth.status_code == 401

                r_ok = client.post(
                    "/api/v1/campaigns/sec_camp/ci-gate",
                    json=payload,
                    headers={"X-API-Key": "test-secret-key-2026"},
                )
                assert r_ok.status_code == 200
                body = r_ok.json()
                assert body["gate_decision"] == "PASS"
                assert body["audit_id"]

                with app.state.db_manager._session_factory() as db:
                    rows = db.query(CiGateAuditRecord).all()
                    assert len(rows) == 1
                    assert rows[0].reviewer_id == "ops.reviewer@example.org"
                    assert rows[0].audit_id == body["audit_id"]
        finally:
            app.state.db_manager.engine.dispose()


def test_c3_verify_cache_isolation_across_campaigns() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{Path(tmp) / 'cache.db'}"
        app = create_app(database_url=db_url)
        try:
            with TestClient(app) as client:
                s1 = CampaignSpec(campaign_id="camp_alpha").model_dump(mode="json")
                s2 = CampaignSpec(campaign_id="camp_beta").model_dump(mode="json")
                r1 = client.post(
                    "/api/v1/verify",
                    json={"promise_spec": s1, "config_spec": s1, "campaign_id": "camp_alpha"},
                )
                r2 = client.post(
                    "/api/v1/verify",
                    json={"promise_spec": s2, "config_spec": s2, "campaign_id": "camp_beta"},
                )
                assert r1.status_code == 200 and r2.status_code == 200
                assert r1.json()["campaign_id"] == "camp_alpha"
                assert r2.json()["campaign_id"] == "camp_beta"
        finally:
            app.state.db_manager.engine.dispose()


def test_c4_image_base64_size_limit_422() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{Path(tmp) / 'sz.db'}"
        app = create_app(database_url=db_url)
        try:
            with TestClient(app) as client:
                oversized = "A" * 5_600_000
                res = client.post(
                    "/api/v1/vision/extract-banner",
                    json={"image_base64": oversized, "mime_type": "image/png"},
                )
                assert res.status_code == 422
        finally:
            app.state.db_manager.engine.dispose()


def test_c5_rate_limiter_bounded_memory() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=5, max_tracked_ips=4)
    for i in range(30):
        limiter.check_and_record(f"10.0.0.{i}")
    assert len(limiter._hits) <= 4


def test_c6_standalone_java_and_go_suites_preserve_all_fields() -> None:
    spec = CampaignSpec(
        campaign_id="tpl_12f",
        eligibility=EligibilityRule(allowed_segments=[UserSegment.VIP], min_amount=150_000),
        reward=RewardFormula(fixed_amount=25_000),
    )
    case = RegressionCaseDTO(
        test_id="reg-01",
        campaign_id="tpl_12f",
        title='Quote "escaped" case',
        source_direction="BROKEN_PROMISE",
        created_at_iso="2026-04-01T00:00:00Z",
        customer=CustomerProfile(
            is_new_user=True,
            kyc_verified=True,
            segment=UserSegment.VIP,
        ),
        transactions=[
            TxEvent(
                tx_index=1,
                created_day=2,
                created_minute=725,
                payment_lag_minutes=15,
                gross_amount=250_000,
                other_discount=10_000,
                shipping_fee=15_000,
                category=TxCategory.FNB,
                payment_source=PaymentSource.POSTPAID_WALLET,
                merchant_whitelisted=True,
                has_other_promo=True,
                status=TxStatus.REFUNDED_PARTIAL,
                refund_amount=50_000,
                refund_lag_minutes=20,
            )
        ],
        expected_final_reward_vnd=25_000,
    )
    java_src = render_junit5_java_code("tpl_12f", [case], default_spec=spec)
    go_src = render_go_test_code("tpl_12f", [case], default_spec=spec)
    assert "evaluateTotalNetCashback" in java_src
    assert "PromotionRuleService" not in java_src
    assert "evaluateCampaign(" in go_src
    for tok in ("VIP", "LINKED_EXISTING", "POSTPAID_WALLET", "FNB", "15000", "50000", "725", "20"):
        assert tok in java_src
        assert tok in go_src


# ---------------------------------------------------------------------------
# GROUP D: AUXILIARY ENGINES HARDENING
# ---------------------------------------------------------------------------
def test_d1_stacking_realistic_external_discount_bound() -> None:
    campaigns = build_default_stacking_preset()
    res = verify_multi_campaign_stacking(
        campaigns, max_subsidy_bps=3_000, max_horizon=2, max_external_discount_bps=5_000
    )
    assert res.verdict_status == "BREACH_FOUND"
    assert res.verified_by_python_oracle is True
    for tx in res.witness_transactions:
        assert tx.other_discount * 10_000 <= tx.gross_amount * 5_000


def test_d2_legacy_adapter_rate_1_and_zero_placeholder() -> None:
    out_1pct = adapt_foreign_config_json(
        {"campaignCode": "T1", "cashbackRate": 1, "minOrderValue": 100_000}
    )
    assert out_1pct.mapped_spec.reward.reward_type == RewardType.PERCENTAGE
    assert out_1pct.mapped_spec.reward.rate_bps == 100

    out_zero = adapt_foreign_config_json(
        {"campaignCode": "T2", "cashbackRate": 0.15, "cashbackAmount": 0, "minOrderValue": 200_000}
    )
    assert out_zero.mapped_spec.reward.reward_type == RewardType.PERCENTAGE
    assert out_zero.mapped_spec.reward.rate_bps == 1_500


def test_d3_cart_optimizer_non_mergeable_and_user_sources() -> None:
    items = [
        ShoppingCartItem(item_id="m1", name_vi="Vé xem phim", price_vnd=180_000, category=TxCategory.MOVIE),
        ShoppingCartItem(item_id="s1", name_vi="Đồ siêu thị", price_vnd=220_000, category=TxCategory.SUPERMARKET),
    ]
    vouchers = [
        CampaignSpec(
            campaign_id="v_momo",
            eligibility=EligibilityRule(
                min_amount=150_000, allowed_payment_sources=[PaymentSource.MOMO_WALLET]
            ),
            reward=RewardFormula(fixed_amount=20_000),
        ),
        CampaignSpec(
            campaign_id="v_post",
            eligibility=EligibilityRule(
                min_amount=150_000, allowed_payment_sources=[PaymentSource.POSTPAID_WALLET]
            ),
            reward=RewardFormula(fixed_amount=50_000),
        ),
    ]
    res = optimize_multi_voucher_order_split(
        items,
        vouchers,
        CustomerProfile(),
        shipping_fee_per_order_vnd=0,
        allowed_user_sources=[PaymentSource.MOMO_WALLET],
    )
    assert res.recommended_strategy == "SPLIT_2_ORDERS"
    for step in res.optimal_steps:
        assert step.recommended_payment_source == PaymentSource.MOMO_WALLET


# ---------------------------------------------------------------------------
# GROUP E: INTERLEAVED REFUNDS, ALEMBIC, JWT/RBAC, MULTI-TENANCY & QUOTA
# ---------------------------------------------------------------------------
def test_e1_interleaved_refund_timeline_oracle_and_z3() -> None:
    spec = CampaignSpec(
        campaign_id="e1_interleaved",
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=1,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
    )
    # Tx1 pays at 10:00 (min 600), refunded at 11:00 (lag=60) -> still holds quota at 10:20!
    # Tx2 pays at 10:20 -> REJECTED (0đ); Tx3 pays at 11:10 -> APPROVED (20.000đ)!
    txs = [
        TxEvent(
            tx_index=1,
            created_minute=600,
            gross_amount=200_000,
            status=TxStatus.REFUNDED_FULL,
            refund_amount=200_000,
            refund_lag_minutes=60,
        ),
        TxEvent(tx_index=2, created_minute=620, gross_amount=250_000, status=TxStatus.SUCCESS),
        TxEvent(tx_index=3, created_minute=670, gross_amount=250_000, status=TxStatus.SUCCESS),
    ]
    trace = evaluate_campaign(spec, CustomerProfile(), txs)
    assert trace.steps[0].final_net_reward == 0
    assert trace.steps[1].final_net_reward == 0
    assert trace.steps[2].final_net_reward == 20_000
    assert trace.total_final_reward == 20_000

    # Z3 with `allow_interleaved_refunds=True` catches quota-locking exploit on GTE vs GT!
    cfg_gt = spec.model_copy(deep=True)
    cfg_gt.eligibility.threshold_op = ComparisonOp.GT
    ver_interleaved = verify_equivalence(
        spec, cfg_gt, max_horizon=3, allow_interleaved_refunds=True
    )
    assert ver_interleaved.risk_type == DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH
    assert ver_interleaved.promo_exploit_witness is not None
    assert ver_interleaved.promo_exploit_witness.verified_by_python_oracle is True
    assert any(t.refund_lag_minutes > 0 for t in ver_interleaved.promo_exploit_witness.transactions)


def test_e2_alembic_upgrade_head_creates_multi_tenant_tables() -> None:
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command

    backend_dir = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "alembic_test.db"
        db_url = f"sqlite:///{db_file.as_posix()}"
        alembic_cfg = Config(str(backend_dir / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", db_url)
        command.upgrade(alembic_cfg, "head")

        eng = create_engine(db_url)
        try:
            insp = inspect(eng)
            tables = set(insp.get_table_names())
            assert {"verification_runs", "regression_test_cases", "ci_gate_audit_logs"} <= tables
            for tbl in ("verification_runs", "regression_test_cases", "ci_gate_audit_logs"):
                cols = {c["name"] for c in insp.get_columns(tbl)}
                assert "tenant_id" in cols
        finally:
            eng.dispose()


def test_e3_jwt_rbac_multi_tenancy_and_security_headers() -> None:
    from app.api.security import UserRole, issue_hs256_token

    secret = "unit-test-jwt-secret-2026"
    tok_viewer = issue_hs256_token(
        secret=secret, user_id="viewer@example.org", tenant_id="bu_alpha", role=UserRole.VIEWER
    )
    tok_mkt = issue_hs256_token(
        secret=secret, user_id="mkt@example.org", tenant_id="bu_alpha", role=UserRole.MARKETING
    )
    tok_approver_a = issue_hs256_token(
        secret=secret, user_id="lead.a@example.org", tenant_id="bu_alpha", role=UserRole.APPROVER
    )
    tok_approver_b = issue_hs256_token(
        secret=secret, user_id="lead.b@example.org", tenant_id="bu_beta", role=UserRole.APPROVER
    )

    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(database_url=f"sqlite:///{Path(tmp) / 'rbac.db'}", jwt_secret=secret)
        try:
            with TestClient(app) as client:
                spec = CampaignSpec(campaign_id="camp_rbac").model_dump(mode="json")

                # Security headers on healthcheck
                h_resp = client.get("/api/v1/health")
                assert h_resp.status_code == 200
                assert h_resp.headers["x-content-type-options"] == "nosniff"
                assert h_resp.headers["x-frame-options"] == "DENY"
                assert h_resp.json()["auth_enforced"] is True

                # VIEWER cannot verify or approve CI gate
                r_v = client.post(
                    "/api/v1/verify",
                    json={"promise_spec": spec, "config_spec": spec, "campaign_id": "camp_rbac"},
                    headers={"Authorization": f"Bearer {tok_viewer}"},
                )
                assert r_v.status_code == 403

                # MARKETING can verify (creates tenant-scoped run), cannot run CI gate
                r_m = client.post(
                    "/api/v1/verify",
                    json={"promise_spec": spec, "config_spec": spec, "campaign_id": "camp_rbac"},
                    headers={"Authorization": f"Bearer {tok_mkt}"},
                )
                assert r_m.status_code == 200
                run_id = r_m.json()["run_id"]
                assert r_m.json()["tenant_id"] == "bu_alpha"

                r_m_ci = client.post(
                    "/api/v1/campaigns/camp_rbac/ci-gate",
                    json={"promise_spec": spec, "candidate_config_spec": spec},
                    headers={"Authorization": f"Bearer {tok_mkt}"},
                )
                assert r_m_ci.status_code == 403

                # APPROVER in bu_alpha succeeds; reviewer_id spoof in body is ignored & locked to JWT!
                r_a_ci = client.post(
                    "/api/v1/campaigns/camp_rbac/ci-gate",
                    json={
                        "promise_spec": spec,
                        "candidate_config_spec": spec,
                        "reviewer_id": "spoofed.ceo@example.org",
                    },
                    headers={"Authorization": f"Bearer {tok_approver_a}"},
                )
                assert r_a_ci.status_code == 200
                assert r_a_ci.json()["tenant_id"] == "bu_alpha"
                assert r_a_ci.json()["verified_reviewer"] == "lead.a@example.org (APPROVER)"

                # Tenant isolation: bu_beta CANNOT read bu_alpha's permalink run (404)!
                r_cross = client.get(
                    f"/api/v1/runs/{run_id}",
                    headers={"Authorization": f"Bearer {tok_approver_b}"},
                )
                assert r_cross.status_code == 404
                r_same = client.get(
                    f"/api/v1/runs/{run_id}",
                    headers={"Authorization": f"Bearer {tok_approver_a}"},
                )
                assert r_same.status_code == 200
        finally:
            app.state.db_manager.engine.dispose()


def test_e4_per_tenant_daily_llm_quota_guard(tmp_path: Path) -> None:
    from app.llm.compiler import VietnamesePromoCompiler
    from app.llm.providers import FailoverStructuredLLMClient

    class CountedProvider:
        provider_name = "test-provider"
        calls = 0

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            self.calls += 1
            return (
                '{"eligibility": {}, "reward": {"fixed_amount": 22000}, "caps_and_lifecycle": {}}'
            )

    provider = CountedProvider()
    url = f"sqlite:///{tmp_path}/quota.db"

    def instance() -> FastAPI:
        compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient(providers=[provider]))
        return create_app(database_url=url, compiler=compiler, max_llm_calls_per_tenant_day=1)

    first = instance()
    headers = {"X-Tenant-ID": "team_small"}
    payload = {"promise_text_vi": "Hoàn 20.000đ cho đơn từ 150.000đ.", "include_comparison": True}
    try:
        with TestClient(first) as client:

            def parse(data: dict[str, object], tenant: dict[str, str] = headers) -> dict[str, Any]:
                r = client.post("/api/v1/parse-and-check-ambiguity", json=data, headers=tenant)
                assert r.status_code == 200, r.text
                return cast(dict[str, Any], r.json())

            local = parse({**payload, "prefer_llm": False})
            assert local["compiler_engine"] == "deterministic-vi-grammar" and provider.calls == 0
            live = parse(payload)
            assert live["compiler_engine"] == provider.provider_name
            assert live["comparison"]["grammar_reward"]["fixed_amount"] == 20_000
            assert live["compiled_promise_spec"]["reward"]["fixed_amount"] == 22_000
            assert live["provider_latency_ms"] is not None
            assert parse(payload)["compiler_engine"] == "db-cache:test-provider"
            degraded = parse({**payload, "promise_text_vi": "Hoàn 30.000đ cho đơn từ 150.000đ."})
            assert degraded["compiler_engine"] == "deterministic-fallback-degraded"
            assert degraded["compiled_promise_spec"]["compilation_degraded"]
            assert degraded["provider_latency_ms"] is None
            spec = degraded["compiled_promise_spec"]
            gate = client.post(
                "/api/v1/campaigns/limits/ci-gate",
                headers=headers,
                json={
                    "promise_spec": spec,
                    "candidate_config_spec": spec,
                    "max_horizon": 1,
                    "acknowledged_unmodeled_clauses": True,
                },
            )
            assert gate.json()["gate_decision"] == "REVIEW_REQUIRED"
            assert provider.calls == 1
            assert (
                parse(payload, {"X-Tenant-ID": "other_team"})["compiler_engine"]
                == provider.provider_name
            )
            assert provider.calls == 2
    finally:
        first.state.db_manager.engine.dispose()

    # Fresh app, empty memory & quota, same physical SQLite DB.
    restarted = instance()
    try:
        with TestClient(restarted) as client:
            repeat = client.post(
                "/api/v1/parse-and-check-ambiguity",
                headers=headers,
                json={**payload, "campaign_id": "a-new-review"},
            ).json()
            assert repeat["compiler_engine"] == "db-cache:test-provider"
            assert repeat["compiled_promise_spec"]["campaign_id"] == "a-new-review"
            assert repeat["provider_latency_ms"] is None
            assert provider.calls == 2
    finally:
        restarted.state.db_manager.engine.dispose()


def test_e5_multi_model_multi_key_429_cooldown_and_thought_parts(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from pydantic import BaseModel

    from app.llm.providers import (
        FailoverStructuredLLMClient,
        LLMProviderError,
        _extract_gemini_parts_text,
    )

    # 1. Gemini 3.x thinking parts skipped safely
    thought_payload: dict[str, object] = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"thought": True, "text": "Let me analyze this step by step..."},
                        {"text": '{"ok": true}'},
                    ]
                }
            }
        ]
    }
    assert _extract_gemini_parts_text(thought_payload) == '{"ok": true}'

    # 2. Multi-key x multi-model discovery never leaks secret key material
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key-one")
    monkeypatch.setenv("GEMINI_API_KEYS", "secret-key-two,secret-key-one")
    monkeypatch.setenv("GEMINI_MODELS", "gemini-3.5-flash,gemini-3.1-pro-preview")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEYS", raising=False)
    auto_client = FailoverStructuredLLMClient()
    names = [p.provider_name for p in auto_client.providers]
    assert names == [
        "gemini:gemini-3.5-flash#k1",
        "gemini:gemini-3.5-flash#k2",
        "gemini:gemini-3.1-pro-preview#k1",
        "gemini:gemini-3.1-pro-preview#k2",
    ]
    assert all("secret-key" not in n for n in names)

    # 3. HTTP 429 triggers immediate failover + cooldown skipping exhausted model on next call
    class _Ping(BaseModel):
        ok: bool

    calls: list[str] = []

    class _Mock429Provider:
        provider_name = "gemini:exhausted-model"

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            calls.append(self.provider_name)
            raise LLMProviderError("429 quota exceeded", status_code=429)

    class _MockHealthyProvider:
        provider_name = "gemini:gemini-3.5-flash"

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            calls.append(self.provider_name)
            return '{"ok": true}'

    client = FailoverStructuredLLMClient(providers=[_Mock429Provider(), _MockHealthyProvider()])
    res1, eng1 = client.generate_structured(_Ping, "sys", "prompt-1")
    assert res1.ok is True
    assert eng1 == "gemini:gemini-3.5-flash"
    assert calls == ["gemini:exhausted-model", "gemini:gemini-3.5-flash"]
    assert client.is_provider_in_cooldown("gemini:exhausted-model") is True

    # Second distinct prompt skips cooled-down model immediately (0 wasted calls!)
    res2, eng2 = client.generate_structured(_Ping, "sys", "prompt-2")
    assert res2.ok is True
    assert eng2 == "gemini:gemini-3.5-flash"
    assert calls == [
        "gemini:exhausted-model",
        "gemini:gemini-3.5-flash",
        "gemini:gemini-3.5-flash",
    ]
