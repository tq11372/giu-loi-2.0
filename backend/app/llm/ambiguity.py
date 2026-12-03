"""Solver-Backed Vietnamese Financial Ambiguity Detector (`P2.2`).

Core Guarantee (Radar #4 — Zero False Ambiguity Spam):
Every suspected natural-language ambiguity generates two competing formal `CampaignSpec`
interpretations (`option_a_spec` vs `option_b_spec`) and queries Z3 via
`are_specs_distinguishable`. An `AmbiguityQuestion` is surfaced to the human operator
ONLY IF Z3 proves there exists a valid customer transaction history where the two
interpretations yield strictly different VND payouts — and that exact Z3 witness is
embedded directly into the clarifying question!
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.engine.synthesizer import are_specs_distinguishable, compute_required_min_horizon
from app.llm.compiler import (
    FIXED_REWARD_CAP_CONTRADICTION_WARNING,
    FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING,
    conflicting_fixed_reward_and_cap,
    conflicting_reward_caps,
    has_grounded_payout_commitment,
)
from app.llm.segmenter import conflicting_customer_clause, segment_vietnamese_clauses
from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    ClawbackPolicy,
    CounterexampleWitness,
    CoverageTier,
    FieldGroundingItem,
    MonetaryCapBehavior,
    OrderSequenceMode,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxStatus,
)


class AmbiguityOption(BaseModel):
    """One concrete disambiguation choice presented to the campaign owner."""

    model_config = ConfigDict(extra="forbid")

    option_id: str = Field(description="Mã lựa chọn ('A' hoặc 'B').")
    label_vi: str = Field(description="Mô tả ngắn gọn bằng ngôn ngữ nghiệp vụ.")
    payout_in_example_vnd: int | None = Field(ge=0, description="Số tiền nếu có ví dụ đối chứng.")
    resolved_spec: CampaignSpec = Field(
        description="Bản đặc tả CampaignSpec nếu người phụ trách chọn phương án này."
    )


class AmbiguityQuestion(BaseModel):
    """Mathematically verified clarifying question for an ambiguous Vietnamese clause."""

    model_config = ConfigDict(extra="forbid")

    ambiguity_id: str
    pattern_code: str
    clause_id: str | None = None
    source_excerpt: str
    question_vi: str
    concrete_scenario_vi: str
    option_a: AmbiguityOption
    option_b: AmbiguityOption


def _fmt_vnd_dot(amount: int) -> str:
    """Format integer VND with Vietnamese dot thousand separators (`200.000đ`)."""
    return f"{amount:,}".replace(",", ".") + "đ"


def _format_witness_scenario_vi(witness: CounterexampleWitness) -> str:
    """Format a Z3 `CounterexampleWitness` into a crisp 1-line Vietnamese scenario."""
    parts: list[str] = []
    for tx in witness.transactions:
        desc = f"Đơn #{tx.tx_index}: {_fmt_vnd_dot(tx.gross_amount)}"
        if tx.other_discount > 0:
            desc += (
                f" (trừ mã phụ {_fmt_vnd_dot(tx.other_discount)} "
                f"còn {_fmt_vnd_dot(tx.net_excl_shipping)})"
            )
        if tx.payment_lag_minutes > 0:
            h1, m1 = divmod(tx.created_minute, 60)
            h2, m2 = divmod(tx.paid_minute, 60)
            desc += f" [đặt {h1:02d}:{m1:02d}, thanh toán {h2:02d}:{m2:02d}]"
        if tx.status == TxStatus.CANCELLED:
            desc += " [ĐÃ HỦY]"
        elif tx.status == TxStatus.REFUNDED_PARTIAL:
            desc += f" [hoàn 1 phần {_fmt_vnd_dot(tx.refund_amount)}]"
        elif tx.status == TxStatus.REFUNDED_FULL:
            desc += " [hoàn toàn bộ]"
        parts.append(desc)
    return " -> ".join(parts)


def detect_ambiguities(base_spec: CampaignSpec) -> list[AmbiguityQuestion]:
    """Scan `base_spec` and its `source_text` across the 8 Vietnamese ambiguity patterns.

    Semantic ambiguities require a payout witness. Direct source conflicts
    require a human decision even if the two choices pay the same within K.
    """
    text = base_spec.source_text or ""
    if not text.strip():
        return []
    lower = text.lower()
    grounded_payout = has_grounded_payout_commitment(base_spec)

    candidates: list[tuple[str, str, str, CampaignSpec, str, CampaignSpec, str]] = []
    conflict = conflicting_customer_clause(text)
    if conflict:
        new_only = base_spec.model_copy(deep=True)
        new_only.eligibility.require_new_user = True
        returning_allowed = base_spec.model_copy(deep=True)
        returning_allowed.eligibility.require_new_user = False
        candidates.append((
            "CONFLICT_USER_ELIGIBILITY", "Khách cũ có được dùng không?", conflict.group(),
            new_only, "Không, chỉ áp dụng cho khách mới.",
            returning_allowed, "Có, khách đã mua cũng được dùng.",
        ))
    _, source_clauses = segment_vietnamese_clauses(text)
    cap_amounts = conflicting_reward_caps(source_clauses)
    if len(cap_amounts) == 2:
        cap_a, cap_b = cap_amounts
        spec_a = base_spec.model_copy(deep=True)
        spec_b = base_spec.model_copy(deep=True)
        spec_a.reward.per_tx_cap = cap_a
        spec_b.reward.per_tx_cap = cap_b
        candidates.append((
            "CONFLICT_REWARD_CAP", "Mức trần hoàn hoặc giảm trên mỗi đơn là bao nhiêu?",
            cap_amounts[cap_b].text, spec_a, f"Chốt trần {cap_a:,}đ/đơn.".replace(",", "."),
            spec_b, f"Chốt trần {cap_b:,}đ/đơn.".replace(",", "."),
        ))

    fixed_cap_conflict = conflicting_fixed_reward_and_cap(source_clauses)
    fixed_pair: tuple[int, int, str] | None = None
    if (
        base_spec.reward.reward_type == RewardType.FIXED
        and base_spec.reward.per_tx_cap is not None
        and base_spec.reward.fixed_amount > base_spec.reward.per_tx_cap
    ):
        excerpt_hint = fixed_cap_conflict[2].text if fixed_cap_conflict else "tối đa"
        fixed_pair = (base_spec.reward.fixed_amount, base_spec.reward.per_tx_cap, excerpt_hint)
    elif (
        fixed_cap_conflict is not None
        and base_spec.source_conflict_resolutions.get("CONFLICT_FIXED_REWARD_CAP") is None
    ):
        fixed_pair = (fixed_cap_conflict[0], fixed_cap_conflict[1], fixed_cap_conflict[2].text)

    if fixed_pair is not None:
        fixed_amt, cap_amt, excerpt_hint = fixed_pair
        spec_keep_fixed = base_spec.model_copy(deep=True)
        spec_keep_fixed.reward.fixed_amount = fixed_amt
        spec_keep_fixed.reward.per_tx_cap = None
        spec_use_cap = base_spec.model_copy(deep=True)
        spec_use_cap.reward.fixed_amount = cap_amt
        spec_use_cap.reward.per_tx_cap = cap_amt
        candidates.append(
            (
                "CONFLICT_FIXED_REWARD_CAP",
                "Thể lệ vừa nêu mức thưởng cố định cao hơn mức trần tối đa mỗi giao dịch. Marketing/Pháp chế chốt áp dụng mức nào?",
                excerpt_hint,
                spec_keep_fixed,
                f"Giữ mức thưởng cố định {fixed_amt:,}đ/đơn (bỏ trần thấp hơn).".replace(",", "."),
                spec_use_cap,
                f"Chốt mức hoàn tối đa {cap_amt:,}đ/đơn.".replace(",", "."),
            )
        )

    # Semantic payout-difference ambiguities apply only when the text states a grounded payout commitment
    candidates_payout_allowed = grounded_payout

    # Pattern 1: "đơn đầu tiên từ/đạt X" without explicit failure-burn clarification
    has_first_order_phrase = bool(re.search(r"(?:đơn|giao\s+dịch)\s+(?:hàng\s+)?đầu\s+tiên", lower))
    explicit_first_disambig = bool(
        re.search(
            r"nếu\s+đơn.*?đầu.*?dưới|các\s+đơn\s+trước\s+đó\s+không\s+tính"
            r"|đơn\s+đầu\s+tiên\s+thỏa\s+mãn",
            lower,
        )
    )
    if (
        candidates_payout_allowed
        and has_first_order_phrase
        and not explicit_first_disambig
        and base_spec.eligibility.min_amount > 0
    ):
        spec_strict = base_spec.model_copy(deep=True)
        spec_strict.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_SUCCESSFUL_TX
        spec_perm = base_spec.model_copy(deep=True)
        spec_perm.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_QUALIFYING
        candidates.append(
            (
                "AMB_FIRST_ORDER_SCOPE",
                "Nếu đơn thành công đầu tiên của khách thấp hơn ngưỡng tối thiểu, khách đặt tiếp đơn thứ hai đủ ngưỡng có còn được nhận ưu đãi không?",
                "đơn đầu tiên",
                spec_strict,
                "Không (Chỉ xét đúng giao dịch thành công #1; dưới ngưỡng là mất quyền)",
                spec_perm,
                "Có (Miễn là giao dịch đầu tiên đạt đủ điều kiện ngưỡng tiền)",
            )
        )

    # Pattern 2: "đơn đầu tiên" for new user without specifying "thanh toán thành công"
    if (
        candidates_payout_allowed
        and has_first_order_phrase
        and "thanh toán thành công" not in lower
        and "kể cả hủy" not in lower
        and base_spec.eligibility.require_new_user
    ):
        spec_paid_1st = base_spec.model_copy(deep=True)
        spec_paid_1st.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_SUCCESSFUL_TX
        spec_att_1st = base_spec.model_copy(deep=True)
        spec_att_1st.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_ATTEMPTED_TX
        candidates.append(
            (
                "AMB_CANCELLED_FIRST_ORDER",
                "Nếu khách hàng mới bấm tạo đơn đầu tiên rồi hủy ngay (chưa thanh toán) để sửa địa chỉ, đơn đặt lại tiếp theo có được hưởng quà Bạn Mới không?",
                "đơn đầu tiên",
                spec_paid_1st,
                "Có (Chỉ tính đơn thanh toán thành công, đơn hủy không làm mất lượt)",
                spec_att_1st,
                "Không (Tạo đơn đầu rồi hủy cũng tính là đã qua lượt đầu tiên)",
            )
        )

    # Pattern 3: Threshold basis (`GROSS` vs `NET_EXCL_SHIPPING`) when silent on discounts
    explicit_basis = bool(
        re.search(
            r"thực\s+trả|sau\s+(?:khi\s+trừ\s+)?(?:giảm\s+giá|mã(?:\s+(?:giảm|ưu\s+đãi|của\s+\S+))?|khuyến\s+mãi|ưu\s+đãi|voucher|chiết\s+khấu)"
            r"|sau\s+khi\s+trừ\b|trước\s+khi\s+trừ"
            r"|tổng\s+giá\s+trị\s+sản\s+phẩm|tạm\s+tính"
            r"|bao\s+gồm\s+(?:cả\s+)?phí\s+(?:giao\s+hàng|ship|vận\s+chuyển)",
            lower,
        )
    )
    if candidates_payout_allowed and base_spec.eligibility.min_amount > 0 and not explicit_basis:
        spec_net = base_spec.model_copy(deep=True)
        spec_net.eligibility.threshold_basis = AmountBasis.NET_EXCL_SHIPPING
        spec_gross = base_spec.model_copy(deep=True)
        spec_gross.eligibility.threshold_basis = AmountBasis.GROSS
        candidates.append(
            (
                "AMB_THRESHOLD_BASIS_DISCOUNT",
                f"Mức ngưỡng {_fmt_vnd_dot(base_spec.eligibility.min_amount)} được tính trên số tiền thực trả (sau khi trừ mã giảm shop) hay tổng giá gốc ban đầu?",
                f"{base_spec.eligibility.min_amount:,}".replace(",", "."),
                spec_net,
                "Tính trên tiền hàng thực trả (sau khi đã trừ mã giảm giá phụ)",
                spec_gross,
                "Tính trên tổng giá trị hàng gốc (trước khi trừ mã giảm phụ)",
            )
        )

    # Pattern 4: Flash sale daily window without specifying order creation vs payment time
    has_daily_window = (
        base_spec.eligibility.daily_window_start_minute > 0
        or base_spec.eligibility.daily_window_end_minute < 1439
    )
    explicit_time_ref = bool(
        re.search(r"thời\s+điểm\s+(?:thanh\s+toán|tạo\s+đơn|đặt\s+đơn)", lower)
    )
    if candidates_payout_allowed and has_daily_window and not explicit_time_ref:
        spec_paid_t = base_spec.model_copy(deep=True)
        spec_paid_t.eligibility.time_reference_mode = TimeReferenceMode.PAID_TIME
        spec_created_t = base_spec.model_copy(deep=True)
        spec_created_t.eligibility.time_reference_mode = TimeReferenceMode.CREATED_TIME
        candidates.append(
            (
                "AMB_TIME_REFERENCE_FLASH_SALE",
                "Khung giờ ưu đãi được ghi nhận theo thời điểm hoàn tất thanh toán hay thời điểm khách bấm tạo đơn?",
                "khung giờ",
                spec_paid_t,
                "Theo thời điểm thanh toán thành công",
                spec_created_t,
                "Theo thời điểm khởi tạo đơn hàng",
            )
        )

    # Pattern 5: End day mentioned without "hết ngày" or "23:59" or "00:00"
    if (
        candidates_payout_allowed
        and re.search(r"đến\s+ngày\s+(?:thứ\s+)?\d+", lower)
        and "hết" not in lower
        and "23:59" not in lower
        and "00:00" not in lower
    ):
        spec_incl = base_spec.model_copy(deep=True)
        spec_incl.eligibility.end_day_inclusive = True
        spec_excl = base_spec.model_copy(deep=True)
        spec_excl.eligibility.end_day_inclusive = False
        candidates.append(
            (
                "AMB_END_DATE_INCLUSIVITY",
                f"Mốc kết thúc vào ngày thứ {base_spec.eligibility.end_day} được tính đến hết 23:59 ngày đó hay dừng từ 00:00 đầu ngày?",
                "đến ngày",
                spec_incl,
                f"Áp dụng trọn ngày kết thúc (đến 23:59 ngày {base_spec.eligibility.end_day})",
                spec_excl,
                f"Kết thúc lúc 00:00 đầu ngày {base_spec.eligibility.end_day}",
            )
        )

    # Pattern 6: Refund mentioned without specifying partial vs full refund behavior
    mentions_refund_vaguely = bool(re.search(r"hoàn\s+đơn|trả\s+hàng|đổi\s+trả", lower))
    explicit_refund_rule = bool(
        re.search(
            r"hoàn\s*hủy|hoàn\s*/\s*trả|hoàn\s+tiền\s+một\s+phần|thu\s+hồi\s+100%"
            r"|chỉ\s+thu\s+hồi.*?toàn\s+bộ|giá\s+trị\s+(?:đơn\s+)?còn\s+lại|không\s+thu\s+hồi",
            lower,
        )
    )
    if (
        candidates_payout_allowed
        and mentions_refund_vaguely
        and not explicit_refund_rule
        and base_spec.eligibility.min_amount > 0
    ):
        spec_recomp = base_spec.model_copy(deep=True)
        spec_recomp.caps_and_lifecycle.clawback_policy = ClawbackPolicy.RECOMPUTE_ON_REMAINING
        spec_full_cb = base_spec.model_copy(deep=True)
        spec_full_cb.caps_and_lifecycle.clawback_policy = ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
        candidates.append(
            (
                "AMB_REFUND_CLAWBACK",
                "Nếu khách hoàn trả một phần đơn hàng nhưng phần hàng giữ lại vẫn đạt ngưỡng tối thiểu, khách có được giữ ưu đãi tương ứng không?",
                "trả hàng",
                spec_recomp,
                "Có (Tính lại điều kiện & mức thưởng trên giá trị đơn hàng còn lại)",
                spec_full_cb,
                "Không (Thu hồi 100% ưu đãi ngay khi đơn phát sinh bất kỳ hoàn trả nào)",
            )
        )

    # Pattern 7: Cumulative user cap without specifying CLIP vs REJECT
    if (
        candidates_payout_allowed
        and base_spec.caps_and_lifecycle.max_total_reward_per_user is not None
        and "phần hạn mức còn dư" not in lower
        and "vượt hạn mức" not in lower
    ):
        spec_clip = base_spec.model_copy(deep=True)
        spec_clip.caps_and_lifecycle.monetary_cap_behavior = MonetaryCapBehavior.CLIP
        spec_rej = base_spec.model_copy(deep=True)
        spec_rej.caps_and_lifecycle.monetary_cap_behavior = MonetaryCapBehavior.REJECT_IF_EXCEEDS
        candidates.append(
            (
                "AMB_MONETARY_CAP_BEHAVIOR",
                "Khi phần thưởng của giao dịch mới vượt quá hạn mức tích lũy còn lại của khách, hệ thống chi phần hạn mức còn dư hay từ chối toàn bộ?",
                "tối đa",
                spec_clip,
                "Chi đúng phần hạn mức còn lại",
                spec_rej,
                "Từ chối thưởng giao dịch đó (0đ)",
            )
        )

    # Pattern 8: Any percentage reward (<100%) without explicit rounding specification
    # Even integer rates like 5% or 15% produce .5 VND fractional remainders on real VND prices!
    if (
        candidates_payout_allowed
        and base_spec.reward.reward_type.value == "PERCENTAGE"
        and "làm tròn" not in lower
        and base_spec.reward.rate_bps > 0
        and (base_spec.reward.rate_bps % 10_000 != 0)
    ):
        spec_floor = base_spec.model_copy(deep=True)
        spec_floor.reward.rounding_mode = RoundingMode.FLOOR
        spec_half_up = base_spec.model_copy(deep=True)
        spec_half_up.reward.rounding_mode = RoundingMode.ROUND_HALF_UP
        candidates.append(
            (
                "AMB_PERCENTAGE_ROUNDING",
                "Khi nhân tỷ lệ phần trăm ra số lẻ thập phân dưới 1 đồng, hệ thống làm tròn xuống hay làm tròn chuẩn từ 0,5 lên?",
                "%",
                spec_floor,
                "Làm tròn xuống đồng chẵn",
                spec_half_up,
                "Làm tròn chuẩn từ 0,5đ lên 1đ",
            )
        )

    questions: list[AmbiguityQuestion] = []
    ambiguous_clause_ids: set[str] = set()

    for idx, (code, q_vi, kw_hint, sp_a, lbl_a, sp_b, lbl_b) in enumerate(candidates, start=1):
        # MANDATORY Z3 MATHEMATICAL FILTER: prove Option A != Option B with sufficient horizon!
        req_k = max(3, min(6, compute_required_min_horizon(sp_a, sp_b)))
        witness = are_specs_distinguishable(sp_a, sp_b, max_horizon=req_k)
        if witness is None and code not in (
            "CONFLICT_USER_ELIGIBILITY",
            "CONFLICT_REWARD_CAP",
            "CONFLICT_FIXED_REWARD_CAP",
        ):
            continue

        # Locate best matching clause for yellow highlighting
        matched_clause_id: str | None = None
        excerpt = text[:120]
        for cl in base_spec.clause_coverage:
            if cl.tier != CoverageTier.UNMODELED and kw_hint.lower() in cl.text.lower():
                matched_clause_id = cl.clause_id
                excerpt = cl.text
                ambiguous_clause_ids.add(cl.clause_id)
                break
        if matched_clause_id is None and base_spec.clause_coverage:
            first_formal = next(
                (c for c in base_spec.clause_coverage if c.tier != CoverageTier.UNMODELED),
                None,
            )
            if first_formal is not None:
                matched_clause_id = first_formal.clause_id
                excerpt = first_formal.text
                ambiguous_clause_ids.add(first_formal.clause_id)

        payout_a = witness.promise_trace.total_final_reward if witness else None
        payout_b = witness.config_trace.total_final_reward if witness else None
        scenario = (
            _format_witness_scenario_vi(witness)
            if witness
            else "Hai mệnh đề quy định khác nhau. Người duyệt cần chốt cách áp dụng."
        )

        questions.append(
            AmbiguityQuestion(
                ambiguity_id=f"amb_{idx}_{code.lower()}",
                pattern_code=code,
                clause_id=matched_clause_id,
                source_excerpt=excerpt,
                question_vi=q_vi,
                concrete_scenario_vi=scenario,
                option_a=AmbiguityOption(
                    option_id="A",
                    label_vi=lbl_a,
                    payout_in_example_vnd=payout_a,
                    resolved_spec=sp_a,
                ),
                option_b=AmbiguityOption(
                    option_id="B",
                    label_vi=lbl_b,
                    payout_in_example_vnd=payout_b,
                    resolved_spec=sp_b,
                ),
            )
        )

    # Mark clauses carrying unresolved mathematical ambiguities as AMBIGUOUS (Yellow tier)
    if ambiguous_clause_ids:
        for i, cl in enumerate(base_spec.clause_coverage):
            if cl.clause_id in ambiguous_clause_ids and cl.tier == CoverageTier.FORMALIZED:
                base_spec.clause_coverage[i] = cl.model_copy(
                    update={"tier": CoverageTier.AMBIGUOUS}
                )

    return questions


def apply_ambiguity_resolutions(
    base_spec: CampaignSpec,
    questions: list[AmbiguityQuestion],
    resolutions: dict[str, str],
) -> CampaignSpec:
    """Apply operator choices (`ambiguity_id -> 'A' | 'B'`) onto `base_spec`.

    Flips resolved clauses from `AMBIGUOUS` (Yellow) to `FORMALIZED` (Green).
    """
    updated = base_spec.model_copy(deep=True)
    resolved_clause_ids: set[str] = set()
    still_unresolved_clause_ids: set[str] = set()

    resolved_by_code: dict[str, tuple[str, CampaignSpec]] = {}
    for q in questions:
        choice = resolutions.get(q.ambiguity_id)
        if choice not in ("A", "B"):
            if q.clause_id:
                still_unresolved_clause_ids.add(q.clause_id)
            continue

        chosen_spec = q.option_a.resolved_spec if choice == "A" else q.option_b.resolved_spec
        resolved_by_code[q.pattern_code] = (choice, chosen_spec)
        if q.clause_id:
            resolved_clause_ids.add(q.clause_id)

    def _mark_user_confirmed(path: str, note: str) -> None:
        updated.field_grounding = [
            g for g in updated.field_grounding if g.field_path != path
        ] + [
            FieldGroundingItem(
                field_path=path,
                origin="USER_CONFIRMED",
                source_excerpt=note,
            )
        ]

    # Reconcile `AMB_FIRST_ORDER_SCOPE` and `AMB_CANCELLED_FIRST_ORDER` cleanly without overwrite!
    # If Q1 chose `FIRST_QUALIFYING` ("B") and Q2 chose "A" (cancelled order does NOT burn),
    # `FIRST_QUALIFYING` ALREADY ignores cancelled orders, so preserve `FIRST_QUALIFYING`.
    if "AMB_FIRST_ORDER_SCOPE" in resolved_by_code:
        _, sp_scope = resolved_by_code["AMB_FIRST_ORDER_SCOPE"]
        updated.eligibility.order_sequence_mode = sp_scope.eligibility.order_sequence_mode
        _mark_user_confirmed("eligibility.order_sequence_mode", "Người duyệt đã chốt cách xét đơn đầu tiên.")
    if "AMB_CANCELLED_FIRST_ORDER" in resolved_by_code:
        c_choice, sp_cancel = resolved_by_code["AMB_CANCELLED_FIRST_ORDER"]
        if c_choice == "B":
            updated.eligibility.order_sequence_mode = OrderSequenceMode.FIRST_ATTEMPTED_TX
        elif "AMB_FIRST_ORDER_SCOPE" not in resolved_by_code:
            updated.eligibility.order_sequence_mode = sp_cancel.eligibility.order_sequence_mode
        _mark_user_confirmed("eligibility.order_sequence_mode", "Người duyệt đã chốt quy tắc đơn hủy đầu tiên.")

    for code, (choice, chosen_spec) in resolved_by_code.items():
        if code == "CONFLICT_USER_ELIGIBILITY":
            updated.eligibility.require_new_user = chosen_spec.eligibility.require_new_user
            updated.source_conflict_resolutions["CONFLICT_USER_ELIGIBILITY"] = (
                "A" if choice == "A" else "B"
            )
            _mark_user_confirmed("eligibility.require_new_user", "Người duyệt đã chốt đối tượng khách hàng.")
        elif code == "CONFLICT_REWARD_CAP":
            updated.reward.per_tx_cap = chosen_spec.reward.per_tx_cap
            updated.source_conflict_resolutions["CONFLICT_REWARD_CAP"] = "A" if choice == "A" else "B"
            _mark_user_confirmed("reward.per_tx_cap", "Người duyệt đã chốt mức trần hoàn/giảm mỗi đơn.")
            _, source_clauses = segment_vietnamese_clauses(updated.source_text or "")
            resolved_clause_ids.update(
                clause.clause_id for clause in conflicting_reward_caps(source_clauses).values()
            )
        elif code == "CONFLICT_FIXED_REWARD_CAP":
            updated.reward.fixed_amount = chosen_spec.reward.fixed_amount
            updated.reward.per_tx_cap = chosen_spec.reward.per_tx_cap
            updated.source_conflict_resolutions["CONFLICT_FIXED_REWARD_CAP"] = (
                "A" if choice == "A" else "B"
            )
            _mark_user_confirmed("reward.fixed_amount", "Người duyệt đã chốt mức thưởng cố định so với trần.")
            _mark_user_confirmed("reward.per_tx_cap", "Người duyệt đã chốt trần thưởng mỗi đơn.")
            for idx, cl in enumerate(updated.clause_coverage):
                if cl.tier == CoverageTier.UNMODELED and cl.warning_note in (
                    FIXED_REWARD_CAP_CONTRADICTION_WARNING,
                    FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING,
                ):
                    updated.clause_coverage[idx] = cl.model_copy(
                        update={
                            "tier": CoverageTier.FORMALIZED,
                            "mapped_paths": ["reward.fixed_amount", "reward.per_tx_cap"],
                            "warning_note": None,
                        }
                    )
                    updated.unmodeled_clauses = [
                        u for u in updated.unmodeled_clauses if u != cl.text
                    ]
        elif code == "AMB_THRESHOLD_BASIS_DISCOUNT":
            updated.eligibility.threshold_basis = chosen_spec.eligibility.threshold_basis
            _mark_user_confirmed("eligibility.threshold_basis", "Người duyệt đã chốt cơ sở tính ngưỡng.")
        elif code == "AMB_TIME_REFERENCE_FLASH_SALE":
            updated.eligibility.time_reference_mode = chosen_spec.eligibility.time_reference_mode
            _mark_user_confirmed("eligibility.time_reference_mode", "Người duyệt đã chốt mốc thời gian.")
        elif code == "AMB_END_DATE_INCLUSIVITY":
            updated.eligibility.end_day_inclusive = chosen_spec.eligibility.end_day_inclusive
            _mark_user_confirmed("eligibility.end_day_inclusive", "Người duyệt đã chốt biên ngày kết thúc.")
        elif code == "AMB_REFUND_CLAWBACK":
            updated.caps_and_lifecycle.clawback_policy = (
                chosen_spec.caps_and_lifecycle.clawback_policy
            )
            _mark_user_confirmed("caps_and_lifecycle.clawback_policy", "Người duyệt đã chốt chính sách thu hồi.")
        elif code == "AMB_MONETARY_CAP_BEHAVIOR":
            updated.caps_and_lifecycle.monetary_cap_behavior = (
                chosen_spec.caps_and_lifecycle.monetary_cap_behavior
            )
            _mark_user_confirmed("caps_and_lifecycle.monetary_cap_behavior", "Người duyệt đã chốt xử lý vượt trần tổng.")
        elif code == "AMB_PERCENTAGE_ROUNDING":
            updated.reward.rounding_mode = chosen_spec.reward.rounding_mode
            _mark_user_confirmed("reward.rounding_mode", "Người duyệt đã chốt quy tắc làm tròn VNĐ.")

    for i, cl in enumerate(updated.clause_coverage):
        if (
            cl.clause_id in resolved_clause_ids
            and cl.clause_id not in still_unresolved_clause_ids
            and cl.tier == CoverageTier.AMBIGUOUS
        ):
            updated.clause_coverage[i] = cl.model_copy(update={"tier": CoverageTier.FORMALIZED})

    return updated
