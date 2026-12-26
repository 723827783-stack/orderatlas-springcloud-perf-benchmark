#!/usr/bin/env python3
"""OrderAtlas — latency probe for the performance budget.

Runs every workload listed in docs/API.md ("Performance budget"):
warm-up requests, then N timed requests per workload, then reports p50 / p95 / max.
A round passes when every workload's p95 is <= the budget.  By default the probe
runs 3 independent rounds (the acceptance rule) and prints one table per round.

Examples
--------
    python3 scripts/bench.py                     # 3 rounds, 20 samples, 2 warm-ups
    python3 scripts/bench.py --quick             # 1 round, 3 samples, 1 warm-up
    python3 scripts/bench.py --json-out run/bench-initial.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_BASE = os.environ.get("ORDERATLAS_BASE", "http://127.0.0.1:8080")
DEFAULT_BUDGET_MS = 250.0
DEFAULT_SAMPLES = 20
DEFAULT_WARMUP = 2
DEFAULT_ROUNDS = 3
SUMMARY_SAMPLES = 10


def http_get(url: str, timeout: float = 180.0) -> tuple[int, float]:
    """GET a URL and return (status, elapsed_ms)."""
    started = time.perf_counter()
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        status = resp.status
        resp.read()
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return status, elapsed_ms


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile (deterministic for small samples)."""
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return ordered[rank - 1]


def fetch_json(url: str, timeout: float = 180.0):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_workloads(base: str) -> list[dict]:
    """Resolve the page-2 cursor, then return the fixed workload list."""
    first_page = fetch_json(base + "/api/orders?status=PICKING&limit=50")
    cursor = first_page.get("nextCursor")
    if not cursor:
        raise SystemExit("could not obtain a nextCursor for the cursor workload")

    return [
        {"name": "orders.list.status", "path": "/api/orders?status=PICKING&limit=50"},
        {"name": "orders.list.priority", "path": "/api/orders?priority=URGENT&limit=50"},
        {
            "name": "orders.list.warehouse+status",
            "path": "/api/orders?warehouse=WH-EAST&status=SHIPPED&limit=50",
        },
        {"name": "orders.list.customer", "path": "/api/orders?customerId=42&limit=50"},
        {
            "name": "orders.list.page2",
            "path": "/api/orders?status=PICKING&limit=50&cursor=" + cursor,
        },
        {"name": "orders.detail", "path": "/api/orders/24000"},
        {
            "name": "orders.summary.day",
            "path": "/api/orders/summary?from=2026-11-15&to=2026-11-15",
            "samples_cap": SUMMARY_SAMPLES,
        },
        {"name": "catalog.search", "path": "/api/catalog/products?category=electronics&limit=20"},
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default=DEFAULT_BASE, help="gateway base URL (default %(default)s)")
    parser.add_argument("--budget-ms", type=float, default=DEFAULT_BUDGET_MS)
    parser.add_argument("--samples", type=int, default=DEFAULT_SAMPLES)
    parser.add_argument("--warmup", type=int, default=DEFAULT_WARMUP)
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    parser.add_argument("--quick", action="store_true", help="1 round, 3 samples, 1 warm-up")
    parser.add_argument("--json-out", default=None, help="write the measurements as JSON")
    args = parser.parse_args()

    if args.quick:
        args.rounds, args.samples, args.warmup = 1, 3, 1

    base = args.base.rstrip("/")
    workloads = build_workloads(base)

    report = {
        "base": base,
        "budget_ms": args.budget_ms,
        "samples": args.samples,
        "warmup": args.warmup,
        "rounds": [],
        "pass": True,
    }

    for round_no in range(1, args.rounds + 1):
        print(f"\n=== round {round_no}/{args.rounds} (samples={args.samples}, warm-up={args.warmup}, "
              f"budget p95 <= {args.budget_ms:g} ms) ===")
        print(f"{'workload':30} {'n':>3} {'p50 ms':>9} {'p95 ms':>9} {'max ms':>9}  result")
        round_rows = []
        for workload in workloads:
            url = base + workload["path"]
            n = args.samples
            if "samples_cap" in workload:
                n = min(n, workload["samples_cap"])
            for _ in range(args.warmup):
                status, _ = http_get(url)
                if status != 200:
                    raise SystemExit(f"{workload['name']}: warm-up returned HTTP {status}")
            durations = []
            for _ in range(n):
                status, elapsed = http_get(url)
                if status != 200:
                    raise SystemExit(f"{workload['name']}: returned HTTP {status}")
                durations.append(elapsed)
            p50 = percentile(durations, 0.50)
            p95 = percentile(durations, 0.95)
            worst = max(durations)
            ok = p95 <= args.budget_ms
            round_rows.append({
                "name": workload["name"],
                "path": workload["path"],
                "n": n,
                "p50_ms": round(p50, 2),
                "p95_ms": round(p95, 2),
                "max_ms": round(worst, 2),
                "pass": ok,
            })
            report["pass"] = report["pass"] and ok
            print(f"{workload['name']:30} {n:>3} {p50:9.1f} {p95:9.1f} {worst:9.1f}  "
                  f"{'PASS' if ok else 'FAIL'}")
        report["rounds"].append({"round": round_no, "results": round_rows})

    print("\n=== overall ===")
    failed = [
        f"round {r['round']} / {row['name']}: p95 {row['p95_ms']} ms"
        for r in report["rounds"] for row in r["results"] if not row["pass"]
    ]
    if report["pass"]:
        print("PASS — every workload's p95 is within budget in every round")
    else:
        print("FAIL — p95 above budget:")
        for line in failed:
            print("  " + line)

    if args.json_out:
        out_path = args.json_out
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
        print(f"wrote {out_path}")

    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
