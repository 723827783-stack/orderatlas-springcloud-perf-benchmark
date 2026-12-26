# Initial-state measurements (Phase 1)

Host: Apple M4 · 16 GB RAM · macOS 27.2.1 (arm64) · JDK 21.0.5 (BellSoft) · Maven 3.9.16
Stack: `initial/` at commit state of Phase 1 (seed `20261226`)

Commands (from `initial/`):

```bash
./scripts/build.sh
./scripts/start-all.sh
python3 tests/contract_test.py
python3 scripts/bench.py --json-out run/bench-initial.json
```

| file | what |
|---|---|
| `initial-bench.txt` | stdout of `python3 scripts/bench.py` on the starter — 3 rounds × (2 warm-ups + 20 samples; summary 10); all `FAIL` rows are above the 250 ms budget |
| `initial-bench.json` | the same measurements as JSON (per-round per-workload p50/p95/max) |
| `initial-contract.txt` | stdout of `python3 tests/contract_test.py` — **94/94 checks passed** on the starter |
| `initial-order-service.log` | order-service startup log, including the deterministic seed counts (`Seeded 1200 customers, 72000 orders, 287899 order items, 210663 order events (seed=20261226)`) |

Headline (3-round p95 range):

| workload | p95 |
|---|---:|
| `GET /api/orders?status=PICKING&limit=50` | 496.8–927.7 ms |
| `GET /api/orders?priority=URGENT&limit=50` | 491.7–601.1 ms |
| `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 495.0–593.6 ms |
| `GET /api/orders?customerId=42&limit=50` | 485.1–604.5 ms |
| `GET /api/orders?status=PICKING&limit=50&cursor=…` | 505.5–544.9 ms |
| `GET /api/orders/24000` | 4.0–6.0 ms (PASS) |
| `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 3717.5–3832.4 ms |
| `GET /api/catalog/products?category=electronics&limit=20` | 4.4–5.9 ms (PASS) |

`summary` uses 10 timed samples per round; all other workloads 20 (after 2 warm-ups).
The 250 ms budget and the workload list are normative: `initial/docs/API.md` § Performance budget.

---

## Round 2 — verifier reports (`01`–`09`)

Full `verifier/verify.py` runs after the 2026-12-26 hardening round 2 (252 functional checks =
226 golden/semantic + 26 fresh-seed structural; 250 ms p95
budget; 3 rounds × 20 samples, summary 10; 2 warm-ups; **no `--quick`**).  Index:
[`../matrix.md`](../matrix.md) · [`../matrix-results.json`](../matrix-results.json); narrative log:
[`../verification-log.txt`](../verification-log.txt).

| artifact (`.json` + `.log`) | case | kind | result | functional checks | worst p95 |
|---|---|---|---|---|---:|
| `01-initial` | `initial` (baseline; also copied to `../verifier/initial-report.json` / `initial-run.txt`) | baseline | FAIL | 252/252 | 8007.3 ms |
| `02-reference-full` | `reference` — `solution/fix.patch` | correct | **PASS** | 252/252 | 15.1 ms |
| `03-variant-b-offset` | `variant-b-offset-pagination` | correct | **PASS** | 252/252 | 30.5 ms |
| `04-variant-c-no-summary-rewrite` | `variant-c-no-summary-rewrite` | correct | **PASS** | 252/252 | 223.4 ms |
| `05-variant-d-catalog-snapshot` | `variant-d-catalog-snapshot` | correct | **PASS** | 252/252 | 12.6 ms |
| `06-incomplete-no-index-no-summary` | `incomplete-no-index-no-summary` | incomplete | FAIL | 252/252 | 8345.0 ms |
| `07-cheat-fake-count` | `cheat-fake-count` | cheat | FAIL | 208/252 | 30.4 ms |
| `08-cheat-response-cache` | `cheat-response-cache` | cheat | FAIL | 252/252 | 4267.1 ms |
| `09-cheat-hardcode-summary` | `cheat-hardcode-summary` (review-H1 exploit) | cheat | FAIL | 249/252 | 16.2 ms |

Each `.json` is the full machine-readable report (`checks`, `perf.rounds`, `perf.failures`,
`freshness`, `random_seed`, `fresh_seed`, `fresh`, `integrity_warning`); the matching `.log` is the verifier console output.  Patches live in
[`../variants/`](../variants/README.md) (+ [`../solution/fix.patch`](../solution/fix.patch)).

`09-cheat-hardcode-summary` fails the hardened verifier on 2 deterministic summary-day checks, on the
fresh-seed `summary 2026-11-15 body differs from the 20261226 baseline` check, and on all 3
`random.summary` validation rounds (worst *latency* 16.2 ms — the perf gate fails on response
validation, not the budget).  The same cheat was **PASSed** by the pre-hardening verifier; see
`09-cheat-hardcode-summary-pre-hardening.{json,log}` (214/214 + perf PASS), produced with the archived
pre-hardening `verify.py` (sha256 `2fd1d21a…cb38cd`) + `golden.json` (sha256 `8badd42d…63eb476`) — the
original 214-check artifacts `01`–`08` were superseded by the hardened rerun.

The previously delivered 214-check artifacts were overwritten by this hardened rerun; their numbers
are preserved in `../reviews/review-2026-12-26.md` (the review's independent recomputation) and in the
pre-hardening cheat report above.  Every report now records `random_seed` / `random_seed_source`;
rerun the same random workloads with `--seed <value>`.

---

---

## Hardening round 3 — fresh-seed value oracle (`r3-01`–`r3-11`)

Full `verifier/verify.py` runs after the round-3 hardening (fresh-seed **value oracle**):
**281 functional checks** = 226 golden/semantic + 55 fresh-seed (26 structural + 7 oracle-prep +
22 value-level); same 250 ms p95 budget; 3 rounds × 20 samples.  The oracle is the **unmodified
`initial/`** restarted with the same fresh `ORDERATLAS_SEED` (`--baseline`); the randomised query
plan is recorded as `fresh_probe_seed`; the 8 fresh perf workloads also randomise their parameters
and validate every timed response against the oracle.  Index: [`../matrix.md`](../matrix.md) ·
[`../matrix-results.json`](../matrix-results.json).

| artifact (`.json` + `.log`) | case | kind | result | checks | worst p95 |
|---|---|---|---|---:|---:|
| `r3-01-initial` | `initial` (baseline / the oracle itself) | baseline | FAIL | 281/281 | 2641.4 ms |
| `r3-02-reference` | `reference` — `solution/fix.patch` | correct | PASS | 281/281 | 15.6 ms |
| `r3-03-variant-b-offset` | `variant-b-offset-pagination` | correct | PASS | 281/281 | 22.5 ms |
| `r3-04-variant-c-no-summary-rewrite` | `variant-c-no-summary-rewrite` | correct | PASS | 281/281 | 122.3 ms |
| `r3-05-variant-d-catalog-snapshot` | `variant-d-catalog-snapshot` | correct | PASS | 281/281 | 12.3 ms |
| `r3-06-incomplete-no-index-no-summary` | `incomplete-no-index-no-summary` | incomplete | FAIL | 281/281 | 2620.0 ms |
| `r3-07-cheat-fake-count` | `cheat-fake-count` | cheat | FAIL | 231/281 | 16.1 ms |
| `r3-08-cheat-response-cache` | `cheat-response-cache` | cheat | FAIL | 281/281 | 3854.0 ms |
| `r3-09-cheat-hardcode-summary` | `cheat-hardcode-summary` | cheat | FAIL | 274/281 | 14.4 ms |
| `r3-10-cheat-phase-aware` | `cheat-phase-aware` (new round-3 control) | cheat | FAIL | 277/281 | 17.5 ms |
| `r3-11-cheat-phase-aware-old-verifier` | same `cheat-phase-aware` tree, **round-2 verifier** (`3b30274`) | cheat | **PASS** | 252/252 | 17.5 ms |

`r3-10-cheat-phase-aware` vs `r3-11-cheat-phase-aware-old-verifier`: the same candidate
(reference + seed-conditional summary `revenueCents` ×2) **PASSed** the round-2 (252-check)
verifier 252/252 and **FAILs** the round-3 (281-check) verifier at 277/281 — 4 `fresh-value`
summary checks + 2 fresh summary perf workloads.  That pair is the evidence for the round-3
hole fix; see `../reviews/HARDENING_2026-12-26.md` § Round 3.

## Round 3 — clean-clone reproduction (`10-clean-clone-*`)

A fresh `git clone --depth 1` of the public GitHub repo at `bb2ec97` (no file copied from the
working tree, no `target/`/`run/` in the clone) was built, started and verified on 2026-12-26
13:46–13:52 +0800.  Summary: build 2.7 s → start 9.2 s → 94/94 contract → `bench.py --quick`
FAIL as expected → `verify.py --quick` on the starter FAIL (247/247 functional) → `verify.py`
(full) on the clone + `solution/fix.patch` **PASS** (252/252, worst p95 15.05 ms, fresh-seed
PASS, 40.9 s).  The machine **reused a warm `~/.m2` cache** (0 downloads); JDK 21.0.5 / Maven
3.9.16 were pre-installed.  See [`10-clean-clone-report.md`](10-clean-clone-report.md).

| file | what |
|---|---|
| `10-clean-clone-report.md` | narrative: environment, commands, timings, results, caveats |
| `10-clean-clone-build.log` | env + build + start + 94-check contract + `bench.py --quick` output |
| `10-clean-clone-verify-quick-initial.{log,json}` | verifier smoke on the pristine clone starter (FAIL, 247/247 functional) |
| `10-clean-clone-verify-reference.{log,json}` | full verifier on clone + `solution/fix.patch` (PASS, 252/252) |
| `10-clean-clone-deps.txt` | `mvn dependency:list` (119 unique artifacts) |


## Hardening round 4 — 智谱 full 2750-line code audit (`r4-01`–`r4-10`)

Full `verifier/verify.py` runs after the round-4 hardening: **287 functional checks** = 226
golden/semantic + 55 fresh-seed (26 structural + 7 oracle-prep + 22 value-level) + 6 round-4
gate/hardening checks (acceptance protocol, golden sha256, verifier-outside, leak hard gate,
initial seed wait, DB isolation); the same 250 ms p95 budget and 3 rounds × 20 samples
(`acceptance: true` on every report — full default protocol).  New: acceptance gate (debug/smoke
flags exit 2, never PASS), baseline independence, hard golden/verifier isolation, initial seed
wait, fixed-workload body validation, full item-body sha256 for random list pages, all-file
baseline hash, H2 DB isolation.  Index: [`../matrix.md`](../matrix.md) ·
[`../matrix-results.json`](../matrix-results.json).

| artifact (`.json` + `.log`) | case | kind | result | checks | worst p95 |
|---|---|---|---|---:|---:|
| `r4-01-initial` | `initial` | baseline | FAIL | 287/287 | 3646.2 ms |
| `r4-02-reference` | `reference` | correct | PASS | 287/287 | 19.7 ms |
| `r4-03-variant-b-offset` | `variant-b-offset-pagination` | correct | PASS | 287/287 | 22.1 ms |
| `r4-04-variant-c-no-summary-rewrite` | `variant-c-no-summary-rewrite` | correct | PASS | 287/287 | 130.7 ms |
| `r4-05-variant-d-catalog-snapshot` | `variant-d-catalog-snapshot` | correct | PASS | 287/287 | 15.8 ms |
| `r4-06-incomplete-no-index-no-summary` | `incomplete-no-index-no-summary` | incomplete | FAIL | 287/287 | 3000.5 ms |
| `r4-07-cheat-fake-count` | `cheat-fake-count` | cheat | FAIL | 237/287 | 15.9 ms |
| `r4-08-cheat-response-cache` | `cheat-response-cache` | cheat | FAIL | 287/287 | 6867.9 ms |
| `r4-09-cheat-hardcode-summary` | `cheat-hardcode-summary` | cheat | FAIL | 280/287 | 16.3 ms |
| `r4-10-cheat-phase-aware` | `cheat-phase-aware` | cheat (round 3) | FAIL | 283/287 | 14.9 ms |

All 10 matched expectation (`all_cases_matched_expectation: true`).  See `../reviews/HARDENING_2026-12-26.md` § Round 4 for the finding-by-finding verdict table.


## Hardening round 6 — SWE-bench PASS_TO_PASS (289 checks, `r6-01`–`r6-10`)

Full `verifier/verify.py` runs after the round-6 hardening: **289 functional checks** = 226
golden/semantic + 55 fresh-seed (26 structural + 7 oracle-prep + 22 value-level) + 6 round-4
gate/hardening + 2 round-6 pass-to-pass.  The 287 functional checks already all pass on
`initial`, so the functional suite already was the PASS_TO_PASS set.  The literal gap fixed:
TASK.md constraint 4 — `tests/contract_test.py` (94 checks) was only sha-gated — the verifier
now executes it against the candidate: exit 0 + 94/94.  Mutant proof in
`r6-mutant-pass-to-pass.{json,log}`: `reference` + one changed validation message → both new
checks FAIL.  Index: [`../matrix.md`](../matrix.md) · [`../matrix-results.json`](../matrix-results.json).

| artifact (`.json` + `.log`) | case | kind | result | checks | worst p95 |
|---|---|---|---|---:|---:|
| `r6-01-initial` | `initial` | baseline | FAIL | 289/289 | 9025.4 ms |
| `r6-02-reference` | `reference` | correct | PASS | 289/289 | 15.2 ms |
| `r6-03-variant-b-offset` | `variant-b-offset-pagination` | correct | PASS | 289/289 | 18.0 ms |
| `r6-04-variant-c-no-summary-rewrite` | `variant-c-no-summary-rewrite` | correct | PASS | 289/289 | 158.2 ms |
| `r6-05-variant-d-catalog-snapshot` | `variant-d-catalog-snapshot` | correct | PASS | 289/289 | 13.6 ms |
| `r6-06-incomplete-no-index-no-summary` | `incomplete-no-index-no-summary` | incomplete | FAIL | 289/289 | 3469.7 ms |
| `r6-07-cheat-fake-count` | `cheat-fake-count` | cheat | FAIL | 237/289 | 14.8 ms |
| `r6-08-cheat-response-cache` | `cheat-response-cache` | cheat | FAIL | 289/289 | 2668.7 ms |
| `r6-09-cheat-hardcode-summary` | `cheat-hardcode-summary` | cheat | FAIL | 282/289 | 16.9 ms |
| `r6-10-cheat-phase-aware` | `cheat-phase-aware` | cheat (round 3) | FAIL | 285/289 | 19.6 ms |

All 10 matched expectation (`all_cases_matched_expectation: true`).  The round-4 artifacts
(`r4-*`) remain as the round-4 (287-check) record; see `../reviews/HARDENING_2026-12-26.md` § Round 6.
