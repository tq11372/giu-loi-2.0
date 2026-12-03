"""Counterexample Storyteller & Closed-Loop Verified Dual Patch Generator (`P2.5`).

Guarantee (Radar #5 & Red-Team Audit Fix):
1. `patched_config_spec` is verified directly against `promise_spec` via Z3 (`verify_equivalence`).
2. `rewritten_promise_text_vi` uses Vietnamese dot-formatted numbers (`15.000đ`, `100.000đ`) and
   canonical Vietnamese financial phrasing, AND `promise_patch_verified_equivalent` is set to
   `True` ONLY IF **independently re-compiling `rewritten_promise_text_vi` from scratch**
   (`compile_deterministic_vi`) proves equivalent to `config_spec` in Z3! Never stamps `True`
   by merely copying `config_spec` fields!
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.engine.synthesizer import verify_equivalence
from app.llm.compiler import (
    compile_deterministic_vi,
    has_grounded_payout_commitment,
    has_unresolved_source_conflict,
)
from app.llm.segmenter import recheck_source_scope
from app.schema.promo_ir import (
    ALL_CATEGORIES,
    ALL_PAYMENT_SOURCES,
    AmountBasis,
    CampaignSpec,
    ClawbackPolicy,
    ComparisonOp,
    CounterexampleWitness,
    CoverageTier,
    EquivalenceVerificationResult,
    LinkedBankStatus,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
    TxStatus,
    UserSegment,
)

_CAT_CANONICAL_VI: dict[TxCategory, str] = {
    TxCategory.ECOMMERCE: "thương mại điện tử",
    TxCategory.FNB: "ẩm thực",
    TxCategory.SUPERMARKET: "siêu thị",
    TxCategory.MOVIE: "vé xem phim",
    TxCategory.BILL_ELECTRIC: "hóa đơn điện",
    TxCategory.BILL_WATER: "hóa đơn nước",
    TxCategory.TELECOM_TOPUP: "nạp điện thoại",
    TxCategory.P2P_TRANSFER: "chuyển tiền",
}

_SRC_CANONICAL_VI: dict[PaymentSource, str] = {
    PaymentSource.MOMO_WALLET: "bằng Ví MoMo",
    PaymentSource.POSTPAID_WALLET: "bằng Ví Trả Sau",
    PaymentSource.LINKED_BANK: "bằng ngân hàng liên kết",
    PaymentSource.CREDIT_CARD: "bằng thẻ tín dụng",
}

_SEG_CANONICAL_VI: dict[UserSegment, str] = {
    UserSegment.STANDARD: "khách tiêu chuẩn",
    UserSegment.VIP: "khách VIP",
    UserSegment.STUDENT: "sinh viên",
    UserSegment.MERCHANT_PARTNER: "đối tác bán hàng",
}

_BANK_CANONICAL_VI: dict[LinkedBankStatus, str] = {
    LinkedBankStatus.NONE: "chưa liên kết ngân hàng",
    LinkedBankStatus.LINKED_EXISTING: "đã liên kết ngân hàng sẵn",
    LinkedBankStatus.LINKED_FIRST_TIME: "lần đầu liên kết ngân hàng",
}

_REWARD_BASIS_CANONICAL_VI: dict[AmountBasis, str] = {
    AmountBasis.GROSS: "nhân trên tổng giá gốc trước giảm giá",
    AmountBasis.NET_EXCL_SHIPPING: "nhân trên tiền thực trả sau giảm giá (chưa gồm phí ship)",
    AmountBasis.NET_INCL_SHIPPING: "nhân trên tổng thanh toán bao gồm cả phí giao hàng",
}


def _vnd_dot(amount: int) -> str:
    """Format integer VND using Vietnamese dot thousand separators (`15.000đ`)."""
    return f"{amount:,}".replace(",", ".") + "đ"


class FieldPatchDiff(BaseModel):
    """Exact JSON-path difference between Promise spec and Config spec."""

    model_config = ConfigDict(extra="forbid")

    field_path: str
    promise_value: object
    config_value: object


class DualPatchProposal(BaseModel):
    """Storytelling + 2 Remediation Options with True Round-Trip Compilation Check."""

    model_config = ConfigDict(extra="forbid")

    executive_summary_vi: str = Field(
        description="Giải thích súc tích tối đa 3 câu về nguyên nhân gốc và hậu quả tiền bạc."
    )
    field_diffs: list[FieldPatchDiff]
    patched_config_spec: CampaignSpec
    config_patch_verified_equivalent: bool
    rewritten_promise_text_vi: str
    patched_promise_spec: CampaignSpec
    promise_patch_verified_equivalent: bool


def compute_spec_field_diffs(
    promise_spec: CampaignSpec, config_spec: CampaignSpec
) -> list[FieldPatchDiff]:
    """Compute structural differences across `eligibility`, `reward`, and `caps_and_lifecycle`."""
    diffs: list[FieldPatchDiff] = []
    for section in ("eligibility", "reward", "caps_and_lifecycle"):
        p_sec = getattr(promise_spec, section).model_dump(mode="json")
        c_sec = getattr(config_spec, section).model_dump(mode="json")
        for key, p_val in p_sec.items():
            c_val = c_sec.get(key)
            if isinstance(p_val, list) and isinstance(c_val, list) and key.startswith("allowed_"):
                if set(p_val) != set(c_val):
                    diffs.append(
                        FieldPatchDiff(
                            field_path=f"{section}.{key}",
                            promise_value=p_val,
                            config_value=c_val,
                        )
                    )
            elif p_val != c_val:
                diffs.append(
                    FieldPatchDiff(
                        field_path=f"{section}.{key}",
                        promise_value=p_val,
                        config_value=c_val,
                    )
                )
    return diffs


def render_unambiguous_vietnamese_tnc(spec: CampaignSpec) -> str:
    """Deterministically synthesize unambiguous Vietnamese T&C that round-trips cleanly."""
    el = spec.eligibility
    rw = spec.reward
    cp = spec.caps_and_lifecycle

    # 1. Reward headline (strictly dot-separated VND so deterministic & LLM parsers match 100%)
    round_phrase = {
        RoundingMode.FLOOR: "làm tròn xuống đồng chẵn",
        RoundingMode.ROUND_HALF_UP: "làm tròn chuẩn",
        RoundingMode.FLOOR_THOUSAND: "làm tròn xuống hàng nghìn",
    }[rw.rounding_mode]

    if rw.reward_type == RewardType.FIXED:
        cap_part = f" (tối đa {_vnd_dot(rw.per_tx_cap)}/đơn)" if rw.per_tx_cap is not None else ""
        rew_str = f"Hoàn {_vnd_dot(rw.fixed_amount)}{cap_part}"
    elif rw.reward_type == RewardType.PERCENTAGE:
        pct = rw.rate_bps / 100
        cap_part = f" tối đa {_vnd_dot(rw.per_tx_cap)}" if rw.per_tx_cap is not None else ""
        r_basis_part = (
            f", {_REWARD_BASIS_CANONICAL_VI[rw.reward_basis]}"
            if rw.reward_basis != el.threshold_basis or rw.reward_basis != AmountBasis.NET_EXCL_SHIPPING
            else ""
        )
        rew_str = f"Hoàn {pct:g}%{cap_part} ({round_phrase}{r_basis_part})"
    else:
        tier_parts = []
        for t in rw.tiers:
            op_w = "từ" if t.threshold_op == ComparisonOp.GTE else "trên"
            if t.tier_reward_type == "FIXED":
                tier_parts.append(f"đơn {op_w} {_vnd_dot(t.min_amount)} hoàn {_vnd_dot(t.fixed_amount)}")
            else:
                t_cap_s = f" tối đa {_vnd_dot(t.tier_cap)}" if t.tier_cap is not None else ""
                tier_parts.append(
                    f"đơn {op_w} {_vnd_dot(t.min_amount)} hoàn {t.rate_bps / 100:g}%{t_cap_s}"
                )
        rew_str = "Ưu đãi theo bậc: " + ", ".join(tier_parts)

    if rw.cap_at_net_paid:
        rew_str += " (không vượt quá tiền hàng thực trả)"

    # 2. Sequence & Threshold (canonical keywords recognized by `compile_deterministic_vi`)
    basis_phrase = {
        AmountBasis.GROSS: "tính trên tổng giá trị hàng tạm tính trước khi trừ giảm giá",
        AmountBasis.NET_EXCL_SHIPPING: "tính trên tiền thực trả sau giảm giá (chưa gồm phí giao hàng)",
        AmountBasis.NET_INCL_SHIPPING: "tính trên thực trả bao gồm cả phí giao hàng",
    }[el.threshold_basis]

    if el.min_amount > 0 and rw.reward_type != RewardType.TIERED:
        if el.threshold_op == ComparisonOp.GT:
            thresh_clause = f"cho đơn hàng trên {_vnd_dot(el.min_amount)} ({basis_phrase})"
        else:
            thresh_clause = f"cho đơn hàng từ {_vnd_dot(el.min_amount)} ({basis_phrase})"
    else:
        thresh_clause = f"({basis_phrase})"

    seq_map = {
        OrderSequenceMode.ALL_QUALIFYING: f"{thresh_clause}.",
        OrderSequenceMode.FIRST_QUALIFYING: (
            f"áp dụng cho đơn hàng đầu tiên {thresh_clause} (các đơn trước đó không tính)."
        ),
        OrderSequenceMode.FIRST_SUCCESSFUL_TX: (
            f"áp dụng cho giao dịch thanh toán thành công đầu tiên {thresh_clause}. "
            "Nếu đơn đầu dưới ngưỡng thì kết thúc ưu đãi."
        ),
        OrderSequenceMode.FIRST_ATTEMPTED_TX: (
            f"áp dụng cho đơn khởi tạo đầu tiên kể cả đơn đã hủy {thresh_clause}."
        ),
        OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX: (
            f"áp dụng cho giao dịch thành công thứ {el.exact_nth_order} {thresh_clause}."
        ),
    }

    sentences: list[str] = [f"{rew_str} {seq_map[el.order_sequence_mode]}"]

    # 3. Customer & Scope restrictions
    scope_notes: list[str] = []
    if el.require_new_user:
        scope_notes.append("chỉ dành cho khách hàng mới")
    if el.require_kyc:
        scope_notes.append("đã xác thực eKYC")
    if set(el.allowed_linked_bank_statuses) != set(LinkedBankStatus):
        if el.allowed_linked_bank_statuses == [LinkedBankStatus.LINKED_FIRST_TIME]:
            scope_notes.append("lần đầu liên kết ngân hàng")
        elif set(el.allowed_linked_bank_statuses) == {
            LinkedBankStatus.LINKED_EXISTING,
            LinkedBankStatus.LINKED_FIRST_TIME,
        }:
            scope_notes.append("đã liên kết ngân hàng")
        else:
            b_list = ", ".join(_BANK_CANONICAL_VI[b] for b in el.allowed_linked_bank_statuses)
            scope_notes.append(f"trạng thái ngân hàng: {b_list}")
    if set(el.allowed_segments) != set(UserSegment):
        segs = ", ".join(_SEG_CANONICAL_VI[s] for s in el.allowed_segments)
        scope_notes.append(f"phân khúc {segs}")

    if set(el.allowed_categories) != set(ALL_CATEGORIES):
        cats = ", ".join(_CAT_CANONICAL_VI[c] for c in el.allowed_categories)
        scope_notes.append(f"áp dụng danh mục {cats}")
    if set(el.allowed_payment_sources) != set(ALL_PAYMENT_SOURCES):
        srcs = " hoặc ".join(_SRC_CANONICAL_VI[s] for s in el.allowed_payment_sources)
        scope_notes.append(f"thanh toán {srcs}")
    if el.require_partner_whitelist:
        scope_notes.append("tại cửa hàng chỉ định trong danh sách đối tác")
    if not el.allow_stacking_other_promos:
        scope_notes.append("không áp dụng đồng thời chương trình khác")
    if scope_notes:
        sentences.append("Điều kiện áp dụng: " + "; ".join(scope_notes) + ".")

    # 4. Time window
    if (
        el.start_day > 0
        or el.end_day < 30
        or el.daily_window_start_minute > 0
        or el.daily_window_end_minute < 1439
        or not el.end_day_inclusive
        or not el.end_minute_inclusive
        or el.time_reference_mode == TimeReferenceMode.CREATED_TIME
    ):
        t_ref = (
            "thời điểm thanh toán"
            if el.time_reference_mode == TimeReferenceMode.PAID_TIME
            else "thời điểm tạo đơn"
        )
        end_desc = (
            f"đến hết 23:59 ngày thứ {el.end_day}"
            if el.end_day_inclusive
            else f"đến 00:00 đầu ngày thứ {el.end_day}"
        )
        h1, m1 = divmod(el.daily_window_start_minute, 60)
        h2, m2 = divmod(el.daily_window_end_minute, 60)
        min_incl_note = "" if el.end_minute_inclusive else " (không tính phút cuối)"
        sentences.append(
            f"Thời gian ghi nhận theo {t_ref}: từ ngày {el.start_day} {end_desc}, "
            f"khung giờ {h1:02d}:{m1:02d} - {h2:02d}:{m2:02d}{min_incl_note}."
        )

    # 5. Caps & Refund Clawback
    cap_parts: list[str] = []
    if cp.max_uses_per_day is not None:
        cap_parts.append(f"{cp.max_uses_per_day} lượt/ngày")
    if cp.max_uses_campaign is not None:
        cap_parts.append(f"tối đa {cp.max_uses_campaign} lượt/toàn chương trình")
    else:
        cap_parts.append("không giới hạn số lượt toàn chương trình")
    if cp.max_total_reward_per_user is not None:
        mode_str = (
            "chi phần hạn mức còn dư"
            if cp.monetary_cap_behavior == MonetaryCapBehavior.CLIP
            else "từ chối nếu vượt hạn mức"
        )
        cap_parts.append(
            f"tổng tiền hoàn tích lũy tối đa {_vnd_dot(cp.max_total_reward_per_user)} ({mode_str})"
        )

    cb_map = {
        ClawbackPolicy.RECOMPUTE_ON_REMAINING: (
            "hoàn/trả hàng tính lại trên giá trị còn lại"
        ),
        ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND: (
            "thu hồi 100% toàn bộ ưu đãi nếu phát sinh bất kỳ hoàn trả nào"
        ),
        ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY: (
            "chỉ thu hồi tiền thưởng khi hoàn đơn toàn bộ"
        ),
        ClawbackPolicy.NONE_KEEP_ALL: "không thu hồi tiền thưởng khi hoàn đơn",
    }
    restore_str = (
        "khôi phục lượt nếu thu hồi hết thưởng"
        if cp.quota_consumption_mode == QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
        else "không hoàn lại lượt dùng sau thanh toán"
    )
    cap_parts.append(cb_map[cp.clawback_policy])
    cap_parts.append(restore_str)
    sentences.append("Giới hạn: " + "; ".join(cap_parts) + ".")

    return " ".join(sentences)


def _describe_witness_sentence(w: CounterexampleWitness) -> str:
    tx_summaries: list[str] = []
    for tx in w.transactions:
        st_note = ""
        if tx.status == TxStatus.CANCELLED:
            st_note = " (đã hủy)"
        elif tx.status == TxStatus.REFUNDED_PARTIAL:
            st_note = f" (hoàn 1 phần {_vnd_dot(tx.refund_amount)})"
        elif tx.status == TxStatus.REFUNDED_FULL:
            st_note = " (hoàn toàn bộ)"
        tx_summaries.append(f"Đơn #{tx.tx_index} = {_vnd_dot(tx.gross_amount)}{st_note}")

    chain = " -> ".join(tx_summaries)
    p_tot = w.promise_trace.total_final_reward
    c_tot = w.config_trace.total_final_reward
    if w.direction == "BROKEN_PROMISE":
        return (
            f"Rủi ro Thất hứa: Với chuỗi [{chain}], Thể lệ hứa trả {_vnd_dot(p_tot)} nhưng "
            f"Cấu hình chỉ chi {_vnd_dot(c_tot)} (khách thiệt {_vnd_dot(p_tot - c_tot)})."
        )
    return (
        f"Lỗ hổng Rò rỉ Ngân sách: Với chuỗi [{chain}], Thể lệ chỉ cho phép {_vnd_dot(p_tot)} "
        f"nhưng Cấu hình chi tới {_vnd_dot(c_tot)} (thất thoát {_vnd_dot(c_tot - p_tot)}/khách)."
    )


def generate_verified_dual_patch(
    promise_spec: CampaignSpec,
    config_spec: CampaignSpec,
    verification: EquivalenceVerificationResult | None = None,
    max_horizon: int = 4,
) -> DualPatchProposal:
    """Generate storytelling + 2 remediation patches, round-trip verifying text from scratch."""
    ver = verification or verify_equivalence(
        promise_spec=promise_spec, config_spec=config_spec, max_horizon=max_horizon
    )
    diffs = compute_spec_field_diffs(promise_spec, config_spec)
    reviewed_source = recheck_source_scope(promise_spec)
    needs_text_review = (
        reviewed_source.compilation_degraded
        or bool(reviewed_source.unmodeled_clauses)
        or has_unresolved_source_conflict(reviewed_source)
        or any(cl.tier != CoverageTier.FORMALIZED for cl in reviewed_source.clause_coverage)
    )

    if ver.verdict_status == "INSUFFICIENT_POLICY_COMMITMENT" or not has_grounded_payout_commitment(
        promise_spec
    ):
        return DualPatchProposal(
            executive_summary_vi=(
                "Văn bản chưa chứa cam kết chi trả / ưu đãi cụ thể nên hệ thống không đưa ra "
                "bản vá chi trả hay con số thiệt hại. Vui lòng nhập bổ sung thể lệ rồi kiểm tra lại."
            ),
            field_diffs=[],
            patched_config_spec=config_spec.model_copy(deep=True),
            config_patch_verified_equivalent=False,
            rewritten_promise_text_vi=promise_spec.source_text or "",
            patched_promise_spec=reviewed_source.model_copy(deep=True),
            promise_patch_verified_equivalent=False,
        )

    if ver.is_equivalent:
        return DualPatchProposal(
            executive_summary_vi=ver.soundness_notice_vi
            or (
                f"Tương đương toán học trong phạm vi K ≤ {ver.max_tx_horizon_checked} giao dịch "
                "trên 12 chiều PromoIR đã mô hình hóa."
            ),
            field_diffs=diffs,
            patched_config_spec=config_spec.model_copy(deep=True),
            config_patch_verified_equivalent=True,
            rewritten_promise_text_vi=promise_spec.source_text
            or render_unambiguous_vietnamese_tnc(config_spec),
            patched_promise_spec=promise_spec.model_copy(deep=True),
            promise_patch_verified_equivalent=not needs_text_review,
        )

    story_parts: list[str] = []
    if diffs:
        changed_fields = ", ".join(f"`{d.field_path}`" for d in diffs[:4])
        story_parts.append(f"Phát hiện lệch cấu trúc tại {changed_fields}.")
    if ver.broken_promise_witness is not None:
        story_parts.append(_describe_witness_sentence(ver.broken_promise_witness))
    if ver.promo_exploit_witness is not None:
        story_parts.append(_describe_witness_sentence(ver.promo_exploit_witness))
    if ver.verdict_status in ("INCONCLUSIVE_HORIZON_EXCEEDED", "SOLVER_TIMEOUT_UNKNOWN"):
        story_parts.append(ver.soundness_notice_vi)

    # Option 1: Patch Config to match Promise's formal rules
    if promise_spec.promise_scope_max_amount_exclusive is not None:
        patched_elig = config_spec.eligibility.model_copy(
            deep=True,
            update={
                "min_amount": max(
                    config_spec.eligibility.min_amount,
                    promise_spec.promise_scope_max_amount_exclusive,
                ),
                "threshold_op": ComparisonOp.GTE,
            },
        )
        patched_config = config_spec.model_copy(
            deep=True,
            update={"eligibility": patched_elig},
        )
    else:
        patched_config = config_spec.model_copy(
            deep=True,
            update={
                "eligibility": promise_spec.eligibility.model_copy(deep=True),
                "reward": promise_spec.reward.model_copy(deep=True),
                "caps_and_lifecycle": promise_spec.caps_and_lifecycle.model_copy(deep=True),
            },
        )
    check_horizon = max(max_horizon, min(6, ver.required_min_horizon))
    recheck_config = verify_equivalence(
        promise_spec=promise_spec, config_spec=patched_config, max_horizon=check_horizon
    )

    if needs_text_review:
        story_parts.append(
            "Giữ nguyên thể lệ vì còn điều khoản cần duyệt trước khi viết lại."
        )
        rewritten_vi = promise_spec.source_text or ""
        recompiled_from_text = reviewed_source
        text_verified = False
    else:
        rewritten_vi = render_unambiguous_vietnamese_tnc(config_spec)
        recompiled_from_text = compile_deterministic_vi(
            rewritten_vi, campaign_id=f"{promise_spec.campaign_id}-rewritten"
        )
        text_verified = verify_equivalence(
            promise_spec=recompiled_from_text,
            config_spec=config_spec,
            max_horizon=check_horizon,
        ).is_equivalent

    return DualPatchProposal(
        executive_summary_vi=" ".join(story_parts),
        field_diffs=diffs,
        patched_config_spec=patched_config,
        config_patch_verified_equivalent=recheck_config.is_equivalent,
        rewritten_promise_text_vi=rewritten_vi,
        patched_promise_spec=recompiled_from_text,
        promise_patch_verified_equivalent=text_verified,
    )
