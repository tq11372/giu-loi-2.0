from __future__ import annotations

import pytest

from app.engine.cart_optimizer import optimize_shopper_cart
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.compiler import compile_deterministic_vi
from app.schema.promo_ir import CoverageTier, CustomerProfile, RewardType, TxEvent


def test_unaccented_terms_and_exact_source() -> None:
    text = "don tu 145k giam 12%, max 22k, moi kh 1 lan thoi nha"
    spec = compile_deterministic_vi(text)
    assert spec.reward.reward_type == RewardType.PERCENTAGE
    assert spec.eligibility.min_amount == 145_000
    assert spec.reward.rate_bps == 1200
    assert spec.reward.per_tx_cap == 22_000
    assert spec.caps_and_lifecycle.max_uses_campaign == 1
    assert spec.source_text == spec.clause_coverage[0].text == text
    assert compile_deterministic_vi(text.replace("1 lan", "3 lan")).caps_and_lifecycle.max_uses_campaign == 3


@pytest.mark.parametrize("clause", [
    "Khung giờ 23:40 đến 00:20 hôm sau", "Ưu đãi 23h45–00h15", "Giao dịch qua nửa đêm",
    "40 hóa đơn thanh toán sớm nhất mỗi ngày", "hai lượt trong bảy ngày trượt",
    "Chỉ khi có cả sữa tươi lẫn bánh mì", "sáu số đầu của thẻ là 992221",
    "Trả hàng trong 72 giờ từ lúc thanh toán sẽ thu hồi, qua mốc đó giữ nguyên",
    "Ưu đãi lũy tiến mức 12% với đơn từ 145k",
])
def test_outside_rules_require_review(clause: str) -> None:
    spec = compile_deterministic_vi(f"Hoàn 10k từ 100k. {clause}.")
    assert spec.clause_coverage[-1].tier == CoverageTier.UNMODELED
    assert spec.clause_coverage[-1].text in spec.unmodeled_clauses
    result = optimize_shopper_cart(spec, CustomerProfile(), TxEvent(gross_amount=95_000))
    assert result.best_net_saving_advice is None
    assert result.unlock_reward_advice is None


def test_daytime_window_and_explicit_tax_are_still_supported() -> None:
    spec = compile_deterministic_vi("Giảm 10k cho đơn từ 100k đã tính VAT 8%, từ 10h đến 12h.")
    assert not spec.unmodeled_clauses
    assert spec.reward.fixed_amount == 10_000
    assert spec.eligibility.daily_window_start_minute == 600
    assert spec.eligibility.daily_window_end_minute == 720


def test_conflict_requires_choice_and_can_be_resolved_both_ways() -> None:
    spec = compile_deterministic_vi(
        "Chỉ khách mới được dùng mã. Khách đã mua rồi vẫn dùng được mã này."
    )
    assert spec.clause_coverage[-1].tier == CoverageTier.AMBIGUOUS
    questions = detect_ambiguities(spec)
    question = next(q for q in questions if q.pattern_code == "CONFLICT_USER_ELIGIBILITY")
    assert question.question_vi == "Khách cũ có được dùng không?"
    for choice, require_new in (("A", True), ("B", False)):
        result = apply_ambiguity_resolutions(spec, questions, {question.ambiguity_id: choice})
        assert result.eligibility.require_new_user is require_new
        assert all(c.tier == CoverageTier.FORMALIZED for c in result.clause_coverage)
