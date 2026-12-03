"""Typed Request & Response DTOs + Revision Hash Utilities for FastAPI (`P3.1` - `P3.3`)."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.regression_export import RegressionCaseDTO, RegressionCaseRunOutcome
from app.engine.blast_radius import BlastRadiusAssumptions, BlastRadiusReport
from app.engine.cart_optimizer import ShopperCheckResult, ShoppingCartItem
from app.engine.stacking_verifier import StackableCampaignEntry
from app.llm.ambiguity import AmbiguityQuestion
from app.llm.backtranslator import PlainViBullet, RoundTripBackTranslation
from app.llm.orphan_checker import OrphanFinding
from app.llm.patcher import DualPatchProposal
from app.llm.vision_banner import BannerVisionExtractedPayload
from app.schema.promo_ir import (
    CampaignSpec,
    CapAndLifecyclePolicy,
    ClauseCoverageItem,
    CompilationDegradedReason,
    CustomerProfile,
    EligibilityRule,
    EquivalenceVerificationResult,
    PaymentSource,
    RewardFormula,
    TxEvent,
    normalize_nfc,
)


def compute_spec_revision_hash(spec: CampaignSpec) -> str:
    """Compute canonical 12-char SHA-256 revision hash over a `CampaignSpec`'s formal rules."""
    payload: dict[str, object] = {
        "eligibility": spec.eligibility.model_dump(mode="json"),
        "reward": spec.reward.model_dump(mode="json"),
        "caps_and_lifecycle": spec.caps_and_lifecycle.model_dump(mode="json"),
        "unmodeled_clauses": spec.unmodeled_clauses,
        "compilation_degraded": spec.compilation_degraded,
    }
    if spec.source_conflict_resolutions:
        payload["source_conflict_resolutions"] = spec.source_conflict_resolutions
    if spec.promise_scope_max_amount_exclusive is not None:
        payload["promise_scope_max_amount_exclusive"] = spec.promise_scope_max_amount_exclusive
    if spec.field_grounding:
        payload["reward_grounded"] = any(
            (g.field_path == "reward" or g.field_path.startswith("reward."))
            and g.origin in ("EXTRACTED_FROM_TEXT", "USER_CONFIRMED")
            for g in spec.field_grounding
        )
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def compute_text_revision_hash(text: str | None) -> str:
    """Compute canonical 12-char SHA-256 hash over normalized Vietnamese source text."""
    norm = normalize_nfc((text or "").strip())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


class HealthCheckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    db_ok: bool
    z3_ok: bool
    z3_version: str
    state_backend: Literal["redis", "memory"] = "memory"
    auth_enforced: bool = False
    configured_llm_providers: list[str]


class ParseAndAmbiguityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_text_vi: str = Field(min_length=5, max_length=8_000)
    config_spec: CampaignSpec | None = None
    campaign_id: str = Field(default="camp-studio", max_length=80)
    prefer_llm: bool = True
    include_comparison: bool = False


class CompilerComparison(BaseModel):
    grammar_eligibility: EligibilityRule
    grammar_reward: RewardFormula
    grammar_caps_and_lifecycle: CapAndLifecyclePolicy
    provider_latency_ms: float | None = None


class ParseAndAmbiguityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    compiled_promise_spec: CampaignSpec
    compiler_engine: str
    compiler_degraded_reason: CompilationDegradedReason | None = None
    has_grounded_payout: bool = True
    provider_latency_ms: float | None = None
    comparison: CompilerComparison | None = None
    promise_text_hash: str
    promise_spec_hash: str
    clause_coverage: list[ClauseCoverageItem]
    ambiguity_questions: list[AmbiguityQuestion]
    orphan_findings: list[OrphanFinding]
    promise_plain_vi_bullets: list[PlainViBullet] = Field(default_factory=list)


class ResolveAmbiguityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_promise_spec: CampaignSpec
    ambiguity_questions: list[AmbiguityQuestion]
    resolutions: dict[str, Literal["A", "B"]]


class ResolveAmbiguityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolved_promise_spec: CampaignSpec
    promise_spec_hash: str


class VerifyEquivalenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_spec: CampaignSpec | None = None
    promise_text_vi: str | None = Field(default=None, max_length=8_000)
    config_spec: CampaignSpec
    campaign_id: str = Field(default="camp-studio", max_length=80)
    max_horizon: Annotated[int, Field(ge=1, le=6)] = 4
    allow_interleaved_refunds: bool = False
    prefer_llm: bool = True
    persist_run: bool = True
    input_source_mode: Literal["PRESET_CURATED_IR", "LIVE_TEXT_COMPILER"] = "LIVE_TEXT_COMPILER"
    blast_assumptions: BlastRadiusAssumptions | None = None


class VerifyEquivalenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    tenant_id: str = "default"
    permalink_path: str
    created_at_iso: str
    campaign_id: str
    compiler_engine_used: str = "provided-spec"
    compiler_degraded_reason: CompilationDegradedReason | None = None
    input_source_mode: Literal["PRESET_CURATED_IR", "LIVE_TEXT_COMPILER"] = "LIVE_TEXT_COMPILER"
    promise_text_hash: str = ""
    promise_spec_hash: str = ""
    config_spec_hash: str = ""
    has_grounded_payout: bool = True
    is_legacy_ungrounded_record: bool = False
    recommended_gate_decision: Literal["PASS", "REVIEW_REQUIRED", "BLOCK_RELEASE"] | None = None
    recommended_gate_reason_vi: str = ""
    promise_spec: CampaignSpec
    config_spec: CampaignSpec
    verification: EquivalenceVerificationResult
    orphan_findings: list[OrphanFinding]
    dual_patch: DualPatchProposal
    regression_outcomes: list[RegressionCaseRunOutcome]
    roundtrip_translation: RoundTripBackTranslation | None = None
    blast_radius: BlastRadiusReport | None = None


class CreateRegressionCaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    source_direction: str = Field(default="BROKEN_PROMISE", max_length=40)
    customer: CustomerProfile
    transactions: list[TxEvent] = Field(min_length=1, max_length=6)
    expected_final_reward_vnd: Annotated[int, Field(ge=0)]


class RegressionSuiteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    cases: list[RegressionCaseDTO]
    pytest_code: str
    junit5_java_code: str = ""
    go_test_code: str = ""
    postman_collection_json: str = ""


class CiGateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_spec: CampaignSpec | None = None
    promise_text_vi: str | None = Field(default=None, max_length=8_000)
    candidate_config_spec: CampaignSpec
    max_horizon: Annotated[int, Field(ge=1, le=6)] = 4
    allow_interleaved_refunds: bool = False
    prefer_llm: bool = True
    acknowledged_unmodeled_clauses: bool = False
    reviewer_id: str | None = Field(
        default=None,
        max_length=120,
        description="Định danh người duyệt ký xác nhận mệnh đề màu cam (ghi vào Audit Log).",
    )


class CiGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_id: str = ""
    tenant_id: str = "default"
    verified_reviewer: str = ""
    gate_decision: Literal["PASS", "REVIEW_REQUIRED", "BLOCK_RELEASE"]
    gate_reason_vi: str = ""
    compiler_engine_used: str = "provided-spec"
    compiler_degraded_reason: CompilationDegradedReason | None = None
    has_grounded_payout: bool = True
    promise_text_hash: str = ""
    promise_spec_hash: str = ""
    config_spec_hash: str = ""
    is_formally_equivalent: bool
    has_unmodeled_clauses: bool = False
    has_unresolved_ambiguity: bool = False
    regression_passed_count: int
    regression_failed_count: int
    regression_outcomes: list[RegressionCaseRunOutcome]
    verification: EquivalenceVerificationResult


class ShopperCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_text_vi: str | None = Field(default=None, max_length=8_000)
    campaign_spec: CampaignSpec | None = None
    customer: CustomerProfile = Field(default_factory=CustomerProfile)
    planned_tx: TxEvent
    prior_transactions: list[TxEvent] = Field(default_factory=list, max_length=4)
    max_topup_vnd: Annotated[int, Field(ge=0, le=2_000_000)] = 200_000
    allowed_user_sources: list[PaymentSource] | None = None
    prefer_llm: bool = True


class ShopperApiResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    compiled_spec: CampaignSpec
    compiler_engine: str
    result: ShopperCheckResult


class ImportLegacyConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_json: dict[str, object]


class StackingVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaigns: list[StackableCampaignEntry] = Field(min_length=2, max_length=6)
    max_subsidy_bps: Annotated[int, Field(ge=100, le=10_000)] = 3_000
    max_horizon: Annotated[int, Field(ge=1, le=3)] = 2
    max_external_discount_bps: Annotated[int, Field(ge=0, le=9_000)] = 5_000


class MultiVoucherSplitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ShoppingCartItem] = Field(min_length=1, max_length=6)
    voucher_specs: list[CampaignSpec] = Field(default_factory=list, max_length=6)
    voucher_texts_vi: list[str] = Field(default_factory=list, max_length=6)
    customer: CustomerProfile = Field(default_factory=CustomerProfile)
    shipping_fee_per_order_vnd: Annotated[int, Field(ge=0, le=500_000)] = 15_000
    checkout_minute: Annotated[int, Field(ge=0, le=1439)] = 730
    allowed_user_sources: list[PaymentSource] | None = None
    prefer_llm: bool = False


class BannerExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Max ~4 MB binary image encoded in base64 (prevents memory/LLM DoS)
    image_base64: str = Field(min_length=16, max_length=5_500_000)
    mime_type: str = Field(default="image/png", max_length=60)
    fallback_ocr_text_vi: str | None = Field(default=None, max_length=4_000)


class BannerExtractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extraction_engine: str
    extracted: BannerVisionExtractedPayload


class ThreeWayBannerVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(min_length=16, max_length=5_500_000)
    mime_type: str = Field(default="image/png", max_length=60)
    config_spec: CampaignSpec
    detailed_terms_text_vi: str | None = Field(default=None, max_length=8_000)
    fallback_ocr_text_vi: str | None = Field(default=None, max_length=4_000)
    max_horizon: Annotated[int, Field(ge=1, le=4)] = 3
