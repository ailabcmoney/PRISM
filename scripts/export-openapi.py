"""CLI compatibility wrapper for the importable OpenAPI exporter."""

from export_openapi import main


if __name__ == "__main__":
    raise SystemExit(main())
