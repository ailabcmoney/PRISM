"""Canonical request hashing shared by idempotent application commands."""

import hashlib
import json
from typing import Any, Mapping


def canonical_request_hash(value: Mapping[str, Any]) -> str:
    """Return a stable SHA-256 digest for a JSON-compatible request mapping."""

    payload = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def require_idempotency_key(value: str) -> str:
    """Reject missing or whitespace-only command keys below the HTTP layer too."""

    if not value.strip():
        raise ValueError("idempotency key must not be empty")
    return value
