from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from pathlib import Path

from .routers import health, indicators, traces, calendar, ai_calendar, auth, tasks_manual, comments, hr_analytics
from .db import init_db
from .services.scheduler import start_scheduler, stop_scheduler

try:
    from dotenv import load_dotenv

    # Meme raison que dans db.py : le .env est a la racine du projet
    # (parents[2] depuis backend/app/main.py), pas dans backend/.
    load_dotenv(dotenv_path=Path(__file__).resolve().parents[2] / ".env")
except Exception:
    pass


# Factory principale de l'application : configure FastAPI, le CORS, enregistre tous les
# routers (auth, calendar, tasks, indicators, etc.) et les hooks de cycle de vie (startup/shutdown).
def create_app() -> FastAPI:
    app = FastAPI(
        title="Assistant de pilotage de la charge",
        version="0.1.0",
        description="MVP PFE - API de collecte de traces numériques et calcul d'indicateurs de charge.",
    )
         
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+):\d+$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/health", tags=["health"])
    app.include_router(auth.router, prefix="/auth", tags=["auth"])
    app.include_router(traces.router, prefix="/traces", tags=["traces"])
    app.include_router(indicators.router, prefix="/indicators", tags=["indicators"])
    app.include_router(calendar.router, prefix="/calendar", tags=["calendar"])
    app.include_router(ai_calendar.router, prefix="/ai", tags=["ai"])
    app.include_router(tasks_manual.router, prefix="/tasks/manual", tags=["tasks"])
    app.include_router(comments.router, prefix="/comments", tags=["comments"])
    app.include_router(hr_analytics.router, prefix="/hr", tags=["hr-analytics"])

    # Hook de démarrage : initialise la base (db.init_db), lance un export optionnel
    # de l'historique d'une personne (traces.export_person_history_files, piloté par
    # variables d'environnement) puis démarre le scheduler de synchro (services/scheduler.py).
    @app.on_event("startup")
    def _startup() -> None:
        init_db()
        auto_person_id = os.getenv("AUTO_EXPORT_PERSON_ID", "").strip()
        if auto_person_id:
            try:
                traces.export_person_history_files(
                    person_id=auto_person_id,
                    project=os.getenv("AUTO_EXPORT_GITLAB_PROJECT", "").strip() or None,
                    project_key=os.getenv("AUTO_EXPORT_JIRA_PROJECT_KEY", "").strip() or None,
                    since=os.getenv("AUTO_EXPORT_SINCE", "").strip() or None,
                    until=os.getenv("AUTO_EXPORT_UNTIL", "").strip() or None,
                    ref_name=os.getenv("AUTO_EXPORT_REF_NAME", "").strip() or None,
                    max_results=int(os.getenv("AUTO_EXPORT_MAX_RESULTS", "100")),
                    output_dir=os.getenv("AUTO_EXPORT_OUTPUT_DIR", "exports"),
                )
            except Exception:
                # Startup should continue even if export fails.
                pass

        start_scheduler()

    # Hook d'arrêt : stoppe proprement le scheduler de synchro (services/scheduler.py).
    @app.on_event("shutdown")
    def _shutdown() -> None:
        stop_scheduler()

    return app


app = create_app()
