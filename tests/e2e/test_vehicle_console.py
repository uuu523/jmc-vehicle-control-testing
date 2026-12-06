import os
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect


BASE_URL = os.getenv("E2E_BASE_URL", "http://127.0.0.1:8000")
REPORT_DIR = Path("reports/playwright")


def require_live_service():
    try:
        with urlopen(f"{BASE_URL}/health", timeout=2) as response:
            if response.status != 200:
                pytest.skip(f"E2E service returned HTTP {response.status}")
    except (OSError, URLError) as error:
        pytest.skip(f"E2E service is not running: {error}")


@pytest.mark.e2e
def test_unlock_and_lock_from_vehicle_console(browser):
    require_live_service()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    har_path = REPORT_DIR / "vehicle-console.har"

    context = browser.new_context(record_har_path=har_path)
    page = context.new_page()

    try:
        page.goto(f"{BASE_URL}/console")
        expect(page).to_have_title("JMC 远程车控测试台")

        page.get_by_role("button", name="远程解锁").click()
        expect(page.get_by_role("status")).to_have_text(
            "解锁成功",
            timeout=10_000,
        )
        expect(page.locator("#door-status")).to_have_text("已解锁")

        request_id = page.locator("#request-id").inner_text()
        assert request_id.startswith("e2e-unlock-")

        page.get_by_role("button", name="远程上锁").click()
        expect(page.get_by_role("status")).to_have_text(
            "上锁成功",
            timeout=10_000,
        )
        expect(page.locator("#door-status")).to_have_text("已上锁")
        assert page.locator("#request-id").inner_text().startswith(
            "e2e-lock-"
        )
    finally:
        context.close()

    assert har_path.exists()
    assert har_path.stat().st_size > 0


@pytest.mark.e2e
def test_console_shows_cloud_failure_without_false_success(browser):
    require_live_service()
    context = browser.new_context()
    page = context.new_page()

    def reject_command(route):
        route.fulfill(
            status=503,
            content_type="application/json",
            body='{"detail":"MQTT publish failed"}',
        )

    try:
        page.route("**/vehicles/JMC-001/commands/unlock", reject_command)
        page.goto(f"{BASE_URL}/console")

        expect(page.locator("#command-status")).to_have_text("未执行")
        expect(page.locator("#door-status")).to_have_text("未知")
        expect(page.get_by_role("button", name="远程解锁")).to_be_enabled()

        page.get_by_role("button", name="远程解锁").click()

        expect(page.get_by_role("status")).to_contain_text("HTTP 503")
        expect(page.locator("#command-status")).to_have_text("failed")
        expect(page.locator("#door-status")).to_have_text("未知")
    finally:
        context.close()
