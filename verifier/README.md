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
python3 verifier/verify.py --repo <candidate-workspace> [--json-out report.json] [--quick] [--seed N] [--fresh-seed N] [--no-fresh-seed]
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
* **fresh-seed phase runs by default** after the golden run (see below): the candidate is restarted
  with `ORDERATLAS_SEED=<random != 20261226>` and re-checked structurally + a reduced perf probe.
  `--fresh-seed N` replays a recorded `fresh_seed`; `--no-fresh-seed` skips it (debug only).
  `--use-running` also skips it (no restart is possible).
* prints a **WARNING** (recorded in the report as `integrity_warning`, not a gate) when
  `verifier/` or `golden.json` is found inside or next to the candidate tree — see
  "Grading isolation" below.

## Correctness checks (252 checks on the initial starter, all pass)

The 226 golden/semantic checks below plus the 26 fresh-seed structural checks.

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

## Fresh-seed phase (round 2, 2026-12-26) — 26 checks

Closes the "finite parameter space fully precomputed" hole (a candidate could precompute
answers for the fixed seed 20261226 / 1,200 customers × 183 days and still pass every
random workload).  After the golden run the verifier:

1. stops the stack and restarts the same candidate with `ORDERATLAS_SEED=<fresh>` — a random
   31-bit seed, recorded as `fresh_seed` / `fresh_seed_source`, never 20261226;
2. waits until both seeders' startup log line reports the new seed (health can be UP before
   an ApplicationRunner finishes seeding);
3. runs **26 structural / consistency checks** on the new dataset.  No golden body from
   seed 20261226 is compared (it would be wrong for another seed):
   * **new data is really there**: catalog digest differs from baseline; at least one of the
     13 status/priority/warehouse count buckets differs; `/api/orders/24000` detail body
     differs; the 2026-11-15 summary body differs; both startup logs report the new seed;
   * **structure/consistency on fresh data**: catalog 2400 products / 12×200 / schema;
     order total 72000; status / priority / warehouse counts each sum to 72000; customer
     boundary (1200 exists, 1201 empty); default list page (20) schema + ordering; the
     `status=PENDING` list with count stable across limits; a full cursor walk
     (`customerId=42`, limit=20) with no gaps/dupes and stable count; detail schema/events
     for four ids; summary structure for two days, 2-day additivity, all-zero empty range;
     catalog category and `q` filters recomputed from the fresh snapshot;
4. runs a **reduced performance probe** on the fresh data: the 8 fixed workload shapes,
   1 round × 5 samples (`--quick`: 3), 1 warm-up, p95 ≤ 250 ms.  `fresh_pass` is a
   separate gate: overall PASS = `functional_pass` + `perf_pass` + `fresh_pass`
   (`--no-perf` skips both perf gates, debug only).

A candidate that returns precomputed 20261226 answers for a new seed fails the "differs"
checks and the fresh-snapshot consistency checks (e.g. its line items would not match the
new catalogue).  A candidate that ignores `ORDERATLAS_SEED` fails the seed-log and
"differs" checks.  `--fresh-seed N` replays a recorded fresh seed; `--no-fresh-seed`
skips the phase (debug only — not an acceptance result).

The starter's seeders read the env var: `OrderDataSeeder.SEED` / `CatalogSeeder.SEED`
default to `20261226` and become `Long.parseLong(ORDERATLAS_SEED)` when set.  This is
part of the solver contract (TASK.md constraint 5): keep the env override working.

## Grading isolation — do NOT grade from this repo as-is

`golden.json` lives next to `verify.py` **for the buyer / development runs only**.  A
candidate that can read `verifier/golden.json` (or copy its bodies) can deep-copy the
expected answers.  Grading must therefore:

* run a **pristine verifier copy** (this `verifier/` directory + its `golden.json` as
  shipped) from **outside** the candidate workspace;
* give the candidate only the starter tree (the contents of `initial/`), **never** the
  item repo that also contains `verifier/`, `golden.json`, `solution/` or `variants/`;
* make sure no `verifier/`, `golden.json` or `verify.py` is present inside the candidate
  tree at grading time.

`verify.py` checks for these artefacts inside the candidate tree and one/two directories
above it (`find_verifier_leak`) and prints a `WARNING` plus writes
`report["integrity_warning"]` when it finds any; it is a warning, not a gate, because the
development layout keeps `verifier/` next to `initial/`.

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

## Baseline result on `initial/` (round-2 full run with fresh-seed phase, 2026-12-26, 529 s)

```
functional checks: 252/252 passed
performance: FAIL        (exit 1)
fresh-seed: FAIL         (26/26 structural checks pass; fresh perf probe misses the budget)
```

p95 per round (ms) — budget 250 (main seed-20261226 phase; machine load avg ≈ 7–10 during this rerun):

| workload | R1 | R2 | R3 | result |
|---|---:|---:|---:|---|
| orders.list.status | 394.4 | 466.2 | 1225.4 | FAIL |
| orders.list.priority | 378.0 | 348.4 | 383.1 | FAIL |
| orders.list.warehouse+status | 385.6 | 355.6 | 411.1 | FAIL |
| orders.list.customer | 347.2 | 422.1 | 445.3 | FAIL |
| orders.list.page2 | 357.1 | 462.4 | 502.6 | FAIL |
| orders.detail | 2.2 | 2.6 | 1.9 | PASS |
| orders.summary.day | 2467.0 | 2910.9 | 2860.3 | FAIL |
| catalog.search | 2.8 | 2.4 | 5.0 | PASS |
| random.customer | 348.1 | 423.5 | 424.6 | FAIL |
| random.cursor | 363.8 | 407.0 | 449.6 | FAIL |
| random.detail | 15.2 | 21.3 | 16.2 | PASS |
| random.catalog | 3.4 | 2.5 | 5.8 | PASS |
| random.summary | 2470.7 | 8007.3 | 2721.1 | FAIL |

Fresh-seed phase on `initial/`: `fresh_seed` 1342267724; 26/26 structural checks pass; the fresh perf
probe fails (as expected — the starter is slow on the new dataset too).
Full per-check details and all sample data: `initial-report.json`; console: `initial-run.txt`.
