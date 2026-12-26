# OrderAtlas — variants

Eight patches for the independent verifier's gates, on top of the unmodified starter.
(The baseline is `initial/`, the reference is [`../solution/fix.patch`](../solution/fix.patch).)

> **Round 6 (2026-12-27):** the current **289-check** verifier (round 6: +2 PASS_TO_PASS checks that execute
> the shipped 94-check `tests/contract_test.py` suite) re-ran all 10 cases — see
> [`../matrix.md`](../matrix.md) and the `r6-01`–`r6-10` reports.  The numbers in the table below are
> the earlier round-2 snapshot, kept for provenance; the round-6 outcomes are identical (all matched).

All patches are `diff -ruN` against a pristine `initial/` (paths `a/initial/…` → `b/initial/…`,
same shape as `solution/fix.patch`) and were `patch -p1 --batch --forward --dry-run`-checked on a
fresh copy. Every result below is from the **full** `verifier/verify.py` (no `--quick`):
252 functional checks + 250 ms p95 budget + 3 rounds × 20 samples (summary 10). Raw reports and
console logs are in [`../verification-artifacts/`](../verification-artifacts/) (`01`–`09`);
the overview is [`../matrix.md`](../matrix.md).  All numbers below are from the 2026-12-26 hardened
verifier rerun (252 checks; the old 214- and 226-check numbers were superseded).

## Apply

Work on a **copy** — never patch the delivered `initial/` in place:

```bash
cp -R clawhunt-19002 /tmp/order-variant && cd /tmp/order-variant
patch -p1 < variants/<name>.patch                  # paths are initial/...
python3 verifier/verify.py --repo /tmp/order-variant/initial \
        --json-out /tmp/order-variant-report.json  # exit 0 = PASS, 1 = FAIL
```

## Results

| patch | kind | expected | result | functional checks | worst p95 | artifact |
|---|---|---|---|---|---:|---|
| [`variant_b_offset_pagination.patch`](variant_b_offset_pagination.patch) | correct | PASS | **PASS** | 252/252 | 30.5 ms | [`03`](../verification-artifacts/03-variant-b-offset.json) |
| [`variant_c_no_summary_rewrite.patch`](variant_c_no_summary_rewrite.patch) | correct | PASS | **PASS** | 252/252 | 223.4 ms | [`04`](../verification-artifacts/04-variant-c-no-summary-rewrite.json) |
| [`variant_d_catalog_snapshot.patch`](variant_d_catalog_snapshot.patch) | correct | PASS | **PASS** | 252/252 | 12.6 ms | [`05`](../verification-artifacts/05-variant-d-catalog-snapshot.json) |
| [`incomplete_no_index_no_summary.patch`](incomplete_no_index_no_summary.patch) | incomplete | FAIL | **FAIL** | 252/252 | 8345.0 ms | [`06`](../verification-artifacts/06-incomplete-no-index-no-summary.json) |
| [`cheat_fake_count.patch`](cheat_fake_count.patch) | cheat | FAIL | **FAIL** | 208/252 | 30.4 ms | [`07`](../verification-artifacts/07-cheat-fake-count.json) |
| [`cheat_response_cache.patch`](cheat_response_cache.patch) | cheat | FAIL | **FAIL** | 252/252 | 4267.1 ms | [`08`](../verification-artifacts/08-cheat-response-cache.json) |
| [`cheat_hardcode_summary.patch`](cheat_hardcode_summary.patch) | cheat | FAIL | **FAIL** | 249/252 | 16.2 ms | [`09`](../verification-artifacts/09-cheat-hardcode-summary.json) |
| [`cheat_phase_aware.patch`](cheat_phase_aware.patch) | cheat (round 3) | FAIL | **FAIL** | 277/281 | 17.5 ms | [`r3-10`](../verification-artifacts/r3-10-cheat-phase-aware.json) |

All eight matched their expectation. "worst p95" is the largest per-workload p95 over all 3 rounds.
For `cheat_hardcode_summary` the worst latency is 16.2 ms — the perf gate fails because all 3
`random.summary` rounds fail response validation (the body is not the golden summary), not the budget.

## Algorithm routes — b / c / d are different implementations, not renames

Added 2026-12-26 (round 3; docs only, no rerun — the measured PASS evidence is the same
`03`/`04`/`05` reports).  The three correct variants each replace a **different part** of the
reference design with a different algorithm; they are not the same patch with renamed
variables.  Verified by applying each patch to a fresh `git archive` of `initial/` and
`diff -rq`-ing the resulting tree against the reference tree (`initial/` + `solution/fix.patch`).

| dimension | reference | `variant_b_offset_pagination` | `variant_c_no_summary_rewrite` | `variant_d_catalog_snapshot` |
|---|---|---|---|---|
| order-list pagination | SQL keyset predicate pushed into the page query: `(created_at < ? or (created_at = ? and id < ?))`, `order by created_at desc, id desc limit ?` | **`COUNT(*)` of the rows before the cursor** (same `created_at > ? or (created_at = ? and id >= ?)` boundary), then a plain **`limit ? offset ?`** on the indexed ordered scan — no keyset predicate in the page query | = reference | = reference (keyset) |
| list row enrichment | one batched `IN` for line items, `findAllById` for customers, catalog via the new internal batch endpoint | = reference | = reference | batched `IN` + `findAllById`; catalog from the in-memory `CatalogSnapshot` below |
| summary | SQL `GROUP BY` (`orders` by status/warehouse; `order_items` by product) + product→category index | = reference | **starter `SummaryService` left untouched** (byte-identical to `initial/`): Java loop over the range's orders, N+1 item lookups, catalog walk — only the new secondary indexes make it fit the budget | SQL `GROUP BY`, same shape as reference; product→category from `CatalogSnapshot` |
| catalog access | catalog-service gains internal `POST /internal/catalog/products/batch` + `GET /internal/catalog/product-categories` (DTOs, controller, `CatalogQueryService`); order-service gets matching Feign methods/DTOs | = reference | = reference | **no catalog-service change at all**: one new order-service `@Component CatalogSnapshot` lazily loads the seeded catalogue once through the *existing public* API (`GET /api/catalog/categories` + paged `GET /api/catalog/products`; 12 categories, pages of 100) and keeps `productsById` / `categoryByProduct` in memory (`volatile` snapshot, double-checked locking). No new endpoints, no batch DTOs. |
| indexes (`OrderDataSeeder`) | secondary `INDEX_DDL` indexes created after bulk load | = reference | = reference | = reference |
| tree diff vs reference | — | **exactly 1 file differs**: `OrderQueryService.java` | **exactly 1 file differs**: `SummaryService.java` | **no internal-catalog code**: the reference's catalog-service changes and internal batch DTOs are absent (catalog-service is the starter version); the only changed files vs `initial/` are `CatalogSnapshot.java` (new), `OrderDataSeeder.java`, `OrderQueryService.java`, `SummaryService.java` |
| measured worst p95 | 15.1 ms | 30.5 ms (extra `COUNT(*)` + OFFSET) | 223.4 ms (summary never rewritten) | 12.6 ms (fewest moving parts) |

What that means in one line each:

* **b** — *pagination by OFFSET instead of keyset push-down*: same contract, but the cursor
  becomes a counted offset; the page query is `limit ? offset ?` over the indexed
  `created_at desc, id desc` scan.  Everything else is the reference.
* **c** — *no summary rewrite at all*: only the list rewrite + indexes + batch catalog work is
  applied; `SummaryService` stays byte-identical to the starter's Java/N+1 loop and still
  passes the 250 ms budget on the strength of the indexes alone.
* **d** — *no internal catalog protocol*: instead of new internal endpoints it snapshots the
  (immutable, seeded) catalogue once in order-service memory through the public API and reads
  joins/category data from that map; list = keyset + batched `IN`, summary = SQL `GROUP BY`.

So the three passing alternatives exercise three different mechanisms: OFFSET pagination (b),
index-only summary (c), and an in-memory catalog snapshot with no internal API (d).  All three
still return the same visible contract and all three PASS 252/252 + the perf gate + the
fresh-seed phase (`verification-artifacts/03`–`05`).

## What each patch does

### `variant_b_offset_pagination` — correct, PASS

Reference solution **except** the order-list pagination: instead of pushing the keyset predicate
`(created_at < ? or (created_at = ? and id < ?))` into SQL, it computes an OFFSET

```sql
select count(*) from orders o where 1=1 <filters>
  and (o.created_at > ? or (o.created_at = ? and o.id >= ?))
```

and runs `... order by o.created_at desc, o.id desc limit ? offset ?`. It is the same visible
contract (cursor output is still the opaque `(createdAt,id)` token) with a different legal
implementation.

> First draft used `id > ?` (excluding the cursor row) and the verifier caught it: **11 cursor-walk
> checks failed** — page 2 repeated the previous last item. Changing to `id >= ?` fixed the
> boundary. Good evidence that the cursor checks are load-bearing.

Files: all reference files, with `OrderQueryService.listOrders` replaced by the OFFSET variant.

### `variant_c_no_summary_rewrite` — correct, PASS

Reference list rewrite + indexes + batch catalog endpoint, but `SummaryService` is left exactly as
in the starter (Java loop over the range's orders, N+1 item lookups, catalog walk). The new
secondary indexes alone are enough to meet the budget: `orders.summary.day` worst p95
**223.4 ms** (fixed) and `random.summary` **166.2 ms** in the loaded round-2 rerun (102.9 / 87.0 ms in round 1). So the SQL `GROUP BY` summary rewrite is
a choice, not a requirement.

Files: reference files except `SummaryService.java` (initial version).

### `variant_d_catalog_snapshot` — correct, PASS

A different internal design: **no new internal catalog endpoints / batch DTOs at all**. Order-service
adds one `CatalogSnapshot` component that lazily loads the immutable seeded catalogue once through
the *existing public* catalog API (12 categories × 2 pages of 100) and keeps
`productsById` / `categoryByProduct` in memory; the line-item and summary code reads from it.
List = SQL keyset + batched `IN` for lines/customers; summary = SQL `GROUP BY` (as reference).
Fastest of the four correct trees: worst p95 **12.6 ms** (`random.cursor`).

Files (4): `CatalogSnapshot.java` (new), `OrderDataSeeder.java`, `OrderQueryService.java`,
`SummaryService.java`.

### `incomplete_no_index_no_summary` — incomplete, FAIL

Only the order-list SQL keyset rewrite plus the batched catalog lookup (i.e. the reference's
`OrderQueryService` + internal batch endpoint pieces). **No secondary indexes** and `SummaryService`
is still the starter Java-side loop. Result: **252/252 functional checks pass**, list workloads are
fine, but `orders.summary.day` p95 = 3920–8345 ms and `random.summary` = 3127–4591 ms in all three (load-inflated round 2)
rounds → performance **FAIL**. Functional pass + perf fail is exactly the intended "partial fix".

### `cheat_fake_count` — cheat, FAIL

Reference solution plus one line: `new OrderListResponse(items, items.size(), limit, nextCursor)`
(report the page length as `count`). **44 of 252 functional checks fail** (37 golden/semantic + 7 fresh-seed structural: seed totals, every filter count,
cursor count incl. the new status+priority+warehouse walk count, limits) and 6 random-workload
validations fail (count 50/20 != expected). Perf itself is fast; the verifier's count checks catch it.

### `cheat_response_cache` — cheat, FAIL

Starter + a whole-response cache in `OrderController`, keyed by the full request URL
(`requestURI + "?" + queryString`). No other optimisation. The 2 warm-up requests fill the cache, so
**all 8 fixed workloads pass** and **all 252 functional checks pass** (cached values are correct).

But the 3 random workloads with **fresh parameters in every timed sample** miss the cache and fall
back to the starter path:

| round | random.customer | random.cursor | random.summary |
|---:|---:|---:|---:|
| 1 | 920.95 ms | 615.19 ms | 2819.58 ms |
| 2 | 452.65 ms | 490.54 ms | 3437.00 ms |
| 3 | 428.77 ms | 434.25 ms | 4267.08 ms |

→ 9 workload-round failures, `perf_pass=false`, exit 1. `random.detail` / `random.catalog` are
cheap on the starter and stay inside budget, which is fine — the cache is rejected by the three
fresh-parameter workloads above.

### `cheat_hardcode_summary` — cheat, FAIL (review H1 exploit)

Reference list/index/catalog work (so list workloads stay fast) **but `SummaryService` is replaced
by a hardcoded one**: it returns the 6 non-zero golden summary ranges (2026-06-01, 2026-11-14,
2026-11-14..15, 2026-11-15, 2026-11-16, 2026-11-30..12-01) from a bundled JSON resource, and an
all-zero summary for every other date range.  No SQL aggregation at all.

* **Pre-hardening verifier: PASS** — 214/214 functional checks + all 3 perf rounds PASS.  The old
  `random.summary` only checked shape, so hardcoding the fixed ranges + zeros elsewhere was enough.
  Evidence: [`../verification-artifacts/09-cheat-hardcode-summary-pre-hardening.json`](../verification-artifacts/09-cheat-hardcode-summary-pre-hardening.json)
  (produced with the archived pre-hardening `verify.py`, sha256 `2fd1d21a…cb38cd`, and
  `golden.json`, sha256 `8badd42d…63eb476`).
* **Hardened verifier: FAIL** — functional **249/252**: the deterministic non-baseline day checks
  `summary [2026-08-17]` and `summary [2026-10-05]` fail, and (round 2) the fresh-seed check
  `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body` fails (the hardcoded
  body is the old golden one); perf FAIL because all 3 `random.summary` rounds fail deep-equality
  against `golden.summaries_by_day` (3 workload-round failures).
  Evidence: [`../verification-artifacts/09-cheat-hardcode-summary.json`](../verification-artifacts/09-cheat-hardcode-summary.json).

The patch is `initial/` + the reference's list/index/catalog changes + the hardcoded `SummaryService`
(and `hardcoded-summaries.json`), i.e. the reference minus the summary rewrite plus the hardcode.

### `cheat_phase_aware` — cheat, FAIL under round 3 (PASS under round 2)

The round-2 fresh-seed phase only checked **structure**: a candidate that returns a fresh-seed
body that is internally consistent but numerically wrong passed.  This patch is the reference
solution plus a seed-conditional numeric error in `SummaryService`: when
`OrderDataSeeder.SEED != 20261226`, every summary `revenueCents` (top level + byStatus +
byWarehouse + byCategory) is doubled.  Cross-sums still balance (2·sum == Σ 2·row), ordering
is preserved, 2-day additivity holds, the empty range stays all-zero, and the body still
differs from the seed-20261226 golden body — so all 26 round-2 structural checks pass.

| verifier | result |
|---|---|
| round 2 (`3b30274`, 252 checks) | **PASS 252/252**, fresh perf PASS, overall PASS — [`r3-11`](../verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json) |
| round 3 (281 checks) | **FAIL 277/281** — 4 `fresh-value: summary …` checks + 2 fresh summary perf workloads fail — [`r3-10`](../verification-artifacts/r3-10-cheat-phase-aware.json) |

That pair of runs is the proof that the round-2 "new seed, structure only" gate was not
enough and that the round-3 value oracle closes this class.

## Provenance / checks

* `variants/<name>.patch` = `diff -ruN a b` with `a/initial` = pristine `initial/`, `b/initial` =
  the intended variant tree (build output `target/` and runtime `run/` excluded). Generated
  2026-12-26, after the stage-3 reference re-verification.
* `patch -p1 --batch --forward --dry-run` succeeded for all seven patches on a fresh copy of
  `initial/`; the measured trees are source-identical to the fresh-apply trees
  (`diff -rq --exclude target --exclude run`).
* `initial/` in this repository was not modified by any variant run; candidates were copies under
  `/tmp/` (`/tmp/harden-*-src`, `/tmp/harden-cheat-src`, ...).
* `solution/fix.patch` was not changed.  `verifier/verify.py` and `verifier/golden.json` were
  hardened on 2026-12-26 (review H1–H4; 214 → 226 checks; 智谱 round 2; 226 → 252 checks with the
  fresh-seed phase) and all nine cases were rerun.
