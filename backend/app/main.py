from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1.analytics import router as analytics_router
from .api.v1.auth import router as auth_router
from .api.v1.incidents import router as incidents_router
from .api.v1.jobs import router as jobs_router
from .api.v1.reports import router as reports_router
from .api.v1.users import router as users_router
from .api.v1.videos import router as videos_router
from .api.v1.zones import router as zones_router
from .core.config import settings
from .core.errors import register_exception_handlers

app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    debug=settings.debug,
)

_DEV_CORS_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    if settings.app_env == "development"
    else None
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=_DEV_CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(users_router, prefix=settings.api_v1_prefix)
app.include_router(videos_router, prefix=settings.api_v1_prefix)
app.include_router(jobs_router, prefix=settings.api_v1_prefix)
app.include_router(incidents_router, prefix=settings.api_v1_prefix)
app.include_router(zones_router, prefix=settings.api_v1_prefix)
app.include_router(analytics_router, prefix=settings.api_v1_prefix)
app.include_router(reports_router, prefix=settings.api_v1_prefix)


@app.get("/")
def root():
    return {
        "project": settings.app_name,
        "description": settings.app_description,
        "version": settings.app_version,
        "status": "running",
        "documentation": "/docs",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": settings.app_name,
    }