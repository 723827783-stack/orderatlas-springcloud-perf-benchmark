# OrderAtlas — Spring Cloud 微服务性能优化 benchmark item

A complete, reproducible **performance-optimisation benchmark item**: a three-service
Spring Cloud order-fulfilment console (Spring Boot 3.3.5 · Spring Cloud 2023.0.3 ·
Spring Cloud Gateway · OpenFeign · embedded H2) whose order list and dashboard summary
are functionally correct but **≈ 0.49–0.59 s** and **≈ 3.7–3.8 s** p95 on the seeded
dataset, against a 250 ms budget.

Built for **ClawHunt #19002** — `B5 性能优化 · Spring Cloud 微服务 · 困难 · #09989`.
MIT licence, 100 % synthetic data.

| What | Where |
|---|---|
| Task statement, constraints, acceptance criteria, run commands | [`TASK.md`](TASK.md) |
| Solver-facing prompt (no root cause / no solution) | [`PROMPT.md`](PROMPT.md) |
| Starter workspace (functional but slow baseline) | [`initial/`](initial/) |
| Normative HTTP contract (behaviour that must not change) | [`initial/docs/API.md`](initial/docs/API.md) |
| Starter build/run instructions | [`initial/README.md`](initial/README.md) |
| Visible contract tests — 94 checks | [`initial/tests/contract_test.py`](initial/tests/contract_test.py) |
| Latency probe (same protocol as the budget) | [`initial/scripts/bench.py`](initial/scripts/bench.py) |
| Initial measurements (raw log + JSON) | [`verification-artifacts/initial-bench.txt`](verification-artifacts/initial-bench.txt) · [`initial-bench.json`](verification-artifacts/initial-bench.json) |
| Initial contract-test log | [`verification-artifacts/initial-contract.txt`](verification-artifacts/initial-contract.txt) |
| Provenance, licensing, design rationale | [`justification.md`](justification.md) · [`LICENSE`](LICENSE) |
| Third-party dependency licenses (direct deps, versions, license evidence) | [`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md) |
| Clean-clone reproduction evidence (fresh `git clone` at `bb2ec97` → build → start → verify) | [`verification-artifacts/10-clean-clone-report.md`](verification-artifacts/10-clean-clone-report.md) |
| Source manifest (SHA-256) + one-command integrity check | [`source-manifest.json`](source-manifest.json) · [`verify_sources.py`](verify_sources.py) |
| Reference solution / independent verifier / matrix / variants | [`solution/`](solution/README.md) · [`verifier/`](verifier/README.md) · [`matrix.md`](matrix.md) · [`variants/`](variants/README.md) |
| Matrix results (machine-readable) + full verification log | [`matrix-results.json`](matrix-results.json) · [`verification-log.txt`](verification-log.txt) |
| **Buyer 2-minute summary — 5 acceptance criteria → evidence → reproduce** | [`BUYER_START_HERE.md`](BUYER_START_HERE.md) |

## Quick start

```bash
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"   # any JDK 21
cd initial
./scripts/build.sh                 # mvn -DskipTests package → 3 fat jars (~31 s first time)
./scripts/start-all.sh             # catalog:8082 → order:8081 → gateway:8080 (~11 s, seeds H2)
python3 tests/contract_test.py     # 94 visible contract checks → OK on the starter
python3 scripts/bench.py           # 3 rounds × 20 samples → starter FAILs the 250 ms budget
./scripts/stop-all.sh
```

Requires JDK 21, Maven 3.9, Python 3.9+ (stdlib only).  No database, no Docker,
no external services: both databases are embedded H2 (`jdbc:h2:mem:`), re-created
and deterministically seeded (`seed 20261226`, overridable with `ORDERATLAS_SEED`) on every start.

## What the item tests

* **Functional contract** — order list filters (`status`, `priority`, `warehouse`,
  `customerId`), `createdAt DESC, id DESC` ordering, opaque keyset-cursor pagination
  (no gaps/dupes, full walk), `count` semantics, item/detail schema, order events,
  validation + error codes (400 / 404), the date-range summary (inclusive days, ≤ 7
  days, per-status / per-warehouse / per-category aggregates with zero rows and
  fixed ordering), catalog search / categories.
* **Performance** — p95 ≤ 250 ms on 8 fixed workloads + randomised workloads
  (fresh parameters per sample), 2 warm-ups, 20 samples (10 for summary), three
  independent rounds, measured through the gateway.
* **Anti-cheat** — the independent verifier is not the candidate's
  tests: deleting visible tests, hard-coding counts or skipping validation/filters FAIL.

## Initial measurements in one line

| # | workload | starter p95 (3 rounds) |
|---:|---|---:|
| 1 | `GET /api/orders?status=PICKING&limit=50` | 496.8–927.7 ms · FAIL |
| 2 | `GET /api/orders?priority=URGENT&limit=50` | 491.7–601.1 ms · FAIL |
| 3 | `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 495.0–593.6 ms · FAIL |
| 4 | `GET /api/orders?customerId=42&limit=50` | 485.1–604.5 ms · FAIL |
| 5 | `GET /api/orders?status=PICKING&limit=50&cursor=…` | 505.5–544.9 ms · FAIL |
| 6 | `GET /api/orders/24000` | 4.0–6.0 ms · PASS |
| 7 | `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 3717.5–3832.4 ms · FAIL |
| 8 | `GET /api/catalog/products?category=electronics&limit=20` | 4.4–5.9 ms · PASS |

Measured on Apple M4 / 16 GB / JDK 21.0.5, gateway at `127.0.0.1:8080`, with
`python3 scripts/bench.py`.  Contract tests: **94/94 passed** on the starter.
Full numbers, per-round breakdown and the root-cause design notes are in
[`TASK.md`](TASK.md) § 症状 / § 瓶颈根因.

## Dataset (deterministic, 100 % synthetic)

72,000 orders · 287,899 order_items · 210,663 order_events · 1,200 customers ·
2,400 products in 12 categories · seed `20261226` · created 2026-06-01 → 2026-12-01 UTC.
Generated at startup by `java.util.Random` from the fixed seed; nothing real, no
personal data, no credentials.  The seed and row counts are part of the fixture
contract (the verifier checks them).

## Status

* **Phase 1 (this snapshot)** — design + `initial/` (builds, starts, functionally
  correct, slow) + `initial/docs/API.md` + `initial/README.md` + `TASK.md` +
  `PROMPT.md` + top-level `README.md` + provenance (`justification.md`, `LICENSE`)
  + initial measurements (`verification-artifacts/`).
* **Phase 2** — `solution/fix.patch`, independent `verifier/` (**289 checks** after the 2026-12-26
  reviews: 226 golden/semantic checks + 55 fresh-seed checks = 26 structural + 7 oracle-prep +
  22 value-level + 6 round-4 gate/hardening checks + 2 round-6 pass-to-pass checks (the shipped
  94-check `tests/contract_test.py` suite is executed against the candidate: exit 0 + 94/94);
  183-day golden summary oracle, exact cursor-page ids, visible-test sha gate, recorded `--seed`,
  fresh-seed phase with a value oracle), `variants/`, `matrix.md` / `matrix-results.json`,
  `verification-log.txt`.
* **Phase 3 (this snapshot)** — all 9 cases re-run after hardening: reference **252/252** + all 3
  perf rounds PASS + fresh-seed PASS, plus 3 further correct variants (PASS), 1 incomplete and
  3 cheat variants (FAIL, including `cheat_hardcode_summary` that the pre-hardening verifier
  passed); see [`matrix.md`](matrix.md), [`reviews/review-2026-12-26.md`](reviews/review-2026-12-26.md)
  and [`reviews/HARDENING_2026-12-26.md`](reviews/HARDENING_2026-12-26.md).
* **Round 3 hardening (顾问 round2 复审 — fresh-seed value oracle)** — the round-2 fresh-seed phase
  was structural only (26 checks), so a candidate whose fresh-seed answers were structurally
  valid but numerically wrong could pass.  The verifier now restarts the **unmodified `initial/`**
  starter with the same fresh `ORDERATLAS_SEED`, captures a randomised oracle subset
  (list pages + cursor walks, details, summary days incl. empty, counts, catalog filters, full
  snapshot; `--fresh-probe-seed` recorded) and deep-equal compares the candidate (22 value
  checks + 7 oracle-prep checks).  Fresh perf probe now uses randomised parameters and validates
  every timed response against that oracle.  **252 → 281 checks.**  New negative control
  `variants/cheat_phase_aware.patch` (seed-conditional summary error) **PASSed** the round-2
  verifier 252/252 but **FAILs** round 3 at 277/281.  See `reviews/HARDENING_2026-12-26.md` § Round 3.
* **Round 4 hardening (智谱 全量代码审计 v2 — verify.py 2750 行)** — acceptance gate: only the full
  default protocol (3 rounds × 20 samples, 2 warm-ups, perf + fresh-seed on) is an acceptance
  run; any debug/smoke flag or scaled parameter set gives `acceptance=false` and **exit code 2**,
  never a PASS.  Also: `--rounds>=1 / --samples>=1 / --warmup>=0`; `--baseline` must be independent
  of the candidate (reject candidate itself / inside it / containing it); golden sha256 constant +
  verifier-outside-candidate + verifier/golden leak are **HARD** gates (no longer warning-only);
  wait for the initial seed logs (seed 20261226) before the functional checks; fixed-workload
  bodies and random list item bodies are value-validated (`golden.items_sha256`, 162 pages);
  all-file baseline hash; H2 DB isolation check; fresh-perf index guard.  **281 → 287 checks.**
  See `reviews/HARDENING_2026-12-26.md` § Round 4.
* **Round 6 hardening (SWE-bench 调研第 4 条 — PASS_TO_PASS 回归)** — 先核实：287 条 functional
  checks 在未修改的 `initial` 上全过（`r4-01`），所以功能套件本身就是 PASS_TO_PASS 集
  （FAIL_TO_PASS = perf gate + fresh-seed）。真正的缺口是 TASK.md 约束 4 的 94 条可见契约测试
  只做了 sha gate、从未执行——现在 verifier 会跑 `python3 tests/contract_test.py`（sha 已锁定的
  原文件）→ 2 条 check（exit 0 + 94/94）。**287 → 289 checks.** Mutant：`reference` + 改一个
  校验文案 → 两条新 check 都 FAIL。见 `reviews/HARDENING_2026-12-26.md` § Round 6。
* **Round 2 hardening (智谱复审)** — closes the "finite parameter space precomputed" hole:
  after the golden run the verifier restarts the candidate with a fresh random
  `ORDERATLAS_SEED` (≠ 20261226), waits for the seed log, then runs 26 structural / consistency
  checks plus a reduced perf probe on the new dataset and requires the returned data to differ
  from the seed-20261226 baseline. It also warns (`integrity_warning`) when verifier/golden
  artefacts are found inside or next to the candidate tree; grading must use a pristine
  verifier outside the candidate workspace (see `verifier/README.md` § Grading isolation).
* **Round 3 (docs / evidence only, 2026-12-26)** — [`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md)
  (direct deps, versions and licenses read from POMs / jar metadata; synthetic-data statement); a
  clean-clone run from the public GitHub repo at `bb2ec97` (build 2.7 s → start 9.2 s → 94/94
  contract; verifier smoke on the starter; full reference **PASS** 252/252, worst p95 15.05 ms) —
  [`verification-artifacts/10-clean-clone-report.md`](verification-artifacts/10-clean-clone-report.md);
  and a `variants/README.md` section showing b/c/d use different algorithm routes. No verifier /
  golden / solution changes.
* **Final packaging** — [`BUYER_START_HERE.md`](BUYER_START_HERE.md) (5 criteria → evidence),
  [`source-manifest.json`](source-manifest.json) (90 files, SHA-256) and
  [`verify_sources.py`](verify_sources.py) (`python3 verify_sources.py` → OK).

## Integrity check

```bash
python3 verify_sources.py     # 90 files SHA-256 match, MIT license, secret scan 0 findings
```

Hashes cover every authored file; generated evidence, Maven `target/` and
`initial/run/` are excluded and listed in `source-manifest.json` →
`excluded_from_manifest`.

## License / provenance

MIT.  All code, docs and data are original and synthetic (no real customer data,
credentials or personal information).  See [`justification.md`](justification.md).
