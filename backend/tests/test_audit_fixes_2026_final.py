"""Regression test suite locking all P0/P1/P2/P3 audit fixes before MoMo Tech Contest 2026 freeze.

Covers:
1. Bug 1A: `/ci-gate` must run Z3-backed `detect_ambiguities` when freshly compiling `promise_text_vi`
   (even if every clause is already UNMODELED), while preserving resolved `promise_spec` flows.
2. Bug 1B: `/ci-gate` must enforce fail-closed priority (`BLOCK_RELEASE` on counterexample or
   regression failure even when `compilation_degraded=True`).
3. Bug 2: Block False Green on internal monetary contradictions (`FIXED` / `TIERED` fixed_amount >
   `per_tx_cap` or `max_total_reward_per_user`, and conflicting fixed clauses) across both
   Offline Fallback and Live AI.
4. Bug 3: Pin `refund_lag_minutes` for `prior_transactions` (and `planned_tx`) in
   `optimize_shopper_cart`, plus defense-in-depth guard preventing `0đ` advice.
5. Bug 4: Fail-closed `CORS_ORIGINS` defaults in production (`RENDER=true` / `ENV=production`),
   `render.yaml` explicit origin value, and updated `vision_banner.py` model docstring.
6. Bug 5: Reject malformed numeric strings (`"abc"`, `"xyz"`, booleans) in `legacy_adapter.py`
   with explicit `ValueError` / HTTP 422 instead of silently coercing to `0`.
7. Bug 6 & 7: Clean Vietnamese UX labels (no raw enum leaks in `seed_scenarios`, `interpreter`,
   `cart_optimizer`, `ambiguity`, or frontend), dot-formatted VND + minimal clean witnesses in
   `ambiguity.py`, preset yellow-highlight suppression, and `icon.svg` / `favicon.ico` assets.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import _resolve_cors_origins, create_app
from app.db.seed_scenarios import build_golden_seed_scenarios
from app.engine.cart_optimizer import optimize_shopper_cart
from app.engine.interpreter import evaluate_campaign
from app.llm import vision_banner
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.compiler import (
    FIXED_REWARD_CAP_CONTRADICTION_WARNING,
    FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING,
    VietnamesePromoCompiler,
    compile_deterministic_vi,
)
from app.llm.legacy_adapter import adapt_foreign_config_json
from app.llm.providers import FailoverStructuredLLMClient, LLMProviderError
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    CoverageTier,
    CustomerProfile,
    EligibilityRule,
    LinkedBankStatus,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    TxCategory,
    TxEvent,
    TxStatus,
    UserSegment,
)


# ---------------------------------------------------------------------------
# BUG 1A: `/ci-gate` AMBIGUITY CHECK ON DIRECT `promise_text_vi`
# ---------------------------------------------------------------------------
def test_bug1a_ci_gate_detects_ambiguities_on_direct_promise_text(tmp_path: Path) -> None:
    ambiguous_text = (
        "Hoàn 10% tối đa 20.000đ cho đơn đầu tiên từ 100.000đ. "
        "Tối đa 1 lượt/toàn chương trình."
    )
    compiled = compile_deterministic_vi(ambiguous_text, campaign_id="camp-amb")
    app = create_app(database_url=f"sqlite:///{(tmp_path / 'bug1a.db').as_posix()}")
    try:
        with TestClient(app) as client:
            # 1. Calling /ci-gate directly with ambiguous promise_text_vi MUST NOT return PASS
            direct = client.post(
                "/api/v1/campaigns/camp-amb/ci-gate",
                json={
                    "promise_text_vi": ambiguous_text,
                    "candidate_config_spec": compiled.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert direct.status_code == 200, direct.text
            direct_body = direct.json()
            assert direct_body["is_formally_equivalent"] is True
            assert direct_body["has_unresolved_ambiguity"] is True
            assert direct_body["gate_decision"] == "REVIEW_REQUIRED"

            # 2. Sending a stale/mismatched promise_spec alongside ambiguous text also checks ambiguity
            stale_spec = compiled.model_copy(
                update={"source_text": "Hoàn 10.000đ cho mọi đơn từ 100.000đ."}
            )
            stale_resp = client.post(
                "/api/v1/campaigns/camp-amb/ci-gate",
                json={
                    "promise_spec": stale_spec.model_dump(mode="json"),
                    "promise_text_vi": ambiguous_text,
                    "candidate_config_spec": compiled.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert stale_resp.status_code == 200
            assert stale_resp.json()["has_unresolved_ambiguity"] is True
            assert stale_resp.json()["gate_decision"] == "REVIEW_REQUIRED"

            # 3. After resolving ambiguities via /parse-and-check-ambiguity -> /resolve-ambiguity,
            #    sending the resolved promise_spec matching promise_text_vi hash MUST PASS cleanly!
            parsed = client.post(
                "/api/v1/parse-and-check-ambiguity",
                json={
                    "promise_text_vi": ambiguous_text,
                    "campaign_id": "camp-amb",
                    "prefer_llm": False,
                },
            ).json()
            questions = parsed["ambiguity_questions"]
            assert len(questions) >= 1

            resolutions = {q["ambiguity_id"]: "A" for q in questions}
            resolved = client.post(
                "/api/v1/resolve-ambiguity",
                json={
                    "base_promise_spec": parsed["compiled_promise_spec"],
                    "ambiguity_questions": questions,
                    "resolutions": resolutions,
                },
            ).json()["resolved_promise_spec"]

            after_resolve = client.post(
                "/api/v1/campaigns/camp-amb/ci-gate",
                json={
                    "promise_spec": resolved,
                    "promise_text_vi": ambiguous_text,
                    "candidate_config_spec": resolved,
                    "prefer_llm": False,
                },
            )
            assert after_resolve.status_code == 200, after_resolve.text
            assert after_resolve.json()["has_unresolved_ambiguity"] is False
            assert after_resolve.json()["gate_decision"] == "PASS"

            # 4. Fully explicit, unambiguous text sent directly to /ci-gate still returns PASS
            explicit_text = (
                "Hoàn 20.000đ nếu giao dịch thanh toán thành công đầu tiên của bạn đạt từ 200.000đ "
                "(tính trên tiền thực trả sau giảm giá). Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc. "
                "Trường hợp hoàn/trả hàng sẽ tính lại trên giá trị còn lại."
            )
            explicit_cfg = compile_deterministic_vi(explicit_text, campaign_id="camp-explicit")
            explicit_resp = client.post(
                "/api/v1/campaigns/camp-explicit/ci-gate",
                json={
                    "promise_text_vi": explicit_text,
                    "candidate_config_spec": explicit_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert explicit_resp.status_code == 200
            assert explicit_resp.json()["has_unresolved_ambiguity"] is False
            assert explicit_resp.json()["gate_decision"] == "PASS"

            # 5. Mixed-clause case: a FORMALIZED ambiguous clause alongside an UNMODELED clause
            #    MUST still report has_unresolved_ambiguity=True even with acknowledged_unmodeled=True
            mixed_unmod_amb = (
                "Hoàn 10% tối đa 20.000đ cho đơn đầu tiên từ 100.000đ. "
                "Áp dụng tại chi nhánh TP.HCM cho chủ thẻ BIN 411111."
            )
            mixed_cfg = compile_deterministic_vi(mixed_unmod_amb, campaign_id="camp-unmod-amb")
            unmod_resp = client.post(
                "/api/v1/campaigns/camp-unmod-amb/ci-gate",
                json={
                    "promise_text_vi": mixed_unmod_amb,
                    "candidate_config_spec": mixed_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                    "acknowledged_unmodeled_clauses": True,
                },
            )
            assert unmod_resp.status_code == 200
            assert unmod_resp.json()["has_unresolved_ambiguity"] is True
            assert unmod_resp.json()["gate_decision"] == "REVIEW_REQUIRED"
    finally:
        app.state.db_manager.engine.dispose()


# ---------------------------------------------------------------------------
# BUG 1B: FAIL-CLOSED PRIORITY WHEN `compilation_degraded=True`
# ---------------------------------------------------------------------------
def test_bug1b_ci_gate_blocks_release_even_when_ai_is_degraded(tmp_path: Path) -> None:
    class _FailingProvider:
        provider_name = "broken-llm"

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            raise LLMProviderError("Simulated network outage", status_code=503)

    compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient([_FailingProvider()]))
    app = create_app(
        database_url=f"sqlite:///{(tmp_path / 'bug1b.db').as_posix()}",
        compiler=compiler,
    )
    try:
        with TestClient(app) as client:
            promise_text = (
                "Hoàn 50.000đ cho đơn từ 200.000đ tính trên tiền thực trả sau giảm giá. "
                "Tối đa 1 lượt/toàn chương trình."
            )
            buggy_config = CampaignSpec(
                campaign_id="camp-deg",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
            )

            # Lock a regression test expecting 50,000đ (which buggy_config 20,000đ FAILS)
            reg = client.post(
                "/api/v1/campaigns/camp-deg/regression-tests",
                json={
                    "title": "Locked 50k expectation",
                    "source_direction": "BROKEN_PROMISE",
                    "customer": CustomerProfile().model_dump(mode="json"),
                    "transactions": [TxEvent(gross_amount=250_000).model_dump(mode="json")],
                    "expected_final_reward_vnd": 50_000,
                },
            )
            assert reg.status_code == 200

            # 1. Degraded AI + Counterexample + Failed regression -> MUST BLOCK_RELEASE!
            res_both = client.post(
                "/api/v1/campaigns/camp-deg/ci-gate",
                json={
                    "promise_text_vi": promise_text,
                    "candidate_config_spec": buggy_config.model_dump(mode="json"),
                    "prefer_llm": True,
                },
            )
            assert res_both.status_code == 200, res_both.text
            body_both = res_both.json()
            assert body_both["compiler_engine_used"] == "deterministic-fallback-degraded"
            assert body_both["regression_failed_count"] == 1
            assert body_both["verification"]["verdict_status"] == "COUNTEREXAMPLE_FOUND"
            assert body_both["gate_decision"] == "BLOCK_RELEASE"
            assert "dự phòng" in body_both["gate_reason_vi"]

            # 2. Degraded spec + Counterexample ONLY (no regression tests) -> MUST BLOCK_RELEASE!
            degraded_50k = CampaignSpec(
                campaign_id="camp-deg-ce",
                compilation_degraded=True,
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000),
            )
            res_ce_only = client.post(
                "/api/v1/campaigns/camp-deg-ce/ci-gate",
                json={
                    "promise_spec": degraded_50k.model_dump(mode="json"),
                    "candidate_config_spec": buggy_config.model_dump(mode="json"),
                },
            )
            assert res_ce_only.status_code == 200
            assert res_ce_only.json()["gate_decision"] == "BLOCK_RELEASE"

            # 3. Degraded spec + Equivalent Z3 + Failed regression ONLY -> MUST BLOCK_RELEASE!
            degraded_20k = buggy_config.model_copy(update={"compilation_degraded": True})
            res_reg_only = client.post(
                "/api/v1/campaigns/camp-deg/ci-gate",
                json={
                    "promise_spec": degraded_20k.model_dump(mode="json"),
                    "candidate_config_spec": buggy_config.model_dump(mode="json"),
                },
            )
            assert res_reg_only.status_code == 200
            assert res_reg_only.json()["is_formally_equivalent"] is True
            assert res_reg_only.json()["regression_failed_count"] == 1
            assert res_reg_only.json()["gate_decision"] == "BLOCK_RELEASE"

            # 4. Degraded spec + Equivalent Z3 + 0 failed regressions -> REVIEW_REQUIRED (never PASS)
            matching_50k = CampaignSpec(
                campaign_id="camp-deg",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000),
            )
            res_review = client.post(
                "/api/v1/campaigns/camp-deg/ci-gate",
                json={
                    "promise_text_vi": promise_text,
                    "candidate_config_spec": matching_50k.model_dump(mode="json"),
                    "prefer_llm": True,
                },
            )
            assert res_review.status_code == 200
            assert res_review.json()["is_formally_equivalent"] is True
            assert res_review.json()["regression_failed_count"] == 0
            assert res_review.json()["gate_decision"] == "REVIEW_REQUIRED"
    finally:
        app.state.db_manager.engine.dispose()


# ---------------------------------------------------------------------------
# BUG 2: INTERNAL MONETARY CONTRADICTION (`FIXED` fixed_amount > cap)
# ---------------------------------------------------------------------------
def test_bug2_fixed_reward_exceeding_per_tx_cap_never_passes_offline_or_live_ai(
    tmp_path: Path,
) -> None:
    contradictory_text = (
        "Hoàn ngay 50.000đ cho mỗi đơn hàng từ 200.000đ tính trên số tiền thực trả "
        "chưa gồm phí giao hàng. Mức hoàn tối đa cho mỗi giao dịch không vượt quá 20.000đ."
    )

    # 1. Offline deterministic compiler catches fixed_amount=50k > per_tx_cap=20k
    det_spec = compile_deterministic_vi(contradictory_text, campaign_id="camp-contra")
    assert det_spec.reward.reward_type == RewardType.FIXED
    assert det_spec.reward.fixed_amount == 50_000
    assert det_spec.reward.per_tx_cap == 20_000
    assert det_spec.unmodeled_clauses
    assert any(
        cl.tier == CoverageTier.UNMODELED
        and cl.warning_note == FIXED_REWARD_CAP_CONTRADICTION_WARNING
        for cl in det_spec.clause_coverage
    )

    # Ambiguity detector also surfaces CONFLICT_FIXED_REWARD_CAP with Z3 witness (50k vs 20k)
    qs = detect_ambiguities(det_spec.model_copy(deep=True))
    conflict_q = next(q for q in qs if q.pattern_code == "CONFLICT_FIXED_REWARD_CAP")
    assert conflict_q.option_a.payout_in_example_vnd == 50_000
    assert conflict_q.option_b.payout_in_example_vnd == 20_000

    # 2. Live AI returning FIXED 50k + per_tx_cap 20k with empty unmodeled_clause_ids MUST STILL be flagged!
    class _ContradictoryLLMProvider:
        provider_name = "mock-live-ai"

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            payload = {
                "campaign_name": "Hoàn 50k trần 20k",
                "eligibility": {"min_amount": 200_000},
                "reward": {
                    "reward_type": "FIXED",
                    "fixed_amount": 50_000,
                    "per_tx_cap": 20_000,
                },
                "caps_and_lifecycle": {"max_uses_campaign": 1},
                "clause_paths_by_id": {"c1": ["reward.fixed_amount"], "c2": ["reward.per_tx_cap"]},
                "unmodeled_clause_ids": [],
            }
            return json.dumps(payload)

    live_compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient([_ContradictoryLLMProvider()]))
    live_spec, live_engine = live_compiler.compile(contradictory_text, campaign_id="camp-contra")
    assert live_engine == "mock-live-ai"
    assert live_spec.unmodeled_clauses
    assert any(
        cl.tier == CoverageTier.UNMODELED
        and cl.warning_note == FIXED_REWARD_CAP_CONTRADICTION_WARNING
        for cl in live_spec.clause_coverage
    )

    # Even if Live AI compiles paraphrased text missed by regex, post-LLM guard still catches fixed > cap!
    paraphrase_spec, _ = live_compiler.compile(
        "Ưu đãi đặc biệt đơn từ 200.000đ theo chính sách nội bộ.", campaign_id="camp-para"
    )
    assert paraphrase_spec.unmodeled_clauses
    assert any(
        cl.tier == CoverageTier.UNMODELED
        and cl.warning_note == FIXED_REWARD_CAP_CONTRADICTION_WARNING
        for cl in paraphrase_spec.clause_coverage
    )

    # 3. CI Gate MUST return REVIEW_REQUIRED (NEVER PASS) for BOTH Offline Fallback AND Live AI,
    #    even against a silently clipped 20k config and even with acknowledged_unmodeled_clauses=True!
    clipped_20k_cfg = CampaignSpec(
        campaign_id="camp-contra",
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    app = create_app(
        database_url=f"sqlite:///{(tmp_path / 'bug2.db').as_posix()}",
        compiler=live_compiler,
    )
    try:
        with TestClient(app) as client:
            for prefer_llm in (False, True):
                for ack in (False, True):
                    resp = client.post(
                        "/api/v1/campaigns/camp-contra/ci-gate",
                        json={
                            "promise_text_vi": contradictory_text,
                            "candidate_config_spec": clipped_20k_cfg.model_dump(mode="json"),
                            "prefer_llm": prefer_llm,
                            "acknowledged_unmodeled_clauses": ack,
                        },
                    )
                    assert resp.status_code == 200, resp.text
                    body = resp.json()
                    assert body["gate_decision"] == "REVIEW_REQUIRED", (
                        f"Expected REVIEW_REQUIRED for prefer_llm={prefer_llm}, ack={ack}, got {body}"
                    )
                    assert body["has_unmodeled_clauses"] is True

            # Resolving the conflict explicitly via /resolve-ambiguity unlocks PASS when config matches
            resolved_20k = apply_ambiguity_resolutions(det_spec, qs, {conflict_q.ambiguity_id: "B"})
            assert resolved_20k.reward.fixed_amount == 20_000
            pass_resp = client.post(
                "/api/v1/campaigns/camp-contra/ci-gate",
                json={
                    "promise_spec": resolved_20k.model_dump(mode="json"),
                    "promise_text_vi": contradictory_text,
                    "candidate_config_spec": clipped_20k_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert pass_resp.status_code == 200
            assert pass_resp.json()["gate_decision"] == "PASS"
    finally:
        app.state.db_manager.engine.dispose()


def test_bug2_tiered_total_cap_and_duplicate_fixed_contradictions() -> None:
    # 1. TIERED bracket fixed_amount (50k) > per_tx_cap (20k)
    tiered_contra = compile_deterministic_vi(
        "Ưu đãi theo bậc: đơn từ 100.000đ hoàn 15.000đ, đơn từ 300.000đ hoàn 50.000đ. "
        "Mức hoàn tối đa cho mỗi giao dịch không vượt quá 20.000đ."
    )
    assert tiered_contra.reward.reward_type == RewardType.TIERED
    assert tiered_contra.reward.per_tx_cap == 20_000
    assert any(
        cl.tier == CoverageTier.UNMODELED
        and cl.warning_note == FIXED_REWARD_CAP_CONTRADICTION_WARNING
        for cl in tiered_contra.clause_coverage
    )

    # 2. FIXED reward (50k) > max_total_reward_per_user (20k)
    total_cap_contra = compile_deterministic_vi(
        "Hoàn ngay 50.000đ cho mỗi đơn hàng từ 200.000đ tính trên tiền thực trả. "
        "Tổng tiền hoàn tối đa cho mỗi khách hàng không vượt quá 20.000đ."
    )
    assert total_cap_contra.caps_and_lifecycle.max_total_reward_per_user == 20_000
    assert any(
        cl.tier == CoverageTier.UNMODELED
        and cl.warning_note == FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING
        for cl in total_cap_contra.clause_coverage
    )

    # 3. Two conflicting fixed reward clauses on the same condition
    dup_fixed = compile_deterministic_vi(
        "Hoàn ngay 50.000đ cho đơn từ 200.000đ. Đơn đủ điều kiện được hoàn trực tiếp 20.000đ."
    )
    assert dup_fixed.unmodeled_clauses
    assert all(cl.tier == CoverageTier.UNMODELED for cl in dup_fixed.clause_coverage)

    # 4. Non-contradictory sanity: FIXED 30k with total cap 50k stays green!
    valid_total = compile_deterministic_vi(
        "Hoàn 30.000đ mỗi đơn từ 200.000đ, tối đa 3 đơn, tổng tiền hoàn tích lũy tối đa 50.000đ/khách hàng."
    )
    assert not valid_total.unmodeled_clauses


# ---------------------------------------------------------------------------
# BUG 3: SHOPPER CART OPTIMIZER MISSING `refund_lag_minutes` PIN
# ---------------------------------------------------------------------------
def test_bug3_cart_optimizer_pins_refund_lag_minutes_and_blocks_zero_reward_advice() -> None:
    spec = CampaignSpec(
        campaign_id="camp-restore",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=1,
            quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
        ),
    )

    # Exact audit reproduction: prior REFUNDED_FULL at minute 600 with lag=1000 (settles at 1600 = next day!)
    # and planned_tx at minute 700 on day 0 -> quota stays locked all day -> NO advice!
    prior_next_day_refund = TxEvent(
        tx_index=1,
        created_day=0,
        created_minute=600,
        gross_amount=200_000,
        status=TxStatus.REFUNDED_FULL,
        refund_amount=200_000,
        refund_lag_minutes=1000,
    )
    planned_at_700 = TxEvent(
        tx_index=2,
        created_day=0,
        created_minute=700,
        gross_amount=200_000,
    )
    res_blocked = optimize_shopper_cart(
        spec=spec,
        customer=CustomerProfile(),
        planned_tx=planned_at_700,
        prior_transactions=[prior_next_day_refund],
    )
    assert res_blocked.qualifies_currently is False
    assert res_blocked.current_reward_vnd == 0
    assert res_blocked.best_net_saving_advice is None
    assert res_blocked.unlock_reward_advice is None

    # Companion positive case: prior REFUNDED_FULL at minute 600 with lag=180 (settles at 780 = 13:00 same day)
    # -> optimizer accurately suggests waiting until 13:00 (minute 780) to earn 20.000đ!
    prior_same_day_refund = TxEvent(
        tx_index=1,
        created_day=0,
        created_minute=600,
        gross_amount=200_000,
        status=TxStatus.REFUNDED_FULL,
        refund_amount=200_000,
        refund_lag_minutes=180,
    )
    res_wait = optimize_shopper_cart(
        spec=spec,
        customer=CustomerProfile(),
        planned_tx=planned_at_700,
        prior_transactions=[prior_same_day_refund],
    )
    assert res_wait.current_reward_vnd == 0
    assert res_wait.best_net_saving_advice is not None
    assert res_wait.best_net_saving_advice.new_reward_vnd == 20_000
    assert res_wait.best_net_saving_advice.adjusted_checkout_minute is not None
    assert res_wait.best_net_saving_advice.adjusted_checkout_minute >= 780


# ---------------------------------------------------------------------------
# BUG 4: HARDENED CORS DEFAULTS, `render.yaml` & VISION DOCSTRING
# ---------------------------------------------------------------------------
def test_bug4_cors_fail_closed_in_production_and_vision_docstring(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    # 1. Production with unset CORS_ORIGINS -> refuses wildcard '*' and logs warning
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    with caplog.at_level(logging.WARNING):
        prod_origins = _resolve_cors_origins()
    assert prod_origins == ["https://giu-loi-2-0.vercel.app"]
    assert "*" not in prod_origins
    assert any("CORS_ORIGINS" in rec.message for rec in caplog.records)

    # Verify actual HTTP CORS middleware rejects arbitrary origin and allows official Vercel origin
    app = create_app(database_url=f"sqlite:///{(tmp_path / 'cors.db').as_posix()}")
    try:
        with TestClient(app) as client:
            evil = client.options(
                "/api/v1/health",
                headers={
                    "Origin": "https://attacker.example",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert "access-control-allow-origin" not in evil.headers

            good = client.options(
                "/api/v1/health",
                headers={
                    "Origin": "https://giu-loi-2-0.vercel.app",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert good.headers.get("access-control-allow-origin") == "https://giu-loi-2-0.vercel.app"
    finally:
        app.state.db_manager.engine.dispose()

    # 2. Production with wildcard CORS_ORIGINS=* -> strips '*'
    monkeypatch.setenv("CORS_ORIGINS", "*")
    assert _resolve_cors_origins() == ["https://giu-loi-2-0.vercel.app"]

    # 3. Local dev (not production) with unset CORS_ORIGINS -> allows localhost:3000 (not '*')
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    local_origins = _resolve_cors_origins()
    assert "http://localhost:3000" in local_origins
    assert "*" not in local_origins

    # 4. render.yaml configures explicit CORS_ORIGINS value (not sync: false)
    repo_root = Path(__file__).resolve().parents[2]
    render_yaml = (repo_root / "render.yaml").read_text(encoding="utf-8")
    assert "key: CORS_ORIGINS" in render_yaml
    assert "value: https://giu-loi-2-0.vercel.app" in render_yaml

    # 5. vision_banner.py docstring matches current model chain (no stale 2.5-flash)
    doc = vision_banner.__doc__ or ""
    assert "2.5-flash" not in doc
    assert "gemini-3.5-flash-lite" in doc

    # 6. ENV=production also enforces fail-closed CORS when RENDER is unset
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("ENV", "production")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert _resolve_cors_origins() == ["https://giu-loi-2-0.vercel.app"]


# ---------------------------------------------------------------------------
# BUG 5: LEGACY CMS ADAPTER MUST NOT SILENTLY COERCE MALFORMED NUMBERS TO 0
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("bad_field", "bad_value"),
    [
        ("minTransAmt", "abc"),
        ("cashbackAmount", "xyz"),
        ("maxCashbackPerTx", "20k"),
        ("cashbackRate", "abc"),
        ("dailyLimitPerUser", "two"),
        ("totalQuotaPerUser", "unlimited"),
        ("activeStartHour", "noon"),
        ("activeEndHour", "13h"),
        ("kycLevelRequired", "high"),
        ("minTransAmt", True),
        ("cashbackRate", True),
    ],
)
def test_bug5_legacy_adapter_rejects_malformed_numeric_fields(
    bad_field: str, bad_value: object
) -> None:
    payload: dict[str, object] = {
        "promoCode": "BAD_NUM",
        "minTransAmt": 200_000,
        "cashbackAmount": 20_000,
    }
    payload[bad_field] = bad_value
    with pytest.raises(ValueError):
        adapt_foreign_config_json(payload)


def test_bug5_legacy_adapter_valid_strings_empty_optionals_and_api_422(tmp_path: Path) -> None:
    # Valid numeric strings & None/empty optional caps still parse cleanly
    ok = adapt_foreign_config_json(
        {
            "promoCode": "OK_STR",
            "minTransAmt": "200000",
            "cashbackRate": "0.10",
            "maxCashbackPerTx": "",
            "dailyLimitPerUser": None,
            "totalQuotaPerUser": "2",
        }
    )
    assert ok.mapped_spec.eligibility.min_amount == 200_000
    assert ok.mapped_spec.reward.reward_type == RewardType.PERCENTAGE
    assert ok.mapped_spec.reward.rate_bps == 1_000
    assert ok.mapped_spec.reward.per_tx_cap is None
    assert ok.mapped_spec.caps_and_lifecycle.max_uses_per_day is None
    assert ok.mapped_spec.caps_and_lifecycle.max_uses_campaign == 2

    # HTTP API endpoint returns 422 on malformed numeric string instead of silent 0đ
    app = create_app(database_url=f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    try:
        with TestClient(app) as client:
            bad_resp = client.post(
                "/api/v1/adapters/import-config",
                json={"raw_json": {"promoCode": "BAD_API", "minTransAmt": "abc", "cashbackAmount": 20_000}},
            )
            assert bad_resp.status_code == 422
            assert "minTransAmt" in bad_resp.json()["detail"]
    finally:
        app.state.db_manager.engine.dispose()


# ---------------------------------------------------------------------------
# BUG 6 & 7: UX CLEANLINESS, VND DOT FORMATTING, MINIMAL WITNESSES & FAVICON
# ---------------------------------------------------------------------------
def test_bug6_1_seed_scenarios_contain_no_raw_enum_tokens() -> None:
    forbidden = (
        "FIRST_QUALIFYING",
        "FIRST_SUCCESSFUL_TX",
        "FIRST_ATTEMPTED_TX",
        "ALL_QUALIFYING",
        "RECOMPUTE_ON_REMAINING",
        "CONSUME_ON_PAID_NO_RESTORE",
        "CLAWBACK_FULL_REFUND_ONLY",
        "NET_EXCL_SHIPPING",
        "NET_INCL_SHIPPING",
        "GROSS",
        "REJECT_IF_EXCEEDS",
        "PAID_TIME",
        "GTE",
        "rate_bps",
        "per_tx_cap",
        "max_uses_per_day",
        "max_uses_campaign",
        "end_day_inclusive",
    )
    scenarios = build_golden_seed_scenarios()
    assert len(scenarios) == 15
    for sc in scenarios:
        for tok in forbidden:
            assert tok not in sc.config_summary_vi, (
                f"Raw technical token {tok!r} leaked in {sc.scenario_id}: {sc.config_summary_vi}"
            )


def test_bug6_2_interpreter_and_cart_reasons_use_clean_vietnamese_labels() -> None:
    # Check all 3 AmountBasis labels, category, payment source, bank status, segment, sequence & clawback
    basis_expectations = (
        (AmountBasis.NET_EXCL_SHIPPING, "tiền hàng thực trả chưa gồm phí giao hàng"),
        (AmountBasis.NET_INCL_SHIPPING, "tổng thanh toán đã gồm phí giao hàng"),
        (AmountBasis.GROSS, "tổng tiền hàng gốc"),
    )
    for basis, expected_vi in basis_expectations:
        spec = CampaignSpec(
            eligibility=EligibilityRule(
                min_amount=200_000,
                threshold_basis=basis,
                allowed_categories=[TxCategory.FNB],
                allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
                allowed_linked_bank_statuses=[LinkedBankStatus.LINKED_FIRST_TIME],
                allowed_segments=[UserSegment.VIP],
                order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            ),
            reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
        )
        trace = evaluate_campaign(
            spec,
            CustomerProfile(
                linked_bank_status=LinkedBankStatus.NONE,
                segment=UserSegment.STANDARD,
            ),
            [
                TxEvent(tx_index=1, gross_amount=100_000, status=TxStatus.CANCELLED),
                TxEvent(
                    tx_index=2,
                    gross_amount=100_000,
                    category=TxCategory.ECOMMERCE,
                    payment_source=PaymentSource.MOMO_WALLET,
                ),
                TxEvent(
                    tx_index=3,
                    gross_amount=150_000,
                    category=TxCategory.ECOMMERCE,
                    payment_source=PaymentSource.MOMO_WALLET,
                ),
            ],
        )
        all_reasons = " | ".join(
            reason for step in trace.steps for reason in step.rejection_or_adjustment_reasons
        )
        assert expected_vi in all_reasons
        for raw_enum in (
            "NET_EXCL_SHIPPING",
            "NET_INCL_SHIPPING",
            "GROSS",
            "ECOMMERCE",
            "MOMO_WALLET",
            "POSTPAID_WALLET",
            "LINKED_FIRST_TIME",
            "STANDARD",
            "CANCELLED",
            "FIRST_SUCCESSFUL_TX",
            "FIRST_ATTEMPTED_TX",
            "FIRST_QUALIFYING",
            "NONE_KEEP_ALL",
        ):
            assert raw_enum not in all_reasons, f"Leaked {raw_enum} in: {all_reasons}"

    # Verify NONE_KEEP_ALL clawback reason & cart optimizer source switch label are also clean
    no_cb_spec = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=100_000,
            allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
        ),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(clawback_policy=ClawbackPolicy.NONE_KEEP_ALL),
    )
    cb_trace = evaluate_campaign(
        no_cb_spec,
        CustomerProfile(),
        [
            TxEvent(
                tx_index=1,
                gross_amount=200_000,
                payment_source=PaymentSource.POSTPAID_WALLET,
                status=TxStatus.REFUNDED_FULL,
                refund_amount=200_000,
            )
        ],
    )
    assert all("NONE_KEEP_ALL" not in r for r in cb_trace.steps[0].rejection_or_adjustment_reasons)

    cart_res = optimize_shopper_cart(
        spec=no_cb_spec,
        customer=CustomerProfile(),
        planned_tx=TxEvent(
            tx_index=1,
            gross_amount=150_000,
            payment_source=PaymentSource.MOMO_WALLET,
        ),
    )
    assert cart_res.best_net_saving_advice is not None
    assert "Ví Trả Sau" in cart_res.best_net_saving_advice.action_summary_vi
    assert "POSTPAID_WALLET" not in cart_res.best_net_saving_advice.action_summary_vi


def test_bug6_3_ambiguity_scenarios_use_dot_separators_and_minimal_clean_witnesses() -> None:
    ambiguous_text = (
        "Hoàn 10% tối đa 20.000đ cho đơn đầu tiên từ 100.000đ. "
        "Tối đa 1 lượt/toàn chương trình."
    )
    spec = compile_deterministic_vi(ambiguous_text, campaign_id="camp-amb-fmt")
    questions = detect_ambiguities(spec)
    assert len(questions) >= 3

    comma_vnd_re = re.compile(r"\d,\d{3}đ")
    for q in questions:
        assert not comma_vnd_re.search(q.concrete_scenario_vi), (
            f"Comma VND leaked in scenario: {q.concrete_scenario_vi}"
        )
        assert not comma_vnd_re.search(q.question_vi), (
            f"Comma VND leaked in question: {q.question_vi}"
        )
        for raw_tag in ("(PAID_TIME)", "(CREATED_TIME)", "(CLIP)", "(FLOOR)", "(ROUND_HALF_UP)"):
            assert raw_tag not in q.option_a.label_vi
            assert raw_tag not in q.option_b.label_vi

    basis_q = next(q for q in questions if q.pattern_code == "AMB_THRESHOLD_BASIS_DISCOUNT")
    # Must find a 1-order witness (no Đơn #2) and no unnecessary partial/full refund!
    assert "Đơn #2" not in basis_q.concrete_scenario_vi
    assert "[hoàn" not in basis_q.concrete_scenario_vi
    assert "100.000đ" in basis_q.concrete_scenario_vi

    round_q = next(q for q in questions if q.pattern_code == "AMB_PERCENTAGE_ROUNDING")
    assert "Đơn #2" not in round_q.concrete_scenario_vi
    assert "[đặt" not in round_q.concrete_scenario_vi


def test_bug6_4_6_5_and_bug7_frontend_ux_and_favicon_assets() -> None:
    repo_root = Path(__file__).resolve().parents[2]

    # 6.4 Preset curated mode strips AMBIGUOUS yellow highlight while ambiguity cards are hidden
    page_tsx = (repo_root / "frontend" / "src" / "app" / "page.tsx").read_text(encoding="utf-8")
    assert 'cl.tier === "AMBIGUOUS"' in page_tsx
    editor_tsx = (
        repo_root / "frontend" / "src" / "components" / "studio" / "PolicyEditor3Color.tsx"
    ).read_text(encoding="utf-8")
    assert "isPresetCurated" in editor_tsx
    assert "showAmbiguousLegend" in editor_tsx

    # 6.5 No raw `- GTE` / `- GT` suffixes in Rule Builder or API label dictionary
    builder_tsx = (
        repo_root / "frontend" / "src" / "components" / "studio" / "SchemaDrivenRuleBuilder.tsx"
    ).read_text(encoding="utf-8")
    api_ts = (repo_root / "frontend" / "src" / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "- GTE" not in builder_tsx and "- GT" not in builder_tsx
    assert "- GTE" not in api_ts and "- GT" not in api_ts

    # 7 Favicon assets exist and match Navbar logo brand palette
    icon_svg = repo_root / "frontend" / "src" / "app" / "icon.svg"
    favicon_ico = repo_root / "frontend" / "public" / "favicon.ico"
    assert icon_svg.is_file()
    svg_text = icon_svg.read_text(encoding="utf-8")
    assert "#111827" in svg_text and "#D82D8B" in svg_text
    assert favicon_ico.is_file()
    ico_bytes = favicon_ico.read_bytes()
    assert ico_bytes[:4] == b"\x00\x00\x01\x00"
    assert b"\x89PNG\r\n\x1a\n" in ico_bytes
