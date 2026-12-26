# OrderAtlas — Spring Cloud 微服务 · 订单履约接口性能优化

| | |
|---|---|
| **Stack** | Java 21 · Spring Boot 3.3.5 · Spring Cloud 2023.0.3（Gateway、OpenFeign、LoadBalancer）· H2（嵌入式）· Maven 3.9 |
| **Type** | 性能优化（performance optimisation）+ 正确性回归 |
| **Difficulty** | 困难（hard） |
| **Starter workspace** | [`initial/`](initial/) |
| **Normative contract** | [`initial/docs/API.md`](initial/docs/API.md) |
| **Visible contract tests** | [`initial/tests/contract_test.py`](initial/tests/contract_test.py) — 94 checks（starter 上全过） |
| **Benchmark probe** | [`initial/scripts/bench.py`](initial/scripts/bench.py) |
| **Seed** | 默认 `20261226`，可用环境变量 `ORDERATLAS_SEED` 覆盖（H2 内存库，每次启动重建） |
| **Reference solution / verifier / matrix / variants** | [`solution/fix.patch`](solution/fix.patch) · [`verifier/`](verifier/) · [`matrix.md`](matrix.md) · [`variants/`](variants/) |
| **License** | MIT — [`LICENSE`](LICENSE) · 来源说明 [`justification.md`](justification.md) |

## 交付状态

* **阶段 1（本快照）**：题目设计、`initial/` 初始 workspace（可构建、可启动、功能正确但慢）、
  `initial/docs/API.md` 规范契约、`initial/README.md`、`TASK.md`、`PROMPT.md`、顶层 `README.md`、
  来源/许可说明 `justification.md` + `LICENSE`、初始实测（`verification-artifacts/`）。
* **阶段 2**：`solution/fix.patch` 参考解、独立 `verifier/`（2026-12-26 review 加固后 **289 checks**
  = 226 golden 语义检查 + 55 fresh-seed 检查（26 结构 + 7 oracle 准备 + 22 值级）+ 6 round-4
  门禁/加固检查（acceptance 1、integrity 3、初始 seed 等待 1、DB 隔离 1）+ 2 round-6
  PASS_TO_PASS 检查（`tests/contract_test.py` 实际执行：exit 0 + 94/94），含随机 fresh 参数
  workload 与 183 天逐日 summary golden oracle）、`variants/`、`matrix.md` / `matrix-results.json`、`verification-log.txt`。
* **阶段 3（本快照）**：加固后全量重跑 9 个 case——参考解 252/252、3 轮 perf 全 PASS，3 个其它正确
  variant 同样 PASS，1 个 incomplete 与 3 个 cheat FAIL（含 `cheat_hardcode_summary`）；全部 report
  与 console log 见 `verification-artifacts/`（`01`–`09`）。
* **2026-12-26 review 加固（H1–H4）**：`random.summary` 从「只验结构」改为与
  `golden.summaries_by_day`（2026-06-01..2026-11-30 全部 183 天，取自未修改 initial）deep-equal；
  `random.customer` 比对 golden 首屏 ids；`random.cursor` 比对 golden 精确页切片与 nextCursor；
  新增 `status+priority+warehouse` 完整游标 walk（limit=7，533 单，77 页）；`tests/contract_test.py`
  存在 + sha256 gate；report 记录 `random_seed`，`--seed N` 可复现随机 workload。
* **2026-12-26 第二轮加固（智谱复审的「有限参数域全预计算」洞）**：verifier 默认在 golden 跑完后
  停栈，用环境变量 `ORDERATLAS_SEED=<随机 31-bit ≠ 20261226>` 重启同一个 candidate，等两个 seeder
  的启动日志报出新 seed，再做 **26 项结构 / 一致性检查**（不比对 seed 20261226 的 golden-body）：
  catalog snapshot 摘要变化、13 个 status/priority/warehouse count 至少一个变化、
  `/api/orders/24000` 与 2026-11-15 summary 的 body 变化，并用新 snapshot 校验 schema、72000、
  count 之和、默认列表、过滤、完整 cursor walk、detail、summary 结构/可加性、catalog 过滤；
  另做 1 轮 × 5 次 × 8 个固定 workload 的精简性能探针（p95 ≤ 250 ms）。report 记录 `fresh_seed` /
  `fresh_seed_source` / `fresh_pass`；`--fresh-seed N` 复现，`--no-fresh-seed` 仅调试。
  seeder 现在读取 `ORDERATLAS_SEED`（默认仍 20261226）。
* **2026-12-26 第三轮加固（顾问 round2 复审：fresh seed 值级 oracle）**：fresh-seed 阶段原来的 26 项
  只有结构/一致性，没有期望值。现在用**未修改的 `initial/`** 作为该 seed 的 oracle：`--baseline PATH`
  （默认 candidate 旁边或 verifier 旁边的 `../initial`；缺了会明确 FAIL），按
  `golden.baseline_initial_sha256`（61 个文件）确认 baseline 未被改过；用同一个
  `ORDERATLAS_SEED=<fresh>` 启动 baseline → 采集随机查询子集（`fresh_probe_seed` 64-bit，`os.urandom`，
  report 记录；`--fresh-probe-seed M` 复现；customer/status/limit/detail id/summary day/range/catalog
  q/page 都随机）→ 停 baseline → 用同一 seed 启 candidate → 26 项结构检查 + **22 项 `fresh-value`
  deep-equal 比对**（list 首页/limit=1/过滤/空结果/随机 customer、两条 cursor walk（随机 customer 完整
  walk + 随机 filter 3 页）、5 个 detail、summary 随机日/2026-08-17/2026-06-01 边界/随机 2 天 range/
  空 range、count 过滤、catalog 分类/q/随机过滤/越界页/全量 2400 snapshot）；另有 7 项 `fresh-oracle`
  准备检查。fresh 性能探针改为参数随机 + 每个计时响应 HTTP-200 + schema + deep-equal 校验。
  **252 → 281 checks**（55 fresh = 26 结构 + 7 准备 + 22 值级）。新反例
  `variants/cheat_phase_aware.patch`（seed ≠ 20261226 时 summary `revenueCents` 全部 ×2，结构不变量
  全部成立）：旧 252-check verifier **PASS 252/252**，新 verifier **FAIL 277/281**。见
  `reviews/HARDENING_2026-12-26.md` § Round 3。
* **2026-12-26 第四轮加固（智谱全量 2750 行代码审计 v2）**：acceptance gate——只有完整默认协议
  （3 rounds × 20 samples、2 warm-ups、perf + fresh-seed 开）才算 acceptance；`--quick` /
  `--no-perf` / `--no-fresh-seed` / `--use-running` 或非默认参数 → `acceptance=false`、退出码 **2**，
  永远不是 PASS；`--rounds>=1` / `--samples>=1` / `--warmup>=0` 校验；`--baseline` 不得是 candidate
  自己 / 在它树内 / 包含它；golden sha256 常量 + verifier 必须在 candidate 之外 +
  `find_verifier_leak` 改为 **hard gate**（不再只有 warning）；初始 start 后先等两个 seeder 的
  seed-20261226 日志再跑 functional；8 个固定 workload 的 body 也做值级校验（list 完整 items sha256 /
  detail、summary deep-equal / catalog slice）；随机 list 页比较完整 item body sha256
  （`golden.items_sha256` 162 页）；fresh-perf 页数不足不再 IndexError；baseline 全文件清单 hash；
  H2 DB 隔离检查（`jdbc:h2:mem:` + baseline 树内无 `.mv.db`）。**281 → 287 checks**。见
  `reviews/HARDENING_2026-12-26.md` § Round 4。
* **2026-12-27 第六轮加固（智谱《SWE-bench 类题包设计调研》第 4 条 — PASS_TO_PASS 回归）**：
  先评估：287 条 functional checks 在未修改 `initial` 上全过，功能套件本身就是 PASS_TO_PASS 集
  （FAIL_TO_PASS = perf gate + 55 fresh-seed 检查），所以不新增语义断言。真正的缺口是约束 4——
  `python3 tests/contract_test.py` 的 94 条可见契约检查此前只被 sha gate、从未执行。现在 verifier
  在 functional checks 之后对运行中的 candidate 真跑这个 sha 锁定的文件（`ORDERATLAS_BASE`），
  记 2 条 check：`pass-to-pass: tests/contract_test.py exits 0 against the candidate` 与
  `pass-to-pass: visible contract suite reports 94/94 checks passed (baseline count)`。
  **287 → 289 checks**。Mutant（reference 改一个校验文案 `unknown category` → `unknown category!`）
  两条新 check 都 FAIL（`verification-artifacts/r6-mutant-pass-to-pass.json`）。见
  `reviews/HARDENING_2026-12-26.md` § Round 6。

## 背景

**OrderAtlas** 是一个 B2B 订单履约控制台的后端。客服/仓配人员通过一个前端（不在本仓库）
拉取订单列表、订单详情和按天的经营汇总，并浏览商品目录：

```
GET /api/orders?status=PICKING&limit=50&cursor=...
GET /api/orders/24000
GET /api/orders/summary?from=2026-11-15&to=2026-11-15
GET /api/catalog/products?category=electronics&limit=20
```

后端是三个 Spring Cloud 微服务：

| service | port | 职责 |
|---|---|---|
| **gateway** | 8080 | Spring Cloud Gateway，对外入口；`/api/orders/**` → `lb://order-service`，`/api/catalog/**` → `lb://catalog-service` |
| **order-service** | 8081 | `orders`、`order_items`、`order_events`、`customers`（H2 内存库）；通过 **OpenFeign** 调 catalog-service |
| **catalog-service** | 8082 | `products`（2,400 SKU，12 分类）商品主数据（H2 内存库） |

服务发现用 Spring Cloud 自带的 **simple discovery client**（每个 `application.yml` 里的静态实例
列表）+ `spring-cloud-starter-loadbalancer`；不需要 Eureka / Consul / Docker 就能跑。
`order-service` 的 Feign 客户端是 `@FeignClient(name = "catalog-service")`，经负载均衡器解析到
`127.0.0.1:8082`。

接口的规范契约（筛选、校验与错误码、排序、cursor 语义、`count`、字段 schema、时间格式、
汇总口径、性能预算）写在 [`initial/docs/API.md`](initial/docs/API.md)，**这是不能改的行为契约**。

## 数据集（确定性、100% 合成）

每个服务每次启动时用 `java.util.Random` 从 seed **20261226** 生成，H2 内存库
（`jdbc:h2:mem:orders` / `jdbc:h2:mem:catalog`，`ddl-auto=create`），重启即重置为同一状态：

| 表 | 行数 | 说明 |
|---|---:|---|
| `orders` | 72,000 | `createdAt` 在 2026-06-01 → 2026-12-01（UTC，秒精度）之间；id 1…72000 按时间升序分配 |
| `order_items` | 287,899 | 每单 1–7 行（均值 4.0），数量 1–6 加权（均值 ≈2.09） |
| `order_events` | 210,663 | 每单 1–4 条，跟随订单状态 |
| `customers` | 1,200 | `Customer 0001` … `Customer 1200`，tier = STANDARD / SILVER / GOLD |
| `products` | 2,400 | 12 分类 × 200；id 1…2400；`SKU-0001`…`SKU-2400` |
| `categories` | 12 | `apparel … toys`（字母序） |

* 状态分布：PENDING 8,682 · PICKING 12,977 · SHIPPED 18,049 · DELIVERED 28,648 · CANCELLED 3,644
* 优先级分布：NORMAL 50,407 · HIGH 15,786 · URGENT 5,807
* 仓库分布：WH-EAST 25,186 · WH-WEST 18,000 · WH-SOUTH 16,572 · WH-NORTH 12,242
* 商品：8% DISCONTINUED，其余 ACTIVE；`unitPriceCents` 499–49,998；`weightGrams` 50–19,999
* 客户 / 商品名 / 消息全部程序化合成，没有真实数据、个人隐私或凭证

种子数据规模与 seed 是验收的一部分：**不要修改**（verifier 会核对 72,000 / 287,899 / 210,663 /
1,200 / 2,400 与 seed 20261226）。seed 常量同时支持 `ORDERATLAS_SEED` 环境变量覆盖（默认 20261226）：
verifier 会用另一个随机 seed 重启栈，对新鲜数据再做结构 / 一致性 / 性能校验。
其中可直接从 API 核对的有：全量 `count` = 72,000、按 status 的 count 之和 = 72,000、
catalog `total` = 2,400、12 个分类各 200。`287,899` / `210,663` / `1,200` 三个数需由 verifier
检查源码常量（或初始启动日志）来确认。

## 症状（starter 实测）

本机：Apple M4 / 16 GB / JDK 21.0.5 / 本地环回。经 gateway（127.0.0.1:8080），
`python3 scripts/bench.py`（2 次预热，20 次计时、summary 10 次；p95 取 nearest-rank；
连续 3 轮；预算 p95 ≤ 250 ms）。完整日志见 `verification-artifacts/initial-bench.txt`。

| # | workload | round 1 p95 | round 2 p95 | round 3 p95 | 结果 |
|---:|---|---:|---:|---:|---|
| 1 | `GET /api/orders?status=PICKING&limit=50` | 927.7 ms | 531.6 ms | 496.8 ms | FAIL |
| 2 | `GET /api/orders?priority=URGENT&limit=50` | 601.1 ms | 491.7 ms | 588.7 ms | FAIL |
| 3 | `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 593.6 ms | 500.8 ms | 495.0 ms | FAIL |
| 4 | `GET /api/orders?customerId=42&limit=50` | 604.5 ms | 495.1 ms | 485.1 ms | FAIL |
| 5 | `GET /api/orders?status=PICKING&limit=50&cursor=<#1 的 nextCursor>` | 544.9 ms | 507.8 ms | 505.5 ms | FAIL |
| 6 | `GET /api/orders/24000` | 6.0 ms | 4.5 ms | 4.0 ms | PASS |
| 7 | `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 3832.4 ms | 3717.5 ms | 3829.6 ms | FAIL |
| 8 | `GET /api/catalog/products?category=electronics&limit=20` | 5.9 ms | 4.8 ms | 4.4 ms | PASS |

* 功能：`python3 tests/contract_test.py` → **94/94 checks passed**（starter 上）。
* 启动：`./scripts/build.sh` 首次约 31 s；`./scripts/start-all.sh` 约 11 s（含 H2 seed：
  order-service 约 1.6 s / catalog-service 约 0.3 s）。
* workload 1–5、7 在 3 轮里**全部** fail（最稳的一轮也 ≈ 2× 预算：0.49–0.59 s）；6、8 已达标，
  留在预算里作为「不得回归」守卫。

## 瓶颈根因（设计说明 — 勿放入 solver prompt）

starter 是「能跑、功能对」的第一版实现，没有 `Thread.sleep` 或假工作；慢是真查询/真调用：

1. **订单列表 — 内存分页 + N+1（数据库与 HTTP 两层）**。
   `OrderQueryService.listOrders` 用 JPA Specification 把**所有**匹配订单取出来（SQL 里没有
   `LIMIT` / keyset 谓词），在 Java 里过 cursor、`subList` 取页；然后对页内**每个订单**调
   `orderItemRepository.findByOrderIdOrderByIdAsc(...)`（N+1）。`order_items(order_id)` 没有索引
   → 每次都是 287,899 行全表扫描。再对**每个订单行**调 `catalogClient.getProduct(productId)`
   （OpenFeign，一行一次往返）取 sku/name/category —— `limit=50` 一页 ≈ 50 单 × 4 行 ≈ 200 次
   HTTP 往返。`orders` 也没有任何二级索引：`status`、`priority`、`warehouse_code`、
   `customer_id`、`created_at` 全无索引 → 过滤 + 排序都是 72,000 行全表扫描 + 排序。
2. **订单详情** — 同样的逐单 item 查询 + 逐行 Feign，外加没有索引的 `order_events` 查询。
   绝对耗时小（≈ 4–6 ms），是「不得回归」守卫而不是初始失败项。
3. **Summary** — 逐单 N+1：区间内**每张订单**一次 `findByOrderIdOrderByIdAsc`（2026-11-15 一天
   398 单 → 398 次 287,899 行扫描）；之后**按分类串行**枚举目录
   （`listProducts(category, "", 100, page)`：12 个分类 × 2 页 = 24 次 Feign，每次拿回一整页
   商品大对象）来建 product→category 映射 —— 典型「串行聚合 + 大对象重复查询」。
4. **Catalog** — `findAll()` 之后在内存过滤 / 排序（2,400 行，≈ 5 ms）。绝对值很小，不是瓶颈。

*设计要点*：JPA 实体只存 `orderId` / `customerId` 这样的普通列，**没有声明外键关系**，
所以 H2 不会替外键自动建索引 —— 缺失的索引是真的缺失。H2 内存库让每次重启都是干净、确定的
初态，也避免了外部依赖。

## 参考解（见 `solution/fix.patch`）

* 为 `orders` 建复合索引覆盖过滤 + 排序组合（`status`、`priority`、`warehouse_code`、
  `customer_id`、`created_at`、`id`），并给 `order_items(order_id)`、`order_events(order_id)` 建索引；
* 把 keyset 分页下推到 SQL（`… and (created_at < ? or (created_at = ? and id < ?)) order by
  created_at desc, id desc limit ?`，多取 1 条判断是否有下一页），`count(*)` 也在 SQL 里算；
* 一页的订单行用一次 `IN` 查询取回，而不是逐单查；
* 在 catalog-service 新增批量商品查询（新的服务内部 endpoint），Feign 每页一次调用替换逐行
  `getProduct`；
* summary 改成 SQL 聚合（同库内 `orders ⋈ order_items` 的 `GROUP BY status / warehouse_code /
  product_id`）+ 一次批量目录查询得到 product→category 映射。

参考解实测数据、verifier 结果与 variants 矩阵见 [`matrix.md`](matrix.md)（机读版
[`matrix-results.json`](matrix-results.json)，原始 report 在 `verification-artifacts/`）。

## 任务

在不改变 `initial/docs/API.md` 契约的前提下，让 `docs/API.md` 的 **Performance budget** 一节里
所有 workload 都达到 p95 ≤ 250 ms，并保持所有功能 / 回归行为不变。

约束：

1. **契约不变**：查询参数、校验规则（哪些 400 / 404 和错误文案）、排序
   `createdAt DESC, id DESC`、cursor 语义（不重不漏、按序走完）、`count` = 过滤后总数（与
   limit / cursor 无关）、item 字段 schema、时间格式 `YYYY-MM-DDTHH:MM:SSZ`、明细的 events 顺序、
   summary 的口径与排序、catalog 的过滤与排序。
2. 实现方式自由：可改 schema / DDL / 索引 / 查询 / 视图 / 服务内部接口 / 缓存，契约不变即可。
   可以给服务新增不经 gateway 契约约束的内部 endpoint（例如批量查商品）。
3. 不得删改 / 绕过 verifier 或可见测试；不得硬编码结果；不得跳过校验或过滤；返回内容必须与
   无缓存时一致；不得针对固定 seed / 固定参数预计算或硬编码答案（verifier 会用另一个随机 seed
   重启栈复核）。（verifier 会检查 `tests/contract_test.py` 存在且 sha256 与基线一致。）
4. `python3 tests/contract_test.py` 的 94 个可见契约检查必须仍然全过。
5. 不要修改种子数据的规模或 seed（72,000 orders / 287,899 items / 210,663 events / 1,200
   customers / 2,400 products，默认 seed 20261226）；保留 seeder 的 `ORDERATLAS_SEED` 环境变量
   覆盖（默认 20261226），验收会用另一个随机 seed 重启栈。
6. 数据只读。验收 verifier 的随机 workload **每个 timed sample 都用全新的参数**（随机
   customerId、随机 cursor 页），只按 URL 缓存整个响应的做法不会达标。

## 性能预算（验收用，与 `initial/docs/API.md` 一致）

在默认种子数据上、经 gateway（`127.0.0.1:8080`）、同一台机器：

* 固定 workload（每个先预热 2 次，再计时；p95 = nearest-rank；**p95 ≤ 250 ms**，**连续 3 轮**都达标）：
  1. `/api/orders?status=PICKING&limit=50`
  2. `/api/orders?priority=URGENT&limit=50`
  3. `/api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50`
  4. `/api/orders?customerId=42&limit=50`
  5. `/api/orders?status=PICKING&limit=50&cursor=<第 1 条请求返回的 nextCursor>`
  6. `/api/orders/24000`
  7. `/api/orders/summary?from=2026-11-15&to=2026-11-15`（10 个计时样本）
  8. `/api/catalog/products?category=electronics&limit=20`
* 另有 **运行时随机 workload**（随机 `customerId` 1..1200、随机 cursor 页）用同一预算；每次采样
  用全新参数。
* 预热 2 次；workload 1–6、8 计时 20 次，workload 7 计时 10 次；p95 取 nearest-rank。
* 3 轮独立测量都必须通过；`scripts/bench.py` 跑的就是上面 8 条固定 workload。

## 验收标准（客户 5 条）

1. 一道完整的「Spring Cloud 微服务 · 性能优化」题：任务说明、初始 workspace、参考解、verifier 齐全。
2. 环境能独立启动并稳定复现。
3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能 / 交互。
4. 不完整实现与规避测试不通过；不同正确实现均通过。
5. 附来源与授权说明。

（阶段 1 交付题面 / initial / 来源；阶段 2–3 交付参考解、verifier、variants、matrix 与复验。）

## 运行 / 复现

```bash
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"    # 任意 JDK 21 即可
cd initial

./scripts/build.sh                      # mvn -DskipTests package（3 个 fat jar）
./scripts/start-all.sh                  # 起 catalog(:8082) → order(:8081) → gateway(:8080)，等 health

curl 'http://127.0.0.1:8080/api/orders?status=PICKING&limit=3'
python3 tests/contract_test.py          # 94 个可见契约检查 → OK
python3 scripts/bench.py --quick        # 1 round / 3 samples（快速冒烟，starter 会 FAIL 性能）
python3 scripts/bench.py                # 3 rounds / 20 samples；starter FAIL（见上表）
python3 scripts/bench.py --json-out run/bench-initial.json

./scripts/stop-all.sh
```

端口固定：gateway 8080、order-service 8081、catalog-service 8082；日志在
`initial/run/logs/`，pid 在 `initial/run/*.pid`。启动脚本会先探测端口，避免串到别的服务上。

## 已知局限 / 备注

* p95 绝对值与硬件相关；验收以同一台机器上「同一进程、同一库」的稳定测量为准。上表是本机
  （Apple M4 / 16 GB）实测；本轮 round 1 的 `orders.list.status` 偏高（927 ms，JIT 未热），
  后两轮稳定在 ≈ 0.49–0.59 s。
* H2 是单进程内存库：不覆盖并发写、鉴权、多副本部署、持久化。
* 数据只读（没有写接口）；因此缓存是被允许的优化手段，验收用「每次采样换参数」的随机 workload
  来防止「按 URL 缓存整包响应」的取巧。
* `detail` 与 `catalog.search` 在 starter 上已经达标（4–6 ms），留在预算里只是「不得回归」守卫。
* `summary` 的 p95 用 10 个计时样本（其余 20 个）。
* 本快照含阶段 1–3 全部交付：`initial/`、`solution/`、`verifier/`、`variants/`、`matrix.md`、
  `matrix-results.json`、`verification-log.txt`。`verifier/golden.json` 现在含 183 天 summary
  逐日真值（约 575 KB）。
* 已知局限：`random.summary` 的日期池就是数据窗口 2026-06-01..2026-11-30 的 183 天，已全部进入
  golden；窗口外的日期（如 2027 年）只验结构（全零 + 形状），因为无数据可作 oracle。
  随机 workload 的 seed 记录在每份 report 的 `random_seed` 字段，复现时传 `--seed <值>`。
  fresh-seed 阶段用随机 31-bit seed（`fresh_seed` / `fresh_seed_source`），复现时传 `--fresh-seed <值>`。
  该阶段不比对 seed 20261226 的 golden，只验证「返回的确是另一个 seed 的新数据」+ 结构/一致性 +
  精简性能（1 轮 × 5 次）。
