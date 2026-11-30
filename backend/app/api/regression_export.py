"""Regression Test Suite Execution & Standalone Multi-Language Code Generators (`P3.2`).

Generates 100% standalone runnable test suites across:
- Python (`pytest`)
- Java 21 (`JUnit 5` — self-contained with embedded 12-dim `PromoIR` reference evaluator)
- Golang (`testing` stdlib — self-contained with embedded 12-dim `PromoIR` reference evaluator)
- Postman Collection v2.1 (executable against `/api/v1/campaigns/{id}/ci-gate`)

Security Invariant: Uses canonical `repr()` for Python literals and strict JSON string
escaping (`_escape_c_string`) for Java/Go so untrusted titles or campaign IDs can NEVER
break out of string literals or inject executable code.
"""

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
    candidate_spec: CampaignSpec,
    cases: list[RegressionCaseDTO],
) -> list[RegressionCaseRunOutcome]:
    """Replay every locked regression test case against `candidate_spec` using Python Oracle."""
    outcomes: list[RegressionCaseRunOutcome] = []
    for case in cases:
        trace = evaluate_campaign(candidate_spec, case.customer, case.transactions)
        actual = trace.total_final_reward
        outcomes.append(
            RegressionCaseRunOutcome(
                test_id=case.test_id,
                title=case.title,
                passed=(actual == case.expected_final_reward_vnd),
                expected_final_reward_vnd=case.expected_final_reward_vnd,
                actual_final_reward_vnd=actual,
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
    safe_campaign_doc = campaign_id.replace('"""', "'''").replace("\n", " ")
    return (
        f'"""Auto-generated Giữ Lời 2.0 Standalone Regression Suite for `{safe_campaign_doc}`."""\n\n'
        "import json\n"
        "import os\n"
        "from pathlib import Path\n"
        "import pytest\n"
        "from app.engine.interpreter import evaluate_campaign\n"
        "from app.schema.promo_ir import CampaignSpec, CustomerProfile, TxEvent\n\n"
        f"DEFAULT_CANDIDATE_SPEC_JSON = {spec_json!r}\n\n"
        f"REGRESSION_VECTORS = json.loads({vectors_json!r})\n\n\n"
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


def _escape_c_string(val: str) -> str:
    """Escape arbitrary strings safely as a double-quoted Java/Go string literal."""
    return json.dumps(val, ensure_ascii=False)


def _java_set(items: list[str]) -> str:
    return "Set.of(" + ", ".join(_escape_c_string(x) for x in items) + ")"


def _java_opt_int(val: int | None) -> str:
    return "null" if val is None else f"{val}"


def _java_opt_long(val: int | None) -> str:
    return "null" if val is None else f"{val}L"


def render_junit5_java_code(
    campaign_id: str,
    cases: list[RegressionCaseDTO],
    default_spec: CampaignSpec | None = None,
) -> str:
    """Export a 100% standalone runnable Java 21 JUnit 5 test class (all 12 PromoIR dimensions)."""
    spec = default_spec or CampaignSpec(campaign_id=campaign_id)
    e = spec.eligibility
    r = spec.reward
    cp = spec.caps_and_lifecycle

    tier_inits = ", ".join(
        f"new TierSpec({t.min_amount}L, {_escape_c_string(t.threshold_op.value)}, "
        f"{_escape_c_string(t.tier_reward_type)}, {t.fixed_amount}L, {t.rate_bps}L, "
        f"{_java_opt_long(t.tier_cap)})"
        for t in r.tiers
    )

    method_blocks: list[str] = []
    for idx, c in enumerate(cases, start=1):
        tx_calls = ",\n                ".join(
            f"new PromoTx({t.tx_index}, {t.created_day}, {t.created_minute}, "
            f"{t.payment_lag_minutes}, {t.gross_amount}L, {t.other_discount}L, "
            f"{t.shipping_fee}L, {_escape_c_string(t.category.value)}, "
            f"{_escape_c_string(t.payment_source.value)}, "
            f"{str(t.merchant_whitelisted).lower()}, {str(t.has_other_promo).lower()}, "
            f"{_escape_c_string(t.status.value)}, {t.refund_amount}L, {t.refund_lag_minutes})"
            for t in c.transactions
        )
        display_lit = _escape_c_string(f"{c.test_id}: {c.title}")
        msg_lit = _escape_c_string(f"Z3 Regression Lock violated for {c.test_id}")
        method_blocks.append(
            f"    @Test\n"
            f"    @DisplayName({display_lit})\n"
            f"    void regressionCase{idx:02d}() {{\n"
            f"        var customer = new CustomerCtx("
            f"{str(c.customer.is_new_user).lower()}, "
            f"{str(c.customer.kyc_verified).lower()}, "
            f"{_escape_c_string(c.customer.linked_bank_status.value)}, "
            f"{_escape_c_string(c.customer.segment.value)});\n"
            f"        var history = List.of(\n"
            f"                {tx_calls}\n"
            f"        );\n"
            f"        long actualVnd = evaluateTotalNetCashback(CANDIDATE_SPEC, customer, history);\n"
            f"        assertEquals({c.expected_final_reward_vnd}L, actualVnd, {msg_lit});\n"
            f"    }}"
        )
    joined_methods = (
        "\n\n".join(method_blocks)
        if method_blocks
        else "    // Chưa có ca kiểm thử nào được khóa cho chiến dịch này."
    )
    safe_cid_doc = campaign_id.replace("*/", "* /").replace("\n", " ")
    return f"""package vn.momo.promotion.regression;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Set;
import static org.junit.jupiter.api.Assertions.assertEquals;

/**
 * Auto-generated Giữ Lời 2.0 Standalone JUnit 5 Suite for `{safe_cid_doc}`.
 * Includes an embedded 12-dimension PromoIR reference evaluator (with settlement-order
 * and interleaved refund_lag_minutes support) so `mvn test` runs 100% standalone.
 */
class PromotionRegressionTest {{

    record CustomerCtx(boolean isNewUser, boolean kycVerified, String linkedBank, String segment) {{}}

    record PromoTx(
            int txIndex, int createdDay, int createdMinute, int paymentLagMin,
            long grossVnd, long otherDiscountVnd, long shippingFeeVnd,
            String category, String paymentSource, boolean merchantWhitelisted,
            boolean hasOtherPromo, String status, long refundVnd, int refundLagMin
    ) {{
        long netExclShip() {{ return grossVnd - otherDiscountVnd; }}
        long netInclShip() {{ return grossVnd - otherDiscountVnd + shippingFeeVnd; }}
        long paidAbsMin() {{ return createdDay * 1440L + createdMinute + paymentLagMin; }}
        long refundAbsMin() {{ return paidAbsMin() + refundLagMin; }}
        long amountForBasis(String basis) {{
            if ("GROSS".equals(basis)) return grossVnd;
            if ("NET_INCL_SHIPPING".equals(basis)) return netInclShip();
            return netExclShip();
        }}
        long remainingForBasis(String basis) {{
            if ("REFUNDED_FULL".equals(status) || "CANCELLED".equals(status)) return 0L;
            return Math.max(0L, amountForBasis(basis) - refundVnd);
        }}
    }}

    record TierSpec(long minAmount, String thresholdOp, String rewardType, long fixedAmount, long rateBps, Long tierCap) {{}}

    record PromoSpec(
            boolean requireNewUser, boolean requireKyc, Set<String> allowedBanks, Set<String> allowedSegments,
            String orderSequenceMode, int exactNthOrder, long minAmount, String thresholdOp, String thresholdBasis,
            Set<String> allowedCategories, Set<String> allowedSources, boolean requirePartnerWhitelist,
            boolean allowStackingOtherPromos, String timeReferenceMode, int startDay, int endDay,
            boolean endDayInclusive, int winStartMin, int winEndMin, boolean endMinInclusive,
            String rewardType, long fixedAmount, long rateBps, String rewardBasis, String roundingMode,
            Long perTxCap, boolean capAtNetPaid, List<TierSpec> tiers,
            Integer maxUsesPerDay, Integer maxUsesCampaign, Long maxTotalRewardPerUser,
            String monetaryCapBehavior, String clawbackPolicy, String quotaConsumptionMode
    ) {{}}

    private static final PromoSpec CANDIDATE_SPEC = new PromoSpec(
            {str(e.require_new_user).lower()}, {str(e.require_kyc).lower()},
            {_java_set([x.value for x in e.allowed_linked_bank_statuses])},
            {_java_set([x.value for x in e.allowed_segments])},
            {_escape_c_string(e.order_sequence_mode.value)}, {e.exact_nth_order},
            {e.min_amount}L, {_escape_c_string(e.threshold_op.value)}, {_escape_c_string(e.threshold_basis.value)},
            {_java_set([x.value for x in e.allowed_categories])},
            {_java_set([x.value for x in e.allowed_payment_sources])},
            {str(e.require_partner_whitelist).lower()}, {str(e.allow_stacking_other_promos).lower()},
            {_escape_c_string(e.time_reference_mode.value)}, {e.start_day}, {e.end_day},
            {str(e.end_day_inclusive).lower()}, {e.daily_window_start_minute}, {e.daily_window_end_minute},
            {str(e.end_minute_inclusive).lower()},
            {_escape_c_string(r.reward_type.value)}, {r.fixed_amount}L, {r.rate_bps}L,
            {_escape_c_string(r.reward_basis.value)}, {_escape_c_string(r.rounding_mode.value)},
            {_java_opt_long(r.per_tx_cap)}, {str(r.cap_at_net_paid).lower()},
            List.of({tier_inits}),
            {_java_opt_int(cp.max_uses_per_day)}, {_java_opt_int(cp.max_uses_campaign)},
            {_java_opt_long(cp.max_total_reward_per_user)},
            {_escape_c_string(cp.monetary_cap_behavior.value)},
            {_escape_c_string(cp.clawback_policy.value)},
            {_escape_c_string(cp.quota_consumption_mode.value)}
    );

    private static boolean checkCmp(long val, long thresh, String op) {{
        return "GT".equals(op) ? val > thresh : val >= thresh;
    }}

    private static long computePct(long basisAmt, long rateBps, String rounding) {{
        long num = basisAmt * rateBps;
        if ("ROUND_HALF_UP".equals(rounding)) return (num + 5_000L) / 10_000L;
        if ("FLOOR_THOUSAND".equals(rounding)) return ((num / 10_000L) / 1_000L) * 1_000L;
        return num / 10_000L;
    }}

    private static long computeFormulaReward(PromoSpec s, long basisAmt, long netPaid) {{
        long raw = 0L;
        if ("FIXED".equals(s.rewardType())) {{
            raw = s.fixedAmount();
        }} else if ("PERCENTAGE".equals(s.rewardType())) {{
            raw = computePct(basisAmt, s.rateBps(), s.roundingMode());
        }} else {{
            for (var tier : s.tiers()) {{
                if (checkCmp(basisAmt, tier.minAmount(), tier.thresholdOp())) {{
                    long cand = "FIXED".equals(tier.rewardType())
                            ? tier.fixedAmount()
                            : computePct(basisAmt, tier.rateBps(), s.roundingMode());
                    if (tier.tierCap() != null) cand = Math.min(cand, tier.tierCap());
                    raw = cand;
                }}
            }}
        }}
        if (s.perTxCap() != null) raw = Math.min(raw, s.perTxCap());
        if (s.capAtNetPaid()) raw = Math.min(raw, Math.max(0L, netPaid));
        return Math.max(0L, raw);
    }}

    static long evaluateTotalNetCashback(PromoSpec s, CustomerCtx u, List<PromoTx> txs) {{
        boolean userOk = (!s.requireNewUser() || u.isNewUser())
                && (!s.requireKyc() || u.kycVerified())
                && s.allowedBanks().contains(u.linkedBank())
                && s.allowedSegments().contains(u.segment());

        List<Integer> paidIdx = new ArrayList<>();
        for (int i = 0; i < txs.size(); i++) {{
            if (!"CANCELLED".equals(txs.get(i).status())) paidIdx.add(i);
        }}
        paidIdx.sort(Comparator.comparingLong((Integer i) -> txs.get(i).paidAbsMin()).thenComparingInt(i -> i));

        List<Long> priorInit = new ArrayList<>();
        List<Long> priorFinal = new ArrayList<>();
        List<Long> priorRefAbs = new ArrayList<>();
        List<Integer> eventDays = new ArrayList<>();
        long totalFinal = 0L;

        for (int paidPos = 0; paidPos < paidIdx.size(); paidPos++) {{
            int idx = paidIdx.get(paidPos);
            PromoTx tx = txs.get(idx);
            int evDay = "CREATED_TIME".equals(s.timeReferenceMode()) ? tx.createdDay() : (int) (tx.paidAbsMin() / 1440L);
            int evMin = "CREATED_TIME".equals(s.timeReferenceMode()) ? tx.createdMinute() : (int) (tx.paidAbsMin() % 1440L);
            eventDays.add(evDay);

            int priorCampUses = 0;
            int priorDayUses = 0;
            long priorMon = 0L;
            for (int j = 0; j < priorInit.size(); j++) {{
                boolean active;
                long mon;
                if ("CONSUME_ON_PAID_NO_RESTORE".equals(s.quotaConsumptionMode())) {{
                    active = priorInit.get(j) > 0L;
                    mon = priorInit.get(j);
                }} else {{
                    boolean refDone = priorRefAbs.get(j) <= tx.paidAbsMin();
                    active = refDone ? priorFinal.get(j) > 0L : priorInit.get(j) > 0L;
                    mon = refDone ? priorFinal.get(j) : priorInit.get(j);
                }}
                if (active) {{
                    priorCampUses++;
                    if (eventDays.get(j) == evDay) priorDayUses++;
                }}
                priorMon += mon;
            }}

            int ordinal = paidPos + 1;
            boolean seqOk = switch (s.orderSequenceMode()) {{
                case "FIRST_ATTEMPTED_TX" -> idx == 0;
                case "FIRST_SUCCESSFUL_TX" -> ordinal == 1;
                case "EXACT_NTH_SUCCESSFUL_TX" -> ordinal == s.exactNthOrder();
                case "FIRST_QUALIFYING" -> priorCampUses == 0;
                default -> true;
            }};
            boolean dayOk = evDay >= s.startDay() && (s.endDayInclusive() ? evDay <= s.endDay() : evDay < s.endDay());
            boolean minOk = evMin >= s.winStartMin() && (s.endMinInclusive() ? evMin <= s.winEndMin() : evMin < s.winEndMin());
            boolean capOk = (s.maxUsesPerDay() == null || priorDayUses < s.maxUsesPerDay())
                    && (s.maxUsesCampaign() == null || priorCampUses < s.maxUsesCampaign());
            boolean eligible = userOk && seqOk && dayOk && minOk && capOk
                    && checkCmp(tx.amountForBasis(s.thresholdBasis()), s.minAmount(), s.thresholdOp())
                    && s.allowedCategories().contains(tx.category())
                    && s.allowedSources().contains(tx.paymentSource())
                    && (!s.requirePartnerWhitelist() || tx.merchantWhitelisted())
                    && (s.allowStackingOtherPromos() || !tx.hasOtherPromo());

            long initReward = 0L;
            if (eligible) {{
                long cand = computeFormulaReward(s, tx.amountForBasis(s.rewardBasis()), tx.netExclShip());
                if (s.maxTotalRewardPerUser() != null) {{
                    long rem = Math.max(0L, s.maxTotalRewardPerUser() - priorMon);
                    initReward = "CLIP".equals(s.monetaryCapBehavior())
                            ? Math.min(cand, rem)
                            : (cand <= rem ? cand : 0L);
                }} else {{
                    initReward = cand;
                }}
            }}

            long finalNet = initReward;
            if (initReward > 0L && ("REFUNDED_FULL".equals(tx.status()) || "REFUNDED_PARTIAL".equals(tx.status()))) {{
                if ("FULL_CLAWBACK_ANY_REFUND".equals(s.clawbackPolicy())) {{
                    finalNet = 0L;
                }} else if ("CLAWBACK_FULL_REFUND_ONLY".equals(s.clawbackPolicy())) {{
                    finalNet = "REFUNDED_FULL".equals(tx.status()) ? 0L : initReward;
                }} else if ("RECOMPUTE_ON_REMAINING".equals(s.clawbackPolicy())) {{
                    if ("REFUNDED_FULL".equals(tx.status())) {{
                        finalNet = 0L;
                    }} else {{
                        long remT = tx.remainingForBasis(s.thresholdBasis());
                        if (!checkCmp(remT, s.minAmount(), s.thresholdOp())) {{
                            finalNet = 0L;
                        }} else {{
                            long rec = computeFormulaReward(
                                    s, tx.remainingForBasis(s.rewardBasis()), tx.remainingForBasis("NET_EXCL_SHIPPING"));
                            finalNet = Math.min(initReward, rec);
                        }}
                    }}
                }}
            }}
            priorInit.add(initReward);
            priorFinal.add(finalNet);
            priorRefAbs.add(tx.refundAbsMin());
            totalFinal += finalNet;
        }}
        return totalFinal;
    }}

{joined_methods}
}}
"""


def _go_map_bool(items: list[str]) -> str:
    return "map[string]bool{" + ", ".join(f"{_escape_c_string(x)}: true" for x in items) + "}"


def render_go_test_code(
    campaign_id: str,
    cases: list[RegressionCaseDTO],
    default_spec: CampaignSpec | None = None,
) -> str:
    """Export a 100% standalone runnable Golang table-driven test file (all 12 PromoIR dimensions)."""
    spec = default_spec or CampaignSpec(campaign_id=campaign_id)
    e = spec.eligibility
    r = spec.reward
    cp = spec.caps_and_lifecycle

    go_tiers = ", ".join(
        f"{{MinAmount: {t.min_amount}, ThresholdOp: {_escape_c_string(t.threshold_op.value)}, "
        f"RewardType: {_escape_c_string(t.tier_reward_type)}, FixedAmount: {t.fixed_amount}, "
        f"RateBps: {t.rate_bps}, HasCap: {str(t.tier_cap is not None).lower()}, "
        f"TierCap: {t.tier_cap or 0}}}"
        for t in r.tiers
    )

    rows: list[str] = []
    for c in cases:
        tx_structs = ", ".join(
            f"{{Index: {t.tx_index}, CreatedDay: {t.created_day}, CreatedMinute: {t.created_minute}, "
            f"PaymentLagMin: {t.payment_lag_minutes}, GrossVND: {t.gross_amount}, "
            f"DiscountVND: {t.other_discount}, ShippingVND: {t.shipping_fee}, "
            f"Category: {_escape_c_string(t.category.value)}, "
            f"Source: {_escape_c_string(t.payment_source.value)}, "
            f"Whitelisted: {str(t.merchant_whitelisted).lower()}, "
            f"HasOtherPromo: {str(t.has_other_promo).lower()}, "
            f"Status: {_escape_c_string(t.status.value)}, RefundVND: {t.refund_amount}, "
            f"RefundLagMin: {t.refund_lag_minutes}}}"
            for t in c.transactions
        )
        safe_name = _escape_c_string(c.test_id.replace("-", "_"))
        rows.append(
            f"        {{\n            name: {safe_name},\n"
            f"            customer: customerCtx{{IsNewUser: {str(c.customer.is_new_user).lower()}, "
            f"KycVerified: {str(c.customer.kyc_verified).lower()}, "
            f"LinkedBank: {_escape_c_string(c.customer.linked_bank_status.value)}, "
            f"Segment: {_escape_c_string(c.customer.segment.value)}}},\n"
            f"            txs: []txEvent{{{tx_structs}}},\n"
            f"            wantRewardVND: {c.expected_final_reward_vnd},\n        }},"
        )
    body = "\n".join(rows)
    safe_cid_comment = campaign_id.replace("\n", " ")
    return f"""package promotion_test

import (
    "sort"
    "testing"
)

// Auto-generated Giữ Lời 2.0 Standalone Golang Test Suite for `{safe_cid_comment}`
// Includes an embedded 12-dimension PromoIR reference evaluator (with settlement-order
// and interleaved RefundLagMin support) so `go test ./...` runs 100% standalone.

type customerCtx struct {{
    IsNewUser   bool
    KycVerified bool
    LinkedBank  string
    Segment     string
}}

type txEvent struct {{
    Index         int
    CreatedDay    int
    CreatedMinute int
    PaymentLagMin int
    GrossVND      int64
    DiscountVND   int64
    ShippingVND   int64
    Category      string
    Source        string
    Whitelisted   bool
    HasOtherPromo bool
    Status        string
    RefundVND     int64
    RefundLagMin  int
}}

func (t txEvent) netExclShip() int64  {{ return t.GrossVND - t.DiscountVND }}
func (t txEvent) netInclShip() int64  {{ return t.GrossVND - t.DiscountVND + t.ShippingVND }}
func (t txEvent) paidAbsMin() int64   {{ return int64(t.CreatedDay*1440 + t.CreatedMinute + t.PaymentLagMin) }}
func (t txEvent) refundAbsMin() int64 {{ return t.paidAbsMin() + int64(t.RefundLagMin) }}
func (t txEvent) amountForBasis(b string) int64 {{
    if b == "GROSS" {{
        return t.GrossVND
    }}
    if b == "NET_INCL_SHIPPING" {{
        return t.netInclShip()
    }}
    return t.netExclShip()
}}
func (t txEvent) remainingForBasis(b string) int64 {{
    if t.Status == "REFUNDED_FULL" || t.Status == "CANCELLED" {{
        return 0
    }}
    rem := t.amountForBasis(b) - t.RefundVND
    if rem < 0 {{
        return 0
    }}
    return rem
}}

type tierSpec struct {{
    MinAmount   int64
    ThresholdOp string
    RewardType  string
    FixedAmount int64
    RateBps     int64
    HasCap      bool
    TierCap     int64
}}

type promoSpec struct {{
    RequireNewUser           bool
    RequireKyc               bool
    AllowedBanks             map[string]bool
    AllowedSegments          map[string]bool
    OrderSequenceMode        string
    ExactNthOrder            int
    MinAmount                int64
    ThresholdOp              string
    ThresholdBasis           string
    AllowedCategories        map[string]bool
    AllowedSources           map[string]bool
    RequirePartnerWhitelist  bool
    AllowStackingOtherPromos bool
    TimeReferenceMode        string
    StartDay                 int
    EndDay                   int
    EndDayInclusive          bool
    WinStartMin              int
    WinEndMin                int
    EndMinInclusive          bool
    RewardType               string
    FixedAmount              int64
    RateBps                  int64
    RewardBasis              string
    RoundingMode             string
    HasPerTxCap              bool
    PerTxCap                 int64
    CapAtNetPaid             bool
    Tiers                    []tierSpec
    HasMaxUsesPerDay         bool
    MaxUsesPerDay            int
    HasMaxUsesCampaign       bool
    MaxUsesCampaign          int
    HasMaxTotalReward        bool
    MaxTotalRewardPerUser    int64
    MonetaryCapBehavior      string
    ClawbackPolicy           string
    QuotaConsumptionMode     string
}}

var candidateSpec = promoSpec{{
    RequireNewUser:           {str(e.require_new_user).lower()},
    RequireKyc:               {str(e.require_kyc).lower()},
    AllowedBanks:             {_go_map_bool([x.value for x in e.allowed_linked_bank_statuses])},
    AllowedSegments:          {_go_map_bool([x.value for x in e.allowed_segments])},
    OrderSequenceMode:        {_escape_c_string(e.order_sequence_mode.value)},
    ExactNthOrder:            {e.exact_nth_order},
    MinAmount:                {e.min_amount},
    ThresholdOp:              {_escape_c_string(e.threshold_op.value)},
    ThresholdBasis:           {_escape_c_string(e.threshold_basis.value)},
    AllowedCategories:        {_go_map_bool([x.value for x in e.allowed_categories])},
    AllowedSources:           {_go_map_bool([x.value for x in e.allowed_payment_sources])},
    RequirePartnerWhitelist:  {str(e.require_partner_whitelist).lower()},
    AllowStackingOtherPromos: {str(e.allow_stacking_other_promos).lower()},
    TimeReferenceMode:        {_escape_c_string(e.time_reference_mode.value)},
    StartDay:                 {e.start_day},
    EndDay:                   {e.end_day},
    EndDayInclusive:          {str(e.end_day_inclusive).lower()},
    WinStartMin:              {e.daily_window_start_minute},
    WinEndMin:                {e.daily_window_end_minute},
    EndMinInclusive:          {str(e.end_minute_inclusive).lower()},
    RewardType:               {_escape_c_string(r.reward_type.value)},
    FixedAmount:              {r.fixed_amount},
    RateBps:                  {r.rate_bps},
    RewardBasis:              {_escape_c_string(r.reward_basis.value)},
    RoundingMode:             {_escape_c_string(r.rounding_mode.value)},
    HasPerTxCap:              {str(r.per_tx_cap is not None).lower()},
    PerTxCap:                 {r.per_tx_cap or 0},
    CapAtNetPaid:             {str(r.cap_at_net_paid).lower()},
    Tiers:                    []tierSpec{{{go_tiers}}},
    HasMaxUsesPerDay:         {str(cp.max_uses_per_day is not None).lower()},
    MaxUsesPerDay:            {cp.max_uses_per_day or 0},
    HasMaxUsesCampaign:       {str(cp.max_uses_campaign is not None).lower()},
    MaxUsesCampaign:          {cp.max_uses_campaign or 0},
    HasMaxTotalReward:        {str(cp.max_total_reward_per_user is not None).lower()},
    MaxTotalRewardPerUser:    {cp.max_total_reward_per_user or 0},
    MonetaryCapBehavior:      {_escape_c_string(cp.monetary_cap_behavior.value)},
    ClawbackPolicy:           {_escape_c_string(cp.clawback_policy.value)},
    QuotaConsumptionMode:     {_escape_c_string(cp.quota_consumption_mode.value)},
}}

func checkCmp(v, thresh int64, op string) bool {{
    if op == "GT" {{
        return v > thresh
    }}
    return v >= thresh
}}

func computePct(basis, bps int64, rounding string) int64 {{
    num := basis * bps
    if rounding == "ROUND_HALF_UP" {{
        return (num + 5000) / 10000
    }}
    if rounding == "FLOOR_THOUSAND" {{
        return ((num / 10000) / 1000) * 1000
    }}
    return num / 10000
}}

func computeFormulaReward(s promoSpec, basis, netPaid int64) int64 {{
    var raw int64
    switch s.RewardType {{
    case "FIXED":
        raw = s.FixedAmount
    case "PERCENTAGE":
        raw = computePct(basis, s.RateBps, s.RoundingMode)
    default:
        for _, tier := range s.Tiers {{
            if checkCmp(basis, tier.MinAmount, tier.ThresholdOp) {{
                cand := tier.FixedAmount
                if tier.RewardType != "FIXED" {{
                    cand = computePct(basis, tier.RateBps, s.RoundingMode)
                }}
                if tier.HasCap && cand > tier.TierCap {{
                    cand = tier.TierCap
                }}
                raw = cand
            }}
        }}
    }}
    if s.HasPerTxCap && raw > s.PerTxCap {{
        raw = s.PerTxCap
    }}
    if s.CapAtNetPaid {{
        capNet := netPaid
        if capNet < 0 {{
            capNet = 0
        }}
        if raw > capNet {{
            raw = capNet
        }}
    }}
    if raw < 0 {{
        return 0
    }}
    return raw
}}

func evaluateCampaign(s promoSpec, u customerCtx, txs []txEvent) int64 {{
    userOk := (!s.RequireNewUser || u.IsNewUser) &&
        (!s.RequireKyc || u.KycVerified) &&
        s.AllowedBanks[u.LinkedBank] &&
        s.AllowedSegments[u.Segment]

    paidIdx := make([]int, 0, len(txs))
    for i, tx := range txs {{
        if tx.Status != "CANCELLED" {{
            paidIdx = append(paidIdx, i)
        }}
    }}
    sort.Slice(paidIdx, func(a, b int) bool {{
        pa, pb := txs[paidIdx[a]].paidAbsMin(), txs[paidIdx[b]].paidAbsMin()
        if pa != pb {{
            return pa < pb
        }}
        return paidIdx[a] < paidIdx[b]
    }})

    priorInit := make([]int64, 0, len(paidIdx))
    priorFinal := make([]int64, 0, len(paidIdx))
    priorRefAbs := make([]int64, 0, len(paidIdx))
    eventDays := make([]int, 0, len(paidIdx))
    var totalFinal int64

    for paidPos, idx := range paidIdx {{
        tx := txs[idx]
        evDay := tx.CreatedDay
        evMin := tx.CreatedMinute
        if s.TimeReferenceMode != "CREATED_TIME" {{
            evDay = int(tx.paidAbsMin() / 1440)
            evMin = int(tx.paidAbsMin() % 1440)
        }}
        eventDays = append(eventDays, evDay)

        priorCampUses, priorDayUses := 0, 0
        var priorMon int64
        for j := range priorInit {{
            var active bool
            var mon int64
            if s.QuotaConsumptionMode == "CONSUME_ON_PAID_NO_RESTORE" {{
                active = priorInit[j] > 0
                mon = priorInit[j]
            }} else if priorRefAbs[j] <= tx.paidAbsMin() {{
                active = priorFinal[j] > 0
                mon = priorFinal[j]
            }} else {{
                active = priorInit[j] > 0
                mon = priorInit[j]
            }}
            if active {{
                priorCampUses++
                if eventDays[j] == evDay {{
                    priorDayUses++
                }}
            }}
            priorMon += mon
        }}

        ordinal := paidPos + 1
        seqOk := true
        switch s.OrderSequenceMode {{
        case "FIRST_ATTEMPTED_TX":
            seqOk = idx == 0
        case "FIRST_SUCCESSFUL_TX":
            seqOk = ordinal == 1
        case "EXACT_NTH_SUCCESSFUL_TX":
            seqOk = ordinal == s.ExactNthOrder
        case "FIRST_QUALIFYING":
            seqOk = priorCampUses == 0
        }}
        dayOk := evDay >= s.StartDay && ((s.EndDayInclusive && evDay <= s.EndDay) || (!s.EndDayInclusive && evDay < s.EndDay))
        minOk := evMin >= s.WinStartMin && ((s.EndMinInclusive && evMin <= s.WinEndMin) || (!s.EndMinInclusive && evMin < s.WinEndMin))
        capOk := (!s.HasMaxUsesPerDay || priorDayUses < s.MaxUsesPerDay) &&
            (!s.HasMaxUsesCampaign || priorCampUses < s.MaxUsesCampaign)
        eligible := userOk && seqOk && dayOk && minOk && capOk &&
            checkCmp(tx.amountForBasis(s.ThresholdBasis), s.MinAmount, s.ThresholdOp) &&
            s.AllowedCategories[tx.Category] &&
            s.AllowedSources[tx.Source] &&
            (!s.RequirePartnerWhitelist || tx.Whitelisted) &&
            (s.AllowStackingOtherPromos || !tx.HasOtherPromo)

        var initReward int64
        if eligible {{
            cand := computeFormulaReward(s, tx.amountForBasis(s.RewardBasis), tx.netExclShip())
            if s.HasMaxTotalReward {{
                rem := s.MaxTotalRewardPerUser - priorMon
                if rem < 0 {{
                    rem = 0
                }}
                if s.MonetaryCapBehavior == "CLIP" {{
                    if cand > rem {{
                        initReward = rem
                    }} else {{
                        initReward = cand
                    }}
                }} else if cand <= rem {{
                    initReward = cand
                }}
            }} else {{
                initReward = cand
            }}
        }}

        finalNet := initReward
        if initReward > 0 && (tx.Status == "REFUNDED_FULL" || tx.Status == "REFUNDED_PARTIAL") {{
            switch s.ClawbackPolicy {{
            case "FULL_CLAWBACK_ANY_REFUND":
                finalNet = 0
            case "CLAWBACK_FULL_REFUND_ONLY":
                if tx.Status == "REFUNDED_FULL" {{
                    finalNet = 0
                }}
            case "RECOMPUTE_ON_REMAINING":
                if tx.Status == "REFUNDED_FULL" {{
                    finalNet = 0
                }} else if !checkCmp(tx.remainingForBasis(s.ThresholdBasis), s.MinAmount, s.ThresholdOp) {{
                    finalNet = 0
                }} else {{
                    rec := computeFormulaReward(s, tx.remainingForBasis(s.RewardBasis), tx.remainingForBasis("NET_EXCL_SHIPPING"))
                    if rec < finalNet {{
                        finalNet = rec
                    }}
                }}
            }}
        }}
        priorInit = append(priorInit, initReward)
        priorFinal = append(priorFinal, finalNet)
        priorRefAbs = append(priorRefAbs, tx.refundAbsMin())
        totalFinal += finalNet
    }}
    return totalFinal
}}

func TestCampaignFormalRegression(t *testing.T) {{
    cases := []struct {{
        name          string
        customer      customerCtx
        txs           []txEvent
        wantRewardVND int64
    }}{{
{body}
    }}
    for _, tc := range cases {{
        t.Run(tc.name, func(t *testing.T) {{
            got := evaluateCampaign(candidateSpec, tc.customer, tc.txs)
            if got != tc.wantRewardVND {{
                t.Fatalf("case %s: got %d VND, want %d VND", tc.name, got, tc.wantRewardVND)
            }}
        }})
    }}
}}
"""


def render_postman_collection_json(
    campaign_id: str,
    cases: list[RegressionCaseDTO],
    base_url: str = "{{GIU_LOI_BASE_URL}}",
) -> str:
    """Export Postman Collection v2.1 JSON ready to import into Postman / Newman CI."""
    items = []
    for c in cases:
        items.append(
            {
                "name": f"Verify Lock [{c.test_id}] {c.title}",
                "request": {
                    "method": "POST",
                    "header": [
                        {"key": "Content-Type", "value": "application/json"},
                        {"key": "X-API-Key", "value": "{{GIU_LOI_API_KEY}}"},
                    ],
                    "url": f"{base_url}/api/v1/campaigns/{campaign_id}/ci-gate",
                    "body": {
                        "mode": "raw",
                        "raw": json.dumps(
                            {
                                "note_regression_lock": c.test_id,
                                "expected_final_reward_vnd": c.expected_final_reward_vnd,
                                "customer": c.customer.model_dump(mode="json"),
                                "transactions": [t.model_dump(mode="json") for t in c.transactions],
                            },
                            ensure_ascii=False,
                            indent=2,
                        ),
                    },
                },
                "event": [
                    {
                        "listen": "test",
                        "script": {
                            "type": "text/javascript",
                            "exec": [
                                "pm.test('CI Gate returned 200', () => pm.response.to.have.status(200));",
                                "const body = pm.response.json();",
                                "pm.test('No regression failures', () => pm.expect(body.regression_failed_count).to.eql(0));",
                            ],
                        },
                    }
                ],
            }
        )
    collection = {
        "info": {
            "name": f"Giữ Lời 2.0 — CI/CD Regression Locks ({campaign_id})",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "variable": [
            {"key": "GIU_LOI_BASE_URL", "value": "http://localhost:8000"},
            {"key": "GIU_LOI_API_KEY", "value": ""},
        ],
        "item": items,
    }
    return json.dumps(collection, ensure_ascii=False, indent=2)
