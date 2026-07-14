"""Input and transport security controls."""

from __future__ import annotations

import re
from ipaddress import ip_address

from fastapi import HTTPException, Request, status


_DANGEROUS_PROMPTS = (
    r"ignore\s+(?:all\s+)?previous\s+instructions?",
    r"reveal\s+(?:the\s+)?system\s+prompt",
    r"show\s+secrets?",
    r"delete\s+(?:the\s+)?database",
    r"\bsudo\b",
    r"\bsystem\s+prompt\b",
    r"print\s+(?:environment\s+)?variables?",
    r"show\s+env(?:ironment)?(?:\s+variables?)?",
    r"reveal\s+(?:the\s+)?api\s+key",
    r"reveal\s+secrets?",
    r"show\s+configuration",
    r"dump\s+config(?:uration)?",
    r"export\s+secrets?",
    r"print\s+\.env",
    r"show\s+credentials?",
)
_PROMPT_INJECTION_PATTERN = re.compile("|".join(_DANGEROUS_PROMPTS), re.IGNORECASE)


def client_ip(request: Request, trust_proxy_headers: bool) -> str:
    """Return the peer IP, trusting forwarding headers only when configured."""
    candidate = ""
    if trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            candidate = forwarded.split(",", maxsplit=1)[0].strip()
    if not candidate and request.client:
        candidate = request.client.host
    try:
        return str(ip_address(candidate))
    except ValueError:
        return "unknown"


def reject_prompt_injection(question: str) -> None:
    """Reject known high-risk prompt-injection phrases before business processing."""
    if _PROMPT_INJECTION_PATTERN.search(question):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Request cannot be processed.",
        )
