"""TrustDesk AI API entrypoint, built from the contract in docs/openapi.yaml (S1-07).

create_app(services) is used by tests with in-memory services. The module-level `app` builds its
services from the environment at startup, so importing it (for the contract check) needs no
database, Redis or secrets.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api import problems
from api.routes import router
from api.services import Services, build_services_from_env


def create_app(services: Services | None = None) -> FastAPI:
    """Application factory. With services=None they are built from the environment on startup."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if app.state.services is None:
            app.state.services = build_services_from_env()
        yield

    app = FastAPI(
        title="TrustDesk AI API",
        version="0.1.0",
        openapi_url="/v1/openapi.json",
        docs_url="/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.services = services
    problems.install(app)
    app.include_router(router)
    return app


app = create_app()
