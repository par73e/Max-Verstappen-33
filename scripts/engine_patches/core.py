"""Core engine patching primitives with source SHA256 and exact-count verification."""
from __future__ import annotations

import hashlib

EXPECTED_ENGINE_SHA256 = '6ad2c0d7ab90feeebfc79568a85614242ce8d481cd563efbcd7259fec2a3fa17'


def verify_engine_source(source: str, expected_sha256: str = EXPECTED_ENGINE_SHA256) -> str:
    """Fail loudly if reference/lando-engine.js does not match its pinned SHA256."""
    actual = hashlib.sha256(source.encode('utf-8')).hexdigest()
    if actual != expected_sha256:
        raise SystemExit(
            f'reference/lando-engine.js SHA256 mismatch: expected {expected_sha256}, got {actual}'
        )
    return actual


def patch_exact(source: str, old: str, new: str, label: str, expected_count: int = 1) -> str:
    """Exact-string patch that fails loudly whenever match count != expected_count."""
    count = source.count(old)
    if count != expected_count:
        raise SystemExit(
            f'engine patch "{label}" matched {count} times (expected {expected_count}): '
            'reference/lando-engine.js or patch order changed'
        )
    return source.replace(old, new)


def patch_span(source: str, start_marker: str, end_marker: str, replacement: str, label: str) -> str:
    """Replace a unique [start_marker, end_marker) span with replacement."""
    start_count = source.count(start_marker)
    if start_count != 1:
        raise SystemExit(
            f'engine span "{label}" start marker matched {start_count} times (expected 1)'
        )
    start = source.index(start_marker)
    end = source.find(end_marker, start + len(start_marker))
    if end == -1:
        raise SystemExit(f'engine span "{label}" end marker not found after start marker')
    return source[:start] + replacement + source[end:]
