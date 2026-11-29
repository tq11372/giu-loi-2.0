"""Deterministic Round-Trip `PromoIR -> Plain Vietnamese` Back-Translator (`P7.1`).

Closes the Neuro-Symbolic translation boundary ("Achilles heel") by deterministically
paraphrasing any `CampaignSpec` back into crisp, unambiguous, plain Vietnamese bullet
points and generating a dimension-by-dimension semantic diff between Promise and Config
so non-technical Marketing, Legal, and Ops staff can spot any LLM misinterpretation or
configuration drift in 2 seconds without reading JSON.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.schema.promo_ir import (
    ALL_CATEGORIES,
    ALL_PAYMENT_SOURCES,
    AmountBasis,
    CampaignSpec,
    ClawbackPolicy,
    ComparisonOp,
    LinkedBankStatus,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
    UserSegment,
)

_CATEGORY_VI: dict[TxCategory, str] = {
    TxCategory.ECOMMERCE: "Mua sắm TMĐT",
    TxCategory.FNB: "Ăn uống (F&B)",
    TxCategory.SUPERMARKET: "Siêu thị",
    TxCategory.MOVIE: "Vé xem phim",
    TxCategory.BILL_ELECTRIC: "Hóa đơn Điện",
    TxCategory.BILL_WATER: "Hóa đơn Nước",
    TxCategory.TELECOM_TOPUP: "Nạp điện thoại",
    TxCategory.P2P_TRANSFER: "Chuyển tiền P2P",
}

_SOURCE_VI: dict[PaymentSource, str] = {
    PaymentSource.MOMO_WALLET: "Ví MoMo",
    PaymentSource.POSTPAID_WALLET: "Ví Trả Sau",
    PaymentSource.LINKED_BANK: "Ngân hàng liên kết",
    PaymentSource.CREDIT_CARD: "Thẻ tín dụng quốc tế",
}

_SEGMENT_VI: dict[UserSegment, str] = {
    UserSegment.STANDARD: "Tiêu chuẩn",
    UserSegment.VIP: "Khách VIP",
    UserSegment.STUDENT: "Sinh viên",
    UserSegment.MERCHANT_PARTNER: "Đối tác bán hàng",
}

_BANK_VI: dict[LinkedBankStatus, str] = {
    LinkedBankStatus.NONE: "Chưa liên kết NH",
    LinkedBankStatus.LINKED_EXISTING: "Đã liên kết NH sẵn",
    LinkedBankStatus.LINKED_FIRST_TIME: "Vừa liên kết NH lần đầu",
}

_BASIS_VI: dict[AmountBasis, str] = {
    AmountBasis.GROSS: "Tổng tiền hàng gốc (GROSS, trước khi trừ mã giảm phụ)",
    AmountBasis.NET_EXCL_SHIPPING: "Tiền thực trả sau trừ mã giảm phụ, KHÔNG gồm phí ship (NET)",
    AmountBasis.NET_INCL_SHIPPING: "Tổng thanh toán đã trừ mã giảm phụ, CÓ gồm phí ship",
}


def _fmt_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"


def _fmt_hhmm(minute_of_day: int) -> str:
    h = minute_of_day // 60
    m = minute_of_day % 60
    return f"{h:02d}:{m:02d}"


class PlainViBullet(BaseModel):
    """Single human-readable Vietnamese rule bullet rendered from `PromoIR`."""

    model_config = ConfigDict(extra="forbid")

    dimension_id: str
    dimension_title_vi: str
    plain_vi: str
    has_strict_trap: bool = False


class PlainViSemanticDiffItem(BaseModel):
    """Dimension-level plain-Vietnamese contrast between Promise and Config."""

    model_config = ConfigDict(extra="forbid")

    dimension_id: str
    dimension_title_vi: str
    promise_plain_vi: str
    config_plain_vi: str


class RoundTripBackTranslation(BaseModel):
    """Full plain-Vietnamese back-translation of Promise, Config, and their Semantic Diff."""

    model_config = ConfigDict(extra="forbid")

    promise_bullets: list[PlainViBullet]
    config_bullets: list[PlainViBullet]
    semantic_diffs: list[PlainViSemanticDiffItem]


def render_plain_vi_bullets(spec: CampaignSpec) -> list[PlainViBullet]:
    """Deterministically translate all 12 `PromoIR` dimensions into plain Vietnamese."""
    el = spec.eligibility
    rw = spec.reward
    cp = spec.caps_and_lifecycle
    bullets: list[PlainViBullet] = []

    # 1. Customer Profile
    cust_parts: list[str] = []
    cust_parts.append("Chỉ khách hàng MỚI" if el.require_new_user else "Mọi khách hàng (mới & cũ)")
    if el.require_kyc:
        cust_parts.append("bắt buộc đã xác thực eKYC")
    if set(el.allowed_linked_bank_statuses) != set(LinkedBankStatus):
        cust_parts.append(
            "trạng thái NH: " + ", ".join(_BANK_VI[b] for b in el.allowed_linked_bank_statuses)
        )
    if set(el.allowed_segments) != set(UserSegment):
        cust_parts.append(
            "phân khúc: " + ", ".join(_SEGMENT_VI[s] for s in el.allowed_segments)
        )
    bullets.append(
        PlainViBullet(
            dimension_id="customer",
            dimension_title_vi="Đối tượng khách hàng",
            plain_vi="; ".join(cust_parts) + ".",
            has_strict_trap=el.require_new_user or el.require_kyc,
        )
    )

    # 2. Order Sequence Mode
    seq_map: dict[OrderSequenceMode, tuple[str, bool]] = {
        OrderSequenceMode.ALL_QUALIFYING: (
            "Áp dụng cho mọi đơn đủ điều kiện (còn trong hạn mức lượt dùng).",
            False,
        ),
        OrderSequenceMode.FIRST_QUALIFYING: (
            "Tính cho đơn ĐỦ ĐIỀU KIỆN đầu tiên (các đơn nhỏ/khác danh mục trước đó KHÔNG làm mất lượt).",
            False,
        ),
        OrderSequenceMode.FIRST_SUCCESSFUL_TX: (
            "Chỉ xét duy nhất ĐƠN THANH TOÁN THÀNH CÔNG ĐẦU TIÊN — nếu đơn đầu dưới ngưỡng hoặc sai nguồn tiền, khách MẤT LUÔN ưu đãi ở các đơn sau!",
            True,
        ),
        OrderSequenceMode.FIRST_ATTEMPTED_TX: (
            "Chỉ xét ĐƠN ĐẶT ĐẦU TIÊN (kể cả đơn BỊ HỦY) — nếu khách hủy đơn đầu để đặt lại là MẤT LUÔN ưu đãi!",
            True,
        ),
        OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX: (
            f"Chỉ áp dụng đúng ở đơn thanh toán thành công thứ #{el.exact_nth_order}.",
            True,
        ),
    }
    seq_txt, seq_trap = seq_map[el.order_sequence_mode]
    bullets.append(
        PlainViBullet(
            dimension_id="sequence",
            dimension_title_vi="Cách đếm thứ tự đơn",
            plain_vi=seq_txt,
            has_strict_trap=seq_trap,
        )
    )

    # 3. Minimum Threshold & Amount Basis
    op_vi = "từ" if el.threshold_op == ComparisonOp.GTE else "lớn hơn hẳn (>)"
    if el.min_amount > 0:
        thresh_vi = (
            f"Đơn {op_vi} {_fmt_vnd(el.min_amount)}, xét trên {_BASIS_VI[el.threshold_basis]}."
        )
    else:
        thresh_vi = f"Không yêu cầu giá trị đơn tối thiểu (cơ sở tiền: {_BASIS_VI[el.threshold_basis]})."
    bullets.append(
        PlainViBullet(
            dimension_id="threshold",
            dimension_title_vi="Ngưỡng tiền & Cơ sở tính",
            plain_vi=thresh_vi,
            has_strict_trap=(
                el.threshold_op == ComparisonOp.GT
                or el.threshold_basis == AmountBasis.NET_EXCL_SHIPPING
            ),
        )
    )

    # 4. Payment Sources & Categories & Stacking
    if set(el.allowed_payment_sources) == set(ALL_PAYMENT_SOURCES):
        src_vi = "Mọi nguồn tiền"
    else:
        allowed_src = ", ".join(_SOURCE_VI[s] for s in el.allowed_payment_sources)
        blocked_src = [
            _SOURCE_VI[s] for s in ALL_PAYMENT_SOURCES if s not in el.allowed_payment_sources
        ]
        src_vi = f"Chỉ nhận: {allowed_src} (Chặn: {', '.join(blocked_src)})"

    if set(el.allowed_categories) == set(ALL_CATEGORIES):
        cat_vi = "Mọi danh mục dịch vụ (kể cả Nạp ĐT & Chuyển tiền P2P)"
    else:
        blocked_cats = [
            _CATEGORY_VI[c] for c in ALL_CATEGORIES if c not in el.allowed_categories
        ]
        allowed_cats = [_CATEGORY_VI[c] for c in el.allowed_categories]
        if len(blocked_cats) <= 3:
            cat_vi = f"Loại trừ danh mục: {', '.join(blocked_cats)}"
        else:
            cat_vi = f"Chỉ áp dụng danh mục: {', '.join(allowed_cats)}"

    stack_vi = (
        "Cho phép dùng kèm mã giảm khác"
        if el.allow_stacking_other_promos
        else "KHÔNG áp dụng đồng thời ưu đãi khác"
    )
    partner_vi = " · Chỉ đối tác chỉ định" if el.require_partner_whitelist else ""
    bullets.append(
        PlainViBullet(
            dimension_id="scope",
            dimension_title_vi="Nguồn tiền, Danh mục & Gộp mã",
            plain_vi=f"{src_vi} · {cat_vi} · {stack_vi}{partner_vi}.",
            has_strict_trap=(not el.allow_stacking_other_promos or el.require_partner_whitelist),
        )
    )

    # 5. Time Window & Timestamp Reference
    t_ref_vi = (
        "thời điểm HOÀN TẤT THANH TOÁN (PAID_TIME)"
        if el.time_reference_mode == TimeReferenceMode.PAID_TIME
        else "thời điểm TẠO ĐƠN (CREATED_TIME)"
    )
    end_day_mode = "đến hết 23:59" if el.end_day_inclusive else "kết thúc lúc 00:00 đầu"
    end_min_mode = "tính cả phút cuối" if el.end_minute_inclusive else "không tính phút cuối"
    bullets.append(
        PlainViBullet(
            dimension_id="time_window",
            dimension_title_vi="Khung thời gian hiệu lực",
            plain_vi=(
                f"Từ ngày {el.start_day} {end_day_mode} ngày {el.end_day}, "
                f"khung giờ {_fmt_hhmm(el.daily_window_start_minute)}–"
                f"{_fmt_hhmm(el.daily_window_end_minute)} ({end_min_mode}), chốt theo {t_ref_vi}."
            ),
            has_strict_trap=(not el.end_day_inclusive or not el.end_minute_inclusive),
        )
    )

    # 6. Reward Formula
    round_vi: dict[RoundingMode, str] = {
        RoundingMode.FLOOR: "làm tròn xuống VNĐ",
        RoundingMode.ROUND_HALF_UP: "làm tròn chuẩn 0.5 lên",
        RoundingMode.FLOOR_THOUSAND: "làm tròn xuống chẵn nghìn đồng",
    }
    cap_tx_vi = (
        f", trần tối đa {_fmt_vnd(rw.per_tx_cap)}/đơn"
        if rw.per_tx_cap is not None
        else " (KHÔNG giới hạn trần/đơn)"
    )
    if rw.reward_type == RewardType.FIXED:
        rw_vi = f"Hoàn cố định {_fmt_vnd(rw.fixed_amount)} mỗi đơn đạt chuẩn{cap_tx_vi}."
    elif rw.reward_type == RewardType.PERCENTAGE:
        pct = rw.rate_bps / 100.0
        pct_str = f"{int(pct)}%" if pct.is_integer() else f"{pct:.2f}%"
        rw_vi = (
            f"Hoàn {pct_str} tính trên {_BASIS_VI[rw.reward_basis]} "
            f"({round_vi[rw.rounding_mode]}){cap_tx_vi}."
        )
    else:
        tier_parts: list[str] = []
        for t in rw.tiers:
            t_op = ">=" if t.threshold_op == ComparisonOp.GTE else ">"
            if t.tier_reward_type == "FIXED":
                tier_parts.append(f"đơn {t_op} {_fmt_vnd(t.min_amount)} → {_fmt_vnd(t.fixed_amount)}")
            else:
                t_pct = t.rate_bps / 100.0
                t_cap = f" (trần {_fmt_vnd(t.tier_cap)})" if t.tier_cap is not None else ""
                tier_parts.append(f"đơn {t_op} {_fmt_vnd(t.min_amount)} → {t_pct:g}%{t_cap}")
        rw_vi = f"Thưởng lũy tiến theo bậc ({'; '.join(tier_parts)}){cap_tx_vi}."
    bullets.append(
        PlainViBullet(
            dimension_id="reward",
            dimension_title_vi="Công thức tính thưởng",
            plain_vi=rw_vi,
            has_strict_trap=(rw.reward_type == RewardType.PERCENTAGE and rw.per_tx_cap is None),
        )
    )

    # 7. Caps & Refund Clawback Lifecycle
    day_cap_vi = (
        f"{cp.max_uses_per_day} lượt/ngày" if cp.max_uses_per_day is not None else "không trần lượt/ngày"
    )
    camp_cap_vi = (
        f"{cp.max_uses_campaign} lượt/chiến dịch"
        if cp.max_uses_campaign is not None
        else "không trần lượt/chiến dịch"
    )
    money_cap_vi = (
        f"tối đa {_fmt_vnd(cp.max_total_reward_per_user)}/khách "
        f"({'cắt phần vượt CLIP' if cp.monetary_cap_behavior == MonetaryCapBehavior.CLIP else 'từ chối cả đơn REJECT'})"
        if cp.max_total_reward_per_user is not None
        else "không trần tổng tiền/khách"
    )
    claw_map: dict[ClawbackPolicy, str] = {
        ClawbackPolicy.NONE_KEEP_ALL: "KHÔNG thu hồi tiền thưởng kể cả khi hoàn đơn (rủi ro trục lợi cao!)",
        ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY: "Chỉ thu hồi khi hoàn TOÀN BỘ đơn; hoàn 1 phần vẫn giữ nguyên 100% thưởng!",
        ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND: "Thu hồi 100% tiền thưởng nếu phát sinh bất kỳ hoàn tiền toàn bộ hay một phần",
        ClawbackPolicy.RECOMPUTE_ON_REMAINING: "Khi hoàn 1 phần đơn: tính lại ngưỡng & tiền thưởng trên giá trị hàng còn giữ lại",
    }
    quota_vi = (
        "có khôi phục lượt nếu thu hồi 100% thưởng"
        if cp.quota_consumption_mode == QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK
        else "KHÔNG khôi phục lượt dùng dù đơn sau đó hoàn tiền"
    )
    bullets.append(
        PlainViBullet(
            dimension_id="lifecycle",
            dimension_title_vi="Hạn mức & Thu hồi khi hoàn hủy",
            plain_vi=f"Giới hạn: {day_cap_vi}, {camp_cap_vi}, {money_cap_vi}. Hoàn đơn: {claw_map[cp.clawback_policy]} ({quota_vi}).",
            has_strict_trap=(
                cp.clawback_policy
                in (ClawbackPolicy.NONE_KEEP_ALL, ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY)
            ),
        )
    )

    return bullets


def build_roundtrip_backtranslation(
    promise_spec: CampaignSpec, config_spec: CampaignSpec
) -> RoundTripBackTranslation:
    """Generate full plain-Vietnamese bullets for Promise, Config, and their exact diffs."""
    p_bullets = render_plain_vi_bullets(promise_spec)
    c_bullets = render_plain_vi_bullets(config_spec)
    c_by_id = {b.dimension_id: b for b in c_bullets}

    diffs: list[PlainViSemanticDiffItem] = []
    for pb in p_bullets:
        cb = c_by_id.get(pb.dimension_id)
        if cb is not None and pb.plain_vi != cb.plain_vi:
            diffs.append(
                PlainViSemanticDiffItem(
                    dimension_id=pb.dimension_id,
                    dimension_title_vi=pb.dimension_title_vi,
                    promise_plain_vi=pb.plain_vi,
                    config_plain_vi=cb.plain_vi,
                )
            )
    return RoundTripBackTranslation(
        promise_bullets=p_bullets,
        config_bullets=c_bullets,
        semantic_diffs=diffs,
    )
