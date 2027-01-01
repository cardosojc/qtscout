from typing import Annotated, Any

from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.auth import (
    SESSION_COOKIE,
    check_login,
    client_address,
    end_session,
    start_session,
    use_password_link,
)
from app.db import get_session
from app.deps import CurrentUser
from app.schemas.session import SessionUser

router = APIRouter(prefix="/auth", tags=["auth"])

DB = Annotated[Session, Depends(get_session)]


def _text(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise HTTPException(status_code=400, detail="Todos os campos são obrigatórios")
    return value


@router.get("/profile", response_model=SessionUser)
async def get_profile(user: CurrentUser) -> SessionUser:
    return user


@router.post("/login", response_model=SessionUser)
async def login(
    request: Request, response: Response, session: DB, payload: Annotated[dict[str, Any], Body()]
) -> SessionUser:
    email, password = _text(payload, "email"), _text(payload, "password")
    profile = await check_login(session, email, password, client_address(request))
    start_session(session, response, profile.id)
    return SessionUser.model_validate(profile, from_attributes=True)


@router.post("/logout")
async def logout(
    response: Response,
    session: DB,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE, include_in_schema=False)] = None,
) -> dict[str, bool]:
    end_session(session, response, token)
    return {"ok": True}


@router.post("/password", response_model=SessionUser)
async def set_password(
    response: Response, session: DB, payload: Annotated[dict[str, Any], Body()]
) -> SessionUser:
    """Set the password with a one-time link's token, and sign in."""
    token, password = _text(payload, "token"), _text(payload, "password")
    profile = await use_password_link(session, token, password)
    start_session(session, response, profile.id)
    return SessionUser.model_validate(profile, from_attributes=True)
