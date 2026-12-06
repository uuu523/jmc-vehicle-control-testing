import json
import sys
from pathlib import Path


def header_value(headers, name):
    target = name.lower()
    for header in headers:
        if header["name"].lower() == target:
            return header["value"]
    return None


def read_log_text(log_path):
    data = Path(log_path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")

    for encoding in ("utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def main(har_file, log_file):
    har_path = Path(har_file)
    log_path = Path(log_file)
    har = json.loads(har_path.read_text(encoding="utf-8"))
    log_text = read_log_text(log_path)

    correlations = []
    for entry in har["log"]["entries"]:
        request_id = header_value(
            entry["request"].get("headers", []),
            "X-Request-ID",
        )
        if not request_id or not request_id.startswith("e2e-"):
            continue
        response_id = header_value(
            entry["response"].get("headers", []),
            "X-Request-ID",
        )
        correlations.append(
            {
                "request_id": request_id,
                "method": entry["request"]["method"],
                "url": entry["request"]["url"],
                "status": entry["response"]["status"],
                "response_id_matches": response_id == request_id,
                "found_in_backend_log": (
                    f"request_id={request_id}" in log_text
                ),
            }
        )

    if not correlations:
        raise SystemExit("No e2e X-Request-ID found in HAR capture")

    failures = [
        item
        for item in correlations
        if not item["response_id_matches"]
        or not item["found_in_backend_log"]
    ]

    output_path = har_path.with_name("trace-correlation.json")
    output_path.write_text(
        json.dumps(correlations, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"Verified {len(correlations)} captured requests; "
        f"report: {output_path}"
    )

    if failures:
        raise SystemExit(
            "HAR/backend-log correlation failed: "
            + json.dumps(failures, ensure_ascii=False)
        )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: python scripts/assert_trace_correlation.py "
            "<capture.har> <backend.log>"
        )
    main(sys.argv[1], sys.argv[2])
