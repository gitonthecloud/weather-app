"""
One-off backfill: copy existing DynamoDB readings into PostgreSQL.

Scans the readings table and passes each page to SyncFunction as a constructed
DynamoDB-stream event, so the same idempotent upsert is used as for live data.
Safe to run more than once and safe to run while syncing is live.

Invoke with {} to start. If the run needs more than the Lambda time limit it
returns {"done": false, "start_key": ...}; invoke again with that start_key.
"""

import json
import logging
import os

import boto3

logging.basicConfig()
log = logging.getLogger()
log.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

PAGE_SIZE = 100           # rows per scan page and per SyncFunction invocation
SAFETY_MARGIN_MS = 60_000  # stop and return a resume key with a minute to spare


_dynamodb = boto3.client("dynamodb")
_lambda = boto3.client("lambda")


def _as_stream_event(items):
    return {
        "Records": [
            {"eventName": "INSERT", "dynamodb": {"NewImage": item}} for item in items
        ]
    }


def _send(items):
    response = _lambda.invoke(
        FunctionName=os.environ["SYNC_FUNCTION_NAME"],
        InvocationType="RequestResponse",
        Payload=json.dumps(_as_stream_event(items)).encode(),
    )
    if response.get("FunctionError"):
        detail = response["Payload"].read().decode()
        raise RuntimeError(f"SyncFunction failed: {detail}")


def handler(event, context):
    kwargs = {"TableName": os.environ["TABLE_NAME"], "Limit": PAGE_SIZE}
    if event and event.get("start_key"):
        kwargs["ExclusiveStartKey"] = event["start_key"]

    copied = 0
    while True:
        # scan() returns DynamoDB-JSON, the same shape as a stream's NewImage.
        page = _dynamodb.scan(**kwargs)
        items = page.get("Items", [])
        if items:
            _send(items)
            copied += len(items)
        last_key = page.get("LastEvaluatedKey")
        if not last_key:
            log.info("backfill complete: %d rows", copied)
            return {"done": True, "rows_copied": copied}
            
        # check lambda's remaining execution time
        if context.get_remaining_time_in_millis() < SAFETY_MARGIN_MS:
            log.info("out of time after %d rows; resume with start_key", copied)
            return {"done": False, "rows_copied": copied, "start_key": last_key}
        kwargs["ExclusiveStartKey"] = last_key
