"""Export Single-Source-of-Truth JSON Schema (`promo_ir.schema.json`) from `PromoIR`."""

from __future__ import annotations

import json
from pathlib import Path

from app.schema.promo_ir import CampaignSpec, EquivalenceVerificationResult


def export_schemas(output_dir: Path | None = None) -> Path:
    """Write `promo_ir.schema.json` with full Vietnamese UI metadata."""
    target_dir = output_dir or (Path(__file__).resolve().parents[1] / "app" / "schema")
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / "promo_ir.schema.json"

    bundle = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "GiuLoiPromoIRBundle",
        "campaign_spec": CampaignSpec.model_json_schema(),
        "verification_result": EquivalenceVerificationResult.model_json_schema(),
    }
    out_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    written = export_schemas()
    print(f"Exported schema to: {written}")
