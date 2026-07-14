"""Importable deterministic OpenAPI exporter."""

import argparse
import json
from pathlib import Path

from fastapi import FastAPI


def export_openapi(app: FastAPI, destination: Path) -> None:
    payload = json.dumps(
        app.openapi(), ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(destination)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export the PRISM backend OpenAPI contract."
    )
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()

    from backend.runtime import build_test_runtime

    runtime = build_test_runtime()
    try:
        export_openapi(runtime.app, args.destination)
    finally:
        runtime.close_sync()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
