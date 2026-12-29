from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serializers as S
from app.core.db import get_db
from app.core.security import PERMISSIONS, create_token, get_current_user, hash_password, require, verify_password
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.services.events import audit

router = APIRouter(tags=["autenticación y usuarios"])


@router.post("/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == form.username.lower().strip()))
    if not u or not u.is_active or u.is_service or not verify_password(form.password, u.hashed_password):
        raise HTTPException(401, "Correo o contraseña incorrectos")
    audit(db, u.id, "sesion.iniciada", "usuario", u.id, emit=False)
    db.commit()
    return {"access_token": create_token(u.id, u.role), "token_type": "bearer", "user": S.user(u)}


@router.get("/auth/me")
def me(u: User = Depends(get_current_user)):
    return {**S.user(u), "permissions": sorted(p for p, roles in PERMISSIONS.items() if u.role in roles)}


@router.get("/users")
def list_users(db: Session = Depends(get_db), _=Depends(require("crm.read"))):
    return [S.user(u) for u in db.scalars(select(User).order_by(User.full_name))]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin=Depends(require("users.manage"))):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Ya existe un usuario con ese correo")
    u = User(email=body.email.lower(), full_name=body.full_name, role=body.role,
             hashed_password=hash_password(body.password))
    db.add(u)
    db.flush()
    audit(db, admin.id, "usuario.creado", "usuario", u.id, {"rol": u.role}, emit=False)
    db.commit()
    return S.user(u)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), admin=Depends(require("users.manage"))):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    if u.id == admin.id and (body.role not in (None, "administrador") or body.is_active is False):
        raise HTTPException(400, "No puede quitarse a sí mismo el rol de administrador ni desactivarse")
    for f in ("full_name", "role", "is_active"):
        if getattr(body, f) is not None:
            setattr(u, f, getattr(body, f))
    if body.password:
        u.hashed_password = hash_password(body.password)
    audit(db, admin.id, "usuario.actualizado", "usuario", u.id, body.model_dump(exclude={"password"}, exclude_none=True),
          emit=False)
    db.commit()
    return S.user(u)
