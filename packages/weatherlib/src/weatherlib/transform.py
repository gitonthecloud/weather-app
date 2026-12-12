"""
Convert between the weather API payload, Reading and a DynamoDB item.
Used by main pipeline to convert API payload to DynamoDB item.
"""

from collections.abc import Mapping
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from typing import Any

from .models import Reading, ValidationError


def _decimal(value: Any, field: str) -> Decimal:
  """Convert a value to Decimal, raising ValidationError if it fails."""
  try:
    # Use str() first to avoid underlying binary approximation.
    return Decimal(str(value))
  except InvalidOperation as exc:
    raise ValidationError(f"{field} is not a number: {value!r}") from exc


def reading_from_api_payload(payload: Mapping[str, Any]) -> Reading:
  """Build a validated Reading from the stored raw weather API response."""
  try:
    current = payload["current"]
    return Reading(
      city=payload["city"],
      observed_at=current["time"],
      temperature_c=_decimal(current["temperature_2m"], "temperature_2m"),
      humidity_pct=_decimal(current["relative_humidity_2m"], "relative_humidity_2m"),
      wind_kmh=_decimal(current["wind_speed_10m"], "wind_speed_10m"),
    )
  except KeyError as exc:
    raise ValidationError(f"payload is missing {exc}") from exc


def to_dynamodb_item(reading: Reading) -> dict[str, Any]:
  """Convert a Reading to be written to the DynamoDB table"""

  # Reading object contains Decimal attributes, don't convert them to float
  # because DynamoDB can accept Decimal type via boto3 resource API.
  return asdict(reading)