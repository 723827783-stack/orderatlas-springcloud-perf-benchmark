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
