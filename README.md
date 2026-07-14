# Secure Employee AI API

A security-first FastAPI service that authenticates a request, validates it, looks up an employee from a local directory, and optionally uses OpenAI to summarize the trusted result.

## Architecture

`POST /ask` flows through Pydantic request validation, an API-key dependency, a per-IP SlowAPI limit of five requests per minute, a prompt-injection guard, deterministic employee lookup, and then the optional AI summarizer. The business lookup is authoritative; the LLM only summarizes a record that has already been found. `GET /health` is an unauthenticated liveness endpoint.

| Module | Responsibility |
| --- | --- |
| `app/auth.py` | Constant-time API-key comparison and failed-auth audit events |
| `app/security.py` | Client-IP handling and prompt-injection phrase guard |
| `app/business.py` | Deterministic JSON employee lookup |
| `app/ai.py` | Optional OpenAI/OpenRouter summarization, output guard, timeout/retry, and deterministic fallback |
| `app/logger.py` | Rotating, privacy-safe audit log |
| `app/main.py` | Routes, dependency wiring, generic error handlers, security headers |

## Security decisions and threat model

API key authentication was selected because this is a service-to-service API with a small, controlled caller set. It is simple to rotate, keeps the external contract small, and uses `hmac.compare_digest` for constant-time comparison. Keys come only from `APP_API_KEY` in the environment; they are never hardcoded or written to audit logs.

Business logic executes before the LLM so employee existence and fields come solely from the authoritative local directory. The LLM receives only that trusted record—not the original question—and can only produce a bounded, plain-text summary. OpenRouter calls have a 20-second timeout and one SDK retry for transient failures; outages fall back to the deterministic summary without exposing provider details.

| Threat | Mitigation |
| --- | --- |
| Unauthorized Access | API key authentication with constant-time comparison |
| Prompt Injection | Phrase-based prompt guard before business and AI processing |
| Malformed Input | Pydantic validation with generic 422 responses |
| Timing Attack | `hmac.compare_digest()` |
| Secret Leakage | Environment variables, ignored `.env`, and allow-listed audit fields |
| Information Disclosure | Generic error responses, no stack traces, and an AI output guard |
| API Abuse | SlowAPI rate limit of 5 requests/minute/client IP |

Audit events include a UTC timestamp, request UUID, peer IP, endpoint, action, status, and HTTP status code for validation failures, authentication failures, prompt-injection and rate-limit rejections, business actions, successful requests, and server errors. They intentionally exclude request bodies, questions, API keys, OpenRouter keys, and exception details. Every response includes `X-Request-ID`. By default the peer socket IP is used. Enable `TRUSTED_PROXY_HEADERS=true` only when a trusted reverse proxy overwrites `X-Forwarded-For`.

## Run locally

Python 3.11 is required.

```bash
cp .env.example .env
# Edit .env and set APP_API_KEY to a long random secret.
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash run.sh
```

The API starts at `http://127.0.0.1:8000`; interactive docs are at `/docs`. If `OPENAI_API_KEY` is absent, it runs fully offline with the deterministic mock summarizer. OpenRouter is supported through its OpenAI-compatible endpoint: set `OPENAI_BASE_URL=https://openrouter.ai/api/v1`, an OpenRouter API key as `OPENAI_API_KEY`, and an OpenRouter model ID such as `openai/gpt-4o-mini`.

## API examples

```bash
curl http://127.0.0.1:8000/health

curl -X POST http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Find employee Alice","api_key":"YOUR_APP_API_KEY"}'
```

Successful employee responses include both a human-readable `response` and structured `employee` data:

```json
{
  "status": "success",
  "response": "Alice works in the HR department as Manager.",
  "employee": {"name": "Alice", "department": "HR", "role": "Manager"}
}
```

`GET /health` returns the loaded directory state, whether an AI provider is configured, and the service version:

```json
{
  "status": "ok",
  "employee_db": "loaded",
  "ai_provider": "connected",
  "version": "1.0.1"
}
```

## Test

```bash
pytest -q
```

Tests cover successful requests, invalid keys, missing fields, invalid payloads, prompt injection, employee-not-found behavior, AI fallback mode, request IDs, health checks, and rate limiting. Audit output is written to `logs/audit.log` at runtime (and is ignored by Git).

## Future improvements

- Replace shared API keys with short-lived JWTs and key rotation.
- Add role-based access control (RBAC) and tenant scoping for employee data.
- Add CI-based SAST, dependency scanning, secret scanning, and DAST against a staged deployment.
- Move rate-limit state to Redis for consistent enforcement across multiple replicas.

## Docker

The minimal Python slim image runs as a non-root `app` user, enables unbuffered logs, and includes a `/health` Docker `HEALTHCHECK`.

```bash
cp .env.example .env
# Set APP_API_KEY in .env
docker compose up --build
```
