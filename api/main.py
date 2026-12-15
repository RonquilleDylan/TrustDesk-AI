"""TrustDesk AI API entrypoint (S1-07 grows this from the OpenAPI contract in docs/openapi.yaml)."""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(
    title="TrustDesk AI API",
    version="0.1.0",
    openapi_url="/v1/openapi.json",
    docs_url="/v1/docs",
    redoc_url=None,
)


@app.get("/v1/health", operation_id="getHealth", tags=["health"])
def get_health() -> dict[str, str]:
    """Liveness only. S1-14 replaces this with real database, Redis and adapter checks."""
    return {"status": "ok"}
