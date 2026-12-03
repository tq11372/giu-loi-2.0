"""Evaluate Grammar vs Live AI on the frozen 20-case internal holdout set (P1-5).

Measures per-field extraction accuracy, necessary ambiguity questions, superfluous warnings,
false-block rate on clean configs + non-promo texts, REVIEW_REQUIRED rate, latency P50/P95,
token usage, and separates provider responses vs cache vs fallback honestly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from app import engine as _engine_pkg
from app import llm as _llm_pkg
from app import schema as _schema_pkg
from app.api.main import evaluate_release_gate
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import VietnamesePromoCompiler, has_grounded_payout_commitment
from app.llm.providers import FailoverStructuredLLMClient, GeminiStructuredProvider
from app.schema.promo_ir import CampaignSpec, CoverageTier


def _source_fingerprints() -> dict[str, str]:
    return {
        f"{pkg.__name__}/{src.name}": hashlib.sha256(src.read_bytes()).hexdigest()
        for pkg in (_engine_pkg, _llm_pkg, _schema_pkg)
        for src in sorted(Path(pkg.__file__ or "").parent.glob("*.py"))
    }


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil(pct * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _extract_actual_fields(spec: CampaignSpec) -> dict[str, object]:
    return {
        "has_grounded_payout": has_grounded_payout_commitment(spec),
        "reward_type": spec.reward.reward_type.value,
        "fixed_amount": spec.reward.fixed_amount,
        "rate_bps": spec.reward.rate_bps,
        "per_tx_cap": spec.reward.per_tx_cap,
        "min_amount": spec.eligibility.min_amount,
        "threshold_basis": spec.eligibility.threshold_basis.value,
        "allowed_categories": sorted(c.value for c in spec.eligibility.allowed_categories),
        "max_uses_campaign": spec.caps_and_lifecycle.max_uses_campaign,
    }


def _check_field_match(field: str, expected: object, actual: dict[str, object]) -> bool:
    act = actual.get(field)
    if field == "allowed_categories" and isinstance(expected, list):
        return sorted(str(x) for x in expected) == act
    return act == expected


def run_holdout_eval(
    input_path: Path,
    *,
    prefer_llm: bool = False,
    gemini_model: str | None = None,
) -> dict[str, object]:
    raw = input_path.read_bytes()
    rows = [
        json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()
    ]
    providers = FailoverStructuredLLMClient().providers if prefer_llm else []
    if gemini_model:
        models = [m.strip() for m in gemini_model.split(",") if m.strip()]
        providers = [
            p
            for m in models
            for p in providers
            if isinstance(p, GeminiStructuredProvider) and p.model_name == m
        ]
    client = FailoverStructuredLLMClient(providers=providers)
    compiler = VietnamesePromoCompiler(client)
    started_utc = datetime.now(UTC).isoformat()

    field_keys = [
        "has_grounded_payout",
        "reward_type",
        "fixed_amount",
        "rate_bps",
        "per_tx_cap",
        "min_amount",
        "threshold_basis",
        "allowed_categories",
        "max_uses_campaign",
    ]
    field_hits = {k: 0 for k in field_keys}
    field_total = {k: 0 for k in field_keys}

    cases_out: list[dict[str, object]] = []
    source_buckets = {"provider_live": 0, "cache": 0, "fallback_degraded": 0, "grammar_direct": 0}
    provider_latencies: list[float] = []
    compile_latencies: list[float] = []
    verify_latencies: list[float] = []
    errors = 0

    for row in rows:
        cfg = CampaignSpec.model_validate(row["config_spec"])
        t0 = perf_counter()
        try:
            with client.request_scope("holdout-eval", lambda: True) as req:
                compiled, engine_name = compiler.compile(
                    row["promise_text_vi"],
                    campaign_id=row["case_id"],
                    prefer_llm=prefer_llm,
                )
            compile_ms = round((perf_counter() - t0) * 1000, 1)
            compile_latencies.append(compile_ms)

            if engine_name.startswith(("cache:", "db-cache:")):
                source_buckets["cache"] += 1
                source_kind = "cache"
            elif "fallback" in engine_name or compiled.compilation_degraded:
                source_buckets["fallback_degraded"] += 1
                source_kind = "fallback_degraded"
            elif "deterministic" in engine_name or "grammar" in engine_name:
                source_buckets["grammar_direct"] += 1
                source_kind = "grammar_direct"
            else:
                source_buckets["provider_live"] += 1
                source_kind = "provider_live"
                if req.provider_latency_ms is not None:
                    provider_latencies.append(float(req.provider_latency_ms))

            actual_fields = _extract_actual_fields(compiled)
            exp_fields: dict[str, object] = row["expected_fields"]
            field_results: dict[str, bool] = {}
            for k, exp_v in exp_fields.items():
                field_total[k] = field_total.get(k, 0) + 1
                ok = _check_field_match(k, exp_v, actual_fields)
                field_results[k] = ok
                if ok:
                    field_hits[k] = field_hits.get(k, 0) + 1

            pred_unmodeled = bool(compiled.unmodeled_clauses) or any(
                c.tier == CoverageTier.UNMODELED for c in compiled.clause_coverage
            )
            questions = detect_ambiguities(compiled)
            pred_ambig = bool(questions)

            t1 = perf_counter()
            ver = verify_equivalence(compiled, cfg, max_horizon=4)
            verify_ms = round((perf_counter() - t1) * 1000, 1)
            verify_latencies.append(verify_ms)

            gate_decision, gate_reason = evaluate_release_gate(
                p_spec=compiled,
                c_spec=cfg,
                ver=ver,
                passed_cnt=0,
                failed_cnt=0,
                total_reg_cnt=0,
                has_unmodeled=pred_unmodeled,
                has_ambiguous=pred_ambig,
                acknowledged_unmodeled_clauses=False,
            )

            cases_out.append(
                {
                    "case_id": row["case_id"],
                    "stratum": row["stratum"],
                    "status": "OK",
                    "engine": engine_name,
                    "source_kind": source_kind,
                    "compile_ms": compile_ms,
                    "provider_ms": req.provider_latency_ms,
                    "verify_ms": verify_ms,
                    "live_calls_made": req.live_calls_made,
                    "repair_retries": req.repair_retries,
                    "prompt_tokens": req.prompt_tokens,
                    "completion_tokens": req.completion_tokens,
                    "total_tokens": req.total_tokens,
                    "compilation_degraded": compiled.compilation_degraded,
                    "compilation_degraded_reason": compiled.compilation_degraded_reason,
                    "field_results": field_results,
                    "actual_fields": actual_fields,
                    "expected_fields": exp_fields,
                    "field_grounding_count": len(compiled.field_grounding),
                    "expected_has_unmodeled": row["expected_has_unmodeled"],
                    "pred_unmodeled": pred_unmodeled,
                    "expected_is_ambiguous": row["expected_is_ambiguous"],
                    "pred_ambiguous": pred_ambig,
                    "questions": [q.pattern_code for q in questions],
                    "expected_has_bug": row["expected_has_bug"],
                    "verdict_status": ver.verdict_status,
                    "expected_gate": row["expected_gate"],
                    "pred_gate": gate_decision,
                    "gate_reason_vi": gate_reason,
                }
            )
        except Exception as exc:  # noqa: BLE001
            errors += 1
            cases_out.append(
                {
                    "case_id": row["case_id"],
                    "stratum": row["stratum"],
                    "status": f"ERROR:{type(exc).__name__}",
                }
            )

    ok_cases = [c for c in cases_out if c.get("status") == "OK"]
    clean_cases = [c for c in ok_cases if c["stratum"] == "CLEAN_EQUIV"]
    non_promo_cases = [c for c in ok_cases if c["stratum"] == "NON_PROMO"]
    ambig_cases = [c for c in ok_cases if c["stratum"] == "AMBIGUOUS"]
    buggy_cases = [c for c in ok_cases if c["stratum"] == "BUGGY"]

    non_ambig_cases = [c for c in ok_cases if not c["expected_is_ambiguous"]]
    unmodeled_neg = [c for c in ok_cases if not c["expected_has_unmodeled"]]
    unmodeled_pos = [c for c in ok_cases if c["expected_has_unmodeled"]]

    false_blocks_clean = sum(1 for c in clean_cases if c["pred_gate"] == "BLOCK_RELEASE")
    false_blocks_non_promo = sum(1 for c in non_promo_cases if c["pred_gate"] == "BLOCK_RELEASE")
    bugs_blocked = sum(1 for c in buggy_cases if c["pred_gate"] == "BLOCK_RELEASE")
    necessary_q_hits = sum(1 for c in ambig_cases if c["pred_ambiguous"])
    superfluous_q_hits = sum(1 for c in non_ambig_cases if c["pred_ambiguous"])
    superfluous_unmodeled = sum(1 for c in unmodeled_neg if c["pred_unmodeled"])
    true_unmodeled_hits = sum(1 for c in unmodeled_pos if c["pred_unmodeled"])
    review_required_total = sum(1 for c in ok_cases if c["pred_gate"] == "REVIEW_REQUIRED")

    per_field_accuracy = {
        k: {
            "correct": field_hits[k],
            "total": field_total[k],
            "accuracy_pct": round(100.0 * field_hits[k] / field_total[k], 2)
            if field_total[k]
            else None,
        }
        for k in field_keys
    }

    return {
        "started_utc": started_utc,
        "input_file": input_path.name,
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "source_sha256": _source_fingerprints(),
        "prefer_llm": prefer_llm,
        "requested_gemini_model": gemini_model,
        "max_horizon": 4,
        "sample_size": len(rows),
        "completed_cases": len(ok_cases),
        "error_cases": errors,
        "error_rate_pct": round(100.0 * errors / max(1, len(rows)), 2),
        "source_buckets": source_buckets,
        "latency_ms": {
            "provider_n": len(provider_latencies),
            "provider_p50": _percentile(provider_latencies, 0.50),
            "provider_p95": _percentile(provider_latencies, 0.95),
            "compile_p50": _percentile(compile_latencies, 0.50),
            "compile_p95": _percentile(compile_latencies, 0.95),
            "verify_p50": _percentile(verify_latencies, 0.50),
            "verify_p95": _percentile(verify_latencies, 0.95),
        },
        "telemetry_totals": {
            "live_calls_made": sum(int(c.get("live_calls_made") or 0) for c in ok_cases),
            "prompt_tokens": sum(int(c.get("prompt_tokens") or 0) for c in ok_cases),
            "completion_tokens": sum(int(c.get("completion_tokens") or 0) for c in ok_cases),
            "total_tokens": sum(int(c.get("total_tokens") or 0) for c in ok_cases),
        },
        "summary_metrics": {
            "per_field_accuracy": per_field_accuracy,
            "necessary_ambiguity_questions": f"{necessary_q_hits}/{len(ambig_cases)}",
            "superfluous_ambiguity_questions": f"{superfluous_q_hits}/{len(non_ambig_cases)}",
            "unmodeled_recall": f"{true_unmodeled_hits}/{len(unmodeled_pos)}",
            "superfluous_unmodeled_warnings": f"{superfluous_unmodeled}/{len(unmodeled_neg)}",
            "false_block_on_clean_configs": f"{false_blocks_clean}/{len(clean_cases)}",
            "false_block_on_non_promo": f"{false_blocks_non_promo}/{len(non_promo_cases)}",
            "true_bug_blocked": f"{bugs_blocked}/{len(buggy_cases)}",
            "review_required_rate": f"{review_required_total}/{len(ok_cases)}",
        },
        "cases": cases_out,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(__file__).with_name("holdout_ai_value_20.jsonl"),
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--prefer-llm", action="store_true")
    parser.add_argument("--gemini-model")
    cli = parser.parse_args()
    out = run_holdout_eval(
        cli.input,
        prefer_llm=cli.prefer_llm,
        gemini_model=cli.gemini_model,
    )
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if cli.output:
        cli.output.write_text(text, encoding="utf-8")
    else:
        print(text)
