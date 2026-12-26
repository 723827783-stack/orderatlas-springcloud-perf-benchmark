# Clean-clone reproduction — OrderAtlas (round 3 evidence)

A **fresh `git clone` of the public GitHub repository** was built, started and checked using only
the commands in `README.md` / `initial/README.md`.  This is the "clean checkout, one-command
start" evidence requested by the 2026-12-26 advisor reviews.  Run on **2026-12-26 13:46–13:52
+0800** by the authoring agent on the same Apple M4 that produced the other artifacts.

* Repository: <https://github.com/723827783-stack/orderatlas-springcloud-perf-benchmark>
* Cloned commit: **`bb2ec978ce7d6982880d7775530e4c33583748f9`** — the round-2 delivery commit
  (`docs: point BUYER_START_HERE at the round-2 delivery commit (252-check verifier)`), i.e. the
  exact state a buyer gets from `git clone` today.  The round-3 docs (`THIRD-PARTY-LICENSES.md`,
  this file) are a later commit and are **not** in the clone.
* Clone command: `git clone --depth 1 https://github.com/… orderatlas-springcloud-perf-benchmark.git`
  into a brand-new `/tmp/orderatlas-cleanclone-20261226-1352/repo` (13.9 s).  No file was copied
  from the working tree; after cloning, `git status --short` was empty and there was no `target/`
  or `run/` directory.
* Raw logs: [`10-clean-clone-build.log`](10-clean-clone-build.log),
  [`10-clean-clone-verify-quick-initial.log`](10-clean-clone-verify-quick-initial.log),
  [`10-clean-clone-verify-reference.log`](10-clean-clone-verify-reference.log);
  machine-readable reports [`10-clean-clone-verify-quick-initial.json`](10-clean-clone-verify-quick-initial.json),
  [`10-clean-clone-verify-reference.json`](10-clean-clone-verify-reference.json);
  resolved dependency list [`10-clean-clone-deps.txt`](10-clean-clone-deps.txt).

## TL;DR

| step | command | result | wall time |
|---|---|---|---:|
| clone | `git clone --depth 1 https://github.com/…` | HEAD `bb2ec97`; clean tree, no `target/`/`run/` | 13.9 s |
| build | `cd initial && ./scripts/build.sh` | **BUILD SUCCESS**, 3 fat jars (62.3 / 50.1 / 37.5 MB) | 2.7 s (warm `~/.m2`, see below) |
| start | `./scripts/start-all.sh` | catalog :8082 → order :8081 → gateway :8080, all **UP** | 9.2 s |
| visible contract | `python3 tests/contract_test.py` | **94/94 checks passed** | 16 s |
| bench smoke | `python3 scripts/bench.py --quick` | FAIL as expected on the starter (p95 411–493 ms list, 2650 ms summary) | 21 s |
| verifier smoke, starter | `python3 verifier/verify.py --repo initial --quick` | functional **247/247**, perf FAIL, fresh-seed FAIL → **FAIL** (expected for the starter; `--quick` is not an acceptance result) | 148 s |
| verifier full, reference | `patch -p1 < solution/fix.patch` on a copy of the clone, then `python3 verifier/verify.py --repo initial` | **252/252 functional, perf PASS (3/3 rounds), fresh-seed PASS, worst p95 15.05 ms** → **PASS**, exit 0 | 40.9 s |

## Environment (recorded before the build)

| item | value |
|---|---|
| host | Apple M4 · 16 GB · macOS 27.2.1 (Darwin 27.2.0, arm64) |
| java | `openjdk version "21.0.5" 2024-10-15 LTS`, OpenJDK 64-Bit Server VM 21.0.5+11-LTS, BellSoft — `$HOME/.local/jdk/jdk-21.0.5.jdk` |
| maven | Apache Maven 3.9.16 (Java 21.0.5, BellSoft) — `$HOME/.local/apache-maven-3.9.16/bin/mvn` |
| python | `python3` — Python 3.9.6 (system, stdlib only) |
| load average at 13:47 | 5.05 / 6.88 / 7.14 (1/5/15 min) — shared machine, other agent work was running |
| listening before start | nothing on 8080 / 8081 / 8082 (`lsof`), no OrderAtlas java process |

`JAVA_HOME` / `mvn` are not on the default `PATH` on this machine; the helper scripts
`initial/scripts/env.sh` pick them up from `$HOME/.local/...` automatically, exactly as
`initial/README.md` describes.  Nothing else was installed or exported beyond
`JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"` (which `env.sh` does itself).

## What "clean clone" does and does not mean here (honest caveats)

* **Clean checkout — yes.** New directory, only `git clone` output (2.7 MB incl. `.git`); the
  tracked `initial/` had no `target/` and no `run/` when the build began.
* **Clean Maven cache — no.** The machine has a populated `~/.m2/repository` (106 MB, 1,785
  files at build time).  The build reported **0** `Downloading` lines — all artifacts were
  already cached from the authoring runs.  This run therefore proves *fresh checkout → build →
  start → checks*; it does **not** prove an empty-cache or fresh-machine install.  A machine
  without the cache needs network access to Maven Central (the README says so), and a JDK 21 +
  Maven 3.9 must already be installed.  It is not a container/CI run.
* **Shallow clone.** `--depth 1` was used; the full commit history was not needed for the build.
* **One machine, one run.** All measurements here are on the same Apple M4 as the rest of
  `verification-artifacts/`, with load average ≈ 5–7 from concurrent work (a quiet machine
  should be a little faster).  The reference gate has plenty of headroom (15.05 ms vs 250 ms).
* **Verifier location.** `verifier/` is in the same cloned repo, next to `initial/`, so the
  verifier prints its usual `integrity_warning` ("verifier/golden artefacts found inside or next
  to the candidate tree … this run is a development run").  That is by design: grading must copy
  `verifier/verify.py` + `verifier/golden.json` outside the candidate tree (see
  `verifier/README.md` § Grading isolation).  The warning is informational and does not affect
  the verdict — the same warning appears in the round-2 full reference report.

## Step detail

### 1. Clone (13.9 s)

```
$ git clone --depth 1 https://github.com/723827783-stack/orderatlas-springcloud-perf-benchmark.git repo
$ git rev-parse HEAD
bb2ec978ce7d6982880d7775530e4c33583748f9
$ git log -1 --format='%H %ci %s'
bb2ec978… 2026-12-26 13:45:52 +0800 docs: point BUYER_START_HERE at the round-2 delivery commit (252-check verifier)
```

`git status --short` was empty; `initial/*/target` and `initial/run` did not exist.

### 2. Build — `./scripts/build.sh` (cwd `initial/`)

```
BUILD SUCCESS — OrderAtlas benchmark / gateway / order-service / catalog-service  SUCCESS
Total time: 1.790 s      real 0m2.670s
```

0 `Downloading` lines (warm `~/.m2`).  Produced
`order-service/target/order-service-1.0.0.jar` (62,267,769 B),
`catalog-service/target/catalog-service-1.0.0.jar` (50,098,549 B),
`gateway/target/gateway-1.0.0.jar` (37,508,348 B).
The full Maven output is in `10-clean-clone-build.log`.

### 3. Start — `./scripts/start-all.sh`

```
starting catalog-service on :8082 … catalog-service is UP on :8082
starting order-service  on :8081 … order-service is UP on :8081
starting gateway        on :8080 … gateway is UP on :8080
real 0m9.176s
```

Seeder log lines (from `initial/run/logs/`):

```
Seeded 1200 customers, 72000 orders, 287899 order items, 210663 order events (seed=20261226)
Seeded 2400 products across 12 categories (seed=20261226)
```

Smoke calls through the gateway: `GET /api/orders?status=PICKING&limit=3` → `count 12977`,
3 items, `nextCursor` present; `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` → 200 with
the expected summary keys.  No port conflict (8080–8082 free before start).

### 4. Visible contract tests — `python3 tests/contract_test.py`

```
94/94 checks passed
OK — contract tests passed
```

### 5. Starter benchmark smoke — `python3 scripts/bench.py --quick`

FAIL, as expected on the untouched starter: `orders.list.*` p95 411–493 ms,
`orders.summary.day` p95 2649.8 ms; `orders.detail` 2.6 ms and `catalog.search` 4.3 ms PASS.
(Quick mode = 1 round × 3 samples, not the acceptance protocol.)

### 6. Verifier smoke on the pristine starter — `--quick`

`python3 verifier/verify.py --repo <clone>/repo/initial --quick` → exit 1:

* functional **247/247** passed (quick mode runs fewer checks than the 252-check acceptance run);
* performance **FAIL** (5 list workloads 411–493 ms, summary 2649.8 ms, `random.customer` 439.6 ms);
* fresh-seed phase **FAIL** (fresh-seed perf only; 26/26 fresh-seed structural checks passed);
* `random_seed` 9399033460376431717, `fresh_seed` 123387397 (recorded in the report).

This is the expected "starter is correct but slow" verdict, and shows the full verifier
lifecycle (build → start → checks → perf → fresh-seed → stop) works from the clean clone.

### 7. Verifier full run on the reference — PASS

On a copy of the clean clone (`cp -R`), `patch -p1 < solution/fix.patch` (5 files modified,
7 added), then `python3 verifier/verify.py --repo <copy>/initial` → exit 0:

* functional checks **252/252** passed;
* performance **PASS**, 3/3 rounds; worst p95 **15.05 ms** (`random.cursor`, round 3);
* fresh-seed phase **PASS** (`ORDERATLAS_SEED=1848662162`, 26/26 structural checks, fresh perf PASS);
* `random_seed` 1087191975277740638 (recorded; replay with `--seed 1087191975277740638`);
* `duration_s` **40.9**; finished 2026-12-26T13:51:37+0800.

(Apple `patch` 2.0 leaves a `.orig` backup; it was deleted from the copy before the run and is
never part of the repository.)

## Reproduce it yourself

```bash
git clone https://github.com/723827783-stack/orderatlas-springcloud-perf-benchmark.git
cd orderatlas-springcloud-perf-benchmark
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"   # any JDK 21
cd initial
./scripts/build.sh && ./scripts/start-all.sh
python3 tests/contract_test.py                        # 94/94
./scripts/stop-all.sh
cd ..
# starter: expected FAIL (252/252 functional, perf FAIL, fresh-seed FAIL) — ~9 min full, ~2.5 min --quick
python3 verifier/verify.py --repo initial --quick
# reference: PASS in ~40 s
cp -R . ../orderatlas-ref && cd ../orderatlas-ref
patch -p1 < solution/fix.patch
rm -f initial/order-service/src/main/java/com/orderatlas/order/seed/*.orig   # Apple patch backup, if any
python3 verifier/verify.py --repo initial
```

## Files added by this evidence run

| file | content |
|---|---|
| `10-clean-clone-report.md` | this summary |
| `10-clean-clone-build.log` | env (java/mvn/load) + full build output + start output + 94-check contract output + `bench.py --quick` output |
| `10-clean-clone-verify-quick-initial.log` / `.json` | quick verifier run on the pristine clean-clone starter (FAIL, 247/247 functional) |
| `10-clean-clone-verify-reference.log` / `.json` | full verifier run on clean clone + `solution/fix.patch` (PASS, 252/252) |
| `10-clean-clone-deps.txt` | `mvn dependency:list` for all three modules from the clean clone (119 unique artifacts) |
