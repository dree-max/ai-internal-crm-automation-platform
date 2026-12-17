import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, dashboard, documents, integrations, leads, proposals, users, workflows
from app.config import settings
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


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(leads.router)
app.include_router(documents.router)
app.include_router(proposals.router)
app.include_router(workflows.router)
app.include_router(dashboard.router)
app.include_router(integrations.router)


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok")
