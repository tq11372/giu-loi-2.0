"""Single Source of Truth Intermediate Representation (`PromoIR`) for Giữ Lời 2.0.

This module defines the 12-dimension formal schema for e-wallet & e-commerce promotion
policies, customer profiles, transaction lifecycles, semantic coverage maps, and
verification results.

Mathematical & Architectural Invariants:
1. 100% Integer Arithmetic (VND & minutes): No floating-point numbers exist anywhere in
   `PromoIR`. Percentages use integer basis points (`rate_bps`, where `100 bps = 1%`,
   `10_000 bps = 100%`) so Z3 stays strictly inside decidable Linear Integer Arithmetic
   (`QF_LIA`) with zero floating-point rounding drift.
2. Exact Lifecycle Consistency: `TxEvent` enforces strict invariants linking `status`
   (`SUCCESS`, `CANCELLED`, `REFUNDED_FULL`, `REFUNDED_PARTIAL`), `payment_lag_minutes`,
   and `refund_amount` identically in both Pydantic validation and Z3 constraints.
3. Unicode NFC Normalization: All natural-language text fields normalize to Unicode NFC
   on ingestion so character offsets `[char_start, char_end)` align 1-to-1 across Python
   and browser UI rendering.
"""

from __future__ import annotations

import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def normalize_nfc(text: str) -> str:
    """Normalize Vietnamese text to canonical Unicode NFC form."""
    return unicodedata.normalize("NFC", text)


def utf16_code_unit_offset(nfc_text: str, codepoint_index: int) -> int:
    """Convert a Python Unicode codepoint offset into a JS/TS UTF-16 code-unit offset."""
    prefix = nfc_text[:codepoint_index]
    return len(prefix.encode("utf-16-le")) // 2


class UserSegment(StrEnum):
    """Concrete customer segment classification (no ambiguous wildcard value)."""

    STANDARD = "STANDARD"
    VIP = "VIP"
    STUDENT = "STUDENT"
    MERCHANT_PARTNER = "MERCHANT_PARTNER"


class LinkedBankStatus(StrEnum):
    """Customer bank-account linkage state."""

    NONE = "NONE"
    LINKED_EXISTING = "LINKED_EXISTING"
    LINKED_FIRST_TIME = "LINKED_FIRST_TIME"


class TxStatus(StrEnum):
    """Lifecycle outcome of a transaction event."""

    SUCCESS = "SUCCESS"
    CANCELLED = "CANCELLED"
    REFUNDED_FULL = "REFUNDED_FULL"
    REFUNDED_PARTIAL = "REFUNDED_PARTIAL"


class TxCategory(StrEnum):
    """Payment service / merchant category code (MCC group)."""

    ECOMMERCE = "ECOMMERCE"
    FNB = "FNB"
    SUPERMARKET = "SUPERMARKET"
    MOVIE = "MOVIE"
    BILL_ELECTRIC = "BILL_ELECTRIC"
    BILL_WATER = "BILL_WATER"
    TELECOM_TOPUP = "TELECOM_TOPUP"
    P2P_TRANSFER = "P2P_TRANSFER"


class PaymentSource(StrEnum):
    """Funding instrument used at checkout."""

    MOMO_WALLET = "MOMO_WALLET"
    POSTPAID_WALLET = "POSTPAID_WALLET"
    LINKED_BANK = "LINKED_BANK"
    CREDIT_CARD = "CREDIT_CARD"


class OrderSequenceMode(StrEnum):
    """How 'first order' or order sequence eligibility is evaluated over user history.

    - ALL_QUALIFYING: Every qualifying order is eligible (subject to usage/budget caps).
    - FIRST_QUALIFYING: The first order that satisfies all eligibility conditions wins;
      earlier non-qualifying orders do NOT burn eligibility.
    - FIRST_SUCCESSFUL_TX: Only the user's very first paid (`status != CANCELLED`) order
      is inspected. If it fails threshold/category/etc., all subsequent orders earn 0 VND.
    - FIRST_ATTEMPTED_TX: Only `tx_index == 1` (including `CANCELLED` orders!) is
      inspected; cancelling order #1 permanently burns new-order eligibility.
    - EXACT_NTH_SUCCESSFUL_TX: Only the exact N-th paid (`status != CANCELLED`) order
      in history is eligible.
    """

    ALL_QUALIFYING = "ALL_QUALIFYING"
    FIRST_QUALIFYING = "FIRST_QUALIFYING"
    FIRST_SUCCESSFUL_TX = "FIRST_SUCCESSFUL_TX"
    FIRST_ATTEMPTED_TX = "FIRST_ATTEMPTED_TX"
    EXACT_NTH_SUCCESSFUL_TX = "EXACT_NTH_SUCCESSFUL_TX"


class AmountBasis(StrEnum):
    """Monetary base used for threshold comparison or percentage reward calculation."""

    GROSS = "GROSS"
    NET_EXCL_SHIPPING = "NET_EXCL_SHIPPING"
    NET_INCL_SHIPPING = "NET_INCL_SHIPPING"


class ComparisonOp(StrEnum):
    """Threshold comparison operator (`>=` vs `>`)."""

    GTE = "GTE"
    GT = "GT"


class TimeReferenceMode(StrEnum):
    """Timestamp used to evaluate campaign day/hour window and daily cap."""

    CREATED_TIME = "CREATED_TIME"
    PAID_TIME = "PAID_TIME"


class RewardType(StrEnum):
    """Formula structure for single-transaction payout."""

    FIXED = "FIXED"
    PERCENTAGE = "PERCENTAGE"
    TIERED = "TIERED"


class RoundingMode(StrEnum):
    """Integer VND rounding rule for percentage payouts (`rate_bps / 10_000`)."""

    FLOOR = "FLOOR"
    ROUND_HALF_UP = "ROUND_HALF_UP"
    FLOOR_THOUSAND = "FLOOR_THOUSAND"


class MonetaryCapBehavior(StrEnum):
    """Behavior when a transaction's reward exceeds remaining per-user monetary budget."""

    CLIP = "CLIP"
    REJECT_IF_EXCEEDS = "REJECT_IF_EXCEEDS"


class ClawbackPolicy(StrEnum):
    """Post-settlement reward adjustment when an order is fully or partially refunded.

    - NONE_KEEP_ALL: No clawback even on full/partial refund (severe promo exploit).
    - CLAWBACK_FULL_REFUND_ONLY: Full refund revokes reward to 0, but partial refund
      keeps 100% of initial reward (classic partial-return voucher exploit).
    - FULL_CLAWBACK_ANY_REFUND: Any full or partial refund revokes 100% of reward to 0.
    - RECOMPUTE_ON_REMAINING: Full refund -> 0; partial refund recomputes threshold and
      reward formula on remaining order value (`basis - refund_amount`).
    """

    NONE_KEEP_ALL = "NONE_KEEP_ALL"
    CLAWBACK_FULL_REFUND_ONLY = "CLAWBACK_FULL_REFUND_ONLY"
    FULL_CLAWBACK_ANY_REFUND = "FULL_CLAWBACK_ANY_REFUND"
    RECOMPUTE_ON_REMAINING = "RECOMPUTE_ON_REMAINING"


class QuotaConsumptionMode(StrEnum):
    """Whether usage/monetary caps are restored if a transaction's reward is clawed back."""

    CONSUME_ON_PAID_NO_RESTORE = "CONSUME_ON_PAID_NO_RESTORE"
    RESTORE_ON_FULL_CLAWBACK = "RESTORE_ON_FULL_CLAWBACK"


class CoverageTier(StrEnum):
    """3-color semantic coverage classification for natural-language T&C clauses."""

    FORMALIZED = "FORMALIZED"
    AMBIGUOUS = "AMBIGUOUS"
    UNMODELED = "UNMODELED"


FieldValueOrigin = Literal[
    "EXTRACTED_FROM_TEXT",
    "USER_CONFIRMED",
    "TECHNICAL_DEFAULT",
    "UNMODELED",
]

CompilationDegradedReason = Literal[
    "NO_PROVIDER",
    "INVALID_JSON",
    "QUOTA_EXHAUSTED",
    "PROVIDER_TIMEOUT",
    "PROVIDER_UNAVAILABLE",
    "SCHEMA_GUARD",
]


class FieldGroundingItem(BaseModel):
    """Provenance record distinguishing extracted, user-confirmed, default, and unmodeled fields."""

    model_config = ConfigDict(extra="forbid")

    field_path: str = Field(
        description=(
            "Đường dẫn trường trong CampaignSpec "
            "(ví dụ reward.fixed_amount, eligibility.min_amount)."
        )
    )
    origin: FieldValueOrigin = Field(
        description=(
            "Nguồn gốc giá trị: EXTRACTED_FROM_TEXT / USER_CONFIRMED / "
            "TECHNICAL_DEFAULT / UNMODELED."
        )
    )
    clause_id: str | None = Field(
        default=None,
        description="Mã mệnh đề nguồn trong clause_coverage nếu trích từ văn bản.",
    )
    source_excerpt: str | None = Field(
        default=None,
        description="Đoạn trích nguyên văn tiếng Việt làm căn cứ cho giá trị này.",
    )


class DiscrepancyRiskType(StrEnum):
    """Business & security classification when Promise != System Configuration."""

    EQUIVALENT = "EQUIVALENT"
    BROKEN_PROMISE = "BROKEN_PROMISE"
    PROMO_EXPLOIT = "PROMO_EXPLOIT"
    BIDIRECTIONAL_MISMATCH = "BIDIRECTIONAL_MISMATCH"


ALL_CATEGORIES: tuple[TxCategory, ...] = tuple(TxCategory)
ALL_PAYMENT_SOURCES: tuple[PaymentSource, ...] = tuple(PaymentSource)


class CustomerProfile(BaseModel):
    """Dimension 1: Customer account attributes evaluated at campaign runtime."""

    model_config = ConfigDict(extra="forbid")

    is_new_user: bool = Field(
        default=True,
        description="Khách hàng mới lần đầu sử dụng dịch vụ / chiến dịch.",
        json_schema_extra={"vi_label": "Khách hàng mới", "vi_group": "Hồ sơ khách hàng"},
    )
    kyc_verified: bool = Field(
        default=True,
        description="Tài khoản đã định danh eKYC / sinh trắc học.",
        json_schema_extra={"vi_label": "Đã xác thực eKYC", "vi_group": "Hồ sơ khách hàng"},
    )
    linked_bank_status: LinkedBankStatus = Field(
        default=LinkedBankStatus.LINKED_EXISTING,
        description="Trạng thái liên kết tài khoản ngân hàng.",
        json_schema_extra={"vi_label": "Trạng thái liên kết NH", "vi_group": "Hồ sơ khách hàng"},
    )
    segment: UserSegment = Field(
        default=UserSegment.STANDARD,
        description="Phân khúc khách hàng.",
        json_schema_extra={"vi_label": "Phân khúc khách hàng", "vi_group": "Hồ sơ khách hàng"},
    )


class TxEvent(BaseModel):
    """Dimensions 2-5: Single transaction event in a chronological customer history."""

    model_config = ConfigDict(extra="forbid")

    tx_index: Annotated[int, Field(ge=1, le=10)] = Field(
        default=1,
        description="Số thứ tự giao dịch theo thời gian tạo đơn (1..K).",
        json_schema_extra={"vi_label": "Thứ tự đơn", "vi_group": "Giao dịch"},
    )
    created_day: Annotated[int, Field(ge=0, le=30)] = Field(
        default=0,
        description="Ngày tạo đơn tính từ ngày mở chiến dịch (0 = ngày đầu tiên).",
        json_schema_extra={"vi_label": "Ngày tạo đơn", "vi_group": "Thời gian"},
    )
    created_minute: Annotated[int, Field(ge=0, le=1439)] = Field(
        default=720,
        description="Phút trong ngày lúc tạo đơn (0 = 00:00, 720 = 12:00, 1439 = 23:59).",
        json_schema_extra={"vi_label": "Phút tạo đơn (0-1439)", "vi_group": "Thời gian"},
    )
    payment_lag_minutes: Annotated[int, Field(ge=0, le=180)] = Field(
        default=0,
        description="Độ trễ (phút) từ lúc tạo đơn đến khi thanh toán thành công.",
        json_schema_extra={"vi_label": "Độ trễ thanh toán (phút)", "vi_group": "Thời gian"},
    )
    gross_amount: Annotated[int, Field(ge=1_000, le=100_000_000)] = Field(
        default=200_000,
        description="Tổng tiền hàng gốc chưa trừ giảm giá phụ (VNĐ).",
        json_schema_extra={"vi_label": "Giá trị đơn gốc (VNĐ)", "vi_group": "Số tiền"},
    )
    other_discount: Annotated[int, Field(ge=0, le=100_000_000)] = Field(
        default=0,
        description="Giảm giá từ mã shop / ưu đãi trước thanh toán (VNĐ).",
        json_schema_extra={"vi_label": "Giảm giá phụ / mã shop (VNĐ)", "vi_group": "Số tiền"},
    )
    shipping_fee: Annotated[int, Field(ge=0, le=1_000_000)] = Field(
        default=0,
        description="Phí vận chuyển (VNĐ).",
        json_schema_extra={"vi_label": "Phí giao hàng (VNĐ)", "vi_group": "Số tiền"},
    )
    category: TxCategory = Field(
        default=TxCategory.ECOMMERCE,
        description="Danh mục dịch vụ / ngành hàng của giao dịch.",
        json_schema_extra={"vi_label": "Danh mục dịch vụ", "vi_group": "Phạm vi"},
    )
    payment_source: PaymentSource = Field(
        default=PaymentSource.MOMO_WALLET,
        description="Nguồn tiền dùng để thanh toán.",
        json_schema_extra={"vi_label": "Nguồn tiền thanh toán", "vi_group": "Phạm vi"},
    )
    merchant_whitelisted: bool = Field(
        default=True,
        description="Giao dịch thực hiện tại đối tác nằm trong danh sách áp dụng.",
        json_schema_extra={"vi_label": "Đối tác thuộc danh sách", "vi_group": "Phạm vi"},
    )
    has_other_promo: bool = Field(
        default=False,
        description="Khách đang áp dụng đồng thời một chương trình ưu đãi khác trên ví.",
        json_schema_extra={"vi_label": "Dùng kèm ưu đãi khác", "vi_group": "Phạm vi"},
    )
    status: TxStatus = Field(
        default=TxStatus.SUCCESS,
        description="Trạng thái vòng đời cuối cùng của đơn hàng.",
        json_schema_extra={"vi_label": "Trạng thái đơn", "vi_group": "Vòng đời đơn"},
    )
    refund_amount: Annotated[int, Field(ge=0, le=100_000_000)] = Field(
        default=0,
        description=(
            "Số tiền hàng được hoàn trả lại cho khách (VNĐ, tính trên phần tiền hàng thực trả)."
        ),
        json_schema_extra={"vi_label": "Số tiền hoàn trả (VNĐ)", "vi_group": "Vòng đời đơn"},
    )
    refund_lag_minutes: Annotated[int, Field(ge=0, le=43_200)] = Field(
        default=0,
        description=(
            "Độ trễ (phút) từ lúc thanh toán đến lúc hoàn trả hoàn tất "
            "(0 = hoàn ngay sau thanh toán; >0 cho phép mô phỏng hoàn tiền xen kẽ giữa các đơn)."
        ),
        json_schema_extra={"vi_label": "Độ trễ hoàn tiền (phút)", "vi_group": "Vòng đời đơn"},
    )

    @property
    def net_excl_shipping(self) -> int:
        """Net merchandise amount paid after pre-checkout discounts, excluding shipping."""
        return self.gross_amount - self.other_discount

    @property
    def net_incl_shipping(self) -> int:
        """Total checkout payment including shipping fee."""
        return self.gross_amount - self.other_discount + self.shipping_fee

    @property
    def created_abs_minute(self) -> int:
        """Minutes elapsed from campaign epoch at order creation."""
        return self.created_day * 1440 + self.created_minute

    @property
    def paid_abs_minute(self) -> int:
        """Minutes elapsed from campaign epoch at payment completion."""
        return self.created_abs_minute + self.payment_lag_minutes

    @property
    def refund_abs_minute(self) -> int:
        """Minutes elapsed from campaign epoch when refund settles."""
        return self.paid_abs_minute + self.refund_lag_minutes

    @property
    def paid_day(self) -> int:
        """Day index at payment completion."""
        return self.paid_abs_minute // 1440

    @property
    def paid_minute(self) -> int:
        """Minute-of-day (0..1439) at payment completion."""
        return self.paid_abs_minute % 1440

    def amount_for_basis(self, basis: AmountBasis) -> int:
        """Return initial pre-refund transaction value under the requested `AmountBasis`."""
        if basis == AmountBasis.GROSS:
            return self.gross_amount
        if basis == AmountBasis.NET_EXCL_SHIPPING:
            return self.net_excl_shipping
        return self.net_incl_shipping

    def remaining_amount_for_basis(self, basis: AmountBasis) -> int:
        """Return effective transaction value remaining after `refund_amount`.

        Note: `refund_amount` reduces merchandise value (`gross` and `net_excl_shipping`)
        equally by the refunded merchandise amount, floored at 0. On `REFUNDED_FULL`,
        remaining value across all bases is strictly 0.
        """
        if self.status == TxStatus.REFUNDED_FULL or self.status == TxStatus.CANCELLED:
            return 0
        if basis == AmountBasis.GROSS:
            return max(0, self.gross_amount - self.refund_amount)
        if basis == AmountBasis.NET_EXCL_SHIPPING:
            return max(0, self.net_excl_shipping - self.refund_amount)
        return max(0, self.net_incl_shipping - self.refund_amount)

    @model_validator(mode="after")
    def _validate_lifecycle_invariants(self) -> TxEvent:
        if self.other_discount > self.gross_amount:
            raise ValueError("other_discount cannot exceed gross_amount.")
        net_merch = self.gross_amount - self.other_discount
        if self.status == TxStatus.CANCELLED:
            if self.payment_lag_minutes != 0:
                raise ValueError("CANCELLED order must have payment_lag_minutes == 0.")
            if self.refund_amount != 0:
                raise ValueError("CANCELLED order must have refund_amount == 0.")
            if self.refund_lag_minutes != 0:
                raise ValueError("CANCELLED order must have refund_lag_minutes == 0.")
        elif self.status == TxStatus.SUCCESS:
            if self.refund_amount != 0:
                raise ValueError("SUCCESS order must have refund_amount == 0.")
            if self.refund_lag_minutes != 0:
                raise ValueError("SUCCESS order must have refund_lag_minutes == 0.")
        elif self.status == TxStatus.REFUNDED_FULL:
            if net_merch <= 0:
                raise ValueError("REFUNDED_FULL requires positive net merchandise paid.")
            if self.refund_amount != net_merch:
                raise ValueError(
                    f"REFUNDED_FULL must have refund_amount == net_excl_shipping ({net_merch})."
                )
        elif self.status == TxStatus.REFUNDED_PARTIAL:
            if net_merch < 2:
                raise ValueError("REFUNDED_PARTIAL requires net_excl_shipping >= 2 VND.")
            if not (0 < self.refund_amount < net_merch):
                raise ValueError(
                    f"REFUNDED_PARTIAL requires 0 < refund_amount < net_excl_shipping "
                    f"({net_merch})."
                )
        return self


def validate_chronological_history(history: list[TxEvent]) -> list[TxEvent]:
    """Verify `tx_index == 1..K` and monotonic `created_abs_minute`."""
    for idx, ev in enumerate(history, start=1):
        if ev.tx_index != idx:
            raise ValueError(f"Expected tx_index={idx}, got {ev.tx_index}.")
        if idx > 1 and ev.created_abs_minute < history[idx - 2].created_abs_minute:
            raise ValueError("Transaction history must be non-decreasing in created_abs_minute.")
    return history


class EligibilityRule(BaseModel):
    """Customer, transaction, sequence, and time-window eligibility conditions."""

    model_config = ConfigDict(extra="forbid")

    require_new_user: bool = Field(
        default=False,
        description="Chỉ áp dụng cho khách hàng mới.",
        json_schema_extra={
            "vi_label": "Yêu cầu khách hàng mới",
            "vi_group": "Điều kiện khách hàng",
        },
    )
    require_kyc: bool = Field(
        default=False,
        description="Yêu cầu tài khoản đã xác thực eKYC.",
        json_schema_extra={"vi_label": "Bắt buộc đã eKYC", "vi_group": "Điều kiện khách hàng"},
    )
    allowed_linked_bank_statuses: list[LinkedBankStatus] = Field(
        default_factory=lambda: list(LinkedBankStatus),
        min_length=1,
        description="Các trạng thái liên kết ngân hàng được chấp nhận.",
        json_schema_extra={
            "vi_label": "Trạng thái liên kết NH hợp lệ",
            "vi_group": "Điều kiện khách hàng",
        },
    )
    allowed_segments: list[UserSegment] = Field(
        default_factory=lambda: list(UserSegment),
        min_length=1,
        description="Phân khúc khách hàng được tham gia (ALL = không giới hạn phân khúc).",
        json_schema_extra={"vi_label": "Phân khúc hợp lệ", "vi_group": "Điều kiện khách hàng"},
    )
    order_sequence_mode: OrderSequenceMode = Field(
        default=OrderSequenceMode.ALL_QUALIFYING,
        description="Quy tắc xét thứ tự đơn hàng trong lịch sử khách hàng.",
        json_schema_extra={"vi_label": "Quy tắc thứ tự đơn hàng", "vi_group": "Thứ tự & Ngưỡng"},
    )
    exact_nth_order: Annotated[int, Field(ge=1, le=5)] = Field(
        default=1,
        description="Số thứ tự đơn cụ thể khi dùng EXACT_NTH_SUCCESSFUL_TX.",
        json_schema_extra={"vi_label": "Đơn thành công thứ N", "vi_group": "Thứ tự & Ngưỡng"},
    )
    min_amount: Annotated[int, Field(ge=0, le=100_000_000)] = Field(
        default=0,
        description="Giá trị giao dịch tối thiểu để hưởng ưu đãi (VNĐ).",
        json_schema_extra={
            "vi_label": "Ngưỡng tiền tối thiểu (VNĐ)",
            "vi_group": "Thứ tự & Ngưỡng",
        },
    )
    threshold_op: ComparisonOp = Field(
        default=ComparisonOp.GTE,
        description="Toán tử so sánh ngưỡng tiền (`GTE`: từ X trở lên, `GT`: trên X).",
        json_schema_extra={
            "vi_label": "Kiểu so sánh ngưỡng (>= hay >)",
            "vi_group": "Thứ tự & Ngưỡng",
        },
    )
    threshold_basis: AmountBasis = Field(
        default=AmountBasis.NET_EXCL_SHIPPING,
        description="Cơ sở tiền dùng để xét ngưỡng tối thiểu.",
        json_schema_extra={"vi_label": "Tính ngưỡng dựa trên", "vi_group": "Thứ tự & Ngưỡng"},
    )
    allowed_categories: list[TxCategory] = Field(
        default_factory=lambda: list(ALL_CATEGORIES),
        min_length=1,
        description="Danh sách danh mục dịch vụ được phép hưởng ưu đãi.",
        json_schema_extra={"vi_label": "Danh mục được áp dụng", "vi_group": "Phạm vi giao dịch"},
    )
    allowed_payment_sources: list[PaymentSource] = Field(
        default_factory=lambda: list(ALL_PAYMENT_SOURCES),
        min_length=1,
        description="Danh sách nguồn tiền thanh toán được áp dụng.",
        json_schema_extra={"vi_label": "Nguồn tiền hợp lệ", "vi_group": "Phạm vi giao dịch"},
    )
    require_partner_whitelist: bool = Field(
        default=False,
        description="Chỉ áp dụng tại cửa hàng / đối tác nằm trong danh sách chỉ định.",
        json_schema_extra={"vi_label": "Chỉ đối tác chỉ định", "vi_group": "Phạm vi giao dịch"},
    )
    allow_stacking_other_promos: bool = Field(
        default=True,
        description="Cho phép áp dụng đồng thời với chương trình khuyến mãi khác.",
        json_schema_extra={"vi_label": "Cho phép gộp ưu đãi khác", "vi_group": "Phạm vi giao dịch"},
    )
    time_reference_mode: TimeReferenceMode = Field(
        default=TimeReferenceMode.PAID_TIME,
        description="Mốc thời gian dùng để xét hạn chiến dịch và khung giờ.",
        json_schema_extra={"vi_label": "Mốc thời gian ghi nhận", "vi_group": "Khung thời gian"},
    )
    start_day: Annotated[int, Field(ge=0, le=30)] = Field(
        default=0,
        description="Ngày bắt đầu hiệu lực chiến dịch.",
        json_schema_extra={"vi_label": "Từ ngày (0..30)", "vi_group": "Khung thời gian"},
    )
    end_day: Annotated[int, Field(ge=0, le=30)] = Field(
        default=30,
        description="Ngày kết thúc chiến dịch.",
        json_schema_extra={"vi_label": "Đến ngày (0..30)", "vi_group": "Khung thời gian"},
    )
    end_day_inclusive: bool = Field(
        default=True,
        description=(
            "Nếu True: tính đến hết 23:59 của end_day; "
            "nếu False: kết thúc lúc 00:00 đầu ngày end_day."
        ),
        json_schema_extra={"vi_label": "Bao gồm trọn ngày kết thúc", "vi_group": "Khung thời gian"},
    )
    daily_window_start_minute: Annotated[int, Field(ge=0, le=1439)] = Field(
        default=0,
        description="Phút bắt đầu khung giờ ưu đãi mỗi ngày (ví dụ 720 = 12:00).",
        json_schema_extra={
            "vi_label": "Giờ bắt đầu trong ngày (phút)",
            "vi_group": "Khung thời gian",
        },
    )
    daily_window_end_minute: Annotated[int, Field(ge=0, le=1439)] = Field(
        default=1439,
        description="Phút kết thúc khung giờ ưu đãi mỗi ngày (ví dụ 780 = 13:00).",
        json_schema_extra={
            "vi_label": "Giờ kết thúc trong ngày (phút)",
            "vi_group": "Khung thời gian",
        },
    )
    end_minute_inclusive: bool = Field(
        default=True,
        description="Phút kết thúc khung giờ có được tính hợp lệ hay không.",
        json_schema_extra={"vi_label": "Tính cả phút kết thúc", "vi_group": "Khung thời gian"},
    )

    @model_validator(mode="after")
    def _validate_windows(self) -> EligibilityRule:
        if self.end_day < self.start_day:
            raise ValueError("end_day must be >= start_day.")
        if not self.end_day_inclusive and self.end_day == self.start_day:
            raise ValueError("Empty day range: end_day == start_day with end_day_inclusive=False.")
        if self.daily_window_end_minute < self.daily_window_start_minute:
            raise ValueError("daily_window_end_minute must be >= daily_window_start_minute.")
        if (
            not self.end_minute_inclusive
            and self.daily_window_end_minute == self.daily_window_start_minute
        ):
            raise ValueError("Empty daily minute window.")
        return self


class TierBracket(BaseModel):
    """Single slab in a progressive/tiered cashback schedule."""

    model_config = ConfigDict(extra="forbid")

    min_amount: Annotated[int, Field(ge=0, le=100_000_000)] = Field(
        description="Mức ngưỡng bắt đầu của bậc thưởng (VNĐ)."
    )
    threshold_op: ComparisonOp = Field(
        default=ComparisonOp.GTE,
        description="Toán tử so sánh ngưỡng bậc (`GTE` hoặc `GT`).",
    )
    tier_reward_type: Literal["FIXED", "PERCENTAGE"] = Field(
        default="FIXED",
        description="Bậc thưởng trả số tiền cố định hay theo phần trăm.",
    )
    fixed_amount: Annotated[int, Field(ge=0, le=50_000_000)] = Field(
        default=0,
        description="Số tiền thưởng cố định của bậc (VNĐ).",
    )
    rate_bps: Annotated[int, Field(ge=0, le=10_000)] = Field(
        default=0,
        description="Tỷ lệ thưởng của bậc tính bằng basis points (100 bps = 1%).",
    )
    tier_cap: Annotated[int | None, Field(ge=0, le=50_000_000)] = Field(
        default=None,
        description="Trần thưởng tối đa riêng của bậc này (nếu có).",
    )


class RewardFormula(BaseModel):
    """Dimension 6: Single-transaction reward calculation formula."""

    model_config = ConfigDict(extra="forbid")

    reward_type: RewardType = Field(
        default=RewardType.FIXED,
        description="Kiểu công thức tính tiền hoàn / giảm giá.",
        json_schema_extra={"vi_label": "Loại công thức thưởng", "vi_group": "Công thức thưởng"},
    )
    fixed_amount: Annotated[int, Field(ge=0, le=50_000_000)] = Field(
        default=20_000,
        description="Số tiền hoàn cố định mỗi giao dịch đạt chuẩn (VNĐ).",
        json_schema_extra={
            "vi_label": "Số tiền thưởng cố định (VNĐ)",
            "vi_group": "Công thức thưởng",
        },
    )
    rate_bps: Annotated[int, Field(ge=0, le=10_000)] = Field(
        default=0,
        description="Tỷ lệ hoàn tiền theo basis points (ví dụ 500 = 5%, 1000 = 10%).",
        json_schema_extra={"vi_label": "Tỷ lệ % (bps, 100 = 1%)", "vi_group": "Công thức thưởng"},
    )
    reward_basis: AmountBasis = Field(
        default=AmountBasis.NET_EXCL_SHIPPING,
        description="Cơ sở tiền dùng để nhân phần trăm hoặc xét bậc thưởng.",
        json_schema_extra={"vi_label": "Cơ sở tính % / bậc thưởng", "vi_group": "Công thức thưởng"},
    )
    rounding_mode: RoundingMode = Field(
        default=RoundingMode.FLOOR,
        description="Quy tắc làm tròn tiền lẻ VNĐ khi nhân phần trăm.",
        json_schema_extra={"vi_label": "Quy tắc làm tròn VNĐ", "vi_group": "Công thức thưởng"},
    )
    per_tx_cap: Annotated[int | None, Field(ge=0, le=50_000_000)] = Field(
        default=None,
        description="Số tiền thưởng tối đa cho 1 giao dịch (VNĐ, None = không giới hạn).",
        json_schema_extra={"vi_label": "Trần thưởng mỗi đơn (VNĐ)", "vi_group": "Công thức thưởng"},
    )
    cap_at_net_paid: bool = Field(
        default=False,
        description="Giới hạn tiền hoàn không vượt quá số tiền hàng khách thực trả.",
        json_schema_extra={
            "vi_label": "Không vượt quá tiền thực trả",
            "vi_group": "Công thức thưởng",
        },
    )
    tiers: list[TierBracket] = Field(
        default_factory=list,
        max_length=6,
        description="Danh sách bậc thưởng tăng dần khi `reward_type == TIERED`.",
        json_schema_extra={"vi_label": "Các bậc thưởng lũy tiến", "vi_group": "Công thức thưởng"},
    )

    @model_validator(mode="after")
    def _validate_formula(self) -> RewardFormula:
        if self.reward_type == RewardType.TIERED:
            if not self.tiers:
                raise ValueError("tiers must be non-empty when reward_type == TIERED.")
            for i in range(1, len(self.tiers)):
                if self.tiers[i].min_amount <= self.tiers[i - 1].min_amount:
                    raise ValueError("tiers must have strictly increasing min_amount.")
        return self


class CapAndLifecyclePolicy(BaseModel):
    """Dimension 7: Cumulative usage caps, monetary caps, and refund clawback rules."""

    model_config = ConfigDict(extra="forbid")

    max_uses_per_day: Annotated[int | None, Field(ge=1, le=20)] = Field(
        default=None,
        description="Số lần hưởng ưu đãi tối đa mỗi ngày trên 1 khách hàng.",
        json_schema_extra={"vi_label": "Giới hạn lượt / ngày", "vi_group": "Giới hạn & Hoàn hủy"},
    )
    max_uses_campaign: Annotated[int | None, Field(ge=1, le=50)] = Field(
        default=1,
        description="Tổng số lần hưởng ưu đãi tối đa toàn chiến dịch trên 1 khách hàng.",
        json_schema_extra={
            "vi_label": "Giới hạn lượt / chiến dịch",
            "vi_group": "Giới hạn & Hoàn hủy",
        },
    )
    max_total_reward_per_user: Annotated[int | None, Field(ge=0, le=100_000_000)] = Field(
        default=None,
        description=(
            "Tổng tiền thưởng tích lũy tối đa cho mỗi khách hàng trong toàn chiến dịch (VNĐ)."
        ),
        json_schema_extra={
            "vi_label": "Trần tổng tiền / khách (VNĐ)",
            "vi_group": "Giới hạn & Hoàn hủy",
        },
    )
    monetary_cap_behavior: MonetaryCapBehavior = Field(
        default=MonetaryCapBehavior.CLIP,
        description="Xử lý khi phần thưởng đơn mới vượt quá trần tổng tiền còn lại của khách.",
        json_schema_extra={
            "vi_label": "Cách xử lý chạm trần tổng",
            "vi_group": "Giới hạn & Hoàn hủy",
        },
    )
    clawback_policy: ClawbackPolicy = Field(
        default=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
        description=(
            "Chính sách thu hồi / tính lại tiền thưởng khi khách hoàn tiền 1 phần hoặc toàn bộ."
        ),
        json_schema_extra={
            "vi_label": "Chính sách thu hồi khi hoàn đơn",
            "vi_group": "Giới hạn & Hoàn hủy",
        },
    )
    quota_consumption_mode: QuotaConsumptionMode = Field(
        default=QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE,
        description=(
            "Có hoàn lại lượt dùng và hạn mức nếu khoản thưởng đơn trước bị thu hồi hết hay không."
        ),
        json_schema_extra={
            "vi_label": "Hoàn lượt khi thu hồi thưởng",
            "vi_group": "Giới hạn & Hoàn hủy",
        },
    )


class ClauseCoverageItem(BaseModel):
    """Metadata mapping a natural-language T&C clause to the 3-Color Coverage Map."""

    model_config = ConfigDict(extra="forbid")

    clause_id: str = Field(description="Định danh duy nhất của mệnh đề (c1, c2...).")
    char_start: Annotated[int, Field(ge=0)] = Field(description="Vị trí ký tự bắt đầu (NFC).")
    char_end: Annotated[int, Field(ge=0)] = Field(description="Vị trí ký tự kết thúc (NFC).")
    utf16_start: Annotated[int, Field(ge=0)] = Field(
        default=0,
        description="Vị trí UTF-16 bắt đầu cho JavaScript String.slice() (an toàn với emoji).",
    )
    utf16_end: Annotated[int, Field(ge=0)] = Field(
        default=0,
        description="Vị trí UTF-16 kết thúc cho JavaScript String.slice() (an toàn với emoji).",
    )
    text: str = Field(description="Nguyên văn mệnh đề tiếng Việt.")
    tier: CoverageTier = Field(description=" Phân tầng màu: FORMALIZED / AMBIGUOUS / UNMODELED.")
    mapped_paths: list[str] = Field(
        default_factory=list,
        description="Danh sách đường dẫn thuộc tính trong CampaignSpec tương ứng.",
    )
    formal_summary: str = Field(
        default="",
        description="Biểu thức tóm tắt toán học hiển thị khi di chuột vào mệnh đề xanh.",
    )
    warning_note: str | None = Field(
        default=None,
        description="Cảnh báo tích hợp ngoài cho mệnh đề màu cam (UNMODELED) hoặc câu hỏi mơ hồ.",
    )

    @field_validator("text")
    @classmethod
    def _norm_text(cls, v: str) -> str:
        return normalize_nfc(v)

    @model_validator(mode="after")
    def _check_span(self) -> ClauseCoverageItem:
        if self.char_end < self.char_start:
            raise ValueError("char_end must be >= char_start.")
        return self


class CampaignSpec(BaseModel):
    """Complete formal specification (`PromoIR`) of a promotion or cashback policy."""

    model_config = ConfigDict(extra="forbid")
    compilation_degraded: bool = Field(
        default=False,
        description="Bộ quy tắc dự phòng đã được dùng khi AI không phản hồi. Cần người duyệt.",
    )
    compilation_degraded_reason: CompilationDegradedReason | None = Field(
        default=None,
        description=(
            "Nguyên nhân cụ thể khi phải chuyển sang quy tắc dự phòng "
            "(hết quota, JSON lỗi, timeout, thiếu provider)."
        ),
    )

    campaign_id: str = Field(
        default="camp-default",
        min_length=1,
        max_length=80,
        description="Mã định danh chiến dịch.",
    )
    campaign_name: str = Field(
        default="Chiến dịch hoàn tiền",
        min_length=1,
        max_length=200,
        description="Tên chương trình khuyến mãi.",
    )
    source_text: str | None = Field(
        default=None,
        description="Nguyên văn thể lệ tiếng Việt (nếu biên dịch từ ngôn ngữ tự nhiên).",
    )
    source_conflict_resolutions: dict[
        Literal[
            "CONFLICT_USER_ELIGIBILITY",
            "CONFLICT_REWARD_CAP",
            "CONFLICT_FIXED_REWARD_CAP",
        ],
        Literal["A", "B"],
    ] = Field(
        default_factory=dict,
        description="Lựa chọn đã chốt của người duyệt cho mâu thuẫn trong nguyên văn.",
    )
    eligibility: EligibilityRule = Field(default_factory=EligibilityRule)
    reward: RewardFormula = Field(default_factory=RewardFormula)
    caps_and_lifecycle: CapAndLifecyclePolicy = Field(default_factory=CapAndLifecyclePolicy)
    clause_coverage: list[ClauseCoverageItem] = Field(
        default_factory=list,
        description="Bản đồ phủ ngữ nghĩa 3 màu (khi biên dịch từ văn bản).",
    )
    unmodeled_clauses: list[str] = Field(
        default_factory=list,
        description="Các điều khoản mở nằm ngoài phạm vi cấu hình toán học.",
    )
    field_grounding: list[FieldGroundingItem] = Field(
        default_factory=list,
        description=(
            "Căn cứ nguồn gốc từng trường (trích từ văn bản / người dùng xác nhận / "
            "mặc định kỹ thuật / ngoài mô hình)."
        ),
    )
    promise_scope_max_amount_exclusive: Annotated[int | None, Field(ge=1, le=100_000_000)] = Field(
        default=None,
        description=(
            "Giới hạn trên loại trừ khi thể lệ chỉ cam kết cho đơn dưới mức này "
            "(ví dụ 'Đơn dưới 100.000đ được hoàn 0đ')."
        ),
    )

    @field_validator("campaign_name")
    @classmethod
    def _norm_name(cls, v: str) -> str:
        return normalize_nfc(v)

    @field_validator("source_text")
    @classmethod
    def _norm_source(cls, v: str | None) -> str | None:
        return normalize_nfc(v) if v is not None else None


class TxPayoutStep(BaseModel):
    """Detailed deterministic audit log for one transaction in `ReferenceInterpreter`."""

    model_config = ConfigDict(extra="forbid")

    tx_index: int
    status: TxStatus
    eligible_at_checkout: bool
    initial_granted_reward: int = Field(
        ge=0, description="Tiền thưởng cấp ngay lúc thanh toán thành công (trước khi xét hoàn đơn)."
    )
    clawed_back_amount: int = Field(ge=0, description="Số tiền thưởng bị thu hồi do hoàn trả hàng.")
    final_net_reward: int = Field(
        ge=0, description="Số tiền thưởng thực tế khách giữ được ở cuối vòng đời đơn."
    )
    rejection_or_adjustment_reasons: list[str] = Field(default_factory=list)


class PayoutTrace(BaseModel):
    """Full evaluation trace of a `CampaignSpec` over `(CustomerProfile, list[TxEvent])`."""

    model_config = ConfigDict(extra="forbid")

    total_initial_granted: int = Field(ge=0)
    total_clawed_back: int = Field(ge=0)
    total_final_reward: int = Field(ge=0)
    steps: list[TxPayoutStep]


class CounterexampleWitness(BaseModel):
    """Minimal, human-readable counterexample proving `PromiseSpec != ConfigSpec`."""

    model_config = ConfigDict(extra="forbid")

    direction: Literal["BROKEN_PROMISE", "PROMO_EXPLOIT"] = Field(
        description="BROKEN_PROMISE khi Thể lệ > Cấu hình; PROMO_EXPLOIT khi Cấu hình > Thể lệ."
    )
    customer: CustomerProfile
    transactions: list[TxEvent]
    promise_trace: PayoutTrace
    config_trace: PayoutTrace
    delta_vnd: int = Field(
        description="Chênh lệch tổng tiền thực nhận = promise_final - config_final (VNĐ)."
    )
    verified_by_python_oracle: bool = Field(
        description="Cờ xác nhận đã chạy kiểm chứng chéo độc lập trên ReferenceInterpreter."
    )


class EquivalenceVerificationResult(BaseModel):
    """Complete result of checking formal equivalence up to `max_tx_horizon` transactions."""

    model_config = ConfigDict(extra="forbid")

    is_equivalent: bool
    verdict_status: Literal[
        "EQUIVALENT_WITHIN_K",
        "COUNTEREXAMPLE_FOUND",
        "INCONCLUSIVE_HORIZON_EXCEEDED",
        "SOLVER_TIMEOUT_UNKNOWN",
        "INSUFFICIENT_POLICY_COMMITMENT",
    ] = "EQUIVALENT_WITHIN_K"
    horizon_sufficient_for_caps: bool = True
    required_min_horizon: int = Field(default=1, ge=1)
    soundness_notice_vi: str = ""
    risk_type: DiscrepancyRiskType
    max_tx_horizon_checked: int = Field(ge=1, le=10)
    solve_time_ms: float = Field(ge=0.0)
    broken_promise_witness: CounterexampleWitness | None = None
    promo_exploit_witness: CounterexampleWitness | None = None
