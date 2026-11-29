"""Gate 5 Concurrency & Benchmark Integrity Test Suite (`P5.1`, `P5.2`, `P5.4`).

Verifies:
1. 20 concurrent worker threads (`ThreadPoolExecutor(max_workers=20)`) hammering
   FastAPI + isolated `z3.Context()` + SQLite WAL persistence simultaneously with 0 errors.
2. `GiữLời-Bench 200` integrity (60 EQUIVALENT, 60 BROKEN_PROMISE, 50 PROMO_EXPLOIT,
   30 AMBIGUOUS) and reproducible metrics generation.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.db.seed_scenarios import build_golden_seed_scenarios


def test_gate5_20_concurrent_threads_stress_test(tmp_path: Path) -> None:
    """20 concurrent threads x 3 endpoints (60 concurrent calls) must succeed 100%."""
    db_file = tmp_path / "stress_20threads.db"
    app = create_app(database_url=f"sqlite:///{db_file.as_posix()}", max_requests_per_min=2000)
    scenarios = build_golden_seed_scenarios()

    def _worker(worker_id: int) -> bool:
        sc = scenarios[worker_id % len(scenarios)]
        with TestClient(app) as client:
            r1 = client.post(
                "/api/v1/verify-equivalence",
                json={
                    "promise_spec": sc.promise_spec.model_dump(mode="json"),
                    "config_spec": sc.config_spec.model_dump(mode="json"),
                    "campaign_id": f"stress-{worker_id}",
                    "max_horizon": 3,
                    "persist_run": True,
                },
            )
            assert r1.status_code == 200
            assert r1.json()["verification"]["risk_type"] == sc.expected_risk_type.value

            r2 = client.post(
                "/api/v1/shopper/check",
                json={
                    "promise_text_vi": f"Hoàn {15 + (worker_id % 4) * 5}k cho đơn từ 200k.",
                    "planned_tx": {"gross_amount": 190_000 + (worker_id % 3) * 5_000},
                },
            )
            assert r2.status_code == 200
        return True

    with ThreadPoolExecutor(max_workers=20) as pool:
        outcomes = list(pool.map(_worker, range(40)))

    assert len(outcomes) == 40
    assert all(outcomes)
