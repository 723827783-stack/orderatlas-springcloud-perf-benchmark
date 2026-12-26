# OrderAtlas HTTP API — normative contract

This document is the contract for the public API exposed by the OrderAtlas
gateway.  A solution may change *how* the data is fetched (indexes, joins,
aggregates, batch endpoints inside the services, caching, ...) but must not
change any observable behaviour described here.

The stack is three Spring Boot services behind a Spring Cloud Gateway:

| service | port | role |
|---|---|---|
| gateway | 8080 | public entry point — routes `/api/orders/**` and `/api/catalog/**` |
| order-service | 8081 | orders, line items, customers, fulfilment events |
| catalog-service | 8082 | product master (SKU, category, price, ...) |

* Base URL: `http://127.0.0.1:8080` (through the gateway).
* All API responses are `application/json; charset=utf-8`.
* All timestamps are UTC, formatted `YYYY-MM-DDTHH:MM:SSZ` (no fractional seconds).
* Errors are `{"error": "<message>"}` with HTTP 400 (bad request) or 404 (not found).
* IDs are positive integers.
* The dataset is read-only and deterministically seeded; there are no write endpoints.
* Query parameter names and enum values are case-sensitive.
* An optional parameter that is *present* in the query string must be valid —
  `?status=` (empty) is an invalid value, not "absent".  (The catalog search's
  `category` and `q` are the only exception: a blank value counts as absent.)

## `GET /api/orders`

Paginated order list.  Each entry in `items` is an order with its line items
already enriched with product data from the catalog.

### Query parameters

| param | value | default | invalid → |
|---|---|---|---|
| `status` | one of `PENDING`, `PICKING`, `SHIPPED`, `DELIVERED`, `CANCELLED` | (none) | 400 `invalid status` |
| `priority` | one of `NORMAL`, `HIGH`, `URGENT` | (none) | 400 `invalid priority` |
| `warehouse` | one of `WH-EAST`, `WH-NORTH`, `WH-SOUTH`, `WH-WEST` | (none) | 400 `invalid warehouse` |
| `customerId` | positive integer | (none) | 400 `invalid customerId` |
| `limit` | integer, `1..50` | **20** | 400 `invalid limit` |
| `cursor` | opaque page token from a previous response's `nextCursor` | (none) | 400 `invalid cursor` |

All given filters combine with AND.  `count` ignores `cursor` and `limit`:
it is the number of **all** orders matching the filters.

### Ordering and pagination

Orders are ordered by **`createdAt` descending, then `id` descending**
(stable and deterministic).

`nextCursor` is an opaque string (clients must not parse it).  Passing it back
with the same filters returns the next page: it starts strictly after the last
item of the previous page in that order.  `nextCursor` is `null` when there are
no further matching orders.  Walking the cursors must yield every matching
order exactly once — no gaps, no duplicates — and `count` must stay the same on
every page.  An invalid token → **400** `invalid cursor`.

### Response

```json
{
  "items": [
    {
      "id": 48000,
      "orderNo": "SO-2026-048000",
      "status": "PICKING",
      "priority": "NORMAL",
      "warehouse": "WH-NORTH",
      "customer": {"id": 930, "name": "Customer 0930"},
      "itemCount": 5,
      "totalCents": 388142,
      "items": [
        {
          "productId": 141,
          "sku": "SKU-0141",
          "name": "Meadow Cotton Tee 141",
          "category": "apparel",
          "quantity": 4,
          "unitPriceCents": 47193,
          "lineTotalCents": 188772
        }
      ],
      "createdAt": "2026-09-30T23:21:04Z",
      "updatedAt": "2026-10-03T20:38:14Z"
    }
  ],
  "count": 12977,
  "limit": 20,
  "nextCursor": "MjAyNi0xMS0zMFQyMjozOTowNHw3MTk4NA"
}
```

* `items` — up to `limit` order objects, in the order above.
* `customer` — `{"id", "name"}` (always present in the seeded dataset).
* `items[]` — the order's line items, in creation order.  `sku`, `name` and
  `category` come from the product master (catalog).  `unitPriceCents` is the
  price snapshot recorded on the order line (it is not required to equal the
  product's current catalog price) and `lineTotalCents = quantity * unitPriceCents`.
* `itemCount` — number of line items (`== len(items)`).
* `totalCents` — `sum(lineTotalCents)` over the order's line items.
* `warehouse` — the warehouse code.
* `nextCursor` — string or `null`.

## `GET /api/orders/{id}`

The order with its line items, fulfilment events and customer tier.

```json
{
  "id": 24000,
  "orderNo": "SO-2026-024000",
  "status": "DELIVERED",
  "priority": "HIGH",
  "warehouse": "WH-EAST",
  "customer": {"id": 400, "name": "Customer 0400", "tier": "SILVER"},
  "itemCount": 1,
  "totalCents": 13830,
  "items": [
    {
      "productId": 530, "sku": "SKU-0530", "name": "Ivy Recipe Journal 130",
      "category": "books", "quantity": 6, "unitPriceCents": 2305, "lineTotalCents": 13830
    }
  ],
  "events": [
    {"id": 70144, "type": "ORDER_CREATED", "message": "Order created", "createdAt": "2026-07-31T20:10:52Z"},
    {"id": 70145, "type": "STATUS_CHANGED", "message": "Status changed to PICKING", "createdAt": "2026-07-31T23:30:28Z"},
    {"id": 70146, "type": "STATUS_CHANGED", "message": "Status changed to SHIPPED", "createdAt": "2026-08-02T05:56:07Z"},
    {"id": 70147, "type": "STATUS_CHANGED", "message": "Status changed to DELIVERED", "createdAt": "2026-08-02T19:56:53Z"}
  ],
  "createdAt": "2026-07-31T20:10:52Z",
  "updatedAt": "2026-08-01T07:04:39Z"
}
```

* `items` — same shape as in the list endpoint, in creation order.
* `itemCount`, `totalCents` — same meaning as in the list endpoint.
* `customer.tier` — one of `STANDARD`, `SILVER`, `GOLD`.
* `events` — ordered by `createdAt` ascending, then `id` ascending.  `type` is
  one of `ORDER_CREATED`, `STATUS_CHANGED`, `ORDER_CANCELLED`.  The first event
  is `ORDER_CREATED` and its `createdAt` equals the order's `createdAt`.
* Invalid id (not a positive integer) → **400** `invalid order id`.
* Unknown id → **404** `order not found`.

## `GET /api/orders/summary`

Dashboard aggregate over a date range.

| param | value | invalid → |
|---|---|---|
| `from` | date `YYYY-MM-DD` (UTC), required | 400 `invalid date` |
| `to` | date `YYYY-MM-DD` (UTC), required | 400 `invalid date` |

* The window is `[from 00:00:00Z, (to + 1 day) 00:00:00Z)` — both dates are
  **inclusive** whole UTC calendar days.
* `from > to` → **400** `invalid date range`.
* The range may cover at most **7 calendar days** (`to − from` ≤ 6 days);
  longer → **400** `date range too large`.
* A range outside the seeded data is valid and returns zero counts.
* All order statuses are included (including `CANCELLED`).

```json
{
  "from": "2026-11-15",
  "to": "2026-11-15",
  "orderCount": 398,
  "revenueCents": 90652196,
  "units": 3480,
  "byStatus": [
    {"status": "PENDING", "orderCount": 38, "revenueCents": 7594032},
    {"status": "PICKING", "orderCount": 71, "revenueCents": 15097057},
    {"status": "SHIPPED", "orderCount": 104, "revenueCents": 21410666},
    {"status": "DELIVERED", "orderCount": 163, "revenueCents": 40511098},
    {"status": "CANCELLED", "orderCount": 22, "revenueCents": 6039343}
  ],
  "byWarehouse": [
    {"warehouse": "WH-EAST", "orderCount": 154, "revenueCents": 34517143},
    {"warehouse": "WH-SOUTH", "orderCount": 97, "revenueCents": 20412914},
    {"warehouse": "WH-WEST", "orderCount": 90, "revenueCents": 22268583},
    {"warehouse": "WH-NORTH", "orderCount": 57, "revenueCents": 13453556}
  ],
  "byCategory": [
    {"category": "toys", "units": 348, "revenueCents": 8962749},
    {"category": "sports", "units": 309, "revenueCents": 7967981},
    {"category": "electronics", "units": 307, "revenueCents": 7941146},
    {"category": "tools", "units": 294, "revenueCents": 7671382},
    {"category": "home", "units": 277, "revenueCents": 7660057},
    {"category": "beauty", "units": 276, "revenueCents": 7492412},
    {"category": "outdoor", "units": 269, "revenueCents": 7332203},
    {"category": "books", "units": 294, "revenueCents": 7318785},
    {"category": "pets", "units": 274, "revenueCents": 7205454},
    {"category": "apparel", "units": 273, "revenueCents": 7196625},
    {"category": "grocery", "units": 269, "revenueCents": 7053362},
    {"category": "office", "units": 290, "revenueCents": 6850040}
  ]
}
```

* `orderCount` — number of orders whose `createdAt` falls in the window.
* `revenueCents` — sum of `lineTotalCents` over all line items of those orders.
* `units` — sum of `quantity` over all line items of those orders.
* `byStatus` — **exactly 5 entries**, in the order `PENDING`, `PICKING`,
  `SHIPPED`, `DELIVERED`, `CANCELLED` (zero rows included).  Each carries the
  order count and revenue of the orders in that status.
* `byWarehouse` — **exactly 4 entries** (zero rows included), sorted by
  `orderCount` descending, then `warehouse` ascending.
* `byCategory` — **exactly 12 entries** (zero rows included), sorted by
  `revenueCents` descending, then `category` ascending.
* Consistency: `sum(byStatus.orderCount) == sum(byWarehouse.orderCount) == orderCount`;
  `sum(byStatus.revenueCents) == sum(byWarehouse.revenueCents) == sum(byCategory.revenueCents) == revenueCents`;
  `sum(byCategory.units) == units`.

## Catalog

### `GET /api/catalog/products`

| param | value | default | invalid → |
|---|---|---|---|
| `category` | a known category name (see below); blank = absent | (none) | 400 `unknown category` |
| `q` | case-insensitive substring match against `name` **or** `sku`; blank = absent | (none) | — |
| `limit` | integer `1..100` | **20** | 400 `invalid limit` |
| `page` | integer ≥ 1 | **1** | 400 `invalid page` |

The known categories are: `apparel`, `beauty`, `books`, `electronics`,
`grocery`, `home`, `office`, `outdoor`, `pets`, `sports`, `tools`, `toys`.

Results are ordered by `id` ascending.  `total` is the number of all matching
products, ignoring `page` / `limit`; a page past the end returns `items: []`.

```json
{
  "items": [
    {
      "id": 601, "sku": "SKU-0601", "name": "Pebble Mechanical Keyboard 001",
      "category": "electronics", "unitPriceCents": 7315, "weightGrams": 12026,
      "status": "ACTIVE", "updatedAt": "2026-10-14T19:47:00Z"
    }
  ],
  "total": 200,
  "page": 1,
  "limit": 20
}
```

`status` is one of `ACTIVE`, `DISCONTINUED`.

### `GET /api/catalog/products/{id}`

The product object above; **404** `product not found` for an unknown id and
**400** `invalid product id` for a non-positive / non-integer id.

### `GET /api/catalog/categories`

```json
{"categories": [{"name": "apparel", "productCount": 200}, "…"]}
```

All 12 categories, sorted by `name` ascending; `productCount` counts every
product in the category (including `DISCONTINUED` ones).

## Health

`GET /actuator/health` on the gateway (`:8080`) and on each service
(`:8081`, `:8082`) returns `200 {"status":"UP"}` once the service is ready.
It is used by `scripts/start-all.sh`; it is not part of the graded contract.

## Performance budget (required for acceptance)

Measured through the gateway (`http://127.0.0.1:8080`) on the default seed
(72,000 orders, 287,899 order items, 210,663 order events, 1,200 customers,
2,400 products in 12 categories; seed `20261226`), on the same machine.

Each workload: **2 warm-up requests, then timed requests; p95 = nearest-rank
95th percentile; every workload's p95 must be ≤ 250 ms.**  Fixed workloads:

| # | workload | timed samples |
|---|---|---|
| 1 | `GET /api/orders?status=PICKING&limit=50` | 20 |
| 2 | `GET /api/orders?priority=URGENT&limit=50` | 20 |
| 3 | `GET /api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50` | 20 |
| 4 | `GET /api/orders?customerId=42&limit=50` | 20 |
| 5 | `GET /api/orders?status=PICKING&limit=50&cursor=<nextCursor from workload 1>` | 20 |
| 6 | `GET /api/orders/24000` | 20 |
| 7 | `GET /api/orders/summary?from=2026-11-15&to=2026-11-15` | 10 |
| 8 | `GET /api/catalog/products?category=electronics&limit=20` | 20 |

Additionally the acceptance verifier runs **randomised workloads** with the
same budget: a random `customerId` in `1..1200`, a random cursor page, etc.,
using **fresh, never-repeated parameters on every timed sample**.  A cache
keyed only by the request URL therefore does not help.  The data is read-only,
so caching data that is safe to reuse is allowed as long as the response is
identical to the uncached response.

**Three independent rounds must all pass** (in every round, every workload's
p95 ≤ 250 ms).  `scripts/bench.py` runs exactly the fixed workloads above; the
measurement protocol is the same one the acceptance verifier uses.

Starter (this workspace) on the default seed — `bench.py`, 3 rounds: workloads 1–5 are
≈ 0.49–0.59 s p95 in rounds 2–3 (round 1 worst 0.93 s) and workload 7 is ≈ 3.7–3.8 s p95;
workloads 6 and 8 are ≈ 4–6 ms (already inside budget).
