# OrderAtlas — starter workspace (Spring Boot 3.3.5 + Spring Cloud 2023.0.3)

A three-service order-fulfilment console used for a **performance optimisation**
benchmark item.

* `docs/API.md` — the normative HTTP API contract (behaviour that must not change).
* `gateway/` — Spring Cloud Gateway on `:8080` (`/api/orders/**` → `lb://order-service`,
  `/api/catalog/**` → `lb://catalog-service`).
* `order-service/` — orders, line items, customers, fulfilment events; embedded H2 (`:8081`).
* `catalog-service/` — product master; embedded H2 (`:8082`).
* `scripts/` — `build.sh`, `start-all.sh`, `stop-all.sh`, `bench.py`, `env.sh`.
* `tests/contract_test.py` — 94 visible contract checks (they pass on the starter).

## Requirements

* JDK 21 (`JAVA_HOME`, or `java` on `PATH`)
* Maven 3.9.x (`mvn` on `PATH` / `MVN_BIN`; the helper scripts also pick up
  `~/.local/apache-maven-3.9.16/bin/mvn` if it exists)
* Python 3.9+ for the contract tests and bench probe (standard library only)
* No database, no Docker: both services use embedded H2 (`jdbc:h2:mem:...`) and
  seed themselves at startup.

## Quick start

```bash
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"   # or your own JDK 21
./scripts/build.sh                                   # ~30 s first time (Maven), then incremental
./scripts/start-all.sh                               # ~11 s: seeds H2, waits for all 3 health checks
curl 'http://127.0.0.1:8080/api/orders?status=PICKING&limit=3'
./scripts/stop-all.sh
```

`start-all.sh` writes `run/*.pid` and `run/logs/{gateway,order-service,catalog-service}.log`.
Ports are fixed: gateway **8080**, order-service **8081**, catalog-service **8082**.
`start-all.sh` refuses to start if something is already healthy on a port — run
`./scripts/stop-all.sh` first.

## Tests

```bash
python3 tests/contract_test.py        # 94 visible contract checks against the running gateway
```

The checks only use the public HTTP contract (`docs/API.md`); they are a subset
of the acceptance verifier.

## Performance probe

```bash
python3 scripts/bench.py --quick      # 1 round, 3 samples, 1 warm-up (fast smoke)
python3 scripts/bench.py              # acceptance protocol: 3 rounds, 20 samples (10 for summary), 2 warm-ups
python3 scripts/bench.py --json-out run/bench-initial.json
```

`bench.py` exits non-zero when any workload's p95 is over 250 ms. The workload
list is the "Performance budget" section of `docs/API.md`.

## The production problem

On the default seed (72,000 orders / 287,899 order items / 210,663 order events /
1,200 customers / 2,400 products, seed 20261226) every endpoint is functionally
correct, but the order list and the dashboard summary are far over the latency
budget: `GET /api/orders?…&limit=50` is ≈ 0.49–0.59 s p95 (round 1 worst 0.93 s)
and a one-day `GET /api/orders/summary` is ≈ 3.7–3.8 s p95.  See `../TASK.md`
for the assignment and the acceptance / performance budget.

## Data

Both services seed themselves deterministically from `seed = 20261226` on every
start (in-memory H2, `ddl-auto=create`).  The dataset is entirely synthetic;
restarting the stack resets it to exactly the same state.

The seed can be overridden with the `ORDERATLAS_SEED` environment variable
(`OrderDataSeeder.SEED` / `CatalogSeeder.SEED`; default `20261226`), e.g.
`ORDERATLAS_SEED=20261227 ./scripts/start-all.sh`.  The acceptance verifier uses
this to restart the stack on a different synthetic dataset (same scale, different
rows) and re-check structure / consistency / performance, so the env override must
keep working.  The row counts above are for the default seed 20261226.
