"""Universal Foreign / Legacy JSON Config Adapter (`P7.3a`).

Allows Fintech & E-commerce Engineering teams to paste existing raw configuration JSON
from MoMo-style CMS (`minTransAmt`, `cashbackRate`, `paymentSourceIds`, `refundClawbackType`),
Talon.One-style Campaign Rules (`attributes`, `effects`), or generic camelCase/snake_case
configs — mapping them deterministically into validated `CampaignSpec` (`PromoIR`) with a
transparent field-by-field audit log and unrecognized-key warnings.
"""

from __future__ import annotations

import math
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schema.promo_ir import (
    ALL_CATEGORIES,
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    ComparisonOp,
    EligibilityRule,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
)

LegacyFormatType = Literal[
    "PROMO_IR_NATIVE",
    "MOMO_CMS_CAMEL",
    "TALON_ONE_RULE",
    "GENERIC_FINTECH_JSON",
]


class FieldMappingAudit(BaseModel):
    """Audit record showing how one legacy config field mapped into `PromoIR`."""

    model_config = ConfigDict(extra="forbid")

    source_key: str
    raw_value_repr: str
    target_promo_ir_path: str
    normalized_value_repr: str
    note_vi: str


class LegacyConfigSample(BaseModel):
    """Ready-to-click sample legacy JSON payload for instant Studio testing."""

    model_config = ConfigDict(extra="forbid")

    sample_id: str
    title_vi: str
    format_type: LegacyFormatType
    paired_promise_text_vi: str
    raw_json: dict[str, object]


class LegacyConfigImportResult(BaseModel):
    """Result of adapting an external JSON configuration into `PromoIR`."""

    model_config = ConfigDict(extra="forbid")

    detected_format: LegacyFormatType
    mapped_spec: CampaignSpec
    field_mappings: list[FieldMappingAudit]
    unrecognized_keys: list[str]


_PAYMENT_CODE_MAP: dict[str | int, PaymentSource] = {
    1: PaymentSource.MOMO_WALLET,
    2: PaymentSource.LINKED_BANK,
    3: PaymentSource.CREDIT_CARD,
    4: PaymentSource.POSTPAID_WALLET,
    "1": PaymentSource.MOMO_WALLET,
    "2": PaymentSource.LINKED_BANK,
    "3": PaymentSource.CREDIT_CARD,
    "4": PaymentSource.POSTPAID_WALLET,
    "WALLET": PaymentSource.MOMO_WALLET,
    "MOMO": PaymentSource.MOMO_WALLET,
    "MOMO_WALLET": PaymentSource.MOMO_WALLET,
    "BANK": PaymentSource.LINKED_BANK,
    "BANK_LINKED": PaymentSource.LINKED_BANK,
    "LINKED_BANK": PaymentSource.LINKED_BANK,
    "CARD": PaymentSource.CREDIT_CARD,
    "CREDIT_CARD": PaymentSource.CREDIT_CARD,
    "PAYLATER": PaymentSource.POSTPAID_WALLET,
    "VI_TRA_SAU": PaymentSource.POSTPAID_WALLET,
    "POSTPAID": PaymentSource.POSTPAID_WALLET,
    "POSTPAID_WALLET": PaymentSource.POSTPAID_WALLET,
}

_CATEGORY_CODE_MAP: dict[str, TxCategory] = {
    "ECOM": TxCategory.ECOMMERCE,
    "ECOMMERCE": TxCategory.ECOMMERCE,
    "SHOPPING": TxCategory.ECOMMERCE,
    "FNB": TxCategory.FNB,
    "FOOD": TxCategory.FNB,
    "SUPERMARKET": TxCategory.SUPERMARKET,
    "GROCERY": TxCategory.SUPERMARKET,
    "MOVIE": TxCategory.MOVIE,
    "CINEMA": TxCategory.MOVIE,
    "ELECTRIC": TxCategory.BILL_ELECTRIC,
    "BILL_ELECTRIC": TxCategory.BILL_ELECTRIC,
    "WATER": TxCategory.BILL_WATER,
    "BILL_WATER": TxCategory.BILL_WATER,
    "TOPUP": TxCategory.TELECOM_TOPUP,
    "TELECOM_TOPUP": TxCategory.TELECOM_TOPUP,
    "P2P": TxCategory.P2P_TRANSFER,
    "TRANSFER": TxCategory.P2P_TRANSFER,
    "P2P_TRANSFER": TxCategory.P2P_TRANSFER,
}


def build_legacy_config_samples() -> list[LegacyConfigSample]:
    """Provide 3 realistic foreign JSON formats (MoMo CMS, Talon.One, Flash Sale JSON)."""
    return [
        LegacyConfigSample(
            sample_id="legacy-momo-cms",
            title_vi="JSON CMS Nội bộ kiểu Ví Điện Tử (camelCase + Mã nguồn tiền số)",
            format_type="MOMO_CMS_CAMEL",
            paired_promise_text_vi=(
                "Hoàn 10% tối đa 30.000đ cho khách hàng mới đã xác thực eKYC khi thanh toán "
                "đơn từ 200.000đ bằng Ví MoMo hoặc Ngân hàng liên kết. Không áp dụng Nạp điện "
                "thoại và Chuyển tiền. Tối đa 1 lần/chiến dịch."
            ),
            raw_json={
                "promoCode": "MOMO_NEWUSER_Q4",
                "promoTitle": "Hoàn 10% Bạn Mới Ví MoMo",
                "onlyNewUser": True,
                "kycLevelRequired": 2,
                "minTransAmt": 200000,
                "strictGreater": True,
                "amountBasis": "NET",
                "paymentSourceIds": [1, 2],
                "excludedServiceCodes": ["TOPUP", "P2P"],
                "cashbackRate": 0.10,
                "maxCashbackPerTx": 30000,
                "totalQuotaPerUser": 1,
                "refundClawbackType": "FULL_REFUND_ONLY",
            },
        ),
        LegacyConfigSample(
            sample_id="legacy-talon-one",
            title_vi="JSON Rule Engine Quốc tế kiểu Talon.One (conditions + effects)",
            format_type="TALON_ONE_RULE",
            paired_promise_text_vi=(
                "Khung giờ vàng 12:00 đến 13:00: Hoàn 25.000đ cho đơn ăn uống F&B từ 150.000đ "
                "thanh toán bằng Ví MoMo. Tối đa 1 lượt/ngày."
            ),
            raw_json={
                "ruleId": "talon-flash-noon",
                "ruleName": "Noon Flash Cashback 25k",
                "conditions": {
                    "minOrderValue": 150000,
                    "allowedCategories": ["FNB"],
                    "allowedPaymentChannels": ["MOMO_WALLET"],
                    "activeStartHour": 12,
                    "activeEndHour": 13,
                    "timestampSource": "PAID_TIME",
                },
                "effects": {
                    "rewardType": "FIXED",
                    "cashbackAmount": 25000,
                    "dailyLimitPerUser": 1,
                    "campaignLimitPerUser": 3,
                    "clawbackOnPartialRefund": "RECALC_REMAINING",
                },
            },
        ),
    ]


_INT_STRING_RE = re.compile(r"^[+-]?\d+$")


def _to_int(val: object, default: int = 0, *, field_name: str | None = None) -> int:
    """Strictly parse an integer field; raise `ValueError` on present but malformed values."""
    if val is None:
        return default
    label = f" `{field_name}`" if field_name else ""
    if isinstance(val, bool):
        raise ValueError(f"Trường số{label} không chấp nhận giá trị boolean: {val!r}.")
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        if not math.isfinite(val):
            raise ValueError(f"Trường số{label} chứa số không hợp lệ: {val!r}.")
        return int(round(val))
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            return default
        if _INT_STRING_RE.fullmatch(cleaned):
            return int(cleaned)
        raise ValueError(
            f"Trường số{label} chứa chuỗi không thể chuyển thành số nguyên hợp lệ: {val!r}."
        )
    raise ValueError(f"Trường số{label} có kiểu dữ liệu không hợp lệ: {val!r}.")


def _to_float(val: object, *, field_name: str | None = None) -> float | None:
    """Strictly parse a numeric rate field; return None only when absent/empty."""
    if val is None:
        return None
    label = f" `{field_name}`" if field_name else ""
    if isinstance(val, bool):
        raise ValueError(f"Trường tỷ lệ{label} không chấp nhận giá trị boolean: {val!r}.")
    if isinstance(val, (int, float)):
        fval = float(val)
        if not math.isfinite(fval):
            raise ValueError(f"Trường tỷ lệ{label} chứa số không hợp lệ: {val!r}.")
        return fval
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            return None
        try:
            fval = float(cleaned)
        except ValueError as exc:
            raise ValueError(
                f"Trường tỷ lệ{label} chứa chuỗi không thể chuyển thành số hợp lệ: {val!r}."
            ) from exc
        if not math.isfinite(fval):
            raise ValueError(f"Trường tỷ lệ{label} chứa số không hợp lệ: {val!r}.")
        return fval
    raise ValueError(f"Trường tỷ lệ{label} có kiểu dữ liệu không hợp lệ: {val!r}.")


def _to_bool(val: object, default: bool = False) -> bool:
    """Safely parse booleans from JSON primitives and string flags ('false'/'0'/'no' -> False)."""
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        norm = val.strip().lower()
        if norm in ("true", "1", "yes", "y", "on"):
            return True
        if norm in ("false", "0", "no", "n", "off", "null", "none", ""):
            return False
    return default


def adapt_foreign_config_json(raw_payload: dict[str, object]) -> LegacyConfigImportResult:
    """Detect format and convert any supported foreign JSON config into `CampaignSpec`."""
    # Case 0: Already native `PromoIR`
    if "eligibility" in raw_payload and "reward" in raw_payload:
        spec = CampaignSpec.model_validate(raw_payload)
        return LegacyConfigImportResult(
            detected_format="PROMO_IR_NATIVE",
            mapped_spec=spec,
            field_mappings=[
                FieldMappingAudit(
                    source_key="(root)",
                    raw_value_repr="CampaignSpec JSON",
                    target_promo_ir_path="CampaignSpec",
                    normalized_value_repr=spec.campaign_id,
                    note_vi="Đã đúng chuẩn PromoIR gốc, không cần chuyển đổi.",
                )
            ],
            unrecognized_keys=[],
        )

    # Flatten Talon.One `conditions` / `effects` if present
    detected: LegacyFormatType = "GENERIC_FINTECH_JSON"
    flat: dict[str, object] = {}
    if "conditions" in raw_payload or "effects" in raw_payload:
        detected = "TALON_ONE_RULE"
        for k, v in raw_payload.items():
            if k in ("conditions", "effects") and isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    flat[str(sub_k)] = sub_v
            else:
                flat[k] = v
    else:
        if any(k in raw_payload for k in ("minTransAmt", "paymentSourceIds", "promoCode")):
            detected = "MOMO_CMS_CAMEL"
        flat = dict(raw_payload)

    consumed: set[str] = set()
    audits: list[FieldMappingAudit] = []

    def mark(src_k: str, raw_v: object, target: str, norm_v: object, note: str) -> None:
        consumed.add(src_k)
        audits.append(
            FieldMappingAudit(
                source_key=src_k,
                raw_value_repr=repr(raw_v),
                target_promo_ir_path=target,
                normalized_value_repr=repr(norm_v),
                note_vi=note,
            )
        )

    el = EligibilityRule()
    rw = RewardFormula()
    cp = CapAndLifecyclePolicy()

    camp_id = "camp-imported"
    for id_key in ("campaign_id", "promoCode", "campaignCode", "ruleId"):
        if id_key in flat and isinstance(flat[id_key], str):
            camp_id = str(flat[id_key])[:80]
            mark(id_key, flat[id_key], "campaign_id", camp_id, "Mã chiến dịch")
            break

    camp_name = "Chiến dịch nhập từ JSON hệ thống"
    for name_key in ("campaign_name", "promoTitle", "ruleName", "title"):
        if name_key in flat and isinstance(flat[name_key], str):
            camp_name = str(flat[name_key])[:200]
            mark(name_key, flat[name_key], "campaign_name", camp_name, "Tên chiến dịch")
            break

    # Customer flags
    for nu_key in ("onlyNewUser", "requireNewUser", "isNewUserOnly"):
        if nu_key in flat:
            el.require_new_user = _to_bool(flat[nu_key], False)
            mark(
                nu_key,
                flat[nu_key],
                "eligibility.require_new_user",
                el.require_new_user,
                "Điều kiện khách hàng mới",
            )

    if "kycLevelRequired" in flat:
        lvl = _to_int(flat["kycLevelRequired"], 0, field_name="kycLevelRequired")
        el.require_kyc = lvl >= 1
        mark(
            "kycLevelRequired",
            flat["kycLevelRequired"],
            "eligibility.require_kyc",
            el.require_kyc,
            f"Cấp KYC >= {lvl} ánh xạ sang bắt buộc eKYC",
        )
    elif "requireKyc" in flat:
        el.require_kyc = _to_bool(flat["requireKyc"], False)
        mark(
            "requireKyc",
            flat["requireKyc"],
            "eligibility.require_kyc",
            el.require_kyc,
            "Yêu cầu định danh eKYC",
        )

    # Order sequence mode
    if "firstOrderMode" in flat and isinstance(flat["firstOrderMode"], str):
        raw_seq = flat["firstOrderMode"].upper()
        seq_lookup = {
            "FIRST_QUALIFYING": OrderSequenceMode.FIRST_QUALIFYING,
            "FIRST_PAID": OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            "FIRST_SUCCESSFUL_TX": OrderSequenceMode.FIRST_SUCCESSFUL_TX,
            "FIRST_CREATED": OrderSequenceMode.FIRST_ATTEMPTED_TX,
            "FIRST_ATTEMPTED_TX": OrderSequenceMode.FIRST_ATTEMPTED_TX,
            "ALL": OrderSequenceMode.ALL_QUALIFYING,
        }
        el.order_sequence_mode = seq_lookup.get(raw_seq, OrderSequenceMode.ALL_QUALIFYING)
        mark(
            "firstOrderMode",
            flat["firstOrderMode"],
            "eligibility.order_sequence_mode",
            el.order_sequence_mode.value,
            "Quy tắc đếm thứ tự đơn đầu tiên",
        )

    # Threshold & comparison op & basis
    for min_k in ("minTransAmt", "minOrderValue", "minSpend", "minAmount"):
        if min_k in flat:
            el.min_amount = max(0, _to_int(flat[min_k], 0, field_name=min_k))
            mark(
                min_k,
                flat[min_k],
                "eligibility.min_amount",
                el.min_amount,
                "Ngưỡng giao dịch tối thiểu (VNĐ)",
            )
            break

    if "strictGreater" in flat:
        el.threshold_op = (
            ComparisonOp.GT if _to_bool(flat["strictGreater"], False) else ComparisonOp.GTE
        )
        mark(
            "strictGreater",
            flat["strictGreater"],
            "eligibility.threshold_op",
            el.threshold_op.value,
            "So sánh nghiêm ngặt '>' thay vì '>=' (nguy cơ lỗi biên 200.000đ!)",
        )

    for basis_k in ("amountBasis", "amountType"):
        raw_basis = flat.get(basis_k)
        if isinstance(raw_basis, str):
            b_up = raw_basis.upper()
            if "GROSS" in b_up:
                el.threshold_basis = AmountBasis.GROSS
                rw.reward_basis = AmountBasis.GROSS
            elif "SHIP" in b_up:
                el.threshold_basis = AmountBasis.NET_INCL_SHIPPING
                rw.reward_basis = AmountBasis.NET_INCL_SHIPPING
            else:
                el.threshold_basis = AmountBasis.NET_EXCL_SHIPPING
                rw.reward_basis = AmountBasis.NET_EXCL_SHIPPING
            mark(
                basis_k,
                raw_basis,
                "eligibility.threshold_basis",
                el.threshold_basis.value,
                "Cơ sở tính tiền đơn hàng",
            )

    # Payment sources
    for ps_key in ("paymentSourceIds", "allowedPaymentChannels", "paymentChannels"):
        raw_ps = flat.get(ps_key)
        if isinstance(raw_ps, list):
            mapped_ps: list[PaymentSource] = []
            for item in raw_ps:
                key_norm: str | int | None = (
                    item.upper()
                    if isinstance(item, str)
                    else (item if isinstance(item, int) else None)
                )
                if (
                    key_norm is not None
                    and key_norm in _PAYMENT_CODE_MAP
                    and _PAYMENT_CODE_MAP[key_norm] not in mapped_ps
                ):
                    mapped_ps.append(_PAYMENT_CODE_MAP[key_norm])
            if mapped_ps:
                el.allowed_payment_sources = mapped_ps
                mark(
                    ps_key,
                    raw_ps,
                    "eligibility.allowed_payment_sources",
                    [p.value for p in mapped_ps],
                    "Danh sách nguồn tiền thanh toán hợp lệ",
                )

    if "allowPostpaid" in flat and not _to_bool(flat["allowPostpaid"], True):
        el.allowed_payment_sources = [
            p for p in el.allowed_payment_sources if p != PaymentSource.POSTPAID_WALLET
        ] or [PaymentSource.MOMO_WALLET]
        mark(
            "allowPostpaid",
            flat["allowPostpaid"],
            "eligibility.allowed_payment_sources",
            [p.value for p in el.allowed_payment_sources],
            "Chặn nguồn tiền Ví Trả Sau",
        )

    # Categories (allow-list or exclude-list)
    if "allowedCategories" in flat and isinstance(flat["allowedCategories"], list):
        mapped_cats = [
            _CATEGORY_CODE_MAP[c.upper()]
            for c in flat["allowedCategories"]
            if isinstance(c, str) and c.upper() in _CATEGORY_CODE_MAP
        ]
        if mapped_cats:
            el.allowed_categories = mapped_cats
            mark(
                "allowedCategories",
                flat["allowedCategories"],
                "eligibility.allowed_categories",
                [c.value for c in mapped_cats],
                "Chỉ cho phép các danh mục chỉ định",
            )
    elif "excludedServiceCodes" in flat and isinstance(flat["excludedServiceCodes"], list):
        excluded = {
            _CATEGORY_CODE_MAP[c.upper()]
            for c in flat["excludedServiceCodes"]
            if isinstance(c, str) and c.upper() in _CATEGORY_CODE_MAP
        }
        remaining = [c for c in ALL_CATEGORIES if c not in excluded]
        if remaining:
            el.allowed_categories = remaining
            mark(
                "excludedServiceCodes",
                flat["excludedServiceCodes"],
                "eligibility.allowed_categories",
                [c.value for c in remaining],
                "Loại trừ mã dịch vụ bị chặn khỏi tập danh mục",
            )

    # Time window
    if "activeStartHour" in flat:
        sh = max(0, min(23, _to_int(flat["activeStartHour"], 0, field_name="activeStartHour")))
        el.daily_window_start_minute = sh * 60
        mark(
            "activeStartHour",
            flat["activeStartHour"],
            "eligibility.daily_window_start_minute",
            el.daily_window_start_minute,
            f"Giờ bắt đầu {sh:02d}:00 -> phút {el.daily_window_start_minute}",
        )
    if "activeEndHour" in flat:
        eh = max(0, min(24, _to_int(flat["activeEndHour"], 24, field_name="activeEndHour")))
        if eh == 24:
            el.daily_window_end_minute = 1439
            el.end_minute_inclusive = True
        else:
            el.daily_window_end_minute = max(el.daily_window_start_minute, eh * 60)
            el.end_minute_inclusive = False
        mark(
            "activeEndHour",
            flat["activeEndHour"],
            "eligibility.daily_window_end_minute",
            f"{el.daily_window_end_minute} (inclusive={el.end_minute_inclusive})",
            f"Giờ kết thúc {eh:02d}:00",
        )
    if "timestampSource" in flat and isinstance(flat["timestampSource"], str):
        el.time_reference_mode = (
            TimeReferenceMode.CREATED_TIME
            if "CREATE" in flat["timestampSource"].upper()
            else TimeReferenceMode.PAID_TIME
        )
        mark(
            "timestampSource",
            flat["timestampSource"],
            "eligibility.time_reference_mode",
            el.time_reference_mode.value,
            "Mốc thời gian xét khung giờ",
        )

    # Reward formula
    explicit_reward_type = ""
    if "rewardType" in flat and isinstance(flat["rewardType"], str):
        explicit_reward_type = flat["rewardType"].strip().upper()
        consumed.add("rewardType")

    has_positive_rate = False
    if "cashbackRate" in flat:
        raw_rate = _to_float(flat["cashbackRate"], field_name="cashbackRate")
        if raw_rate is None:
            consumed.add("cashbackRate")
        else:
            # Disambiguate cleanly:
            # - 0 < raw_rate < 1.0  -> decimal ratio (e.g. 0.10 -> 10% = 1000 bps)
            # - 1.0 <= raw_rate <= 100.0 -> percentage (e.g. 1 -> 1% = 100 bps, 10 -> 10% = 1000 bps)
            # - raw_rate > 100.0 -> basis points directly (e.g. 1000 -> 1000 bps)
            if 0.0 < raw_rate < 1.0:
                bps = int(round(raw_rate * 10_000))
            elif 1.0 <= raw_rate <= 100.0:
                bps = int(round(raw_rate * 100))
            elif raw_rate > 100.0:
                bps = int(round(raw_rate))
            else:
                bps = 0
            if bps > 0:
                has_positive_rate = True
                rw.reward_type = RewardType.PERCENTAGE
                rw.rate_bps = max(0, min(10_000, bps))
                rw.rounding_mode = RoundingMode.FLOOR
                mark(
                    "cashbackRate",
                    flat["cashbackRate"],
                    "reward.rate_bps",
                    rw.rate_bps,
                    f"Chuyển đổi tỷ lệ sang số nguyên {rw.rate_bps} basis points ({rw.rate_bps / 100:g}%)",
                )
            else:
                consumed.add("cashbackRate")

    for fix_k in ("cashbackAmount", "fixedCashback", "discountAmount"):
        if fix_k in flat:
            parsed_fix = max(0, _to_int(flat[fix_k], 0, field_name=fix_k))
            # NEVER let a placeholder `cashbackAmount: 0` overwrite a configured `cashbackRate > 0`!
            if has_positive_rate and parsed_fix == 0 and explicit_reward_type != "FIXED":
                consumed.add(fix_k)
                break
            rw.reward_type = RewardType.FIXED
            rw.fixed_amount = parsed_fix
            mark(
                fix_k,
                flat[fix_k],
                "reward.fixed_amount",
                rw.fixed_amount,
                "Số tiền hoàn cố định (VNĐ)",
            )
            break

    for cap_tx_k in ("maxCashbackPerTx", "maxCap", "perTxCap"):
        if cap_tx_k in flat:
            raw_cap = flat[cap_tx_k]
            if raw_cap is None or (isinstance(raw_cap, str) and not raw_cap.strip()):
                rw.per_tx_cap = None
            else:
                rw.per_tx_cap = max(0, _to_int(raw_cap, 0, field_name=cap_tx_k))
            mark(
                cap_tx_k,
                raw_cap,
                "reward.per_tx_cap",
                rw.per_tx_cap,
                "Trần hoàn tiền tối đa mỗi đơn (VNĐ)",
            )
            break

    # Caps & Clawback
    for d_k in ("dailyLimitPerUser", "dailyQuotaPerUser"):
        if d_k in flat:
            raw_d = flat[d_k]
            cp.max_uses_per_day = (
                None
                if raw_d is None or (isinstance(raw_d, str) and not raw_d.strip())
                else max(1, min(20, _to_int(raw_d, 1, field_name=d_k)))
            )
            mark(
                d_k,
                raw_d,
                "caps_and_lifecycle.max_uses_per_day",
                cp.max_uses_per_day,
                "Giới hạn lượt/ngày/khách",
            )
            break

    for c_k in ("totalQuotaPerUser", "campaignLimitPerUser"):
        if c_k in flat:
            raw_q = flat[c_k]
            cp.max_uses_campaign = (
                None
                if raw_q is None or (isinstance(raw_q, str) and not raw_q.strip())
                else max(1, min(50, _to_int(raw_q, 1, field_name=c_k)))
            )
            mark(
                c_k,
                raw_q,
                "caps_and_lifecycle.max_uses_campaign",
                cp.max_uses_campaign,
                "Giới hạn lượt toàn chiến dịch/khách",
            )
            break

    for cb_k in ("refundClawbackType", "clawbackOnPartialRefund"):
        raw_cb = flat.get(cb_k)
        if isinstance(raw_cb, str):
            cb_up = raw_cb.upper()
            if "NONE" in cb_up:
                cp.clawback_policy = ClawbackPolicy.NONE_KEEP_ALL
            elif "FULL_REFUND_ONLY" in cb_up:
                cp.clawback_policy = ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY
            elif "ANY" in cb_up or "STRICT" in cb_up:
                cp.clawback_policy = ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND
            else:
                cp.clawback_policy = ClawbackPolicy.RECOMPUTE_ON_REMAINING
            mark(
                cb_k,
                raw_cb,
                "caps_and_lifecycle.clawback_policy",
                cp.clawback_policy.value,
                "Chính sách thu hồi thưởng khi khách hoàn tiền",
            )
            break

    if not any(
        field.target_promo_ir_path.startswith(("eligibility.", "reward.", "caps_and_lifecycle."))
        for field in audits
    ):
        raise ValueError("Không tìm thấy quy tắc trả thưởng hoặc điều kiện có thể ánh xạ.")

    cp.quota_consumption_mode = QuotaConsumptionMode.CONSUME_ON_PAID_NO_RESTORE
    spec = CampaignSpec(
        campaign_id=camp_id,
        campaign_name=camp_name,
        eligibility=el,
        reward=rw,
        caps_and_lifecycle=cp,
    )
    unrecognized = sorted(k for k in flat if k not in consumed)
    return LegacyConfigImportResult(
        detected_format=detected,
        mapped_spec=spec,
        field_mappings=audits,
        unrecognized_keys=unrecognized,
    )
