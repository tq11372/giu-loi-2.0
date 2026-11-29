"""FastAPI Application & OpenAPI 3.1 Endpoints (`P3.1` - `P3.3`).

Exposes the complete B2B & B2C Neuro-Symbolic API surface:
- `GET  /api/v1/health`
- `GET  /api/v1/schema/ui-metadata`
- `GET  /api/v1/scenarios`
- `POST /api/v1/parse-and-check-ambiguity`
- `POST /api/v1/resolve-ambiguity`
- `POST /api/v1/verify-equivalence` (and `/api/v1/verify`)
- `GET  /api/v1/runs/{run_id}`
- `POST /api/v1/campaigns/{campaign_id}/regression-tests`
- `GET  /api/v1/campaigns/{campaign_id}/regression-tests`
- `DELETE /api/v1/campaigns/{campaign_id}/regression-tests/{test_id}`
- `POST /api/v1/campaigns/{campaign_id}/ci-gate`
- `POST /api/v1/shopper/check` (and `/api/v1/shopper/optimize`)
- `GET  /scalar` (Modern Interactive OpenAPI 3.1 Reference)
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Generator
from typing import Annotated, Literal

import z3
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.rate_limit import SlidingWindowRateLimiter
from app.api.regression_export import (
    RegressionCaseDTO,
    RegressionCaseRunOutcome,
    record_to_dto,
    render_go_test_code,
    render_junit5_java_code,
    render_postman_collection_json,
    render_pytest_suite_code,
    run_regression_cases,
)
from app.db.models import (
    DatabaseManager,
    RegressionTestCaseRecord,
    VerificationRunRecord,
    utc_now_iso,
)
from app.db.seed_scenarios import GoldenSeedScenario, build_golden_seed_scenarios
from app.engine.blast_radius import (
    BlastRadiusAssumptions,
    BlastRadiusReport,
    simulate_blast_radius,
)
from app.engine.cart_optimizer import (
    MultiVoucherSplitResult,
    ShopperCheckResult,
    ShoppingCartItem,
    optimize_multi_voucher_order_split,
    optimize_shopper_cart,
)
from app.engine.stacking_verifier import (
    MultiCampaignStackingResult,
    StackableCampaignEntry,
    build_default_stacking_preset,
    verify_multi_campaign_stacking,
)
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import (
    AmbiguityQuestion,
    apply_ambiguity_resolutions,
    detect_ambiguities,
)
from app.llm.backtranslator import (
    PlainViBullet,
    RoundTripBackTranslation,
    build_roundtrip_backtranslation,
    render_plain_vi_bullets,
)
from app.llm.compiler import VietnamesePromoCompiler
from app.llm.legacy_adapter import (
    LegacyConfigImportResult,
    LegacyConfigSample,
    adapt_foreign_config_json,
    build_legacy_config_samples,
)
from app.llm.orphan_checker import OrphanFinding, check_bidirectional_orphans
from app.llm.patcher import DualPatchProposal, generate_verified_dual_patch
from app.llm.providers import LLMProviderError
from app.llm.vision_banner import (
    BannerVisionExtractedPayload,
    ThreeWayBannerVerifyResponse,
    extract_banner_from_image,
    verify_banner_three_way,
)
from app.schema.promo_ir import (
    CampaignSpec,
    ClauseCoverageItem,
    CustomerProfile,
    EquivalenceVerificationResult,
    TxEvent,
)

# =============================================================================
# REQUEST & RESPONSE SCHEMAS (100% Typed for OpenAPI 3.1 -> TypeScript Codegen)
# =============================================================================


class HealthCheckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    db_ok: bool
    z3_ok: bool
    z3_version: str
    configured_llm_providers: list[str]


class ParseAndAmbiguityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_text_vi: str = Field(min_length=5, max_length=8_000)
    config_spec: CampaignSpec | None = None
    campaign_id: str = Field(default="camp-studio", max_length=80)
    prefer_llm: bool = True


class ParseAndAmbiguityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    compiled_promise_spec: CampaignSpec
    compiler_engine: str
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


class VerifyEquivalenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    promise_spec: CampaignSpec | None = None
    promise_text_vi: str | None = Field(default=None, max_length=8_000)
    config_spec: CampaignSpec
    campaign_id: str = Field(default="camp-studio", max_length=80)
    max_horizon: Annotated[int, Field(ge=1, le=5)] = 4
    prefer_llm: bool = True
    persist_run: bool = True
    blast_assumptions: BlastRadiusAssumptions | None = None


class VerifyEquivalenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    permalink_path: str
    created_at_iso: str
    campaign_id: str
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

    promise_spec: CampaignSpec
    candidate_config_spec: CampaignSpec
    max_horizon: Annotated[int, Field(ge=1, le=5)] = 4


class CiGateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_decision: Literal["PASS", "BLOCK_RELEASE"]
    is_formally_equivalent: bool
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


class MultiVoucherSplitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ShoppingCartItem] = Field(min_length=1, max_length=6)
    voucher_specs: list[CampaignSpec] = Field(default_factory=list, max_length=6)
    voucher_texts_vi: list[str] = Field(default_factory=list, max_length=6)
    customer: CustomerProfile = Field(default_factory=CustomerProfile)
    shipping_fee_per_order_vnd: Annotated[int, Field(ge=0, le=500_000)] = 15_000
    checkout_minute: Annotated[int, Field(ge=0, le=1439)] = 730
    prefer_llm: bool = False


class BannerExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(min_length=16)
    mime_type: str = Field(default="image/png", max_length=60)
    fallback_ocr_text_vi: str | None = Field(default=None, max_length=4_000)


class BannerExtractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extraction_engine: str
    extracted: BannerVisionExtractedPayload


class ThreeWayBannerVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_base64: str = Field(min_length=16)
    mime_type: str = Field(default="image/png", max_length=60)
    config_spec: CampaignSpec
    detailed_terms_text_vi: str | None = Field(default=None, max_length=8_000)
    fallback_ocr_text_vi: str | None = Field(default=None, max_length=4_000)
    max_horizon: Annotated[int, Field(ge=1, le=4)] = 3


# =============================================================================
# APPLICATION FACTORY
# =============================================================================


def get_db_session(request: Request) -> Generator[Session]:
    """Module-level dependency resolving `DatabaseManager` from `request.app.state`."""
    db_mgr: DatabaseManager = request.app.state.db_manager
    yield from db_mgr.session()


DbSession = Annotated[Session, Depends(get_db_session)]


def create_app(
    database_url: str | None = None,
    max_requests_per_min: int | None = None,
    compiler: VietnamesePromoCompiler | None = None,
) -> FastAPI:
    """Create configured FastAPI instance with isolated DB & Rate Limiter."""
    db_manager = DatabaseManager(database_url=database_url)
    limit_rpm = max_requests_per_min or int(os.environ.get("RATE_LIMIT_PER_MIN", "180"))
    limiter = SlidingWindowRateLimiter(max_requests=limit_rpm, window_seconds=60.0)
    promo_compiler = compiler or VietnamesePromoCompiler()
    seed_scenarios = build_golden_seed_scenarios()

    # Content-addressed cache for verification + patch bundles (<5ms preset reloads!)
    verify_cache: OrderedDict[str, tuple[EquivalenceVerificationResult, DualPatchProposal]] = (
        OrderedDict()
    )

    app = FastAPI(
        title="Giữ Lời 2.0 — Neuro-Symbolic Promotion & Policy Verifier API",
        version="2.0.0",
        description=(
            "Nền tảng Kiểm chứng Tương đương Ngữ nghĩa – Toán học (Structured LLM + Z3 SMT Solver) "
            "cho Đội ngũ Vận hành Fintech & Trợ lý Mua sắm Người tiêu dùng."
        ),
    )
    app.state.db_manager = db_manager

    allowed_origins = os.environ.get("CORS_ORIGINS", "*").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in allowed_origins if o.strip()],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path.startswith("/api/v1/") and request.url.path != "/api/v1/health":
            forwarded = request.headers.get("x-forwarded-for")
            client_ip = (
                forwarded.split(",")[0].strip()
                if forwarded
                else (request.client.host if request.client else "local")
            )
            allowed, retry_after = limiter.check_and_record(client_ip)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "detail": (
                            f"Quá giới hạn tần suất ({limit_rpm} yêu cầu/phút). "
                            f"Vui lòng thử lại sau {retry_after} giây."
                        )
                    },
                )
        return await call_next(request)

    @app.get("/scalar", include_in_schema=False)
    def scalar_docs() -> HTMLResponse:
        """Render modern interactive Scalar OpenAPI 3.1 explorer."""
        html = """<!doctype html>
<html>
  <head>
    <title>Giữ Lời 2.0 — OpenAPI 3.1 Reference</title>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
  </head>
  <body>
    <script id="api-reference" data-url="/openapi.json"></script>
    <script src="https://cdn.jsdelivr.net/npm/@scalar/api-reference"></script>
  </body>
</html>"""
        return HTMLResponse(content=html)

    @app.get("/api/v1/health", response_model=HealthCheckResponse, tags=["System"])
    def healthcheck(db: DbSession) -> HealthCheckResponse:
        db_ok = False
        try:
            db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        hc_ctx = z3.Context()
        s = z3.Solver(ctx=hc_ctx)
        x = z3.Int("hc_x", ctx=hc_ctx)
        s.add(x + 1 == 2)
        z3_ok = s.check() == z3.sat

        providers = [p.provider_name for p in promo_compiler.llm_client.providers]
        if not providers:
            providers = ["deterministic-vi-grammar (ready)"]

        return HealthCheckResponse(
            status="ok" if (db_ok and z3_ok) else "degraded",
            db_ok=db_ok,
            z3_ok=z3_ok,
            z3_version=z3.get_version_string(),
            configured_llm_providers=providers,
        )

    @app.get("/api/v1/schema/ui-metadata", tags=["Schema"])
    def get_ui_schema_metadata() -> dict[str, object]:
        """Return Single-Source-of-Truth `CampaignSpec` JSON Schema with `vi_label` metadata."""
        return CampaignSpec.model_json_schema()

    @app.get(
        "/api/v1/scenarios",
        response_model=list[GoldenSeedScenario],
        tags=["Scenarios"],
    )
    def list_seed_scenarios() -> list[GoldenSeedScenario]:
        return seed_scenarios

    @app.post(
        "/api/v1/parse-and-check-ambiguity",
        response_model=ParseAndAmbiguityResponse,
        tags=["Fintech Ops Studio"],
    )
    def parse_and_check_ambiguity(
        req: ParseAndAmbiguityRequest,
    ) -> ParseAndAmbiguityResponse:
        compiled, engine = promo_compiler.compile(
            raw_text=req.promise_text_vi,
            campaign_id=req.campaign_id,
            prefer_llm=req.prefer_llm,
        )
        questions = detect_ambiguities(compiled)
        orphans = (
            check_bidirectional_orphans(compiled, req.config_spec)
            if req.config_spec is not None
            else [
                OrphanFinding(
                    direction="PROMISE_ORPHAN_IN_CONFIG",
                    field_path="unmodeled",
                    severity="WARNING",
                    message_vi=f'Điều khoản mở: "{txt}"',
                    action_recommendation_vi="Kiểm tra tích hợp ngoài hệ thống khuyến mãi.",
                )
                for txt in compiled.unmodeled_clauses
            ]
        )
        return ParseAndAmbiguityResponse(
            compiled_promise_spec=compiled,
            compiler_engine=engine,
            clause_coverage=compiled.clause_coverage,
            ambiguity_questions=questions,
            orphan_findings=orphans,
            promise_plain_vi_bullets=render_plain_vi_bullets(compiled),
        )

    @app.post(
        "/api/v1/resolve-ambiguity",
        response_model=ResolveAmbiguityResponse,
        tags=["Fintech Ops Studio"],
    )
    def resolve_ambiguity_endpoint(
        req: ResolveAmbiguityRequest,
    ) -> ResolveAmbiguityResponse:
        resolved = apply_ambiguity_resolutions(
            base_spec=req.base_promise_spec,
            questions=req.ambiguity_questions,
            resolutions=dict(req.resolutions),
        )
        return ResolveAmbiguityResponse(resolved_promise_spec=resolved)

    def _handle_verify(req: VerifyEquivalenceRequest, db: Session) -> VerifyEquivalenceResponse:
        if req.promise_spec is not None:
            p_spec = req.promise_spec
        elif req.promise_text_vi is not None and req.promise_text_vi.strip():
            p_spec, _ = promo_compiler.compile(
                raw_text=req.promise_text_vi,
                campaign_id=req.campaign_id,
                prefer_llm=req.prefer_llm,
            )
        else:
            raise HTTPException(
                status_code=422,
                detail="Phải cung cấp `promise_spec` hoặc `promise_text_vi`.",
            )

        cache_hash = hashlib.sha256(
            json.dumps(
                {
                    "p": p_spec.eligibility.model_dump(mode="json"),
                    "pr": p_spec.reward.model_dump(mode="json"),
                    "pc": p_spec.caps_and_lifecycle.model_dump(mode="json"),
                    "c": req.config_spec.eligibility.model_dump(mode="json"),
                    "cr": req.config_spec.reward.model_dump(mode="json"),
                    "cc": req.config_spec.caps_and_lifecycle.model_dump(mode="json"),
                    "h": req.max_horizon,
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        cached = verify_cache.get(cache_hash)
        if cached is not None:
            verify_cache.move_to_end(cache_hash)
            ver_res, patch_res = cached
        else:
            ver_res = verify_equivalence(
                promise_spec=p_spec,
                config_spec=req.config_spec,
                max_horizon=req.max_horizon,
            )
            patch_res = generate_verified_dual_patch(
                promise_spec=p_spec,
                config_spec=req.config_spec,
                verification=ver_res,
                max_horizon=req.max_horizon,
            )
            verify_cache[cache_hash] = (ver_res, patch_res)
            if len(verify_cache) > 256:
                verify_cache.popitem(last=False)

        orphans = check_bidirectional_orphans(p_spec, req.config_spec)

        # Replay any locked regression cases for `campaign_id`
        reg_rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.campaign_id == req.campaign_id
                )
            )
        )
        reg_dtos = [record_to_dto(r) for r in reg_rows]
        reg_outcomes = run_regression_cases(req.config_spec, reg_dtos)
        roundtrip = build_roundtrip_backtranslation(p_spec, req.config_spec)
        blast = simulate_blast_radius(
            verification=ver_res,
            config_spec=req.config_spec,
            assumptions=req.blast_assumptions,
        )

        run_id = str(uuid.uuid4())
        now_iso = utc_now_iso()
        response_obj = VerifyEquivalenceResponse(
            run_id=run_id,
            permalink_path=f"/api/v1/runs/{run_id}",
            created_at_iso=now_iso,
            campaign_id=req.campaign_id,
            promise_spec=p_spec,
            config_spec=req.config_spec,
            verification=ver_res,
            orphan_findings=orphans,
            dual_patch=patch_res,
            regression_outcomes=reg_outcomes,
            roundtrip_translation=roundtrip,
            blast_radius=blast,
        )

        if req.persist_run:
            db.add(
                VerificationRunRecord(
                    run_id=run_id,
                    campaign_id=req.campaign_id,
                    created_at_iso=now_iso,
                    is_equivalent=ver_res.is_equivalent,
                    risk_type=ver_res.risk_type.value,
                    solve_time_ms=ver_res.solve_time_ms,
                    payload_json=response_obj.model_dump_json(),
                )
            )
            db.commit()

        return response_obj

    @app.post(
        "/api/v1/verify-equivalence",
        response_model=VerifyEquivalenceResponse,
        tags=["Fintech Ops Studio"],
    )
    def verify_equivalence_endpoint(
        req: VerifyEquivalenceRequest, db: DbSession
    ) -> VerifyEquivalenceResponse:
        return _handle_verify(req, db)

    @app.post(
        "/api/v1/verify",
        response_model=VerifyEquivalenceResponse,
        tags=["B2B Integration"],
    )
    def verify_short_alias(
        req: VerifyEquivalenceRequest, db: DbSession
    ) -> VerifyEquivalenceResponse:
        return _handle_verify(req, db)

    @app.get(
        "/api/v1/runs/{run_id}",
        response_model=VerifyEquivalenceResponse,
        tags=["Fintech Ops Studio"],
    )
    def get_verification_run(run_id: str, db: DbSession) -> VerifyEquivalenceResponse:
        rec = db.get(VerificationRunRecord, run_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên kiểm chứng.")
        return VerifyEquivalenceResponse.model_validate_json(rec.payload_json)

    @app.post(
        "/api/v1/campaigns/{campaign_id}/regression-tests",
        response_model=RegressionCaseDTO,
        tags=["Regression & CI/CD"],
    )
    def add_regression_test(
        campaign_id: str,
        req: CreateRegressionCaseRequest,
        db: DbSession,
    ) -> RegressionCaseDTO:
        test_id = f"reg-{uuid.uuid4().hex[:8]}"
        now_iso = utc_now_iso()
        rec = RegressionTestCaseRecord(
            test_id=test_id,
            campaign_id=campaign_id,
            title=req.title,
            source_direction=req.source_direction,
            created_at_iso=now_iso,
            customer_json=req.customer.model_dump_json(),
            transactions_json=json.dumps(
                [t.model_dump(mode="json") for t in req.transactions], ensure_ascii=False
            ),
            expected_final_reward_vnd=req.expected_final_reward_vnd,
        )
        db.add(rec)
        db.commit()
        return record_to_dto(rec)

    @app.get(
        "/api/v1/campaigns/{campaign_id}/regression-tests",
        response_model=RegressionSuiteResponse,
        tags=["Regression & CI/CD"],
    )
    def get_regression_suite(campaign_id: str, db: DbSession) -> RegressionSuiteResponse:
        rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.campaign_id == campaign_id
                )
            )
        )
        dtos = [record_to_dto(r) for r in rows]
        return RegressionSuiteResponse(
            campaign_id=campaign_id,
            cases=dtos,
            pytest_code=render_pytest_suite_code(campaign_id, dtos),
            junit5_java_code=render_junit5_java_code(campaign_id, dtos),
            go_test_code=render_go_test_code(campaign_id, dtos),
            postman_collection_json=render_postman_collection_json(campaign_id, dtos),
        )

    @app.delete(
        "/api/v1/campaigns/{campaign_id}/regression-tests/{test_id}",
        tags=["Regression & CI/CD"],
    )
    def delete_regression_test(campaign_id: str, test_id: str, db: DbSession) -> dict[str, str]:
        rec = db.get(RegressionTestCaseRecord, test_id)
        if rec is None or rec.campaign_id != campaign_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy bài kiểm thử hồi quy.")
        db.delete(rec)
        db.commit()
        return {"deleted": test_id}

    @app.post(
        "/api/v1/campaigns/{campaign_id}/ci-gate",
        response_model=CiGateResponse,
        tags=["B2B Integration", "Regression & CI/CD"],
    )
    def run_campaign_ci_gate(
        campaign_id: str,
        req: CiGateRequest,
        db: DbSession,
    ) -> CiGateResponse:
        ver = verify_equivalence(
            promise_spec=req.promise_spec,
            config_spec=req.candidate_config_spec,
            max_horizon=req.max_horizon,
        )
        rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.campaign_id == campaign_id
                )
            )
        )
        dtos = [record_to_dto(r) for r in rows]
        outcomes = run_regression_cases(req.candidate_config_spec, dtos)
        passed_cnt = sum(1 for o in outcomes if o.passed)
        failed_cnt = len(outcomes) - passed_cnt

        gate: Literal["PASS", "BLOCK_RELEASE"] = (
            "PASS" if (ver.is_equivalent and failed_cnt == 0) else "BLOCK_RELEASE"
        )
        return CiGateResponse(
            gate_decision=gate,
            is_formally_equivalent=ver.is_equivalent,
            regression_passed_count=passed_cnt,
            regression_failed_count=failed_cnt,
            regression_outcomes=outcomes,
            verification=ver,
        )

    def _handle_shopper(req: ShopperCheckRequest) -> ShopperApiResponse:
        if req.campaign_spec is not None:
            spec = req.campaign_spec
            engine = "provided-spec"
        elif req.promise_text_vi is not None and req.promise_text_vi.strip():
            spec, engine = promo_compiler.compile(
                raw_text=req.promise_text_vi,
                campaign_id="shopper-check",
                prefer_llm=req.prefer_llm,
            )
        else:
            raise HTTPException(
                status_code=422,
                detail="Phải cung cấp `promise_text_vi` hoặc `campaign_spec`.",
            )

        res = optimize_shopper_cart(
            spec=spec,
            customer=req.customer,
            planned_tx=req.planned_tx,
            prior_transactions=req.prior_transactions,
            max_topup_vnd=req.max_topup_vnd,
        )
        return ShopperApiResponse(compiled_spec=spec, compiler_engine=engine, result=res)

    @app.post(
        "/api/v1/shopper/check",
        response_model=ShopperApiResponse,
        tags=["Shopper Cashback Assistant"],
    )
    def shopper_check_endpoint(req: ShopperCheckRequest) -> ShopperApiResponse:
        return _handle_shopper(req)

    @app.post(
        "/api/v1/shopper/optimize",
        response_model=ShopperApiResponse,
        tags=["Shopper Cashback Assistant"],
    )
    def shopper_optimize_alias(req: ShopperCheckRequest) -> ShopperApiResponse:
        return _handle_shopper(req)

    @app.post(
        "/api/v1/shopper/split-optimize",
        response_model=MultiVoucherSplitResult,
        tags=["Shopper Cashback Assistant"],
    )
    def shopper_split_optimize_endpoint(
        req: MultiVoucherSplitRequest,
    ) -> MultiVoucherSplitResult:
        specs: list[CampaignSpec] = list(req.voucher_specs)
        for idx, txt in enumerate(req.voucher_texts_vi, start=1):
            if txt.strip():
                compiled_v, _ = promo_compiler.compile(
                    raw_text=txt,
                    campaign_id=f"wallet-voucher-{idx}",
                    prefer_llm=req.prefer_llm,
                )
                first_line = txt.strip().splitlines()[0][:65]
                specs.append(compiled_v.model_copy(update={"campaign_name": first_line}))
        if not specs:
            raise HTTPException(
                status_code=422,
                detail="Cần cung cấp ít nhất 1 voucher trong `voucher_specs` hoặc `voucher_texts_vi`.",
            )
        return optimize_multi_voucher_order_split(
            items=req.items,
            vouchers=specs[:6],
            customer=req.customer,
            shipping_fee_per_order_vnd=req.shipping_fee_per_order_vnd,
            checkout_minute=req.checkout_minute,
        )

    @app.get(
        "/api/v1/adapters/legacy-samples",
        response_model=list[LegacyConfigSample],
        tags=["B2B Integration"],
    )
    def list_legacy_samples_endpoint() -> list[LegacyConfigSample]:
        return build_legacy_config_samples()

    @app.post(
        "/api/v1/adapters/import-config",
        response_model=LegacyConfigImportResult,
        tags=["B2B Integration"],
    )
    def import_legacy_config_endpoint(
        req: ImportLegacyConfigRequest,
    ) -> LegacyConfigImportResult:
        try:
            return adapt_foreign_config_json(req.raw_json)
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail=f"Không thể chuyển đổi JSON ngoại lai: {exc}"
            ) from exc

    @app.get(
        "/api/v1/stacking/preset",
        response_model=list[StackableCampaignEntry],
        tags=["Fintech Ops Studio"],
    )
    def get_stacking_preset_endpoint() -> list[StackableCampaignEntry]:
        return build_default_stacking_preset()

    @app.post(
        "/api/v1/stacking/verify",
        response_model=MultiCampaignStackingResult,
        tags=["Fintech Ops Studio"],
    )
    def verify_stacking_endpoint(
        req: StackingVerifyRequest,
    ) -> MultiCampaignStackingResult:
        return verify_multi_campaign_stacking(
            campaigns=req.campaigns,
            max_subsidy_bps=req.max_subsidy_bps,
            max_horizon=req.max_horizon,
        )

    @app.post(
        "/api/v1/vision/extract-banner",
        response_model=BannerExtractResponse,
        tags=["Multimodal Banner Vision"],
    )
    def extract_banner_endpoint(req: BannerExtractRequest) -> BannerExtractResponse:
        try:
            extracted, eng = extract_banner_from_image(
                image_base64=req.image_base64,
                mime_type=req.mime_type,
                compiler=promo_compiler,
                fallback_ocr_text_vi=req.fallback_ocr_text_vi,
            )
            return BannerExtractResponse(extraction_engine=eng, extracted=extracted)
        except LLMProviderError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post(
        "/api/v1/verify-banner-3way",
        response_model=ThreeWayBannerVerifyResponse,
        tags=["Multimodal Banner Vision"],
    )
    def verify_banner_3way_endpoint(
        req: ThreeWayBannerVerifyRequest,
    ) -> ThreeWayBannerVerifyResponse:
        try:
            return verify_banner_three_way(
                image_base64=req.image_base64,
                config_spec=req.config_spec,
                detailed_terms_text_vi=req.detailed_terms_text_vi,
                mime_type=req.mime_type,
                compiler=promo_compiler,
                fallback_ocr_text_vi=req.fallback_ocr_text_vi,
                max_horizon=req.max_horizon,
            )
        except LLMProviderError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return app


app = create_app()
