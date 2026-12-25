"""Runnable API foundation: python -m uvicorn backend.app.main:app --reload."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import configure_logging
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.repositories.student import StorageUnavailable
from backend.app.routes import (
    accounts,
    careers,
    feedback,
    health,
    profiles,
    recommendations,
    resources,
    resumes,
    skills,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield


class ScopedCORS:
    """Only the private routes accept credentialed requests and custom headers."""

    def __init__(self, app, origins):
        self.public = CORSMiddleware(
            app,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-Resume-Consent"],
        )
        self.private = CORSMiddleware(
            app,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_credentials=True,
            allow_headers=["Content-Type", "X-CSRF-Token", "X-Student-Request"],
        )

    async def __call__(self, scope, receive, send):
        middleware = self.private if scope.get("path", "").startswith("/account/") else self.public
        await middleware(scope, receive, send)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    application = FastAPI(
        title="Explainable Career Framework",
        description=(
            "Profile validation, occupation browsing and stateless exploration. "
            "Separate opt-in student dashboard."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.catalogue = CatalogueRepository(settings.catalogue_path)
    application.state.chroma_path = settings.chroma_path
    application.add_middleware(ScopedCORS, origins=settings.allowed_origins)

    @application.exception_handler(StorageUnavailable)
    async def storage_error(request: Request, exc: Exception):
        return JSONResponse(status_code=503, content={"detail": "Local storage unavailable."})

    @application.middleware("http")
    async def safe_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/account/"):
            return JSONResponse(
                status_code=422, content={"detail": "Invalid account request. Check the fields."}
            )
        # Return useful locations without echoing the submitted profile in errors.
        detail = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    application.include_router(accounts.router)
    application.include_router(feedback.router)
    application.include_router(health.router)
    application.include_router(profiles.router)
    application.include_router(resumes.router)
    application.include_router(careers.router)
    application.include_router(recommendations.router)
    application.include_router(skills.router)
    application.include_router(resources.router)
    return application


app = create_app()
