"""
One-off: connect to database using admin account and create the app DB user (with IAM DB Auth) and the schema.
IAM DB Auth allows the app DB user to connect to the database without storing password in code.

This script should be invoked manually with {"master_password": "..."} so the password is never stored
in the function's configuration.
"""

import os
import psycopg


def handler(event, context):
    app_user = os.environ["DB_USER"]
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path) as f:
        schema_sql = f.read()

    with psycopg.connect(
        host=os.environ["DB_HOST"], port=5432, dbname=os.environ["DB_NAME"],
        user=os.environ["MASTER_USER"], password=event["master_password"],
        sslmode="require", connect_timeout=10, autocommit=True,
    ) as conn:
        conn.execute(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{app_user}') "
            f"THEN CREATE USER {app_user}; END IF; END $$"
        )
        conn.execute(f"GRANT rds_iam TO {app_user}")
        conn.execute(schema_sql)
        conn.execute(f"GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO {app_user}")
    return {"status": "ok"}
