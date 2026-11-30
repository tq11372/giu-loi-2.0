"""Pure QF_LIA Z3 SMT Compiler (`Z3Compiler`) with Per-Solve Isolated `z3.Context`.

Key Architectural Guarantees:
1. Thread-Safe Concurrent Isolation (Radar #7 / Gate 5):
   Every `SymbolicWorld` owns an isolated `z3.Context()` so 20+ concurrent API worker
   threads solve in parallel with zero C++ AST refcount races on `z3.main_ctx()`.
2. Zero Non-Linear Arithmetic & Zero `div`/`mod` Theory Overhead:
   Every integer division and modulo is encoded via Euclidean quotient-remainder witnesses
   `dividend == divisor * q + r` (`0 <= r < divisor`) with AST memoization.
3. 1-to-1 Semantic Isomorphism with `ReferenceInterpreter`.
"""

from __future__ import annotations

from dataclasses import dataclass

import z3

from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    ClawbackPolicy,
    ComparisonOp,
    CustomerProfile,
    LinkedBankStatus,
    MonetaryCapBehavior,
    OrderSequenceMode,
    PaymentSource,
    QuotaConsumptionMode,
    RewardFormula,
    RewardType,
    RoundingMode,
    TimeReferenceMode,
    TxCategory,
    TxEvent,
    TxStatus,
    UserSegment,
)

LINKED_BANK_ORDER: tuple[LinkedBankStatus, ...] = tuple(LinkedBankStatus)
SEGMENT_ORDER: tuple[UserSegment, ...] = tuple(UserSegment)
STATUS_ORDER: tuple[TxStatus, ...] = tuple(TxStatus)
CATEGORY_ORDER: tuple[TxCategory, ...] = tuple(TxCategory)
SOURCE_ORDER: tuple[PaymentSource, ...] = tuple(PaymentSource)


def enum_to_code[TEnum](value: TEnum, order: tuple[TEnum, ...]) -> int:
    """Map an enum member to its canonical 0-based integer code."""
    return order.index(value)


def code_to_enum[TEnum](code: int, order: tuple[TEnum, ...]) -> TEnum:
    """Map a 0-based integer code back to its enum member."""
    return order[code]


def z3_min(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    """Symbolic `min(a, b)` on matching `z3.Context`."""
    res: z3.ArithRef = z3.If(a <= b, a, b, ctx=a.ctx)
    return res


def z3_max(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    """Symbolic `max(a, b)` on matching `z3.Context`."""
    res: z3.ArithRef = z3.If(a >= b, a, b, ctx=a.ctx)
    return res


@dataclass
class SymbolicTxVars:
    """Symbolic Z3 variables and derived pure-LIA quantities for transaction `tx_index`."""

    ctx: z3.Context
    tx_index: int
    created_day: z3.ArithRef
    created_minute: z3.ArithRef
    payment_lag_minutes: z3.ArithRef
    paid_day: z3.ArithRef
    paid_minute: z3.ArithRef
    gross_amount: z3.ArithRef
    gross_d50k: z3.ArithRef
    gross_d10k: z3.ArithRef
    gross_d1k: z3.ArithRef
    gross_d1: z3.ArithRef
    other_discount: z3.ArithRef
    disc_rem_1k: z3.ArithRef
    shipping_fee: z3.ArithRef
    category_code: z3.ArithRef
    source_code: z3.ArithRef
    merchant_whitelisted: z3.BoolRef
    has_other_promo: z3.BoolRef
    status_code: z3.ArithRef
    refund_amount: z3.ArithRef
    refund_rem_1k: z3.ArithRef
    refund_lag_minutes: z3.ArithRef

    @property
    def created_abs_minute(self) -> z3.ArithRef:
        res: z3.ArithRef = self.created_day * 1440 + self.created_minute
        return res

    @property
    def paid_abs_minute(self) -> z3.ArithRef:
        res: z3.ArithRef = self.created_day * 1440 + self.created_minute + self.payment_lag_minutes
        return res

    @property
    def refund_abs_minute(self) -> z3.ArithRef:
        res: z3.ArithRef = self.paid_abs_minute + self.refund_lag_minutes
        return res

    @property
    def net_excl_shipping(self) -> z3.ArithRef:
        res: z3.ArithRef = self.gross_amount - self.other_discount
        return res

    @property
    def net_incl_shipping(self) -> z3.ArithRef:
        res: z3.ArithRef = self.gross_amount - self.other_discount + self.shipping_fee
        return res

    def amount_for_basis(self, basis: AmountBasis) -> z3.ArithRef:
        if basis == AmountBasis.GROSS:
            return self.gross_amount
        if basis == AmountBasis.NET_EXCL_SHIPPING:
            return self.net_excl_shipping
        return self.net_incl_shipping

    def remaining_amount_for_basis(self, basis: AmountBasis) -> z3.ArithRef:
        cancelled_code = enum_to_code(TxStatus.CANCELLED, STATUS_ORDER)
        full_ref_code = enum_to_code(TxStatus.REFUNDED_FULL, STATUS_ORDER)
        zero = z3.IntVal(0, ctx=self.ctx)
        is_zeroed = z3.Or(
            self.status_code == z3.IntVal(cancelled_code, ctx=self.ctx),
            self.status_code == z3.IntVal(full_ref_code, ctx=self.ctx),
        )
        raw_rem = z3_max(zero, self.amount_for_basis(basis) - self.refund_amount)
        res: z3.ArithRef = z3.If(is_zeroed, zero, raw_rem, ctx=self.ctx)
        return res


@dataclass
class CompiledCampaignOutputs:
    """Symbolic outputs produced when compiling one `CampaignSpec` onto a `SymbolicWorld`."""

    step_initial_rewards: list[z3.ArithRef]
    step_final_rewards: list[z3.ArithRef]
    total_final_reward: z3.ArithRef


class SymbolicWorld:
    """Thread-isolated symbolic universe of `CustomerProfile` and `horizon` transactions."""

    def __init__(
        self,
        horizon: int,
        prefix: str = "w",
        ctx: z3.Context | None = None,
        allow_interleaved_refunds: bool = True,
    ) -> None:
        if not (1 <= horizon <= 10):
            raise ValueError("horizon must be between 1 and 10.")
        self.ctx: z3.Context = ctx if ctx is not None else z3.Context()
        self.horizon = horizon
        self.prefix = prefix
        self.allow_interleaved_refunds = allow_interleaved_refunds
        self._aux_counter = 0
        self._div_cache: dict[tuple[int, int], z3.ArithRef] = {}
        self.compiled_campaigns: dict[tuple[str, str, str], CompiledCampaignOutputs] = {}
        self.constraints: list[z3.BoolRef] = []

        self.is_new_user = z3.Bool(f"{prefix}_u_new", ctx=self.ctx)
        self.kyc_verified = z3.Bool(f"{prefix}_u_kyc", ctx=self.ctx)
        self.linked_bank_code = z3.Int(f"{prefix}_u_bank", ctx=self.ctx)
        self.segment_code = z3.Int(f"{prefix}_u_seg", ctx=self.ctx)

        self.constraints.extend(
            [
                self.linked_bank_code >= 0,
                self.linked_bank_code < len(LINKED_BANK_ORDER),
                self.segment_code >= 0,
                self.segment_code < len(SEGMENT_ORDER),
            ]
        )

        self.txs: list[SymbolicTxVars] = []
        cancelled_code = enum_to_code(TxStatus.CANCELLED, STATUS_ORDER)
        success_code = enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)
        full_ref_code = enum_to_code(TxStatus.REFUNDED_FULL, STATUS_ORDER)
        part_ref_code = enum_to_code(TxStatus.REFUNDED_PARTIAL, STATUS_ORDER)

        for idx in range(1, horizon + 1):
            p = f"{prefix}_t{idx}"
            c_day = z3.Int(f"{p}_cday", ctx=self.ctx)
            c_min = z3.Int(f"{p}_cmin", ctx=self.ctx)
            lag = z3.Int(f"{p}_lag", ctx=self.ctx)
            p_day = z3.Int(f"{p}_pday", ctx=self.ctx)
            p_min = z3.Int(f"{p}_pmin", ctx=self.ctx)

            gross = z3.Int(f"{p}_gross", ctx=self.ctx)
            d50k = z3.Int(f"{p}_d50k", ctx=self.ctx)
            d10k = z3.Int(f"{p}_d10k", ctx=self.ctx)
            d1k = z3.Int(f"{p}_d1k", ctx=self.ctx)
            d1 = z3.Int(f"{p}_d1", ctx=self.ctx)

            disc = z3.Int(f"{p}_disc", ctx=self.ctx)
            disc_q1k = z3.Int(f"{p}_disc_q1k", ctx=self.ctx)
            disc_r1k = z3.Int(f"{p}_disc_r1k", ctx=self.ctx)

            ship = z3.Int(f"{p}_ship", ctx=self.ctx)
            cat = z3.Int(f"{p}_cat", ctx=self.ctx)
            src = z3.Int(f"{p}_src", ctx=self.ctx)
            whitelisted = z3.Bool(f"{p}_wl", ctx=self.ctx)
            other_promo = z3.Bool(f"{p}_opromo", ctx=self.ctx)
            status = z3.Int(f"{p}_status", ctx=self.ctx)

            refund = z3.Int(f"{p}_refund", ctx=self.ctx)
            ref_q1k = z3.Int(f"{p}_ref_q1k", ctx=self.ctx)
            ref_r1k = z3.Int(f"{p}_ref_r1k", ctx=self.ctx)
            ref_lag = z3.Int(f"{p}_ref_lag", ctx=self.ctx)

            tx_var = SymbolicTxVars(
                ctx=self.ctx,
                tx_index=idx,
                created_day=c_day,
                created_minute=c_min,
                payment_lag_minutes=lag,
                paid_day=p_day,
                paid_minute=p_min,
                gross_amount=gross,
                gross_d50k=d50k,
                gross_d10k=d10k,
                gross_d1k=d1k,
                gross_d1=d1,
                other_discount=disc,
                disc_rem_1k=disc_r1k,
                shipping_fee=ship,
                category_code=cat,
                source_code=src,
                merchant_whitelisted=whitelisted,
                has_other_promo=other_promo,
                status_code=status,
                refund_amount=refund,
                refund_rem_1k=ref_r1k,
                refund_lag_minutes=ref_lag,
            )
            self.txs.append(tx_var)

            paid_abs = c_day * 1440 + c_min + lag
            net_merch = gross - disc

            self.constraints.extend(
                [
                    c_day >= 0,
                    c_day <= 30,
                    c_min >= 0,
                    c_min <= 1439,
                    lag >= 0,
                    lag <= 180,
                    p_day >= 0,
                    p_min >= 0,
                    p_min < 1440,
                    paid_abs == 1440 * p_day + p_min,
                    gross >= 1_000,
                    gross <= 100_000_000,
                    d50k >= 0,
                    d10k >= 0,
                    d10k < 5,
                    d1k >= 0,
                    d1k < 10,
                    d1 >= 0,
                    d1 < 1_000,
                    gross == 50_000 * d50k + 10_000 * d10k + 1_000 * d1k + d1,
                    disc >= 0,
                    disc <= gross,
                    disc_q1k >= 0,
                    disc_r1k >= 0,
                    disc_r1k < 1_000,
                    disc == 1_000 * disc_q1k + disc_r1k,
                    ship >= 0,
                    ship <= 1_000_000,
                    cat >= 0,
                    cat < len(CATEGORY_ORDER),
                    src >= 0,
                    src < len(SOURCE_ORDER),
                    status >= 0,
                    status < len(STATUS_ORDER),
                    refund >= 0,
                    refund <= 100_000_000,
                    ref_q1k >= 0,
                    ref_r1k >= 0,
                    ref_r1k < 1_000,
                    refund == 1_000 * ref_q1k + ref_r1k,
                    ref_lag >= 0,
                    ref_lag <= (43_200 if allow_interleaved_refunds else 0),
                    z3.Implies(
                        status == self.ival(cancelled_code),
                        z3.And(lag == 0, refund == 0, ref_lag == 0),
                    ),
                    z3.Implies(
                        status == self.ival(success_code),
                        z3.And(refund == 0, ref_lag == 0),
                    ),
                    z3.Implies(
                        status == self.ival(full_ref_code),
                        z3.And(net_merch >= 1, refund == net_merch),
                    ),
                    z3.Implies(
                        status == self.ival(part_ref_code),
                        z3.And(net_merch >= 2, refund >= 1, refund <= net_merch - 1),
                    ),
                ]
            )

        for i in range(horizon - 1):
            self.constraints.append(
                self.txs[i].created_abs_minute <= self.txs[i + 1].created_abs_minute
            )
        # Rows keep their creation index. Settlement can occur in a different order.
        # Earlier indices win payment-time ties, as in the Python interpreter.
        self.settled_before: list[dict[int, z3.BoolRef]] = [
            {
                j: z3.And(
                    other.status_code != self.ival(cancelled_code),
                    other.paid_abs_minute <= tx.paid_abs_minute
                    if j < i
                    else other.paid_abs_minute < tx.paid_abs_minute,
                )
                for j, other in enumerate(self.txs)
                if j != i
            }
            for i, tx in enumerate(self.txs)
        ]

    def ival(self, v: int) -> z3.ArithRef:
        return z3.IntVal(v, ctx=self.ctx)

    def bval(self, b: bool) -> z3.BoolRef:
        return z3.BoolVal(b, ctx=self.ctx)

    def sum_ints(self, terms: list[z3.ArithRef]) -> z3.ArithRef:
        if not terms:
            return self.ival(0)
        if len(terms) == 1:
            return terms[0]
        total: z3.ArithRef = terms[0]
        for t in terms[1:]:
            total = total + t
        return total

    def count_bools(self, flags: list[z3.BoolRef]) -> z3.ArithRef:
        zero = self.ival(0)
        one = self.ival(1)
        return self.sum_ints([z3.If(f, one, zero, ctx=self.ctx) for f in flags])

    def fresh_div_constant(self, dividend: z3.ArithRef, divisor: int) -> z3.ArithRef:
        """Encode floor division `dividend // divisor` (`dividend >= 0, divisor > 0`) via LIA."""
        simplified_div = z3.simplify(dividend)
        assert isinstance(simplified_div, z3.ArithRef)
        key = (simplified_div.get_id(), divisor)
        cached = self._div_cache.get(key)
        if cached is not None:
            return cached

        self._aux_counter += 1
        q = z3.Int(f"{self.prefix}_aux_q{self._aux_counter}", ctx=self.ctx)
        r = z3.Int(f"{self.prefix}_aux_r{self._aux_counter}", ctx=self.ctx)
        self.constraints.extend(
            [
                q >= 0,
                r >= 0,
                r < divisor,
                simplified_div == divisor * q + r,
            ]
        )
        self._div_cache[key] = q
        return q

    def pin_concrete_input(
        self, customer: CustomerProfile, transactions: list[TxEvent]
    ) -> list[z3.BoolRef]:
        """Return equality assertions pinning this `SymbolicWorld` to concrete Python values."""
        if len(transactions) != self.horizon:
            raise ValueError("Transaction count must match world.horizon.")
        pins: list[z3.BoolRef] = [
            self.is_new_user == self.bval(customer.is_new_user),
            self.kyc_verified == self.bval(customer.kyc_verified),
            self.linked_bank_code
            == self.ival(enum_to_code(customer.linked_bank_status, LINKED_BANK_ORDER)),
            self.segment_code == self.ival(enum_to_code(customer.segment, SEGMENT_ORDER)),
        ]
        for sym_tx, conc_tx in zip(self.txs, transactions, strict=True):
            pins.extend(
                [
                    sym_tx.created_day == self.ival(conc_tx.created_day),
                    sym_tx.created_minute == self.ival(conc_tx.created_minute),
                    sym_tx.payment_lag_minutes == self.ival(conc_tx.payment_lag_minutes),
                    sym_tx.gross_amount == self.ival(conc_tx.gross_amount),
                    sym_tx.other_discount == self.ival(conc_tx.other_discount),
                    sym_tx.shipping_fee == self.ival(conc_tx.shipping_fee),
                    sym_tx.category_code
                    == self.ival(enum_to_code(conc_tx.category, CATEGORY_ORDER)),
                    sym_tx.source_code
                    == self.ival(enum_to_code(conc_tx.payment_source, SOURCE_ORDER)),
                    sym_tx.merchant_whitelisted == self.bval(conc_tx.merchant_whitelisted),
                    sym_tx.has_other_promo == self.bval(conc_tx.has_other_promo),
                    sym_tx.status_code == self.ival(enum_to_code(conc_tx.status, STATUS_ORDER)),
                    sym_tx.refund_amount == self.ival(conc_tx.refund_amount),
                    sym_tx.refund_lag_minutes == self.ival(conc_tx.refund_lag_minutes),
                ]
            )
        return pins

    def extract_model(self, model: z3.ModelRef) -> tuple[CustomerProfile, list[TxEvent]]:
        """Decode a Z3 model back into validated `(CustomerProfile, list[TxEvent])`."""

        def _b(expr: z3.BoolRef) -> bool:
            return bool(z3.is_true(model.eval(expr, model_completion=True)))

        def _i(expr: z3.ArithRef) -> int:
            val = model.eval(expr, model_completion=True)
            assert isinstance(val, z3.IntNumRef)
            return int(val.as_long())

        customer = CustomerProfile(
            is_new_user=_b(self.is_new_user),
            kyc_verified=_b(self.kyc_verified),
            linked_bank_status=code_to_enum(_i(self.linked_bank_code), LINKED_BANK_ORDER),
            segment=code_to_enum(_i(self.segment_code), SEGMENT_ORDER),
        )
        events: list[TxEvent] = []
        for sym_tx in self.txs:
            events.append(
                TxEvent(
                    tx_index=sym_tx.tx_index,
                    created_day=_i(sym_tx.created_day),
                    created_minute=_i(sym_tx.created_minute),
                    payment_lag_minutes=_i(sym_tx.payment_lag_minutes),
                    gross_amount=_i(sym_tx.gross_amount),
                    other_discount=_i(sym_tx.other_discount),
                    shipping_fee=_i(sym_tx.shipping_fee),
                    category=code_to_enum(_i(sym_tx.category_code), CATEGORY_ORDER),
                    payment_source=code_to_enum(_i(sym_tx.source_code), SOURCE_ORDER),
                    merchant_whitelisted=_b(sym_tx.merchant_whitelisted),
                    has_other_promo=_b(sym_tx.has_other_promo),
                    status=code_to_enum(_i(sym_tx.status_code), STATUS_ORDER),
                    refund_amount=_i(sym_tx.refund_amount),
                    refund_lag_minutes=_i(sym_tx.refund_lag_minutes),
                )
            )
        return customer, events


def _z3_cmp(world: SymbolicWorld, val: z3.ArithRef, threshold: int, op: ComparisonOp) -> z3.BoolRef:
    if op == ComparisonOp.GTE:
        res: z3.BoolRef = val >= world.ival(threshold)
        return res
    res = val > world.ival(threshold)
    return res


def _z3_in_enum_list[TEnum](
    world: SymbolicWorld,
    code_var: z3.ArithRef,
    allowed: list[TEnum],
    full_order: tuple[TEnum, ...],
) -> z3.BoolRef:
    allowed_set = set(allowed)
    if len(allowed_set) == len(full_order):
        return world.bval(True)
    disjuncts = [code_var == world.ival(enum_to_code(item, full_order)) for item in allowed]
    if len(disjuncts) == 1:
        return disjuncts[0]
    res: z3.BoolRef = z3.Or(*disjuncts)
    return res


def _compile_percentage_rounding(
    world: SymbolicWorld, amount: z3.ArithRef, rate_bps: int, mode: RoundingMode
) -> z3.ArithRef:
    zero = world.ival(0)
    if rate_bps <= 0:
        return zero
    safe_amt = z3_max(zero, amount)
    numerator: z3.ArithRef = safe_amt * rate_bps
    if mode == RoundingMode.FLOOR:
        q = world.fresh_div_constant(numerator, 10_000)
        res: z3.ArithRef = z3.If(safe_amt <= zero, zero, q, ctx=world.ctx)
        return res
    if mode == RoundingMode.ROUND_HALF_UP:
        q = world.fresh_div_constant(numerator + 5_000, 10_000)
        res = z3.If(safe_amt <= zero, zero, q, ctx=world.ctx)
        return res
    q_thousand = world.fresh_div_constant(numerator, 10_000_000)
    res = z3.If(safe_amt <= zero, zero, q_thousand * 1_000, ctx=world.ctx)
    return res


def _compile_formula_reward(
    world: SymbolicWorld,
    reward: RewardFormula,
    basis_amount: z3.ArithRef,
    net_paid_excl_shipping: z3.ArithRef,
) -> z3.ArithRef:
    zero = world.ival(0)
    safe_basis = z3_max(zero, basis_amount)
    safe_net = z3_max(zero, net_paid_excl_shipping)

    if reward.reward_type == RewardType.FIXED:
        raw: z3.ArithRef = world.ival(reward.fixed_amount)
    elif reward.reward_type == RewardType.PERCENTAGE:
        raw = _compile_percentage_rounding(world, safe_basis, reward.rate_bps, reward.rounding_mode)
    else:
        raw = zero
        for bracket in reward.tiers:
            cond = _z3_cmp(world, safe_basis, bracket.min_amount, bracket.threshold_op)
            if bracket.tier_reward_type == "FIXED":
                t_val: z3.ArithRef = world.ival(bracket.fixed_amount)
            else:
                t_val = _compile_percentage_rounding(
                    world, safe_basis, bracket.rate_bps, reward.rounding_mode
                )
            if bracket.tier_cap is not None:
                t_val = z3_min(t_val, world.ival(bracket.tier_cap))
            raw = z3.If(cond, t_val, raw, ctx=world.ctx)

    if reward.per_tx_cap is not None:
        raw = z3_min(raw, world.ival(reward.per_tx_cap))
    if reward.cap_at_net_paid:
        raw = z3_min(raw, safe_net)
    return z3_max(zero, raw)


def compile_campaign_spec(world: SymbolicWorld, spec: CampaignSpec) -> CompiledCampaignOutputs:
    """Compile `spec` onto `world` using `world.ctx` exclusively."""
    elig = spec.eligibility
    reward = spec.reward
    caps = spec.caps_and_lifecycle
    key = (elig.model_dump_json(), reward.model_dump_json(), caps.model_dump_json())
    if key in world.compiled_campaigns:
        return world.compiled_campaigns[key]
    zero = world.ival(0)

    cancelled_code = enum_to_code(TxStatus.CANCELLED, STATUS_ORDER)
    success_code = enum_to_code(TxStatus.SUCCESS, STATUS_ORDER)
    full_ref_code = enum_to_code(TxStatus.REFUNDED_FULL, STATUS_ORDER)

    user_checks: list[z3.BoolRef] = [
        _z3_in_enum_list(
            world, world.linked_bank_code, elig.allowed_linked_bank_statuses, LINKED_BANK_ORDER
        ),
        _z3_in_enum_list(world, world.segment_code, elig.allowed_segments, SEGMENT_ORDER),
    ]
    if elig.require_new_user:
        user_checks.append(world.is_new_user)
    if elig.require_kyc:
        user_checks.append(world.kyc_verified)
    user_ok: z3.BoolRef = z3.And(*user_checks)

    # Define each payout by equations over *settled predecessors*. Once a history
    # is fixed, the strict (payment time, creation index) order makes these
    # equations acyclic, even when a predecessor has a larger creation index.
    campaign_no = len(world.compiled_campaigns)
    step_initial: list[z3.ArithRef] = [
        z3.Int(f"{world.prefix}_c{campaign_no}_initial_{i}", ctx=world.ctx)
        for i in range(world.horizon)
    ]
    step_final: list[z3.ArithRef] = [
        z3.Int(f"{world.prefix}_c{campaign_no}_final_{i}", ctx=world.ctx)
        for i in range(world.horizon)
    ]
    event_days = [
        t.created_day if elig.time_reference_mode == TimeReferenceMode.CREATED_TIME else t.paid_day
        for t in world.txs
    ]

    for idx, tx in enumerate(world.txs):
        ev_day = event_days[idx]
        ev_min = (
            tx.created_minute
            if elig.time_reference_mode == TimeReferenceMode.CREATED_TIME
            else tx.paid_minute
        )

        is_paid: z3.BoolRef = tx.status_code != world.ival(cancelled_code)
        # Settlement-order paid ordinal: rank paid transactions by actual `paid_abs_minute`
        # (breaking ties by `tx_index`), matching real-world payment completion order even
        # when an earlier-created order settles after a later-created instant order.
        predecessors = world.settled_before[idx]
        prior_paid_before_i = list(predecessors.values())
        current_paid_ordinal: z3.ArithRef = world.count_bools(prior_paid_before_i) + 1

        if elig.order_sequence_mode == OrderSequenceMode.FIRST_ATTEMPTED_TX:
            seq_ok: z3.BoolRef = world.bval(idx == 0)
        elif elig.order_sequence_mode == OrderSequenceMode.FIRST_SUCCESSFUL_TX:
            seq_ok = current_paid_ordinal == world.ival(1)
        elif elig.order_sequence_mode == OrderSequenceMode.EXACT_NTH_SUCCESSFUL_TX:
            seq_ok = current_paid_ordinal == world.ival(elig.exact_nth_order)
        else:
            seq_ok = world.bval(True)

        day_end_ok: z3.BoolRef = (
            ev_day <= world.ival(elig.end_day)
            if elig.end_day_inclusive
            else ev_day < world.ival(elig.end_day)
        )
        min_end_ok: z3.BoolRef = (
            ev_min <= world.ival(elig.daily_window_end_minute)
            if elig.end_minute_inclusive
            else ev_min < world.ival(elig.daily_window_end_minute)
        )

        tx_checks: list[z3.BoolRef] = [
            is_paid,
            user_ok,
            seq_ok,
            _z3_cmp(
                world,
                tx.amount_for_basis(elig.threshold_basis),
                elig.min_amount,
                elig.threshold_op,
            ),
            _z3_in_enum_list(world, tx.category_code, elig.allowed_categories, CATEGORY_ORDER),
            _z3_in_enum_list(world, tx.source_code, elig.allowed_payment_sources, SOURCE_ORDER),
            ev_day >= world.ival(elig.start_day),
            day_end_ok,
            ev_min >= world.ival(elig.daily_window_start_minute),
            min_end_ok,
        ]
        if elig.require_partner_whitelist:
            tx_checks.append(tx.merchant_whitelisted)
        if not elig.allow_stacking_other_promos:
            tx_checks.append(z3.Not(tx.has_other_promo))

        active_flags_now: list[z3.BoolRef] = []
        same_day_flags: list[z3.BoolRef] = []
        monetary_now: list[z3.ArithRef] = []
        for j, earlier in predecessors.items():
            counted = step_initial[j]
            if caps.quota_consumption_mode == QuotaConsumptionMode.RESTORE_ON_FULL_CLAWBACK:
                counted = z3.If(
                    world.txs[j].refund_abs_minute <= tx.paid_abs_minute, step_final[j], counted
                )
            active = z3.And(earlier, counted > zero)
            active_flags_now.append(active)
            if caps.max_uses_per_day is not None:
                same_day_flags.append(z3.And(active, event_days[j] == ev_day))
            if caps.max_total_reward_per_user is not None:
                monetary_now.append(z3.If(earlier, counted, zero))

        prior_campaign_uses = world.count_bools(active_flags_now)
        prior_same_day_uses = world.count_bools(same_day_flags)
        if elig.order_sequence_mode == OrderSequenceMode.FIRST_QUALIFYING:
            tx_checks.append(prior_campaign_uses == zero)
        if caps.max_uses_per_day is not None:
            tx_checks.append(prior_same_day_uses < world.ival(caps.max_uses_per_day))
        if caps.max_uses_campaign is not None:
            tx_checks.append(prior_campaign_uses < world.ival(caps.max_uses_campaign))

        eligible_at_checkout: z3.BoolRef = z3.And(*tx_checks)

        candidate = _compile_formula_reward(
            world=world,
            reward=reward,
            basis_amount=tx.amount_for_basis(reward.reward_basis),
            net_paid_excl_shipping=tx.net_excl_shipping,
        )

        if caps.max_total_reward_per_user is not None:
            prior_monetary = world.sum_ints(monetary_now)
            rem_budget = z3_max(zero, world.ival(caps.max_total_reward_per_user) - prior_monetary)
            if caps.monetary_cap_behavior == MonetaryCapBehavior.CLIP:
                capped_candidate = z3_min(candidate, rem_budget)
            else:
                capped_candidate = z3.If(candidate <= rem_budget, candidate, zero, ctx=world.ctx)
        else:
            capped_candidate = candidate

        initial_granted: z3.ArithRef = z3.If(
            eligible_at_checkout, capped_candidate, zero, ctx=world.ctx
        )

        is_no_refund: z3.BoolRef = z3.Or(
            initial_granted == zero,
            tx.status_code == world.ival(success_code),
            tx.status_code == world.ival(cancelled_code),
        )
        policy = caps.clawback_policy
        if policy == ClawbackPolicy.NONE_KEEP_ALL:
            refund_adjusted = initial_granted
        elif policy == ClawbackPolicy.FULL_CLAWBACK_ANY_REFUND:
            refund_adjusted = zero
        elif policy == ClawbackPolicy.CLAWBACK_FULL_REFUND_ONLY:
            refund_adjusted = z3.If(
                tx.status_code == world.ival(full_ref_code),
                zero,
                initial_granted,
                ctx=world.ctx,
            )
        else:
            rem_thresh = tx.remaining_amount_for_basis(elig.threshold_basis)
            still_meets_thresh = _z3_cmp(world, rem_thresh, elig.min_amount, elig.threshold_op)
            recomputed = _compile_formula_reward(
                world=world,
                reward=reward,
                basis_amount=tx.remaining_amount_for_basis(reward.reward_basis),
                net_paid_excl_shipping=tx.remaining_amount_for_basis(AmountBasis.NET_EXCL_SHIPPING),
            )
            partial_val = z3.If(
                still_meets_thresh,
                z3_min(initial_granted, recomputed),
                zero,
                ctx=world.ctx,
            )
            refund_adjusted = z3.If(
                tx.status_code == world.ival(full_ref_code),
                zero,
                partial_val,
                ctx=world.ctx,
            )

        final_net: z3.ArithRef = z3.If(
            is_no_refund, initial_granted, refund_adjusted, ctx=world.ctx
        )

        world.constraints.extend(
            (step_initial[idx] == initial_granted, step_final[idx] == final_net)
        )

    outputs = CompiledCampaignOutputs(
        step_initial_rewards=step_initial,
        step_final_rewards=step_final,
        total_final_reward=world.sum_ints(step_final),
    )
    world.compiled_campaigns[key] = outputs
    return outputs
