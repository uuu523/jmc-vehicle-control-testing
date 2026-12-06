import pytest

from scripts.assert_trace_correlation import read_log_text


@pytest.mark.parametrize("encoding", ["utf-8", "gb18030", "utf-16"])
def test_backend_log_supports_common_ci_and_windows_encodings(
    tmp_path,
    encoding,
):
    log_file = tmp_path / "api.log"
    expected = "request_id=e2e-001 event=http_response 状态=成功"
    log_file.write_bytes(expected.encode(encoding))

    assert read_log_text(log_file) == expected
