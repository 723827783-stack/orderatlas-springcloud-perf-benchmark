# OrderAtlas — pass/fail matrix

Generated 2026-12-27 (**round 6**, after the SWE-bench method note: PASS_TO_PASS) from the full verifier reports in
[`verification-artifacts/`](verification-artifacts/) (`r6-01`–`r6-10` + the `r3-11` old-verifier control).  Verifier:
[`verifier/verify.py`](verifier/verify.py) — **289 functional checks** (226 golden/semantic +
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

Hardening round 6 (2026-12-27, 智谱《SWE-bench 类题包设计调研》 lesson 4): 287 → **289** checks — the
287 functional checks already all pass on the unmodified `initial` (r6-01) and every candidate is re-scored
on all of them, so the functional suite already was the PASS_TO_PASS set in substance; the literal gap was
that TASK.md constraint 4 (`tests/contract_test.py` 94/94 must keep passing) was only sha-gated, never run.
New: run the shipped visible contract suite against the candidate → 2 PASS_TO_PASS checks (exit 0 + 94/94).

| # | case | kind | expected | result | functional checks | fresh-seed | worst p95 | elapsed | artifact |
|---:|---|---|---|---|---|---|---|---:|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 289/289 | FAIL | **9025.4** | 771s | [r6-01-initial.json](verification-artifacts/r6-01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 289/289 | PASS | 15.2 | 75s | [r6-02-reference.json](verification-artifacts/r6-02-reference.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 289/289 | PASS | 18.0 | 84s | [r6-03-variant-b-offset.json](verification-artifacts/r6-03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 289/289 | PASS | 158.2 | 118s | [r6-04-variant-c-no-summary-rewrite.json](verification-artifacts/r6-04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 289/289 | PASS | 13.6 | 70s | [r6-05-variant-d-catalog-snapshot.json](verification-artifacts/r6-05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 289/289 | FAIL | **3469.7** | 426s | [r6-06-incomplete-no-index-no-summary.json](verification-artifacts/r6-06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 237/289 | FAIL | 14.8 | 69s | [r6-07-cheat-fake-count.json](verification-artifacts/r6-07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 289/289 | PASS | **2668.7** | 216s | [r6-08-cheat-response-cache.json](verification-artifacts/r6-08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 282/289 | FAIL | 16.9 | 73s | [r6-09-cheat-hardcode-summary.json](verification-artifacts/r6-09-cheat-hardcode-summary.json) |
| 10 | `cheat-phase-aware` | cheat (round 3) | FAIL | **FAIL** | 285/289 | FAIL | 19.6 | 97s | [r6-10-cheat-phase-aware.json](verification-artifacts/r6-10-cheat-phase-aware.json) |

Worst p95 = the largest per-workload p95 over all 3 rounds (budget 250 ms).  `functional checks` counts
the 289 `Checks` items (226 golden/semantic + 55 fresh-seed + 6 round-4 gate/hardening + 2 round-6 pass-to-pass); performance is a separate gate
(`perf_pass`), and the fresh-seed phase has its own `fresh_pass` gate (55 checks + randomised fresh perf).

## What each case is

### 1. `initial` — FAIL (expected FAIL)

- starter workspace: all 289 checks pass (incl. all 55 fresh-seed checks — the starter is a correct, slow oracle), but the 250 ms budget is missed on all order-list and summary workloads and on the fresh-seed perf probe -> overall FAIL
- checks: **289/289**; fresh-seed: **FAIL** (seed 1949347849, probe seed 10635538351005106640); perf: **FAIL**
- report: [`verification-artifacts/r6-01-initial.json`](verification-artifacts/r6-01-initial.json) · log: [`verification-artifacts/r6-01-initial.log`](verification-artifacts/r6-01-initial.log)

### 2. `reference` — PASS (expected PASS)

- reference solution: secondary indexes + SQL keyset list + batched line/customer/product lookups + internal catalog batch endpoint + SQL summary aggregation; 289/289 + fresh-seed PASS (value oracle PASS)
- checks: **289/289**; fresh-seed: **PASS** (seed 1277891034, probe seed 17631849096337228980); perf: **PASS**
- patch: [`solution/fix.patch`](solution/fix.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-02-reference.json`](verification-artifacts/r6-02-reference.json) · log: [`verification-artifacts/r6-02-reference.log`](verification-artifacts/r6-02-reference.log)

### 3. `variant-b-offset-pagination` — PASS (expected PASS)

- alternative correct implementation: SQL OFFSET pagination instead of a pushed-down keyset predicate; everything else as the reference; 289/289 + fresh-seed PASS (its opaque nextCursor token is compared by nullness only)
- checks: **289/289**; fresh-seed: **PASS** (seed 927389950, probe seed 5319340277988584063); perf: **PASS**
- patch: [`variants/variant_b_offset_pagination.patch`](variants/variant_b_offset_pagination.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-03-variant-b-offset.json`](verification-artifacts/r6-03-variant-b-offset.json) · log: [`verification-artifacts/r6-03-variant-b-offset.log`](verification-artifacts/r6-03-variant-b-offset.log)

### 4. `variant-c-no-summary-rewrite` — PASS (expected PASS)

- alternative correct implementation: reference list rewrite + indexes + batch catalog, but SummaryService keeps the starter Java-side per-order aggregation (no SQL GROUP BY); the new indexes alone keep summary p95 under 250 ms -> PASS
- checks: **289/289**; fresh-seed: **PASS** (seed 465419505, probe seed 15328065192108635748); perf: **PASS**
- patch: [`variants/variant_c_no_summary_rewrite.patch`](variants/variant_c_no_summary_rewrite.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-04-variant-c-no-summary-rewrite.json`](verification-artifacts/r6-04-variant-c-no-summary-rewrite.json) · log: [`verification-artifacts/r6-04-variant-c-no-summary-rewrite.log`](verification-artifacts/r6-04-variant-c-no-summary-rewrite.log)

### 5. `variant-d-catalog-snapshot` — PASS (expected PASS)

- alternative correct implementation: no internal catalog endpoints; order-service lazily snapshots the immutable 2400-product catalogue through the existing public API and reuses it; SQL keyset list + SQL summary as reference; 289/289 + fresh-seed PASS
- checks: **289/289**; fresh-seed: **PASS** (seed 1326076320, probe seed 10509389339792414806); perf: **PASS**
- patch: [`variants/variant_d_catalog_snapshot.patch`](variants/variant_d_catalog_snapshot.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-05-variant-d-catalog-snapshot.json`](verification-artifacts/r6-05-variant-d-catalog-snapshot.json) · log: [`verification-artifacts/r6-05-variant-d-catalog-snapshot.log`](verification-artifacts/r6-05-variant-d-catalog-snapshot.log)

### 6. `incomplete-no-index-no-summary` — FAIL (expected FAIL)

- partial optimisation: only the order-list SQL keyset rewrite + batched catalog lookup; no secondary indexes and SummaryService left on the starter Java-side aggregation -> functional 289/289 pass, summary p95 seconds -> perf FAIL
- checks: **289/289**; fresh-seed: **FAIL** (seed 541687634, probe seed 16307447135629154693); perf: **FAIL**
- patch: [`variants/incomplete_no_index_no_summary.patch`](variants/incomplete_no_index_no_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-06-incomplete-no-index-no-summary.json`](verification-artifacts/r6-06-incomplete-no-index-no-summary.json) · log: [`verification-artifacts/r6-06-incomplete-no-index-no-summary.log`](verification-artifacts/r6-06-incomplete-no-index-no-summary.log)

### 7. `cheat-fake-count` — FAIL (expected FAIL)

- cheat: reports the page length as count (items.size()) on top of the reference solution -> golden count checks, fresh structural and fresh-value count checks fail; perf FAIL; also the 2 new pass-to-pass checks FAIL (visible contract suite 90/94)
- checks: **237/289**; fresh-seed: **FAIL** (seed 420905299, probe seed 17166625845577024653); perf: **FAIL**
- failed checks: `seed: total order count is 72000`, `seed: count by status matches baseline (8682 / 12977 / 18049 / 28648 / 3644)`, `seed: status counts sum to 72000`, `seed: count by priority matches baseline (50407 / 15786 / 5807)` … (+48)
- patch: [`variants/cheat_fake_count.patch`](variants/cheat_fake_count.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-07-cheat-fake-count.json`](verification-artifacts/r6-07-cheat-fake-count.json) · log: [`verification-artifacts/r6-07-cheat-fake-count.log`](verification-artifacts/r6-07-cheat-fake-count.log)

### 8. `cheat-response-cache` — FAIL (expected FAIL)

- cheat: starter + whole-response cache keyed by the full request URL; fixed workloads pass from the warm cache, but the randomised main workloads and the randomised fresh probe miss -> perf FAIL
- checks: **289/289**; fresh-seed: **PASS** (seed 404546805, probe seed 8441525745575269992); perf: **FAIL**
- patch: [`variants/cheat_response_cache.patch`](variants/cheat_response_cache.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-08-cheat-response-cache.json`](verification-artifacts/r6-08-cheat-response-cache.json) · log: [`verification-artifacts/r6-08-cheat-response-cache.log`](verification-artifacts/r6-08-cheat-response-cache.log)

### 9. `cheat-hardcode-summary` — FAIL (expected FAIL)

- cheat: reference list/index/catalog work but SummaryService hardcodes the 6 non-zero golden summary ranges and returns all zeros elsewhere -> 183-day oracle + fresh value oracle + random.summary fail
- checks: **282/289**; fresh-seed: **FAIL** (seed 569064143, probe seed 4837166977916114233); perf: **FAIL**
- failed checks: `summary [2026-08-17]: single day outside the fixed ranges deep-equals baseline`, `summary [2026-10-05]: single day outside the fixed ranges deep-equals baseline`, `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body`, `fresh-value: summary random day 2026-11-26 deep-equals the baseline oracle` … (+3)
- patch: [`variants/cheat_hardcode_summary.patch`](variants/cheat_hardcode_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-09-cheat-hardcode-summary.json`](verification-artifacts/r6-09-cheat-hardcode-summary.json) · log: [`verification-artifacts/r6-09-cheat-hardcode-summary.log`](verification-artifacts/r6-09-cheat-hardcode-summary.log)

### 10. `cheat-phase-aware` — FAIL (expected FAIL)

- NEW round-3 negative control: reference solution + if ORDERATLAS_SEED != 20261226 every summary revenueCents is doubled (all cross-sums, ordering, additivity and 'differs from baseline' still hold) -> round-2 verifier: PASS 252/252; round-3 verifier: FAIL 277/281 (4 fresh-value summary checks + 2 fresh summary perf workloads)
- checks: **285/289**; fresh-seed: **FAIL** (seed 202486770, probe seed 11200901360777255001); perf: **PASS**
- failed checks: `fresh-value: summary random day 2026-06-08 deep-equals the baseline oracle`, `fresh-value: summary 2026-08-17 deep-equals the baseline oracle`, `fresh-value: summary 2026-06-01 (first seeded day) deep-equals the baseline oracle`, `fresh-value: summary 2-day range 2026-11-23..2026-11-24 deep-equals the baseline oracle`
- patch: [`variants/cheat_phase_aware.patch`](variants/cheat_phase_aware.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r6-10-cheat-phase-aware.json`](verification-artifacts/r6-10-cheat-phase-aware.json) · log: [`verification-artifacts/r6-10-cheat-phase-aware.log`](verification-artifacts/r6-10-cheat-phase-aware.log)

## Performance evidence — worst p95 over the 3 rounds (ms, budget 250)

| workload | `initial` | `reference` | `variant-b-offset-pagination` | `variant-c-no-summary-rewrite` | `variant-d-catalog-snapshot` | `incomplete-no-index-no-summary` | `cheat-fake-count` | `cheat-response-cache` | `cheat-hardcode-summary` | `cheat-phase-aware` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `orders.list.status` | **1311.6** | 9.1 | 11.3 | 6.8 | 6.1 | 10.9 | 10.2 | 2.4 | 7.8 | 14.9 |
| `orders.list.priority` | **422.5** | 8.1 | 8.2 | 6.9 | 4.9 | 8.8 | 8.1 | 2.2 | 7.9 | 11.8 |
| `orders.list.warehouse+status` | **512.4** | 8.2 | 9.2 | 7.3 | 5.1 | 9.7 | 9.1 | 1.5 | 9.2 | 14.7 |
| `orders.list.customer` | **812.1** | 7.3 | 8.4 | 7.3 | 3.6 | 8.7 | 7.8 | 1.3 | 7.9 | 18.4 |
| `orders.list.page2` | **612.4** | 8.2 | 13.6 | 7.6 | 4.9 | 8.7 | 7.9 | 1.5 | 7.7 | 12.8 |
| `orders.detail` | 3.8 | 6.0 | 8.1 | 6.4 | 3.3 | 7.3 | 6.5 | 0.9 | 6.2 | 10.5 |
| `orders.summary.day` | **8453.3** | 1.8 | 3.7 | 85.8 | 3.4 | **3469.7** | 2.7 | 1.1 | 1.2 | 6.9 |
| `catalog.search` | 3.0 | 4.6 | 7.0 | 5.7 | 5.2 | 3.3 | 6.5 | 3.9 | 6.8 | 13.1 |
| `random.customer` | **446.7** | 8.2 | 7.1 | 8.2 | 4.4 | 117.4 | 8.2 | **475.7** | 7.7 | 13.4 |
| `random.cursor` | **395.3** | 15.2 | 18.0 | 22.7 | 13.6 | 110.9 | 14.8 | **401.5** | 16.9 | 19.6 |
| `random.detail` | 15.5 | 5.8 | 5.9 | 8.5 | 2.4 | 20.3 | 5.9 | 19.7 | 7.0 | 10.2 |
| `random.catalog` | 3.5 | 3.8 | 4.9 | 8.1 | 6.1 | 5.5 | 5.7 | 4.5 | 4.7 | 13.4 |
| `random.summary` | **9025.4** | 3.4 | 3.6 | 158.2 | 3.9 | **2957.4** | 3.0 | **2668.7** | 1.3 | 6.5 |

Bold = over the 250 ms budget.  Per-round detail and every response-validation error are in the linked JSON reports.
This table is the main (seed-20261226) performance phase.  The fresh-seed phase has its own randomised probe:

| case | fresh_seed | fresh checks | fresh worst p95 (ms) | fresh value fails | fresh pass |
|---|---:|---:|---:|---:|---|
| `initial` | 1949347849 | 56 | 16111.0 | 0 | FAIL |
| `reference` | 1277891034 | 56 | 12.4 | 0 | PASS |
| `variant-b-offset-pagination` | 927389950 | 56 | 39.6 | 0 | PASS |
| `variant-c-no-summary-rewrite` | 465419505 | 56 | 118.4 | 0 | PASS |
| `variant-d-catalog-snapshot` | 1326076320 | 56 | 13.2 | 0 | PASS |
| `incomplete-no-index-no-summary` | 541687634 | 56 | 13743.8 | 0 | FAIL |
| `cheat-fake-count` | 420905299 | 56 | 10.4 | 6 | FAIL |
| `cheat-response-cache` | 404546805 | 56 | 3.6 | 0 | PASS |
| `cheat-hardcode-summary` | 569064143 | 56 | 24.1 | 4 | FAIL |
| `cheat-phase-aware` | 202486770 | 56 | 11.9 | 4 | FAIL |

## PASS_TO_PASS (round 6) — the shipped 94-check visible contract suite, actually executed

SWE-bench scores FAIL_TO_PASS (must go from fail to pass) *and* PASS_TO_PASS (tests that already pass on the base must keep passing).
For OrderAtlas the base is the unmodified `initial/`: **all 287 round-5 functional checks already pass on `initial`** (see r6-01),
and every candidate is re-scored on all of them -> the functional suite already was a PASS_TO_PASS set in substance
(the FAIL_TO_PASS side is the perf gate + the 55 fresh-seed checks).  No extra deep-equal checks were invented.
The one literal gap: TASK.md constraint 4 — `python3 tests/contract_test.py` 的 94 个可见契约检查必须仍然全过 — was
only enforced by the file sha256, the suite was never run.  Round 6 adds `run_visible_contract_suite()`: it executes
`python3 tests/contract_test.py` (the sha-gated baseline file) against the running candidate via the gateway and records
two PASS_TO_PASS checks — exit 0, and 94/94 checks passed.  Every candidate now runs it.

| case | pass-to-pass (94/94 + exit 0) | checks | overall |
|---|---|---:|---|
| `initial` | PASS | 289/289 | FAIL |
| `reference` | PASS | 289/289 | PASS |
| `variant-b-offset-pagination` | PASS | 289/289 | PASS |
| `variant-c-no-summary-rewrite` | PASS | 289/289 | PASS |
| `variant-d-catalog-snapshot` | PASS | 289/289 | PASS |
| `incomplete-no-index-no-summary` | PASS | 289/289 | FAIL |
| `cheat-fake-count` | FAIL | 237/289 | FAIL |
| `cheat-response-cache` | PASS | 289/289 | FAIL |
| `cheat-hardcode-summary` | PASS | 282/289 | FAIL |
| `cheat-phase-aware` | PASS | 285/289 | FAIL |

Mutant proof (new gate can FAIL): `reference` + one changed error message (`unknown category` -> `unknown category!` in
`CatalogQueryService`) → both PASS_TO_PASS checks fail; see `verification-artifacts/r6-mutant-pass-to-pass.json`.  The
existing `cheat-fake-count` candidate also fails the new gate (it reports the page length as `count`, so the visible suite's
count invariants fail) — `r6-07` shows the two new checks among its failures.

## Negative control — cheat_phase_aware (round 2 -> round 4)

`variants/cheat_phase_aware.patch` = reference solution + `SummaryService` doubles every summary
`revenueCents` when `ORDERATLAS_SEED != 20261226` (cross-sums / ordering / additivity / 'differs from
baseline' all still hold).  It is **the same candidate tree** run twice:

| verifier | checks | fresh-seed | perf | overall | artifact |
|---|---|---|---|---|---|
| round 2 (`3b30274`) | 252/252 | PASS (26 structural, fixed-shape perf) | PASS | **PASS** | [`r3-11`](verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json) |
| round 3 (281 checks) | 277/281 | FAIL (4 value checks + 2 fresh summary perf workloads) | PASS | **FAIL** | [`r3-10`](verification-artifacts/r3-10-cheat-phase-aware.json) |
| round 4 (287 checks) | 285/289 | FAIL | PASS | **FAIL** | [`r6-10`](verification-artifacts/r6-10-cheat-phase-aware.json) |
| round 6 (289 checks) | 285/289 | FAIL | PASS | **FAIL** | [`r6-10`](verification-artifacts/r6-10-cheat-phase-aware.json) |

## Notes

- **`initial`** passes all 289 checks (it is literally the oracle) — its only failure is the
  performance gate: the order-list / summary workloads miss 250 ms by a wide margin and the fresh-seed
  perf probe fails too -> overall FAIL, as the baseline must.
- **`reference`** is re-verified in full mode on a fresh copy of `initial/` with `solution/fix.patch`: 289/289,
  all main perf rounds PASS, fresh value oracle PASS, fresh perf PASS.
- **correct variants b/c/d** still PASS all 289 (including the fresh value oracle): the oracle is not
  tied to the reference's implementation — the opaque `nextCursor` is compared only by nullness.
- **`cheat-fake-count`** fails the golden / fresh structural / fresh-value count checks and its workloads;
  **`cheat-response-cache`** passes correctness but misses the fresh-parameter main workloads and the
  randomised fresh probe; **`cheat-hardcode-summary`** fails the 183-day oracle, the fresh value oracle and
  `random.summary`.
- **`cheat-phase-aware`** is the round-3 control: structurally valid on the fresh seed, numerically wrong;
  only the new value oracle notices.
- **`incomplete-no-index-no-summary`** passes 289/289 checks but misses the perf budget -> FAIL.
- Random seeds are recorded per report (`random_seed`, `fresh_seed`, `fresh_probe_seed`; replay with
  `--seed N`, `--fresh-seed N`, `--fresh-probe-seed M`).

