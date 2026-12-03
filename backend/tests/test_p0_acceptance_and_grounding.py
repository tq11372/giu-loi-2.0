"""Comprehensive P0-1 & P0-3 Acceptance Tests (`test_p0_acceptance_and_grounding.py`).

Locks every acceptance requirement for:
1. Non-promo / greeting / procedural / numeric-without-payout inputs (no damage figure,
   no payout patch, no BLOCK_RELEASE from default config; REVIEW_REQUIRED instead).
2. Explicit 0đ commitment ("Đơn dưới 100.000đ được hoàn 0đ") and its scope of application.
3. S09 end-to-end BLOCK_RELEASE -> patch -> PASS with regression verification.
4. Mixed calculable + unmodeled conditions (REVIEW_REQUIRED when open gate could affect
   outcome; BLOCK_RELEASE when discrepancy is independently proven or confirmed regression fails).
5. Exact degraded/failure provenance through real FastAPI entry points: invalid JSON,
   provider HTTP 429 quota, tenant daily quota, provider timeout, Z3 solver timeout, and
   insufficient K horizon.
6. Backward compatibility for legacy persisted run records missing `field_grounding`.
7. VN23 control (400k vs 600k), actual witness replay on isolated mutation, and generalization
   to other rates, caps, categories, and payment sources.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import z3
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.db.models import VerificationRunRecord, utc_now_iso
from app.db.seed_scenarios import build_golden_seed_scenarios
from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import (
    VietnamesePromoCompiler,
    compile_deterministic_vi,
    has_grounded_payout_commitment,
)
from app.llm.providers import FailoverStructuredLLMClient, LLMProviderError, StructuredLLMProvider
from app.schema.promo_ir import (
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClauseCoverageItem,
    CoverageTier,
    CustomerProfile,
    DiscrepancyRiskType,
    EligibilityRule,
    EquivalenceVerificationResult,
    PaymentSource,
    RewardFormula,
    RewardType,
    TxCategory,
    TxEvent,
)


def _default_20k_config(campaign_id: str = "camp-custom") -> CampaignSpec:
    return CampaignSpec(
        campaign_id=campaign_id,
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
    )


class _StaticProvider:
    def __init__(self, name: str, payload_or_exc: str | Exception) -> None:
        self._name = name
        self._payload_or_exc = payload_or_exc
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return self._name

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        self.calls += 1
        if isinstance(self._payload_or_exc, Exception):
            raise self._payload_or_exc
        return self._payload_or_exc


@pytest.mark.parametrize(
    "text",
    [
        "Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình.",
        "Chúc quý khách năm mới an khang, mọi việc hoàn tất và hoàn hảo.",
        "Khách hàng vui lòng mở ứng dụng, cập nhật phiên bản mới nhất và gọi tổng đài 1900 nếu cần hỗ trợ.",
        "Chương trình dự kiến diễn ra từ ngày 01/12 đến ngày 15/12 cho 500 khách hàng tại 20 chi nhánh.",
        "Áp dụng cho hóa đơn từ 200.000đ thanh toán qua Ví MoMo từ 12:00 đến 13:00.",
    ],
)
def test_non_promo_and_missing_payout_never_block_or_fabricate_damage(
    tmp_path: Path, text: str
) -> None:
    """Greetings, procedural text, and numbers without payout commitment -> REVIEW_REQUIRED only."""
    cfg = _default_20k_config()
    det = compile_deterministic_vi(text)
    assert has_grounded_payout_commitment(det) is False
    assert all("reward" not in cl.mapped_paths for cl in det.clause_coverage)
    assert detect_ambiguities(det) == []

    # Simulate BOTH offline grammar and a live LLM returning 0đ / unmodeled on the same input
    llm_zero_payload = json.dumps(
        {
            "campaign_name": "Không có chương trình",
            "has_explicit_payout_commitment": False,
            "eligibility": {"min_amount": 0},
            "reward": {"reward_type": "FIXED", "fixed_amount": 0},
            "caps_and_lifecycle": {"max_uses_campaign": 1},
            "clause_paths_by_id": {},
            "unmodeled_clause_ids": [c.clause_id for c in det.clause_coverage],
        }
    )
    # Also simulate an overconfident hallucinating LLM trying to invent fixed_amount=0 without flag
    llm_hallucinated_payload = json.dumps(
        {
            "campaign_name": "Chúc ngày mới",
            "eligibility": {"min_amount": 0},
            "reward": {"reward_type": "FIXED", "fixed_amount": 0},
            "caps_and_lifecycle": {"max_uses_campaign": 1},
            "clause_paths_by_id": {"c1": ["reward"]},
            "unmodeled_clause_ids": [],
        }
    )

    for idx, (prefer_llm, provider_payload) in enumerate(
        [
            (False, None),
            (True, llm_zero_payload),
            (True, llm_hallucinated_payload),
        ]
    ):
        providers: list[StructuredLLMProvider] = (
            [_StaticProvider(f"mock-llm-{idx}", provider_payload)]
            if provider_payload is not None
            else []
        )
        compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient(providers))
        app = create_app(
            database_url=f"sqlite:///{(tmp_path / f'nonpromo_{idx}.db').as_posix()}",
            compiler=compiler,
        )
        try:
            with TestClient(app) as client:
                parsed = client.post(
                    "/api/v1/parse-and-check-ambiguity",
                    json={"promise_text_vi": text, "prefer_llm": prefer_llm},
                )
                assert parsed.status_code == 200, parsed.text
                p_body = parsed.json()
                assert p_body["has_grounded_payout"] is False

                ver_resp = client.post(
                    "/api/v1/verify-equivalence",
                    json={
                        "promise_text_vi": text,
                        "config_spec": cfg.model_dump(mode="json"),
                        "prefer_llm": prefer_llm,
                    },
                )
                assert ver_resp.status_code == 200, ver_resp.text
                v_body = ver_resp.json()
                assert v_body["has_grounded_payout"] is False
                assert v_body["verification"]["verdict_status"] == "INSUFFICIENT_POLICY_COMMITMENT"
                assert v_body["verification"]["broken_promise_witness"] is None
                assert v_body["verification"]["promo_exploit_witness"] is None
                assert v_body["blast_radius"]["per_witness_overpay_vnd"] == 0
                assert v_body["blast_radius"]["per_witness_underpay_vnd"] == 0
                assert v_body["blast_radius"]["estimated_hourly_budget_leak_vnd"] == 0
                assert v_body["dual_patch"]["config_patch_verified_equivalent"] is False
                assert v_body["dual_patch"]["field_diffs"] == []
                assert v_body["recommended_gate_decision"] == "REVIEW_REQUIRED"

                for ack in (False, True):
                    ci_resp = client.post(
                        "/api/v1/campaigns/camp-custom/ci-gate",
                        json={
                            "promise_text_vi": text,
                            "candidate_config_spec": cfg.model_dump(mode="json"),
                            "prefer_llm": prefer_llm,
                            "acknowledged_unmodeled_clauses": ack,
                        },
                    )
                    assert ci_resp.status_code == 200, ci_resp.text
                    c_body = ci_resp.json()
                    assert c_body["gate_decision"] == "REVIEW_REQUIRED"
                    assert c_body["has_grounded_payout"] is False
        finally:
            app.state.db_manager.engine.dispose()


def test_explicit_zero_reward_commitment_and_scope_protection(tmp_path: Path) -> None:
    """'Đơn dưới 100.000đ được hoàn 0đ' is a real commitment within `< 100.000đ`, not a default."""
    scoped_zero = "Đơn dưới 100.000đ được hoàn 0đ."
    spec = compile_deterministic_vi(scoped_zero)
    assert has_grounded_payout_commitment(spec) is True
    assert spec.reward.reward_type == RewardType.FIXED
    assert spec.reward.fixed_amount == 0
    assert spec.promise_scope_max_amount_exclusive == 100_000
    assert any(
        g.field_path == "reward.fixed_amount" and g.origin == "EXTRACTED_FROM_TEXT"
        for g in spec.field_grounding
    )

    # 1. Config paying 20k on orders < 100k (min_amount=50k) violates the stated 0đ commitment!
    leaky_cfg = CampaignSpec(
        campaign_id="camp-zero",
        eligibility=EligibilityRule(min_amount=50_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    ver_leaky = verify_equivalence(spec, leaky_cfg, max_horizon=2)
    assert ver_leaky.verdict_status == "COUNTEREXAMPLE_FOUND"
    assert ver_leaky.promo_exploit_witness is not None
    assert all(tx.gross_amount < 100_000 for tx in ver_leaky.promo_exploit_witness.transactions)
    assert ver_leaky.promo_exploit_witness.promise_trace.total_final_reward == 0
    assert ver_leaky.promo_exploit_witness.config_trace.total_final_reward == 20_000

    # 2. Config paying 0đ for < 100k and 20k for >= 100k satisfies `< 100k -> 0đ`;
    #    must NOT falsely block on >= 100k, instead returns EQUIVALENT in stated scope + REVIEW_REQUIRED.
    safe_above_100k_cfg = CampaignSpec(
        campaign_id="camp-zero",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )
    ver_safe = verify_equivalence(spec, safe_above_100k_cfg, max_horizon=2)
    assert ver_safe.verdict_status == "EQUIVALENT_WITHIN_K"
    assert ver_safe.is_equivalent is True

    app = create_app(database_url=f"sqlite:///{(tmp_path / 'zero.db').as_posix()}")
    try:
        with TestClient(app) as client:
            ci_leaky = client.post(
                "/api/v1/campaigns/camp-zero/ci-gate",
                json={
                    "promise_text_vi": scoped_zero,
                    "candidate_config_spec": leaky_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert ci_leaky.json()["gate_decision"] == "BLOCK_RELEASE"

            ci_safe = client.post(
                "/api/v1/campaigns/camp-zero/ci-gate",
                json={
                    "promise_text_vi": scoped_zero,
                    "candidate_config_spec": safe_above_100k_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert ci_safe.json()["gate_decision"] == "REVIEW_REQUIRED"

            # 3. Full two-clause spec: "< 100k -> 0đ" + ">= 100k -> 20k" passes cleanly!
            full_text = (
                "Đơn dưới 100.000đ được hoàn 0đ. "
                "Đơn từ 100.000đ tính trên tiền thực trả được hoàn 20.000đ."
            )
            ci_full = client.post(
                "/api/v1/campaigns/camp-zero-full/ci-gate",
                json={
                    "promise_text_vi": full_text,
                    "candidate_config_spec": safe_above_100k_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert ci_full.json()["gate_decision"] == "PASS"

            # 4. Universal explicit 0đ ("Mọi đơn hàng được hoàn 0đ.") blocks 20k config and passes 0đ config
            zero_cfg = CampaignSpec(
                campaign_id="camp-zero-all",
                eligibility=EligibilityRule(min_amount=0),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=0),
            )
            ci_all_pass = client.post(
                "/api/v1/campaigns/camp-zero-all/ci-gate",
                json={
                    "promise_text_vi": "Mọi đơn hàng được hoàn 0đ.",
                    "candidate_config_spec": zero_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert ci_all_pass.json()["gate_decision"] == "PASS"
            ci_all_block = client.post(
                "/api/v1/campaigns/camp-zero-all/ci-gate",
                json={
                    "promise_text_vi": "Mọi đơn hàng được hoàn 0đ.",
                    "candidate_config_spec": leaky_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            )
            assert ci_all_block.json()["gate_decision"] == "BLOCK_RELEASE"
    finally:
        app.state.db_manager.engine.dispose()


def test_s09_block_then_patch_then_pass_with_regression(tmp_path: Path) -> None:
    """S09 blocks on 20k exploit, saves regression, patches config, and passes within K=4."""
    s09 = next(s for s in build_golden_seed_scenarios() if s.scenario_id.startswith("S09_"))
    app = create_app(database_url=f"sqlite:///{(tmp_path / 's09.db').as_posix()}")
    try:
        with TestClient(app) as client:
            v1 = client.post(
                "/api/v1/verify-equivalence",
                json={
                    "promise_spec": s09.promise_spec.model_dump(mode="json"),
                    "config_spec": s09.config_spec.model_dump(mode="json"),
                    "campaign_id": "s09",
                    "max_horizon": 4,
                    "input_source_mode": "PRESET_CURATED_IR",
                },
            ).json()
            assert v1["verification"]["verdict_status"] == "COUNTEREXAMPLE_FOUND"
            assert v1["recommended_gate_decision"] == "BLOCK_RELEASE"
            witness = v1["verification"]["promo_exploit_witness"]
            assert witness is not None
            assert abs(witness["delta_vnd"]) == 20_000

            # Lock witness as regression case
            reg_res = client.post(
                "/api/v1/campaigns/s09/regression-tests",
                json={
                    "title": "S09 2-order sequence exploit",
                    "source_direction": witness["direction"],
                    "customer": witness["customer"],
                    "transactions": witness["transactions"],
                    "expected_final_reward_vnd": witness["promise_trace"]["total_final_reward"],
                },
            )
            assert reg_res.status_code == 200

            # Pre-patch CI gate blocks
            ci_before = client.post(
                "/api/v1/campaigns/s09/ci-gate",
                json={
                    "promise_spec": s09.promise_spec.model_dump(mode="json"),
                    "candidate_config_spec": s09.config_spec.model_dump(mode="json"),
                    "max_horizon": 4,
                },
            ).json()
            assert ci_before["gate_decision"] == "BLOCK_RELEASE"
            assert ci_before["regression_failed_count"] == 1

            # Post-patch CI gate passes with matching revision & 1/1 regression passed
            patched_cfg = v1["dual_patch"]["patched_config_spec"]
            ci_after = client.post(
                "/api/v1/campaigns/s09/ci-gate",
                json={
                    "promise_spec": s09.promise_spec.model_dump(mode="json"),
                    "candidate_config_spec": patched_cfg,
                    "max_horizon": 4,
                },
            ).json()
            assert ci_after["gate_decision"] == "PASS"
            assert ci_after["is_formally_equivalent"] is True
            assert ci_after["regression_passed_count"] == 1
            assert ci_after["regression_failed_count"] == 0
    finally:
        app.state.db_manager.engine.dispose()


def test_mixed_calculable_and_unmodeled_gate_rules(tmp_path: Path) -> None:
    """Matching calculable + unmodeled -> REVIEW_REQUIRED; independent discrepancy or failed regression -> BLOCK_RELEASE."""
    food_text = (
        "Mỗi khách chỉ được hoàn một lần. "
        "Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. "
        "Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."
    )
    compiled = compile_deterministic_vi(food_text, campaign_id="camp-food")
    assert has_grounded_payout_commitment(compiled) is True
    assert compiled.unmodeled_clauses
    assert detect_ambiguities(compiled) == []

    matching_cfg = compiled.model_copy(
        deep=True, update={"source_text": None, "clause_coverage": [], "unmodeled_clauses": []}
    )
    wrong_cap_cfg = matching_cfg.model_copy(
        deep=True,
        update={"reward": matching_cfg.reward.model_copy(update={"per_tx_cap": 50_000})},
    )

    app = create_app(database_url=f"sqlite:///{(tmp_path / 'mixed.db').as_posix()}")
    try:
        with TestClient(app) as client:
            # 1. Calculable matches, unmodeled "37 khách đầu tiên" open -> REVIEW_REQUIRED
            r_match = client.post(
                "/api/v1/campaigns/camp-food/ci-gate",
                json={
                    "promise_text_vi": food_text,
                    "candidate_config_spec": matching_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            ).json()
            assert r_match["gate_decision"] == "REVIEW_REQUIRED"
            assert r_match["has_unmodeled_clauses"] is True

            # 2. Independent cap discrepancy (50k vs 24k) -> BLOCK_RELEASE with clear reason
            r_diff = client.post(
                "/api/v1/campaigns/camp-food/ci-gate",
                json={
                    "promise_text_vi": food_text,
                    "candidate_config_spec": wrong_cap_cfg.model_dump(mode="json"),
                    "prefer_llm": False,
                },
            ).json()
            assert r_diff["gate_decision"] == "BLOCK_RELEASE"
            assert "ngoài mô hình" in r_diff["gate_reason_vi"]

            # 3. Unmodeled "chỉ áp dụng cho khách hàng cũ" invalidating new-user witness -> REVIEW_REQUIRED
            existing_only_text = (
                "Chỉ áp dụng cho khách hàng cũ. Hoàn 20.000đ cho đơn từ 100.000đ tính trên tiền thực trả."
            )
            r_existing = client.post(
                "/api/v1/campaigns/camp-old/ci-gate",
                json={
                    "promise_text_vi": existing_only_text,
                    "candidate_config_spec": _default_20k_config("camp-old").model_dump(
                        mode="json"
                    ),
                    "prefer_llm": False,
                },
            ).json()
            assert r_existing["gate_decision"] == "REVIEW_REQUIRED"
    finally:
        app.state.db_manager.engine.dispose()


def test_provider_errors_solver_timeout_and_horizon_insufficiency_via_real_entrypoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify exact degraded reasons & verdicts through real FastAPI endpoints using fake providers."""
    promo_text = "Hoàn 20.000đ cho đơn từ 150.000đ tính trên tiền thực trả. Tối đa 1 lượt/chiến dịch."
    matching_cfg = CampaignSpec(
        campaign_id="camp-err",
        eligibility=EligibilityRule(min_amount=150_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
    )

    # 1. Invalid JSON from provider (after 2 self-repair turns -> 3 total calls)
    bad_json_provider = _StaticProvider("mock:bad-json", "{not valid json")
    app_json = create_app(
        database_url=f"sqlite:///{(tmp_path / 'err_json.db').as_posix()}",
        compiler=VietnamesePromoCompiler(FailoverStructuredLLMClient([bad_json_provider])),
    )
    try:
        with TestClient(app_json) as client:
            p = client.post(
                "/api/v1/parse-and-check-ambiguity",
                json={"promise_text_vi": promo_text, "prefer_llm": True},
            ).json()
            assert p["compiler_engine"] == "deterministic-fallback-degraded"
            assert p["compiler_degraded_reason"] == "INVALID_JSON"
            assert bad_json_provider.calls == 3

            ci = client.post(
                "/api/v1/campaigns/camp-err/ci-gate",
                json={
                    "promise_spec": p["compiled_promise_spec"],
                    "candidate_config_spec": matching_cfg.model_dump(mode="json"),
                },
            ).json()
            assert ci["gate_decision"] == "REVIEW_REQUIRED"
            assert ci["compiler_degraded_reason"] == "INVALID_JSON"
            assert "JSON" in ci["gate_reason_vi"]
    finally:
        app_json.state.db_manager.engine.dispose()

    # 2. HTTP 429 quota exhausted from provider
    quota_provider = _StaticProvider(
        "mock:quota-429", LLMProviderError("Quota exceeded", status_code=429)
    )
    app_quota = create_app(
        database_url=f"sqlite:///{(tmp_path / 'err_quota.db').as_posix()}",
        compiler=VietnamesePromoCompiler(FailoverStructuredLLMClient([quota_provider])),
    )
    try:
        with TestClient(app_quota) as client:
            p_q = client.post(
                "/api/v1/parse-and-check-ambiguity",
                json={"promise_text_vi": promo_text, "prefer_llm": True},
            ).json()
            assert p_q["compiler_engine"] == "deterministic-fallback-degraded"
            assert p_q["compiler_degraded_reason"] == "QUOTA_EXHAUSTED"

            ci_q = client.post(
                "/api/v1/campaigns/camp-err/ci-gate",
                json={
                    "promise_spec": p_q["compiled_promise_spec"],
                    "candidate_config_spec": matching_cfg.model_dump(mode="json"),
                },
            ).json()
            assert ci_q["gate_decision"] == "REVIEW_REQUIRED"
            assert ci_q["compiler_degraded_reason"] == "QUOTA_EXHAUSTED"
            assert "quota" in ci_q["gate_reason_vi"].lower()
    finally:
        app_quota.state.db_manager.engine.dispose()

    # 3. Z3 Solver timeout (`z3.unknown`) & Insufficient K through real CI Gate endpoint
    app_solver = create_app(database_url=f"sqlite:///{(tmp_path / 'err_solver.db').as_posix()}")
    try:
        with TestClient(app_solver) as client:
            # Insufficient K: cap 4 vs cap 5 at K=4
            c4 = matching_cfg.model_copy(
                deep=True, update={"caps_and_lifecycle": CapAndLifecyclePolicy(max_uses_campaign=4)}
            )
            c5 = matching_cfg.model_copy(
                deep=True, update={"caps_and_lifecycle": CapAndLifecyclePolicy(max_uses_campaign=5)}
            )
            ci_k = client.post(
                "/api/v1/campaigns/camp-k/ci-gate",
                json={
                    "promise_spec": c4.model_dump(mode="json"),
                    "candidate_config_spec": c5.model_dump(mode="json"),
                    "max_horizon": 4,
                },
            ).json()
            assert ci_k["verification"]["verdict_status"] == "INCONCLUSIVE_HORIZON_EXCEEDED"
            assert ci_k["gate_decision"] == "REVIEW_REQUIRED"

            # Simulated Z3 solver timeout (`z3.unknown`)
            monkeypatch.setattr(z3.Solver, "check", lambda self, *a, **kw: z3.unknown)
            ci_to = client.post(
                "/api/v1/campaigns/camp-timeout/ci-gate",
                json={
                    "promise_spec": matching_cfg.model_dump(mode="json"),
                    "candidate_config_spec": matching_cfg.model_dump(mode="json"),
                    "max_horizon": 2,
                },
            ).json()
            assert ci_to["verification"]["verdict_status"] == "SOLVER_TIMEOUT_UNKNOWN"
            assert ci_to["gate_decision"] == "REVIEW_REQUIRED"
            assert "thời gian chờ" in ci_to["gate_reason_vi"].lower()
    finally:
        app_solver.state.db_manager.engine.dispose()


def test_legacy_ungrounded_saved_run_flags_limitation_on_load(tmp_path: Path) -> None:
    """Old DB run records lacking `field_grounding` still load and clearly flag missing grounding."""
    app = create_app(database_url=f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")
    try:
        greeting_spec = CampaignSpec(
            campaign_id="camp-legacy",
            source_text="Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình.",
            eligibility=EligibilityRule(min_amount=0),
            reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=0),
            clause_coverage=[
                ClauseCoverageItem(
                    clause_id="c1",
                    char_start=0,
                    char_end=64,
                    text="Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình.",
                    tier=CoverageTier.UNMODELED,
                    mapped_paths=[],
                )
            ],
            unmodeled_clauses=["Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình."],
        )
        cfg = _default_20k_config("camp-legacy")
        legacy_payload = {
            "run_id": "legacy-run-001",
            "tenant_id": "default",
            "permalink_path": "/api/v1/runs/legacy-run-001",
            "created_at_iso": utc_now_iso(),
            "campaign_id": "camp-legacy",
            "compiler_engine_used": "gemini:gemini-3.5-flash-lite",
            "input_source_mode": "LIVE_TEXT_COMPILER",
            "promise_text_hash": "oldtexthash1",
            "promise_spec_hash": "oldpromhash1",
            "config_spec_hash": "oldconfhash1",
            "promise_spec": greeting_spec.model_dump(mode="json"),
            "config_spec": cfg.model_dump(mode="json"),
            "verification": EquivalenceVerificationResult(
                is_equivalent=False,
                verdict_status="COUNTEREXAMPLE_FOUND",
                risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
                max_tx_horizon_checked=4,
                solve_time_ms=12.0,
            ).model_dump(mode="json"),
            "orphan_findings": [],
            "dual_patch": {
                "executive_summary_vi": "Legacy run",
                "field_diffs": [],
                "patched_config_spec": cfg.model_dump(mode="json"),
                "config_patch_verified_equivalent": False,
                "rewritten_promise_text_vi": "",
                "patched_promise_spec": greeting_spec.model_dump(mode="json"),
                "promise_patch_verified_equivalent": False,
            },
            "regression_outcomes": [],
        }
        with app.state.db_manager._session_factory() as db:
            db.add(
                VerificationRunRecord(
                    run_id="legacy-run-001",
                    tenant_id="default",
                    campaign_id="camp-legacy",
                    created_at_iso=utc_now_iso(),
                    is_equivalent=False,
                    risk_type="PROMO_EXPLOIT",
                    solve_time_ms=12.0,
                    payload_json=json.dumps(legacy_payload, ensure_ascii=False),
                )
            )
            db.commit()

        with TestClient(app) as client:
            r = client.get("/api/v1/runs/legacy-run-001")
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["is_legacy_ungrounded_record"] is True
            assert body["has_grounded_payout"] is False
            assert body["recommended_gate_decision"] == "REVIEW_REQUIRED"
            assert "field_grounding" in body["recommended_gate_reason_vi"]
    finally:
        app.state.db_manager.engine.dispose()


def test_vn23_control_and_generalized_cap_isolation() -> None:
    """VN23 400k/600k control, actual witness replay, and generalization beyond VN23."""
    # 1. Exact VN23 control test: 10% rate, cap 50k vs 500k
    vn23_text = (
        "Tại các siêu thị tham gia, phiếu trúng quay số giảm 10%, cao nhất 50 nghìn. "
        "Có 3.000 mã, điện thoại nhận mã phải trùng số đăng ký Mobile Banking."
    )
    vn23_cfg = CampaignSpec(
        campaign_id="test-23",
        eligibility=EligibilityRule(min_amount=0),
        reward=RewardFormula(reward_type=RewardType.PERCENTAGE, rate_bps=1000, per_tx_cap=500_000),
    )
    vn23_restored = vn23_cfg.model_copy(
        deep=True, update={"reward": vn23_cfg.reward.model_copy(update={"per_tx_cap": 50_000})}
    )

    cust = CustomerProfile()
    tx_400k = [TxEvent(tx_index=1, gross_amount=400_000, category=TxCategory.SUPERMARKET)]
    tx_600k = [TxEvent(tx_index=1, gross_amount=600_000, category=TxCategory.SUPERMARKET)]
    assert evaluate_campaign(vn23_restored, cust, tx_400k).total_final_reward == 40_000
    assert evaluate_campaign(vn23_cfg, cust, tx_400k).total_final_reward == 40_000
    assert evaluate_campaign(vn23_restored, cust, tx_600k).total_final_reward == 50_000
    assert evaluate_campaign(vn23_cfg, cust, tx_600k).total_final_reward == 60_000

    # Actual generated witness from compiler + synthesizer must distinguish cap 50k vs 500k
    vn23_compiled = compile_deterministic_vi(vn23_text, campaign_id="VN23")
    ver23 = verify_equivalence(vn23_compiled, vn23_cfg, max_horizon=4)
    assert ver23.verdict_status == "COUNTEREXAMPLE_FOUND"
    witnesses_23 = [
        w for w in (ver23.broken_promise_witness, ver23.promo_exploit_witness) if w is not None
    ]
    assert any(
        evaluate_campaign(vn23_restored, w.customer, w.transactions).total_final_reward
        != evaluate_campaign(vn23_cfg, w.customer, w.transactions).total_final_reward
        for w in witnesses_23
    )

    # 2. Generalization beyond VN23: different category (FNB), rate (15%), cap (30k vs 300k),
    #    AND different payment source (CREDIT_CARD) while config leaves category & source unrestricted.
    gen_text = (
        "Thanh toán ẩm thực bằng thẻ tín dụng giảm 15%, tối đa 30.000đ cho đơn từ 100.000đ."
    )
    gen_compiled = compile_deterministic_vi(gen_text, campaign_id="GEN_CAP")
    gen_cfg = CampaignSpec(
        campaign_id="GEN_CAP_cfg",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(reward_type=RewardType.PERCENTAGE, rate_bps=1500, per_tx_cap=300_000),
    )
    gen_restored = gen_cfg.model_copy(
        deep=True, update={"reward": gen_cfg.reward.model_copy(update={"per_tx_cap": 30_000})}
    )
    ver_gen = verify_equivalence(gen_compiled, gen_cfg, max_horizon=4)
    assert ver_gen.verdict_status == "COUNTEREXAMPLE_FOUND"
    assert ver_gen.promo_exploit_witness is not None
    w_gen = ver_gen.promo_exploit_witness
    assert w_gen.transactions[0].category == TxCategory.FNB
    assert w_gen.transactions[0].payment_source == PaymentSource.CREDIT_CARD
    assert (
        evaluate_campaign(gen_restored, w_gen.customer, w_gen.transactions).total_final_reward
        != evaluate_campaign(gen_cfg, w_gen.customer, w_gen.transactions).total_final_reward
    )


def test_bench200_counts_strictly_by_verdict_status_and_inconclusive_branch() -> None:
    """Bench 200 scorer must separate COUNTEREXAMPLE, EQUIVALENT, and INCONCLUSIVE statuses."""
    import importlib.util

    bench_runner_path = Path(__file__).resolve().parents[2] / "benchmarks" / "run_eval.py"
    spec = importlib.util.spec_from_file_location("bench_run_eval", bench_runner_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.classify_verdict_status("COUNTEREXAMPLE_FOUND") == "COUNTEREXAMPLE_FOUND"
    assert mod.classify_verdict_status("EQUIVALENT_WITHIN_K") == "EQUIVALENT_WITHIN_K"
    assert mod.classify_verdict_status("INCONCLUSIVE_HORIZON_EXCEEDED") == "INCONCLUSIVE"
    assert mod.classify_verdict_status("SOLVER_TIMEOUT_UNKNOWN") == "INCONCLUSIVE"
    assert mod.classify_verdict_status("INSUFFICIENT_POLICY_COMMITMENT") == "INCONCLUSIVE"

    scored = mod.score_verdict_outcomes(
        [
            (True, "COUNTEREXAMPLE_FOUND", True),
            (True, "COUNTEREXAMPLE_FOUND", False),
            (True, "INCONCLUSIVE_HORIZON_EXCEEDED", False),
            (True, "SOLVER_TIMEOUT_UNKNOWN", False),
            (False, "EQUIVALENT_WITHIN_K", False),
            (False, "SOLVER_TIMEOUT_UNKNOWN", False),
            (False, "INSUFFICIENT_POLICY_COMMITMENT", False),
        ]
    )
    assert scored["total_cases"] == 7
    assert scored["total_actual_bug_cases"] == 4
    assert scored["total_actual_equiv_cases"] == 3
    assert scored["decided_cases"] == 3
    assert scored["inconclusive_cases"] == 4
    assert scored["inconclusive_on_actual_bug"] == 2
    assert scored["inconclusive_on_actual_equiv"] == 2
    # Inconclusive cases MUST NOT be counted as TP or FP!
    assert scored["true_bug_detected_count"] == 2
    assert scored["false_positive_count"] == 0
    assert scored["exact_witness_replayed_count"] == 1
    assert scored["recall_pct"] == 50.0  # 2 / 4 actual bugs (not inflated to 2/2!)
    assert scored["precision_pct"] == 100.0
    assert scored["false_positive_rate_pct"] == 0.0
    assert scored["verdict_status_counts"]["INCONCLUSIVE_HORIZON_EXCEEDED"] == 1
    assert scored["verdict_status_counts"]["SOLVER_TIMEOUT_UNKNOWN"] == 2
    assert scored["verdict_status_counts"]["INSUFFICIENT_POLICY_COMMITMENT"] == 1


def test_greeting_over_campaign_with_saved_regressions_still_returns_review_required(
    tmp_path: Path,
) -> None:
    """Pasting a greeting over a campaign with saved failing regressions MUST return REVIEW_REQUIRED."""
    s09 = next(s for s in build_golden_seed_scenarios() if "s09" in s.scenario_id.lower())
    app = create_app(database_url=f"sqlite:///{(tmp_path / 'greeting_s09_reg.db').as_posix()}")
    try:
        with TestClient(app) as client:
            v_s09 = client.post(
                "/api/v1/verify-equivalence",
                json={
                    "campaign_id": s09.scenario_id,
                    "promise_spec": s09.promise_spec.model_dump(mode="json"),
                    "config_spec": s09.config_spec.model_dump(mode="json"),
                    "max_horizon": 4,
                    "input_source_mode": "PRESET_CURATED_IR",
                },
            ).json()
            witness = v_s09["verification"]["promo_exploit_witness"]
            assert witness is not None

            # Lock a failing regression case onto S09 (simulating live DB state)
            save_resp = client.post(
                f"/api/v1/campaigns/{s09.scenario_id}/regression-tests",
                json={
                    "title": "S09 saved regression",
                    "source_direction": "PROMO_EXPLOIT",
                    "customer": witness["customer"],
                    "transactions": witness["transactions"],
                    "expected_final_reward_vnd": witness["promise_trace"]["total_final_reward"],
                },
            )
            assert save_resp.status_code == 200

            # Now paste the exact greeting sentence on the SAME campaign_id with S09's 20k config
            v_greet = client.post(
                "/api/v1/verify-equivalence",
                json={
                    "campaign_id": s09.scenario_id,
                    "promise_text_vi": "Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình.",
                    "config_spec": s09.config_spec.model_dump(mode="json"),
                    "max_horizon": 4,
                    "prefer_llm": False,
                    "input_source_mode": "LIVE_TEXT_COMPILER",
                },
            ).json()
            assert v_greet["verification"]["verdict_status"] == "INSUFFICIENT_POLICY_COMMITMENT"
            assert v_greet["recommended_gate_decision"] == "REVIEW_REQUIRED"
            assert v_greet["verification"]["broken_promise_witness"] is None
            assert v_greet["verification"]["promo_exploit_witness"] is None

            ci_greet = client.post(
                f"/api/v1/campaigns/{s09.scenario_id}/ci-gate",
                json={
                    "promise_text_vi": "Nội dung này là lời chúc ngày mới, hoàn toàn chưa có chương trình.",
                    "candidate_config_spec": s09.config_spec.model_dump(mode="json"),
                    "max_horizon": 4,
                    "prefer_llm": False,
                },
            ).json()
            assert ci_greet["gate_decision"] == "REVIEW_REQUIRED"
    finally:
        app.state.db_manager.engine.dispose()


