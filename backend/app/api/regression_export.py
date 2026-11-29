"""Regression Test Suite Execution & Standalone `pytest` Code Generator (`P3.2`)."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, TypeAdapter

from app.db.models import RegressionTestCaseRecord
from app.engine.interpreter import evaluate_campaign
from app.schema.promo_ir import CampaignSpec, CustomerProfile, TxEvent

_TX_LIST_ADAPTER: TypeAdapter[list[TxEvent]] = TypeAdapter(list[TxEvent])


class RegressionCaseDTO(BaseModel):
    """Serializable representation of a locked regression test case."""

    model_config = ConfigDict(extra="forbid")

    test_id: str
    campaign_id: str
    title: str
    source_direction: str
    created_at_iso: str
    customer: CustomerProfile
    transactions: list[TxEvent]
    expected_final_reward_vnd: int


class RegressionCaseRunOutcome(BaseModel):
    """Result of replaying one regression test case against a candidate `CampaignSpec`."""

    model_config = ConfigDict(extra="forbid")

    test_id: str
    title: str
    passed: bool
    expected_final_reward_vnd: int
    actual_final_reward_vnd: int


def record_to_dto(rec: RegressionTestCaseRecord) -> RegressionCaseDTO:
    """Hydrate a DB `RegressionTestCaseRecord` into `RegressionCaseDTO`."""
    return RegressionCaseDTO(
        test_id=rec.test_id,
        campaign_id=rec.campaign_id,
        title=rec.title,
        source_direction=rec.source_direction,
        created_at_iso=rec.created_at_iso,
        customer=CustomerProfile.model_validate_json(rec.customer_json),
        transactions=_TX_LIST_ADAPTER.validate_json(rec.transactions_json),
        expected_final_reward_vnd=rec.expected_final_reward_vnd,
    )


def run_regression_cases(
    config_spec: CampaignSpec, cases: list[RegressionCaseDTO]
) -> list[RegressionCaseRunOutcome]:
    """Replay all locked `cases` deterministically through `evaluate_campaign`."""
    outcomes: list[RegressionCaseRunOutcome] = []
    for c in cases:
        trace = evaluate_campaign(config_spec, c.customer, c.transactions)
        outcomes.append(
            RegressionCaseRunOutcome(
                test_id=c.test_id,
                title=c.title,
                passed=(trace.total_final_reward == c.expected_final_reward_vnd),
                expected_final_reward_vnd=c.expected_final_reward_vnd,
                actual_final_reward_vnd=trace.total_final_reward,
            )
        )
    return outcomes


def render_pytest_suite_code(
    campaign_id: str,
    cases: list[RegressionCaseDTO],
    default_spec: CampaignSpec | None = None,
) -> str:
    """Export locked regression vectors as a 100% standalone runnable `pytest` module."""
    vectors = [
        {
            "test_id": c.test_id,
            "title": c.title,
            "customer": c.customer.model_dump(mode="json"),
            "transactions": [t.model_dump(mode="json") for t in c.transactions],
            "expected_final_reward_vnd": c.expected_final_reward_vnd,
        }
        for c in cases
    ]
    vectors_json = json.dumps(vectors, ensure_ascii=False, indent=2)
    spec_obj = default_spec or CampaignSpec(campaign_id=campaign_id)
    spec_json = spec_obj.model_dump_json(indent=2)
    return (
        f'"""Auto-generated Giữ Lời 2.0 Standalone Regression Suite for `{campaign_id}`."""\n\n'
        "import json\n"
        "import os\n"
        "from pathlib import Path\n"
        "import pytest\n"
        "from app.engine.interpreter import evaluate_campaign\n"
        "from app.schema.promo_ir import CampaignSpec, CustomerProfile, TxEvent\n\n"
        f"DEFAULT_CANDIDATE_SPEC_JSON = r'''{spec_json}'''\n\n"
        f"REGRESSION_VECTORS = json.loads(r'''{vectors_json}''')\n\n\n"
        "@pytest.fixture\n"
        "def candidate_spec() -> CampaignSpec:\n"
        '    override_path = os.environ.get("PROMO_CANDIDATE_SPEC_PATH", "").strip()\n'
        "    if override_path:\n"
        '        return CampaignSpec.model_validate_json(Path(override_path).read_text(encoding="utf-8"))\n'
        "    return CampaignSpec.model_validate_json(DEFAULT_CANDIDATE_SPEC_JSON)\n\n\n"
        '@pytest.mark.parametrize("vec", REGRESSION_VECTORS, ids=lambda v: v["test_id"])\n'
        "def test_campaign_regression_vector(candidate_spec: CampaignSpec, vec: dict) -> None:\n"
        '    customer = CustomerProfile.model_validate(vec["customer"])\n'
        '    txs = [TxEvent.model_validate(t) for t in vec["transactions"]]\n'
        "    trace = evaluate_campaign(candidate_spec, customer, txs)\n"
        '    assert trace.total_final_reward == vec["expected_final_reward_vnd"]\n'
    )


def render_junit5_java_code(campaign_id: str, cases: list[RegressionCaseDTO]) -> str:
    """Export locked regression vectors as a Java 21 JUnit 5 ParameterizedTest class."""
    method_blocks: list[str] = []
    for idx, c in enumerate(cases, start=1):
        tx_calls = ",\n                ".join(
            f'new PromoTx({t.tx_index}, {t.gross_amount}L, {t.other_discount}L, '
            f'"{t.category.value}", "{t.payment_source.value}", "{t.status.value}", '
            f"{t.refund_amount}L)"
            for t in c.transactions
        )
        safe_title = c.title.replace('"', "'")
        method_blocks.append(
            f"    @Test\n"
            f'    @DisplayName("{c.test_id}: {safe_title}")\n'
            f"    void regressionCase{idx:02d}() {{\n"
            f"        var customer = new CustomerCtx("
            f"{str(c.customer.is_new_user).lower()}, "
            f"{str(c.customer.kyc_verified).lower()}, "
            f'"{c.customer.linked_bank_status.value}", '
            f'"{c.customer.segment.value}");\n'
            f"        var history = List.of(\n"
            f"                {tx_calls}\n"
            f"        );\n"
            f'        long actualVnd = promoEngine.evaluateTotalNetCashback("{campaign_id}", customer, history);\n'
            f"        assertEquals({c.expected_final_reward_vnd}L, actualVnd,\n"
            f'                "Z3 Regression Lock violated for {c.test_id}");\n'
            f"    }}"
        )
    joined_methods = (
        "\n\n".join(method_blocks)
        if method_blocks
        else "    // Chưa có ca kiểm thử nào được khóa cho chiến dịch này."
    )
    return (
        "package vn.momo.promotion.regression;\n\n"
        "import org.junit.jupiter.api.DisplayName;\n"
        "import org.junit.jupiter.api.Test;\n"
        "import java.util.List;\n"
        "import static org.junit.jupiter.api.Assertions.assertEquals;\n\n"
        f"/** Auto-generated by Giữ Lời 2.0 Formal Verifier for campaign `{campaign_id}`. */\n"
        "class PromotionRegressionTest {\n\n"
        "    private final PromotionRuleService promoEngine = PromotionRuleService.createDefault();\n\n"
        f"{joined_methods}\n"
        "}\n"
    )


def render_go_test_code(campaign_id: str, cases: list[RegressionCaseDTO]) -> str:
    """Export locked regression vectors as an idiomatic Golang table-driven test."""
    rows: list[str] = []
    for c in cases:
        tx_structs = ", ".join(
            f"{{Index: {t.tx_index}, GrossVND: {t.gross_amount}, DiscountVND: {t.other_discount}, "
            f'Category: "{t.category.value}", Source: "{t.payment_source.value}", '
            f'Status: "{t.status.value}", RefundVND: {t.refund_amount}}}'
            for t in c.transactions
        )
        safe_name = c.test_id.replace("-", "_")
        rows.append(
            f'        {{\n            name: "{safe_name}",\n'
            f"            isNewUser: {str(c.customer.is_new_user).lower()},\n"
            f"            kycVerified: {str(c.customer.kyc_verified).lower()},\n"
            f"            txs: []TxEvent{{{tx_structs}}},\n"
            f"            wantRewardVND: {c.expected_final_reward_vnd},\n        }},"
        )
    body = "\n".join(rows)
    return (
        "package promotion_test\n\n"
        'import "testing"\n\n'
        f"// Auto-generated by Giữ Lời 2.0 Formal Verifier for `{campaign_id}`\n"
        "func TestCampaignFormalRegression(t *testing.T) {\n"
        "    tests := []struct {\n"
        "        name          string\n"
        "        isNewUser     bool\n"
        "        kycVerified   bool\n"
        "        txs           []TxEvent\n"
        "        wantRewardVND int64\n"
        "    }{\n"
        f"{body}\n"
        "    }\n"
        "    for _, tc := range tests {\n"
        "        t.Run(tc.name, func(t *testing.T) {\n"
        f'            got := EvaluateCampaign("{campaign_id}", tc.isNewUser, tc.kycVerified, tc.txs)\n'
        "            if got != tc.wantRewardVND {\n"
        '                t.Fatalf("got %d VND, want %d VND", got, tc.wantRewardVND)\n'
        "            }\n"
        "        })\n"
        "    }\n"
        "}\n"
    )


def render_postman_collection_json(campaign_id: str, cases: list[RegressionCaseDTO]) -> str:
    """Export locked regression vectors as an importable Postman Collection v2.1 JSON."""
    items: list[dict[str, object]] = []
    for c in cases:
        body_payload = {
            "campaign_id": campaign_id,
            "customer": c.customer.model_dump(mode="json"),
            "transactions": [t.model_dump(mode="json") for t in c.transactions],
            "expected_final_reward_vnd": c.expected_final_reward_vnd,
        }
        items.append(
            {
                "name": f"[{c.test_id}] {c.title}",
                "event": [
                    {
                        "listen": "test",
                        "script": {
                            "type": "text/javascript",
                            "exec": [
                                "pm.test('HTTP 200 OK', function () { pm.response.to.have.status(200); });",
                                f"pm.test('Exact Net Cashback == {c.expected_final_reward_vnd} VND', function () {{",
                                "    const jsonData = pm.response.json();",
                                f"    pm.expect(jsonData.total_final_reward).to.eql({c.expected_final_reward_vnd});",
                                "});",
                            ],
                        },
                    }
                ],
                "request": {
                    "method": "POST",
                    "header": [{"key": "Content-Type", "value": "application/json"}],
                    "body": {
                        "mode": "raw",
                        "raw": json.dumps(body_payload, ensure_ascii=False, indent=2),
                    },
                    "url": "{{PROMO_ENGINE_BASE_URL}}/api/v1/evaluate-trace",
                },
            }
        )
    collection = {
        "info": {
            "name": f"Giữ Lời 2.0 — Z3 Regression Lock ({campaign_id})",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": items,
    }
    return json.dumps(collection, ensure_ascii=False, indent=2)
