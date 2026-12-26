# OrderAtlas — 订单履约接口性能优化（solver-facing prompt）

> 这是给解题者的题面。**不含根因与解法**；题包说明与设计理由见 `TASK.md`
> （评审/买家向，含参考解信息，别发给 solver）。

## 背景

**OrderAtlas** 是一个 B2B 订单履约控制台的后端，由三个 Spring Cloud 微服务组成：

| service | port | 作用 |
|---|---|---|
| gateway | 8080 | Spring Cloud Gateway，对外入口（`/api/orders/**`、`/api/catalog/**`） |
| order-service | 8081 | 订单、订单行、客户、履约事件（H2 内存库）；通过 OpenFeign 调 catalog-service |
| catalog-service | 8082 | 商品主数据：SKU、名称、分类、目录价、重量、状态（H2 内存库） |

`initial/` 是可直接构建运行的 starter workspace（Java 21 · Spring Boot 3.3.5 · Spring Cloud
2023.0.3 · Maven 3.9 · 嵌入式 H2，无需外部数据库）。

前端（不在本仓库）通过 gateway 拉订单列表、订单详情和按天的经营汇总，并浏览商品目录：

```
GET /api/orders?status=PICKING&limit=50&cursor=...
GET /api/orders/24000
GET /api/orders/summary?from=2026-11-15&to=2026-11-15
GET /api/catalog/products?category=electronics&limit=20
```

接口的规范契约（查询参数、校验与错误码、排序、cursor 语义、`count`、字段 schema、时间格式、
汇总口径、性能预算）写在 `initial/docs/API.md`，**这是不能改变的行为契约**。
`initial/tests/contract_test.py` 的 94 个可见契约检查当前全部通过。

## 数据集

服务每次启动时确定性生成（H2 内存库，seed 20261226）：

* 72,000 orders、287,899 order items、210,663 order events、1,200 customers、
  2,400 products（12 categories × 200）
* 订单时间范围 2026-06-01 … 2026-12-01（UTC，秒精度）
* 全部为合成数据

## 现状

在默认种子数据上，接口返回正确结果，但下面这些 workload 的 p95 远超预算
（同一台机器 Apple M4 / 16 GB / JDK 21，经 gateway `127.0.0.1:8080` 测得，3 轮的范围）：

| # | workload | starter p95 |
|---:|---|---:|
| 1 | `GET /api/orders?status=PICKING&limit=50` | 497–928 ms |
| 2 | `GET /api/orders?priority=URGENT&limit=50` | 492–601 ms |
| 3 | `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 495–594 ms |
| 4 | `GET /api/orders?customerId=42&limit=50` | 485–604 ms |
| 5 | `GET /api/orders?status=PICKING&limit=50&cursor=<#1 的 nextCursor>` | 505–545 ms |
| 6 | `GET /api/orders/24000` | 4–6 ms |
| 7 | `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 3718–3832 ms |
| 8 | `GET /api/catalog/products?category=electronics&limit=20` | 4–6 ms |

## 任务

在不改变 `initial/docs/API.md` 契约的前提下，让该文档 **Performance budget** 一节里
**所有** workload 都达到 p95 ≤ 250 ms，并保持所有功能 / 回归行为不变。

## 性能预算（验收用，与 `initial/docs/API.md` 一致）

在默认种子数据上、经 gateway、同一台机器：

* 固定 workload（先预热 2 次再计时；p95 取 nearest-rank；**p95 ≤ 250 ms**；**连续 3 轮**都达标）：
  1. `/api/orders?status=PICKING&limit=50`
  2. `/api/orders?priority=URGENT&limit=50`
  3. `/api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50`
  4. `/api/orders?customerId=42&limit=50`
  5. `/api/orders?status=PICKING&limit=50&cursor=<第 1 条请求返回的 nextCursor>`
  6. `/api/orders/24000`
  7. `/api/orders/summary?from=2026-11-15&to=2026-11-15`（10 个计时样本）
  8. `/api/catalog/products?category=electronics&limit=20`
* 另有 **运行时随机 workload**（随机 `customerId` 1..1200、随机 cursor 页）用同一预算；**每个
  timed sample 都用全新的参数**。
* workload 1–6、8 计时 20 次，workload 7 计时 10 次；p95 取 nearest-rank；3 轮独立测量都通过。
* 验收也会检查 `count`、游标走查、排序、错误码、汇总口径等契约行为不回归。

## 约束

1. **契约不变**：查询参数、校验规则（哪些 400 / 404 和错误文案）、排序
   `createdAt DESC, id DESC`、cursor 语义（不重不漏、按序走完）、`count` = 过滤后总数（与
   limit / cursor 无关）、item 字段 schema、时间格式 `YYYY-MM-DDTHH:MM:SSZ`、明细的 events 顺序、
   summary 的口径与排序、catalog 的过滤与排序，全部保持不变。
2. **实现方式自由**：可以改 schema / DDL / 索引 / 查询 / 视图 / 服务内部接口 / 缓存，只要契约
   不变且预算达标。可以给服务新增不经 gateway 契约约束的内部 endpoint。
3. 不得删改 / 绕过 verifier 或可见测试；不得硬编码结果、不得跳过校验或过滤；返回内容必须与
   无缓存时一致。
4. `python3 tests/contract_test.py` 的 94 个可见契约检查必须仍然全过。
5. 不要修改种子数据的规模或 seed（72,000 orders / 287,899 items / 210,663 events / 1,200
   customers / 2,400 products，默认 seed 20261226）；保留 `ORDERATLAS_SEED` 环境变量覆盖
   （默认 20261226）——验收会用另一个随机 seed 重启栈，对新鲜数据再做校验。
6. 数据只读；验收的随机 workload 每次采样都用全新参数（只按 URL 缓存整个响应的做法不会达标）。

## 运行

```bash
export JAVA_HOME="$HOME/.local/jdk/jdk-21.0.5.jdk"    # 任意 JDK 21
cd initial

./scripts/build.sh                      # mvn -DskipTests package
./scripts/start-all.sh                  # 起 3 个服务（catalog → order → gateway），等 health
curl 'http://127.0.0.1:8080/api/orders?status=PICKING&limit=3'

python3 tests/contract_test.py          # 94 个可见契约检查 → OK
python3 scripts/bench.py --quick        # 快速冒烟（1 round / 3 samples）
python3 scripts/bench.py                # 验收协议：3 rounds / 20 samples（summary 10）
./scripts/stop-all.sh
```

日志在 `initial/run/logs/`，pid 在 `initial/run/*.pid`。端口固定：gateway 8080、order-service
8081、catalog-service 8082。完整契约与性能预算见 `initial/docs/API.md`。
