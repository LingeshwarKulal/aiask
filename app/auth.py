"""API-key authentication dependency."""

from __future__ import annotations

import hmac
import logging

from fastapi import Depends, HTTPException, Request, status

from .config import Settings, get_settings
from .logger import audit_event, configure_audit_logger
from .models import AskRequest
from .security import client_ip


def authenticate_request(
    request: Request,
    payload: AskRequest,
    settings: Settings = Depends(get_settings),
) -> None:
    """Require a configured API key using constant-time comparison."""
    ip_address = client_ip(request, settings.trusted_proxy_headers)
    audit_logger = configure_audit_logger(settings.audit_log_path)
    if not settings.app_api_key:
        audit_event(audit_logger, "authentication_configuration_error", ip_address)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service authentication is unavailable.",
        )
    if not hmac.compare_digest(payload.api_key, settings.app_api_key):
        audit_event(audit_logger, "authentication_failure", ip_address)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
