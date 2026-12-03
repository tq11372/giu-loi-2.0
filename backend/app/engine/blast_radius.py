"""Blast-Radius, Budget Burn-Rate & CSKH Impact Simulator (`P7.2`).

Translates a minimal 1-user Z3 `CounterexampleWitness` into executive-ready financial &
operational risk telemetry:
1. Release Severity Classification (`SEV-0_VERIFIED_SAFE`, `SEV-1_CRITICAL_BLOCK`,
   `SEV-2_HIGH_RISK`).
2. Budget Leakage & Time-to-Drain Calculator (`VNĐ/giờ` & `phút cháy sạch quỹ`) combining
   organic traffic exposure and adversarial voucher-farming bot rings.
3. Customer Support (CSKH) Ticket Surge Estimator when `BROKEN_PROMISE` underpays users.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schema.promo_ir import (
    CampaignSpec,
    DiscrepancyRiskType,
    EquivalenceVerificationResult,
)

SeverityLevel = Literal[
    "SEV-0_VERIFIED_SAFE",
    "SEV-1_CRITICAL_BLOCK",
    "SEV-2_HIGH_RISK",
]


class BlastRadiusAssumptions(BaseModel):
    """Configurable campaign traffic & adversarial threat parameters."""

    model_config = ConfigDict(extra="forbid")

    campaign_budget_vnd: Annotated[int, Field(ge=1_000_000, le=50_000_000_000)] = 200_000_000
    expected_orders_per_hour: Annotated[int, Field(ge=10, le=500_000)] = 3_000
    adversarial_bot_accounts: Annotated[int, Field(ge=0, le=50_000)] = 150


class BlastRadiusReport(BaseModel):
    """Deterministic financial & operational impact projection for a verification run."""

    model_config = ConfigDict(extra="forbid")

    severity: SeverityLevel
    release_recommendation: Literal["ALLOW_RELEASE", "BLOCK_IMMEDIATELY", "HOLD_FOR_PATCH"]
    assumptions: BlastRadiusAssumptions
    per_witness_overpay_vnd: int = Field(ge=0)
    per_witness_underpay_vnd: int = Field(ge=0)
    estimated_hourly_budget_leak_vnd: int = Field(ge=0)
    minutes_to_drain_budget: float | None = None
    affected_users_per_hour: int = Field(ge=0)
    estimated_cskh_tickets_per_day: int = Field(ge=0)
    estimated_cskh_ops_cost_per_day_vnd: int = Field(ge=0)
    executive_headline_vi: str
    breakdown_notes_vi: list[str]


def simulate_blast_radius(
    verification: EquivalenceVerificationResult,
    config_spec: CampaignSpec,
    assumptions: BlastRadiusAssumptions | None = None,
    has_unmodeled_or_ambiguous: bool = False,
) -> BlastRadiusReport:
    """Compute financial burn rate & CSKH ticket surge from Z3 verification witnesses."""
    params = assumptions or BlastRadiusAssumptions()

    if verification.verdict_status == "INSUFFICIENT_POLICY_COMMITMENT":
        return BlastRadiusReport(
            severity="SEV-2_HIGH_RISK",
            release_recommendation="HOLD_FOR_PATCH",
            assumptions=params,
            per_witness_overpay_vnd=0,
            per_witness_underpay_vnd=0,
            estimated_hourly_budget_leak_vnd=0,
            minutes_to_drain_budget=None,
            affected_users_per_hour=0,
            estimated_cskh_tickets_per_day=0,
            estimated_cskh_ops_cost_per_day_vnd=0,
            executive_headline_vi=(
                "CHƯA ĐỦ CĂN CỨ ĐỐI CHIẾU: Văn bản chưa nêu cam kết chi trả cụ thể "
                "nên không tính con số thiệt hại hay rò rỉ ngân sách."
            ),
            breakdown_notes_vi=[
                verification.soundness_notice_vi
                or "Vui lòng bổ sung điều kiện ưu đãi có mức hoàn/giảm cụ thể trước khi đối chiếu.",
            ],
        )

    if verification.verdict_status in (
        "INCONCLUSIVE_HORIZON_EXCEEDED",
        "SOLVER_TIMEOUT_UNKNOWN",
    ):
        return BlastRadiusReport(
            severity="SEV-2_HIGH_RISK",
            release_recommendation="HOLD_FOR_PATCH",
            assumptions=params,
            per_witness_overpay_vnd=0,
            per_witness_underpay_vnd=0,
            estimated_hourly_budget_leak_vnd=0,
            minutes_to_drain_budget=None,
            affected_users_per_hour=0,
            estimated_cskh_tickets_per_day=0,
            estimated_cskh_ops_cost_per_day_vnd=0,
            executive_headline_vi=verification.soundness_notice_vi,
            breakdown_notes_vi=[
                f"Đã kiểm tra K ≤ {verification.max_tx_horizon_checked}, nhưng cần tối thiểu "
                f"K = {verification.required_min_horizon} để bao phủ hết giới hạn lượt/tổng tiền.",
            ],
        )

    if verification.is_equivalent and verification.risk_type == DiscrepancyRiskType.EQUIVALENT:
        if has_unmodeled_or_ambiguous:
            return BlastRadiusReport(
                severity="SEV-2_HIGH_RISK",
                release_recommendation="HOLD_FOR_PATCH",
                assumptions=params,
                per_witness_overpay_vnd=0,
                per_witness_underpay_vnd=0,
                estimated_hourly_budget_leak_vnd=0,
                minutes_to_drain_budget=None,
                affected_users_per_hour=0,
                estimated_cskh_tickets_per_day=0,
                estimated_cskh_ops_cost_per_day_vnd=0,
                executive_headline_vi=(
                    f"KHỚP TRONG PHẠM VI K ≤ {verification.max_tx_horizon_checked} NHƯNG CÒN ĐIỀU KHOẢN "
                    "MƠ HỒ / NGOÀI MÔ HÌNH CẦN NGƯỜI DUYỆT."
                ),
                breakdown_notes_vi=[
                    "Các chiều đã mô hình hóa khớp nhau, nhưng văn bản chứa điều khoản mở ngoài PromoIR.",
                ],
            )
        return BlastRadiusReport(
            severity="SEV-0_VERIFIED_SAFE",
            release_recommendation="ALLOW_RELEASE",
            assumptions=params,
            per_witness_overpay_vnd=0,
            per_witness_underpay_vnd=0,
            estimated_hourly_budget_leak_vnd=0,
            minutes_to_drain_budget=None,
            affected_users_per_hour=0,
            estimated_cskh_tickets_per_day=0,
            estimated_cskh_ops_cost_per_day_vnd=0,
            executive_headline_vi=(
                f"ĐẠT KIỂM CHỨNG TRONG PHẠM VI K ≤ {verification.max_tx_horizon_checked} GIAO DỊCH "
                "(0 phản ví dụ trên 12 chiều mô hình hóa)."
            ),
            breakdown_notes_vi=[
                verification.soundness_notice_vi,
            ],
        )

    overpay_per_seq = 0
    exploit_tx_len = 0
    if verification.promo_exploit_witness is not None:
        w_exp = verification.promo_exploit_witness
        overpay_per_seq = max(
            0, w_exp.config_trace.total_final_reward - w_exp.promise_trace.total_final_reward
        )
        exploit_tx_len = len(w_exp.transactions)

    underpay_per_seq = 0
    broken_tx_len = 0
    if verification.broken_promise_witness is not None:
        w_brk = verification.broken_promise_witness
        underpay_per_seq = max(
            0, w_brk.promise_trace.total_final_reward - w_brk.config_trace.total_final_reward
        )
        broken_tx_len = len(w_brk.transactions)

    notes: list[str] = []

    # 1. Budget Leak Calculation (PROMO_EXPLOIT)
    hourly_leak = 0
    minutes_to_drain: float | None = None
    if overpay_per_seq > 0:
        # Organic hit rate: 6% for single-order flaws (missing cap/category), 2% for multi-step/refund
        organic_bps = 600 if exploit_tx_len <= 1 else 200
        organic_hits_hr = max(1, (params.expected_orders_per_hour * organic_bps) // 10_000)
        organic_leak_hr = organic_hits_hr * overpay_per_seq

        # Adversarial voucher farmers repeating the Z3 witness up to campaign quota (or 12x/hr if uncapped)
        max_camp_uses = config_spec.caps_and_lifecycle.max_uses_campaign
        repeats_per_bot_hr = min(max_camp_uses, 12) if max_camp_uses is not None else 12
        bot_leak_hr = params.adversarial_bot_accounts * repeats_per_bot_hr * overpay_per_seq

        hourly_leak = organic_leak_hr + bot_leak_hr
        if hourly_leak > 0:
            raw_minutes = (params.campaign_budget_vnd * 60.0) / float(hourly_leak)
            minutes_to_drain = round(raw_minutes, 1)

        notes.append(
            f"Rò rỉ tự nhiên ({organic_bps / 100:g}% lưu lượng = {organic_hits_hr} ca/giờ): "
            f"{organic_leak_hr:,}đ/giờ.".replace(",", ".")
        )
        notes.append(
            f"Kịch bản {params.adversarial_bot_accounts} tài khoản săn lỗi khai thác lặp "
            f"({repeats_per_bot_hr} chu kỳ/tài khoản): {bot_leak_hr:,}đ/giờ.".replace(",", ".")
        )

    # 2. CSKH & Brand Impact Calculation (BROKEN_PROMISE)
    affected_users_hr = 0
    cskh_tickets_day = 0
    cskh_cost_day = 0
    if underpay_per_seq > 0:
        # 8% of users hit single-order threshold/basis traps; 3% hit multi-order sequence traps
        broken_bps = 800 if broken_tx_len <= 1 else 300
        affected_users_hr = max(1, (params.expected_orders_per_hour * broken_bps) // 10_000)
        # Active 12 peak hours/day, ~35% of shortchanged users open CSKH complaint tickets (25k VND/ticket)
        cskh_tickets_day = max(1, (affected_users_hr * 12 * 35) // 100)
        cskh_cost_day = cskh_tickets_day * 25_000
        notes.append(
            f"Ước tính {affected_users_hr} khách/giờ mua đúng Thể lệ nhưng bị hụt "
            f"{underpay_per_seq:,}đ/khách → phát sinh ~{cskh_tickets_day} ticket CSKH/ngày.".replace(
                ",", "."
            )
        )

    # 3. Severity Decision
    is_critical = (
        (minutes_to_drain is not None and minutes_to_drain <= 180.0)
        or (overpay_per_seq > 0 and config_spec.caps_and_lifecycle.max_uses_campaign is None)
        or (underpay_per_seq > 0 and broken_tx_len == 1)
    )
    severity: SeverityLevel = "SEV-1_CRITICAL_BLOCK" if is_critical else "SEV-2_HIGH_RISK"
    rec: Literal["ALLOW_RELEASE", "BLOCK_IMMEDIATELY", "HOLD_FOR_PATCH"] = (
        "BLOCK_IMMEDIATELY" if is_critical else "HOLD_FOR_PATCH"
    )

    if overpay_per_seq > 0 and minutes_to_drain is not None:
        headline = (
            f"BẰNG CHỨNG TOÁN HỌC Z3: Lệch chi dư {overpay_per_seq:,}đ / khách / chu kỳ "
            f"(độ nhạy What-If theo tham số giả định: ~{hourly_leak:,}đ/giờ, "
            f"~{minutes_to_drain} phút trên quỹ mẫu {params.campaign_budget_vnd:,}đ).".replace(
                ",", "."
            )
        )
    else:
        headline = (
            f"BẰNG CHỨNG TOÁN HỌC Z3: Khách thiệt {underpay_per_seq:,}đ / khách / chu kỳ "
            f"(mô phỏng độ nhạy What-If giả định {broken_bps / 100:g}% lưu lượng: "
            f"~{affected_users_hr} ca/giờ — KHÔNG phải số liệu dự báo thực tế).".replace(",", ".")
        )

    return BlastRadiusReport(
        severity=severity,
        release_recommendation=rec,
        assumptions=params,
        per_witness_overpay_vnd=overpay_per_seq,
        per_witness_underpay_vnd=underpay_per_seq,
        estimated_hourly_budget_leak_vnd=hourly_leak,
        minutes_to_drain_budget=minutes_to_drain,
        affected_users_per_hour=affected_users_hr,
        estimated_cskh_tickets_per_day=cskh_tickets_day,
        estimated_cskh_ops_cost_per_day_vnd=cskh_cost_day,
        executive_headline_vi=headline,
        breakdown_notes_vi=notes,
    )
