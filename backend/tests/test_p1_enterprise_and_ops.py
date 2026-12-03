"""P1-6 Defensive Operational Tests: Demo vs Enterprise Mode, RBAC, Tenant Isolation, Persistence & AI Telemetry."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.security import UserRole, issue_hs256_token
from app.db.models import CiGateAuditRecord
from app.llm.compiler import VietnamesePromoCompiler, _LLMCompiledCore
from app.llm.providers import (
    FailoverStructuredLLMClient,
    StructuredLLMProvider,
    _StructuredResponse,
)
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    CustomerProfile,
    EligibilityRule,
    RewardFormula,
    RewardType,
    TxCategory,
    TxEvent,
)


class _CountingFakeProvider(StructuredLLMProvider):
    """Deterministic fake provider with explicit token usage telemetry."""

    provider_name = "fake-telemetry:test-model"

    def __init__(self) -> None:
        self.calls = 0

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        self.calls += 1
        payload = _LLMCompiledCore(
            campaign_name="Test Food Cashback",
            has_explicit_payout_commitment=True,
            eligibility=EligibilityRule(
                min_amount=187_000,
                threshold_basis=AmountBasis.NET_EXCL_SHIPPING,
                allowed_categories=[TxCategory.FNB],
            ),
            reward=RewardFormula(
                reward_type=RewardType.PERCENTAGE,
                rate_bps=1300,
                per_tx_cap=24_000,
            ),
            caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
            unmodeled_clause_ids=["c3"],
            clause_paths_by_id={
                "c1": ["caps_and_lifecycle.max_uses_campaign"],
                "c2": [
                    "eligibility.allowed_categories",
                    "eligibility.min_amount",
                    "eligibility.threshold_basis",
                    "reward.rate_bps",
                    "reward.per_tx_cap",
                ],
            },
            clause_summaries_by_id={
                "c1": "Tối đa 1 lượt mỗi khách.",
                "c2": "Đồ ăn từ 187.000đ hoàn 13% tối đa 24.000đ.",
            },
        )
        return _StructuredResponse(
            payload.model_dump_json(),
            "test-model",
            prompt_tokens=5_800,
            completion_tokens=480,
            total_tokens=6_280,
        )


def test_demo_mode_is_easy_to_enter_with_mock_data(tmp_path: Path) -> None:
    """Default Demo mode reports `auth_enforced=false` & `state_backend=memory` and serves mock data."""
    app = create_app(
        database_url=f"sqlite:///{(tmp_path / 'demo.db').as_posix()}",
        write_api_key="",
        jwt_secret="",
    )
    try:
        with TestClient(app) as client:
            h = client.get("/api/v1/health").json()
            assert h["status"] == "ok"
            assert h["auth_enforced"] is False
            assert h["state_backend"] == "memory"

            scenarios = client.get("/api/v1/scenarios").json()
            assert len(scenarios) == 15

            s09 = next(s for s in scenarios if s["scenario_id"].startswith("S09_"))
            v = client.post(
                "/api/v1/verify",
                json={
                    "promise_spec": s09["promise_spec"],
                    "config_spec": s09["config_spec"],
                    "campaign_id": "demo-s09",
                    "prefer_llm": False,
                },
            )
            assert v.status_code == 200
            assert v.json()["recommended_gate_decision"] == "BLOCK_RELEASE"
    finally:
        app.state.db_manager.engine.dispose()


def test_enterprise_rbac_tenant_isolation_and_sql_persistence(tmp_path: Path) -> None:
    """Enterprise mode enforces JWT RBAC, isolates runs/regressions/audits across tenants, and persists SQL."""
    db_url = f"sqlite:///{(tmp_path / 'enterprise.db').as_posix()}"
    secret = "enterprise-test-secret-2026"
    api_key = "enterprise-api-key-2026"

    tok_viewer = issue_hs256_token(
        secret=secret, user_id="viewer@example.org", tenant_id="tenant-alpha", role=UserRole.VIEWER
    )
    tok_ops_a = issue_hs256_token(
        secret=secret,
        user_id="qa.alpha@example.org",
        tenant_id="tenant-alpha",
        role=UserRole.APPROVER,
    )
    tok_ops_b = issue_hs256_token(
        secret=secret,
        user_id="qa.beta@example.org",
        tenant_id="tenant-beta",
        role=UserRole.APPROVER,
    )

    spec = CampaignSpec(
        campaign_id="camp-shared-name",
        eligibility=EligibilityRule(min_amount=100_000),
        reward=RewardFormula(fixed_amount=20_000),
    ).model_dump(mode="json")

    app1 = create_app(database_url=db_url, write_api_key=api_key, jwt_secret=secret)
    try:
        with TestClient(app1) as client:
            health = client.get("/api/v1/health").json()
            assert health["auth_enforced"] is True
            assert health["state_backend"] == "memory"

            # Unauthenticated verify rejected (401/403) and CI gate rejected with 401
            assert (
                client.post(
                    "/api/v1/verify",
                    json={"promise_spec": spec, "config_spec": spec, "campaign_id": "camp-shared-name"},
                ).status_code
                in (401, 403)
            )
            assert (
                client.post(
                    "/api/v1/campaigns/camp-shared-name/ci-gate",
                    json={"promise_spec": spec, "candidate_config_spec": spec},
                ).status_code
                == 401
            )

            # VIEWER gets 403 on write/verify/CI
            assert (
                client.post(
                    "/api/v1/verify",
                    json={"promise_spec": spec, "config_spec": spec, "campaign_id": "camp-shared-name"},
                    headers={"Authorization": f"Bearer {tok_viewer}"},
                ).status_code
                == 403
            )

            # tenant-alpha verifies, saves regression, and runs CI gate
            r_ver_a = client.post(
                "/api/v1/verify",
                json={"promise_spec": spec, "config_spec": spec, "campaign_id": "camp-shared-name"},
                headers={"Authorization": f"Bearer {tok_ops_a}"},
            )
            assert r_ver_a.status_code == 200
            run_id_a = r_ver_a.json()["run_id"]

            r_reg_a = client.post(
                "/api/v1/campaigns/camp-shared-name/regression-tests",
                json={
                    "title": "Alpha tenant regression case",
                    "source_direction": "PROMO_EXPLOIT",
                    "customer": CustomerProfile().model_dump(mode="json"),
                    "transactions": [TxEvent(tx_index=1, gross_amount=150_000).model_dump(mode="json")],
                    "expected_final_reward_vnd": 20_000,
                },
                headers={"Authorization": f"Bearer {tok_ops_a}"},
            )
            assert r_reg_a.status_code == 200

            r_ci_a = client.post(
                "/api/v1/campaigns/camp-shared-name/ci-gate",
                json={"promise_spec": spec, "candidate_config_spec": spec},
                headers={"Authorization": f"Bearer {tok_ops_a}"},
            )
            assert r_ci_a.status_code == 200
            audit_id_a = r_ci_a.json()["audit_id"]
            assert r_ci_a.json()["verified_reviewer"] == "qa.alpha@example.org (APPROVER)"
            assert r_ci_a.json()["regression_passed_count"] == 1

            # Multi-tenant isolation: tenant-beta sees 404 on alpha's run & 0 regressions on same campaign_id
            assert (
                client.get(
                    f"/api/v1/runs/{run_id_a}",
                    headers={"Authorization": f"Bearer {tok_ops_b}"},
                ).status_code
                == 404
            )
            reg_suite_b = client.get(
                "/api/v1/campaigns/camp-shared-name/regression-tests",
                headers={"Authorization": f"Bearer {tok_ops_b}"},
            ).json()
            assert len(reg_suite_b["cases"]) == 0
    finally:
        app1.state.db_manager.engine.dispose()

    # Restart simulation on same SQL DB: runs, regressions & CI audit logs persist!
    app2 = create_app(database_url=db_url, write_api_key=api_key, jwt_secret=secret)
    try:
        with TestClient(app2) as client:
            r_get_after_restart = client.get(
                f"/api/v1/runs/{run_id_a}",
                headers={"Authorization": f"Bearer {tok_ops_a}"},
            )
            assert r_get_after_restart.status_code == 200
            assert r_get_after_restart.json()["run_id"] == run_id_a

            reg_after_restart = client.get(
                "/api/v1/campaigns/camp-shared-name/regression-tests",
                headers={"Authorization": f"Bearer {tok_ops_a}"},
            ).json()
            assert len(reg_after_restart["cases"]) == 1

            with app2.state.db_manager._session_factory() as db:
                audits = db.query(CiGateAuditRecord).filter_by(tenant_id="tenant-alpha").all()
                assert len(audits) == 1
                assert audits[0].audit_id == audit_id_a
                assert audits[0].reviewer_id == "qa.alpha@example.org (APPROVER)"
    finally:
        app2.state.db_manager.engine.dispose()


def test_ai_provider_call_telemetry_and_persistent_cache_zero_extra_calls(tmp_path: Path) -> None:
    """First live compile invokes provider once with token metrics; repeat call hits DB cache (0 calls)."""
    provider = _CountingFakeProvider()
    client_llm = FailoverStructuredLLMClient(providers=[provider])
    compiler = VietnamesePromoCompiler(client_llm)
    app = create_app(
        database_url=f"sqlite:///{(tmp_path / 'telemetry.db').as_posix()}",
        compiler=compiler,
    )
    food_text = (
        "Mỗi khách chỉ được hoàn một lần. "
        "Hóa đơn đồ ăn từ 187.000 đồng sau khi trừ mã của quán được hoàn 13%, tối đa 24.000 đồng. "
        "Chỉ áp dụng cho 37 khách đầu tiên mỗi tối."
    )
    try:
        with TestClient(app) as client:
            r1 = client.post(
                "/api/v1/parse-and-check-ambiguity",
                json={"promise_text_vi": food_text, "prefer_llm": True},
            )
            assert r1.status_code == 200
            b1 = r1.json()
            assert provider.calls == 1
            assert b1["compiler_engine"] == "fake-telemetry:test-model"
            assert b1["compiled_promise_spec"]["eligibility"]["allowed_categories"] == ["FNB"]
            assert b1["ambiguity_questions"] == []

            # Second identical call hits SQL DB persistent cache -> 0 additional LLM calls!
            r2 = client.post(
                "/api/v1/parse-and-check-ambiguity",
                json={"promise_text_vi": food_text, "prefer_llm": True},
            )
            assert r2.status_code == 200
            b2 = r2.json()
            assert provider.calls == 1
            assert b2["compiler_engine"].startswith("db-cache:")
    finally:
        app.state.db_manager.engine.dispose()
