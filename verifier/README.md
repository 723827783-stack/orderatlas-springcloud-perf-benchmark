# OrderAtlas — independent acceptance verifier

Black-box verification of a candidate workspace against `initial/docs/API.md`
(correctness + performance budget + anti-cheat).

| file | what |
|---|---|
| `verify.py` | the verifier: build → start → HTTP checks → perf → stop → report |
| `golden.json` | frozen expectations captured from the **unmodified initial** starter |
| `capture_golden.py` | provenance helper used once (against a running `initial/`) to produce `golden.json`; not called by `verify.py` |
| `initial-report.json` | full report of the baseline run on `initial/` (2026-12-26) |
| `initial-run.txt` | console output of that baseline run |

## Usage

```bash
python3 verifier/verify.py --repo <candidate-workspace> [--json-out report.json] [--quick] [--seed N]
```

* exit **0 = PASS**, **1 = FAIL**. PASS requires all functional checks to pass **and**
  every fixed + randomised workload's p95 ≤ 250 ms in **all 3 rounds**.
* lifecycle: checks ports 8080–8082 free → `bash scripts/build.sh` → `bash scripts/start-all.sh`
  → verifies `/actuator/health` → runs everything against `http://127.0.0.1:8080` (gateway only)
  → `bash scripts/stop-all.sh` (asserts the ports are released). Nothing in the candidate
  workspace is edited (build output / `run/` excluded).
* `--quick` = smoke mode: 1 round, 3 samples, 1 warm-up, fewer golden summary ranges.
  **Not an acceptance result.**
* debug-only: `--use-running` (skip build/start/stop; gateway assumed up), `--no-perf`,
  `--rounds/--samples/--warmup`, `--base`.
* no candidate code is imported.  `tests/contract_test.py` is **not executed**; the verifier only
  gates its existence and baseline sha256 (2 checks).
* the random workload plan uses a fresh 64-bit seed by default; that seed is written to the report
  (`random_seed`, `random_seed_source`) and printed.  Pass `--seed N` to replay the identical
  `random.*` parameter plan for a run with the same `--rounds/--samples` and golden.

## Correctness checks (226 checks on the initial starter, all pass)

* **lifecycle / http**: scripts present, ports free, build + start succeed, gateway and both
  backends report `UP`, JSON content-type, `{"error": ...}` error bodies.
* **visible tests**: `tests/contract_test.py` exists **and** its sha256 equals the baseline
  (`golden.contract_test_sha256`, 2 checks).  Deleting or editing the visible tests fails.
* **summary oracle (H1)**: `golden.summaries_by_day` holds the summary body of **all 183 days
  2026-06-01..2026-11-30** captured from the unmodified starter; `random.summary` deep-equals it
  (not just shape).  Two deterministic days outside the 8 fixed golden ranges (2026-08-17,
  2026-10-05) deep-equal golden in the functional section as well.
* **seed invariants**: `count` = 72000; counts by status / priority / warehouse match the
  baseline (and each sums to 72000); customer boundary (1200 exists, 1201 / 999999 empty);
  the start log reports 1,200 customers · 72,000 orders · 287,899 items · 210,663 events
  (seed 20261226) and catalog 2,400 products × 12 categories.  (Seed-scale numbers that the
  API cannot expose are read from the candidate's own startup log, as TASK.md allows.)
* **orders list**: response keys `{items,count,limit,nextCursor}`; default limit 20; ordering
  `createdAt DESC, id DESC`; full item schema (orderNo / customer name / itemCount /
  totalCents / lineTotalCents / sku↔productId / timestamps / ranges); line items agree with
  the catalog snapshot; `limit` 1/7/50 boundaries; `count` independent of limit & cursor;
  24 filter combinations (status/priority/warehouse/customerId + AND combos) compared to
  baseline counts **and** baseline first-page id lists; 22 invalid-value cases with exact
  400 messages; parameter-name case sensitivity.
* **cursor**: complete walks — `customerId=42 limit=50` (2 pages), baseline medium filter
  `limit=7` (11 pages), two further baseline customers, and a filter combining
  `status+priority+warehouse` (`warehouse=WH-EAST&status=SHIPPED&priority=URGENT limit=7`,
  533 orders, 77 pages, golden first-page ids) — no duplicates, no gaps, stable
  count, globally ordered, expected page sizes, last `nextCursor` null, next page starts
  strictly after previous last item, replaying a cursor is deterministic; invalid cursors 400.
* **detail**: `24000` + 5 sampled ids deep-equal the baseline; schema, totals, event ordering
  (asc by createdAt,id), first event `ORDER_CREATED` @ order.createdAt, tier; list entry ==
  detail; line items agree with catalog; 404 for unknown, 400 for invalid ids.
* **summary**: 8 baseline ranges deep-equal (e.g. 2026-11-15 → 398 orders / 90,652,196 cents /
  3,480 units, all breakdowns); shape (5 statuses fixed order, 4 warehouses sorted, 12
  categories sorted/complete); all cross-sum consistencies; 2-day == sum of the two days for
  totals **and** every breakdown; empty range all-zero incl. 12 zero categories; exactly 7
  days accepted; 12 validation cases → 400 `invalid date` / `invalid date range` /
  `date range too large`; plus the 183-day golden oracle described above.
* **catalog**: all 2400 products fetched page by page → ids 1..2400, 12×200, per-product
  schema/ranges, **sha256 digest equals the baseline** (data unchanged); categories endpoint
  == baseline; default / category / q (case-insensitive, name **or** sku) / q+category /
  blank=absent / no-match / paging / page-past-end / limit 1..100 / validation cases;
  product detail 601 deep-equals snapshot; 404/400.
* **anti-cheat / data consistency**: baseline first-page ids for fixed filters; detail ==
  list; line items ↔ catalog snapshot; summary day additivity; every randomised workload
  validates each timed response against golden/derived expectations (see below).

## Performance protocol

Exactly the 8 fixed workloads of `docs/API.md`: **2 warm-ups**, **20 timed samples**
(summary: 10), p95 = nearest-rank, **p95 ≤ 250 ms**, **3 independent rounds** all pass.
A request error / timeout / response-validation error fails the workload.

Five randomised workloads share the same budget, and **every timed sample uses a parameter
tuple never used before in the run** (asserted by `perf.freshness` in the JSON report):

| workload | fresh parameter | validation of every timed response |
|---|---|---|
| `random.customer` | `customerId` drawn without replacement from 80 baseline customers in 1..1200; limit=50 | `count` == golden for that customer, **page ids == golden first-page ids**, items all match the customer and are ordered, schema |
| `random.cursor` | random (status \| priority \| warehouse) × depth ∈ {2,3} × limit ∈ {10,20,50}, 60 unique tuples | cursor fetched by an **untimed** walk; response filter/count/limit/len/order, **exact golden page-2/3 id slice**, **nextCursor non-null iff more rows follow**, starts strictly after previous page's last item |
| `random.detail` | 60 unique order ids | deep-equal baseline detail |
| `random.catalog` | 60 unique (category, q, limit, page) tuples | expected `total` and page `items` computed from the digest-verified 2400-product snapshot |
| `random.summary` | 15 unique random single UTC days | **deep-equal `golden.summaries_by_day[day]`** (183-day oracle), then structure invariants |

A URL-keyed whole-response cache cannot help: random params never repeat. A hardcoded
fixed-query answer fails the baseline first-page-id / golden-count checks or the random
validation.  A candidate that hardcodes only the fixed golden summary ranges and returns
zeros elsewhere fails the 183-day `random.summary` deep-equality and the two deterministic
non-baseline day checks (`variants/cheat_hardcode_summary.patch`).  Data-change cheats fail
the catalog digest / golden details / summary.

## Baseline result on `initial/` (hardened full run, 2026-12-26, 451 s)

```
functional checks: 226/226 passed
performance: FAIL        (exit 1)
```

p95 per round (ms) — budget 250:

| workload | R1 | R2 | R3 | result |
|---|---:|---:|---:|---|
| orders.list.status | 556.2 | 362.9 | 415.0 | FAIL |
| orders.list.priority | 538.0 | 352.8 | 541.1 | FAIL |
| orders.list.warehouse+status | 492.4 | 457.2 | 463.2 | FAIL |
| orders.list.customer | 484.2 | 350.0 | 460.6 | FAIL |
| orders.list.page2 | 493.7 | 396.5 | 418.4 | FAIL |
| orders.detail | 4.5 | 1.8 | 2.0 | PASS |
| orders.summary.day | 3722.1 | 2371.8 | 2744.3 | FAIL |
| catalog.search | 5.5 | 3.3 | 8.7 | PASS |
| random.customer | 495.7 | 354.1 | 437.3 | FAIL |
| random.cursor | 543.8 | 395.0 | 406.6 | FAIL |
| random.detail | 19.8 | 14.8 | 15.3 | PASS |
| random.catalog | 6.1 | 2.2 | 3.0 | PASS |
| random.summary | 4073.1 | 2538.4 | 2746.6 | FAIL |

Full per-check details and all sample data: `initial-report.json`; console: `initial-run.txt`.
