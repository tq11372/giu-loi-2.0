"""Gate 3 End-to-End FastAPI, DB Persistence, Regression CI Gate & Codegen Tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from scripts.export_openapi_and_ts import export_openapi_and_typescript


def test_gate3_end_to_end_ops_workflow_permalink_and_regression_ci_gate(
    tmp_path: Path,
) -> None:
    """Full lifecycle: Health -> Scenarios -> Parse/Ambiguity -> Resolve -> Verify -> Permalink -> Regression -> CI Gate."""
    db_file = tmp_path / "test_giu_loi.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}", max_requests_per_min=200)
    client = TestClient(app)

    # 1. Healthcheck & Scalar docs & UI schema metadata
    hc = client.get("/api/v1/health")
    assert hc.status_code == 200
    assert hc.json()["status"] == "ok"
    assert hc.json()["db_ok"] is True
    assert hc.json()["z3_ok"] is True

    scalar_resp = client.get("/scalar")
    assert scalar_resp.status_code == 200
    assert "@scalar/api-reference" in scalar_resp.text

    ui_meta = client.get("/api/v1/schema/ui-metadata")
    assert ui_meta.status_code == 200
    assert "eligibility" in ui_meta.json()["properties"]

    # 2. Load Golden Seed Scenarios (`S09` signature MoMo scenario)
    sc_resp = client.get("/api/v1/scenarios")
    assert sc_resp.status_code == 200
    scenarios = sc_resp.json()
    assert len(scenarios) == 15
    s09 = next(s for s in scenarios if s["scenario_id"].startswith("S09_"))

    # 3. Parse ambiguous text & resolve ambiguity
    parse_resp = client.post(
        "/api/v1/parse-and-check-ambiguity",
        json={
            "promise_text_vi": "Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ.",
            "prefer_llm": False,
            "config_spec": s09["config_spec"],
            "campaign_id": "camp-s09",
        },
    )
    assert parse_resp.status_code == 200
    parsed = parse_resp.json()
    questions = parsed["ambiguity_questions"]
    assert len(questions) >= 1

    resolutions = {q["ambiguity_id"]: "A" for q in questions}
    resolve_resp = client.post(
        "/api/v1/resolve-ambiguity",
        json={
            "base_promise_spec": parsed["compiled_promise_spec"],
            "ambiguity_questions": questions,
            "resolutions": resolutions,
        },
    )
    assert resolve_resp.status_code == 200
    resolved_promise = resolve_resp.json()["resolved_promise_spec"]

    # 4. Verify Equivalence -> discovers PROMO_EXPLOIT (-20,000 VND) + persists permalink!
    ver_resp = client.post(
        "/api/v1/verify-equivalence",
        json={
            "promise_spec": resolved_promise,
            "config_spec": s09["config_spec"],
            "campaign_id": "camp-s09",
            "max_horizon": 3,
        },
    )
    assert ver_resp.status_code == 200
    ver_body = ver_resp.json()
    run_id = ver_body["run_id"]
    assert ver_body["verification"]["is_equivalent"] is False
    assert ver_body["verification"]["risk_type"] == "PROMO_EXPLOIT"
    assert ver_body["dual_patch"]["config_patch_verified_equivalent"] is True

    # 5. Fetch run via shareable permalink `/api/v1/runs/{run_id}`
    permalink_resp = client.get(f"/api/v1/runs/{run_id}")
    assert permalink_resp.status_code == 200
    assert permalink_resp.json()["run_id"] == run_id

    # 6. Lock the discovered counterexample into Regression Suite!
    exploit_w = ver_body["verification"]["promo_exploit_witness"]
    assert exploit_w is not None
    reg_add = client.post(
        "/api/v1/campaigns/camp-s09/regression-tests",
        json={
            "title": "Đơn 1 dưới 200k làm mất quyền đơn 2",
            "source_direction": "PROMO_EXPLOIT",
            "customer": exploit_w["customer"],
            "transactions": exploit_w["transactions"],
            "expected_final_reward_vnd": exploit_w["promise_trace"]["total_final_reward"],
        },
    )
    assert reg_add.status_code == 200
    saved_case = reg_add.json()

    reg_suite = client.get("/api/v1/campaigns/camp-s09/regression-tests")
    assert reg_suite.status_code == 200
    assert len(reg_suite.json()["cases"]) == 1
    assert "def test_campaign_regression_vector" in reg_suite.json()["pytest_code"]

    # 7. CI/CD Gate BLOCKS buggy config (`BLOCK_RELEASE`) and PASSES patched config (`PASS`)!
    ci_fail = client.post(
        "/api/v1/campaigns/camp-s09/ci-gate",
        json={
            "promise_spec": resolved_promise,
            "candidate_config_spec": s09["config_spec"],
        },
    )
    assert ci_fail.status_code == 200
    assert ci_fail.json()["gate_decision"] == "BLOCK_RELEASE"
    assert ci_fail.json()["regression_failed_count"] == 1

    patched_cfg = ver_body["dual_patch"]["patched_config_spec"]
    ci_pass = client.post(
        "/api/v1/campaigns/camp-s09/ci-gate",
        json={
            "promise_spec": resolved_promise,
            "candidate_config_spec": patched_cfg,
        },
    )
    assert ci_pass.status_code == 200
    assert ci_pass.json()["gate_decision"] == "PASS"
    assert ci_pass.json()["regression_passed_count"] == 1

    # Delete regression test
    del_resp = client.delete(f"/api/v1/campaigns/camp-s09/regression-tests/{saved_case['test_id']}")
    assert del_resp.status_code == 200


def test_gate3_shopper_endpoint_and_rate_limiter(tmp_path: Path) -> None:
    """Verify `/api/v1/shopper/check` and HTTP 429 Sliding-Window Rate Limiter."""
    db_file = tmp_path / "test_rl.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}", max_requests_per_min=3)
    client = TestClient(app)

    shopper_resp = client.post(
        "/api/v1/shopper/check",
        json={
            "promise_text_vi": "Hoàn 30.000đ cho đơn mua sắm từ 200.000đ.",
            "planned_tx": {"gross_amount": 192_000},
            "prefer_llm": False,
        },
    )
    assert shopper_resp.status_code == 200
    body = shopper_resp.json()
    assert body["result"]["current_reward_vnd"] == 0
    assert body["result"]["best_net_saving_advice"]["added_merchandise_vnd"] == 8_000

    # Consume remaining 2 allowed calls (max_requests_per_min=3), then 4th call must hit 429!
    assert client.get("/api/v1/scenarios").status_code == 200
    assert client.get("/api/v1/scenarios").status_code == 200
    throttled = client.get("/api/v1/scenarios")
    assert throttled.status_code == 429
    assert "Retry-After" in throttled.headers


def test_gate3_openapi_31_and_typescript_sdk_export() -> None:
    """Verify `openapi.json`, `api-types.ts`, and `ui-schema.json` generate cleanly."""
    oa_path, ts_path, ui_path = export_openapi_and_typescript()
    assert oa_path.exists()
    assert ts_path.exists()
    assert ui_path.exists()

    ts_code = ts_path.read_text(encoding="utf-8")
    assert "export interface CampaignSpec" in ts_code
    assert "export interface VerifyEquivalenceResponse" in ts_code
    assert "export interface ShopperApiResponse" in ts_code
