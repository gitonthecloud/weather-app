# weatherlib

A shared library containing the following features:

- `weatherlib.models`: the `Reading` dataclass and its validation
- `weatherlib.transform`: convert weather API payload to `Reading`, and `Reading` to a DynamoDB item
- `weatherlib.mapping`: map DynamoDB stream record to a PostgreSQL row, and idempotent upsert SQL

Readings are validated against Earth's recorded range before they are stored which may need
adjustment as weather conditions evolve. An out-of-range value would result in processing failure
and follows the normal retry path into the dead-letter queue instead of being saved. This
is the current design choice to avoid storing potentially invalid readings in the database.
If there is a need to store any received readings regardless of validity, a design change
would be required.

The package has its own tests and CI (lint, tests on Python 3.10 and 3.12, and a build check).
Pushing a version tag such as `weatherlib-v0.1.0` runs a release workflow that checks the tag matches
the package version, builds the wheel and attaches it to a GitHub Release. Each Lambda pins that
wheel in its `requirements.txt`, so the deployed code uses an exact, released version.

This library is currently used by the main stack's processing lambda (![lambda:process](../../src/process/process.py)) and the PostgreSQL sync lambda (![lambda:sync](../../postgres/src/sync/sync.py)).

## Install

```bash
pip install "weatherlib @ https://github.com/gitonthecloud/weather-app/releases/download/weatherlib-v0.1.0/weatherlib-0.1.0-py3-none-any.whl"
pip install -e "packages/weatherlib[dev]"   # local development
```

## Test

```bash
cd packages/weatherlib && pytest
```

## Development Workflow

1. Change the code and update `version` in `packages/weatherlib/pyproject.toml`.
2. Merge to `main` once CI has passed.
3. Tag the release: `git tag -a weatherlib-vX.Y.Z -m "weatherlib X.Y.Z" && git push origin weatherlib-vX.Y.Z`.
4. Update the pinned wheel URL in each function's `requirements.txt` and deploy.

## Licence

© 2026 Swee Hing Lee (All rights reserved)

This repository is publicly viewable for portfolio and evaluation purposes only; it is not open source.