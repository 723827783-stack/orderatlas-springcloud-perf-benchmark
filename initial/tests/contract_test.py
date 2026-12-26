#!/usr/bin/env python3
"""Visible contract tests for the OrderAtlas HTTP API (see docs/API.md).

Run against a started stack (gateway on 127.0.0.1:8080 by default):

    python3 tests/contract_test.py

These tests only exercise the public HTTP contract.  They are intentionally a
subset of the acceptance verifier: passing them does not by itself mean a
candidate passes the performance budget.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("ORDERATLAS_BASE", "http://127.0.0.1:8080").rstrip("/")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

CATEGORIES = ["apparel", "beauty", "books", "electronics", "grocery", "home",
              "office", "outdoor", "pets", "sports", "tools", "toys"]
STATUSES = ["PENDING", "PICKING", "SHIPPED", "DELIVERED", "CANCELLED"]
WAREHOUSES = ["WH-EAST", "WH-NORTH", "WH-SOUTH", "WH-WEST"]

PASSED = 0
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASSED
    if condition:
        PASSED += 1
    else:
        FAILED.append(name + (f" — {detail}" if detail else ""))
        print(f"FAIL: {name}" + (f" — {detail}" if detail else ""))


def get(path: str) -> tuple[int, object]:
    req = urllib.request.Request(BASE + path, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def error_of(body: object) -> str:
    return body.get("error", "") if isinstance(body, dict) else ""


def order_key(item: dict) -> tuple[str, int]:
    return item["createdAt"], item["id"]


# ---------------------------------------------------------------- health ---

def test_health() -> None:
    status, body = get("/actuator/health")
    check("health: 200 UP", status == 200 and body.get("status") == "UP", f"{status} {body}")


# --------------------------------------------------------------- catalog ---

def test_catalog_categories() -> None:
    status, body = get("/api/catalog/categories")
    check("catalog categories: 200", status == 200, str(status))
    cats = body.get("categories", [])
    check("catalog categories: 12 known, sorted, 200 each",
          [c["name"] for c in cats] == CATEGORIES
          and all(c["productCount"] == 200 for c in cats),
          json.dumps(cats)[:300])
    check("catalog categories: counts sum to 2400", sum(c["productCount"] for c in cats) == 2400)


def test_catalog_list() -> None:
    status, body = get("/api/catalog/products")
    check("catalog list: default page", status == 200 and body.get("page") == 1
          and body.get("limit") == 20 and len(body.get("items", [])) == 20
          and body.get("total") == 2400, f"{status} {str(body)[:200]}")
    ids = [p["id"] for p in body.get("items", [])]
    check("catalog list: ordered by id asc", ids == sorted(ids), str(ids[:5]))
    check("catalog list: product shape",
          all({"id", "sku", "name", "category", "unitPriceCents", "weightGrams",
               "status", "updatedAt"} <= set(p) and TS_RE.match(p["updatedAt"])
              for p in body.get("items", [])))

    status, body = get("/api/catalog/products?category=electronics&limit=20")
    check("catalog list: category filter", status == 200 and body.get("total") == 200
          and len(body.get("items", [])) == 20
          and all(p["category"] == "electronics" for p in body.get("items", [])),
          str(body)[:200])

    _, page1 = get("/api/catalog/products?category=electronics&limit=20&page=1")
    _, page2 = get("/api/catalog/products?category=electronics&limit=20&page=2")
    ids1 = {p["id"] for p in page1["items"]}
    ids2 = {p["id"] for p in page2["items"]}
    check("catalog list: page 2 disjoint", not (ids1 & ids2) and len(ids2) == 20,
          f"{len(ids1)} {len(ids2)}")
    check("catalog list: page 2 continues page 1",
          max(ids1) < min(ids2), f"{max(ids1)} {min(ids2)}")

    status, body = get("/api/catalog/products?q=usb-c")
    items = body.get("items", [])
    check("catalog list: q filter", status == 200 and body.get("total", 0) > 0
          and all("usb-c" in p["name"].lower() or "usb-c" in p["sku"].lower() for p in items),
          str(body)[:200])


def test_catalog_errors() -> None:
    status, body = get("/api/catalog/products?category=nope")
    check("catalog: unknown category 400", status == 400 and error_of(body) == "unknown category",
          f"{status} {body}")
    for bad in ("0", "101", "abc"):
        status, body = get(f"/api/catalog/products?limit={bad}")
        check(f"catalog: limit={bad} -> 400", status == 400 and error_of(body) == "invalid limit",
              f"{status} {body}")
    for bad in ("0", "abc"):
        status, body = get(f"/api/catalog/products?page={bad}")
        check(f"catalog: page={bad} -> 400", status == 400 and error_of(body) == "invalid page",
              f"{status} {body}")


def test_catalog_detail() -> None:
    status, body = get("/api/catalog/products/601")
    check("catalog detail: 200", status == 200 and body.get("id") == 601
          and body.get("category") == "electronics", f"{status} {body}")
    check("catalog detail: timestamp format",
          bool(TS_RE.match(body.get("updatedAt", ""))) and body.get("unitPriceCents", 0) >= 499)

    status, body = get("/api/catalog/products/999999")
    check("catalog detail: unknown -> 404", status == 404 and error_of(body) == "product not found",
          f"{status} {body}")
    status, body = get("/api/catalog/products/abc")
    check("catalog detail: bad id -> 400", status == 400 and error_of(body) == "invalid product id",
          f"{status} {body}")


# ---------------------------------------------------------------- orders ---

def test_orders_list() -> None:
    status, body = get("/api/orders")
    check("orders list: 200 + shape", status == 200 and set(body) == {"items", "count", "limit", "nextCursor"},
          str(body)[:200])
    check("orders list: default limit 20, total 72000",
          len(body.get("items", [])) == 20 and body.get("limit") == 20 and body.get("count") == 72000,
          f"len={len(body.get('items', []))} count={body.get('count')} limit={body.get('limit')}")
    keys = [order_key(i) for i in body.get("items", [])]
    check("orders list: ordered createdAt desc, id desc", keys == sorted(keys, reverse=True), str(keys[:3]))
    item = body["items"][0]
    check("orders list: item shape",
          {"id", "orderNo", "status", "priority", "warehouse", "customer", "itemCount",
           "totalCents", "items", "createdAt", "updatedAt"} <= set(item), str(item.keys()))
    check("orders list: totals consistent",
          item["itemCount"] == len(item["items"])
          and item["totalCents"] == sum(i["lineTotalCents"] for i in item["items"])
          and all(i["lineTotalCents"] == i["quantity"] * i["unitPriceCents"] for i in item["items"]),
          str(item)[:200])

    status, body = get("/api/orders?status=PICKING&limit=50")
    check("orders list: status filter", status == 200 and len(body["items"]) == 50
          and all(i["status"] == "PICKING" for i in body["items"])
          and 0 < body["count"] <= 72000, f"count={body.get('count')}")
    keys = [order_key(i) for i in body["items"]]
    check("orders list: filtered order", keys == sorted(keys, reverse=True))

    _, one = get("/api/orders?status=PICKING&limit=1")
    check("orders list: count ignores limit", one["count"] == body["count"],
          f"{one['count']} != {body['count']}")

    status, body = get("/api/orders?warehouse=WH-EAST&status=SHIPPED&priority=URGENT&limit=10")
    check("orders list: filters combine (AND)", status == 200 and len(body["items"]) > 0
          and all(i["warehouse"] == "WH-EAST" and i["status"] == "SHIPPED"
                  and i["priority"] == "URGENT" for i in body["items"]), str(body)[:200])

    status, body = get("/api/orders?customerId=999999")
    check("orders list: unknown customer -> empty", status == 200 and body["count"] == 0
          and body["items"] == [] and body["nextCursor"] is None, str(body)[:200])


def test_orders_validation() -> None:
    cases = [
        ("status=picking", "invalid status"),
        ("status=NOPE", "invalid status"),
        ("priority=LOW", "invalid priority"),
        ("warehouse=WH-X", "invalid warehouse"),
        ("customerId=abc", "invalid customerId"),
        ("customerId=0", "invalid customerId"),
        ("limit=0", "invalid limit"),
        ("limit=51", "invalid limit"),
        ("limit=abc", "invalid limit"),
        ("cursor=not-a-cursor", "invalid cursor"),
        ("cursor=", "invalid cursor"),
    ]
    for query, expected in cases:
        status, body = get(f"/api/orders?{query}")
        check(f"orders list: {query} -> 400 {expected}", status == 400 and error_of(body) == expected,
              f"{status} {body}")


def walk_customer_orders() -> None:
    """No gaps / no duplicates / stable count while walking a small result set."""
    seen: list[tuple[str, int]] = []
    cursor = None
    count = None
    pages = 0
    while True:
        path = "/api/orders?customerId=42&limit=20"
        if cursor is not None:
            path += "&cursor=" + cursor
        status, body = get(path)
        check(f"orders cursor walk: page {pages + 1} 200", status == 200, str(status))
        if status != 200:
            return
        if count is None:
            count = body["count"]
        check(f"orders cursor walk: stable count (page {pages + 1})", body["count"] == count,
              f"{body['count']} != {count}")
        seen.extend(order_key(i) for i in body["items"])
        pages += 1
        cursor = body["nextCursor"]
        if cursor is None:
            break
        if pages > 50:
            check("orders cursor walk: terminated", False, "more than 50 pages")
            return
    ids = [i for _, i in seen]
    check("orders cursor walk: no duplicates", len(ids) == len(set(ids)), f"{len(ids)} vs {len(set(ids))}")
    check("orders cursor walk: collected == count", len(seen) == count, f"{len(seen)} != {count}")
    check("orders cursor walk: globally ordered", seen == sorted(seen, reverse=True))
    check("orders cursor walk: last page nextCursor null", pages >= 1)

    # reusing a page-1 cursor with the same filters continues strictly after it
    _, first = get("/api/orders?customerId=42&limit=5")
    if first.get("nextCursor"):
        _, nxt = get("/api/orders?customerId=42&limit=5&cursor=" + first["nextCursor"])
        check("orders cursor: continues after last item",
              len(nxt.get("items", [])) > 0
              and order_key(nxt["items"][0]) < order_key(first["items"][-1]),
              f"{order_key(first['items'][-1])} vs {order_key(nxt['items'][0])}")


def test_order_detail() -> None:
    status, body = get("/api/orders/24000")
    check("order detail: 200 + id", status == 200 and body.get("id") == 24000, f"{status} {body}")
    check("order detail: item totals",
          body["itemCount"] == len(body["items"])
          and body["totalCents"] == sum(i["lineTotalCents"] for i in body["items"])
          and all(i["lineTotalCents"] == i["quantity"] * i["unitPriceCents"] for i in body["items"]),
          str(body)[:200])
    events = body.get("events", [])
    keys = [(e["createdAt"], e["id"]) for e in events]
    check("order detail: events ordered asc", keys == sorted(keys), str(keys[:3]))
    check("order detail: first event is ORDER_CREATED",
          len(events) > 0 and events[0]["type"] == "ORDER_CREATED"
          and events[0]["createdAt"] == body["createdAt"], str(events[:1]))
    check("order detail: timestamps + tier",
          bool(TS_RE.match(body["createdAt"])) and bool(TS_RE.match(body["updatedAt"]))
          and body["customer"]["tier"] in ("STANDARD", "SILVER", "GOLD"))

    status, body = get("/api/orders/999999")
    check("order detail: unknown -> 404", status == 404 and error_of(body) == "order not found",
          f"{status} {body}")
    status, body = get("/api/orders/abc")
    check("order detail: bad id -> 400", status == 400 and error_of(body) == "invalid order id",
          f"{status} {body}")

    # list entry and detail agree; catalog data matches its source of truth
    _, listing = get("/api/orders?status=PICKING&limit=1")
    listed = listing["items"][0]
    _, detail = get(f"/api/orders/{listed['id']}")
    check("list item == detail (items, totals, status, timestamps)",
          listed["items"] == detail["items"] and listed["totalCents"] == detail["totalCents"]
          and listed["itemCount"] == detail["itemCount"] and listed["status"] == detail["status"]
          and listed["createdAt"] == detail["createdAt"] and listed["updatedAt"] == detail["updatedAt"])
    product = detail["items"][0] if detail["items"] else None
    if product:
        status, cat = get(f"/api/catalog/products/{product['productId']}")
        check("detail line item matches catalog product",
              status == 200 and cat["sku"] == product["sku"] and cat["name"] == product["name"]
              and cat["category"] == product["category"], f"{status} {cat}")


# --------------------------------------------------------------- summary ---

def check_summary(body: dict, label: str) -> None:
    check(f"summary [{label}]: 12 categories", len(body.get("byCategory", [])) == 12,
          str(len(body.get("byCategory", []))))
    check(f"summary [{label}]: 5 statuses, 4 warehouses",
          [s["status"] for s in body.get("byStatus", [])] == STATUSES
          and len(body.get("byWarehouse", [])) == 4,
          str(body.get("byStatus", []))[:200])
    check(f"summary [{label}]: status sums",
          sum(s["orderCount"] for s in body["byStatus"]) == body["orderCount"]
          and sum(s["revenueCents"] for s in body["byStatus"]) == body["revenueCents"])
    check(f"summary [{label}]: warehouse sums",
          sum(w["orderCount"] for w in body["byWarehouse"]) == body["orderCount"]
          and sum(w["revenueCents"] for w in body["byWarehouse"]) == body["revenueCents"])
    check(f"summary [{label}]: category sums",
          sum(c["units"] for c in body["byCategory"]) == body["units"]
          and sum(c["revenueCents"] for c in body["byCategory"]) == body["revenueCents"])
    wh = body["byWarehouse"]
    check(f"summary [{label}]: warehouse ordering",
          wh == sorted(wh, key=lambda w: (-w["orderCount"], w["warehouse"])))
    cat = body["byCategory"]
    check(f"summary [{label}]: category ordering",
          cat == sorted(cat, key=lambda c: (-c["revenueCents"], c["category"])))
    check(f"summary [{label}]: categories complete",
          sorted(c["category"] for c in cat) == CATEGORIES)


def test_summary() -> None:
    status, day = get("/api/orders/summary?from=2026-11-15&to=2026-11-15")
    check("summary: 200", status == 200 and day.get("from") == "2026-11-15"
          and day.get("to") == "2026-11-15", f"{status} {str(day)[:200]}")
    check("summary: non-empty day", day.get("orderCount", 0) > 0 and day.get("revenueCents", 0) > 0,
          str(day.get("orderCount")))
    check_summary(day, "2026-11-15")

    status, empty = get("/api/orders/summary?from=2026-01-01&to=2026-01-01")
    check("summary: empty range -> zeros", status == 200 and empty["orderCount"] == 0
          and empty["revenueCents"] == 0 and empty["units"] == 0
          and all(s["orderCount"] == 0 and s["revenueCents"] == 0 for s in empty["byStatus"]),
          str(empty)[:200])
    check("summary: empty range categories are all 12 zero rows, sorted alphabetically",
          [c["category"] for c in empty["byCategory"]] == CATEGORIES
          and all(c["units"] == 0 and c["revenueCents"] == 0 for c in empty["byCategory"]))

    # a range of whole days adds up: two consecutive single days == their 2-day range
    status, day_before = get("/api/orders/summary?from=2026-11-14&to=2026-11-14")
    check("summary: 2026-11-14 200", status == 200)
    status, both = get("/api/orders/summary?from=2026-11-14&to=2026-11-15")
    check("summary: 2-day range 200", status == 200 and both.get("from") == "2026-11-14"
          and both.get("to") == "2026-11-15", f"{status} {str(both)[:200]}")
    check("summary: whole-day additivity",
          both.get("orderCount") == day["orderCount"] + day_before["orderCount"]
          and both.get("revenueCents") == day["revenueCents"] + day_before["revenueCents"]
          and both.get("units") == day["units"] + day_before["units"],
          f"{both.get('orderCount')} vs {day['orderCount']} + {day_before['orderCount']}")
    check_summary(both, "2026-11-14..15")

    for query in ("", "from=2026-11-15", "to=2026-11-15", "from=2026-13-01&to=2026-13-01",
                  "from=bad&to=2026-11-15"):
        status, body = get("/api/orders/summary?" + query)
        check(f"summary: '{query}' -> 400 invalid date",
              status == 400 and error_of(body) == "invalid date", f"{status} {body}")
    status, body = get("/api/orders/summary?from=2026-11-16&to=2026-11-15")
    check("summary: from > to -> 400 invalid date range",
          status == 400 and error_of(body) == "invalid date range", f"{status} {body}")
    status, body = get("/api/orders/summary?from=2026-11-01&to=2026-11-20")
    check("summary: range > 7 days -> 400 date range too large",
          status == 400 and error_of(body) == "date range too large", f"{status} {body}")


def main() -> int:
    print(f"OrderAtlas contract tests against {BASE}")
    for test in (
        test_health,
        test_catalog_categories,
        test_catalog_list,
        test_catalog_errors,
        test_catalog_detail,
        test_orders_list,
        test_orders_validation,
        walk_customer_orders,
        test_order_detail,
        test_summary,
    ):
        try:
            test()
        except Exception as exc:  # noqa: BLE001 — a crash is a failed test, keep going
            FAILED.append(f"{test.__name__}: crashed: {exc!r}")
            print(f"FAIL: {test.__name__} crashed: {exc!r}")

    total = PASSED + len(FAILED)
    print()
    print(f"{PASSED}/{total} checks passed")
    if FAILED:
        print("FAILED checks:")
        for line in FAILED:
            print("  - " + line)
        return 1
    print("OK — contract tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
