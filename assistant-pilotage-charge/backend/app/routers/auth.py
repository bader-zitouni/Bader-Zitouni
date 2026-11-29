from __future__ import annotations

import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from ..services.auth_service import create_token, get_current_user, upsert_user

router = APIRouter()

# ── Contrôle d'accès ──────────────────────────────────────────────────────────
# Version finale : un seul compte manager est autorisé à ouvrir l'application.
# Surchargeable via .env pour ne pas avoir à recompiler pour changer de manager.
ALLOWED_MANAGER_EMAIL = os.getenv("ALLOWED_MANAGER_EMAIL", "tguermazi@vermeg.com").strip().lower()
ALLOWED_MANAGER_NAME = os.getenv("ALLOWED_MANAGER_NAME", "Tarek Guermazi").strip()


# Corps attendu pour l'endpoint de connexion : uniquement l'email saisi par l'utilisateur.
class LoginBody(BaseModel):
    email: str


# Endpoint POST /auth/login - authentifie le manager unique autorisé et retourne un JWT.
# Fait appel à services/auth_service.py (upsert_user, create_token). Utilisé par le
# frontend au moment du login pour obtenir le token stocké côté client.
@router.post("/login", summary="Connexion manager (email autorisé uniquement)")
def login(body: LoginBody):
    """Contrôle de saisie côté serveur.

    Le frontend valide déjà le format et l'adresse, mais cette vérification est
    rejouée ici : un appel direct à l'API contournerait sinon complètement le
    contrôle fait dans le navigateur.
    """
    email = (body.email or "").strip().lower()

    if not email:
        raise HTTPException(status_code=422, detail="L'adresse email est obligatoire.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Format d'adresse email invalide.")

    if email != ALLOWED_MANAGER_EMAIL:
        raise HTTPException(
            status_code=403,
            detail="Accès refusé : vous n'avez pas le droit de vous connecter.",
        )

    user = upsert_user(email=email, name=ALLOWED_MANAGER_NAME, avatar_url="")
    token = create_token(
        email=user.email,
        name=user.name or "",
        avatar_url=user.avatar_url or "",
        role=user.role,
    )
    return {
        "token": token,
        "user": {
            "email": user.email,
            "name": user.name,
            "avatar_url": user.avatar_url,
            "role": user.role,
        },
    }


# Endpoint GET /auth/me - retourne l'utilisateur courant décodé depuis le header
# Authorization (JWT). Fait appel à services/auth_service.get_current_user ; utilisé
# par le frontend pour vérifier la session active.
@router.get("/me", summary="Utilisateur courant (depuis le JWT)")
def me(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user
