"""Shopper Cart Counterfactual Optimizer (`P1.5`) powered by `z3.Optimize`.

Given a `CampaignSpec`, a shopper's `CustomerProfile`, optional prior settled transactions,
and the shopper's planned checkout cart (`planned_tx`), computes:
1. Exact current cashback & trap diagnostics via `ReferenceInterpreter`.
2. Optimal checkout adjustment (`optimal_tx`) maximizing net wallet cash saved
   (`current_out_of_pocket - new_out_of_pocket`), breaking ties on smallest cart top-up
   and fewest action changes.
3. Minimum cart top-up (`unlock_suggestion`) if `current_reward == 0` and adding goods
   unlocks a positive reward even when out-of-pocket increases slightly.
"""

from __future__ import annotations

from typing import Annotated, Literal

import z3
from pydantic import BaseModel, ConfigDict, Field

from app.engine.interpreter import evaluate_campaign
from app.engine.z3_compiler import (
    SOURCE_ORDER,
    STATUS_ORDER,
    SymbolicWorld,
    compile_campaign_spec,
    enum_to_code,
)
from app.llm.compiler import has_unresolved_source_conflict
from app.schema.promo_ir import (
    CampaignSpec,
    CoverageTier,
    CustomerProfile,
    OrderSequenceMode,
    PaymentSource,
    PayoutTrace,
    TxCategory,
    TxEvent,
    TxStatus,
)


class CartAdjustmentAdvice(BaseModel):
    """Concrete actionable recommendation synthesized by `z3.Optimize` for a shopper."""

    model_config = ConfigDict(extra="forbid")

    recommended_tx: TxEvent
    new_reward_vnd: int = Field(ge=0)
    added_merchandise_vnd: int = Field(ge=0)
    dropped_other_discount_vnd: int = Field(ge=0)
    switched_payment_source: PaymentSource | None = None
    adjusted_checkout_minute: int | None = None
    net_out_of_pocket_change_vnd: int = Field(
        description=(
            "Số tiền thực chi thay đổi (âm = khách tốn ít tiền túi hơn mà vẫn mua đủ hàng!)."
        )
    )
    net_benefit_gain_vnd: int = Field(
        description=("Tổng lợi ích ròng tăng thêm = (Thưởng mới - Thưởng cũ) - Giảm giá phụ bị bỏ.")
    )
    action_summary_vi: str


class ShopperCheckResult(BaseModel):
    """Full response for the B2C Shopper Cashback & Trap Checker (`/shopper`)."""

    model_config = ConfigDict(extra="forbid")

    qualifies_currently: bool
    current_reward_vnd: int = Field(ge=0)
    current_out_of_pocket_vnd: int = Field(ge=0)
    trap_warnings_vi: list[str]
    best_net_saving_advice: CartAdjustmentAdvice | None = None
    unlock_reward_advice: CartAdjustmentAdvice | None = None
    baseline_trace: PayoutTrace


_SOURCE_LABELS_VI: dict[PaymentSource, str] = {
    PaymentSource.MOMO_WALLET: "Số dư Ví MoMo",
    PaymentSource.POSTPAID_WALLET: "Ví Trả Sau",
    PaymentSource.LINKED_BANK: "Ngân hàng liên kết",
    PaymentSource.CREDIT_CARD: "Thẻ tín dụng Quốc tế",
}


def _fmt_vnd_dot(val: int) -> str:
    return f"{val:,}".replace(",", ".") + "đ"


def _describe_advice_vi(
    planned: TxEvent,
    rec: TxEvent,
    old_reward: int,
    new_reward: int,
    pocket_delta: int,
) -> str:
    actions: list[str] = []
    added = rec.gross_amount - planned.gross_amount
    if added > 0:
        actions.append(f"mua thêm {_fmt_vnd_dot(added)} tiền hàng")
    if rec.other_discount < planned.other_discount:
        dropped = planned.other_discount - rec.other_discount
        actions.append(f"gỡ mã giảm phụ {_fmt_vnd_dot(dropped)}")
    if not rec.has_other_promo and planned.has_other_promo:
        actions.append("tắt ưu đãi dùng kèm đang xung đột")
    if rec.payment_source != planned.payment_source:
        actions.append(f"đổi nguồn tiền sang {_SOURCE_LABELS_VI[rec.payment_source]}")
    if rec.created_minute != planned.created_minute:
        h, m = divmod(rec.created_minute, 60)
        actions.append(f"thanh toán vào khung giờ {h:02d}:{m:02d}")

    act_str = ", ".join(actions) if actions else "giữ nguyên giỏ hàng"
    if pocket_delta < 0:
        return (
            f"Chỉ cần {act_str}: nhận hoàn {_fmt_vnd_dot(new_reward)} "
            f"(tăng +{_fmt_vnd_dot(new_reward - old_reward)}), "
            f"giúp bạn tiết kiệm thẳng {_fmt_vnd_dot(-pocket_delta)} tiền thực chi!"
        )
    return (
        f"Gợi ý mở khóa ưu đãi: {act_str} để nhận {_fmt_vnd_dot(new_reward)} tiền hoàn "
        f"(chỉ bù thêm {_fmt_vnd_dot(pocket_delta)} cho phần hàng mua thêm)."
    )


def optimize_shopper_cart(
    spec: CampaignSpec,
    customer: CustomerProfile,
    planned_tx: TxEvent,
    prior_transactions: list[TxEvent] | None = None,
    max_topup_vnd: int = 200_000,
    allowed_user_sources: list[PaymentSource] | None = None,
) -> ShopperCheckResult:
    """Evaluate `planned_tx` and synthesize optimal checkout adjustments via `z3.Optimize`."""
    priors = list(prior_transactions or [])
    k = len(priors) + 1

    # Re-index planned_tx cleanly as the K-th transaction
    normalized_priors: list[TxEvent] = []
    for idx, p_tx in enumerate(priors, start=1):
        normalized_priors.append(p_tx.model_copy(update={"tx_index": idx}))

    min_valid_abs = normalized_priors[-1].created_abs_minute if normalized_priors else 0
    planned_abs = max(min_valid_abs, planned_tx.created_abs_minute)
    target_tx = planned_tx.model_copy(
        update={
            "tx_index": k,
            "created_day": planned_abs // 1440,
            "created_minute": planned_abs % 1440,
            "status": TxStatus.SUCCESS,
            "refund_amount": 0,
            "refund_lag_minutes": 0,
        }
    )

    baseline_history = [*normalized_priors, target_tx]
    baseline_trace = evaluate_campaign(spec, customer, baseline_history)
    last_step = baseline_trace.steps[-1]
    current_reward = last_step.final_net_reward
    current_pocket = target_tx.net_incl_shipping - current_reward
    if (
        spec.unmodeled_clauses
        or has_unresolved_source_conflict(spec)
        or any(clause.tier != CoverageTier.FORMALIZED for clause in spec.clause_coverage)
    ):
        return ShopperCheckResult(
            qualifies_currently=False,
            current_reward_vnd=current_reward,
            current_out_of_pocket_vnd=current_pocket,
            trap_warnings_vi=["Số tiền chỉ tính trên phần thể lệ đã mô hình hóa. "
                              "Cần người duyệt trước khi tư vấn điều chỉnh đơn."],
            baseline_trace=baseline_trace,
        )

    # Build symbolic optimization problem where tx 1..K-1 and customer are pinned,
    # and tx K can adjust controllable checkout levers.
    world = SymbolicWorld(horizon=k, prefix="cart")
    compiled = compile_campaign_spec(world, spec)

    from app.engine.z3_compiler import (
        CATEGORY_ORDER,
        LINKED_BANK_ORDER,
        SEGMENT_ORDER,
    )

    pins: list[z3.BoolRef] = [
        world.is_new_user == world.bval(customer.is_new_user),
        world.kyc_verified == world.bval(customer.kyc_verified),
        world.linked_bank_code
        == world.ival(enum_to_code(customer.linked_bank_status, LINKED_BANK_ORDER)),
        world.segment_code == world.ival(enum_to_code(customer.segment, SEGMENT_ORDER)),
    ]
    for sym_p, conc_p in zip(world.txs[:-1], normalized_priors, strict=True):
        pins.extend(
            [
                sym_p.created_day == world.ival(conc_p.created_day),
                sym_p.created_minute == world.ival(conc_p.created_minute),
                sym_p.payment_lag_minutes == world.ival(conc_p.payment_lag_minutes),
                sym_p.gross_amount == world.ival(conc_p.gross_amount),
                sym_p.other_discount == world.ival(conc_p.other_discount),
                sym_p.shipping_fee == world.ival(conc_p.shipping_fee),
                sym_p.category_code == world.ival(enum_to_code(conc_p.category, CATEGORY_ORDER)),
                sym_p.source_code == world.ival(enum_to_code(conc_p.payment_source, SOURCE_ORDER)),
                sym_p.merchant_whitelisted == world.bval(conc_p.merchant_whitelisted),
                sym_p.has_other_promo == world.bval(conc_p.has_other_promo),
                sym_p.status_code == world.ival(enum_to_code(conc_p.status, STATUS_ORDER)),
                sym_p.refund_amount == world.ival(conc_p.refund_amount),
                sym_p.refund_lag_minutes == world.ival(conc_p.refund_lag_minutes),
            ]
        )

    sym_k = world.txs[-1]
    avail_sources = allowed_user_sources or list(PaymentSource)
    source_disjuncts = [
        sym_k.source_code == world.ival(enum_to_code(s, SOURCE_ORDER)) for s in avail_sources
    ]
    source_cond = source_disjuncts[0] if len(source_disjuncts) == 1 else z3.Or(*source_disjuncts)
    zero = world.ival(0)

    pins.extend(
        [
            sym_k.created_day == world.ival(target_tx.created_day),
            sym_k.created_minute >= world.ival(target_tx.created_minute),
            sym_k.payment_lag_minutes == zero,
            sym_k.shipping_fee == world.ival(target_tx.shipping_fee),
            sym_k.category_code == world.ival(enum_to_code(target_tx.category, CATEGORY_ORDER)),
            sym_k.merchant_whitelisted == world.bval(target_tx.merchant_whitelisted),
            sym_k.status_code == world.ival(enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)),
            sym_k.refund_amount == zero,
            sym_k.refund_lag_minutes == zero,
            sym_k.gross_amount >= world.ival(target_tx.gross_amount),
            sym_k.gross_amount <= world.ival(target_tx.gross_amount + max_topup_vnd),
            z3.Or(
                sym_k.other_discount == world.ival(target_tx.other_discount),
                sym_k.other_discount == zero,
            ),
            z3.Implies(
                world.bval(not target_tx.has_other_promo),
                sym_k.has_other_promo == world.bval(False),
            ),
            z3.Implies(
                z3.And(
                    world.bval(target_tx.has_other_promo),
                    sym_k.has_other_promo == world.bval(False),
                ),
                sym_k.other_discount == zero,
            ),
            source_cond,
        ]
    )

    new_k_reward = compiled.step_final_rewards[-1]
    new_pocket: z3.ArithRef = sym_k.net_incl_shipping - new_k_reward
    added_goods: z3.ArithRef = sym_k.gross_amount - world.ival(target_tx.gross_amount)

    def _build_advice(
        model: z3.ModelRef, *, require_strict_saving: bool = False
    ) -> CartAdjustmentAdvice | None:
        _, extracted_txs = world.extract_model(model)
        rec_tx = extracted_txs[-1]
        verify_trace = evaluate_campaign(spec, customer, [*normalized_priors, rec_tx])
        rec_reward = verify_trace.steps[-1].final_net_reward
        rec_pocket = rec_tx.net_incl_shipping - rec_reward
        pocket_delta = rec_pocket - current_pocket
        dropped_disc = target_tx.other_discount - rec_tx.other_discount
        net_benefit_gain = (rec_reward - current_reward) - dropped_disc

        # Defense-in-depth Oracle guard: never emit vacuous advice when reward does not improve
        if rec_reward <= current_reward:
            return None
        if require_strict_saving and pocket_delta >= 0:
            return None

        return CartAdjustmentAdvice(
            recommended_tx=rec_tx,
            new_reward_vnd=rec_reward,
            added_merchandise_vnd=rec_tx.gross_amount - target_tx.gross_amount,
            dropped_other_discount_vnd=dropped_disc,
            switched_payment_source=(
                rec_tx.payment_source if rec_tx.payment_source != target_tx.payment_source else None
            ),
            adjusted_checkout_minute=(
                rec_tx.created_minute if rec_tx.created_minute != target_tx.created_minute else None
            ),
            net_out_of_pocket_change_vnd=pocket_delta,
            net_benefit_gain_vnd=net_benefit_gain,
            action_summary_vi=_describe_advice_vi(
                target_tx, rec_tx, current_reward, rec_reward, pocket_delta
            ),
        )

    # Mode 1: Strict Out-of-Pocket Cash Reduction (`new_pocket < current_pocket`)
    best_saving: CartAdjustmentAdvice | None = None
    opt_save = z3.Optimize(ctx=world.ctx)
    opt_save.set("timeout", 250)
    opt_save.add(*world.constraints, *pins)
    opt_save.add(new_pocket < world.ival(current_pocket))
    opt_save.minimize(new_pocket)
    opt_save.minimize(added_goods)
    opt_save.add_soft(
        sym_k.source_code == world.ival(enum_to_code(target_tx.payment_source, SOURCE_ORDER)),
        weight=10,
    )
    opt_save.add_soft(sym_k.created_minute == world.ival(target_tx.created_minute), weight=10)
    opt_save.add_soft(sym_k.gross_d1 == zero, weight=5)

    if opt_save.check() == z3.sat:
        best_saving = _build_advice(opt_save.model(), require_strict_saving=True)

    unlock_advice: CartAdjustmentAdvice | None = None
    if current_reward == 0 and best_saving is None:
        opt_unlock = z3.Optimize(ctx=world.ctx)
        opt_unlock.set("timeout", 250)
        opt_unlock.add(*world.constraints, *pins)
        opt_unlock.add(new_k_reward > zero)
        opt_unlock.minimize(added_goods)
        opt_unlock.minimize(new_pocket)
        opt_unlock.add_soft(
            sym_k.source_code == world.ival(enum_to_code(target_tx.payment_source, SOURCE_ORDER)),
            weight=10,
        )
        opt_unlock.add_soft(sym_k.created_minute == world.ival(target_tx.created_minute), weight=10)
        if opt_unlock.check() == z3.sat:
            unlock_advice = _build_advice(opt_unlock.model(), require_strict_saving=False)

    return ShopperCheckResult(
        qualifies_currently=(current_reward > 0),
        current_reward_vnd=current_reward,
        current_out_of_pocket_vnd=current_pocket,
        trap_warnings_vi=last_step.rejection_or_adjustment_reasons,
        best_net_saving_advice=best_saving,
        unlock_reward_advice=unlock_advice,
        baseline_trace=baseline_trace,
    )


# =============================================================================
# UPGRADE P7.5: STATEFUL MULTI-VOUCHER & ORDER-SPLITTING OPTIMIZER
# =============================================================================


class ShoppingCartItem(BaseModel):
    """Individual item in a shopper's basket for split-vs-merge optimization."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, max_length=40)
    name_vi: str = Field(min_length=1, max_length=120)
    price_vnd: Annotated[int, Field(ge=1_000, le=50_000_000)]
    category: TxCategory = TxCategory.ECOMMERCE


class PlannedSubOrderExecution(BaseModel):
    """Exact execution step in an optimal checkout plan (Order #1, Order #2...)."""

    model_config = ConfigDict(extra="forbid")

    order_step: int = Field(ge=1, le=2)
    items: list[ShoppingCartItem]
    merchandise_subtotal_vnd: int = Field(ge=0)
    shipping_fee_vnd: int = Field(ge=0)
    applied_campaign_id: str
    applied_campaign_name: str
    recommended_payment_source: PaymentSource
    earned_cashback_vnd: int = Field(ge=0)
    net_out_of_pocket_vnd: int = Field(ge=0)


class MultiVoucherSplitResult(BaseModel):
    """Comparison of Optimal Split/Sequence Plan vs Best Merged Single-Order Plan."""

    model_config = ConfigDict(extra="forbid")

    recommended_strategy: Literal["SPLIT_2_ORDERS", "MERGE_1_ORDER"]
    optimal_steps: list[PlannedSubOrderExecution]
    optimal_total_merchandise_vnd: int = Field(ge=0)
    optimal_total_shipping_vnd: int = Field(ge=0)
    optimal_total_cashback_vnd: int = Field(ge=0)
    optimal_net_out_of_pocket_vnd: int = Field(ge=0)
    merged_best_cashback_vnd: int = Field(ge=0)
    merged_best_out_of_pocket_vnd: int = Field(ge=0)
    extra_net_saving_vs_merge_vnd: int = Field(
        description="Số tiền thực chi tiết kiệm thêm của phương án tối ưu so với gộp 1 đơn (>= 0)."
    )
    sequence_sensitivity_note_vi: str | None = None
    headline_advice_vi: str


def _build_tx_for_voucher(
    sub_items: list[ShoppingCartItem],
    voucher: CampaignSpec,
    tx_index: int,
    created_minute: int,
    shipping_fee_vnd: int,
    payment_source: PaymentSource,
) -> TxEvent | None:
    """Build a permutation-invariant `TxEvent` over ONLY items matching `voucher`'s categories.

    If `sub_items` contains mixed categories (e.g. `FNB 50k + ECOMMERCE 60k`) and `voucher`
    only allows `FNB`, ONLY the `50k` of `FNB` items counts toward `gross_amount` — regardless
    of item order in the list! If zero items match `voucher`'s categories, returns `None`.
    """
    allowed_cats = set(voucher.eligibility.allowed_categories)
    matching = [it for it in sub_items if it.category in allowed_cats]
    if not matching:
        return None
    canonical_cat = sorted(matching, key=lambda x: x.category.value)[0].category
    return TxEvent(
        tx_index=tx_index,
        created_day=0,
        created_minute=created_minute,
        gross_amount=sum(i.price_vnd for i in matching),
        shipping_fee=shipping_fee_vnd,
        category=canonical_cat,
        payment_source=payment_source,
        status=TxStatus.SUCCESS,
    )


def _eval_two_order_plan(
    sub1_items: list[ShoppingCartItem],
    sub2_items: list[ShoppingCartItem],
    v1: CampaignSpec,
    ps1: PaymentSource,
    v2: CampaignSpec,
    ps2: PaymentSource,
    customer: CustomerProfile,
    shipping_fee_per_order_vnd: int,
    checkout_minute: int,
) -> tuple[int, int]:
    """Deterministically evaluate `(reward_order_1, reward_order_2)` respecting order state."""
    min2 = min(1439, checkout_minute + 5)
    tx1_for_v1 = _build_tx_for_voucher(
        sub1_items, v1, 1, checkout_minute, shipping_fee_per_order_vnd, ps1
    )
    tx2_for_v2 = _build_tx_for_voucher(
        sub2_items, v2, 2, min2, shipping_fee_per_order_vnd, ps2
    )

    if v1.campaign_id == v2.campaign_id:
        # Even if one sub-order has 0 matching items for `v1`, Order #1 still occurred as a paid order!
        fallback_tx1 = tx1_for_v1 or TxEvent(
            tx_index=1,
            created_day=0,
            created_minute=checkout_minute,
            gross_amount=sum(i.price_vnd for i in sub1_items),
            shipping_fee=shipping_fee_per_order_vnd,
            category=sorted(sub1_items, key=lambda x: x.category.value)[0].category,
            payment_source=ps1,
            status=TxStatus.SUCCESS,
        )
        fallback_tx2 = tx2_for_v2 or TxEvent(
            tx_index=2,
            created_day=0,
            created_minute=min2,
            gross_amount=sum(i.price_vnd for i in sub2_items),
            shipping_fee=shipping_fee_per_order_vnd,
            category=sorted(sub2_items, key=lambda x: x.category.value)[0].category,
            payment_source=ps2,
            status=TxStatus.SUCCESS,
        )
        trace_both = evaluate_campaign(v1, customer, [fallback_tx1, fallback_tx2])
        r1 = trace_both.steps[0].final_net_reward if tx1_for_v1 is not None else 0
        r2 = trace_both.steps[1].final_net_reward if tx2_for_v2 is not None else 0
        return r1, r2

    r1 = (
        evaluate_campaign(v1, customer, [tx1_for_v1]).steps[0].final_net_reward
        if tx1_for_v1 is not None
        else 0
    )

    if tx2_for_v2 is None:
        return r1, 0

    seq2 = v2.eligibility.order_sequence_mode
    if seq2 in (OrderSequenceMode.FIRST_SUCCESSFUL_TX, OrderSequenceMode.FIRST_ATTEMPTED_TX):
        r2 = 0
    elif seq2 == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX:
        if v2.eligibility.exact_nth_order == 2:
            c2 = customer.model_copy(update={"is_new_user": False})
            v2_relaxed = v2.model_copy(
                update={
                    "eligibility": v2.eligibility.model_copy(
                        update={"order_sequence_mode": OrderSequenceMode.ALL_QUALIFYING}
                    )
                }
            )
            r2 = evaluate_campaign(
                v2_relaxed, c2, [tx2_for_v2.model_copy(update={"tx_index": 1})]
            ).steps[0].final_net_reward
        else:
            r2 = 0
    else:
        c2 = customer.model_copy(update={"is_new_user": False})
        r2 = evaluate_campaign(v2, c2, [tx2_for_v2.model_copy(update={"tx_index": 1})]).steps[
            0
        ].final_net_reward

    return r1, r2


# Service categories that CANNOT be merged into one checkout receipt with another service
_NON_MERGEABLE_SERVICES: frozenset[TxCategory] = frozenset(
    {
        TxCategory.MOVIE,
        TxCategory.BILL_ELECTRIC,
        TxCategory.BILL_WATER,
        TxCategory.TELECOM_TOPUP,
        TxCategory.P2P_TRANSFER,
    }
)


def _can_checkout_as_single_order(sub_items: list[ShoppingCartItem]) -> bool:
    """Return False if `sub_items` mixes incompatible merchant/service types (e.g. Movie + Rice)."""
    cats = {it.category for it in sub_items}
    if len(cats) <= 1:
        return True
    # Any non-mergeable standalone service cannot share 1 receipt with a different category
    return not any(c in _NON_MERGEABLE_SERVICES for c in cats)


def _candidate_sources_for_voucher(
    voucher: CampaignSpec, allowed_user_sources: list[PaymentSource] | None
) -> list[PaymentSource]:
    v_sources = voucher.eligibility.allowed_payment_sources or [PaymentSource.MOMO_WALLET]
    if not allowed_user_sources:
        return list(v_sources)
    user_set = set(allowed_user_sources)
    return [s for s in v_sources if s in user_set]


def optimize_multi_voucher_order_split(
    items: list[ShoppingCartItem],
    vouchers: list[CampaignSpec],
    customer: CustomerProfile,
    shipping_fee_per_order_vnd: int = 0,
    checkout_minute: int = 730,
    allowed_user_sources: list[PaymentSource] | None = None,
) -> MultiVoucherSplitResult:
    """Find global optimum across merging vs ordered 2-way splitting, voucher & payment choices."""
    if not items or len(items) > 6:
        raise ValueError("Danh sách giỏ hàng cần từ 1 đến 6 món.")
    if not vouchers or len(vouchers) > 6:
        raise ValueError("Danh sách Ví Ưu Đãi cần từ 1 đến 6 voucher.")
    if any(
        v.unmodeled_clauses
        or has_unresolved_source_conflict(v)
        or any(cl.tier != CoverageTier.FORMALIZED for cl in v.clause_coverage)
        for v in vouchers
    ):
        raise ValueError("Có voucher cần người duyệt thể lệ trước khi tối ưu giỏ hàng.")

    total_merch = sum(i.price_vnd for i in items)
    default_ps = (
        allowed_user_sources[0] if allowed_user_sources else PaymentSource.MOMO_WALLET
    )
    can_merge_all = _can_checkout_as_single_order(items)

    # 1. Evaluate ALL Merged 1-Order candidates `(v, ps)` (only if categories are mergeable!)
    best_merge_reward = 0
    best_merge_v = vouchers[0]
    best_merge_ps = default_ps

    if can_merge_all:
        best_merge_reward = -1
        for v in vouchers:
            candidate_sources = _candidate_sources_for_voucher(v, allowed_user_sources)
            for ps in candidate_sources:
                tx_merged = _build_tx_for_voucher(
                    items, v, 1, checkout_minute, shipping_fee_per_order_vnd, ps
                )
                rw = (
                    evaluate_campaign(v, customer, [tx_merged]).steps[0].final_net_reward
                    if tx_merged is not None
                    else 0
                )
                if rw > best_merge_reward:
                    best_merge_reward = rw
                    best_merge_v = v
                    best_merge_ps = ps
        if best_merge_reward < 0:
            best_merge_reward = 0

    merged_pocket = total_merch + shipping_fee_per_order_vnd - best_merge_reward
    merged_step = PlannedSubOrderExecution(
        order_step=1,
        items=items,
        merchandise_subtotal_vnd=total_merch,
        shipping_fee_vnd=shipping_fee_per_order_vnd,
        applied_campaign_id=best_merge_v.campaign_id,
        applied_campaign_name=best_merge_v.campaign_name,
        recommended_payment_source=best_merge_ps,
        earned_cashback_vnd=best_merge_reward,
        net_out_of_pocket_vnd=merged_pocket,
    )

    if len(items) < 2:
        return MultiVoucherSplitResult(
            recommended_strategy="MERGE_1_ORDER",
            optimal_steps=[merged_step],
            optimal_total_merchandise_vnd=total_merch,
            optimal_total_shipping_vnd=shipping_fee_per_order_vnd,
            optimal_total_cashback_vnd=best_merge_reward,
            optimal_net_out_of_pocket_vnd=merged_pocket,
            merged_best_cashback_vnd=best_merge_reward,
            merged_best_out_of_pocket_vnd=merged_pocket,
            extra_net_saving_vs_merge_vnd=0,
            headline_advice_vi=(
                f"Giỏ hàng có 1 món: Áp dụng '{best_merge_v.campaign_name}' thanh toán bằng "
                f"{_SOURCE_LABELS_VI[best_merge_ps]} để nhận hoàn {best_merge_reward:,}đ.".replace(",", ".")
            ),
        )

    # 2. Evaluate ALL Ordered 2-Order Partitions `(mask = 1 .. 2^N - 2)`
    n = len(items)
    # If incompatible services CANNOT legally be merged into 1 receipt, force searching valid splits!
    best_split_pocket = merged_pocket if can_merge_all else 10**12
    best_split_steps: list[PlannedSubOrderExecution] | None = None
    best_split_cashback = best_merge_reward
    seq_warning: str | None = None

    for mask in range(1, (1 << n) - 1):
        sub1 = [items[i] for i in range(n) if (mask & (1 << i)) != 0]
        sub2 = [items[i] for i in range(n) if (mask & (1 << i)) == 0]
        if not (_can_checkout_as_single_order(sub1) and _can_checkout_as_single_order(sub2)):
            continue
        m1 = sum(i.price_vnd for i in sub1)
        m2 = sum(i.price_vnd for i in sub2)

        for v1 in vouchers:
            ps1_list = _candidate_sources_for_voucher(v1, allowed_user_sources) or [default_ps]
            for v2 in vouchers:
                ps2_list = _candidate_sources_for_voucher(v2, allowed_user_sources) or [default_ps]
                for ps1 in ps1_list:
                    for ps2 in ps2_list:
                        r1, r2 = _eval_two_order_plan(
                            sub1,
                            sub2,
                            v1,
                            ps1,
                            v2,
                            ps2,
                            customer,
                            shipping_fee_per_order_vnd,
                            checkout_minute,
                        )
                        # Zero out reward if source wasn't actually allowed by user wallet
                        if allowed_user_sources:
                            if ps1 not in v1.eligibility.allowed_payment_sources:
                                r1 = 0
                            if ps2 not in v2.eligibility.allowed_payment_sources:
                                r2 = 0
                        tot_cb = r1 + r2
                        tot_ship = 2 * shipping_fee_per_order_vnd
                        tot_pocket = total_merch + tot_ship - tot_cb

                        if tot_pocket < best_split_pocket:
                            best_split_pocket = tot_pocket
                            best_split_cashback = tot_cb
                            # Check if reversing Order #1 and Order #2 loses cashback!
                            rev_r1, rev_r2 = _eval_two_order_plan(
                                sub2,
                                sub1,
                                v2,
                                ps2,
                                v1,
                                ps1,
                                customer,
                                shipping_fee_per_order_vnd,
                                checkout_minute,
                            )
                            if (rev_r1 + rev_r2) < tot_cb:
                                lost = tot_cb - (rev_r1 + rev_r2)
                                seq_warning = (
                                    f"LƯU Ý THỨ TỰ SỐNG CÒN: Phải thanh toán Đơn #1 "
                                    f"('{v1.campaign_name}') TRƯỚC rồi mới đặt Đơn #2! Nếu đặt ngược "
                                    f"thứ tự bạn sẽ mất tư cách Bạn Mới / Đơn đầu và hụt mất "
                                    f"{lost:,}đ!".replace(",", ".")
                                )
                            else:
                                seq_warning = None

                            best_split_steps = [
                                PlannedSubOrderExecution(
                                    order_step=1,
                                    items=sub1,
                                    merchandise_subtotal_vnd=m1,
                                    shipping_fee_vnd=shipping_fee_per_order_vnd,
                                    applied_campaign_id=v1.campaign_id,
                                    applied_campaign_name=v1.campaign_name,
                                    recommended_payment_source=ps1,
                                    earned_cashback_vnd=r1,
                                    net_out_of_pocket_vnd=m1 + shipping_fee_per_order_vnd - r1,
                                ),
                                PlannedSubOrderExecution(
                                    order_step=2,
                                    items=sub2,
                                    merchandise_subtotal_vnd=m2,
                                    shipping_fee_vnd=shipping_fee_per_order_vnd,
                                    applied_campaign_id=v2.campaign_id,
                                    applied_campaign_name=v2.campaign_name,
                                    recommended_payment_source=ps2,
                                    earned_cashback_vnd=r2,
                                    net_out_of_pocket_vnd=m2 + shipping_fee_per_order_vnd - r2,
                                ),
                            ]

    if best_split_steps is not None:
        extra_saved = max(0, merged_pocket - best_split_pocket) if can_merge_all else 0
        headline_split = (
            (
                f"TÁCH THÀNH 2 ĐƠN LỜI HƠN {extra_saved:,}đ (đã trừ phí ship): Tổng hoàn "
                f"{best_split_cashback:,}đ so với {best_merge_reward:,}đ khi gộp chung 1 đơn!"
            )
            if can_merge_all
            else (
                f"BẮT BUỘC TÁCH 2 ĐƠN (dịch vụ khác ngành không thể gộp chung 1 hóa đơn): "
                f"Tổng hoàn tối ưu {best_split_cashback:,}đ!"
            )
        ).replace(",", ".")
        return MultiVoucherSplitResult(
            recommended_strategy="SPLIT_2_ORDERS",
            optimal_steps=best_split_steps,
            optimal_total_merchandise_vnd=total_merch,
            optimal_total_shipping_vnd=2 * shipping_fee_per_order_vnd,
            optimal_total_cashback_vnd=best_split_cashback,
            optimal_net_out_of_pocket_vnd=best_split_pocket,
            merged_best_cashback_vnd=best_merge_reward,
            merged_best_out_of_pocket_vnd=merged_pocket,
            extra_net_saving_vs_merge_vnd=extra_saved,
            sequence_sensitivity_note_vi=seq_warning,
            headline_advice_vi=headline_split,
        )

    if not can_merge_all:
        raise ValueError(
            "Các nhóm dịch vụ trong giỏ không thể thanh toán chung. "
            "Không có phương án hợp lệ trong phạm vi tối đa hai đơn."
        )

    ship_note = (
        f" (do tách đơn phát sinh thêm {shipping_fee_per_order_vnd:,}đ phí ship)"
        if shipping_fee_per_order_vnd > 0
        else ""
    ).replace(",", ".")
    return MultiVoucherSplitResult(
        recommended_strategy="MERGE_1_ORDER",
        optimal_steps=[merged_step],
        optimal_total_merchandise_vnd=total_merch,
        optimal_total_shipping_vnd=shipping_fee_per_order_vnd,
        optimal_total_cashback_vnd=best_merge_reward,
        optimal_net_out_of_pocket_vnd=merged_pocket,
        merged_best_cashback_vnd=best_merge_reward,
        merged_best_out_of_pocket_vnd=merged_pocket,
        extra_net_saving_vs_merge_vnd=0,
        headline_advice_vi=(
            f"NÊN GỘP CHUNG 1 ĐƠN{ship_note}: Áp mã '{best_merge_v.campaign_name}' qua "
            f"{_SOURCE_LABELS_VI[best_merge_ps]} nhận {best_merge_reward:,}đ là tối ưu nhất!".replace(",", ".")
        ),
    )
