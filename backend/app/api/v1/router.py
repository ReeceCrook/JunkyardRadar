from fastapi import APIRouter

from app.api.v1 import admin, auth, catalog, health, interchange, matches, me, wanted, yards
from app.core.config import get_settings


def build_api_router() -> APIRouter:
    router = APIRouter()
    router.include_router(health.router)
    router.include_router(auth.router)
    router.include_router(me.router)
    router.include_router(yards.router)
    router.include_router(catalog.router)
    router.include_router(interchange.router)
    router.include_router(wanted.router)
    router.include_router(matches.router)
    # Dev-only routes are not mounted at all elsewhere, so they can't be reached (or
    # discovered in the OpenAPI schema) in production.
    if get_settings().env == "dev":
        router.include_router(admin.router)
    return router
