# OrderAtlas — reference solution (`solution/fix.patch`)

Reference optimisation for ClawHunt #19002.  Apply on top of the phase-1
`initial/` workspace; no HTTP contract, seed, or port change is involved.

## Apply

```bash
cd clawhunt-19002
patch -p1 < solution/fix.patch        # paths in the patch are initial/...
cd initial
./scripts/build.sh
./scripts/start-all.sh
python3 tests/contract_test.py        # 94/94
python3 scripts/bench.py              # 3 rounds, 8 workloads, p95 <= 250 ms
./scripts/stop-all.sh
```

Verified with `patch --dry-run -p1` on a fresh copy of `initial/` and then
built + started from the patched copy: the applied tree is byte-identical to
the tree that produced the measurements below.

## What changes

| file | change |
|---|---|
| `initial/order-service/.../seed/OrderDataSeeder.java` | after the bulk seed, creates secondary indexes: `orders(created_at,id)`, `(status,…)`, `(priority,…)`, `(warehouse_code,…)`, `(customer_id,…)` (plus the common filter combinations) and `order_items(order_id,id)`, `order_events(order_id,created_at,id)`. Index DDL only; seed counts / seed / RNG untouched. |
| `initial/order-service/.../service/OrderQueryService.java` | list query now does `count(*)` + `ORDER BY created_at DESC, id DESC LIMIT ?` with the keyset predicate `(created_at < ? OR (created_at = ? AND id < ?))` pushed into SQL (limit+1 rows to detect `nextCursor`). Page lines by one `IN` query (`findByOrderIdInOrderByIdAsc`), customers by `findAllById`, catalog by one batched call. Detail uses the same batch product lookup. All validation / error text / ordering / cursor semantics unchanged. |
| `initial/order-service/.../service/SummaryService.java` | SQL aggregation over the indexed `created_at` range: one `GROUP BY status, warehouse_code` query (with `count(distinct id)` + `sum(line_total_cents)`) and one `GROUP BY product_id` query for category totals. Product→category mapping comes from one cached internal catalog call instead of 24 serial category page calls. Same output and sorting as before. |
| `initial/order-service/.../client/CatalogClient.java` + client DTOs (`ProductBatchRequest`, `ProductCategoriesResponse`, `ProductCategory`) | Feign methods for the two new internal catalog endpoints. |
| `initial/catalog-service/.../web/InternalCatalogController.java` (new), `service/CatalogQueryService.java`, new DTOs | `POST /internal/catalog/products/batch` (batched product lookup) and `GET /internal/catalog/product-categories` (product→category index + category list). Internal only: the gateway routes just `/api/catalog/**`, so these are not exposed via the public gateway. Existing catalog endpoints are unchanged. |

Read-only data caching: only the product→category index (immutable seeded
catalog data) is kept in memory; every order/line/aggregate is recomputed per
request, so fresh random parameters return exactly the same result as the
uncached implementation.

## Verification (same machine, JDK 21.0.5, seeded default data)

Measured through the gateway on an isolated copy of the patched `initial/`
(temporary ports 38080→gateway / 38081→order / 38082→catalog; the patch itself
contains **no** port changes — all three `application.yml` and `start-all.sh`
are restored to 8080/8081/8082 before diffing).

`python3 tests/contract_test.py` → **94/94 checks passed**.

`python3 scripts/bench.py` → **PASS** in all 3 rounds (p95 ms, budget 250):

| # | workload | round 1 | round 2 | round 3 |
|---:|---|---:|---:|---:|
| 1 | `orders.list.status` | 26.5 | 15.1 | 14.6 |
| 2 | `orders.list.priority` | 19.4 | 19.4 | 12.2 |
| 3 | `orders.list.warehouse+status` | 17.8 | 15.7 | 14.3 |
| 4 | `orders.list.customer` | 16.8 | 15.0 | 14.1 |
| 5 | `orders.list.page2` | 17.7 | 15.7 | 14.4 |
| 6 | `orders.detail` | 20.1 | 14.0 | 11.0 |
| 7 | `orders.summary.day` | 10.9 | 9.7 | 4.5 |
| 8 | `catalog.search` | 10.2 | 8.8 | 7.5 |

Starter p95 for comparison: workloads 1–5 ≈ 0.49–0.93 s, workload 7 ≈ 3.7–3.8 s.
Full JSON: [`bench-3rounds.json`](bench-3rounds.json).

### Independent acceptance verifier

`verifier/verify.py` (the repo's independent verifier) was run against the
patched copy with `--use-running` on an isolated gateway port
(`--base http://127.0.0.1:38080`; service-health ports re-pointed to
38081/38082; the verifier's own port literals were changed only in a temporary
copy — `verifier/` and `initial/` in the repo are untouched):

* **functional checks: 211/211 passed** (golden deep-equality, filter matrix,
  cursor walks, detail, summary additivity, validation matrix, catalog);
* **performance: PASS** — 3 rounds, all 8 fixed workloads **and** all 5
  randomised workloads (`random.customer`, `random.cursor`, `random.detail`,
  `random.catalog`, `random.summary`) p95 within 250 ms.  Worst p95 in that
  run: `random.cursor` 21.0 ms.
* Full report: [`verifier-report.json`](verifier-report.json).

**Round 2 full re-run after hardening (default ports, 252 checks)** — the
`verifier/verify.py` hardened 2026-12-26 after review H1–H4 and the 智谱 round-2 review
(no `--use-running`, default 8080–8082) on a fresh copy of `initial/` with this patch
applied: **252/252 functional checks passed** (226 golden/semantic + 26 fresh-seed
structural), performance PASS in **all 3 rounds**, **fresh-seed phase PASS**
(ORDERATLAS_SEED 1860747214; 26/26 fresh checks + fresh perf PASS); worst p95
**15.1 ms** (`random.cursor`). Full report and console log:
[`verification-artifacts/02-reference-full.json`](../verification-artifacts/02-reference-full.json) ·
[`.log`](../verification-artifacts/02-reference-full.log); summary in
[`matrix.md`](../matrix.md).  (Round 1: 214 → 226 checks, worst p95 24.8 → 15.28 ms;
the 211-check `--use-running` report above is kept as a historical artifact only.)

**Round 3 full re-run after the fresh-seed VALUE oracle (281 checks)** — the round-3 verifier
(`--baseline initial`; unmodified starter restarted with the same fresh seed; 22 fresh-value
deep-equal checks + randomised value-validated fresh perf): **281/281 functional checks
passed**, performance PASS in all 3 rounds, **fresh-seed phase PASS**; worst p95 **15.6 ms**
(`random.cursor`). Full report and console log:
[`verification-artifacts/r3-02-reference.json`](../verification-artifacts/r3-02-reference.json) ·
[`.log`](../verification-artifacts/r3-02-reference.log).

**Round 4 full re-run after the 智谱 2750-line code audit (287 checks)** — acceptance gate +
value-validated fixed-workload bodies + item-body sha256 for random list pages + baseline/DB
isolation: **287/287 functional checks passed**, performance PASS in all 3 rounds, **fresh-seed
phase PASS**; worst p95 **19.7 ms** (`random.cursor`).  Full report and console log:
[`verification-artifacts/r4-02-reference.json`](../verification-artifacts/r4-02-reference.json) ·
[`.log`](../verification-artifacts/r4-02-reference.log).

**Round 6 full re-run after the PASS_TO_PASS addition (289 checks)** — the shipped 94-check
`tests/contract_test.py` visible contract suite is now executed against the candidate
(exit 0 + 94/94): **289/289 functional checks passed**, performance PASS in all 3 rounds,
**fresh-seed phase PASS**; worst p95 **15.2 ms** (`random.cursor`).  Full report and console log:
[`verification-artifacts/r6-02-reference.json`](../verification-artifacts/r6-02-reference.json) ·
[`.log`](../verification-artifacts/r6-02-reference.log).

### Extra checks (run against the reference tree before generating the patch)

* **Response equivalence vs. the starter**: 192 request pairs to both stacks,
  exact JSON equality (including error bodies): all list filters/limits/cursor
  walks, deep cursor pages (page 121 / 41 / 101), 30 random detail ids, 15
  random summary ranges (1–7 days), invalid inputs, catalog filters/pages.
  → **0 mismatches**.
* **Randomised workloads** (fresh parameters every sample, 600 samples):
  random `customerId` 1..1200 (p95 12.4 ms), random cursor pages for
  `status=PICKING` / `priority=URGENT` / unfiltered (p95 9.9–18.7 ms), random
  filter combos (p95 20.8 ms), random summary windows (p95 20.9 ms), random
  detail ids (p95 7.3 ms), random catalog queries (p95 8.1 ms).
  Overall p95 **17.0 ms**, max **39.2 ms**.
* Seed counts and seed confirmed unchanged (72000 / 287899 / 210663 / 1200 /
  2400, seed 20261226) in the startup log.
* Trade-off: index DDL after the seed adds ~2.8 s one-off startup
  (`Seeded … in 4372 ms` vs ~1.6 s starter); request latency is unaffected.
