"""FastAPI application factory.

A factory (rather than a module-level app built at import time from global state)
lets tests build an app with overridden settings or dependencies.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.routing import APIRoute

from app.api.v1.router import build_api_router
from app.core.config import get_settings
from app.core.logging import configure_logging

API_PREFIX = "/api/v1"


def _operation_id(route: APIRoute) -> str:
    # Clean operation IDs ("health", "readiness") make the generated TS client readable.
    return route.name


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        generate_unique_id_function=_operation_id,
    )
    # The part library is 700 KB of repetitive JSON, and 18 KB compressed. The size limit keeps
    # responses that carry tokens out of it.
    app.add_middleware(GZipMiddleware, minimum_size=10_000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,  # needed for the httpOnly refresh-token cookie (M2)
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(build_api_router(), prefix=API_PREFIX)
    return app


app = create_app()
