from decimal import Decimal

import dataclasses
import pytest

from weatherlib.models import Reading, ValidationError
# from ..src.models import Reading, ValidationError


def make(**overrides):
    values = dict(city="Perth", observed_at="2026-12-08T10:15",
                  temperature_c=Decimal("25"), humidity_pct=Decimal("50"), wind_kmh=Decimal("12"))
    values.update(overrides)
    return Reading(**values)


def test_valid_reading_is_accepted():
    assert make().city == "Perth"


@pytest.mark.parametrize("overrides", [
    {"city": ""},
    {"city": "   "},
    {"observed_at": "not a time"},
    {"temperature_c": Decimal("200")},
    {"humidity_pct": Decimal("101")},
    {"humidity_pct": Decimal("-1")},
    {"wind_kmh": Decimal("-0.1")},
])
def test_invalid_readings_are_rejected(overrides):
    with pytest.raises(ValidationError):
        make(**overrides)


def test_reading_is_immutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        make().city = "Sydney"
