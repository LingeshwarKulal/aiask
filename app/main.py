"""FastAPI application entry point."""

from __future__ import annotations

import logging
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .ai import summarize_employee
from .auth import authenticate_request
from .business import EmployeeNotFoundError, find_employee
from .config import Settings, get_settings
from .logger import audit_event, configure_audit_logger
from .models import AskRequest, AskResponse, HealthResponse
from .security import client_ip, reject_prompt_injection
from .utils import request_id


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach minimal browser-safe response headers and a correlation ID."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request_id(request)
        return response


def create_app() -> FastAPI:
    """Create the application with privacy-preserving error and audit handling."""
    application = FastAPI(title="Secure Employee AI API", version="1.0.0", docs_url="/docs")
    application.add_middleware(SecurityHeadersMiddleware)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        settings = get_settings()
        audit_event(
            configure_audit_logger(settings.audit_log_path),
            "validation_failure",
            client_ip(request, settings.trusted_proxy_headers),
            path=request.url.path,
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": "Invalid request payload."})

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        settings = get_settings()
        logging.getLogger(__name__).exception("Unhandled request error id=%s", request_id(request))
        audit_event(
            configure_audit_logger(settings.audit_log_path),
            "server_error",
            client_ip(request, settings.trusted_proxy_headers),
            path=request.url.path,
        )
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": "Internal server error."})

    @application.get("/health", response_model=HealthResponse, tags=["operations"])
    async def health() -> HealthResponse:
        """Return a liveness status without exposing configuration."""
        return HealthResponse()

    @application.post("/ask", response_model=AskResponse, tags=["employee"])
    async def ask(
        payload: AskRequest,
        request: Request,
        _: None = Depends(authenticate_request),
        settings: Settings = Depends(get_settings),
    ) -> AskResponse:
        """Authenticate, guard, and look up one employee before optional AI summary."""
        ip_address = client_ip(request, settings.trusted_proxy_headers)
        audit_logger = configure_audit_logger(settings.audit_log_path)
        try:
            reject_prompt_injection(payload.question)
        except HTTPException:
            audit_event(audit_logger, "prompt_injection_rejected", ip_address, action="employee_lookup")
            raise

        try:
            employee = find_employee(payload.question)
        except EmployeeNotFoundError:
            audit_event(audit_logger, "business_action", ip_address, action="employee_lookup", result="not_found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.") from None

        summary = summarize_employee(
            employee,
            settings.openai_api_key,
            settings.openai_model,
            settings.openai_base_url,
            settings.openrouter_referer,
            settings.openrouter_title,
        )
        audit_event(audit_logger, "business_action", ip_address, action="employee_lookup", result="success")
        audit_event(audit_logger, "request_success", ip_address, path=request.url.path)
        return AskResponse(response=summary, employee=employee)

    return application


app = create_app()
