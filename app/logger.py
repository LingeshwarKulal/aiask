"""Privacy-safe audit logging helpers."""

from __future__ import annotations

import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path


AUDIT_LOGGER_NAME = "employee_api.audit"


def configure_audit_logger(log_path: Path) -> logging.Logger:
    """Create a rotating audit logger once per process."""
    logger = logging.getLogger(AUDIT_LOGGER_NAME)
    if logger.handlers:
        return logger

    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = RotatingFileHandler(
        log_path, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%SZ"
    )
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def audit_event(
    logger: logging.Logger,
    *,
    request_id: str,
    client_ip: str,
    endpoint: str,
    action: str,
    status: str,
    status_code: int,
) -> None:
    """Write one structured, allow-listed audit event.

    Request bodies, prompts, credentials, and exception text are intentionally
    excluded. The logger timestamp supplies the UTC timestamp field.
    """
    logger.info(
        "request_id=%s ip=%s endpoint=%s action=%s status=%s http_status=%d",
        request_id,
        client_ip,
        endpoint,
        action,
        status,
        status_code,
    )
