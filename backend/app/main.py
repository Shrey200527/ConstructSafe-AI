from fastapi import FastAPI

from .api.v1.incidents import router as incidents_router
from .api.v1.jobs import router as jobs_router
from .api.v1.videos import router as videos_router
from .core.config import settings
from .core.errors import register_exception_handlers
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    debug=settings.debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(videos_router, prefix=settings.api_v1_prefix)
app.include_router(jobs_router, prefix=settings.api_v1_prefix)
app.include_router(incidents_router, prefix=settings.api_v1_prefix)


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