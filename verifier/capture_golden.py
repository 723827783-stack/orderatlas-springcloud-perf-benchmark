#!/usr/bin/env python3
"""Capture the baseline expectations used by verify.py from a RUNNING initial stack.

This is a provenance helper, not part of the acceptance run.  It must be run
against the unmodified starter (`initial/`) stack, with the gateway on
127.0.0.1:8080, and writes `golden.json` next to itself.

The verifier itself never calls this file: `verify.py` only reads the frozen
`golden.json` fixture (expected counts / ids / details / summaries captured
from the starter) plus values re-derived from the candidate's own responses
(for self-consistency).  That keeps expected values independent of the
candidate's implementation.

Usage:  python3 verifier/capture_golden.py [--base http://127.0.0.1:8080]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 20261226

STATUSES = ["PENDING", "PICKING", "SHIPPED", "DELIVERED", "CANCELLED"]
PRIORITIES = ["NORMAL", "HIGH", "URGENT"]
WAREHOUSES = ["WH-EAST", "WH-NORTH", "WH-SOUTH", "WH-WEST"]


def get(base, path):
    req = urllib.request.Request(base + path, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def fetch_all_catalog(base):
    items = []
    page = 1
    while True:
        status, body = get(base, "/api/catalog/products?limit=100&page=%d" % page)
        if status != 200:
            raise SystemExit("catalog page %d -> HTTP %s" % (page, status))
        page_items = body["items"]
        items.extend(page_items)
        if not page_items or len(items) >= body["total"]:
            break
        page += 1
    if len(items) != 2400:
        raise SystemExit("expected 2400 products, got %d" % len(items))
    return items


def catalog_digest(items):
    ordered = sorted(items, key=lambda p: p["id"])
    payload = json.dumps(ordered, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--out", default=os.path.join(HERE, "golden.json"))
    args = ap.parse_args()
    base = args.base.rstrip("/")
    rng = random.Random(SEED)

    golden = {
        "captured_from": "unmodified initial starter (seed 20261226)",
        "counts": {},
        "first_ids": {},
        "details": {},
        "summaries": {},
        "customer_counts": {},
    }

    # ---- counts for a broad set of filter queries -------------------------
    count_queries = [""]
    count_queries += ["status=" + s for s in STATUSES]
    count_queries += ["priority=" + p for p in PRIORITIES]
    count_queries += ["warehouse=" + w for w in WAREHOUSES]
    count_queries += [
        "customerId=42",
        "customerId=1",
        "customerId=1200",
        "customerId=1201",
        "customerId=999999",
        "warehouse=WH-EAST&status=SHIPPED",
        "warehouse=WH-EAST&status=SHIPPED&priority=URGENT",
        "warehouse=WH-NORTH&priority=HIGH",
        "warehouse=WH-SOUTH&priority=NORMAL",
        "warehouse=WH-WEST&priority=URGENT",
        "status=DELIVERED&priority=HIGH",
        "status=CANCELLED&priority=URGENT",
        "status=PENDING&priority=URGENT",
        "customerId=42&status=DELIVERED",
        "customerId=42&priority=HIGH",
        "customerId=42&warehouse=WH-EAST",
        "customerId=42&status=PICKING",
    ]
    for w in WAREHOUSES:
        for s in STATUSES:
            count_queries.append("warehouse=%s&status=%s" % (w, s))
    for s in STATUSES:
        for p in PRIORITIES:
            count_queries.append("status=%s&priority=%s" % (s, p))
    for w in WAREHOUSES:
        for p in PRIORITIES:
            count_queries.append("warehouse=%s&priority=%s" % (w, p))
    count_queries = list(dict.fromkeys(count_queries))

    for q in count_queries:
        status, body = get(base, "/api/orders?limit=1" + ("&" + q if q else ""))
        if status != 200:
            raise SystemExit("count query %r -> HTTP %s %s" % (q, status, body))
        golden["counts"][q] = body["count"]
        print("count %-55s %s" % (q or "<all>", body["count"]))

    # ---- first-page id lists ---------------------------------------------
    list_queries = [
        "",
        "limit=20",
        "status=PICKING&limit=50",
        "priority=URGENT&limit=50",
        "warehouse=WH-EAST&status=SHIPPED&limit=50",
        "customerId=42&limit=50",
        "customerId=42&limit=5",
        "status=PICKING&limit=1",
        "status=DELIVERED&priority=HIGH&limit=50",
        "warehouse=WH-SOUTH&status=PENDING&limit=50",
    ]
    for q in list_queries:
        status, body = get(base, "/api/orders?" + q)
        if status != 200:
            raise SystemExit("list query %r -> HTTP %s %s" % (q, status, body))
        golden["first_ids"][q] = [item["id"] for item in body["items"]]
        print("first_ids %-55s n=%d first=%s" % (q or "<all>", len(body["items"]), body["items"][0]["id"]))

    # page 2 of the PICKING listing (cursor from page 1) for fixed workload 5
    st, first = get(base, "/api/orders?status=PICKING&limit=50")
    cur = first.get("nextCursor")
    st2, second = get(base, "/api/orders?status=PICKING&limit=50&cursor=" + cur)
    if st2 != 200:
        raise SystemExit("page2 failed")
    golden["first_ids"]["status=PICKING&limit=50&cursor=<page1>"] = [i["id"] for i in second["items"]]

    # ---- a medium-size filter query for full cursor walks ------------------
    walk_candidates = []
    for k, c in golden["counts"].items():
        if k and 70 <= c <= 400:
            walk_candidates.append((k, c))
    walk_candidates.sort(key=lambda kc: (kc[1], kc[0]))
    if not walk_candidates:
        raise SystemExit("no medium walk query found")
    golden["walk_query"], golden["walk_count"] = walk_candidates[0]
    print("walk query:", golden["walk_query"], golden["walk_count"])

    # ---- random customer ids + expected counts ----------------------------
    sample = rng.sample(range(1, 1201), 80)
    for cid in sample:
        status, body = get(base, "/api/orders?customerId=%d&limit=1" % cid)
        if status != 200:
            raise SystemExit("customer count %d -> %s" % (cid, status))
        golden["customer_counts"][str(cid)] = body["count"]
    print("customer counts captured:", len(golden["customer_counts"]))

    # ---- detail goldens: fixed 24000 + 60 random ids ----------------------
    detail_ids = [24000] + rng.sample([i for i in range(1, 72001) if i != 24000], 60)
    for oid in detail_ids:
        status, body = get(base, "/api/orders/%d" % oid)
        if status != 200:
            raise SystemExit("detail %d -> %s" % (oid, status))
        golden["details"][str(oid)] = body
    print("details captured:", len(golden["details"]))

    # ---- summary goldens ---------------------------------------------------
    summary_ranges = [
        ("2026-11-15", "2026-11-15"),
        ("2026-11-14", "2026-11-14"),
        ("2026-11-14", "2026-11-15"),
        ("2026-11-16", "2026-11-16"),
        ("2026-06-01", "2026-06-01"),
        ("2026-12-01", "2026-12-01"),
        ("2026-01-01", "2026-01-01"),
        ("2026-11-30", "2026-12-01"),
    ]
    for a, b in summary_ranges:
        status, body = get(base, "/api/orders/summary?from=%s&to=%s" % (a, b))
        if status != 200:
            raise SystemExit("summary %s..%s -> %s %s" % (a, b, status, body))
        golden["summaries"]["%s..%s" % (a, b)] = body
        print("summary %s..%s orderCount=%s" % (a, b, body.get("orderCount")))

    # ---- hardened golden: every seeded day 2026-06-01..2026-11-30 ----------
    # (one slow ~4 s summary request per day on the starter -> ~12 min serially)
    golden["summaries_by_day"] = {}
    d0, d1 = date(2026, 6, 1), date(2026, 11, 30)
    for i in range((d1 - d0).days + 1):
        day = (d0 + timedelta(days=i)).isoformat()
        status, body = get(base, "/api/orders/summary?from=%s&to=%s" % (day, day))
        if status != 200:
            raise SystemExit("summary day %s -> %s %s" % (day, status, body))
        golden["summaries_by_day"][day] = body
        if (i + 1) % 20 == 0:
            print("summaries_by_day %d/%d" % (i + 1, (d1 - d0).days + 1))
    print("summaries_by_day captured:", len(golden["summaries_by_day"]))

    # ---- hardened golden: first page ids for every sampled customer ---------
    for cid in sorted(golden["customer_counts"], key=int):
        key = "customerId=%s&limit=50" % cid
        status, body = get(base, "/api/orders?" + key)
        if status != 200:
            raise SystemExit("customer first page %s -> %s" % (key, status))
        golden["first_ids"][key] = [item["id"] for item in body["items"]]
    print("customer first_ids captured")

    # ---- hardened golden: expected cursor pages 2 and 3 for every combo -----
    golden["cursor_pages"] = {}
    for field, values in (("status", STATUSES), ("priority", PRIORITIES), ("warehouse", WAREHOUSES)):
        for v in values:
            for limit in (10, 20, 50):
                fq = "%s=%s" % (field, v)
                cur = None
                for page in (1, 2, 3):
                    path = "/api/orders?%s&limit=%d" % (fq, limit)
                    if cur:
                        path += "&cursor=" + urllib.parse.quote(cur, safe="")
                    status, body = get(base, path)
                    if status != 200:
                        raise SystemExit("cursor %s limit %d page %d -> %s" % (fq, limit, page, status))
                    if page in (2, 3):
                        golden["cursor_pages"]["%s&limit=%d&page=%d" % (fq, limit, page)] = \
                            [item["id"] for item in body["items"]]
                    cur = body.get("nextCursor")
                    if page < 3 and not cur:
                        break
    print("cursor_pages captured:", len(golden["cursor_pages"]))

    # ---- hardened golden: full status+priority+warehouse walk (limit=7) -----
    wq = "warehouse=WH-EAST&status=SHIPPED&priority=URGENT"
    wlimit = 7
    cur = None
    walk_ids = []
    first_ids = None
    pages = 0
    while True:
        path = "/api/orders?%s&limit=%d" % (wq, wlimit)
        if cur:
            path += "&cursor=" + urllib.parse.quote(cur, safe="")
        status, body = get(base, path)
        if status != 200:
            raise SystemExit("walk2 page %d -> %s" % (pages + 1, status))
        page_ids = [item["id"] for item in body["items"]]
        if pages == 0:
            first_ids = page_ids
        walk_ids.extend(page_ids)
        pages += 1
        cur = body.get("nextCursor")
        if not cur:
            break
    if len(walk_ids) != golden["counts"][wq] or len(set(walk_ids)) != len(walk_ids):
        raise SystemExit("walk2 collected %d ids for count %d" % (len(walk_ids), golden["counts"][wq]))
    golden["walk2"] = {"query": wq, "count": golden["counts"][wq], "limit": wlimit,
                       "pages": pages, "first_ids": first_ids}
    print("walk2 captured: %d pages, %d ids" % (pages, len(walk_ids)))

    # ---- hardened golden: sha256 of the visible contract tests -------------
    ct = os.path.join(os.path.dirname(HERE), "initial", "tests", "contract_test.py")
    with open(ct, "rb") as fh:
        golden["contract_test_sha256"] = hashlib.sha256(fh.read()).hexdigest()
    print("contract_test sha256:", golden["contract_test_sha256"])

    # ---- sha256 of every pristine initial file (fresh-seed oracle pristineness) ----
    # verify.py's fresh-seed phase runs the unmodified starter as the value
    # oracle; these hashes refuse a --baseline tree that was patched.
    initial_root = os.path.join(os.path.dirname(HERE), "initial")
    bfiles = {}
    for dirpath, dirnames, filenames in os.walk(initial_root):
        dirnames[:] = [d for d in dirnames if d not in ("target", "run", ".git", "__pycache__")]
        for fn in filenames:
            if fn.endswith(".pyc") or fn == ".DS_Store":
                continue
            bp = os.path.join(dirpath, fn)
            with open(bp, "rb") as fh:
                bfiles[os.path.relpath(bp, initial_root)] = hashlib.sha256(fh.read()).hexdigest()
    golden["baseline_initial_sha256"] = bfiles
    print("baseline initial files hashed:", len(bfiles))

    # ---- catalog snapshot digest ------------------------------------------
    catalog = fetch_all_catalog(base)
    golden["catalog_total"] = 2400
    golden["catalog_digest"] = catalog_digest(catalog)
    status, cats = get(base, "/api/catalog/categories")
    golden["categories"] = cats
    print("catalog digest:", golden["catalog_digest"])

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(golden, fh, indent=1, sort_keys=True)
    print("wrote", args.out, os.path.getsize(args.out), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
