"""The Reading data model and its validation rules."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


class ValidationError(ValueError):
    """Raised when a reading is missing data or has an implausible value."""

@dataclass(frozen=True)
class Reading:
    city: str
    observed_at: str  # ISO 8601, UTC, as supplied by the weather API
    temperature_c: Decimal
    humidity_pct: Decimal
    wind_kmh: Decimal

    def __post_init__(self) -> None:
        if not self.city or not self.city.strip():
            raise ValidationError("city must not be empty")
        try:
            datetime.fromisoformat(self.observed_at)
        except (TypeError, ValueError) as exc:
            # !r means use repr(), useful for making whitespace, quotes and special characters visible
            raise ValidationError(f"observed_at is not ISO 8601: {self.observed_at!r}") from exc

        if not Decimal("-90") <= self.temperature_c <= Decimal("60"):
            # The lowest temperature ever recorded on Earth is -89.2°C, and the highest is 56.7°C.
            # This range check is based on this with a small buffer to account for potential measurement errors
            # or extreme weather events.
            # This is a design choice. If "bad" data must be stored, adjust this rule accordingly.
            raise ValidationError(f"temperature_c out of range: {self.temperature_c}")

        if not Decimal("0") <= self.humidity_pct <= Decimal("100"):
            # Humidity is a percentage, so it must be between 0 and 100.
            raise ValidationError(f"humidity_pct out of range: {self.humidity_pct}")

        if self.wind_kmh < 0:
            # Wind speed cannot be negative.
            raise ValidationError(f"wind_kmh must not be negative: {self.wind_kmh}")
