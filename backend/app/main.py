import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, dashboard, documents, integrations, leads, proposals, users, workflows
from app.config import settings
from app.middleware import AuthDiagnosticsMiddleware, CSRFMiddleware, SecurityMiddleware
from app.migrations import init_db
from app.schemas import HealthOut
from app.workflows.handlers import register_workflows
from app.workflows.scheduler import scheduler_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        result = init_db()
        logger.info("Database ready (%s)", result)

    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    register_workflows()

    if settings.is_production and not settings.docs_enabled:
        logger.info("API docs are disabled (ENVIRONMENT=production).")
    if not settings.is_production and settings.jwt_secret == "dev-insecure-secret-change-me":
        logger.warning("Running with the development JWT secret — do not expose this instance.")

    stop_event: asyncio.Event | None = None
    task: asyncio.Task | None = None
    if settings.scheduler_enabled:
        stop_event = asyncio.Event()
        task = asyncio.create_task(scheduler_loop(stop_event))

    try:
        yield
    finally:
        if stop_event is not None:
            stop_event.set()
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=5)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                task.cancel()


app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

# CORS is registered first so the security middleware wraps it and headers are
# present on preflight and error responses too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
    max_age=600,
)
app.add_middleware(AuthDiagnosticsMiddleware)
app.add_middleware(CSRFMiddleware)
app.add_middleware(SecurityMiddleware)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(leads.router)
app.include_router(documents.router)
app.include_router(proposals.router)
app.include_router(workflows.router)
app.include_router(dashboard.router)
app.include_router(integrations.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never leak stack traces or internals to the client."""
    request_id = getattr(request.state, "request_id", "")
    logger.exception("Unhandled error on %s %s (request_id=%s)", request.method, request.url.path, request_id)
    return JSONResponse(
        {"detail": "Internal server error.", "request_id": request_id},
        status_code=500,
        headers={"X-Request-ID": request_id},
    )


@app.get("/", include_in_schema=False)
def api_index() -> dict:
    """Friendly landing payload: the API is a service, the UI lives on its own port."""
    return {
        "service": settings.app_name,
        "version": app.version,
        "docs": "/docs",
        "health": "/health",
        "web_app": "http://localhost:3000",
        "hint": "Open the web app on port 3000; this port only serves the JSON API.",
    }


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok")
