"""Map DynamoDB readings to PostgreSQL rows."""

from collections.abc import Mapping
from typing import Any

KEY_COLUMNS = ("city", "observed_at")
VALUE_COLUMNS = ("humidity_pct", "temperature_c", "wind_kmh")
ALL_COLUMNS = KEY_COLUMNS + VALUE_COLUMNS

UPSERT_SQL = (
    f"INSERT INTO weather_observation ({', '.join(ALL_COLUMNS)}) "
    f"VALUES ({', '.join(['%s'] * len(ALL_COLUMNS))}) "
    f"ON CONFLICT ({', '.join(KEY_COLUMNS)}) DO UPDATE SET "
    + ", ".join(f"{c} = EXCLUDED.{c}" for c in VALUE_COLUMNS)
)

_deserializer = None


def row_from_item(item: Mapping[str, Any]) -> tuple:
    """A plain item (already Python types) to a PostgreSQL row in ALL_COLUMNS order."""
    return tuple(item.get(c) for c in ALL_COLUMNS)


def row_from_stream_record(record: Mapping[str, Any]) -> tuple:
    """A DynamoDB stream record (DynamoDB JSON NewImage) to a PostgreSQL row.

    Needs boto3's dynamodb; the Lambda runtime already provides it.
    """
    global _deserializer
    if _deserializer is None:
        try:
            from boto3.dynamodb.types import TypeDeserializer
        except ImportError as exc:
            raise ImportError(
                "row_from_stream_record needs boto3: pip install weatherlib[dynamodb]"
            ) from exc
        _deserializer = TypeDeserializer()
    image = record["dynamodb"]["NewImage"]
    item = {name: _deserializer.deserialize(value) for name, value in image.items()}
    return row_from_item(item)