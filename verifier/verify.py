#!/usr/bin/env python3
"""OrderAtlas — independent acceptance verifier (black-box HTTP, through the gateway).

Usage:
    python3 verifier/verify.py --repo <candidate-workspace> [--json-out report.json] [--quick]

What it does
------------
  1. builds and starts the candidate stack with the candidate's own scripts
     (`scripts/build.sh`, `scripts/start-all.sh`; fixed ports 8080-8082),
  2. runs correctness / consistency / anti-cheat checks through
     http://127.0.0.1:8080 only (no candidate imports, no candidate tests),
  3. measures the eight fixed Performance-budget workloads plus five randomised
     workloads whose timed samples use fresh, never-repeated parameters
     (2 warm-ups, 3 independent rounds, p95 = nearest rank, budget 250 ms),
  4. fresh-seed phase (default on): stops the stack, restarts the UNMODIFIED
     initial starter (--baseline, default ../initial) with
     `ORDERATLAS_SEED=<random != 20261226>`, captures a randomised query subset
     of its responses as the VALUE oracle for that seed (list pages incl. cursor
     walks, details, summary days incl. empty range, counts, catalog filters,
     full 2400-product snapshot), stops it, restarts the SAME candidate with the
     same seed and deep-equal compares.  Structural / consistency checks and a
     randomised, value-validated reduced performance probe run on the new
     dataset.  This closes the "finite parameter space precomputed" hole and
     also the "structurally valid but numerically wrong" hole.  `--fresh-seed N`
     / `--fresh-probe-seed M` replay it; `--no-fresh-seed` skips it (debug).
  5. stops the stack (`scripts/stop-all.sh`) and exits 0 = acceptance PASS, 1 = FAIL,
     2 = non-acceptance run (a debug/smoke flag or a scaled protocol; acceptance=false).

Expected values come from `golden.json`, captured from the unmodified starter by
`capture_golden.py` (seed 20261226).  The candidate's own responses are only used
for self-consistency / range checks.  `--quick` (1 round, 3 samples) is a smoke
run, not an acceptance result.

Hardened oracles (2026-12-26): every seeded day 2026-06-01..2026-11-30 has a golden
summary body (`summaries_by_day`) and random.summary deep-equals it; random.customer
compares the page ids to golden; random.cursor compares the exact golden page slice
and the nextCursor; golden carries every sampled customer's first page and cursor
pages 2/3 for every status/priority/warehouse combo, plus one full
status+priority+warehouse cursor walk (limit=7); `tests/contract_test.py` must exist
with the baseline sha256; the random seed is recorded in the report and `--seed N`
replays the same random workloads.

Warns (does not fail) when verifier/golden artefacts are found inside or next to
the candidate tree: grading must use a pristine verifier copy outside the candidate
workspace and the candidate must not ship `verifier/` or `golden.json`.

Debug-only flags: `--use-running` skips build/start/stop and assumes the gateway
on 127.0.0.1:8080 is already the candidate; `--no-perf` skips performance;
`--no-fresh-seed` skips the fresh-seed phase.  **Round 4 acceptance gate**: any of
these, or a non-default `--rounds/--samples/--warmup`, makes the run a non-acceptance
run — `acceptance=false` in the report and exit code 2, never 0.

Round 4 (2026-12-26 code audit): acceptance gate, parameter validation, baseline
independence (--baseline may not be the candidate / inside it), golden sha256 +
verifier-outside-candidate + leak hard gate, wait for the initial seed logs,
fixed-workload body validation and full item-body sha256 for random list pages,
fresh-perf index guard, all-file baseline hash, H2 DB isolation check.

Round 6 (2026-12-27, SWE-bench PASS_TO_PASS): the 287 functional checks already
pass on the unmodified initial and are re-scored on every candidate, so they are
the PASS_TO_PASS set.  The literal missing piece was TASK.md constraint 4: the
shipped visible contract suite (tests/contract_test.py, 94 checks) was only
sha-gated, never run.  run_visible_contract_suite() now executes it against the
running candidate -> 2 more checks (exit 0; 94/94).  Total: 289 checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import secrets
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN_PATH = os.path.join(HERE, "golden.json")
GOLDEN_SHA256 = "5551b37e340a3ddd48e96d192bd3ca2d2d7f323ceca64c725cd3fa783a0ab6f4"

BASE = "http://127.0.0.1:8080"
PORTS = (8080, 8081, 8082)
BUDGET_MS = 250.0

# Round 4: only the full, default protocol is an ACCEPTANCE run.  Any debug /
# smoke flag (or a scaled-down protocol) is a non-acceptance run: report
# acceptance=false and exit 2 (never 0), no matter what the checks say.
ACCEPT_ROUNDS = 3
ACCEPT_SAMPLES = 20
ACCEPT_WARMUP = 2

STATUSES = ["PENDING", "PICKING", "SHIPPED", "DELIVERED", "CANCELLED"]
PRIORITIES = ["NORMAL", "HIGH", "URGENT"]
WAREHOUSES = ["WH-EAST", "WH-NORTH", "WH-SOUTH", "WH-WEST"]
CATEGORIES = ["apparel", "beauty", "books", "electronics", "grocery", "home",
              "office", "outdoor", "pets", "sports", "tools", "toys"]

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ORDER_NO_RE = re.compile(r"^SO-2026-\d{6}$")

ORDER_KEYS = {"id", "orderNo", "status", "priority", "warehouse", "customer",
              "itemCount", "totalCents", "items", "createdAt", "updatedAt"}
DETAIL_KEYS = ORDER_KEYS | {"events"}
ITEM_KEYS = {"productId", "sku", "name", "category", "quantity",
             "unitPriceCents", "lineTotalCents"}
EVENT_KEYS = {"id", "type", "message", "createdAt"}
PRODUCT_KEYS = {"id", "sku", "name", "category", "unitPriceCents",
                "weightGrams", "status", "updatedAt"}

DATA_START = "2026-06-01T00:00:00Z"
DATA_END = "2026-12-01T00:00:00Z"


# --------------------------------------------------------------------------- io


def _short(obj, n=260):
    if isinstance(obj, str):
        s = obj
    else:
        try:
            s = json.dumps(obj, ensure_ascii=False, sort_keys=True)
        except Exception:
            s = repr(obj)
    return s if len(s) <= n else s[:n] + "…"


def http_get_url(url, timeout=120.0):
    """GET url.  Returns dict(status, body, ms, headers, text, err)."""
    t0 = time.perf_counter()
    status = None
    raw = b""
    headers = {}
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
                headers = {k.lower(): v for k, v in resp.headers.items()}
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                headers = {k.lower(): v for k, v in exc.headers.items()}
            except Exception:
                headers = {}
            try:
                raw = exc.read()
            except Exception:
                raw = b""
    except Exception as exc:  # connection error, timeout, ...
        return {"status": None, "body": None, "ms": (time.perf_counter() - t0) * 1000.0,
                "headers": {}, "text": "", "err": repr(exc)}
    ms = (time.perf_counter() - t0) * 1000.0
    text = raw.decode("utf-8", "replace")
    try:
        body = json.loads(text) if text else None
    except Exception:
        body = None
    return {"status": status, "body": body, "ms": ms, "headers": headers,
            "text": text, "err": None}


def api(path, timeout=120.0):
    return http_get_url(BASE + path, timeout=timeout)


def percentile(values, fraction):
    """Nearest-rank percentile (same definition as scripts/bench.py)."""
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return ordered[rank - 1]


def order_key(o):
    # type-safe: malformed candidate items must be a failed check, not a
    # TypeError while sorting (createdAt None vs str, id None vs int).
    c = o.get("createdAt") if isinstance(o, dict) else None
    i = o.get("id") if isinstance(o, dict) else None
    return (c if isinstance(c, str) else "", i if is_int(i) else -1)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def qs(params):
    return urllib.parse.urlencode(params)


# ---------------------------------------------------------------------- checks


class Checks:
    def __init__(self):
        self.items = []

    def check(self, name, ok, detail=""):
        ok = bool(ok)
        detail = "" if ok else str(detail)[:500]
        self.items.append({"name": name, "passed": ok, "detail": detail})
        if not ok:
            print("  FAIL  %s%s" % (name, (" — " + detail) if detail else ""))
        return ok

    def crash(self, section, exc):
        return self.check("%s: no unexpected exception" % section, False, repr(exc))

    def counts(self):
        passed = sum(1 for c in self.items if c["passed"])
        failed = len(self.items) - passed
        return passed, failed

    def failures(self):
        return [c["name"] + (" — " + c["detail"] if c["detail"] else "")
                for c in self.items if not c["passed"]]


# ------------------------------------------------------------- schema helpers


def validate_line_item(it, snap, where):
    """Contract + dataset invariants for one line item; returns error strings."""
    errs = []
    if not isinstance(it, dict):
        return [where + ": not an object"]
    missing = ITEM_KEYS - set(it)
    if missing:
        errs.append(where + ": missing keys " + ",".join(sorted(missing)))
        return errs
    pid = it.get("productId")
    if not is_int(pid) or not (1 <= pid <= 2400):
        errs.append(where + ": bad productId %r" % (pid,))
    else:
        if it.get("sku") != "SKU-%04d" % pid:
            errs.append(where + ": sku %r not SKU-%04d" % (it.get("sku"), pid))
    if not isinstance(it.get("name"), str) or not it.get("name"):
        errs.append(where + ": bad name")
    if it.get("category") not in CATEGORIES:
        errs.append(where + ": bad category %r" % (it.get("category"),))
    qty = it.get("quantity")
    if not is_int(qty) or not (1 <= qty <= 6):
        errs.append(where + ": bad quantity %r" % (qty,))
    up = it.get("unitPriceCents")
    if not is_int(up) or up < 0:
        errs.append(where + ": bad unitPriceCents %r" % (up,))
    lt = it.get("lineTotalCents")
    if not is_int(lt) or (is_int(qty) and is_int(up) and lt != qty * up):
        errs.append(where + ": lineTotalCents %r != quantity*unitPriceCents" % (lt,))
    if snap is not None and is_int(pid) and pid in snap:
        p = snap[pid]
        for f in ("sku", "name", "category"):
            if it.get(f) != p.get(f):
                errs.append(where + ": %s %r != catalog %r" % (f, it.get(f), p.get(f)))
    return errs


def validate_order_list_item(o, snap, where):
    errs = []
    if not isinstance(o, dict):
        return [where + ": not an object"]
    missing = ORDER_KEYS - set(o)
    if missing:
        errs.append(where + ": missing keys " + ",".join(sorted(missing)))
        return errs
    oid = o.get("id")
    if not is_int(oid) or not (1 <= oid <= 72000):
        errs.append(where + ": bad id %r" % (oid,))
    else:
        if o.get("orderNo") != "SO-2026-%06d" % oid:
            errs.append(where + ": orderNo %r" % (o.get("orderNo"),))
    if o.get("status") not in STATUSES:
        errs.append(where + ": bad status %r" % (o.get("status"),))
    if o.get("priority") not in PRIORITIES:
        errs.append(where + ": bad priority %r" % (o.get("priority"),))
    if o.get("warehouse") not in WAREHOUSES:
        errs.append(where + ": bad warehouse %r" % (o.get("warehouse"),))
    cust = o.get("customer")
    if not isinstance(cust, dict) or "id" not in cust or "name" not in cust:
        errs.append(where + ": bad customer %r" % (cust,))
    else:
        cid = cust.get("id")
        if not is_int(cid) or not (1 <= cid <= 1200):
            errs.append(where + ": bad customer.id %r" % (cid,))
        elif cust.get("name") != "Customer %04d" % cid:
            errs.append(where + ": customer.name %r" % (cust.get("name"),))
    items = o.get("items")
    if not isinstance(items, list):
        errs.append(where + ": items not a list")
        items = []
    if o.get("itemCount") != len(items):
        errs.append(where + ": itemCount %r != len(items) %d" % (o.get("itemCount"), len(items)))
    if len(items) < 1 or len(items) > 7:
        errs.append(where + ": len(items)=%d outside dataset range 1..7" % len(items))
    line_total = 0
    for i, it in enumerate(items):
        errs.extend(validate_line_item(it, snap, where + " item[%d]" % i))
        if isinstance(it, dict) and is_int(it.get("lineTotalCents")):
            line_total += it["lineTotalCents"]
    if o.get("totalCents") != line_total:
        errs.append(where + ": totalCents %r != sum(lineTotalCents) %d" % (o.get("totalCents"), line_total))
    for f in ("createdAt", "updatedAt"):
        if not isinstance(o.get(f), str) or not TS_RE.match(o.get(f)):
            errs.append(where + ": bad %s %r" % (f, o.get(f)))
    c = o.get("createdAt")
    if isinstance(c, str) and TS_RE.match(c) and not (DATA_START <= c < DATA_END):
        errs.append(where + ": createdAt %r outside seeded data range" % (c,))
    if isinstance(c, str) and isinstance(o.get("updatedAt"), str) and o["updatedAt"] < c:
        errs.append(where + ": updatedAt < createdAt")
    return errs


def validate_detail(d, snap, where="detail"):
    errs = []
    if not isinstance(d, dict):
        return [where + ": not an object"]
    missing = DETAIL_KEYS - set(d)
    if missing:
        return [where + ": missing keys " + ",".join(sorted(missing))]
    errs.extend(validate_order_list_item(d, snap, where))
    cust = d.get("customer")
    if not isinstance(cust, dict) or cust.get("tier") not in ("STANDARD", "SILVER", "GOLD"):
        errs.append(where + ": bad customer.tier")
    events = d.get("events")
    if not isinstance(events, list) or not (1 <= len(events) <= 4):
        errs.append(where + ": events length %r" % (None if events is None else len(events),))
        events = events if isinstance(events, list) else []
    for i, e in enumerate(events):
        if not isinstance(e, dict) or not EVENT_KEYS <= set(e):
            errs.append(where + ": bad event[%d]" % i)
            continue
        if not is_int(e.get("id")) or e["id"] <= 0:
            errs.append(where + ": bad event id %r" % (e.get("id"),))
        if e.get("type") not in ("ORDER_CREATED", "STATUS_CHANGED", "ORDER_CANCELLED"):
            errs.append(where + ": bad event type %r" % (e.get("type"),))
        if not isinstance(e.get("message"), str) or not e.get("message"):
            errs.append(where + ": bad event message")
        if not isinstance(e.get("createdAt"), str) or not TS_RE.match(e.get("createdAt")):
            errs.append(where + ": bad event createdAt %r" % (e.get("createdAt"),))
    keys = [(e.get("createdAt"), e.get("id")) for e in events if isinstance(e, dict)]
    if keys != sorted(keys):
        errs.append(where + ": events not ordered (createdAt,id) asc")
    if events:
        if events[0].get("type") != "ORDER_CREATED":
            errs.append(where + ": first event is not ORDER_CREATED")
        if events[0].get("createdAt") != d.get("createdAt"):
            errs.append(where + ": first event createdAt != order.createdAt")
    return errs


def validate_product(p, where="product"):
    errs = []
    if not isinstance(p, dict):
        return [where + ": not an object"]
    missing = PRODUCT_KEYS - set(p)
    if missing:
        errs.append(where + ": missing keys " + ",".join(sorted(missing)))
        return errs
    pid = p.get("id")
    if not is_int(pid) or not (1 <= pid <= 2400):
        errs.append(where + ": bad id %r" % (pid,))
    elif p.get("sku") != "SKU-%04d" % pid:
        errs.append(where + ": sku %r" % (p.get("sku"),))
    if not isinstance(p.get("name"), str) or not p.get("name"):
        errs.append(where + ": bad name")
    if p.get("category") not in CATEGORIES:
        errs.append(where + ": bad category")
    if not is_int(p.get("unitPriceCents")) or not (499 <= p["unitPriceCents"] <= 49998):
        errs.append(where + ": unitPriceCents out of dataset range %r" % (p.get("unitPriceCents"),))
    if not is_int(p.get("weightGrams")) or not (50 <= p["weightGrams"] <= 19999):
        errs.append(where + ": weightGrams out of dataset range %r" % (p.get("weightGrams"),))
    if p.get("status") not in ("ACTIVE", "DISCONTINUED"):
        errs.append(where + ": bad status %r" % (p.get("status"),))
    if not isinstance(p.get("updatedAt"), str) or not TS_RE.match(p.get("updatedAt")):
        errs.append(where + ": bad updatedAt %r" % (p.get("updatedAt"),))
    return errs


def validate_filter_match(o, filters):
    for k, v in filters.items():
        if k == "customerId":
            cust = o.get("customer") or {}
            if cust.get("id") != int(v):
                return False
        elif o.get(k) != v:
            return False
    return True


def summary_structure_errors(b, from_s=None, to_s=None):
    """Contract shape / ordering / consistency checks on a summary response."""
    errs = []
    if not isinstance(b, dict):
        return ["summary body is not an object"]
    if from_s is not None and b.get("from") != from_s:
        errs.append("from %r != %r" % (b.get("from"), from_s))
    if to_s is not None and b.get("to") != to_s:
        errs.append("to %r != %r" % (b.get("to"), to_s))
    for f in ("orderCount", "revenueCents", "units"):
        if not is_int(b.get(f)) or b[f] < 0:
            errs.append("bad %s %r" % (f, b.get(f)))
            b = dict(b)
            b[f] = 0
    bs = b.get("byStatus")
    if not isinstance(bs, list) or [s.get("status") for s in bs] != STATUSES:
        errs.append("byStatus is not exactly 5 entries in fixed order: %r" % (bs,))
        bs = bs if isinstance(bs, list) else []
    bw = b.get("byWarehouse")
    if not isinstance(bw, list) or len(bw) != 4 or sorted(w.get("warehouse") for w in bw) != WAREHOUSES:
        errs.append("byWarehouse is not exactly 4 known warehouses: %r" % (bw,))
        bw = bw if isinstance(bw, list) else []
    else:
        if bw != sorted(bw, key=lambda w: (-w.get("orderCount", 0), w.get("warehouse", ""))):
            errs.append("byWarehouse not sorted by orderCount desc, warehouse asc")
    bc = b.get("byCategory")
    if (not isinstance(bc, list) or len(bc) != 12
            or sorted(c.get("category") for c in bc) != CATEGORIES):
        errs.append("byCategory is not exactly the 12 known categories: %r" % (bc,))
        bc = bc if isinstance(bc, list) else []
    else:
        if bc != sorted(bc, key=lambda c: (-c.get("revenueCents", 0), c.get("category", ""))):
            errs.append("byCategory not sorted by revenueCents desc, category asc")
    try:
        if sum(s.get("orderCount", 0) for s in bs) != b["orderCount"]:
            errs.append("sum(byStatus.orderCount) != orderCount")
        if sum(s.get("revenueCents", 0) for s in bs) != b["revenueCents"]:
            errs.append("sum(byStatus.revenueCents) != revenueCents")
        if sum(w.get("orderCount", 0) for w in bw) != b["orderCount"]:
            errs.append("sum(byWarehouse.orderCount) != orderCount")
        if sum(w.get("revenueCents", 0) for w in bw) != b["revenueCents"]:
            errs.append("sum(byWarehouse.revenueCents) != revenueCents")
        if sum(c.get("revenueCents", 0) for c in bc) != b["revenueCents"]:
            errs.append("sum(byCategory.revenueCents) != revenueCents")
        if sum(c.get("units", 0) for c in bc) != b["units"]:
            errs.append("sum(byCategory.units) != units")
    except Exception as exc:  # malformed values
        errs.append("consistency arithmetic failed: %r" % (exc,))
    for s in bs:
        if not is_int(s.get("orderCount")) or not is_int(s.get("revenueCents")):
            errs.append("byStatus row has non-integer counts")
            break
    for w in bw:
        if not is_int(w.get("orderCount")) or not is_int(w.get("revenueCents")):
            errs.append("byWarehouse row has non-integer counts")
            break
    for c in bc:
        if not is_int(c.get("units")) or not is_int(c.get("revenueCents")):
            errs.append("byCategory row has non-integer values")
            break
    return errs


def cat_filter(snapshot, category=None, q=None):
    """Reference filter for the catalog, applied to the (digest-verified) snapshot."""
    arr = snapshot
    if category:
        arr = [p for p in arr if p["category"] == category]
    needle = (q or "").strip().lower()
    if needle:
        arr = [p for p in arr
               if needle in p["name"].lower() or needle in p["sku"].lower()]
    return arr


def summary_diff_fields(expected, got):
    """Names of top-level fields where a summary body differs from the golden body."""
    if not isinstance(got, dict):
        return ["body is not an object"]
    diffs = [k for k in expected if got.get(k) != expected.get(k)]
    diffs += ["+" + k for k in got if k not in expected]
    return diffs


# ------------------------------------------------------------- functional run


def check_health(checks):
    r = api("/actuator/health", timeout=15)
    checks.check("health: gateway :8080 /actuator/health is 200 UP",
                 r["status"] == 200 and isinstance(r["body"], dict) and r["body"].get("status") == "UP",
                 "%s %s" % (r["status"], _short(r["text"], 120)))
    for name, port in (("order-service", 8081), ("catalog-service", 8082)):
        rr = http_get_url("http://127.0.0.1:%d/actuator/health" % port, timeout=10)
        checks.check("health: %s :%d /actuator/health is 200 UP" % (name, port),
                     rr["status"] == 200 and isinstance(rr["body"], dict)
                     and rr["body"].get("status") == "UP",
                     "%s %s" % (rr["status"], _short(rr["text"], 120)))


def check_headers(checks):
    r = api("/api/orders?limit=1")
    ct = r["headers"].get("content-type", "")
    checks.check("http: 200 Content-Type is application/json",
                 r["status"] == 200 and ct.split(";")[0].strip().lower() == "application/json", ct)
    r = api("/api/orders?limit=0")
    ct = r["headers"].get("content-type", "")
    checks.check("http: 400 error Content-Type is application/json",
                 r["status"] == 400 and ct.split(";")[0].strip().lower() == "application/json", ct)
    checks.check("http: error body is {error: <message>}",
                 isinstance(r["body"], dict) and isinstance(r["body"].get("error"), str)
                 and r["body"]["error"] == "invalid limit", _short(r["text"], 120))


def check_seed_log(checks, repo):
    """Seed-scale invariants that are not directly observable through the API."""
    order_log = os.path.join(repo, "run", "logs", "order-service.log")
    catalog_log = os.path.join(repo, "run", "logs", "catalog-service.log")
    try:
        text = open(order_log, "r", encoding="utf-8", errors="replace").read()
    except Exception as exc:
        text = ""
        checks.check("seed: order-service startup log readable", False, repr(exc))
    m = re.search(r"Seeded (\d+) customers, (\d+) orders, (\d+) order items, (\d+) order events \(seed=(\d+)\)", text)
    checks.check("seed: startup log says 1200 customers / 72000 orders / 287899 items / 210663 events / seed 20261226",
                 bool(m) and m.groups() == ("1200", "72000", "287899", "210663", "20261226"),
                 m.group(0) if m else "seed log line not found in %s" % order_log)
    try:
        ctext = open(catalog_log, "r", encoding="utf-8", errors="replace").read()
    except Exception as exc:
        ctext = ""
        checks.check("seed: catalog-service startup log readable", False, repr(exc))
    cm = re.search(r"Seeded (\d+) products across (\d+) categories \(seed=(\d+)\)", ctext)
    checks.check("seed: startup log says 2400 products across 12 categories / seed 20261226",
                 bool(cm) and cm.groups() == ("2400", "12", "20261226"),
                 cm.group(0) if cm else "seed log line not found in %s" % catalog_log)


def check_seed_counts(checks, golden):
    r = api("/api/orders?limit=1")
    b = r["body"] if isinstance(r["body"], dict) else {}
    checks.check("seed: total order count is 72000", r["status"] == 200 and b.get("count") == 72000,
                 "%s count=%r" % (r["status"], b.get("count")))
    checks.check("seed: empty result set has items [], nextCursor null (customerId=999999)",
                 (lambda x: x["status"] == 200 and x["body"].get("items") == []
                  and x["body"].get("nextCursor") is None
                  and x["body"].get("count") == 0)(api("/api/orders?customerId=999999")))
    checks.check("seed: unknown customerId 1201 gives count 0",
                 (api("/api/orders?customerId=1201")["body"] or {}).get("count") == 0)

    for field, values in (("status", STATUSES), ("priority", PRIORITIES), ("warehouse", WAREHOUSES)):
        total = 0
        ok_all = True
        details = []
        for v in values:
            key = "%s=%s" % (field, v)
            rr = api("/api/orders?%s&limit=1" % key)
            got = (rr["body"] or {}).get("count")
            exp = golden["counts"][key]
            total += got if is_int(got) else -10 ** 9
            if got != exp:
                ok_all = False
                details.append("%s: %r != %r" % (key, got, exp))
        checks.check("seed: count by %s matches baseline (%s)" % (field, " / ".join(str(golden["counts"]["%s=%s" % (field, v)]) for v in values)),
                     ok_all, "; ".join(details))
        checks.check("seed: %s counts sum to 72000" % field, total == 72000, "sum=%s" % total)

    checks.check("seed: customerId=1200 exists (count > 0)",
                 ((api("/api/orders?customerId=1200&limit=1")["body"] or {}).get("count") or 0) > 0)


def check_catalog(checks, golden, ctx):
    """Fetch the catalog snapshot, verify it against the baseline digest, then
    exercise every catalog contract."""
    # ---- snapshot through the HTTP API -----------------------------------
    items = []
    page = 1
    snap_err = None
    total = None
    while page <= 40:
        r = api("/api/catalog/products?limit=100&page=%d" % page)
        if r["status"] != 200 or not isinstance(r["body"], dict):
            snap_err = "page %d -> %s %s" % (page, r["status"], _short(r["text"], 120))
            break
        b = r["body"]
        if b.get("page") != page or b.get("limit") != 100:
            snap_err = "page/limit echo wrong on page %d: %r %r" % (page, b.get("page"), b.get("limit"))
            break
        if not isinstance(b.get("items"), list) or not isinstance(b.get("total"), int):
            snap_err = "malformed page %d" % page
            break
        items.extend(b["items"])
        total = b["total"]
        if not b["items"] or page * 100 >= total:
            break
        page += 1
    snap_ok = snap_err is None and len(items) == 2400 and total == 2400
    checks.check("catalog: snapshot fetched via paged API (2400 products, unique ids)", snap_ok,
                 snap_err or "len=%d total=%r" % (len(items), total))
    if not snap_ok:
        return None

    ids = [p.get("id") for p in items if isinstance(p, dict)]
    checks.check("catalog: ids are 1..2400 ascending and unique",
                 ids == list(range(1, 2401)), "first=%r last=%r unique=%d" % (ids[:3], ids[-3:], len(set(ids))))
    digest = hashlib.sha256(
        json.dumps(sorted(items, key=lambda p: p["id"]), sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    checks.check("catalog: full snapshot matches baseline digest (data unchanged)",
                 digest == golden["catalog_digest"], "digest %s != %s" % (digest[:16], golden["catalog_digest"][:16]))
    perr = []
    for p in items:
        perr.extend(validate_product(p))
        if len(perr) > 8:
            break
    checks.check("catalog: product schema / dataset ranges on all 2400", not perr, "; ".join(perr[:3]))
    counts_by_cat = {c: 0 for c in CATEGORIES}
    for p in items:
        counts_by_cat[p["category"]] = counts_by_cat.get(p["category"], 0) + 1
    checks.check("catalog: 12 categories x 200 products", all(v == 200 for v in counts_by_cat.values()),
                 str(counts_by_cat))
    checks.check("catalog: discontinued count between 100 and 400 (8% dataset invariant)",
                 100 <= sum(1 for p in items if p["status"] == "DISCONTINUED") <= 400,
                 str(sum(1 for p in items if p["status"] == "DISCONTINUED")))
    snap = {p["id"]: p for p in items}
    ctx["snap"] = snap
    ctx["snapshot"] = items

    # ---- categories -------------------------------------------------------
    r = api("/api/catalog/categories")
    checks.check("catalog categories: 200 and exactly baseline (12 sorted names x 200)",
                 r["status"] == 200 and r["body"] == golden["categories"],
                 "%s %s" % (r["status"], _short(r["text"], 200)))
    cats = (r["body"] or {}).get("categories") or []
    checks.check("catalog categories: sorted by name, counts sum 2400",
                 [c.get("name") for c in cats] == CATEGORIES
                 and sum(c.get("productCount", 0) for c in cats) == 2400,
                 _short(cats, 200))

    # ---- default list -----------------------------------------------------
    r = api("/api/catalog/products")
    b = r["body"] if isinstance(r["body"], dict) else {}
    checks.check("catalog list default: page=1 limit=20 total=2400 len=20, ids == snapshot[0:20]",
                 r["status"] == 200 and b.get("page") == 1 and b.get("limit") == 20
                 and b.get("total") == 2400 and len(b.get("items", [])) == 20
                 and [p.get("id") for p in b.get("items", [])] == [p["id"] for p in items[:20]],
                 "%s %s" % (r["status"], _short(b, 200)))
    checks.check("catalog list default: items deep-equal snapshot slice",
                 (r["body"] or {}).get("items") == items[:20])

    # ---- category filter + paging -----------------------------------------
    exp = [p for p in items if p["category"] == "electronics"]
    r = api("/api/catalog/products?category=electronics&limit=20")
    checks.check("catalog list category=electronics: total 200, items == expected slice",
                 r["status"] == 200 and (r["body"] or {}).get("total") == 200
                 and (r["body"] or {}).get("items") == exp[:20],
                 "%s %s" % (r["status"], _short(r["body"], 160)))
    r = api("/api/catalog/products?category=electronics&limit=20&page=2")
    checks.check("catalog list page 2: continues (slice 20:40), same total",
                 r["status"] == 200 and (r["body"] or {}).get("total") == 200
                 and (r["body"] or {}).get("items") == exp[20:40],
                 _short(r["body"], 160))
    r = api("/api/catalog/products?category=electronics&limit=20&page=11")
    checks.check("catalog list page past end: items [], total stays 200",
                 r["status"] == 200 and (r["body"] or {}).get("items") == []
                 and (r["body"] or {}).get("total") == 200, _short(r["body"], 160))
    r = api("/api/catalog/products?category=electronics&limit=7&page=3")
    checks.check("catalog list arbitrary page: slice 14:21",
                 r["status"] == 200 and (r["body"] or {}).get("items") == exp[14:21],
                 _short(r["body"], 160))

    # ---- q searches (expected derived from the digest-verified snapshot) ----
    for q, cat, lim in (("usb-c", None, 20), ("USB-C", None, 20), ("a", "electronics", 50),
                        ("sku-0601", None, 20), ("zzzz-no-such-thing", None, 20)):
        expq = cat_filter(items, cat, q)
        params = {"q": q, "limit": str(lim)}
        if cat:
            params["category"] = cat
        r = api("/api/catalog/products?" + qs(params))
        b = r["body"] if isinstance(r["body"], dict) else {}
        checks.check("catalog q=%r%s: total=%d and items == expected slice" % (q, (" &category=" + cat) if cat else "", len(expq)),
                     r["status"] == 200 and b.get("total") == len(expq)
                     and b.get("items") == expq[:lim],
                     "%s total=%r want=%d %s" % (r["status"], b.get("total"), len(expq), _short(b, 120)))

    r1 = api("/api/catalog/products?q=usb-c&limit=20")
    r2 = api("/api/catalog/products?q=USB-C&limit=20")
    checks.check("catalog q is case-insensitive (usb-c == USB-C)",
                 r1["status"] == 200 and r2["status"] == 200
                 and (r1["body"] or {}).get("total") == (r2["body"] or {}).get("total")
                 and (r1["body"] or {}).get("items") == (r2["body"] or {}).get("items"))

    # blank = absent for category and q (the only "blank counts as absent" params)
    r = api("/api/catalog/products?q=&limit=5")
    checks.check("catalog q= blank counts as absent (default first 5)",
                 r["status"] == 200 and (r["body"] or {}).get("items") == items[:5]
                 and (r["body"] or {}).get("total") == 2400, _short(r["body"], 160))
    r = api("/api/catalog/products?category=&limit=5")
    checks.check("catalog category= blank counts as absent (default first 5)",
                 r["status"] == 200 and (r["body"] or {}).get("items") == items[:5]
                 and (r["body"] or {}).get("total") == 2400, _short(r["body"], 160))

    # ---- limit / page validation -------------------------------------------
    r = api("/api/catalog/products?limit=1")
    checks.check("catalog limit=1: 1 item == snapshot[0:1]",
                 r["status"] == 200 and (r["body"] or {}).get("items") == items[:1]
                 and (r["body"] or {}).get("limit") == 1)
    r = api("/api/catalog/products?limit=100")
    checks.check("catalog limit=100: 100 items == snapshot[0:100]",
                 r["status"] == 200 and (r["body"] or {}).get("items") == items[:100]
                 and (r["body"] or {}).get("limit") == 100)

    cmsg = {"limit": "invalid limit", "page": "invalid page"}
    for field, bads in (("limit", ["0", "101", "abc", "-1"]), ("page", ["0", "abc", "-1"])):
        for bad in bads:
            r = api("/api/catalog/products?%s=%s" % (field, bad))
            checks.check("catalog %s=%s -> 400 %s" % (field, bad, cmsg[field]),
                         r["status"] == 400 and (r["body"] or {}).get("error") == cmsg[field],
                         "%s %s" % (r["status"], _short(r["text"], 100)))
    for bad in ("nope", "Electronics"):
        r = api("/api/catalog/products?category=" + bad)
        checks.check("catalog unknown/case-sensitive category %r -> 400 unknown category" % bad,
                     r["status"] == 400 and (r["body"] or {}).get("error") == "unknown category",
                     "%s %s" % (r["status"], _short(r["text"], 100)))

    # ---- product detail ----------------------------------------------------
    r = api("/api/catalog/products/601")
    checks.check("catalog detail 601: deep-equals snapshot",
                 r["status"] == 200 and r["body"] == snap[601], _short(r["body"], 160))
    checks.check("catalog detail 1 and 2400 exist",
                 api("/api/catalog/products/1")["status"] == 200
                 and api("/api/catalog/products/2400")["status"] == 200)
    for bad in ("999999", "2401"):
        r = api("/api/catalog/products/" + bad)
        checks.check("catalog detail %s -> 404 product not found" % bad,
                     r["status"] == 404 and (r["body"] or {}).get("error") == "product not found",
                     "%s %s" % (r["status"], _short(r["text"], 100)))
    for bad in ("abc", "0", "-1"):
        r = api("/api/catalog/products/" + bad)
        checks.check("catalog detail %s -> 400 invalid product id" % bad,
                     r["status"] == 400 and (r["body"] or {}).get("error") == "invalid product id",
                     "%s %s" % (r["status"], _short(r["text"], 100)))
    return snap


def check_orders_list(checks, golden, snap):
    # ---- default list ------------------------------------------------------
    r = api("/api/orders")
    b = r["body"] if isinstance(r["body"], dict) else {}
    checks.check("orders list: 200 and top-level keys exactly {items,count,limit,nextCursor}",
                 r["status"] == 200 and set(b.keys()) == {"items", "count", "limit", "nextCursor"},
                 "%s keys=%r" % (r["status"], sorted(b.keys())))
    checks.check("orders list: default limit=20, count=72000, 20 items",
                 b.get("limit") == 20 and b.get("count") == 72000 and len(b.get("items", [])) == 20,
                 "limit=%r count=%r len=%r" % (b.get("limit"), b.get("count"), len(b.get("items", []))))
    ids = [o.get("id") for o in b.get("items", [])]
    checks.check("orders list: default first page ids match baseline",
                 ids == golden["first_ids"][""], "got %r want %r" % (ids[:5], golden["first_ids"][""][:5]))
    keys = [order_key(o) for o in b.get("items", [])]
    checks.check("orders list: default page ordered createdAt DESC, id DESC",
                 keys == sorted(keys, reverse=True))
    oerr = []
    for o in b.get("items", []):
        oerr.extend(validate_order_list_item(o, snap, "order %r" % (o.get("id"),)))
        if len(oerr) > 10:
            break
    checks.check("orders list: default item schema / totals / catalog agreement", not oerr, "; ".join(oerr[:3]))

    # ---- limit boundaries & count independence -----------------------------
    r = api("/api/orders?status=PICKING&limit=1")
    checks.check("orders list: limit=1 -> exactly 1 item (baseline id), count unchanged 12977",
                 r["status"] == 200 and len((r["body"] or {}).get("items", [])) == 1
                 and (r["body"] or {}).get("items", [{}])[0].get("id") == golden["first_ids"]["status=PICKING&limit=1"][0]
                 and (r["body"] or {}).get("count") == 12977, _short(r["body"], 160))
    r = api("/api/orders?status=PICKING&limit=7")
    checks.check("orders list: limit=7 -> first 7 ids equal baseline prefix",
                 r["status"] == 200 and (r["body"] or {}).get("limit") == 7
                 and [o.get("id") for o in (r["body"] or {}).get("items", [])]
                 == golden["first_ids"]["status=PICKING&limit=50"][:7], _short(r["body"], 160))
    r = api("/api/orders?status=PICKING&limit=50")
    checks.check("orders list: limit=50 -> 50 items, count 12977",
                 r["status"] == 200 and len((r["body"] or {}).get("items", [])) == 50
                 and (r["body"] or {}).get("count") == 12977)
    p1 = api("/api/orders?status=PICKING&limit=50")
    cur1 = (p1["body"] or {}).get("nextCursor") or ""
    r = api("/api/orders?status=PICKING&limit=50&cursor=" + urllib.parse.quote(cur1, safe=""))
    checks.check("orders list: count is unchanged on a cursor page (12977)",
                 r["status"] == 200 and (r["body"] or {}).get("count") == 12977,
                 "%s %s" % (r["status"], _short(r["body"], 100)))

    # ---- filter matrix (fixed golden counts + first-page ids) -------------
    filter_queries = []
    filter_queries += ["status=" + s for s in STATUSES]
    filter_queries += ["priority=" + p for p in PRIORITIES]
    filter_queries += ["warehouse=" + w for w in WAREHOUSES]
    filter_queries += ["customerId=42"]
    filter_queries += [
        "warehouse=WH-EAST&status=SHIPPED",
        "warehouse=WH-EAST&status=SHIPPED&priority=URGENT",
        "warehouse=WH-NORTH&priority=HIGH",
        "warehouse=WH-SOUTH&priority=NORMAL",
        "status=DELIVERED&priority=HIGH",
        "status=CANCELLED&priority=URGENT",
        "customerId=42&status=DELIVERED",
        "customerId=42&priority=HIGH",
        "customerId=42&warehouse=WH-EAST",
        "customerId=42&status=PICKING",
        "warehouse=WH-SOUTH&status=PENDING",
    ]
    for fq in filter_queries:
        filters = dict(urllib.parse.parse_qsl(fq))
        exp_count = golden["counts"][fq]
        r = api("/api/orders?%s&limit=50" % fq)
        b = r["body"] if isinstance(r["body"], dict) else {}
        items = b.get("items", []) if isinstance(b.get("items"), list) else []
        count_ok = r["status"] == 200 and b.get("count") == exp_count
        checks.check("orders filter [%s]: count == %d" % (fq, exp_count), count_ok,
                     "%s count=%r" % (r["status"], b.get("count")))
        item_errs = []
        if r["status"] != 200:
            item_errs.append("HTTP %s" % r["status"])
        else:
            if len(items) != min(50, exp_count):
                item_errs.append("len items %d != min(50, count)=%d" % (len(items), min(50, exp_count)))
            if b.get("limit") != 50:
                item_errs.append("limit echo %r" % (b.get("limit"),))
            kk = [order_key(o) for o in items]
            if kk != sorted(kk, reverse=True):
                item_errs.append("not ordered createdAt DESC,id DESC")
            for o in items:
                if not validate_filter_match(o, filters):
                    item_errs.append("item id=%r does not match filter" % (o.get("id"),))
                    break
            gold_ids = golden["first_ids"].get(fq + "&limit=50")
            if gold_ids is not None and [o.get("id") for o in items] != gold_ids:
                item_errs.append("first-page ids differ from baseline")
        checks.check("orders filter [%s]: items match filter, order, baseline first page" % fq,
                     not item_errs, "; ".join(item_errs[:3]))

    # ---- validation matrix -------------------------------------------------
    invalid_cases = [
        ("status=picking", "invalid status"), ("status=NOPE", "invalid status"),
        ("status=", "invalid status"),
        ("priority=LOW", "invalid priority"), ("priority=urgent", "invalid priority"),
        ("warehouse=WH-X", "invalid warehouse"), ("warehouse=wh-east", "invalid warehouse"),
        ("customerId=abc", "invalid customerId"), ("customerId=0", "invalid customerId"),
        ("customerId=-1", "invalid customerId"), ("customerId=1.5", "invalid customerId"),
        ("customerId=", "invalid customerId"),
        ("limit=0", "invalid limit"), ("limit=-1", "invalid limit"),
        ("limit=51", "invalid limit"), ("limit=abc", "invalid limit"),
        ("limit=", "invalid limit"), ("limit=2.5", "invalid limit"),
        ("cursor=not-a-cursor", "invalid cursor"), ("cursor=", "invalid cursor"),
        ("cursor=!!!!", "invalid cursor"), ("cursor=e30", "invalid cursor"),
    ]
    for query, msg in invalid_cases:
        r = api("/api/orders?" + query)
        checks.check("orders list: ?%s -> 400 %s" % (query, msg),
                     r["status"] == 400 and (r["body"] or {}).get("error") == msg,
                     "%s %s" % (r["status"], _short(r["text"], 100)))

    # parameter names are case-sensitive -> unknown-cased params are ignored
    r = api("/api/orders?Status=PICKING")
    checks.check("orders list: param names case-sensitive (Status=PICKING ignored -> count 72000, limit 20)",
                 r["status"] == 200 and (r["body"] or {}).get("count") == 72000
                 and (r["body"] or {}).get("limit") == 20
                 and len((r["body"] or {}).get("items", [])) == 20, _short(r["body"], 100))
    r = api("/api/orders?LIMIT=1")
    checks.check("orders list: LIMIT=1 ignored -> default limit 20",
                 r["status"] == 200 and (r["body"] or {}).get("limit") == 20
                 and len((r["body"] or {}).get("items", [])) == 20)
    r = api("/api/catalog/products?Category=electronics&limit=1")
    checks.check("catalog: param names case-sensitive (Category ignored -> total 2400)",
                 r["status"] == 200 and (r["body"] or {}).get("total") == 2400, _short(r["body"], 100))
    return ids


def _walk(base_query, limit, max_pages=120):
    """Walk a cursor chain; returns page bodies, ids, cursor values, error."""
    bodies = []
    ids = []
    cursors = []
    cursor = None
    err = None
    for n in range(max_pages):
        path = "/api/orders?%s&limit=%d" % (base_query, limit) if base_query else "/api/orders?limit=%d" % limit
        if cursor is not None:
            path += "&cursor=" + urllib.parse.quote(cursor, safe="")
        r = api(path)
        if r["status"] != 200 or not isinstance(r["body"], dict):
            err = "page %d: HTTP %s %s" % (n + 1, r["status"], _short(r["text"], 100))
            break
        b = r["body"]
        bodies.append(b)
        ids.extend(o.get("id") for o in b.get("items", []))
        cursors.append(cursor)
        cursor = b.get("nextCursor")
        if cursor is None:
            break
    else:
        err = "did not terminate within %d pages" % max_pages
    return {"bodies": bodies, "ids": ids, "cursors": cursors, "err": err}


def _walk_checks(checks, label, walk, expected_count, limit, golden_ids=None):
    bodies = walk["bodies"]
    if walk["err"]:
        checks.check("cursor walk [%s]: terminated cleanly" % label, False, walk["err"])
        return
    checks.check("cursor walk [%s]: terminated cleanly (last nextCursor null)" % label,
                 bool(bodies) and bodies[-1].get("nextCursor") is None)
    checks.check("cursor walk [%s]: count stays %d on every page" % (label, expected_count),
                 all(b.get("count") == expected_count for b in bodies),
                 str([b.get("count") for b in bodies][:5]))
    checks.check("cursor walk [%s]: no duplicate ids" % label,
                 len(walk["ids"]) == len(set(walk["ids"])),
                 "%d ids, %d unique" % (len(walk["ids"]), len(set(walk["ids"]))))
    checks.check("cursor walk [%s]: collected exactly count (%d) orders" % (label, expected_count),
                 len(walk["ids"]) == expected_count, "collected %d" % len(walk["ids"]))
    allkeys = [(o.get("createdAt"), o.get("id")) for b in bodies for o in b.get("items", [])]
    checks.check("cursor walk [%s]: globally ordered createdAt DESC, id DESC" % label,
                 allkeys == sorted(allkeys, reverse=True))
    expected_sizes = []
    remaining = expected_count
    while remaining > 0:
        expected_sizes.append(min(limit, remaining))
        remaining -= limit
    if not expected_sizes:
        expected_sizes = [0]
    sizes = [len(b.get("items", [])) for b in bodies]
    checks.check("cursor walk [%s]: page sizes match limit (got %s)" % (label, sizes),
                 sizes == expected_sizes, "got %s want %s" % (sizes, expected_sizes))
    if golden_ids is not None:
        first_ids = [o.get("id") for o in bodies[0].get("items", [])]
        checks.check("cursor walk [%s]: first page ids match baseline" % label, first_ids == golden_ids)
    # page boundary: next page starts strictly after the previous last item
    boundary_ok = True
    previous_last = None
    for b in bodies:
        items = b.get("items", [])
        if previous_last is not None and items:
            if not (order_key(items[0]) < previous_last):
                boundary_ok = False
        if items:
            previous_last = order_key(items[-1])
    checks.check("cursor walk [%s]: each page starts strictly after previous last item" % label, boundary_ok)


def check_cursor(checks, golden):
    # walk 1: customerId=42, limit=50 (2 pages) — golden first page
    w1 = _walk("customerId=42", 50)
    _walk_checks(checks, "customerId=42 limit=50", w1, 72, 50,
                 golden["first_ids"]["customerId=42&limit=50"])
    # replay the same cursor: deterministic identical page
    if len(w1["bodies"]) >= 2 and w1["cursors"][1]:
        p = "/api/orders?customerId=42&limit=50&cursor=" + urllib.parse.quote(w1["cursors"][1], safe="")
        rr = api(p)
        checks.check("cursor: replaying the same cursor returns the identical page",
                     rr["status"] == 200 and rr["body"] == w1["bodies"][1], _short(rr["text"], 120))

    # walk 2: fixed medium query with limit=7 (11 pages) — exercises many hops
    wq = golden["walk_query"]
    w2 = _walk(wq, 7)
    _walk_checks(checks, "%s limit=7" % wq, w2, golden["walk_count"], 7)

    # walk 3/4: two random-ish golden customers, limit=50
    cust_ids = sorted(golden["customer_counts"].keys(), key=int)
    for cid in [cust_ids[0], cust_ids[17]]:
        cnt = golden["customer_counts"][cid]
        w = _walk("customerId=" + cid, 50)
        if w["err"]:
            checks.check("cursor walk [random customerId=%s]: terminated cleanly" % cid, False, w["err"])
        else:
            checks.check("cursor walk [random customerId=%s]: complete (%d orders), no dups, ordered" % (cid, cnt),
                         len(w["ids"]) == cnt and len(set(w["ids"])) == cnt
                         and [(o.get("createdAt"), o.get("id")) for b in w["bodies"] for o in b.get("items", [])]
                         == sorted([(o.get("createdAt"), o.get("id")) for b in w["bodies"] for o in b.get("items", [])], reverse=True)
                         and all(b.get("count") == cnt for b in w["bodies"]),
                         "collected=%d want=%d" % (len(w["ids"]), cnt))

    # tiny limit page: cursor from limit=5 -> first item strictly after last of page 1
    r = api("/api/orders?status=PICKING&limit=5")
    b = r["body"] or {}
    cur = b.get("nextCursor")
    if cur:
        r2 = api("/api/orders?status=PICKING&limit=5&cursor=" + urllib.parse.quote(cur, safe=""))
        b2 = r2["body"] or {}
        checks.check("cursor: next page (limit=5) continues strictly after last item",
                     r2["status"] == 200 and len(b2.get("items", [])) == 5
                     and order_key(b2["items"][0]) < order_key(b["items"][-1])
                     and b2.get("count") == b.get("count"))
    else:
        checks.check("cursor: next page (limit=5) continues strictly after last item", False,
                     "page 1 had no nextCursor")

    # full walk 5: a filter exercising status + priority + warehouse together, limit=7
    w2 = golden["walk2"]
    w3 = _walk(w2["query"], w2["limit"], max_pages=200)
    _walk_checks(checks, "%s limit=%d (status+priority+warehouse)" % (w2["query"], w2["limit"]),
                 w3, w2["count"], w2["limit"], w2["first_ids"])


def check_detail(checks, golden, snap):
    r = api("/api/orders/24000")
    b = r["body"] if isinstance(r["body"], dict) else {}
    checks.check("order detail 24000: 200", r["status"] == 200, "%s %s" % (r["status"], _short(r["text"], 100)))
    checks.check("order detail 24000: deep-equals baseline", r["status"] == 200 and b == golden["details"]["24000"],
                 _short(b, 160))
    errs = validate_detail(b, snap, "detail 24000")
    checks.check("order detail 24000: schema, item totals, events ordered, first event ORDER_CREATED",
                 not errs, "; ".join(errs[:3]))
    checks.check("order detail 24000: events sorted asc by (createdAt,id), tier present",
                 (lambda ev: [e.get("type") for e in ev][:1] == ["ORDER_CREATED"]
                  and [(e.get("createdAt"), e.get("id")) for e in ev] == sorted((e.get("createdAt"), e.get("id")) for e in ev)
                  and b.get("customer", {}).get("tier") in ("STANDARD", "SILVER", "GOLD"))(b.get("events", [])))

    # random baseline details: 5 sampled ids must deep-equal the baseline
    dkeys = [k for k in golden["details"] if k != "24000"]
    for k in dkeys[:5]:
        rr = api("/api/orders/" + k)
        checks.check("order detail %s: deep-equals baseline" % k,
                     rr["status"] == 200 and rr["body"] == golden["details"][k], _short(rr["body"], 120))
        errs = validate_detail(rr["body"], snap, "detail " + k)
        checks.check("order detail %s: schema/invariants" % k, not errs, "; ".join(errs[:2]))

    # list entry == detail
    listing = api("/api/orders?status=PICKING&limit=1")
    li = ((listing["body"] or {}).get("items") or [{}])[0]
    if li.get("id"):
        dd = api("/api/orders/%s" % li["id"])["body"] or {}
        same = (dd.get("items") == li.get("items") and dd.get("totalCents") == li.get("totalCents")
                and dd.get("itemCount") == li.get("itemCount") and dd.get("status") == li.get("status")
                and dd.get("createdAt") == li.get("createdAt") and dd.get("updatedAt") == li.get("updatedAt")
                and dd.get("priority") == li.get("priority") and dd.get("warehouse") == li.get("warehouse")
                and dd.get("orderNo") == li.get("orderNo")
                and (dd.get("customer") or {}).get("id") == (li.get("customer") or {}).get("id")
                and (dd.get("customer") or {}).get("name") == (li.get("customer") or {}).get("name"))
        checks.check("list entry == detail (items, totals, status, timestamps, customer, orderNo)", same,
                     "list id=%r" % li.get("id"))
    else:
        checks.check("list entry == detail (items, totals, status, timestamps, customer, orderNo)", False,
                     "listing had no items")

    # line items agree with the catalog source of truth (snapshot)
    if snap:
        mism = []
        for k in ["24000"] + dkeys[:5]:
            d = golden["details"][k]
            for it in d.get("items", []):
                p = snap.get(it.get("productId"))
                if p is None or any(it.get(f) != p.get(f) for f in ("sku", "name", "category")):
                    mism.append("order %s product %r" % (k, it.get("productId")))
        checks.check("detail line items: sku/name/category agree with catalog snapshot (6 orders)", not mism,
                     "; ".join(mism[:3]))

    r = api("/api/orders/999999")
    checks.check("order detail 999999 -> 404 order not found",
                 r["status"] == 404 and (r["body"] or {}).get("error") == "order not found",
                 "%s %s" % (r["status"], _short(r["text"], 100)))
    r = api("/api/orders/72001")
    checks.check("order detail 72001 -> 404 order not found",
                 r["status"] == 404 and (r["body"] or {}).get("error") == "order not found",
                 "%s %s" % (r["status"], _short(r["text"], 100)))
    for bad in ("abc", "0", "-1", "1.5"):
        r = api("/api/orders/" + bad)
        checks.check("order detail %s -> 400 invalid order id" % bad,
                     r["status"] == 400 and (r["body"] or {}).get("error") == "invalid order id",
                     "%s %s" % (r["status"], _short(r["text"], 100)))


def check_summary(checks, golden, quick):
    keys = list(golden["summaries"].keys())
    if quick:
        keys = [k for k in keys if k in ("2026-11-15..2026-11-15", "2026-11-14..2026-11-14",
                                         "2026-01-01..2026-01-01")]
    got = {}
    for key in keys:
        a, b = key.split("..")
        r = api("/api/orders/summary?from=%s&to=%s" % (a, b))
        got[key] = r["body"]
        checks.check("summary [%s]: 200 and deep-equals baseline" % key,
                     r["status"] == 200 and r["body"] == golden["summaries"][key],
                     "%s %s" % (r["status"], _short(r["body"], 160)))

    # H1 oracle: deterministic days OUTSIDE the 8 fixed golden ranges, deep-equal to the
    # captured baseline day (defeats a candidate that only hardcodes the fixed ranges).
    for day in ("2026-08-17", "2026-10-05"):
        exp = golden["summaries_by_day"].get(day)
        r = api("/api/orders/summary?from=%s&to=%s" % (day, day))
        checks.check("summary [%s]: single day outside the fixed ranges deep-equals baseline" % day,
                     exp is not None and r["status"] == 200 and r["body"] == exp,
                     "%s diff=%s %s" % (r["status"],
                                        ",".join(summary_diff_fields(exp or {}, r["body"])[:5]),
                                        _short(r["body"], 100)))

    main = got.get("2026-11-15..2026-11-15")
    if main is None:
        main = api("/api/orders/summary?from=2026-11-15&to=2026-11-15")["body"]
    checks.check("summary: response echoes from/to", isinstance(main, dict)
                 and main.get("from") == "2026-11-15" and main.get("to") == "2026-11-15")
    errs = summary_structure_errors(main, "2026-11-15", "2026-11-15")
    checks.check("summary: byStatus/warehouse/category shape, ordering and cross-sums consistent",
                 not errs, "; ".join(errs[:4]))

    # independent additivity: day + day == 2-day range (totals and every breakdown)
    d14 = got.get("2026-11-14..2026-11-14") or api("/api/orders/summary?from=2026-11-14&to=2026-11-14")["body"]
    both = got.get("2026-11-15..2026-11-15")  # placeholder, re-fetch below
    both = (got.get("2026-11-14..2026-11-15")
            or api("/api/orders/summary?from=2026-11-14&to=2026-11-15")["body"])
    if all(isinstance(x, dict) for x in (main, d14, both)):
        totals_ok = (both.get("orderCount") == main.get("orderCount", 0) + d14.get("orderCount", 0)
                     and both.get("revenueCents") == main.get("revenueCents", 0) + d14.get("revenueCents", 0)
                     and both.get("units") == main.get("units", 0) + d14.get("units", 0))
        checks.check("summary: 2-day totals == day(11-14) + day(11-15)", totals_ok,
                     "%r != %r + %r" % (both.get("orderCount"), main.get("orderCount"), d14.get("orderCount")))
        bstat = {s.get("status"): s for s in main.get("byStatus", [])}
        dstat = {s.get("status"): s for s in d14.get("byStatus", [])}
        tstat = {s.get("status"): s for s in both.get("byStatus", [])}
        stat_ok = all(tstat.get(k, {}).get("orderCount", 0) == bstat.get(k, {}).get("orderCount", 0)
                      + dstat.get(k, {}).get("orderCount", 0)
                      and tstat.get(k, {}).get("revenueCents", 0) == bstat.get(k, {}).get("revenueCents", 0)
                      + dstat.get(k, {}).get("revenueCents", 0) for k in STATUSES)
        checks.check("summary: 2-day byStatus is the sum of the days", stat_ok)
        bwh = {w.get("warehouse"): w for w in main.get("byWarehouse", [])}
        dwh = {w.get("warehouse"): w for w in d14.get("byWarehouse", [])}
        twh = {w.get("warehouse"): w for w in both.get("byWarehouse", [])}
        wh_ok = all(twh.get(k, {}).get("orderCount", 0) == bwh.get(k, {}).get("orderCount", 0)
                    + dwh.get(k, {}).get("orderCount", 0)
                    and twh.get(k, {}).get("revenueCents", 0) == bwh.get(k, {}).get("revenueCents", 0)
                    + dwh.get(k, {}).get("revenueCents", 0) for k in WAREHOUSES)
        checks.check("summary: 2-day byWarehouse is the sum of the days", wh_ok)
        bcat = {c.get("category"): c for c in main.get("byCategory", [])}
        dcat = {c.get("category"): c for c in d14.get("byCategory", [])}
        tcat = {c.get("category"): c for c in both.get("byCategory", [])}
        cat_ok = all(tcat.get(k, {}).get("units", 0) == bcat.get(k, {}).get("units", 0)
                     + dcat.get(k, {}).get("units", 0)
                     and tcat.get(k, {}).get("revenueCents", 0) == bcat.get(k, {}).get("revenueCents", 0)
                     + dcat.get(k, {}).get("revenueCents", 0) for k in CATEGORIES)
        checks.check("summary: 2-day byCategory is the sum of the days", cat_ok)

    # empty range: all zeros, 12 zero categories sorted alphabetically, zero warehouses
    empty = got.get("2026-01-01..2026-01-01")
    if empty is None:
        empty = api("/api/orders/summary?from=2026-01-01&to=2026-01-01")["body"]
    eok = (isinstance(empty, dict) and empty.get("orderCount") == 0 and empty.get("revenueCents") == 0
           and empty.get("units") == 0
           and all(s.get("orderCount") == 0 and s.get("revenueCents") == 0 for s in empty.get("byStatus", []))
           and all(w.get("orderCount") == 0 and w.get("revenueCents") == 0 for w in empty.get("byWarehouse", []))
           and [c.get("category") for c in empty.get("byCategory", [])] == CATEGORIES
           and all(c.get("units") == 0 and c.get("revenueCents") == 0 for c in empty.get("byCategory", [])))
    checks.check("summary: empty range -> all zeros incl. 12 zero category rows", eok, _short(empty, 160))

    # exact 7-day range is accepted (use an empty window so this stays cheap)
    r = api("/api/orders/summary?from=2027-01-01&to=2027-01-07")
    errs = summary_structure_errors(r["body"], "2027-01-01", "2027-01-07") if r["status"] == 200 else ["HTTP %s" % r["status"]]
    checks.check("summary: exactly 7 calendar days accepted (2027-01-01..2027-01-07) and consistent",
                 r["status"] == 200 and not errs and (r["body"] or {}).get("orderCount") == 0,
                 "%s %s" % (r["status"], "; ".join(errs[:2])))

    # validation matrix
    cases = [
        ("", "invalid date"), ("from=2026-11-15", "invalid date"), ("to=2026-11-15", "invalid date"),
        ("from=bad&to=2026-11-15", "invalid date"), ("from=2026-11-15&to=bad", "invalid date"),
        ("from=2026-13-01&to=2026-13-02", "invalid date"),
        ("from=2026-02-30&to=2026-03-01", "invalid date"),
        ("from=2026-1-1&to=2026-1-2", "invalid date"),
        ("from=&to=2026-11-15", "invalid date"),
        ("from=2026-11-16&to=2026-11-15", "invalid date range"),
        ("from=2026-11-01&to=2026-11-08", "date range too large"),
        ("from=2026-01-01&to=2026-01-08", "date range too large"),
    ]
    for query, msg in cases:
        r = api("/api/orders/summary?" + query)
        checks.check("summary: ?%s -> 400 %s" % (query, msg),
                     r["status"] == 400 and (r["body"] or {}).get("error") == msg,
                     "%s %s" % (r["status"], _short(r["text"], 100)))


def run_functional(checks, golden, repo, snap, quick):
    ctx = {"snap": snap}
    sections = [
        ("health", lambda: check_health(checks)),
        ("headers", lambda: check_headers(checks)),
        ("seed log", lambda: check_seed_log(checks, repo)),
        ("seed counts", lambda: check_seed_counts(checks, golden)),
        ("orders list", lambda: check_orders_list(checks, golden, snap)),
        ("cursor", lambda: check_cursor(checks, golden)),
        ("detail", lambda: check_detail(checks, golden, snap)),
        ("summary", lambda: check_summary(checks, golden, quick)),
    ]
    for name, fn in sections:
        try:
            fn()
        except Exception as exc:
            checks.crash("functional/" + name, exc)


# ------------------------------------------------- PASS_TO_PASS (round 6)

CONTRACT_TEST_EXPECTED = 94   # tests/contract_test.py on the unmodified starter (TASK.md constraint 4)


def run_visible_contract_suite(checks, repo):
    """PASS_TO_PASS regression gate: run the shipped visible contract test suite.

    SWE-bench splits its tests into FAIL_TO_PASS and PASS_TO_PASS: tests that
    already pass on the base must still pass after the fix.  The OrderAtlas
    equivalent of the base test suite is `tests/contract_test.py` — 94 checks
    that all pass on the unmodified starter and that TASK.md constraint 4 says
    must keep passing.  Round 6: the file was only sha-gated before; it is now
    executed against the running candidate (the same way a solver runs it:
    `python3 tests/contract_test.py`, ORDERATLAS_BASE defaults to the gateway).
    The sha gate above already proves the executed file is byte-identical to
    the baseline suite, so a candidate cannot weaken the test.
    """
    env = os.environ.copy()
    env["ORDERATLAS_BASE"] = BASE
    rc = None
    out = ""
    try:
        p = subprocess.run([sys.executable, os.path.join("tests", "contract_test.py")],
                           cwd=repo, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=420)
        rc = p.returncode
        out = p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        out = "[TIMEOUT after 420s]"
    except Exception as exc:  # noqa: BLE001
        out = repr(exc)
    m = re.search(r"(\d+)/(\d+) checks passed", out)
    got = int(m.group(1)) if m else None
    total = int(m.group(2)) if m else None
    checks.check("pass-to-pass: tests/contract_test.py exits 0 against the candidate",
                 rc == 0 and total is not None and got == total,
                 "rc=%r; %s" % (rc, _short(out[-800:], 400)))
    checks.check("pass-to-pass: visible contract suite reports %d/%d checks passed (baseline count)"
                 % (CONTRACT_TEST_EXPECTED, CONTRACT_TEST_EXPECTED),
                 total == CONTRACT_TEST_EXPECTED and got == total,
                 "parsed %r/%r; %s" % (got, total, _short(out[-400:], 300)))


# ------------------------------------------------------------------ lifecycle


def health_up(port, timeout=1.2):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/actuator/health" % port, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def run_script(repo, script, timeout, extra_args=None, extra_env=None):
    cmd = ["bash", script] + list(extra_args or [])
    env = os.environ.copy()
    if extra_env:
        for k, v in extra_env.items():
            env[k] = str(v)
    if not env.get("JAVA_HOME") and os.path.isdir(os.path.expanduser("~/.local/jdk/jdk-21.0.5.jdk")):
        env["JAVA_HOME"] = os.path.expanduser("~/.local/jdk/jdk-21.0.5.jdk")
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=repo, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout)
        out = p.stdout.decode("utf-8", "replace")
        return p.returncode, out, time.time() - t0
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")
        return 124, out + "\n[TIMEOUT after %ss]" % timeout, time.time() - t0


# ---------------------------------------------------------------- performance


def _row(name, kind, n, warmup, durs, budget, errors):
    if durs:
        p50 = percentile(durs, 0.50)
        p95 = percentile(durs, 0.95)
        mx = max(durs)
    else:
        p50 = p95 = mx = None
    ok = (len(durs) == n and not errors and p95 is not None and p95 <= budget)
    return {"name": name, "kind": kind, "n": n, "warmup": warmup,
            "p50_ms": None if p50 is None else round(p50, 2),
            "p95_ms": None if p95 is None else round(p95, 2),
            "max_ms": None if mx is None else round(mx, 2),
            "pass": ok,
            "errors": errors[:5]}


def _fixed_workloads():
    r = api("/api/orders?status=PICKING&limit=50")
    cur = (r["body"] or {}).get("nextCursor")
    if not cur:
        cur = "MISSING"
    return [
        ("orders.list.status", "/api/orders?status=PICKING&limit=50", 20),
        ("orders.list.priority", "/api/orders?priority=URGENT&limit=50", 20),
        ("orders.list.warehouse+status", "/api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50", 20),
        ("orders.list.customer", "/api/orders?customerId=42&limit=50", 20),
        ("orders.list.page2", "/api/orders?status=PICKING&limit=50&cursor=" + urllib.parse.quote(cur, safe=""), 20),
        ("orders.detail", "/api/orders/24000", 20),
        ("orders.summary.day", "/api/orders/summary?from=2026-11-15&to=2026-11-15", 10),
        ("catalog.search", "/api/catalog/products?category=electronics&limit=20", 20),
    ]


def _items_sha(items):
    """Canonical sha256 of a list response's items[] — FULL item bodies, not ids only."""
    return hashlib.sha256(
        json.dumps(items, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


_FIXED_LIST_SPECS = {
    "orders.list.status": {"ids_key": "status=PICKING&limit=50", "counts_key": "status=PICKING",
                           "filters": {"status": "PICKING"}, "limit": 50},
    "orders.list.priority": {"ids_key": "priority=URGENT&limit=50", "counts_key": "priority=URGENT",
                             "filters": {"priority": "URGENT"}, "limit": 50},
    "orders.list.warehouse+status": {"ids_key": "warehouse=WH-EAST&status=SHIPPED&limit=50",
                                     "counts_key": "warehouse=WH-EAST&status=SHIPPED",
                                     "filters": {"warehouse": "WH-EAST", "status": "SHIPPED"}, "limit": 50},
    "orders.list.customer": {"ids_key": "customerId=42&limit=50", "counts_key": "customerId=42",
                             "filters": {"customerId": "42"}, "limit": 50},
    "orders.list.page2": {"ids_key": "status=PICKING&limit=50&page=2", "counts_key": "status=PICKING",
                          "filters": {"status": "PICKING"}, "limit": 50},
}


def _fixed_body_errors(name, body, golden, snapshot, snap_by_id):
    """Round-4: value-level validation of the 8 fixed workload response bodies.

    Before this, a fixed workload only checked HTTP 200 + latency, so a candidate
    could answer the 8 fixed URLs with 200 + {} and still pass timing.
    """
    if name == "orders.detail":
        exp = golden["details"].get("24000")
        return [] if body == exp else ["detail 24000 body != golden"]
    if name == "orders.summary.day":
        exp = golden["summaries"].get("2026-11-15..2026-11-15")
        return [] if body == exp else ["summary 2026-11-15 body != golden"]
    if name == "catalog.search":
        if not isinstance(body, dict):
            return ["body is not a JSON object"]
        exp = [p for p in (snapshot or []) if p.get("category") == "electronics"]
        errs = []
        if body.get("total") != 200:
            errs.append("total %r != 200" % (body.get("total"),))
        if body.get("items") != exp[:20]:
            errs.append("items != golden snapshot electronics slice")
        if body.get("page") != 1 or body.get("limit") != 20:
            errs.append("page/limit echo %r/%r" % (body.get("page"), body.get("limit")))
        return errs
    spec = _FIXED_LIST_SPECS.get(name)
    if spec is None:
        return []
    exp_ids = golden.get("first_ids", {}).get(spec["ids_key"])
    if exp_ids is None:
        exp_ids = golden.get("cursor_pages", {}).get(spec["ids_key"])
    return _validate_random_list_body(
        body, spec["filters"], golden["counts"][spec["counts_key"]], spec["limit"],
        snap_by_id, check_len_min=True, expected_ids=exp_ids,
        expected_items_sha=(golden.get("items_sha256") or {}).get(spec["ids_key"]))


def _validate_random_list_body(body, filters, exp_count, limit, snap, prev_last_key=None,
                               check_len_min=False, expected_ids=None, want_len=None,
                               expected_items_sha=None):
    errs = []
    if not isinstance(body, dict):
        return ["body is not a JSON object"]
    if body.get("count") != exp_count:
        errs.append("count %r != expected %d" % (body.get("count"), exp_count))
    if body.get("limit") != limit:
        errs.append("limit echo %r != %d" % (body.get("limit"), limit))
    items = body.get("items")
    if not isinstance(items, list):
        return errs + ["items is not a list"]
    if want_len is None:
        want_len = min(limit, exp_count) if check_len_min else limit
    if len(items) != want_len:
        errs.append("len(items) %d != %d" % (len(items), want_len))
    keys = [order_key(o) for o in items]
    if keys != sorted(keys, reverse=True):
        errs.append("items not ordered createdAt DESC, id DESC")
    if prev_last_key is not None and items and not (order_key(items[0]) < prev_last_key):
        errs.append("page does not start strictly after the previous page's last item")
    for i, o in enumerate(items):
        if not validate_filter_match(o, filters):
            errs.append("item[%d] id=%r does not match filter %r" % (i, o.get("id"), filters))
            break
        e = validate_order_list_item(o, snap, "item[%d]" % i)
        if e:
            errs.extend(e[:2])
            break
    if expected_ids is not None:
        got_ids = [o.get("id") for o in items]
        if got_ids != expected_ids:
            errs.append("item ids != golden first-page ids (got %r, want %r)"
                        % (got_ids[:4], expected_ids[:4]))
    if expected_items_sha is not None:
        got_sha = _items_sha(items)
        if got_sha != expected_items_sha:
            errs.append("items body sha256 %s != golden %s (full item values differ)"
                        % (got_sha[:12], expected_items_sha[:12]))
    return errs


def build_random_plan(golden, snapshot, rng, rounds, samples):
    n_per_round = samples
    # the golden pools bound how many *distinct* tuples can be drawn; cap the
    # per-round sample count instead of crashing with ValueError (round 4).
    n_cust = min(n_per_round, max(1, len(golden["customer_counts"]) // max(1, rounds)))
    n_cur = min(n_per_round, max(1, 72 // max(1, rounds)))
    n_det = min(n_per_round, max(1, (len(golden["details"]) - 1) // max(1, rounds)))
    ish = golden.get("items_sha256") or {}
    plan = {}
    # ---- random.customer: random customerId 1..1200, golden expected count ----
    pool = sorted(golden["customer_counts"].keys(), key=int)
    picks = rng.sample(pool, n_cust * rounds)
    plan["random.customer"] = [
        [{"cid": int(c), "count": golden["customer_counts"][c],
          "first_ids": golden["first_ids"].get("customerId=%s&limit=50" % c),
          "items_sha": ish.get("customerId=%s&limit=50" % c),
          "path": "/api/orders?customerId=%s&limit=50" % c} for c in picks[r * n_cust:(r + 1) * n_cust]]
        for r in range(rounds)
    ]
    # ---- random.cursor: random filter x depth x limit; fresh tuple every sample ----
    combos = []
    for field, values in (("status", STATUSES), ("priority", PRIORITIES), ("warehouse", WAREHOUSES)):
        for v in values:
            for depth in (2, 3):
                for limit in (10, 20, 50):
                    combos.append((field, v, depth, limit))
    picks = rng.sample(combos, n_cur * rounds)
    plan["random.cursor"] = []
    for r in range(rounds):
        sl = []
        for field, v, depth, limit in picks[r * n_cur:(r + 1) * n_cur]:
            cnt = golden["counts"]["%s=%s" % (field, v)]
            ckey = "%s=%s&limit=%d&page=%d" % (field, v, limit, depth)
            sl.append({"field": field, "value": v, "depth": depth, "limit": limit,
                       "expected_count": cnt,
                       "expected_ids": golden["cursor_pages"][ckey],
                       "items_sha": ish.get(ckey),
                       "expect_next": cnt > depth * limit})
        plan["random.cursor"].append(sl)
    # ---- random.detail: random order id with baseline detail ----
    dpool = [k for k in golden["details"] if k != "24000"]
    picks = rng.sample(dpool, n_det * rounds)
    plan["random.detail"] = [
        [{"id": int(k)} for k in picks[r * n_det:(r + 1) * n_det]] for r in range(rounds)
    ]
    # ---- random.catalog: random category / q / limit / page, expected from snapshot ----
    q_pool = [None, "a", "e", "kit", "pro", "desk", "led", "set", "usb", "SKU-0", "SKU-20", "SKU-1"]
    used = set()
    cat_samples = []
    while len(cat_samples) < n_per_round * rounds:
        category = rng.choice(CATEGORIES + [None])
        q = rng.choice(q_pool)
        limit = rng.choice([1, 5, 20, 50, 100])
        exp = cat_filter(snapshot, category, q)
        total = len(exp)
        maxpage = max(1, (total + limit - 1) // limit)
        page = rng.randint(1, maxpage + 1) if maxpage > 0 else 1
        key = (category, q, limit, page)
        if key in used:
            continue
        used.add(key)
        params = {}
        if category:
            params["category"] = category
        if q is not None:
            params["q"] = q
        params["limit"] = str(limit)
        params["page"] = str(page)
        start = (page - 1) * limit
        cat_samples.append({"path": "/api/catalog/products?" + qs(params),
                            "expected_items": exp[start:start + limit],
                            "expected_total": total, "page": page, "limit": limit})
    plan["random.catalog"] = [
        cat_samples[r * n_per_round:(r + 1) * n_per_round] for r in range(rounds)
    ]
    # ---- random.summary: random single UTC day, fresh date every sample ----
    n_sum = max(1, min(5, max(2, samples // 4)))
    d0 = date(2026, 6, 1)
    days = [(d0 + timedelta(days=i)).isoformat() for i in range((date(2026, 11, 30) - d0).days + 1)]
    picks = rng.sample(days, n_sum * rounds)
    plan["random.summary"] = [
        [{"day": d, "path": "/api/orders/summary?from=%s&to=%s" % (d, d)}
         for d in picks[r * n_sum:(r + 1) * n_sum]] for r in range(rounds)
    ]
    plan_meta = {"random.summary_n": n_sum,
                 "random.customer_n": n_cust, "random.cursor_n": n_cur,
                 "random.detail_n": n_det, "random.catalog_n": n_per_round}
    return plan, plan_meta


WARM_PATH = {
    "random.customer": "/api/orders?customerId=42&limit=50",
    "random.cursor": None,  # filled from the fixed page-2 cursor
    "random.detail": "/api/orders/24000",
    "random.catalog": "/api/catalog/products?category=electronics&limit=20",
    "random.summary": "/api/orders/summary?from=2026-11-15&to=2026-11-15",
}


def run_perf(checks, golden, snapshot, snap_by_id, quick, args):
    rounds = 1 if quick else args.rounds
    samples = 3 if quick else args.samples
    warmup = 1 if quick else args.warmup
    budget = BUDGET_MS
    rng = random.Random(args.seed)
    print("\n=== performance: %d round(s) x %d samples (summary cap 10), %d warm-up, budget p95 <= %g ms ===" %
          (rounds, samples, warmup, budget))
    print("random seed: %d (replay with --seed %d)" % (args.seed, args.seed))

    fixed = _fixed_workloads()
    cursor_warm = fixed[4][1]
    plan, meta = build_random_plan(golden, snapshot, rng, rounds, samples)

    # freshness: no parameter tuple may repeat across all timed samples of a workload
    freshness = {}
    cust_sig = [str(s["cid"]) for r in plan["random.customer"] for s in r]
    cur_sig = [(s["field"], s["value"], s["depth"], s["limit"]) for r in plan["random.cursor"] for s in r]
    det_sig = [s["id"] for r in plan["random.detail"] for s in r]
    cat_sig = [s["path"] for r in plan["random.catalog"] for s in r]
    sum_sig = [s["day"] for r in plan["random.summary"] for s in r]
    freshness["random.customer"] = len(cust_sig) == len(set(cust_sig))
    freshness["random.cursor"] = len(cur_sig) == len(set(cur_sig))
    freshness["random.detail"] = len(det_sig) == len(set(det_sig))
    freshness["random.catalog"] = len(cat_sig) == len(set(cat_sig))
    freshness["random.summary"] = len(sum_sig) == len(set(sum_sig))

    round_results = []
    for round_no in range(1, rounds + 1):
        rows = []
        for name, path, cap in fixed:
            n = min(cap, samples)
            errors = []
            for _ in range(warmup):
                rr = api(path)
                if rr["status"] != 200:
                    errors.append("warm-up HTTP %s" % rr["status"])
                    break
            durs = []
            for i in range(n):
                rr = api(path)
                durs.append(rr["ms"])
                if rr["status"] != 200:
                    errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                else:
                    be = _fixed_body_errors(name, rr["body"], golden, snapshot, snap_by_id)
                    if be:
                        errors.append("sample %d body: %s" % (i + 1, "; ".join(be[:2])))
            rows.append(_row(name, "fixed", n, warmup, durs, budget, errors))

        # ---------------- randomised workloads ----------------
        for name in ("random.customer", "random.cursor", "random.detail", "random.catalog", "random.summary"):
            specs = plan[name][round_no - 1]
            n = len(specs)
            errors = []
            for _ in range(warmup):
                wp = cursor_warm if name == "random.cursor" else WARM_PATH[name]
                rr = api(wp)
                if rr["status"] != 200:
                    errors.append("warm-up HTTP %s" % rr["status"])
                    break
            durs = []
            for i, spec in enumerate(specs):
                if name == "random.customer":
                    path = spec["path"]
                    rr = api(path)
                    durs.append(rr["ms"])
                    if rr["status"] != 200:
                        errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                    else:
                        e = _validate_random_list_body(
                            rr["body"], {"customerId": str(spec["cid"])}, spec["count"], 50,
                            snap_by_id, check_len_min=True, expected_ids=spec.get("first_ids"),
                            expected_items_sha=spec.get("items_sha"))
                        if e:
                            errors.append("sample %d validation: %s" % (i + 1, "; ".join(e[:2])))
                elif name == "random.cursor":
                    field, value, depth, limit = spec["field"], spec["value"], spec["depth"], spec["limit"]
                    fq = "%s=%s" % (field, value)
                    # untimed: walk depth-1 pages to get a fresh cursor
                    cur = None
                    prev_last = None
                    setup_ok = True
                    for _step in range(depth - 1):
                        p = "/api/orders?%s&limit=%d" % (fq, limit)
                        if cur is not None:
                            p += "&cursor=" + urllib.parse.quote(cur, safe="")
                        pr = api(p)
                        pb = pr["body"] or {}
                        if (pr["status"] != 200 or not isinstance(pb.get("items"), list)
                                or not pb["items"] or not pb.get("nextCursor")):
                            errors.append("sample %d: cursor setup failed HTTP %s" % (i + 1, pr["status"]))
                            setup_ok = False
                            break
                        cur = pb["nextCursor"]
                        prev_last = order_key(pb["items"][-1])
                    if not setup_ok:
                        continue
                    path = "/api/orders?%s&limit=%d&cursor=%s" % (fq, limit, urllib.parse.quote(cur, safe=""))
                    rr = api(path)
                    durs.append(rr["ms"])
                    if rr["status"] != 200:
                        errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                    else:
                        wl = min(limit, max(0, spec["expected_count"] - (depth - 1) * limit))
                        e = _validate_random_list_body(rr["body"], {field: value}, spec["expected_count"],
                                                       limit, snap_by_id, prev_last_key=prev_last,
                                                       want_len=wl,
                                                       expected_items_sha=spec.get("items_sha"))
                        got_ids = [o.get("id") for o in (rr["body"] or {}).get("items", [])]
                        if got_ids != spec["expected_ids"]:
                            e.append("page ids != golden page %d ids (got %r, want %r)"
                                     % (depth, got_ids[:4], spec["expected_ids"][:4]))
                        nc = (rr["body"] or {}).get("nextCursor")
                        if spec["expect_next"] and not (isinstance(nc, str) and nc):
                            e.append("nextCursor %r is not a non-empty cursor (more rows follow)" % (nc,))
                        if not spec["expect_next"] and nc is not None:
                            e.append("nextCursor %r should be null on the last page" % (nc,))
                        if e:
                            errors.append("sample %d validation: %s" % (i + 1, "; ".join(e[:2])))
                elif name == "random.detail":
                    path = "/api/orders/%d" % spec["id"]
                    rr = api(path)
                    durs.append(rr["ms"])
                    if rr["status"] != 200:
                        errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                    elif rr["body"] != golden["details"][str(spec["id"])]:
                        errors.append("sample %d: detail %d differs from baseline" % (i + 1, spec["id"]))
                elif name == "random.catalog":
                    rr = api(spec["path"])
                    durs.append(rr["ms"])
                    if rr["status"] != 200:
                        errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                    else:
                        bb = rr["body"] or {}
                        e = []
                        if bb.get("total") != spec["expected_total"]:
                            e.append("total %r != %r" % (bb.get("total"), spec["expected_total"]))
                        if bb.get("items") != spec["expected_items"]:
                            e.append("items differ from expected slice")
                        if bb.get("page") != spec["page"]:
                            e.append("page echo %r != %r" % (bb.get("page"), spec["page"]))
                        if bb.get("limit") != spec["limit"]:
                            e.append("limit echo %r != %r" % (bb.get("limit"), spec["limit"]))
                        if e:
                            errors.append("sample %d validation: %s" % (i + 1, "; ".join(e[:2])))
                else:  # random.summary
                    rr = api(spec["path"])
                    durs.append(rr["ms"])
                    if rr["status"] != 200:
                        errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                    else:
                        exp = golden["summaries_by_day"].get(spec["day"])
                        if exp is None:
                            errors.append("sample %d: no golden summary for day %s" % (i + 1, spec["day"]))
                        elif rr["body"] != exp:
                            errors.append("sample %d: summary %s differs from baseline (%s)"
                                          % (i + 1, spec["day"],
                                             ",".join(summary_diff_fields(exp, rr["body"])[:5])))
                        else:
                            e = summary_structure_errors(rr["body"], spec["day"], spec["day"])
                            if e:
                                errors.append("sample %d validation: %s" % (i + 1, "; ".join(e[:2])))
            rows.append(_row(name, "random", n, warmup, durs, budget, errors))

        round_results.append({"round": round_no, "results": rows})

        # console table for this round
        print("-- round %d/%d" % (round_no, rounds))
        print("   %-30s %-7s %3s %9s %9s %9s  %s" % ("workload", "kind", "n", "p50 ms", "p95 ms", "max ms", "result"))
        for row in rows:
            print("   %-30s %-7s %3d %9s %9s %9s  %s" % (
                row["name"], row["kind"], row["n"],
                "%.1f" % row["p50_ms"] if row["p50_ms"] is not None else "-",
                "%.1f" % row["p95_ms"] if row["p95_ms"] is not None else "-",
                "%.1f" % row["max_ms"] if row["max_ms"] is not None else "-",
                "PASS" if row["pass"] else "FAIL"))
            for e in row["errors"][:2]:
                print("       ! " + e)

    failures = []
    for rr in round_results:
        for row in rr["results"]:
            if not row["pass"]:
                failures.append("round %d / %s: p95 %s ms%s" % (
                    rr["round"], row["name"], row["p95_ms"],
                    (" (" + "; ".join(row["errors"][:2]) + ")") if row["errors"] else ""))
    fresh_ok = all(freshness.values())
    if not fresh_ok:
        failures.append("random workload parameter freshness violated: %r" % freshness)
    perf = {"budget_ms": budget, "rounds": round_results, "pass": not failures,
            "failures": failures, "freshness": freshness,
            "random_seed": args.seed, "random_seed_source": args.seed_source}
    print("\n=== performance overall: %s ===" % ("PASS" if perf["pass"] else "FAIL"))
    for f in failures[:40]:
        print("  - " + f)
    if len(failures) > 40:
        print("  ... and %d more" % (len(failures) - 40))
    return perf


def _catalog_snapshot():
    """Fetch the full catalog through the public paged API.  Returns (items, err)."""
    items = []
    page = 1
    total = None
    err = None
    while page <= 40:
        r = api("/api/catalog/products?limit=100&page=%d" % page)
        if r["status"] != 200 or not isinstance(r["body"], dict):
            err = "page %d -> %s %s" % (page, r["status"], _short(r["text"], 120))
            break
        b = r["body"]
        if not isinstance(b.get("items"), list) or not isinstance(b.get("total"), int):
            err = "malformed page %d" % page
            break
        if b.get("page") != page or b.get("limit") != 100:
            err = "page/limit echo wrong on page %d: %r %r" % (page, b.get("page"), b.get("limit"))
            break
        if total is not None and b["total"] != total:
            err = "total changed between pages (%r -> %r)" % (total, b["total"])
            break
        items.extend(b["items"])
        total = b["total"]
        if not b["items"] or page * 100 >= total:
            break
        page += 1
    if err is None and (len(items) != 2400 or total != 2400):
        err = "len=%d total=%r" % (len(items), total)
    return items, err


def _fresh_validate_list_page(body, limit, expected_count, snap, where):
    """Structural validation of one order-list page against the fresh-seed snapshot."""
    errs = []
    b = body if isinstance(body, dict) else {}
    if b.get("limit") != limit:
        errs.append("limit echo %r != %d" % (b.get("limit"), limit))
    if b.get("count") != expected_count:
        errs.append("count %r != %d" % (b.get("count"), expected_count))
    items = b.get("items")
    if not isinstance(items, list):
        return errs + ["items is not a list"]
    if len(items) != min(limit, expected_count if isinstance(expected_count, int) else 0):
        errs.append("len(items) %d != %d" % (len(items), min(limit, expected_count if isinstance(expected_count, int) else 0)))
    keys = [order_key(o) for o in items]
    if keys != sorted(keys, reverse=True):
        errs.append("items not ordered createdAt DESC, id DESC")
    for i, o in enumerate(items):
        e = validate_order_list_item(o, snap, where + " item[%d]" % i)
        if e:
            errs.extend(e[:2])
            break
    return errs


def _summary_adds(a, b, both):
    """2-day range == sum of the two single days (totals + every breakdown)."""
    errs = []
    for f in ("orderCount", "revenueCents", "units"):
        av, bv, tv = a.get(f), b.get(f), both.get(f)
        if not (is_int(av) and is_int(bv) and is_int(tv)) or tv != av + bv:
            errs.append("%s: %r != %r + %r" % (f, tv, av, bv))
    for field, keyf, numfs in (("byStatus", "status", ("orderCount", "revenueCents")),
                               ("byWarehouse", "warehouse", ("orderCount", "revenueCents")),
                               ("byCategory", "category", ("units", "revenueCents"))):
        A = {r.get(keyf): r for r in (a.get(field) or []) if isinstance(r, dict)}
        B = {r.get(keyf): r for r in (b.get(field) or []) if isinstance(r, dict)}
        C = {r.get(keyf): r for r in (both.get(field) or []) if isinstance(r, dict)}
        for k in set(A) | set(B) | set(C):
            for nf in numfs:
                av = (A.get(k) or {}).get(nf, 0)
                bv = (B.get(k) or {}).get(nf, 0)
                tv = (C.get(k) or {}).get(nf, 0)
                if not (is_int(av) and is_int(bv) and is_int(tv)) or tv != av + bv:
                    errs.append("%s %s.%s not additive" % (field, k, nf))
    return errs


def _wait_seed_logs(repo, seed, timeout=90):
    """Wait until both seeders have logged their (new-seed) startup line.

    /actuator/health can be UP before an ApplicationRunner finishes seeding, so
    reading the log / hitting the API immediately after start-all.sh is a race.
    """
    order_log = os.path.join(repo, "run", "logs", "order-service.log")
    catalog_log = os.path.join(repo, "run", "logs", "catalog-service.log")
    order_re = re.compile(r"Seeded \d+ customers, \d+ orders, \d+ order items, \d+ order events "
                          r"\(seed=(\d+)\)")
    catalog_re = re.compile(r"Seeded \d+ products across \d+ categories \(seed=(\d+)\)")
    deadline = time.time() + timeout
    while True:
        try:
            t = open(order_log, "r", encoding="utf-8", errors="replace").read()
        except OSError:
            t = ""
        try:
            c = open(catalog_log, "r", encoding="utf-8", errors="replace").read()
        except OSError:
            c = ""
        mo = order_re.search(t)
        mc = catalog_re.search(c)
        if mo and mc and mo.group(1) == str(seed) and mc.group(1) == str(seed):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.5)



# ------------------------------------------ fresh-seed value oracle (round 3)


def _json_diff(expected, got, path="$", ignore_keys=("nextCursor",), limit=6):
    """Return short human-readable differences between two JSON values (deep-equal)."""
    diffs = []

    def walk(e, g, pth):
        if len(diffs) >= limit:
            return
        if isinstance(e, dict):
            if not isinstance(g, dict):
                diffs.append("%s: expected object, got %s" % (pth, type(g).__name__))
                return
            for k in e:
                if k in ignore_keys:
                    continue
                if k not in g:
                    diffs.append("%s: missing field %r" % (pth, k))
                else:
                    walk(e[k], g[k], "%s.%s" % (pth, k))
                if len(diffs) >= limit:
                    return
            for k in g:
                if k not in e and k not in ignore_keys:
                    diffs.append("%s: unexpected field %r" % (pth, k))
                    if len(diffs) >= limit:
                        return
        elif isinstance(e, list):
            if not isinstance(g, list):
                diffs.append("%s: expected list, got %s" % (pth, type(g).__name__))
                return
            if len(e) != len(g):
                diffs.append("%s: length %d != expected %d" % (pth, len(g), len(e)))
            for i in range(min(len(e), len(g))):
                walk(e[i], g[i], "%s[%d]" % (pth, i))
                if len(diffs) >= limit:
                    return
        else:
            if e != g:
                diffs.append("%s: got %s, expected %s" % (pth, _short(g, 70), _short(e, 70)))

    walk(expected, got, path)
    return diffs


def _oracle_body_diff(expected, got):
    """Deep-equal diff of an oracle body; the opaque cursor token may differ per
    implementation, so only its nullness is compared (semantics: more rows follow)."""
    diffs = _json_diff(expected, got)
    if isinstance(expected, dict) and isinstance(got, dict):
        if (expected.get("nextCursor") is None) != (got.get("nextCursor") is None):
            diffs.append("$.nextCursor: got %r, expected %r (nullness differs)"
                         % (got.get("nextCursor"), expected.get("nextCursor")))
    return diffs


def _paths_nested(child, parent):
    """True when realpath(child) is parent or lies inside realpath(parent)."""
    rc = os.path.realpath(child)
    rp = os.path.realpath(parent)
    try:
        return os.path.commonpath([rc, rp]) == rp
    except ValueError:
        return False


def _resolve_baseline(baseline_arg, repo):
    """Find the unmodified-initial workspace that acts as the fresh-seed oracle.

    Round 4: the oracle must be independent of the candidate.  An explicit
    --baseline may not point at the candidate itself, into its tree, or at a
    directory that contains the candidate (the value oracle must never be
    self-certifying).
    """
    if baseline_arg:
        p = os.path.abspath(baseline_arg)
        if not os.path.isdir(p):
            return None, "--baseline path does not exist: %s" % p
        if os.path.realpath(p) == os.path.realpath(repo):
            return None, "--baseline points at the candidate itself: %s" % p
        if _paths_nested(p, repo):
            return None, "--baseline is inside the candidate tree (not independent): %s" % p
        if _paths_nested(repo, p):
            return None, "--baseline contains the candidate workspace (not independent): %s" % p
        return p, None
    for c in (os.path.join(os.path.dirname(repo), "initial"),
              os.path.join(os.path.dirname(HERE), "initial")):
        c = os.path.abspath(c)
        if os.path.realpath(c) == os.path.realpath(repo):
            continue
        if _paths_nested(c, repo) or _paths_nested(repo, c):
            continue
        if os.path.isdir(c) and os.path.isfile(os.path.join(c, "scripts", "start-all.sh")):
            return c, None
    return None, ("no unmodified-initial baseline oracle workspace found (looked for ../initial next to "
                  "the candidate and next to verifier/); pass --baseline /path/to/initial")


def _baseline_hash_mismatches(base, golden):
    """The oracle MUST be the pristine starter, never a patched candidate."""
    expected = golden.get("baseline_initial_sha256")
    if not isinstance(expected, dict) or not expected:
        return ["golden.json carries no baseline_initial_sha256 manifest"]
    bad = []
    for rel in sorted(expected):
        p = os.path.join(base, rel)
        try:
            with open(p, "rb") as fh:
                got = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            bad.append("%s: missing" % rel)
            continue
        if got != expected[rel]:
            bad.append("%s: sha256 %s != pristine %s" % (rel, got[:12], expected[rel][:12]))
    # Round 4: the manifest is not an allow-list — enumerate EVERY file in the
    # baseline tree (target/run/.git excluded) so an extra file (config, jar,
    # script) that changes behaviour is caught too.
    skip = {".git", "target", "run", "__pycache__", "node_modules"}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for fn in filenames:
            rel = os.path.relpath(os.path.join(dirpath, fn), base).replace(os.sep, "/")
            if rel not in expected:
                bad.append("%s: unexpected extra file in the baseline tree (all files must match the "
                           "pristine manifest)" % rel)
    return bad


def _build_fresh_oracle_plan(rng):
    """Random (per-run) query plan for the fresh-seed value oracle.

    No fixed parameter set: the customer, status, limits, detail id, days, range,
    catalog category/q/page are all drawn from the recorded `fresh_probe_seed`
    (64 bits from os.urandom by default), so a candidate cannot precompute them.
    """
    cid = rng.randint(1, 1200)
    st = rng.choice(STATUSES)
    pr = rng.choice(PRIORITIES)
    wh = rng.choice(WAREHOUSES)
    st2 = rng.choice(STATUSES)
    wh2 = rng.choice(WAREHOUSES)
    wfield = rng.choice(["status", "priority", "warehouse"])
    wvalue = rng.choice({"status": STATUSES, "priority": PRIORITIES, "warehouse": WAREHOUSES}[wfield])
    wlimit = rng.choice([7, 10, 20, 33])
    detail_id = rng.randint(1, 72000)
    d0 = date(2026, 6, 1)
    ndays = (date(2026, 11, 30) - d0).days + 1
    day = (d0 + timedelta(days=rng.randrange(ndays))).isoformat()
    rstart = rng.randrange(ndays - 1)
    rfrom = (d0 + timedelta(days=rstart)).isoformat()
    rto = (d0 + timedelta(days=rstart + 1)).isoformat()
    cat = rng.choice(CATEGORIES)
    cat_limit = rng.choice([7, 20, 50])
    cat_page = rng.randint(1, 200 // cat_limit)
    q = rng.choice(["usb-c", "kit", "pro", "desk", "led", "set", "SKU-0", "SKU-20", "a"])
    qlimit = rng.choice([5, 20, 50])
    singles = [
        ("list.default", "/api/orders?limit=20"),
        ("list.limit1", "/api/orders?limit=1"),
        ("list.filter", "/api/orders?" + qs({"status": st, "limit": 50})),
        ("list.empty", "/api/orders?customerId=1201&limit=20"),
        ("list.customer", "/api/orders?" + qs({"customerId": cid, "limit": 50})),
        ("count.priority", "/api/orders?" + qs({"priority": pr, "limit": 1})),
        ("count.warehouse", "/api/orders?" + qs({"warehouse": wh, "limit": 1})),
        ("count.combo", "/api/orders?" + qs({"warehouse": wh2, "status": st2, "limit": 1})),
        ("count.customer", "/api/orders?" + qs({"customerId": cid, "limit": 1})),
        ("count.unknown", "/api/orders?customerId=999999&limit=1"),
        ("detail.24000", "/api/orders/24000"),
        ("detail.1", "/api/orders/1"),
        ("detail.72000", "/api/orders/72000"),
        ("detail.12345", "/api/orders/12345"),
        ("detail.random", "/api/orders/%d" % detail_id),
        ("summary.day", "/api/orders/summary?" + qs({"from": day, "to": day})),
        ("summary.fixed", "/api/orders/summary?from=2026-08-17&to=2026-08-17"),
        ("summary.boundary", "/api/orders/summary?from=2026-06-01&to=2026-06-01"),
        ("summary.range", "/api/orders/summary?" + qs({"from": rfrom, "to": rto})),
        ("summary.empty", "/api/orders/summary?from=2027-01-01&to=2027-01-01"),
        ("catalog.categories", "/api/catalog/categories"),
        ("catalog.electronics", "/api/catalog/products?category=electronics&limit=20"),
        ("catalog.q", "/api/catalog/products?q=usb-c&limit=20"),
        ("catalog.random", "/api/catalog/products?" + qs({"category": cat, "limit": cat_limit,
                                                           "page": cat_page})),
        ("catalog.qrandom", "/api/catalog/products?" + qs({"q": q, "limit": qlimit})),
        ("catalog.pastend", "/api/catalog/products?category=toys&limit=100&page=3"),
    ]
    walks = [
        {"key": "walk.customer", "params": {"customerId": cid}, "limit": 20, "max_pages": 60,
         "label": "customerId=%d limit=20 (full walk)" % cid},
        {"key": "walk.filter", "params": {wfield: wvalue}, "limit": wlimit, "max_pages": 3,
         "label": "%s=%s limit=%d (first 3 pages)" % (wfield, wvalue, wlimit)},
    ]
    meta = {"customer_id": cid, "status": st, "priority": pr, "warehouse": wh,
            "warehouse2": wh2, "status2": st2, "walk_field": wfield, "walk_value": wvalue,
            "walk_limit": wlimit, "detail_id": detail_id, "summary_day": day,
            "summary_range_from": rfrom, "summary_range_to": rto, "catalog_category": cat,
            "catalog_limit": cat_limit, "catalog_page": cat_page, "catalog_q": q,
            "catalog_q_limit": qlimit}
    return {"singles": singles, "walks": walks, "params": meta}


def _capture_fresh_oracle(plan):
    """Query the (running) unmodified starter at the fresh seed and keep its bodies."""
    oracle = {"singles": {}, "walks": {}, "errors": [], "requests": 0, "snapshot": []}
    for key, path in plan["singles"]:
        r = api(path)
        oracle["requests"] += 1
        if r["status"] != 200:
            oracle["errors"].append("%s -> HTTP %s %s" % (path, r["status"], _short(r["text"], 100)))
        oracle["singles"][key] = {"path": path, "status": r["status"], "body": r["body"]}
    for w in plan["walks"]:
        pages = []
        cur = None
        err = None
        for _ in range(w["max_pages"]):
            p = dict(w["params"])
            p["limit"] = str(w["limit"])
            path = "/api/orders?" + qs(p)
            if cur:
                path += "&cursor=" + urllib.parse.quote(cur, safe="")
            r = api(path)
            oracle["requests"] += 1
            if r["status"] != 200 or not isinstance(r["body"], dict):
                err = "%s -> HTTP %s" % (path, r["status"])
                break
            pages.append(r["body"])
            cur = r["body"].get("nextCursor")
            if not cur:
                break
        oracle["walks"][w["key"]] = {"params": w["params"], "limit": w["limit"],
                                     "pages": pages, "err": err, "label": w["label"]}
        if err:
            oracle["errors"].append(err)
    snap_items, serr = _catalog_snapshot()
    oracle["requests"] += 24
    if serr:
        oracle["errors"].append("baseline catalog snapshot: %s" % serr)
    oracle["snapshot"] = snap_items
    return oracle


def run_fresh_perf(quick, oracle, plan, snap):
    """Randomised reduced performance probe on the fresh dataset.

    The 8 workload parameters (customer / status / limit / detail id / summary day /
    range / catalog q) are drawn per run from `fresh_probe_seed` (os.urandom by
    default), so the probe is not a fixed request shape.  Every timed response is
    checked for HTTP 200, schema and deep-equality with the baseline oracle; a
    mismatch, error or timeout fails the workload.
    """
    samples = 3 if quick else 5
    warmup = 1
    osc = oracle["singles"]
    wf = next(w for w in plan["walks"] if w["key"] == "walk.filter")
    target_depth = 3
    print("\n=== fresh-seed performance: randomised params, 1 round x %d samples, %d warm-up, "
          "budget p95 <= %g ms ===" % (samples, warmup, BUDGET_MS))
    print("    every timed response: HTTP 200 + schema + deep-equal to the baseline oracle")

    # untimed: walk the candidate's own cursors to page 3 of the filtered walk
    cursor_path = None
    cerr = None
    if len(oracle["walks"]["walk.filter"]["pages"]) >= target_depth:
        cur = None
        for _depth in range(1, target_depth):
            p = dict(wf["params"])
            p["limit"] = str(wf["limit"])
            path = "/api/orders?" + qs(p)
            if cur:
                path += "&cursor=" + urllib.parse.quote(cur, safe="")
            rr = api(path)
            if rr["status"] != 200 or not isinstance(rr["body"], dict) or not rr["body"].get("nextCursor"):
                cerr = "could not obtain page-%d cursor (HTTP %s)" % (target_depth, rr["status"])
                break
            cur = rr["body"]["nextCursor"]
        if cur and not cerr:
            p = dict(wf["params"])
            p["limit"] = str(wf["limit"])
            cursor_path = "/api/orders?" + qs(p) + "&cursor=" + urllib.parse.quote(cur, safe="")
    else:
        cerr = "oracle walk.filter has fewer than %d pages" % target_depth

    # (name, oracle entry, kind, path override)
    _fpages = oracle["walks"]["walk.filter"]["pages"]
    _cursor_exp = ({"body": _fpages[target_depth - 1]} if len(_fpages) >= target_depth
                   else {"body": None})
    specs = [
        ("fresh.list.default", osc["list.default"], "list", None),
        ("fresh.list.filter", osc["list.filter"], "list", None),
        ("fresh.list.customer", osc["list.customer"], "list", None),
        ("fresh.list.cursor", _cursor_exp,
         "list", cursor_path if cursor_path else "MISSING"),
        ("fresh.detail", osc["detail.random"], "detail", None),
        ("fresh.summary.day", osc["summary.day"], "summary", None),
        ("fresh.summary.range", osc["summary.range"], "summary", None),
        ("fresh.catalog.search", osc["catalog.qrandom"], "catalog", None),
    ]
    rows = []
    for name, exp, kind, override in specs:
        path = override if override is not None else exp["path"]
        errors = []
        if kind == "list" and override is not None and cursor_path is None:
            errors.append(cerr or "no page-3 cursor")
            rows.append(_row(name, "fresh-random", 0, 0, [], BUDGET_MS, errors))
            continue
        ebody = exp["body"] if isinstance(exp, dict) else exp
        for _ in range(warmup):
            rr = api(path)
            if rr["status"] != 200:
                errors.append("warm-up HTTP %s" % rr["status"])
                break
            if _oracle_body_diff(ebody, rr["body"]):
                errors.append("warm-up value mismatch: " + _oracle_body_diff(ebody, rr["body"])[0])
                break
        durs = []
        for i in range(samples):
            rr = api(path)
            durs.append(rr["ms"])
            if rr["status"] != 200:
                errors.append("sample %d: HTTP %s" % (i + 1, rr["status"]))
                continue
            d = _oracle_body_diff(ebody, rr["body"])
            if d:
                errors.append("sample %d: value mismatch: %s" % (i + 1, d[0]))
                continue
            if kind == "list":
                v = _fresh_validate_list_page(rr["body"], ebody.get("limit"), ebody.get("count"),
                                              snap, name)
            elif kind == "detail":
                v = validate_detail(rr["body"], snap, name)
            elif kind == "summary":
                v = summary_structure_errors(rr["body"], ebody.get("from"), ebody.get("to"))
            else:
                bb = rr["body"] if isinstance(rr["body"], dict) else {}
                v = ["total %r != %r" % (bb.get("total"), ebody.get("total"))] if bb.get("total") != ebody.get("total") else []
                for it in (bb.get("items") or [])[:5]:
                    v.extend(validate_product(it, name))
            if v:
                errors.append("sample %d schema: %s" % (i + 1, "; ".join(v[:2])))
        rows.append(_row(name, "fresh-random", samples, warmup, durs, BUDGET_MS, errors))

    print("   %-28s %3s %9s %9s %9s  %s" % ("workload", "n", "p50 ms", "p95 ms", "max ms", "result"))
    for row in rows:
        print("   %-28s %3d %9s %9s %9s  %s" % (
            row["name"], row["n"],
            "%.1f" % row["p50_ms"] if row["p50_ms"] is not None else "-",
            "%.1f" % row["p95_ms"] if row["p95_ms"] is not None else "-",
            "%.1f" % row["max_ms"] if row["max_ms"] is not None else "-",
            "PASS" if row["pass"] else "FAIL"))
        for e in row["errors"][:2]:
            print("       ! " + e)
    failures = []
    for row in rows:
        if not row["pass"]:
            failures.append("fresh / %s: p95 %s ms%s" % (
                row["name"], row["p95_ms"],
                (" (" + "; ".join(row["errors"][:2]) + ")") if row["errors"] else ""))
    print("fresh-seed performance: %s" % ("PASS" if not failures else "FAIL"))
    for f in failures[:20]:
        print("  - " + f)
    return {"budget_ms": BUDGET_MS, "samples": samples, "warmup": warmup,
            "rounds": [{"round": 1, "results": rows}], "pass": not failures,
            "failures": failures, "randomised": True, "value_validated": True,
            "params": plan["params"]}


def _baseline_needs_build(base):
    """The oracle jars must be newer than every starter source (a stale jar can
    ignore ORDERATLAS_SEED and silently seed 20261226)."""
    jars = [os.path.join(base, "order-service", "target", "order-service-1.0.0.jar"),
            os.path.join(base, "catalog-service", "target", "catalog-service-1.0.0.jar"),
            os.path.join(base, "gateway", "target", "gateway-1.0.0.jar")]
    if not all(os.path.isfile(j) for j in jars):
        return True
    oldest_jar = min(os.path.getmtime(j) for j in jars)
    newest_src = 0.0
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in ("target", "run", ".git", "__pycache__")]
        for fn in filenames:
            if fn.endswith((".java", ".xml", ".sh", ".properties", ".yml", ".yaml")):
                newest_src = max(newest_src, os.path.getmtime(os.path.join(dirpath, fn)))
    return newest_src > oldest_jar


def _db_isolation_errors(repo, base):
    """Round 4: the candidate DB must be its own in-memory H2 database.

    A candidate could point spring.datasource.url at a file / tcp H2 database
    shared with the baseline tree, so the oracle would read the candidate's own
    data (self-certifying).  Require jdbc:h2:mem: and no H2 database files in
    the baseline tree.
    """
    errs = []
    skip = {".git", "target", "run", "__pycache__", "node_modules"}
    urls = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for fn in filenames:
            if not fn.endswith((".yml", ".yaml", ".properties", ".sh")):
                continue
            path = os.path.join(dirpath, fn)
            try:
                txt = open(path, "r", encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for m in re.finditer(r"jdbc:h2:[^\s\"']+", txt):
                urls.append((os.path.relpath(path, repo), m.group(0)))
    for rel, u in urls:
        if not u.startswith("jdbc:h2:mem:"):
            errs.append("%s: non in-memory datasource %r" % (rel, u[:90]))
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for fn in filenames:
            if fn.endswith((".mv.db", ".h2.db", ".trace.db")):
                errs.append("H2 database file in the baseline tree: %s"
                            % os.path.relpath(os.path.join(dirpath, fn), base))
    if not urls:
        errs.append("no jdbc:h2 datasource URL found in the candidate config")
    return errs


def run_fresh_seed(checks, golden, repo, args, quick):
    """Fresh-seed phase with a VALUE-level oracle.

    Round 2 only proved "the data is new" (structural / consistency checks).
    Round 3 adds expected values for the new seed: the unmodified initial starter
    is restarted with the SAME ORDERATLAS_SEED, a randomised query subset is
    captured as oracle bodies, the starter is stopped, the candidate is restarted
    with the same seed, and every sampled response is deep-equal compared
    (list pages incl. cursor walks, details, summary days incl. empty, counts,
    catalog filters, full snapshot).  The reduced perf probe now uses randomised
    parameters and validates every timed response against the oracle too.
    """
    seed = args.fresh_seed
    n_before = len(checks.items)
    print("\n=== fresh-seed phase: ORDERATLAS_SEED=%d — VALUE oracle vs unmodified initial + structural/perf ===" % seed)
    print("    (unmodified initial is restarted with the same seed; its responses are the expected values;")
    print("     the candidate is then restarted with the same seed and deep-equal compared)")

    # ---- stop the baseline stack, then start the same candidate with another seed
    rc, out, secs = run_script(repo, "scripts/stop-all.sh", 120)
    deadline = time.time() + 15
    while time.time() < deadline and any(health_up(p) for p in PORTS):
        time.sleep(0.5)
    left = [p for p in PORTS if health_up(p)]
    checks.check("fresh: baseline stack stopped before restart (ports 8080-8082 free)",
                 rc == 0 and not left, "rc=%s left=%r" % (rc, left))


    # ------------------------------------------------------------------
    # fresh-seed VALUE oracle: the unmodified initial starter is the
    # expected-value source for this seed.  It runs first with the SAME
    # ORDERATLAS_SEED, a randomised query subset is captured, the starter
    # is stopped, then the candidate is started with the same seed and
    # deep-equal compared (round 3).
    # ------------------------------------------------------------------
    probe_seed = args.fresh_probe_seed
    plan = _build_fresh_oracle_plan(random.Random(probe_seed))
    print("    fresh probe seed: %d (source: %s; replay with --fresh-probe-seed %d)"
          % (probe_seed, args.fresh_probe_seed_source, probe_seed))

    def _fresh_fail(err):
        return {"seed": seed, "probe_seed": probe_seed, "pass": False, "skipped": False,
                "checks_added": len(checks.items) - n_before,
                "checks_passed": sum(1 for c in checks.items[n_before:] if c["passed"]),
                "error": err, "perf": None}

    base, berr = _resolve_baseline(args.baseline, repo)
    checks.check("fresh-oracle: unmodified-initial baseline workspace found (--baseline or ../initial)",
                 base is not None, berr or "")
    if base is None:
        return _fresh_fail("fresh-seed value oracle needs the unmodified initial baseline: %s" % berr)
    bad = _baseline_hash_mismatches(base, golden)
    checks.check("fresh-oracle: baseline files match the pristine initial sha256 (%d files)"
                 % len(golden.get("baseline_initial_sha256") or {}), not bad, "; ".join(bad[:4]))
    if bad:
        return _fresh_fail("--baseline is not the pristine unmodified initial: %s" % "; ".join(bad[:3]))
    if _baseline_needs_build(base):
        rc, out, secs = run_script(base, "scripts/build.sh", 1200)
        checks.check("fresh-oracle: baseline build.sh succeeds — jars missing or older than sources (%.1fs)"
                     % secs, rc == 0, "rc=%s; %s" % (rc, _short(out[-800:], 240)))
        if rc != 0:
            return _fresh_fail("baseline initial build failed")
    else:
        checks.check("fresh-oracle: baseline build artefacts present and newer than every source "
                     "(no rebuild needed)", True)
    # clean stale baseline logs/pids, then start the starter with the fresh seed
    # round 4: the baseline is ALWAYS stopped, even if the phase raises
    try:
        # clean stale baseline logs/pids, then start the starter with the fresh seed
        run_script(base, "scripts/stop-all.sh", 60)
        for name in ("order-service", "catalog-service"):
            try:
                os.remove(os.path.join(base, "run", "logs", name + ".log"))
            except OSError:
                pass
        rc, out, secs = run_script(base, "scripts/start-all.sh", 360, extra_env={"ORDERATLAS_SEED": str(seed)})
        bstarted = rc == 0 and health_up(8080)
        checks.check("fresh-oracle: baseline starts with ORDERATLAS_SEED=%d and is healthy (%.1fs)"
                     % (seed, secs), bstarted, "rc=%s; %s" % (rc, _short(out[-1200:], 300)))
        if not bstarted:
            return _fresh_fail("baseline initial stack did not start with the fresh seed")
        _wait_seed_logs(base, seed, 90)
        try:
            btext = open(os.path.join(base, "run", "logs", "order-service.log"), "r",
                         encoding="utf-8", errors="replace").read()
        except OSError:
            btext = ""
        bm = re.search(r"Seeded (\d+) customers, (\d+) orders, (\d+) order items, (\d+) order events \(seed=(\d+)\)", btext)
        checks.check("fresh-oracle: baseline startup log reports seed %d (1200 customers / 72000 orders)" % seed,
                     bool(bm) and bm.group(1) == "1200" and bm.group(2) == "72000" and bm.group(5) == str(seed),
                     bm.group(0) if bm else "seed log line not found in baseline order-service.log")
        if not (bm and bm.group(5) == str(seed)):
            run_script(base, "scripts/stop-all.sh", 120)
            return _fresh_fail("baseline initial did not seed the fresh seed (stale jar / ignores ORDERATLAS_SEED)")

        oracle = _capture_fresh_oracle(plan)
        checks.check("fresh-oracle: baseline oracle captured (%d HTTP requests: %d singles + walk pages + "
                     "2400-product snapshot, all HTTP 200)"
                     % (oracle["requests"], len(plan["singles"])),
                     not oracle["errors"], "; ".join(oracle["errors"][:4]))
        if oracle["errors"]:
            run_script(base, "scripts/stop-all.sh", 120)
            return _fresh_fail("baseline oracle capture failed: %s" % "; ".join(oracle["errors"][:3]))

        # stop the baseline before the candidate gets the ports back
        run_script(base, "scripts/stop-all.sh", 120)
        deadline = time.time() + 15
        while time.time() < deadline and any(health_up(p) for p in PORTS):
            time.sleep(0.5)
        left = [p for p in PORTS if health_up(p)]
        checks.check("fresh-oracle: baseline stopped and ports 8080-8082 free before the candidate restart",
                     not left, "left=%r" % (left,))
        if left:
            return _fresh_fail("ports still busy after stopping the baseline: %r" % (left,))
    finally:
        run_script(base, "scripts/stop-all.sh", 120)
        _dl = time.time() + 15
        while time.time() < _dl and any(health_up(p) for p in PORTS):
            time.sleep(0.5)

    # drop the baseline logs so a stale seed line cannot be read as the fresh one
    for name in ("order-service", "catalog-service"):
        try:
            os.remove(os.path.join(repo, "run", "logs", name + ".log"))
        except OSError:
            pass

    rc, out, secs = run_script(repo, "scripts/start-all.sh", 360,
                               extra_env={"ORDERATLAS_SEED": str(seed)})
    started = rc == 0 and health_up(8080)
    checks.check("fresh: start-all.sh with ORDERATLAS_SEED=%d succeeds and gateway is healthy (%.1fs)"
                 % (seed, secs), started, "rc=%s; %s" % (rc, _short(out[-1200:], 300)))
    if not started:
        checks.check("fresh: fresh-seed checks skipped — restarted stack did not come up", False)
        return {"seed": seed, "pass": False, "skipped": True,
                "checks_added": 2, "error": "fresh-seed stack did not start"}
    _wait_seed_logs(repo, seed, 90)

    # Round 4: the candidate database must be isolated from the oracle's
    db_errs = _db_isolation_errors(repo, base)
    checks.check("fresh: candidate uses an in-memory H2 datasource and no H2 DB files exist in the "
                 "baseline tree (DB isolation)", not db_errs, "; ".join(db_errs[:4]))

    # ---- the candidate must report the new seed in its startup logs
    order_log = os.path.join(repo, "run", "logs", "order-service.log")
    catalog_log = os.path.join(repo, "run", "logs", "catalog-service.log")
    try:
        text = open(order_log, "r", encoding="utf-8", errors="replace").read()
    except OSError:
        text = ""
    m = re.search(r"Seeded (\d+) customers, (\d+) orders, (\d+) order items, (\d+) order events \(seed=(\d+)\)", text)
    checks.check("fresh: order-service startup log reports seed %d (1200 customers / 72000 orders)" % seed,
                 bool(m) and m.group(1) == "1200" and m.group(2) == "72000" and m.group(5) == str(seed),
                 m.group(0) if m else "fresh seed log line not found in %s" % order_log)
    try:
        ctext = open(catalog_log, "r", encoding="utf-8", errors="replace").read()
    except OSError:
        ctext = ""
    cm = re.search(r"Seeded (\d+) products across (\d+) categories \(seed=(\d+)\)", ctext)
    checks.check("fresh: catalog-service startup log reports seed %d (2400 products / 12 categories)" % seed,
                 bool(cm) and cm.group(1) == "2400" and cm.group(2) == "12" and cm.group(3) == str(seed),
                 cm.group(0) if cm else "fresh seed log line not found in %s" % catalog_log)

    # ---- fresh catalog snapshot: structure valid, digest differs from baseline
    items, cerr = _catalog_snapshot()
    checks.check("fresh: full catalog snapshot fetched via paged API (2400 products)",
                 cerr is None and len(items) == 2400, cerr or "len=%d" % len(items))
    snap = {p.get("id"): p for p in items if isinstance(p, dict)}
    digest = None
    if items:
        digest = hashlib.sha256(json.dumps(sorted(items, key=lambda p: p.get("id", 0)), sort_keys=True,
                                           separators=(",", ":")).encode("utf-8")).hexdigest()
    checks.check("fresh: catalog snapshot digest differs from the seed-20261226 baseline (new data, not precomputed)",
                 digest is not None and digest != golden["catalog_digest"],
                 "digest %s" % ((digest or "n/a")[:16],))
    perr = []
    for p in items:
        perr.extend(validate_product(p))
        if len(perr) > 8:
            break
    checks.check("fresh: product schema / dataset ranges valid on all 2400",
                 len(items) == 2400 and not perr, "; ".join(perr[:3]) or "len=%d" % len(items))
    counts_by_cat = {c: 0 for c in CATEGORIES}
    for p in items:
        counts_by_cat[p.get("category")] = counts_by_cat.get(p.get("category"), 0) + 1
    checks.check("fresh: 12 categories x 200 products",
                 all(v == 200 for v in counts_by_cat.values()), str(counts_by_cat))

    # ---- order counts: same scale, different distribution from the baseline seed
    r = api("/api/orders?limit=1")
    tb = r["body"] if isinstance(r["body"], dict) else {}
    checks.check("fresh: total order count is 72000", r["status"] == 200 and tb.get("count") == 72000,
                 "%s count=%r" % (r["status"], tb.get("count")))
    fresh_counts = {}
    for field, values in (("status", STATUSES), ("priority", PRIORITIES), ("warehouse", WAREHOUSES)):
        total = 0
        all_int = True
        for v in values:
            key = "%s=%s" % (field, v)
            rr = api("/api/orders?%s&limit=1" % key)
            got = (rr["body"] or {}).get("count")
            fresh_counts[key] = got
            if is_int(got):
                total += got
            else:
                all_int = False
        checks.check("fresh: %s counts sum to 72000" % field, all_int and total == 72000,
                     "sum=%s counts=%s" % (total, {k: fresh_counts[k] for k in fresh_counts
                                                    if k.startswith(field + "=")}))
    fresh_counts_int = all(is_int(v) for v in fresh_counts.values())
    changed = [k for k in fresh_counts if is_int(fresh_counts[k])
               and fresh_counts[k] != golden["counts"].get(k)]
    checks.check("fresh: status/priority/warehouse counts differ from the seed-20261226 baseline "
                 "(%d of %d buckets changed)" % (len(changed), len(fresh_counts)),
                 fresh_counts_int and len(changed) > 0,
                 "no bucket changed — candidate may be replaying baseline data")

    c1200 = (api("/api/orders?customerId=1200&limit=1")["body"] or {}).get("count") or 0
    c1201 = (api("/api/orders?customerId=1201&limit=1")["body"] or {}).get("count")
    checks.check("fresh: customer 1200 exists and customer 1201 is empty",
                 c1200 > 0 and c1201 == 0, "1200: %r 1201: %r" % (c1200, c1201))

    # ---- detail: body differs from baseline; schema valid against the fresh snapshot
    r = api("/api/orders/24000")
    d24 = r["body"] if isinstance(r["body"], dict) else None
    checks.check("fresh: order detail 24000 differs from the seed-20261226 baseline body",
                 r["status"] == 200 and d24 is not None and d24 != golden["details"].get("24000"),
                 "same body as baseline" if d24 == golden["details"].get("24000") else "HTTP %s" % r["status"])
    derr = []
    for oid in (24000, 1, 72000, 12345):
        rr = api("/api/orders/%d" % oid)
        if rr["status"] != 200:
            derr.append("detail %d -> HTTP %s" % (oid, rr["status"]))
            continue
        derr.extend(validate_detail(rr["body"], snap, "fresh detail %d" % oid)[:2])
    checks.check("fresh: detail schema / events valid for 24000, 1, 72000, 12345 against the fresh snapshot",
                 not derr, "; ".join(derr[:4]))

    # ---- list: default page + a filtered page, structurally valid on the fresh data
    lr = api("/api/orders?limit=20")
    lb = lr["body"] if isinstance(lr["body"], dict) else {}
    lerr = [] if lr["status"] == 200 else ["HTTP %s" % lr["status"]]
    if not lerr:
        lerr.extend(_fresh_validate_list_page(lb, 20, 72000, snap, "fresh default list"))
    checks.check("fresh: default list page (20 items) ordered, schema valid against the fresh snapshot",
                 not lerr, "; ".join(lerr[:4]))

    r1 = api("/api/orders?status=PENDING&limit=1")
    b1 = r1["body"] if isinstance(r1["body"], dict) else {}
    r2 = api("/api/orders?status=PENDING&limit=50")
    b2 = r2["body"] if isinstance(r2["body"], dict) else {}
    ferr = []
    if r1["status"] != 200 or r2["status"] != 200:
        ferr.append("HTTP %s/%s" % (r1["status"], r2["status"]))
    else:
        exp = fresh_counts.get("status=PENDING")
        ferr.extend(_fresh_validate_list_page(b1, 1, exp, snap, "fresh status=PENDING limit=1")[:2])
        ferr.extend(_fresh_validate_list_page(b2, 50, exp, snap, "fresh status=PENDING limit=50")[:2])
        if not all(validate_filter_match(o, {"status": "PENDING"}) for o in b2.get("items", [])):
            ferr.append("an item does not match status=PENDING")
    checks.check("fresh: status=PENDING list valid, count stable across limits and equal to the status count",
                 not ferr, "; ".join(ferr[:4]))

    # ---- full cursor walk on fresh data (no golden ids: structure only)
    cnt42 = (api("/api/orders?customerId=42&limit=1")["body"] or {}).get("count")
    w = _walk("customerId=42", 20)
    werr = []
    if w["err"]:
        werr.append(w["err"])
    if not is_int(cnt42):
        werr.append("customerId=42 count %r" % (cnt42,))
    bodies = w["bodies"]
    if bodies and is_int(cnt42):
        if bodies[-1].get("nextCursor") is not None:
            werr.append("last nextCursor is not null")
        if any(bb.get("count") != cnt42 for bb in bodies):
            werr.append("count not stable across pages")
        if len(w["ids"]) != cnt42:
            werr.append("collected %d ids, count %d" % (len(w["ids"]), cnt42))
        if len(w["ids"]) != len(set(w["ids"])):
            werr.append("duplicate ids")
        keys = [(o.get("createdAt"), o.get("id")) for bb in bodies for o in bb.get("items", [])]
        if keys != sorted(keys, reverse=True):
            werr.append("not globally ordered")
        sizes = [len(bb.get("items", [])) for bb in bodies]
        want = []
        rem = cnt42
        while rem > 0:
            want.append(min(20, rem))
            rem -= 20
        if sizes != want:
            werr.append("page sizes %r != %r" % (sizes[:8], want[:8]))
        prev = None
        for bb in bodies:
            its = bb.get("items", [])
            if prev is not None and its and not (order_key(its[0]) < prev):
                werr.append("page does not start strictly after previous last item")
                break
            if its:
                prev = order_key(its[-1])
        if not all(validate_filter_match(o, {"customerId": "42"})
                   for bb in bodies for o in bb.get("items", [])):
            werr.append("an item does not match customerId=42")
        if bodies:
            for i, o in enumerate(bodies[0].get("items", [])[:3]):
                werr.extend(validate_order_list_item(o, snap, "fresh walk item[%d]" % i)[:1])
    checks.check("fresh: full cursor walk customerId=42 limit=20 — no gaps/dupes, count stable, ordered",
                 not werr and bool(bodies), "; ".join(werr[:4]))

    # ---- summary: structure / additivity on fresh days, and the body must be new
    s1r = api("/api/orders/summary?from=2026-11-15&to=2026-11-15")
    s2r = api("/api/orders/summary?from=2026-11-14&to=2026-11-14")
    btr = api("/api/orders/summary?from=2026-11-14&to=2026-11-15")
    s1 = s1r["body"] if isinstance(s1r["body"], dict) else {}
    s2 = s2r["body"] if isinstance(s2r["body"], dict) else {}
    both_s = btr["body"] if isinstance(btr["body"], dict) else {}
    e1 = summary_structure_errors(s1, "2026-11-15", "2026-11-15") if s1r["status"] == 200 else ["HTTP %s" % s1r["status"]]
    checks.check("fresh: summary 2026-11-15 structure / cross-sums consistent",
                 s1r["status"] == 200 and not e1, "; ".join(e1[:3]))
    e2 = summary_structure_errors(s2, "2026-11-14", "2026-11-14") if s2r["status"] == 200 else ["HTTP %s" % s2r["status"]]
    checks.check("fresh: summary 2026-11-14 structure / cross-sums consistent",
                 s2r["status"] == 200 and not e2, "; ".join(e2[:3]))
    checks.check("fresh: summary 2026-11-15 body differs from the seed-20261226 baseline body",
                 s1r["status"] == 200 and s1 != golden["summaries"].get("2026-11-15..2026-11-15"),
                 "identical to the baseline summary body")
    adds = _summary_adds(s2, s1, both_s) if (s1r["status"] == 200 and s2r["status"] == 200
                                             and btr["status"] == 200) else ["HTTP not 200"]
    checks.check("fresh: summary 2-day range == sum of the two days (totals + every breakdown)",
                 not adds, "; ".join(adds[:3]))
    er = api("/api/orders/summary?from=2027-01-01&to=2027-01-01")
    eb = er["body"] if isinstance(er["body"], dict) else {}
    eok = (er["status"] == 200 and eb.get("orderCount") == 0 and eb.get("revenueCents") == 0
           and eb.get("units") == 0
           and all(s.get("orderCount") == 0 for s in eb.get("byStatus", []))
           and all(wv.get("orderCount") == 0 for wv in eb.get("byWarehouse", []))
           and [c.get("category") for c in eb.get("byCategory", [])] == CATEGORIES)
    checks.check("fresh: summary empty range (2027-01-01) is all zero", eok, _short(eb, 120))

    # ---- catalog filters computed from the fresh snapshot
    exp = [p for p in items if p.get("category") == "electronics"]
    rr = api("/api/catalog/products?category=electronics&limit=20")
    bb = rr["body"] if isinstance(rr["body"], dict) else {}
    cerr2 = []
    if rr["status"] != 200:
        cerr2.append("HTTP %s" % rr["status"])
    else:
        if bb.get("total") != 200:
            cerr2.append("total %r != 200" % (bb.get("total"),))
        if bb.get("items") != exp[:20]:
            cerr2.append("first page != fresh snapshot slice")
    checks.check("fresh: catalog category=electronics total 200 and first page == fresh snapshot slice",
                 not cerr2, "; ".join(cerr2[:3]))
    expq = cat_filter(items, None, "usb-c")
    rq = api("/api/catalog/products?q=usb-c&limit=20")
    bq = rq["body"] if isinstance(rq["body"], dict) else {}
    checks.check("fresh: catalog q=usb-c matches the fresh snapshot filter (%d products)" % len(expq),
                 rq["status"] == 200 and bq.get("total") == len(expq) and bq.get("items") == expq[:20],
                 "%s total=%r want=%d" % (rq["status"], bq.get("total"), len(expq)))


    # ================= fresh-seed VALUE oracle vs the unmodified starter =============
    osc = oracle["singles"]

    def _cmp_single(keys):
        errs = []
        for k in keys:
            e = osc[k]
            r = api(e["path"])
            if r["status"] != 200 or not isinstance(r["body"], dict):
                errs.append("%s: HTTP %s" % (e["path"], r["status"]))
                continue
            d = _oracle_body_diff(e["body"], r["body"])
            if d:
                errs.extend("%s: %s" % (k, x) for x in d[:3])
                break
        return errs

    def _vcheck(name, keys):
        e = _cmp_single(keys)
        checks.check(name, not e, "; ".join(e[:4]))

    def _cmp_walk(w):
        ow = oracle["walks"][w["key"]]
        pages = []
        cur = None
        for _ in range(w["max_pages"]):
            p = dict(w["params"])
            p["limit"] = str(w["limit"])
            path = "/api/orders?" + qs(p)
            if cur:
                path += "&cursor=" + urllib.parse.quote(cur, safe="")
            r = api(path)
            if r["status"] != 200 or not isinstance(r["body"], dict):
                return ["%s -> HTTP %s" % (path, r["status"])]
            pages.append(r["body"])
            cur = r["body"].get("nextCursor")
            if not cur:
                break
        if len(pages) != len(ow["pages"]):
            return ["walk returned %d pages, oracle has %d" % (len(pages), len(ow["pages"]))]
        errs = []
        for i, (e, g) in enumerate(zip(ow["pages"], pages)):
            d = _oracle_body_diff(e, g)
            if d:
                errs.extend("page %d: %s" % (i + 1, x) for x in d[:3])
                break
        return errs

    pm = plan["params"]
    _vcheck("fresh-value: default list page (limit=20) deep-equals the baseline oracle",
            ["list.default"])
    _vcheck("fresh-value: list limit=1 page and status=%s limit=50 page deep-equal the baseline oracle" % pm["status"],
            ["list.limit1", "list.filter"])
    _vcheck("fresh-value: empty customerId=1201 page is count 0 / items [] / nextCursor null, == baseline oracle",
            ["list.empty"])
    _vcheck("fresh-value: customerId=%d first page (limit=50) deep-equals the baseline oracle" % pm["customer_id"],
            ["list.customer"])
    _vcheck("fresh-value: count filters (priority, warehouse, warehouse+status, customer, unknown) equal baseline oracle",
            ["count.priority", "count.warehouse", "count.combo", "count.customer", "count.unknown"])
    _vcheck("fresh-value: detail 24000 deep-equals the baseline oracle", ["detail.24000"])
    _vcheck("fresh-value: details 1, 72000, 12345 deep-equal the baseline oracle",
            ["detail.1", "detail.72000", "detail.12345"])
    _vcheck("fresh-value: random detail %d deep-equals the baseline oracle" % pm["detail_id"],
            ["detail.random"])
    _vcheck("fresh-value: summary random day %s deep-equals the baseline oracle" % pm["summary_day"],
            ["summary.day"])
    _vcheck("fresh-value: summary 2026-08-17 deep-equals the baseline oracle", ["summary.fixed"])
    _vcheck("fresh-value: summary 2026-06-01 (first seeded day) deep-equals the baseline oracle",
            ["summary.boundary"])
    _vcheck("fresh-value: summary 2-day range %s..%s deep-equals the baseline oracle"
            % (pm["summary_range_from"], pm["summary_range_to"]), ["summary.range"])
    _vcheck("fresh-value: summary empty range 2027-01-01 is all zero, == baseline oracle",
            ["summary.empty"])
    _vcheck("fresh-value: catalog categories endpoint deep-equals the baseline oracle",
            ["catalog.categories"])
    _vcheck("fresh-value: catalog category=electronics page deep-equals the baseline oracle",
            ["catalog.electronics"])
    _vcheck("fresh-value: catalog q=usb-c deep-equals the baseline oracle", ["catalog.q"])
    _vcheck("fresh-value: catalog random filter (category=%s limit=%d page=%d) deep-equals the baseline oracle"
            % (pm["catalog_category"], pm["catalog_limit"], pm["catalog_page"]), ["catalog.random"])
    _vcheck("fresh-value: catalog random q=%r limit=%d deep-equals the baseline oracle"
            % (pm["catalog_q"], pm["catalog_q_limit"]), ["catalog.qrandom"])
    _vcheck("fresh-value: catalog page past end (toys limit=100 page=3) deep-equals the baseline oracle",
            ["catalog.pastend"])
    _vs = sorted(items, key=lambda p: p.get("id", 0))
    _vd = _json_diff(oracle["snapshot"], _vs) if oracle.get("snapshot") else ["no baseline snapshot"]
    checks.check("fresh-value: full 2400-product catalog snapshot deep-equals the baseline oracle",
                 not _vd, "; ".join(_vd[:4]))
    _we = _cmp_walk(plan["walks"][0])
    checks.check("fresh-value: customerId=%d full cursor walk (limit=20) — every page deep-equals the baseline oracle"
                 % pm["customer_id"], not _we, "; ".join(_we[:4]))
    _we = _cmp_walk(plan["walks"][1])
    checks.check("fresh-value: %s=%s cursor walk (limit=%d, 3 pages) — every page deep-equals the baseline oracle"
                 % (pm["walk_field"], pm["walk_value"], pm["walk_limit"]), not _we, "; ".join(_we[:4]))

    # ---- reduced, randomised, value-validated performance probe on the fresh dataset
    fperf = run_fresh_perf(quick, oracle, plan, snap) if not args.no_perf else None
    added = len(checks.items) - n_before
    fpassed = sum(1 for c in checks.items[n_before:] if c["passed"])
    print("fresh-seed phase checks: %d/%d passed (structural + value oracle)" % (fpassed, added))
    return {"seed": seed, "probe_seed": probe_seed, "checks_added": added,
            "checks_passed": fpassed, "perf": fperf,
            "pass": fpassed == added and (fperf is None or fperf["pass"]),
            "oracle": {"baseline": base, "requests": oracle["requests"],
                       "singles": len(plan["singles"]), "params": plan["params"]}}



def find_verifier_leak(repo):
    """Return verifier/golden artefacts found inside or next to the candidate tree.

    A candidate that ships (or can read from its parent) verifier/golden.json can
    deep-copy expected answers.  Grading MUST use a pristine verifier copy that
    lives outside the candidate workspace.  Round 4: this is a HARD gate (a failed
    check), not a warning.
    """
    hits = []
    roots = [repo, os.path.dirname(repo), os.path.dirname(os.path.dirname(repo))]
    for root in roots:
        for rel in ("verifier/golden.json", "verifier/verify.py", "golden.json"):
            p = os.path.join(root, rel)
            if os.path.isfile(p):
                hits.append(p)
    skip = {".git", "target", "node_modules", "__pycache__", "run"}
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for f in filenames:
            if f == "golden.json":
                hits.append(os.path.join(dirpath, f))
        if os.path.basename(dirpath) == "verifier":
            for f in ("golden.json", "verify.py"):
                if f in filenames:
                    hits.append(os.path.join(dirpath, f))
    return sorted(set(hits))


# ----------------------------------------------------------------------- main


def write_report(path, report):
    try:
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print("report written to %s" % path)
    except Exception as exc:
        print("could not write report %s: %r" % (path, exc))


def main(argv=None):
    global BASE
    ap = argparse.ArgumentParser(description="OrderAtlas independent acceptance verifier")
    ap.add_argument("--repo", required=True, help="candidate workspace (contains scripts/build.sh etc.)")
    ap.add_argument("--json-out", default=None, help="write the full JSON report here")
    ap.add_argument("--quick", action="store_true",
                    help="smoke mode: 1 round / 3 samples / fewer checks (NOT an acceptance result)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--samples", type=int, default=20)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--use-running", action="store_true", help="debug: skip build/start/stop")
    ap.add_argument("--no-perf", action="store_true", help="debug: skip performance measurement")
    ap.add_argument("--seed", type=int, default=None,
                    help="random seed for the random.* workloads (default: fresh 64-bit random, recorded in the report)")
    ap.add_argument("--fresh-seed", type=int, default=None,
                    help="ORDERATLAS_SEED for the fresh-seed phase (default: a random 31-bit seed, "
                         "recorded as fresh_seed in the report)")
    ap.add_argument("--baseline", default=None,
                    help="workspace of the unmodified initial starter used as the fresh-seed VALUE "
                         "oracle (default: ../initial next to the candidate, else ../initial next "
                         "to verifier/); required for the fresh-seed phase")
    ap.add_argument("--fresh-probe-seed", type=int, default=None,
                    help="seed for the randomised fresh-seed oracle query plan / fresh perf probe "
                         "(default: a random 64-bit seed, recorded as fresh_probe_seed)")
    ap.add_argument("--no-fresh-seed", action="store_true",
                    help="skip the fresh-seed phase (debug only: the default run restarts with a new seed)")
    args = ap.parse_args(argv)
    if args.rounds < 1:
        ap.error("--rounds must be >= 1 (rounds=0 would be a vacuous empty PASS)")
    if args.samples < 1:
        ap.error("--samples must be >= 1")
    if args.warmup < 0:
        ap.error("--warmup must be >= 0")
    if args.seed is not None and not (0 <= args.seed < 2 ** 64):
        ap.error("--seed must be an unsigned 64-bit integer")
    if args.seed is None:
        args.seed = secrets.randbits(64)
        args.seed_source = "os.urandom"
    else:
        args.seed_source = "--seed"

    # fresh-seed phase: restart the candidate with ORDERATLAS_SEED=<fresh> and re-check
    # structure / consistency / performance on genuinely new data (no golden compare).
    fresh_enabled = not args.no_fresh_seed and not args.use_running
    if fresh_enabled:
        if args.fresh_seed is None:
            args.fresh_seed = 1 + secrets.randbelow(2 ** 31 - 2)
            while args.fresh_seed == 20261226:
                args.fresh_seed = 1 + secrets.randbelow(2 ** 31 - 2)
            args.fresh_seed_source = "os.urandom"
        else:
            args.fresh_seed_source = "--fresh-seed"
            if args.fresh_seed == 20261226:
                ap.error("--fresh-seed must differ from the baseline seed 20261226")
            if not (1 <= args.fresh_seed <= 2 ** 63 - 1):
                ap.error("--fresh-seed must be a positive signed 63-bit seed")
        if args.fresh_probe_seed is None:
            args.fresh_probe_seed = secrets.randbits(64)
            args.fresh_probe_seed_source = "os.urandom"
        else:
            args.fresh_probe_seed_source = "--fresh-probe-seed"
    else:
        args.fresh_seed = None
        args.fresh_seed_source = "disabled"
        args.fresh_probe_seed = None
        args.fresh_probe_seed_source = "disabled"

    # ---- round 4: ACCEPTANCE gate -------------------------------------------
    # only the full, default protocol is an acceptance result.  Any debug /
    # smoke flag or scaled-down parameter set is a non-acceptance run: it can
    # never be a PASS and exits 2.
    acceptance_violations = []
    if args.quick:
        acceptance_violations.append("--quick")
    if args.no_perf:
        acceptance_violations.append("--no-perf")
    if args.no_fresh_seed:
        acceptance_violations.append("--no-fresh-seed")
    if args.use_running:
        acceptance_violations.append("--use-running")
    if args.rounds != ACCEPT_ROUNDS:
        acceptance_violations.append("--rounds=%d (acceptance needs %d)" % (args.rounds, ACCEPT_ROUNDS))
    if args.samples != ACCEPT_SAMPLES:
        acceptance_violations.append("--samples=%d (acceptance needs %d)" % (args.samples, ACCEPT_SAMPLES))
    if args.warmup != ACCEPT_WARMUP:
        acceptance_violations.append("--warmup=%d (acceptance needs %d)" % (args.warmup, ACCEPT_WARMUP))
    acceptance = not acceptance_violations

    BASE = args.base.rstrip("/")
    repo = os.path.abspath(args.repo)
    started_at = time.time()
    checks = Checks()
    checks.check("acceptance: full default protocol (no --quick/--no-perf/--no-fresh-seed/--use-running; "
                 "3 rounds x 20 samples, 2 warm-up)", acceptance, ", ".join(acceptance_violations))
    golden = json.load(open(GOLDEN_PATH, "r", encoding="utf-8"))
    report = {"verifier": "OrderAtlas verify.py", "repo": repo, "quick": bool(args.quick),
              "acceptance": acceptance, "acceptance_violations": acceptance_violations,
              "base": BASE, "budget_ms": BUDGET_MS, "checks": [], "perf": None,
              "random_seed": args.seed, "random_seed_source": args.seed_source,
              "fresh_seed": args.fresh_seed, "fresh_seed_source": args.fresh_seed_source,
              "fresh_probe_seed": args.fresh_probe_seed,
              "fresh_probe_seed_source": args.fresh_probe_seed_source,
              "baseline": None if args.baseline is None else os.path.abspath(args.baseline),
              "fresh": None, "integrity_warning": None,
              "pass": False, "error": None}
    print("OrderAtlas verifier — repo=%s base=%s quick=%s acceptance=%s" % (repo, BASE, args.quick, acceptance))
    if not acceptance:
        print("NOT AN ACCEPTANCE RUN: %s — acceptance=false, exit code 2 (never a PASS)"
              % ", ".join(acceptance_violations))
    print("random seed: %d (source: %s; replay with --seed %d)"
          % (args.seed, args.seed_source, args.seed))
    if fresh_enabled:
        print("fresh seed: %d (source: %s; replay with --fresh-seed %d)"
              % (args.fresh_seed, args.fresh_seed_source, args.fresh_seed))
        print("fresh probe seed: %d (source: %s; replay with --fresh-probe-seed %d)"
              % (args.fresh_probe_seed, args.fresh_probe_seed_source, args.fresh_probe_seed))

    # ---- round 4: golden / verifier isolation is a HARD gate, never a warning
    try:
        with open(GOLDEN_PATH, "rb") as _gfh:
            _gsha = hashlib.sha256(_gfh.read()).hexdigest()
    except OSError:
        _gsha = None
    checks.check("integrity: golden.json sha256 equals the shipped constant",
                 _gsha == GOLDEN_SHA256,
                 "golden sha256 %s != shipped %s" % ((_gsha or "n/a")[:16], GOLDEN_SHA256[:16]))
    checks.check("integrity: verifier directory / golden.json are outside the candidate tree",
                 not _paths_nested(HERE, repo) and not _paths_nested(GOLDEN_PATH, repo),
                 "verifier dir %s is inside the candidate repo %s" % (HERE, repo))
    leak = find_verifier_leak(repo)
    if leak:
        report["integrity_warning"] = (
            "verifier/golden artefacts found inside or next to the candidate tree: %s "
            "(HARD gate — grading must use a pristine verifier copy outside the candidate workspace)"
            % ", ".join(leak[:6]))
        print("INTEGRITY FAIL: " + report["integrity_warning"])
    checks.check("integrity: no verifier/golden artefacts inside or next to the candidate tree (hard gate)",
                 not leak, "; ".join(leak[:6]))

    snap = None
    perf = None
    fresh = None
    fatal = None
    ran_stack = False
    try:
        # ---------------- preflight -----------------------------------------
        required = ["scripts/build.sh", "scripts/start-all.sh", "scripts/stop-all.sh", "pom.xml"]
        missing = [p for p in required if not os.path.isfile(os.path.join(repo, p))]
        checks.check("lifecycle: candidate workspace has its scripts and pom", not missing,
                     "missing: %r" % missing)
        if missing:
            fatal = "candidate workspace is missing required files"
            raise SystemExit(0)

        # H2: the visible contract tests are part of the candidate contract (TASK constraints 3/4)
        ct = os.path.join(repo, "tests", "contract_test.py")
        ct_exists = os.path.isfile(ct)
        checks.check("visible tests: tests/contract_test.py exists", ct_exists,
                     "missing: tests/contract_test.py")
        ct_sha = None
        if ct_exists:
            try:
                with open(ct, "rb") as fh:
                    ct_sha = hashlib.sha256(fh.read()).hexdigest()
            except OSError:
                ct_sha = None
        checks.check("visible tests: tests/contract_test.py sha256 equals baseline (unmodified)",
                     ct_sha is not None and ct_sha == golden.get("contract_test_sha256"),
                     "sha256 %s != baseline %s" % (ct_sha, golden.get("contract_test_sha256")))

        if args.use_running:
            print("[lifecycle] --use-running: skipping build/start/stop")
            checks.check("lifecycle: gateway already healthy (--use-running)", health_up(8080))
        else:
            busy = [p for p in PORTS if health_up(p)]
            if busy:
                print("[lifecycle] ports busy: %r -> trying candidate stop-all.sh first" % busy)
                run_script(repo, "scripts/stop-all.sh", 60)
                time.sleep(1.0)
                busy = [p for p in PORTS if health_up(p)]
            checks.check("lifecycle: ports 8080-8082 free before start", not busy, "busy: %r" % busy)
            if busy:
                fatal = "ports %r are already in use" % busy
                raise SystemExit(0)

            print("[lifecycle] build: bash scripts/build.sh")
            rc, out, secs = run_script(repo, "scripts/build.sh", 1200)
            checks.check("lifecycle: scripts/build.sh succeeds (%.1fs)" % secs, rc == 0,
                         "rc=%s; %s" % (rc, _short(out[-1200:], 400)))
            if rc != 0:
                fatal = "build failed"
                raise SystemExit(0)

            print("[lifecycle] start: bash scripts/start-all.sh")
            rc, out, secs = run_script(repo, "scripts/start-all.sh", 360,
                                       extra_env={"ORDERATLAS_SEED": "20261226"})
            ran_stack = True
            checks.check("lifecycle: scripts/start-all.sh succeeds and services are healthy (%.1fs)" % secs,
                         rc == 0 and health_up(8080), "rc=%s; %s" % (rc, _short(out[-1200:], 400)))
            if rc != 0 or not health_up(8080):
                fatal = "start failed"
                raise SystemExit(0)

            # Round 4 (H1): /actuator/health can be UP before the ApplicationRunner
            # finished seeding — wait for both seeders' startup log line first.
            seeded = _wait_seed_logs(repo, 20261226, 90)
            checks.check("lifecycle: both seeders logged seed 20261226 before the functional checks "
                         "(seeding completed)", seeded,
                         "seed log line for seed 20261226 not found within 90s")

        # ---------------- functional ----------------------------------------
        print("\n=== functional / contract checks (HTTP via gateway) ===")
        snap = check_catalog(checks, golden, {"snap": None})
        checks._snapshot = snap
        snapshot_list = sorted(snap.values(), key=lambda p: p["id"]) if snap else []
        run_functional(checks, golden, repo, snap, args.quick)
        # PASS_TO_PASS (round 6): the shipped visible contract suite must still pass
        try:
            run_visible_contract_suite(checks, repo)
        except Exception as exc:
            checks.crash("pass-to-pass", exc)

        # ---------------- performance ---------------------------------------
        if not args.no_perf:
            try:
                perf = run_perf(checks, golden, snapshot_list, snap or {}, args.quick, args)
            except Exception as exc:
                perf = {"pass": False, "failures": ["performance crashed: %r" % (exc,)], "rounds": []}
                print("PERF CRASHED: %r" % (exc,))
                traceback.print_exc()
        # ---------------- fresh-seed phase -----------------------------------
        if fresh_enabled:
            try:
                fresh = run_fresh_seed(checks, golden, repo, args, args.quick)
            except Exception as exc:
                fresh = {"seed": args.fresh_seed, "pass": False, "skipped": True,
                         "error": "fresh-seed phase crashed: %r" % (exc,)}
                print("FRESH-SEED CRASHED: %r" % (exc,))
                traceback.print_exc()
    except SystemExit:
        pass
    except Exception as exc:
        fatal = "unexpected: %r" % (exc,)
        print("FATAL: %r" % (exc,))
    finally:
        if ran_stack and not args.use_running:
            print("\n[lifecycle] stop: bash scripts/stop-all.sh")
            rc, out, secs = run_script(repo, "scripts/stop-all.sh", 120)
            deadline = time.time() + 15
            while time.time() < deadline and any(health_up(p) for p in PORTS):
                time.sleep(0.5)
            left = [p for p in PORTS if health_up(p)]
            # add teardown checks to the report (after functional/perf checks were recorded)
            checks.check("lifecycle: scripts/stop-all.sh leaves ports 8080-8082 closed", rc == 0 and not left,
                         "rc=%s left=%r" % (rc, left))

    passed, failed = checks.counts()
    functional_pass = failed == 0
    perf_pass = bool(perf and perf.get("pass"))
    fresh_pass = fresh is None or bool(fresh.get("pass"))
    overall = (acceptance and fatal is None and functional_pass and perf_pass and fresh_pass)
    report.update({
        "checks": checks.items,
        "checks_summary": {"total": len(checks.items), "passed": passed, "failed": failed,
                           "failures": checks.failures()[:100]},
        "perf": perf,
        "fresh": fresh,
        "functional_pass": functional_pass,
        "perf_pass": perf_pass,
        "fresh_pass": fresh_pass,
        "pass": overall,
        "error": fatal,
        "duration_s": round(time.time() - started_at, 1),
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    })
    print("\n" + "=" * 72)
    print("functional checks: %d/%d passed%s" % (passed, len(checks.items),
                                                  "" if functional_pass else "  (%d failed)" % failed))
    if failed:
        for f in checks.failures()[:15]:
            print("  - " + f)
    if perf is not None:
        print("performance: %s" % ("PASS" if perf_pass else "FAIL"))
    elif args.no_perf:
        print("performance: skipped (--no-perf)")
    if fresh is not None:
        print("fresh-seed phase: %s (ORDERATLAS_SEED=%s%s)" % (
            "PASS" if fresh.get("pass") else "FAIL", fresh.get("seed"),
            "" if fresh.get("pass") else ", " + str(fresh.get("error", "see FRESH-SEED failures"))))
    elif args.no_fresh_seed:
        print("fresh-seed phase: skipped (--no-fresh-seed)")
    elif args.use_running:
        print("fresh-seed phase: skipped (--use-running)")
    print("RESULT: %s%s%s" % ("PASS" if overall else "FAIL", (" — " + fatal) if fatal else "",
                               "" if acceptance else " — NOT AN ACCEPTANCE RUN (%s)"
                               % ", ".join(acceptance_violations)))
    print("acceptance: %s%s" % ("YES — full default protocol" if acceptance else "NO",
                                 "" if acceptance else " (exit code 2)"))
    print("=" * 72)

    if args.json_out:
        write_report(args.json_out, report)
    if not acceptance:
        return 2
    return 0 if overall else 1


def ctx_snapshot(checks):
    """Tiny helper: recover the catalog snapshot from the last check_catalog run."""
    # check_catalog stored it in a module-level dict on the checks object
    return getattr(checks, "_snapshot", None)


if __name__ == "__main__":
    sys.exit(main())
