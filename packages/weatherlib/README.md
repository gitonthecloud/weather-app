# weatherlib

Shared code for the weather-app pipeline, used by the processing Lambda and the
PostgreSQL sync Lambda so the data model and column mapping live in one place.

- `weatherlib.models`: the `Reading` dataclass and its validation
- `weatherlib.transform`: weather API payload to `Reading`, and `Reading` to a DynamoDB item
- `weatherlib.mapping`: DynamoDB stream record to a PostgreSQL row, and the upsert SQL

## Install

```bash
pip install "weatherlib @ https://github.com/gitonthecloud/<repo>/releases/download/v0.1.0/weatherlib-0.1.0-py3-none-any.whl"
pip install -e "packages/weatherlib[dev]"   # local development
```

## Test

```bash
cd packages/weatherlib && pytest
```

## Licence

© 2026 Swee Hing Lee (All rights reserved)

This repository is publicly viewable for portfolio and evaluation purposes only; it is not open source.