"""Multimodal Banner Vision Extractor & 3-Way Triangle Verifier (`P7.6`).

Enables:
1. Uploading/pasting a Marketing Key-Visual Banner image (`PNG` / `JPEG` / `WEBP`) on both
   Fintech Ops Studio and `/shopper` — extracted via the configured Google Gemini Vision cascade
   (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`).
2. **3-Way Triangle Equivalence Verification (`Ảnh Banner ↔ Thể lệ Chi tiết ↔ Cấu hình JSON`)**:
   Catches classic advertising bait-and-switch bugs where Legal's PDF T&C matches System
   JSON, YET the Marketing Banner headline omitted a cap (`"tối đa 20K"`), omitted an
   asterisk threshold, or exaggerated percentage cashback!
"""

from __future__ import annotations

import hashlib
import re

from pydantic import BaseModel, ConfigDict, Field

from app.engine.synthesizer import verify_equivalence
from app.llm.compiler import VietnamesePromoCompiler
from app.llm.providers import GeminiStructuredProvider, LLMProviderError, resolved_provider_name
from app.schema.promo_ir import CampaignSpec, EquivalenceVerificationResult


class BannerVisionExtractedPayload(BaseModel):
    """Structured OCR & semantic extraction returned by Gemini Vision from a promo banner."""

    model_config = ConfigDict(extra="forbid")

    headline_text_vi: str = Field(description="Dòng tiêu đề ưu đãi lớn nhất trên ảnh Banner.")
    fine_print_text_vi: str = Field(
        default="",
        description="Các dòng chữ nhỏ / điều kiện dấu sao (*) dưới chân ảnh Banner (nếu có).",
    )
    synthesized_promise_vi: str = Field(
        description="Câu thể lệ tiếng Việt tổng hợp đầy đủ từ toàn bộ chữ xuất hiện trên Banner."
    )
    visual_bait_warnings_vi: list[str] = Field(
        default_factory=list,
        description="Cảnh báo trực quan nếu chữ to gây hiểu lầm hoặc thiếu trần/điều kiện quan trọng.",
    )


class ThreeWayBannerVerifyResponse(BaseModel):
    """Complete 3-Way Check (`Banner Image` vs `Detailed T&C` vs `System Config JSON`)."""

    model_config = ConfigDict(extra="forbid")

    extraction_engine: str
    banner_extraction: BannerVisionExtractedPayload
    compiled_banner_spec: CampaignSpec
    compiled_terms_spec: CampaignSpec | None = None
    banner_vs_config: EquivalenceVerificationResult
    banner_vs_terms: EquivalenceVerificationResult | None = None


_VISION_SYSTEM_PROMPT = """Bạn là Chuyên gia Kiểm toán Quảng cáo Tài chính & Khuyến mãi Fintech.
Hãy đọc chính xác TẤT CẢ chữ tiếng Việt trên ảnh Banner khuyến mãi (cả chữ tiêu đề lớn lẫn dòng chữ nhỏ li ti ở góc/chân ảnh):
1. `headline_text_vi`: Nguyên văn tiêu đề lớn nhất.
2. `fine_print_text_vi`: Nguyên văn phần chữ nhỏ điều kiện đi kèm (để rỗng nếu trên ảnh không hề ghi chữ nhỏ).
3. `synthesized_promise_vi`: Ghép trung thực thành câu thể lệ tiếng Việt chỉ dựa trên những gì KHÁCH HÀNG NHÌN THẤY TRÊN ẢNH (TUYỆT ĐỐI KHÔNG tự bịa thêm trần tối đa hay điều kiện nếu trên ảnh không viết!).
4. `visual_bait_warnings_vi`: Cảnh báo nếu tiêu đề ghi phần trăm/hoàn tiền lớn nhưng không ghi trần tối đa, hoặc có dấu '*' nhưng thiếu phần giải thích dấu '*'."""


def _strip_data_url(raw_b64_or_data_url: str) -> tuple[str, str]:
    """Extract `(clean_base64, mime_type)` from either a `data:image/...;base64,...` URL or raw b64."""
    s = raw_b64_or_data_url.strip()
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", s, flags=re.DOTALL)
    if m:
        return m.group(2).strip(), m.group(1).lower()
    return s, "image/png"


def extract_banner_from_image(
    image_base64: str,
    mime_type: str = "image/png",
    compiler: VietnamesePromoCompiler | None = None,
    fallback_ocr_text_vi: str | None = None,
) -> tuple[BannerVisionExtractedPayload, str]:
    """Extract structured Vietnamese promo text from a Banner image via Gemini Vision."""
    promo_compiler = compiler or VietnamesePromoCompiler()
    clean_b64, detected_mime = _strip_data_url(image_base64)
    final_mime = mime_type if not image_base64.strip().startswith("data:") else detected_mime

    vision_providers = [
        p
        for p in promo_compiler.llm_client.ordered_active_providers()
        if isinstance(p, GeminiStructuredProvider) and p.supports_vision
    ]

    if vision_providers and clean_b64:
        scope = promo_compiler.llm_client.current_request
        tenant = scope.tenant_id if scope else "default"
        vision_key = hashlib.sha256(f"vision:{tenant}:{final_mime}:{clean_b64}".encode()).hexdigest()
        cached_v = promo_compiler.llm_client.get_cached_vision_json(vision_key)
        if cached_v is not None:
            return BannerVisionExtractedPayload.model_validate_json(cached_v), "vision-cache"

        vision_errors: list[str] = []
        for gemini_prov in vision_providers:
            try:
                promo_compiler.llm_client.reserve_live_call()
                raw_json = gemini_prov.generate_vision_json(
                    system_prompt=_VISION_SYSTEM_PROMPT,
                    user_prompt="Đọc toàn bộ nội dung khuyến mãi trên ảnh Banner này và xuất JSON.",
                    image_base64=clean_b64,
                    mime_type=final_mime,
                    json_schema=BannerVisionExtractedPayload.model_json_schema(),
                )
                parsed = BannerVisionExtractedPayload.model_validate_json(raw_json)
                promo_compiler.llm_client.set_cached_vision_json(
                    vision_key, parsed.model_dump_json()
                )
                return parsed, resolved_provider_name(gemini_prov.provider_name, raw_json)
            except LLMProviderError as exc:
                promo_compiler.llm_client.mark_provider_cooldown(
                    gemini_prov.provider_name, exc.status_code
                )
                vision_errors.append(f"[{gemini_prov.provider_name}]: {exc}")
            except Exception as exc:
                vision_errors.append(f"[{gemini_prov.provider_name}]: {exc}")

        if fallback_ocr_text_vi is None:
            raise LLMProviderError(
                "Không thể đọc ảnh Banner qua các mô hình Gemini Vision: "
                + " | ".join(vision_errors[:4])
            )

    if fallback_ocr_text_vi and fallback_ocr_text_vi.strip():
        txt = fallback_ocr_text_vi.strip()
        warnings: list[str] = []
        if "%" in txt and "tối đa" not in txt.lower():
            warnings.append(
                "Banner quảng cáo hoàn theo % nhưng KHÔNG ghi trần tối đa trên ảnh — nguy cơ khách hiểu là hoàn không giới hạn!"
            )
        return (
            BannerVisionExtractedPayload(
                headline_text_vi=txt.splitlines()[0],
                fine_print_text_vi=" ".join(txt.splitlines()[1:]).strip(),
                synthesized_promise_vi=txt,
                visual_bait_warnings_vi=warnings,
            ),
            "deterministic-banner-fallback",
        )

    raise LLMProviderError(
        "Cần cấu hình GEMINI_API_KEY trong `.env` để phân tích ảnh Banner trực tiếp."
    )


def verify_banner_three_way(
    image_base64: str,
    config_spec: CampaignSpec,
    detailed_terms_text_vi: str | None = None,
    mime_type: str = "image/png",
    compiler: VietnamesePromoCompiler | None = None,
    fallback_ocr_text_vi: str | None = None,
    max_horizon: int = 3,
) -> ThreeWayBannerVerifyResponse:
    """Run 3-Way Formal Verification: `Banner Image` <-> `Detailed T&C` <-> `Config JSON`."""
    promo_compiler = compiler or VietnamesePromoCompiler()
    extracted, engine = extract_banner_from_image(
        image_base64=image_base64,
        mime_type=mime_type,
        compiler=promo_compiler,
        fallback_ocr_text_vi=fallback_ocr_text_vi,
    )
    banner_spec, _ = promo_compiler.compile(
        raw_text=extracted.synthesized_promise_vi,
        campaign_id=f"{config_spec.campaign_id}-banner",
        prefer_llm=True,
    )
    b_vs_c = verify_equivalence(
        promise_spec=banner_spec,
        config_spec=config_spec,
        max_horizon=max_horizon,
    )

    t_spec: CampaignSpec | None = None
    b_vs_t: EquivalenceVerificationResult | None = None
    if detailed_terms_text_vi and detailed_terms_text_vi.strip():
        t_spec, _ = promo_compiler.compile(
            raw_text=detailed_terms_text_vi,
            campaign_id=f"{config_spec.campaign_id}-terms",
            prefer_llm=True,
        )
        b_vs_t = verify_equivalence(
            promise_spec=banner_spec,
            config_spec=t_spec,
            max_horizon=max_horizon,
        )

    return ThreeWayBannerVerifyResponse(
        extraction_engine=engine,
        banner_extraction=extracted,
        compiled_banner_spec=banner_spec,
        compiled_terms_spec=t_spec,
        banner_vs_config=b_vs_c,
        banner_vs_terms=b_vs_t,
    )
