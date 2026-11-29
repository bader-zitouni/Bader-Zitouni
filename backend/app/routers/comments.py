from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..db import SessionLocal
from ..models import DayComment, Employee
from ..services.auth_service import get_current_user

router = APIRouter()


# Vérifie la présence d'un JWT valide (via services/auth_service.get_current_user) et
# lève une 401 sinon. Utilisée par tous les endpoints de ce routeur.
def _require_auth(authorization: str | None) -> dict:
    user = get_current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


# Sérialise un modèle DayComment (models.py) en dict JSON-compatible pour les réponses API.
def _comment_to_dict(c: DayComment) -> dict:
    return {
        "id": c.id,
        "employee_username": c.employee_username,
        "date": c.date.isoformat(),
        "manager_email": c.manager_email,
        "text": c.text,
        "created_at": c.created_at.isoformat(),
    }


# Corps attendu pour créer une note manager sur la journée d'un employé.
class CommentCreate(BaseModel):
    employee_username: str
    date: date
    text: str


# Endpoint GET /comments/ - liste les notes manager d'un employé pour une date donnée,
# triées par date de création. Nécessite une authentification (_require_auth).
@router.get("/", summary="Notes manager d'un employé pour une journée")
def list_comments(
    employee_username: str,
    date: date,
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)
    with SessionLocal() as db:
        rows = db.scalars(
            select(DayComment)
            .where(
                DayComment.employee_username == employee_username,
                DayComment.date == date,
            )
            .order_by(DayComment.created_at)
        ).all()
        return [_comment_to_dict(c) for c in rows]


# Endpoint POST /comments/ - crée une note manager pour un employé existant (vérifie
# la présence de l'employé dans la table Employee, miroir de employees.csv) et une journée.
@router.post("/", status_code=201, summary="Ajoute une note manager")
def create_comment(
    body: CommentCreate,
    authorization: str | None = Header(default=None),
):
    user = _require_auth(authorization)
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="text cannot be empty")
    if not body.employee_username.strip():
        raise HTTPException(status_code=422, detail="employee_username is required")

    with SessionLocal() as db:
        employee_username = body.employee_username.strip()
        if not db.scalar(select(Employee).where(Employee.username == employee_username)):
            raise HTTPException(status_code=422, detail=f"Employe inconnu: {employee_username}")

        c = DayComment(
            employee_username=employee_username,
            date=body.date,
            manager_email=user["sub"],
            text=body.text.strip(),
        )
        db.add(c)
        db.commit()
        db.refresh(c)
        return _comment_to_dict(c)


# Endpoint DELETE /comments/{comment_id} - supprime une note manager par son id.
@router.delete("/{comment_id}", status_code=204, summary="Supprime une note")
def delete_comment(
    comment_id: int,
    authorization: str | None = Header(default=None),
):
    _require_auth(authorization)
    with SessionLocal() as db:
        c = db.scalar(select(DayComment).where(DayComment.id == comment_id))
        if not c:
            raise HTTPException(status_code=404, detail="Comment not found")
        db.delete(c)
        db.commit()
