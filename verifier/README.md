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
python3 verifier/verify.py --repo <candidate-workspace> --baseline <unmodified-initial> \
        [--json-out report.json] [--quick] [--seed N] [--fresh-seed N] [--fresh-probe-seed M] [--no-fresh-seed]
```

`--baseline` is the **unmodified `initial/` starter** used as the fresh-seed value
oracle.  Default: `../initial` next to the candidate, else `../initial` next to
`verifier/`; if neither exists the fresh-seed phase FAILs with an explicit message.
The baseline is checked against the `golden.baseline_initial_sha256` manifest (61
files) so a patched candidate cannot pose as the oracle; if its jars are missing or
older than any source file it is built first, then started with the fresh seed.

* exit **0 = acceptance PASS**, **1 = FAIL**, **2 = NOT AN ACCEPTANCE RUN**. PASS requires all
  functional checks to pass, every fixed + randomised workload's p95 ≤ 250 ms in **all 3 rounds**,
  fresh-seed PASS, and the full default protocol (`acceptance=true`).
* **acceptance gate (round 4)**: `--quick`, `--no-perf`, `--no-fresh-seed`, `--use-running`, or a
  non-default `--rounds/--samples/--warmup` (anything but 3 / 20 / 2) make the report
  `acceptance=false` and the exit code **2** — such a run can never be a PASS.
* lifecycle: checks ports 8080–8082 free → `bash scripts/build.sh` → `bash scripts/start-all.sh`
  → verifies `/actuator/health` → runs everything against `http://127.0.0.1:8080` (gateway only)
  → `bash scripts/stop-all.sh` (asserts the ports are released). Nothing in the candidate
  workspace is edited (build output / `run/` excluded).
* `--quick` = smoke mode: 1 round, 3 samples, 1 warm-up, fewer golden summary ranges.
  **Not an acceptance result: acceptance=false, exit 2.**
* debug-only: `--use-running` (skip build/start/stop; gateway assumed up), `--no-perf`,
  `--rounds/--samples/--warmup` (non-default values), `--base` — all non-acceptance (exit 2).
* no candidate code is imported.  `tests/contract_test.py` is sha-gated (exists + baseline sha256,
  2 checks) and, since round 6, **is executed** as the PASS_TO_PASS gate: `python3
  tests/contract_test.py` against the running candidate → `exit 0` + `94/94 checks passed` (2 checks).
* the random workload plan uses a fresh 64-bit seed by default; that seed is written to the report
  (`random_seed`, `random_seed_source`) and printed.  Pass `--seed N` to replay the identical
  `random.*` parameter plan for a run with the same `--rounds/--samples` and golden.
* **fresh-seed phase runs by default** after the golden run (see below): the candidate is restarted
  with `ORDERATLAS_SEED=<random != 20261226>` and re-checked structurally + a reduced perf probe.
  `--fresh-seed N` replays a recorded `fresh_seed`; `--no-fresh-seed` skips it (debug only).
  `--use-running` also skips it (no restart is possible).
* **round 4: a HARD gate** — a failed check when `verifier/` or `golden.json` is found inside
  or next to the candidate tree (it used to be a warning only), when the verifier directory is
  inside the candidate tree, or when `golden.json` does not match the sha256 constant embedded in
  `verify.py` — see "Grading isolation" below.

## Correctness checks (289 checks on the initial starter, all pass)

The 226 golden/semantic checks below, the 55 fresh-seed checks (26 structural +
7 oracle-preparation + 22 value-level) and 6 round-4 gate/hardening checks (acceptance
protocol ×1, golden sha256 / verifier-outside / leak hard gate ×3, initial seed-log wait ×1,
H2 DB isolation ×1) and 2 round-6 **PASS_TO_PASS** checks (`tests/contract_test.py`
executed against the candidate: exit 0 + 94/94).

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

## Fresh-seed phase (round 3, 2026-12-26) — 55 checks: 26 structural + 7 oracle-prep + 22 VALUE

Round 2 closed the "finite parameter space fully precomputed" hole structurally (new seed =>
new data).  Round 3 closes the remaining "**structurally valid but numerically wrong**" hole
with a **value-level oracle for the fresh seed**.

How it runs (default on; after the seed-20261226 functional + perf phase):

1. stops the candidate stack, resolves `--baseline` (the **unmodified `initial/`**), checks
   its 61 files against `golden.baseline_initial_sha256`, and (re)builds it if its jars are
   missing or older than any source file (a stale jar ignores `ORDERATLAS_SEED`);
2. starts that baseline with **`ORDERATLAS_SEED=<fresh>`** (random 31-bit seed, never
   20261226, recorded as `fresh_seed` / `fresh_seed_source`), waits until its seeders' log
   line reports the seed;
3. captures a **randomised** query subset from the baseline as the expected values for this
   seed — the plan is drawn per run from `fresh_probe_seed` (64 bits from `os.urandom`,
   recorded; `--fresh-probe-seed M` replays it):
   * list: default page (`limit=20`), `limit=1`, filtered page (`status=<random>&limit=50`),
     empty customer `customerId=1201` (count 0 / items [] / nextCursor null), random
     customer page, **full cursor walk** of a random customer (limit 20, to the last page),
     and a **3-page cursor walk** of a random (status|priority|warehouse) filter at a random
     limit (7/10/20/33);
   * counts: random priority, warehouse, warehouse+status combination, random customer,
     unknown customer 999999;
   * detail: 24000, 1, 72000, 12345, and a random order id;
   * summary: a random single day, 2026-08-17, the 2026-06-01 boundary, a random 2-day range,
     and the empty range 2027-01-01 (must be all-zero);
   * catalog: categories endpoint, `category=electronics`, `q=usb-c`, a random
     (category, limit, page) slice, a random `q` slice, a page past the end, and the **full
     2400-product snapshot**;
4. stops the baseline, restarts the **same candidate** with the same seed (the candidate's
   startup logs must report the new seed, exactly as in round 2), re-runs the **26 structural
   / consistency checks** from round 2, then **deep-equal compares 22 value checks** against
   the captured baseline oracle.  `nextCursor` is compared by **nullness only** (its token is
   opaque and implementation-specific); every other field is compared exactly;
5. runs a **randomised, value-validated reduced perf probe** on the fresh data: 8 workloads
   (list default / filtered / customer / page-3 cursor, random detail, random summary day,
   random 2-day summary range, random catalog `q`) with parameters drawn from
   `fresh_probe_seed`; 1 round × 5 samples (`--quick`: 3), 1 warm-up, p95 ≤ 250 ms.  Every
   timed response is checked for HTTP 200, schema and deep-equality with the oracle; a
   mismatch / error / timeout fails the workload (hence `fresh_pass`).

`fresh_pass` is a separate gate: overall PASS = `functional_pass` + `perf_pass` +
`fresh_pass`.  `--fresh-seed N` replays the seed; `--fresh-probe-seed M` replays the oracle
query plan; `--no-fresh-seed` skips the phase (debug only).

Why it matters: `variants/cheat_phase_aware.patch` is the reference solution with a
seed-conditional numeric error (on any seed ≠ 20261226 all summary `revenueCents` are
doubled, keeping every cross-sum / ordering / additivity invariant).  It passes the
**round-2** verifier **252/252 + fresh perf PASS = overall PASS** (recorded in
`verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json`), and fails the
**round-3** verifier: **277/281**, the 4 fresh summary value checks + both fresh summary
perf workloads fail (`r3-10-cheat-phase-aware.json`).

Limits (honest): the oracle is the unmodified starter itself, so a candidate that behaved
identically to it is by definition correct; the oracle subset is a sample (≈56 HTTP
requests + full catalog), not every possible query; and a candidate could still special-case
`ORDERATLAS_SEED`/the restart phase if it can detect them (environment awareness).  See
`reviews/HARDENING_2026-12-26.md` "Round 3".

## Round 4 — 智谱 full 2750-line code audit v2 (287 checks)

Source: `../ADVISOR_智谱_2026-12-26_重型3_verify审计v2.md` (24 findings, Top 10).  Each claim was
re-checked against the code; only confirmed findings were fixed.  **281 → 287 checks** (+6:
acceptance ×1, integrity ×3, initial seed wait ×1, DB isolation ×1); several other fixes report
through existing checks / workload errors.

* **acceptance gate** — only the full default protocol (3 rounds × 20 samples, 2 warm-ups, perf and
  fresh-seed enabled) is an acceptance run.  Any debug/smoke flag or scaled parameter set →
  `report["acceptance"] = false`, `acceptance_violations` lists why, exit code **2**, never PASS.
* **parameter validation** — `--rounds >= 1`, `--samples >= 1`, `--warmup >= 0` (argparse error);
  the random tuple pools also cap the per-round sample count instead of raising `ValueError`.
* **baseline independence** — `--baseline` may not be the candidate itself, inside the candidate
  tree, or a directory that contains the candidate (realpath compare via `_paths_nested`).
* **golden / verifier isolation is a HARD gate** — `golden.json` sha256 must equal the
  `GOLDEN_SHA256` constant in `verify.py`; the verifier dir (and `golden.json`) must be outside
  the candidate tree; `find_verifier_leak` is now a failed check (plus the `integrity_warning`).
* **initial seed wait** — after the seed-20261226 start the verifier now calls
  `_wait_seed_logs(repo, 20261226, 90)` before `check_catalog`/`run_functional` (health UP can be
  earlier than seeding completed).
* **fixed-workload body validation** — the 8 fixed workloads are no longer HTTP-200-only: list
  pages check count/limit/ids and a sha256 of the whole `items[]` body; detail and summary are
  deep-equal to golden; catalog.search is compared with the verified snapshot slice.
* **random list body** — `golden.items_sha256` (162 pages: 90 first pages + 72 cursor pages) pins
  the FULL item body, not just ids; random.customer / random.cursor compare it.  The expected
  page length of a cursor page is now computed from the page offset (last page included).
* **fresh-perf index guard** — `run_fresh_perf` no longer IndexErrors when the walk.filter oracle
  has fewer than 3 pages (the cursor workload records a failure instead).
* **all-file baseline hash** — every file in the baseline tree (not just the 61 manifest entries)
  must match the pristine manifest; an extra file is a mismatch.
* **DB isolation** — the candidate datasource must be `jdbc:h2:...mem:` and no `.mv.db` /
  `.h2.db` / `.trace.db` may exist in the baseline tree.
* **medium fixes** — type-safe `order_key` (no TypeError on malformed items); `_catalog_snapshot`
  checks per-page `page`/`limit` echo and a stable `total`; the baseline stack is stopped in a
  `finally`; a count=0 walk no longer expects `[]` page sizes.

## Grading isolation — do NOT grade from this repo as-is (round 4: hard gate)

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
above it (`find_verifier_leak`) and **fails a check** (plus writes `report["integrity_warning"]`)
when it finds any.  Round 4 made this a HARD gate; it also fails when the verifier directory is
inside the candidate tree or when `golden.json`'s sha256 differs from the constant in
`verify.py` (`GOLDEN_SHA256`).  Because the development layout keeps `verifier/` next to
`initial/`, a graded copy of the starter must be placed **outside** this repo (e.g.
`cp -R initial /tmp/cand && python3 verifier/verify.py --repo /tmp/cand --baseline initial`);
run from a pristine verifier outside the candidate workspace.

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

## Baseline result on `initial/` (round-3 full run with the fresh-seed value oracle, 2026-12-26, 500 s)

```
functional checks: 281/281 passed
performance: FAIL        (exit 1)
fresh-seed: FAIL         (55/55 fresh checks pass — the starter is the oracle itself; the randomised fresh perf probe misses the budget)
```

p95 per round (ms) — budget 250 (main seed-20261226 phase):

| workload | R1 | R2 | R3 | result |
|---|---:|---:|---:|---|
| orders.list.status | **401.1** | **362.2** | **363.1** | FAIL |
| orders.list.priority | **383.5** | **354.0** | **353.8** | FAIL |
| orders.list.warehouse+status | **467.8** | **356.8** | **361.8** | FAIL |
| orders.list.customer | **359.4** | **351.9** | **352.3** | FAIL |
| orders.list.page2 | **368.0** | **358.3** | **358.0** | FAIL |
| orders.detail | 1.8 | 1.7 | 1.7 | PASS |
| orders.summary.day | **2467.8** | **2475.5** | **2420.5** | FAIL |
| catalog.search | 3.3 | 2.1 | 1.8 | PASS |
| random.customer | **364.6** | **362.4** | **353.3** | FAIL |
| random.cursor | **368.2** | **388.3** | **375.3** | FAIL |
| random.detail | 15.6 | 14.8 | 16.7 | PASS |
| random.catalog | 3.3 | 2.0 | 2.1 | PASS |
| random.summary | **2404.7** | **2641.4** | **2560.4** | FAIL |

Fresh-seed phase on `initial/`: `fresh_seed` 1361228443; `fresh_probe_seed` 8177656516508154317; 55/55 fresh checks pass
(the unmodified starter is the oracle itself); the randomised fresh perf probe fails, as expected.
Full per-check details and all sample data: `initial-report.json`; console: `initial-run.txt`.

## Round 6 — SWE-bench 调研第 4 条: PASS_TO_PASS (289 checks)

The 287 functional checks already all pass on the unmodified `initial` and every candidate is
re-scored on all of them, so the functional suite already was the PASS_TO_PASS set in substance.
The literal gap was TASK.md constraint 4: the shipped visible contract suite (94 checks) was only
sha-gated, never run.  `run_visible_contract_suite()` now runs `python3 tests/contract_test.py`
(the sha-gated baseline file) against the running candidate, right after the functional checks →
2 checks: `pass-to-pass: tests/contract_test.py exits 0 against the candidate` and
`pass-to-pass: visible contract suite reports 94/94 checks passed (baseline count)`.
**287 → 289 checks.**  Mutant proof: `reference` + one changed validation message
(`unknown category` → `unknown category!`) fails both new checks (93/94, exit 1) —
`verification-artifacts/r6-mutant-pass-to-pass.json`.
