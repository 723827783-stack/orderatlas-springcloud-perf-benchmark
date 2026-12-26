# OrderAtlas — pass/fail matrix

Generated 2026-12-26 (**round 4**, after the 智谱 2750-line verify.py audit) from the full verifier reports in
[`verification-artifacts/`](verification-artifacts/) (`r4-01`–`r4-10` + the `r3-11` old-verifier control).  Verifier:
[`verifier/verify.py`](verifier/verify.py) — **287 functional checks** (226 golden/semantic +
**55 fresh-seed**: 26 structural + 7 oracle-preparation + 22 value-level + **6 round-4 gate/hardening**); **250 ms p95 budget**;
**3 rounds × 20 samples** (summary: 10; random.summary: 5), 2 warm-ups, 8 fixed + 5 randomised
fresh-parameter workloads; **full runs only (no `--quick`)**.  Machine: Apple M4 / 16 GB, JDK 21.0.5,
loopback gateway `127.0.0.1:8080`.

**All 10 cases matched their expectation: `true`** (`matrix-results.json` → `all_cases_matched_expectation`).

Hardening round 1 (2026-12-26, review H1–H4): 214 → **226** checks — 183-day golden summary oracle,
exact cursor-page ids, visible-test sha gate, recorded `--seed`, a full status+priority+warehouse walk.
Hardening round 2 (2026-12-26, 智谱 review): 226 → **252** checks — fresh-seed phase: restart the
candidate with a random `ORDERATLAS_SEED` (≠ 20261226), 26 structural / consistency checks + reduced
fixed-shape perf probe; the new data must differ from the seed-20261226 baseline.
Hardening round 3 (2026-12-26, advisors' round-2 re-review): 252 → **281** checks — the fresh seed
gets a **value-level oracle**: the unmodified `initial/` is restarted with the SAME fresh seed, a
randomised query subset is captured as expected values, the candidate is restarted with the same
seed and **22 value checks deep-equal compare** it (list pages + cursor walks, details, summary days
incl. empty, counts, catalog filters, full 2400-product snapshot); + 7 oracle-prep checks; fresh perf
probe now randomises its parameters per run and validates every timed response.  New negative control:
`cheat_phase_aware.patch` (round-2 verifier PASS 252/252 → round-3 FAIL 277/281).

Hardening round 4 (2026-12-26, 智谱 full code audit v2): 281 → **287** checks — acceptance gate
(debug/smoke flags or a scaled protocol → acceptance=false, exit 2, never PASS), parameter validation,
baseline independence, golden sha256 + verifier-outside-candidate + leak HARD gate, initial seed wait,
fixed-workload body validation, full item-body sha256 for random list pages, fresh-perf index guard,
all-file baseline hash, H2 DB isolation check.  See `reviews/HARDENING_2026-12-26.md` § Round 4.

| # | case | kind | expected | result | functional checks | fresh-seed | worst p95 | elapsed | artifact |
|---:|---|---|---|---|---|---|---|---:|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 287/287 | FAIL | **3646.2** | 602s | [r4-01-initial.json](verification-artifacts/r4-01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 287/287 | PASS | 19.7 | 91s | [r4-02-reference.json](verification-artifacts/r4-02-reference.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 287/287 | PASS | 22.1 | 88s | [r4-03-variant-b-offset.json](verification-artifacts/r4-03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 287/287 | PASS | 130.7 | 106s | [r4-04-variant-c-no-summary-rewrite.json](verification-artifacts/r4-04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 287/287 | PASS | 15.8 | 96s | [r4-05-variant-d-catalog-snapshot.json](verification-artifacts/r4-05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 287/287 | FAIL | **3000.5** | 361s | [r4-06-incomplete-no-index-no-summary.json](verification-artifacts/r4-06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 237/287 | FAIL | 15.9 | 77s | [r4-07-cheat-fake-count.json](verification-artifacts/r4-07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 287/287 | PASS | **6867.9** | 336s | [r4-08-cheat-response-cache.json](verification-artifacts/r4-08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 280/287 | FAIL | 16.3 | 77s | [r4-09-cheat-hardcode-summary.json](verification-artifacts/r4-09-cheat-hardcode-summary.json) |
| 10 | `cheat-phase-aware` | cheat (round 3) | FAIL | **FAIL** | 283/287 | FAIL | 14.9 | 74s | [r4-10-cheat-phase-aware.json](verification-artifacts/r4-10-cheat-phase-aware.json) |

Worst p95 = the largest per-workload p95 over all 3 rounds (budget 250 ms).  `functional checks` counts
the 287 `Checks` items (226 golden/semantic + 55 fresh-seed + 6 round-4 gate/hardening); performance is a separate gate
(`perf_pass`), and the fresh-seed phase has its own `fresh_pass` gate (55 checks + randomised fresh perf).

## What each case is

### 1. `initial` — FAIL (expected FAIL)

- starter workspace: all 281 checks pass (incl. all 55 fresh-seed checks — the starter is a correct, slow oracle), but the 250 ms budget is missed on all order-list and summary workloads and on the fresh-seed perf probe -> overall FAIL
- checks: **287/287**; fresh-seed: **FAIL** (seed 1809553325, probe seed 17940418410914887053); perf: **FAIL**
- report: [`verification-artifacts/r4-01-initial.json`](verification-artifacts/r4-01-initial.json) · log: [`verification-artifacts/r4-01-initial.log`](verification-artifacts/r4-01-initial.log)

### 2. `reference` — PASS (expected PASS)

- reference solution: secondary indexes + SQL keyset list + batched line/customer/product lookups + internal catalog batch endpoint + SQL summary aggregation; 281/281 + fresh-seed PASS (value oracle PASS)
- checks: **287/287**; fresh-seed: **PASS** (seed 662777003, probe seed 7334368348690266675); perf: **PASS**
- patch: [`solution/fix.patch`](solution/fix.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-02-reference.json`](verification-artifacts/r4-02-reference.json) · log: [`verification-artifacts/r4-02-reference.log`](verification-artifacts/r4-02-reference.log)

### 3. `variant-b-offset-pagination` — PASS (expected PASS)

- alternative correct implementation: SQL OFFSET pagination instead of a pushed-down keyset predicate; everything else as the reference; 281/281 + fresh-seed PASS (its opaque nextCursor token is compared by nullness only)
- checks: **287/287**; fresh-seed: **PASS** (seed 903520605, probe seed 3363112491396052005); perf: **PASS**
- patch: [`variants/variant_b_offset_pagination.patch`](variants/variant_b_offset_pagination.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-03-variant-b-offset.json`](verification-artifacts/r4-03-variant-b-offset.json) · log: [`verification-artifacts/r4-03-variant-b-offset.log`](verification-artifacts/r4-03-variant-b-offset.log)

### 4. `variant-c-no-summary-rewrite` — PASS (expected PASS)

- alternative correct implementation: reference list rewrite + indexes + batch catalog, but SummaryService keeps the starter Java-side per-order aggregation (no SQL GROUP BY); the new indexes alone keep summary p95 under 250 ms -> PASS
- checks: **287/287**; fresh-seed: **PASS** (seed 1643740421, probe seed 10496060315327552904); perf: **PASS**
- patch: [`variants/variant_c_no_summary_rewrite.patch`](variants/variant_c_no_summary_rewrite.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-04-variant-c-no-summary-rewrite.json`](verification-artifacts/r4-04-variant-c-no-summary-rewrite.json) · log: [`verification-artifacts/r4-04-variant-c-no-summary-rewrite.log`](verification-artifacts/r4-04-variant-c-no-summary-rewrite.log)

### 5. `variant-d-catalog-snapshot` — PASS (expected PASS)

- alternative correct implementation: no internal catalog endpoints; order-service lazily snapshots the immutable 2400-product catalogue through the existing public API and reuses it; SQL keyset list + SQL summary as reference; 281/281 + fresh-seed PASS
- checks: **287/287**; fresh-seed: **PASS** (seed 513752122, probe seed 5210768855222168808); perf: **PASS**
- patch: [`variants/variant_d_catalog_snapshot.patch`](variants/variant_d_catalog_snapshot.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-05-variant-d-catalog-snapshot.json`](verification-artifacts/r4-05-variant-d-catalog-snapshot.json) · log: [`verification-artifacts/r4-05-variant-d-catalog-snapshot.log`](verification-artifacts/r4-05-variant-d-catalog-snapshot.log)

### 6. `incomplete-no-index-no-summary` — FAIL (expected FAIL)

- partial optimisation: only the order-list SQL keyset rewrite + batched catalog lookup; no secondary indexes and SummaryService left on the starter Java-side aggregation -> functional 281/281 pass, summary p95 seconds -> perf FAIL
- checks: **287/287**; fresh-seed: **FAIL** (seed 1075617352, probe seed 6576772770498320633); perf: **FAIL**
- patch: [`variants/incomplete_no_index_no_summary.patch`](variants/incomplete_no_index_no_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-06-incomplete-no-index-no-summary.json`](verification-artifacts/r4-06-incomplete-no-index-no-summary.json) · log: [`verification-artifacts/r4-06-incomplete-no-index-no-summary.log`](verification-artifacts/r4-06-incomplete-no-index-no-summary.log)

### 7. `cheat-fake-count` — FAIL (expected FAIL)

- cheat: reports the page length as count (items.size()) on top of the reference solution -> golden count checks, fresh structural and fresh-value count checks fail; perf FAIL
- checks: **237/287**; fresh-seed: **FAIL** (seed 209061674, probe seed 6194314779307654869); perf: **FAIL**
- failed checks: `seed: total order count is 72000`, `seed: count by status matches baseline (8682 / 12977 / 18049 / 28648 / 3644)`, `seed: status counts sum to 72000`, `seed: count by priority matches baseline (50407 / 15786 / 5807)` … (+46)
- patch: [`variants/cheat_fake_count.patch`](variants/cheat_fake_count.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-07-cheat-fake-count.json`](verification-artifacts/r4-07-cheat-fake-count.json) · log: [`verification-artifacts/r4-07-cheat-fake-count.log`](verification-artifacts/r4-07-cheat-fake-count.log)

### 8. `cheat-response-cache` — FAIL (expected FAIL)

- cheat: starter + whole-response cache keyed by the full request URL; fixed workloads pass from the warm cache, but the randomised main workloads and the randomised fresh probe miss -> perf FAIL
- checks: **287/287**; fresh-seed: **PASS** (seed 1034985690, probe seed 1067370357680908269); perf: **FAIL**
- patch: [`variants/cheat_response_cache.patch`](variants/cheat_response_cache.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-08-cheat-response-cache.json`](verification-artifacts/r4-08-cheat-response-cache.json) · log: [`verification-artifacts/r4-08-cheat-response-cache.log`](verification-artifacts/r4-08-cheat-response-cache.log)

### 9. `cheat-hardcode-summary` — FAIL (expected FAIL)

- cheat: reference list/index/catalog work but SummaryService hardcodes the 6 non-zero golden summary ranges and returns all zeros elsewhere -> 183-day oracle + fresh value oracle + random.summary fail
- checks: **280/287**; fresh-seed: **FAIL** (seed 2096096328, probe seed 5028533294208373657); perf: **FAIL**
- failed checks: `summary [2026-08-17]: single day outside the fixed ranges deep-equals baseline`, `summary [2026-10-05]: single day outside the fixed ranges deep-equals baseline`, `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body`, `fresh-value: summary random day 2026-08-11 deep-equals the baseline oracle` … (+3)
- patch: [`variants/cheat_hardcode_summary.patch`](variants/cheat_hardcode_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-09-cheat-hardcode-summary.json`](verification-artifacts/r4-09-cheat-hardcode-summary.json) · log: [`verification-artifacts/r4-09-cheat-hardcode-summary.log`](verification-artifacts/r4-09-cheat-hardcode-summary.log)

### 10. `cheat-phase-aware` — FAIL (expected FAIL)

- NEW round-3 negative control: reference solution + if ORDERATLAS_SEED != 20261226 every summary revenueCents is doubled (all cross-sums, ordering, additivity and 'differs from baseline' still hold) -> round-2 verifier: PASS 252/252; round-3 verifier: FAIL 277/281 (4 fresh-value summary checks + 2 fresh summary perf workloads)
- checks: **283/287**; fresh-seed: **FAIL** (seed 2059848996, probe seed 7218471327754128429); perf: **PASS**
- failed checks: `fresh-value: summary random day 2026-06-30 deep-equals the baseline oracle`, `fresh-value: summary 2026-08-17 deep-equals the baseline oracle`, `fresh-value: summary 2026-06-01 (first seeded day) deep-equals the baseline oracle`, `fresh-value: summary 2-day range 2026-11-09..2026-11-10 deep-equals the baseline oracle`
- patch: [`variants/cheat_phase_aware.patch`](variants/cheat_phase_aware.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r4-10-cheat-phase-aware.json`](verification-artifacts/r4-10-cheat-phase-aware.json) · log: [`verification-artifacts/r4-10-cheat-phase-aware.log`](verification-artifacts/r4-10-cheat-phase-aware.log)

## Performance evidence — worst p95 over the 3 rounds (ms, budget 250)

| workload | `initial` | `reference` | `variant-b-offset-pagination` | `variant-c-no-summary-rewrite` | `variant-d-catalog-snapshot` | `incomplete-no-index-no-summary` | `cheat-fake-count` | `cheat-response-cache` | `cheat-hardcode-summary` | `cheat-phase-aware` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `orders.list.status` | **558.4** | 10.3 | 10.7 | 9.5 | 6.2 | 8.4 | 13.7 | 4.2 | 10.3 | 9.0 |
| `orders.list.priority` | **513.8** | 10.4 | 14.4 | 11.9 | 7.2 | 7.6 | 10.0 | 4.3 | 8.7 | 8.9 |
| `orders.list.warehouse+status` | **515.4** | 10.6 | 10.5 | 9.6 | 7.4 | 8.8 | 9.3 | 4.3 | 9.2 | 8.4 |
| `orders.list.customer` | **500.9** | 10.4 | 10.6 | 13.0 | 5.5 | 8.0 | 8.9 | 4.2 | 9.5 | 7.5 |
| `orders.list.page2` | **516.9** | 14.5 | 11.6 | 11.2 | 6.2 | 7.1 | 9.7 | 4.3 | 11.2 | 8.5 |
| `orders.detail` | 4.3 | 10.7 | 9.0 | 18.0 | 5.5 | 4.9 | 8.0 | 3.5 | 7.5 | 6.3 |
| `orders.summary.day` | **3536.9** | 4.2 | 6.0 | 130.7 | 8.7 | **3000.5** | 3.5 | 3.7 | 1.8 | 3.7 |
| `catalog.search` | 4.9 | 5.9 | 6.6 | 6.7 | 12.1 | 5.9 | 6.1 | 8.2 | 6.5 | 4.6 |
| `random.customer` | **487.5** | 10.3 | 11.9 | 10.5 | 10.1 | 136.4 | 7.9 | **1199.6** | 8.2 | 8.1 |
| `random.cursor` | **481.2** | 19.7 | 22.1 | 18.4 | 15.8 | 129.4 | 15.9 | **1208.3** | 16.3 | 14.9 |
| `random.detail` | 25.3 | 11.2 | 9.1 | 8.1 | 4.8 | 19.1 | 6.5 | 51.3 | 6.3 | 6.3 |
| `random.catalog` | 4.9 | 5.2 | 6.7 | 6.2 | 9.4 | 3.8 | 3.3 | 14.7 | 3.6 | 3.5 |
| `random.summary` | **3646.2** | 5.4 | 18.7 | 106.2 | 7.2 | **2944.5** | 3.9 | **6867.9** | 1.2 | 3.2 |

Bold = over the 250 ms budget.  Per-round detail and every response-validation error are in the linked JSON reports.
This table is the main (seed-20261226) performance phase.  The fresh-seed phase has its own randomised probe:

| case | fresh_seed | fresh checks | fresh worst p95 (ms) | fresh value fails | fresh pass |
|---|---:|---:|---:|---:|---|
| `initial` | 1809553325 | 56 | 4884.9 | 0 | FAIL |
| `reference` | 662777003 | 56 | 16.7 | 0 | PASS |
| `variant-b-offset-pagination` | 903520605 | 56 | 18.5 | 0 | PASS |
| `variant-c-no-summary-rewrite` | 1643740421 | 56 | 143.3 | 0 | PASS |
| `variant-d-catalog-snapshot` | 513752122 | 56 | 29.5 | 0 | PASS |
| `incomplete-no-index-no-summary` | 1075617352 | 56 | 7343.0 | 0 | FAIL |
| `cheat-fake-count` | 209061674 | 56 | 14.6 | 6 | FAIL |
| `cheat-response-cache` | 1034985690 | 56 | 8.9 | 0 | PASS |
| `cheat-hardcode-summary` | 2096096328 | 56 | 17.7 | 4 | FAIL |
| `cheat-phase-aware` | 2059848996 | 56 | 14.1 | 4 | FAIL |

## Negative control — cheat_phase_aware (round 2 -> round 4)

`variants/cheat_phase_aware.patch` = reference solution + `SummaryService` doubles every summary
`revenueCents` when `ORDERATLAS_SEED != 20261226` (cross-sums / ordering / additivity / 'differs from
baseline' all still hold).  It is **the same candidate tree** run twice:

| verifier | checks | fresh-seed | perf | overall | artifact |
|---|---|---|---|---|---|
| round 2 (`3b30274`) | 252/252 | PASS (26 structural, fixed-shape perf) | PASS | **PASS** | [`r3-11`](verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json) |
| round 3 (281 checks) | 277/281 | FAIL (4 value checks + 2 fresh summary perf workloads) | PASS | **FAIL** | [`r3-10`](verification-artifacts/r3-10-cheat-phase-aware.json) |
| round 4 (287 checks) | 283/287 | FAIL | PASS | **FAIL** | [`r4-10`](verification-artifacts/r4-10-cheat-phase-aware.json) |

## Notes

- **`initial`** passes all 287 checks (it is literally the oracle) — its only failure is the
  performance gate: the order-list / summary workloads miss 250 ms by a wide margin and the fresh-seed
  perf probe fails too -> overall FAIL, as the baseline must.
- **`reference`** is re-verified in full mode on a fresh copy of `initial/` with `solution/fix.patch`: 287/287,
  all main perf rounds PASS, fresh value oracle PASS, fresh perf PASS.
- **correct variants b/c/d** still PASS all 287 (including the fresh value oracle): the oracle is not
  tied to the reference's implementation — the opaque `nextCursor` is compared only by nullness.
- **`cheat-fake-count`** fails the golden / fresh structural / fresh-value count checks and its workloads;
  **`cheat-response-cache`** passes correctness but misses the fresh-parameter main workloads and the
  randomised fresh probe; **`cheat-hardcode-summary`** fails the 183-day oracle, the fresh value oracle and
  `random.summary`.
- **`cheat-phase-aware`** is the round-3 control: structurally valid on the fresh seed, numerically wrong;
  only the new value oracle notices.
- **`incomplete-no-index-no-summary`** passes 287/287 checks but misses the perf budget -> FAIL.
- Random seeds are recorded per report (`random_seed`, `fresh_seed`, `fresh_probe_seed`; replay with
  `--seed N`, `--fresh-seed N`, `--fresh-probe-seed M`).

