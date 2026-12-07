import csv
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
QUALITY = ROOT / "quality"
CASE_FILE = QUALITY / "zentao" / "vehicle_control_testcases.csv"
COLLECTION_FILE = (
    QUALITY
    / "postman"
    / "JMC-Vehicle-Control.postman_collection.json"
)


def load_cases():
    with CASE_FILE.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def flatten_postman_items(items):
    for item in items:
        if "item" in item:
            yield from flatten_postman_items(item["item"])
        else:
            yield item


def test_quality_catalog_contains_meaningful_case_volume():
    cases = load_cases()

    assert len(cases) >= 60
    assert {case["用例类型"] for case in cases} >= {
        "功能测试",
        "接口测试",
        "安全相关",
    }


def test_case_ids_and_titles_are_unique():
    cases = load_cases()
    case_ids = [case["用例编号"] for case in cases]
    titles = [case["用例标题"] for case in cases]

    assert len(case_ids) == len(set(case_ids))
    assert len(titles) == len(set(titles))


def test_every_requirement_has_traceable_cases():
    requirements_text = (QUALITY / "requirements.md").read_text(
        encoding="utf-8"
    )
    requirement_ids = set(
        re.findall(r"REQ-[A-Z]+-\d{3}", requirements_text)
    )
    traced_ids = {case["相关需求"] for case in load_cases()}

    assert requirement_ids
    assert traced_ids == requirement_ids


def test_zentao_steps_and_expected_results_align():
    for case in load_cases():
        steps = re.findall(r"(?m)^\d+\.", case["步骤"])
        expected = re.findall(r"(?m)^\d+\.", case["预期"])

        assert len(steps) == len(expected) == 3, case["用例编号"]
        assert case["前置条件"].strip()
        assert case["优先级"] in {"P0", "P1", "P2"}


def test_quality_metrics_match_generated_catalog():
    metrics = json.loads(
        (QUALITY / "quality_metrics.json").read_text(encoding="utf-8")
    )

    assert metrics["manual_test_cases"] == len(load_cases())
    assert metrics["requirements"] == 12
    assert metrics["defect_practice_records"] == 11


def test_defects_link_to_existing_requirements_and_cases():
    cases = load_cases()
    case_ids = {case["用例编号"] for case in cases}
    requirement_ids = {case["相关需求"] for case in cases}
    trace_file = QUALITY / "defects" / "defect_traceability.csv"

    with trace_file.open(encoding="utf-8-sig", newline="") as file:
        defects = list(csv.DictReader(file))

    assert len(defects) == 11
    assert len({defect["缺陷编号"] for defect in defects}) == 11
    for defect in defects:
        assert defect["关联需求"] in requirement_ids
        assert defect["发现用例"] in case_ids
        assert all(
            regression_id in case_ids
            for regression_id in defect["回归用例"].split(",")
        )
        assert defect["当前状态"] in {"已关闭", "已验证", "已解决"}


def test_postman_collection_has_requests_and_assertions():
    collection = json.loads(COLLECTION_FILE.read_text(encoding="utf-8"))
    requests = list(flatten_postman_items(collection["item"]))
    scripts = [
        line
        for request in requests
        for event in request.get("event", [])
        if event.get("listen") == "test"
        for line in event["script"].get("exec", [])
    ]

    assert len(requests) >= 10
    assert sum("pm.test(" in line for line in scripts) >= 20
    assert all("request" in item for item in requests)


def test_postman_assets_do_not_contain_secrets():
    content = COLLECTION_FILE.read_text(encoding="utf-8").lower()

    assert "postman_api_key" not in content
    assert "bearer " not in content
    assert "password" not in content
