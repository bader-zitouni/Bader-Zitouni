from __future__ import annotations

from datetime import datetime, date

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class ActivitySource(Base):
    """Sources de synchronisation et leur fraicheur.

    Seul vestige de l'ancien pipeline en base : ces colonnes sont des metadonnees
    produites par l'application (date/statut/message de la derniere synchro) et ne
    sont recuperables depuis aucune API externe. Elles alimentent le badge "Live".
    """

    __tablename__ = "activity_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(String(16), nullable=True)  # ok|error
    last_sync_message: Mapped[str | None] = mapped_column(Text, nullable=True)


# Compte manager authentifie (connexion via routers/auth.py). Un seul compte manager
# est autorise dans cette version (cf ALLOWED_MANAGER_EMAIL dans routers/auth.py).
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    google_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    apple_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="manager")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Team(Base):
    """Equipe/departement (backend, frontend, devops, ...).

    Normalise la colonne "team" repetee pour chaque employe dans employees.csv :
    un nom d'equipe n'est stocke qu'une fois ici, les employes y renvoient par id.
    """

    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)


class Employee(Base):
    """Referentiel des employes.

    datasets/employees.csv reste la source de verite (import RH/outils) ; cette
    table en est le miroir en base, resynchronise a chaque demarrage et a chaque
    cycle de synchro GitLab/Jira/Outlook (services/csv_sync.py). Elle permet a
    manual_tasks et day_comments de reference un employe par une vraie cle
    etrangere au lieu d'une simple chaine libre.
    """

    __tablename__ = "employees"

    username: Mapped[str] = mapped_column(String(128), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), nullable=True)
    is_lead: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# Tache assignee manuellement par le manager a un employe (todo/in_progress/done/cancelled).
# Geree par routers/tasks_manual.py (CRUD complet).
class ManualTask(Base):
    __tablename__ = "manual_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_username: Mapped[str] = mapped_column(ForeignKey("employees.username"), nullable=False, index=True)
    employee_display: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manager_email: Mapped[str] = mapped_column(ForeignKey("users.email"), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium")  # low|medium|high|urgent
    status: Mapped[str] = mapped_column(String(16), default="todo")      # todo|in_progress|done|cancelled
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )



# Note/commentaire libre laisse par le manager sur la journee d'un employe.
# Gere par routers/comments.py (creation, liste, suppression).
class DayComment(Base):
    __tablename__ = "day_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_username: Mapped[str] = mapped_column(ForeignKey("employees.username"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    manager_email: Mapped[str] = mapped_column(ForeignKey("users.email"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
