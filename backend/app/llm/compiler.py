"""Neuro-Symbolic Vietnamese T&C -> `PromoIR` Compiler (`P2.3`).

Combines:
1. Deterministic Vietnamese Financial Lexer & Grammar Analyzer (`compile_deterministic_vi`):
   Parses Vietnamese currency idioms (`200k`, `20.000đ`, `1,5 triệu`, `1tr5`), percentages
   (`12,5%` -> `1250 bps`), tiered brackets, negative category exclusions (`không áp dụng
   Điện, Nước...`), sequence modes, time windows, caps, and clawback policies with zero
   hallucination.
2. Live Structured LLM Compiler (`FailoverStructuredLLMClient` with 2-turn Self-Repair):
   Receives deterministic numeric anchors + segmented clauses, outputs validated `PromoIR`,
   and falls back seamlessly to the deterministic grammar compiler if API keys are absent
   or external providers experience downtime.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from app.llm.providers import FailoverStructuredLLMClient, LLMProviderError
from app.llm.segmenter import segment_vietnamese_clauses
from app.schema.promo_ir import (
    ALL_CATEGORIES,
    ALL_PAYMENT_SOURCES,
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClauseCoverageItem,
    ClawbackPolicy,
    ComparisonOp,
    CoverageTier,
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
    UserSegment,
    normalize_nfc,
)

# --- Vietnamese Currency & Rate Lexer Helpers ---

_SHORTHAND_TR_RE = re.compile(r"(\d+)\s*tr(?:iệu)?\s*(\d+)", re.IGNORECASE)
_TRIEU_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)(?!\w)", re.IGNORECASE)
_NGHIN_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:k|nghìn|ngàn)(?!\w)", re.IGNORECASE)
_DONG_DOT_RE = re.compile(
    r"(\d{1,3}(?:\.\d{3})+|\d{4,})\s*(?:đồng|vnđ|vnd|đ)?(?!\w)", re.IGNORECASE
)
_PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")

_MONEY_CAPTURE = (
    r"(\d+\s*tr(?:iệu)?\s*\d+"
    r"|\d{1,3}(?:\.\d{3})+\s*(?:đồng|vnđ|vnd|đ)?"
    r"|\d+(?:[.,]\d+)?\s*(?:triệu|tr|k|nghìn|ngàn|đồng|vnđ|vnd|đ))"
)


def parse_vnd_amount(fragment: str) -> int | None:
    """Parse a Vietnamese currency expression into exact integer VND."""
    s = fragment.strip()
    m_tr_split = _SHORTHAND_TR_RE.search(s)
    if m_tr_split:
        millions = int(m_tr_split.group(1))
        tail = m_tr_split.group(2)
        frac = int(tail.ljust(6, "0")[:6])
        return millions * 1_000_000 + frac

    m_tr = _TRIEU_RE.search(s)
    if m_tr:
        val = float(m_tr.group(1).replace(",", "."))
        return int(round(val * 1_000_000))

    m_k = _NGHIN_RE.search(s)
    if m_k:
        # Handle `200.000k` vs `200k` vs `12,5k`
        raw_num = m_k.group(1)
        if "." in raw_num and len(raw_num.split(".")[-1]) == 3:
            return int(raw_num.replace(".", ""))
        val = float(raw_num.replace(",", "."))
        return int(round(val * 1_000))

    m_dong = _DONG_DOT_RE.search(s)
    if m_dong:
        return int(m_dong.group(1).replace(".", "").replace(",", ""))

    return None


def extract_all_vnd_amounts(text: str) -> list[int]:
    """Extract all currency amounts appearing in `text` in left-to-right order."""
    token_re = re.compile(
        r"\d+\s*tr(?:iệu)?\s*\d+"
        r"|\d+(?:[.,]\d+)?\s*(?:triệu|tr|k|nghìn|ngàn)\b"
        r"|\d{1,3}(?:\.\d{3})+\s*(?:đ|đồng|vnd|vnđ)?"
        r"|\d{4,}\s*(?:đ|đồng|vnd|vnđ)\b",
        re.IGNORECASE,
    )
    results: list[int] = []
    for m in token_re.finditer(text):
        raw = m.group(0)
        val = parse_vnd_amount(raw)
        if val is None and "." in raw:
            digits = re.sub(r"\D", "", raw)
            if len(digits) >= 4:
                val = int(digits)
        if val is not None:
            results.append(val)
    return results


_CATEGORY_KEYWORDS: tuple[tuple[TxCategory, tuple[str, ...]], ...] = (
    (TxCategory.BILL_ELECTRIC, ("hóa đơn điện", "tiền điện", "điện, nước", "điện nước", "điện,")),
    (TxCategory.BILL_WATER, ("hóa đơn nước", "tiền nước", "điện, nước", "điện nước", "cấp nước")),
    (TxCategory.TELECOM_TOPUP, ("viễn thông", "thẻ cào", "nạp điện thoại", "data 3g", "4g")),
    (TxCategory.P2P_TRANSFER, ("chuyển tiền", "chuyển khoản", "p2p")),
    (TxCategory.SUPERMARKET, ("siêu thị", "bách hóa", "cửa hàng tiện lợi")),
    (TxCategory.FNB, ("ẩm thực", "ăn uống", "nhà hàng", "cà phê", "trà sữa", "f&b")),
    (TxCategory.MOVIE, ("vé xem phim", "vé phim", "rạp phim")),
    (TxCategory.ECOMMERCE, ("tmđt", "thương mại điện tử", "sàn tmđt", "đơn online")),
)

_SOURCE_REGEXES: tuple[tuple[PaymentSource, re.Pattern[str]], ...] = (
    (
        PaymentSource.POSTPAID_WALLET,
        re.compile(r"ví\s+trả\s+sau|(?<!thực\s)trả\s+sau(?!\s+(?:giảm|khi|trừ))", re.IGNORECASE),
    ),
    (
        PaymentSource.CREDIT_CARD,
        re.compile(r"thẻ\s+tín\s+dụng|credit\s+card|visa|mastercard", re.IGNORECASE),
    ),
    (
        PaymentSource.LINKED_BANK,
        re.compile(r"ngân\s+hàng\s+liên\s+kết|tài\s+khoản\s+ngân\s+hàng", re.IGNORECASE),
    ),
    (
        PaymentSource.MOMO_WALLET,
        re.compile(
            r"bằng\s+ví(?!\s+trả\s+sau)|bằng\s+momo|qua\s+ví\s+momo|số\s+dư\s+ví|ví\s+điện\s+tử",
            re.IGNORECASE,
        ),
    ),
)


class _LLMCompiledCore(BaseModel):
    """Schema requested from Structured LLM so offsets stay owned by `ClauseSegmenter`."""

    model_config = ConfigDict(extra="forbid")

    campaign_name: str = Field(default="Chiến dịch khuyến mãi")
    eligibility: EligibilityRule
    reward: RewardFormula
    caps_and_lifecycle: CapAndLifecyclePolicy
    clause_paths_by_id: dict[str, list[str]] = Field(default_factory=dict)
    clause_summaries_by_id: dict[str, str] = Field(default_factory=dict)


_COMPILER_SYSTEM_PROMPT = """Bạn là trình biên dịch hình thức (Formal Policy Compiler) của hệ thống Giữ Lời 2.0.
Nhiệm vụ: Dịch văn bản Thể lệ khuyến mãi tiếng Việt sang cấu trúc toán học `PromoIR` chính xác tuyệt đối.
Quy tắc bắt buộc:
1. Mọi số tiền đều là số nguyên VNĐ (`200k` = 200000, `20.000đ` = 20000). Tuyệt đối không nhân/chia sai hàng nghìn.
2. Mọi tỷ lệ phần trăm tính bằng `rate_bps` (`1%` = 100, `5%` = 500, `10%` = 1000, `15%` = 1500).
3. Phân biệt cực kỳ chính xác:
   - `FIRST_SUCCESSFUL_TX`: Đơn thanh toán thành công đầu tiên của khách (nếu đơn đầu dưới ngưỡng thì mất quyền).
   - `FIRST_QUALIFYING`: Đơn đầu tiên đạt đủ điều kiện ngưỡng/danh mục.
   - `FIRST_ATTEMPTED_TX`: Đơn khởi tạo đầu tiên kể cả đơn hủy.
   - `GTE` ("từ X", "đạt X", "từ X trở lên") vs `GT` ("trên X", "lớn hơn X", "vượt X").
   - `GROSS` ("tổng tiền hàng gốc / trước khi trừ mã giảm") vs `NET_EXCL_SHIPPING` ("thực trả / sau giảm giá").
4. Nếu thể lệ liệt kê danh mục KHÔNG áp dụng ("không áp dụng điện, nước..."), hãy lấy tập tất cả danh mục trừ đi các danh mục bị loại trừ đó."""


def compile_deterministic_vi(raw_text: str, campaign_id: str = "compiled-vi") -> CampaignSpec:
    """Deterministically compile Vietnamese T&C prose into `CampaignSpec` + 3-color coverage."""
    nfc_text, clauses = segment_vietnamese_clauses(raw_text)
    lower = nfc_text.lower()

    elig = EligibilityRule()
    reward = RewardFormula()
    caps = CapAndLifecyclePolicy()
    unmodeled: list[str] = []

    # 1. Customer profile rules
    if re.search(
        r"khách\s+hàng\s+mới|bạn\s+mới|lần\s+đầu\s+(?:sử\s+dụng|thanh\s+toán)|vừa\s+đăng\s+ký|mới\s+đăng\s+ký",
        lower,
    ):
        elig.require_new_user = True
    if re.search(r"ekyc|định danh|sinh trắc học", lower):
        elig.require_kyc = True
    if re.search(r"lần đầu liên kết ngân hàng|liên kết ngân hàng lần đầu", lower):
        elig.allowed_linked_bank_statuses = [LinkedBankStatus.LINKED_FIRST_TIME]
    elif re.search(r"đã liên kết ngân hàng", lower):
        elig.allowed_linked_bank_statuses = [
            LinkedBankStatus.LINKED_EXISTING,
            LinkedBankStatus.LINKED_FIRST_TIME,
        ]
    if "sinh viên" in lower:
        elig.allowed_segments = [UserSegment.STUDENT]
    elif re.search(r"\bkhách\s+vip\b|\bhạng\s+vip\b", lower):
        elig.allowed_segments = [UserSegment.VIP]

    # 2. Order sequence mode
    nth_match = re.search(r"(?:đơn|giao dịch)\s+(?:thành công\s+)?thứ\s+(\d+)", lower)
    if nth_match:
        elig.order_sequence_mode = OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX
        elig.exact_nth_order = min(5, max(1, int(nth_match.group(1))))
    elif re.search(r"đơn\s+khởi\s+tạo\s+đầu\s+tiên|kể cả\s+(?:đơn\s+)?đã\s+hủy", lower):
        elig.order_sequence_mode = OrderSequenceMode.FIRST_ATTEMPTED_TX
    elif re.search(
        r"nếu\s+đơn.*?đầu.*?dưới.*?kết\s+thúc"
        r"|giao\s+dịch\s+thanh\s+toán\s+thành\s+công\s+đầu\s+tiên"
        r"|đơn\s+thanh\s+toán\s+thành\s+công\s+đầu\s+tiên",
        lower,
    ):
        elig.order_sequence_mode = OrderSequenceMode.FIRST_SUCCESSFUL_TX
    elif re.search(
        r"(?:đơn|giao\s+dịch)\s+(?:hàng\s+|mua\s+|online\s+|thanh\s+toán\s+)*đầu\s+tiên",
        lower,
    ):
        elig.order_sequence_mode = OrderSequenceMode.FIRST_QUALIFYING

    # 3. Tiered vs Percentage vs Fixed Reward & Threshold
    tier_pair_re = re.compile(
        rf"đơn\s+(?:từ|trên)\s+{_MONEY_CAPTURE}\s*(?:hoàn|tặng|giảm)\s+{_MONEY_CAPTURE}",
        re.IGNORECASE,
    )
    tier_matches = list(tier_pair_re.finditer(nfc_text))
    if len(tier_matches) >= 2:
        brackets: list[TierBracket] = []
        for tm in tier_matches:
            t_min = parse_vnd_amount(tm.group(1))
            t_rew = parse_vnd_amount(tm.group(2))
            if t_min is not None and t_rew is not None:
                brackets.append(
                    TierBracket(
                        min_amount=t_min,
                        tier_reward_type="FIXED",
                        fixed_amount=t_rew,
                    )
                )
        brackets.sort(key=lambda b: b.min_amount)
        unique_brackets: list[TierBracket] = []
        for b in brackets:
            if not unique_brackets or b.min_amount > unique_brackets[-1].min_amount:
                unique_brackets.append(b)
        if len(unique_brackets) >= 2:
            reward.reward_type = RewardType.TIERED
            reward.tiers = unique_brackets
            elig.min_amount = unique_brackets[0].min_amount

    if reward.reward_type != RewardType.TIERED:
        pct_m = _PCT_RE.search(nfc_text)
        if pct_m:
            reward.reward_type = RewardType.PERCENTAGE
            pct_val = float(pct_m.group(1).replace(",", "."))
            reward.rate_bps = min(10_000, max(0, int(round(pct_val * 100))))
            cap_m = re.search(
                rf"(?:tối\s+đa|đến)\s+{_MONEY_CAPTURE}",
                nfc_text[pct_m.end() :],
                re.IGNORECASE,
            ) or re.search(rf"tối\s+đa\s+{_MONEY_CAPTURE}", nfc_text, re.IGNORECASE)
            if cap_m:
                parsed_cap = parse_vnd_amount(cap_m.group(1))
                if parsed_cap is not None:
                    reward.per_tx_cap = parsed_cap
        else:
            reward.reward_type = RewardType.FIXED
            rew_m = re.search(
                rf"(?:hoàn|tặng|giảm)(?:\s+ngay|\s+tiền)?\s+{_MONEY_CAPTURE}",
                nfc_text,
                re.IGNORECASE,
            )
            if rew_m:
                parsed_rew = parse_vnd_amount(rew_m.group(1))
                if parsed_rew is not None:
                    reward.fixed_amount = parsed_rew

        thresh_m = re.search(
            rf"(?:đạt\s+từ|giá\s+trị\s+từ|đơn\s+(?:hàng\s+)?từ|mua\s+từ|từ\s+mức"
            rf"|từ|đạt|trên|lớn\s+hơn|vượt)\s+{_MONEY_CAPTURE}",
            nfc_text,
            re.IGNORECASE,
        )
        if thresh_m:
            parsed_min = parse_vnd_amount(thresh_m.group(1))
            if parsed_min is not None:
                elig.min_amount = parsed_min

    # 4. Comparison operator (`GT` vs `GTE`) & Amount Basis
    if (
        re.search(
            r"(?:đơn|giá\s+trị|hóa\s+đơn)\s+(?:hàng\s+)?(?:trên|lớn\s+hơn|vượt)\s+\d",
            lower,
        )
        and "trở lên" not in lower
    ):
        elig.threshold_op = ComparisonOp.GT
    else:
        elig.threshold_op = ComparisonOp.GTE

    if re.search(r"trước\s+khi\s+trừ|tổng\s+giá\s+trị\s+(?:sản\s+phẩm|hàng)|tạm\s+tính", lower):
        elig.threshold_basis = AmountBasis.GROSS
    elif re.search(
        r"(?<!chưa\s)(?<!không\s)(?:bao\s+gồm|gồm)\s+(?:cả\s+)?phí\s+(?:giao\s+hàng|ship|vận\s+chuyển)",
        lower,
    ):
        elig.threshold_basis = AmountBasis.NET_INCL_SHIPPING
    else:
        elig.threshold_basis = AmountBasis.NET_EXCL_SHIPPING

    # 5. Rounding mode
    if "làm tròn xuống hàng nghìn" in lower or "tròn nghìn" in lower:
        reward.rounding_mode = RoundingMode.FLOOR_THOUSAND
    elif "làm tròn chuẩn" in lower or "làm tròn lên" in lower:
        reward.rounding_mode = RoundingMode.ROUND_HALF_UP
    else:
        reward.rounding_mode = RoundingMode.FLOOR

    # 6. Categories (handle negative exclusions AND positive inclusions per clause!)
    excluded_cats: set[TxCategory] = set()
    included_cats: set[TxCategory] = set()
    for cl in clauses:
        cl_low = cl.text.lower()
        is_neg_clause = bool(
            re.search(r"không\s+áp\s+dụng|loại\s+trừ|ngoại\s+trừ|trừ\s+các", cl_low)
        )
        for cat_enum, kw_tuple in _CATEGORY_KEYWORDS:
            if any(kw in cl_low for kw in kw_tuple):
                if is_neg_clause:
                    excluded_cats.add(cat_enum)
                else:
                    included_cats.add(cat_enum)

    if included_cats:
        final_cats = [c for c in ALL_CATEGORIES if c in included_cats and c not in excluded_cats]
        if final_cats:
            elig.allowed_categories = final_cats
    elif excluded_cats:
        final_cats = [c for c in ALL_CATEGORIES if c not in excluded_cats]
        if final_cats:
            elig.allowed_categories = final_cats

    # 7. Payment sources
    matched_sources: list[PaymentSource] = []
    for src_enum, src_pat in _SOURCE_REGEXES:
        if src_pat.search(lower):
            matched_sources.append(src_enum)
    if matched_sources:
        elig.allowed_payment_sources = matched_sources
    else:
        elig.allowed_payment_sources = list(ALL_PAYMENT_SOURCES)

    if re.search(r"cửa\s+hàng\s+chỉ\s+định|danh\s+sách\s+đối\s+tác", lower):
        elig.require_partner_whitelist = True
    if re.search(r"không\s+áp\s+dụng\s+đồng\s+thời|không\s+cộng\s+dồn", lower):
        elig.allow_stacking_other_promos = False

    # 8. Time windows & Reference mode
    if re.search(r"thời\s+điểm\s+(?:khách\s+hàng\s+)?(?:tạo|đặt)\s+đơn", lower):
        elig.time_reference_mode = TimeReferenceMode.CREATED_TIME
    else:
        elig.time_reference_mode = TimeReferenceMode.PAID_TIME

    hour_win_m = re.search(
        r"(\d{1,2})(?::(\d{2})|h(\d{2})?)\s*(?:-|–|đến|tới)\s*(\d{1,2})(?::(\d{2})|h(\d{2})?)",
        lower,
    )
    if hour_win_m:
        h1 = int(hour_win_m.group(1))
        m1 = int(hour_win_m.group(2) or hour_win_m.group(3) or "0")
        h2 = int(hour_win_m.group(4))
        m2 = int(hour_win_m.group(5) or hour_win_m.group(6) or "0")
        s_min = min(1439, h1 * 60 + m1)
        e_min = min(1439, h2 * 60 + m2)
        if e_min >= s_min:
            elig.daily_window_start_minute = s_min
            elig.daily_window_end_minute = e_min

    day_start_m = re.search(r"từ\s+ngày\s+(?:thứ\s+)?(\d{1,2})", lower)
    if day_start_m:
        elig.start_day = min(29, max(0, int(day_start_m.group(1))))

    day_end_m = re.search(
        r"(?:đến|tới)(?:\s+hết)?(?:\s+\d{1,2}:\d{2})?(?:\s+đầu)?\s+ngày\s+(?:thứ\s+)?(\d{1,2})",
        lower,
    )
    if day_end_m:
        d_end = min(30, max(elig.start_day, int(day_end_m.group(1))))
        elig.end_day = d_end
        elig.end_day_inclusive = not bool(re.search(r"00:00\s+đầu\s+ngày", lower))

    # 9. Usage & Monetary Caps + Clawback + Quota Restore
    day_cap_m = re.search(r"(\d+)\s*(?:lần|lượt|đơn)\s*/\s*ngày", lower)
    if day_cap_m:
        caps.max_uses_per_day = min(20, max(1, int(day_cap_m.group(1))))

    camp_cap_m = re.search(
        r"(?:duy\s+nhất\s+|tối\s+đa\s+)?0?(\d+)\s*(?:lần|lượt|đơn)\s*"
        r"(?:/\s*(?:toàn\s+)?(?:chiến\s+dịch|chương\s+trình|khách)|toàn\s+(?:chiến\s+dịch|chương\s+trình)|trong\s+suốt)"
        r"|tối\s+đa\s+0?(\d+)\s*(?:lần|lượt|đơn)(?!\s*/\s*ngày)",
        lower,
    )
    if camp_cap_m:
        raw_cap = camp_cap_m.group(1) or camp_cap_m.group(2)
        caps.max_uses_campaign = min(50, max(1, int(raw_cap)))

    total_user_cap_m = re.search(
        rf"tổng\s+tiền\s+hoàn(?:\s+tích\s+lũy)?\s+tối\s+đa\s+{_MONEY_CAPTURE}",
        nfc_text,
        re.IGNORECASE,
    )
    if total_user_cap_m:
        parsed_tot = parse_vnd_amount(total_user_cap_m.group(1))
        if parsed_tot is not None:
            caps.max_total_reward_per_user = parsed_tot
    if "không hoàn nếu vượt hạn mức" in lower or "từ chối nếu vượt" in lower:
        caps.monetary_cap_behavior = MonetaryCapBehavior.REJECT_IF_EXCEEDS
    else:
        caps.monetary_cap_behavior = MonetaryCapBehavior.CLIP

    if "thu hồi 100%" in lower or "thu hồi toàn bộ ưu đãi nếu phát sinh bất kỳ" in lower:
        caps.clawback_policy = ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
    elif "chỉ thu hồi" in lower and "toàn bộ" in lower:
        caps.clawback_policy = ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
    elif "không thu hồi" in lower:
        caps.clawback_policy = ClawbackPolicy.NONE_KEEP_ALL
    else:
        caps.clawback_policy = ClawbackPolicy.RECOMPUTE_ON_REMAINING

    if re.search(r"(?<!không\s)(?:khôi\s+phục\s+lượt|hoàn\s+lại\s+lượt)", lower):
        caps.quota_consumption_mode = QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK

    # 10. Annotate ClauseCoverageItems with mapped paths & formal summaries
    enriched_clauses: list[ClauseCoverageItem] = []
    for cl in clauses:
        if cl.tier == CoverageTier.UNMODELED:
            unmodeled.append(cl.text)
            enriched_clauses.append(cl)
            continue

        cl_l = cl.text.lower()
        paths: list[str] = []
        summaries: list[str] = []
        if any(w in cl_l for w in ("hoàn", "tặng", "giảm", "%")):
            paths.append("reward")
            if reward.reward_type == RewardType.FIXED:
                summaries.append(f"reward = {reward.fixed_amount:,}đ")
            elif reward.reward_type == RewardType.PERCENTAGE:
                summaries.append(f"reward = {reward.rate_bps / 100:g}% (cap={reward.per_tx_cap})")
            else:
                summaries.append(f"reward = TIERED ({len(reward.tiers)} bậc)")
        if any(w in cl_l for w in ("đơn", "từ", "trên", "đạt")):
            paths.extend(["eligibility.min_amount", "eligibility.order_sequence_mode"])
            op_s = ">=" if elig.threshold_op == ComparisonOp.GTE else ">"
            summaries.append(
                f"{elig.order_sequence_mode} ∧ {elig.threshold_basis} {op_s} {elig.min_amount:,}đ"
            )
        if any(w in cl_l for w in ("lần", "lượt", "tích lũy")):
            paths.append("caps_and_lifecycle.max_uses_campaign")
            summaries.append(
                f"uses_day={caps.max_uses_per_day}, uses_camp={caps.max_uses_campaign}"
            )
        if any(w in cl_l for w in ("hoàn hủy", "hoàn/trả", "thu hồi", "giá trị còn lại")):
            paths.append("caps_and_lifecycle.clawback_policy")
            summaries.append(f"clawback = {caps.clawback_policy}")
        if any(w in cl_l for w in ("khung giờ", "ngày", "12:00", "12h")):
            paths.append("eligibility.time_reference_mode")
            summaries.append(
                f"{elig.time_reference_mode} [{elig.daily_window_start_minute}..{elig.daily_window_end_minute}]"
            )
        if any(
            w in cl_l
            for w in (
                "khách hàng mới",
                "bạn mới",
                "ekyc",
                "định danh",
                "liên kết ngân hàng",
                "sinh viên",
                "vip",
                "vừa đăng ký",
            )
        ):
            paths.append("eligibility.customer_profile")
            summaries.append(f"new_user={elig.require_new_user}, kyc={elig.require_kyc}")
        if any(
            w in cl_l
            for w in (
                "ví",
                "ngân hàng",
                "thẻ tín dụng",
                "trả sau",
                "siêu thị",
                "ẩm thực",
                "ăn uống",
                "vé phim",
                "rạp phim",
                "điện",
                "nước",
                "viễn thông",
                "chuyển tiền",
                "đối tác",
                "đồng thời",
                "danh mục",
                "nguồn tiền",
            )
        ):
            paths.append("eligibility.scope")
            summaries.append(
                f"cats={len(elig.allowed_categories)}, sources={len(elig.allowed_payment_sources)}"
            )

        # SAFETY INVARIANT: Never mark an unmapped clause as FORMALIZED (Green)!
        if not paths:
            unmodeled.append(cl.text)
            enriched_clauses.append(
                cl.model_copy(
                    update={
                        "tier": CoverageTier.UNMODELED,
                        "mapped_paths": [],
                        "formal_summary": "",
                        "warning_note": (
                            "Mệnh đề chưa ánh xạ được sang 12 chiều PromoIR — cần người duyệt kiểm tra thủ công."
                        ),
                    }
                )
            )
            continue

        enriched_clauses.append(
            cl.model_copy(
                update={
                    "mapped_paths": paths,
                    "formal_summary": " · ".join(summaries),
                }
            )
        )

    return CampaignSpec(
        campaign_id=campaign_id,
        campaign_name="Chiến dịch biên dịch từ Thể lệ",
        source_text=nfc_text,
        eligibility=elig,
        reward=reward,
        caps_and_lifecycle=caps,
        clause_coverage=enriched_clauses,
        unmodeled_clauses=unmodeled,
    )


class VietnamesePromoCompiler:
    """Production Neuro-Symbolic Compiler (`Deterministic Anchors` + `Failover LLM`)."""

    def __init__(self, llm_client: FailoverStructuredLLMClient | None = None) -> None:
        self.llm_client = llm_client or FailoverStructuredLLMClient()

    def compile(
        self,
        raw_text: str,
        campaign_id: str = "compiled-vi",
        prefer_llm: bool = True,
    ) -> tuple[CampaignSpec, str]:
        """Compile `raw_text` into `(CampaignSpec, engine_used)`.

        Always computes the deterministic parse & exact Unicode-NFC `ClauseCoverageItem`
        offsets first; if `prefer_llm` is True and a live `StructuredLLMProvider` is
        configured, invokes Structured LLM with anchor guidance + 2-turn Self-Repair,
        falling back safely to deterministic grammar compilation on provider failure.
        """
        det_spec = compile_deterministic_vi(raw_text, campaign_id=campaign_id)
        if not prefer_llm or not self.llm_client.has_live_provider:
            return det_spec, "deterministic-vi-grammar"

        nfc_text = det_spec.source_text or normalize_nfc(raw_text)
        extracted_amounts = extract_all_vnd_amounts(nfc_text)
        clauses_prompt = "\n".join(
            f"- [{c.clause_id}] ({c.tier}): {c.text}" for c in det_spec.clause_coverage
        )
        user_prompt = (
            f'Văn bản Thể lệ gốc:\n"""\n{nfc_text}\n"""\n\n'
            f"Các mệnh đề đã tách:\n{clauses_prompt}\n\n"
            f"Mốc số tiền VNĐ trích xuất tất định: {extracted_amounts}\n"
            f"Bản nháp tham chiếu từ bộ phân tích cú pháp: {det_spec.eligibility.model_dump_json()}, "
            f"{det_spec.reward.model_dump_json()}, {det_spec.caps_and_lifecycle.model_dump_json()}\n"
            "Hãy kiểm tra kỹ ngữ nghĩa tiếng Việt và xuất JSON `_LLMCompiledCore` chính xác nhất."
        )
        try:
            llm_core, provider_name = self.llm_client.generate_structured(
                response_model=_LLMCompiledCore,
                system_prompt=_COMPILER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
            )
            merged_clauses: list[ClauseCoverageItem] = []
            merged_unmodeled = list(det_spec.unmodeled_clauses)
            for cl in det_spec.clause_coverage:
                if cl.tier == CoverageTier.UNMODELED:
                    merged_clauses.append(cl)
                else:
                    paths = llm_core.clause_paths_by_id.get(cl.clause_id, cl.mapped_paths)
                    summ = llm_core.clause_summaries_by_id.get(cl.clause_id, cl.formal_summary)
                    if not paths:
                        if cl.text not in merged_unmodeled:
                            merged_unmodeled.append(cl.text)
                        merged_clauses.append(
                            cl.model_copy(
                                update={
                                    "tier": CoverageTier.UNMODELED,
                                    "mapped_paths": [],
                                    "formal_summary": "",
                                    "warning_note": (
                                        "Mệnh đề ngoài phạm vi mô hình hóa tự động — cần người duyệt."
                                    ),
                                }
                            )
                        )
                    else:
                        merged_clauses.append(
                            cl.model_copy(update={"mapped_paths": paths, "formal_summary": summ})
                        )
            compiled = CampaignSpec(
                campaign_id=campaign_id,
                campaign_name=llm_core.campaign_name,
                source_text=nfc_text,
                eligibility=llm_core.eligibility,
                reward=llm_core.reward,
                caps_and_lifecycle=llm_core.caps_and_lifecycle,
                clause_coverage=merged_clauses,
                unmodeled_clauses=merged_unmodeled,
            )
            return compiled, provider_name
        except LLMProviderError:
            return det_spec, "deterministic-vi-fallback"
