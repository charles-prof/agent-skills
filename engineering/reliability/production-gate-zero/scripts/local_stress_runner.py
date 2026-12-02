#!/usr/bin/env python3
"""
Gate 0 Local-Only Concurrent Stress Test Runner
Strict safety guard: hard-aborts if target host is not localhost, 127.0.0.1, ::1, or *.test.
"""

import argparse
import concurrent.futures
import math
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_local_target(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    if host not in ALLOWED_HOSTS and not host.endswith(".test") and not host.endswith(".local"):
        raise PermissionError(
            f"SAFETY BLOCK: Refusing to stress-test non-local host '{host}'. "
            "Gate 0 stress tests may ONLY target localhost, 127.0.0.1, ::1, *.test, or *.local."
        )
    return parsed


def hit_endpoint(url: str, timeout: float) -> tuple[int, float, str]:
    start = time.perf_counter()
    req = urllib.request.Request(url, headers={"User-Agent": "Gate0-LocalStress/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
            return resp.status, (time.perf_counter() - start) * 1000.0, ""
    except urllib.error.HTTPError as e:
        return e.code, (time.perf_counter() - start) * 1000.0, str(e)
    except Exception as e:
        return 0, (time.perf_counter() - start) * 1000.0, str(e)


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def main():
    parser = argparse.ArgumentParser(description="Gate 0 Local-Only Concurrent Stress Runner")
    parser.add_argument("--url", required=True, help="Local staging URL to test (must be localhost/127.0.0.1/*.test)")
    parser.add_argument("--requests", type=int, default=100, help="Total requests to send")
    parser.add_argument("--concurrency", type=int, default=10, help="Concurrent worker threads")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout in seconds")
    parser.add_argument("--max-p95-ms", type=float, default=500.0, help="Fail gate if p95 latency exceeds threshold")
    args = parser.parse_args()

    try:
        validate_local_target(args.url)
    except Exception as exc:
        print(f"ABORTED: {exc}", file=sys.stderr)
        sys.exit(2)

    latencies = []
    status_counts = {}
    errors = []

    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(hit_endpoint, args.url, args.timeout) for _ in range(args.requests)]
        for fut in concurrent.futures.as_completed(futures):
            code, ms, err = fut.result()
            latencies.append(ms)
            status_counts[code] = status_counts.get(code, 0) + 1
            if code == 0 or code >= 500:
                errors.append(f"HTTP {code}: {err}")
    wall_s = time.perf_counter() - t0

    latencies.sort()
    p50 = percentile(latencies, 50)
    p95 = percentile(latencies, 95)
    p99 = percentile(latencies, 99)
    avg = statistics.mean(latencies) if latencies else 0.0

    print(f"Target: {args.url}")
    print(f"Requests: {args.requests} | Concurrency: {args.concurrency} | Elapsed: {wall_s:.2f}s | RPS: {args.requests / max(wall_s, 0.001):.1f}")
    print(f"Status Codes: {status_counts}")
    print(f"Latency (ms): avg={avg:.1f} p50={p50:.1f} p95={p95:.1f} p99={p99:.1f}")
    print(f"5xx / Connection Errors: {len(errors)}")

    if errors or p95 > args.max_p95_ms:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
