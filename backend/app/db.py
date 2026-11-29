from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

try:
    from dotenv import load_dotenv

    # Le .env vit a la racine du projet (parents[2] depuis backend/app/db.py),
    # pas dans backend/ : sans chemin explicite, load_dotenv() ne le trouve que
    # si l'app est lancee depuis la racine, et DATABASE_URL (Postgres) est
    # silencieusement ignore au profit du SQLite par defaut ci-dessous.
    load_dotenv(dotenv_path=Path(__file__).resolve().parents[2] / ".env")
except Exception:
    pass


class Base(DeclarativeBase):
    """Classe de base declarative SQLAlchemy dont herite chaque modele (voir models.py)."""
    pass


# Construit l'URL de connexion a la base (SQLite par defaut, surchargeable via .env DATABASE_URL).
def _database_url() -> str:
    # Par défaut on utilise un fichier SQLite local pour éviter d'avoir
    # à créer Postgres dès le POC.
    return os.getenv("DATABASE_URL", "sqlite:///./workload_assistant.db")


# Cree le moteur SQLAlchemy (engine) utilise pour toutes les sessions de l'application.
def _engine():
    url = _database_url()
    connect_args = {}
    # SQLite a besoin de cette option pour permettre l'accès depuis plusieurs threads.
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    return create_engine(url, connect_args=connect_args, future=True)


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, class_=Session)


# Tables du pipeline d'ingestion en base, remplace depuis par la synchro CSV
# (voir services/ingest_runner.py). Elles ne sont plus declarees dans models.py
# et ne sont plus reliees a rien : on les supprime si une base existante les a
# encore, pour ne garder qu'un schema entierement connecte.
# Ordre : les tables dependantes (FK) d'abord, puis resources/projects.
# journal_entries est un modele jamais branche a une route ni a l'UI (0 usage).
_ORPHAN_TABLES = ("calendar_blocks", "activities", "kpi_snapshots", "resources", "projects", "journal_entries")


# Initialise le schema de la base au demarrage de l'app : cree les tables, nettoie les
# tables orphelines de l'ancien pipeline, applique des migrations legeres (ALTER TABLE)
# et resynchronise les employes depuis le CSV. Appelee depuis main.py au startup FastAPI.
def init_db() -> None:
    # Crée les tables à chaque démarrage (POC/MVP).
    # Pour un projet long terme, on remplacera par Alembic.
    from .models import (  # noqa: WPS433 (import local pour éviter des cycles)
        ActivitySource,
        DayComment,
        Employee,
        ManualTask,
        Team,
        User,
    )

    Base.metadata.create_all(bind=engine)

    # employees/teams sont un miroir de datasets/employees.csv : on les (re)synchronise
    # avant d'ajouter la FK employee_username plus bas, pour qu'elle ne casse jamais
    # sur une base existante.
    from .services.csv_sync import sync_employees_to_db  # noqa: WPS433

    sync_employees_to_db()

    # Add new columns to manual_tasks if they don't exist yet (works for both SQLite and PostgreSQL)
    with engine.connect() as conn:
        from sqlalchemy import text
        db_url = str(engine.url)

        for table in _ORPHAN_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))

        if db_url.startswith("sqlite"):
            existing = [row[1] for row in conn.execute(text("PRAGMA table_info(manual_tasks)")).fetchall()]
            if "employee_username" not in existing:
                conn.execute(text("ALTER TABLE manual_tasks ADD COLUMN employee_username VARCHAR(128)"))
            if "employee_display" not in existing:
                conn.execute(text("ALTER TABLE manual_tasks ADD COLUMN employee_display VARCHAR(255)"))
            # SQLite >= 3.35 supporte DROP COLUMN : la colonne resource_id (heritee
            # de l'ancien pipeline, remplacee par employee_username) peut subsister
            # sur une base existante mais n'est plus declaree dans le modele.
            if "resource_id" in existing:
                conn.execute(text("ALTER TABLE manual_tasks DROP COLUMN resource_id"))

            existing_dc = [row[1] for row in conn.execute(text("PRAGMA table_info(day_comments)")).fetchall()]
            if existing_dc and "employee_username" not in existing_dc:
                conn.execute(text("ALTER TABLE day_comments ADD COLUMN employee_username VARCHAR(128)"))
            if existing_dc and "resource_id" in existing_dc:
                conn.execute(text("ALTER TABLE day_comments DROP COLUMN resource_id"))

            existing_sources = [row[1] for row in conn.execute(text("PRAGMA table_info(activity_sources)")).fetchall()]
            if "last_synced_at" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_synced_at DATETIME"))
            if "last_sync_status" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_sync_status VARCHAR(16)"))
            if "last_sync_message" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_sync_message TEXT"))
        else:
            # PostgreSQL: check information_schema
            existing = [
                row[0] for row in conn.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'manual_tasks'"
                )).fetchall()
            ]
            if "employee_username" not in existing:
                conn.execute(text("ALTER TABLE manual_tasks ADD COLUMN employee_username VARCHAR(128)"))
            if "employee_display" not in existing:
                conn.execute(text("ALTER TABLE manual_tasks ADD COLUMN employee_display VARCHAR(255)"))

            existing_dc = [
                row[0] for row in conn.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'day_comments'"
                )).fetchall()
            ]
            if existing_dc and "employee_username" not in existing_dc:
                conn.execute(text("ALTER TABLE day_comments ADD COLUMN employee_username VARCHAR(128)"))
            # resource_id (et sa FK vers l'ancienne table resources, supprimee) n'est
            # plus declaree dans le modele : on la retire si elle subsiste encore.
            if existing_dc and "resource_id" in existing_dc:
                conn.execute(text(
                    "ALTER TABLE day_comments DROP CONSTRAINT IF EXISTS day_comments_resource_id_fkey"))
                conn.execute(text("ALTER TABLE day_comments DROP COLUMN resource_id"))
            if "resource_id" in existing:
                conn.execute(text(
                    "ALTER TABLE manual_tasks DROP CONSTRAINT IF EXISTS manual_tasks_resource_id_fkey"))
                conn.execute(text("ALTER TABLE manual_tasks DROP COLUMN resource_id"))

            existing_sources = [
                row[0] for row in conn.execute(text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'activity_sources'"
                )).fetchall()
            ]
            if "last_synced_at" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_synced_at TIMESTAMPTZ"))
            if "last_sync_status" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_sync_status VARCHAR(16)"))
            if "last_sync_message" not in existing_sources:
                conn.execute(text("ALTER TABLE activity_sources ADD COLUMN last_sync_message TEXT"))

            # manager_email designe toujours le manager connecte (unique compte autorise,
            # cf routers/auth.py) : on materialise ce lien vers users.email par une vraie FK.
            existing_fks = [
                row[0] for row in conn.execute(text(
                    "SELECT constraint_name FROM information_schema.table_constraints "
                    "WHERE constraint_type = 'FOREIGN KEY' "
                    "AND table_name IN ('manual_tasks', 'day_comments')"
                )).fetchall()
            ]
            if "manual_tasks_manager_email_fkey" not in existing_fks:
                conn.execute(text(
                    "ALTER TABLE manual_tasks ADD CONSTRAINT manual_tasks_manager_email_fkey "
                    "FOREIGN KEY (manager_email) REFERENCES users(email)"))
            if "day_comments_manager_email_fkey" not in existing_fks:
                conn.execute(text(
                    "ALTER TABLE day_comments ADD CONSTRAINT day_comments_manager_email_fkey "
                    "FOREIGN KEY (manager_email) REFERENCES users(email)"))

            # employee_username doit maintenant toujours pointer vers un employe reel
            # (table employees, miroir du CSV synchronise juste au-dessus). On ne
            # passe en NOT NULL que si aucune ligne existante n'a la colonne vide.
            null_mt = conn.execute(text(
                "SELECT COUNT(*) FROM manual_tasks WHERE employee_username IS NULL")).scalar()
            if null_mt == 0:
                conn.execute(text("ALTER TABLE manual_tasks ALTER COLUMN employee_username SET NOT NULL"))
            null_dc = conn.execute(text(
                "SELECT COUNT(*) FROM day_comments WHERE employee_username IS NULL")).scalar()
            if null_dc == 0:
                conn.execute(text("ALTER TABLE day_comments ALTER COLUMN employee_username SET NOT NULL"))

            if "manual_tasks_employee_username_fkey" not in existing_fks:
                conn.execute(text(
                    "ALTER TABLE manual_tasks ADD CONSTRAINT manual_tasks_employee_username_fkey "
                    "FOREIGN KEY (employee_username) REFERENCES employees(username)"))
            if "day_comments_employee_username_fkey" not in existing_fks:
                conn.execute(text(
                    "ALTER TABLE day_comments ADD CONSTRAINT day_comments_employee_username_fkey "
                    "FOREIGN KEY (employee_username) REFERENCES employees(username)"))
        conn.commit()


# Dependance FastAPI (Depends) fournissant une session DB par requete, fermee automatiquement
# a la fin. Utilisee par les routers pour acceder a la base sans gerer le cycle de vie de la session.
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
