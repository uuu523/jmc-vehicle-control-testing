import argparse
import csv
import json
from pathlib import Path


def load_aggregate(stats_file):
    with Path(stats_file).open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    for row in rows:
        if row.get("Name") in {"Aggregated", "Aggregate"}:
            return row
    raise ValueError("Locust aggregate row not found")


def evaluate(row, max_p95_ms, max_failure_rate, min_requests):
    requests = int(row["Request Count"])
    failures = int(row["Failure Count"])
    p95_ms = float(row["95%"])
    failure_rate = failures / requests if requests else 1.0

    checks = {
        "minimum_requests": requests >= min_requests,
        "p95_latency": p95_ms <= max_p95_ms,
        "failure_rate": failure_rate <= max_failure_rate,
    }
    return {
        "passed": all(checks.values()),
        "requests": requests,
        "failures": failures,
        "failure_rate": round(failure_rate, 6),
        "p95_ms": p95_ms,
        "thresholds": {
            "min_requests": min_requests,
            "max_p95_ms": max_p95_ms,
            "max_failure_rate": max_failure_rate,
        },
        "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stats_file")
    parser.add_argument("--max-p95-ms", type=float, default=1000)
    parser.add_argument("--max-failure-rate", type=float, default=0.01)
    parser.add_argument("--min-requests", type=int, default=20)
    parser.add_argument(
        "--output",
        default="reports/performance/performance-gate.json",
    )
    args = parser.parse_args()

    result = evaluate(
        load_aggregate(args.stats_file),
        args.max_p95_ms,
        args.max_failure_rate,
        args.min_requests,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not result["passed"]:
        raise SystemExit("Performance quality gate failed")


if __name__ == "__main__":
    main()
