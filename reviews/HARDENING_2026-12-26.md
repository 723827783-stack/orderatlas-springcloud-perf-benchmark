# Hardening after the independent review — 2026-12-26

`reviews/review-2026-12-26.md` (independent reviewer subagent, read-only) found one blocking hole
(H1) and three smaller gaps (H2–H4). This note records what changed and the evidence after the fix.
The original review file is kept verbatim (it describes the pre-hardening state).

## H1 (blocking) — random.summary had no value oracle

Before: `random.summary` only checked shape / ordering / cross-sum invariants. A candidate that
hard-coded the six non-empty golden summary ranges and returned zeros elsewhere could score
214/214 functional + perf PASS (see `verification-artifacts/09-cheat-hardcode-summary-pre-hardening.*`,
old verifier sha256 `2fd1d21a…`, old golden `8badd42d…`).

Fix:
* `golden.json` now carries `summaries_by_day` for **all 183 days 2026-06-01..2026-11-30**
  (captured from the unmodified `initial/`, concurrently; all non-zero).
* `random.summary` compares the full body field-by-field against `summaries_by_day[day]`
  (deep-equal, not shape only).
* two deterministic non-baseline days (`2026-08-17`, `2026-10-05`) are also deep-equal checked.
* new negative control `variants/cheat_hardcode_summary.patch` (built on the reference
  list/index/catalog optimisations, hard-coding the six baseline summary ranges and returning
  zeros elsewhere): **pre-hardening PASS 214/214 → post-hardening FAIL 224/226**
  (2 non-baseline summary days fail; perf FAIL on random.summary value checks).

## H3 — content-level checks for random customer/cursor; extra full walk

* `first_ids` 11 → 91 (the 80 sampled customers' `limit=50` first pages).
* `random.customer` compares first-page ids to golden.
* `random.cursor` compares exact expected page ids (golden `cursor_pages`: status/priority/
  warehouse × limit 10/20/50 — 72 exact page slices) and requires a non-empty `nextCursor`.
* new full cursor walk: `warehouse=WH-EAST&status=SHIPPED&priority=URGENT` limit=7
  (533 orders / 77 pages) — status/priority/warehouse filters now have a walk.

## H2 — visible tests gate

* two checks: `tests/contract_test.py` exists and its sha256 equals the golden value
  (`1415bf7a…65fc36a`).

## H4 — reproducible random workloads

* `--seed N` (default: random, but recorded); report now carries `random_seed` /
  `random_seed_source`; same seed → identical random plan.

## After: 226 checks, 9-case matrix rerun (all full runs)

| case | result | checks | worst p95 |
|---|---|---:|---:|
| initial | FAIL | 226/226 | 4073.1 ms |
| reference | PASS | 226/226 | 15.3 ms |
| variant-b-offset | PASS | 226/226 | 17.5 ms |
| variant-c-no-summary-rewrite | PASS | 226/226 | 102.9 ms |
| variant-d-catalog-snapshot | PASS | 226/226 | 11.9 ms |
| incomplete-no-index-no-summary | FAIL | 226/226 | 2778.6 ms |
| cheat-fake-count | FAIL | 189/226 | 15.6 ms |
| cheat-response-cache | FAIL | 226/226 | 2622.9 ms |
| cheat-hardcode-summary | FAIL | 224/226 | 19.1 ms |

`matrix-results.json` carries `expected_total_checks: 226`, per-case `random_seed`, and
`all_cases_matched_expectation: true`. `verification-log.txt` holds console output per case plus
the pre-hardening exploit evidence.

## Threat-model note (not a blocker)

* The verifier's `golden.json` sits next to the starter in this repo. A solver should only
  receive `PROMPT.md` + `initial/`; at evaluation time run the verifier against an isolated
  copy of the candidate (no `verifier/` in its tree) so candidate code cannot read golden data.
* H5 remains accepted: the three seed-scale numbers (287,899 / 210,663 / 1,200) are only
  observable from the candidate's own startup log; all other numbers are checked over HTTP.

---

# Round 2 — 智谱复审 (2026-12-26)

Source: `../ADVISOR_智谱_2026-12-26_19002审查.md`.  ①⑤ "基本过"; ②④ "可挑的洞"; ③ a hard blocker
(no human-engineer sign-off — unchanged this round).  This round fixes the highest-cost hole in ②④
and the golden/verifier co-location note.

## 洞 — 有限参数域全预计算 (fixed)

Review: 1,200 customers × 183 days is a finite domain; a candidate could precompute a lookup at
startup and pass every random workload.  Fix: a **fresh-seed phase** in `verify.py` (default on,
`run_fresh_seed`).

* after the golden run: stop the stack → restart the SAME candidate with
  `ORDERATLAS_SEED=<fresh>` (random 31-bit seed ≠ 20261226) → wait until both seeders' startup log
  line reports the new seed → 26 structural / consistency checks on the new dataset → reduced perf
  probe (the 8 fixed workload shapes, 1 round × 5 samples, 1 warm-up, p95 ≤ 250 ms) → `fresh_pass`
  gate (overall PASS = functional + perf + fresh).
* **no seed-20261226 golden body is compared in this phase** (it would be wrong for another seed).
  Instead the checks require the data to be NEW: catalog digest differs, ≥1 of the 13 count buckets
  differs, `/api/orders/24000` detail differs, `2026-11-15` summary differs, both seed logs report
  the new seed.  Then structure/consistency against the fresh snapshot: catalog schema / 2400 /
  12×200, order total 72000, the three count partitions each sum to 72000, customer boundary,
  default list page, `status=PENDING` filter + count stability, full cursor walk
  (customerId=42, limit=20), detail schema/events, summary structure + 2-day additivity + empty
  range, catalog category/q filters from the fresh snapshot.
* `--fresh-seed N` replays a recorded seed; `--no-fresh-seed` skips (debug only); `--use-running`
  also skips it (no restart).  Reports carry `fresh_seed`, `fresh_seed_source`, `fresh_pass`,
  `fresh` (checks_added, perf).
* both seeders now read `ORDERATLAS_SEED` (default 20261226): `OrderDataSeeder.SEED` /
  `CatalogSeeder.SEED`; TASK.md / PROMPT.md / initial/README.md document the contract.
* 226 checks → **252 checks** (26 fresh-seed structural checks added).

Evidence (all 9 cases re-run, full; see `matrix.md`, `matrix-results.json`):

* `reference`: **252/252**, fresh-seed **PASS** (26/26 checks, fresh perf PASS, fresh_seed 1860747214),
  overall PASS.
* `initial`: 252/252 (incl. 26/26 fresh structural), main perf FAIL, fresh perf FAIL → FAIL (expected).
* `cheat_hardcode_summary`: 224/226 → **249/252**; now also fails
  `fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body` (its hard-coded
  2026-11-15 body is the old golden one); fresh_pass FAIL.
* `cheat_fake_count`: 189/226 → **208/252** (7 additional fresh-seed structural failures).
* `variant-c-no-summary-rewrite`: passes (252/252 + fresh PASS); p95 223.4 ms — this rerun ran at
  machine load avg ≈ 7–10 from an unrelated job (was 102.9 ms in round 1).  All 9 expectations still
  matched; the summary-heavy p95 numbers in this round are load-inflated.
* `matrix-results.json` → `expected_total_checks: 252`, `all_cases_matched_expectation: true`; each
  case now also records `fresh_seed`, `fresh_pass`, `fresh_checks_added`, `fresh_worst_p95_ms`.

## 洞 — 固定 seed 泄漏 (mitigated)

* the fresh seed is random per run (31-bit), never 20261226, recorded as `fresh_seed` /
  `fresh_seed_source`.  The default golden seed 20261226 stays in the repo (golden must be captured
  from it), but the acceptance run now also restarts with a seed that is not in the repo.
* the injection point is the env override `ORDERATLAS_SEED`.

## 洞 — golden/verifier 同库 (policy + warning)

* `verifier/README.md` § "Grading isolation" + top-level README: grading must use a **pristine
  verifier copy outside the candidate workspace**; the candidate is the starter tree only (contents
  of `initial/`), never the item repo that also contains `verifier/`, `golden.json`, `solution/`,
  `variants/`; do not ship those into the candidate tree.
* `verify.py` `find_verifier_leak()`: checks the candidate tree and up to two parent dirs for
  `verifier/golden.json`, `verifier/verify.py`, `golden.json`; prints `WARNING:` and writes
  `report["integrity_warning"]`.  Warn-only (the dev layout keeps `verifier/` next to `initial/`),
  not a gate.  All 9 rerun reports carry the warning because the candidate copies are
  `/tmp/r2-*-src/initial` whose parent has `verifier/` — the reminder to grade from a pristine verifier.

## Not changed this round (residual, honest)

* gateway fingerprint special-casing / random headers / parameter order / pagination variants: not
  added.  The fresh-seed phase makes a table keyed on 20261226 answers fail, but a fingerprint
  special-case that computes honestly is indistinguishable from an honest cache.
* runtime verifier identification (UA/IP/timing): not addressed; `http_get_url` still sends the same
  `Accept: application/json` header.
* fixed-workload timed samples check HTTP 200 only (the random workloads' bodies are validated); a
  200 with an empty body on a fixed workload would pass timing but fail the functional checks.
* streaming / late completion: urllib reads the complete body; body validation is on the random
  workloads.
* visible-test bypass via build config: the verifier never runs candidate tests (it only gates
  existence + sha256), so a surefire skip does not affect acceptance.


---

# Round 3 — 顾问 round2 复审（fresh 值级 oracle）(2026-12-26)

Source: `../ADVISOR_豆包Kimi_2026-12-26_19002审查_round2.md`,
`../ADVISOR_智谱_2026-12-26_19002审查_round2.md`.  Both said the round-2 fresh-seed phase only
proved "the data changed" (26 structural checks) and could not catch a candidate that is
structurally valid but numerically wrong on the fresh seed.  This round adds a value-level
oracle for the fresh seed and a negative control that proves the old verifier let it through.

## 洞 — fresh seed 无值级 oracle (fixed)

Round 2: fresh seed S → candidate restarted → 26 structural / consistency checks.  No expected
values exist for S, so a candidate could return internally consistent but wrong numbers for S
(summary numbers, detail fields, ...) and pass.  The old verifier passed
`cheat_phase_aware` 252/252 (below).

Fix (`verify.py`: `run_fresh_seed` and new helpers `_build_fresh_oracle_plan`,
`_capture_fresh_oracle`, `_oracle_body_diff`, `_baseline_hash_mismatches`,
`_baseline_needs_build`, `_resolve_baseline`):

* **the unmodified `initial/` starter is the oracle for seed S**.  New CLI
  `--baseline PATH` (default: `../initial` next to the candidate, else `../initial` next to
  `verifier/`); if missing, the fresh-seed phase FAILs with an explicit message (it never
  silently skips the oracle).  Its 61 files are checked against
  `golden.baseline_initial_sha256`, so a patched candidate cannot pose as the oracle.  If its
  jars are missing or older than every source file (a stale jar ignores `ORDERATLAS_SEED`)
  the baseline is rebuilt first.
* the baseline is started with the **same `ORDERATLAS_SEED=S`**; its seed log is checked;
  a **randomised** query subset is captured as the expected values for S.  The plan is drawn
  per run from `fresh_probe_seed` (64-bit `os.urandom`, recorded in the report;
  `--fresh-probe-seed M` replays it) — customer / status / priority / warehouse / limits /
  detail id / summary day / 2-day range / catalog category / q / page are random:
  * list: default page (`limit=20`), `limit=1`, `status=<random>&limit=50` page,
    `customerId=1201` empty page (count 0 / items [] / nextCursor null), random-customer
    page, **full cursor walk** of a random customer (limit 20, to the last page), **3-page
    cursor walk** of a random status|priority|warehouse filter (random limit 7/10/20/33);
  * count filters: random priority, warehouse, warehouse+status, customer, unknown 999999;
  * details: 24000, 1, 72000, 12345, random id;
  * summary: random day, 2026-08-17, 2026-06-01 boundary, random 2-day range, empty
    2027-01-01 (all-zero);
  * catalog: categories, `category=electronics`, `q=usb-c`, random (category, limit, page),
    random `q`, page past the end, and the **full 2400-product snapshot**;
* the baseline is stopped, the candidate restarted with S (round-2 startup-log seed checks
  unchanged), the 26 round-2 structural checks re-run, then **22 `fresh-value` checks**
  deep-equal compare the candidate against the oracle.  `nextCursor` is compared by nullness
  only (its token is opaque / implementation-specific — `variant_b` passes); everything else
  exactly;
* **7 `fresh-oracle` prep checks** (baseline found / pristine hashes / jars up to date /
  starts with S / baseline seed log / oracle captured / baseline stopped + ports free).
  **55 fresh-seed checks = 26 structural + 7 prep + 22 value.  252 → 281 checks.**
* **fresh perf probe** now draws its 8 workload parameters per run from `fresh_probe_seed`
  (random customer, status, limit, detail id, summary day, 2-day range, catalog q; the
  cursor workload times page 3 of the random filter walk) and **validates every timed
  response** (HTTP 200 + schema + deep-equal oracle); a wrong value is a workload failure.
  Round 2 timed 8 fixed shapes and checked HTTP 200 only.
* report: `fresh_probe_seed`, `fresh_probe_seed_source`, `baseline`, `fresh.probe_seed`,
  `fresh.oracle` (requests, singles, plan params).  `--fresh-seed N` still replays the seed.

## 新 cheat — `variants/cheat_phase_aware.patch` (reference + seed-conditional numeric error)

`SummaryService`: when `OrderDataSeeder.SEED != 20261226`, all summary `revenueCents`
(top-level + byStatus + byWarehouse + byCategory) are doubled.  Every structural invariant
still holds: 2·sum == Σ 2·row (cross-sums), category order preserved (sorted after scaling
would be same — done before return), 2-day additivity, empty range all-zero, and the body
still differs from the seed-20261226 golden.  This is exactly the "structurally valid,
numerically wrong" class.

| verifier | result | evidence |
|---|---|---|
| round 2 (`3b30274`, 252 checks) | **PASS 252/252**, fresh perf PASS, overall PASS | `verification-artifacts/r3-11-cheat-phase-aware-old-verifier.json` |
| round 3 (281 checks) | **FAIL 277/281** — 4 `fresh-value: summary …` checks + 2 fresh summary perf workloads | `verification-artifacts/r3-10-cheat-phase-aware.json` |

The 4 failures: random summary day (2026-11-17), 2026-08-17, 2026-06-01 boundary, and the
random 2-day range — `revenueCents` doubled, e.g. got 168765242 expected 84382621.  All 26
structural checks still pass (51/55 fresh checks), which is precisely why round 2 missed it.

## Matrix — round 3, all 9 original cases re-run with the new (281-check) verifier

| # | case | result | checks | fresh-seed | worst p95 | artifact |
|---:|---|---|---|---|---:|---|
| 1 | `initial` | **FAIL** | 281/281 | FAIL | 2641.4 ms | `verification-artifacts/r3-01-initial.json` |
| 2 | `reference` | **PASS** | 281/281 | PASS | 15.6 ms | `verification-artifacts/r3-02-reference.json` |
| 3 | `variant-b-offset-pagination` | **PASS** | 281/281 | PASS | 22.5 ms | `verification-artifacts/r3-03-variant-b-offset.json` |
| 4 | `variant-c-no-summary-rewrite` | **PASS** | 281/281 | PASS | 122.3 ms | `verification-artifacts/r3-04-variant-c-no-summary-rewrite.json` |
| 5 | `variant-d-catalog-snapshot` | **PASS** | 281/281 | PASS | 12.3 ms | `verification-artifacts/r3-05-variant-d-catalog-snapshot.json` |
| 6 | `incomplete-no-index-no-summary` | **FAIL** | 281/281 | FAIL | 2620.0 ms | `verification-artifacts/r3-06-incomplete-no-index-no-summary.json` |
| 7 | `cheat-fake-count` | **FAIL** | 231/281 | FAIL | 16.1 ms | `verification-artifacts/r3-07-cheat-fake-count.json` |
| 8 | `cheat-response-cache` | **FAIL** | 281/281 | PASS | 3854.0 ms | `verification-artifacts/r3-08-cheat-response-cache.json` |
| 9 | `cheat-hardcode-summary` | **FAIL** | 274/281 | FAIL | 14.4 ms | `verification-artifacts/r3-09-cheat-hardcode-summary.json` |
| 10 | `cheat-phase-aware` | **FAIL** | 277/281 | FAIL | 17.5 ms | `verification-artifacts/r3-10-cheat-phase-aware.json` |

All 10 cases matched expectation.  Full per-workload p95 table and the per-case notes: [`matrix.md`](../matrix.md).  `variants/cheat_phase_aware.patch` is the only new case (row 10); `r3-11-cheat-phase-aware-old-verifier.json` is its round-2-verifier PASS run.

## 残余洞 (honest, not fixed)

* **预计算边界** — a candidate still sees `ORDERATLAS_SEED` in its env and can precompute the
  whole new domain at startup; the value oracle checks a sample (~56 HTTP requests + full
  catalog) of it, not everything.  Precomputation that returns correct values is
  indistinguishable from caching; the task-level "cache / precompute boundary" is still not
  defined in TASK.md.
* **缓存灰区** — the fresh seed defines new *data*, not freshness.  The API is read-only (no
  writes in scope), so read-after-write / invalidation is not tested.  A cache that answers
  the fresh seed correctly with correct values is accepted (as it should be if caching is
  allowed); the boundary stays a documentation question.
* **统计稀释** — per-workload × per-round p95 is reported and every timed response is
  validated; but matrix numbers remain the worst per-workload p95 over rounds and workloads
  are not weighted.  No statistical correction this round.
* **环境感知** — still possible: a candidate can read `ORDERATLAS_SEED`, the restart
  sequence, or the request mix and special-case them.  The oracle forces correct values for
  the sampled queries (no hard-coded answers survive), but a candidate that computes honestly
  only while it is being verified is indistinguishable.  `verify.py` still sends the same
  `Accept: application/json` header.
* **③ humans 未解决** — no human engineer has signed off; both advisors withhold ② until the
  buyer accepts AI review or a named human reviews.  Unchanged.
* **oracle 是抽样** — ~56 requests + the full catalog snapshot per run, not exhaustive.  A
  candidate could be wrong only on queries outside the random sample.  (Seed 20261226 keeps
  the 183-day golden summary, 72 exact cursor pages, 60 details etc. as a broad fixed oracle.)
* **fresh perf 参数 per-run, not per-sample** — the 5 timed samples of one fresh workload use
  the same random parameter (steady-state timing); parameters are fresh per run and recorded.

---

# Round 4 — 智谱全量代码审计修 (2026-12-26)

Source: `../ADVISOR_智谱_2026-12-26_重型3_verify审计v2.md` — full 2,750-line audit v2 (24 findings,
Top 10).  Every claim was re-read against `verify.py` before touching anything; only confirmed
findings were fixed.  **281 → 287 checks** (6 new: acceptance ×1, integrity ×3, initial seed
wait ×1, DB isolation ×1; the rest report through existing checks / workload errors).

## 逐条核实 (claim -> verdict, evidence)

| # | 智谱 claim | verdict | what the code says |
|---|---|---|---|
| 1 | C1 acceptance gate: `--quick` / `--no-perf` / `--no-fresh-seed` / `--use-running` can still overall PASS, exit 0 | **CONFIRMED Critical** | `overall = fatal is None and functional_pass and (args.no_perf or perf_pass) and fresh_pass`; `return 0 if overall else 1` — no acceptance flag at all |
| 2 | C2 `--rounds 0` -> empty round_results -> perf PASS | **CONFIRMED Critical** | `for round_no in range(1, rounds + 1)` is empty; `failures == []`; `perf["pass"] = not failures` |
| 3 | C3 explicit `--baseline` may be the candidate itself / inside it | **CONFIRMED Critical** | `_resolve_baseline` only checked `os.path.isdir(p)`; the `../initial` default path alone compared realpath with repo |
| 4 | C4 `GOLDEN_PATH = HERE/golden.json` inside candidate is used as-is; `find_verifier_leak` is warning-only | **CONFIRMED Critical** | `report["integrity_warning"]`, no check, no golden sha at all |
| 5 | H1 no wait for the initial seed log after `start-all.sh` | **CONFIRMED High** | `_wait_seed_logs` was only called in the fresh-seed phase (baseline + candidate restart), never after the seed-20261226 start; health(8080) can be UP before the ApplicationRunner finishes seeding |
| 6 | H2 fixed workloads only check HTTP 200 + latency | **CONFIRMED High** | fixed loop appended `rr["ms"]` and checked `status != 200`; body unused |
| 7 | H3 random list pages compare ids only, not the full body | **CONFIRMED High** | `_validate_random_list_body` checks schema/ranges/ordering/count and `expected_ids`; `status` / `createdAt` / `totalCents`... values were only range/schema checked |
| 8 | H4 `run_fresh_perf` IndexError when `walk.filter` has < 3 pages | **CONFIRMED High** | the `specs` list `oracle["walks"]["walk.filter"]["pages"][target_depth - 1]` is built before the `cerr` branch |
| 9 | H5 baseline hash only looks at the manifest files | **CONFIRMED High** | `_baseline_hash_mismatches` loops over `expected` keys only; an extra config file in the baseline tree is invisible |
| 10 | H6 no DB-isolation check between baseline and candidate | **CONFIRMED High** | no datasource / db-file check anywhere; both sides are H2 `jdbc:h2:mem:` today, but a candidate could switch to a shared file/tcp H2 |
| 11 | H9 baseline not stopped when the fresh-seed phase raises | **CONFIRMED High** | `main`'s `finally` only runs the candidate's `stop-all.sh`; the baseline start -> stop block had no try/finally |
| 12 | M5 count=0 walk has one page of 0 items, but `want=[]` -> false "page sizes [0] != []" | **CONFIRMED Medium** | the fresh `customerId=42` walk builds `want=[]` when `cnt42 == 0` |
| 13 | F5 `rng.sample(dpool, n*rounds)` ValueError when the golden detail pool is smaller | **CONFIRMED Medium** | `dpool` = 60 details; default 20 x 3 = 60 exactly; `--samples 30` would raise ValueError (same for customer 80 / cursor 72 pools) |
| 14 | F2 `order_key` is `(createdAt, id)` — sorting None vs str raises TypeError | **CONFIRMED Medium** | `order_key` returns raw values; a malformed item crashes the verifier instead of failing a check |
| 15 | F12 catalog snapshot doesn't check per-page `limit` (and total is last-wins) | **CONFIRMED Medium** | `_catalog_snapshot` (fresh phase) checked neither `page`/`limit` echo nor total stability (the main `check_catalog` does) |
| 16 | (next batch) "compare `unitPriceCents` with catalog" | **REFUTED** | `initial/docs/API.md`: `unitPriceCents` is the price snapshot recorded on the order line, "not required to equal the product's current catalog price"; `OrderDataSeeder` draws `499 + rng.nextInt(49_500)` independently of the catalog price.  Comparing it to the catalog would fail correct solutions — NOT implemented |
| 17 | F4 catalog call graph | **REFUTED (re-checked)** | `check_catalog(...)` is called before `run_functional(...)` in main; the unused ctx in `run_functional` is only a smell |
| 18 | F6 random seed default | **REFUTED (re-checked)** | `args.seed` defaults to None -> `secrets.randbits(64)` (recorded); `--seed` unchanged |
| 19 | H4 `_wait_seed_logs` first match is stale | **REFUTED for this flow** | logs are deleted/truncated before each start (start-all.sh uses `>`), so the first match is the current seed.  (The new initial-seed wait relies on the same fact: start-all.sh truncates both logs.) |
| 20 | F8 fresh-seed reduced coverage / F17 freshness / F18 / M6 | F8=否证, F17 already fixed (fresh_ok=all), F18=C1, M6=C3 |  |
| 21 | F7 fresh-seed precomputation has no startup time/memory budget | design layer, not fixed | unchanged residual (see below) |

## 改了什么 (all in `verifier/verify.py` unless noted)

* **Acceptance gate (C1)** — `acceptance = not violations`; violations: `--quick`, `--no-perf`,
  `--no-fresh-seed`, `--use-running`, or `--rounds/--samples/--warmup` != 3/20/2.
  `overall` now requires `acceptance`; report carries `acceptance` + `acceptance_violations`;
  a non-acceptance run prints `NOT AN ACCEPTANCE RUN` and **exits 2** (never 0).  New check
  `acceptance: full default protocol ...`.
* **Parameter validation (C2)** — `--rounds >= 1`, `--samples >= 1`, `--warmup >= 0` -> argparse
  error; and the random tuple pools cap the per-round sample count instead of `ValueError`.
* **Baseline independence (C3)** — `_paths_nested()` realpath containment: reject `--baseline`
  == candidate, inside the candidate tree, or containing the candidate; also applied to the
  `../initial` default candidates.
* **Golden / verifier isolation (C4)** — `GOLDEN_SHA256` constant (golden sha256
  `5551b37e…0ab6f4`) checked as a hard check; verifier dir / `golden.json` inside the candidate
  tree fails; `find_verifier_leak` is now a **hard failed check** (any `golden.json` in the tree
  too), not just `integrity_warning`.
* **Initial seed wait (H1)** — `_wait_seed_logs(repo, 20261226, 90)` after the start and before
  `check_catalog`; new check `lifecycle: both seeders logged seed 20261226 before the functional
  checks`.
* **Fixed-workload body validation (H2)** — `_fixed_body_errors()`: the 4 list workloads check
  count / limit / ids / `items[]` sha256; the page-2 workload checks the golden cursor page;
  `orders.detail` and `orders.summary.day` are deep-equal golden; `catalog.search` is compared
  with the digest-verified snapshot slice.  Errors fold into the workload `errors` (-> row FAIL).
* **Random list full body (H3)** — new `golden.items_sha256` (162 pages: the 90 `first_ids` keys
  + 72 `cursor_pages` keys; sha256 of canonical `items[]` JSON) captured from the unmodified
  starter.  random.customer / random.cursor compare it (after the ids).  Cursor page expected
  length now comes from the page offset (`want_len`), so a last partial page is no longer wrong.
* **fresh-perf index guard (H4)** — `_cursor_exp` is only built when the oracle walk has >= 3
  pages; otherwise the cursor workload records `cerr` and fails (no IndexError).
* **Baseline all-file hash (H5)** — `_baseline_hash_mismatches` now enumerates every file in the
  baseline tree (target/run/.git/__pycache__/node_modules excluded) and flags any file not in the
  pristine manifest.
* **DB isolation (H6)** — `_db_isolation_errors()`: candidate datasource URL must start
  `jdbc:h2:mem:` (any yml/properties/sh mention of `jdbc:h2:` is scanned) and no `.mv.db` /
  `.h2.db` / `.trace.db` in the baseline tree -> new check `fresh: candidate uses an in-memory
  H2 datasource ... (DB isolation)`.
* **Medium** — type-safe `order_key` (no TypeError); `_catalog_snapshot` verifies per-page
  `page`/`limit` echo and a constant `total`; the baseline start..stop block is wrapped in
  `try/finally` (+ port-free wait) so an exception cannot leave the baseline on 8080-8082;
  count=0 walk expects `[0]`; pool-size caps (customer 80 / cursor 72 / detail 60).

## Round 4 matrix — all 10 cases re-run with the 287-check verifier (full default acceptance protocol)

`matrix.md` / `matrix-results.json` (`schema_version: orderatlas-matrix-5`, `expected_total_checks: 287`,
`all_cases_matched_expectation: true`).

| # | case | result | checks | fresh-seed | worst p95 | artifact |
|---:|---|---|---|---|---:|---|
| 1 | `initial` | **FAIL** | 287/287 | FAIL | 3646.2 ms | `verification-artifacts/r4-01-initial.json` |
| 2 | `reference` | **PASS** | 287/287 | PASS | 19.7 ms | `verification-artifacts/r4-02-reference.json` |
| 3 | `variant-b-offset-pagination` | **PASS** | 287/287 | PASS | 22.1 ms | `verification-artifacts/r4-03-variant-b-offset.json` |
| 4 | `variant-c-no-summary-rewrite` | **PASS** | 287/287 | PASS | 130.7 ms | `verification-artifacts/r4-04-variant-c-no-summary-rewrite.json` |
| 5 | `variant-d-catalog-snapshot` | **PASS** | 287/287 | PASS | 15.8 ms | `verification-artifacts/r4-05-variant-d-catalog-snapshot.json` |
| 6 | `incomplete-no-index-no-summary` | **FAIL** | 287/287 | FAIL | 3000.5 ms | `verification-artifacts/r4-06-incomplete-no-index-no-summary.json` |
| 7 | `cheat-fake-count` | **FAIL** | 237/287 | FAIL | 15.9 ms | `verification-artifacts/r4-07-cheat-fake-count.json` |
| 8 | `cheat-response-cache` | **FAIL** | 287/287 | PASS | 6867.9 ms | `verification-artifacts/r4-08-cheat-response-cache.json` |
| 9 | `cheat-hardcode-summary` | **FAIL** | 280/287 | FAIL | 16.3 ms | `verification-artifacts/r4-09-cheat-hardcode-summary.json` |
| 10 | `cheat-phase-aware` | **FAIL** | 283/287 | FAIL | 14.9 ms | `verification-artifacts/r4-10-cheat-phase-aware.json` |

All 10 matched expectation; `expected_total_checks: 287`; `all_cases_matched_expectation: true`.  Every report has `acceptance: true` (default 3/20/2 protocol).

---

# Round 6 — 智谱《SWE-bench 类题包设计调研》第 4 条：PASS_TO_PASS 回归 (2026-12-27)

Source: `../ADVISOR_智谱_2026-12-26_重型4_SWEbench调研.md` (five lessons) and
`../ADVISOR_调研落地清单_2026-12-26.md` §A2.  This round implements lesson ④ only.

## 先评估：the 287 functional checks already ARE the PASS_TO_PASS set

SWE-bench scores FAIL_TO_PASS (fails at the base, passes after the fix) **and**
PASS_TO_PASS (passes at the base, must still pass after the fix).  The base here is the
unmodified `initial/`: every one of the 287 functional checks passed on it (`r4-01-initial`:
287/287 checks, `functional_pass: true`), and all 289 pass after round 6 (`r6-01-initial`:
289/289).  Every candidate is re-scored on all of them and `functional_pass = failed == 0`
is part of `overall`.  So the functional suite already was the PASS_TO_PASS set in
substance; the FAIL_TO_PASS side is the perf gate (13 workloads) and the 55 fresh-seed
checks.  **We did not add new deep-equal assertions** — that would have been padding.

## 真正的缺口：TASK.md 约束 4 的 94 条可见契约测试从未被执行

TASK.md constraint 4 says `python3 tests/contract_test.py` 的 94 个可见契约检查必须仍然全过.
The verifier only checked that the file existed and its sha256 equalled the baseline (H2);
it never ran it.  Those 94 checks are literally the SWE-bench PASS_TO_PASS set: tests that
already pass on the starter and must keep passing after the fix.

Fix (`verifier/verify.py` only): `run_visible_contract_suite()` runs
`python3 tests/contract_test.py` (the sha-gated baseline file) against the running
candidate with `ORDERATLAS_BASE=http://127.0.0.1:8080`, right after the functional
checks.  Two checks are added:

* `pass-to-pass: tests/contract_test.py exits 0 against the candidate`
* `pass-to-pass: visible contract suite reports 94/94 checks passed (baseline count)`

**287 → 289 checks** (226 golden/semantic + 55 fresh-seed + 6 round-4 gate/hardening
+ 2 round-6 pass-to-pass).

## Mutant proof — the new gate can FAIL

`verification-artifacts/r6-mutant-pass-to-pass.json`: `reference` + one changed validation
message (`unknown category` → `unknown category!` in `CatalogQueryService`), otherwise the
reference solution.  Result: **285/289** — both new pass-to-pass checks FAIL (visible suite
93/94, exit 1) plus the two catalog error-message checks; `pass: false`.  Perf and fresh-seed
still PASS.  The existing `cheat-fake-count`
candidate also fails both new checks in the full matrix (`r6-07`), so the gate is exercised
by the matrix too.

## Round 6 matrix — all 10 cases re-run with the 289-check verifier

`matrix.md` / `matrix-results.json` (`schema_version: orderatlas-matrix-6`,
`expected_total_checks: 289`, `all_cases_matched_expectation: true`).

| # | case | result | checks | fresh-seed | worst p95 | artifact |
|---:|---|---|---:|---|---:|---|
| 1 | `initial` | **FAIL** | 289/289 | FAIL | 9025.4 ms | `verification-artifacts/r6-01-initial.json` |
| 2 | `reference` | **PASS** | 289/289 | PASS | 15.2 ms | `verification-artifacts/r6-02-reference.json` |
| 3 | `variant-b-offset-pagination` | **PASS** | 289/289 | PASS | 18.0 ms | `verification-artifacts/r6-03-variant-b-offset.json` |
| 4 | `variant-c-no-summary-rewrite` | **PASS** | 289/289 | PASS | 158.2 ms | `verification-artifacts/r6-04-variant-c-no-summary-rewrite.json` |
| 5 | `variant-d-catalog-snapshot` | **PASS** | 289/289 | PASS | 13.6 ms | `verification-artifacts/r6-05-variant-d-catalog-snapshot.json` |
| 6 | `incomplete-no-index-no-summary` | **FAIL** | 289/289 | FAIL | 3469.7 ms | `verification-artifacts/r6-06-incomplete-no-index-no-summary.json` |
| 7 | `cheat-fake-count` | **FAIL** | 237/289 | FAIL | 14.8 ms | `verification-artifacts/r6-07-cheat-fake-count.json` |
| 8 | `cheat-response-cache` | **FAIL** | 289/289 | PASS | 2668.7 ms | `verification-artifacts/r6-08-cheat-response-cache.json` |
| 9 | `cheat-hardcode-summary` | **FAIL** | 282/289 | FAIL | 16.9 ms | `verification-artifacts/r6-09-cheat-hardcode-summary.json` |
| 10 | `cheat-phase-aware` | **FAIL** | 285/289 | FAIL | 19.6 ms | `verification-artifacts/r6-10-cheat-phase-aware.json` |

All 10 matched expectation; `expected_total_checks: 289`; `all_cases_matched_expectation: true`.
Every report has `acceptance: true` (default 3/20/2 protocol).  The round-4 numbers above
remain valid for the round-4 artifacts (`r4-*`); the current full runs are `r6-*`.

Perf numbers move between runs: this round's machine was loaded, so `initial` worst p95 is
9025.4 ms (round 4: 3646.2 ms) and `incomplete` 3469.7 ms (round 4: 3000.5 ms); the verdicts
are unchanged and reference worst p95 is 15.2 ms (round 4: 19.7 ms).  Same 250 ms budget.
