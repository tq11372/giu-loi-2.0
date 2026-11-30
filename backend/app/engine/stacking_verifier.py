"""Multi-Campaign Portfolio Stacking & Negative-Margin Exploit Detector (`P7.4`).

Solves the cross-team "voucher stacking / double-dipping" problem where 2..6 concurrent
campaigns each pass single-campaign QA in isolation, yet when combined on the same
customer checkout (or combined with partial refunds), breach the platform's maximum
subsidy ratio or yield negative net revenue ("mua hàng âm tiền / lời ngược tiền mặt").

Pure `QF_LIA` Encoding:
- Compiles all `M` campaigns onto a shared `SymbolicWorld` inside an isolated `z3.Context`.
- Encodes `mutex_group` and `allow_stacking_other_promos` via boolean campaign activation
  selectors `use_c[i]`.
- Encodes subsidy ceiling breach WITHOUT division:
  `combined_final_reward * 10_000 > retained_net_merchandise * max_subsidy_bps`
  which stays 100% linear (`QF_LIA`) and naturally catches `retained_net == 0` full/partial
  refund exploits with zero division-by-zero risk!
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Annotated, Literal

import z3
from pydantic import BaseModel, ConfigDict, Field

from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import _add_human_readability_soft_constraints
from app.engine.z3_compiler import (
    STATUS_ORDER,
    SymbolicWorld,
    compile_campaign_spec,
    enum_to_code,
)
from app.schema.promo_ir import (
    ALL_CATEGORIES,
    AmountBasis,
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClawbackPolicy,
    CustomerProfile,
    EligibilityRule,
    PaymentSource,
    PayoutTrace,
    RewardFormula,
    RewardType,
    TxCategory,
    TxEvent,
    TxStatus,
)


class StackableCampaignEntry(BaseModel):
    """One active campaign in a multi-campaign portfolio audit."""

    model_config = ConfigDict(extra="forbid")

    spec: CampaignSpec
    owner_team_vi: str = Field(default="Team Marketing", max_length=80)
    mutex_group: str | None = Field(
        default=None,
        max_length=60,
        description="Nhóm loại trừ lẫn nhau (các chiến dịch cùng mã nhóm không thể cùng nổ thưởng).",
    )


class CampaignPayoutBreakdown(BaseModel):
    """Oracle-verified payout contribution of one active campaign in a stacking exploit."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    campaign_name: str
    owner_team_vi: str
    final_reward_vnd: int = Field(ge=0)
    trace: PayoutTrace


class MultiCampaignStackingResult(BaseModel):
    """Formal verification report for a portfolio of concurrent campaigns."""

    model_config = ConfigDict(extra="forbid")

    is_safe_within_ceiling: bool
    verdict_status: Literal["SAFE_WITHIN_K", "BREACH_FOUND", "SOLVER_TIMEOUT_UNKNOWN"] = (
        "SAFE_WITHIN_K"
    )
    is_negative_margin_exploit: bool
    max_subsidy_bps: int = Field(ge=100, le=10_000)
    solve_time_ms: float = Field(ge=0.0)
    triggered_campaign_ids: list[str] = Field(default_factory=list)
    witness_customer: CustomerProfile | None = None
    witness_transactions: list[TxEvent] = Field(default_factory=list)
    retained_merchandise_vnd: int = Field(default=0, ge=0)
    combined_final_reward_vnd: int = Field(default=0, ge=0)
    effective_subsidy_rate_pct: float = Field(default=0.0, ge=0.0)
    per_campaign_breakdown: list[CampaignPayoutBreakdown] = Field(default_factory=list)
    verified_by_python_oracle: bool = True
    remediation_vi: str


def build_default_stacking_preset() -> list[StackableCampaignEntry]:
    """Realistic 3-team concurrent campaign collision preset for Studio 1-click demo."""
    shopping_cats = [
        c for c in ALL_CATEGORIES if c not in (TxCategory.TELECOM_TOPUP, TxCategory.P2P_TRANSFER)
    ]
    return [
        StackableCampaignEntry(
            owner_team_vi="Team Tăng Trưởng Ví",
            mutex_group=None,
            spec=CampaignSpec(
                campaign_id="camp-growth-30k",
                campaign_name="Ưu đãi Ví MoMo: Hoàn 30.000đ đơn từ 200.000đ",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    threshold_basis=AmountBasis.GROSS,
                    allowed_categories=shopping_cats,
                    allowed_payment_sources=[PaymentSource.MOMO_WALLET, PaymentSource.LINKED_BANK],
                    allow_stacking_other_promos=True,
                ),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=30_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                ),
            ),
        ),
        StackableCampaignEntry(
            owner_team_vi="Team Đối Tác Ngân Hàng",
            mutex_group=None,
            spec=CampaignSpec(
                campaign_id="camp-bank-40k",
                campaign_name="Liên kết Ngân hàng: Hoàn 40.000đ đơn từ 200.000đ",
                eligibility=EligibilityRule(
                    min_amount=200_000,
                    threshold_basis=AmountBasis.GROSS,
                    allowed_categories=shopping_cats,
                    allowed_payment_sources=[PaymentSource.LINKED_BANK],
                    allow_stacking_other_promos=True,
                ),
                reward=RewardFormula(reward_type=RewardType.FIXED, fixed_amount=40_000),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY,
                ),
            ),
        ),
        StackableCampaignEntry(
            owner_team_vi="Team Flash Sale Khung 12h",
            mutex_group=None,
            spec=CampaignSpec(
                campaign_id="camp-noon-15pct",
                campaign_name="Giờ Vàng 12h–13h: Hoàn 15% tối đa 35.000đ",
                eligibility=EligibilityRule(
                    min_amount=150_000,
                    threshold_basis=AmountBasis.NET_EXCL_SHIPPING,
                    allowed_categories=shopping_cats,
                    daily_window_start_minute=720,
                    daily_window_end_minute=780,
                    allow_stacking_other_promos=True,
                ),
                reward=RewardFormula(
                    reward_type=RewardType.PERCENTAGE,
                    rate_bps=1500,
                    per_tx_cap=35_000,
                ),
                caps_and_lifecycle=CapAndLifecyclePolicy(
                    max_uses_campaign=1,
                    clawback_policy=ClawbackPolicy.RECOMPUTE_ON_REMAINING,
                ),
            ),
        ),
    ]


def verify_multi_campaign_stacking(
    campaigns: list[StackableCampaignEntry],
    max_subsidy_bps: Annotated[int, Field(ge=100, le=10_000)] = 3000,
    max_horizon: Annotated[int, Field(ge=1, le=3)] = 2,
    optimize_timeout_ms: int = 120,
    solver_timeout_ms: int = 2_000,
    max_external_discount_bps: int = 5_000,
) -> MultiCampaignStackingResult:
    """Prove safety or synthesize a minimal stacking/subsidy-breach witness via Z3.

    Soundness & Realism Guards:
    - Enforces an explicit `solver_timeout_ms` on `z3.Solver`; if ANY horizon hits `z3.unknown`,
      returns `verdict_status="SOLVER_TIMEOUT_UNKNOWN"` and `is_safe_within_ceiling=False`
      (NEVER falsely claims Z3 proved safety on timeout!).
    - Bounds unrealistic pre-checkout external shop vouchers (`other_discount * 10_000 <=
      gross_amount * max_external_discount_bps`, default 50%) so witnesses expose genuine
      campaign stacking or partial-refund exploits instead of artificial 99.9% shop-voucher traps.
    """
    t0 = time.perf_counter()
    if len(campaigns) < 2:
        raise ValueError("Cần tối thiểu 2 chiến dịch để kiểm tra xung đột chồng chéo.")

    cancelled_code = enum_to_code(TxStatus.CANCELLED, STATUS_ORDER)
    saw_timeout_unknown = False

    for k in range(1, max_horizon + 1):
        world = SymbolicWorld(horizon=k, prefix=f"stk_k{k}")
        zero = world.ival(0)

        compiled_list = [compile_campaign_spec(world, entry.spec) for entry in campaigns]
        use_flags: list[z3.BoolRef] = [
            z3.Bool(f"stk_use_{idx}", ctx=world.ctx) for idx in range(len(campaigns))
        ]
        active_count = world.count_bools(use_flags)

        stacking_rules: list[z3.BoolRef] = [active_count >= world.ival(2)]

        # Bound unrealistic external shop discounts (e.g. <= 50% of gross) in pure QF_LIA
        for tx in world.txs:
            stacking_rules.append(
                tx.other_discount * 10_000 <= tx.gross_amount * max_external_discount_bps
            )

        # Enforce mutex_group: at most 1 active campaign per non-empty group
        groups: dict[str, list[z3.BoolRef]] = defaultdict(list)
        for idx, entry in enumerate(campaigns):
            if entry.mutex_group and entry.mutex_group.strip():
                groups[entry.mutex_group.strip()].append(use_flags[idx])
            if not entry.spec.eligibility.allow_stacking_other_promos:
                stacking_rules.append(z3.Implies(use_flags[idx], active_count <= world.ival(1)))

        for grp_flags in groups.values():
            if len(grp_flags) >= 2:
                stacking_rules.append(world.count_bools(grp_flags) <= world.ival(1))

        # Require every selected campaign to actually pay > 0 VND AND require TRUE same-receipt
        # stacking (>= 2 active campaigns paying > 0 on the SAME transaction step `t`), preventing
        # false alarms when mutually-exclusive category promos pay on two separate orders!
        eff_rewards: list[z3.ArithRef] = []
        for idx, comp in enumerate(compiled_list):
            stacking_rules.append(z3.Implies(use_flags[idx], comp.total_final_reward > zero))
            eff_rewards.append(
                z3.If(use_flags[idx], comp.total_final_reward, zero, ctx=world.ctx)
            )

        same_order_stack_disjuncts: list[z3.BoolRef] = [
            world.count_bools(
                [
                    z3.And(use_flags[m], compiled_list[m].step_final_rewards[t] > zero)
                    for m in range(len(campaigns))
                ]
            )
            >= world.ival(2)
            for t in range(k)
        ]
        stacking_rules.append(
            same_order_stack_disjuncts[0]
            if len(same_order_stack_disjuncts) == 1
            else z3.Or(*same_order_stack_disjuncts)
        )

        combined_reward = world.sum_ints(eff_rewards)
        retained_terms: list[z3.ArithRef] = [
            z3.If(
                tx.status_code == world.ival(cancelled_code),
                zero,
                tx.remaining_amount_for_basis(AmountBasis.NET_EXCL_SHIPPING),
                ctx=world.ctx,
            )
            for tx in world.txs
        ]
        retained_merchandise = world.sum_ints(retained_terms)

        # Pure QF_LIA breach condition: combined_reward / retained_merchandise > max_subsidy_bps / 10_000
        breach_cond: z3.BoolRef = z3.And(
            combined_reward > zero,
            combined_reward * 10_000 > retained_merchandise * max_subsidy_bps,
        )

        solver = z3.Solver(ctx=world.ctx)
        solver.set("timeout", solver_timeout_ms)
        solver.add(*world.constraints)
        solver.add(*stacking_rules)
        solver.add(breach_cond)
        check_res = solver.check()
        if check_res == z3.unsat:
            continue
        if check_res != z3.sat:
            saw_timeout_unknown = True
            continue

        fallback_model = solver.model()

        # Beautify witness (prefer negative-margin >100% if achievable, round VND, minimal refund noise)
        opt = z3.Optimize(ctx=world.ctx)
        opt.set("timeout", optimize_timeout_ms)
        opt.add(*world.constraints)
        opt.add(*stacking_rules)
        opt.add(breach_cond)
        opt.add_soft(combined_reward > retained_merchandise, weight=45)
        _add_human_readability_soft_constraints(opt, world)

        chosen_model = opt.model() if opt.check() == z3.sat else fallback_model
        customer, txs = world.extract_model(chosen_model)

        chosen_indices = [
            idx
            for idx, flg in enumerate(use_flags)
            if z3.is_true(chosen_model.eval(flg, model_completion=True))
        ]

        # Mandatory Independent Python Oracle Verification
        breakdowns: list[CampaignPayoutBreakdown] = []
        oracle_combined = 0
        for idx in chosen_indices:
            entry = campaigns[idx]
            trace = evaluate_campaign(entry.spec, customer, txs)
            oracle_combined += trace.total_final_reward
            breakdowns.append(
                CampaignPayoutBreakdown(
                    campaign_id=entry.spec.campaign_id,
                    campaign_name=entry.spec.campaign_name,
                    owner_team_vi=entry.owner_team_vi,
                    final_reward_vnd=trace.total_final_reward,
                    trace=trace,
                )
            )

        oracle_retained = sum(
            tx.remaining_amount_for_basis(AmountBasis.NET_EXCL_SHIPPING)
            for tx in txs
            if tx.status != TxStatus.CANCELLED
        )
        oracle_same_tx = any(
            sum(1 for b in breakdowns if b.trace.steps[t].final_net_reward > 0) >= 2
            for t in range(len(txs))
        )
        oracle_breach = (
            oracle_same_tx
            and oracle_combined > 0
            and oracle_combined * 10_000 > oracle_retained * max_subsidy_bps
        )
        if not oracle_breach:
            raise RuntimeError("Stacking Z3 witness failed Python Oracle cross-verification!")

        eff_pct = (
            round((oracle_combined * 100.0) / float(oracle_retained), 2)
            if oracle_retained > 0
            else 999.99
        )
        neg_margin = oracle_combined > oracle_retained
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)

        triggered_ids = [campaigns[i].spec.campaign_id for i in chosen_indices]
        fix_advice = (
            f"Gắn chung `mutex_group = \"CORE_PROMO_POOL\"` (hoặc tắt `allow_stacking_other_promos`) "
            f"cho các chiến dịch xung đột ({', '.join(triggered_ids)}), đồng thời chuyển chính sách "
            f"hoàn tiền sang `RECOMPUTE_ON_REMAINING`."
        )
        return MultiCampaignStackingResult(
            is_safe_within_ceiling=False,
            verdict_status="BREACH_FOUND",
            is_negative_margin_exploit=neg_margin,
            max_subsidy_bps=max_subsidy_bps,
            solve_time_ms=elapsed,
            triggered_campaign_ids=triggered_ids,
            witness_customer=customer,
            witness_transactions=txs,
            retained_merchandise_vnd=oracle_retained,
            combined_final_reward_vnd=oracle_combined,
            effective_subsidy_rate_pct=eff_pct,
            per_campaign_breakdown=breakdowns,
            verified_by_python_oracle=True,
            remediation_vi=fix_advice,
        )

    elapsed_safe = round((time.perf_counter() - t0) * 1000.0, 2)
    if saw_timeout_unknown:
        return MultiCampaignStackingResult(
            is_safe_within_ceiling=False,
            verdict_status="SOLVER_TIMEOUT_UNKNOWN",
            is_negative_margin_exploit=False,
            max_subsidy_bps=max_subsidy_bps,
            solve_time_ms=elapsed_safe,
            remediation_vi=(
                f"CHƯA ĐỦ KẾT LUẬN: Bộ giải Z3 chạm ngưỡng thời gian chờ ({solver_timeout_ms}ms) "
                f"trong phạm vi K ≤ {max_horizon}. Cần duyệt thủ công quy tắc chồng mã trước khi phát hành."
            ),
        )
    return MultiCampaignStackingResult(
        is_safe_within_ceiling=True,
        verdict_status="SAFE_WITHIN_K",
        is_negative_margin_exploit=False,
        max_subsidy_bps=max_subsidy_bps,
        solve_time_ms=elapsed_safe,
        remediation_vi=(
            f"Trong phạm vi K ≤ {max_horizon} (mã giảm shop ngoài ≤ {max_external_discount_bps / 100:g}%), "
            f"Z3 không tìm thấy tổ hợp chồng mã nào vượt trần {max_subsidy_bps / 100:g}% doanh thu giữ lại."
        ),
    )
