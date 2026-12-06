import sys
import time
import urllib.request


def wait_for_http(url, timeout_seconds=20):
    deadline = time.monotonic() + timeout_seconds
    last_error = None

    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if 200 <= response.status < 300:
                    return
        except Exception as error:  # readiness probe reports final cause
            last_error = error
        time.sleep(0.5)

    raise TimeoutError(
        f"HTTP readiness timeout for {url}: {last_error}"
    )


if __name__ == "__main__":
    target_url = sys.argv[1]
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    wait_for_http(target_url, timeout)
