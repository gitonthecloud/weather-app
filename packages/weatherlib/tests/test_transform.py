from decimal import Decimal

import pytest

from weatherlib.transform import Reading, ValidationError, reading_from_api_payload, to_dynamodb_item
# from ..src.transform import Reading, ValidationError, reading_from_api_payload, to_dynamodb_item

PAYLOAD = {
    "city": "Melbourne",
    "current": {
        "time": "2026-12-08T10:15",
        "temperature_2m": 18.4,
        "relative_humidity_2m": 64,
        "wind_speed_10m": 10.3,
    },
}


def test_payload_becomes_reading():
    reading = reading_from_api_payload(PAYLOAD)
    assert reading == Reading("Melbourne", "2026-12-08T10:15",
                              Decimal("18.4"), Decimal("64"), Decimal("10.3"))


def test_floats_do_not_carry_binary_noise():
    reading = reading_from_api_payload(PAYLOAD)
    assert str(reading.temperature_c) == "18.4"


def test_dynamodb_item_has_expected_keys():
    item = to_dynamodb_item(reading_from_api_payload(PAYLOAD))
    assert set(item) == {"city", "observed_at", "temperature_c", "humidity_pct", "wind_kmh"}
    assert item["temperature_c"] == Decimal("18.4")


@pytest.mark.parametrize("broken", [
    {"city": "Melbourne"},                                           # no 'current'
    {"city": "Melbourne", "current": {"time": "2026-12-08T10:15"}},  # missing measurements
])
def test_missing_fields_raise_validation_error(broken):
    with pytest.raises(ValidationError):
        reading_from_api_payload(broken)


def test_non_numeric_value_raises_validation_error():
    bad = {**PAYLOAD, "current": {**PAYLOAD["current"], "temperature_2m": "warm"}}
    with pytest.raises(ValidationError):
        reading_from_api_payload(bad)
