"""
Run a read-only SQL query against the private database and return the rows.

Invoke with {"sql": "SELECT ..."}. The database is not reachable from the
internet, so this is the way to inspect the schema and run queries.
Runs in a READ ONLY transaction with a 10 second timeout and returns at most
MAX_ROWS rows.
"""
import json
import logging
import os

import boto3
import psycopg

logging.basicConfig()
log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

MAX_ROWS = 200

_rds = boto3.client("rds")
_conn = None


def _connect():
    global _conn
    if _conn is not None and not _conn.closed:
        return _conn
    host = os.environ["DB_HOST"]
    user = os.environ["DB_USER"]
    token = _rds.generate_db_auth_token(DBHostname=host, Port=5432, DBUsername=user)
    _conn = psycopg.connect(
        host=host, port=5432, dbname=os.environ["DB_NAME"], user=user,
        password=token, sslmode="require", connect_timeout=5,
    )
    return _conn


def handler(event, context):
    sql = (event or {}).get("sql")
    if not sql:
        raise ValueError('payload must look like {"sql": "SELECT ..."}')
    conn = _connect()
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("SET LOCAL statement_timeout = '10s'")
                cur.execute(sql)
                if cur.description is None:
                    return {"columns": [], "rows": []}
                columns = [d.name for d in cur.description]
                rows = cur.fetchmany(MAX_ROWS)
    except Exception:
        conn.close()
        raise
    # default=str makes Decimal and datetime values JSON-friendly
    return {"columns": columns, "rows": json.loads(json.dumps(rows, default=str))}
