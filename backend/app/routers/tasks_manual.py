from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..db import SessionLocal
from ..models import Employee, ManualTask
from ..services.auth_service import get_current_user

router = APIRouter()

PRIORITIES = {"low", "medium", "high", "urgent"}
STATUSES   = {"todo", "in_progress", "done", "cancelled"}


# Corps attendu pour créer une tâche manuelle assignée à un employé.
class TaskCreate(BaseModel):
    employee_username: str           # CSV username (e.g. "bleclercq")
    employee_display: str            # Display name (e.g. "Badr Leclercq (backend)")
    title: str
    description: Optional[str] = None
    due_date: Optional[date] = None
    priority: str = "medium"


# Corps attendu pour mettre à jour une tâche existante (tous les champs sont optionnels,
# seuls ceux fournis sont modifiés).
class TaskUpdate(BaseModel):
    status: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[date] = None
    priority: Optional[str] = None


# Vérifie la présence d'un JWT valide (via services/auth_service.get_current_user) et
# lève une 401 sinon. Utilisée par tous les endpoints de ce routeur.
def _require_auth(authorization: str | None) -> dict:
    user = get_current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


# Sérialise un modèle ManualTask (models.py) en dict JSON-compatible pour les réponses API.
def _task_to_dict(task: ManualTask) -> dict:
    return {
        "id":                task.id,
        "employee_username": task.employee_username,
        "resource_label":    task.employee_display or task.employee_username,
        "manager_email":     task.manager_email,
        "title":             task.title,
        "description":       task.description,
        "due_date":          task.due_date.isoformat() if task.due_date else None,
        "priority":          task.priority,
        "status":            task.status,
        "created_at":        task.created_at.isoformat(),
    }


# Endpoint GET /tasks/manual/ - liste les tâches manuelles, filtrables par employé
# et/ou statut, triées par date de création décroissante.
@router.get("/")
def list_tasks(
    employee_username: Optional[str] = None,
    status: Optional[str] = None,
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)
    with SessionLocal() as db:
        stmt = select(ManualTask)
        if employee_username:
            stmt = stmt.where(ManualTask.employee_username == employee_username)
        if status:
            stmt = stmt.where(ManualTask.status == status)
        stmt = stmt.order_by(ManualTask.created_at.desc())
        tasks = db.scalars(stmt).all()
        return [_task_to_dict(t) for t in tasks]


# Endpoint POST /tasks/manual/ - crée une tâche assignée à un employé existant (vérifie
# la présence dans la table Employee, miroir de employees.csv), statut initial "todo".
@router.post("/", status_code=201)
def create_task(
    body: TaskCreate,
    authorization: str | None = Header(default=None),
):
    user = _require_auth(authorization)
    if body.priority not in PRIORITIES:
        raise HTTPException(status_code=422, detail=f"priority must be one of {PRIORITIES}")
    if not body.employee_username.strip():
        raise HTTPException(status_code=422, detail="employee_username is required")

    with SessionLocal() as db:
        employee_username = body.employee_username.strip()
        if not db.scalar(select(Employee).where(Employee.username == employee_username)):
            raise HTTPException(status_code=422, detail=f"Employe inconnu: {employee_username}")

        task = ManualTask(
            employee_username=employee_username,
            employee_display=body.employee_display.strip(),
            manager_email=user["sub"],
            title=body.title.strip(),
            description=body.description,
            due_date=body.due_date,
            priority=body.priority,
            status="todo",
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return _task_to_dict(task)


# Endpoint PATCH /tasks/manual/{task_id} - met à jour partiellement une tâche
# (statut, titre, description, échéance, priorité) ; seuls les champs fournis changent.
@router.patch("/{task_id}")
def update_task(
    task_id: int,
    body: TaskUpdate,
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)
    if body.status and body.status not in STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {STATUSES}")
    if body.priority and body.priority not in PRIORITIES:
        raise HTTPException(status_code=422, detail=f"priority must be one of {PRIORITIES}")

    with SessionLocal() as db:
        task = db.scalar(select(ManualTask).where(ManualTask.id == task_id))
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        if body.status is not None:
            task.status = body.status
        if body.title is not None:
            task.title = body.title.strip()
        if body.description is not None:
            task.description = body.description
        if body.due_date is not None:
            task.due_date = body.due_date
        if body.priority is not None:
            task.priority = body.priority
        db.commit()
        db.refresh(task)
        return _task_to_dict(task)


# Endpoint DELETE /tasks/manual/{task_id} - supprime définitivement une tâche manuelle.
@router.delete("/{task_id}", status_code=204)
def delete_task(
    task_id: int,
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)
    with SessionLocal() as db:
        task = db.scalar(select(ManualTask).where(ManualTask.id == task_id))
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        db.delete(task)
        db.commit()
