from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.engine.cart_optimizer import optimize_shopper_cart
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.compiler import VietnamesePromoCompiler, compile_deterministic_vi
from app.llm.patcher import generate_verified_dual_patch
from app.llm.providers import FailoverStructuredLLMClient
from app.schema.promo_ir import CampaignSpec, CoverageTier, CustomerProfile, RewardType, TxEvent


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


@pytest.mark.parametrize(("threshold", "ceiling"), [
    ("145000", "22000"),
    ("145000d", "22000d"),
    ("145k", "220đ"),
])
def test_currency_literals_preserve_the_explicit_threshold_and_cap(
    threshold: str, ceiling: str,
) -> None:
    spec = compile_deterministic_vi(
        f"don tu {threshold} giam 12%, max {ceiling}, moi kh 1 lan"
    )
    assert spec.eligibility.min_amount == 145_000
    assert spec.reward.reward_type == RewardType.PERCENTAGE
    assert spec.reward.rate_bps == 1_200
    assert spec.reward.per_tx_cap == (220 if ceiling == "220đ" else 22_000)
    assert spec.caps_and_lifecycle.max_uses_campaign == 1
    assert not spec.unmodeled_clauses


@pytest.mark.parametrize("clause", [
    "Khung giờ 23:40 đến 00:20 hôm sau", "Ưu đãi 23h45–00h15", "Giao dịch qua nửa đêm",
    "chi tinh don tu 23:40 den 00:20", "từ 23 giờ 40 phút đến 00 giờ 20 phút",
    "40 hóa đơn thanh toán sớm nhất mỗi ngày", "hai lượt trong bảy ngày trượt",
    "bon muoi hoa don thanh toan som nhat moi ngay", "8 hoa don thanh toan som nhat moi ngay",
    "Chỉ khi có cả sữa tươi lẫn bánh mì", "sáu số đầu của thẻ là 992221",
    "yeu cau co ca sua tuoi lan banh mi", "sau so dau cua the la 992221",
    "Trả hàng trong 72 giờ từ lúc thanh toán sẽ thu hồi, qua mốc đó giữ nguyên",
    "tra hang trong 72 gio tu luc thanh toan se thu hoi",
    "Một khách không quá 2 lượt trong 7 ngày tính lùi từ giao dịch này",
    "trong vòng bảy ngày mỗi khách không quá hai lượt",
    "mỗi khách dùng không quá hai lượt trên bất kỳ bảy ngày nào",
    "Tiền hoàn về ví chậm nhất ba ngày kể từ lúc giao thành công",
    "Khách hạng Bạc đã gắn ví từ 30 ngày trở lên hoặc khách vừa mở ví",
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


def test_not_only_new_customers_is_not_a_literal_conflict() -> None:
    spec = compile_deterministic_vi(
        "Không chỉ khách mới được dùng mã. Khách đã mua rồi vẫn dùng được mã này."
    )
    assert all(q.pattern_code != "CONFLICT_USER_ELIGIBILITY" for q in detect_ambiguities(spec))


@pytest.mark.parametrize("text", [
    "Đơn từ 145.000đ giảm 102%, tối đa 22.000đ.",
    "Giảm 12,345% tối đa 22.000đ cho đơn từ 145.000đ tính theo giá gốc.",
    "Đơn từ 150k hoàn 12%, tối đa 20k. Đơn đủ điều kiện được hoàn 17%.",
    "Hoàn 20k cho đơn từ 150k. Đơn đủ điều kiện được hoàn 80k.",
])
def test_unrepresentable_rewards_are_not_green(text: str) -> None:
    assert compile_deterministic_vi(text).unmodeled_clauses


@pytest.mark.parametrize(("restriction", "reason"), [
    ("mỗi chi nhánh hai lượt trong tháng", "hạn mức"),
    ("toi da 2 luot trong 30 ngay gan nhat", "hạn mức"),
    ("chỉ áp dụng lần đầu trả góp", "lịch sử"),
    ("số điện thoại nhận mã phải trùng số đăng ký", "định danh"),
    ("phải dùng thẻ Visa", "dòng thẻ"),
    ("voucher có hiệu lực bốn tuần", "thời hạn"),
    ("chỉ tính đơn quét QR Pay trên ứng dụng ngân hàng", "kênh thanh toán"),
])
def test_supported_amount_does_not_hide_scope_restriction(restriction: str, reason: str) -> None:
    text = f"🔥 Giảm 15k cho đơn từ 100k, {restriction}."
    spec = compile_deterministic_vi(text)
    clause = spec.clause_coverage[0]
    assert spec.reward.fixed_amount == 15_000
    assert spec.eligibility.min_amount == 100_000
    assert clause.text == text
    assert clause.tier == CoverageTier.UNMODELED
    assert reason in (clause.warning_note or "")


def test_coverage_accepts_supported_daily_cap_and_ordinary_credit_card() -> None:
    spec = compile_deterministic_vi(
        "Giảm 15k cho đơn từ 100k bằng thẻ tín dụng, tối đa 1 lần/ngày."
    )
    assert not spec.unmodeled_clauses
    assert spec.caps_and_lifecycle.max_uses_per_day == 1


def test_monthly_cap_does_not_override_a_modeled_quota() -> None:
    spec = compile_deterministic_vi(
        "Giảm 15k cho đơn từ 100k, tối đa 2 lần mỗi tháng, 1 lần/ngày, 3 lượt/chiến dịch."
    )
    assert spec.unmodeled_clauses
    assert spec.caps_and_lifecycle.max_uses_per_day == 1
    assert spec.caps_and_lifecycle.max_uses_campaign == 3


def test_scope_preserves_numbered_bullets_and_formatted_voucher_counts() -> None:
    spec = compile_deterministic_vi(
        "1. Giảm 15k cho đơn từ 100k.\n2. Có 3.000 mã trong đợt này."
    )
    regular, quota = spec.clause_coverage
    assert regular.tier == CoverageTier.FORMALIZED
    assert quota.tier == CoverageTier.UNMODELED
    assert quota.text == "Có 3.000 mã trong đợt này."


def test_percent_discount_alias_reads_value_and_cap() -> None:
    spec = compile_deterministic_vi("Đơn từ 50 nghìn bớt 10%, phần giảm không quá 30 nghìn.")
    assert not spec.unmodeled_clauses
    assert spec.reward.reward_type == RewardType.PERCENTAGE
    assert spec.reward.rate_bps == 1_000
    assert spec.reward.per_tx_cap == 30_000


def test_declared_tiers_require_the_full_list() -> None:
    text = "Giảm theo ba bậc: từ 100k bớt 10k, từ 200k bớt 25k"
    incomplete = compile_deterministic_vi(text + ".")
    assert incomplete.clause_coverage[0].tier == CoverageTier.UNMODELED
    complete = compile_deterministic_vi(text + ", từ 300k bớt 45k.")
    assert not complete.unmodeled_clauses
    assert complete.reward.reward_type == RewardType.TIERED
    assert [tier.fixed_amount for tier in complete.reward.tiers] == [10_000, 25_000, 45_000]


def test_ai_mapping_cannot_clear_hard_scope_warning() -> None:
    class ConfidentProvider:
        provider_name = "mock-structured"

        def generate_json(
            self,
            system_prompt: str,
            user_prompt: str,
            json_schema: dict[str, object],
            timeout_seconds: float = 15.0,
        ) -> str:
            return (
                '{"eligibility":{"min_amount":100000},"reward":{"fixed_amount":15000},'
                '"caps_and_lifecycle":{},"clause_paths_by_id":{"c1":["reward.fixed_amount"]}}'
            )

    compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient([ConfidentProvider()]))
    spec, engine = compiler.compile("Giảm 15k từ 100k, mỗi chi nhánh hai lượt trong tháng.")
    assert engine == "mock-structured"
    assert spec.clause_coverage[0].tier == CoverageTier.UNMODELED
    assert spec.clause_coverage[0].mapped_paths == []


def test_ci_rechecks_scope_on_previously_compiled_spec(tmp_path: Path) -> None:
    text = "Giảm 15k cho đơn từ 100k, mỗi chi nhánh hai lượt trong tháng."
    compiled = compile_deterministic_vi(text)
    old_clause = compiled.clause_coverage[0].model_copy(update={
        "tier": CoverageTier.FORMALIZED,
        "warning_note": None,
        "mapped_paths": ["reward.fixed_amount"],
    })
    old_spec = compiled.model_copy(update={
        "clause_coverage": [old_clause],
        "unmodeled_clauses": [],
    }).model_dump(mode="json")

    with TestClient(create_app(database_url=f"sqlite:///{tmp_path}/scope.db")) as client:
        for promise_input in (
            {"promise_text_vi": text},
            {"promise_spec": old_spec},
            {"promise_spec": old_spec, "promise_text_vi": text},
        ):
            result = client.post("/api/v1/campaigns/monthly-cap/ci-gate", json={
                **promise_input,
                "candidate_config_spec": old_spec,
                "prefer_llm": False,
                "max_horizon": 1,
            })
            assert result.status_code == 200, result.text
            assert result.json()["is_formally_equivalent"]
            assert result.json()["gate_decision"] == "REVIEW_REQUIRED"


@pytest.mark.parametrize("second_cap", ["57.000đ", "57000"])
def test_conflicting_cap_is_rechecked_instead_of_trusting_green_coverage(
    tmp_path: Path, second_cap: str,
) -> None:
    text = (
        "Đơn từ 160.000đ tính theo tiền thực trả hoàn 15%, tối đa 23.000đ, làm tròn xuống. "
        f"Đơn đủ điều kiện được hoàn tối đa {second_cap}."
    )
    spec = compile_deterministic_vi(text)
    assert spec.reward.per_tx_cap == 23_000
    assert {clause.tier for clause in spec.clause_coverage} == {CoverageTier.AMBIGUOUS}
    questions = detect_ambiguities(spec)
    question = next(q for q in questions if q.pattern_code == "CONFLICT_REWARD_CAP")

    stale_spec = spec.model_copy(update={"clause_coverage": []}).model_dump(mode="json")
    compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient([]))
    with TestClient(create_app(database_url=f"sqlite:///{tmp_path}/conflict.db", compiler=compiler)) as client:
        def decide(promise: dict[str, object], config: dict[str, object]) -> dict[str, object]:
            resp = client.post("/api/v1/campaigns/conflicting-cap/ci-gate", json={
                "promise_spec": promise,
                "promise_text_vi": text,
                "candidate_config_spec": config,
                "acknowledged_unmodeled_clauses": True,
                "prefer_llm": False,
                "max_horizon": 1,
            })
            assert resp.status_code == 200, resp.text
            data: dict[str, object] = resp.json()
            return data

        before = decide(stale_spec, stale_spec)
        assert before["is_formally_equivalent"] is True
        assert before["gate_decision"] == "REVIEW_REQUIRED"
        for choice, amount in (("A", 23_000), ("B", 57_000)):
            resolved = apply_ambiguity_resolutions(spec, questions, {question.ambiguity_id: choice})
            assert resolved.reward.per_tx_cap == amount
            result = decide(resolved.model_dump(mode="json"), resolved.model_dump(mode="json"))
            assert result["gate_decision"] == "PASS"


def test_per_order_cap_and_campaign_total_are_separate_conditions() -> None:
    text = (
        "Giảm 10% tối đa 20k cho mỗi đơn từ 100k. "
        "Tổng tiền thưởng tối đa 60k cho mỗi khách."
    )
    spec = compile_deterministic_vi(text)
    assert all(q.pattern_code != "CONFLICT_REWARD_CAP" for q in detect_ambiguities(spec))


def test_text_patch_keeps_unmodeled_source_conditions() -> None:
    text = "Hoàn 12.000đ cho đơn từ 145.000đ tính theo tiền thực trả, ưu tiên 70 khách thanh toán sớm nhất."
    spec = compile_deterministic_vi(text)
    config = CampaignSpec.model_validate({
        "eligibility": {"min_amount": 90_000}, "reward": {"fixed_amount": 12_000},
    })

    result = generate_verified_dual_patch(spec, config, max_horizon=2)

    assert result.config_patch_verified_equivalent
    assert not result.promise_patch_verified_equivalent
    assert result.rewritten_promise_text_vi == text
    assert result.patched_promise_spec.unmodeled_clauses


def test_unmappable_config_and_impossible_split_return_actionable_errors(tmp_path: Path) -> None:
    compiler = VietnamesePromoCompiler(FailoverStructuredLLMClient([]))
    with TestClient(create_app(database_url=f"sqlite:///{tmp_path}/tools.db", compiler=compiler)) as client:
        for raw in ({}, {"id": "test", "rules": [{"conditions": [{"type": "itemSku"}]}]}):
            imported = client.post("/api/v1/adapters/import-config", json={"raw_json": raw})
            assert imported.status_code == 422
            assert "ánh xạ" in imported.json()["detail"]
        items = [
            {"item_id": category, "name_vi": category, "price_vnd": 100_000, "category": category}
            for category in ("MOVIE", "FNB", "BILL_ELECTRIC")
        ]
        split = client.post("/api/v1/shopper/split-optimize", json={
            "items": items,
            "voucher_specs": [CampaignSpec().model_dump(mode="json")],
        })
        assert split.status_code == 422
        assert "tối đa hai đơn" in split.json()["detail"]
