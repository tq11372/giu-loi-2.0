"""Unit tests for P1.1 `PromoIR` schema, lifecycle invariants, NFC, and JSON Schema export."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schema.promo_ir import (
    AmountBasis,
    CampaignSpec,
    ClauseCoverageItem,
    CoverageTier,
    EligibilityRule,
    RewardFormula,
    RewardType,
    TierBracket,
    TxEvent,
    TxStatus,
    UserSegment,
    validate_chronological_history,
)
from scripts.export_schema import export_schemas


def test_unicode_nfc_normalization_preserves_vietnamese_offsets() -> None:
    """NFD decomposed Vietnamese strings must be normalized to NFC on ingestion."""
    raw_nfd = unicodedata.normalize("NFD", "Hoàn 20.000đ cho đơn đầu tiên từ 200.000đ")
    raw_nfc = unicodedata.normalize("NFC", raw_nfd)
    assert len(raw_nfd) > len(raw_nfc)

    clause = ClauseCoverageItem(
        clause_id="c1",
        char_start=0,
        char_end=len(raw_nfc),
        text=raw_nfd,
        tier=CoverageTier.FORMALIZED,
        mapped_paths=["eligibility.min_amount"],
    )
    spec = CampaignSpec(campaign_name=raw_nfd, source_text=raw_nfd, clause_coverage=[clause])

    assert spec.source_text == raw_nfc
    assert spec.campaign_name == raw_nfc
    assert spec.clause_coverage[0].text == raw_nfc
    assert spec.source_text[clause.char_start : clause.char_end] == clause.text


def test_tx_lifecycle_invariants_reject_illegal_states() -> None:
    """Every nonsensical combination of status, lag, and refund_amount must fail validation."""
    # 1. CANCELLED cannot have payment_lag_minutes > 0 or refund_amount > 0
    with pytest.raises(ValidationError):
        TxEvent(status=TxStatus.CANCELLED, payment_lag_minutes=5)
    with pytest.raises(ValidationError):
        TxEvent(status=TxStatus.CANCELLED, refund_amount=10_000)

    # 2. SUCCESS cannot have non-zero refund_amount
    with pytest.raises(ValidationError):
        TxEvent(status=TxStatus.SUCCESS, gross_amount=200_000, refund_amount=10_000)

    # 3. REFUNDED_FULL must equal exact net merchandise paid (gross - other_discount)
    with pytest.raises(ValidationError):
        TxEvent(
            status=TxStatus.REFUNDED_FULL,
            gross_amount=250_000,
            other_discount=30_000,
            refund_amount=250_000,  # Wrong: net paid was 220_000
        )
    valid_full = TxEvent(
        status=TxStatus.REFUNDED_FULL,
        gross_amount=250_000,
        other_discount=30_000,
        shipping_fee=15_000,
        refund_amount=220_000,
    )
    assert valid_full.remaining_amount_for_basis(AmountBasis.GROSS) == 0
    assert valid_full.remaining_amount_for_basis(AmountBasis.NET_INCL_SHIPPING) == 0

    # 4. REFUNDED_PARTIAL must satisfy 0 < refund_amount < net_excl_shipping
    with pytest.raises(ValidationError):
        TxEvent(status=TxStatus.REFUNDED_PARTIAL, gross_amount=200_000, refund_amount=0)
    with pytest.raises(ValidationError):
        TxEvent(status=TxStatus.REFUNDED_PARTIAL, gross_amount=200_000, refund_amount=200_000)

    valid_partial = TxEvent(
        status=TxStatus.REFUNDED_PARTIAL,
        gross_amount=250_000,
        other_discount=20_000,
        shipping_fee=15_000,
        refund_amount=100_000,
    )
    assert valid_partial.net_excl_shipping == 230_000
    assert valid_partial.remaining_amount_for_basis(AmountBasis.NET_EXCL_SHIPPING) == 130_000
    assert valid_partial.remaining_amount_for_basis(AmountBasis.GROSS) == 150_000
    assert valid_partial.remaining_amount_for_basis(AmountBasis.NET_INCL_SHIPPING) == 145_000


def test_paid_timestamp_midnight_rollover() -> None:
    """Order created at 23:55 with 10-minute payment lag must cross midnight to day + 1."""
    tx = TxEvent(created_day=2, created_minute=1435, payment_lag_minutes=10)
    assert tx.paid_day == 3
    assert tx.paid_minute == 5


def test_chronological_history_validator() -> None:
    """History must have sequential 1..K indices and non-decreasing creation timestamps."""
    t1 = TxEvent(tx_index=1, created_day=0, created_minute=600)
    t2 = TxEvent(tx_index=2, created_day=0, created_minute=599)
    with pytest.raises(ValueError, match="non-decreasing"):
        validate_chronological_history([t1, t2])

    t2_bad_idx = TxEvent(tx_index=3, created_day=0, created_minute=610)
    with pytest.raises(ValueError, match="tx_index=2"):
        validate_chronological_history([t1, t2_bad_idx])


def test_window_and_tiered_formula_validators() -> None:
    """Empty windows and non-increasing tier brackets must be rejected."""
    with pytest.raises(ValidationError):
        EligibilityRule(start_day=5, end_day=5, end_day_inclusive=False)

    with pytest.raises(ValidationError):
        RewardFormula(reward_type=RewardType.TIERED, tiers=[])

    with pytest.raises(ValidationError):
        RewardFormula(
            reward_type=RewardType.TIERED,
            tiers=[
                TierBracket(min_amount=500_000, fixed_amount=50_000),
                TierBracket(min_amount=200_000, fixed_amount=20_000),
            ],
        )


def test_export_schema_includes_vietnamese_ui_metadata(tmp_path: Path) -> None:
    """Exported JSON schema must be valid JSON and carry `vi_label` metadata for Phase 4 UI."""
    out = export_schemas(tmp_path)
    payload = json.loads(out.read_text(encoding="utf-8"))
    raw_json = json.dumps(payload, ensure_ascii=False)
    assert "vi_label" in raw_json
    assert "vi_group" in raw_json
    assert UserSegment.STANDARD.value in raw_json
