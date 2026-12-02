"""15 Golden Seed Scenarios (`P1.6`) — Classic E-Wallet Promotion Bugs & Exploits.

100% original, synthetic Vietnamese promotion campaigns crafted from first principles
to cover:
- S01..S03 (3 cases): Mathematically Equivalent pairs (`EQUIVALENT`, 0 counterexamples)
- S05..S08 (4 cases): Subtle Broken Promises (`BROKEN_PROMISE`: Customer cheated)
- S09..S13 (5 cases): Severe Promo Exploits (`PROMO_EXPLOIT`: Budget drain loopholes)
- S04, S14..S15 (3 cases): Bidirectional Mismatches (`BIDIRECTIONAL_MISMATCH`)
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    DiscrepancyRiskType,
    EligibilityRule,
    LinkedBankStatus,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TierBracket,
    TimeReferenceMode,
    TxCategory,
)


class GoldenSeedScenario(BaseModel):
    """Self-contained ground-truth scenario for Studio 1-click presets & Gate 1 tests."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    title_vi: str
    category_tag: str
    promise_text_vi: str
    config_summary_vi: str
    promise_spec: CampaignSpec
    config_spec: CampaignSpec
    expected_risk_type: DiscrepancyRiskType
    expected_min_tx_count: int | None = None
    ambiguity_question_hint_vi: str | None = None


def build_golden_seed_scenarios() -> list[GoldenSeedScenario]:
    """Return all 15 ground-truth e-wallet scenarios."""
    return [
        # =====================================================================
        # GROUP A: 3 EQUIVALENT PAIRS (0 FALSE POSITIVES)
        # =====================================================================
        GoldenSeedScenario(
            scenario_id="S01_EQ_FIRST_SUCCESS",
            title_vi="[Chuẩn khớp] Hoàn 20k đơn thanh toán đầu tiên từ 200k",
            category_tag="EQUIVALENT",
            promise_text_vi=(
                "Hoàn 20.000đ cho giao dịch thanh toán thành công đầu tiên của bạn đạt từ "
                "200.000đ (tính trên tiền thực trả chưa gồm phí giao hàng). Nếu đơn thành công "
                "đầu tiên dưới 200.000đ, ưu đãi kết thúc. Hoàn hủy đơn sẽ tính lại ưu đãi trên "
                "giá trị còn lại."
            ),
            config_summary_vi=(
                "Cấu hình khớp 1-1: chỉ xét đơn thanh toán thành công đầu tiên từ 200.000đ trở lên "
                "và tính lại ưu đãi trên giá trị đơn còn lại khi hoàn/trả hàng."
            ),
            promise_spec=CampaignSpec(
                campaign_id="S01_promise",
                campaign_name="Hoàn 20k đơn đầu",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=200_000,
                    threshold_op=ComparisonOp.GTE,
                    threshold_basis=AmountBasis.NET_EXCL_SHIPPING,
                ),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S01_config",
                campaign_name="Hoàn 20k đơn đầu",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=200_000,
                    threshold_op=ComparisonOp.GTE,
                    threshold_basis=AmountBasis.NET_EXCL_SHIPPING,
                ),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=20_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.EQUIVALENT,
        ),
        GoldenSeedScenario(
            scenario_id="S02_EQ_EQUIV_FORMULATION",
            title_vi="[Chuẩn khớp] Hoàn 5% tối đa 30k cho Siêu thị & Ẩm thực (1 lần/chiến dịch)",
            category_tag="EQUIVALENT",
            promise_text_vi=(
                "Hoàn 5% (làm tròn xuống đồng chẵn, tối đa 30.000đ) cho đơn đầu tiên đạt từ "
                "100.000đ tại Siêu thị hoặc Ẩm thực bằng Ví. Tối đa 1 lần toàn chương trình."
            ),
            config_summary_vi=(
                "Cách cấu hình khác nhau nhưng tương đương toán học: xét đơn đầu tiên đạt đủ điều kiện "
                "khớp hoàn toàn với mở cho mọi đơn đủ điều kiện kèm trần 1 lượt toàn chương trình "
                "(cùng tiêu thụ lượt ngay khi thanh toán, không hoàn lượt)."
            ),
            promise_spec=CampaignSpec(
                campaign_id="S02_promise",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_QUALIFYING,
                    min_amount=100_000,
                    allowed_categories=[TxCategory.SUPERMARKET, TxCategory.FNB],
                    allowed_payment_sources=[PaymentSource.MOMO_WALLET],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=500,
                    rounding_mode=RoundingMode.FLOOR,
                    per_tx_cap=30_000,
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_campaign=1),
            ),
            config_spec=CampaignSpec(
                campaign_id="S02_config",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.ALL_QUALIFYING,
                    min_amount=100_000,
                    allowed_categories=[TxCategory.SUPERMARKET, TxCategory.FNB],
                    allowed_payment_sources=[PaymentSource.MOMO_WALLET],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=500,
                    rounding_mode=RoundingMode.FLOOR,
                    per_tx_cap=30_000,
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    max_total_reward_per_user=30_000,
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.EQUIVALENT,
        ),
        GoldenSeedScenario(
            scenario_id="S03_EQ_TIERED_FLASH",
            title_vi="[Chuẩn khớp] Khung giờ vàng 12h-13h bậc thang 200k/500k",
            category_tag="EQUIVALENT",
            promise_text_vi=(
                "Khung giờ 12:00 - 13:00 mỗi ngày (tính theo thời điểm thanh toán thành công): "
                "đơn từ 200.000đ hoàn 15.000đ, đơn từ 500.000đ hoàn 45.000đ. Tối đa 1 lượt/ngày, "
                "2 lượt/chiến dịch."
            ),
            config_summary_vi="Cấu hình bậc thang khớp chính xác mốc giờ và trần lượt.",
            promise_spec=CampaignSpec(
                campaign_id="S03_promise",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    time_reference_mode=TimeReferenceMode.PAID_TIME,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                ),
                reward=RewardFormula(
                    reward_type=RewardType.TIERED,
                    tiers=[
                        TierBracket(min_amount=200_000, fixed_amount=15_000),
                        TierBracket(min_amount=500_000, fixed_amount=45_000),
                    ],
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_per_day=1, max_uses_campaign=2),
            ),
            config_spec=CampaignSpec(
                campaign_id="S03_config",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    time_reference_mode=TimeReferenceMode.PAID_TIME,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                ),
                reward=RewardFormula(
                    reward_type=RewardType.TIERED,
                    tiers=[
                        TierBracket(min_amount=200_000, fixed_amount=15_000),
                        TierBracket(min_amount=500_000, fixed_amount=45_000),
                    ],
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_per_day=1, max_uses_campaign=2),
            ),
            expected_risk_type=DiscrepancyRiskType.EQUIVALENT,
        ),
        # =====================================================================
        # Order sequencing and broken customer promises
        # =====================================================================
        GoldenSeedScenario(
            scenario_id="S04_BP_CANCELLED_BURNS_NEWBIE",
            title_vi="[Lệch hai chiều] Quà bạn mới 50k phụ thuộc thứ tự tạo và thanh toán",
            category_tag="BIDIRECTIONAL_MISMATCH",
            promise_text_vi=(
                "Tặng 50.000đ cho khách hàng mới ở giao dịch thanh toán thành công đầu tiên từ "
                "200.000đ."
            ),
            config_summary_vi=(
                "Cấu hình gán nhầm sang chỉ xét đơn khởi tạo đầu tiên (kể cả đơn hủy) thay vì đơn "
                "thanh toán thành công đầu tiên -> khách tạo đơn đầu bị hủy rồi đặt lại bị hụt thưởng; "
                "đơn đầu tạo trước nhưng trả sau có thể nhận thưởng sai khi đơn thanh toán sớm hơn dưới ngưỡng."
            ),
            promise_spec=CampaignSpec(
                campaign_id="S04_promise",
                eligibility=EligibilityRule(
                    require_new_user=True,
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=200_000,
                ),
                reward=RewardFormula(fixed_amount=50_000),
            ),
            config_spec=CampaignSpec(
                campaign_id="S04_config",
                eligibility=EligibilityRule(
                    require_new_user=True,
                    order_sequence_mode=OrderSequenceMode.FIRST_ATTEMPTED_TX,
                    min_amount=200_000,
                ),
                reward=RewardFormula(fixed_amount=50_000),
            ),
            expected_risk_type=DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH,
            expected_min_tx_count=2,
        ),
        GoldenSeedScenario(
            scenario_id="S05_BP_GT_VS_GTE_200K",
            title_vi="[Thất hứa] Thể lệ ghi 'từ 200.000đ' nhưng code kiểm tra '> 200.000đ'",
            category_tag="BROKEN_PROMISE",
            promise_text_vi=(
                "Hoàn ngay 25.000đ cho hóa đơn mua sắm có giá trị từ 200.000đ trở lên."
            ),
            config_summary_vi=(
                "Nhân viên cấu hình lớn hơn hẳn (>) thay vì từ mức ngưỡng trở lên (>=) "
                "-> khách mua đúng 200.000đ bị nhận 0đ!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S05_promise",
                eligibility=EligibilityRule(min_amount=200_000, threshold_op=ComparisonOp.GTE),
                reward=RewardFormula(fixed_amount=25_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S05_config",
                eligibility=EligibilityRule(min_amount=200_000, threshold_op=ComparisonOp.GT),
                reward=RewardFormula(fixed_amount=25_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.BROKEN_PROMISE,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S06_BP_GROSS_PROMISED_NET_CONFIGURED",
            title_vi="[Thất hứa] Hứa tính trên tổng giá trị hàng nhưng cấu hình trừ mã giảm shop",
            category_tag="BROKEN_PROMISE",
            promise_text_vi=(
                "Hoàn 30.000đ cho đơn hàng có tổng giá trị sản phẩm (trước khi trừ mã giảm giá "
                "của cửa hàng) đạt từ 300.000đ."
            ),
            config_summary_vi=(
                "Cấu hình xét ngưỡng theo tiền hàng thực trả sau mã giảm giá (chưa gồm phí giao hàng) "
                "thay vì tổng tiền hàng gốc."
            ),
            promise_spec=CampaignSpec(
                campaign_id="S06_promise",
                eligibility=EligibilityRule(min_amount=300_000, threshold_basis=AmountBasis.GROSS),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S06_config",
                eligibility=EligibilityRule(
                    min_amount=300_000, threshold_basis=AmountBasis.NET_EXCL_SHIPPING
                ),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.BROKEN_PROMISE,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S07_BP_END_DAY_OFF_BY_ONE",
            title_vi=("[Thất hứa] Chiến dịch 'đến hết ngày 5' bị tắt sớm lúc 00:00 đầu ngày 5"),
            category_tag="BROKEN_PROMISE",
            promise_text_vi=(
                "Chương trình áp dụng từ ngày mở chiến dịch đến hết 23:59 ngày thứ 5: hoàn 20.000đ "
                "cho đơn từ 150.000đ."
            ),
            config_summary_vi=(
                "Cấu hình tắt tùy chọn tính trọn ngày kết thúc (dừng lúc 00:00 đầu ngày thứ 5) "
                "khiến toàn bộ giao dịch trong ngày 5 bị rớt ưu đãi."
            ),
            promise_spec=CampaignSpec(
                campaign_id="S07_promise",
                eligibility=EligibilityRule(
                    min_amount=150_000, start_day=0, end_day=5, end_day_inclusive=True
                ),
                reward=RewardFormula(fixed_amount=20_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S07_config",
                eligibility=EligibilityRule(
                    min_amount=150_000, start_day=0, end_day=5, end_day_inclusive=False
                ),
                reward=RewardFormula(fixed_amount=20_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.BROKEN_PROMISE,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S08_BP_REJECT_INSTEAD_OF_CLIP_CAP",
            title_vi=(
                "[Thất hứa] Chạm trần tích lũy 50k bị từ chối trắng đơn 2 thay vì nhận phần dư"
            ),
            category_tag="BROKEN_PROMISE",
            promise_text_vi=(
                "Hoàn 30.000đ mỗi đơn từ 200.000đ, tối đa 3 đơn, tổng tiền hoàn tích lũy tối đa "
                "50.000đ/khách hàng (nếu phần thưởng vượt hạn mức còn lại sẽ hoàn đúng phần hạn "
                "mức còn dư)."
            ),
            config_summary_vi=(
                "Cấu hình chọn từ chối thưởng (0đ) khi vượt trần tổng thay vì chi phần hạn mức còn dư "
                "-> đơn 1 nhận 30.000đ, đơn 2 lẽ ra nhận nốt 20.000đ nhưng bị trả 0đ!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S08_promise",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=3,
                    max_total_reward_per_user=50_000,
                    monetary_cap_behavior=MonetaryCapBehavior.CLIP,
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S08_config",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=3,
                    max_total_reward_per_user=50_000,
                    monetary_cap_behavior=MonetaryCapBehavior.REJECT_IF_EXCEEDS,
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.BROKEN_PROMISE,
            expected_min_tx_count=2,
        ),
        # =====================================================================
        # GROUP C: 5 PROMO EXPLOITS (BUDGET DRAIN / SECURITY VULNERABILITIES)
        # =====================================================================
        GoldenSeedScenario(
            scenario_id="S09_EX_SIGNATURE_FIRST_ORDER_MISMATCH",
            title_vi=(
                "[Chữ ký Đề bài] Thể lệ khóa 'đơn đầu tiên', cấu hình mở cho 'đơn đầu đạt 200k'"
            ),
            category_tag="PROMO_EXPLOIT",
            promise_text_vi=(
                "Hoàn 20.000đ nếu đơn thanh toán thành công đầu tiên của bạn đạt 200.000đ. "
                "Nếu đơn đầu dưới ngưỡng, ưu đãi kết thúc."
            ),
            config_summary_vi=(
                "Nhân viên cấu hình mở cho đơn đầu tiên đạt đủ 200.000đ thay vì khóa đúng đơn thanh toán "
                "thành công đầu tiên -> Khách có đơn 1 dưới 200.000đ vẫn được hệ thống chi dư 20.000đ ở đơn 2!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S09_promise",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_SUCCESSFUL_TX,
                    min_amount=200_000,
                ),
                reward=RewardFormula(fixed_amount=20_000),
            ),
            config_spec=CampaignSpec(
                campaign_id="S09_config",
                eligibility=EligibilityRule(
                    order_sequence_mode=OrderSequenceMode.FIRST_QUALIFYING,
                    min_amount=200_000,
                ),
                reward=RewardFormula(fixed_amount=20_000),
            ),
            expected_risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
            expected_min_tx_count=2,
            ambiguity_question_hint_vi=(
                "Nếu đơn đầu là 150.000đ, đơn thứ hai 250.000đ có được hoàn 20.000đ không?"
            ),
        ),
        GoldenSeedScenario(
            scenario_id="S10_EX_PARTIAL_REFUND_LOOPHOLE",
            title_vi="[Lỗ hổng Rút ruột] Mua gộp 250k nhận hoàn 50k rồi trả lại 1 món hàng 150k",
            category_tag="PROMO_EXPLOIT",
            promise_text_vi=(
                "Hoàn 50.000đ cho đơn từ 200.000đ. Trường hợp khách hoàn/trả một phần hoặc toàn "
                "bộ đơn hàng làm giá trị đơn thực tế dưới 200.000đ, hệ thống thu hồi tiền hoàn."
            ),
            config_summary_vi=(
                "Cấu hình chỉ gắn thu hồi thưởng khi hoàn đơn toàn bộ, bỏ sót hoàn tiền một phần "
                "-> Kẻ trục lợi mua 250.000đ, hoàn lại 150.000đ vẫn bỏ túi 50.000đ!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S10_promise",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(fixed_amount=50_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S10_config",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(fixed_amount=50_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    clawback_policy=ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S11_EX_FORGOT_TELECOM_P2P_EXCLUSION",
            title_vi="[Lỗ hổng Rút tiền mặt] Quên chặn danh mục Nạp điện thoại / Chuyển tiền P2P",
            category_tag="PROMO_EXPLOIT",
            promise_text_vi=(
                "Hoàn 50.000đ cho giao dịch mua sắm TMĐT, Siêu thị, Ẩm thực, Vé xem "
                "phim từ 200.000đ. Không áp dụng Điện, Nước, Nạp viễn thông và Chuyển tiền."
            ),
            config_summary_vi=(
                "Cấu hình để mặc định tất cả danh mục -> Kẻ gian chuyển tiền P2P hoặc mua thẻ cào "
                "200k để rút không 50k tiền hoàn!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S11_promise",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    allowed_categories=[
                        TxCategory.ECOMMERCE,
                        TxCategory.SUPERMARKET,
                        TxCategory.FNB,
                        TxCategory.MOVIE,
                    ],
                ),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S11_config",
                eligibility=EligibilityRule(min_amount=200_000),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=50_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S12_EX_MISSING_PER_TX_CAP_ON_PERCENTAGE",
            title_vi=(
                "[Lỗ hổng Thủng trần] Thể lệ 'Hoàn 15% tối đa 40k', cấu hình quên nhập trần 40k"
            ),
            category_tag="PROMO_EXPLOIT",
            promise_text_vi=(
                "Hoàn 15% tối đa 40.000đ cho giao dịch thanh toán bằng Ví Trả Sau từ 200.000đ."
            ),
            config_summary_vi=(
                "Nhân viên nhập tỷ lệ hoàn 15% nhưng bỏ trống mức trần tối đa mỗi đơn "
                "-> một đơn 10.000.000đ được hoàn tới 1.500.000đ!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S12_promise",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE, rate_bps=1_500, per_tx_cap=40_000
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S12_config",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    allowed_payment_sources=[PaymentSource.POSTPAID_WALLET],
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE, rate_bps=1_500, per_tx_cap=None
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
            expected_min_tx_count=1,
        ),
        GoldenSeedScenario(
            scenario_id="S13_EX_MISSING_CAMPAIGN_CAP_MULTI_DAY",
            title_vi=(
                "[Lỗ hổng Bào nhiều ngày] Cài trần 1 lượt/ngày nhưng quên trần 1 lượt/chiến dịch"
            ),
            category_tag="PROMO_EXPLOIT",
            promise_text_vi=(
                "Mỗi khách hàng chỉ được hưởng ưu đãi hoàn 30.000đ duy nhất 01 lần trong suốt "
                "thời gian diễn ra chương trình (đơn từ 100.000đ)."
            ),
            config_summary_vi=(
                "Nhân viên đặt giới hạn 1 lượt/ngày nhưng mở tới 5 lượt toàn chương trình "
                "-> Sang ngày hôm sau khách lại nhận thêm 30.000đ nữa!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S13_promise",
                eligibility=EligibilityRule(min_amount=100_000),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_per_day=1, max_uses_campaign=1),
            ),
            config_spec=CampaignSpec(
                campaign_id="S13_config",
                eligibility=EligibilityRule(min_amount=100_000),
                reward=RewardFormula(fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(max_uses_per_day=1, max_uses_campaign=5),
            ),
            expected_risk_type=DiscrepancyRiskType.PROMO_EXPLOIT,
            expected_min_tx_count=2,
        ),
        # =====================================================================
        # GROUP D: 2 BIDIRECTIONAL MISMATCHES (BOTH HURTS USERS & LEAKS BUDGET!)
        # =====================================================================
        GoldenSeedScenario(
            scenario_id="S14_BI_FLASH_SALE_CREATED_VS_PAID_TIME",
            title_vi=("[Lệch 2 chiều] Lệch mốc 'Giờ đặt đơn' vs 'Giờ thanh toán' khung 12h-13h"),
            category_tag="BIDIRECTIONAL",
            promise_text_vi=(
                "Flash Sale 12:00 - 13:00 (tính theo thời điểm khách hàng tạo đơn hàng): hoàn "
                "30.000đ cho đơn từ 200.000đ."
            ),
            config_summary_vi=(
                "Cấu hình xét theo thời điểm hoàn tất thanh toán thay vì thời điểm tạo đơn: "
                "khách đặt 12:58 trả 13:02 bị mất thưởng (Thất hứa), nhưng khách đặt từ 11:50 "
                "đợi 12:01 bấm trả lại ăn thưởng sai thể lệ (Trục lợi)!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S14_promise",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    time_reference_mode=TimeReferenceMode.CREATED_TIME,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                ),
                reward=RewardFormula(fixed_amount=30_000),
            ),
            config_spec=CampaignSpec(
                campaign_id="S14_config",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    time_reference_mode=TimeReferenceMode.PAID_TIME,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                ),
                reward=RewardFormula(fixed_amount=30_000),
            ),
            expected_risk_type=DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH,
            expected_min_tx_count=1,
            ambiguity_question_hint_vi=(
                "Đơn tạo lúc 12:58 nhưng hoàn tất thanh toán lúc 13:02 có được tính hợp lệ không?"
            ),
        ),
        GoldenSeedScenario(
            scenario_id="S15_BI_BANK_LINK_AND_QUOTA_RESTORE",
            title_vi="[Lệch 2 chiều] Sai trạng thái liên kết NH lần đầu & hoàn lượt khi hoàn đơn",
            category_tag="BIDIRECTIONAL",
            promise_text_vi=(
                "Dành riêng khách lần đầu liên kết Ngân hàng: hoàn 40.000đ đơn từ 100.000đ (tối "
                "đa 1 lần; nếu đơn đầu bị hoàn tiền toàn bộ sẽ được khôi phục lượt cho đơn sau)."
            ),
            config_summary_vi=(
                "Cấu hình mở nhầm cho cả khách đã liên kết ngân hàng trước đó (lọt thưởng sai đối tượng), "
                "đồng thời khóa lượt ngay khi thanh toán không hoàn lượt làm khách hợp lệ bị hoàn đơn mất luôn lượt!"
            ),
            promise_spec=CampaignSpec(
                campaign_id="S15_promise",
                eligibility=EligibilityRule(
                    min_amount=100_000,
                    allowed_linked_bank_statuses=[LinkedBankStatus.LINKED_FIRST_TIME],
                ),
                reward=RewardFormula(fixed_amount=40_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                    quota_consumption_mode=QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK,
                ),
            ),
            config_spec=CampaignSpec(
                campaign_id="S15_config",
                eligibility=EligibilityRule(
                    min_amount=100_000,
                    allowed_linked_bank_statuses=[
                        LinkedBankStatus.LINKED_FIRST_TIME,
                        LinkedBankStatus.LINKED_EXISTING,
                    ],
                ),
                reward=RewardFormula(fixed_amount=40_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                    quota_consumption_mode=QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE,
                ),
            ),
            expected_risk_type=DiscrepancyRiskType.BIDIRECTIONAL_MISMATCH,
            expected_min_tx_count=1,
        ),
    ]
