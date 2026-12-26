# Initial-state measurements (Phase 1)

Host: Apple M4 · 16 GB RAM · macOS 27.2.1 (arm64) · JDK 21.0.5 (BellSoft) · Maven 3.9.16
Stack: `initial/` at commit state of Phase 1 (seed `20261226`)

Commands (from `initial/`):

```bash
./scripts/build.sh
./scripts/start-all.sh
python3 tests/contract_test.py
python3 scripts/bench.py --json-out run/bench-initial.json
```

| file | what |
|---|---|
| `initial-bench.txt` | stdout of `python3 scripts/bench.py` on the starter — 3 rounds × (2 warm-ups + 20 samples; summary 10); all `FAIL` rows are above the 250 ms budget |
| `initial-bench.json` | the same measurements as JSON (per-round per-workload p50/p95/max) |
| `initial-contract.txt` | stdout of `python3 tests/contract_test.py` — **94/94 checks passed** on the starter |
| `initial-order-service.log` | order-service startup log, including the deterministic seed counts (`Seeded 1200 customers, 72000 orders, 287899 order items, 210663 order events (seed=20261226)`) |

Headline (3-round p95 range):

| workload | p95 |
|---|---:|
| `GET /api/orders?status=PICKING&limit=50` | 496.8–927.7 ms |
| `GET /api/orders?priority=URGENT&limit=50` | 491.7–601.1 ms |
| `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 495.0–593.6 ms |
| `GET /api/orders?customerId=42&limit=50` | 485.1–604.5 ms |
| `GET /api/orders?status=PICKING&limit=50&cursor=…` | 505.5–544.9 ms |
| `GET /api/orders/24000` | 4.0–6.0 ms (PASS) |
| `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 3717.5–3832.4 ms |
| `GET /api/catalog/products?category=electronics&limit=20` | 4.4–5.9 ms (PASS) |

`summary` uses 10 timed samples per round; all other workloads 20 (after 2 warm-ups).
The 250 ms budget and the workload list are normative: `initial/docs/API.md` § Performance budget.
