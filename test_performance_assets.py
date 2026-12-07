import csv

import pytest

from scripts.check_performance import evaluate, load_aggregate


def aggregate_row(requests="100", failures="0", p95="120"):
    return {
        "Request Count": requests,
        "Failure Count": failures,
        "95%": p95,
    }


def test_performance_gate_passes_healthy_baseline():
    result = evaluate(aggregate_row(), 1000, 0.01, 20)

    assert result["passed"] is True
    assert result["checks"] == {
        "minimum_requests": True,
        "p95_latency": True,
        "failure_rate": True,
    }


@pytest.mark.parametrize(
    "row, failed_check",
    [
        (aggregate_row(requests="10"), "minimum_requests"),
        (aggregate_row(p95="1200"), "p95_latency"),
        (aggregate_row(failures="2"), "failure_rate"),
    ],
)
def test_performance_gate_rejects_threshold_violation(row, failed_check):
    result = evaluate(row, 1000, 0.01, 20)

    assert result["passed"] is False
    assert result["checks"][failed_check] is False


def test_load_aggregate_reads_locust_csv(tmp_path):
    stats_file = tmp_path / "locust_stats.csv"
    with stats_file.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["Name", "Request Count", "Failure Count", "95%"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Name": "GET /health",
                "Request Count": "5",
                "Failure Count": "0",
                "95%": "20",
            }
        )
        writer.writerow(
            {
                "Name": "Aggregated",
                "Request Count": "50",
                "Failure Count": "0",
                "95%": "80",
            }
        )

    assert load_aggregate(stats_file)["Request Count"] == "50"
