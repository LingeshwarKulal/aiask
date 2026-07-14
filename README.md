# Secure Employee AI API

A security-first FastAPI service that authenticates a request, validates it, looks up an employee from a local directory, and optionally uses OpenAI to summarize the trusted result.

## Architecture

`POST /ask` flows through Pydantic request validation, an API-key dependency, a prompt-injection guard, deterministic employee lookup, and then the optional AI summarizer. The business lookup is authoritative; the LLM only summarizes a record that has already been found. `GET /health` is an unauthenticated liveness endpoint.

| Module | Responsibility |
| --- | --- |
| `app/auth.py` | Constant-time API-key comparison and failed-auth audit events |
| `app/security.py` | Client-IP handling and prompt-injection phrase guard |
| `app/business.py` | Deterministic JSON employee lookup |
| `app/ai.py` | Optional OpenAI summarization with deterministic fallback |
| `app/logger.py` | Rotating, privacy-safe audit log |
| `app/main.py` | Routes, dependency wiring, generic error handlers, security headers |

## Security decisions and threat model

The service protects against unauthorized requests, malformed/oversized JSON, accidental secret disclosure in logs, prompt-injection attempts, and LLM/provider outages. API keys come only from `APP_API_KEY` in the environment; they are never hardcoded or written to audit logs. Comparisons use `hmac.compare_digest` to reduce timing leakage. Validation errors and unexpected errors return generic client messages without stack traces.

The prompt guard rejects the requested high-risk phrases before any business or AI operation. It is a defense-in-depth control, not a substitute for authorization. The AI layer receives only trusted employee fields, not the original user prompt, and a deterministic response remains available when no OpenAI key is set or the provider fails.

Audit events include timestamp, peer IP, event type, and allow-listed metadata for validation failures, authentication failures, business actions, successful requests, and server errors. They intentionally exclude request bodies, questions, API keys, and OpenAI keys. By default the peer socket IP is used. Enable `TRUSTED_PROXY_HEADERS=true` only when a trusted reverse proxy overwrites `X-Forwarded-For`.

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

## Test

```bash
pytest -q
```

Tests cover successful requests, invalid keys, missing fields, invalid payloads, prompt injection, employee-not-found behavior, and health checks. Audit output is written to `logs/audit.log` at runtime (and is ignored by Git).

## Docker

```bash
cp .env.example .env
# Set APP_API_KEY in .env
docker compose up --build
```
