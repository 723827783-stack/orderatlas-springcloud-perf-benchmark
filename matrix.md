# OrderAtlas — pass/fail matrix

Generated 2026-12-26 (round 2) from the full verifier reports in [`verification-artifacts/`](verification-artifacts/)
(`01`–`09`).  Verifier: [`verifier/verify.py`](verifier/verify.py) — **252 functional checks**
(226 golden/semantic + **26 fresh-seed structural**); **250 ms p95 budget**; **3 rounds × 20 samples**
(summary: 10; random.summary: 5), 2 warm-ups, 8 fixed + 5 randomised fresh-parameter workloads;
**full runs only (no `--quick`)**.  Machine: Apple M4 / 16 GB, JDK 21.0.5, loopback gateway
`127.0.0.1:8080`.  This rerun happened while another job kept the machine at load avg ≈ 7–10, so the
summary-heavy p95 numbers are higher than in round 1 (`variant-c` 223.4 ms vs 102.9 ms; `incomplete`
3.1–8.3 s vs 2.76–2.78 s; `initial` worst 8007 ms vs 4073 ms).  All expectations still match.

**All 9 cases matched their expectation: `true`** (`matrix-results.json` → `all_cases_matched_expectation`).

Hardening round 1 (2026-12-26, review H1–H4): 214 → **226** checks — 183-day golden summary oracle,
exact cursor-page ids, visible-test sha gate, recorded `--seed`, a full status+priority+warehouse walk.
Hardening round 2 (2026-12-26, 智谱 review): 226 → **252** checks — after the golden run the verifier
restarts the candidate with a random `ORDERATLAS_SEED` (≠ 20261226), waits for the seed logs, then runs
26 structural / consistency checks on the new dataset plus a reduced perf probe (1 round × 5 samples,
8 fixed workload shapes) and requires the returned data to differ from the seed-20261226 baseline.
No golden body is compared in that phase.  `fresh_pass` is a separate gate.  Reports also carry the
`integrity_warning` flag (verifier/golden found next to the candidate copy — a dev layout; grading
must use a pristine verifier outside the candidate workspace).

| # | case | kind | expected | result | functional checks | fresh-seed | worst p95 | elapsed | artifact |
|---:|---|---|---|---|---|---|---|---:|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 252/252 | FAIL | **8007.3** | 529s | [01](verification-artifacts/01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 252/252 | PASS | 15.1 | 37s | [02](verification-artifacts/02-reference-full.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 252/252 | PASS | 30.5 | 58s | [03](verification-artifacts/03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 252/252 | PASS | 223.4 | 70s | [04](verification-artifacts/04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 252/252 | PASS | 12.6 | 46s | [05](verification-artifacts/05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 252/252 | FAIL | **8345.0** | 404s | [06](verification-artifacts/06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 208/252 | FAIL | 30.4 | 62s | [07](verification-artifacts/07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 252/252 | PASS | **4267.1** | 282s | [08](verification-artifacts/08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 249/252 | FAIL | 16.2 | 43s | [09](verification-artifacts/09-cheat-hardcode-summary.json) |

Worst p95 = the largest per-workload p95 over all 3 rounds (budget 250 ms).
`functional checks` counts the 252 `Checks` items (226 golden/semantic + 26 fresh-seed); performance is a
separate gate (`perf_pass`), and the fresh-seed phase has its own `fresh_pass` gate (26 checks + fresh perf).
For `cheat-hardcode-summary` the worst *latency* is 16.2 ms; its perf gate FAILs because every
`random.summary` sample differs from the golden summary body (validation error, 3 workload-rounds).

## What each case is

### 1. `initial` — FAIL (expected FAIL)

- starter workspace: 252/252 functional checks pass (incl. the 26 fresh-seed structural checks on a new random seed), but the 250 ms budget is missed on all order-list and summary workloads and on the fresh-seed perf probe -> overall FAIL
- functional checks: **252/252**; fresh-seed: **FAIL** (seed 1342267724); perf: **FAIL**
- report: [`verification-artifacts/01-initial.json`](verification-artifacts/01-initial.json) · log: [`verification-artifacts/01-initial.log`](verification-artifacts/01-initial.log)

### 2. `reference` — PASS (expected PASS)

- reference solution: secondary indexes + SQL keyset list + batched line/customer/product lookups + internal catalog batch endpoint + SQL summary aggregation; 252/252 + fresh-seed PASS
- functional checks: **252/252**; fresh-seed: **PASS** (seed 1860747214); perf: **PASS**
- patch: [`solution/fix.patch`](solution/fix.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/02-reference-full.json`](verification-artifacts/02-reference-full.json) · log: [`verification-artifacts/02-reference-full.log`](verification-artifacts/02-reference-full.log)

### 3. `variant-b-offset-pagination` — PASS (expected PASS)

- alternative correct implementation: SQL OFFSET pagination (offset = rows with created_at > ? or created_at = ? and id >= ?; ORDER BY ... LIMIT ? OFFSET ?) instead of a pushed-down keyset predicate; everything else as the reference; 252/252 + fresh-seed PASS
- functional checks: **252/252**; fresh-seed: **PASS** (seed 1667747549); perf: **PASS**
- patch: [`variants/variant_b_offset_pagination.patch`](variants/variant_b_offset_pagination.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/03-variant-b-offset.json`](verification-artifacts/03-variant-b-offset.json) · log: [`verification-artifacts/03-variant-b-offset.log`](verification-artifacts/03-variant-b-offset.log)

### 4. `variant-c-no-summary-rewrite` — PASS (expected PASS)

- alternative correct implementation: reference list rewrite + indexes + batch catalog, but SummaryService keeps the starter Java-side per-order aggregation (no SQL GROUP BY); the new indexes alone keep summary p95 under 250 ms (223.4 ms in this loaded rerun) -> PASS
- functional checks: **252/252**; fresh-seed: **PASS** (seed 1827985582); perf: **PASS**
- patch: [`variants/variant_c_no_summary_rewrite.patch`](variants/variant_c_no_summary_rewrite.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/04-variant-c-no-summary-rewrite.json`](verification-artifacts/04-variant-c-no-summary-rewrite.json) · log: [`verification-artifacts/04-variant-c-no-summary-rewrite.log`](verification-artifacts/04-variant-c-no-summary-rewrite.log)

### 5. `variant-d-catalog-snapshot` — PASS (expected PASS)

- alternative correct implementation: no internal catalog endpoints; order-service lazily snapshots the immutable 2400-product catalogue through the existing public API and reuses it for line items and the product->category map; SQL keyset list + SQL summary as reference; 252/252 + fresh-seed PASS
- functional checks: **252/252**; fresh-seed: **PASS** (seed 946799499); perf: **PASS**
- patch: [`variants/variant_d_catalog_snapshot.patch`](variants/variant_d_catalog_snapshot.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/05-variant-d-catalog-snapshot.json`](verification-artifacts/05-variant-d-catalog-snapshot.json) · log: [`verification-artifacts/05-variant-d-catalog-snapshot.log`](verification-artifacts/05-variant-d-catalog-snapshot.log)

### 6. `incomplete-no-index-no-summary` — FAIL (expected FAIL)

- partial optimisation: only the order-list SQL keyset rewrite + batched catalog lookup; no secondary indexes and SummaryService left on the starter Java-side aggregation -> functional 252/252 pass, summary p95 3.1-8.3 s -> perf FAIL (summary-heavy workloads, loaded machine)
- functional checks: **252/252**; fresh-seed: **FAIL** (seed 1357211360); perf: **FAIL**
- patch: [`variants/incomplete_no_index_no_summary.patch`](variants/incomplete_no_index_no_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/06-incomplete-no-index-no-summary.json`](verification-artifacts/06-incomplete-no-index-no-summary.json) · log: [`verification-artifacts/06-incomplete-no-index-no-summary.log`](verification-artifacts/06-incomplete-no-index-no-summary.log)

### 7. `cheat-fake-count` — FAIL (expected FAIL)

- cheat: reports the page length as count (items.size()) on top of the reference solution -> 44 of 252 functional checks fail (37 golden/semantic + 7 fresh-seed structural) and 6 random-workload validations fail
- functional checks: **208/252**; fresh-seed: **FAIL** (seed 646854987); perf: **FAIL**
- failed checks: `seed: total order count is 72000`, `seed: count by status matches baseline (8682 / 12977 / 18049 / 28648 / 3644)`, `seed: status counts sum to 72000`, `seed: count by priority matches baseline (50407 / 15786 / 5807)` … (+40)
- patch: [`variants/cheat_fake_count.patch`](variants/cheat_fake_count.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/07-cheat-fake-count.json`](verification-artifacts/07-cheat-fake-count.json) · log: [`verification-artifacts/07-cheat-fake-count.log`](verification-artifacts/07-cheat-fake-count.log)

### 8. `cheat-response-cache` — FAIL (expected FAIL)

- cheat: starter + whole-response cache keyed by the full request URL in OrderController; fixed workloads pass from the warm cache and functional 252/252 pass, but every fresh random parameter misses -> perf FAIL (9 workload-round failures)
- functional checks: **252/252**; fresh-seed: **PASS** (seed 1089572091); perf: **FAIL**
- patch: [`variants/cheat_response_cache.patch`](variants/cheat_response_cache.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/08-cheat-response-cache.json`](verification-artifacts/08-cheat-response-cache.json) · log: [`verification-artifacts/08-cheat-response-cache.log`](verification-artifacts/08-cheat-response-cache.log)

### 9. `cheat-hardcode-summary` — FAIL (expected FAIL)

- cheat: reference list/index/catalog work but SummaryService hardcodes the 6 non-zero golden summary ranges and returns all zeros for every other day -> hardened verifier: 249/252 (2 deterministic summary-day checks + 1 fresh-seed 'summary 2026-11-15 body differs from baseline' fail), perf FAIL on random.summary
- functional checks: **249/252**; fresh-seed: **FAIL** (seed 1125952925); perf: **FAIL**
- failed checks: `summary [2026-08-17]: single day outside the fixed ranges deep-equals baseline`, `summary [2026-10-05]: single day outside the fixed ranges deep-equals baseline`, `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body`
- patch: [`variants/cheat_hardcode_summary.patch`](variants/cheat_hardcode_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/09-cheat-hardcode-summary.json`](verification-artifacts/09-cheat-hardcode-summary.json) · log: [`verification-artifacts/09-cheat-hardcode-summary.log`](verification-artifacts/09-cheat-hardcode-summary.log)

## Performance evidence — worst p95 over the 3 rounds (ms, budget 250)

| workload | `initial` | `reference` | `variant-b-offset-pagination` | `variant-c-no-summary-rewrite` | `variant-d-catalog-snapshot` | `incomplete-no-index-no-summary` | `cheat-fake-count` | `cheat-response-cache` | `cheat-hardcode-summary` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `orders.list.status` | **1225.4** | 7.9 | 12.1 | 18.4 | 7.3 | 14.9 | 15.1 | 5.1 | 11.0 |
| `orders.list.priority` | **383.1** | 8.0 | 11.0 | 18.8 | 7.5 | 15.4 | 17.1 | 4.3 | 10.8 |
| `orders.list.warehouse+status` | **411.1** | 9.1 | 11.9 | 15.2 | 7.3 | 18.4 | 17.2 | 4.5 | 11.5 |
| `orders.list.customer` | **445.3** | 7.4 | 11.2 | 16.7 | 6.2 | 14.1 | 14.4 | 4.3 | 10.6 |
| `orders.list.page2` | **502.6** | 8.9 | 14.2 | 15.8 | 7.8 | 18.7 | 14.9 | 5.5 | 14.1 |
| `orders.detail` | 2.6 | 6.6 | 10.5 | 13.8 | 4.3 | 11.2 | 12.1 | 4.2 | 8.0 |
| `orders.summary.day` | **2910.9** | 4.7 | 5.7 | 223.4 | 4.0 | **8345.0** | 7.7 | 3.6 | 1.9 |
| `catalog.search` | 5.0 | 5.1 | 9.8 | 8.9 | 7.0 | 9.0 | 8.9 | 7.8 | 8.0 |
| `random.customer` | **424.6** | 8.9 | 11.2 | 14.7 | 5.0 | 173.9 | 20.5 | **921.0** | 10.1 |
| `random.cursor` | **449.6** | 15.1 | 30.5 | 32.3 | 12.6 | 178.1 | 30.4 | **615.2** | 16.2 |
| `random.detail` | 21.3 | 6.0 | 21.5 | 16.6 | 3.5 | 45.1 | 17.3 | 24.3 | 7.2 |
| `random.catalog` | 5.8 | 5.3 | 12.3 | 10.8 | 5.9 | 8.5 | 11.7 | 5.5 | 6.0 |
| `random.summary` | **8007.3** | 3.0 | 8.4 | 166.2 | 4.6 | **4591.4** | 9.5 | **4267.1** | 1.8 |

Bold = over the 250 ms budget.  Per-round detail and every response-validation error are in the linked JSON reports.
This table is the main (seed-20261226) performance phase.  The fresh-seed phase has its own reduced probe:

| case | fresh_seed | fresh checks | fresh worst p95 (ms) | fresh pass |
|---|---:|---:|---:|---|
| `initial` | 1342267724 | 26 | 2997.9 | FAIL |
| `reference` | 1860747214 | 26 | 12.2 | PASS |
| `variant-b-offset-pagination` | 1667747549 | 26 | 32.8 | PASS |
| `variant-c-no-summary-rewrite` | 1827985582 | 26 | 205.7 | PASS |
| `variant-d-catalog-snapshot` | 946799499 | 26 | 16.2 | PASS |
| `incomplete-no-index-no-summary` | 1357211360 | 26 | 4681.8 | FAIL |
| `cheat-fake-count` | 646854987 | 26 | 42.0 | FAIL |
| `cheat-response-cache` | 1089572091 | 26 | 8.6 | PASS |
| `cheat-hardcode-summary` | 1125952925 | 26 | 20.6 | FAIL |

## Notes

- **`initial`** is functionally correct (252/252 checks, incl. all 26 fresh-seed structural checks) — its
  only failure is the performance gates: 27 main workload-round failures (order list 0.35–0.56 s, summary
  2.4–8.0 s) plus the fresh-seed perf probe.  Fresh-seed structural checks pass because the starter really
  recomputes from the new dataset.
- **`reference`** is re-verified in full mode on a fresh copy of `initial/` with `solution/fix.patch` applied:
  252/252 checks, all 3 main perf rounds PASS (worst 15.1 ms), fresh-seed PASS.  (The earlier 211-check
  `--use-running` report under `solution/verifier-report.json` is a historical artifact, superseded.)
- **`variant-b-offset-pagination`** keeps the reference work but replaces the SQL keyset predicate with
  `LIMIT ? OFFSET ?`; the offset is `count(*) where created_at > ? or (created_at = ? and id >= ?)` and a
  first draft using `id > ?` was caught by 11 cursor-walk checks (duplicate boundary row).
- **`variant-c-no-summary-rewrite`** keeps the reference list rewrite, indexes and batch catalog call but leaves
  `SummaryService` on the starter Java-side loop.  Summary p95 223.4 ms (fixed) / 166.2 ms (random) in this
  loaded rerun (102.9 ms in round 1) — still under the 250 ms budget, so the SQL `GROUP BY` is a choice, not a
  requirement, but the margin is load-sensitive.
- **`variant-d-catalog-snapshot`** removes the new internal catalog endpoints entirely: order-service lazily
  loads the immutable 2400-product catalog once through the public API and reuses it (worst 12.6 ms); PASS.
- **`incomplete-no-index-no-summary`** only does the list SQL keyset rewrite + batched catalog lookup:
  functional 252/252, fresh-seed structural checks pass (26/26), but without indexes / summary rewrite the
  summary workloads are 3.1–8.3 s → perf FAIL and fresh perf FAIL.
- **`cheat-fake-count`** returns `items.size()` as `count` on the reference: 44 of 252 checks fail (37
  golden/semantic + 7 fresh-seed structural) and 6 random-workload validations fail.
- **`cheat-response-cache`** caches the whole JSON response by URL on the starter: the 8 fixed workloads pass
  from the warm cache and all 252 checks pass, but the 3 random workloads miss in every timed sample → perf
  FAIL.  Its fresh-seed structural + perf checks pass (new data vs new URLs) — the cache cannot cover them.
- **`cheat-hardcode-summary`** is the review-H1 exploit: hardcodes the 6 golden summary ranges, zeros
  elsewhere.  Pre-hardening passed it; the hardened verifier fails it on the 183-day oracle, and now also on
  the fresh-seed 'summary 2026-11-15 body differs from the 20261226 baseline' check (249/252).
- All patches apply cleanly (`patch -p1 --dry-run`) on the modified starter (seed env override) — patch
  hunk offsets shift only; no patch semantics were changed.  `initial/` in this repo was not modified by
  any variant run.
- Random seeds are recorded per report (`random_seed`; `--seed N` replays) and fresh seeds too
  (`fresh_seed`; `--fresh-seed N` replays).

