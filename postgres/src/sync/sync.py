"""
Copy new/changed DynamoDB readings into PostgreSQL (idempotent upsert).
"""

import logging
import os

import boto3
import psycopg
from boto3.dynamodb.types import TypeDeserializer
from weatherlib.mapping import UPSERT_SQL, row_from_stream_record

logging.basicConfig()
log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_deserializer = TypeDeserializer()
_rds = boto3.client("rds")
_conn = None


def _connect():
    """Reuse existing connection; IAM auth token as password."""
    global _conn
    if _conn is not None and not _conn.closed:
        return _conn
    host = os.environ["DB_HOST"]
    user = os.environ["DB_USER"]

    # creates IAM auth token locally which signs a request without making any network call,
    # so no AWS endpoint is needed.
    token = _rds.generate_db_auth_token(DBHostname=host, Port=5432, DBUsername=user)
    _conn = psycopg.connect(
        host=host, port=5432, dbname=os.environ["DB_NAME"], user=user,
        password=token, sslmode="require", connect_timeout=5,
    )
    return _conn


def _to_row(record):
    # the inputs are DynamoDB Streams in NEW_IMAGE format, as per template definition
    item = {k: _deserializer.deserialize(v) for k, v in record["dynamodb"]["NewImage"].items()}
    return tuple(item.get(c) for c in _ALL)


def handler(event, context):
    rows = [row_from_stream_record(r) for r in event["Records"] if r["eventName"] in ("INSERT", "MODIFY")]
    if not rows:
        return
    conn = _connect()
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(UPSERT_SQL, rows)
    except Exception:
        # Drop the connection so the retry opens a fresh one, then let Lambda
        # retry/bisect the batch and route it to the failure queue if needed.
        conn.close()
        raise
    log.info("upserted %d rows", len(rows))