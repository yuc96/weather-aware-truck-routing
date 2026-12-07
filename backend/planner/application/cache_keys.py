"""Stable cache keys. Values are hashed so long coordinate lists stay short."""

from __future__ import annotations

import hashlib
import json


def cache_key(prefix: str, payload: object) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(blob.encode()).hexdigest()
    return f"{prefix}:{digest}"
