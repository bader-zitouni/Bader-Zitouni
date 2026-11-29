from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from .ingest_runner import run_full_ingest

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


# Tache planifiee executee periodiquement : lance l'ingestion complete et
# journalise le resultat (ou l'erreur) sans jamais faire planter le scheduler.
def _run_ingest_job() -> None:
    try:
        result = run_full_ingest()
        logger.info("Scheduled ingest completed: %s", result)
    except Exception:
        logger.exception("Scheduled ingest failed")


# Demarre au lancement de l'application (voir main.py). Appelle ingest_runner.run_full_ingest.
def start_scheduler() -> BackgroundScheduler | None:
    """Start the background job that keeps GitLab/Jira/Outlook data fresh automatically.

    This replaces manually calling POST /traces/ingest — without it, data only
    ever updates when a human remembers to trigger a pull.
    """
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    if os.getenv("DISABLE_SYNC_SCHEDULER", "").strip().lower() in {"1", "true", "yes"}:
        logger.info("Sync scheduler disabled via DISABLE_SYNC_SCHEDULER")
        return None

    interval_minutes = int(os.getenv("SYNC_INTERVAL_MINUTES", "10"))

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        _run_ingest_job,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="full_ingest",
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(timezone.utc),
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("Sync scheduler started (every %s min)", interval_minutes)
    return scheduler


# Arrete proprement le scheduler en arriere-plan (utilise a l'extinction de l'app,
# voir main.py).
def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
