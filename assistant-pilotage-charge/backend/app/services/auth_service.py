from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from sqlalchemy import select

from ..db import SessionLocal
from ..models import User

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "pfe-vermeg-dev-secret-change-in-production")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24 * 7  # 7 days


# Genere un JWT signe (valide 7 jours) porteur de l'identite utilisateur ;
# utilise a la connexion pour produire le token renvoye au frontend.
def create_token(email: str, name: str, avatar_url: str, role: str = "manager") -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS)
    return jwt.encode(
        {"sub": email, "name": name, "avatar": avatar_url, "role": role, "exp": expire},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


# Verifie et decode un JWT ; retourne None si invalide/expire (au lieu de lever).
def decode_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


# Extrait l'utilisateur courant depuis l'en-tete Authorization ("Bearer <token>").
# Utilise comme dependance FastAPI par les routeurs pour proteger leurs endpoints.
def get_current_user(authorization: str | None) -> dict[str, Any] | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return decode_token(authorization[7:])


# Cree l'utilisateur en base s'il n'existe pas, sinon met a jour son nom/avatar.
# Appele lors de la connexion (SSO) pour synchroniser la table User.
def upsert_user(email: str, name: str, avatar_url: str) -> User:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            if name:
                user.name = name
            if avatar_url:
                user.avatar_url = avatar_url
        else:
            user = User(
                email=email,
                name=name,
                avatar_url=avatar_url,
                role="manager",
            )
            db.add(user)
        db.commit()
        db.refresh(user)
        return user
