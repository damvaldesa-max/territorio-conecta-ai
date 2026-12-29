from datetime import timedelta

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db, utcnow

ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

ROLES = ("administrador", "coordinador", "docente", "lector")

# Matriz de permisos: acción -> roles autorizados
PERMISSIONS: dict[str, set[str]] = {
    "users.manage": {"administrador"},
    "settings.manage": {"administrador"},
    "curriculum.manage": {"administrador"},
    "curriculum.read": {"administrador", "coordinador", "docente", "lector"},
    "territory.search": {"administrador", "coordinador"},
    "companies.write": {"administrador", "coordinador"},
    "companies.read": {"administrador", "coordinador", "docente", "lector"},
    "analysis.run": {"administrador", "coordinador"},
    "challenges.write": {"administrador", "coordinador", "docente"},
    "challenges.read": {"administrador", "coordinador", "docente", "lector"},
    "crm.write": {"administrador", "coordinador"},
    "crm.read": {"administrador", "coordinador", "docente"},
    "reports.generate": {"administrador", "coordinador"},
    "reports.read": {"administrador", "coordinador", "docente", "lector"},
    "dashboard.read": {"administrador", "coordinador", "docente", "lector"},
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, role: str, minutes: int | None = None, kind: str = "access") -> str:
    s = get_settings()
    exp = utcnow() + timedelta(minutes=minutes or s.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "role": role, "kind": kind, "exp": exp}, s.secret_key, ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    from app.models import User

    exc = HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas o sesión expirada",
                        headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise exc
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise exc
    return user


def require(permission: str):
    def dep(user=Depends(get_current_user)):
        if user.role not in PERMISSIONS.get(permission, set()):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Su rol ({user.role}) no tiene permiso para esta acción")
        return user

    return dep
