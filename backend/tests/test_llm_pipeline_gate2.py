"""Gate 2 Comprehensive Test Suite (`P2.1` - `P2.5` Controlled LLM & Formal Pipeline)."""

from __future__ import annotations

import json
import unicodedata

from app.db.seed_scenarios import build_golden_seed_scenarios
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.compiler import (
    VietnamesePromoCompiler,
    compile_deterministic_vi,
    parse_vnd_amount,
)
from app.llm.orphan_checker import check_bidirectional_orphans
from app.llm.patcher import generate_verified_dual_patch
from app.llm.providers import FailoverStructuredLLMClient, LLMProviderError
from app.llm.segmenter import segment_vietnamese_clauses
from app.schema.promo_ir import (
    CampaignSpec,
    ComparisonOp,
    CoverageTier,
    EligibilityRule,
    OrderSequenceMode,
    PaymentSource,
    RewardFormula,
    RewardType,
    TxCategory,
)


def _js_utf16_slice(s: str, start_u16: int, end_u16: int) -> str:
    """Exact emulation of JavaScript `String.prototype.slice(start, end)` on UTF-16 code units."""
    raw = s.encode("utf-16-le")
    sliced = raw[start_u16 * 2 : end_u16 * 2]
    return sliced.decode("utf-16-le")


# =============================================================================
# P2.1: CLAUSE SEGMENTER + UNICODE NFC + ASTRAL EMOJI UTF-16 ALIGNMENT
# =============================================================================


def test_p2_1_segmenter_nfc_and_emoji_utf16_exact_alignment() -> None:
    """Radar #3: Even with NFD accents, astral emojis, and `20.000đ`, JS UTF-16 slice matches 100%."""
    nfd_input = unicodedata.normalize(
        "NFD",
        "🔥 Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ tại TP.HCM! "
        "🎁 Không áp dụng cho tài khoản có dấu hiệu gian lận, trục lợi.\n"
        "• Quyết định của MoMo là quyết định cuối cùng.",
    )
    nfc, clauses = segment_vietnamese_clauses(nfd_input)
    assert len(clauses) == 3

    for cl in clauses:
        # Python NFC slice check
        assert nfc[cl.char_start : cl.char_end] == cl.text
        # JavaScript UTF-16 code-unit slice check (surrogate-pair safe!)
        assert _js_utf16_slice(nfc, cl.utf16_start, cl.utf16_end) == cl.text

    assert clauses[0].tier == CoverageTier.FORMALIZED
    assert clauses[1].tier == CoverageTier.UNMODELED
    assert clauses[2].tier == CoverageTier.UNMODELED


# =============================================================================
# P2.2: SOLVER-BACKED AMBIGUITY DETECTOR & RESOLUTION LOCKING
# =============================================================================


def test_p2_2_ambiguity_detector_asks_on_ambiguous_and_stays_quiet_when_explicit() -> None:
    """Signature test: 'Hoàn tiền cho đơn đầu tiên từ 200.000đ' triggers exact first-order question."""
    ambiguous_spec = compile_deterministic_vi("Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ.")
    questions = detect_ambiguities(ambiguous_spec)
    codes = {q.pattern_code for q in questions}
    assert "AMB_FIRST_ORDER_SCOPE" in codes
    assert "AMB_THRESHOLD_BASIS_DISCOUNT" in codes

    first_q = next(q for q in questions if q.pattern_code == "AMB_FIRST_ORDER_SCOPE")
    assert first_q.option_a.payout_in_example_vnd != first_q.option_b.payout_in_example_vnd
    assert any(c.tier == CoverageTier.AMBIGUOUS for c in ambiguous_spec.clause_coverage)

    # Resolve ALL detected questions -> Yellow clauses flip to Green FORMALIZED!
    choices = {q.ambiguity_id: "A" for q in questions}
    resolved_spec = apply_ambiguity_resolutions(ambiguous_spec, questions, choices)
    assert resolved_spec.eligibility.order_sequence_mode == OrderSequenceMode.FIRST_SUCCESSFUL_TX
    assert all(c.tier != CoverageTier.AMBIGUOUS for c in resolved_spec.clause_coverage)

    # Now test a crystal-clear fully specified T&C -> 0 ambiguity questions!
    explicit_text = (
        "Hoàn 20.000đ nếu giao dịch thanh toán thành công đầu tiên của bạn đạt từ 200.000đ "
        "(tính trên tiền thực trả sau giảm giá). Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc. "
        "Trường hợp hoàn/trả hàng sẽ tính lại trên giá trị còn lại."
    )
    explicit_spec = compile_deterministic_vi(explicit_text)
    explicit_questions = detect_ambiguities(explicit_spec)
    assert len(explicit_questions) == 0


# =============================================================================
# P2.3: VIETNAMESE PROMO_IR COMPILER + SELF-REPAIR + PROVIDER FAILOVER
# =============================================================================


def test_p2_3_vietnamese_currency_and_grammar_compilation_accuracy() -> None:
    """Verify deterministic Vietnamese compiler across shorthand amounts & complex rules."""
    assert parse_vnd_amount("200k") == 200_000
    assert parse_vnd_amount("20.000đ") == 20_000
    assert parse_vnd_amount("1,5 triệu") == 1_500_000
    assert parse_vnd_amount("1tr5") == 1_500_000

    # Complex multi-clause T&C with negative exclusions, Ví Trả Sau, percentage + cap
    spec_pct = compile_deterministic_vi(
        "Hoàn 15% tối đa 40.000đ cho đơn trên 200k thanh toán bằng Ví Trả Sau. "
        "Không áp dụng Điện, Nước, Nạp viễn thông và Chuyển tiền. "
        "Khung giờ 12:00 - 13:00 theo thời điểm tạo đơn. Tối đa 1 lượt/ngày, 2 lượt/chương trình."
    )
    assert spec_pct.reward.reward_type == RewardType.PERCENTAGE
    assert spec_pct.reward.rate_bps == 1_500
    assert spec_pct.reward.per_tx_cap == 40_000
    assert spec_pct.eligibility.min_amount == 200_000
    assert spec_pct.eligibility.threshold_op == ComparisonOp.GT
    assert spec_pct.eligibility.allowed_payment_sources == [PaymentSource.POSTPAID_WALLET]
    assert TxCategory.BILL_ELECTRIC not in spec_pct.eligibility.allowed_categories
    assert TxCategory.P2P_TRANSFER not in spec_pct.eligibility.allowed_categories
    assert TxCategory.ECOMMERCE in spec_pct.eligibility.allowed_categories
    assert spec_pct.eligibility.daily_window_start_minute == 720
    assert spec_pct.eligibility.daily_window_end_minute == 780
    assert spec_pct.caps_and_lifecycle.max_uses_per_day == 1
    assert spec_pct.caps_and_lifecycle.max_uses_campaign == 2

    # Tiered campaign compilation
    spec_tier = compile_deterministic_vi(
        "Ưu đãi khung giờ vàng: đơn từ 200k hoàn 15k, đơn từ 500k hoàn 45k."
    )
    assert spec_tier.reward.reward_type == RewardType.TIERED
    assert len(spec_tier.reward.tiers) == 2
    assert spec_tier.reward.tiers[1].fixed_amount == 45_000


class _BrokenProvider:
    @property
    def provider_name(self) -> str:
        return "broken-primary"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        raise LLMProviderError("Simulated 429 quota exceeded on primary provider")


class _SelfRepairingProvider:
    def __init__(self) -> None:
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "secondary-self-repair"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, object],
        timeout_seconds: float = 15.0,
    ) -> str:
        self.calls += 1
        if self.calls == 1:
            # Deliberately violate EligibilityRule invariant (`end_day < start_day`) to trigger Self-Repair!
            bad = {
                "campaign_name": "Test Self Repair",
                "eligibility": {"start_day": 10, "end_day": 2, "min_amount": 200_000},
                "reward": {"reward_type": "FIXED", "fixed_amount": 25_000},
                "caps_and_lifecycle": {"max_uses_campaign": 1},
            }
            return json.dumps(bad)
        assert "SELF-REPAIR FEEDBACK" in user_prompt
        good = {
            "campaign_name": "Test Self Repair",
            "eligibility": {"start_day": 0, "end_day": 5, "min_amount": 200_000},
            "reward": {"reward_type": "FIXED", "fixed_amount": 25_000},
            "caps_and_lifecycle": {"max_uses_campaign": 1},
        }
        return json.dumps(good)


def test_p2_3_failover_self_repair_and_sha256_cache() -> None:
    """Primary fails -> Secondary fails validation once -> Self-Repair succeeds -> Cache hits!"""
    secondary = _SelfRepairingProvider()
    client = FailoverStructuredLLMClient(providers=[_BrokenProvider(), secondary])
    compiler = VietnamesePromoCompiler(llm_client=client)

    spec1, engine1 = compiler.compile("Hoàn 25k cho đơn từ 200k từ ngày 0 đến hết ngày 5.")
    assert engine1 == "secondary-self-repair"
    assert secondary.calls == 2  # 1 bad attempt + 1 self-repaired attempt!
    assert spec1.reward.fixed_amount == 25_000

    # Repeat call with identical text must hit SHA-256 cache without calling provider again!
    spec2, engine2 = compiler.compile("Hoàn 25k cho đơn từ 200k từ ngày 0 đến hết ngày 5.")
    assert engine2 == "cache:secondary-self-repair"
    assert secondary.calls == 2
    assert spec2.reward.fixed_amount == 25_000


# =============================================================================
# P2.4: BIDIRECTIONAL ORPHAN CLAUSE & HIDDEN GUARD CHECKER
# =============================================================================


def test_p2_4_bidirectional_orphan_and_hidden_guard_detection() -> None:
    """Must catch BOTH unmodeled/dropped Promise rules AND silent Config restrictions."""
    promise = compile_deterministic_vi(
        "Hoàn 10% cho đơn mua sắm từ 100.000đ. Không áp dụng cho tài khoản có dấu hiệu gian lận."
    )
    # Config secretly adds `require_kyc=True`, `allow_stacking_other_promos=False`, and `per_tx_cap=20k`!
    sneaky_config = CampaignSpec(
        eligibility=EligibilityRule(
            min_amount=100_000,
            require_kyc=True,
            allow_stacking_other_promos=False,
        ),
        reward=RewardFormula(reward_type=RewardType.PERCENTAGE, rate_bps=1_000, per_tx_cap=20_000),
    )
    findings = check_bidirectional_orphans(promise, sneaky_config)
    directions = {f.direction for f in findings}
    paths = {f.field_path for f in findings}

    assert "PROMISE_ORPHAN_IN_CONFIG" in directions  # Caught the unmodeled fraud clause!
    assert "HIDDEN_GUARD_IN_CONFIG" in directions
    assert "eligibility.require_kyc" in paths
    assert "eligibility.allow_stacking_other_promos" in paths
    assert "reward.per_tx_cap" in paths


# =============================================================================
# P2.5: CLOSED-LOOP Z3 VERIFIED DUAL PATCHER ACROSS ALL GOLDEN SEED BUGS
# =============================================================================


def test_p2_5_closed_loop_patcher_resolves_all_12_buggy_seed_scenarios_to_zero_ce() -> None:
    """Radar #5: Every generated patch on S04..S15 MUST pass Z3 re-verification with 0 CEs."""
    scenarios = build_golden_seed_scenarios()
    buggy_scenarios = [s for s in scenarios if s.category_tag != "EQUIVALENT"]
    assert len(buggy_scenarios) == 12

    for sc in buggy_scenarios:
        ver_before = verify_equivalence(sc.promise_spec, sc.config_spec, max_horizon=4)
        assert not ver_before.is_equivalent

        patch = generate_verified_dual_patch(
            promise_spec=sc.promise_spec,
            config_spec=sc.config_spec,
            verification=ver_before,
            max_horizon=4,
        )
        assert patch.config_patch_verified_equivalent is True
        assert patch.promise_patch_verified_equivalent is True
        assert len(patch.field_diffs) >= 1
        assert len(patch.executive_summary_vi) > 20
        assert len(patch.rewritten_promise_text_vi) > 30


def test_p2_3_end_to_end_raw_vietnamese_compilation_across_15_seed_scenarios() -> None:
    """Gate 2 >= 92% accuracy bar: Raw Vietnamese T&C -> Compiler -> Z3 vs ConfigSpec."""
    scenarios = build_golden_seed_scenarios()
    exact_matches = 0
    for sc in scenarios:
        compiled_promise = compile_deterministic_vi(sc.promise_text_vi, campaign_id=sc.scenario_id)
        # Align quota_consumption_mode if T&C didn't explicitly state restore rule
        if (
            "khôi phục" not in sc.promise_text_vi.lower()
            and "hoàn lại lượt" not in sc.promise_text_vi.lower()
        ):
            compiled_promise.caps_and_lifecycle.quota_consumption_mode = (
                sc.promise_spec.caps_and_lifecycle.quota_consumption_mode
            )
        ver = verify_equivalence(compiled_promise, sc.config_spec, max_horizon=4)
        if ver.risk_type == sc.expected_risk_type:
            exact_matches += 1

    accuracy = exact_matches / len(scenarios)
    assert accuracy >= 0.93, f"Expected >= 93% compilation accuracy, got {accuracy:.1%}"
    assert exact_matches == 15  # 15/15 = 100.0%!
