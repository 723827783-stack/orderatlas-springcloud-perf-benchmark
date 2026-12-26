# Provenance, licensing & design rationale

## Provenance

* Everything in this item (task, starter workspace, docs, synthetic dataset) is
  **original work written from scratch for ClawHunt #19002** — no third-party
  content, no real production data, no personal information, no credentials.
* The dataset is generated procedurally by `OrderDataSeeder` / `CatalogSeeder`
  from a fixed seed (`20261226`) using `java.util.Random`.  Customer names are
  `Customer 0001…1200`; product names are adjective + category noun + index.
  Nothing is sampled from, or modelled on, a real company, person or dataset.
* No source code was copied.  The only third-party code is the open-source
  dependency set pulled by Maven (below).
* There are no API keys, passwords, tokens or other secrets anywhere in the
  workspace.

## Licences

* **This item** (all code, docs, data in this repository): MIT — see `LICENSE`.
* Runtime dependencies (used, not vendored):
  * Spring Boot 3.3.5, Spring Framework 6.1.x — Apache License 2.0
  * Spring Cloud 2023.0.3 (Gateway, OpenFeign, LoadBalancer, Commons) — Apache License 2.0
  * H2 Database 2.2.x — Mozilla Public License 2.0
  * Jackson, Tomcat (embedded), Hibernate ORM, HikariCP, Logback — Apache License 2.0 / EPL 1.0 (Logback)
  * Maven plugins (`spring-boot-maven-plugin`, `maven-compiler-plugin`, …) — Apache License 2.0
* `scripts/bench.py` and `tests/contract_test.py` use only the Python standard
  library (Python Software Foundation License).

## What the item is

A "Spring Cloud 微服务 · 性能优化 · 困难" item.  Three services run locally:

| service | port | what it is |
|---|---|---|
| gateway | 8080 | Spring Cloud Gateway; routes `/api/orders/**` and `/api/catalog/**` to `lb://…` |
| order-service | 8081 | orders, order_items, customers, order_events (embedded H2, in-memory) |
| catalog-service | 8082 | products (2,400 SKUs, 12 categories; embedded H2, in-memory) |

Service discovery is Spring Cloud's built-in **simple discovery client** (a static
instance list in each `application.yml`), fronted by
`spring-cloud-starter-loadbalancer`; order-service calls catalog-service through
**OpenFeign** (`@FeignClient(name = "catalog-service")`).  This is a real
Spring Cloud microservice topology, but it needs no Eureka / Consul / Docker to
run, which keeps the benchmark reproducible and self-contained.

## Why H2 in-memory

* zero external dependencies: `./scripts/build.sh && ./scripts/start-all.sh`
  is all it takes; nothing to install, no ports beyond 8080/8081/8082;
* deterministic: both services re-create their schema (`ddl-auto=create`) and
  re-seed from the same `seed = 20261226` on every start, so a restart is an
  exact reset (no stale DB files to clean up);
* H2 supports real SQL features used by a legitimate fix (composite indexes,
  keyset pagination, `GROUP BY` aggregates, `IN` lists), so the reference solution
  is a real database/query optimisation.

## Seeded scale

| table | rows | notes |
|---|---:|---|
| `orders` | 72,000 | created between 2026-06-01 and 2026-12-01 (UTC), second precision |
| `order_items` | 287,899 | 1–7 lines per order, average 4.0; quantity weighted 1–6 |
| `order_events` | 210,663 | 1–4 per order following its status |
| `customers` | 1,200 | `Customer 0001` … `Customer 1200`, tier STANDARD/SILVER/GOLD |
| `products` | 2,400 | 12 categories × 200, ids 1…2400 |
| `categories` | 12 | `apparel … toys` (alphabetical) |

Status mix: PENDING 8,682 · PICKING 12,977 · SHIPPED 18,049 · DELIVERED 28,648 ·
CANCELLED 3,644.  Priority mix: NORMAL 50,407 · HIGH 15,786 · URGENT 5,807.
Warehouses: `WH-EAST`, `WH-NORTH`, `WH-SOUTH`, `WH-WEST`.

The seeds and row counts are part of the fixture contract: the verifier checks
them, and a candidate must not change them.  The seeders also honour an
`ORDERATLAS_SEED` environment variable (default `20261226`): the verifier restarts
the candidate on a different synthetic seed and re-checks structure / consistency /
performance so precomputed answers for the fixed seed cannot pass.

## The anti-patterns planted in the starter (design note — not for the solver)

These are deliberately plausible "first working version" code, not artificial
sleeps; no `Thread.sleep` or fake work anywhere.

1. **Order list — in-memory pagination + N+1 (DB and HTTP).**
   `OrderQueryService.listOrders` asks JPA for *all* matching orders (no SQL
   `LIMIT`, no keyset predicate), filters/slices the cursor in Java, then for
   each order on the page calls `findByOrderIdOrderByIdAsc` (N+1 queries; there
   is no index on `order_items.order_id`, so each is a scan of 287,899 rows),
   and for each line calls `catalogClient.getProduct(productId)` — one Feign
   round-trip per line (≈ 50 orders × 4 lines ≈ 200 calls per page at
   `limit=50`).  No secondary indexes exist on `orders` either: `status`,
   `priority`, `warehouse_code`, `customer_id`, `created_at` are unindexed.
2. **Order detail** has the same per-order item query + per-line Feign call and
   an unindexed `order_events` lookup.  Its absolute cost is small on this seed
   (it is a "must not regress" guard in the budget, not an initial failure).
3. **Summary** — N+1 per order: for every order in the range it calls
   `findByOrderIdOrderByIdAsc` (a one-day range = 398 orders → 398 scans of
   287,899 rows), and then walks the catalog **category by category, serially**
   (`listProducts(category, "", 100, page)` — 12 categories × 2 pages), to build
   the product→category map.  That is the "串行聚合 + 大对象重复查询" symptom.
4. **Catalog** — `findAll()` then filter/sort in Java.  With 2,400 rows this is
   cheap (≈ 6 ms); it is included in the budget only as a no-regression guard.

There are no FK constraints in the JPA mapping (entities hold plain `orderId` /
`customerId` columns, not relationships), so H2 does not silently create
indexes for foreign keys — the missing indexes above are real.

## Reference-solution direction

* composite indexes on `orders` for the filter+sort combinations
  (`status`, `priority`, `warehouse_code`, `customer_id`, `created_at`, `id`)
  and indexes on `order_items(order_id)` / `order_events(order_id)`;
* keyset pagination in SQL (`… (created_at, id) < (?, ?) ORDER BY created_at
  DESC, id DESC LIMIT ?`, fetch limit+1) and `count(*)` in SQL;
* one `IN` query for the page's line items;
* a batch product lookup in catalog-service (new internal endpoint) → one Feign
  call per page instead of one per line;
* summary as SQL aggregates (`GROUP BY status / warehouse_code / product_id`,
  joined to `order_items` in the same database) plus one batch catalog lookup
  for product→category.

The reference patch (`solution/fix.patch`), independent verifier (`verifier/`),
result matrix (`matrix.md` / `matrix-results.json`) and variants (`variants/`)
are included in this snapshot.

## Acceptance criteria mapping (client's five)

1. 完整题（任务说明 / 初始 workspace / 参考解 / verifier）—— all included:
   TASK.md + initial + docs + `solution/` + `verifier/`.
2. 环境能独立启动并稳定复现 —— JDK 21 + Maven + Python 3 stdlib only; embedded
   H2; fixed seed; `scripts/build.sh` + `scripts/start-all.sh`.
3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查 + 性能 —— `verifier/verify.py`, 289 checks (2026-12-26 review H1–H4 + 第二轮 fresh-seed 结构加固 + 第三轮 fresh-seed 值级 oracle + 第四轮 智谱全量代码审计修，并全量重跑；review 记录见 `reviews/review-2026-12-26.md` 与 `reviews/HARDENING_2026-12-26.md`).
4. 不完整实现与规避测试不通过；不同正确实现均通过 —— `variants/` + `matrix.md` (10 cases, incl. `cheat_hardcode_summary`: 加固前 verifier 曾放行, 加固后 FAIL).
5. 附来源与授权说明 —— this file + `LICENSE`.
