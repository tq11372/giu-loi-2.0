"""Bidirectional Orphan Clause & Hidden Configuration Guard Checker (`P2.4`).

Detects two symmetric classes of specification drift (Radar #4):
1. `PROMISE_ORPHAN_IN_CONFIG`:
   - External/legal clauses present in T&C (`CoverageTier.UNMODELED`) requiring external
     system verification (fraud scoring, push audience, global budget counter).
   - Modeled constraints restricted in `promise_spec` that `config_spec` left completely
     open at default values.
2. `HIDDEN_GUARD_IN_CONFIG`:
   - Restrictions silently enforced in `config_spec` (`require_kyc`, `require_new_user`,
     `require_partner_whitelist`, `allow_stacking_other_promos=False`, narrowed categories
     or payment sources, tighter caps) that do NOT appear in `promise_spec`!
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schema.promo_ir import (
    ALL_CATEGORIES,
    ALL_PAYMENT_SOURCES,
    CampaignSpec,
    CoverageTier,
    LinkedBankStatus,
    UserSegment,
)


class OrphanFinding(BaseModel):
    """Single orphan clause or hidden guard discrepancy between Promise and Config."""

    model_config = ConfigDict(extra="forbid")

    direction: Literal["PROMISE_ORPHAN_IN_CONFIG", "HIDDEN_GUARD_IN_CONFIG"]
    field_path: str
    severity: Literal["WARNING", "HIGH"]
    message_vi: str
    action_recommendation_vi: str


def check_bidirectional_orphans(
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
) -> list[OrphanFinding]:
    """Audit both unmodeled/dropped Promise clauses and silent Config restrictions."""
    findings: list[OrphanFinding] = []

    # 1A. External unmodeled clauses from the 3-Color Coverage Map (Orange tier)
    for cl in promise_spec.clause_coverage:
        if cl.tier == CoverageTier.UNMODELED:
            findings.append(
                OrphanFinding(
                    direction="PROMISE_ORPHAN_IN_CONFIG",
                    field_path=f"clause_coverage.{cl.clause_id}",
                    severity="WARNING",
                    message_vi=f'Điều khoản ngoài cấu hình trong Thể lệ: "{cl.text}"',
                    action_recommendation_vi=(
                        cl.warning_note
                        or "Kiểm tra tích hợp ở dịch vụ ngoài (CRM / Fraud / Ngân sách tổng)."
                    ),
                )
            )

    p_el = promise_spec.eligibility
    c_el = config_spec.eligibility
    p_rw = promise_spec.reward
    c_rw = config_spec.reward
    p_cp = promise_spec.caps_and_lifecycle
    c_cp = config_spec.caps_and_lifecycle

    # 1B. Promise restricts something that Config left wide-open
    if p_el.require_new_user and not c_el.require_new_user:
        findings.append(
            OrphanFinding(
                direction="PROMISE_ORPHAN_IN_CONFIG",
                field_path="eligibility.require_new_user",
                severity="HIGH",
                message_vi="Thể lệ giới hạn cho Khách hàng mới nhưng Cấu hình chưa bật cờ `require_new_user`.",
                action_recommendation_vi="Bật `eligibility.require_new_user = True` trong cấu hình để tránh thất thoát ngân sách.",
            )
        )
    if set(p_el.allowed_categories) < set(c_el.allowed_categories):
        extra_cats = sorted(
            c.value for c in (set(c_el.allowed_categories) - set(p_el.allowed_categories))
        )
        findings.append(
            OrphanFinding(
                direction="PROMISE_ORPHAN_IN_CONFIG",
                field_path="eligibility.allowed_categories",
                severity="HIGH",
                message_vi=f"Thể lệ loại trừ nhưng Cấu hình vẫn đang mở cho danh mục: {', '.join(extra_cats)}.",
                action_recommendation_vi="Loại bỏ các danh mục bị cấm khỏi `eligibility.allowed_categories`.",
            )
        )
    if set(p_el.allowed_payment_sources) < set(c_el.allowed_payment_sources):
        extra_srcs = sorted(
            s.value for s in (set(c_el.allowed_payment_sources) - set(p_el.allowed_payment_sources))
        )
        findings.append(
            OrphanFinding(
                direction="PROMISE_ORPHAN_IN_CONFIG",
                field_path="eligibility.allowed_payment_sources",
                severity="HIGH",
                message_vi=f"Cấu hình đang mở dư nguồn tiền so với Thể lệ: {', '.join(extra_srcs)}.",
                action_recommendation_vi="Giới hạn lại `eligibility.allowed_payment_sources` khớp với Thể lệ.",
            )
        )
    if p_rw.per_tx_cap is not None and c_rw.per_tx_cap is None:
        findings.append(
            OrphanFinding(
                direction="PROMISE_ORPHAN_IN_CONFIG",
                field_path="reward.per_tx_cap",
                severity="HIGH",
                message_vi=(
                    f"Thể lệ giới hạn trần mỗi đơn {p_rw.per_tx_cap:,}đ nhưng Cấu hình đang bỏ trống `per_tx_cap`!"
                ),
                action_recommendation_vi=f"Đặt `reward.per_tx_cap = {p_rw.per_tx_cap}` ngay lập tức.",
            )
        )

    # 2. HIDDEN GUARDS IN CONFIG (Config silently blocks what Promise never disclosed!)
    if c_el.require_new_user and not p_el.require_new_user:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.require_new_user",
                severity="HIGH",
                message_vi="Cấu hình âm thầm chặn chỉ cho Khách hàng mới nhưng Thể lệ không hề công bố.",
                action_recommendation_vi="Bổ sung rõ 'Chỉ dành cho khách hàng mới' vào Thể lệ hoặc tắt cờ này trong Cấu hình.",
            )
        )
    if c_el.require_kyc and not p_el.require_kyc:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.require_kyc",
                severity="HIGH",
                message_vi="Cấu hình ngầm yêu cầu xác thực eKYC nhưng Thể lệ không thông báo cho khách.",
                action_recommendation_vi="Ghi rõ điều kiện đã xác thực eKYC vào Thể lệ khách đọc.",
            )
        )
    if c_el.require_partner_whitelist and not p_el.require_partner_whitelist:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.require_partner_whitelist",
                severity="HIGH",
                message_vi="Cấu hình giới hạn danh sách cửa hàng chỉ định nhưng Thể lệ không nêu.",
                action_recommendation_vi="Công bố danh sách đối tác áp dụng trong Thể lệ hoặc mở cờ whitelist.",
            )
        )
    if not c_el.allow_stacking_other_promos and p_el.allow_stacking_other_promos:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.allow_stacking_other_promos",
                severity="HIGH",
                message_vi="Cấu hình ngầm chặn cộng dồn ưu đãi khác mà Thể lệ không ghi điều khoản loại trừ này.",
                action_recommendation_vi="Thêm câu 'Không áp dụng đồng thời ưu đãi khác' vào Thể lệ hoặc bật `allow_stacking_other_promos`.",
            )
        )
    if set(c_el.allowed_categories) < set(p_el.allowed_categories) and set(
        p_el.allowed_categories
    ) == set(ALL_CATEGORIES):
        blocked_cats = sorted(
            c.value for c in (set(p_el.allowed_categories) - set(c_el.allowed_categories))
        )
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.allowed_categories",
                severity="HIGH",
                message_vi=f"Cấu hình âm thầm chặn các danh mục ({', '.join(blocked_cats)}) không được ghi trong Thể lệ.",
                action_recommendation_vi="Cập nhật danh sách ngành hàng loại trừ vào văn bản Thể lệ.",
            )
        )
    if set(c_el.allowed_payment_sources) < set(p_el.allowed_payment_sources) and set(
        p_el.allowed_payment_sources
    ) == set(ALL_PAYMENT_SOURCES):
        allowed_srcs = sorted(s.value for s in c_el.allowed_payment_sources)
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.allowed_payment_sources",
                severity="HIGH",
                message_vi=f"Cấu hình chỉ cho phép nguồn tiền ({', '.join(allowed_srcs)}) nhưng Thể lệ không ghi giới hạn nguồn tiền.",
                action_recommendation_vi="Nêu rõ nguồn tiền thanh toán bắt buộc trong Thể lệ.",
            )
        )
    if set(c_el.allowed_segments) < set(p_el.allowed_segments) and set(
        p_el.allowed_segments
    ) == set(UserSegment):
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.allowed_segments",
                severity="HIGH",
                message_vi="Cấu hình giới hạn phân khúc khách hàng hẹp hơn Thể lệ công bố.",
                action_recommendation_vi="Đồng bộ lại phân khúc khách hàng giữa Thể lệ và Cấu hình.",
            )
        )
    if set(c_el.allowed_linked_bank_statuses) < set(p_el.allowed_linked_bank_statuses) and set(
        p_el.allowed_linked_bank_statuses
    ) == set(LinkedBankStatus):
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="eligibility.allowed_linked_bank_statuses",
                severity="HIGH",
                message_vi="Cấu hình chặn trạng thái liên kết ngân hàng nhưng Thể lệ không nêu.",
                action_recommendation_vi="Bổ sung điều kiện liên kết ngân hàng vào Thể lệ.",
            )
        )
    if c_rw.per_tx_cap is not None and p_rw.per_tx_cap is None:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="reward.per_tx_cap",
                severity="HIGH",
                message_vi=f"Cấu hình ngầm áp trần {c_rw.per_tx_cap:,}đ/đơn mà Thể lệ không công bố mức trần này.",
                action_recommendation_vi=f"Ghi rõ 'tối đa {c_rw.per_tx_cap:,}đ/giao dịch' vào Thể lệ.",
            )
        )
    if c_cp.max_total_reward_per_user is not None and p_cp.max_total_reward_per_user is None:
        findings.append(
            OrphanFinding(
                direction="HIDDEN_GUARD_IN_CONFIG",
                field_path="caps_and_lifecycle.max_total_reward_per_user",
                severity="HIGH",
                message_vi=(
                    f"Cấu hình ngầm khóa tổng thưởng {c_cp.max_total_reward_per_user:,}đ/khách "
                    "nhưng Thể lệ không thông báo."
                ),
                action_recommendation_vi="Công bố trần tổng ưu đãi trên mỗi khách hàng vào Thể lệ.",
            )
        )

    return findings
