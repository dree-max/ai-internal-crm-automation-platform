"""In-process scheduler for follow-up dispatch.

A single asyncio task runs in the FastAPI lifespan. Dispatch itself is blocking
(SQLAlchemy + httpx), so it runs in a worker thread. Disable it with
``SCHEDULER_ENABLED=false`` when another worker owns the job (or in tests).
"""

import asyncio
import logging

from app.config import settings
from app.database import SessionLocal
from app.workflows.dispatcher import dispatch_due_follow_ups

logger = logging.getLogger(__name__)


async def scheduler_loop(stop_event: asyncio.Event) -> None:
    logger.info("Follow-up scheduler started (interval=%ss)", settings.dispatch_interval_seconds)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.dispatch_interval_seconds)
            break  # stop requested
        except asyncio.TimeoutError:
            pass

        try:
            await asyncio.to_thread(run_dispatch_cycle)
        except Exception:  # noqa: BLE001 - the loop must survive a bad cycle
            logger.exception("Scheduled follow-up dispatch cycle failed")

    logger.info("Follow-up scheduler stopped")


def run_dispatch_cycle() -> dict:
    db = SessionLocal()
    try:
        result = dispatch_due_follow_ups(db)
        if result["dispatched"] or result["failed"]:
            logger.info(
                "Dispatched %s follow-ups (%s failed)", result["dispatched"], result["failed"]
            )
        return result
    finally:
        db.close()
