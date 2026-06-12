import argparse
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError, URLError


DEFAULT_TARGET = "http://localhost:5000"
DEFAULT_DB = "passwords.db"


def http_request(method, url, payload=None, timeout=3):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url, data=data, headers=headers, method=method)
    started = time.perf_counter()
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            status = resp.status
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    except URLError as exc:
        return {
            "ok": False,
            "status": 0,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": str(exc.reason),
        }

    return {
        "ok": 200 <= status < 500,
        "status": status,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        "body_sample": body[:120],
    }


def build_request(target, attack_type):
    target = target.rstrip("/")
    if attack_type == "sql":
        payload = "' OR '1'='1"
        return "GET", f"{target}/search?{parse.urlencode({'q': payload})}", None
    if attack_type == "xss":
        return "POST", f"{target}/feedback", {"content": "<script>alert(1)</script>"}
    if attack_type == "brute_force":
        return "POST", f"{target}/login", {"username": "admin", "password": "admin123"}
    if attack_type == "padding_oracle":
        return "POST", f"{target}/crypto_check", {"token": "00112233445566778899aabbccddeeff"}
    raise ValueError(f"Unsupported attack type: {attack_type}")


def count_attack_logs(db_path):
    path = Path(db_path)
    if not path.exists():
        return None
    try:
        with sqlite3.connect(path) as conn:
            return conn.execute("SELECT COUNT(*) FROM attack_logs").fetchone()[0]
    except sqlite3.Error:
        return None


def main():
    parser = argparse.ArgumentParser(description="Run concurrent requests for paper experiment evidence.")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Target base URL, default: http://localhost:5000")
    parser.add_argument("--attack", default="sql", choices=["sql", "xss", "brute_force", "padding_oracle"])
    parser.add_argument("--requests", type=int, default=1000, help="Total request count.")
    parser.add_argument("--workers", type=int, default=20, help="Concurrent worker count.")
    parser.add_argument("--db", default=DEFAULT_DB, help="Optional SQLite db path for before/after count.")
    parser.add_argument("--output", default="outputs/stress_result.json", help="Output JSON path.")
    args = parser.parse_args()

    method, url, payload = build_request(args.target, args.attack)
    before_count = count_attack_logs(args.db)
    started = time.perf_counter()
    results = []

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(http_request, method, url, payload) for _ in range(args.requests)]
        for future in as_completed(futures):
            results.append(future.result())

    total_elapsed = time.perf_counter() - started
    after_count = count_attack_logs(args.db)
    status_counts = {}
    for item in results:
        status_counts[str(item["status"])] = status_counts.get(str(item["status"]), 0) + 1

    successful_http = sum(1 for item in results if item["ok"])
    failed_http = args.requests - successful_http
    latencies = sorted(item["elapsed_ms"] for item in results)
    persisted_delta = None
    loss_rate = None
    if before_count is not None and after_count is not None:
        persisted_delta = max(after_count - before_count, 0)
        loss_rate = round((args.requests - persisted_delta) / args.requests * 100, 2)

    report = {
        "target": args.target,
        "attack": args.attack,
        "requests": args.requests,
        "workers": args.workers,
        "total_elapsed_sec": round(total_elapsed, 3),
        "throughput_req_per_sec": round(args.requests / total_elapsed, 2) if total_elapsed else 0,
        "successful_http": successful_http,
        "failed_http": failed_http,
        "status_counts": status_counts,
        "latency_ms": {
            "min": latencies[0] if latencies else 0,
            "avg": round(sum(latencies) / len(latencies), 2) if latencies else 0,
            "p95": latencies[int(len(latencies) * 0.95) - 1] if latencies else 0,
            "max": latencies[-1] if latencies else 0,
        },
        "db_before": before_count,
        "db_after": after_count,
        "persisted_delta": persisted_delta,
        "loss_rate_percent": loss_rate,
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
