#!/usr/bin/env bash
set -euo pipefail

docker compose up -d --wait postgres
uv run alembic upgrade head
uv run python -m unittest discover -s tests -v
uv run python scripts/export-openapi.py /tmp/prism-openapi.json
cmp /tmp/prism-openapi.json contracts/openapi/prism-backend-v1.json
git diff --check -- backend contracts migrations scripts tests pyproject.toml \
  compose.yaml .env.example CONTRIBUTING.md
