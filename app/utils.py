"""Small shared utility helpers."""

from __future__ import annotations

from fastapi import Request


def request_id(request: Request) -> str:
    """Return the request correlation id assigned by middleware."""
    return getattr(request.state, "request_id", "unknown")
