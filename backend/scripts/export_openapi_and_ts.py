"""Auto-generate OpenAPI 3.1 JSON + TypeScript SDK Types & UI Schema (`P3.3`).

Single Source of Truth Pipeline:
`promo_ir.py` & `api/main.py` -> `docs/openapi.json` -> `frontend/src/generated/api-types.ts`
and `frontend/src/generated/ui-schema.json`.
Zero hand-written TypeScript interfaces!
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.api.main import create_app
from app.schema.promo_ir import CampaignSpec


def _json_schema_to_ts(schema: dict[str, Any], defs: dict[str, Any], indent: int = 0) -> str:
    """Deterministically compile an OpenAPI 3.1 / JSON Schema node into strict TypeScript."""
    if "$ref" in schema:
        ref_name = str(schema["$ref"]).split("/")[-1]
        return ref_name

    if "enum" in schema:
        vals = schema["enum"]
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in vals)

    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)

    for union_key in ("anyOf", "oneOf"):
        if union_key in schema:
            parts = [_json_schema_to_ts(sub, defs, indent) for sub in schema[union_key]]
            # Deduplicate preserving order
            seen: list[str] = []
            for p in parts:
                if p not in seen:
                    seen.append(p)
            return " | ".join(seen)

    sc_type = schema.get("type")
    if sc_type == "string":
        return "string"
    if sc_type in ("integer", "number"):
        return "number"
    if sc_type == "boolean":
        return "boolean"
    if sc_type == "null":
        return "null"
    if sc_type == "array":
        item_ts = _json_schema_to_ts(schema.get("items", {}), defs, indent)
        return f"Array<{item_ts}>"

    if sc_type == "object" or "properties" in schema:
        props: dict[str, Any] = schema.get("properties", {})
        if not props:
            addl = schema.get("additionalProperties")
            if isinstance(addl, dict):
                val_ts = _json_schema_to_ts(addl, defs, indent)
                return f"Record<string, {val_ts}>"
            return "Record<string, unknown>"

        req_set = set(schema.get("required", []))
        pad = "  " * (indent + 1)
        close_pad = "  " * indent
        lines = ["{"]
        for prop_name, prop_schema in props.items():
            opt = "" if prop_name in req_set else "?"
            prop_ts = _json_schema_to_ts(prop_schema, defs, indent + 1)
            lines.append(f"{pad}{prop_name}{opt}: {prop_ts};")
        lines.append(f"{close_pad}}}")
        return "\n".join(lines)

    return "unknown"


def export_openapi_and_typescript() -> tuple[Path, Path, Path]:
    """Export `docs/openapi.json`, `frontend/src/generated/api-types.ts`, and `ui-schema.json`."""
    repo_root = Path(__file__).resolve().parents[2]
    docs_dir = repo_root / "docs"
    gen_dir = repo_root / "frontend" / "src" / "generated"
    docs_dir.mkdir(parents=True, exist_ok=True)
    gen_dir.mkdir(parents=True, exist_ok=True)

    temp_app = create_app(database_url="sqlite:///:memory:")
    openapi_spec = temp_app.openapi()

    openapi_path = docs_dir / "openapi.json"
    openapi_path.write_text(
        json.dumps(openapi_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    schemas: dict[str, Any] = openapi_spec.get("components", {}).get("schemas", {})
    ts_blocks: list[str] = [
        "/* AUTO-GENERATED FROM OpenAPI 3.1 (`scripts/export_openapi_and_ts.py`) */",
        "/* DO NOT EDIT MANUALLY — SINGLE SOURCE OF TRUTH IS `backend/app/schema/promo_ir.py` */",
        "",
    ]

    for name in sorted(schemas.keys()):
        node = schemas[name]
        ts_expr = _json_schema_to_ts(node, schemas, indent=0)
        if ts_expr.startswith("{"):
            ts_blocks.append(f"export interface {name} {ts_expr}\n")
        else:
            ts_blocks.append(f"export type {name} = {ts_expr};\n")

    ts_path = gen_dir / "api-types.ts"
    ts_path.write_text("\n".join(ts_blocks), encoding="utf-8")

    ui_schema_path = gen_dir / "ui-schema.json"
    ui_schema_path.write_text(
        json.dumps(CampaignSpec.model_json_schema(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return openapi_path, ts_path, ui_schema_path


if __name__ == "__main__":
    oa_p, ts_p, ui_p = export_openapi_and_typescript()
    print(f"OpenAPI 3.1 -> {oa_p}")
    print(f"TypeScript  -> {ts_p}")
    print(f"UI Schema   -> {ui_p}")
