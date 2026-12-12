from decimal import Decimal

from weatherlib.mapping import ALL_COLUMNS, UPSERT_SQL, row_from_item, row_from_stream_record
# from ..src.mapping import ALL_COLUMNS, UPSERT_SQL, row_from_item, row_from_stream_record

STREAM_RECORD = {
    "eventName": "INSERT",
    "dynamodb": {
        "NewImage": {
            "city": {"S": "Sydney"},
            "observed_at": {"S": "2026-12-08T10:15"},
            "humidity_pct": {"N": "70"},
            "temperature_c": {"N": "22.5"},
            "wind_kmh": {"N": "8.2"},
        }
    },
}


def test_stream_record_becomes_row_in_column_order():
    row = row_from_stream_record(STREAM_RECORD)
    assert row == ("Sydney", "2026-12-08T10:15", Decimal("70"), Decimal("22.5"), Decimal("8.2"))
    assert len(row) == len(ALL_COLUMNS)


def test_missing_attribute_becomes_none():
    assert row_from_item({"city": "Perth", "observed_at": "2026-12-08T10:15"}) == (
        "Perth", "2026-12-08T10:15", None, None, None)


def test_upsert_sql_is_idempotent_on_the_primary_key():
    assert "ON CONFLICT (city, observed_at) DO UPDATE" in UPSERT_SQL
    assert UPSERT_SQL.count("%s") == len(ALL_COLUMNS)
