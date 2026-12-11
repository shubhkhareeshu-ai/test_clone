"""In-house adaptive scheduler tick runner (lease recovery, retries, outbox dispatch)."""

import asyncio
import logging

from app.core.database import AsyncSessionLocal
from app.orchestration.outbox import dispatch_pending_outbox
from app.orchestration.recovery import promote_due_retries, reclaim_expired_leases

logger = logging.getLogger(__name__)


class SchedulerRunner:
    """Periodic in-house orchestration ticker without third-party automation tools."""

    def __init__(self, interval_seconds: float = 5.0) -> None:
        self.interval_seconds = interval_seconds
        self._stop_event = asyncio.Event()

    async def tick_once(self) -> dict[str, int]:
        async with AsyncSessionLocal() as db:
            reclaimed = await reclaim_expired_leases(db)
            promoted = await promote_due_retries(db)
            dispatched = await dispatch_pending_outbox(db)
        return {"reclaimed": reclaimed, "promoted": promoted, "dispatched": dispatched}

    async def run_forever(self) -> None:
        logger.info("In-house workflow scheduler started (interval=%.1fs).", self.interval_seconds)
        while not self._stop_event.is_set():
            try:
                stats = await self.tick_once()
                if any(stats.values()):
                    logger.info("Scheduler tick: %s", stats)
            except Exception:
                logger.exception("Error during scheduler tick.")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
            except TimeoutError:
                pass

    def stop(self) -> None:
        self._stop_event.set()


if __name__ == "__main__":
    asyncio.run(SchedulerRunner().run_forever())
