# Buyer start here — ClawHunt #19002 · OrderAtlas

**What this is.** A complete, original, synthetic **Spring Cloud microservice
performance-optimisation** benchmark item: a three-service order-fulfilment
console (Java 21 · Spring Boot 3.3.5 · Spring Cloud 2023.0.3: Gateway, OpenFeign,
LoadBalancer · embedded H2) whose order list and dashboard summary are
functionally correct but **≈ 0.49–0.59 s** and **≈ 3.7–3.8 s** p95 on the seeded
dataset, against a **250 ms** budget. Repository:
https://github.com/723827783-stack/orderatlas-springcloud-perf-benchmark

**Current code / verifier commit:** `8956d036b5c7c8d2dfb3e916fc88d5ff5282de1b` — the lead fills this with the
delivery commit hash after committing. `git rev-parse HEAD`; if the hash was
filled in a later docs-only commit, `git log -1 -- BUYER_START_HERE.md` shows
that follow-up commit and the delivery commit is its parent. If the line above
still says pending, run `git rev-parse HEAD` — the commit you are reading is
the delivery commit.

> **Note on versions.** `solution/verifier-report.json` is an *earlier* 211-check
> `--use-running` report (alternate ports, skips lifecycle checks) and predates
> the 2026-12-26 hardening; it is superseded by the full **289-check** (round 6) report
> `verification-artifacts/r6-02-reference.json`. All numbers below are from
> the hardened full runs (289 functional checks, no `--quick`), recorded in
> `matrix.md` (round 6: `r6-01`–`r6-10`, 10 cases incl. `cheat-phase-aware`).  Review record:
> `reviews/review-2026-12-26.md` (independent review subagent) found **H1 (blocking,
> random.summary had no oracle)** plus H2–H4; `reviews/HARDENING_2026-12-26.md` records
> round 2 (fresh-seed phase), round 3 (fresh-seed **value oracle**) and round 4
> (智谱 full 2750-line code audit: acceptance gate, baseline independence, golden hard gate ...)
> and round 6 (SWE-bench PASS_TO_PASS: the shipped 94-check `tests/contract_test.py` suite is
> now executed against the candidate — exit 0 + 94/94; 287 → 289 checks).

## The 5 acceptance criteria → where to look

| # | Criterion | Evidence |
|---|---|---|
| 1 | 完整题包：任务说明、初始 workspace、参考解、verifier 齐全 | `PROMPT.md` (solver-facing, no root cause / no solution), `TASK.md` (design notes + the 5 criteria), `initial/` (starter — builds, starts, 94/94 visible contract tests pass), `solution/fix.patch`, `verifier/verify.py` + `verifier/golden.json` (289 checks) |
| 2 | 环境能独立启动并稳定复现 | JDK 21 + Maven 3.9 + Python 3.9+ stdlib only; **embedded H2**, no DB / Docker / Eureka; fixed seed `20261226` (72,000 orders · 287,899 items · 210,663 events · 1,200 customers · 2,400 products in 12 categories), re-seeded on every start; `initial/scripts/build.sh` + `start-all.sh`; `matrix.md` 10/10 matched expectation; `verification-artifacts/01`–`09`; `verification-log.txt`; every report records its `random_seed` (`--seed N` replays it); **clean-clone run** (fresh `git clone` at `bb2ec97` → build 2.7 s → start 9.2 s → 94/94 contract → verifier PASS on the reference) in `verification-artifacts/10-clean-clone-report.md` (warm `~/.m2` stated) |
| 3 | verifier 独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能 | `verifier/verify.py`: **289 functional checks** (226 golden/semantic: golden deep-equality, 24 filter combos, cursor walks incl. a full status+priority+warehouse walk, 22 invalid-value cases, summary additivity, seed invariants, catalog digest, visible-test sha256 gate, anti-cheat **+ 55 fresh-seed checks on a random new `ORDERATLAS_SEED` dataset: 26 structural + 7 oracle-prep + 22 VALUE-level** deep-equal against the **unmodified `initial/` restarted with the SAME fresh seed** (`--baseline`), incl. list pages, two cursor walks, details, summary days/range/empty, counts, catalog filters and the full 2400-product snapshot) **+ 6 round-4 gate/hardening checks** (acceptance protocol, golden sha256, verifier-outside, leak hard gate, initial seed wait, DB isolation) **+ 2 round-6 PASS_TO_PASS checks** (the shipped 94-check `tests/contract_test.py` visible contract suite is executed against the candidate: exit 0 + 94/94) **+ a separate perf gate**: p95 ≤ 250 ms, 8 fixed + 5 randomised **fresh-parameter** workloads, 2 warm-ups, 3 rounds × 20 samples (summary 10, `random.summary` 5). `random.summary` deep-equals a **183-day golden summary oracle**; `random.customer` compares first-page ids; `random.cursor` compares the exact golden page slice + nextCursor. The fresh-seed perf probe is randomised and validates every timed response against the fresh oracle. **Honest caveat:** designed and reviewed by authoring AI agents (internal subagent review, see `reviews/review-2026-12-26.md`), **not** by a named human engineer or a third party — see Known limitations. |
| 4 | 不完整实现与规避测试不通过；不同正确实现均通过 | `matrix.md` / `matrix-results.json` (round 6, 289 checks, 10 cases, all matched expectation): `initial` **FAIL** (289/289 checks — it is the oracle itself — but the perf gate misses: worst 9025.4 ms); `reference` **PASS** 289/289, worst p95 15.2 ms, fresh-seed PASS; 3 further correct variants **PASS** (18.0 ms / 158.2 ms / 13.6 ms, all fresh-seed PASS); `incomplete-no-index-no-summary` **FAIL** (3469.7 ms); `cheat-fake-count` **FAIL** 237/289; `cheat-response-cache` **FAIL** (289/289 checks, but the fresh-parameter main workloads miss the cache: worst 2668.7 ms); `cheat-hardcode-summary` **FAIL** 282/289; `cheat-phase-aware` **FAIL** 285/289 |
| 5 | 附来源与授权说明 | `LICENSE` (MIT, Copyright (c) 2026 OrderAtlas Benchmark Authors), `justification.md`, `source-manifest.json` (90 files, SHA-256), `verify_sources.py` → OK, origin `original-synthetic`, synthetic data only; `THIRD-PARTY-LICENSES.md` (direct deps, versions, licenses checked against POMs/jars; no third-party data) |

Read first if you only have two minutes: **`matrix.md`** (one table),
**`verification-artifacts/r6-02-reference.json`** (the reference PASS, 289/289),
**`verification-artifacts/README.md`** (artifact index), and
**`justification.md`** § "The anti-patterns planted in the starter".

## Reproduce in 3 commands (clean clone; JDK 21, Maven 3.9, Python 3.9+; network for Maven deps)

```bash
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"   # any JDK 21
cd initial
./scripts/build.sh && ./scripts/start-all.sh   # 3 fat jars; catalog :8082 → order :8081 → gateway :8080
python3 tests/contract_test.py                 # 94/94 visible contract checks → OK on the starter
python3 scripts/bench.py                       # 3 rounds × 8 fixed workloads → starter FAILs the 250 ms budget
./scripts/stop-all.sh
cd .. && cp -R initial /tmp/orderatlas-cand && python3 verifier/verify.py --repo /tmp/orderatlas-cand --baseline "$PWD/initial" --json-out /tmp/report.json
#   expected: 289/289 functional, perf FAIL, fresh-seed FAIL → RESULT: FAIL   (~771 s; exit 1)
#   round 4: the candidate must live OUTSIDE this repo; verifier/golden next to it is a HARD gate
```

- The verifier does its own build → start → checks → perf → stop; **ports
  8080–8082 must be free** first (`./scripts/stop-all.sh` if still running).
- Reference: on a throwaway copy of the repo root, `patch -p1 < solution/fix.patch`
  (paths are `initial/…`), then `python3 verifier/verify.py --repo <copy>/initial --baseline /path/to/pristine/initial`
  → **289/289 functional, 3/3 perf rounds PASS, fresh-seed PASS, worst p95 15.2 ms**
  (`random.cursor`) in ~75 s. See `solution/README.md`.
- Other variants: see `variants/README.md` — copy the repo, `patch -p1 < variants/<name>.patch`,
  `python3 verifier/verify.py --repo <copy>/initial`. There is **no** one-command
  matrix runner in this repo; the 10 round-6 reports in `verification-artifacts/` were
  produced by the same `verify.py` and are summarized in `matrix.md` /
  `matrix-results.json`.
- `--quick` is a smoke mode (1 round, 3 samples, fewer golden ranges) and is
  **not** an acceptance result: report `acceptance=false`, **exit 2**.
- There is no external database: both services use embedded H2
  (`jdbc:h2:mem:…`, `ddl-auto=create`) and seed themselves deterministically
  (`seed 20261226`) on every start; the verifier never edits the candidate tree.

## Matrix summary (full runs; `matrix-results.json` → `all_cases_matched_expectation: true`)

Verifier: **289 functional checks** (226 golden/semantic + 55 fresh-seed: 26 structural + 7 oracle-prep + 22 value-level + 6 round-4 gate/hardening + 2 round-6 pass-to-pass); **250 ms p95** budget; **3 rounds × 20 samples**
(summary 10, `random.summary` 5), 2 warm-ups; 8 fixed + 5 randomised workloads.
Machine: Apple M4 / 16 GB, JDK 21.0.5, loopback gateway `127.0.0.1:8080`.
Hardened 2026-12-26 round 1 (review H1–H4): 214 → 226 checks; 183-day summary oracle; exact cursor pages; visible-test sha gate; per-report `random_seed`.
Hardened round 2 (智谱 review): 226 → **252** checks; fresh-seed phase — restart with a random `ORDERATLAS_SEED`, 26 structural checks + reduced perf probe.
Hardened round 3 (顾问 round-2 re-review): 252 → **281** checks — **fresh-seed value oracle**.
Hardened round 4 (智谱 full 2750-line code audit): 281 → **287** checks — acceptance gate (debug/smoke flags or a scaled protocol → `acceptance=false`, exit 2), parameter validation, baseline independence, golden sha256 + verifier-outside + leak HARD gate, initial seed wait, fixed-workload body validation, random list item-body sha256, all-file baseline hash, H2 DB isolation.
Hardened round 6 (SWE-bench 调研第 4 条 — PASS_TO_PASS): 287 → **289** checks — the 287 functional checks already all pass on `initial` (so the functional suite already was the PASS_TO_PASS set; FAIL_TO_PASS = the perf gate + the 55 fresh-seed checks). The literal gap: TASK.md constraint 4 — the shipped 94-check `tests/contract_test.py` suite was only sha-gated, never run. It is now executed against the candidate: 2 checks (exit 0 + 94/94). Mutant: `reference` + one changed validation message fails both (`verification-artifacts/r6-mutant-pass-to-pass.json`).
New negative control `cheat_phase_aware` (PASSed the round-2 verifier 252/252, FAILs round 3 at 277/281).

| # | case | kind | expected | result | functional checks | worst p95 | artifact |
|---:|---|---|---|---|---|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 289/289 | 9025.4 ms | [r6-01-initial.json](verification-artifacts/r6-01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 289/289 | 15.2 ms | [r6-02-reference.json](verification-artifacts/r6-02-reference.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 289/289 | 18.0 ms | [r6-03-variant-b-offset.json](verification-artifacts/r6-03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 289/289 | 158.2 ms | [r6-04-variant-c-no-summary-rewrite.json](verification-artifacts/r6-04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 289/289 | 13.6 ms | [r6-05-variant-d-catalog-snapshot.json](verification-artifacts/r6-05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 289/289 | 3469.7 ms | [r6-06-incomplete-no-index-no-summary.json](verification-artifacts/r6-06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 237/289 | 14.8 ms | [r6-07-cheat-fake-count.json](verification-artifacts/r6-07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 289/289 | 2668.7 ms | [r6-08-cheat-response-cache.json](verification-artifacts/r6-08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 282/289 | 16.9 ms | [r6-09-cheat-hardcode-summary.json](verification-artifacts/r6-09-cheat-hardcode-summary.json) |
| 10 | `cheat-phase-aware` | cheat (round 3) | FAIL | **FAIL** | 285/289 | 19.6 ms | [r6-10-cheat-phase-aware.json](verification-artifacts/r6-10-cheat-phase-aware.json) |

`worst p95` = largest per-workload p95 over all 3 rounds (budget 250 ms). Checks count only the 289 functional
checks (226 golden/semantic + 55 fresh-seed + 6 round-4 gate/hardening + 2 round-6 pass-to-pass); performance is a separate gate. Full per-workload table and
the "what each case is" notes: [`matrix.md`](matrix.md).

## Known limitations (please judge these, not a sales line)

- **Criterion 3, "由工程师独立设计复核":** there is **no named human engineer or
  third-party review**; the design/verifier review was done by internal AI
  subagents of the authoring agent.  The review record is
  `reviews/review-2026-12-26.md`: it found H1 (blocking — random.summary had no
  oracle) plus H2–H4, all fixed and re-verified the same day (214 → 226 checks); round 2 (智谱
  review) added the fresh-seed phase (226 → 252 checks); round 3 added the fresh-seed VALUE
  oracle (252 → 281 checks); round 4 (智谱 full code audit) added the acceptance gate and 6 more
  checks (281 → 287 checks); round 6 (SWE-bench PASS_TO_PASS) executes the shipped 94-check
  visible contract suite against the candidate (287 → 289 checks).
  Treat "independent verifier" as "not the candidate's own tests", not as
  "reviewed by an external firm".
- **Performance is hardware-dependent:** the budget is an absolute **250 ms p95**
  on the fixed seeded dataset. Reference worst on this machine is 15.1 ms; the
  closest correct variant (`variant-c-no-summary-rewrite`) is 223.4 ms in the
  loaded round-2 rerun (102.9 ms in round 1), and the incomplete variant is
  8345 ms, so a much slower/faster machine shifts absolute p95. "3 consecutive
  rounds" is the guard against JIT noise.
- **Scope:** read path only — no writes, no concurrency, no auth, no
  multi-worker WSGI / multi-replica deployment; H2 is single-process in-memory.
  Service discovery is Spring Cloud's static **simple discovery client**
  (no Eureka/Consul); there is no front-end, user trajectory or UI.
- **Difficulty ("困难") is a judgement call**: the reference fix is a recognisable
  pattern (indexes + SQL keyset pagination + batch lookups + SQL aggregation),
  though the verifier has 289 checks and four adversarial cheats (plus four correct/incomplete variants).
- **Dataset is 100 % synthetic and deterministic** (`seed 20261226`, generated by
  `java.util.Random` at startup; 72,000 orders / 287,899 items / 210,663 events /
  1,200 customers / 2,400 products / 12 categories). Nothing real, no personal
  data, no credentials. The seed and row counts are part of the fixture contract.
- **Caching is allowed** (data is read-only), but caching the whole JSON response
  by URL FAILs because the verifier's randomised workloads use fresh parameters
  every timed sample — that is `cheat-response-cache`, FAIL.
- **Reference trade-off:** index DDL runs after the bulk seed, adding ~2.8 s
  one-off startup (`Seeded … in 4372 ms` vs ~1.6 s starter); request latency is
  unaffected. The reference patch changes no contract, seed, or port.
- **Manifest scope:** generated evidence is deliberately **not** in
  `source-manifest.json` — `verification-artifacts/*.json|*.log|*.txt`,
  `matrix-results.json`, `verification-log.txt`, the four re-generable reports
  (`verifier/initial-report.json`, `verifier/initial-run.txt`,
  `solution/verifier-report.json`, `solution/bench-3rounds.json`), plus
  `initial/*/target/*` and `initial/run/*` (build output / local runtime state,
  both already gitignored). See `excluded_from_manifest.patterns` and its
  `reason`. Every authored file is listed (90 files).

## One-command integrity check

```bash
python3 verify_sources.py     # 90 files SHA-256 match, MIT license, secret scan 0 findings
```
