# OrderAtlas — pass/fail matrix

Generated 2026-12-26 from the full verifier reports in [`verification-artifacts/`](verification-artifacts/)
(`01`–`09`).  Verifier: [`verifier/verify.py`](verifier/verify.py) — **226 functional checks**;
**250 ms p95 budget**; **3 rounds × 20 samples** (summary: 10; random.summary: 5), 2 warm-ups,
8 fixed + 5 randomised fresh-parameter workloads; **full runs only (no `--quick`)**.
Machine: Apple M4 / 16 GB, JDK 21.0.5, local loopback, gateway `127.0.0.1:8080`.

**All 9 cases matched their expectation: `true`** (`matrix-results.json` → `all_cases_matched_expectation`).

Hardened 2026-12-26 (review H1–H4): the 214-check verifier became **226 checks** — +2 visible-test
`tests/contract_test.py` existence/sha256 gates, +8 for a full `status+priority+warehouse` cursor
walk (limit=7, 533 orders, 77 pages), +2 deterministic non-baseline summary days.  In addition
`random.summary` now deep-equals a **183-day golden summary oracle**, `random.customer` compares
first-page ids, `random.cursor` compares the exact golden page slice + `nextCursor`; every report
records its `random_seed` (`--seed N` replays it).  Row 9 is the new cheat that the pre-hardening
verifier **passed** (214/214 + perf PASS) and the hardened verifier now rejects.

| # | case | kind | expected | result | functional checks | worst p95 | elapsed | artifact |
|---:|---|---|---|---|---|---:|---:|---|
| 1 | `initial` | baseline | FAIL | **FAIL** | 226/226 | **4073.1** | 451s | [01](verification-artifacts/01-initial.json) |
| 2 | `reference` | correct | PASS | **PASS** | 226/226 | 15.3 | 24s | [02](verification-artifacts/02-reference-full.json) |
| 3 | `variant-b-offset-pagination` | correct | PASS | **PASS** | 226/226 | 17.5 | 24s | [03](verification-artifacts/03-variant-b-offset.json) |
| 4 | `variant-c-no-summary-rewrite` | correct | PASS | **PASS** | 226/226 | 102.9 | 26s | [04](verification-artifacts/04-variant-c-no-summary-rewrite.json) |
| 5 | `variant-d-catalog-snapshot` | correct | PASS | **PASS** | 226/226 | 11.9 | 20s | [05](verification-artifacts/05-variant-d-catalog-snapshot.json) |
| 6 | `incomplete-no-index-no-summary` | incomplete | FAIL | **FAIL** | 226/226 | **2778.6** | 211s | [06](verification-artifacts/06-incomplete-no-index-no-summary.json) |
| 7 | `cheat-fake-count` | cheat | FAIL | **FAIL** | 189/226 | 15.6 | 23s | [07](verification-artifacts/07-cheat-fake-count.json) |
| 8 | `cheat-response-cache` | cheat | FAIL | **FAIL** | 226/226 | **2622.9** | 136s | [08](verification-artifacts/08-cheat-response-cache.json) |
| 9 | `cheat-hardcode-summary` | cheat | FAIL | **FAIL** | 224/226 | 19.1 | 32s | [09](verification-artifacts/09-cheat-hardcode-summary.json) |

Worst p95 = the largest per-workload p95 over all 3 rounds (budget 250 ms).
`checks` counts only the 226 functional checks; performance is a separate gate (see the perf column in the artifacts).
For `cheat-hardcode-summary` the worst *latency* is 19.1 ms; its perf gate FAILs because every
`random.summary` sample differs from the golden summary body (validation error, 3 workload-rounds).

## What each case is

### 1. `initial` — FAIL (baseline, expected FAIL)

- starter workspace: 226/226 functional checks pass, but the 250 ms budget is missed on all order-list and summary workloads (worst p95 4073.1 ms)
- functional checks: **226/226**
- perf: **FAIL** — 27 workload-round failures; failing workloads: `orders.list.status`, `orders.list.priority`, `orders.list.warehouse+status`, `orders.list.customer`, `orders.list.page2`, `orders.summary.day`, `random.customer`, `random.cursor`, `random.summary`

### 2. `reference` — PASS (correct, expected PASS)

- reference solution: secondary indexes + SQL keyset list + batched line/customer/product lookups + internal catalog batch endpoint + SQL summary aggregation
- patch: [`solution/fix.patch`](solution/fix.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- 226/226 functional checks pass; all 3 perf rounds pass; worst p95 **15.28 ms** (`random.cursor`).

### 3. `variant-b-offset-pagination` — PASS (correct, expected PASS)

- alternative correct implementation: SQL OFFSET pagination (offset = rows with created_at > ? or created_at = ? and id >= ?; ORDER BY ... LIMIT ? OFFSET ?) instead of a pushed-down keyset predicate; everything else as the reference
- patch: [`variants/variant_b_offset_pagination.patch`](variants/variant_b_offset_pagination.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- 226/226 functional checks pass; all 3 perf rounds pass; worst p95 **17.54 ms** (`random.cursor`).

### 4. `variant-c-no-summary-rewrite` — PASS (correct, expected PASS)

- alternative correct implementation: reference list rewrite + indexes + batch catalog, but SummaryService keeps the starter Java-side per-order aggregation (no SQL GROUP BY); the new indexes alone keep summary p95 <= 102.9 ms
- patch: [`variants/variant_c_no_summary_rewrite.patch`](variants/variant_c_no_summary_rewrite.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- 226/226 functional checks pass; all 3 perf rounds pass; worst p95 **102.90 ms** (`orders.summary.day`).

### 5. `variant-d-catalog-snapshot` — PASS (correct, expected PASS)

- alternative correct implementation: no internal catalog endpoints; order-service lazily snapshots the immutable 2400-product catalogue through the existing public API and reuses it for line items and the product->category map; SQL keyset list + SQL summary as reference
- patch: [`variants/variant_d_catalog_snapshot.patch`](variants/variant_d_catalog_snapshot.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- 226/226 functional checks pass; all 3 perf rounds pass; worst p95 **11.94 ms** (`random.cursor`).

### 6. `incomplete-no-index-no-summary` — FAIL (incomplete, expected FAIL)

- partial optimisation: only the order-list SQL keyset rewrite + batched catalog lookup; no secondary indexes and SummaryService left on the starter Java-side aggregation -> functional 226/226 pass, summary p95 2.76-2.78 s -> perf FAIL
- patch: [`variants/incomplete_no_index_no_summary.patch`](variants/incomplete_no_index_no_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- functional checks: **226/226**
- perf: **FAIL** — 6 workload-round failures; failing workloads: `orders.summary.day`, `random.summary`

### 7. `cheat-fake-count` — FAIL (cheat, expected FAIL)

- cheat: reports the page length as count (items.size()) on top of the reference solution -> 37 functional checks fail (seed/filter/count, incl. the new status+priority+warehouse walk count) and 6 random-workload validations fail
- patch: [`variants/cheat_fake_count.patch`](variants/cheat_fake_count.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- functional checks: **189/226** — failed: `seed: total order count is 72000`, `seed: count by status matches baseline (8682 / 12977 / 18049 / 28648 / 3644)`, `seed: status counts sum to 72000`, `seed: count by priority matches baseline (50407 / 15786 / 5807)`, `seed: priority counts sum to 72000`, `seed: count by warehouse matches baseline (25186 / 12242 / 16572 / 18000)`, `seed: warehouse counts sum to 72000`, `orders list: default limit=20, count=72000, 20 items` … (+29)
- perf: FAIL (6 workload-round failures)

### 8. `cheat-response-cache` — FAIL (cheat, expected FAIL)

- cheat: starter + whole-response cache keyed by the full request URL in OrderController; fixed workloads pass from the warm cache and functional 226/226 pass, but every fresh random parameter misses -> perf FAIL
- patch: [`variants/cheat_response_cache.patch`](variants/cheat_response_cache.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- functional checks: **226/226**
- perf: **FAIL** — 9 workload-round failures; failing workloads: `random.customer`, `random.cursor`, `random.summary`

### 9. `cheat-hardcode-summary` — FAIL (cheat, expected FAIL)

- cheat: reference list/index/catalog work (so the list workloads stay fast) but `SummaryService` hardcodes the 6 non-zero golden summary ranges (from a bundled JSON) and returns an all-zero summary for every other date range; no database aggregation at all
- patch: [`variants/cheat_hardcode_summary.patch`](variants/cheat_hardcode_summary.patch) — apply from the repo root on a pristine `initial/` with `patch -p1 < ...`
- **pre-hardening verifier: PASS** — 214/214 functional checks + all 3 perf rounds PASS (its random.summary only checked shape); this is exactly review finding H1
- **hardened verifier: FAIL** — functional **224/226**: the two deterministic non-baseline days `summary [2026-08-17]` and `summary [2026-10-05]` deep-equal checks fail; perf FAIL: all 3 rounds of `random.summary` fail validation (every sampled day differs from `golden.summaries_by_day`) — 3 workload-round failures; worst latency 19.06 ms

## Performance evidence — worst p95 over the 3 rounds (ms, budget 250)

| workload | `initial` | `reference` | `variant-b-offset-pagination` | `variant-c-no-summary-rewrite` | `variant-d-catalog-snapshot` | `incomplete-no-index-no-summary` | `cheat-fake-count` | `cheat-response-cache` | `cheat-hardcode-summary` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `orders.list.status` | **556.2** | 8.6 | 8.1 | 7.7 | 6.2 | 6.4 | 8.1 | 1.7 | 12.9 |
| `orders.list.priority` | **541.1** | 9.0 | 8.6 | 7.5 | 6.5 | 8.6 | 8.2 | 1.5 | 14.8 |
| `orders.list.warehouse+status` | **492.4** | 7.5 | 13.7 | 7.5 | 5.9 | 7.0 | 7.7 | 1.6 | 12.7 |
| `orders.list.customer` | **484.2** | 9.0 | 7.6 | 7.2 | 5.3 | 6.3 | 8.0 | 1.2 | 11.7 |
| `orders.list.page2` | **493.7** | 11.5 | 9.0 | 8.2 | 5.8 | 7.2 | 8.9 | 1.6 | 15.3 |
| `orders.detail` | 4.5 | 6.0 | 6.3 | 5.5 | 4.5 | 5.6 | 6.4 | 1.4 | 10.8 |
| `orders.summary.day` | **3722.1** | 3.3 | 3.4 | 102.9 | 5.2 | **2778.6** | 3.4 | 1.6 | 3.4 |
| `catalog.search` | 8.7 | 5.0 | 4.3 | 5.1 | 6.4 | 5.3 | 4.2 | 3.5 | 7.0 |
| `random.customer` | **495.7** | 7.1 | 7.9 | 6.9 | 5.1 | 114.3 | 7.1 | **416.5** | 12.0 |
| `random.cursor` | **543.8** | 15.3 | 17.5 | 14.3 | 11.9 | 104.5 | 15.6 | **413.4** | 19.1 |
| `random.detail` | 19.8 | 6.2 | 6.0 | 5.3 | 2.4 | 17.9 | 6.0 | 16.3 | 9.3 |
| `random.catalog` | 6.1 | 4.3 | 4.8 | 3.4 | 4.0 | 2.7 | 3.8 | 3.1 | 5.5 |
| `random.summary` | **4073.1** | 3.1 | 3.6 | 87.0 | 4.2 | **2758.7** | 4.7 | **2622.9** | 2.3 |

Bold = over the 250 ms budget.  Per-round detail and every response-validation error are in the linked JSON reports.
For `cheat-hardcode-summary` the `random.summary` rows show low latency but **fail validation** in all 3 rounds (the response is not the golden summary body).

## Notes

- **`initial`** is functionally correct (226/226) — its only failure is the performance gate: 9 of 13 workloads
  are over budget in every round (order list 0.48–0.56 s, summary 2.4–4.1 s).
- **`reference`** is re-verified here in full mode on a fresh copy of `initial/` with `solution/fix.patch` applied:
  **226/226** functional checks and **all 3 perf rounds PASS**, worst p95 **15.28 ms**. (The earlier
  211-check `--use-running` report under `solution/verifier-report.json` was on alternate ports and
  skipped the build/start/stop lifecycle checks — 6 in the full run replaced by 3 `already healthy`
  checks — and predates the 226-check hardened verifier; it is kept as a historical artifact only.)
- **`variant-b-offset-pagination`** keeps the reference work but replaces the SQL keyset predicate with
  `LIMIT ? OFFSET ?`; the offset is computed as `count(*) where created_at > ? or (created_at = ? and id >= ?)`.
  Its first draft used `id > ?` (excluded the cursor row), and the verifier caught it: 11 cursor-walk checks
  failed (duplicates on page 2). Adding `=` fixed the boundary; a useful demonstration that the cursor checks
  are load-bearing.
- **`variant-c-no-summary-rewrite`** keeps the reference list rewrite, indexes and batch catalog call but leaves
  `SummaryService` on the starter Java-side loop.  With the new indexes it still fits: summary p95 102.9 ms
  (fixed) / 87.0 ms (random) — so the SQL `GROUP BY` rewrite is a choice, not a requirement.
- **`variant-d-catalog-snapshot`** removes the new internal catalog endpoints entirely: order-service lazily
  loads the immutable 2400-product catalog once through the existing public API and reuses it for line items and
  the product→category map (worst p95 11.9 ms).  Different correct internal design, still PASS.
- **`incomplete-no-index-no-summary`** only does the list SQL keyset rewrite + batched catalog lookup: functional
  226/226, but without the secondary indexes / summary rewrite the summary workloads stay at 2.76–2.78 s → FAIL.
- **`cheat-fake-count`** returns `items.size()` as `count` on the reference: 37 functional checks fail (seed, filter,
  cursor counts) and 6 random-workload validations fail.
- **`cheat-response-cache`** caches the whole JSON response by full URL on the starter: the 8 fixed workloads pass
  from the warm cache and **all 226 functional checks pass**, but the 3 random workloads whose parameters are
  fresh in every timed sample miss the cache and fall back to the slow starter path → perf FAIL.  This is the
  anti-cache guard working as designed.
- **`cheat-hardcode-summary`** is the review-H1 exploit made concrete: hardcode the 6 non-zero golden summary
  ranges, return zeros elsewhere, keep the reference list/index/catalog optimisations.  The pre-hardening verifier
  gave it 214/214 + perf PASS (verified with the archived pre-hardening `verify.py` + `golden.json`); the hardened
  verifier fails it on the 183-day golden summary oracle.  Its patch is on top of `initial/` and includes the
  reference's list/index/catalog changes plus the hardcoded `SummaryService` (no SQL summary rewrite).
- All patches were generated with `diff -ruN a/initial … b/initial …` (paths `a/initial/…`, `b/initial/…`) and
  `patch -p1 --batch --forward --dry-run`-checked on a pristine copy of `initial/` (the new cheat patch was also
  applied to a fresh repo copy and compared byte-for-byte with the measured tree).  `initial/` in this repo was not
  modified by any variant run (candidate trees are copies under `/tmp/harden-*`).
- Random seeds are recorded per report (`random_seed`); the same random plan can be replayed with `--seed N`.

