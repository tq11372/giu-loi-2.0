"""FastAPI Application & OpenAPI 3.1 Endpoints (`P3.1` - `P3.3` — Red-Team Hardened)."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Generator
from typing import Annotated, Literal

import z3
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.rate_limit import SlidingWindowRateLimiter
from app.api.regression_export import (
    RegressionCaseDTO,
    record_to_dto,
    render_go_test_code,
    render_junit5_java_code,
    render_postman_collection_json,
    render_pytest_suite_code,
    run_regression_cases,
)
from app.api.schemas import (
    BannerExtractRequest,
    BannerExtractResponse,
    CiGateRequest,
    CiGateResponse,
    CompilerComparison,
    CreateRegressionCaseRequest,
    HealthCheckResponse,
    ImportLegacyConfigRequest,
    MultiVoucherSplitRequest,
    ParseAndAmbiguityRequest,
    ParseAndAmbiguityResponse,
    RegressionSuiteResponse,
    ResolveAmbiguityRequest,
    ResolveAmbiguityResponse,
    ShopperApiResponse,
    ShopperCheckRequest,
    StackingVerifyRequest,
    ThreeWayBannerVerifyRequest,
    VerifyEquivalenceRequest,
    VerifyEquivalenceResponse,
    compute_spec_revision_hash,
    compute_text_revision_hash,
)
from app.api.security import (
    CI_GATE_ROLES,
    REGRESSION_WRITE_ROLES,
    VERIFY_ROLES,
    AuthManager,
    DailyTenantQuotaGuard,
    TenantContext,
    apply_security_headers,
)
from app.api.state_store import SharedKeyValueStore
from app.db.models import (
    CiGateAuditRecord,
    DatabaseManager,
    RegressionTestCaseRecord,
    VerificationRunRecord,
    utc_now_iso,
)
from app.db.seed_scenarios import GoldenSeedScenario, build_golden_seed_scenarios
from app.engine.blast_radius import simulate_blast_radius
from app.engine.cart_optimizer import (
    MultiVoucherSplitResult,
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
from app.llm.ambiguity import apply_ambiguity_resolutions, detect_ambiguities
from app.llm.backtranslator import build_roundtrip_backtranslation, render_plain_vi_bullets
from app.llm.compiler import (
    VietnamesePromoCompiler,
    compile_deterministic_vi,
    describe_degraded_reason_vi,
    has_grounded_payout_commitment,
    has_unrepresentable_or_contradictory_formula,
    has_unresolved_source_conflict,
)
from app.llm.legacy_adapter import (
    LegacyConfigImportResult,
    LegacyConfigSample,
    adapt_foreign_config_json,
    build_legacy_config_samples,
)
from app.llm.orphan_checker import OrphanFinding, check_bidirectional_orphans
from app.llm.patcher import DualPatchProposal, generate_verified_dual_patch
from app.llm.persistent_compiler import PersistentPromoCompiler
from app.llm.providers import LLMProviderError
from app.llm.segmenter import recheck_source_scope
from app.llm.vision_banner import (
    ThreeWayBannerVerifyResponse,
    extract_banner_from_image,
    verify_banner_three_way,
)
from app.schema.promo_ir import CampaignSpec, CoverageTier, EquivalenceVerificationResult

logger = logging.getLogger(__name__)

_DEFAULT_LOCAL_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
_DEFAULT_PROD_CORS_ORIGINS: tuple[str, ...] = ("https://giu-loi-2-0.vercel.app",)


def _is_production_env() -> bool:
    """Return True when running on Render or with ENV/ENVIRONMENT set to production."""
    render_flag = os.environ.get("RENDER", "").strip().lower() in ("1", "true", "yes")
    env_name = os.environ.get("ENV", os.environ.get("ENVIRONMENT", "")).strip().lower()
    return render_flag or env_name in ("prod", "production")


def _resolve_cors_origins() -> list[str]:
    """Resolve fail-closed CORS origins (never silently open `*` in production)."""
    raw = os.environ.get("CORS_ORIGINS", "").strip()
    is_prod = _is_production_env()
    if raw:
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        if is_prod and "*" in origins:
            logger.warning(
                "CORS_ORIGINS contains wildcard '*' in production; stripping '*' for fail-closed CORS."
            )
            origins = [o for o in origins if o != "*"]
            if not origins:
                return list(_DEFAULT_PROD_CORS_ORIGINS)
        return origins

    if is_prod:
        logger.warning(
            "CORS_ORIGINS is not configured in production; refusing wildcard '*' and restricting to %s.",
            ", ".join(_DEFAULT_PROD_CORS_ORIGINS),
        )
        return list(_DEFAULT_PROD_CORS_ORIGINS)

    return list(_DEFAULT_LOCAL_CORS_ORIGINS)


def get_db_session(request: Request) -> Generator[Session]:
    """Module-level dependency resolving `DatabaseManager` from `request.app.state`."""
    db_mgr: DatabaseManager = request.app.state.db_manager
    yield from db_mgr.session()


DbSession = Annotated[Session, Depends(get_db_session)]


def _witness_invalidated_by_unmodeled_user_exclusion(
    p_spec: CampaignSpec, ver: EquivalenceVerificationResult
) -> bool:
    """Return True if an unmodeled 'existing users only' clause invalidates all witnesses."""
    src = (p_spec.source_text or "").lower()
    excludes_new_users = bool(
        (
            "chỉ áp dụng cho khách cũ" in src
            or "chỉ dành cho khách cũ" in src
            or "chỉ áp dụng cho khách hàng cũ" in src
            or "chỉ dành cho khách hàng cũ" in src
            or "chỉ áp dụng khách cũ" in src
            or "chỉ áp dụng cho khách hiện hữu" in src
            or "không áp dụng cho khách hàng mới" in src
            or "không áp dụng cho khách mới" in src
            or "loại trừ khách hàng mới" in src
            or "loại trừ bạn mới" in src
        )
        and any(cl.tier == CoverageTier.UNMODELED for cl in p_spec.clause_coverage)
    )
    if not excludes_new_users:
        return False
    witnesses = [
        w for w in (ver.broken_promise_witness, ver.promo_exploit_witness) if w is not None
    ]
    return bool(witnesses) and all(w.customer.is_new_user for w in witnesses)


def evaluate_release_gate(
    *,
    p_spec: CampaignSpec,
    c_spec: CampaignSpec,
    ver: EquivalenceVerificationResult,
    passed_cnt: int,
    failed_cnt: int,
    total_reg_cnt: int,
    has_unmodeled: bool,
    has_ambiguous: bool,
    acknowledged_unmodeled_clauses: bool,
) -> tuple[Literal["PASS", "REVIEW_REQUIRED", "BLOCK_RELEASE"], str]:
    """Single source of truth for release gate decisions across Verify, Runs, and CI Gate."""
    grounded_payout = has_grounded_payout_commitment(p_spec)
    is_degraded = p_spec.compilation_degraded or c_spec.compilation_degraded
    degraded_reason = p_spec.compilation_degraded_reason or c_spec.compilation_degraded_reason
    degraded_desc = describe_degraded_reason_vi(degraded_reason)

    if not grounded_payout or ver.verdict_status == "INSUFFICIENT_POLICY_COMMITMENT":
        reason = (
            "CẦN BỔ SUNG THỂ LỆ / DUYỆT THỦ CÔNG: Văn bản hiện chưa chứa cam kết chi trả "
            "cụ thể (lời chúc, hướng dẫn thủ tục hoặc thiếu mức hoàn/giảm) để đối chiếu với "
            "cấu hình mặc định. Không tự chặn phát hành hay ước tính thiệt hại."
        )
        if is_degraded:
            reason += f" (Nguồn xử lý: {degraded_desc}.)"
        return "REVIEW_REQUIRED", reason

    if failed_cnt > 0:
        reason = (
            f"CHẶN PHÁT HÀNH: Cấu hình trượt {failed_cnt}/{total_reg_cnt} "
            "bài test hồi quy đã xác nhận."
        )
        if ver.verdict_status == "COUNTEREXAMPLE_FOUND":
            reason += " Đồng thời phát hiện phản ví dụ lệch tiền trên cấu hình hiện tại."
        if is_degraded:
            reason += f" (Lưu ý: {degraded_desc}.)"
        return "BLOCK_RELEASE", reason

    if has_unrepresentable_or_contradictory_formula(p_spec):
        reason = (
            "CẦN DUYỆT THỦ CÔNG: Văn bản chứa mâu thuẫn nội tại hoặc công thức ưu đãi "
            "chưa biểu diễn rõ ràng trong PromoIR — cần Marketing/Pháp chế chốt trước khi phát hành."
        )
        if is_degraded:
            reason += f" (Nguồn xử lý: {degraded_desc}.)"
        return "REVIEW_REQUIRED", reason

    if ver.verdict_status == "COUNTEREXAMPLE_FOUND":
        if _witness_invalidated_by_unmodeled_user_exclusion(p_spec, ver):
            return (
                "REVIEW_REQUIRED",
                "CẦN DUYỆT THỦ CÔNG: Điều khoản ngoài mô hình về đối tượng khách hàng có thể "
                "làm thay đổi quyền hưởng ưu đãi của giao dịch mẫu — cần người duyệt xác minh thủ công.",
            )
        reason = (
            "CHẶN PHÁT HÀNH: Đã chứng minh phản ví dụ lệch tiền độc lập với điều khoản "
            "ngoài mô hình; đồng thời vẫn còn điều khoản ngoài mô hình cần rà soát."
            if has_unmodeled
            else "CHẶN PHÁT HÀNH: Phát hiện phản ví dụ lệch tiền giữa thể lệ và cấu hình."
        )
        if is_degraded:
            reason += f" (Lưu ý: {degraded_desc}.)"
        return "BLOCK_RELEASE", reason

    if ver.verdict_status in ("INCONCLUSIVE_HORIZON_EXCEEDED", "SOLVER_TIMEOUT_UNKNOWN"):
        reason = ver.soundness_notice_vi
        if is_degraded:
            reason += f" ({degraded_desc}.)"
        return "REVIEW_REQUIRED", reason

    if is_degraded:
        head = degraded_desc[0].upper() + degraded_desc[1:] if degraded_desc else ""
        return (
            "REVIEW_REQUIRED",
            f"CẦN DUYỆT THỦ CÔNG: {head}. "
            "Người phụ trách cần kiểm tra lại bản biên dịch dự phòng trước khi phát hành.",
        )

    if has_ambiguous:
        return (
            "REVIEW_REQUIRED",
            "CẦN DUYỆT THỦ CÔNG: Văn bản còn mệnh đề mơ hồ chưa được người phụ trách chốt.",
        )

    if has_unmodeled and not acknowledged_unmodeled_clauses:
        return (
            "REVIEW_REQUIRED",
            "CẦN DUYỆT THỦ CÔNG: Văn bản chứa điều khoản ngoài phạm vi 12 chiều PromoIR "
            "(màu cam) có thể ảnh hưởng việc giao dịch được hưởng ưu đãi — chưa được xác nhận tích hợp ngoài.",
        )

    return (
        "PASS",
        f"ĐẠT CỔNG CI/CD: Khớp trong {ver.max_tx_horizon_checked} giao dịch đã kiểm tra "
        f"(K ≤ {ver.max_tx_horizon_checked}) và vượt qua {passed_cnt}/{total_reg_cnt} bài test hồi quy.",
    )


def create_app(
    database_url: str | None = None,
    max_requests_per_min: int | None = None,
    compiler: VietnamesePromoCompiler | None = None,
    write_api_key: str | None = None,
    jwt_secret: str | None = None,
    redis_url: str | None = None,
    max_llm_calls_per_tenant_day: int | None = None,
) -> FastAPI:
    """Create configured FastAPI instance with Redis/memory shared state, RBAC, multi-tenancy & OWASP headers."""
    db_manager = DatabaseManager(database_url=database_url)
    shared_store = SharedKeyValueStore(redis_url=redis_url)
    limit_rpm = max_requests_per_min or int(os.environ.get("RATE_LIMIT_PER_MIN", "180"))
    trust_proxy = os.environ.get("TRUST_PROXY_HEADERS", "false").strip().lower() == "true"
    required_write_key = (
        write_api_key
        if write_api_key is not None
        else os.environ.get("GIU_LOI_API_KEY", "").strip()
    )
    resolved_jwt_secret = (
        jwt_secret
        if jwt_secret is not None
        else os.environ.get("GIU_LOI_JWT_SECRET", "").strip()
    )
    auth_mgr = AuthManager(api_key=required_write_key, jwt_secret=resolved_jwt_secret)
    limiter = SlidingWindowRateLimiter(
        max_requests=limit_rpm, window_seconds=60.0, store=shared_store
    )
    llm_quota_guard = DailyTenantQuotaGuard(
        store=shared_store, max_calls_per_tenant_day=max_llm_calls_per_tenant_day
    )
    promo_compiler = PersistentPromoCompiler(compiler or VietnamesePromoCompiler(), db_manager)
    promo_compiler.llm_client.attach_shared_store(shared_store)
    seed_scenarios = build_golden_seed_scenarios()

    async def provider_budget(request: Request) -> AsyncIterator[None]:
        tenant = auth_mgr.resolve_context(request, require_auth=False).tenant_id
        with promo_compiler.llm_client.request_scope(tenant, lambda: llm_quota_guard.reserve_call(tenant)):
            yield

    app = FastAPI(
        dependencies=[Depends(provider_budget)],
        title="Giữ Lời 2.0 — Neuro-Symbolic Promotion & Policy Verifier API",
        version="2.2.0",
        description=(
            "Nền tảng Kiểm chứng Tương đương Ngữ nghĩa – Toán học (Structured LLM + Z3 SMT Solver) "
            "cho Đội ngũ Vận hành Fintech & Trợ lý Mua sắm."
        ),
    )
    app.state.db_manager = db_manager
    app.state.shared_store = shared_store
    app.state.auth_manager = auth_mgr

    allowed_origins = _resolve_cors_origins()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_and_security_headers_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        is_https = (
            request.url.scheme == "https"
            or (trust_proxy and request.headers.get("x-forwarded-proto", "").lower() == "https")
        )
        if request.url.path.startswith("/api/v1/") and request.url.path != "/api/v1/health":
            forwarded = request.headers.get("x-forwarded-for") if trust_proxy else None
            client_ip = (
                forwarded.split(",")[0].strip()
                if forwarded
                else (request.client.host if request.client else "local")
            )
            allowed, retry_after = limiter.check_and_record(client_ip)
            if not allowed:
                resp429 = JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "detail": (
                            f"Quá giới hạn tần suất ({limit_rpm} yêu cầu/phút). "
                            f"Vui lòng thử lại sau {retry_after} giây."
                        )
                    },
                )
                apply_security_headers(resp429, is_https=is_https)
                return resp429
        response = await call_next(request)
        apply_security_headers(response, is_https=is_https)
        return response

    @app.get("/scalar", include_in_schema=False)
    def scalar_docs() -> HTMLResponse:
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
            state_backend="redis" if shared_store.is_redis else "memory",
            auth_enforced=auth_mgr.auth_enforced,
            configured_llm_providers=providers,
        )

    @app.get("/api/v1/schema/ui-metadata", tags=["Schema"])
    def get_ui_schema_metadata() -> dict[str, object]:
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
                    message_vi=f'Điều khoản mở cần người duyệt: "{txt}"',
                    action_recommendation_vi="Kiểm tra tích hợp ngoài hệ thống khuyến mãi.",
                )
                for txt in compiled.unmodeled_clauses
            ]
        )
        scope = promo_compiler.llm_client.current_request
        latency = scope.provider_latency_ms if scope and "cache" not in engine else None
        comparison = None
        if req.include_comparison:
            grammar = compile_deterministic_vi(req.promise_text_vi, campaign_id=req.campaign_id)
            comparison = CompilerComparison(
                grammar_eligibility=grammar.eligibility, grammar_reward=grammar.reward,
                grammar_caps_and_lifecycle=grammar.caps_and_lifecycle, provider_latency_ms=latency,
            )
        return ParseAndAmbiguityResponse(
            compiled_promise_spec=compiled,
            compiler_engine=engine,
            compiler_degraded_reason=compiled.compilation_degraded_reason,
            has_grounded_payout=has_grounded_payout_commitment(compiled),
            provider_latency_ms=latency,
            comparison=comparison,
            promise_text_hash=compute_text_revision_hash(req.promise_text_vi),
            promise_spec_hash=compute_spec_revision_hash(compiled),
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
        return ResolveAmbiguityResponse(
            resolved_promise_spec=resolved,
            promise_spec_hash=compute_spec_revision_hash(resolved),
        )

    def _resolve_promise_input(
        promise_spec: CampaignSpec | None,
        promise_text_vi: str | None,
        campaign_id: str,
        prefer_llm: bool,
    ) -> tuple[CampaignSpec, str, str]:
        """Resolve `(p_spec, compiler_engine, text_hash)`.

        CRITICAL STALE-STATE PREVENTION: If `promise_text_vi` is provided AND `promise_spec`
        either is `None` or has a DIFFERENT normalized `source_text` than `promise_text_vi`,
        ALWAYS re-compile fresh from `promise_text_vi` so edited text can NEVER be ignored!
        """
        if promise_text_vi is not None and promise_text_vi.strip():
            txt_hash = compute_text_revision_hash(promise_text_vi)
            if (
                promise_spec is not None
                and promise_spec.source_text is not None
                and compute_text_revision_hash(promise_spec.source_text) == txt_hash
            ):
                return recheck_source_scope(promise_spec), "resolved-spec", txt_hash
            compiled, eng = promo_compiler.compile(
                raw_text=promise_text_vi,
                campaign_id=campaign_id,
                prefer_llm=prefer_llm,
            )
            return compiled, eng, txt_hash

        if promise_spec is not None:
            return (
                recheck_source_scope(promise_spec),
                "provided-spec",
                compute_text_revision_hash(promise_spec.source_text),
            )

        raise HTTPException(
            status_code=422,
            detail="Phải cung cấp `promise_text_vi` hoặc `promise_spec`.",
        )

    _evaluate_release_gate = evaluate_release_gate

    def _handle_verify(
        req: VerifyEquivalenceRequest,
        ctx: TenantContext,
        db: Session,
    ) -> VerifyEquivalenceResponse:
        auth_mgr.require_role(ctx, VERIFY_ROLES)
        p_spec, engine_used, txt_hash = _resolve_promise_input(
            promise_spec=req.promise_spec,
            promise_text_vi=req.promise_text_vi,
            campaign_id=req.campaign_id,
            prefer_llm=req.prefer_llm,
        )
        p_spec_hash = compute_spec_revision_hash(p_spec)
        c_spec_hash = compute_spec_revision_hash(req.config_spec)
        grounded_payout = has_grounded_payout_commitment(p_spec)

        # Include tenant_id, campaign_id, text hash & interleaved refund mode in shared cache key
        cache_hash = hashlib.sha256(
            json.dumps(
                {
                    "tid": ctx.tenant_id,
                    "cid": req.campaign_id,
                    "txt": txt_hash,
                    "p": p_spec_hash,
                    "c": c_spec_hash,
                    "h": req.max_horizon,
                    "ir": req.allow_interleaved_refunds,
                    "gp": grounded_payout,
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        cached_payload = shared_store.get_json(f"giuloi:verify:{cache_hash}")
        if cached_payload is not None:
            ver_res = EquivalenceVerificationResult.model_validate(cached_payload["ver"])
            patch_res = DualPatchProposal.model_validate(cached_payload["patch"])
        else:
            ver_res = verify_equivalence(
                promise_spec=p_spec,
                config_spec=req.config_spec,
                max_horizon=req.max_horizon,
                allow_interleaved_refunds=req.allow_interleaved_refunds,
            )
            patch_res = generate_verified_dual_patch(
                promise_spec=p_spec,
                config_spec=req.config_spec,
                verification=ver_res,
                max_horizon=req.max_horizon,
            )
            shared_store.set_json(
                f"giuloi:verify:{cache_hash}",
                {
                    "ver": ver_res.model_dump(mode="json"),
                    "patch": patch_res.model_dump(mode="json"),
                },
                ttl_seconds=3_600,
            )

        orphans = check_bidirectional_orphans(p_spec, req.config_spec)
        has_unmodeled = bool(p_spec.unmodeled_clauses) or any(
            cl.tier == CoverageTier.UNMODELED for cl in p_spec.clause_coverage
        )
        has_ambiguous = has_unresolved_source_conflict(p_spec) or any(
            cl.tier == CoverageTier.AMBIGUOUS for cl in p_spec.clause_coverage
        )
        has_open_clauses = (
            p_spec.compilation_degraded
            or req.config_spec.compilation_degraded
            or has_ambiguous
            or has_unmodeled
            or not grounded_payout
        )

        reg_rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.tenant_id == ctx.tenant_id,
                    RegressionTestCaseRecord.campaign_id == req.campaign_id,
                )
            )
        )
        reg_dtos = [record_to_dto(r) for r in reg_rows]
        reg_outcomes = run_regression_cases(req.config_spec, reg_dtos)
        reg_passed = sum(1 for o in reg_outcomes if o.passed)
        reg_failed = len(reg_outcomes) - reg_passed
        rec_gate, rec_reason = _evaluate_release_gate(
            p_spec=p_spec,
            c_spec=req.config_spec,
            ver=ver_res,
            passed_cnt=reg_passed,
            failed_cnt=reg_failed,
            total_reg_cnt=len(reg_outcomes),
            has_unmodeled=has_unmodeled,
            has_ambiguous=has_ambiguous,
            acknowledged_unmodeled_clauses=False,
        )
        roundtrip = build_roundtrip_backtranslation(p_spec, req.config_spec)
        blast = simulate_blast_radius(
            verification=ver_res,
            config_spec=req.config_spec,
            assumptions=req.blast_assumptions,
            has_unmodeled_or_ambiguous=has_open_clauses,
        )

        run_id = str(uuid.uuid4())
        now_iso = utc_now_iso()
        response_obj = VerifyEquivalenceResponse(
            run_id=run_id,
            tenant_id=ctx.tenant_id,
            permalink_path=f"/api/v1/runs/{run_id}",
            created_at_iso=now_iso,
            campaign_id=req.campaign_id,
            compiler_engine_used=engine_used,
            compiler_degraded_reason=p_spec.compilation_degraded_reason
            or req.config_spec.compilation_degraded_reason,
            input_source_mode=req.input_source_mode,
            promise_text_hash=txt_hash,
            promise_spec_hash=p_spec_hash,
            config_spec_hash=c_spec_hash,
            has_grounded_payout=grounded_payout,
            is_legacy_ungrounded_record=False,
            recommended_gate_decision=rec_gate,
            recommended_gate_reason_vi=rec_reason,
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
                    tenant_id=ctx.tenant_id,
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
        req: VerifyEquivalenceRequest, request: Request, db: DbSession
    ) -> VerifyEquivalenceResponse:
        ctx = auth_mgr.resolve_context(request, require_auth=False)
        return _handle_verify(req, ctx, db)

    @app.post(
        "/api/v1/verify",
        response_model=VerifyEquivalenceResponse,
        tags=["B2B Integration"],
    )
    def verify_short_alias(
        req: VerifyEquivalenceRequest, request: Request, db: DbSession
    ) -> VerifyEquivalenceResponse:
        ctx = auth_mgr.resolve_context(request, require_auth=False)
        return _handle_verify(req, ctx, db)

    @app.get(
        "/api/v1/runs/{run_id}",
        response_model=VerifyEquivalenceResponse,
        tags=["Fintech Ops Studio"],
    )
    def get_verification_run(
        run_id: str, request: Request, db: DbSession
    ) -> VerifyEquivalenceResponse:
        ctx = auth_mgr.resolve_context(request, require_auth=False)
        rec = db.get(VerificationRunRecord, run_id)
        if rec is None or rec.tenant_id != ctx.tenant_id:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên kiểm chứng.")
        loaded = VerifyEquivalenceResponse.model_validate_json(rec.payload_json)
        has_source = bool((loaded.promise_spec.source_text or "").strip())
        missing_grounding = (
            has_source
            and not loaded.promise_spec.field_grounding
            and loaded.input_source_mode == "LIVE_TEXT_COMPILER"
        )
        grounded = has_grounded_payout_commitment(loaded.promise_spec)
        if missing_grounding or loaded.recommended_gate_decision is None:
            has_unmod = bool(loaded.promise_spec.unmodeled_clauses) or any(
                cl.tier == CoverageTier.UNMODELED for cl in loaded.promise_spec.clause_coverage
            )
            has_amb = has_unresolved_source_conflict(loaded.promise_spec) or any(
                cl.tier == CoverageTier.AMBIGUOUS for cl in loaded.promise_spec.clause_coverage
            )
            reg_passed = sum(1 for o in loaded.regression_outcomes if o.passed)
            reg_failed = len(loaded.regression_outcomes) - reg_passed
            rec_gate, rec_reason = _evaluate_release_gate(
                p_spec=loaded.promise_spec,
                c_spec=loaded.config_spec,
                ver=loaded.verification,
                passed_cnt=reg_passed,
                failed_cnt=reg_failed,
                total_reg_cnt=len(loaded.regression_outcomes),
                has_unmodeled=has_unmod,
                has_ambiguous=has_amb,
                acknowledged_unmodeled_clauses=False,
            )
            if missing_grounding:
                rec_reason = (
                    "Bản ghi cũ thiếu siêu dữ liệu căn cứ nguồn (`field_grounding`) — "
                    "chỉ dùng tham khảo lịch sử; vui lòng chạy lại trên phiên bản mới nếu cần quyết định phát hành. "
                    + rec_reason
                )
            loaded = loaded.model_copy(
                update={
                    "has_grounded_payout": grounded,
                    "is_legacy_ungrounded_record": missing_grounding,
                    "recommended_gate_decision": rec_gate,
                    "recommended_gate_reason_vi": rec_reason,
                }
            )
        return loaded

    @app.post(
        "/api/v1/campaigns/{campaign_id}/regression-tests",
        response_model=RegressionCaseDTO,
        tags=["Regression & CI/CD"],
    )
    def add_regression_test(
        campaign_id: str,
        req: CreateRegressionCaseRequest,
        request: Request,
        db: DbSession,
    ) -> RegressionCaseDTO:
        ctx = auth_mgr.resolve_context(request, require_auth=True)
        auth_mgr.require_role(ctx, REGRESSION_WRITE_ROLES)
        test_id = f"reg-{uuid.uuid4().hex[:8]}"
        now_iso = utc_now_iso()
        rec = RegressionTestCaseRecord(
            test_id=test_id,
            tenant_id=ctx.tenant_id,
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
    def get_regression_suite(
        campaign_id: str, request: Request, db: DbSession
    ) -> RegressionSuiteResponse:
        ctx = auth_mgr.resolve_context(request, require_auth=False)
        rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.tenant_id == ctx.tenant_id,
                    RegressionTestCaseRecord.campaign_id == campaign_id,
                )
            )
        )
        dtos = [record_to_dto(r) for r in rows]
        latest_run = db.scalar(
            select(VerificationRunRecord)
            .where(
                VerificationRunRecord.tenant_id == ctx.tenant_id,
                VerificationRunRecord.campaign_id == campaign_id,
            )
            .order_by(VerificationRunRecord.created_at_iso.desc())
        )
        default_spec: CampaignSpec | None = None
        if latest_run is not None:
            try:
                default_spec = VerifyEquivalenceResponse.model_validate_json(
                    latest_run.payload_json
                ).config_spec
            except Exception:
                default_spec = None
        return RegressionSuiteResponse(
            campaign_id=campaign_id,
            cases=dtos,
            pytest_code=render_pytest_suite_code(campaign_id, dtos, default_spec=default_spec),
            junit5_java_code=render_junit5_java_code(campaign_id, dtos, default_spec=default_spec),
            go_test_code=render_go_test_code(campaign_id, dtos, default_spec=default_spec),
            postman_collection_json=render_postman_collection_json(campaign_id, dtos),
        )

    @app.delete(
        "/api/v1/campaigns/{campaign_id}/regression-tests/{test_id}",
        tags=["Regression & CI/CD"],
    )
    def delete_regression_test(
        campaign_id: str, test_id: str, request: Request, db: DbSession
    ) -> dict[str, str]:
        ctx = auth_mgr.resolve_context(request, require_auth=True)
        auth_mgr.require_role(ctx, REGRESSION_WRITE_ROLES)
        rec = db.get(RegressionTestCaseRecord, test_id)
        if rec is None or rec.campaign_id != campaign_id or rec.tenant_id != ctx.tenant_id:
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
        request: Request,
        db: DbSession,
    ) -> CiGateResponse:
        ctx = auth_mgr.resolve_context(request, require_auth=True)
        auth_mgr.require_role(ctx, CI_GATE_ROLES)
        p_spec, eng_used, txt_hash = _resolve_promise_input(
            promise_spec=req.promise_spec,
            promise_text_vi=req.promise_text_vi,
            campaign_id=campaign_id,
            prefer_llm=req.prefer_llm,
        )
        freshly_compiled = eng_used not in ("resolved-spec", "provided-spec")
        fresh_ambiguities = []
        if freshly_compiled:
            p_spec = p_spec.model_copy(deep=True)
            fresh_ambiguities = detect_ambiguities(p_spec)

        ver = verify_equivalence(
            promise_spec=p_spec,
            config_spec=req.candidate_config_spec,
            max_horizon=req.max_horizon,
            allow_interleaved_refunds=req.allow_interleaved_refunds,
        )
        rows = list(
            db.scalars(
                select(RegressionTestCaseRecord).where(
                    RegressionTestCaseRecord.tenant_id == ctx.tenant_id,
                    RegressionTestCaseRecord.campaign_id == campaign_id,
                )
            )
        )
        dtos = [record_to_dto(r) for r in rows]
        outcomes = run_regression_cases(req.candidate_config_spec, dtos)
        passed_cnt = sum(1 for o in outcomes if o.passed)
        failed_cnt = len(outcomes) - passed_cnt

        has_unmodeled = bool(p_spec.unmodeled_clauses) or any(
            cl.tier == CoverageTier.UNMODELED for cl in p_spec.clause_coverage
        )
        has_ambiguous = (
            has_unresolved_source_conflict(p_spec)
            or any(cl.tier == CoverageTier.AMBIGUOUS for cl in p_spec.clause_coverage)
            or (bool(fresh_ambiguities) and not p_spec.clause_coverage)
        )
        grounded_payout = has_grounded_payout_commitment(p_spec)
        gate, reason = _evaluate_release_gate(
            p_spec=p_spec,
            c_spec=req.candidate_config_spec,
            ver=ver,
            passed_cnt=passed_cnt,
            failed_cnt=failed_cnt,
            total_reg_cnt=len(outcomes),
            has_unmodeled=has_unmodeled,
            has_ambiguous=has_ambiguous,
            acknowledged_unmodeled_clauses=req.acknowledged_unmodeled_clauses,
        )

        # When authenticated via signed JWT, lock `verified_reviewer` to the token's identity
        verified_reviewer = (
            f"{ctx.user_id} ({ctx.role.value})"
            if ctx.auth_mode == "BEARER_JWT"
            else (req.reviewer_id or "").strip()
        )
        p_hash = compute_spec_revision_hash(p_spec)
        c_hash = compute_spec_revision_hash(req.candidate_config_spec)
        audit_id = f"ci-{uuid.uuid4().hex[:12]}"
        db.add(
            CiGateAuditRecord(
                audit_id=audit_id,
                tenant_id=ctx.tenant_id,
                campaign_id=campaign_id,
                created_at_iso=utc_now_iso(),
                gate_decision=gate,
                promise_spec_hash=p_hash,
                config_spec_hash=c_hash,
                acknowledged_unmodeled=req.acknowledged_unmodeled_clauses,
                reviewer_id=verified_reviewer,
                reason_vi=reason,
            )
        )
        db.commit()

        return CiGateResponse(
            audit_id=audit_id,
            tenant_id=ctx.tenant_id,
            verified_reviewer=verified_reviewer,
            gate_decision=gate,
            gate_reason_vi=reason,
            compiler_engine_used=eng_used,
            compiler_degraded_reason=p_spec.compilation_degraded_reason
            or req.candidate_config_spec.compilation_degraded_reason,
            has_grounded_payout=grounded_payout,
            promise_text_hash=txt_hash,
            promise_spec_hash=p_hash,
            config_spec_hash=c_hash,
            is_formally_equivalent=ver.is_equivalent,
            has_unmodeled_clauses=has_unmodeled,
            has_unresolved_ambiguity=has_ambiguous,
            regression_passed_count=passed_cnt,
            regression_failed_count=failed_cnt,
            regression_outcomes=outcomes,
            verification=ver,
        )

    def _handle_shopper(req: ShopperCheckRequest) -> ShopperApiResponse:
        if req.campaign_spec is not None:
            spec = recheck_source_scope(req.campaign_spec)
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
            allowed_user_sources=req.allowed_user_sources,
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
        specs = [recheck_source_scope(spec) for spec in req.voucher_specs]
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
        try:
            return optimize_multi_voucher_order_split(
                items=req.items,
                vouchers=specs[:6],
                customer=req.customer,
                shipping_fee_per_order_vnd=req.shipping_fee_per_order_vnd,
                checkout_minute=req.checkout_minute,
                allowed_user_sources=req.allowed_user_sources,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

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
            max_external_discount_bps=req.max_external_discount_bps,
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
