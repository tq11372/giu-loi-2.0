"""Evaluate frozen public policy excerpts. Record the engine and actual decisions per case."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from app import engine, llm, schema
from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import VietnamesePromoCompiler
from app.llm.providers import FailoverStructuredLLMClient, GeminiStructuredProvider
from app.schema.promo_ir import CampaignSpec, CoverageTier


def source_fingerprints():
    return {
        f"{package.__name__}/{source.name}": hashlib.sha256(
            source.read_bytes()
        ).hexdigest()
        for package in (engine, llm, schema)
        for source in sorted(Path(package.__file__).parent.glob("*.py"))
    }


class TrialClient(FailoverStructuredLLMClient):
    """Preserve normal failover and keep HTTP status evidence without raw upstream messages."""

    def __init__(self, providers):
        super().__init__(providers=providers)
        self.failures = []

    def mark_provider_cooldown(self, provider_name, status_code):
        self.failures.append({"provider": provider_name, "http_status": status_code})
        super().mark_provider_cooldown(provider_name, status_code)


def score(results, axis):
    pairs = [
        (r["expected"][axis], r["predicted"][axis])
        for r in results
        if r["expected"].get(axis) is not None
    ]
    decided = [(e, p) for e, p in pairs if p is not None]
    tp = sum(e and p for e, p in decided)
    tn = sum(not e and not p for e, p in decided)
    fp = sum(not e and p for e, p in decided)
    fn = sum(e and not p for e, p in decided)

    def pct(num, denom):
        return round(100 * num / denom, 2) if denom else None

    return {
        "n": len(pairs),
        "decided": len(decided),
        "abstained": len(pairs) - len(decided),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "precision_pct": pct(tp, tp + fp),
        "recall_pct": pct(tp, tp + fn),
        "f1_pct": pct(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate_pct": pct(fp, fp + tn),
    }


def restore_mutation(config, mutation):
    obj = config.model_dump(mode="json")
    node = obj
    parts = mutation["path"].split(".")
    for part in parts[:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    key = parts[-1]
    if node[key] != mutation["configured"] or node[key] == mutation["promised"]:
        raise ValueError(f"Invalid mutation specification for {config.campaign_id}")
    node[key] = mutation["promised"]
    return CampaignSpec.model_validate(obj)


def evaluate_external_blind_jsonl(
    input_path: Path, *, prefer_llm=False, gemini_model=None, case_ids=()
):
    raw = input_path.read_bytes()
    rows = [
        json.loads(line)
        for line in raw.decode("utf-8-sig").splitlines()
        if line.strip()
    ]
    ids = [row["case_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case_id")
    if case_ids:
        if set(case_ids) - set(ids):
            raise ValueError("Unknown case_id in subset")
        rows = [row for row in rows if row["case_id"] in case_ids]
    if gemini_model and not prefer_llm:
        raise ValueError("Gemini model selection requires --prefer-llm")
    providers = FailoverStructuredLLMClient().providers if prefer_llm else []
    if gemini_model:
        models = gemini_model.split(",")
        providers = [
            p
            for model in models
            for p in providers
            if isinstance(p, GeminiStructuredProvider) and p.model_name == model
        ]
        if set(models) != {p.model_name for p in providers}:
            raise ValueError(
                f"Requested Gemini model is not configured: {gemini_model}"
            )
    trial = TrialClient(providers)
    compiler = VietnamesePromoCompiler(trial)
    started = datetime.now(UTC).isoformat()
    runtime_hashes = source_fingerprints()
    results = []
    for row in rows:
        result = {
            "case_id": row["case_id"],
            "engine": None,
            "status": "OK",
            "expected": {
                "unmodeled": row.get("expected_has_unmodeled"),
                "ambiguity": row.get("expected_is_ambiguous"),
                "bug": row.get("expected_has_bug"),
            },
            "predicted": {"unmodeled": None, "ambiguity": None, "bug": None},
        }
        config = (
            CampaignSpec.model_validate(row["config_spec"])
            if row.get("config_spec")
            else None
        )
        restored = (
            restore_mutation(config, row["mutation"])
            if config and row.get("mutation")
            else None
        )
        start = perf_counter()
        trial.failures.clear()
        try:
            with trial.request_scope("blind-eval", lambda: True) as request:
                compiled, engine = compiler.compile(
                    row["promise_text_vi"],
                    campaign_id=row["case_id"],
                    prefer_llm=prefer_llm,
                )
            result["compile_ms"] = round((perf_counter() - start) * 1000, 1)
            result["engine"] = engine
            result["provider_ms"] = request.provider_latency_ms
            result["live_calls_made"] = request.live_calls_made
            result["repair_retries"] = request.repair_retries
            result["prompt_tokens"] = request.prompt_tokens
            result["completion_tokens"] = request.completion_tokens
            result["total_tokens"] = request.total_tokens
            result["compilation_degraded"] = compiled.compilation_degraded
            result["compilation_degraded_reason"] = compiled.compilation_degraded_reason
            result["predicted"]["unmodeled"] = bool(compiled.unmodeled_clauses) or any(
                c.tier == CoverageTier.UNMODELED for c in compiled.clause_coverage
            )
            questions = detect_ambiguities(compiled)
            result["questions"] = [q.pattern_code for q in questions]
            result["predicted"]["ambiguity"] = bool(questions)
            result["clauses"] = [
                {"id": c.clause_id, "tier": c.tier.value}
                for c in compiled.clause_coverage
            ]
            if config is not None:
                start = perf_counter()
                verdict = verify_equivalence(compiled, config, max_horizon=4)
                result["verify_ms"] = round((perf_counter() - start) * 1000, 1)
                result["verdict"] = verdict.verdict_status
                if verdict.verdict_status == "COUNTEREXAMPLE_FOUND":
                    result["predicted"]["bug"] = True
                elif verdict.verdict_status == "EQUIVALENT_WITHIN_K":
                    result["predicted"]["bug"] = False
                if restored:
                    witnesses = [
                        w
                        for w in (
                            verdict.broken_promise_witness,
                            verdict.promo_exploit_witness,
                        )
                        if w
                    ]
                    result["witness_replays_mutation"] = any(
                        evaluate_campaign(
                            restored, w.customer, w.transactions
                        ).total_final_reward
                        != evaluate_campaign(
                            config, w.customer, w.transactions
                        ).total_final_reward
                        for w in witnesses
                    )
        except Exception as exc:  # noqa: BLE001 — record one failed trial and continue the cohort
            # Provider exception messages may contain upstream details. Log the type only.
            result["status"] = f"ERROR:{type(exc).__name__}"
        result["provider_failures"] = list(trial.failures)
        results.append(result)

    verdict_counts: dict[str, int] = {}
    engine_counts: dict[str, int] = {}
    for r in results:
        v = r.get("verdict")
        if v:
            verdict_counts[v] = verdict_counts.get(v, 0) + 1
        eng = r.get("engine") or "unknown"
        engine_counts[eng] = engine_counts.get(eng, 0) + 1
    replayed_cases = [r for r in results if "witness_replays_mutation" in r]
    replayed_true = sum(1 for r in replayed_cases if r["witness_replays_mutation"])
    inconclusive_count = sum(
        v
        for k, v in verdict_counts.items()
        if k not in ("COUNTEREXAMPLE_FOUND", "EQUIVALENT_WITHIN_K")
    )
    total_live_calls = sum(int(r.get("live_calls_made") or 0) for r in results)
    total_tokens = sum(int(r.get("total_tokens") or 0) for r in results)

    return {
        "input_file": input_path.name,
        "source_sha256": runtime_hashes,
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "started_utc": started,
        "total_cases": len(rows),
        "prefer_llm": prefer_llm,
        "configured_providers": [provider.provider_name for provider in providers],
        "requested_gemini_model": gemini_model,
        "max_horizon": 4,
        "engine_breakdown": engine_counts,
        "verdict_status_counts": verdict_counts,
        "discrepancy_detected_count": verdict_counts.get("COUNTEREXAMPLE_FOUND", 0),
        "witness_replays_mutation_count": replayed_true,
        "witness_replays_mutation_denominator": len(replayed_cases),
        "inconclusive_count": inconclusive_count,
        "telemetry_totals": {
            "live_calls_made": total_live_calls,
            "prompt_tokens": sum(int(r.get("prompt_tokens") or 0) for r in results),
            "completion_tokens": sum(int(r.get("completion_tokens") or 0) for r in results),
            "total_tokens": total_tokens,
        },
        "unmodeled_detection": score(results, "unmodeled"),
        "ambiguity_detection": score(results, "ambiguity"),
        "z3_bug_detection": score(results, "bug"),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=Path(__file__).with_name("blind_eval_25.jsonl")
    )
    parser.add_argument(
        "--output", type=Path, help="Optional complete per-case JSON log"
    )
    parser.add_argument("--prefer-llm", action="store_true")
    parser.add_argument(
        "--case-ids", nargs="+", default=(), help="Replay a specified subset"
    )
    parser.add_argument(
        "--gemini-model", help="Comma-separated configured Gemini model priority list"
    )
    args = parser.parse_args()
    summary = evaluate_external_blind_jsonl(
        args.input,
        prefer_llm=args.prefer_llm,
        gemini_model=args.gemini_model,
        case_ids=args.case_ids,
    )
    payload = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload)
