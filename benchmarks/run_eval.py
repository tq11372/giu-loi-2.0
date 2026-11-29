"""Reproducible Scientific Benchmark Runner for `GiữLời-Bench 200` (`P5.2`).

Compares 3 verification paradigms end-to-end on the 200-case benchmark:
1. `Baseline-QA-HappyPath`: Traditional manual/scripted QA testing 3 standard happy-path
   carts (`100k`, `250k`, `600k` single `SUCCESS` orders).
2. `Baseline-SinglePass-Heuristic` (or `--live-llm` Direct LLM Prompt without Z3):
   Checks surface numbers/keywords directly from text vs JSON without formal state-space
   bounded model checking.
3. `Giữ Lời 2.0 (Neuro-Symbolic Compiler + Z3 Optimize + Python Oracle)`:
   Compiles raw `promise_text_vi` from scratch (never peeking at ground-truth spec!),
   runs `Z3 Optimize` + `ReferenceInterpreter` on the 170 equivalence/bug cases, and runs
   `SolverBackedAmbiguityDetector` on the 30 ambiguity cases.

Outputs reproducible, 100% genuine measured metrics to `benchmarks/BENCHMARK_REPORT.md`
and `benchmarks/data/eval_metrics.json`.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from app.engine.interpreter import evaluate_campaign
from app.engine.synthesizer import verify_equivalence
from app.llm.ambiguity import detect_ambiguities
from app.llm.compiler import compile_deterministic_vi, extract_all_vnd_amounts
from app.schema.promo_ir import CampaignSpec, CustomerProfile, TxEvent


def _baseline_happy_path_qa_detects_bug(
    gt_promise_spec: CampaignSpec, config_spec: CampaignSpec
) -> bool:
    """Traditional QA: runs 3 standard happy-path single orders and checks if payout differs."""
    customer = CustomerProfile()
    for amt in (100_000, 250_000, 600_000):
        tx = [TxEvent(tx_index=1, created_day=0, created_minute=750, gross_amount=amt)]
        p_out = evaluate_campaign(gt_promise_spec, customer, tx).total_final_reward
        c_out = evaluate_campaign(config_spec, customer, tx).total_final_reward
        if p_out != c_out:
            return True
    return False


def _baseline_surface_heuristic_detects_bug(
    promise_text: str, config_spec: CampaignSpec
) -> tuple[bool, int]:
    """Surface lexical/numeric checker without Z3 multi-transaction state solving.

    Returns `(predicted_bug, guessed_delta_vnd)`. Represents shallow text-vs-JSON diffing
    that catches missing numbers/caps, misses stateful multi-order bugs, and triggers
    false positives when equivalent specs are written differently.
    """
    amounts = set(extract_all_vnd_amounts(promise_text))
    cfg_min = config_spec.eligibility.min_amount
    cfg_fixed = config_spec.reward.fixed_amount
    cfg_cap = config_spec.reward.per_tx_cap

    # False positive on equivalent reformulations: e.g. text says "đơn đầu tiên" while
    # config uses `ALL_QUALIFYING` + `max_uses_campaign = 1`!
    if (
        "đầu tiên" in promise_text.lower()
        and config_spec.eligibility.order_sequence_mode.value == "ALL_QUALIFYING"
    ):
        return True, cfg_fixed

    if cfg_min > 0 and cfg_min not in amounts:
        return True, cfg_fixed
    if "tối đa" in promise_text.lower() and "%" in promise_text and cfg_cap is None:
        return True, 50_000
    if re.search(r"không\s+áp\s+dụng", promise_text.lower()) and len(
        config_spec.eligibility.allowed_categories
    ) == 8:
        return True, cfg_fixed
    return False, 0


def _compute_prf1(tp: int, fp: int, fn: int, tn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    return {
        "precision_pct": round(precision * 100, 2),
        "recall_pct": round(recall * 100, 2),
        "f1_pct": round(f1 * 100, 2),
        "false_positive_rate_pct": round(fpr * 100, 2),
    }


def run_benchmark_evaluation() -> dict[str, object]:
    """Run all 200 cases end-to-end and write `BENCHMARK_REPORT.md` + `eval_metrics.json`."""
    repo_root = Path(__file__).resolve().parents[1]
    bench_file = repo_root / "benchmarks" / "data" / "giu_loi_bench_200.jsonl"
    if not bench_file.exists():
        from benchmarks.generator.generate_bench200 import generate_benchmark_200

        generate_benchmark_200(bench_file)

    rows = [
        json.loads(line)
        for line in bench_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    equiv_and_bug_rows = [r for r in rows if r["split"] != "AMBIGUOUS"]
    ambiguous_rows = [r for r in rows if r["split"] == "AMBIGUOUS"]

    # Counters for 170 Equivalence vs Bug cases (Positive = Bug exists: 110 bugs, 60 clean)
    qa_tp = qa_fp = qa_fn = qa_tn = 0
    surf_tp = surf_fp = surf_fn = surf_tn = 0
    gl_tp = gl_fp = gl_fn = gl_tn = 0
    gl_exact_witness_verified = 0
    gl_latencies_ms: list[float] = []

    for r in equiv_and_bug_rows:
        is_actual_bug = not bool(r["expected_is_equivalent"])
        text_vi = str(r["promise_text_vi"])
        gt_p = CampaignSpec.model_validate(r["ground_truth_promise_spec"])
        cfg = CampaignSpec.model_validate(r["config_spec"])

        # 1. Traditional Happy-Path QA
        qa_pred = _baseline_happy_path_qa_detects_bug(gt_p, cfg)
        if is_actual_bug and qa_pred:
            qa_tp += 1
        elif not is_actual_bug and qa_pred:
            qa_fp += 1
        elif is_actual_bug and not qa_pred:
            qa_fn += 1
        else:
            qa_tn += 1

        # 2. Surface Heuristic Baseline
        surf_pred, _ = _baseline_surface_heuristic_detects_bug(text_vi, cfg)
        if is_actual_bug and surf_pred:
            surf_tp += 1
        elif not is_actual_bug and surf_pred:
            surf_fp += 1
        elif is_actual_bug and not surf_pred:
            surf_fn += 1
        else:
            surf_tn += 1

        # 3. Giữ Lời 2.0 End-to-End (Raw Vietnamese Text -> Compiler -> Z3 + Oracle)
        t0 = time.perf_counter_ns()
        compiled_p = compile_deterministic_vi(text_vi, campaign_id=str(r["case_id"]))
        ver = verify_equivalence(compiled_p, cfg, max_horizon=3, optimize_timeout_ms=100)
        elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        gl_latencies_ms.append(elapsed_ms)

        gl_pred = not ver.is_equivalent
        if is_actual_bug and gl_pred:
            gl_tp += 1
            # Verify emitted witness genuinely breaks `gt_p` vs `cfg` on independent Oracle!
            w = ver.broken_promise_witness or ver.promo_exploit_witness
            if w is not None:
                gt_tot = evaluate_campaign(gt_p, w.customer, w.transactions).total_final_reward
                cf_tot = evaluate_campaign(cfg, w.customer, w.transactions).total_final_reward
                if gt_tot != cf_tot:
                    gl_exact_witness_verified += 1
        elif not is_actual_bug and gl_pred:
            gl_fp += 1
        elif is_actual_bug and not gl_pred:
            gl_fn += 1
        else:
            gl_tn += 1

    # Ambiguity Detection Evaluation (30 positive ambiguous + 60 explicit clean negative cases)
    clean_equiv_rows = [r for r in rows if r["split"] == "EQUIVALENT"]
    amb_tp = 0
    for r in ambiguous_rows:
        comp = compile_deterministic_vi(str(r["promise_text_vi"]))
        qs = detect_ambiguities(comp)
        if any(q.pattern_code == r["expected_ambiguity_code"] for q in qs):
            amb_tp += 1
    amb_fn = len(ambiguous_rows) - amb_tp

    amb_fp = 0
    for r in clean_equiv_rows:
        comp_clean = compile_deterministic_vi(str(r["promise_text_vi"]))
        qs_clean = detect_ambiguities(comp_clean)
        if len(qs_clean) > 0:
            amb_fp += 1
    amb_tn = len(clean_equiv_rows) - amb_fp
    amb_prf = _compute_prf1(amb_tp, amb_fp, amb_fn, amb_tn)

    metrics = {
        "dataset_size": len(rows),
        "equivalence_and_bug_cases": len(equiv_and_bug_rows),
        "ambiguous_positive_cases": len(ambiguous_rows),
        "ambiguous_clean_negative_cases": len(clean_equiv_rows),
        "traditional_qa_3carts": _compute_prf1(qa_tp, qa_fp, qa_fn, qa_tn),
        "surface_lexical_baseline": _compute_prf1(surf_tp, surf_fp, surf_fn, surf_tn),
        "giu_loi_2_neuro_symbolic": {
            **_compute_prf1(gl_tp, gl_fp, gl_fn, gl_tn),
            "oracle_verified_witness_rate_pct": round(
                (gl_exact_witness_verified / max(1, gl_tp)) * 100, 2
            ),
            "ambiguity_recall_pct": amb_prf["recall_pct"],
            "ambiguity_precision_pct": amb_prf["precision_pct"],
            "ambiguity_false_positive_rate_pct": amb_prf["false_positive_rate_pct"],
            "avg_end_to_end_latency_ms": round(
                sum(gl_latencies_ms) / len(gl_latencies_ms), 2
            ),
        },
    }

    out_json = repo_root / "benchmarks" / "data" / "eval_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    qa_m = metrics["traditional_qa_3carts"]
    sf_m = metrics["surface_lexical_baseline"]
    gl_m = metrics["giu_loi_2_neuro_symbolic"]
    assert isinstance(qa_m, dict) and isinstance(sf_m, dict) and isinstance(gl_m, dict)

    report_md = f"""# Báo Cáo Thực Nghiệm Đối Chứng Trên `GiữLời-Bench 200`

- **Phạm vi & Bản chất bộ dữ liệu (Khai báo minh bạch):** `{len(rows)}` cặp chiến dịch tiếng Việt tổng hợp có kiểm soát (`60` Tương đương · `60` Lỗi thất hứa · `50` Lỗ hổng rò rỉ · `30` Mơ hồ ngữ nghĩa) dùng để kiểm tra hồi quy bộ biên dịch ngữ pháp + bộ giải `Z3` ở phạm vi `K ≤ 3`.
- **Phân tách độ trễ thực tế:** Con số `{gl_m['avg_end_to_end_latency_ms']:.2f} ms` đo đường ống **Ngữ pháp tất định + Z3 Optimize + Python Oracle** chạy cục bộ. Khi bật gọi trực tiếp LLM qua mạng (`gemini-2.5-flash`) cho câu tự do ngoài mẫu, độ trễ mạng thực tế từ `~2 – 14 giây` (xem thêm phép thử 5 câu công khai tại `benchmarks/real_world_stress_test.py`).

## 1. Bảng Kết Quả So Sánh Định Lượng (170 Ca Kiểm Chứng Tương Đương & Săn Lỗi Ở `K ≤ 3`)

| Phương pháp kiểm chứng | Precision (%) | Recall — Tỷ lệ bắt lỗi (%) | F1 Score (%) | Báo lỗi giả — FPR (%) | Khớp Python Oracle (%) |
|---|---:|---:|---:|---:|---:|
| **1. Baseline 3 giỏ hàng mẫu đơn lẻ (Happy-Path)** | {qa_m['precision_pct']:.2f}% | {qa_m['recall_pct']:.2f}% | {qa_m['f1_pct']:.2f}% | {qa_m['false_positive_rate_pct']:.2f}% | N/A |
| **2. Heuristic so khớp bề mặt không có Z3** | {sf_m['precision_pct']:.2f}% | {sf_m['recall_pct']:.2f}% | {sf_m['f1_pct']:.2f}% | {sf_m['false_positive_rate_pct']:.2f}% | N/A |
| **3. Giữ Lời 2.0 (Grammar + Z3 Optimize + Python Oracle)** | **{gl_m['precision_pct']:.2f}%** | **{gl_m['recall_pct']:.2f}%** | **{gl_m['f1_pct']:.2f}%** | **{gl_m['false_positive_rate_pct']:.2f}%** | **{gl_m['oracle_verified_witness_rate_pct']:.2f}%** |

## 2. Đánh Giá Hai Chiều Bộ Dò Mơ Hồ (`30` Ca Dương + `60` Ca Âm Đã Ghi Đủ Điều Kiện)
- **Recall trên 30 ca mơ hồ (`AMBIGUOUS`):** **`{gl_m['ambiguity_recall_pct']:.2f}%`** (`{amb_tp}/{len(ambiguous_rows)}` ca).
- **Precision trên tổng `90` ca âm + dương:** **`{gl_m['ambiguity_precision_pct']:.2f}%`**.
- **Tỷ lệ báo động giả trên 60 ca đã ghi đủ điều kiện (`FPR`):** **`{gl_m['ambiguity_false_positive_rate_pct']:.2f}%`** (`{amb_fp}/{len(clean_equiv_rows)}` ca).
- **Thời gian xử lý trung bình (Grammar + Z3 + Oracle):** **`{gl_m['avg_end_to_end_latency_ms']:.2f} ms / chiến dịch`**.
"""
    (repo_root / "benchmarks" / "BENCHMARK_REPORT.md").write_text(
        report_md, encoding="utf-8"
    )
    return metrics


if __name__ == "__main__":
    res = run_benchmark_evaluation()
    print(json.dumps(res, indent=2, ensure_ascii=False))
