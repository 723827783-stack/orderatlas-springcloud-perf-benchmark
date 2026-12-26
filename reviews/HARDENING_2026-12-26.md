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
