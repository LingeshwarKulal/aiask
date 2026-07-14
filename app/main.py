"""FastAPI application entry point."""

import logging
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware

from .ai import summarize_employee
from .auth import authenticate_request
from .business import EmployeeNotFoundError, find_employee, load_employees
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


def rate_limit_key(request: Request) -> str:
    """Use the same proxy-aware client IP policy for rate limiting and audit."""
    settings = get_settings()
    return client_ip(request, settings.trusted_proxy_headers)


def create_app() -> FastAPI:
    """Create the application with privacy-preserving error and audit handling."""
    application = FastAPI(title="Secure Employee AI API", version="1.0.1", docs_url="/docs")
    limiter = Limiter(key_func=rate_limit_key, headers_enabled=False)
    application.state.limiter = limiter
    application.add_middleware(SecurityHeadersMiddleware)

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        settings = get_settings()
        audit_event(
            configure_audit_logger(settings.audit_log_path),
            request_id=request_id(request),
            client_ip=client_ip(request, settings.trusted_proxy_headers),
            endpoint=request.url.path,
            action="request_validation",
            status="rejected",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": "Invalid request payload."})

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        settings = get_settings()
        logging.getLogger(__name__).error("Unhandled request error id=%s", request_id(request))
        audit_event(
            configure_audit_logger(settings.audit_log_path),
            request_id=request_id(request),
            client_ip=client_ip(request, settings.trusted_proxy_headers),
            endpoint=request.url.path,
            action="unhandled_exception",
            status="error",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": "Internal server error."})

    @application.exception_handler(RateLimitExceeded)
    async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        """Return a generic rate-limit error and record the abuse event."""
        settings = get_settings()
        audit_event(
            configure_audit_logger(settings.audit_log_path),
            request_id=request_id(request),
            client_ip=client_ip(request, settings.trusted_proxy_headers),
            endpoint=request.url.path,
            action="rate_limit",
            status="rejected",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Rate limit exceeded. Maximum 5 requests per minute."},
        )

    @application.get("/health", response_model=HealthResponse, tags=["operations"])
    async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
        """Return liveness and non-sensitive dependency readiness information."""
        load_employees()
        return HealthResponse(
            employee_db="loaded",
            ai_provider="connected" if settings.openai_api_key else "mock",
        )

    @application.post("/ask", response_model=AskResponse, tags=["employee"])
    @limiter.limit("5/minute")
    async def ask(
        request: Request,
        payload: AskRequest,
        _: None = Depends(authenticate_request),
        settings: Settings = Depends(get_settings),
    ) -> AskResponse:
        """Authenticate, guard, and look up one employee before optional AI summary."""
        ip_address = client_ip(request, settings.trusted_proxy_headers)
        audit_logger = configure_audit_logger(settings.audit_log_path)
        try:
            reject_prompt_injection(payload.question)
        except HTTPException:
            audit_event(
                audit_logger,
                request_id=request_id(request),
                client_ip=ip_address,
                endpoint=request.url.path,
                action="prompt_injection",
                status="rejected",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
            raise

        try:
            employee = find_employee(payload.question)
        except EmployeeNotFoundError:
            audit_event(
                audit_logger,
                request_id=request_id(request),
                client_ip=ip_address,
                endpoint=request.url.path,
                action="employee_lookup",
                status="not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found.") from None

        summary = summarize_employee(
            employee,
            settings.openai_api_key,
            settings.openai_model,
            settings.openai_base_url,
            settings.openrouter_referer,
            settings.openrouter_title,
        )
        audit_event(
            audit_logger,
            request_id=request_id(request),
            client_ip=ip_address,
            endpoint=request.url.path,
            action="employee_lookup",
            status="success",
            status_code=status.HTTP_200_OK,
        )
        audit_event(
            audit_logger,
            request_id=request_id(request),
            client_ip=ip_address,
            endpoint=request.url.path,
            action="request",
            status="success",
            status_code=status.HTTP_200_OK,
        )
        return AskResponse(response=summary, employee=employee)

    return application


app = create_app()
