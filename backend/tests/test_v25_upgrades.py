"""Comprehensive End-to-End Tests for v2.5 Ultra-Pragmatic Upgrades (`P7.1` - `P7.6`)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.blast_radius import BlastRadiusAssumptions, simulate_blast_radius
from app.engine.cart_optimizer import ShoppingCartItem, optimize_multi_voucher_order_split
from app.engine.stacking_verifier import (
    build_default_stacking_preset,
    verify_multi_campaign_stacking,
)
from app.engine.synthesizer import verify_equivalence
from app.llm.backtranslator import build_roundtrip_backtranslation
from app.llm.compiler import compile_deterministic_vi
from app.llm.legacy_adapter import adapt_foreign_config_json, build_legacy_config_samples
from app.schema.promo_ir import (
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    CustomerProfile,
    EligibilityRule,
    PaymentSource,
    RewardFormula,
    RewardType,
)


def test_roundtrip_backtranslation_and_blast_radius() -> None:
    promise = CampaignSpec(
        campaign_id="p-rt",
        eligibility=EligibilityRule(min_amount=200_000),
        reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=30_000),
        caps_and_lifecycle=CapAndLifecyclePolicy(
            max_uses_campaign=1,
            clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
        ),
    )
    config = promise.model_copy(
        update={
            "caps_and_lifecycle": CapAndLifecyclePolicy(
                max_uses_campaign=None,
                clawback_policy=ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY,
            )
        }
    )
    rt = build_roundtrip_backtranslation(promise, config)
    assert len(rt.promise_bullets) == 7
    assert any(d.dimension_id == "lifecycle" for d in rt.semantic_diffs)

    ver = verify_equivalence(promise, config, max_horizon=2)
    blast = simulate_blast_radius(
        ver,
        config,
        BlastRadiusAssumptions(
            campaign_budget_vnd=100_000_000,
            expected_orders_per_hour=2_000,
            adversarial_bot_accounts=100,
        ),
    )
    assert blast.severity == "SEV-1_CRITICAL_BLOCK"
    assert blast.estimated_hourly_budget_leak_vnd == 39_600_000
    assert blast.minutes_to_drain_budget is not None
    assert blast.minutes_to_drain_budget < 180.0


def test_legacy_json_adapter_momo_and_talon() -> None:
    samples = build_legacy_config_samples()
    assert len(samples) >= 2

    momo_res = adapt_foreign_config_json(samples[0].raw_json)
    assert momo_res.detected_format == "MOMO_CMS_CAMEL"
    assert momo_res.mapped_spec.eligibility.require_new_user is True
    assert momo_res.mapped_spec.eligibility.min_amount == 200_000
    assert momo_res.mapped_spec.reward.rate_bps == 1_000
    assert momo_res.mapped_spec.reward.per_tx_cap == 30_000

    talon_res = adapt_foreign_config_json(samples[1].raw_json)
    assert talon_res.detected_format == "TALON_ONE_RULE"
    assert talon_res.mapped_spec.eligibility.daily_window_start_minute == 720
    assert talon_res.mapped_spec.reward.fixed_amount == 25_000


def test_multi_campaign_stacking_detect_and_mutex_fix() -> None:
    preset = build_default_stacking_preset()
    breach_res = verify_multi_campaign_stacking(preset, max_subsidy_bps=3000, max_horizon=2)
    assert breach_res.is_safe_within_ceiling is False
    assert breach_res.verified_by_python_oracle is True
    assert len(breach_res.triggered_campaign_ids) >= 2
    assert breach_res.combined_final_reward_vnd > 0

    # Lock all campaigns into a shared mutex group + safe partial-refund clawback
    fixed_entries = [
        e.model_copy(
            update={
                "mutex_group": "SHARED_POOL",
                "spec": e.spec.model_copy(
                    update={
                        "caps_and_lifecycle": e.spec.caps_and_lifecycle.model_copy(
                            update={"clawback_policy": ClawbackPolicy.RECOMPUTE_ON_REMAINING}
                        )
                    }
                ),
            }
        )
        for e in preset
    ]
    safe_res = verify_multi_campaign_stacking(fixed_entries, max_subsidy_bps=3000, max_horizon=2)
    assert safe_res.is_safe_within_ceiling is True


def test_stateful_order_splitting_sequence_and_shipping_tradeoff() -> None:
    items = [
        ShoppingCartItem(item_id="i1", name_vi="Tai nghe", price_vnd=160_000),
        ShoppingCartItem(item_id="i2", name_vi="Bàn phím", price_vnd=210_000),
    ]
    v_new = compile_deterministic_vi(
        "Khách hàng mới: Hoàn 40.000đ cho đơn đầu tiên từ 200.000đ thanh toán bằng Ví MoMo.",
        campaign_id="v-new-40k",
    )
    v_paylater = compile_deterministic_vi(
        "Ví Trả Sau: Hoàn 25.000đ cho mọi đơn hàng từ 150.000đ thanh toán bằng Ví Trả Sau.",
        campaign_id="v-pl-25k",
    )
    cust = CustomerProfile(is_new_user=True, kyc_verified=True)

    # With 15k shipping/order: Split earns 65k cashback vs 40k merged (+25k - 15k ship = +10k net saved!)
    res_split = optimize_multi_voucher_order_split(
        items=items,
        vouchers=[v_new, v_paylater],
        customer=cust,
        shipping_fee_per_order_vnd=15_000,
    )
    assert res_split.recommended_strategy == "SPLIT_2_ORDERS"
    assert res_split.optimal_total_cashback_vnd == 65_000
    assert res_split.extra_net_saving_vs_merge_vnd == 10_000
    assert res_split.optimal_steps[0].applied_campaign_id == "v-new-40k"
    assert res_split.optimal_steps[0].recommended_payment_source == PaymentSource.MOMO_WALLET
    assert res_split.sequence_sensitivity_note_vi is not None

    # With 30k shipping/order: Extra shipping (30k) > extra cashback (25k), so MERGE wins!
    res_merge = optimize_multi_voucher_order_split(
        items=items,
        vouchers=[v_new, v_paylater],
        customer=cust,
        shipping_fee_per_order_vnd=30_000,
    )
    assert res_merge.recommended_strategy == "MERGE_1_ORDER"


def test_v25_api_endpoints_end_to_end(tmp_path: object) -> None:
    db_file = f"sqlite:///{tmp_path}/test_v25.db"
    client = TestClient(create_app(database_url=db_file))

    # 1. Legacy import API
    samples_resp = client.get("/api/v1/adapters/legacy-samples")
    assert samples_resp.status_code == 200
    imp_resp = client.post(
        "/api/v1/adapters/import-config",
        json={"raw_json": samples_resp.json()[0]["raw_json"]},
    )
    assert imp_resp.status_code == 200
    mapped_cfg = imp_resp.json()["mapped_spec"]

    # 2. Verify with Blast Radius + Roundtrip + Multi-Lang Regression Exporters
    ver_resp = client.post(
        "/api/v1/verify-equivalence",
        json={
            "promise_text_vi": samples_resp.json()[0]["paired_promise_text_vi"],
            "config_spec": mapped_cfg,
            "campaign_id": "camp-v25",
            "prefer_llm": False,
        },
    )
    assert ver_resp.status_code == 200
    v_body = ver_resp.json()
    assert v_body["roundtrip_translation"] is not None
    assert v_body["blast_radius"] is not None

    witness = v_body["verification"]["broken_promise_witness"]
    assert witness is not None
    add_reg = client.post(
        "/api/v1/campaigns/camp-v25/regression-tests",
        json={
            "title": "Boundary 200k lock",
            "source_direction": witness["direction"],
            "customer": witness["customer"],
            "transactions": witness["transactions"],
            "expected_final_reward_vnd": witness["promise_trace"]["total_final_reward"],
        },
    )
    assert add_reg.status_code == 200

    suite_resp = client.get("/api/v1/campaigns/camp-v25/regression-tests")
    assert suite_resp.status_code == 200
    s_data = suite_resp.json()
    assert "class PromotionRegressionTest" in s_data["junit5_java_code"]
    assert "func TestCampaignFormalRegression" in s_data["go_test_code"]
    assert "getpostman.com" in s_data["postman_collection_json"]

    # 3. Stacking API
    stk_preset = client.get("/api/v1/stacking/preset").json()
    stk_ver = client.post(
        "/api/v1/stacking/verify",
        json={"campaigns": stk_preset, "max_subsidy_bps": 3000, "max_horizon": 2},
    )
    assert stk_ver.status_code == 200
    assert stk_ver.json()["is_safe_within_ceiling"] is False

    # 4. Shopper Split Optimizer API
    split_resp = client.post(
        "/api/v1/shopper/split-optimize",
        json={
            "items": [
                {"item_id": "a", "name_vi": "Áo khoác", "price_vnd": 210000, "category": "ECOMMERCE"},
                {"item_id": "b", "name_vi": "Mũ lưỡi trai", "price_vnd": 160000, "category": "ECOMMERCE"},
            ],
            "voucher_texts_vi": [
                "Khách hàng mới: Hoàn 40.000đ cho đơn đầu tiên từ 200.000đ thanh toán bằng Ví MoMo.",
                "Hoàn 25.000đ cho mọi đơn từ 150.000đ thanh toán bằng Ví Trả Sau.",
            ],
            "shipping_fee_per_order_vnd": 10000,
        },
    )
    assert split_resp.status_code == 200
    assert split_resp.json()["recommended_strategy"] == "SPLIT_2_ORDERS"

    # 5. Banner 3-Way Check API (with deterministic fallback OCR text)
    b3_resp = client.post(
        "/api/v1/verify-banner-3way",
        json={
            "image_base64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
            "mime_type": "image/png",
            "config_spec": mapped_cfg,
            "detailed_terms_text_vi": "Hoàn 10% tối đa 30.000đ cho đơn từ 200.000đ.",
            "fallback_ocr_text_vi": "HOÀN 10% MỌI ĐƠN TỪ 200.000Đ",
            "max_horizon": 2,
        },
    )
    assert b3_resp.status_code == 200
    assert b3_resp.json()["banner_vs_config"]["is_equivalent"] is False
