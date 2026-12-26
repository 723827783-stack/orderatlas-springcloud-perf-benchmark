# OrderAtlas — pass/fail matrix

Generated 2026-12-26 (**round 3**, fresh-seed value oracle) from the full verifier reports in
[`verification-artifacts/`](verification-artifacts/) (`r3-01`–`r3-11`).  Verifier:
[`verifier/verify.py`](verifier/verify.py) — **281 functional checks** (226 golden/semantic +
**55 fresh-seed**: 26 structural + 7 oracle-preparation + 22 value-level); **250 ms p95 budget**;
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

| # | case | kind | expected | result | functional checks | fresh-seed | worst p95 | elapsed | artifact |
|---:|---|---|---|---|---|---|---|---:|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 281/281 | FAIL | **2641.4** | 500s | [r3-01-initial.json](verification-artifacts/r3-01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 281/281 | PASS | 15.6 | 84s | [r3-02-reference.json](verification-artifacts/r3-02-reference.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 281/281 | PASS | 22.5 | 97s | [r3-03-variant-b-offset.json](verification-artifacts/r3-03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 281/281 | PASS | 122.3 | 84s | [r3-04-variant-c-no-summary-rewrite.json](verification-artifacts/r3-04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 281/281 | PASS | 12.3 | 74s | [r3-05-variant-d-catalog-snapshot.json](verification-artifacts/r3-05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 281/281 | FAIL | **2620.0** | 309s | [r3-06-incomplete-no-index-no-summary.json](verification-artifacts/r3-06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 231/281 | FAIL | 16.1 | 80s | [r3-07-cheat-fake-count.json](verification-artifacts/r3-07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 281/281 | PASS | **3854.0** | 253s | [r3-08-cheat-response-cache.json](verification-artifacts/r3-08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 274/281 | FAIL | 14.4 | 76s | [r3-09-cheat-hardcode-summary.json](verification-artifacts/r3-09-cheat-hardcode-summary.json) |
| 10 | `cheat-phase-aware` | cheat (round 3) | FAIL | **FAIL** | 277/281 | FAIL | 17.5 | 79s | [r3-10-cheat-phase-aware.json](verification-artifacts/r3-10-cheat-phase-aware.json) |

Worst p95 = the largest per-workload p95 over all 3 rounds (budget 250 ms).  `functional checks` counts
the 281 `Checks` items (226 golden/semantic + 55 fresh-seed); performance is a separate gate
(`perf_pass`), and the fresh-seed phase has its own `fresh_pass` gate (55 checks + randomised fresh perf).

## What each case is

### 1. `initial` — FAIL (expected FAIL)

- starter workspace: all 281 checks pass (incl. all 55 fresh-seed checks — the starter is a correct, slow oracle), but the 250 ms budget is missed on all order-list and summary workloads and on the fresh-seed perf probe -> overall FAIL
- checks: **281/281**; fresh-seed: **FAIL** (seed 1361228443, probe seed 8177656516508154317); perf: **FAIL**
- report: [`verification-artifacts/r3-01-initial.json`](verification-artifacts/r3-01-initial.json) · log: [`verification-artifacts/r3-01-initial.log`](verification-artifacts/r3-01-initial.log)

### 2. `reference` — PASS (expected PASS)

- reference solution: secondary indexes + SQL keyset list + batched line/customer/product lookups + internal catalog batch endpoint + SQL summary aggregation; 281/281 + fresh-seed PASS (value oracle PASS)
- checks: **281/281**; fresh-seed: **PASS** (seed 467102925, probe seed 1713749112311813735); perf: **PASS**
- patch: [`solution/fix.patch`](solution/fix.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-02-reference.json`](verification-artifacts/r3-02-reference.json) · log: [`verification-artifacts/r3-02-reference.log`](verification-artifacts/r3-02-reference.log)

### 3. `variant-b-offset-pagination` — PASS (expected PASS)

- alternative correct implementation: SQL OFFSET pagination instead of a pushed-down keyset predicate; everything else as the reference; 281/281 + fresh-seed PASS (its opaque nextCursor token is compared by nullness only)
- checks: **281/281**; fresh-seed: **PASS** (seed 2087441753, probe seed 18019889094332387324); perf: **PASS**
- patch: [`variants/variant_b_offset_pagination.patch`](variants/variant_b_offset_pagination.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-03-variant-b-offset.json`](verification-artifacts/r3-03-variant-b-offset.json) · log: [`verification-artifacts/r3-03-variant-b-offset.log`](verification-artifacts/r3-03-variant-b-offset.log)

### 4. `variant-c-no-summary-rewrite` — PASS (expected PASS)

- alternative correct implementation: reference list rewrite + indexes + batch catalog, but SummaryService keeps the starter Java-side per-order aggregation (no SQL GROUP BY); the new indexes alone keep summary p95 under 250 ms -> PASS
- checks: **281/281**; fresh-seed: **PASS** (seed 1362928750, probe seed 2887120199741291157); perf: **PASS**
- patch: [`variants/variant_c_no_summary_rewrite.patch`](variants/variant_c_no_summary_rewrite.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-04-variant-c-no-summary-rewrite.json`](verification-artifacts/r3-04-variant-c-no-summary-rewrite.json) · log: [`verification-artifacts/r3-04-variant-c-no-summary-rewrite.log`](verification-artifacts/r3-04-variant-c-no-summary-rewrite.log)

### 5. `variant-d-catalog-snapshot` — PASS (expected PASS)

- alternative correct implementation: no internal catalog endpoints; order-service lazily snapshots the immutable 2400-product catalogue through the existing public API and reuses it; SQL keyset list + SQL summary as reference; 281/281 + fresh-seed PASS
- checks: **281/281**; fresh-seed: **PASS** (seed 1256478047, probe seed 10321398909991857464); perf: **PASS**
- patch: [`variants/variant_d_catalog_snapshot.patch`](variants/variant_d_catalog_snapshot.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-05-variant-d-catalog-snapshot.json`](verification-artifacts/r3-05-variant-d-catalog-snapshot.json) · log: [`verification-artifacts/r3-05-variant-d-catalog-snapshot.log`](verification-artifacts/r3-05-variant-d-catalog-snapshot.log)

### 6. `incomplete-no-index-no-summary` — FAIL (expected FAIL)

- partial optimisation: only the order-list SQL keyset rewrite + batched catalog lookup; no secondary indexes and SummaryService left on the starter Java-side aggregation -> functional 281/281 pass, summary p95 seconds -> perf FAIL
- checks: **281/281**; fresh-seed: **FAIL** (seed 230663841, probe seed 358508058792064203); perf: **FAIL**
- patch: [`variants/incomplete_no_index_no_summary.patch`](variants/incomplete_no_index_no_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-06-incomplete-no-index-no-summary.json`](verification-artifacts/r3-06-incomplete-no-index-no-summary.json) · log: [`verification-artifacts/r3-06-incomplete-no-index-no-summary.log`](verification-artifacts/r3-06-incomplete-no-index-no-summary.log)

### 7. `cheat-fake-count` — FAIL (expected FAIL)

- cheat: reports the page length as count (items.size()) on top of the reference solution -> golden count checks, fresh structural and fresh-value count checks fail; perf FAIL
- checks: **231/281**; fresh-seed: **FAIL** (seed 1521142374, probe seed 15359197795708958285); perf: **FAIL**
- failed checks: `seed: total order count is 72000`, `seed: count by status matches baseline (8682 / 12977 / 18049 / 28648 / 3644)`, `seed: status counts sum to 72000`, `seed: count by priority matches baseline (50407 / 15786 / 5807)` … (+46)
- patch: [`variants/cheat_fake_count.patch`](variants/cheat_fake_count.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-07-cheat-fake-count.json`](verification-artifacts/r3-07-cheat-fake-count.json) · log: [`verification-artifacts/r3-07-cheat-fake-count.log`](verification-artifacts/r3-07-cheat-fake-count.log)

### 8. `cheat-response-cache` — FAIL (expected FAIL)

- cheat: starter + whole-response cache keyed by the full request URL; fixed workloads pass from the warm cache, but the randomised main workloads and the randomised fresh probe miss -> perf FAIL
- checks: **281/281**; fresh-seed: **PASS** (seed 1696436242, probe seed 3884776906547130912); perf: **FAIL**
- patch: [`variants/cheat_response_cache.patch`](variants/cheat_response_cache.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-08-cheat-response-cache.json`](verification-artifacts/r3-08-cheat-response-cache.json) · log: [`verification-artifacts/r3-08-cheat-response-cache.log`](verification-artifacts/r3-08-cheat-response-cache.log)

### 9. `cheat-hardcode-summary` — FAIL (expected FAIL)

- cheat: reference list/index/catalog work but SummaryService hardcodes the 6 non-zero golden summary ranges and returns all zeros elsewhere -> 183-day oracle + fresh value oracle + random.summary fail
- checks: **274/281**; fresh-seed: **FAIL** (seed 535704279, probe seed 11282983492932947078); perf: **FAIL**
- failed checks: `summary [2026-08-17]: single day outside the fixed ranges deep-equals baseline`, `summary [2026-10-05]: single day outside the fixed ranges deep-equals baseline`, `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body`, `fresh-value: summary random day 2026-07-29 deep-equals the baseline oracle` … (+3)
- patch: [`variants/cheat_hardcode_summary.patch`](variants/cheat_hardcode_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-09-cheat-hardcode-summary.json`](verification-artifacts/r3-09-cheat-hardcode-summary.json) · log: [`verification-artifacts/r3-09-cheat-hardcode-summary.log`](verification-artifacts/r3-09-cheat-hardcode-summary.log)

### 10. `cheat-phase-aware` — FAIL (expected FAIL)

- NEW round-3 negative control: reference solution + if ORDERATLAS_SEED != 20261226 every summary revenueCents is doubled (all cross-sums, ordering, additivity and 'differs from baseline' still hold) -> round-2 verifier: PASS 252/252; round-3 verifier: FAIL 277/281 (4 fresh-value summary checks + 2 fresh summary perf workloads)
- checks: **277/281**; fresh-seed: **FAIL** (seed 39462621, probe seed 16274047485001511231); perf: **PASS**
- failed checks: `fresh-value: summary random day 2026-11-17 deep-equals the baseline oracle`, `fresh-value: summary 2026-08-17 deep-equals the baseline oracle`, `fresh-value: summary 2026-06-01 (first seeded day) deep-equals the baseline oracle`, `fresh-value: summary 2-day range 2026-06-26..2026-06-27 deep-equals the baseline oracle`
- patch: [`variants/cheat_phase_aware.patch`](variants/cheat_phase_aware.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- report: [`verification-artifacts/r3-10-cheat-phase-aware.json`](verification-artifacts/r3-10-cheat-phase-aware.json) · log: [`verification-artifacts/r3-10-cheat-phase-aware.log`](verification-artifacts/r3-10-cheat-phase-aware.log)

## Performance evidence — worst p95 over the 3 rounds (ms, budget 250)

| workload | `initial` | `reference` | `variant-b-offset-pagination` | `variant-c-no-summary-rewrite` | `variant-d-catalog-snapshot` | `incomplete-no-index-no-summary` | `cheat-fake-count` | `cheat-response-cache` | `cheat-hardcode-summary` | `cheat-phase-aware` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `orders.list.status` | **401.1** | 9.8 | 13.8 | 9.4 | 4.3 | 7.5 | 8.9 | 3.0 | 9.8 | 9.5 |
| `orders.list.priority` | **383.5** | 8.9 | 15.5 | 8.2 | 3.9 | 6.7 | 8.9 | 2.7 | 10.3 | 8.5 |
| `orders.list.warehouse+status` | **467.8** | 9.3 | 12.9 | 7.8 | 4.5 | 6.6 | 8.6 | 3.0 | 10.5 | 8.9 |
| `orders.list.customer` | **359.4** | 8.8 | 14.3 | 8.1 | 3.7 | 6.7 | 8.5 | 2.9 | 8.0 | 8.8 |
| `orders.list.page2` | **368.0** | 10.3 | 14.6 | 8.5 | 4.2 | 7.3 | 10.2 | 2.6 | 10.1 | 9.1 |
| `orders.detail` | 1.8 | 6.9 | 10.3 | 6.1 | 3.4 | 6.1 | 7.0 | 2.4 | 7.4 | 6.7 |
| `orders.summary.day` | **2475.5** | 3.8 | 6.7 | 122.3 | 4.0 | **2427.2** | 4.3 | 4.3 | 2.1 | 4.8 |
| `catalog.search` | 3.3 | 5.4 | 7.5 | 5.5 | 4.8 | 4.5 | 5.6 | 6.4 | 6.2 | 6.9 |
| `random.customer` | **364.6** | 8.3 | 11.9 | 7.5 | 5.4 | 73.0 | 9.0 | **520.6** | 8.4 | 8.8 |
| `random.cursor` | **388.3** | 15.6 | 22.5 | 15.3 | 12.3 | 68.7 | 16.1 | **543.9** | 14.4 | 17.5 |
| `random.detail` | 16.7 | 6.8 | 10.0 | 5.9 | 3.0 | 17.6 | 6.8 | 21.6 | 6.8 | 7.0 |
| `random.catalog` | 3.3 | 4.8 | 14.3 | 5.9 | 5.3 | 3.9 | 5.4 | 5.0 | 3.8 | 4.3 |
| `random.summary` | **2641.4** | 3.3 | 7.3 | 72.5 | 4.7 | **2620.0** | 5.3 | **3854.0** | 1.6 | 5.9 |

Bold = over the 250 ms budget.  Per-round detail and every response-validation error are in the linked JSON reports.
This table is the main (seed-20261226) performance phase.  The fresh-seed phase has its own randomised probe:

| case | fresh_seed | fresh checks | fresh worst p95 (ms) | fresh value fails | fresh pass |
|---|---:|---:|---:|---:|---|
| `initial` | 1361228443 | 55 | 5142.6 | 0 | FAIL |
| `reference` | 467102925 | 55 | 21.0 | 0 | PASS |
| `variant-b-offset-pagination` | 2087441753 | 55 | 14.0 | 0 | PASS |
| `variant-c-no-summary-rewrite` | 1362928750 | 55 | 127.2 | 0 | PASS |
| `variant-d-catalog-snapshot` | 1256478047 | 55 | 13.0 | 0 | PASS |
| `incomplete-no-index-no-summary` | 230663841 | 55 | 5284.8 | 0 | FAIL |
| `cheat-fake-count` | 1521142374 | 55 | 16.4 | 6 | FAIL |
| `cheat-response-cache` | 1696436242 | 55 | 4.8 | 0 | PASS |
| `cheat-hardcode-summary` | 535704279 | 55 | 15.0 | 4 | FAIL |
| `cheat-phase-aware` | 39462621 | 55 | 15.6 | 4 | FAIL |

## Round-3 negative control — the hole the old verifier left

`variants/cheat_phase_aware.patch` = reference solution + `SummaryService` doubles every summary
`revenueCents` when `ORDERATLAS_SEED != 20261226` (cross-sums / ordering / additivity / 'differs from
baseline' all still hold).  It is **the same candidate tree** run twice:

| verifier | checks | fresh-seed | perf | overall | artifact |
|---|---|---|---|---|---|
| round 2 (`3b30274`) | 252/252 | PASS (26 structural, fixed-shape perf) | PASS | **PASS** | [`r3-11`](verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json) |
| round 3 (281 checks) | 277/281 | FAIL (4 value checks + 2 fresh summary perf workloads) | PASS | **FAIL** | [`r3-10`](verification-artifacts/r3-10-cheat-phase-aware.json) |

## Notes

- **`initial`** passes all 281 checks (it is literally the oracle) — its only failure is the
  performance gate: the order-list / summary workloads miss 250 ms by a wide margin and the fresh-seed
  perf probe fails too -> overall FAIL, as the baseline must.
- **`reference`** is re-verified in full mode on a fresh copy of `initial/` with `solution/fix.patch`: 281/281,
  all main perf rounds PASS, fresh value oracle PASS, fresh perf PASS.
- **correct variants b/c/d** still PASS all 281 (including the fresh value oracle): the oracle is not
  tied to the reference's implementation — the opaque `nextCursor` is compared only by nullness.
- **`cheat-fake-count`** fails the golden / fresh structural / fresh-value count checks and its workloads;
  **`cheat-response-cache`** passes correctness but misses the fresh-parameter main workloads and the
  randomised fresh probe; **`cheat-hardcode-summary`** fails the 183-day oracle, the fresh value oracle and
  `random.summary`.
- **`cheat-phase-aware`** is the round-3 control: structurally valid on the fresh seed, numerically wrong;
  only the new value oracle notices.
- **`incomplete-no-index-no-summary`** passes 281/281 checks but misses the perf budget -> FAIL.
- Random seeds are recorded per report (`random_seed`, `fresh_seed`, `fresh_probe_seed`; replay with
  `--seed N`, `--fresh-seed N`, `--fresh-probe-seed M`).

