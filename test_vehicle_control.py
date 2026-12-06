import pytest

from vehicle_control import validate_control_password


@pytest.mark.parametrize(
    "password, expected",
    [
        pytest.param("123456", True, id="six-ascii-digits"),
        pytest.param("12345", False, id="too-short"),
        pytest.param("1234567", False, id="too-long"),
        pytest.param("12345q", False, id="contains-letter"),
        pytest.param("", False, id="empty"),
        pytest.param("000001", True, id="leading-zero"),
        pytest.param("12 456", False, id="contains-space"),
        pytest.param("１２３４５６", False, id="full-width-digits"),
        pytest.param(None, False, id="null"),
        pytest.param(123456, False, id="integer"),
    ],
)
def test_validate_control_password(password, expected):
    actual = validate_control_password(password)

    assert actual is expected
