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

import datetime as dt
import re
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.llm.providers import FailoverStructuredLLMClient, LLMProviderError
from app.llm.segmenter import (
    conflicting_customer_clause,
    has_external_quota,
    segment_vietnamese_clauses,
)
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
    r"(\d{1,3}(?:\.\d{3})+|\d{4,}|\d{1,3}(?=\s*(?:đồng|vnđ|vnd|đ|d)\b))"
    r"\s*(?:đồng|vnđ|vnd|đ|d)?(?!\w)",
    re.IGNORECASE,
)
_PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_REWARD_PCT_RE = re.compile(
    r"(?:hoàn|tặng|giảm|bớt|ưu\s+đãi|chiết\s+khấu|cashback)"
    r"(?:\s+(?:ngay|tiền|thêm|trực\s+tiếp))?\s+(\d+(?:[.,]\d+)?)\s*%",
    re.IGNORECASE,
)

_MARKED_MONEY = (
    r"\d+\s*tr(?:iệu)?\s*\d+"
    r"|\d{1,3}(?:\.\d{3})+\s*(?:đồng|vnđ|vnd|đ|d)?"
    r"|\d+(?:[.,]\d+)?\s*(?:triệu|tr|k|nghìn|ngàn|đồng|vnđ|vnd|đ|d)"
)
_MONEY_END = r"(?!\w|[.,]\d|\s*[:%])"
_MONEY_CAPTURE = rf"({_MARKED_MONEY}|\d{{4,}}){_MONEY_END}"
_REWARD_FIXED_RE = re.compile(
    rf"(?:hoàn|tặng|giảm|bớt)(?:\s+(?:ngay|tiền|thêm|trực\s+tiếp))?\s+{_MONEY_CAPTURE}", re.I
)


def parse_vnd_amount(fragment: str) -> int | None:
    """Parse a Vietnamese currency expression into exact integer VND."""
    s = fragment.strip()
    m_tr_split = _SHORTHAND_TR_RE.fullmatch(s)
    if m_tr_split:
        millions = int(m_tr_split.group(1))
        tail = m_tr_split.group(2)
        frac = int(tail.ljust(6, "0")[:6])
        return millions * 1_000_000 + frac

    m_tr = _TRIEU_RE.fullmatch(s)
    if m_tr:
        val = float(m_tr.group(1).replace(",", "."))
        return int(round(val * 1_000_000))

    m_k = _NGHIN_RE.fullmatch(s)
    if m_k:
        # Handle `200.000k` vs `200k` vs `12,5k`
        raw_num = m_k.group(1)
        if "." in raw_num and len(raw_num.split(".")[-1]) == 3:
            return int(raw_num.replace(".", ""))
        val = float(raw_num.replace(",", "."))
        return int(round(val * 1_000))

    m_dong = _DONG_DOT_RE.fullmatch(s)
    if m_dong:
        return int(m_dong.group(1).replace(".", "").replace(",", ""))

    return None


def extract_all_vnd_amounts(text: str) -> list[int]:
    """Extract all currency amounts appearing in `text` in left-to-right order."""
    token_re = re.compile(rf"(?<![\w.,])(?:{_MARKED_MONEY}){_MONEY_END}", re.I)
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
    (TxCategory.TELECOM_TOPUP, ("viễn thông", "thẻ cào", "nạp điện thoại", "nạp data", "data 3g", "4g")),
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
    unmodeled_clause_ids: list[str] = Field(
        default_factory=list,
        description="Danh sách clause_id chứa điều kiện ngoài 12 chiều PromoIR (địa lý, đầu BIN, số lượng SKU, sinh nhật, combo, ưu đãi đơn sau...).",
    )


_COMPILER_SYSTEM_PROMPT = """Bạn là trình biên dịch hình thức (Formal Policy Compiler) của hệ thống Giữ Lời 2.0.
Nhiệm vụ: Dịch văn bản Thể lệ khuyến mãi tiếng Việt sang cấu trúc toán học `PromoIR` chính xác tuyệt đối.
Quy tắc bắt buộc:
1. Mọi số tiền đều là số nguyên VNĐ (`200k` = 200000, `20.000đ` = 20000). Tuyệt đối không nhân/chia sai hàng nghìn.
2. Mọi tỷ lệ phần trăm thưởng tính bằng `rate_bps` (`1%` = 100, `5%` = 500, `10%` = 1000). KHÔNG nhầm thuế VAT/phí % thành phần trăm hoàn tiền.
3. Chú ý phủ định:
   - "Không áp dụng cho thẻ tín dụng" -> loại `CREDIT_CARD` khỏi `allowed_payment_sources`, KHÔNG đặt `allowed_payment_sources = ["CREDIT_CARD"]`.
   - "Không yêu cầu eKYC" -> `require_kyc = false`.
   - "Không áp dụng cho đơn dưới 300k" -> `min_amount = 300000, threshold_op = "GTE"`.
4. Phân biệt cực kỳ chính xác:
   - `FIRST_SUCCESSFUL_TX`: Đơn thanh toán thành công đầu tiên của khách (nếu đơn đầu dưới ngưỡng thì mất quyền).
   - `FIRST_QUALIFYING`: Đơn đầu tiên đạt đủ điều kiện ngưỡng/danh mục.
   - `FIRST_ATTEMPTED_TX`: Đơn khởi tạo đầu tiên kể cả đơn hủy.
   - `GTE` ("từ X", "đạt X", "từ X trở lên") vs `GT` ("trên X", "lớn hơn X", "vượt X").
   - `GROSS` ("tổng tiền hàng gốc / trước khi trừ mã giảm") vs `NET_EXCL_SHIPPING` ("thực trả / sau giảm giá").
5. Ghi `clause_id` vào `unmodeled_clause_ids` nếu bất kỳ điều kiện nào trong mệnh đề cần dữ kiện ngoài PromoIR. Kiểm tra cả điều kiện đi kèm công thức tiền. Các ví dụ gồm hạn mức theo chi nhánh hoặc kỳ, lần đầu dùng một sản phẩm cụ thể, dòng thẻ hoặc ngân hàng phát hành, danh sách nhận tin, trùng số điện thoại, phát phiếu cho giao dịch sau và kênh thanh toán cụ thể. Vẫn trích công thức tiền được mô hình hóa để đối chiếu."""


def _is_negated_before(text_lower: str, match_start: int) -> bool:
    """Check whether a Vietnamese negation marker immediately precedes `match_start`."""
    prefix = text_lower[max(0, match_start - 45) : match_start]
    # Stop lookbehind at sentence/clause boundaries
    for sep in (".", ";", "\n"):
        if sep in prefix:
            prefix = prefix.rsplit(sep, 1)[-1]
    return bool(
        re.search(
            r"(?:không\s+áp\s+dụng|không\s+yêu\s+cầu|không\s+cần|không\s+dành|loại\s+trừ|ngoại\s+trừ|cả\s+khách\s+cũ\s+và)\b",
            prefix,
        )
    )


def _compute_calendar_span_days(d1: int, m1: int, d2: int, m2: int) -> int | None:
    """Compute inclusive calendar day delta between `d1/m1` and `d2/m2` (handling year rollover)."""
    year = 2026
    try:
        start_d = dt.date(year, m1, d1)
        end_d = dt.date(year, m2, d2)
        if end_d < start_d:
            end_d = dt.date(year + 1, m2, d2)
        return (end_d - start_d).days
    except ValueError:
        return None


_SHORTHAND = {
    "don": "đơn", "tu": "từ", "giam": "giảm", "hoan": "hoàn", "max": "tối đa",
    "moi kh": "mỗi khách hàng", "mỗi kh": "mỗi khách hàng", "lan": "lần",
}
_SHORTHAND_WORD = re.compile(r"\b(?:" + "|".join(_SHORTHAND) + r")\b", re.I)
_NON_REWARD_PERCENT = re.compile(
    r"(?:thuế(?:\s+vat)?|vat|thu hồi|hoàn trả|trả lại)\s+\d+(?:[.,]\d+)?\s*%", re.I
)
_TIER_COUNTS = {"hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}
_TIER_LIST = re.compile(r"\b(?:(\d{1,2}|" + "|".join(_TIER_COUNTS) + r")\s+)?bậc\s*:", re.I)
_PER_ORDER_CAP = re.compile(
    rf"\b(?:tối\s+đa|cao\s+nhất|trần|không\s+(?:vượt\s+)?quá|max)"
    rf"(?:\s+(?:tiền\s+)?(?:hoàn|thưởng|giảm|ưu\s+đãi))?"
    rf"(?:\s+(?:(?:cho|trên|của)\s+)?(?:(?:mỗi|một|1)\s+)?(?:đơn(?:\s+hàng)?|giao\s+dịch))?"
    rf"(?:\s+(?:là|không\s+(?:vượt\s+)?quá))?\s+{_MONEY_CAPTURE}(?!\w)",
    re.I,
)
_TOTAL_USER_CAP_RE = re.compile(
    rf"tổng\s+(?:tiền\s+|mức\s+)?(?:hoàn|thưởng|giảm|ưu\s+đãi)(?:\s+tích\s+lũy)?"
    rf"(?:"
    rf"\s+(?:tối\s+đa|cao\s+nhất)(?:\s+(?:cho|trên|của)\s+(?:mỗi\s+)?khách(?:\s+hàng)?)?"
    rf"(?:\s+(?:là|không\s+(?:vượt\s+)?quá))?"
    rf"|(?:\s+(?:cho|trên|của)\s+(?:mỗi\s+)?khách(?:\s+hàng)?)?\s+không\s+(?:vượt\s+)?quá"
    rf")\s+{_MONEY_CAPTURE}",
    re.I,
)
_REWARD_CONTEXT = re.compile(r"\b(?:hoàn|giảm|tặng|bớt|thưởng|ưu đãi|chiết khấu)\b", re.I)
_TOTAL_CAP_CONTEXT = re.compile(
    r"\b(?:tổng(?:\s+tiền)?|cộng\s+dồn|ngân\s+sách|tích\s+lũy)\b", re.I
)
_NON_ORDER_CAP_SCOPE = re.compile(
    r"^\s*(?:/\s*|(?:(?:cho|trên|trong|mỗi)\s+)+)"
    r"(?:toàn\s+)?(?:khách(?:\s+hàng)?|ngày|tuần|tháng|chiến\s+dịch|chương\s+trình)\b",
    re.I,
)

FIXED_REWARD_CAP_CONTRADICTION_WARNING = (
    "Phát hiện mâu thuẫn nội tại trong thể lệ: mức thưởng cố định cao hơn mức trần tối đa "
    "mỗi giao dịch — cần Marketing/Pháp chế chốt lại trước khi phát hành."
)
FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING = (
    "Phát hiện mâu thuẫn nội tại trong thể lệ: mức thưởng cố định cao hơn mức trần tổng "
    "tiền thưởng tối đa của khách hàng — cần Marketing/Pháp chế chốt lại trước khi phát hành."
)


def _reading_text(text: str) -> str:
    return _SHORTHAND_WORD.sub(lambda m: _SHORTHAND[m.group().lower()], text)


def _extract_per_order_caps(
    clauses: list[ClauseCoverageItem],
    *,
    skip_clause_ids: set[str] | None = None,
) -> list[tuple[int, ClauseCoverageItem]]:
    """Extract explicit per-order monetary cap amounts and their source clauses."""
    found: list[tuple[int, ClauseCoverageItem]] = []
    for clause in clauses:
        if skip_clause_ids and clause.clause_id in skip_clause_ids:
            continue
        text = _reading_text(clause.text)
        if _TIER_LIST.search(text):
            continue
        for match in _PER_ORDER_CAP.finditer(text):
            prefix = text[: match.start()]
            if _TOTAL_CAP_CONTEXT.search(prefix) or _NON_ORDER_CAP_SCOPE.match(
                text[match.end() :]
            ):
                continue
            if not _REWARD_CONTEXT.search(prefix) and prefix.strip(" ,:"):
                continue
            if (amount := parse_vnd_amount(match.group(1))) is not None:
                found.append((amount, clause))
    return found


def detect_fixed_reward_cap_contradiction(spec: CampaignSpec) -> str | None:
    """Detect internal contradiction where a FIXED payout exceeds a stated per-tx or total cap."""
    reward = spec.reward
    total_cap = spec.caps_and_lifecycle.max_total_reward_per_user
    if reward.reward_type == RewardType.FIXED:
        if reward.per_tx_cap is not None and reward.fixed_amount > reward.per_tx_cap:
            return FIXED_REWARD_CAP_CONTRADICTION_WARNING
        if total_cap is not None and reward.fixed_amount > total_cap:
            return FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING
    elif reward.reward_type == RewardType.TIERED:
        for bracket in reward.tiers:
            if bracket.tier_reward_type != "FIXED":
                continue
            if (
                (reward.per_tx_cap is not None and bracket.fixed_amount > reward.per_tx_cap)
                or (bracket.tier_cap is not None and bracket.fixed_amount > bracket.tier_cap)
            ):
                return FIXED_REWARD_CAP_CONTRADICTION_WARNING
            if total_cap is not None and bracket.fixed_amount > total_cap:
                return FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING
    return None


def conflicting_fixed_reward_and_cap(
    clauses: list[ClauseCoverageItem],
) -> tuple[int, int, ClauseCoverageItem] | None:
    """Detect source prose stating a FIXED reward strictly higher than a stated per-order cap."""
    full_text = " ".join(_reading_text(cl.text) for cl in clauses)
    if not full_text.strip() or _REWARD_PCT_RE.search(full_text) or _TIER_LIST.search(full_text):
        return None
    tier_hits = re.findall(
        rf"\bđơn\s+(?:từ|trên)\s+{_MONEY_CAPTURE}\s*(?:hoàn|tặng|giảm|bớt)\s+",
        full_text,
        re.I,
    )
    if len(tier_hits) >= 2:
        return None
    fixed_amounts = [
        amt
        for match in _REWARD_FIXED_RE.finditer(full_text)
        if (amt := parse_vnd_amount(match.group(1))) is not None
    ]
    if not fixed_amounts:
        return None
    fixed_amt = fixed_amounts[0]
    for cap_amt, cap_clause in _extract_per_order_caps(clauses):
        if fixed_amt > cap_amt:
            return fixed_amt, cap_amt, cap_clause
    return None


def _apply_monetary_contradiction_guard(spec: CampaignSpec) -> CampaignSpec:
    """Mark clauses involved in a FIXED/TIERED vs cap contradiction as UNMODELED."""
    warning = detect_fixed_reward_cap_contradiction(spec)
    if warning is None:
        return spec

    clauses = list(spec.clause_coverage)
    unmodeled = list(spec.unmodeled_clauses)
    is_total_cap = warning == FIXED_REWARD_TOTAL_CAP_CONTRADICTION_WARNING

    target_indices: list[int] = []
    for i, cl in enumerate(clauses):
        text = _reading_text(cl.text)
        if is_total_cap:
            if _TOTAL_USER_CAP_RE.search(text) or _TOTAL_CAP_CONTEXT.search(text):
                target_indices.append(i)
        elif _PER_ORDER_CAP.search(text) and not _TOTAL_CAP_CONTEXT.search(text):
            target_indices.append(i)

    if not target_indices and clauses:
        reward_idx = next(
            (
                i
                for i, cl in enumerate(clauses)
                if _REWARD_FIXED_RE.search(_reading_text(cl.text))
                or _REWARD_CONTEXT.search(_reading_text(cl.text))
            ),
            len(clauses) - 1,
        )
        target_indices.append(reward_idx)

    for idx in target_indices:
        cl = clauses[idx]
        clauses[idx] = cl.model_copy(
            update={
                "tier": CoverageTier.UNMODELED,
                "mapped_paths": [],
                "formal_summary": "",
                "warning_note": warning,
            }
        )
        if cl.text not in unmodeled:
            unmodeled.append(cl.text)

    if not clauses and warning not in unmodeled:
        unmodeled.append(warning)

    return spec.model_copy(
        update={
            "clause_coverage": clauses,
            "unmodeled_clauses": unmodeled,
        }
    )


def conflicting_reward_caps(
    clauses: list[ClauseCoverageItem],
) -> dict[int, ClauseCoverageItem]:
    """Find different per-order caps stated for the same reward, in source order."""
    amounts: dict[int, ClauseCoverageItem] = {}
    thresholds: set[int] = set()
    for clause in clauses:
        text = _reading_text(clause.text)
        if _TIER_LIST.search(text):
            return {}
        for match in _PER_ORDER_CAP.finditer(text):
            prefix = text[:match.start()]
            if _TOTAL_CAP_CONTEXT.search(prefix) or _NON_ORDER_CAP_SCOPE.match(text[match.end():]):
                continue
            if not _REWARD_CONTEXT.search(prefix) and prefix.strip(" ,:"):
                continue
            threshold = re.search(rf"\b(?:đơn(?:\s+hàng)?\s+)?(?:từ|trên|đạt)\s+{_MONEY_CAPTURE}", prefix, re.I)
            if threshold and (minimum := parse_vnd_amount(threshold.group(1))) is not None:
                thresholds.add(minimum)
            if (amount := parse_vnd_amount(match.group(1))) is not None:
                amounts.setdefault(amount, clause)
    # Different explicit order thresholds can intentionally set different tier caps.
    return amounts if len(amounts) > 1 and len(thresholds) <= 1 else {}


def has_unresolved_source_conflict(spec: CampaignSpec) -> bool:
    """Check preserved raw terms and compiled formula for unresolved contradictions."""
    if detect_fixed_reward_cap_contradiction(spec) is not None:
        return True
    source = spec.source_text or ""
    if not source.strip():
        return False
    chosen = spec.source_conflict_resolutions
    if conflicting_customer_clause(source):
        required_choice = "A" if spec.eligibility.require_new_user else "B"
        if chosen.get("CONFLICT_USER_ELIGIBILITY") != required_choice:
            return True
    _, clauses = segment_vietnamese_clauses(source)
    fixed_cap_conflict = conflicting_fixed_reward_and_cap(clauses)
    if fixed_cap_conflict is not None:
        fixed_amt, cap_amt, _ = fixed_cap_conflict
        fixed_choice = chosen.get("CONFLICT_FIXED_REWARD_CAP")
        if fixed_choice == "A":
            if (
                spec.reward.reward_type != RewardType.FIXED
                or spec.reward.fixed_amount != fixed_amt
                or (spec.reward.per_tx_cap is not None and spec.reward.per_tx_cap < fixed_amt)
            ):
                return True
        elif fixed_choice == "B":
            if (
                spec.reward.reward_type != RewardType.FIXED
                or spec.reward.fixed_amount != cap_amt
            ):
                return True
        else:
            return True
    caps = list(conflicting_reward_caps(clauses))
    if not caps:
        return False
    choice = chosen.get("CONFLICT_REWARD_CAP")
    if len(caps) != 2 or choice is None:
        return True
    return spec.reward.per_tx_cap != caps[0 if choice == "A" else 1]


def compile_deterministic_vi(raw_text: str, campaign_id: str = "compiled-vi") -> CampaignSpec:
    """Deterministically compile Vietnamese T&C prose into `CampaignSpec` + 3-color coverage."""
    source, clauses = segment_vietnamese_clauses(raw_text)
    nfc_text = _reading_text(source)
    lower = nfc_text.lower()
    conflict = conflicting_customer_clause(source)
    cap_conflict = conflicting_reward_caps(clauses)
    cap_conflict_ids = {clause.clause_id for clause in cap_conflict.values()}

    elig = EligibilityRule()
    reward = RewardFormula()
    caps = CapAndLifecyclePolicy()
    unmodeled: list[str] = []

    # 1. Customer profile rules (negation-safe!)
    m_new_user = re.search(
        r"khách(?:\s+hàng)?\s+mới|bạn\s+mới|lần\s+đầu\s+(?:sử\s+dụng|thanh\s+toán)|vừa\s+đăng\s+ký|mới\s+đăng\s+ký",
        lower,
    )
    if m_new_user and not _is_negated_before(lower, m_new_user.start()):
        elig.require_new_user = True

    m_kyc = re.search(r"ekyc|định\s+danh|sinh\s+trắc\s+học", lower)
    if m_kyc and not _is_negated_before(lower, m_kyc.start()):
        elig.require_kyc = True

    # Linked bank status (supports single & multi-status canonical phrases)
    matched_banks: list[LinkedBankStatus] = []
    if re.search(r"chưa\s+liên\s+kết\s+ngân\s+hàng", lower):
        matched_banks.append(LinkedBankStatus.NONE)
    if re.search(r"đã\s+liên\s+kết\s+ngân\s+hàng\s+sẵn", lower):
        matched_banks.append(LinkedBankStatus.LINKED_EXISTING)
    if re.search(r"lần\s+đầu\s+liên\s+kết\s+ngân\s+hàng|liên\s+kết\s+ngân\s+hàng\s+lần\s+đầu", lower):
        matched_banks.append(LinkedBankStatus.LINKED_FIRST_TIME)
    if matched_banks:
        elig.allowed_linked_bank_statuses = matched_banks
    elif re.search(r"đã\s+liên\s+kết\s+ngân\s+hàng", lower):
        elig.allowed_linked_bank_statuses = [
            LinkedBankStatus.LINKED_EXISTING,
            LinkedBankStatus.LINKED_FIRST_TIME,
        ]

    # Customer segments (supports all 4 PromoIR UserSegment values, negation-safe)
    seg_patterns: tuple[tuple[UserSegment, str], ...] = (
        (UserSegment.STANDARD, r"khách(?:\s+hàng)?\s+tiêu\s+chuẩn"),
        (UserSegment.VIP, r"\b(?:khách(?:\s+hàng)?|thành\s+viên|hạng)\s+vip\b"),
        (UserSegment.STUDENT, r"sinh\s+viên|học\s+sinh"),
        (UserSegment.MERCHANT_PARTNER, r"đối\s+tác\s+(?:bán\s+hàng|kinh\s+doanh|merchant)"),
    )
    matched_segments: list[UserSegment] = []
    for seg_enum, seg_re in seg_patterns:
        ms = re.search(seg_re, lower)
        if ms and not _is_negated_before(lower, ms.start()):
            matched_segments.append(seg_enum)
    if matched_segments:
        elig.allowed_segments = matched_segments

    # 2. Order sequence mode
    nth_match = re.search(
        r"(?:đơn|giao dịch)\s+(?:(?:thanh\s+toán\s+)?thành\s+công\s+)?thứ\s+(\d+)", lower
    )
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
    explicit_tier_list = _TIER_LIST.search(lower)
    expected_tier_count = None
    if explicit_tier_list and (count := explicit_tier_list.group(1)):
        expected_tier_count = _TIER_COUNTS[count] if count in _TIER_COUNTS else int(count)
    tier_prefix = r"(?:\bđơn\s+|(?<=[,:;])\s*)" if explicit_tier_list else r"\bđơn\s+"
    tier_pair_re = re.compile(
        rf"{tier_prefix}(từ|trên)\s+{_MONEY_CAPTURE}\s*(?:hoàn|tặng|giảm|bớt)\s+"
        rf"(?:(\d+(?:[.,]\d+)?)\s*%(?:\s+tối\s+đa\s+{_MONEY_CAPTURE})?|{_MONEY_CAPTURE})",
        re.IGNORECASE,
    )
    tier_matches = list(tier_pair_re.finditer(nfc_text))
    if len(tier_matches) >= 2:
        brackets: list[TierBracket] = []
        for tm in tier_matches:
            t_op = ComparisonOp.GT if tm.group(1).lower() == "trên" else ComparisonOp.GTE
            t_min = parse_vnd_amount(tm.group(2))
            if t_min is None:
                continue
            if tm.group(3) is not None:
                t_rate = min(10_000, max(0, int(round(float(tm.group(3).replace(",", ".")) * 100))))
                t_cap = parse_vnd_amount(tm.group(4)) if tm.group(4) else None
                brackets.append(
                    TierBracket(
                        min_amount=t_min,
                        threshold_op=t_op,
                        tier_reward_type="PERCENTAGE",
                        rate_bps=t_rate,
                        tier_cap=t_cap,
                    )
                )
            elif tm.group(5) is not None:
                t_rew = parse_vnd_amount(tm.group(5))
                if t_rew is not None:
                    brackets.append(
                        TierBracket(
                            min_amount=t_min,
                            threshold_op=t_op,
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
            elig.threshold_op = unique_brackets[0].threshold_op
            tier_clause_ids = {
                cl.clause_id
                for cl in clauses
                if _TIER_LIST.search(_reading_text(cl.text))
                or bool(tier_pair_re.search(_reading_text(cl.text)))
            }
            tier_global_caps = _extract_per_order_caps(clauses, skip_clause_ids=tier_clause_ids)
            if tier_global_caps:
                reward.per_tx_cap = tier_global_caps[0][0]

    thresh_m: re.Match[str] | None = None
    if reward.reward_type != RewardType.TIERED:
        # Match percentage ONLY in a reward context so "thuế VAT 8%" NEVER hijacks FIXED cashback!
        pct_m = _REWARD_PCT_RE.search(nfc_text)
        if pct_m:
            reward.reward_type = RewardType.PERCENTAGE
            pct_val = float(pct_m.group(1).replace(",", "."))
            reward.rate_bps = min(10_000, max(0, int(round(pct_val * 100))))
            cap_m = re.search(
                rf"(?:tối\s+đa|cao\s+nhất|trần|không\s+(?:vượt\s+)?quá|đến)\s+{_MONEY_CAPTURE}",
                nfc_text[pct_m.end() :],
                re.IGNORECASE,
            ) or re.search(rf"tối\s+đa\s+{_MONEY_CAPTURE}", nfc_text, re.IGNORECASE)
            if cap_m:
                parsed_cap = parse_vnd_amount(cap_m.group(1))
                if parsed_cap is not None:
                    reward.per_tx_cap = parsed_cap
            if reward.per_tx_cap is None:
                pct_caps = _extract_per_order_caps(clauses)
                if pct_caps:
                    reward.per_tx_cap = pct_caps[0][0]
        else:
            reward.reward_type = RewardType.FIXED
            rew_m = _REWARD_FIXED_RE.search(nfc_text)
            if rew_m:
                parsed_rew = parse_vnd_amount(rew_m.group(1))
                if parsed_rew is not None:
                    reward.fixed_amount = parsed_rew
                fixed_cap_m = re.search(
                    rf"\(\s*tối\s+đa\s+{_MONEY_CAPTURE}\s*/\s*đơn\s*\)",
                    nfc_text[rew_m.end() :],
                    re.IGNORECASE,
                )
                if fixed_cap_m:
                    parsed_fcap = parse_vnd_amount(fixed_cap_m.group(1))
                    if parsed_fcap is not None:
                        reward.per_tx_cap = parsed_fcap
                if reward.per_tx_cap is None:
                    fixed_caps = _extract_per_order_caps(clauses)
                    if fixed_caps:
                        reward.per_tx_cap = fixed_caps[0][0]

        thresh_m = re.search(
            rf"(?:đạt\s+từ|giá\s+trị\s+từ|đơn\s+(?:hàng\s+)?từ|mua\s+từ|từ\s+mức"
            rf"|từ|đạt|chạm|trên|lớn\s+hơn|vượt|ít\s+nhất)\s+{_MONEY_CAPTURE}",
            nfc_text,
            re.IGNORECASE,
        )
        if thresh_m:
            parsed_min = parse_vnd_amount(thresh_m.group(1))
            if parsed_min is not None:
                elig.min_amount = parsed_min
        else:
            # Handle double-negation threshold: "Không áp dụng cho giao dịch dưới 300.000đ"
            neg_thresh_m = re.search(
                rf"(?:không\s+áp\s+dụng|loại\s+trừ)\s+(?:cho\s+)?(?:đơn(?:\s+hàng)?|giao\s+dịch|hóa\s+đơn)"
                rf"(?:\s+có\s+giá\s+trị)?\s+(?:dưới|nhỏ\s+hơn|thấp\s+hơn)\s+{_MONEY_CAPTURE}",
                nfc_text,
                re.IGNORECASE,
            )
            if neg_thresh_m:
                parsed_min = parse_vnd_amount(neg_thresh_m.group(1))
                if parsed_min is not None:
                    elig.min_amount = parsed_min
                    elig.threshold_op = ComparisonOp.GTE
            else:
                # Fallback: "đơn hàng 200.000đ" / "hóa đơn 200.000đ" without explicit "từ"
                bare_thresh_m = re.search(
                    rf"(?:đơn\s+hàng|hóa\s+đơn|giao\s+dịch)\s+{_MONEY_CAPTURE}",
                    nfc_text,
                    re.IGNORECASE,
                )
                if bare_thresh_m:
                    parsed_min = parse_vnd_amount(bare_thresh_m.group(1))
                    if parsed_min is not None:
                        elig.min_amount = parsed_min

    if re.search(r"không\s+vượt\s+quá\s+(?:tiền\s+hàng|giá\s+trị)\s+thực\s+trả", lower):
        reward.cap_at_net_paid = True

    # 4. Comparison operator (`GT` vs `GTE`) scoped locally & Amount Basis (`threshold_basis` + `reward_basis`)
    if reward.reward_type != RewardType.TIERED:
        gt_m = re.search(
            r"(?:đơn|giá\s+trị|hóa\s+đơn)\s+(?:hàng\s+)?(?:trên|lớn\s+hơn|vượt)\s+\d",
            lower,
        )
        if gt_m:
            # Only check "trở lên" within the same clause immediately following the threshold match!
            local_tail = lower[gt_m.start() : min(len(lower), gt_m.end() + 40)]
            for sep in (".", ";", "\n"):
                if sep in local_tail:
                    local_tail = local_tail.split(sep, 1)[0]
            elig.threshold_op = ComparisonOp.GTE if "trở lên" in local_tail else ComparisonOp.GT
        else:
            elig.threshold_op = ComparisonOp.GTE

    # Distinct explicit `reward_basis` phrase (used by round-trip patcher & percentage T&Cs)
    explicit_r_basis: AmountBasis | None = None
    if re.search(r"nhân\s+trên\s+tổng\s+giá\s+gốc|nhân\s+trên\s+giá\s+gốc", lower):
        explicit_r_basis = AmountBasis.GROSS
    elif re.search(r"nhân\s+trên\s+tổng\s+thanh\s+toán\s+bao\s+gồm\s+cả\s+phí", lower):
        explicit_r_basis = AmountBasis.NET_INCL_SHIPPING
    elif re.search(r"nhân\s+trên\s+tiền\s+thực\s+trả", lower):
        explicit_r_basis = AmountBasis.NET_EXCL_SHIPPING

    # Evaluate `threshold_basis` ignoring any parenthetical `nhân trên ...` reward-basis override
    thresh_basis_scan = re.sub(
        r",?\s*nhân\s+trên\s+[^)\n;.]+", "", lower, flags=re.IGNORECASE
    )
    if re.search(
        r"trước\s+khi\s+trừ|tổng\s+giá\s+trị\s+(?:sản\s+phẩm|hàng)|tạm\s+tính",
        thresh_basis_scan,
    ):
        elig.threshold_basis = AmountBasis.GROSS
    elif re.search(
        r"(?<!chưa\s)(?<!không\s)(?:bao\s+gồm|gồm)\s+(?:cả\s+)?phí\s+(?:giao\s+hàng|ship|vận\s+chuyển)",
        thresh_basis_scan,
    ):
        elig.threshold_basis = AmountBasis.NET_INCL_SHIPPING
    else:
        elig.threshold_basis = AmountBasis.NET_EXCL_SHIPPING

    if explicit_r_basis is not None:
        reward.reward_basis = explicit_r_basis
    elif reward.reward_type == RewardType.PERCENTAGE and elig.threshold_basis != AmountBasis.NET_EXCL_SHIPPING:
        # When percentage T&C specifies GROSS or NET_INCL_SHIPPING without a separate reward basis,
        # both threshold and percentage calculation share that stated basis.
        reward.reward_basis = elig.threshold_basis
    else:
        reward.reward_basis = AmountBasis.NET_EXCL_SHIPPING

    # 5. Rounding mode
    if "làm tròn xuống hàng nghìn" in lower or "tròn nghìn" in lower:
        reward.rounding_mode = RoundingMode.FLOOR_THOUSAND
    elif (
        "làm tròn chuẩn" in lower
        or "làm tròn gần nhất" in lower
        or "làm tròn theo quy tắc" in lower
        or "làm tròn lên" in lower
    ):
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

    # 7. Payment sources (negation-safe: supports both inclusions and "không áp dụng thẻ tín dụng"!)
    included_sources: list[PaymentSource] = []
    excluded_sources: set[PaymentSource] = set()
    for cl in clauses:
        # Split sub-clauses on " và không " / ", không " / ", trừ " so mixed clauses parse accurately
        sub_frags = re.split(
            r"(?=(?:\bvà\s+)?(?:không\s+áp\s+dụng|loại\s+trừ|ngoại\s+trừ|trừ\s+(?:nguồn\s+tiền|thanh\s+toán)))",
            cl.text.lower(),
        )
        for frag in sub_frags:
            if not frag.strip():
                continue
            frag_neg = bool(
                re.search(r"không\s+áp\s+dụng|loại\s+trừ|ngoại\s+trừ|trừ\s+(?:nguồn\s+tiền|thanh\s+toán)", frag)
            )
            for src_enum, src_pat in _SOURCE_REGEXES:
                if src_pat.search(frag):
                    if frag_neg:
                        excluded_sources.add(src_enum)
                    elif src_enum not in included_sources:
                        included_sources.append(src_enum)

    if included_sources:
        final_srcs = [s for s in included_sources if s not in excluded_sources]
        elig.allowed_payment_sources = final_srcs or list(ALL_PAYMENT_SOURCES)
    elif excluded_sources:
        final_srcs = [s for s in ALL_PAYMENT_SOURCES if s not in excluded_sources]
        elig.allowed_payment_sources = final_srcs or list(ALL_PAYMENT_SOURCES)
    else:
        elig.allowed_payment_sources = list(ALL_PAYMENT_SOURCES)

    if re.search(r"cửa\s+hàng\s+chỉ\s+định|danh\s+sách\s+đối\s+tác", lower):
        elig.require_partner_whitelist = True
    if re.search(r"không\s+áp\s+dụng\s+đồng\s+thời|không\s+cộng\s+dồn", lower):
        elig.allow_stacking_other_promos = False

    # 8. Time windows & Reference mode (supports DD/MM cross-month spans + end_minute_inclusive!)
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
            if "không tính phút cuối" in lower:
                elig.end_minute_inclusive = False

    cal_range_m = re.search(
        r"từ\s+ngày\s+(\d{1,2})/(\d{1,2})(?:/\d{4})?\s+(?:đến|tới)(?:\s+hết)?(?:\s+\d{1,2}:\d{2})?(?:\s+đầu)?\s+ngày\s+(\d{1,2})/(\d{1,2})(?:/\d{4})?",
        lower,
    )
    if cal_range_m:
        span_days = _compute_calendar_span_days(
            int(cal_range_m.group(1)),
            int(cal_range_m.group(2)),
            int(cal_range_m.group(3)),
            int(cal_range_m.group(4)),
        )
        if span_days is not None:
            elig.start_day = 0
            elig.end_day = min(30, max(0, span_days))
            elig.end_day_inclusive = not bool(re.search(r"00:00\s+đầu\s+ngày", lower))
            if span_days > 30:
                note = (
                    f"Khoảng ngày lịch ({cal_range_m.group(0)}) dài {span_days} ngày, "
                    "vượt quá khung 0..30 ngày của PromoIR."
                )
                unmodeled.append(note)
                for ci, cl_item in enumerate(clauses):
                    if cal_range_m.group() in _reading_text(cl_item.text).lower():
                        clauses[ci] = cl_item.model_copy(
                            update={"tier": CoverageTier.UNMODELED, "warning_note": note}
                        )
                        break
    else:
        day_start_m = re.search(r"từ\s+ngày\s+(?:thứ\s+)?(\d{1,2})(?!/)", lower)
        if day_start_m:
            elig.start_day = min(29, max(0, int(day_start_m.group(1))))

        day_end_m = re.search(
            r"(?:đến|tới)(?:\s+hết)?(?:\s+\d{1,2}:\d{2})?(?:\s+đầu)?\s+ngày\s+(?:thứ\s+)?(\d{1,2})(?!/)",
            lower,
        )
        if day_end_m:
            d_end = min(30, max(elig.start_day, int(day_end_m.group(1))))
            elig.end_day = d_end
            elig.end_day_inclusive = not bool(re.search(r"00:00\s+đầu\s+ngày", lower))

    # 9. Usage & Monetary Caps + Clawback + Quota Restore
    # An external quota such as "2 lượt mỗi tháng" must not become a campaign cap.
    usage_text = "; ".join(
        fragment
        for clause in clauses
        for fragment in re.split(r",\s+", _reading_text(clause.text).lower())
        if not has_external_quota(fragment)
    )
    day_cap_m = re.search(r"(\d+)\s*(?:lần|lượt|đơn)\s*/\s*ngày", usage_text)
    if day_cap_m:
        caps.max_uses_per_day = min(20, max(1, int(day_cap_m.group(1))))

    if re.search(
        r"không\s+giới\s+hạn\s+(?:số\s+)?(?:lượt|lần)(?:\s*/\s*|\s+)(?:toàn\s+)?(?:chiến\s+dịch|chương\s+trình)",
        usage_text,
    ):
        caps.max_uses_campaign = None
    else:
        camp_cap_m = re.search(
            r"(?:duy\s+nhất\s+|tối\s+đa\s+)?0?(\d+)\s*(?:lần|lượt|đơn)\s*"
            r"(?:/\s*(?:toàn\s+)?(?:chiến\s+dịch|chương\s+trình|khách)|toàn\s+(?:chiến\s+dịch|chương\s+trình)|trong\s+suốt)"
            r"|tối\s+đa\s+0?(\d+)\s*(?:lần|lượt|đơn)(?!\s*/\s*ngày)"
            r"|mỗi\s+khách(?:\s+hàng)?\s+(?:tối đa\s+)?(\d+)\s*(?:lần|lượt)(?!\s*/\s*ngày)",
            usage_text,
        )
        if camp_cap_m:
            raw_cap = next(group for group in camp_cap_m.groups() if group is not None)
            caps.max_uses_campaign = min(50, max(1, int(raw_cap)))

    total_user_cap_m = _TOTAL_USER_CAP_RE.search(nfc_text)
    if total_user_cap_m:
        parsed_tot = parse_vnd_amount(total_user_cap_m.group(1))
        if parsed_tot is not None:
            caps.max_total_reward_per_user = parsed_tot
    if "không hoàn nếu vượt hạn mức" in lower or "từ chối nếu vượt" in lower:
        caps.monetary_cap_behavior = MonetaryCapBehavior.REJECT_IF_EXCEEDS
    else:
        caps.monetary_cap_behavior = MonetaryCapBehavior.CLIP

    if "chỉ thu hồi" in lower and "toàn bộ" in lower:
        caps.clawback_policy = ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
    elif (
        "thu hồi 100%" in lower
        or "thu hồi toàn bộ ưu đãi nếu phát sinh bất kỳ" in lower
        or re.search(
            r"(?:trả\s+hàng|hoàn\s+đơn|hoàn\s+trả).*?thu\s+hồi\s+toàn\s+bộ",
            lower,
        )
    ):
        caps.clawback_policy = ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
    elif "không thu hồi" in lower:
        caps.clawback_policy = ClawbackPolicy.NONE_KEEP_ALL
    else:
        caps.clawback_policy = ClawbackPolicy.RECOMPUTE_ON_REMAINING

    if re.search(r"(?<!không\s)(?:khôi\s+phục\s+lượt|hoàn\s+lại\s+lượt)", lower):
        caps.quota_consumption_mode = QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK

    # The IR represents one fixed amount or percentage unless a valid tier list was read.
    stated_rates = {
        Decimal(match.group(1).replace(",", ".")) * 100
        for match in _REWARD_PCT_RE.finditer(nfc_text)
    }
    stated_fixed = {
        parse_vnd_amount(match.group(1)) for match in _REWARD_FIXED_RE.finditer(nfc_text)
    }
    multiple_rewards = reward.reward_type != RewardType.TIERED and (
        len(stated_rates) > 1 or len(stated_fixed) > 1 or bool(stated_rates and stated_fixed)
    )
    invalid_rates = {
        rate for rate in stated_rates if rate != rate.to_integral_value() or rate > 10_000
    }

    # 10. Annotate ClauseCoverageItems with mapped paths & formal summaries
    enriched_clauses: list[ClauseCoverageItem] = []
    for cl in clauses:
        if cl.tier == CoverageTier.UNMODELED:
            unmodeled.append(cl.text)
            enriched_clauses.append(cl)
            continue

        cl_l = _reading_text(cl.text).lower()
        warning = None
        tier_count = len(reward.tiers)
        if _TIER_LIST.search(cl_l) and (
            tier_count < 2 or (expected_tier_count is not None and tier_count != expected_tier_count)
        ):
            warning = "Số bậc thưởng đọc được chưa khớp với số bậc trong thể lệ."
        elif reward.reward_type == RewardType.FIXED and "%" in _NON_REWARD_PERCENT.sub("", cl_l):
            warning = "Chưa xác định được cách áp dụng tỷ lệ phần trăm trong câu này."
        elif any(
            Decimal(match.group(1).replace(",", ".")) * 100 in invalid_rates
            for match in _REWARD_PCT_RE.finditer(cl_l)
        ):
            warning = "Tỷ lệ thưởng trong câu này nằm ngoài độ chính xác hoặc giới hạn hỗ trợ."
        elif multiple_rewards and (_REWARD_PCT_RE.search(cl_l) or _REWARD_FIXED_RE.search(cl_l)):
            warning = "Có nhiều mức thưởng nhưng chưa xác định được điều kiện áp dụng từng mức."
        if warning:
            unmodeled.append(cl.text)
            enriched_clauses.append(cl.model_copy(update={
                "tier": CoverageTier.UNMODELED,
                "warning_note": warning,
            }))
            continue
        paths: list[str] = []
        summaries: list[str] = []
        if any(w in cl_l for w in ("hoàn", "tặng", "giảm", "bớt", "%")):
            paths.append("reward")
            if reward.reward_type == RewardType.FIXED:
                summaries.append(f"reward = {reward.fixed_amount:,}đ")
            elif reward.reward_type == RewardType.PERCENTAGE:
                summaries.append(f"reward = {reward.rate_bps / 100:g}% (cap={reward.per_tx_cap})")
            else:
                summaries.append(f"reward = TIERED ({len(reward.tiers)} bậc)")
        if any(w in cl_l for w in ("đơn", "từ", "trên", "đạt", "dưới", "giao dịch")):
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
                "khách mới",
                "bạn mới",
                "ekyc",
                "định danh",
                "liên kết ngân hàng",
                "sinh viên",
                "vip",
                "vừa đăng ký",
                "phân khúc",
                "đối tác bán hàng",
            )
        ):
            paths.append("eligibility.customer_profile")
            summaries.append(f"new_user={elig.require_new_user}, kyc={elig.require_kyc}")
        if conflict and cl.char_start <= conflict.start() < cl.char_end:
            paths.append("eligibility.require_new_user")
            cl = cl.model_copy(update={
                "tier": CoverageTier.AMBIGUOUS,
                "warning_note": "Khách cũ có được dùng không?",
            })
        if cl.clause_id in cap_conflict_ids:
            if "reward" not in paths:
                paths.append("reward.per_tx_cap")
            cl = cl.model_copy(update={
                "tier": CoverageTier.AMBIGUOUS,
                "warning_note": "Thể lệ nêu nhiều mức trần cho cùng phần thưởng trên mỗi đơn.",
            })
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

    return _apply_monetary_contradiction_guard(
        CampaignSpec(
            campaign_id=campaign_id,
            campaign_name="Chiến dịch biên dịch từ Thể lệ",
            source_text=source,
            eligibility=elig,
            reward=reward,
            caps_and_lifecycle=caps,
            clause_coverage=enriched_clauses,
            unmodeled_clauses=unmodeled,
        )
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

        Always computes exact Unicode-NFC `ClauseCoverageItem` offsets first; if `prefer_llm`
        is True and a live `StructuredLLMProvider` is configured, invokes Structured LLM with
        numeric anchors ONLY (no regex draft JSON to prevent anchoring bias!) + 2-turn Self-Repair,
        falling back safely to deterministic grammar compilation on provider failure.
        """
        det_spec = compile_deterministic_vi(raw_text, campaign_id=campaign_id)
        if not prefer_llm:
            return det_spec, "deterministic-vi-grammar"
        if not self.llm_client.has_live_provider:
            det_spec.compilation_degraded = True
            return det_spec, "deterministic-fallback-degraded"

        nfc_text = det_spec.source_text or normalize_nfc(raw_text)
        extracted_amounts = extract_all_vnd_amounts(nfc_text)
        clauses_prompt = "\n".join(
            f"- [{c.clause_id}] ({c.tier}): {c.text}" for c in det_spec.clause_coverage
        )
        user_prompt = (
            f'Văn bản Thể lệ gốc:\n"""\n{nfc_text}\n"""\n\n'
            f"Các mệnh đề đã tách:\n{clauses_prompt}\n\n"
            f"Mốc số tiền VNĐ trích xuất tất định (chỉ dùng kiểm tra hàng nghìn): {extracted_amounts}\n"
            "Hãy tự đọc hiểu độc lập ngữ nghĩa tiếng Việt (đặc biệt phủ định, loại trừ, ngoại lệ) "
            "và xuất JSON `_LLMCompiledCore` chính xác nhất. Ghi các clause_id ngoài 12 chiều vào `unmodeled_clause_ids`."
        )
        try:
            llm_core, provider_name = self.llm_client.generate_structured(
                response_model=_LLMCompiledCore,
                system_prompt=_COMPILER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
            )
            if (
                det_spec.reward.reward_type == RewardType.PERCENTAGE
                and llm_core.reward.reward_type == RewardType.FIXED
            ):
                det_spec.compilation_degraded = True
                return det_spec, "deterministic-fallback-degraded"
            llm_unmodeled_ids = set(llm_core.unmodeled_clause_ids)
            merged_clauses: list[ClauseCoverageItem] = []
            merged_unmodeled = list(det_spec.unmodeled_clauses)
            for cl in det_spec.clause_coverage:
                if cl.tier == CoverageTier.UNMODELED or cl.clause_id in llm_unmodeled_ids:
                    if cl.text not in merged_unmodeled:
                        merged_unmodeled.append(cl.text)
                    merged_clauses.append(
                        cl.model_copy(
                            update={
                                "tier": CoverageTier.UNMODELED,
                                "mapped_paths": [],
                                "formal_summary": "",
                                "warning_note": cl.warning_note
                                or "Mệnh đề chứa điều kiện ngoài 12 chiều PromoIR — cần người duyệt kiểm tra thủ công.",
                            }
                        )
                    )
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
            compiled = _apply_monetary_contradiction_guard(
                CampaignSpec(
                    campaign_id=campaign_id,
                    campaign_name=llm_core.campaign_name,
                    source_text=nfc_text,
                    eligibility=llm_core.eligibility,
                    reward=llm_core.reward,
                    caps_and_lifecycle=llm_core.caps_and_lifecycle,
                    clause_coverage=merged_clauses,
                    unmodeled_clauses=merged_unmodeled,
                )
            )
            return compiled, provider_name
        except LLMProviderError:
            det_spec.compilation_degraded = True
            return det_spec, "deterministic-fallback-degraded"
